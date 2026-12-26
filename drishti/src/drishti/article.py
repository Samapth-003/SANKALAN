"""Read one article, announcement or record page. No rule here names a website."""

import re
from collections import Counter
from collections.abc import Iterator
from itertools import islice
from typing import Any
from urllib.parse import parse_qsl, urlsplit

from . import dates, listing, urls
from .candidates import LIMITS, Candidate, candidate
from .document import Document, Element, Place, clean, hidden, tag, visible_text
from .models import Method

_ARTICLE_TYPES = {
    "article", "newsarticle", "reportagenewsarticle", "analysisnewsarticle", "opinionnewsarticle", "blogposting",
    "liveblogposting", "report", "techarticle", "scholarlyarticle", "claimreview", "advertisercontentarticle",
    "backgroundnewsarticle", "reviewnewsarticle", "socialmediaposting", "pressrelease",
}  # fmt: skip
_JSON_FIELDS = (
    ("title", "headline", "text"),
    ("title", "name", "text"),
    ("published", "datePublished", "date"),
    ("author", "author", "names"),
    ("summary", "description", "markup_text"),
    ("body", "articleBody", "paragraphs"),
)
_META = {
    "title": ("og:title", "twitter:title", "dc.title", "citation_title"),
    "published": (
        "article:published_time", "og:article:published_time", "datepublished", "publishdate", "pubdate",
        "dc.date.issued", "dcterms.issued", "dcterms.created", "dc.date", "citation_publication_date", "date",
        "parsely-pub-date", "sailthru.date",
    ),
    "author": ("author", "article:author", "dc.creator", "parsely-author", "byl"),
    "summary": ("og:description", "description", "twitter:description", "dc.description"),
}  # fmt: skip
_ASIDE = frozenset({"nav", "aside", "footer"})
_UPDATED = re.compile(r"updat|modif|chang|expir|event", re.IGNORECASE)
_DATE_NAME = re.compile(
    r"(?:^|[-_\s])(?:date|time|published?|pub|posted|timestamp|dateline)(?:$|[-_\s\d])", re.IGNORECASE
)
_TITLE_NAME = re.compile(r"(?:head(?:line|ing|er)?|(?<!sub)title)(?:$|[-_\s\d])", re.IGNORECASE)
_BYLINE = re.compile(r"(?:^|[-_\s])(?:byline|author(?:[-_]?name)?|writer)(?:$|[-_\s\d])", re.IGNORECASE)
_MAX_NODES = 20_000
_CLEAR_HEADING = 0.8
_SIDE_NAME = re.compile(
    r"(?:^|[-_\s])(?:sidebar|related|recommended|trending|most-?(?:read|popular)|comments?|newsletter)(?:$|[-_\s])",
    re.IGNORECASE,
)


def candidates(document: Document) -> list[Candidate]:
    found: list[Candidate | None] = [
        *_json_ld(document),
        *_headings(document),
        *_meta(document),
        *_page(document),
    ]
    return [c for c in found if c]


def is_article(document: Document) -> bool:
    """Whether this looks like one story and not a page that lists many."""
    if _article_nodes(document):
        return True
    if any(_content(m) == "article" for m in document.root.iter("meta") if _key(m) == "og:type"):
        return True
    if not has_story(document, 600):
        return False
    container = body_container(document)
    inside = sum(container in list(link.element.iterancestors()) for link in listing.story_links(document))
    return inside < 3  # a list of stories with summaries has as much text as an article


def has_story(document: Document, length: int = 40) -> bool:
    """A main heading with running text that is mostly not links."""
    container = body_container(document)
    if container is None or main_heading(document) is None:
        return False
    text, links = _weights(container)
    return text >= length and links / text < 0.3


# -- JSON-LD ------------------------------------------------------------------------------------------------


def _article_nodes(document: Document) -> list[tuple[str, str, dict[str, Any]]]:
    """Article objects in JSON-LD as (script xpath, pointer, object). Lists of other stories are not entered."""
    found = []
    for xpath, block in document.json_ld:
        queue: list[tuple[str, Any]] = [("", block)]
        while queue:
            pointer, value = queue.pop(0)
            if isinstance(value, list):
                queue += [(f"{pointer}/{i}", v) for i, v in enumerate(value[:50])]
            elif isinstance(value, dict):
                kinds = value.get("@type")
                kinds = kinds if isinstance(kinds, list) else [kinds]
                if any(str(k).rsplit("/", 1)[-1].lower() in _ARTICLE_TYPES for k in kinds):
                    found.append((xpath, pointer, value))
                else:
                    queue += [(f"{pointer}/{k}", value[k]) for k in ("@graph", "mainEntity") if k in value]
    return found


def _json_ld(document: Document) -> Iterator[Candidate | None]:
    nodes = _article_nodes(document)
    if len(nodes) > 3:
        return  # a list of stories, so none of them is known to be this page
    for xpath, pointer, value in nodes:
        for field, key, transform in _JSON_FIELDS:
            if key in value:
                place = Place(xpath, json_pointer=f"{pointer}/{key}")
                yield candidate(document, field, Method.JSON_LD, transform, place)


