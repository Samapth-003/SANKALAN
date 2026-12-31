"""Rules that find dated facts in English market news: who holds a post, policy rates, results, acquisitions.

The rules prefer to find nothing over finding something wrong. A sentence that hedges ("may appoint", "sources said")
gives no fact. Applications that know their facts should send them, and then these rules are not used.
"""

import re
from collections.abc import Iterator
from datetime import date

from .models import Category, Entity, Fact, RelationKind
from .text import DATE, MONEY, PERCENT, find_date, find_period, name_key

_ROLES = {
    "chief_executive": r"chief executive officer|chief executive|ceo",
    "managing_director": r"managing director|md",
    "chief_financial_officer": r"chief financial officer|cfo",
    "chief_operating_officer": r"chief operating officer|coo",
    "chairman": r"chairman|chairperson|chairwoman",
    "governor": r"governor",
}
_SEATS = {  # posts that several people hold together
    "independent_director": r"independent director",
    "whole_time_director": r"whole[- ]?time director",
    "executive_director": r"(?<!non-)(?<!non )executive director",
    "director": r"director",
}
_OFFICERS = _ROLES | {
    "company_secretary": r"company secretary",
    "compliance_officer": r"compliance officer",
}
_STATE_METRICS = {
    "reverse_repo_rate": r"reverse repo rate",
    "repo_rate": r"(?<!reverse )repo rate",
    "cash_reserve_ratio": r"cash reserve ratio|crr",
    "bank_rate": r"bank rate",
}
_FOREIGN_RATES = {  # as a question names them; the statements of these banks are read by their own rules below
    "federal_funds_rate": r"federal funds rate|fed(?:eral reserve)?(?:'s)?\s+(?:policy\s+|interest\s+)?rates?",
    "deposit_facility_rate": r"deposit (?:facility )?rate|ecb(?:'s)?\s+(?:policy\s+|interest\s+)?rates?",
    "main_refinancing_rate": r"(?:main )?refinancing rate",
    "marginal_lending_rate": r"marginal lending rate",
}
_OTHER = {
    "forex_reserves": r"(?:forex|foreign exchange) reserves",
    "sebi_order": r"sebi(?:'s)?\s+(?:\w+\s+)?(?:orders?|actions?|proceedings?)",
}
# Whom a question means when it names nobody.
DEFAULT_SUBJECT = (
    dict.fromkeys(("reverse_repo_rate", "repo_rate", "cash_reserve_ratio", "bank_rate"), "rbi")
    | dict.fromkeys(("gdp_growth", "wholesale_inflation", "consumer_inflation", "forex_reserves"), "india")
    | {"federal_funds_rate": "us fed"}
    | dict.fromkeys(("deposit_facility_rate", "main_refinancing_rate", "marginal_lending_rate"), "ecb")
)
_COUNTRY_METRICS = {
    "gdp_growth": r"gdp growth",
    "wholesale_inflation": r"wpi inflation|wholesale inflation",
    "consumer_inflation": r"cpi inflation|retail inflation|consumer inflation",
}
_COMPANY_METRICS = {
    "net_profit": r"net profit|net loss|profit after tax|pat",
    "revenue": r"revenue(?: from operations)?|total income",
    "operating_profit": r"ebitda|operating profit",
}


def _either(table: dict[str, str]) -> str:
    return "(?:" + "|".join(table.values()) + ")"


_ROLE = rf"(?i:{_either(_ROLES)})"
_POSTS = rf"(?P<posts>{_ROLE}(?:\s*(?i:and|&|cum|,)\s*{_ROLE})*)\b"
_LEAD = r"(?:(?i:its|the|a)\s+)?(?:(?i:new|next|interim|acting|full-time)\s+)*"
_WORD = r"[A-Z][\w&.’'-]*"
_ORG = rf"(?P<org>{_WORD}(?:\s+(?:(?:of|and|&)\s+)?{_WORD}){{0,6}})"
_PERSON = r"(?:(?:Mr|Ms|Mrs|Dr|Shri|Smt)\.?\s+)?(?P<person>[A-Z][\w.’'-]*(?:\s+[A-Z][\w.’'-]*){1,3})"
_LEAVES = r"(?:has\s+|have\s+)?(?:resign(?:s|ed)|step(?:s|ped)\s+down|quits?|retire[sd])"
_AS = r"(?:as|to\s+the\s+post\s+of|to)"

