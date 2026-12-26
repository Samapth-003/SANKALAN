"""Find the stories that a page lists, from how its links repeat."""

import re
from collections.abc import Callable
from dataclasses import dataclass
from itertools import islice
from urllib.parse import urlsplit

from . import dates, urls
from .candidates import Candidate, candidate
from .document import Document, Element, Place, clean, hidden, tag, visible_text
from .models import Method

MAX_LINKS = 5_000
_HEADINGS = ("h1", "h2", "h3", "h4", "h5", "h6")
_NEVER = frozenset({"nav", "footer"})
_CHROME = re.compile(
    r"(?:^|[-_\s])(?:nav|navigation|menu|footer|contentinfo|banner|breadcrumbs?|social|share|cookie\w*|pagination|pager|"
    r"skip|lang(?:uage)?s?)(?:$|[-_\s])",
    re.IGNORECASE,
)
# An address that ends in a number or in several words is more likely a story than a section.
_HOME = re.compile(r"/?(?:(?:index|default|home)(?:\.\w+)?)?/?", re.IGNORECASE)
_STORY_PATH = re.compile(r"\d{2,}|\w+-\w+-\w+")
_ENTRY = ("li", "article", "tr", "dd")


@dataclass
class _Link:
    element: Element
    text_from: Element
    url: str
    title: str
    in_heading: bool
    signature: str


def _signature(element: Element) -> str:
    """The way from the page to the link, by element names and first class, without counters."""
    path = []
    for node in islice((element, *element.iterancestors()), 7):
        name = tag(node)
        if name in ("body", "html"):
            break
        style = re.sub(r"\d+", "", ((node.get("class") or "").split() or [""])[0])
        path.append(f"{name}.{style}" if style else name)
    return ">".join(path)


def _links(document: Document) -> list[_Link]:
    found = []
    for element in islice(document.root.iter("a"), MAX_LINKS):
        address = urls.join(document.base, element.get("href") or "") if element.get("href") else None
        if not address or not urls.same_site(address, document.url) or address == urls.canonical(document.url):
            continue
        if _HOME.fullmatch(urlsplit(address).path):
            continue
        above = list(element.iterancestors())
        if hidden(element) or any(
            tag(a) in _NEVER or hidden(a) or (tag(a) not in ("body", "html") and _CHROME.search(_label(a)))
            for a in above
        ):
            continue
        inner = next((h for h in element.iter(*_HEADINGS)), None)
        outer = any(tag(a) in _HEADINGS for a in above[:4])
        source = inner if inner is not None else element
        if not outer and inner is None and len(visible_text(element).split()) < 4:
            beside = _heading_beside(element)  # for an image, or "Read more"
            source = element if beside is None else beside
        title = visible_text(source)
        if title:
            found.append(_Link(element, source, address, title, outer or tag(source) in _HEADINGS, _signature(element)))
    return found


def _heading_beside(link: Element) -> Element | None:
    """The one heading in the block around a link, when that block leads to no other page."""
    for node in islice(link.iterancestors(), 4):
        if tag(node) in ("body", "html", "main", "section") or len({a.get("href") for a in node.iter("a")}) > 1:
            return None
        headings = list(islice(node.iter("h2", "h3", "h4", "h5"), 2))
        if headings:
            return headings[0] if len(headings) == 1 else None
    return None


def _label(element: Element) -> str:
    return f"{element.get('class') or ''} {element.get('id') or ''} {element.get('role') or ''}"


