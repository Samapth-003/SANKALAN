"""Reading names, dates, periods and amounts out of text, and cutting out what should not be kept."""

import hashlib
import re
import unicodedata
import zlib
from calendar import monthrange
from dataclasses import dataclass
from datetime import date, timedelta

_ALIASES = {
    "reserve bank of india": "rbi",
    "securities and exchange board of india": "sebi",
    "national stock exchange": "nse",
    "national stock exchange of india": "nse",
    "bombay stock exchange": "bse",
    "state bank of india": "sbi",
    "federal reserve": "us fed",
    "fed": "us fed",
    "european central bank": "ecb",
    "us federal reserve": "us fed",
}
_LEGAL_FORM = re.compile(r"\s+(?:ltd|limited|inc|incorporated|plc|corp|corporation|llp|pvt|private)$")

_MONTHS = {
    name[:n]: number
    for number, name in enumerate(
        ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"], 1
    )
    for n in (3, len(name))
} | {"sept": 9}
_MONTH = r"(?P<month>" + "|".join(sorted(_MONTHS, key=len, reverse=True)) + r")\b\.?"
_DAY = r"(?P<day>\d{1,2})(?:st|nd|rd|th)?"
DATE = re.compile(
    r"\b(?:(?P<iso>\d{4}-\d{2}-\d{2})"
    rf"|{_DAY}\s+(?:of\s+)?{_MONTH}(?:,?\s+(?P<year>\d{{4}}))?"
    rf"|{_MONTH.replace('month', 'month2')}\s+{_DAY.replace('day', 'day2')}(?:,?\s+(?P<year2>\d{{4}}))?"
    rf"|{_MONTH.replace('month', 'month3')},?\s+(?P<year3>\d{{4}}))(?!\w)",
    re.I,
)
_QUARTER = re.compile(r"\bQ([1-4])[\s,-]*(?:of\s+)?FY\s?'?(?:20)?(\d{2})(?:-\d{2})?\b", re.I)
_YEAR = re.compile(r"\bFY\s?'?(?:20)?(\d{2})\b(?!-\d)", re.I)


def fold(text: str) -> str:
    """Lower case, one kind of space, no punctuation: for comparing, never for showing."""
    text = unicodedata.normalize("NFKC", text).casefold().replace("’", "'")
    text = re.sub(r"'s\b", "", text)
    return " ".join(re.sub(r"[^\w%.+-]+", " ", text).replace(". ", " ").strip(" .").split())


def name_key(name: str) -> str:
    key = re.sub(r"^the ", "", fold(name)).replace(".", "")
    while (shorter := _LEGAL_FORM.sub("", key)) != key:
        key = shorter
    return _ALIASES.get(key, key)


def content_hash(text: str) -> str:
    return hashlib.sha256(fold(text).encode()).hexdigest()


@dataclass(frozen=True)
class Span:
    """The days from `start` up to and including `end`."""

    start: date
    end: date


def _span(match: re.Match[str], near: date | None) -> Span | None:
    g = match.groupdict()
    try:
        if g["iso"]:
            day = date.fromisoformat(g["iso"])
            return Span(day, day)
        if g["month3"]:
            year, month = int(g["year3"]), _MONTHS[g["month3"].lower()]
            return Span(date(year, month, 1), date(year, month, monthrange(year, month)[1]))
        month = _MONTHS[(g["month"] or g["month2"]).lower()]
        number, stated = int(g["day"] or g["day2"]), g["year"] or g["year2"]
        if stated:
            day = date(int(stated), month, number)
        elif near is None:
            return None
        else:  # no year given: the one that puts it closest to the day of the text
            day = min((date(near.year + n, month, number) for n in (-1, 0, 1)), key=lambda d: abs(d - near))
        return Span(day, day)
    except ValueError:  # 31 June, or 29 February in a common year
        return None


def find_date(text: str, near: date | None = None) -> Span | None:
    for match in DATE.finditer(text):
        if span := _span(match, near):
            return span
    return None


def find_period(text: str) -> str:
    """The period that a figure is about: 'Q2 FY27', 'FY27' or '2026-10'. Empty when none is stated."""
    if m := _QUARTER.search(text):
        return f"Q{m[1]} FY{m[2]}"
    if m := _YEAR.search(text):
        return f"FY{m[1]}"
    for m in DATE.finditer(text):
        if m["month3"] and (span := _span(m, None)):
            return f"{span.start:%Y-%m}"
    return ""


def query_span(text: str, today: date) -> Span | None:
    """The days that a question asks about."""
    low = text.casefold()
    if span := find_date(text, today):
        return span
    if m := re.search(r"\b(?:in|during|of|year|since)\s+((?:19|20)\d{2})\b", low):
        return Span(date(int(m[1]), 1, 1), date(int(m[1]), 12, 31))
    if "yesterday" in low:
        return Span(today - timedelta(1), today - timedelta(1))
    if m := re.search(r"\b(last|this|past)\s+(week|month|year)\b", low):
        if m[1] == "past":
            return Span(today - timedelta({"week": 7, "month": 30, "year": 365}[m[2]]), today)
        if m[2] == "week":
            monday = today - timedelta(today.weekday() + (7 if m[1] == "last" else 0))
            return Span(monday, monday + timedelta(6))
        if m[2] == "month":
            first = today.replace(day=1)
            if m[1] == "last":
                first = (first - timedelta(1)).replace(day=1)
            return Span(first, first.replace(day=monthrange(first.year, first.month)[1]))
        year = today.year - (m[1] == "last")
        return Span(date(year, 1, 1), date(year, 12, 31))
    return None


