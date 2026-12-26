"""Downloads: public hosts only, polite, limited in size and time, retried when that can help."""

import email.utils
import logging
import random
import ssl
import time
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from urllib.parse import urljoin, urlsplit

import httpx2
from protego import Protego

from . import urls
from .config import Settings
from .errors import DrishtiError, FailureCategory
from .models import utc_now

log = logging.getLogger("drishti.fetch")

_RETRY = {
    FailureCategory.NETWORK,
    FailureCategory.TIMEOUT,
    FailureCategory.RATE_LIMITED,
    FailureCategory.SERVER_ERROR,
}
_REDIRECT = {301, 302, 303, 307, 308}
_ACCEPT = "text/html,application/xhtml+xml,application/rss+xml,application/atom+xml,application/xml;q=0.9,*/*;q=0.5"
_ROBOTS_BYTES = 512 * 1024  # RFC 9309 asks for at least 500 KiB


@dataclass(frozen=True)
class Page:
    requested_url: str
    url: str
    status: int
    content_type: str
    body: bytes
    retrieved_at: datetime
    headers: Mapping[str, str] = field(default_factory=dict)
    rendered: bool = False


@dataclass(frozen=True)
class _Reply:
    status: int
    content_type: str
    body: bytes
    headers: Mapping[str, str]


@dataclass
class Budget:
    """What one task may use. Checked before every request and every wait."""

    settings: Settings
    clock: Callable[[], float] = time.monotonic
    max_requests: int | None = None
    seconds: float | None = None
    interval: float | None = None
    accept: str = _ACCEPT
    requests: int = 0
    bytes: int = 0
    started: float = field(init=False)

    def __post_init__(self) -> None:
        self.started = self.clock()

    def remaining(self) -> float:
        return (self.seconds or self.settings.task_seconds) - (self.clock() - self.started)

    def spend_request(self) -> None:
        if self.requests >= (self.max_requests or self.settings.task_requests):
            raise DrishtiError(FailureCategory.BUDGET_EXHAUSTED, "The task reached its limit of requests")
        if self.remaining() <= 0:
            raise DrishtiError(FailureCategory.BUDGET_EXHAUSTED, "The task reached its time limit")
        self.requests += 1

    def check_wait(self, seconds: float) -> None:
        if seconds >= self.remaining():
            raise DrishtiError(
                FailureCategory.BUDGET_EXHAUSTED, "Waiting as the website asks would pass the time limit"
            )


def backoff(attempt: int, settings: Settings, rand: Callable[[], float] = random.random) -> float:
    """Exponential backoff with full jitter: a random wait below base * 2^attempt, capped."""
    return float(rand() * min(settings.backoff_cap, settings.backoff_base * 2**attempt))


