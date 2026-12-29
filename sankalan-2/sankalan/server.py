"""The web server: the page, sign-in, a small JSON API and the timed refresh."""
import gzip
import hashlib
import hmac
import json
import logging
import re
import secrets
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from .extract import MAX_ITEMS, extract
from .fetch import FetchError, check_url
from .judge import judge_all
from .store import now_iso

log = logging.getLogger("sankalan")
WEB = Path(__file__).resolve().parent.parent / "web"
FILES = {"/": ("index.html", "text/html"), "/login.js": ("login.js", "text/javascript"),
         "/style.css": ("style.css", "text/css"), "/app.js": ("app.js", "text/javascript"),
         "/font.woff2": ("font.woff2", "font/woff2")}


OPEN_FILES = {"/style.css", "/font.woff2", "/login.js"}  # served before sign-in
SIGN_IN_DAYS = 30
STOPPED_DAYS = 30  # a feed whose newest story is older than this has stopped


class BadSettings(ValueError):
    pass


def site_of(url):
    """The website's own name, so that two feeds of one publisher count once."""
    host = (urlsplit(url).hostname or "").lower()
    parts = host.split(".")
    if len(parts) > 2 and not host.replace(".", "").isdigit():
        short_country = len(parts[-1]) == 2 and parts[-2] in ("co", "com", "org", "net", "gov", "ac")
        return ".".join(parts[-3 if short_country else -2:])
    return urlsplit(url).netloc.lower()


def clean_settings(data):
    """Check settings sent by the page and return a tidy copy."""
    def text(value, what, limit=200):
        if not isinstance(value, str) or not value.strip():
            raise BadSettings(f"{what} is missing")
        return value.strip()[:limit]

    def word_list(value):
        if not isinstance(value, list) or not all(isinstance(w, str) for w in value):
            raise BadSettings("Words must be a list")
        return list(dict.fromkeys(w.strip()[:80] for w in value if w.strip()))[:100]

    if not isinstance(data, dict) or not isinstance(data.get("sources"), list) or not isinstance(data.get("topics"), list):
        raise BadSettings("Settings are not complete")
    sources, topics, used = [], [], set()
    for s in data["sources"][:100]:
        if not isinstance(s, dict):
            raise BadSettings("A website is not complete")
        name, url = text(s.get("name"), "A website's name"), text(s.get("url"), "A website's address", 1000)
        try:
            check_url(url)
        except (FetchError, ValueError) as err:
            raise BadSettings(f"{name}: {err}") from err
        if s.get("trust") not in ("high", "medium", "low") or s.get("kind") not in ("news", "filings", "checker"):
            raise BadSettings(f"{name}: choose a trust level and a type")
        if url in used:
            raise BadSettings(f"{name}: this address is on the list twice")
        read = s.get("read", MAX_ITEMS)
        if type(read) is not int or not 1 <= read <= 200:
            raise BadSettings(f"{name}: the number of stories to read must be from 1 to 200")
        every = s.get("every", 0)
        if type(every) is not int or not 0 <= every <= 1440:
            raise BadSettings(f"{name}: the minutes between two readings must be from 0 to 1440")
        used.add(url)
        # The address identifies the website, so a rename keeps its news.
        sources.append({"id": url, "name": name, "url": url, "trust": s["trust"], "kind": s["kind"],
                        "site": site_of(url), "read": read, "every": every})
    for t in data["topics"][:50]:
        if not isinstance(t, dict):
            raise BadSettings("A topic is not complete")
        name, keywords = text(t.get("name"), "A topic's name"), word_list(t.get("keywords"))
        if not keywords:
            raise BadSettings(f"{name}: add at least one word to look for")
        topics.append({"name": name, "keywords": keywords, "ignore": word_list(t.get("ignore", []))})
    try:
        minutes = max(5, min(1440, int(data.get("refresh_minutes", 15))))
    except (TypeError, ValueError) as err:
        raise BadSettings("The refresh time must be a number of minutes") from err
    return {"team": text(data.get("team"), "The team's name", 80), "guesses": False,
            "refresh_minutes": minutes, "sources": sources, "topics": topics}


