# API, contract 1.1

New in 1.1: `signals.reading` and the search method `weighted`. Nothing was removed.

## Python

```python
from smriti import NewMemory, Smriti, Source

with Smriti("data/smriti.db", timezone="Asia/Kolkata") as smriti:
    space = smriti.space("sankalan", agent="reader")  # one namespace, seen by one agent
    stored = space.remember(NewMemory(content="...", key="https://...", source=Source(name="rbi.org.in")))
    space.search("What is the repo rate?").answers
```

| Method of `Space` | Does |
|---|---|
| `remember`, `remember_many` | store; a batch is stored fully or not at all |
| `get`, `by_key`, `versions`, `recent` | read |
| `update` | new version; the old one stays |
| `verify(id, status, at=)` | record a check. SMRITI never raises a status by itself |
| `forget`, `end_session`, `erase_namespace` | erase for good |
| `search(query, limit, category, as_of, known_at, since, until, method)` | hits and answers |
| `timeline(subject, relation, period, known_at)`, `conflicts()`, `related(name, steps)` | facts |
| `context(query, max_characters)` | search result as JSON lines for a prompt |
| `procedures(task)`, `record_attempt(id, succeeded, failure, duration_ms, attempt_id)` | ways of working and how they did |
| `consolidate`, `reindex`, `stats`, `audit` | upkeep |

`Smriti(on_sensitive=...)` is `"remove"` (default), `"refuse"` or `"keep"`.

`method` is `hybrid` (default: weighted ranking, then a model reads the best 30), `weighted` (without that model, faster),
`rrf`, `keyword` or `semantic`.

**Keys make storing safe to repeat.** The same key with the same content changes nothing. With other content it makes a
new version. A key belongs to the agent that used it. If a changed item comes with the first `observed_at`, the new
version is dated now, because that is when the change was seen.

**`observed_at` is when you first saw it**, not when it was published. Setting it to the publication time makes `known_at`
too optimistic.

## Web service

Start it with `smriti serve`, then see http://localhost:8200/docs. Each call but `/v1/health` needs
`Authorization: Bearer <token>`. A token opens one namespace as one agent, with the role `reader`, `writer` or `owner`.

| Call | Role |
|---|---|
| `POST /v1/memories`, `POST /v1/memories/batch` | writer |
| `GET /v1/memories?key=&category=&session=`, `GET /v1/memories/{id}`, `GET /v1/memories/{id}/versions` | reader |
| `PATCH /v1/memories/{id}` with `{"changes": {...}}`, `DELETE /v1/memories/{id}` | writer |
| `POST /v1/memories/{id}/verification`, `POST /v1/memories/{id}/attempts` | writer |
| `POST /v1/search`, `POST /v1/context`, `POST /v1/procedures/search` | reader |
| `GET /v1/timeline`, `GET /v1/conflicts`, `GET /v1/related`, `GET /v1/stats` | reader |
| `DELETE /v1/sessions/{session}`, `POST /v1/consolidate` | writer |
| `GET /v1/audit`, `DELETE /v1/namespace` | owner |

Errors are `{"detail": ...}`: 401 no valid token, 403 role too low, 404 not there **or not yours**, 411 and 413 size, 422 input.

`SmritiClient(url, token)` has the same method names. It repeats lost calls safely, and raises `Unavailable` when the
service is off, so that the application can go on without memory.

## Links to the other systems (`smriti.adapters`)

| Function | Does |
|---|---|
| `save_drishti(space, result)` | stores the records of an `ExtractionResult` (1.0 or 2.0), and which method read the website and whether it worked |
| `to_pramaan(memories)` | body for PRAMAAN's `POST /v1/documents` |
| `save_pramaan(space, memory_id, result)` | puts PRAMAAN's status on a memory |
| `from_sankalan(state)` | memories from SANKALAN's `state.json` |

An unknown contract version is refused. `save_drishti(..., zone=)` reads dates without a time zone in that zone, and notes it
in the metadata.

`smriti.collect.collect(space, sites, stories)` runs DRISHTI and stores what it reads. It records whether each website
answered, and leaves out one that failed three times and never worked. DRISHTI's own code does not call SMRITI.
