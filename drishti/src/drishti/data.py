"""Find records and fields in JSON, CSV and PDF files."""

import re
from collections.abc import Iterator
from itertools import islice
from typing import Any
from urllib.parse import urlsplit

from . import dates
from .candidates import Candidate, candidate
from .document import Document, Place
from .models import Method
from .task import KNOWN

# The words that programmers use for each field, best first. Whole words of a key are compared.
_KEYS: dict[str, tuple[str, ...]] = {
    "title": ("title", "headline", "heading", "subject", "newssub", "name", "desc", "description"),
    "url": ("url", "link", "href", "permalink", "weburl", "attachment", "file", "pdf"),
    "published": ("published", "publish", "pubdate", "dissemination", "exchdisstime", "news", "broadcast", "posted",
                  "release", "date", "datetime", "time", "timestamp", "dt", "created"),
    "summary": ("summary", "excerpt", "abstract", "description", "details", "text", "body", "desc"),
    "author": ("author", "authors", "byline", "writer", "creator"),
    "body": ("body", "content", "fulltext", "articlebody", "text"),
}  # fmt: skip
_NOT_PUBLISHED = re.compile(r"updat|modif|expir|event|start|end|valid|record|ex_?date|due|birth", re.IGNORECASE)
_PICTURE = re.compile(r"\.(?:png|jpe?g|gif|svg|webp|ico|css|js)$", re.IGNORECASE)
_TRANSFORM = {"published": "date", "summary": "markup_text", "body": "markup_text", "url": "url", "author": "names"}


def _words(key: str) -> list[str]:
    spaced = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", key)
    return [w for w in re.split(r"[^a-z0-9]+", spaced.lower()) if w]


def _pointer(*parts: object) -> str:
    return "".join("/" + str(p).replace("~", "~0").replace("/", "~1") for p in parts)


# -- records ------------------------------------------------------------------------------------------------


def _lists(value: Any, pointer: str = "", depth: int = 0) -> Iterator[tuple[str, list[Any]]]:
    """Every list of objects, down to six levels."""
    if depth > 6:
        return
    if isinstance(value, list):
        if sum(isinstance(v, dict) for v in value[:50]) > len(value[:50]) / 2:
            yield pointer, value
        for i, inner in enumerate(value[:20]):
            yield from _lists(inner, pointer + _pointer(i), depth + 1)
    elif isinstance(value, dict):
        for key, inner in islice(value.items(), 200):
            yield from _lists(inner, pointer + _pointer(key), depth + 1)


def _weight(document: Document, pointer: str, rows: list[Any]) -> float:
    """Rows that have the fields of a story count more than many rows of something else."""
    sample = [(i, r) for i, r in enumerate(rows[:10]) if isinstance(r, dict)]
    kinds = [{c.field for c in _known(document, pointer + _pointer(i), r)} for i, r in sample]
    average = sum(len(k & {"title", "url", "published", "summary"}) for k in kinds) / max(1, len(kinds))
    return average * 10 + min(len(rows), 50) / 10 - pointer.count("/")


def items(document: Document, wanted: tuple[str, ...]) -> list[list[Candidate]]:
    """The candidates for each record of the most story-like list, or for the whole when it is one record."""
    if document.kind == "pdf":
        return []
    lists = list(islice(_lists(document.root), 200))
    if not lists:
        found = _fields(document, "", document.root, wanted) if isinstance(document.root, dict) else []
        return [found] if found else []
    pointer, rows = max(lists, key=lambda pair: _weight(document, *pair))
    records = []
    for i, row in enumerate(rows):
        if isinstance(row, dict) and (found := _fields(document, pointer + _pointer(i), row, wanted)):
            records.append(found)
    return records


def _fields(document: Document, pointer: str, row: dict[str, Any], wanted: tuple[str, ...]) -> list[Candidate]:
    found = _known(document, pointer, row)
    for field in wanted:
        if field in KNOWN:
            continue
        # Any other field is one of the record's own names, such as "symbol" or "sm name".
        keys = [k for k in row if _words(k) == _words(field)]
        if len(keys) == 1:
            made = candidate(document, field, Method.DATA, "data_text", Place(json_pointer=pointer + _pointer(keys[0])))
            found += [made] if made else []
    return found


