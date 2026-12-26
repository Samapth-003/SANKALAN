"""A downloaded page as a tree, and the evidence that ties a value to a place in it."""

import hashlib
import html
import json
import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from functools import cached_property
from typing import Any, Literal

from lxml import etree

from . import dates, readers, urls
from .errors import DrishtiError, FailureCategory
from .fetch import Page
from .models import Evidence

Element = Any  # lxml ships no types
Kind = Literal["html", "feed", "json", "csv", "pdf"]
DATA_KINDS = frozenset({"json", "csv", "pdf"})  # their root is plain data, and a place is a JSON pointer

EVIDENCE_LENGTH = 300
_SILENT = frozenset({"script", "style", "noscript", "template", "svg", "iframe", "object", "head"})
_BLOCKS = frozenset(
    [
        "address",
        "article",
        "aside",
        "blockquote",
        "br",
        "dd",
        "div",
        "dl",
        "dt",
        "figcaption",
        "figure",
        "footer",
        "form",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "header",
        "hr",
        "li",
        "main",
        "nav",
        "ol",
        "p",
        "pre",
        "section",
        "table",
        "td",
        "th",
        "tr",
        "ul",
    ]
)
_BODY_SKIP = frozenset({"nav", "aside", "footer", "form", "button", "figure", "select"})
_BESIDE = re.compile(r"(?:^|[-_\s])(?:byline|author|dateline|timestamp|published)(?:$|[-_\s])", re.IGNORECASE)
# Control characters, and marks that reorder text on screen. Joiners stay: Indian scripts need them.
_UNWANTED = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069\ufeff]")


def clean(text: str) -> str:
    return re.sub(r"\s+", " ", _UNWANTED.sub("", text)).strip()


def tag(element: Element) -> str:
    """Lower-case name without namespace; empty for comments and processing instructions."""
    name = element.tag
    return name.rsplit("}", 1)[-1].lower() if isinstance(name, str) else ""


def hidden(element: Element) -> bool:
    """Hidden from visitors by its own markup. Such text can carry instructions meant for programs."""
    if element.get("hidden") is not None or element.get("aria-hidden") == "true":
        return True
    style = (element.get("style") or "").replace(" ", "").lower()
    return "display:none" in style or "visibility:hidden" in style or "font-size:0;" in style + ";"


def _pieces(element: Element, skip: frozenset[str]) -> Iterator[str]:
    stack: list[Any] = [element]
    while stack:
        node = stack.pop()
        if isinstance(node, str):
            yield node
            continue
        name = tag(node)
        if name and name not in skip and (node is element or not hidden(node)):
            gap = " " if name in _BLOCKS else ""
            stack.append(gap)
            for child in reversed(node):
                if child.tail:
                    stack.append(child.tail)
                stack.append(child)
            if node.text:
                stack.append(node.text)
            stack.append(gap)


def visible_text(element: Element, skip: frozenset[str] = _SILENT) -> str:
    return clean("".join(_pieces(element, skip)))


_PLAIN_NAME = re.compile(r"[A-Za-z_][\w-]*")
_PLAIN_PATH = re.compile(r"(?:/(?:(?:[A-Za-z_][\w-]*:)?[A-Za-z_][\w-]*|\*)(?:\[\d+\])?)+")


# -- transforms: the only ways in which a place in a document becomes a value -----------------------------


def _as_text(raw: Any) -> str:
    return raw if isinstance(raw, str) else visible_text(raw)


def _markup(raw: Any) -> str:
    """Feeds put HTML inside their text."""
    source = raw if isinstance(raw, str) else "".join(raw.itertext())
    if "<" not in source and "&" not in source:
        return clean(source)
    try:
        root = etree.fromstring(f"<div>{source}</div>".encode(), etree.HTMLParser(encoding="utf-8"))
    except etree.ParserError:
        return ""
    return "" if root is None else visible_text(root)


def _names(raw: Any) -> str:
    """The author in JSON-LD: a name, an object with a name, or a list of either."""
    queue, names = [raw], []
    while queue:
        value = queue.pop(0)
        if isinstance(value, str) and not value.startswith(("http://", "https://")):
            names.append(clean(html.unescape(value)))
        elif isinstance(value, dict):
            queue.append(value.get("name"))
        elif isinstance(value, list):
            queue += value
    return ", ".join(dict.fromkeys(n for n in names if n))


def _paragraphs(raw: Any) -> str:
    if isinstance(raw, str):
        return clean(html.unescape(raw))
    skip = _SILENT | _BODY_SKIP
    parts = []
    for node in raw.iter("p", "h2", "h3", "h4", "li", "blockquote", "pre", "tr"):
        above = list(node.iterancestors())
        above = above[: above.index(raw)] if raw in above else []
        if any(tag(a) in skip or tag(a) in ("p", "li", "blockquote") or hidden(a) for a in above) or hidden(node):
            continue
        if tag(node) == "tr":
            # A row of data. Older pages also use tables to place their text, and that text is read as paragraphs.
            if next(node.iterdescendants("p", "li", "table", "h2", "h3"), None) is not None:
                continue
            cells = [visible_text(cell, skip) for cell in node.iterchildren("td", "th")]
            text = " | ".join(c for c in cells if c)
        else:
            text = visible_text(node, skip)
        linked = sum(len(visible_text(a)) for a in node.iter("a"))
        if len(text) < 200 and linked > 0.8 * len(text):
            continue  # "Read this: …"
        beside = len(text) <= 80 and (_BESIDE.search(node.get("class") or "") or dates.parse(text))
        if text and not beside:
            parts.append(text)
    return "\n".join(parts) or visible_text(raw, skip)


