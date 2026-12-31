"""The database file. Every method that touches memories takes a Scope, and every query filters by it."""

import json
import sqlite3
import threading
from collections.abc import Iterable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import numpy as np

from .embed import Matrix
from .migrations import migrate
from .models import AuditEntry, Entity, Fact, Memory, Source, Step


def stamp(when: datetime) -> str:
    """UTC with a fixed length, so that text order is time order."""
    return when.astimezone(UTC).isoformat(timespec="microseconds")


@dataclass(frozen=True)
class Scope:
    """Who is asking, and as of when. `known_at` hides everything that was not known yet at that moment."""

    namespace: str
    agent: str
    known_at: datetime | None = None

    def visible(self) -> tuple[str, dict[str, Any]]:
        """The one rule that decides which rows of `memories m` may be seen."""
        values: dict[str, Any] = {"ns": self.namespace, "agent": self.agent, "now": stamp(datetime.now(UTC))}
        rule = "m.namespace=:ns AND (m.private=0 OR m.agent=:agent) AND (m.expires_at IS NULL OR m.expires_at>:now)"
        if self.known_at is None:
            return rule + " AND m.superseded_by_version IS NULL", values
        values["known"] = stamp(self.known_at)
        return (
            rule + " AND m.observed_at<=:known AND NOT EXISTS (SELECT 1 FROM memories n WHERE n.id=m.id"  # noqa: S608
            " AND n.version>m.version AND n.observed_at<=:known)",
            values,
        )

    def verification(self) -> str:
        """The status as it was known at the time."""
        if self.known_at is None:
            return "m.verification"
        return (
            "COALESCE((SELECT v.status FROM verifications v WHERE v.memory=m.row AND v.at<=:known"
            " ORDER BY v.at DESC, v.row DESC LIMIT 1), 'unverified')"
        )


def _by_row(rule: str) -> str:
    """The same rule, for a query that already names its rows.

    The plus sign keeps SQLite from walking through the whole namespace instead. It changes the plan, not the result.
    """
    return rule.replace("m.namespace=:ns", "+m.namespace=:ns")