class Fetcher:
    """One fetcher can serve many tasks. It keeps no cookies and sends no credentials."""

    def __init__(
        self,
        settings: Settings,
        *,
        resolver: urls.Resolver = urls.resolve,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        transport: httpx2.BaseTransport | None = None,
    ) -> None:
        self.settings = settings
        self._resolver, self._sleep, self._clock = resolver, sleep, clock
        self._robots: dict[str, tuple[float, Protego | None]] = {}
        self._next_slot: dict[str, float] = {}
        self._tls = ssl.create_default_context()
        # Connections go to a checked IP address, and a kept connection would be shared by every host name
        # at that address, although its certificate was checked for one of them. So none are kept.
        self._direct = httpx2.Client(
            verify=self._tls,
            trust_env=False,
            transport=transport,
            limits=httpx2.Limits(max_keepalive_connections=0),
        )
        self._proxied: dict[str, httpx2.Client] = {}
        self._has_transport = transport is not None

    def close(self) -> None:
        for client in (self._direct, *self._proxied.values()):
            client.close()

    # -- public ---------------------------------------------------------------------------------------

    def get(self, url: str, budget: Budget) -> Page:
        """Download a page, following redirects. Every address on the way passes the same checks."""
        return self._follow(url, budget, check_robots=self.settings.respect_robots)

    def allowed(self, url: str, budget: Budget) -> bool:
        """What the website's robots.txt says about this address (RFC 9309)."""
        rules = self._rules(url, budget)
        return rules is not None and bool(rules.can_fetch(url, self.settings.robots_agent))

    # -- steps ----------------------------------------------------------------------------------------

    def _follow(self, url: str, budget: Budget, *, check_robots: bool, limit: int | None = None) -> Page:
        current = urls.normalise(url, self.settings)
        for _ in range(self.settings.max_redirects + 1):
            if check_robots and not self.allowed(current, budget):
                raise DrishtiError(
                    FailureCategory.ROBOTS_DISALLOWED,
                    "The website's robots.txt does not allow programs to read this address",
                )
            reply = self._with_retries(current, budget, limit or self.settings.max_bytes)
            if isinstance(reply, _Reply):
                return Page(
                    url,
                    current,
                    reply.status,
                    reply.content_type,
                    reply.body,
                    utc_now(),
                    reply.headers,
                )
            try:
                target = urls.normalise(urljoin(current, reply), self.settings)
            except (DrishtiError, ValueError) as err:
                raise DrishtiError(
                    FailureCategory.UNSAFE_REDIRECT, "The website redirects to an address that is not allowed"
                ) from err
            if current.startswith("https:") and target.startswith("http:"):
                raise DrishtiError(
                    FailureCategory.UNSAFE_REDIRECT,
                    "The website redirects from a secure address to an insecure one",
                )
            current = target
        raise DrishtiError(FailureCategory.UNSAFE_REDIRECT, "The website redirects too many times")

    def _with_retries(self, url: str, budget: Budget, limit: int) -> _Reply | str:
        attempt = 0
        while True:
            try:
                return self._once(url, budget, limit, attempt)
            except DrishtiError as err:
                if err.category not in _RETRY or attempt >= self.settings.max_retries:
                    raise
                wait = max(backoff(attempt, self.settings), err.retry_after or 0)
                if wait >= budget.remaining():
                    raise  # the real reason is more useful than "out of time"
                attempt += 1
                log.info("retry", extra={"url": urls.redact(url), "attempt": attempt, "reason": err.category.value})
                self._sleep(wait)

    def _wait_for_turn(self, url: str, budget: Budget) -> None:
        host = urlsplit(url).netloc
        now = self._clock()
        wait = self._next_slot.get(host, now) - now
        if wait > 0:
            budget.check_wait(wait)
            self._sleep(wait)
        known = self._robots.get(_origin(url))
        rules = known[1] if known else None
        pause = self.settings.host_interval
        if budget.interval is not None:  # one page's own files count as one visit
            pause, rules = budget.interval, None
        delay = (rules.crawl_delay(self.settings.robots_agent) if rules else None) or 0
        self._next_slot[host] = max(now, now + wait) + max(pause, float(delay))

    def _once(self, url: str, budget: Budget, limit: int, attempt: int) -> _Reply | str:
        """One request. Returns the reply, or the address that it redirects to."""
        started = self._clock()
        client, target, headers, extensions = self._route(url, attempt, budget.accept)
        self._wait_for_turn(url, budget)
        budget.spend_request()
        seconds = min(self.settings.request_timeout, max(0.1, budget.remaining()))
        deadline = self._clock() + seconds
        client.cookies.clear()
        try:
            with client.stream(
                "GET", target, headers=headers, extensions=extensions, timeout=seconds, follow_redirects=False
            ) as reply:
                log.info(
                    "response",
                    extra={
                        "url": urls.redact(url),
                        "status": reply.status_code,
                        "ms": round((self._clock() - started) * 1000),
                    },
                )
                if reply.status_code in _REDIRECT and reply.headers.get("location"):
                    return str(reply.headers["location"])
                _raise_for_status(reply)
                body = bytearray()
                for chunk in reply.iter_bytes(65_536):
                    body += chunk
                    if len(body) > limit:
                        raise DrishtiError(FailureCategory.TOO_LARGE, f"The page is larger than {limit:,} bytes")
                    if self._clock() > deadline:
                        raise DrishtiError(FailureCategory.TIMEOUT, "The page took too long to arrive")
                budget.bytes += len(body)
                return _Reply(
                    reply.status_code, reply.headers.get("content-type", ""), bytes(body), dict(reply.headers)
                )
        except httpx2.TimeoutException as err:
            raise DrishtiError(FailureCategory.TIMEOUT, "The website took too long to answer") from err
        except httpx2.ProxyError as err:
            raise DrishtiError(
                FailureCategory.ACCESS_DENIED, f"This computer's network proxy refused the connection ({err})"
            ) from err
        except (httpx2.HTTPError, httpx2.InvalidURL) as err:
            raise DrishtiError(FailureCategory.NETWORK, f"The website could not be reached ({err})") from err

    def _route(self, url: str, attempt: int, accept: str) -> tuple[httpx2.Client, str, dict[str, str], dict[str, str]]:
        """Choose how to connect. Direct connections go to an address that was checked."""
        parts = urlsplit(url)
        host = parts.hostname or ""
        headers = {"User-Agent": self.settings.user_agent, "Accept": accept, "Host": parts.netloc}
        proxy = None if self._has_transport else _proxy_for(parts.scheme, host)
        if proxy:
            # The proxy looks the name up, so it cannot be pinned here. A name that this computer can look up
            # is still checked, and so is a literal IP address.
            try:
                urls.vetted_addresses(url, self.settings, self._resolver)
            except DrishtiError as err:
                if err.category is not FailureCategory.NETWORK:
                    raise
            if proxy not in self._proxied:
                self._proxied[proxy] = httpx2.Client(verify=self._tls, trust_env=False, proxy=proxy)
            return self._proxied[proxy], url, headers, {}
        addresses = urls.vetted_addresses(url, self.settings, self._resolver)
        address = addresses[attempt % len(addresses)]  # a retry tries the next one
        netloc = f"[{address}]" if ":" in address else address
        if parts.port:
            netloc += f":{parts.port}"
        return self._direct, parts._replace(netloc=netloc).geturl(), headers, {"sni_hostname": host}

    def _rules(self, url: str, budget: Budget) -> Protego | None:
        """The rules for a website; None means that nothing may be read. Kept for a day at most."""
        origin = _origin(url)
        known = self._robots.get(origin)
        if known and self._clock() - known[0] < 86_400:
            return known[1]
        rules: Protego | None
        try:
            page = self._follow(origin + "/robots.txt", budget, check_robots=False, limit=_ROBOTS_BYTES)
            rules = Protego.parse(page.body.decode("utf-8-sig", "replace"))
        except DrishtiError as err:
            if err.category is FailureCategory.BUDGET_EXHAUSTED:
                raise
            if err.status is not None and 400 <= err.status < 500 and err.status != 429:
                rules = Protego.parse("")  # no robots.txt: no stated limits
            elif err.category in (
                FailureCategory.NETWORK,
                FailureCategory.TIMEOUT,
                FailureCategory.UNSAFE_ADDRESS,
            ):
                raise  # the website itself is out of reach, which says more than "not allowed"
            elif err.category is FailureCategory.ACCESS_DENIED and err.status is None:
                raise
            else:
                rules = None  # it exists but cannot be read: RFC 9309 says to assume "no"
        self._robots[origin] = (self._clock(), rules)
        return rules


