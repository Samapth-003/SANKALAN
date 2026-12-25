"""Download pages safely: web addresses only, public hosts only, limited size."""
import http.client
import ipaddress
import os
import socket
import urllib.error
import urllib.request
import urllib.robotparser
from urllib.parse import quote, urlsplit

USER_AGENT = "Mozilla/5.0 (compatible; SankalanNewsReader/2.0)"
MAX_BYTES = 5_000_000
TIMEOUT = 15


class FetchError(Exception):
    pass


def check_url(url, allow_private=None):
    """Refuse anything that is not a public http(s) address."""
    if allow_private is None:
        allow_private = os.environ.get("SANKALAN_ALLOW_PRIVATE") == "1"
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise FetchError("The address must start with http:// or https://")
    if allow_private:
        return
    try:
        found = socket.getaddrinfo(parts.hostname, None)
    except (OSError, UnicodeError):
        return  # unknown here; a proxy may still resolve it, and the download reports it if not
    for entry in found:
        if not ipaddress.ip_address(entry[4][0].split("%")[0]).is_global:
            raise FetchError("The address points inside a private network")


class _CheckedRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url):
    """Return (final_url, body_bytes, content_type)."""
    check_url(url)
    request = urllib.request.Request(quote(url, safe="%/:=&?~#+!$,;'@()*[]"), headers={
        "User-Agent": USER_AGENT,
        "Accept": "application/rss+xml, application/atom+xml, text/html;q=0.9, */*;q=0.5",
    })
    try:
        with urllib.request.build_opener(_CheckedRedirects).open(request, timeout=TIMEOUT) as reply:
            body = reply.read(MAX_BYTES + 1)
            if len(body) > MAX_BYTES:
                raise FetchError("The page is too large")
            return reply.geturl(), body, reply.headers.get("Content-Type", "")
    except urllib.error.HTTPError as err:
        raise FetchError(f"The website answered with error {err.code}") from err
    except (OSError, ValueError, http.client.HTTPException) as err:
        raise FetchError(f"Could not reach the website ({getattr(err, 'reason', err)})") from err


def robots_allow(url, cache):
    """Ask the site's robots.txt whether its pages may be read by a program."""
    parts = urlsplit(url)
    root = f"{parts.scheme}://{parts.netloc}"
    if root not in cache:
        rules = urllib.robotparser.RobotFileParser()
        try:
            rules.parse(fetch(root + "/robots.txt")[1].decode("utf-8", "replace").splitlines())
        except FetchError:
            rules.parse([])  # no readable robots.txt means no stated limits
        cache[root] = rules
    return cache[root].can_fetch("SankalanNewsReader", url)
