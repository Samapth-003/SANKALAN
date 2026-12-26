"""Build a page with JavaScript, in a browser that has no network of its own.

Every file that the page asks for is fetched by DRISHTI's own Fetcher, so the rules for addresses, robots.txt, size
and time hold here as well. Whatever goes past that, such as a WebSocket, finds no host, because the browser cannot
look up names.
"""

import logging
import os
import sys
import threading
import time
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

from . import urls
from .errors import DrishtiError, FailureCategory
from .fetch import Budget, Fetcher, Page
from .models import utc_now

if TYPE_CHECKING:
    from playwright.sync_api import Browser, Playwright, Route

log = logging.getLogger("drishti.browser")

_ARGUMENTS = [
    "--host-resolver-rules=MAP * ~NOTFOUND",
    "--disable-background-networking",
    "--disable-component-update",
    "--disable-sync",
    "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
    "--no-first-run",
]
_NEEDED = {"script", "xhr", "fetch"}
_PASS_ON = ("content-type", "access-control-allow-origin", "access-control-allow-credentials")


def _unavailable(message: str) -> DrishtiError:
    return DrishtiError(FailureCategory.NEEDS_BROWSER, message)


def render(page: Page, fetcher: Fetcher, budget: Budget) -> tuple[Page, str]:
    """The page as JavaScript leaves it, and a line about how it was built. page is not downloaded again."""
    outcome: list[tuple[Page, str] | BaseException] = []

    def work() -> None:
        try:
            outcome.append(_render(page, fetcher, budget))
        except BaseException as err:  # handed to the caller's thread below
            outcome.append(err)

    # Playwright's simple interface refuses to run in a thread that has an event loop, so it gets its own.
    thread = threading.Thread(target=work, name="drishti-browser", daemon=True)
    thread.start()
    thread.join()
    if isinstance(outcome[0], BaseException):
        raise outcome[0]
    return outcome[0]


def _launch(playwright: "Playwright") -> "Browser":
    """Playwright's own browser, or the Chrome or Edge that is installed on the computer."""
    from playwright.sync_api import Error

    root = sys.platform != "win32" and os.geteuid() == 0
    channels = [None, "chrome", "msedge"]
    for channel in channels:
        try:
            # Chromium cannot use its sandbox when it runs as root, as in many containers.
            return playwright.chromium.launch(channel=channel, args=_ARGUMENTS, chromium_sandbox=not root, env=_env())
        except Error as err:
            log.info("no browser", extra={"channel": channel or "chromium", "reason": str(err).splitlines()[0]})
    raise _unavailable("No browser was found. Install Chrome or Edge, or run: playwright install chromium")


def _env() -> dict[str, str | float | bool]:
    """The browser runs code from websites, so it does not get this program's keys and proxy settings."""
    kept = ("PATH", "HOME", "TMP", "TEMP", "TMPDIR", "SYSTEMROOT", "LOCALAPPDATA", "PROGRAMFILES", "PROGRAMFILES(X86)",
            "USERPROFILE", "LANG", "XDG_RUNTIME_DIR")  # fmt: skip
    return {k: v for k, v in os.environ.items() if k.upper() in kept}


def _render(page: Page, fetcher: Fetcher, budget: Budget) -> tuple[Page, str]:
    try:
        from playwright.sync_api import Error, sync_playwright
    except ImportError as err:
        raise _unavailable('Reading it needs the browser part: pip install "drishti-ai[browser]"') from err

    settings = fetcher.settings
    seconds = min(settings.browser_seconds, budget.remaining())
    if seconds <= 1:
        raise DrishtiError(FailureCategory.BUDGET_EXHAUSTED, "The task reached its time limit")
    files = Budget(
        settings, max_requests=settings.browser_requests, seconds=seconds, interval=settings.browser_interval
    )
    counts = {"loaded": 0, "refused": 0}
    served = threading.Event()

    def answer(route: "Route") -> None:
        request = route.request
        try:
            main = request.is_navigation_request() and request.frame.parent_frame is None
            if main and not served.is_set():
                served.set()
                route.fulfill(status=200, content_type=page.content_type or "text/html", body=page.body)
                return
            if request.resource_type == "stylesheet":
                route.fulfill(status=200, content_type="text/css", body="")  # some scripts wait for it
                return
            allowed = request.resource_type in _NEEDED or (main and urls.same_site(request.url, page.url))
            if not allowed or request.method != "GET":
                counts["refused"] += request.method != "GET"
                route.abort("blockedbyclient")
                return
            files.accept = request.headers.get("accept", "*/*")
            reply = fetcher.get(request.url, files)
            counts["loaded"] += 1
            headers = {k: v for k, v in reply.headers.items() if k.lower() in _PASS_ON}
            route.fulfill(status=reply.status, headers=headers, body=reply.body)
        except DrishtiError as err:
            counts["refused"] += 1
            log.info("file refused", extra={"url": urls.redact(request.url), "reason": err.category.value})
            route.abort("failed")

    started = time.monotonic()
    with sync_playwright() as playwright:
        browser = _launch(playwright)
        try:
            context = browser.new_context(
                user_agent=settings.user_agent, service_workers="block", accept_downloads=False, locale="en-IN"
            )
            context.route("**/*", answer)
            tab = context.new_page()
            waiting = ""
            try:
                left = max(1.0, seconds - (time.monotonic() - started))
                tab.goto(page.url, wait_until="domcontentloaded", timeout=left * 1000)
                left = max(0.5, seconds - (time.monotonic() - started))
                tab.wait_for_load_state("networkidle", timeout=left * 1000)
                tab.evaluate("window.scrollTo(0, document.body.scrollHeight)")  # some lists load when they are seen
                tab.wait_for_timeout(300)
                left = max(0.5, seconds - (time.monotonic() - started))
                tab.wait_for_load_state("networkidle", timeout=left * 1000)
            except Error as err:
                if "Timeout" not in type(err).__name__:
                    raise DrishtiError(FailureCategory.NEEDS_BROWSER, "The browser could not build this page") from err
                waiting = ", stopped at the time limit"
            body = _content(tab)
            final = tab.url if urlsplit(tab.url).scheme in ("http", "https") else page.url
        except Error as err:
            raise DrishtiError(FailureCategory.NEEDS_BROWSER, "The browser could not build this page") from err
        finally:
            browser.close()
            budget.requests += files.requests
            budget.bytes += files.bytes
    if len(body) > settings.max_bytes:
        raise DrishtiError(FailureCategory.TOO_LARGE, f"The built page is larger than {settings.max_bytes:,} bytes")
    report = f"{counts['loaded']} files loaded, {counts['refused']} refused{waiting}"
    built = Page(page.requested_url, final, 200, "text/html; charset=utf-8", body, utc_now(), rendered=True)
    return built, report


def _content(tab: Any) -> bytes:
    """The page as HTML. What a script or style hid is marked, so that its text is not read as visible."""
    tab.evaluate(
        """() => { for (const e of document.body ? document.body.querySelectorAll('*') : []) {
             const s = getComputedStyle(e);
             if (s.display === 'none' || s.visibility === 'hidden') e.setAttribute('hidden', '');
           } }"""
    )
    return str(tab.content()).encode("utf-8", "replace")
