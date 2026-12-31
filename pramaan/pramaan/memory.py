"""The evidence memory: documents with their versions, past checks and corrections by people. One SQLite file."""
import json
import re
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from . import models
from .claims import sentences
from .duplicates import content_hash
from .schemas import Document, Status

DEFAULT = (Path.cwd() if models.ROOT.name == "files" else models.ROOT) / "data" / "pramaan.db"
_MIGRATIONS = ["""
CREATE TABLE documents(id INTEGER PRIMARY KEY, url TEXT NOT NULL, source TEXT NOT NULL, title TEXT NOT NULL, text TEXT NOT NULL,
  published TEXT, added TEXT NOT NULL, hash TEXT NOT NULL, version INTEGER NOT NULL DEFAULT 1, replaced_by INTEGER REFERENCES documents(id));
CREATE INDEX documents_url ON documents(url);
CREATE INDEX documents_hash ON documents(hash);
CREATE TABLE passages(id INTEGER PRIMARY KEY, document INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE, text TEXT NOT NULL, vector BLOB NOT NULL);
CREATE INDEX passages_document ON passages(document);
CREATE TABLE checks(id INTEGER PRIMARY KEY, claim TEXT NOT NULL, claim_hash TEXT NOT NULL, status TEXT NOT NULL, checked TEXT NOT NULL, result TEXT NOT NULL);
CREATE INDEX checks_hash ON checks(claim_hash);
CREATE TABLE corrections(id INTEGER PRIMARY KEY, claim TEXT NOT NULL, claim_hash TEXT NOT NULL, status TEXT NOT NULL, note TEXT NOT NULL, made TEXT NOT NULL);
CREATE INDEX corrections_hash ON corrections(claim_hash);
"""]


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def utc(text):
    """An ISO date as aware UTC time. None when it is missing or not a date."""
    try:
        when = datetime.fromisoformat((text or "").replace("Z", "+00:00"))
    except ValueError:
        return None
    return (when if when.tzinfo else when.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)


def passages_of(document, size=60):
    """Cut a document into passages of whole sentences, about 60 words long. The title starts the first one."""
    title = document.title.strip()
    body = sentences(document.text)
    if title and content_hash(title) not in {content_hash(s) for s in body[:1]}:
        body.insert(0, title if re.search(r"[.!?]$", title) else title + ".")
    out, part = [], []
    for s in body:
        if part and sum(len(p.split()) for p in part) + len(s.split()) > size:
            out.append(" ".join(part))
            part = []
        part.append(s)
    return out + ([" ".join(part)] if part else [])


class Memory:
    def __init__(self, path=DEFAULT):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.lock = threading.RLock()
        self.db.execute("PRAGMA foreign_keys=ON")
        version = self.db.execute("PRAGMA user_version").fetchone()[0]
        if version > len(_MIGRATIONS):
            raise RuntimeError("This database was made by a newer version of PRAMAAN")
        for number, script in enumerate(_MIGRATIONS[version:], version + 1):
            self.db.executescript(f"BEGIN;{script}PRAGMA user_version={number};COMMIT;")

    def close(self):
        self.db.close()

    def add(self, documents):
        """Store documents. The same text at the same address is skipped; changed text becomes a new version."""
        documents = [Document.model_validate(d) for d in documents]
        counts = {"added": 0, "updated": 0, "unchanged": 0}
        with self.lock:
            fresh, taken = [], {}
            for d in documents:
                code = content_hash(d.title + " " + d.text)
                old = taken.get(d.url) if d.url else None
                if old is None:
                    old = self.db.execute("SELECT id, hash, version FROM documents WHERE replaced_by IS NULL AND " +
                                          ("url=?" if d.url else "url='' AND hash=?"), (d.url or code,)).fetchone()
                if (old and old["hash"] == code) or (not d.url and code in taken):
                    counts["unchanged"] += 1
                    continue
                taken[d.url or code] = {"hash": code}
                fresh.append((d, code))
            cut = [(n, p) for n, (d, _) in enumerate(fresh) for p in passages_of(d)]
            vectors = models.embed([p for _, p in cut]).astype(np.float32)
            with self.db:
                ids = []
                for d, code in fresh:
                    old = self.db.execute("SELECT id, version FROM documents WHERE url=? AND replaced_by IS NULL", (d.url,)).fetchone() if d.url else None
                    new = self.db.execute("INSERT INTO documents(url,source,title,text,published,added,hash,version) VALUES(?,?,?,?,?,?,?,?)",
                                          (d.url, d.source, d.title, d.text, d.published if utc(d.published) else None, now(), code,
                                           old["version"] + 1 if old else 1)).lastrowid
                    if old:
                        self.db.execute("UPDATE documents SET replaced_by=? WHERE id=?", (new, old["id"]))
                    counts["updated" if old else "added"] += 1
                    ids.append(new)
                self.db.executemany("INSERT INTO passages(document,text,vector) VALUES(?,?,?)",
                                    [(ids[n], p, v.tobytes()) for (n, p), v in zip(cut, vectors)])
        return counts

    def passages(self):
        """Every passage of the current documents, and their vectors as one matrix."""
        with self.lock:
            rows = self.db.execute("SELECT p.id, p.text, p.vector, d.id AS document, d.url, d.source, d.title, d.published FROM passages p "
                                   "JOIN documents d ON d.id=p.document WHERE d.replaced_by IS NULL ORDER BY p.id").fetchall()
        matrix = np.frombuffer(b"".join(r["vector"] for r in rows), dtype=np.float32).reshape(len(rows), -1) if rows else np.zeros((0, 384))
        return rows, matrix

    def versions(self, url):
        with self.lock:
            return [dict(r) for r in self.db.execute("SELECT version, title, text, published, added FROM documents WHERE url=? ORDER BY version", (url,))]

    def record(self, result):
        with self.lock, self.db:
            return self.db.execute("INSERT INTO checks(claim,claim_hash,status,checked,result) VALUES(?,?,?,?,?)",
                                   (result.claim.text, content_hash(result.claim.text), result.status.value, result.checked_at,
                                    result.model_dump_json())).lastrowid

    def history(self, limit=50):
        with self.lock:
            return [json.loads(r["result"]) | {"id": r["id"]} for r in
                    self.db.execute("SELECT id, result FROM checks ORDER BY id DESC LIMIT ?", (limit,))]

    def previous(self, claim):
        with self.lock:
            row = self.db.execute("SELECT status, checked FROM checks WHERE claim_hash=? ORDER BY id DESC LIMIT 1", (content_hash(claim),)).fetchone()
        return dict(row) if row else None

    def correct(self, claim, status, note=""):
        with self.lock, self.db:
            self.db.execute("INSERT INTO corrections(claim,claim_hash,status,note,made) VALUES(?,?,?,?,?)",
                            (claim, content_hash(claim), Status(status).value, note, now()))

    def correction(self, claim):
        with self.lock:
            row = self.db.execute("SELECT status, note, made FROM corrections WHERE claim_hash=? ORDER BY id DESC LIMIT 1", (content_hash(claim),)).fetchone()
        return dict(row) if row else None

    def source_history(self):
        """For each source, how often its evidence agreed with claims that were later settled. Descriptive only."""
        table = {}
        for r in self.history(100_000):
            settled = {"Verified": "supporting", "Contradicted": "contradicting"}.get(r["status"])
            for side in ("supporting", "contradicting") if settled else ():
                for name in {e["source"] or e["url"] for e in r[side]}:
                    row = table.setdefault(name, {"agreed": 0, "disagreed": 0})
                    row["agreed" if side == settled else "disagreed"] += 1
        return table