_STARTS = [
    re.compile(
        rf"{_ORG}\s+(?:has\s+|have\s+)?(?:(?:re-?)?appoint(?:s|ed)|name[sd]|elevate[sd]|promote[sd])\s+{_PERSON}\s+{_AS}\s+{_LEAD}{_POSTS}"
    ),
    re.compile(
        rf"{_ORG}(?:'s|’s)?\s+(?:[a-z]+\s+){{0,3}}approve[sd]\s+(?:the\s+)?(?:re-?)?appointment\s+of\s+{_PERSON}\s+as\s+{_LEAD}{_POSTS}"
    ),
    re.compile(
        rf"{_PERSON}\s+(?:(?:has\s+been|was|is|were)\s+)?(?:(?:re-?)?appointed|named|elevated)\s+(?:{_AS}\s+)?{_LEAD}{_POSTS}\s+(?:of|at)\s+{_ORG}"
    ),
    re.compile(
        rf"{_PERSON}\s+(?:has\s+)?(?:t(?:akes|ook|aken)\s+(?:over|charge)|assume[sd]\s+(?:charge|office))\s+as\s+{_LEAD}{_POSTS}\s+(?:of|at)\s+{_ORG}"
    ),
]
_ENDS = [
    re.compile(rf"{_PERSON}\s+{_LEAVES}\s+(?:as|from\s+the\s+post\s+of)\s+{_LEAD}{_POSTS}\s+(?:of|at)\s+{_ORG}"),
    re.compile(rf"{_ORG}(?:'s|’s)?\s+{_POSTS}\s+{_PERSON}\s+{_LEAVES}"),
]
_HOLDS = [
    re.compile(rf"{_ORG}(?:'s|’s)?\s+{_POSTS}\s+{_PERSON}\s+(?:said|says|told|added|expects|noted)\b"),
    re.compile(rf"{_PERSON},\s+{_LEAD}{_POSTS}\s+(?:of|at)\s+(?:the\s+)?{_ORG}"),
]
# How companies tell the stock exchanges. The company is named in the title: "Example Ltd (512345)" or "Example Limited: Resignation".
_COMPANY_TITLE = re.compile(r"^(?P<org>[A-Z][^:(\n]{1,120}?\b(?:Ltd|Limited))\b[^\w\n]*?(?:\(\d{6}\)|:)")
_NOTICE = re.compile(
    rf"(?P<event>(?i:(?:re-?)?appointment|resignation|cessation))\s+of\s+{_PERSON}\s*(?:\([^)]*\)\s*)?"
    r"(?:,\s*)?(?:from\s+the\s+post\s+of|as)\s+(?P<post>[^.;]{3,120})"
)
_ACQUIRES = re.compile(
    rf"{_ORG}\s+(?:has\s+)?(?:acquire[sd]|bought|buys)\s+(?P<other>{_WORD}(?:\s+{_WORD}){{0,4}})(?=\s*(?:[.,;]|$|for\b|in\b|from\b))"
)
_HEDGE = re.compile(
    r"\b(?:may|might|could|likely|reportedly|rumou?rs?|den(?:y|ies|ied)|plans?|consider(?:s|ing)?|propos(?:es?|ed|al)|"
    r"not|former|ex-|sources|expected|speculation|whether|if|seeks?|recommends?|forecasts?|estimates?|projects)\b|\?",
    re.I,
)
_FROM = re.compile(r"(?:with\s+effect\s+from|w\.?\s?e\.?\s?f\.?|effective(?:\s+from)?|starting|beginning|from)\s+(?:the\s+)?$", re.I)
_ON = re.compile(r"\bon\s+$", re.I)
_FED = re.compile(
    r"target range for the federal funds rate\b[^;]{0,60}?\b(?:to|at)\s+(?P<low>\d+(?:-\d/\d)?) to (?P<high>\d+(?:-\d/\d)?) percent"
)
_ECB = re.compile(
    r"interest rates? on the deposit facility, the main refinancing operations and the marginal lending facility will"
    r"[^.%]{0,40}?\b(?:to|at) (?P<deposit>\d\.\d\d)%, (?P<main>\d\.\d\d)% and (?P<marginal>\d\.\d\d)%"
)
_RESERVES = re.compile(
    r"Foreign Exchange Reserves\*?\s*\n[^\n]*?As on (?P<day>[A-Z][a-z]+\.? \d{1,2}, \d{4})(?:[^\n]*\n){1,5}?"
    r"1 Total Reserves \| [\d,]+ \| (?P<usd>[\d,]+)"
)
_SEBI_ORDER = re.compile(
    r"^(?P<order>(?:[A-Z][\w-]+ ){0,4}Order)\b[^\n]{0,150}?\bin the matter of "
    r"(?P<name>[A-Z][\w.&'’-]*(?: (?:[A-Z][\w.&'’-]*|of|and(?= [A-Z])|&))*)"
)
_CHANGED = re.compile(r"\b(?:cuts?|reduce[sd]?|lower(?:s|ed)?|raise[sd]?|hike[sd]?|increase[sd]?)\b", re.I)
_LINK = r"(?:[^.;]|\.(?=\d)){0,60}?\b(?:to|at|of|was|is|stood at|stands at)\s+"
_SENTENCE = re.compile(r"(?<=[.!?])(?<!\bRs\.)(?<!\be\.f\.)(?<!\bLtd\.)(?<!\bMr\.)(?<!\bMs\.)(?<!\bDr\.)\s+(?=[A-Z₹])|\n+")
_NOISE = re.compile(r"^(?:The|A|An|In|On|At|And|But|Breaking|Update)\s+")
_TRAILING = re.compile(r"(?:'s|’s)?(?:\s+(?:Q[1-4]|FY\s?\d{2,4}))*$")


