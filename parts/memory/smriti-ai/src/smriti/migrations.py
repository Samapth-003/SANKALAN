"""The database, built step by step. A step that was released is never edited; a change is a new step at the end."""

import sqlite3

from .errors import NewerDatabase

STEPS = [
    """
CREATE TABLE memories(
  row INTEGER PRIMARY KEY,
  id TEXT NOT NULL,
  version INTEGER NOT NULL,
  namespace TEXT NOT NULL,
  agent TEXT NOT NULL,
  category TEXT NOT NULL,
  content TEXT NOT NULL,
  content_sha256 TEXT NOT NULL,
  key TEXT,
  source_name TEXT NOT NULL,
  source_url TEXT NOT NULL,
  source_location TEXT NOT NULL,
  document_sha256 TEXT NOT NULL,
  published_at TEXT,
  created_at TEXT NOT NULL,
  observed_at TEXT NOT NULL,
  valid_from TEXT,
  valid_to TEXT,
  last_accessed_at TEXT,
  expires_at TEXT,
  importance REAL NOT NULL,
  verification TEXT NOT NULL,
  private INTEGER NOT NULL,
  session TEXT NOT NULL,
  superseded_by_version INTEGER,
  removed TEXT NOT NULL,
  steps TEXT NOT NULL,
  metadata TEXT NOT NULL,
  UNIQUE(id, version)
);
CREATE UNIQUE INDEX memories_key ON memories(namespace, agent, key) WHERE key IS NOT NULL AND superseded_by_version IS NULL;
CREATE INDEX memories_current ON memories(namespace, category, observed_at) WHERE superseded_by_version IS NULL;
CREATE INDEX memories_hash ON memories(namespace, content_sha256);
CREATE INDEX memories_expiry ON memories(expires_at) WHERE expires_at IS NOT NULL;

CREATE TABLE facts(
  row INTEGER PRIMARY KEY,
  memory INTEGER NOT NULL REFERENCES memories(row) ON DELETE CASCADE,
  namespace TEXT NOT NULL,
  subject TEXT NOT NULL,
  subject_key TEXT NOT NULL,
  relation TEXT NOT NULL,
  value TEXT NOT NULL,
  value_key TEXT NOT NULL,
  kind TEXT NOT NULL,
  period TEXT NOT NULL,
  valid_from TEXT,
  valid_to TEXT
);
CREATE INDEX facts_subject ON facts(namespace, subject_key, relation, period);
CREATE INDEX facts_value ON facts(namespace, value_key);
CREATE INDEX facts_memory ON facts(memory);

CREATE TABLE entities(
  memory INTEGER NOT NULL REFERENCES memories(row) ON DELETE CASCADE,
  namespace TEXT NOT NULL,
  key TEXT NOT NULL,
  name TEXT NOT NULL,
  type TEXT NOT NULL,
  PRIMARY KEY(memory, key)
) WITHOUT ROWID;
CREATE INDEX entities_key ON entities(namespace, key);

CREATE TABLE vectors(
  row INTEGER PRIMARY KEY,
  memory INTEGER NOT NULL REFERENCES memories(row) ON DELETE CASCADE,
  namespace TEXT NOT NULL,
  model TEXT NOT NULL,
  vector BLOB NOT NULL
);
CREATE INDEX vectors_memory ON vectors(memory);
CREATE INDEX vectors_namespace ON vectors(namespace, model);

CREATE TABLE bands(
  namespace TEXT NOT NULL,
  band INTEGER NOT NULL,
  memory INTEGER NOT NULL REFERENCES memories(row) ON DELETE CASCADE,
  PRIMARY KEY(namespace, band, memory)
) WITHOUT ROWID;
CREATE INDEX bands_memory ON bands(memory);

CREATE TABLE verifications(
  row INTEGER PRIMARY KEY,
  memory INTEGER NOT NULL REFERENCES memories(row) ON DELETE CASCADE,
  status TEXT NOT NULL,
  agent TEXT NOT NULL,
  at TEXT NOT NULL
);
CREATE INDEX verifications_memory ON verifications(memory, at);

CREATE TABLE links(
  namespace TEXT NOT NULL,
  from_id TEXT NOT NULL,
  to_id TEXT NOT NULL,
  kind TEXT NOT NULL,
  PRIMARY KEY(from_id, to_id, kind)
) WITHOUT ROWID;
CREATE INDEX links_to ON links(to_id);

CREATE TABLE attempts(
  row INTEGER PRIMARY KEY,
  namespace TEXT NOT NULL,
  memory_id TEXT NOT NULL,
  succeeded INTEGER NOT NULL,
  failure TEXT,
  duration_ms REAL,
  attempt_id TEXT,
  at TEXT NOT NULL
);
CREATE UNIQUE INDEX attempts_id ON attempts(memory_id, attempt_id) WHERE attempt_id IS NOT NULL;
CREATE INDEX attempts_memory ON attempts(memory_id);

CREATE TABLE tokens(
  sha256 TEXT PRIMARY KEY,
  namespace TEXT NOT NULL,
  agent TEXT NOT NULL,
  role TEXT NOT NULL,
  created_at TEXT NOT NULL,
  UNIQUE(namespace, agent)
) WITHOUT ROWID;

CREATE TABLE audit(
  row INTEGER PRIMARY KEY,
  namespace TEXT NOT NULL,
  agent TEXT NOT NULL,
  action TEXT NOT NULL,
  memory_id TEXT,
  count INTEGER NOT NULL,
  at TEXT NOT NULL
);
CREATE INDEX audit_namespace ON audit(namespace, row);

CREATE VIRTUAL TABLE words USING fts5(content, content='memories', content_rowid='row', tokenize='porter unicode61');
CREATE TRIGGER words_insert AFTER INSERT ON memories BEGIN
  INSERT INTO words(rowid, content) VALUES(new.row, new.content);
END;
CREATE TRIGGER words_delete AFTER DELETE ON memories BEGIN
  INSERT INTO words(words, rowid, content) VALUES('delete', old.row, old.content);
END;
""",
]


def migrate(db: sqlite3.Connection) -> None:
    """Bring the file up to date. Each step happens fully or not at all, also when two programs start together."""
    while True:
        db.execute("BEGIN IMMEDIATE")
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version > len(STEPS):
            db.execute("ROLLBACK")
            raise NewerDatabase(f"This file was written by a newer version of SMRITI ({version}, not {len(STEPS)}). Update SMRITI.")
        if version == len(STEPS):
            db.execute("COMMIT")
            return
        db.execute("ROLLBACK")
        try:
            db.executescript(f"BEGIN EXCLUSIVE;{STEPS[version]}PRAGMA user_version={version + 1};COMMIT;")
        except sqlite3.OperationalError:
            if db.in_transaction:
                db.execute("ROLLBACK")
            if db.execute("PRAGMA user_version").fetchone()[0] == version:
                raise  # not a race with another program: a real failure
