"""From claims to a timeline. Nothing here is stored: the timeline is worked out from the claims each time.

So a report that arrives late, a correction, or a question about what was known on an earlier day needs no repair of
old rows, and no claim is ever overwritten.
"""

from dataclasses import dataclass, field
from datetime import date, datetime

from .models import Claimed, Conflict, Interval, RelationKind, Timeline, Verification
from .text import same_value

_RANK = {
    Verification.VERIFIED: 3,
    Verification.PARTIAL: 2,
    Verification.UNVERIFIED: 1,
    Verification.CONFLICTING: 1,
    Verification.OUTDATED: 0,
    Verification.CONTRADICTED: -1,
}


@dataclass(frozen=True)
class Claim:
    memory_id: str
    version: int
    subject: str
    value: str
    value_key: str
    valid_from: date | None
    valid_to: date | None
    seen: date  # the day it was published, or first seen
    observed_at: datetime
    source: str
    content_sha256: str
    verification: Verification

    @property
    def rank(self) -> int:
        return _RANK[self.verification]


@dataclass
class _Segment:
    claims: list[Claim]
    start: date | None
    stated: bool
    end: date | None = None
    disputed: bool = False
    key: str = field(init=False)

    def __post_init__(self) -> None:
        self.key = self.claims[0].value_key

    @property
    def rank(self) -> int:
        return max(c.rank for c in self.claims)

    def interval(self) -> Interval:
        best = max(self.claims, key=lambda c: c.rank)
        texts: dict[str, str] = {}
        for c in self.claims:  # the same text on two websites is one report
            texts.setdefault(c.content_sha256, c.source)
        return Interval(
            value=self.claims[0].value,
            valid_from=self.start,
            valid_to=self.end,
            start_stated=self.stated,
            disputed=self.disputed,
            verification=best.verification,
            independent_sources=len(set(texts.values())),
            claims=[
                Claimed(
                    memory_id=c.memory_id,
                    version=c.version,
                    source=c.source,
                    observed_at=c.observed_at,
                    verification=c.verification,
                )
                for c in self.claims
            ],
        )


def build(relation: str, period: str, kind: RelationKind, claims: list[Claim]) -> Timeline:
    kept = [c for c in claims if c.rank >= 0]
    rejected = [_Segment([c], c.valid_from, c.valid_from is not None, c.valid_to) for c in claims if c.rank < 0]
    conflicts: list[Conflict] = []
    subject = claims[0].subject

    def conflict(reason: str, *segments: _Segment) -> None:
        conflicts.append(
            Conflict(
                subject=subject,
                relation=relation,
                period=period,
                values=list(dict.fromkeys(s.claims[0].value for s in segments)),
                reason=reason,
                memory_ids=list(dict.fromkeys(c.memory_id for s in segments for c in s.claims)),
            )
        )

    if kind is RelationKind.STATE:
        segments = _state(kept, rejected, conflict)
    else:
        leaving = [c for c in kept if c.valid_to and not c.valid_from] if kind is RelationKind.MULTI else []
        segments = _clusters([c for c in kept if c not in leaving])
        _close(segments, leaving, conflict)
        if kind is RelationKind.FIGURE and len(segments) > 1:
            segments = _figure(segments, rejected, conflict)
    segments.sort(key=lambda s: (s.start or date.min, s.rank))
    return Timeline(
        subject=subject,
        relation=relation,
        period=period,
        kind=kind,
        intervals=[s.interval() for s in segments],
        rejected=[s.interval() for s in rejected],
        conflicts=conflicts,
    )


def _clusters(claims: list[Claim]) -> list[_Segment]:
    segments: list[_Segment] = []
    for c in sorted(claims, key=lambda c: (c.seen, c.memory_id)):
        for s in segments:
            if same_value(s.key, c.value_key):
                s.claims.append(c)
                break
        else:
            segments.append(_Segment([c], c.valid_from or c.seen, c.valid_from is not None, c.valid_to))
    return segments


