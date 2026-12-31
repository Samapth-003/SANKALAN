# Architecture

## Purpose

SMRITI keeps what other programs learn, and gives it back with its source, its date and its open disputes. It serves
SANKALAN 2.0 but knows nothing about it: DRISHTI, PRAMAAN and SANKALAN connect through `adapters.py`, by their JSON only.

```mermaid
flowchart LR
  D[DRISHTI: reads websites] -->|ExtractionResult 1.0, 2.0| A[adapters]
  S[SANKALAN: state.json] --> A
  A --> M[(SMRITI)]
  M -->|documents| P[PRAMAAN: checks claims]
  P -->|status| M
  M -->|context, timelines, known_at| T[TARKA: reasons, later]
```

## Storing

```mermaid
flowchart LR
  I[NewMemory] --> C[check the input] --> X[cut out secrets and personal numbers] --> K[category] --> F[facts and names]
  F --> U{same key and content?} -->|yes| O[unchanged]
  U -->|no| E[vectors] --> W[one transaction: version, facts, vectors, words, near copies, log] --> R[open conflicts]
```

## Finding

```mermaid
flowchart LR
  Q[question] --> T[days and relations asked for] --> N[namespace, agent, expiry, known_at]
  N --> B[BM25, best 60] & V[cosine, best 60] --> S[six signals, weighted sum] --> Z[a model reads the best 30 with the question] --> G[fold near copies] --> H[hits]
  N --> L[claims to timeline] --> A[answers: known, disputed or unknown]
```

## The main idea: claims are stored, truth is worked out

A fact row says "source S stated that R of X is V, from day D". Rows are never corrected. `timeline.py` orders the claims
each time they are needed:

- A later stated start ends the earlier value. The order of storing plays no part.
- Two values from the same day are a **dispute**. So is an undated report of another value after a stated start.
- A checked claim wins over unchecked ones, and the loser stays visible under `rejected`. A contradicted claim never answers.
- A figure has one true value for its period. A source that corrects itself wins over its own old value.
- A start that nobody stated is marked `start_stated: false`.

Three times are kept apart: when something **held** (`valid_from`, `valid_to`), when it was **published**, and when it was
**first seen** (`observed_at`). `known_at` filters on the last one. That lets TARKA be tested on the past without knowing
the future.

## Database

```mermaid
erDiagram
  memories ||--o{ facts : states
  memories ||--o{ entities : names
  memories ||--o{ vectors : "has pieces"
  memories ||--o{ bands : "MinHash index"
  memories ||--o{ verifications : "was checked"
  memories ||--o{ attempts : "was tried"
  memories ||--o{ links : "near_copy, derived_from"
  memories ||--|| words : "FTS5 index"
```

`memories` has one row for each version: `(id, version)` is unique and `superseded_by_version` points to the next one.
`tokens` and `audit` stand alone. The full definition with its indexes is in `src/smriti/migrations.py`; the file's
`user_version` says which steps it has.

## Technology

| Brief suggests | Used | Why |
|---|---|---|
| PostgreSQL, pgvector, SQLAlchemy, Alembic | SQLite with FTS5, NumPy, own migrations | Sam has no server and uses Windows. SQLite comes with Python: no installation, one file to back up. Limits are measured in BENCHMARKS.md |
| Sentence Transformers | the same model (all-MiniLM-L6-v2) through ONNX Runtime | 23 MB instead of a PyTorch installation. Any object with `name` and `embed` can replace it |
| PostgreSQL full-text search | FTS5 with BM25 | same job |
| FastAPI, Pydantic, Pytest, Docker, GitHub Actions | the same | |

A move to PostgreSQL means rewriting `store.py` and `migrations.py`; the other modules hold no storage code, except for
a few statements in `engine.py` and `tokens.py`.

## Modules of the brief

| Module | State | Where |
|---|---|---|
| Ingestion, storage, versions, expiry, deletion | done, tested | `engine.py`, `store.py` |
| Classification | done with simple rules; accuracy **not measured** | `facts.py` |
| Fact and entity extraction | rules for posts, policy rates of RBI, Fed and ECB, currency reserves, results, acquisitions, exchange notices and SEBI orders, in English | `facts.py` |
| Full articles | through DRISHTI | `collect.py` |
| Embeddings, vector, keyword and hybrid search, ranking, reranking | done, measured | `embed.py`, `ranking.py` |
| Temporal intelligence, contradictions | done, measured on small sets | `timeline.py` |
| Knowledge graph | one table of facts, walked up to three steps | `related()` |
| Consolidation | facts confirmed by two independent sources become semantic memories | `consolidate()` |
| Context assembly | done, tested | `context()` |
| Isolation, access, audit | done, tested | `store.py`, `tokens.py` |
| REST API, Python SDK, client, command line | done, tested | `server.py`, `client.py`, `cli.py` |
