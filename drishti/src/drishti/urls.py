"""Address rules: what may be fetched, and how two addresses are compared."""

import ipaddress
import socket
from collections.abc import Callable, Iterable
from urllib.parse import parse_qsl, quote, urlencode, urljoin, urlsplit, urlunsplit

from .config import Settings
from .errors import DrishtiError, FailureCategory

IPAddress = ipaddress.IPv4Address | ipaddress.IPv6Address
Resolver = Callable[[str, int], list[str]]

_DEFAULT_PORT = {"http": 80, "https": 443}
_TRACKING = ("utm_", "at_medium", "at_campaign", "at_custom", "at_bbc")
_TRACKING_EXACT = frozenset({"fbclid", "gclid", "igshid", "mc_cid", "mc_eid"})
_SECRET = ("token", "key", "secret", "password", "passwd", "auth", "signature", "session", "sig")
_NAT64 = ipaddress.ip_network("64:ff9b::/96")


def resolve(host: str, port: int) -> list[str]:
    found = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    addresses = dict.fromkeys(str(entry[4][0]).split("%")[0] for entry in found)
    return sorted(addresses, key=lambda a: ":" in a)  # IPv4 first: many home networks have no IPv6


def is_public(address: str) -> bool:
    """True for an address on the public internet, looking inside IPv6 forms that carry an IPv4 one."""
    ip: IPAddress = ipaddress.ip_address(address)
    if isinstance(ip, ipaddress.IPv6Address):
        inner = ip.ipv4_mapped or ip.sixtofour or (ip.teredo[1] if ip.teredo else None)
        if inner is None and ip in _NAT64:
            inner = ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
        if inner is not None:
            ip = inner
    return ip.is_global and not ip.is_multicast


def normalise(url: str, settings: Settings) -> str:
    """Check an address without touching the network, and return it in the form that is fetched."""
    url = url.strip()
    if any(ord(c) < 32 or ord(c) == 127 for c in url) or "\\" in url:
        raise DrishtiError(FailureCategory.INVALID_URL, "The address contains characters that are not allowed")
    try:
        parts = urlsplit(url)
        port = parts.port
        host = (parts.hostname or "").rstrip(".")
    except ValueError as err:
        raise DrishtiError(FailureCategory.INVALID_URL, "The address cannot be read") from err
    if parts.scheme not in _DEFAULT_PORT or not host:
        raise DrishtiError(FailureCategory.INVALID_URL, "The address must start with http:// or https://")
    if parts.username is not None or parts.password is not None:
        raise DrishtiError(FailureCategory.INVALID_URL, "The address must not contain a user name or password")
    if (port or _DEFAULT_PORT[parts.scheme]) not in settings.allowed_ports:
        raise DrishtiError(FailureCategory.UNSAFE_ADDRESS, f"Port {port} is not allowed")
    if ":" in host:
        host = f"[{host}]"
    elif not host.isascii():
        try:
            host = host.encode("idna").decode()
        except UnicodeError as err:
            raise DrishtiError(FailureCategory.INVALID_URL, "The host name cannot be read") from err
    netloc = host if port in (None, _DEFAULT_PORT[parts.scheme]) else f"{host}:{port}"
    path = quote(parts.path or "/", safe="%/:=&~+!$,;'@()*")
    return urlunsplit((parts.scheme, netloc, path, quote(parts.query, safe="%/:=&?~+!$,;'@()*[]"), ""))


def vetted_addresses(url: str, settings: Settings, resolver: Resolver = resolve) -> list[str]:
    """Resolve the host and return its addresses, refusing the host if any of them is not public.

    The caller connects to one of these, not to the name, so a second lookup cannot change the answer.
    """
    parts = urlsplit(url)
    host = parts.hostname or ""
    try:
        found = resolver(host, parts.port or _DEFAULT_PORT[parts.scheme])
    except (OSError, UnicodeError) as err:
        raise DrishtiError(FailureCategory.NETWORK, f"The host name {host} could not be found") from err
    if not found:
        raise DrishtiError(FailureCategory.NETWORK, f"The host name {host} could not be found")
    if not settings.allow_private_network and not all(is_public(a) for a in found):
        raise DrishtiError(FailureCategory.UNSAFE_ADDRESS, "The address points inside a private network")
    return found


def canonical(url: str) -> str:
    """One form per page: no fragment, no tracking parts, no double slashes in the path."""
    parts = urlsplit(url)
    query = [
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=True)
        if not k.lower().startswith(_TRACKING) and k.lower() not in _TRACKING_EXACT
    ]
    path = parts.path or "/"
    while path.startswith("//"):
        path = path[1:]
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), path, urlencode(query), ""))


def join(base: str, link: str) -> str | None:
    """Make a link absolute; None when it does not lead to a web page."""
    try:
        full = urljoin(base, link.strip())
        parts = urlsplit(full)
        if parts.scheme not in _DEFAULT_PORT or not parts.hostname:
            return None
        return canonical(full)
    except ValueError:
        return None


def same_site(a: str, b: str) -> bool:
    """Same host, or one is a subdomain of the other. "www." is ignored."""
    one, two = ((urlsplit(u).hostname or "").removeprefix("www.") for u in (a, b))
    return bool(one and two) and (one == two or one.endswith("." + two) or two.endswith("." + one))


def redact(url: str) -> str:
    """The address for a log line, with anything that looks like a credential hidden."""
    try:
        parts = urlsplit(url)
        netloc = parts.netloc.rsplit("@", 1)[-1]
        query = _hide(parse_qsl(parts.query, keep_blank_values=True))
        return urlunsplit((parts.scheme, netloc, parts.path, urlencode(query, safe="*"), ""))
    except ValueError:
        return "(unreadable address)"


def _hide(pairs: Iterable[tuple[str, str]]) -> list[tuple[str, str]]:
    return [(k, "***" if any(s in k.lower() for s in _SECRET) else v) for k, v in pairs]