def _scalar(raw: Any) -> str:
    """A number or a text from data. Objects, lists and yes/no values are not shown as text."""
    if isinstance(raw, bool) or raw is None:
        return ""
    return str(raw) if isinstance(raw, (str, int, float)) else ""


TRANSFORMS: dict[str, Callable[[Any, str], str]] = {
    "text": lambda raw, base: clean(html.unescape(_as_text(raw))) if isinstance(raw, str) else _as_text(raw),
    "markup_text": lambda raw, base: _markup(raw),
    "names": lambda raw, base: _names(raw) if not etree.iselement(raw) else _as_text(raw),
    "byline": lambda raw, base: re.sub(r"^(?:written\s+)?by[:\s]+", "", _as_text(raw), flags=re.IGNORECASE),
    "paragraphs": lambda raw, base: _paragraphs(raw),
    "date": lambda raw, base: d.value if (d := dates.parse(clean(_as_text(raw)))) else "",
    "data_text": lambda raw, base: clean(html.unescape(_scalar(raw))),
    "lines": lambda raw, base: readers.join_lines(raw),
    "pages": lambda raw, base: readers.join_pages(raw),
    "url": lambda raw, base: urls.join(base, _as_text(raw)) or "",
}


_TAKE_DATA = frozenset({"names", "data_text", "lines", "pages"})


@dataclass(frozen=True)
class Place:
    """A place in one document: an element, one of its attributes, or a value in its JSON-LD or data."""

    xpath: str | None = None
    attribute: str | None = None
    json_pointer: str | None = None


@dataclass
class Document:
    kind: Kind
    url: str
    body: bytes
    root: Element
    sha256: str
    rendered: bool = False
    base: str = field(init=False)

    def __post_init__(self) -> None:
        self.base = self.url
        if self.kind == "html":
            for element in self.root.iter("base"):
                if element.get("href"):
                    self.base = urls.join(self.url, element.get("href")) or self.url
                    break

    @classmethod
    def from_page(cls, page: Page, *, pdf_pages: int = 100) -> "Document":
        kind = sniff(page.body, page.content_type)
        root = _read(page, kind, pdf_pages)
        return cls(kind, page.url, page.body, root, hashlib.sha256(page.body).hexdigest(), page.rendered)

    @cached_property
    def _spaces(self) -> dict[str, str]:
        found: dict[str, str] = {}
        for element in self.root.iter():
            if isinstance(element.tag, str):
                found.update({k: v for k, v in element.nsmap.items() if k})
        return found

    @cached_property
    def json_ld(self) -> list[tuple[str, Any]]:
        """The JSON-LD blocks that can be read, each with the xpath of its script element."""
        blocks = []
        for script in self.root.iter("script"):
            if (script.get("type") or "").split(";")[0].strip().lower() == "application/ld+json":
                try:
                    blocks.append((self.xpath(script), json.loads(script.text or "", strict=False)))
                except (ValueError, RecursionError):
                    continue
        return blocks

    def xpath(self, element: Element) -> str:
        path = str(self.root.getroottree().getpath(element))
        if _PLAIN_PATH.fullmatch(path) and all(p in self._spaces for p in re.findall(r"([\w.-]+):", path)):
            return path
        # Some names cannot be written in an XPath, such as <o:p> from Word or <p"x>. Those are counted instead.
        steps = []
        for node in (element, *element.iterancestors()):
            above = [e for e in node.itersiblings(preceding=True) if isinstance(e.tag, str)]
            if _PLAIN_NAME.fullmatch(node.tag):
                steps.append(f"{node.tag}[{sum(e.tag == node.tag for e in above) + 1}]")
            else:
                steps.append(f"*[{len(above) + 1}]")
        return "/" + "/".join(reversed(steps))

    def locate(self, place: Place) -> Any:
        """The raw content at a place, or None when nothing is there."""
        if self.kind in DATA_KINDS:
            try:
                return _follow(self.root, place.json_pointer or "")
            except (ValueError, KeyError, IndexError, TypeError):
                return None
        if place.xpath is None:
            return None
        found = self.root.xpath(place.xpath, namespaces=self._spaces or None)
        if not isinstance(found, list) or len(found) != 1:
            return None
        if place.json_pointer is not None:
            try:
                return _follow(json.loads(found[0].text or "", strict=False), place.json_pointer)
            except (ValueError, KeyError, IndexError, TypeError, RecursionError):
                return None
        return found[0].get(place.attribute) if place.attribute else found[0]

    def derive(self, place: Place, transform: str) -> str:
        raw = self.locate(place)
        if raw is None:
            return ""
        if not (isinstance(raw, str) or etree.iselement(raw) or transform in _TAKE_DATA):
            return ""  # nothing there, or JSON-LD that holds an object where text belongs
        return TRANSFORMS[transform](raw, self.base)

    def evidence(self, place: Place, transform: str) -> Evidence:
        raw = self.locate(place)
        if etree.iselement(raw):
            text = clean("".join(raw.itertext())) if self.kind == "feed" else visible_text(raw)
        elif self.kind == "pdf":
            text = clean(readers.excerpt(raw))
        else:
            text = clean(raw if isinstance(raw, str) else json.dumps(raw, ensure_ascii=False))
        return Evidence(
            source_url=self.url,
            document_sha256=self.sha256,
            xpath=place.xpath,
            attribute=place.attribute,
            json_pointer=place.json_pointer,
            page=readers.page_number(place.json_pointer) if self.kind == "pdf" else None,
            rendered=self.rendered,
            transform=transform,
            text=text if len(text) <= EVIDENCE_LENGTH else text[: EVIDENCE_LENGTH - 1] + "…",
        )