class Store:
    def __init__(self, path: str | Path) -> None:
        if str(path) != ":memory:":
            Path(path).resolve().parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.db = sqlite3.connect(path, timeout=15, isolation_level=None, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        for setting in ("journal_mode=WAL", "synchronous=NORMAL", "foreign_keys=ON", "secure_delete=ON"):
            self.db.execute(f"PRAGMA {setting}")
        try:
            migrate(self.db)
        except BaseException:
            self.db.close()
            raise
        try:  # erased words must leave the word index too; SQLite has this since 3.42
            self.db.execute("INSERT INTO words(words, rank) VALUES('secure-delete', 1)")
            self._words_erase_themselves = True
        except sqlite3.OperationalError:
            self._words_erase_themselves = False
        self._changes = 0
        self._vectors: dict[tuple[str, str], tuple[tuple[int, int], np.ndarray[Any, Any], Matrix]] = {}

    def close(self) -> None:
        with self.lock:
            self.db.close()

    @contextmanager
    def writing(self) -> Iterator[None]:
        """One transaction: all of it is stored, or nothing."""
        with self.lock:
            if self.db.in_transaction:  # part of a larger one
                yield
                return
            self.db.execute("BEGIN IMMEDIATE")
            try:
                yield
            except BaseException:
                self.db.execute("ROLLBACK")
                raise
            self.db.execute("COMMIT")
            self._changes += 1

    def rows(self, sql: str, values: Sequence[Any] | dict[str, Any] = ()) -> list[sqlite3.Row]:
        with self.lock:
            return self.db.execute(sql, values).fetchall()

    # ---- writing ----

    def insert(
        self,
        columns: dict[str, Any],
        facts: list[tuple[Fact, str, str]],
        entities: list[tuple[Entity, str]],
        vectors: Matrix | None,
        model: str | None,
        verified_by: str,
    ) -> int:
        names = ",".join(columns)
        marks = ",".join(f":{c}" for c in columns)
        row = self.db.execute(f"INSERT INTO memories({names}) VALUES({marks})", columns).lastrowid  # noqa: S608
        assert row is not None  # noqa: S101 - an INSERT always has one
        namespace = columns["namespace"]
        self.db.executemany(
            "INSERT INTO facts(memory,namespace,subject,subject_key,relation,value,value_key,kind,period,valid_from,valid_to)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            [
                (row, namespace, f.subject, subject_key, f.relation, f.value, key, f.kind, f.period)
                + (_iso(f.valid_from), _iso(f.valid_to))
                for f, subject_key, key in facts
            ],
        )
        self.db.executemany(
            "INSERT OR IGNORE INTO entities VALUES(?,?,?,?,?)", [(row, namespace, key, e.name, e.type) for e, key in entities]
        )
        if vectors is not None:
            self.db.executemany(
                "INSERT INTO vectors(memory,namespace,model,vector) VALUES(?,?,?,?)",
                [(row, namespace, model, v.tobytes()) for v in vectors],
            )
        self.db.execute(
            "INSERT INTO verifications(memory,status,agent,at) VALUES(?,?,?,?)",
            (row, columns["verification"], verified_by, columns["observed_at"]),
        )
        return row

    def log(self, scope: Scope, action: str, memory_id: str | None, count: int = 1) -> None:
        """Who did what and when. Never any text of a memory or a question."""
        self.db.execute(
            "INSERT INTO audit(namespace,agent,action,memory_id,count,at) VALUES(?,?,?,?,?,?)",
            (scope.namespace, scope.agent, action, memory_id, count, stamp(datetime.now(UTC))),
        )

    def erase(self, namespace: str, ids: Iterable[str]) -> list[str]:
        """Remove every version with its facts, names, vectors, words and links, and whatever was derived from it."""
        waiting, gone = list(ids), []
        while waiting:
            memory_id = waiting.pop()
            waiting += [
                r["from_id"]
                for r in self.db.execute(
                    "SELECT from_id FROM links WHERE namespace=? AND to_id=? AND kind='derived_from'", (namespace, memory_id)
                )
            ]
            if self.db.execute("DELETE FROM memories WHERE namespace=? AND id=?", (namespace, memory_id)).rowcount:
                gone.append(memory_id)
            self.db.execute("DELETE FROM links WHERE namespace=? AND (from_id=? OR to_id=?)", (namespace, memory_id, memory_id))
            self.db.execute("DELETE FROM attempts WHERE namespace=? AND memory_id=?", (namespace, memory_id))
        return gone

    def scrub(self) -> None:
        """After an erasure: leave no old copy in the word index or in the write-ahead file."""
        with self.lock:
            if not self._words_erase_themselves:
                self.db.execute("INSERT INTO words(words) VALUES('rebuild')")
                self.db.execute("VACUUM")
            self.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")

    # ---- reading ----

    def memories(
        self, scope: Scope, where: str = "1", values: dict[str, Any] | None = None, tail: str = "", any_version: bool = False
    ) -> list[tuple[int, Memory]]:
        """Memories that the scope may see. `where` is written in this package only, never by a caller."""
        rule, bound = scope.visible()
        if where.startswith(("m.row IN", "m.id=")):
            rule = _by_row(rule)
        if any_version:
            rule = rule.replace(" AND m.superseded_by_version IS NULL", "")
        bound |= values or {}
        with self.lock:
            rows = self.db.execute(
                f"SELECT m.*, {scope.verification()} AS status_then,"  # noqa: S608
                " (SELECT model FROM vectors WHERE memory=m.row LIMIT 1) AS embedding_model"
                f" FROM memories m WHERE {rule} AND ({where}) {tail}",
                bound,
            ).fetchall()
            facts, entities = self._parts([r["row"] for r in rows])
        return [(r["row"], _memory(r, facts.get(r["row"], []), entities.get(r["row"], []))) for r in rows]

    def _parts(self, rows: list[int]) -> tuple[dict[int, list[Fact]], dict[int, list[Entity]]]:
        facts: dict[int, list[Fact]] = {}
        entities: dict[int, list[Entity]] = {}
        chosen = json.dumps(rows)
        for r in self.db.execute("SELECT * FROM facts WHERE memory IN (SELECT value FROM json_each(?)) ORDER BY row", (chosen,)):
            facts.setdefault(r["memory"], []).append(
                Fact(
                    subject=r["subject"],
                    relation=r["relation"],
                    value=r["value"],
                    kind=r["kind"],
                    period=r["period"],
                    valid_from=_day(r["valid_from"]),
                    valid_to=_day(r["valid_to"]),
                )
            )
        for r in self.db.execute("SELECT * FROM entities WHERE memory IN (SELECT value FROM json_each(?))", (chosen,)):
            entities.setdefault(r["memory"], []).append(Entity(name=r["name"], type=r["type"]))
        return facts, entities

    def claims(self, scope: Scope, where: str, values: dict[str, Any]) -> list[sqlite3.Row]:
        rule, bound = scope.visible()
        return self.rows(
            f"SELECT f.*, m.id, m.version, m.source_name, m.source_url, m.observed_at, m.published_at, m.content_sha256,"  # noqa: S608
            f" m.private, {scope.verification()} AS status_then"
            f" FROM facts f CROSS JOIN memories m ON m.row=f.memory WHERE {_by_row(rule)} AND f.namespace=:ns AND ({where})",
            bound | values,
        )

    def by_words(self, scope: Scope, match: str, where: str, values: dict[str, Any], limit: int) -> list[tuple[int, float]]:
        """(row, BM25) with the best first. Higher is better."""
        rule, bound = scope.visible()
        rows = self.rows(
            f"SELECT m.row, -bm25(words) AS score FROM words CROSS JOIN memories m ON m.row=words.rowid"  # noqa: S608
            f" WHERE words MATCH :match AND {_by_row(rule)} AND ({where}) ORDER BY score DESC LIMIT :limit",
            bound | values | {"match": match, "limit": limit},
        )
        return [(r["row"], r["score"]) for r in rows]

    def by_vector(
        self, scope: Scope, vector: Matrix, model: str, where: str, values: dict[str, Any], limit: int
    ) -> list[tuple[int, float]]:
        """(row, cosine) with the best first. Compares with every vector of the namespace, so nothing is missed."""
        with self.lock:
            rows, matrix = self._matrix(scope.namespace, model)
        if not len(rows):
            return []
        cosine = matrix @ vector
        order = np.argsort(-cosine, kind="stable")
        rule, bound = scope.visible()
        found: dict[int, float] = {}
        checked: set[int] = set()
        for start in range(0, len(order), 1000):
            part = order[start : start + 1000]
            fresh = list(dict.fromkeys(int(r) for r in rows[part] if int(r) not in checked))
            checked.update(fresh)
            allowed = {
                r["row"]
                for r in self.rows(
                    f"SELECT m.row FROM memories m WHERE m.row IN (SELECT value FROM json_each(:rows)) AND {_by_row(rule)} AND ({where})",  # noqa: S608
                    bound | values | {"rows": json.dumps(fresh)},
                )
            }
            for i in part:
                row = int(rows[i])
                if row in allowed and row not in found:
                    found[row] = float(cosine[i])
                    if len(found) == limit:
                        return list(found.items())
        return list(found.items())

    def cosines(self, namespace: str, vector: Matrix, model: str, wanted: set[int]) -> dict[int, float]:
        with self.lock:
            rows, matrix = self._matrix(namespace, model)
        best: dict[int, float] = {}
        if len(rows):
            chosen = np.flatnonzero(np.isin(rows, list(wanted)))
            for row, score in zip(rows[chosen], matrix[chosen] @ vector, strict=True):
                best[int(row)] = max(best.get(int(row), -1.0), float(score))
        return best

    def _matrix(self, namespace: str, model: str) -> tuple[np.ndarray[Any, Any], Matrix]:
        # data_version changes when another program writes; our own writes are counted here.
        state = (self.db.execute("PRAGMA data_version").fetchone()[0], self._changes)
        kept = self._vectors.get((namespace, model))
        if kept and kept[0] == state:
            return kept[1], kept[2]
        found = self.db.execute("SELECT memory, vector FROM vectors WHERE namespace=? AND model=?", (namespace, model)).fetchall()
        rows = np.array([r["memory"] for r in found], dtype=np.int64)
        matrix = np.frombuffer(b"".join(r["vector"] for r in found), dtype=np.float32)
        matrix = matrix.reshape(len(found), -1) if found else np.zeros((0, 0), dtype=np.float32)
        self._vectors[(namespace, model)] = (state, rows, matrix)
        return rows, matrix

    def audit(self, scope: Scope, limit: int) -> list[AuditEntry]:
        return [
            AuditEntry(at=r["at"], agent=r["agent"], action=r["action"], memory_id=r["memory_id"], count=r["count"])
            for r in self.rows("SELECT * FROM audit WHERE namespace=? ORDER BY row DESC LIMIT ?", (scope.namespace, limit))
        ]