# -- meta elements ------------------------------------------------------------------------------------------


def _key(meta: Element) -> str:
    return (meta.get("property") or meta.get("name") or meta.get("itemprop") or "").strip().lower()


def _content(meta: Element) -> str:
    return (meta.get("content") or "").strip().lower()


def _meta(document: Document) -> Iterator[Candidate | None]:
    known: dict[str, Element] = {}
    for meta in document.root.iter("meta"):
        if meta.get("content"):
            known.setdefault(_key(meta), meta)
    for field, keys in _META.items():
        transform = "date" if field == "published" else "markup_text" if field == "summary" else "text"
        for key in keys:
            if key in known and not (field == "author" and "://" in known[key].get("content")):
                yield candidate(document, field, Method.META, transform, Place(document.xpath(known[key]), "content"))
    for link in document.root.iter("link"):
        if (link.get("rel") or "").lower() == "canonical" and link.get("href"):
            yield candidate(document, "url", Method.META, "url", Place(document.xpath(link), "href"))
            break


# -- the visible page ---------------------------------------------------------------------------------------


def _outside(element: Element, names: frozenset[str] = _ASIDE) -> bool:
    if hidden(element):
        return True
    return any(
        tag(a) in names or hidden(a) or (tag(a) not in ("body", "html") and _SIDE_NAME.search(_name(a)))
        for a in element.iterancestors()
    )


def main_heading(document: Document) -> Element | None:
    return _ranked_heading(document)[0]


def _ranked_heading(document: Document) -> tuple[Element | None, float]:
    """The heading of the story and how well it fits, from its element, class and the page's own title.

    An h1 is not enough: on some pages it names the website or the section.
    """
    stated = [visible_text(t) for t in islice(document.root.iter("title"), 1)]
    stated += [m.get("content") or "" for m in document.root.iter("meta") if _key(m) == "og:title"]
    titles = [_plain(t) for t in stated]
    found: list[tuple[Element, str]] = []
    for element in document.root.iter("h1", "h2", "h3", "td", "th", "div", "p", "span"):
        heading = tag(element) in ("h1", "h2", "h3")
        if not heading and (not _TITLE_NAME.search(_name(element)) or len(element) > 3):
            continue
        text = visible_text(element)
        if not any(c.isalnum() for c in text) or len(text) > LIMITS["title"] or dates.parse(text) or _outside(element):
            continue
        if heading or (len(text.split()) >= 3 and next(element.iterdescendants("a", "p", "div", "h4"), None) is None):
            found.append((element, text))
    alike = Counter((tag(e), e.get("class")) for e, _ in found)
    best, best_score = None, float("-inf")
    for element, text in found:
        words = len(text.split())
        score = {"h1": 2.0, "h2": 0.5, "h3": 0.3}.get(tag(element), 0.0)
        score += 1.0 if _TITLE_NAME.search(_name(element)) and tag(element) != "h1" else 0.0
        if any(_plain(text) in t for t in titles):
            score += 3.0 if words >= 3 else 0.4
        if words < 3 and text.isascii():
            score -= 1.5  # "Press Release", "Markets"
        if alike[tag(element), element.get("class")] > 2:
            score -= 2.0
        if score > best_score:
            best, best_score = element, score
    return best, best_score


def _headings(document: Document) -> Iterator[Candidate | None]:
    heading, score = _ranked_heading(document)
    if heading is not None and score >= _CLEAR_HEADING:
        yield _heading(document, heading)


def _heading(document: Document, heading: Element) -> Candidate | None:
    method = Method.SEMANTIC_HTML if tag(heading) == "h1" else Method.LAYOUT
    return candidate(document, "title", method, "text", Place(document.xpath(heading)))


def _page(document: Document) -> Iterator[Candidate | None]:
    for element in document.root.iter("title"):
        yield candidate(document, "title", Method.PAGE_TITLE, "text", Place(document.xpath(element)))
        break
    heading, score = _ranked_heading(document)
    if heading is not None and score < _CLEAR_HEADING:
        yield _heading(document, heading)
    yield from _visible_dates(document)
    yield from _byline(document)
    container = body_container(document)
    if container is not None:
        yield candidate(document, "body", Method.LAYOUT, "paragraphs", Place(document.xpath(container)))


def _name(element: Element) -> str:
    return f"{element.get('class') or ''} {element.get('id') or ''} {element.get('itemprop') or ''}"