def _score(document: Document, group: list[_Link]) -> float:
    """How much a group of alike links looks like headlines, from 0 to 1."""
    titles = [link.title for link in group]
    words = sorted(len(t.split()) if t.isascii() else max(len(t.split()), len(t) // 6) for t in titles)
    median = words[len(words) // 2]
    alone = len(group) == 1 and not group[0].in_heading
    if alone or median < 4 or len(set(titles)) < 0.6 * len(titles):
        return 0.0
    addresses = {link.url for link in group}

    def share(test: Callable[[_Link], object]) -> float:
        return sum(bool(test(link)) for link in group) / len(group)

    return (
        0.4 * min(median, 8) / 8
        + 0.25 * share(lambda link: link.in_heading)
        + 0.2 * share(lambda link: (e := _entry(document, link, addresses)) is not None and _date(document, e))
        + 0.1 * share(lambda link: _STORY_PATH.search(urlsplit(link.url).path))
        + 0.05 * min(len(group), 5) / 5
    )


def story_links(document: Document, threshold: float = 0.4) -> list[_Link]:
    """The best link for each story, in the order of the page."""
    links = _links(document)
    groups: dict[str, list[_Link]] = {}
    for link in links:
        groups.setdefault(link.signature, []).append(link)
    scores = {name: _score(document, group) for name, group in groups.items()}
    best: dict[str, _Link] = {}
    for link in links:
        if scores[link.signature] < threshold or not _is_title(link):
            continue
        known = best.get(link.url)
        if known is None or (link.in_heading, len(link.title)) > (known.in_heading, len(known.title)):
            best[link.url] = link
    return [link for link in links if best.get(link.url) is link]


def stories(document: Document) -> list[list[Candidate]]:
    """The candidates for each story that the page lists."""
    found = story_links(document)
    addresses = {link.url for link in found}
    return [_record(document, link, addresses) for link in found]


def _is_title(link: _Link) -> bool:
    words = len(link.title.split())
    return words >= 3 or (not link.title.isascii() and len(link.title) >= 12)


def _record(document: Document, link: _Link, stories_: set[str]) -> list[Candidate]:
    found = [
        candidate(document, "title", Method.REPEATED_LINKS, "text", Place(document.xpath(link.text_from))),
        candidate(document, "url", Method.REPEATED_LINKS, "url", Place(document.xpath(link.element), "href")),
    ]
    entry = _entry(document, link, stories_)
    if entry is not None:
        found += [_date(document, entry) or _date_above(document, entry), _summary(document, entry, link)]
    return [c for c in found if c]


def _entry(document: Document, link: _Link, stories_: set[str]) -> Element | None:
    """The largest element around a link that holds no other story."""
    best = None
    for node in islice((link.element, *link.element.iterancestors()), 9):
        if tag(node) in ("body", "html", "main"):
            break
        others = {urls.join(document.base, a.get("href") or "") for a in islice(node.iter("a"), 60)}
        if (others & stories_) - {link.url}:
            break
        best = node
        if tag(node) in _ENTRY:
            break
    return best


def _date(document: Document, entry: Element) -> Candidate | None:
    for element in entry.iter("time"):
        attribute = "datetime" if element.get("datetime") else None
        made = candidate(
            document, "published", Method.REPEATED_LINKS, "date", Place(document.xpath(element), attribute)
        )
        if made:
            return made
    for element in entry.iter():
        if tag(element) and len(element) <= 1 and tag(element) not in ("a", "script", "style"):
            text = clean("".join(element.itertext()))
            if len(text) <= 60 and dates.parse(text):
                return candidate(document, "published", Method.REPEATED_LINKS, "date", Place(document.xpath(element)))
    return None


def _date_above(document: Document, entry: Element) -> Candidate | None:
    """The date heading that a group of stories stands under."""
    for node in islice((entry, *entry.iterancestors()), 4):
        for above in islice(node.itersiblings(preceding=True), 60):
            if tag(above) in (*_HEADINGS, "dt"):
                return candidate(document, "published", Method.REPEATED_LINKS, "date", Place(document.xpath(above)))
    return None


def _summary(document: Document, entry: Element, link: _Link) -> Candidate | None:
    for element in entry.iter("p"):
        text = visible_text(element)
        if len(text) >= 40 and text != link.title and not dates.parse(text):
            return candidate(document, "summary", Method.REPEATED_LINKS, "text", Place(document.xpath(element)))
    return None
