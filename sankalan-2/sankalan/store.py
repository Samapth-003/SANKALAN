"""Everything the app remembers, in one SQLite file."""
import json
import os
import re
import sqlite3
import threading
from datetime import datetime, timedelta, timezone

KEEP_DAYS = 30


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Store:
    def __init__(self, path, defaults):
        self.lock = threading.RLock()
        self.version = 0  # goes up with every change
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        with self.lock, self.db:
            self.db.execute("""CREATE TABLE IF NOT EXISTS items(
                id INTEGER PRIMARY KEY, source TEXT NOT NULL, url TEXT NOT NULL UNIQUE, title TEXT NOT NULL,
                summary TEXT NOT NULL, published TEXT, found TEXT NOT NULL, choice TEXT)""")
            self.db.execute("CREATE TABLE IF NOT EXISTS state(key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        if self.get("settings") is None:
            self.set("settings", defaults)

    def get(self, key, default=None):
        with self.lock:
            row = self.db.execute("SELECT value FROM state WHERE key=?", (key,)).fetchone()
        return json.loads(row[0]) if row else default

    def set(self, key, value):
        with self.lock, self.db:
            self.version += 1
            self.db.execute("INSERT OR REPLACE INTO state VALUES(?,?)", (key, json.dumps(value)))

    def add_items(self, source_id, items):
        """Save new items and update changed ones; a person's choice is kept."""
        oldest = (datetime.now(timezone.utc) - timedelta(days=KEEP_DAYS)).isoformat(timespec="seconds")
        with self.lock, self.db:
            self.version += 1
            for i in items:
                if i["published"] and i["published"] < oldest:
                    continue
                self.db.execute("""INSERT INTO items(source,url,title,summary,published,found) VALUES(?,?,?,?,?,?)
                    ON CONFLICT(url) DO UPDATE SET title=excluded.title, 
                    summary=CASE excluded.summary WHEN '' THEN summary ELSE excluded.summary END,
                    published=COALESCE(excluded.published, published)""",
                    (source_id, i["url"], i["title"], i["summary"], i["published"], now_iso()))
            self.db.execute("DELETE FROM items WHERE COALESCE(published, found) < ? AND choice IS NULL", (oldest,))

    def add_summaries(self, summaries):
        """Fill in summaries that a website's feed left out. The others stay as they are."""
        with self.lock, self.db:
            self.version += 1
            for id, url in self.db.execute("SELECT id, url FROM items WHERE summary IN ('', title)").fetchall():
                text = summaries.get(re.sub(r"(?<!:)/{2,}", "/", url))  # the ECB writes // in its addresses
                if text:
                    self.db.execute("UPDATE items SET summary=? WHERE id=?", (text, id))

    def forget_sources_except(self, source_ids):
        with self.lock, self.db:
            self.version += 1
            marks = ",".join("?" * len(source_ids))
            self.db.execute(f"DELETE FROM items WHERE source NOT IN ({marks})", source_ids)

    def load(self, items):
        """Put back items saved earlier by items()."""
        with self.lock, self.db:
            self.version += 1
            self.db.executemany("""INSERT OR IGNORE INTO items(id,source,url,title,summary,published,found,choice)
                VALUES(:id,:source,:url,:title,:summary,:published,:found,:choice)""", items)

    def known(self, source_id):
        with self.lock:
            return {r[0] for r in self.db.execute("SELECT url FROM items WHERE source=?", (source_id,))}

    def items(self):
        with self.lock:
            return [dict(r) for r in self.db.execute(
                "SELECT * FROM items ORDER BY COALESCE(published, found) DESC")]

    def choose(self, item_id, choice):
        with self.lock, self.db:
            self.version += 1
            return self.db.execute("UPDATE items SET choice=? WHERE id=?", (choice, item_id)).rowcount == 1