def _follow(value: Any, pointer: str) -> Any:
    """JSON Pointer (RFC 6901)."""
    for part in pointer.split("/")[1:]:
        key = part.replace("~1", "/").replace("~0", "~")
        value = value[int(key)] if isinstance(value, list) else value[key]
    return value


def sniff(body: bytes, content_type: str) -> Kind:
    """Decide by content first, because feeds are often sent as text/html."""
    declared = content_type.split(";")[0].strip().lower()
    start = body[:4096].decode("utf-8", "ignore").lstrip("\ufeff \t\r\n")
    head = re.sub(
        r"<\?.*?\?>|<!--.*?-->|<!doctype[^>\[]*(?:\[.*?\]\s*)?>", "", start, flags=re.DOTALL | re.IGNORECASE
    ).lstrip()
    if re.match(r"<(?:\w+:)?(?:rss|feed|rdf)\b", head, re.IGNORECASE):
        return "feed"
    if start.startswith("%PDF-") or declared == "application/pdf":
        return "pdf"
    if declared.endswith("json") or (start.startswith(("{", "[")) and declared.startswith("text/")):
        return "json"  # some websites send data as text/html
    if declared in ("text/html", "application/xhtml+xml") or re.match(r"<(?:html|head|body)\b", head, re.IGNORECASE):
        return "html"
    if declared in ("text/csv", "application/csv", "text/tab-separated-values"):
        return "csv"
    if declared in ("text/plain", "application/octet-stream", "application/vnd.ms-excel") and readers.looks_like_csv(
        start
    ):
        return "csv"
    raise DrishtiError(
        FailureCategory.UNSUPPORTED_CONTENT,
        f"DRISHTI reads web pages, feeds, JSON, CSV and PDF files, and this is {declared or 'of an unknown type'}",
    )


def _decode(body: bytes, content_type: str) -> str:
    for mark, name in ((b"\xef\xbb\xbf", "utf-8-sig"), (b"\xff\xfe", "utf-16"), (b"\xfe\xff", "utf-16")):
        if body.startswith(mark):
            return body.decode(name, "replace")
    stated = re.search(r"charset=[\"']?([\w-]+)", content_type, re.IGNORECASE)
    in_page = re.search(rb"<meta[^>]+charset=[\"']?([\w-]+)", body[:4096], re.IGNORECASE)
    names = [stated.group(1) if stated else "", in_page.group(1).decode() if in_page else "", "utf-8"]
    for name in names:
        try:
            if name:
                # Browsers read "latin-1" as Windows-1252, and pages rely on it.
                same = {"iso-8859-1": "cp1252", "latin-1": "cp1252", "us-ascii": "cp1252"}
                return body.decode(same.get(name.lower(), name))
        except (LookupError, UnicodeDecodeError):
            continue
    return body.decode("cp1252", "replace")


def _read(page: Page, kind: Kind, pdf_pages: int) -> Any:
    if kind == "json":
        return readers.read_json(page.body)
    if kind == "csv":
        return readers.read_csv(_decode(page.body, page.content_type))
    if kind == "pdf":
        return readers.read_pdf(page.body, pdf_pages)
    return _parse(page.body, page.content_type, kind)


def _parse(body: bytes, content_type: str, kind: Kind) -> Element:
    try:
        if kind == "feed":
            if b"<!ENTITY" in body[:20_000]:
                raise DrishtiError(
                    FailureCategory.PARSE, "The feed defines its own entities, which is not safe to read"
                )
            parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False, recover=True)
            root = etree.fromstring(body.strip(), parser)
        else:
            text = _decode(body, content_type).replace("\x00", "")
            root = etree.fromstring(text.encode(), etree.HTMLParser(encoding="utf-8", no_network=True))
    except (etree.XMLSyntaxError, etree.ParserError, ValueError) as err:
        raise DrishtiError(FailureCategory.PARSE, "The page could not be read") from err
    if root is None:
        raise DrishtiError(FailureCategory.PARSE, "The page is empty")
    return root