class App:
    def __init__(self, store, sample=None, password=""):
        self.password = password
        if store.get("secret") is None:
            store.set("secret", secrets.token_hex(32))
        self.judging = threading.Lock()
        self.judged = None  # (version, view), so that the work is done once per change
        self.sample = sample  # a line shown on the page when the stories are made up
        self.store = store
        self.busy = threading.Lock()
        self.wake = threading.Event()

    def refresh(self):
        """Read every website once. Returns False when a refresh is already running."""
        if not self.busy.acquire(blocking=False):
            return False
        try:
            sources = self.store.get("settings")["sources"]
            before = (self.store.get("last_refresh") or {"sources": {}})["sources"]
            report = {}

            def resting(source):
                """Some websites are read less often than the others. Three minutes are allowed for uneven starts."""
                asked = before.get(source["id"], {}).get("asked")
                return bool(asked and source.get("every")) and (
                    datetime.now(timezone.utc) - datetime.fromisoformat(asked) < timedelta(minutes=source["every"] - 3))

            def read(source):
                try:
                    items = extract(source["url"], self.store.known(source["id"]), source.get("read", MAX_ITEMS))
                    # A website can stop a feed without taking it away.
                    newest = max((item["published"] or now_iso() for item in items), default=now_iso())
                    if datetime.now(timezone.utc) - datetime.fromisoformat(newest) > timedelta(days=STOPPED_DAYS):
                        return source, [], f"Its newest story is from {newest[:10]}"
                    return source, items, None
                except FetchError as err:
                    return source, [], str(err)
                except Exception:  # one broken website must not stop the others
                    log.exception("Reading %s failed", source["url"])
                    return source, [], "This page could not be read"

            with ThreadPoolExecutor(6) as pool:
                for source in filter(resting, sources):
                    report[source["id"]] = before[source["id"]]
                asked = now_iso()
                for source, items, error in pool.map(read, [s for s in sources if s["id"] not in report]):
                    if items:
                        self.store.add_items(source["id"], items)
                    report[source["id"]] = {
                        "count": len(items), "error": error, "asked": asked,
                        "last_ok": now_iso() if not error else before.get(source["id"], {}).get("last_ok")}
            self.store.set("last_refresh", {"at": now_iso(), "sources": report})
            return True
        finally:
            self.busy.release()

    def run_timer(self):
        while True:
            try:
                self.refresh()
            except Exception:  # keep collecting: a full disk or a locked file may pass
                log.exception("Refresh failed, trying again later")
            self.wake.wait(self.store.get("settings")["refresh_minutes"] * 60)
            self.wake.clear()

    def token(self, expires):
        """Proof of sign-in. Changing the password ends every sign-in."""
        key = (self.store.get("secret") + self.password).encode()
        return f"{expires}.{hmac.new(key, str(expires).encode(), hashlib.sha256).hexdigest()}"

    def signed_in(self, token):
        if not self.password:
            return True
        expires = token.partition(".")[0]
        return (expires.isascii() and expires.isdigit() and int(expires) > time.time()
                and hmac.compare_digest(token.encode(), self.token(int(expires)).encode()))

    def view(self):
        with self.judging:
            version = self.store.version
            if not self.judged or self.judged[0] != version:
                self.judged = (version, self._judge())
            return {**self.judged[1], "refreshing": self.busy.locked()}

    def _judge(self):
        settings = self.store.get("settings")
        names = {s["id"]: s["name"] for s in settings["sources"]}
        items = judge_all(self.store.items(), settings["sources"], settings["topics"])
        for item in items:
            item["source_name"] = names[item["source"]]
        return {"settings": settings, "items": items, "sign_in": bool(self.password),
                "last_refresh": self.store.get("last_refresh"), "sample": self.sample}


