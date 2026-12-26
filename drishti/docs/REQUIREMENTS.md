# Requirements

Purpose: given an address and an instruction, return structured data with evidence, or say plainly what is missing or
refused. The first real user is SANKALAN 2.0, but nothing in DRISHTI depends on it.

| No. | Requirement | Phase | Accepted when | State |
|---|---|---|---|---|
| R1 | Read HTML pages and RSS/Atom feeds without rules for single websites | 1 | No website is named in `src/` rules; benchmarks run | Verified |
| R2 | Turn an instruction into fields | 1 | Known fields, labels, counts; what is not applied is reported | Verified, small vocabulary |
| R3 | Every returned value has evidence | 1 | 100% of values verified again before output | Verified |
| R4 | Missing information is explicit | 1 | Each requested field is a value or a reason | Verified |
| R5 | Publication times are never made up | 1 | Unclear or update-only dates give "missing"; an unstated time zone is marked | Verified |
| R6 | No access to private networks; safe redirects | 1 | Security tests pass | Verified |
| R7 | robots.txt, rate limits, retries with backoff | 1 | Tests pass | Verified |
| R8 | Bounded time, requests and size | 1 | Tests pass | Verified |
| R9 | Exact duplicates marked | 1 | Same address or same content | Verified |
| R10 | CLI, Python SDK, JSON contract | 1 | Tests pass; schema file is current | Verified |
| R11 | Field precision 95%, recall 90% | 1 to 3 | On pages not used for development | Not proven, see BENCHMARKS.md |
| R12 | JavaScript pages in an isolated browser | 2 | Tests; the Federal Reserve's list is read | Verified; not every page works |
| R13 | PDF, CSV and JSON documents | 2 | Labelled documents reach R11 | Implemented and tested; not yet measured on a labelled set |
| R14 | Bounded exploration, 85% of navigation tasks | 3 | Navigation benchmark | Not started |
| R15 | Near duplicates, F1 95% | 3 | Labelled pairs | Not started |
| R16 | Strategy reuse and change detection | 3 | Second run is cheaper, and a changed page is noticed | Not started |
| R17 | Calibrated confidence | 3 | Reliability measured on held-out pages | Not started; `confidence` is null |
| R18 | REST API | 4 | Contract in API.md, with tests | Not started |

Limits on all phases: runs on one ordinary Windows or Linux computer, free to use, no paid service required.
