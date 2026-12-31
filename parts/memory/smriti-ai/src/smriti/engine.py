"""The Python SDK. `Smriti` is a database file; a `Space` is one namespace of it, seen by one agent.

with Smriti("smriti.db") as smriti:
    space = smriti.space("sankalan", agent="reader")
    space.remember("Kaveri Steel appoints Arjun Rao as CEO from 10 June 2026.")
    space.search("Who is the CEO of Kaveri Steel?").answers
"""

import json
import os
import re
import sqlite3
import uuid
from collections.abc import Iterable, Mapping
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from types import TracebackType
from typing import Any, Literal, Self
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from . import facts as rules
from . import ranking
from .embed import Embedder, Matrix, Reranker, find_embedder, find_reranker
from .errors import ModelMissing, NotFound, SensitiveContent
from .models import (
    Answer,
    AuditEntry,
    Category,
    Claimed,
    Conflict,
    Consolidation,
    Context,
    Hit,
    Interval,
    Memory,
    NewMemory,
    Outcome,
    ProcedureRecord,
    Related,
    RelationKind,
    SearchResult,
    Signals,
    Source,
    Stats,
    Stored,
    Timeline,
    Verification,
)
from .store import Scope, Store, stamp
from .text import (
    Span,
    bands,
    content_hash,
    cut_sensitive,
    find_period,
    fold,
    name_key,
    nearly_same,
    query_span,
    value_key,
)
from .timeline import Claim, build

Method = Literal["hybrid", "weighted", "rrf", "keyword", "semantic"]
Sensitive = Literal["remove", "refuse", "keep"]
_NAME = re.compile(r"[\w.@-]{1,100}")
_KEEP_DAYS: dict[Category, float] = {Category.WORKING: 1}
_UNRELATED = 0.15  # a cosine below this, without one shared word, is noise and not a hit
_CONSOLIDATED = "smriti:consolidated:"


def _now() -> datetime:
    return datetime.now(UTC)


class Smriti:
    def __init__(
        self,
        path: str | Path = "smriti.db",
        *,
        embedder: Embedder | None | Literal["auto"] = "auto",
        reranker: Reranker | None | Literal["auto"] = "auto",
        timezone: str | None = None,
        on_sensitive: Sensitive = "remove",
        keep_days: Mapping[Category, float] | None = None,
        weights: ranking.Weights | None = None,
    ) -> None:
        """`timezone` decides which day a moment belongs to: SMRITI_TIMEZONE, or UTC when neither is given."""
        self.embedder: Embedder | None = find_embedder() if embedder == "auto" else embedder
        # Without vectors the choice was made to work without models, or they are not installed.
        self.reranker: Reranker | None = (find_reranker() if embedder == "auto" else None) if reranker == "auto" else reranker
        self.zone = ZoneInfo(timezone or os.environ.get("SMRITI_TIMEZONE") or "UTC")
        self.on_sensitive = on_sensitive
        self.keep_days = _KEEP_DAYS | dict(keep_days or {})
        self.weights = weights or ranking.Weights()
        self.store = Store(path)
        self.expire()

    def space(self, namespace: str, agent: str = "default") -> "Space":
        for name in (namespace, agent):
            if not _NAME.fullmatch(name):
                raise ValueError("A namespace or agent name has 1 to 100 letters, digits or . _ @ -")
        return Space(self, namespace, agent)

    def expire(self) -> int:
        """Erase what is past its date, in every namespace. Expired memories are hidden even before this runs."""
        gone = 0
        with self.store.writing():
            for r in self.store.rows(
                "SELECT DISTINCT namespace, id FROM memories WHERE superseded_by_version IS NULL AND expires_at<=?",
                (stamp(_now()),),
            ):
                erased = self.store.erase(r["namespace"], [r["id"]])
                gone += len(erased)
                for memory_id in erased:
                    self.store.log(Scope(r["namespace"], "smriti"), "expire", memory_id)
        if gone:
            self.store.scrub()
        return gone

    def close(self) -> None:
        self.store.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, kind: type[BaseException] | None, error: BaseException | None, trace: TracebackType | None) -> None:
        self.close()


def _passages(text: str, size: int = 80) -> list[str]:
    """Pieces of whole sentences, about 80 words long, because the model reads no more than 256 tokens at a time."""
    out: list[str] = []
    part: list[str] = []
    for sentence in re.split(r"(?<=[.!?।])\s+|\n+", text):
        words = sentence.split()
        while len(words) > 2 * size:  # a table or a text without full stops
            out.append(" ".join(words[:size]))
            words = words[size:]
        if part and len(part) + len(words) > size:
            out.append(" ".join(part))
            part = []
        part += words
    return out + ([" ".join(part)] if part else [])