def make_server(app, host="127.0.0.1", port=8000, allowed_hosts=()):
    allowed = {"127.0.0.1", "localhost", "[::1]", *allowed_hosts}

    class Handler(BaseHTTPRequestHandler):
        server_version, sys_version = "Sankalan", ""
        timeout = 30

        def log_message(self, form, *args):
            log.info(form, *args)

        def reply(self, status, body, kind="application/json", headers=()):
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            headers = list(headers)
            if self.command == "GET" and status == 200:
                tag = '"' + hashlib.sha256(data).hexdigest()[:24] + '"'
                headers.append(("ETag", tag))
                if self.headers.get("If-None-Match") == tag:
                    status, data = 304, b""
            if len(data) > 2000 and not kind.startswith("font/") and "gzip" in self.headers.get("Accept-Encoding", ""):
                data = gzip.compress(data, 5)
                headers.append(("Content-Encoding", "gzip"))
            self.send_response(status)
            for name, value in headers:
                self.send_header(name, value)
            self.send_header("Content-Type", kind if kind.startswith("font/") else kind + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "private, no-cache")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:")
            self.end_headers()
            self.wfile.write(data)

        def signed_in(self):
            found = re.search(r"(?:^|;\s*)sankalan=([\w.]+)", self.headers.get("Cookie", ""))
            return app.signed_in(found.group(1) if found else "")

        def cookie(self, value, seconds):
            secure = "; Secure" if self.headers.get("X-Forwarded-Proto") == "https" else ""
            return [("Set-Cookie", f"sankalan={value}; Path=/; Max-Age={seconds}; HttpOnly; SameSite=Lax{secure}")]

        def sign_in(self, data):
            given = data.get("password") if isinstance(data, dict) else None
            if not isinstance(given, str) or not hmac.compare_digest(given.encode(), app.password.encode()):
                time.sleep(1)  # slows down guessing
                return self.reply(403, {"error": "That password is not right"})
            seconds = SIGN_IN_DAYS * 86400
            self.reply(200, {"ok": True}, headers=self.cookie(app.token(int(time.time()) + seconds), seconds))

        def host_ok(self):
            """Stops other websites from reaching the app through the visitor's browser."""
            name = re.sub(r":\d+$", "", self.headers.get("Host", "")).lower()
            if name in allowed:
                return True
            self.reply(403, {"error": "This address is not allowed. Start the app with --allow-host."})
            return False

        def do_GET(self):
            path = urlsplit(self.path).path
            if path == "/healthz":  # the hosting service asks this to see that the app is alive
                return self.reply(200, {"ok": True})
            if not self.host_ok():
                return
            if path not in OPEN_FILES and not self.signed_in():
                if path == "/":
                    return self.reply(200, (WEB / "login.html").read_bytes(), "text/html")
                return self.reply(401, {"error": "Sign in first"})
            if path == "/api/view":
                self.reply(200, app.view())
            elif path in FILES:
                name, kind = FILES[path]
                self.reply(200, (WEB / name).read_bytes(), kind)
            else:
                self.reply(404, {"error": "Not found"})

        def do_POST(self):
            if not self.host_ok():
                return
            origin = self.headers.get("Origin")
            try:
                same_site = not origin or urlsplit(origin).netloc.lower() == self.headers.get("Host", "").lower()
            except ValueError:  # not an address at all
                same_site = False
            if not same_site:
                return self.reply(403, {"error": "Request came from another website"})
            if self.headers.get_content_type() != "application/json":
                return self.reply(415, {"error": "Send JSON"})
            try:
                size = int(self.headers.get("Content-Length", 0))
                if not 0 <= size <= 500_000:
                    return self.reply(413, {"error": "Too large"})
                data = json.loads(self.rfile.read(size) or b"{}")
            except ValueError:
                return self.reply(400, {"error": "Not valid JSON"})
            path = urlsplit(self.path).path
            if path == "/api/login":
                self.sign_in(data)
            elif not self.signed_in():
                self.reply(401, {"error": "Sign in first"})
            elif path == "/api/logout":
                self.reply(200, {"ok": True}, headers=self.cookie("", 0))
            elif path == "/api/refresh":
                app.wake.set()
                self.reply(202, {"ok": True})
            elif path == "/api/settings":
                try:
                    settings = clean_settings(data)
                except BadSettings as err:
                    return self.reply(400, {"error": str(err)})
                app.store.set("settings", settings)
                app.store.forget_sources_except([s["id"] for s in settings["sources"]])
                app.wake.set()
                self.reply(200, {"ok": True})
            elif path == "/api/choose":
                if not isinstance(data, dict) or data.get("choice") not in ("publish", "hide", None) \
                        or type(data.get("id")) is not int or not 0 < data["id"] < 2**63:
                    return self.reply(400, {"error": "Unknown choice"})
                done = app.store.choose(data["id"], data.get("choice"))
                self.reply(200 if done else 404, {"ok": done})
            else:
                self.reply(404, {"error": "Not found"})

    return ThreadingHTTPServer((host, port), Handler)
