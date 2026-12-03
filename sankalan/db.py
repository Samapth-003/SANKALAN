"""The same schema and transactions on Render Postgres and local SQLite."""
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (name TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS companies (
 isin TEXT PRIMARY KEY, name TEXT NOT NULL, symbol TEXT NOT NULL, bse TEXT NOT NULL,
 indices TEXT NOT NULL, priority INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS links (url TEXT PRIMARY KEY, mode TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS origins (
 book TEXT NOT NULL, sheet TEXT NOT NULL, row_num INTEGER NOT NULL,
 col_name TEXT NOT NULL, url TEXT NOT NULL, PRIMARY KEY(book,sheet,row_num,col_name,url));
CREATE TABLE IF NOT EXISTS jobs (
 url TEXT PRIMARY KEY, label TEXT NOT NULL, kind TEXT NOT NULL, region TEXT NOT NULL,
 role TEXT NOT NULL, issuer TEXT NOT NULL, period INTEGER NOT NULL,
 due BIGINT NOT NULL DEFAULT 0, last_checked BIGINT NOT NULL DEFAULT 0,
 last_ok BIGINT NOT NULL DEFAULT 0, failures INTEGER NOT NULL DEFAULT 0,
 status TEXT NOT NULL DEFAULT 'waiting');
CREATE INDEX IF NOT EXISTS jobs_due ON jobs (due);
CREATE TABLE IF NOT EXISTS articles (
 id TEXT PRIMARY KEY, cluster TEXT NOT NULL, url TEXT NOT NULL, publisher TEXT NOT NULL,
 title TEXT NOT NULL, evidence TEXT NOT NULL, published BIGINT NOT NULL, raw_time TEXT NOT NULL,
 first_seen BIGINT NOT NULL, role TEXT NOT NULL, region TEXT NOT NULL, impact TEXT NOT NULL,
 symbols TEXT NOT NULL, indices TEXT NOT NULL, score INTEGER NOT NULL, reason TEXT NOT NULL,
 rank_url TEXT NOT NULL, signature TEXT NOT NULL, anchor TEXT NOT NULL,
 financial_results TEXT);
CREATE INDEX IF NOT EXISTS news_date ON articles (published);
CREATE INDEX IF NOT EXISTS news_cluster ON articles (cluster,role,published);
CREATE INDEX IF NOT EXISTS news_match ON articles (anchor,published);
"""

class Session:
    def __init__(self, conn, pg):
        self.conn = conn
        self.pg = pg

    def sql(self, statement):
        return statement.replace("%", "%%").replace("?", "%s") if self.pg else statement

    def run(self, statement, args=()):
        return self.conn.execute(self.sql(statement), args)

    def many(self, statement, rows):
        with_cursor = self.conn.cursor()
        try:
            with_cursor.executemany(self.sql(statement), rows)
        finally:
            with_cursor.close()

    def rows(self, statement, args=()):
        return [dict(row) for row in self.run(statement, args).fetchall()]

    def set(self, key, value):
        self.run("INSERT INTO settings VALUES (?,?) ON CONFLICT(name) DO UPDATE SET value=excluded.value",
                 (key, str(value)))

    def get(self, key, default=""):
        row = self.run("SELECT value FROM settings WHERE name=?", (key,)).fetchone()
        return row["value"] if row else default

@contextmanager
def session(*, schema_lock=False):
    url = os.environ.get("DATABASE_URL", "")
    pg = bool(url)
    if pg:
        import psycopg
        from psycopg.rows import dict_row
        conn = psycopg.connect(url, row_factory=dict_row, connect_timeout=10)
    else:
        if os.environ.get("RENDER"):
            raise RuntimeError("DATABASE_URL is required on Render")
        conn = sqlite3.connect(os.getenv("SQLITE_PATH", ROOT / "sankalan.sqlite3"), timeout=30)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
    try:
        db = Session(conn, pg)
        if schema_lock:
            if pg:
                db.run("SELECT pg_advisory_xact_lock(73910421)")
            else:
                db.run("BEGIN IMMEDIATE")
        yield db
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()

def initialize():
    with session(schema_lock=True) as db:
        for command in SCHEMA.split(";"):
            if command.strip():
                db.run(command)

        # Upgrade existing SQLite/PostgreSQL installations without deleting retained news.
        if db.pg:
            db.run("ALTER TABLE articles ADD COLUMN IF NOT EXISTS financial_results TEXT")
        elif not any(row["name"] == "financial_results" for row in db.rows("PRAGMA table_info(articles)")):
            db.run("ALTER TABLE articles ADD COLUMN financial_results TEXT")
