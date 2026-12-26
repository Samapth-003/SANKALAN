# Architecture

## How a claim is checked

1. **Extract** (`claims.py`). Text is split into single statements. Each is sorted as a fact, opinion, prediction, assumption or question, and its names, quantities and dates are recorded. Only facts go on.
2. **Search** (`retrieval.py`). The evidence memory is searched by keywords (BM25) and by meaning (sentence vectors). The two rankings are joined.
3. **Compare** (`stance.py`). An open language inference model reads the claim beside each sentence. A layer that PRAMAAN trained combines its scores with exact checks of numbers, dates, names, negation and direction (`numbers.py`). The exact checks can take a decision away but never add one: a source that does not state a number cannot confirm it.
4. **Weigh the sources** (`sources.py`). Each source is official, a fact-checker, news, social or unknown, judged from its web address and `config/sources.json`. The same website, copied text or the same news agency counts as one origin. The claim's own source cannot confirm it.
5. **Decide** (`verify.py`). Fixed rules turn the evidence into a status, so the same evidence always gives the same answer.
6. **Remember** (`memory.py`). The result, with its evidence, is stored in SQLite.

## Choices

- **No PyTorch to run it.** The models are in ONNX format and run with ONNX Runtime. That keeps the installation small. PyTorch is only needed to rebuild `models/nli`.
- **No text-generating model.** PRAMAAN never writes evidence, so it cannot invent any.
- **SQLite with vectors in a table.** Every search reads all vectors. That is fast for thousands of documents. Beyond about 100,000 passages, move to PostgreSQL with pgvector.
- **PRAMAAN does not open web pages.** It takes documents from another program. DRISHTI is meant to supply them.

## Database

| Table | Holds |
|---|---|
| documents | Text, address, source, dates, SHA-256 hash, version. Changed text becomes a new version, and the old one is kept |
| passages | Pieces of about 60 words with their vectors |
| checks | Every result in full |
| corrections | What a person decided. Shown with later checks, but it never changes the evidence |

`PRAGMA user_version` holds the schema version. Add a script to `_MIGRATIONS` to change the schema.

## API, contract version 1.0

`python -m pramaan serve`, then open http://localhost:8100/docs for every field.

| Call | Does |
|---|---|
| POST /v1/check | Checks one claim. Send `evidence` to use your own documents instead of the memory |
| POST /v1/check-text | Checks every statement in a text |
| POST /v1/claims | Lists the statements in a text without checking them |
| POST /v1/documents | Adds evidence |
| POST /v1/compare | Tells whether two texts are copies |
| GET /v1/history, GET /v1/sources | Past checks, and how often each source agreed with settled claims |
| POST /v1/corrections | Stores a person's decision |
| GET /v1/health | Version and number of documents |

## Security

- The API listens on this computer only. It refuses to open to others unless `PRAMAAN_API_KEY` has 16 characters or more. It has no HTTPS of its own, so put it behind a program that does.
- Evidence is only ever compared. Instructions inside it are never followed.
- Sizes of texts and lists are limited. There are no user accounts yet.
