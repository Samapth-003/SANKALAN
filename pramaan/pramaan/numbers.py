"""Finds quantities and dates in text and compares them by exact rules, without a model."""
import re
from datetime import date

from .schemas import Quantity

SCALE = {"k": 1e3, "thousand": 1e3, "lakh": 1e5, "lakhs": 1e5, "lac": 1e5, "million": 1e6, "mn": 1e6, "mln": 1e6, "m": 1e6,
         "crore": 1e7, "crores": 1e7, "cr": 1e7, "billion": 1e9, "bn": 1e9, "bln": 1e9, "b": 1e9,
         "trillion": 1e12, "tn": 1e12, "trn": 1e12, "t": 1e12}
CURRENCY = {"₹": "INR", "rs": "INR", "inr": "INR", "rupees": "INR", "rupee": "INR", "$": "USD", "us$": "USD", "usd": "USD",
            "dollars": "USD", "dollar": "USD", "€": "EUR", "eur": "EUR", "euros": "EUR", "euro": "EUR", "£": "GBP", "gbp": "GBP",
            "pounds": "GBP", "¥": "JPY", "yen": "JPY"}
WORDS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve".split())}
MONTHS = {m: i + 1 for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}
_LONG = "crores|crore|lakhs|lakh|lac|thousand|million|billion|trillion|mln|bln|trn|mn|bn|tn|cr"

_NUMBER = re.compile(
    r"(?P<cur>us\$|₹|\$|€|£|¥|\brs\.?|\b(?:inr|usd|eur|gbp)(?![a-z]))?\s*"
    r"(?P<sign>(?<![\w)])[-−+])?(?:(?<![\w.,])|(?<=\brs\.)|(?<=\brs)|(?<=\b(?:inr|usd|eur|gbp)))(?P<num>\d+(?:,\d+)*(?:\.\d+)?)"
    rf"(?:(?P<short>[kmbt])\b)?(?:[\s-]*(?P<scale>{_LONG})\b)?"
    r"(?:\s*(?P<per>%|per\s?cent\b|percent\b|percentage points?\b|pp\b)|\s*(?P<bps>bps\b|basis points?\b)"
    r"|[\s-]*(?P<times>x\b|times\b|-?fold\b)|\s+(?P<cur2>rupees?|dollars?|euros?|pounds|yen)\b|[\s-]+(?P<span>day|week|month|year)s?\b)?", re.I)
_WORD = re.compile(rf"\b(?P<num>{'|'.join(WORDS)})[\s-]+(?:(?P<scale>{_LONG})\b|(?P<per>per\s?cent|percent)\b|(?P<times>times)\b|(?P<span>day|week|month|year)s?\b)", re.I)
_MONTH = r"(?P<month>jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?"
_DATES = [
    re.compile(r"\b(?P<year>(?:19|20)\d\d)-(?P<m>\d\d)-(?P<day>\d\d)\b"),
    re.compile(rf"\b(?P<day>\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?{_MONTH}(?:,?\s+(?P<year>(?:19|20)\d\d))?\b", re.I),
    re.compile(rf"\b{_MONTH}\s+(?P<day>\d{{1,2}})(?:st|nd|rd|th)?(?!\d)(?:,?\s+(?P<year>(?:19|20)\d\d))?\b", re.I),
    re.compile(rf"\b{_MONTH}\s+(?P<year>(?:19|20)\d\d)\b", re.I),
]
_YEAR = re.compile(r"(?<![\d.,₹$-])\b(?P<year>(?:19|20)\d\d)\b(?!\s*(?:crore|lakh|million|billion|%|bps|points|shares|people))(?![\d,]*\d)")
_ISSUE = re.compile(r"\b(?:fy|q[1-4]|h[12]|section|rule|regulations?|article|form|nifty|sensex|s&p|ftse|cac|stoxx|top)\s*'?$", re.I)


def find_dates(text):
    """Return [(ISO text, start, end)]. Parts that are not written stay out: 2026, 2026-06 or --06-15."""
    found, used = [], []
    for pattern in _DATES + [_YEAR]:
        for m in pattern.finditer(text):
            if any(m.start() < end and start < m.end() for start, end in used):
                continue
            g = m.groupdict()
            month = int(g["m"]) if g.get("m") else MONTHS[g["month"][:3].lower()] if g.get("month") else None
            year, day = g.get("year"), int(g["day"]) if g.get("day") else None
            try:
                if month and day:
                    date(int(year or 2000), month, day)
            except ValueError:
                continue
            iso = (year or "-") + (f"-{month:02}" if month else "") + (f"-{day:02}" if day else "")
            used.append(m.span())
            found.append((iso, *m.span()))
    return sorted(found, key=lambda f: f[1])