def _iso(day: date | None) -> str | None:
    return day.isoformat() if day else None


def _day(text: str | None) -> date | None:
    return date.fromisoformat(text) if text else None


def _memory(r: sqlite3.Row, facts: list[Fact], entities: list[Entity]) -> Memory:
    return Memory(
        id=r["id"],
        version=r["version"],
        namespace=r["namespace"],
        agent=r["agent"],
        category=r["category"],
        content=r["content"],
        content_sha256=r["content_sha256"],
        key=r["key"],
        source=Source(
            name=r["source_name"],
            url=r["source_url"],
            location=r["source_location"],
            document_sha256=r["document_sha256"],
            published_at=r["published_at"],
        ),
        created_at=r["created_at"],
        observed_at=r["observed_at"],
        valid_from=r["valid_from"],
        valid_to=r["valid_to"],
        last_accessed_at=r["last_accessed_at"],
        expires_at=r["expires_at"],
        importance=r["importance"],
        verification=r["status_then"],
        private=bool(r["private"]),
        session=r["session"],
        embedding_model=r["embedding_model"],
        superseded_by_version=r["superseded_by_version"],
        removed=json.loads(r["removed"]),
        facts=facts,
        entities=entities,
        steps=[Step(**s) for s in json.loads(r["steps"])],
        metadata=json.loads(r["metadata"]),
    )