def _origin(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}"


def _proxy_for(scheme: str, host: str) -> str | None:
    if urllib.request.proxy_bypass(host):
        return None
    return urllib.request.getproxies().get(scheme)


def _retry_after(value: str | None) -> float | None:
    if not value:
        return None
    if value.strip().isdigit():
        return float(value)
    try:
        when = email.utils.parsedate_to_datetime(value)
        return max(0.0, (when - datetime.now(UTC)).total_seconds())
    except (TypeError, ValueError):
        return None


def _raise_for_status(reply: httpx2.Response) -> None:
    status = reply.status_code
    if 200 <= status < 300:
        return
    wait = _retry_after(reply.headers.get("retry-after"))
    if reply.headers.get("cf-mitigated") == "challenge":
        category, text = (
            FailureCategory.ACCESS_DENIED,
            "The website asks visitors to prove that they are human",
        )
    elif status in (401, 402, 403, 407, 451):
        category, text = FailureCategory.ACCESS_DENIED, "The website refused access"
    elif status in (404, 410):
        category, text = FailureCategory.NOT_FOUND, "The page does not exist"
    elif status == 429:
        category, text = FailureCategory.RATE_LIMITED, "The website asks for fewer requests"
    elif status >= 500:
        category, text = FailureCategory.SERVER_ERROR, "The website had an error"
    else:
        category, text = FailureCategory.NETWORK, "The website gave an answer that cannot be used"
    raise DrishtiError(category, f"{text} (HTTP {status})", status=status, retry_after=wait)