def _visible_dates(document: Document) -> Iterator[Candidate | None]:
    """Dates beside the main heading: time elements first, then short texts that are only a date."""
    heading = main_heading(document)
    if heading is None:
        return
    elements = list(document.root.iter())
    at = elements.index(heading)
    timed: list[tuple[int, Element, str | None]] = []
    written: list[tuple[tuple[bool, int], Element]] = []
    first = max(0, at - 60)
    for position, element in enumerate(elements[first : at + 201], start=first):
        distance = position - at
        if not tag(element) or _UPDATED.search(_name(element)):
            continue
        parent = element.getparent()
        if parent is not None and _UPDATED.search(_name(parent)):
            continue
        cost = distance if distance > 0 else 40 - distance  # below the heading is the usual place
        if tag(element) == "time":
            before = clean((parent.text or "") if parent is not None else "")
            if not _outside(element) and not _UPDATED.search(before):
                timed.append((cost, element, "datetime" if element.get("datetime") else None))
        elif len(element) <= 3 and tag(element) not in ("script", "style", "option", "a"):
            text = clean("".join(element.itertext()))
            if len(text) <= 80 and dates.parse(text) and not _outside(element):
                named = bool(_DATE_NAME.search(_name(element)) or re.match(r"(?:date|published|posted)\b", text, re.I))
                if named or 0 < distance <= 60:
                    written.append(((not named, cost), element))
    for _, element, attribute in sorted(timed, key=lambda t: t[0])[:1]:
        yield candidate(document, "published", Method.SEMANTIC_HTML, "date", Place(document.xpath(element), attribute))
    for _, element in sorted(written, key=lambda t: t[0])[:1]:
        yield candidate(document, "published", Method.LAYOUT, "date", Place(document.xpath(element)))


def _byline(document: Document) -> Iterator[Candidate | None]:
    for element in document.root.iter():
        marked = (element.get("rel") == "author" or _BYLINE.search(_name(element))) if tag(element) else False
        if marked and tag(element) != "meta" and not _outside(element):
            text = visible_text(element)
            if 3 <= len(text) <= 80 and not re.search(r"\d", text):
                yield candidate(document, "author", Method.SEMANTIC_HTML, "byline", Place(document.xpath(element)))
                return


def embedded_pdf(document: Document) -> str | None:
    """The PDF that a page shows inside itself, which some offices use in place of text."""
    for element in document.root.iter("iframe", "embed", "object"):
        source = element.get("src") or element.get("data") or ""
        address = urls.join(document.base, source)
        if not address:
            continue
        parts = urlsplit(address)
        if parts.path.lower().endswith(".pdf"):
            return address
        for _, value in parse_qsl(parts.query):  # a viewer that is told which file to show
            if value.lower().split("?")[0].endswith(".pdf"):
                return urls.join(address, value)
    return None


def _weights(container: Element) -> tuple[int, int]:
    """Characters in paragraphs, and how many of them are link text."""
    text = links = 0
    for paragraph in container.iter("p"):
        if _outside(paragraph, _ASIDE | {"figure"}):
            continue
        text += len(visible_text(paragraph))
        links += sum(len(visible_text(a)) for a in paragraph.iter("a"))
    return text, links


def body_container(document: Document) -> Element | None:
    """The element whose own paragraphs hold most of the page's text, by text density.

    Each paragraph gives its length to its parent and half of it to its grandparent, less its link text.
    """
    scores: dict[Element, float] = {}
    for number, paragraph in enumerate(document.root.iter("p")):
        if number > _MAX_NODES:
            break
        if _outside(paragraph, _ASIDE | {"figure"}):
            continue
        size = len(visible_text(paragraph)) - 2 * sum(len(visible_text(a)) for a in paragraph.iter("a"))
        if size < 25:
            continue
        parent = paragraph.getparent()
        for element, share in ((parent, 1.0), (parent.getparent() if parent is not None else None, 0.5)):
            if element is not None and tag(element) not in ("html", ""):
                scores[element] = scores.get(element, 0) + size * share
    if not scores:
        return None
    best = max(scores, key=lambda e: scores[e])
    for above in best.iterancestors("article"):
        # Paragraphs split over several blocks of one article belong together.
        if above not in scores or scores[above] < scores[best]:
            total, _ = _weights(above)
            if total > 1.3 * scores[best]:
                return above
        break
    return best


# -- labelled values ----------------------------------------------------------------------------------------


def labelled(document: Document, field: str) -> Candidate | None:
    """A value beside its own label: a definition list, a two-cell table row, or "Label: value" pairs."""
    wanted = _plain(field)
    hits: list[Element] = []
    for element in document.root.iter("dt", "th", "td", "strong", "b", "span", "label", "div"):
        if len(element) > 2 or _outside(element, frozenset({"nav"})):
            continue
        text = clean("".join(element.itertext()))
        if len(text) > len(field) + 12 or _plain(text) != wanted:
            continue
        value = element.getnext()
        while value is not None and not tag(value):
            value = value.getnext()
        if tag(element) in ("th", "td") and (len(element.getparent()) != 2 or tag(element.getparent()) != "tr"):
            continue  # in a wider table the next cell is not clearly this label's value
        tail = clean(element.tail or "").strip(":–- ")
        if value is not None and not tail and tag(value) not in ("dt", "script", "style") and visible_text(value):
            hits.append(value)
    values = {visible_text(h) for h in hits}
    if len(values) != 1:
        return None  # absent, or stated more than once with different values
    return candidate(document, field, Method.LABEL, "text", Place(document.xpath(hits[0])))


def _plain(text: str) -> str:
    return re.sub(r"\W+", " ", text).strip().casefold()