def _organisation(text: str) -> str:
    return _TRAILING.sub("", _NOISE.sub("", text)).strip(" ,.'’")


def _start_day(tail: str, published: date | None, on_counts: bool) -> date | None:
    for m in DATE.finditer(tail):
        before = tail[: m.start()]
        if (_FROM.search(before) or (on_counts and _ON.search(before))) and (span := find_date(m[0], published)):
            return span.start
    return None


def _posts(text: str) -> list[str]:
    return [name for name, pattern in _ROLES.items() if re.search(rf"\b(?:{pattern})\b", text, re.I)]


def _hedged(sentence: str, match: re.Match[str]) -> bool:
    near = sentence[max(0, match.start() - 40) : match.end() + 3]
    return bool(_HEDGE.search(near) or re.search(r"\b(?:sources said|reportedly|den(?:y|ies|ied))\b", sentence, re.I))


def _people(sentence: str, published: date | None) -> Iterator[Fact]:
    for patterns, meaning in ((_STARTS, "start"), (_ENDS, "end"), (_HOLDS, "holds")):
        for pattern in patterns:
            for m in pattern.finditer(sentence):
                organisation = _organisation(m["org"])
                if _hedged(sentence, m) or not organisation:
                    continue
                day = None
                if meaning != "holds":
                    took_over = "took" in m[0] or "takes" in m[0] or "assume" in m[0]
                    day = _start_day(sentence[m.end() :], published, took_over)
                if meaning == "end" and day is None:
                    day = published  # "resigned", without a date: it ends no later than the report
                    if day is None:
                        continue
                for post in _posts(m["posts"]):
                    yield Fact(
                        subject=organisation,
                        relation=post,
                        value=m["person"].strip(" .,"),
                        valid_from=day if meaning == "start" else None,
                        valid_to=day if meaning == "end" else None,
                    )


