"""The record of every judgement, what the market did afterwards, and what people said about it. One SQLite file.

Nothing here trains a model. Judgements with their outcomes are kept so that a later training can use them, after checks.
"""

import csv
import hashlib
import json
import sqlite3
import threading
from datetime import datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

from .schemas import Judgement, Story, Verdict

INDIA = ZoneInfo("Asia/Kolkata")
VERSION = 1
TABLES = """
CREATE TABLE judgements (
  id INTEGER PRIMARY KEY, story TEXT NOT NULL, title TEXT NOT NULL, published TEXT, verdict TEXT NOT NULL,
  judged_at TEXT NOT NULL, input TEXT NOT NULL, judgement TEXT NOT NULL, fingerprint TEXT NOT NULL UNIQUE);
CREATE INDEX judgements_story ON judgements(story);
CREATE TABLE outcomes (
  judgement INTEGER NOT NULL REFERENCES judgements(id) ON DELETE CASCADE, index_name TEXT NOT NULL, session TEXT NOT NULL,
  change REAL NOT NULL, normal REAL NOT NULL, PRIMARY KEY (judgement, index_name));
CREATE TABLE feedback (
  id INTEGER PRIMARY KEY, judgement INTEGER NOT NULL REFERENCES judgements(id) ON DELETE CASCADE,
  verdict TEXT NOT NULL, note TEXT NOT NULL, at TEXT NOT NULL);
"""


def read_prices(path: str | Path) -> dict[str, dict[str, float]]:
    """A CSV file with the columns date, index and close, such as 2026-12-24,NIFTY,25100.5"""
    prices: dict[str, dict[str, float]] = {}
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = csv.DictReader(f)
        if not {"date", "index", "close"} <= set(rows.fieldnames or []):
            raise ValueError("The price file needs the columns date, index and close")
        for number, row in enumerate(rows, 2):
            try:
                day, close = datetime.strptime(row["date"], "%Y-%m-%d").date().isoformat(), float(row["close"])
            except (ValueError, TypeError):
                raise ValueError(f"Line {number} of the price file is not a date and a number") from None
            if not 0 < close < float("inf"):
                raise ValueError(f"Line {number} of the price file has a price that is not above zero")
            prices.setdefault(row["index"], {})[day] = close
    return prices


class Journal:
    def __init__(self, path: str | Path = ":memory:"):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._lock = threading.Lock()
        self._db.execute("PRAGMA foreign_keys = ON")
        found = self._db.execute("PRAGMA user_version").fetchone()[0]
        if found == 0:
            self._db.executescript(f"BEGIN; {TABLES} PRAGMA user_version = {VERSION}; COMMIT;")
        elif found != VERSION:
            raise ValueError(f"The journal has format {found}; this TARKA knows format {VERSION}")

    def close(self) -> None:
        self._db.close()

    def record(self, story: Story, j: Judgement) -> int:
        """Store a judgement. The same judgement of the same story is stored once, however often it is sent."""
        given = story.model_dump_json()
        same = json.dumps([given, j.verdict, j.reason, j.versions, j.leads], sort_keys=True)
        fingerprint = hashlib.sha256(same.encode()).hexdigest()
        with self._lock, self._db:
            self._db.execute(
                "INSERT OR IGNORE INTO judgements(story, title, published, verdict, judged_at, input, judgement, fingerprint) VALUES (?,?,?,?,?,?,?,?)",
                (j.story, j.title, story.published.isoformat() if story.published else None, j.verdict, j.judged_at.isoformat(), given, j.model_dump_json(), fingerprint),
            )
            return self._db.execute("SELECT id FROM judgements WHERE fingerprint = ?", (fingerprint,)).fetchone()[0]

    def history(self, limit: int = 50) -> list[dict]:
        with self._lock:
            rows = self._db.execute("SELECT id, judgement FROM judgements ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [{"id": i, **json.loads(j)} for i, j in rows]

    def feedback(self, judgement: int, verdict: Verdict, note: str, at: datetime) -> None:
        with self._lock, self._db:
            if not self._db.execute("SELECT 1 FROM judgements WHERE id = ?", (judgement,)).fetchone():
                raise KeyError(judgement)
            self._db.execute("INSERT INTO feedback(judgement, verdict, note, at) VALUES (?,?,?,?)", (judgement, verdict, note, at.isoformat()))

    def add_outcomes(self, prices: dict[str, dict[str, float]], normal: dict[str, float]) -> int:
        """Fill in what each index did in the first session that could react. Judgements without a time are left out."""
        with self._lock, self._db:
            waiting = self._db.execute("SELECT id, published FROM judgements WHERE published IS NOT NULL AND id NOT IN (SELECT judgement FROM outcomes)").fetchall()
            added = 0
            for number, published in waiting:
                when = datetime.fromisoformat(published).astimezone(INDIA)
                same_day = when.time() < time(15, 30)
                done = False
                for index, closes in prices.items():
                    if index not in normal:
                        continue
                    days = sorted(closes)
                    day = next((i for i, d in enumerate(days) if d > when.date().isoformat() or (same_day and d == when.date().isoformat())), None)
                    # The day before must be in the file too. A gap of more than a week means that sessions are missing.
                    if not day or (datetime.fromisoformat(days[day]) - datetime.fromisoformat(days[day - 1])).days > 7:
                        continue
                    if (datetime.fromisoformat(days[day]).date() - when.date()).days > 7:
                        continue
                    self._db.execute(
                        "INSERT INTO outcomes VALUES (?,?,?,?,?)",
                        (number, index, days[day], closes[days[day]] / closes[days[day - 1]] - 1, normal[index]),
                    )
                    done = True
                added += done
        return added

    def score(self) -> dict:
        """Average size of NIFTY's move, in normal sessions, after each verdict. Each session counts once per verdict."""
        with self._lock:
            rows = self._db.execute("""
                SELECT verdict, COUNT(*), AVG(size) FROM (
                  SELECT DISTINCT j.verdict, o.session, ABS(o.change) / o.normal AS size
                  FROM outcomes o JOIN judgements j ON j.id = o.judgement WHERE o.index_name = 'NIFTY')
                GROUP BY verdict""").fetchall()
            said = self._db.execute("""
                SELECT COUNT(*), SUM(f.verdict = j.verdict) FROM feedback f JOIN judgements j ON j.id = f.judgement
                WHERE f.id IN (SELECT MAX(id) FROM feedback GROUP BY judgement)""").fetchone()
        return {
            "after": {v: {"sessions": n, "average_move": round(size, 2)} for v, n, size in rows},
            "feedback": {"stories": said[0], "agreed": said[1] or 0},
            "note": "A normal session has an average move of 0.8. Below about 100 sessions for each verdict, differences are mostly chance.",
        }
