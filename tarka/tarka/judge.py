"""TARKA's judgement of a story: understand it, apply the rules, calculate the size, decide, then check the result."""

import math
from datetime import UTC, datetime, time, timedelta
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from . import __version__
from .estimate import INDICES, Estimator
from .rules import ORDER, RULES, run
from .schemas import (
    SCHEMA_VERSION,
    Check,
    Effect,
    Judgement,
    Kind,
    Market,
    Statement,
    Story,
    Verdict,
)
from .story import read

INDIA = ZoneInfo("Asia/Kolkata")
CLOSE = time(15, 30)
FILINGS = ["bseindia.com", "nseindia.com", "nseindia.in"]
NAMES = {"NIFTY": "NIFTY", "BANKNIFTY": "Bank Nifty", "SENSEX": "SENSEX"}
PRAMAAN_STATUSES = {"Verified", "Partially Verified", "Contradicted", "Conflicting Evidence", "Outdated", "Unverified", "Insufficient Evidence"}


def _host(url: str) -> str:
    try:
        return (urlsplit(url).hostname or "").lower()
    except ValueError:
        return ""


def _host_in(url: str, hosts: list[str]) -> bool:
    host = _host(url)
    return any(host == h or host.endswith("." + h) for h in hosts)


def acts_on(published: datetime | None) -> str:
    if published is None:
        return "not known, because the publication time is missing"
    local = published.astimezone(INDIA)
    if local.weekday() < 5 and local.time() < CLOSE:
        return f"the session of {local:%d %B %Y}, or the next one if the market was closed that day"
    return "the first session after " + f"{local:%d %B %Y}"


def last_close(at: datetime, holidays: list[str]) -> datetime:
    """When the market last closed. News since then is not in the prices yet, however old it is."""
    day = at.astimezone(INDIA)
    if day.time() < CLOSE:
        day -= timedelta(days=1)
    while day.weekday() > 4 or day.date().isoformat() in holidays:
        day -= timedelta(days=1)
    return datetime.combine(day.date(), CLOSE, INDIA)


