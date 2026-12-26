"""The verification pipeline: claim, evidence search, comparison, independence, status."""
from datetime import timedelta

from . import sources, stance
from .claims import describe, extract_claims
from .duplicates import normal
from .memory import Memory, now, utc
from .numbers import check_arithmetic
from .retrieval import Index
from .schemas import Document, Evidence, Result, Status

STRONG = ("official", "fact_checker")
OWN = "This is the claim's own source or a copy of it"
SAME_TIME = timedelta(days=2)  # reports further apart are not taken as one event
METHOD = ["keyword and meaning search", "language inference model with PRAMAAN's trained layer", "exact number, date and name checks",
          "source independence"]


def _origins(items):
    return {e.origin for e in items}


def decide(supporting, contradicting, related):
    """Turn sorted evidence into (status, explanation). Fixed rules, so that the same evidence always gives the same answer."""
    yes, no = _origins(supporting), _origins(contradicting)
    yes_strong = [e for e in supporting if e.source_type in STRONG]
    no_strong = [e for e in contradicting if e.source_type in STRONG]
    count = lambda n: f"{n} independent source{'s' if n != 1 else ''}"
    if yes and no:
        dated_yes = [t for e in supporting if (t := utc(e.published))]
        dated_no = [t for e in contradicting if (t := utc(e.published))]
        if (len(dated_yes) == len(supporting) and dated_no and max(dated_no) - max(dated_yes) > timedelta(days=1)
                and (no_strong or not yes_strong)):
            return Status.OUTDATED, "Older evidence supports the claim, but newer evidence says something else."
        return Status.CONFLICTING, f"{count(len(yes))} support the claim and {count(len(no))} contradict it. Both sides are kept."
    if yes:
        if yes_strong or len(yes) >= 2:
            return Status.VERIFIED, ("An official source or fact-checker confirms the claim." if yes_strong
                                     else f"{count(len(yes))} confirm the claim.")
        return Status.PARTIAL, "Only one independent source confirms the claim, and it is not an official one."
    if no:
        if no_strong or len(no) >= 2:
            return Status.CONTRADICTED, ("An official source or fact-checker contradicts the claim." if no_strong
                                         else f"{count(len(no))} contradict the claim.")
        return Status.UNVERIFIED, "One source contradicts the claim. That is not enough to call it false."
    if related:
        return Status.UNVERIFIED, "Related information was found, but it neither confirms nor contradicts the claim."
    return Status.INSUFFICIENT, "No related evidence was found. This does not mean that the claim is false."