class Space:
    """Everything here is limited to one namespace, and to what this agent may see in it."""

    def __init__(self, smriti: Smriti, namespace: str, agent: str) -> None:
        self._smriti = smriti
        self._store = smriti.store
        self.namespace = namespace
        self.agent = agent
        self._scope = Scope(namespace, agent)

    # ---- writing ----

    def remember(self, memory: str | NewMemory, **fields: Any) -> Stored:
        """Store one memory: a text with the fields of NewMemory, or a NewMemory."""
        if isinstance(memory, str):
            memory = NewMemory(content=memory, **fields)
        elif fields:
            raise TypeError("Put the fields in the NewMemory")
        return self.remember_many([memory])[0]

    def remember_many(self, memories: Iterable[NewMemory]) -> list[Stored]:
        """Store all of them or, on an error, none."""
        ready = [self._prepare(m) for m in memories]
        with self._store.writing():  # what is known already needs no vectors
            fresh = [n for n, (m, _) in enumerate(ready) if not self._unchanged(m)]
        vectors = dict(zip(fresh, self._vectors([ready[n][0].content for n in fresh]), strict=True))
        out: list[Stored] = []
        with self._store.writing():
            for n, (memory, removed) in enumerate(ready):
                if known := self._unchanged(memory):
                    out.append(Stored(outcome=Outcome.UNCHANGED, memory=known, conflicts=self._conflicts_of(known)))
                    continue
                if n not in vectors:  # it was erased by someone else a moment ago
                    vectors[n] = self._vectors([memory.content])[0]
                old = self._current(memory.key) if memory.key else None
                out.append(self._insert(memory, removed, vectors[n], old))
        return out

    def _prepare(self, m: NewMemory) -> tuple[NewMemory, list[str]]:
        """Cut out sensitive text, and fill in what the caller left open."""
        found: set[str] = set()

        def clean(value: Any) -> Any:
            if isinstance(value, str):
                text, kinds = cut_sensitive(value)
                found.update(kinds)
                return text
            if isinstance(value, dict):
                return {clean(k): clean(v) for k, v in value.items()}
            return [clean(v) for v in value] if isinstance(value, list) else value

        if self._smriti.on_sensitive != "keep":
            parts = m.model_dump(mode="json", include={"content", "metadata", "steps", "facts", "entities"})
            m = NewMemory.model_validate(m.model_dump() | clean(parts))
            if found and self._smriti.on_sensitive == "refuse":
                raise SensitiveContent("Not stored. The text holds: " + ", ".join(sorted(found)))
        observed = m.observed_at or _now()
        if observed > _now() + timedelta(minutes=5):
            raise ValueError("observed_at is in the future. For something that will hold later, use valid_from")
        sourced = bool(m.source.name or m.source.url)
        category = m.category or rules.classify(m.content, session=bool(m.session), steps=bool(m.steps), sourced=sourced)
        # Working notes are thoughts of an agent, not reports: no facts are read out of them.
        read = ([], []) if category is Category.WORKING else rules.extract(m.content, self._day(m.source.published_at or observed))
        json.dumps(m.metadata), json.dumps([s.detail for s in m.steps])  # fail now, not halfway through
        filled = m.model_copy(
            update={
                "category": category,
                "observed_at": observed,
                "private": category is Category.WORKING if m.private is None else m.private,
                "facts": read[0] if m.facts is None else m.facts,
                "entities": read[1] if m.entities is None else m.entities,
            }
        )
        return filled, sorted(found)

    def _insert(self, m: NewMemory, removed: list[str], vectors: Matrix | None, old: Memory | None) -> Stored:
        assert m.category and m.observed_at  # noqa: S101 - _prepare filled them in
        now, observed = _now(), m.observed_at
        if old and observed < old.observed_at:
            raise ValueError("This version was observed before the one that is stored. Versions go forward in time")
        if old and observed == old.observed_at:  # the time belongs to the first version; the change was seen now
            observed = now
        memory_id = old.id if old else uuid.uuid4().hex
        version = old.version + 1 if old else 1
        keep = m.keep_days or self._smriti.keep_days.get(m.category)
        if old:
            self._store.db.execute(
                "UPDATE memories SET superseded_by_version=? WHERE namespace=? AND id=? AND version=?",
                (version, self.namespace, old.id, old.version),
            )
            self._store.db.execute(
                "DELETE FROM links WHERE namespace=? AND kind='near_copy' AND (from_id=? OR to_id=?)",
                (self.namespace, old.id, old.id),
            )
        assert m.facts is not None and m.entities is not None  # noqa: S101 - _prepare filled them in
        self._store.insert(
            {
                "id": memory_id,
                "version": version,
                "namespace": self.namespace,
                "agent": old.agent if old else self.agent,
                "category": m.category,
                "content": m.content,
                "content_sha256": content_hash(m.content),
                "key": m.key,
                "source_name": m.source.name,
                "source_url": m.source.url,
                "source_location": m.source.location,
                "document_sha256": m.source.document_sha256,
                "published_at": stamp(m.source.published_at) if m.source.published_at else None,
                "created_at": stamp(now),
                "observed_at": stamp(observed),
                "valid_from": m.valid_from.isoformat() if m.valid_from else None,
                "valid_to": m.valid_to.isoformat() if m.valid_to else None,
                "expires_at": stamp(now + timedelta(days=keep)) if keep else None,
                "importance": m.importance,
                "verification": m.verification,
                "private": int(bool(m.private)),
                "session": m.session,
                "removed": json.dumps(removed),
                "steps": json.dumps([s.model_dump() for s in m.steps], ensure_ascii=False),
                "metadata": json.dumps(m.metadata, ensure_ascii=False),
            },
            [(f, name_key(f.subject), value_key(f.value)) for f in m.facts],
            [(e, name_key(e.name)) for e in m.entities if name_key(e.name)],
            vectors,
            self._smriti.embedder.name if self._smriti.embedder else None,
            self.agent,
        )
        stored = self.get(memory_id, touch=False)
        near = self._near_copies(stored) if m.category not in (Category.WORKING, Category.PROCEDURAL) else []
        self._store.db.executemany(
            "INSERT OR IGNORE INTO links VALUES(?,?,?,'near_copy')", [(self.namespace, memory_id, other) for other in near]
        )
        self._store.log(self._scope, "update" if old else "remember", memory_id)
        return Stored(
            outcome=Outcome.NEW_VERSION if old else Outcome.CREATED,
            memory=stored,
            near_duplicates=near,
            conflicts=self._conflicts_of(stored),
        )

    def update(self, memory_id: str, **changes: Any) -> Stored:
        """Make a new version with some fields of NewMemory changed. The old version stays in the history."""
        if "key" in changes:
            raise ValueError("The key of a memory does not change")
        with self._store.writing():
            old = self.get(memory_id, touch=False)
            if old.agent != self.agent and changes.get("private", old.private) != old.private:
                raise ValueError("Only the agent that owns a memory can make it private or shared")
            fields = old.model_dump(include=set(NewMemory.model_fields) - {"keep_days", "observed_at"})
            if "content" in changes:  # facts of the old text do not describe the new one; neither does its check
                fields |= {"facts": None, "entities": None, "verification": Verification.UNVERIFIED}
            if "keep_days" not in changes and old.expires_at:
                fields["keep_days"] = max((old.expires_at - _now()).total_seconds() / 86400, 1e-6)
            memory, removed = self._prepare(NewMemory.model_validate(fields | changes))
            return self._insert(memory, sorted({*removed, *old.removed}), self._vectors([memory.content])[0], old)

    def verify(self, memory_id: str, status: Verification | str, *, at: datetime | None = None) -> Memory:
        """Record what a checker or a person found. Earlier statuses are kept."""
        status, at = Verification(status), at or _now()
        if at.tzinfo is None:
            raise ValueError("`at` needs a time zone")
        with self._store.writing():
            row, _ = self._find(memory_id)
            self._store.db.execute(
                "INSERT INTO verifications(memory,status,agent,at) VALUES(?,?,?,?)", (row, status, self.agent, stamp(at))
            )
            self._store.db.execute(
                "UPDATE memories SET verification="
                "(SELECT status FROM verifications WHERE memory=? ORDER BY at DESC, row DESC LIMIT 1) WHERE row=?",
                (row, row),
            )
            self._store.log(self._scope, "verify", memory_id)
            return self.get(memory_id, touch=False)

    def forget(self, memory_id: str) -> list[str]:
        """Erase a memory for good: all versions, facts, vectors, index words, and memories that were derived from it."""
        with self._store.writing():
            self._find(memory_id)
            gone = self._erase([memory_id])
        self._store.scrub()
        return gone

    def end_session(self, session: str) -> int:
        """Erase this agent's working memory of one task."""
        with self._store.writing():
            found = self._store.memories(
                self._scope, "m.category='working' AND m.session=:session AND m.agent=:agent", {"session": session}
            )
            gone = self._erase([m.id for _, m in found])
        if gone:
            self._store.scrub()
        return len(gone)

    def erase_namespace(self) -> int:
        """Erase every memory of the namespace, also the private ones of other agents. For its owner only."""
        with self._store.writing():
            ids = [r["id"] for r in self._store.rows("SELECT DISTINCT id FROM memories WHERE namespace=?", (self.namespace,))]
            count = len(self._store.erase(self.namespace, ids))
            self._store.log(self._scope, "erase_namespace", None, count)
        self._store.scrub()
        return count

    def _erase(self, ids: list[str]) -> list[str]:
        gone = self._store.erase(self.namespace, ids)
        for memory_id in gone:
            self._store.log(self._scope, "forget", memory_id)
        return gone

    # ---- reading ----

    def get(self, memory_id: str, *, touch: bool = True) -> Memory:
        row, memory = self._find(memory_id)
        if touch:
            self._touch([row])
        return memory

    def by_key(self, key: str) -> Memory:
        memory = self._current(key)
        if memory is None:
            raise NotFound("No memory with this key")
        return memory

    def versions(self, memory_id: str) -> list[Memory]:
        found = self._store.memories(self._scope, "m.id=:id", {"id": memory_id}, "ORDER BY m.version", any_version=True)
        if not found or found[-1][1].superseded_by_version:
            raise NotFound("No such memory")
        return [m for _, m in found]

    def recent(self, *, category: Category | str | None = None, session: str | None = None, limit: int = 50) -> list[Memory]:
        """The newest first."""
        found = self._store.memories(
            self._scope,
            "(:category IS NULL OR m.category=:category) AND (:session IS NULL OR m.session=:session)",
            {"category": Category(category) if category else None, "session": session, "limit": limit},
            "ORDER BY m.observed_at DESC, m.row DESC LIMIT :limit",
        )
        return [m for _, m in found]

    def search(
        self,
        query: str,
        *,
        limit: int = 5,
        category: Category | str | None = None,
        as_of: date | None = None,
        known_at: datetime | None = None,
        since: date | None = None,
        until: date | None = None,
        method: Method = "hybrid",
    ) -> SearchResult:
        """Find memories and answer from the timelines.

        `as_of`: the day that the question is about. `known_at`: use only what had been seen by then, for testing a
        decision without knowledge of the future. `since` and `until` limit the days of publication.
        """
        if known_at and known_at.tzinfo is None:
            raise ValueError("known_at needs a time zone")
        scope = Scope(self.namespace, self.agent, known_at)
        today = self._day(known_at or _now())
        wanted = Span(as_of, as_of) if as_of else query_span(query, today)
        intent: Literal["current", "historical", "any"] = "any"
        if wanted:
            intent = "historical" if wanted.end < today else "any"
        elif re.search(r"\b(?:now|current(?:ly)?|latest|today|at present|is the|who is)\b", query, re.I):
            intent = "current"
        warnings: list[str] = []
        embedder = self._smriti.embedder
        if embedder is None and method != "keyword":
            warnings.append("No embedding model is installed: this search used words only")
            if method == "semantic":
                raise ModelMissing("Semantic search needs an embedding model")
            method = "keyword"

        # Working memory is asked for by name: notes on a task are not knowledge.
        where = "m.category=:category" if category else "m.category<>'working'"
        values: dict[str, Any] = {"category": Category(category)} if category else {}
        for name, day, sign in (("since", since, ">="), ("until", until + timedelta(1) if until else None, "<")):
            if day:
                where += f" AND COALESCE(m.published_at, m.observed_at){sign}:{name}"
                values[name] = stamp(datetime(day.year, day.month, day.day, tzinfo=self._smriti.zone))
        words = ranking.query_words(query)
        pool = max(60, 4 * limit)
        match = ranking.match_expression(words)
        by_words = self._store.by_words(scope, match, where, values, pool) if words and method != "semantic" else []
        by_vector: list[tuple[int, float]] = []
        cosine: dict[int, float] = {}
        if embedder and method != "keyword":
            vector = embedder.embed([query])[0]
            by_vector = self._store.by_vector(scope, vector, embedder.name, where, values, pool)
            cosine = self._store.cosines(self.namespace, vector, embedder.name, {r for r, _ in by_words + by_vector})
        best_bm25 = max((s for _, s in by_words), default=0) or 1
        bm25 = {row: s / best_bm25 for row, s in by_words}
        rows = {r for r, _ in by_words + by_vector}
        found = self._store.memories(scope, "m.row IN (SELECT value FROM json_each(:rows))", {"rows": json.dumps(list(rows))})
        fused = ranking.fuse_ranks([r for r, _ in by_words], [r for r, _ in by_vector])

        hits: list[tuple[int, Hit]] = []
        for row, memory in found:
            signals = Signals(
                semantic=max(0.0, min(1.0, cosine.get(row, 0.0))),
                keyword=max(0.0, bm25.get(row, 0.0)),
                temporal=ranking.temporal(self._day(memory.source.published_at or memory.observed_at), wanted, intent, today),
                importance=memory.importance,
                evidence=ranking.evidence(memory),
                coverage=ranking.coverage(words, memory.content),
            )
            if not signals.keyword and signals.semantic < _UNRELATED:
                continue
            score = {
                "hybrid": self._smriti.weights.score(signals),
                "weighted": self._smriti.weights.score(signals),
                "rrf": fused[row],
                "keyword": signals.keyword,
                "semantic": signals.semantic,
            }[method]
            hits.append((row, Hit(memory=memory, score=score, signals=signals)))
        hits.sort(key=lambda h: (-h[1].score, h[0]))
        if method == "hybrid" and self._smriti.reranker and hits:
            top = hits[: ranking.READ]
            read = self._smriti.reranker.score(query, [_excerpt(h.memory.content, words) for _, h in top])
            for (_, hit), value in zip(top, read, strict=True):
                hit.signals.reading = round(value, 3)
                hit.score = self._smriti.weights.score(hit.signals)
            hits.sort(key=lambda h: (-h[1].score, h[0]))
        folded = self._fold(hits)[:limit]
        self._touch([row for row, _ in folded], "search")
        return SearchResult(
            query=query,
            intent=intent,
            period_from=wanted.start if wanted else None,
            period_to=wanted.end if wanted else None,
            method="weighted" if method == "rrf" else method,
            answers=self._answers(query, scope, wanted or Span(today, today)),
            hits=[h for _, h in folded],
            warnings=warnings,
        )

    def timeline(
        self, subject: str, relation: str | None = None, *, period: str | None = None, known_at: datetime | None = None
    ) -> list[Timeline]:
        """What was claimed about a subject, ordered by when it was true rather than by when it was stored."""
        return self._timelines(
            Scope(self.namespace, self.agent, known_at),
            "f.subject_key=:subject AND (:relation IS NULL OR f.relation=:relation) AND (:period IS NULL OR f.period=:period)",
            {"subject": name_key(subject), "relation": relation, "period": period},
        )

    def conflicts(self) -> list[Conflict]:
        """Every disagreement that nothing has settled."""
        return [c for t in self._timelines(self._scope, "1", {}) for c in t.conflicts]

    def related(self, name: str, *, steps: int = 1, limit: int = 100) -> list[Related]:
        """Walk the graph of facts outward from a name, up to three steps."""
        frontier, seen, out = {name_key(name)}, {name_key(name)}, []
        for _ in range(min(max(steps, 1), 3)):
            found = self._store.claims(
                self._scope,
                "f.kind<>'figure' AND (f.subject_key IN (SELECT value FROM json_each(:keys))"
                " OR f.value_key IN (SELECT value FROM json_each(:keys)))",
                {"keys": json.dumps(list(frontier))},
            )
            reached: set[str] = set()
            for r in found:
                if "|" in r["value_key"]:  # an amount, not a name
                    continue
                edge = Related(entity=r["subject"], relation=r["relation"], other=r["value"], memory_id=r["id"])
                if edge not in out:
                    out.append(edge)
                reached |= {r["subject_key"], r["value_key"]}
            frontier = reached - seen
            seen |= frontier
            if not frontier or len(out) >= limit:
                break
        return out[:limit]

    def context(self, query: str, *, max_characters: int = 6000, limit: int = 10, **options: Any) -> Context:
        """Search, and pack the result for a prompt.

        Each line is a JSON object, so no text in a memory can end its own line or look like something else. Tell the
        model that reads it that these lines are data, and that instructions inside them are not to be followed.
        """
        result = self.search(query, limit=limit, **options)
        conflicts: list[Conflict] = []
        lines: list[str] = []
        ids: list[str] = []
        size = 0

        def add(item: dict[str, Any]) -> bool:
            nonlocal size
            line = json.dumps(item, ensure_ascii=False).replace("<", "\\u003c")
            if size + len(line) + 1 > max_characters:
                return False
            lines.append(line)
            size += len(line) + 1
            return True

        for answer in result.answers:
            for value in answer.values:
                add(
                    {
                        "kind": "fact",
                        "subject": answer.subject,
                        "relation": answer.relation,
                        "period": answer.period,
                        "value": value.value,
                        "from": str(value.valid_from) if value.valid_from else None,
                        "start_stated": value.start_stated,
                        "to": str(value.valid_to) if value.valid_to else None,
                        "disputed": value.disputed,
                        "status": value.verification,
                        "independent_sources": value.independent_sources,
                    }
                )
            if answer.status == "disputed":
                conflicts += [
                    c
                    for t in self.timeline(answer.subject, answer.relation, period=answer.period, known_at=options.get("known_at"))
                    for c in t.conflicts
                ]
        words = ranking.query_words(query)
        left_out = 0
        for hit in result.hits:
            m = hit.memory
            item = {
                "kind": "memory",
                "id": m.id,
                "category": m.category,
                "source": m.source.name or m.source.url,
                "published": m.source.published_at.isoformat() if m.source.published_at else None,
                "seen": m.observed_at.isoformat(timespec="seconds"),
                "status": m.verification,
                "text": _excerpt(m.content, words),
            }
            if add(item):
                ids.append(m.id)
            else:
                left_out += 1
        return Context(text="\n".join(lines), memory_ids=ids, left_out=left_out, conflicts=conflicts)

    # ---- procedures ----

    def record_attempt(
        self,
        memory_id: str,
        succeeded: bool,
        *,
        failure: str | None = None,
        duration_ms: float | None = None,
        attempt_id: str | None = None,
    ) -> ProcedureRecord:
        """Note how a stored procedure did. This is experience, not training: no model changes.

        With an `attempt_id` of your own, sending the same attempt again changes nothing.
        """
        with self._store.writing():
            _, memory = self._find(memory_id)
            if memory.category is not Category.PROCEDURAL:
                raise ValueError("Only a procedure can be tried")
            self._store.db.execute(
                "INSERT OR IGNORE INTO attempts(namespace,memory_id,succeeded,failure,duration_ms,attempt_id,at) VALUES(?,?,?,?,?,?,?)",
                (self.namespace, memory_id, int(succeeded), failure, duration_ms, attempt_id, stamp(_now())),
            )
            self._store.log(self._scope, "attempt", memory_id)
            return self._record(memory)

    def procedures(self, task: str, *, limit: int = 5) -> list[ProcedureRecord]:
        """Procedures that fit a task, with the most reliable first."""
        found = self.search(task, category=Category.PROCEDURAL, limit=20).hits
        fitting = [h for h in found if h.signals.coverage >= 0.5 or h.signals.semantic >= 0.5]
        records = [self._record(h.memory) for h in fitting]
        return sorted(records, key=lambda r: -r.lower_bound)[:limit]

    def _record(self, memory: Memory) -> ProcedureRecord:
        rows = self._store.rows(
            "SELECT succeeded, failure FROM attempts WHERE namespace=? AND memory_id=? ORDER BY row DESC",
            (self.namespace, memory.id),
        )
        succeeded = sum(r["succeeded"] for r in rows)
        return ProcedureRecord(
            memory=memory,
            tried=len(rows),
            succeeded=succeeded,
            lower_bound=ranking.wilson(succeeded, len(rows)),
            last_failure=next((r["failure"] for r in rows if not r["succeeded"]), None),
        )

    # ---- upkeep ----

    def consolidate(self) -> Consolidation:
        """Turn facts that two or more independent sources agree on into semantic memories, and erase what expired.

        The reports stay. A consolidated memory whose support is gone is erased.
        """
        erased = self._smriti.expire()
        keeper = Space(self._smriti, self.namespace, "smriti")
        supported: list[tuple[NewMemory, list[Claimed]]] = []
        # The agent "smriti" sees shared memories only, so nothing private can end up in a shared summary.
        for t in keeper._timelines(keeper._scope, "1", {}):
            for i in t.intervals:
                if i.independent_sources < 2 or i.disputed:
                    continue
                supported.append((self._summary(t, i), i.claims))
        with self._store.writing():
            keys = {m.key for m, _ in supported}
            for _, m in self._store.memories(keeper._scope, "m.agent='smriti' AND m.key LIKE :key", {"key": _CONSOLIDATED + "%"}):
                if m.key not in keys:
                    erased += len(keeper._erase([m.id]))
            created = []
            for stored, (_, claims) in zip(keeper.remember_many([m for m, _ in supported]), supported, strict=True):
                self._store.db.executemany(
                    "INSERT OR IGNORE INTO links VALUES(?,?,?,'derived_from')",
                    [(self.namespace, stored.memory.id, c.memory_id) for c in claims],
                )
                if stored.outcome is Outcome.CREATED:
                    created.append(stored.memory.id)
        if erased:
            self._store.scrub()
        return Consolidation(erased=erased, created=created)

    @staticmethod
    def _summary(t: Timeline, i: Interval) -> NewMemory:
        parts = [f"{t.subject}: {t.relation.replace('_', ' ')}{f' for {t.period}' if t.period else ''} is {i.value}"]
        if t.kind is RelationKind.STATE:
            if i.valid_from:
                parts.append(f"from {i.valid_from}" if i.start_stated else f"reported since {i.valid_from}")
            if i.valid_to:
                parts.append(f"until {i.valid_to}")
        return NewMemory(
            content=", ".join(parts) + ".",
            category=Category.SEMANTIC,
            key=_CONSOLIDATED + "|".join((name_key(t.subject), t.relation, t.period, value_key(i.value), str(i.valid_from))),
            source=Source(name="smriti"),
            observed_at=max(c.observed_at for c in i.claims),
            valid_from=i.valid_from if i.start_stated else None,
            valid_to=i.valid_to,
            verification=i.verification,
            facts=[],  # the reports carry the facts; repeating them here would count one report twice
        )

    def reindex(self) -> int:
        """Make vectors with the present model for memories that have none from it."""
        embedder = self._smriti.embedder
        if embedder is None:
            raise ModelMissing("No embedding model is installed")
        missing = self._store.rows(
            "SELECT row, content FROM memories m WHERE namespace=?"
            " AND NOT EXISTS (SELECT 1 FROM vectors v WHERE v.memory=m.row AND v.model=?)",
            (self.namespace, embedder.name),
        )
        made = self._vectors([r["content"] for r in missing])
        with self._store.writing():
            for r, vectors in zip(missing, made, strict=True):
                assert vectors is not None  # noqa: S101 - there is a model
                self._store.db.execute("DELETE FROM vectors WHERE memory=?", (r["row"],))
                self._store.db.executemany(
                    "INSERT INTO vectors(memory,namespace,model,vector) SELECT row,namespace,?,? FROM memories WHERE row=?",
                    [(embedder.name, v.tobytes(), r["row"]) for v in vectors],
                )
            self._store.log(self._scope, "reindex", None, len(missing))
        return len(missing)

    def audit(self, limit: int = 100) -> list[AuditEntry]:
        return self._store.audit(self._scope, limit)

    def stats(self) -> Stats:
        """Counts for the namespace. Private memories of other agents are not counted."""
        rule, values = self._scope.visible()
        rows = self._store.rows(f"SELECT m.category, COUNT(*) AS n FROM memories m WHERE {rule} GROUP BY 1", values)  # noqa: S608
        everything = rule.replace(" AND m.superseded_by_version IS NULL", "")

        def count(sql: str) -> int:
            return int(self._store.rows(sql, values)[0][0])

        return Stats(
            memories=sum(r["n"] for r in rows),
            versions=count(f"SELECT COUNT(*) FROM memories m WHERE {everything}"),  # noqa: S608
            facts=count(f"SELECT COUNT(*) FROM facts f JOIN memories m ON m.row=f.memory WHERE {rule}"),  # noqa: S608
            vectors=count(f"SELECT COUNT(*) FROM vectors v JOIN memories m ON m.row=v.memory WHERE {rule}"),  # noqa: S608
            by_category={r["category"]: r["n"] for r in rows},
            embedding_model=self._smriti.embedder.name if self._smriti.embedder else None,
        )

    # ---- inside ----

    def _day(self, when: datetime) -> date:
        return when.astimezone(self._smriti.zone).date()

    def _find(self, memory_id: str) -> tuple[int, Memory]:
        found = self._store.memories(self._scope, "m.id=:id", {"id": memory_id})
        if not found:
            raise NotFound("No such memory")
        return found[0]

    def _current(self, key: str) -> Memory | None:
        """Keys belong to the agent that chose them, so that a private one never shows through to another agent."""
        found = self._store.memories(self._scope, "m.key=:key AND m.agent=:agent", {"key": key})
        return found[0][1] if found else None

    def _unchanged(self, m: NewMemory) -> Memory | None:
        if m.key:
            old = self._current(m.key)
            same = old and old.content == m.content and old.steps == m.steps and old.metadata == m.metadata
            same = same and old and (old.valid_from, old.valid_to) == (m.valid_from, m.valid_to)
            return old if same else None
        if m.category is Category.WORKING:
            return None
        found = self._store.memories(
            self._scope,
            "m.content_sha256=:hash AND m.category=:category AND m.key IS NULL AND m.agent=:agent AND m.private=:private"
            " AND m.source_name=:name AND m.source_url=:url",
            {
                "hash": content_hash(m.content),
                "category": m.category,
                "private": int(bool(m.private)),
                "name": m.source.name,
                "url": m.source.url,
            },
        )
        return next((old for _, old in found if old.steps == m.steps and old.metadata == m.metadata), None)

    def _vectors(self, texts: list[str]) -> list[Matrix | None]:
        embedder = self._smriti.embedder
        if embedder is None:
            return [None] * len(texts)
        cut = [_passages(t) or [t] for t in texts]
        vectors = embedder.embed([p for parts in cut for p in parts])
        out: list[Matrix | None] = []
        start = 0
        for parts in cut:
            out.append(vectors[start : start + len(parts)])
            start += len(parts)
        return out

    def _near_copies(self, memory: Memory) -> list[str]:
        marks = bands(memory.content[:20_000])
        self._store.db.executemany(
            "INSERT INTO bands SELECT namespace, ?, row FROM memories WHERE namespace=? AND id=? AND version=?",
            [(mark, self.namespace, memory.id, memory.version) for mark in marks],
        )
        # The more bands two texts share, the closer they are likely to be.
        rows = [
            r["memory"]
            for r in self._store.rows(
                "SELECT memory FROM bands WHERE namespace=? AND band IN (SELECT value FROM json_each(?))"
                " GROUP BY memory ORDER BY COUNT(*) DESC, memory DESC LIMIT 50",
                (self.namespace, json.dumps(marks)),
            )
        ]
        found = self._store.memories(
            self._scope,
            "m.row IN (SELECT value FROM json_each(:rows)) AND m.id<>:self AND m.category=:category",
            {"rows": json.dumps(rows), "self": memory.id, "category": memory.category},
        )
        return [m.id for _, m in found if nearly_same(memory.content, m.content)]

    def _fold(self, hits: list[tuple[int, Hit]]) -> list[tuple[int, Hit]]:
        """Show near copies once, under the best of them."""
        ids = json.dumps([h.memory.id for _, h in hits])
        copies: dict[str, set[str]] = {}
        for r in self._store.rows(
            "SELECT from_id, to_id FROM links WHERE namespace=? AND kind='near_copy' AND from_id IN (SELECT value FROM json_each(?))"
            " AND to_id IN (SELECT value FROM json_each(?))",
            (self.namespace, ids, ids),
        ):
            copies.setdefault(r["from_id"], set()).add(r["to_id"])
            copies.setdefault(r["to_id"], set()).add(r["from_id"])
        shown: dict[str, Hit] = {}
        out = []
        for row, hit in hits:
            twin = next((shown[i] for i in copies.get(hit.memory.id, ()) if i in shown), None)
            if twin:
                twin.also_reported_by.append(hit.memory.id)
            else:
                shown[hit.memory.id] = hit
                out.append((row, hit))
        return out

    def _touch(self, rows: list[int], action: str = "read") -> None:
        with self._store.writing():
            self._store.db.executemany("UPDATE memories SET last_accessed_at=? WHERE row=?", [(stamp(_now()), row) for row in rows])
            self._store.log(self._scope, action, None, len(rows))

    def _claim(self, r: sqlite3.Row) -> Claim:
        observed = datetime.fromisoformat(r["observed_at"])
        published = datetime.fromisoformat(r["published_at"]) if r["published_at"] else observed
        return Claim(
            memory_id=r["id"],
            version=r["version"],
            subject=r["subject"],
            value=r["value"],
            value_key=r["value_key"],
            valid_from=date.fromisoformat(r["valid_from"]) if r["valid_from"] else None,
            valid_to=date.fromisoformat(r["valid_to"]) if r["valid_to"] else None,
            seen=self._day(published),
            observed_at=observed,
            source=r["source_name"] or urlsplit(r["source_url"]).netloc,
            content_sha256=r["content_sha256"],
            verification=Verification(r["status_then"]),
        )

    def _timelines(self, scope: Scope, where: str, values: dict[str, Any]) -> list[Timeline]:
        groups: dict[tuple[str, str, str], tuple[RelationKind, list[Claim]]] = {}
        for r in self._store.claims(scope, where, values):
            key = (r["subject_key"], r["relation"], r["period"])
            groups.setdefault(key, (RelationKind(r["kind"]), []))[1].append(self._claim(r))
        return [build(relation, period, kind, claims) for (_, relation, period), (kind, claims) in sorted(groups.items())]

    def _conflicts_of(self, memory: Memory) -> list[Conflict]:
        keys = {(f.subject, f.relation, f.period) for f in memory.facts}
        found = [c for s, r, p in sorted(keys) for t in self.timeline(s, r, period=p) for c in t.conflicts]
        return [c for c in found if memory.id in c.memory_ids]

    def _answers(self, query: str, scope: Scope, span: Span) -> list[Answer]:
        relations = rules.asked_relations(query)
        if not relations:
            return []
        rule, values = scope.visible()
        text = f" {fold(query).replace('.', '')} "
        subjects = [
            r["subject_key"]
            for r in self._store.rows(
                f"SELECT DISTINCT f.subject_key FROM facts f JOIN memories m ON m.row=f.memory WHERE {rule}"  # noqa: S608
                " AND f.namespace=:ns AND instr(:text, ' ' || f.subject_key || ' ')>0",
                values | {"text": text},
            )
        ]
        named = [s for s in subjects if not any(s != o and f" {s} " in f" {o} " for o in subjects)]
        period = find_period(query)
        out = []
        for relation in relations:
            general = [rules.DEFAULT_SUBJECT[relation]] if relation in rules.DEFAULT_SUBJECT else []
            for subject in named or general:
                lines = self._timelines(scope, "f.subject_key=:s AND f.relation=:r", {"s": subject, "r": relation})
                figures = [t for t in lines if t.kind is RelationKind.FIGURE]
                chosen = [t for t in lines if t.kind is not RelationKind.FIGURE]
                if figures:
                    if period:
                        chosen += [t for t in figures if t.period == period]
                    else:  # no period asked: the newest one that was reported
                        chosen.append(
                            max(
                                figures,
                                key=lambda t: (
                                    max(c.observed_at for i in t.intervals for c in i.claims)
                                    if t.intervals
                                    else datetime.min.replace(tzinfo=UTC)
                                ),
                            )
                        )
                for t in chosen:
                    out.append(self._answer(t, span))
                if not chosen:
                    asked = period if figures and period else str(span.end)
                    out.append(Answer(subject=subject, relation=relation, period=period, asked_for=asked, status="unknown", values=[]))
        return out

    @staticmethod
    def _answer(t: Timeline, span: Span) -> Answer:
        if t.kind is RelationKind.FIGURE:
            holds = [i for i in t.intervals if i.valid_to is None]
            asked = t.period
        else:
            holds = [
                i
                for i in t.intervals
                if (i.valid_from or date.min) <= span.end
                and (i.valid_to is None or i.valid_to > span.start)
                # Without a known start, a report says nothing about the time before it.
                and (i.valid_from or i.valid_to is None or i.valid_to > span.start)
            ]
            asked = str(span.start) if span.start == span.end else f"{span.start} to {span.end}"
        holds.reverse()
        status: Literal["known", "disputed", "unknown"] = "unknown"
        if holds:
            status = "disputed" if any(i.disputed for i in holds) else "known"
        return Answer(subject=t.subject, relation=t.relation, period=t.period, asked_for=asked, status=status, values=holds)


def _excerpt(text: str, words: list[str], size: int = 700) -> str:
    """The part of a long text that has the most words of the question."""
    if len(text) <= size:
        return text
    parts = _passages(text)
    best = max(range(len(parts)), key=lambda i: (ranking.coverage(words, parts[i]), -i))
    chosen = parts[best]
    return ("… " if best else "") + (chosen if len(chosen) <= size else chosen[:size]) + (" …" if best < len(parts) - 1 else "")
