"""The rule engine. Rules add to what is known until no rule can add more (forward chaining).

A rule never sets the verdict. It sets a ceiling (the verdict can be no higher) or a floor (no lower), so the outcome does
not depend on the order of the rules. When a floor and a ceiling disagree, the ceiling wins, because it is the careful one.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from .schemas import Verdict

ORDER = [Verdict.NO, Verdict.WATCH, Verdict.MATTERS]
Known = dict[str, Any]


@dataclass(frozen=True)
class Rule:
    name: str
    when: Callable[[Known], bool]
    because: str
    adds: Known = field(default_factory=dict)
    ceiling: Verdict | None = None
    floor: Verdict | None = None


@dataclass
class Outcome:
    known: Known
    fired: list[Rule]

    @property
    def ceiling(self) -> Verdict:
        return min((r.ceiling for r in self.fired if r.ceiling), key=ORDER.index, default=Verdict.MATTERS)

    @property
    def floor(self) -> Verdict:
        return max((r.floor for r in self.fired if r.floor), key=ORDER.index, default=Verdict.NO)

    def limit(self, verdict: Verdict) -> Verdict:
        return min(max(verdict, self.floor, key=ORDER.index), self.ceiling, key=ORDER.index)


def run(rules: list[Rule], known: Known) -> Outcome:
    known, fired, left = dict(known), [], list(rules)
    while ready := [r for r in left if r.when(known)]:
        for rule in ready:
            for key, value in rule.adds.items():
                if known.get(key, value) != value:
                    raise ValueError(f"Rule {rule.name} contradicts what is known about {key}")
                known[key] = value
            fired.append(rule)
            left.remove(rule)
    return Outcome(known, fired)


RULES = [
    Rule("not-news", lambda k: k["form"] in ("tips", "routine_filing", "ipo"), "It is a tip, a preview, a routine notice or a new listing, not an event that moves an index.", {"cause": False}, ceiling=Verdict.NO),
    Rule("already-moved", lambda k: k["form"] == "market_report", "It reports a price move that has already happened. The news behind it may matter, but this story comes after it.", {"cause": False}, ceiling=Verdict.WATCH),
    Rule("no-channel", lambda k: not k["companies"] and not k["market_events"], "It names no member of the three indices and no kind of news that reaches the whole market.", {"channel": None}, ceiling=Verdict.NO),
    Rule("through-company", lambda k: bool(k["companies"]), "It is about a company that counts in the indices, so its share price moves them.", {"channel": "company"}),
    Rule("through-market", lambda k: bool(k["market_events"]) and not k["companies"], "It is a kind of news that reaches all companies.", {"channel": "market"}),
    Rule("keep-in-view", lambda k: k.get("channel") == "market" and k["form"] == "event" and not k["old"] and not k["from_summary"], "News that reaches the whole market is worth watching, even when past moves after it were small.", floor=Verdict.WATCH),
    Rule("narrow", lambda k: k["narrow"], "It concerns one firm, one product or one kind of institution, not the whole market.", ceiling=Verdict.WATCH),
    Rule("bank-notice", lambda k: k["bank_notice"], "It is a speech or notice of a central bank abroad, not its decision on interest rates.", ceiling=Verdict.WATCH),
    Rule("bank-only-named", lambda k: k["bank_only_named"], "It names a central bank, but no decision on interest rates, liquidity, bank capital or lending.", ceiling=Verdict.WATCH),
    Rule("not-yet", lambda k: k["hedged"], "The headline tells of something that may happen, or asks a question. Nothing has happened yet.", ceiling=Verdict.WATCH),
    Rule("old-news", lambda k: k["old"], "It is more than three days old, so prices have had time to react.", ceiling=Verdict.WATCH),
    Rule("company-in-summary", lambda k: k["from_summary"] and k.get("channel") == "company", "Only the summary, not the headline, names the company. It is probably not the main point.", ceiling=Verdict.WATCH),
    Rule("topic-in-summary", lambda k: k["from_summary"] and k.get("channel") == "market", "Only the summary mentions a subject that reaches the market. The story is about something else.", ceiling=Verdict.NO),
    Rule("filing-of-another-company", lambda k: k["filing"] and (k["from_summary"] or not k["companies"]), "It is a filing by a company that is not in the indices.", {"cause": False}, ceiling=Verdict.NO),
    Rule("same-topic", lambda k: k["follows"], "Another story in this batch is the main one on the same topic.", ceiling=Verdict.WATCH),
    Rule("official", lambda k: k["official"], "It comes from the official source itself.", {"established": True}),
    Rule("checked", lambda k: k["status"] == "Verified" and not k["official"], "PRAMAAN verified it.", {"established": True}),
    Rule("not-established", lambda k: not k["official"] and k["status"] not in ("Verified", "Contradicted"), "Nobody has confirmed it, so everything that follows holds only if it is true.", {"established": False}),
    Rule("disputed", lambda k: k["status"] == "Conflicting Evidence", "PRAMAAN found evidence for it and against it.", ceiling=Verdict.WATCH),
    Rule("outdated", lambda k: k["status"] == "Outdated", "PRAMAAN found that it is out of date.", ceiling=Verdict.WATCH),
]
