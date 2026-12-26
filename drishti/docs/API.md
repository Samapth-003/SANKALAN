# API

## Python

- `Drishti(settings=None)`: keep one for many tasks, so that it shares rate limits and robots.txt. Use it with `with`.
- `.extract(url, instruction="", *, details=0, use_feeds=True) -> ExtractionResult`
- `.run(url, TaskSpec(fields=(...), mode="auto|list|single", limit=None), ...)`: the same, without the instruction step.
- `interpret(instruction) -> TaskSpec`
- `Settings(...)`, or `Settings.from_env()` for `DRISHTI_*` variables.

A website's problem never raises an exception. It is in `result.status` and `result.errors`.

## Instructions

Known fields: `title`, `url`, `published`, `summary`, `author`, `body`, each with common synonyms. Any other short
phrase is looked for as a label with a value beside it ("ISIN", "Face value"). "Latest 10" sets a limit. Topics
("about inflation") and periods ("since Monday") are not applied, and a warning says so.

## Result (schema 2.0)

The exact schema is [result-schema.json](result-schema.json). The fields asked for in the brief are here:

| Brief | Result |
|---|---|
| Task ID, requested URL, final source URL | `task_id`, `requested_url`, `final_url`; each record has `source_url` |
| Extracted data | `records[].fields[name].value` |
| Publication timestamp | `records[].published`, with `precision` and `timezone_stated`; null when not stated |
| Retrieval timestamp | `retrieved_at` (UTC) |
| Evidence | `evidence`: `source_url`, `document_sha256`, `xpath`, `attribute`, `json_pointer`, `page`, `rendered`, `transform`, `text` |
| Extraction method | `method` on the result and on every value |
| Validation status | `validation`, and `verified` on every value |
| Confidence score | `confidence` is always null: no calibrated estimate exists yet |
| Duplicate status | `records[].duplicate` |
| Execution duration | `duration_ms`, and per step in `steps` |
| Errors and missing information | `errors[]` with a category, `missing[]` with a reason, on the result or on a record |

`status` is `ok`, `partial` (something found, something missing), `missing` (page read, nothing found), `blocked`
(refused by the website or a safety rule) or `failed`.

**Time zones.** When a website gives a time without a zone, `published.value` has no offset and `timezone_stated` is
false. The program that uses DRISHTI decides what it means. For Indian sites that is usually +05:30, and `IST` in a
date is read as Indian time.

**Data files.** Any field name in a JSON object or a CSV heading can be asked for by its words: "sm name" finds
`sm_name`. For CSV, `json_pointer` is `/row/column`, with rows counted from 0 after the heading.

**Built pages.** When `evidence.rendered` is true, the hash is of the page after its scripts ran, so a new download
does not have the same hash.

Schema 2.0 differs from 1.0: `xpath` can be null, and `page` and `rendered` are new. `schema_version` changes its first number when a field is removed or changes meaning.

## REST (phase 4, design only)

`POST /v1/extractions` takes `{"url", "instruction" or "task", "details"}` and returns an `ExtractionResult`;
`GET /v1/health`. It will need a token, and will use the same address rules as the library.
