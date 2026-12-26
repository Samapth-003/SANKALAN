# Architecture

## Version 0.2

```mermaid
flowchart TD
  I[Instruction] --> T[task: fields, mode, limit]
  T --> F[fetch: address rules, robots.txt, rate limit, retries]
  F --> D[document: decode, parse, hash]
  D -->|feed| FE[feed]
  D -->|one story or record| A[article]
  D -->|many stories| L[listing]
  D -->|JSON, CSV, PDF| DA[data]
  L -->|page announces a feed| F
  D -->|nothing without JavaScript| B[browser: build the page]
  B -->|each file it needs| F
  B --> D
  DA --> C
  FE --> C[candidates: choose]
  A --> C
  L --> C
  C -->|fields missing, details allowed| F
  C --> V[verify: derive each value again from a fresh parse]
  V --> U[mark exact duplicates]
  U --> R[ExtractionResult: records, missing, errors, steps]
```

| Module | Does | Knows nothing about |
|---|---|---|
| `urls` | Which addresses are allowed, and when two are the same | HTTP |
| `fetch` | One safe, polite download; budgets | HTML |
| `document` | Tree, decoding, places and transforms | Which fields exist |
| `dates` | Dates as websites write them | Documents |
| `feed`, `article`, `listing` | Candidates for each field | The network |
| `readers`, `data` | JSON, CSV and PDF as plain data, and candidates from it | The network |
| `browser` | A page as JavaScript leaves it. Has no network of its own | What is looked for |
| `candidates` | Choice between methods, verification | How candidates were found |
| `engine` | Order of steps, result, status | Parsing rules |

**One rule holds it together.** A value can only be made by `Document.derive(place, transform)`. A place is an XPath,
with an attribute or a JSON pointer where needed, or a JSON pointer alone for data and PDF files. So no value can exist without evidence, and anyone can check one by
deriving it again. A later language model must follow the same rule: it may point at a place, and may not write a value.

## Algorithms

- **Article body:** paragraph density. Each paragraph gives its length, less twice its link text, to its parent, and
  half to its grandparent. The highest total wins.
- **Heading:** each heading is scored by element, class, agreement with the page's own title, and repetition, because
  an `h1` often names the website and not the story.
- **Listing:** links are grouped by their path of elements and classes. A group is scored by headline length, headings,
  dates beside the links, address shape and size.
- **Data:** the list whose objects look most like stories, by the names of their fields and the form of their values.
- **PDF:** the title is the block with the largest letters near the top. Lines that repeat on most pages are dropped.
- **Agreement:** when several methods find a field, the result names those that agree and those that differ. This is
  a count, not a probability.
- **Duplicates:** SHA-256 of the normalised fields, and canonical addresses.
- **Retries:** exponential backoff with full jitter, and `Retry-After`.

## The browser

The browser cannot reach the network. DRISHTI answers every request the page makes, with the same `Fetcher`: scripts and
data by GET only, after the checks for address, robots.txt, size and time. Pictures, frames, forms, WebSockets and
service workers get nothing. Each page gets a new browser with no cookies. In `auto` mode the browser starts only when
the page has little or nothing without it, because it costs one to ten seconds.

Cost: every other step is close to linear in the size of the page. The largest test page takes well under a second.

## Later phases

The parts still to come attach at fixed points: a planner decides which addresses go to `fetch`, inside the same `Budget`.

### Strategy store (phase 3, design only)

SQLite by default, because no server is available. The same tables work in PostgreSQL.

```sql
CREATE TABLE site_structure (
  id INTEGER PRIMARY KEY, host TEXT NOT NULL, path_pattern TEXT NOT NULL,
  fingerprint TEXT NOT NULL,            -- of element paths, not of content
  first_seen TEXT NOT NULL, last_seen TEXT NOT NULL,
  UNIQUE (host, path_pattern, fingerprint));
CREATE TABLE strategy (
  id INTEGER PRIMARY KEY, structure_id INTEGER NOT NULL REFERENCES site_structure(id),
  field TEXT NOT NULL, place TEXT NOT NULL, transform TEXT NOT NULL, navigation TEXT NOT NULL DEFAULT '[]',
  successes INTEGER NOT NULL DEFAULT 0, failures INTEGER NOT NULL DEFAULT 0, last_used TEXT);
CREATE TABLE execution (
  task_id TEXT PRIMARY KEY, structure_id INTEGER REFERENCES site_structure(id), strategy_id INTEGER REFERENCES strategy(id),
  status TEXT NOT NULL, failure_category TEXT, fields_checked INTEGER, fields_rejected INTEGER,
  duration_ms REAL NOT NULL, started_at TEXT NOT NULL);
CREATE INDEX strategy_lookup ON strategy (structure_id, field);
```

This is experience, not training: it stores which places worked. No model weights change.

### Links to other projects

SMRITI is optional. DRISHTI will send it finished `ExtractionResult` objects, with `task_id` as the key that makes a
repeated send harmless, and will work the same when SMRITI does not answer. PRAMAAN can use `evidence` and
`document_sha256` to trace a claim to its source.