def _notices(sentence: str, company: str, published: date | None) -> Iterator[Fact]:
    for m in _NOTICE.finditer(sentence):
        if _HEDGE.search(m[0].replace("Non-", "").replace("non-", "")):
            continue
        # The post ends where the sentence goes on to the company, the date or the next person.
        post = re.split(r"\b(?:of the|with effect|w\.?e\.?f|and (?:re)?(?:appointment|resignation|cessation))\b", m["post"], flags=re.I)[0]
        starts = "appointment" in m["event"].lower()
        day = _start_day(sentence[m.start("post") :], published, False) or (None if starts else published)
        if day is None and not starts:
            continue
        for table, kind in ((_OFFICERS, RelationKind.STATE), (_SEATS, RelationKind.MULTI)):
            named = [name for name, pattern in table.items() if re.search(rf"\b(?:{pattern})\b", post, re.I)]
            if named:
                for name in named if table is _OFFICERS else named[:1]:
                    yield Fact(
                        subject=company,
                        relation=name,
                        value=m["person"].strip(" .,"),
                        kind=kind,
                        valid_from=day if starts else None,
                        valid_to=None if starts else day,
                    )
                break


def _numbers(sentence: str, published: date | None) -> Iterator[Fact]:
    if _HEDGE.search(sentence):
        return
    for relation, metric in _STATE_METRICS.items():
        if m := re.search(rf"\b(?:{metric})\b{_LINK}(?P<value>{PERCENT.pattern.replace('?P<number>', '')})", sentence, re.I):
            changed = published if _CHANGED.search(sentence) else None  # a change starts when it is announced
            yield Fact(subject="RBI", relation=relation, value=_percent(m["value"]), valid_from=changed)
    period = find_period(sentence)
    if not period:
        return  # a figure without its period cannot be compared with anything
    for relation, metric in _COUNTRY_METRICS.items():
        if m := re.search(rf"\b(?:{metric})\b{_LINK}(?P<value>{PERCENT.pattern.replace('?P<number>', '')})", sentence, re.I):
            yield Fact(subject="India", relation=relation, value=_percent(m["value"]), kind=RelationKind.FIGURE, period=period)
    organisation = re.match(_ORG, sentence)
    name = _organisation(organisation["org"]) if organisation else ""
    if not name:
        return
    money = re.sub(r"\?P<\w+>", "", MONEY.pattern)
    for relation, metric in _COMPANY_METRICS.items():
        if m := re.search(rf"\b(?P<metric>{metric})\b{_LINK}(?P<value>{money})", sentence, re.I):
            loss = "loss" in m["metric"].lower()
            standalone = "_standalone" if re.search(r"\bstandalone\b", sentence, re.I) else ""
            value = re.sub(r"^(?:₹|Rs\.?|INR)\s?", "Rs ", m["value"].strip(), flags=re.I)
            yield Fact(
                subject=name,
                relation=relation + standalone,
                value="-" + value if loss else value,
                kind=RelationKind.FIGURE,
                period=period,
            )


def _statements(text: str, published: date | None) -> Iterator[Fact]:
    """Facts that central banks and SEBI state in a fixed form, which runs over more than one sentence or a table."""
    changed = r"\b(?:raise|lower|reduce|increase|decrease|cut)[ds]?\b"
    if m := _FED.search(text):
        low, high = (_fraction(m[g]) for g in ("low", "high"))
        day = published if re.search(changed, text[max(0, m.start() - 60) : m.end()]) else None
        yield Fact(subject="US Fed", relation="federal_funds_rate", value=f"{low:.2f}% to {high:.2f}%", valid_from=day)
    if m := _ECB.search(text):
        day = _start_day(text[m.end() : m.end() + 80], published, False)
        for group, relation in (
            ("deposit", "deposit_facility_rate"),
            ("main", "main_refinancing_rate"),
            ("marginal", "marginal_lending_rate"),
        ):
            yield Fact(subject="ECB", relation=relation, value=f"{m[group]}%", valid_from=day)
    if (m := _RESERVES.search(text)) and (span := find_date(m["day"])):
        value = f"US$ {int(m['usd'].replace(',', '')):,} million"
        yield Fact(subject="India", relation="forex_reserves", value=value, kind=RelationKind.FIGURE, period=str(span.start))
    if (m := _SEBI_ORDER.match(text)) and name_key(m["name"]) and not m["name"].lower().startswith("certain"):
        yield Fact(subject=_organisation(m["name"]), relation="sebi_order", value=m["order"], kind=RelationKind.MULTI)


