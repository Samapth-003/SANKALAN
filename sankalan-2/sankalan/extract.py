"""Turn a website into a list of news items.

A feed (RSS or Atom) is used when there is one. Otherwise the headlines are read
from the page itself, and each article page is opened for its summary and date.
"""
import json
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit, urlunsplit, parse_qsl, urlencode

from .fetch import FetchError, fetch, robots_allow

MAX_ITEMS = 40          # per website, per refresh, unless its "read" setting says otherwise
MAX_ARTICLE_PAGES = 12  # article pages opened when a website has no feed
SUMMARY_LENGTH = 320
EMPTY_WAIT = 5          # seconds before a list that came empty is asked for again
INDIA = timezone(timedelta(hours=5, minutes=30))
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}


def zone_of(url):
    """Indian websites often leave the time zone out, and mean Indian time."""
    host = urlsplit(url).hostname or ""
    return INDIA if host.endswith((".in", ".bseindia.com", ".nseindia.com")) else timezone.utc


def parse_date(text, zone=timezone.utc):
    """Return an ISO date in UTC, or None. The zone is used when the text names none."""
    text = re.sub(r"\bIST$", "+0530", (text or "").strip())
    if not text:
        return None
    try:
        when = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        try:
            when = parsedate_to_datetime(text)
        except (TypeError, ValueError, IndexError):
            for form in ("%d-%b-%Y %H:%M:%S", "%d %b %Y %H:%M:%S", "%b %d, %Y %H:%M"):
                try:
                    when = datetime.strptime(text, form)
                    break
                except ValueError:
                    pass
            else:
                return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=zone)
    try:
        return when.astimezone(timezone.utc).isoformat(timespec="seconds")
    except OverflowError:
        return None


class _Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip += 1
        self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self.skip:
            self.skip -= 1
        self.parts.append(" ")

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


# Characters that cannot be seen, see HIDDEN in sankalan-2.1/build/collect.py
HIDDEN = re.compile("[\x00-\x08\x0e-\x1f\x7f-\x84\x86-\x9f\xad\u061c\u180e\u200b\u200e\u200f\u202a-\u202e\u2060-\u206f\ufeff\U000e0000-\U000e007f]"
                    "|(?<![\u0600-\u0dff])[\u200c\u200d]")


def plain(text, limit=None):
    """Strip markup and squeeze spaces; cut at a word when a limit is given."""
    reader = _Text()
    reader.feed(text or "")
    reader.close()
    clean = re.sub(r"\s+", " ", HIDDEN.sub("", "".join(reader.parts))).strip()
    clean = re.sub(r" ([.,;:!?])", r"\1", clean)
    if limit and len(clean) > limit:
        clean = clean[:limit].rsplit(" ", 1)[0].rstrip(".,;: ") + "…"
    return clean


def clean_url(url):
    """Drop tracking parts so that the same article always has the same address."""
    parts = urlsplit(url)
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
             if not k.lower().startswith(("utm_", "at_")) and k.lower() not in ("fbclid", "gclid", "ref")]
    return urlunsplit((parts.scheme, parts.netloc.lower(), parts.path, urlencode(query), ""))


def _name(element):
    return element.tag.rsplit("}", 1)[-1].lower() if isinstance(element.tag, str) else ""


def parse_feed(body, base):
    """Read RSS, RDF or Atom. Returns None when the body is not a feed."""
    if b"<!ENTITY" in body[:20000]:
        return None  # no real feed needs this, and it can be used to exhaust memory
    try:
        root = ET.fromstring(body.strip())
    except (ET.ParseError, ValueError, LookupError):
        return None
    if _name(root) not in ("rss", "rdf", "feed"):
        return None
    items = []
    for node in root.iter():
        if _name(node) not in ("item", "entry"):
            continue
        fields, link = {}, ""
        for child in node:
            key = _name(child)
            if key == "link":
                target = child.get("href") or (child.text or "").strip()
                if target and (not link or child.get("rel") == "alternate"):
                    link = target
            elif key not in fields:
                fields[key] = "".join(child.itertext())
        title = plain(fields.get("title"))
        link = urljoin(base, link or (fields.get("guid") or "").strip())
        if not title or urlsplit(link).scheme not in ("http", "https"):
            continue
        summary = next((fields[k] for k in ("description", "summary", "content", "encoded") if fields.get(k)), "")
        date = next((d for d in (parse_date(fields.get(k), zone_of(base)) for k in ("pubdate", "published", "date", "updated")) if d), None)
        summary = plain(summary, SUMMARY_LENGTH)
        items.append({"title": title, "url": clean_url(link), "published": date,
                      "summary": "" if summary == title else summary})  # the Federal Reserve repeats the headline
    return items


def parse_filings(body, base):
    """Read the NSE list of company announcements (JSON). Returns None for anything else."""
    if not body.lstrip().startswith(b"["):
        return None
    try:
        entries = json.loads(body)
    except ValueError:
        return None
    items = []
    for e in entries:
        if not isinstance(e, dict) or not e.get("desc") or not e.get("symbol"):
            continue
        link = urljoin(base, str(e.get("attchmntFile") or ""))
        if link == base or urlsplit(link).scheme not in ("http", "https"):
            continue
        items.append({"title": plain(f"{e.get('sm_name') or e['symbol']}: {e['desc']}"), "url": clean_url(link),
                      "summary": plain(str(e.get("attchmntText") or ""), SUMMARY_LENGTH),
                      "published": parse_date(e.get("exchdisstime") or e.get("an_dt"), INDIA)})
    return items