class Pramaan:
    def __init__(self, memory=None):
        self.memory = memory or Memory()

    def check_text(self, text, **options):
        """Check every statement in a text. Statements that are not facts come back without a check."""
        return [self._check(c, **options) for c in extract_claims(text)]

    def check(self, claim, **options):
        """Check one statement as it stands.

        evidence: documents to use instead of the memory. own_url and own_source: where the claim comes from, which
        cannot confirm itself. skip_own leaves out other documents of that website
        too. claim_date: when the claim was made (ISO). record: keep the result in the memory.
        """
        found = describe([claim.strip()])
        if not found:
            raise ValueError("The claim is empty")
        return self._check(found[0], force=True, **options)

    def _check(self, claim, evidence=None, own_url="", own_source="", claim_date=None, skip_own=False, record=True, force=False, index=None):
        if not force and not claim.needs_check:
            return Result(claim=claim, status=Status.UNVERIFIED, checked_at=now(), method=["claim sorting"],
                          explanation=f"This is a statement of type '{claim.kind}', so there is no fact to check yet.")
        if evidence is not None:
            memory = Memory(":memory:")
            memory.add(evidence)
            index = Index(*memory.passages())
            memory.close()
        index = index or Index(*self.memory.passages())
        hits = index.search(claim.text)
        if skip_own:
            hits = [h for h in hits if sources.site_of(h[0]["url"]) != sources.site_of(own_url)]
        result = self._weigh(claim, hits, own_url, own_source, utc(claim_date))
        result.same_event = self._same_event(result.related, [r["text"] for r in index.rows if own_url and r["url"] == own_url], utc(claim_date))
        result.related = result.related[:5]
        before, fixed = self.memory.previous(claim.text), self.memory.correction(claim.text)
        if before and before["status"] != result.status.value:
            result.unresolved.append(f"The last check, on {before['checked'][:10]}, gave '{before['status']}'.")
        if fixed:
            result.unresolved.append(f"A person set this claim to '{fixed['status']}' on {fixed['made'][:10]}"
                                     + (f": {fixed['note']}" if fixed["note"] else "."))
        if record:
            self.memory.record(result)
        return result

    def _same_event(self, related, own_text, claim_date):
        """The other reports of the claim's event among those that neither confirm nor contradict it.

        The check is turned around: does the claim's own story confirm the other headline? When one of two reports
        confirms the other, both are about one event, even if the claim adds details that the other leaves out.
        """
        near = [e for e in related if own_text and e.title and e.relevance >= stance.CLOSE_SUPPORT and not any(OWN in n for n in e.notes)]
        near = [e for e in near if not (claim_date and (when := utc(e.published))) or abs(claim_date - when) <= SAME_TIME]
        return [e for e in near if any(side == "supports" for side, *_ in stance.judge(e.title, own_text, [e.relevance] * len(own_text)))]

    def _weigh(self, claim, hits, own_url, own_source, claim_date=None):
        best = {}  # only the passage that says most from each document
        own_site = sources.site_of(own_url)
        for (row, closeness), (side, sure, notes) in zip(hits, stance.judge(claim.text, [r["text"] for r, _ in hits], [c for _, c in hits])):
            if side == "contradicts" and claim_date and (when := utc(row["published"])) and claim_date - when > timedelta(days=1):
                side, notes = "neutral", notes + ["This source is older than the claim, so things may have changed since"]
            old = best.get(row["document"])
            if old is None or (side != "neutral", sure) > (old[1] != "neutral", old[2]):
                best[row["document"]] = (row, side, sure, closeness, list(notes))
        found = list(best.values())
        groups = sources.origins([Document(text=r["text"], title=r["title"] or "", url=r["url"], source=r["source"]) for r, *_ in found])
        own = {g for g, (r, *_) in zip(groups, found) if (own_url and sources.site_of(r["url"]) == own_site)
               or (own_source and r["source"].lower() == own_source.lower()) or (own_url and normal(claim.text) == normal(r["text"]))}
        sides = {"supports": [], "contradicts": [], "neutral": []}
        for (row, side, sure, closeness, notes), group in zip(found, groups):
            if group in own and side == "supports":
                side = "neutral"
                notes.append(OWN + ", so it cannot confirm the claim")
            sides[side].append(Evidence(
                text=row["text"], title=row["title"], url=row["url"], source=row["source"], source_type=sources.source_type(row["url"]),
                published=row["published"], stance=side, stance_confidence=round(sure, 3), relevance=round(closeness, 3), origin=group, notes=notes))
        for items in sides.values():
            items.sort(key=lambda e: (e.source_type in STRONG, e.stance_confidence if e.stance != "neutral" else e.relevance), reverse=True)
        yes, no, related = sides["supports"], sides["contradicts"], sides["neutral"]
        status, why = decide(yes, no, related)
        unresolved = [n for e in yes + no + related[:3] for n in e.notes]
        for finding in check_arithmetic(claim.text):
            if finding["agrees"] is False:
                unresolved.append(f"The claim's own numbers do not add up: from {finding['from']} to {finding['to']} is "
                                  f"{finding['actual_percent']:.1f}%, not {finding['stated_percent']:g}%.")
                if status is Status.VERIFIED:
                    status, why = Status.PARTIAL, why + " But the claim's own numbers do not add up."
        if claim.kind != "fact":
            unresolved.append(f"This is a statement of type '{claim.kind}'. Evidence can show that it was said, not that it will prove true.")
            if status is Status.VERIFIED and claim.kind != "question":
                status, why = Status.PARTIAL, why + f" But it is a statement of type '{claim.kind}', not an established fact."
        undated = sum(e.published is None for e in yes + no)
        if undated:
            unresolved.append(f"{undated} piece{'s' if undated > 1 else ''} of evidence give{'s' if undated == 1 else ''} no publication date.")
        strongest = [max(e.stance_confidence for e in side) for side in (yes, no) if side]
        return Result(claim=claim, status=status, explanation=why, supporting=yes, contradicting=no, related=related,
                      independent_support=len(_origins(yes)), independent_contradiction=len(_origins(no)),
                      confidence=min(strongest) if strongest else None, unresolved=list(dict.fromkeys(unresolved)), method=METHOD, checked_at=now())