def _fraction(text: str) -> float:
    whole, _, part = text.partition("-")
    top, _, bottom = part.partition("/")
    return int(whole) + (int(top) / int(bottom) if bottom else 0)


def _percent(text: str) -> str:
    m = PERCENT.search(text)
    assert m  # noqa: S101 - the caller matched the same pattern
    return f"{m['number']}%"  # as written: 5.00% says more than 5%


def extract(text: str, published: date | None = None) -> tuple[list[Fact], list[Entity]]:
    """Facts and names in a text. `published` gives a year to dates such as '1 June'."""
    facts: dict[tuple[object, ...], Fact] = {}
    names: dict[str, Entity] = {}
    text = text[:200_000]
    statements = list(_statements(text, published))
    title = _COMPANY_TITLE.match(text)
    company = _organisation(title["org"]) if title else ""
    for number, sentence in enumerate(_SENTENCE.split(text[:50_000])):
        found = [*(statements if number == 0 else ()), *_people(sentence, published), *_numbers(sentence, published)]
        if company:
            found += _notices(sentence, company, published)
        for m in _ACQUIRES.finditer(sentence):
            if not _hedged(sentence, m) and (buyer := _organisation(m["org"])):
                other = _organisation(m["other"])
                found.append(Fact(subject=buyer, relation="acquired", value=other, kind=RelationKind.MULTI))
        for fact in found:
            facts.setdefault((name_key(fact.subject), fact.relation, name_key(fact.value), fact.period), fact)
            names.setdefault(name_key(fact.subject), Entity(name=fact.subject, type="organisation"))
            if fact.relation in _OFFICERS | _SEATS:
                names.setdefault(name_key(fact.value), Entity(name=fact.value, type="person"))
            elif fact.relation == "acquired":
                names.setdefault(name_key(fact.value), Entity(name=fact.value, type="organisation"))
        for m in re.finditer(rf"{_WORD}(?:\s+{_WORD})+|\b[A-Z]{{2,}}\b", sentence):
            name = _organisation(m[0])
            if len(name) > 1 and name_key(name) and not _posts(name) and not DATE.search(name):
                names.setdefault(name_key(name), Entity(name=name))
    return list(facts.values())[:200], list(names.values())[:100]


def asked_relations(query: str) -> list[str]:
    """The relations that a question is about."""
    tables = _OFFICERS | _SEATS | _STATE_METRICS | _FOREIGN_RATES | _OTHER | _COUNTRY_METRICS | _COMPANY_METRICS
    found = [name for name, pattern in tables.items() if re.search(rf"\b(?:{pattern})\b", query, re.I)]
    if len(found) > 1 and "director" in found:  # "independent director" also holds the word "director"
        found.remove("director")
    if "standalone" in query.lower():
        found = [f"{name}_standalone" if name in _COMPANY_METRICS else name for name in found]
    return found


def classify(text: str, *, session: bool, steps: bool, sourced: bool) -> Category:
    """What kind of memory this is, when the caller did not say. The caller knows better: say it where possible."""
    if steps:
        return Category.PROCEDURAL
    if session:
        return Category.WORKING
    if sourced or re.search(r"\b(?:today|yesterday|this morning|last (?:week|night)|said|announced|reported)\b", text, re.I):
        return Category.EPISODIC
    if re.search(r"^(?:how to\b|step 1\b|to \w+[^.]*, first\b)", text.strip(), re.I):
        return Category.PROCEDURAL
    if re.search(r"\b(?:is|are|means|has|have|was|were|always|never)\b", text, re.I):
        return Category.SEMANTIC
    return Category.EPISODIC
