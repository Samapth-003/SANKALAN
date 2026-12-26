"""Read RSS 0.9x/1.0/2.0 and Atom."""

import re

from . import urls
from .candidates import Candidate, candidate
from .document import Document, Element, Place, tag
from .models import Method

_SOURCES = {
    # Field: the element names that hold it, best first.
    "title": ("title",),
    "summary": ("description", "summary", "encoded", "content"),
    "published": ("pubdate", "published", "date", "issued"),
    "author": ("creator", "author"),
    "body": ("encoded", "content"),
}
_TRANSFORM = {"title": "markup_text", "summary": "markup_text", "body": "markup_text", "published": "date"}


# A feed often gives only the start of a text. That is a summary, and not the article.
_CUT = re.compile(r"^.{0,300}$|(?:\[?(?:…|\.\.\.)\]?|read more\W*)$", re.IGNORECASE)


def items(document: Document) -> list[list[Candidate]]:
    """The candidates for each entry that has a title or a link. Atom's "updated" is not a publication date."""
    records = []
    for node in document.root.iter():
        if tag(node) in ("item", "entry"):
            found = _entry(document, node)
            if any(c.field in ("title", "url") for c in found):
                records.append(found)
    return records


def _entry(document: Document, node: Element) -> list[Candidate]:
    children: dict[str, Element] = {}
    links: list[tuple[int, Element]] = []
    for child in node:
        name = tag(child)
        if name == "link":
            relation = child.get("rel", "alternate")
            if relation == "alternate":
                links.append((0, child))
        elif name == "guid" and child.get("isPermaLink", "true").lower() == "true":
            links.append((1, child))
        elif name and (name not in children) and not _media(child):
            children[name] = child
    found: list[Candidate | None] = []
    for _, link in sorted(links, key=lambda pair: pair[0]):
        attribute = "href" if link.get("href") else None
        found.append(_make(document, "url", link, "url", attribute))
    for field, names in _SOURCES.items():
        for name in names:
            if name in children:
                node_ = children[name]
                if name == "author" and len(node_):  # Atom: <author><name>…</name></author>
                    node_ = next((n for n in node_ if tag(n) == "name"), node_)
                found.append(_make(document, field, node_, _TRANSFORM.get(field, "text")))
    return [c for c in found if c and not (c.field == "body" and _CUT.search(c.value))]


def _media(element: Element) -> bool:
    return "search.yahoo.com/mrss" in str(element.tag) or "itunes" in str(element.tag)


def _make(
    document: Document, field: str, element: Element, transform: str, attribute: str | None = None
) -> Candidate | None:
    return candidate(document, field, Method.FEED, transform, Place(document.xpath(element), attribute))


def discover(document: Document) -> list[str]:
    """Feeds that a web page announces, without comment feeds and feeds of other websites."""
    found = []
    for link in document.root.iter("link"):
        kind, title = (link.get("type") or "").lower(), (link.get("title") or "").lower()
        if "alternate" in (link.get("rel") or "").lower() and ("rss" in kind or "atom" in kind):
            address = urls.join(document.base, link.get("href") or "")
            if (
                address
                and "comment" not in title
                and "/comments/" not in address
                and urls.same_site(address, document.url)
            ):
                found.append(address)
    return list(dict.fromkeys(found))[:3]