class _Page(HTMLParser):
    """Collects feed links, headline links and article details from one page."""

    def __init__(self):
        super().__init__()
        self.feeds, self.links, self.meta, self.json_ld = [], [], {}, []
        self.stack = []
        self.link = None
        self.in_json = False

    def handle_starttag(self, tag, attrs):
        a = {k: v or "" for k, v in attrs}
        if tag not in VOID:
            self.stack.append(tag)
        if tag == "link" and "alternate" in a.get("rel", "").lower() and re.search(r"rss|atom", a.get("type", "")):
            self.feeds.append(a.get("href", ""))
        elif tag == "meta":
            key = (a.get("property") or a.get("name") or a.get("itemprop") or "").lower()
            if key:
                self.meta.setdefault(key, a.get("content", ""))
        elif tag == "time" and a.get("datetime"):
            self.meta.setdefault("time", a["datetime"])
        elif tag == "script" and a.get("type") == "application/ld+json":
            self.in_json = True
            self.json_ld.append("")
        elif tag == "a" and a.get("href"):
            self.link = {"href": a["href"], "text": "", "headline": self._in_headline()}
        elif tag in ("h1", "h2", "h3", "h4") and self.link:
            self.link["headline"], self.link["text"] = True, ""

    def _in_headline(self):
        return any(t in ("h1", "h2", "h3", "h4") for t in self.stack) and not any(t in ("nav", "footer") for t in self.stack)

    def handle_endtag(self, tag):
        if tag in self.stack:
            while self.stack.pop() != tag:
                pass
        if tag == "script":
            self.in_json = False
        if tag == "a" and self.link:
            self.links.append(self.link)
            self.link = None

    def handle_data(self, data):
        if self.in_json:
            self.json_ld[-1] += data
        elif self.link:
            self.link["text"] += data


def read_page(body, content_type=""):
    charset = re.search(r"charset=([\w-]+)", content_type) or re.search(rb"charset=[\"']?([\w-]+)", body[:3000])
    name = charset.group(1) if charset else "utf-8"
    name = name.decode() if isinstance(name, bytes) else name
    try:
        text = body.decode(name, "replace")
    except LookupError:
        text = body.decode("utf-8", "replace")
    page = _Page()
    page.feed(text)
    page.close()
    return page


def headline_links(page, base):
    """Links that look like headlines, on the same website."""
    host, seen, found = urlsplit(base).hostname, set(), []
    for link in page.links:
        title, url = plain(link["text"]), clean_url(urljoin(base, link["href"]))
        parts = urlsplit(url)
        if (link["headline"] and len(title) >= 20 and parts.scheme in ("http", "https")
                and parts.hostname == host and parts.path not in ("", "/") and url not in seen):
            seen.add(url)
            found.append({"title": title, "url": url, "summary": "", "published": None})
    return found


def article_details(page, zone=timezone.utc):
    """Summary and date as the article page itself states them."""
    summary = page.meta.get("og:description") or page.meta.get("description") or ""
    date = None
    for key in ("article:published_time", "datepublished", "date", "time"):
        date = date or parse_date(page.meta.get(key), zone)
    for block in page.json_ld:
        try:
            queue = [json.loads(block)]
        except ValueError:
            continue
        while queue and not date:
            value = queue.pop()
            if isinstance(value, list):
                queue += value
            elif isinstance(value, dict):
                if isinstance(value.get("datePublished"), str):
                    date = parse_date(value["datePublished"], zone)
                queue += [v for v in value.values() if isinstance(v, (list, dict))]
    return plain(summary, SUMMARY_LENGTH), date


# Paid releases that news agencies pass on. The agency's own reports start with a place and its name.
PAID = re.compile(r"(?:VMPL|SMPL|PNN|NewsVoir|HT Syndication|Business ?Wire(?: India)?|PRNewswire|GlobeNewswire)\b")


def is_story(item):
    """False for paid releases, and for names such as "Tech Life", which feeds mix in with the news."""
    if PAID.match(item.get("summary") or ""):
        return False
    return not item["title"].isascii() or len(item["title"].split()) > 2


def extract(url, known=frozenset(), limit=MAX_ITEMS):
    """Return the news items found at a feed or website address. Known articles are not opened again."""
    return [item for item in _extract(url, known, limit) if is_story(item)]


def _extract(url, known, limit):
    final, body, kind = fetch(url)
    items = parse_feed(body, final)
    if items is None:
        items = parse_filings(body, final)
    if items is not None:
        if not items:  # the BSE does this now and then
            time.sleep(EMPTY_WAIT)
            _, body, _ = fetch(url)
            items = parse_feed(body, final) or parse_filings(body, final)
        if not items:
            raise FetchError("The website sent an empty list")
        return items[:limit]
    page = read_page(body, kind)
    for address in page.feeds[:3]:
        try:
            feed_url, feed_body, _ = fetch(urljoin(final, address))
        except FetchError:
            continue
        items = parse_feed(feed_body, feed_url)
        if items:
            return items[:limit]
    robots = {}
    if not robots_allow(final, robots):
        raise FetchError("This website asks programs not to read this page")
    items = headline_links(page, final)
    if not items:
        raise FetchError("No news feed or headlines found on this page")
    new = [i for i in items if i["url"] not in known][:MAX_ARTICLE_PAGES]
    for item in new:
        if not robots_allow(item["url"], robots):
            continue
        try:
            _, article, article_kind = fetch(item["url"])
            item["summary"], item["published"] = article_details(
                read_page(article, article_kind), zone_of(item["url"]))
        except FetchError:
            pass  # the headline is still useful without its summary
    return new + [i for i in items if i["url"] in known][:limit]