def _figure(segments: list[_Segment], rejected: list[_Segment], conflict) -> list[_Segment]:  # type: ignore[no-untyped-def]
    """One true value. A verified one wins; a source that corrects itself wins over its own old value; else a dispute."""
    best = max(s.rank for s in segments)
    if best == 3 and sum(s.rank == best for s in segments) == 1:
        rejected += [s for s in segments if s.rank < best]
        return [s for s in segments if s.rank == best]
    for old in segments:
        for new in segments:
            sources = {c.source for c in old.claims}
            if old is not new and old.end is None and sources and "" not in sources:
                later = [c for c in new.claims if c.seen > max(o.seen for o in old.claims)]
                if sources <= {c.source for c in later}:
                    old.end = min(c.seen for c in later)
    current = [s for s in segments if s.end is None]
    if len(current) > 1:
        for s in current:
            s.disputed = True
        conflict("different values for the same period", *current)
    return segments


def _state(claims: list[Claim], rejected: list[_Segment], conflict) -> list[_Segment]:  # type: ignore[no-untyped-def]
    segments: list[_Segment] = []
    ends = [c for c in claims if c.valid_to is not None]
    holds = [c for c in claims if c.valid_from is not None or c.valid_to is None]
    # On the same day a stated start comes first, so that an undated report is compared with it.
    for c in sorted(holds, key=lambda c: (c.valid_from or c.seen, c.valid_from is None, c.seen, c.memory_id)):
        start, stated = c.valid_from or c.seen, c.valid_from is not None
        for s in segments:  # who has left by now does not compete with a successor
            left = [e.valid_to for e in ends if e.valid_to and e.valid_to <= start and same_value(s.key, e.value_key)]
            if s.end is None and left and not same_value(s.key, c.value_key):
                s.end = max(left)
        open_now = [s for s in segments if s.end is None]
        same = next((s for s in open_now if same_value(s.key, c.value_key)), None)
        if same:
            same.claims.append(c)
            continue
        new = _Segment([c], start, stated)
        if not open_now:
            segments.append(new)
            continue
        last = max(open_now, key=lambda s: s.rank)
        before = next((s for s in segments if s.end == start and same_value(s.key, c.value_key)), None)
        if before and not stated:  # news on the day of the change that still names the old value
            before.claims.append(c)
            continue
        if last.start == start and stated == last.stated:
            reason = "different values from the same day"
        elif not stated and last.stated:
            reason = "reported without any stated change since the last known start"
        elif not stated and (c.rank < last.rank or any(same_value(s.key, c.value_key) for s in segments)):
            reason = "reported without a stated change, against better evidence or after it had been replaced"
        else:  # a change: a stated start, or a new value on a later day
            for s in open_now:
                s.end = start
            segments.append(new)
            continue
        if last.rank == 3 and c.rank < 3:
            rejected.append(new)
        elif c.rank == 3 and last.rank < 3:
            segments.remove(last)
            rejected.append(last)
            segments.append(new)
        else:
            new.disputed = last.disputed = True
            segments.append(new)
            conflict(reason, last, new)
    _close(segments, ends, conflict)
    return segments


def _close(segments: list[_Segment], ends: list[Claim], conflict) -> None:  # type: ignore[no-untyped-def]
    """Apply what was said about the last day of a value."""
    for c in ends:
        end = c.valid_to
        assert end is not None  # noqa: S101 - chosen above
        held = [s for s in segments if same_value(s.key, c.value_key) and (s.start is None or s.start <= end)]
        if not held:
            segments.append(_Segment([c], None, False, end))
            continue
        s = held[-1]
        if s.end is None or s.end > end:
            s.end = end
        if c not in s.claims:
            s.claims.append(c)
        if any(o.valid_from is None and o.valid_to is None and o.seen > end for o in s.claims):
            s.disputed = True
            conflict("reported as still true after its stated end", s)
