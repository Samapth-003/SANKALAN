"""Read dates as websites write them. Anything unclear gives None; nothing is guessed."""

import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Literal

_MONTHS = {
    name: number
    for number, names in enumerate(
        (
            "jan january", "feb february", "mar march", "apr april", "may", "jun june",
            "jul july", "aug august", "sep sept september", "oct october", "nov november", "dec december",
        ),
        start=1,
    )
    for name in names.split()
}  # fmt: skip
# IST also means Irish and Israel time. Indian time is assumed because that is what news feeds mean by it.
_ZONES = {
    "z": 0, "utc": 0, "gmt": 0, "ist": 330, "bst": 60, "cet": 60, "cest": 120,
    "est": -300, "edt": -240, "cst": -360, "cdt": -300, "pst": -480, "pdt": -420,
}  # fmt: skip
_MONTH = r"(?P<month>[A-Za-z]{3,9})\.?"
_DATE_FORMS = (
    re.compile(rf"{_MONTH}\s+(?P<day>\d{{1,2}})(?:st|nd|rd|th)?,?\s+(?P<year>\d{{4}})\b"),
    re.compile(rf"\b(?P<day>\d{{1,2}})(?:st|nd|rd|th)?[\s-]+{_MONTH},?[\s-]+(?P<year>\d{{4}})\b"),
)
_TIME = re.compile(
    r"(?P<hour>\d{1,2}):(?P<minute>\d{2})(?::(?P<second>\d{2}))?\s*(?P<half>[ap]\.?m\.?)?"
    r"\s*\(?(?P<zone>[A-Za-z]{1,4}\b|[+-]\d{2}:?\d{2})?",
    re.IGNORECASE,
)
_PREFIX = re.compile(
    r"^(?:first\s+)?(?:published|posted|released|release date|date|press release)\s*(?:on|at)?\s*[:|]?\s*",
    re.IGNORECASE,
)
_PLACE = re.compile(r"^[A-Z][A-Z .]{2,30},\s+")  # "NEW DELHI, November 18, 2026"
_WEEKDAY = re.compile(r"^(?:mon|tue|wed|thu|fri|sat|sun)[a-z]*\.?,?\s+", re.IGNORECASE)


@dataclass(frozen=True)
class StatedDate:
    value: str
    """ISO 8601. In UTC when the zone is stated, without an offset when it is not, or a plain date."""
    precision: Literal["date", "datetime"]
    timezone_stated: bool


def parse(text: str) -> StatedDate | None:
    text = re.sub(r"\s+", " ", text).strip()
    if not 6 <= len(text) <= 80:
        return None
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        try:
            return StatedDate(datetime.fromisoformat(text).date().isoformat(), "date", False)
        except ValueError:
            return None
    if re.match(r"\d{4}-\d{2}-\d{2}[T ]\d", text):
        try:
            return _stated(datetime.fromisoformat(re.sub(r" ([+-]\d{2}:?\d{2})$", r"\1", text)))
        except ValueError:
            return None
    if numeric := re.fullmatch(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})", text):
        one, two, year = (int(n) for n in numeric.groups())
        if min(one, two) > 12 or (max(one, two) <= 12 and one != two):
            return None  # 03/04/2026 is a day in March or in April
        try:
            return StatedDate(datetime(year, min(one, two), max(one, two)).date().isoformat(), "date", False)
        except ValueError:
            return None
    if re.search(r"\d:\d{2}", text) and re.match(r"(?:[A-Za-z]{3}, )?\d{1,2} [A-Za-z]{3} \d{4} ", text):
        try:
            when = parsedate_to_datetime(text)
            if when.tzinfo is not None:
                return _stated(when)
        except (TypeError, ValueError):
            pass  # not the e-mail form after all, so it is read as written text below
    return _written(text)


def _written(text: str) -> StatedDate | None:
    """A date in words that fills the whole text, such as "Published: 24 December 2026, 9:00 a.m. EST"."""
    text = _WEEKDAY.sub("", _PLACE.sub("", _PREFIX.sub("", text)))
    found = next((m for m in (form.match(text) for form in _DATE_FORMS) if m), None)
    if not found:
        return None
    month = _MONTHS.get(found["month"].lower())
    rest = re.sub(r"^(?:[\s,|/·–—-]|at\b)+", "", text[found.end() :])
    if re.fullmatch(r"[+-]\d{2}:?\d{2}", rest):
        rest = ""  # SEBI's feed gives a zone without a time, which still says only the day
    time = _TIME.fullmatch(rest.rstrip(") ")) if rest else None
    if month is None or (rest and not time):
        return None
    try:
        when = datetime(int(found["year"]), month, int(found["day"]))
        if time is None:
            return StatedDate(when.date().isoformat(), "date", False)
        hour = int(time["hour"])
        if time["half"]:
            if not 1 <= hour <= 12:
                return None
            hour = hour % 12 + (12 if time["half"].lower().startswith("p") else 0)
        when = when.replace(hour=hour, minute=int(time["minute"]), second=int(time["second"] or 0))
    except ValueError:
        return None
    zone = _zone(time["zone"])
    if time["zone"] and zone is None:
        return None
    return _stated(when.replace(tzinfo=zone))


def _zone(text: str | None) -> timezone | None:
    if not text:
        return None
    if text[0] in "+-":
        minutes = int(text[1:3]) * 60 + int(text[-2:])
        return timezone(timedelta(minutes=-minutes if text[0] == "-" else minutes)) if minutes < 1440 else None
    known = _ZONES.get(text.lower())
    return None if known is None else timezone(timedelta(minutes=known))


def _stated(when: datetime) -> StatedDate | None:
    if when.tzinfo is None:
        return StatedDate(when.isoformat(timespec="seconds"), "datetime", False)
    try:
        utc = when.astimezone(timezone.utc)  # noqa: UP017 - reads better next to timezone above
    except OverflowError:
        return None
    return StatedDate(utc.isoformat(timespec="seconds"), "datetime", True)
