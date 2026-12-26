"""Weigh the values that different methods found for one field, and check the winner again."""

from collections.abc import Iterable
from dataclasses import dataclass, replace

from . import dates
from .document import Document, Place
from .models import FieldValue, Method, Published

LIMITS = {"summary": 1_000, "title": 500, "author": 300}


@dataclass(frozen=True)
class Candidate:
    field: str
    value: str
    method: Method
    place: Place
    transform: str


def candidate(document: Document, field: str, method: Method, transform: str, place: Place) -> Candidate | None:
    """Derive a value from a place. No other code creates values, so none exists without evidence."""
    value = document.derive(place, transform)
    if not value or len(value) > LIMITS.get(field, 1_000_000):
        return None
    return Candidate(field, value, method, place, transform)


def _comparable(field: str, value: str) -> str:
    if field == "published":
        return value[:10]
    return "".join(c for c in value.casefold() if c.isalnum())


def choose(document: Document, found: Iterable[Candidate]) -> dict[str, FieldValue]:
    """The first candidate for a field wins, so callers list the most reliable method first."""
    groups: dict[str, list[Candidate]] = {}
    for item in found:
        groups.setdefault(item.field, []).append(item)
    chosen: dict[str, FieldValue] = {}
    for field, items in groups.items():
        first = _most_precise(items) if field == "published" else items[0]
        same = {i.method for i in items if _comparable(field, i.value) == _comparable(field, first.value)}
        other = {i.method for i in items} - same
        common = {
            "value": first.value,
            "method": first.method,
            "evidence": document.evidence(first.place, first.transform),
            "agrees": sorted(same - {first.method}),
            "differs": sorted(other),
        }
        if field == "published":
            stated = dates.parse(first.value)
            if stated is None:
                continue
            chosen[field] = Published(
                **common,  # type: ignore[arg-type]
                precision=stated.precision,
                timezone_stated=stated.timezone_stated,
            )
        else:
            chosen[field] = FieldValue(**common)  # type: ignore[arg-type]
    return chosen


def _most_precise(items: list[Candidate]) -> Candidate:
    """Keep the first date, but prefer another method's time of day when both name the same day."""
    first = items[0]
    if len(first.value) == 10:
        for item in items:
            if len(item.value) > 10 and item.value[:10] == first.value:
                return replace(item)
    return first


def verify(document: Document, value: FieldValue) -> bool:
    """Look the evidence up in a document and derive the value again."""
    e = value.evidence
    if e.document_sha256 != document.sha256 or e.source_url != document.url:
        return False
    place = Place(e.xpath, e.attribute, e.json_pointer)
    return document.derive(place, e.transform) == value.value and document.evidence(place, e.transform) == e