# ---- amounts ----

_SCALE = {"": 1.0, "lakh": 1e5, "crore": 1e7, "cr": 1e7, "lakh crore": 1e12, "million": 1e6, "mn": 1e6}
_SCALE |= {"billion": 1e9, "bn": 1e9, "trillion": 1e12}
_UNIT = r"lakh\s+crore|crore|cr|lakh|million|mn|billion|bn|trillion"
MONEY = re.compile(rf"(?P<sign>-)?(?P<currency>₹|Rs\.?|INR|\$|US\$)\s?(?P<number>\d[\d,]*(?:\.\d+)?)\s*(?P<scale>{_UNIT})?\b", re.I)
PERCENT = re.compile(r"(?P<number>-?\d+(?:\.\d+)?)\s?(?:%|per\s?cent\b)", re.I)


def value_key(value: str) -> str:
    """Amounts as 'unit|number|tolerance', so that ₹95 crore equals ₹950 million. Anything else as a folded name."""
    for pattern in (MONEY, PERCENT):
        if m := pattern.fullmatch(value.strip()):
            number = m["number"].replace(",", "")
            decimals = len(number.partition(".")[2])
            if pattern is PERCENT:
                return f"percent|{float(number)!r}|{min(0.05, 0.5 * 10**-decimals)!r}"
            scale = _SCALE[" ".join((m["scale"] or "").lower().split())]
            sign = -1 if m["sign"] else 1
            unit = "usd" if "$" in m["currency"] else "inr"
            return f"{unit}|{sign * float(number) * scale!r}|{0.5 * 10**-decimals * scale!r}"
    return name_key(value)


def same_value(a: str, b: str) -> bool:
    """Compare two value keys. Amounts are the same when the coarser one rounds to the other."""
    if a == b:
        return True
    x, y = a.split("|"), b.split("|")
    if len(x) != 3 or len(y) != 3 or x[0] != y[0]:
        return False
    return abs(float(x[1]) - float(y[1])) <= max(float(x[2]), float(y[2])) * (1 + 1e-9)


# ---- near copies ----


def _names(text: str) -> set[str]:
    return {fold(w) for w in re.findall(r"\b[^\W\d_a-z][\w'’]*", text)} if text else set()


def nearly_same(a: str, b: str) -> bool:
    """At least 70% of the words shared, and nothing exchanged that makes it another story.

    '5%' and '6%' are never the same story, and neither are notices that differ only in who they are about.
    """
    x, y = set(fold(a).split()), set(fold(b).split())
    if {w for w in x if w[0].isdigit()} != {w for w in y if w[0].isdigit()}:
        return False
    if (_names(a) - y) and (_names(b) - x):
        return False
    return len(x & y) >= 0.7 * len(x | y) and len(x & y) >= 4


_PRIME = (1 << 61) - 1
_BANDS, _ROWS = 16, 3
_MIX = [
    (int.from_bytes(hashlib.sha256(f"a{n}".encode()).digest()[:7]) | 1, int.from_bytes(hashlib.sha256(f"b{n}".encode()).digest()[:7]))
    for n in range(_BANDS * _ROWS)
]


def bands(text: str) -> list[int]:
    """MinHash bands: texts that share 70% of their words share a band 99.9% of the time, so an index finds them."""
    words = [zlib.crc32(w.encode()) for w in set(fold(text).split())]
    if len(words) < 4:
        return []
    lowest = [min((a * w + b) % _PRIME for w in words) for a, b in _MIX]
    return [
        int.from_bytes(hashlib.blake2b(repr((n, lowest[n * _ROWS : (n + 1) * _ROWS])).encode(), digest_size=8).digest(), signed=True)
        for n in range(_BANDS)
    ]


# ---- sensitive text ----

_SECRETS = [
    ("private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.S)),
    ("access key", re.compile(r"\b(?:sk-[\w-]{16,}|gh[pousr]_\w{20,}|github_pat_\w{20,}|AKIA[0-9A-Z]{16}|AIza[\w-]{35})")),
    ("password", re.compile(r"(?<=\b)(?:password|passwd|api[_ -]?key|secret|access[_ -]?token)\s*[:=]\s*\S{4,}", re.I)),
    ("PAN", re.compile(r"\b[A-Z]{3}[ABCFGHJLPT][A-Z]\d{4}[A-Z]\b")),
]
_CARD = re.compile(r"\b\d{4}([ -]?)\d{4}\1\d{4}\1\d{4}\b")
_AADHAAR = re.compile(r"(?<!\d[ -])\b[2-9]\d{3}([ -])\d{4}\1\d{4}\b(?![ -]\d{4})|(?<=aadhaar )\b[2-9]\d{11}\b", re.I)


def _luhn(number: str) -> bool:
    digits = [int(c) for c in reversed(number) if c.isdigit()]
    return sum(d if i % 2 == 0 else sum(divmod(2 * d, 10)) for i, d in enumerate(digits)) % 10 == 0


def cut_sensitive(text: str) -> tuple[str, list[str]]:
    """Replace secrets and personal numbers, and name the kinds that were found."""
    found: list[str] = []

    def replace(kind: str) -> str:
        found.append(kind)
        return f"[{kind} removed]"

    for kind, pattern in _SECRETS:
        text = pattern.sub(lambda _, kind=kind: replace(kind), text)  # type: ignore[misc]
    text = _CARD.sub(lambda m: replace("card number") if _luhn(m[0]) else m[0], text)
    text = _AADHAAR.sub(lambda _: replace("Aadhaar number"), text)
    return text, sorted(set(found))