def _known(document: Document, pointer: str, row: dict[str, Any]) -> list[Candidate]:
    values = {k: v for k, v in islice(row.items(), 200) if isinstance(v, (str, int, float, dict, list)) and v != ""}
    taken: dict[str, str] = {}
    found: list[Candidate] = []
    for field in ("url", "published", "title", "summary", "author", "body"):
        for key in _ranked(field, values):
            if taken.get(key) not in (None, "summary") or not _fits(field, values[key]):
                continue
            transform = _TRANSFORM.get(field, "data_text")
            made = candidate(document, field, Method.DATA, transform, Place(json_pointer=pointer + _pointer(key)))
            if made:
                found.append(made)
                taken.setdefault(key, field)
                break
    if not any(c.field == "summary" for c in found):
        # Data often keeps its one long text under a name of its own.
        texts = {k: len(v) for k, v in values.items() if k not in taken and isinstance(v, str) and len(v.split()) >= 6}
        if texts:
            key = max(texts, key=lambda k: texts[k])
            made = candidate(
                document, "summary", Method.DATA, "markup_text", Place(json_pointer=pointer + _pointer(key))
            )
            found += [made] if made else []
    return found


def _ranked(field: str, values: dict[str, Any]) -> list[str]:
    ranked = []
    for order, key in enumerate(values):
        words = [*_words(key), "".join(_words(key))]
        places = [i for i, name in enumerate(_KEYS[field]) if name in words]
        if field == "published" and _NOT_PUBLISHED.search(key):
            continue
        if field == "title" and places and _KEYS["title"][min(places)] == "name" and len(words) > 2:
            places = [40]  # "company_name" names something about the record, and not the record
        if places:
            ranked.append((min(places), order, key))
        elif (
            field == "url"
            and isinstance(values[key], str)
            and values[key].startswith(("https://", "http://"))
            or field == "published"
            and isinstance(values[key], str)
            and dates.parse(values[key])
        ):
            ranked.append((50, order, key))
    return [key for _, _, key in sorted(ranked)]


def _fits(field: str, value: Any) -> bool:
    if field == "author":
        return isinstance(value, (str, dict, list))
    if not isinstance(value, str):
        return False
    if field == "url":
        plain = value.strip()
        if " " in plain or not re.match(r"https?://|/|[\w-]+[./]", plain):
            return False
        return "[" not in plain and not _PICTURE.search(urlsplit(plain).path)
    if field == "title":
        return any(c.isalpha() for c in value) and len(value) <= 500 and not dates.parse(value)
    return True


# -- PDF ----------------------------------------------------------------------------------------------------


def pdf_candidates(document: Document) -> list[Candidate]:
    """Title by letter size on the first page, a date that stands alone near the top, and the running text.

    The dates in a PDF's own properties are not used: they say when the file was made.
    """
    pages = document.root["pages"]
    found: list[Candidate | None] = []
    first = next((i for i, page in enumerate(pages) if page["lines"]), None)
    if first is None:
        return []
    lines = pages[first]["lines"]
    block = _pdf_title(pages[first])
    if block is not None:
        place = Place(json_pointer=_pointer("pages", first, "blocks", block))
        found.append(candidate(document, "title", Method.PDF, "lines", place))
    for i, line in enumerate(lines[:25]):
        if dates.parse(line["text"]):
            place = Place(json_pointer=_pointer("pages", first, "lines", i, "text"))
            found.append(candidate(document, "published", Method.PDF, "date", place))
            break
    found.append(candidate(document, "body", Method.PDF, "pages", Place(json_pointer="/pages")))
    return [c for c in found if c]


def _pdf_title(page: dict[str, Any]) -> int | None:
    """The block near the top with the largest letters, if they are larger than the text's."""
    sizes = sorted(line["size"] for line in page["lines"])
    best, largest = None, sizes[len(sizes) // 2] * 1.05
    for number, block in enumerate(page["blocks"][:12]):
        text = " ".join(line["text"] for line in block)
        if block[0]["size"] > largest and len(block) <= 5 and len(text.split()) >= 3 and not dates.parse(text):
            best, largest = number, block[0]["size"]
    return best
