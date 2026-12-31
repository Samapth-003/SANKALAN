"""Reads a news feed (RSS or Atom) from its address and returns plain, cleaned stories. Needs only Python.

    from feed_reader import read
    for story in read("https://www.altnews.in/feed/"):
        print(story["time"], story["title"], story["url"])
"""
import html
import re
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin, urlsplit

MAX_BYTES = 20_000_000
# Characters that cannot be seen. They can turn the order of letters around, split a word, or hide instructions for AI
# programs. The two joiners stay beside Indian and Arabic letters, which need them.
HIDDEN = re.compile("[\x00-\x08\x0e-\x1f\x7f-\x84\x86-\x9f\xad\u061c\u180e\u200b\u200e\u200f\u202a-\u202e\u2060-\u206f\ufeff\U000e0000-\U000e007f]|(?<![\u0600-\u0dff])[\u200c\u200d]")


class _SecureRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.lower().startswith("https://"):
            raise ValueError("redirected to an address without encryption")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_OPENER = urllib.request.build_opener(_SecureRedirects)


def fetch(url, tries=2, agent="Mozilla/5.0 (compatible; FeedReader/1.0)"):
    """The bytes at an https address. Tries again once, and refuses an answer over 20 MB."""
    if not url.lower().startswith("https://"):
        raise ValueError("only addresses with https are read")
    request = urllib.request.Request(url, headers={"Accept": "*/*", "User-Agent": agent})
    for n in range(tries):
        try:
            with _OPENER.open(request, timeout=30) as reply:
                body = reply.read(MAX_BYTES + 1)
            if len(body) > MAX_BYTES:
                raise ValueError("the answer is too large")
            return body
        except OSError:
            if n == tries - 1:
                raise
            time.sleep(2)


def clean(text, length=400):
    """Text without HTML and hidden characters, cut at the end of a sentence where possible."""
    text = html.unescape(re.sub(r"<[^>]+>", " ", html.unescape(text or "")))
    text = re.sub(r"\s+", " ", HIDDEN.sub("", text)).strip()
    if len(text) <= length:
        return text
    cut = text[:length]
    end = max(cut.rfind(". "), cut.rfind("? "))
    return cut[:end + 1] if end > length * .4 else cut.rsplit(" ", 1)[0] + "…"


def when(text, zone=timezone.utc):
    """A date in the forms that feeds use, or None. zone: for dates that do not name their own."""
    text = (text or "").strip()
    for read_date in (datetime.fromisoformat, parsedate_to_datetime, lambda t: datetime.strptime(t, "%d %b, %Y %z"),
                      lambda t: datetime.strptime(t, "%d-%b-%Y %H:%M:%S")):
        try:
            found = read_date(text)
            return found if found.tzinfo else found.replace(tzinfo=zone)
        except (ValueError, TypeError, IndexError):
            pass
    return None


def parse(body, address="", zone=timezone.utc):
    """The stories in the bytes of a feed: title, url, text, and time (ISO, or None when the feed gives none)."""
    if b"<!ENTITY" in body.replace(b"\0", b""):  # no real feed defines any, and a small file can use them to fill the memory
        raise ValueError("the feed defines entities")
    name = lambda element: element.tag.rsplit("}", 1)[-1]
    stories = []
    for item in ET.fromstring(body.strip()).iter():
        if name(item) not in ("item", "entry"):
            continue
        parts = {}
        for child in item:
            if name(child) == "link" and child.get("href"):
                if child.get("rel", "alternate") == "alternate":
                    parts.setdefault("link", child.get("href"))
            else:
                parts.setdefault(name(child), "".join(child.itertext()))
        title, url = clean(parts.get("title")), urljoin(address, (parts.get("link") or "").strip())
        if not title or urlsplit(url).scheme not in ("http", "https"):
            continue
        text = clean(parts.get("description") or parts.get("summary") or parts.get("content"))
        date = when(parts.get("pubDate") or parts.get("published") or parts.get("date") or parts.get("updated"), zone)
        stories.append({"title": title, "url": url, "text": "" if text == title else text,
                        "time": date.isoformat() if date else None})
    return stories


def read(address, zone=timezone.utc):
    return parse(fetch(address), address, zone)


if __name__ == "__main__":
    import json
    import sys
    if len(sys.argv) != 2:
        sys.exit("Use: python feed_reader.py ADDRESS")
    print(json.dumps(read(sys.argv[1]), ensure_ascii=False, indent=1))
