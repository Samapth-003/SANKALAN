# Progress

## Phase 1: architecture and static extraction (2026-12-26)

**Implemented and verified:** safe downloads; feeds; article, listing and labelled-value extraction; instructions with
fixed vocabulary; evidence and verification; exact duplicates; explicit missing information; limits; step records and
logs; CLI; Python SDK; JSON schema.

**Implemented, not fully tested:** Dockerfile, Windows setup script, CI workflow.

**Algorithms:** paragraph density, scored headings, link grouping, SHA-256, exponential backoff with jitter.

**Files:** all of this repository is new. No existing file or repository was changed.

**Results:** TEST_REPORT.md and BENCHMARKS.md. **Defects:** KNOWN_ISSUES.md.

**Remaining:** phases 2 to 5 in ROADMAP.md. **Next task:** JSON lists, in TASKS.md.

## Phase 2: JSON, CSV, PDF and JavaScript pages (2026-12-26)

**Implemented and verified:** the browser and its isolation; JSON and CSV records; PDF text, titles and dates; PDFs shown inside
pages; rows of tables in article text; full text for lists of stories; a file of documents for PRAMAAN.

**Implemented, not fully tested:** PDF titles and dates on real files; NSE's data, because NSE did not answer.

**Files:** new `browser.py`, `data.py`, `readers.py`; changed `engine`, `document`, `article`, `dates`, `task`, `models`, `fetch`,
`cli`, `config`. Version 0.1.0 is kept as it was delivered.

**Remaining:** web tables as data, then phase 3. **Next task:** new held-out pages, in TASKS.md.