class Tarka:
    def __init__(self, estimator: Estimator | None = None):
        self.numbers = estimator or Estimator()

    # --- one step at a time -------------------------------------------------------------------------------------

    def _status(self, story: Story) -> str | None:
        if story.check is None:
            return None
        if (version := story.check.get("schema_version")) != "1.0":
            raise ValueError(f"This is PRAMAAN contract {version!r}; TARKA knows 1.0")
        status = story.check.get("status")
        if status not in PRAMAAN_STATUSES:
            raise ValueError(f"PRAMAAN has no status {status!r}")
        return status

    def _size(self, seen: dict, titles: list[str], now: Market) -> tuple[dict[str, float], dict]:
        """Share of a normal session for each index, and what the numbers rest on."""
        n = self.numbers
        if seen["companies"]:
            flags = {k: 1.0 for k in seen["company_events"]}
            flags |= {"report": float(seen["form"] == "market_report"), "surprise": float(seen["surprise"]), "hedged": float(seen["hedged"])}
            answer = n.model.predict(titles, flags | {"stories": math.log1p(len(titles))})
            shares = {i: math.hypot(*(n.company(c, answer["variance"], i, now) for c in seen["companies"][:3])) for i in INDICES}
            return shares, {"model": answer}
        if seen["market_events"]:
            # A headline can carry two kinds, such as war and oil. They describe one event, so the larger counts, not the sum.
            shares = {i: max(math.sqrt(n.kind(k, i)["extra"]) for k in seen["market_events"]) for i in INDICES}
            main = max(seen["market_events"], key=lambda k: n.kind(k, "NIFTY")["extra"])
            return shares, {"kind": main, "measured": n.kind(main, "NIFTY")}
        return dict.fromkeys(INDICES, 0.0), {}

    def _by_size(self, share: float) -> Verdict:
        s = self.numbers.settings
        return Verdict.MATTERS if share >= s["matters_from"] else Verdict.WATCH if share >= s["watch_from"] else Verdict.NO

    # --- the judgement ------------------------------------------------------------------------------------------

    def judge(self, story: Story, now: Market | None = None, at: datetime | None = None, *, titles: list[str] | None = None, follows: str | None = None) -> Judgement:
        now, at = now or Market(), at or datetime.now(UTC)
        n = self.numbers
        bank = next((kind for host, kind in self.numbers.settings["central_banks"].items() if _host_in(story.url, [host])), None)
        seen = read(story.title, story.summary, bank)
        status = self._status(story)
        official = _host_in(story.url, n.settings["official_hosts"])
        old = bool(story.published and at - story.published > timedelta(hours=n.settings["old_after_hours"])
                   and story.published < last_close(at, n.settings["holidays"]))
        result = run(RULES, {**seen, "status": status, "official": official, "old": old, "filing": _host_in(story.url, FILINGS), "follows": bool(follows)})
        shares, basis = self._size(seen, titles or [story.title], now)
        largest = max(shares.values())
        by_size = self._by_size(largest)
        verdict = Verdict.CANNOT if status == "Contradicted" else result.limit(by_size)
        established = result.known.get("established", False)

        effects = {
            i: Effect(
                share_of_normal=round(shares[i], 3),
                points=round(shares[i] * n.normal(i, now) * n.level(i, now) * n.settings["usual_absolute_share"], 1),
                percent=round(shares[i] * n.normal(i, now) * n.settings["usual_absolute_share"] * 100, 3),
                weight=round(sum(n.weight(c, i) for c in seen["companies"][:3]), 4) if seen["companies"] else None,
            )
            for i in INDICES
        }
        topic = f"company:{seen['companies'][0]}" if seen["companies"] else f"market:{basis['kind']}" if basis.get("kind") else None
        judgement = Judgement(
            story=story.key, title=story.title, verdict=verdict, if_true=not established and verdict in (Verdict.MATTERS, Verdict.WATCH),
            reason="", topic=topic, leads=follows is None, same_topic_as=follows, form=seen["form"],
            companies=seen["companies"], market_events=seen["market_events"], company_events=seen["company_events"],
            effects=effects, acts_on=acts_on(story.published),
            statements=self._statements(story, seen, status, established, basis, result, now),
            missing=self._missing(story, seen, status, official, now),
            could_change=self._could_change(shares, basis, result, by_size, verdict, status),
            checks=[], rules=[r.name for r in result.fired],
            versions={"tarka": __version__, "reaction_model": n.model.version, "prices_as_of": n.market["as_of"], "contract": SCHEMA_VERSION},
            judged_at=at,
        )
        judgement.reason = self._reason(judgement, result, by_size, status, basis)
        return self._review(judgement, now)

    def judge_all(self, stories: list[Story], now: Market | None = None, at: datetime | None = None) -> list[Judgement]:
        """Judge a batch. Stories on one topic count as one event, and the most direct one leads."""
        at = at or datetime.now(UTC)
        first = [self.judge(s, now, at) for s in stories]
        groups: dict[str, list[int]] = {}
        for i, j in enumerate(first):
            if j.topic and j.verdict in (Verdict.MATTERS, Verdict.WATCH):
                groups.setdefault(j.topic, []).append(i)
        out = list(first)
        for topic, members in groups.items():
            fresh = [i for i in members if "old-news" not in first[i].rules]
            titles = [stories[i].title for i in fresh] if topic.startswith("company:") else None

            def direct(i: int) -> tuple:
                j, when = first[i], stories[i].published
                return ORDER.index(j.verdict), not j.if_true, max(e.share_of_normal for e in j.effects.values()), when.timestamp() if when else 0.0

            lead = max(members, key=direct)
            for i in members:
                if i != lead:
                    out[i] = self.judge(stories[i], now, at, follows=stories[lead].key)
                elif titles and len(titles) > 1 and i in fresh:
                    ordered = [stories[i].title, *(t for t in titles if t != stories[i].title)]
                    out[i] = self.judge(stories[i], now, at, titles=ordered[:20])
        return out

    # --- the explanation ----------------------------------------------------------------------------------------

    def _statements(self, story, seen, status, established, basis, result, now) -> list[Statement]:
        n, out = self.numbers, []
        named = "" if story.source.startswith("http") else story.source  # SANKALAN gives the address of the feed
        source = named or _host(story.url).removeprefix("www.") or "an unnamed source"
        if established:
            out.append(Statement(kind=Kind.FACT, text=story.title, basis="official source" if result.known["official"] else "PRAMAAN: Verified"))
        else:
            out.append(Statement(kind=Kind.HYPOTHESIS, text=story.title, basis=f"reported by {source}; PRAMAAN: {status or 'not asked'}"))
        for c in seen["companies"][:3]:
            parts = [f"{n.weight(c, i):.1%} of {NAMES[i]}" for i in INDICES if n.weight(c, i) >= 0.0005]
            if parts:
                out.append(Statement(kind=Kind.FACT, text=f"{c} is {', '.join(parts)}.", basis=f"calculated from prices up to {n.market['as_of']}"))
        if model := basis.get("model"):
            out.append(Statement(
                kind=Kind.FACT,
                text=f"After headlines like this, the share made an unusually large move in about {model['probability']:.0%} of cases, against {model['usual']:.0%} for all news about index members.",
                basis=f"{n.model.version}, trained on 2020-2023" + (f"; main signs: {', '.join(t for t, _ in model['reasons'][:4])}" if model["reasons"] else ""),
            ))
        if kind := basis.get("kind"):
            known, m = n.assumed["kinds"][kind], basis["measured"]
            out.append(Statement(kind=Kind.ASSUMPTION, text=known["reach"], basis="config/market_events.json"))
            out.append(Statement(
                kind=Kind.FACT,
                text=(f"In {m['days']} sessions with news about this ({known['name']}), NIFTY's moves had {abs(m['measured']):.0%} {'more' if m['measured'] >= 0 else 'less'} variance than normal, give or take {m['error']:.0%}."
                      if m["measured"] is not None else f"Only {m['days']} sessions with such news were found, too few to measure."),
                basis="models/impact.json, 2020-2024",
            ))
            out.append(Statement(kind=Kind.ASSUMPTION, text=f"Before measuring, {known['expected_extra']:.0%} more variance was assumed. The estimate combines both.", basis="config/market_events.json"))
        out += [Statement(kind=Kind.CONCLUSION, text=r.because, basis=f"rule {r.name}") for r in result.fired]
        return out

    def _missing(self, story, seen, status, official, now) -> list[str]:
        out = []
        if status is None and not official:
            out.append("Whether the report is true: PRAMAAN was not asked.")
        elif status in ("Unverified", "Insufficient Evidence", "Partially Verified") and not official:
            out.append("Independent confirmation of the report.")
        if story.published is None:
            out.append("When it was published.")
        if now.vix is None:
            out.append(f"India VIX today. The size of a normal session is from {self.numbers.market['as_of']}.")
        if lacking := [NAMES[i] for i in INDICES if i not in now.levels]:
            out.append(f"Current level of {', '.join(lacking)}. The points use the level of {self.numbers.market['as_of']}.")
        if seen["companies"] or seen["market_events"]:
            out.append("What the market expected beforehand. A result that everyone expected moves little.")
        return out

    def _could_change(self, shares, basis, result, by_size, verdict, status) -> list[str]:
        """Sensitivity: what the verdict would be if the size were wrong, or a limit fell away."""
        out, largest = [], max(shares.values())
        if verdict is Verdict.CANNOT:
            return ["If PRAMAAN's contradiction turns out to be wrong, judge the story again."]
        if not largest:
            return out
        if m := basis.get("measured"):
            error = m["error"] or self.numbers.assumed["how_sure"]
            low, high = (math.sqrt(max(0.0, m["extra"] + d)) for d in (-error, error))
            source = "the uncertainty of the measurement"
        else:
            low, high, source = largest * 0.6, largest * 1.4, "an effect 40% smaller or larger"
        ends = [result.limit(self._by_size(x)) for x in (low, high)]
        if set(ends) == {verdict}:
            out.append(f"The verdict stays the same within {source}.")
        else:
            for end, word in zip(ends, ("smaller", "larger")):
                if end is not verdict:
                    out.append(f"It would become “{end}” if the effect is {word}, which is possible within {source}.")
        if ORDER.index(verdict) < ORDER.index(by_size):
            limits = [r.name for r in result.fired if r.ceiling is result.ceiling]
            out.append(f"By size alone it would be “{by_size}”. It is held lower by: {', '.join(limits)}.")
        return out

    def _reason(self, j: Judgement, result, by_size, status, basis) -> str:
        if j.verdict is Verdict.CANNOT:
            return "PRAMAAN found evidence that contradicts this report, so no conclusion is drawn from it."
        if (by := [r for r in result.fired if r.ceiling is result.ceiling]) and ORDER.index(j.verdict) < ORDER.index(by_size) or (by and j.verdict is Verdict.NO):
            text = by[0].because
        elif j.companies:
            top = max(j.effects, key=lambda i: j.effects[i].share_of_normal)
            e = j.effects[top]
            if not e.weight:
                return f"{j.companies[0]} is no longer in the three indices."
            text = f"{j.companies[0]} is {e.weight:.1%} of {NAMES[top]}" if len(j.companies) == 1 else f"{', '.join(j.companies[:3])} are {e.weight:.1%} of {NAMES[top]}"
            text += f". After news like this, its own move typically shifts {NAMES[top]} by about {e.points:.0f} points, up or down."
        else:
            known = self.numbers.assumed["kinds"][basis["kind"]]
            text = f"{known['reach']} Such news typically adds a move of about {j.effects['NIFTY'].points:.0f} NIFTY points, up or down."
        return ("If the report is true: " + text) if j.if_true and j.verdict is Verdict.MATTERS else text

    # --- self-evaluation ----------------------------------------------------------------------------------------

    def _review(self, j: Judgement, now: Market) -> Judgement:
        """Check the finished answer again by other routes. If a check fails, withdraw the verdict and say why."""
        n, s = self.numbers, self.numbers.settings
        checks = []
        for i in INDICES:
            total = sum(n.market["indices"][i]["weights"].values())
            checks.append(Check(name=f"weights of {NAMES[i]} add up", passed=abs(total - 1) < 0.02, detail=f"{total:.2%}"))
        wrong = [i for i, e in j.effects.items() if abs(e.points - e.percent / 100 * n.level(i, now)) > max(0.6, 0.0005 * n.level(i, now) / 100)]
        checks.append(Check(name="points agree with percent and level", passed=not wrong, detail=", ".join(wrong)))
        finite = all(math.isfinite(e.points) and 0 <= e.share_of_normal < 3 for e in j.effects.values())
        checks.append(Check(name="sizes are possible", passed=finite))
        largest = max(e.share_of_normal for e in j.effects.values())
        checks.append(Check(name="“Matters” only for a large enough effect", passed=j.verdict is not Verdict.MATTERS or largest >= s["matters_from"] - 0.001))
        claimed = [x for x in j.statements if x.kind is Kind.FACT and x.text == j.title]
        sure = {"official", "checked"} & set(j.rules)
        checks.append(Check(name="an unconfirmed report is not called a fact", passed=bool(sure) or (not claimed and (j.if_true or j.verdict in (Verdict.NO, Verdict.CANNOT)))))
        j.checks = checks
        if failed := [c.name for c in checks if not c.passed]:
            j.corrected = f"The verdict was “{j.verdict}”. It was withdrawn because a check failed: {'; '.join(failed)}."
            j.verdict, j.if_true, j.reason = Verdict.CANNOT, False, "TARKA's own check found an error in this judgement."
        return j