def find_quantities(text):
    """Return the quantities in the text. Dates, years and names such as Nifty 50 are left out."""
    dates = [(s, e) for _, s, e in find_dates(text)]
    out = []
    for pattern in (_NUMBER, _WORD):
        for m in pattern.finditer(text):
            g = m.groupdict()
            start, end = m.span("num")
            if any(start < e and s < end for s, e in dates) or _ISSUE.search(text[:start].rstrip()[-14:]):
                continue
            if re.match(r"(?:st|nd|rd|th)\b", text[end:], re.I):
                continue
            raw = g["num"].replace(",", "")
            value = float(WORDS[raw.lower()]) if raw.lower() in WORDS else float(raw)
            digits = len(raw.split(".")[1]) if "." in raw else 0
            tolerance = 0.5 * 10 ** -digits
            scale = SCALE.get((g.get("scale") or "").lower(), 1) * SCALE.get((g.get("short") or "").lower(), 1)  # 10.7K crore
            currency = (g.get("cur") or g.get("cur2") or "").lower().rstrip(".")
            unit = ("percent" if g.get("per") else "bps" if g.get("bps") else "times" if g.get("times")
                    else CURRENCY.get(currency) or (g["span"].lower() + "s" if g.get("span") else "count"))
            if unit == "bps":
                unit, value, tolerance = "percent", value / 100, tolerance / 100
            if unit in ("count", "percent") and (g.get("sign") or "") in ("-", "−"):
                value = -value
            if g.get("short") and g.get("scale"):
                tolerance *= 2  # headlines cut 10,766 crore to 10.7K crore without rounding
            if unit in ("count", "days", "weeks", "months", "years") and scale == 1 and not digits:
                tolerance = 0.0  # 3 people is exact, not a rounded number
            out.append((start, Quantity(text=m.group().strip(), value=value * scale, unit=unit, tolerance=tolerance * scale)))
    out.sort(key=lambda p: p[0])
    for (start, a), (after, b) in zip(out, out[1:]):  # in "3-4%" the first number is a percentage too
        if a.unit == "count" and b.unit != "count" and re.fullmatch(r"[\d.,]+\s*(?:-|–|to)\s*", text[start:after].lstrip()):
            a.unit = b.unit
    return [q for _, q in out]


def agree(a, b):
    """True when two quantities can be the same number, given how each was rounded."""
    if a.unit != b.unit:
        return False
    return abs(abs(a.value) - abs(b.value)) <= max(a.tolerance, b.tolerance) * 1.0001


_BOUND = re.compile(r"(?P<more>more than|over|above|at least|exceed\w*|topp\w*|cross\w*|surpass\w*|no less than|minimum)|"
                    r"(?P<less>less than|under|below|at most|fewer than|up to|no more than|maximum|nearly|almost)", re.I)


def bound_before(text, quantity):
    """'more', 'less' or None: whether the text gives the quantity as a limit, such as 'over 5%'."""
    at = text.find(quantity.text)
    found = list(_BOUND.finditer(text[max(0, at - 22):at])) if at >= 0 else []
    return None if not found else "more" if found[-1]["more"] else "less"


def compare_quantities(claim, evidence):
    """Compare every quantity in the claim with those in the evidence.

    Returns {"matched": [...], "conflicts": [(claim, evidence)...], "missing": [...]}. A conflict means that the
    evidence gives other numbers of the same unit. It may still be a number about something else.
    """
    result = {"matched": [], "conflicts": [], "missing": []}
    others = find_quantities(evidence)
    for q in find_quantities(claim):
        same_unit = [o for o in others if o.unit == q.unit]
        bound = bound_before(claim, q)
        if any(agree(q, o) or (bound == "more" and o.value >= q.value) or (bound == "less" and o.value <= q.value)
               for o in same_unit):
            result["matched"].append(q.text)
        elif same_unit:
            nearest = min(same_unit, key=lambda o: abs(o.value - q.value))
            result["conflicts"].append((q.text, nearest.text))
        else:
            result["missing"].append(q.text)
    return result


def dates_agree(a, b):
    """Compare only the parts that both dates state."""
    def parts(iso):
        year, *rest = iso.split("-") if not iso.startswith("-") else ["", *iso[2:].split("-")]
        return [year or None, *(rest + [None, None])[:2]]
    return all(x is None or y is None or x == y for x, y in zip(parts(a), parts(b)))


def compare_dates(claim, evidence):
    result = {"matched": [], "conflicts": [], "missing": []}
    others = [d for d, *_ in find_dates(evidence)]
    for d, *_ in find_dates(claim):
        if any(dates_agree(d, o) for o in others):
            result["matched"].append(d)
        elif others:
            result["conflicts"].append((d, others[0]))
        else:
            result["missing"].append(d)
    return result


def check_change(old, new, stated_percent, tolerance=0.05):
    """Check a stated percentage change against its two values. None when it cannot be worked out."""
    if old == 0:
        return None
    actual = (new - old) / abs(old) * 100
    return {"actual_percent": round(actual, 4), "agrees": abs(actual - stated_percent) <= tolerance}


_FROM_TO = re.compile(r"(?P<verb>rose|risen|rises|grew|grows|increased|up|jumped|climbed|gained|surged|fell|falls|fallen|declined|dropped|down|decreased|slipped|cut)\b"
                      r"[^.;]{0,40}?\bto\b(?P<new>[^.;]{1,30}?)\bfrom\b(?P<old>[^;]{1,30})", re.I)


def check_arithmetic(text):
    """Check 'rose 25% to 150 from 120' statements inside one sentence. Returns a list of findings."""
    findings = []
    for m in _FROM_TO.finditer(text):
        lead = [q for q in find_quantities(m.group()[:m.start("new") - m.start()]) if q.unit == "percent"]
        new, old = find_quantities(m["new"]), find_quantities(m["old"])
        if not (lead and new and old) or new[0].unit != old[0].unit or new[0].unit == "percent" or old[0].value == 0:
            continue
        down = m["verb"].lower() in ("fell", "falls", "fallen", "declined", "dropped", "down", "decreased", "slipped", "cut")
        stated = -abs(lead[0].value) if down else abs(lead[0].value)
        # The two values are rounded, so allow for the furthest that rounding can move the result.
        slack = lead[0].tolerance + 100 * (new[0].tolerance + old[0].tolerance * new[0].value / old[0].value) / old[0].value
        check = check_change(old[0].value, new[0].value, stated, slack)
        findings.append({"stated_percent": stated, "from": old[0].text, "to": new[0].text, **check})
    return findings
