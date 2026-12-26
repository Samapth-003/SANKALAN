# Test report

2026-12-26, version 0.2.0, Linux x86-64, Google Chrome.

| Check | Result |
|---|---|
| `pytest`, Python 3.13 | 195 passed, 0 failed, 0 skipped |
| `pytest`, Python 3.11 | 195 passed, 0 failed, 0 skipped |
| Coverage, lines and branches | 95% (target 85%) |
| `mypy` strict | No issues |
| `ruff check` and `ruff format --check` | No issues |
| Install from the delivered ZIP in a new environment | Works; tests pass |

Among the tests: private addresses in 18 spellings, a DNS answer that changes, unsafe redirects, a compressed 20 MB answer,
a slow answer, robots.txt in 8 states, 180 damaged pages, 8 hostile pages, 6 damaged PDFs, instructions hidden in a page, and a page
whose scripts try eleven ways to reach another server. A control run shows that WebSockets would get through without the
browser's block on host names.

Not run: anything on Windows, Edge, the Docker image, and the CI workflow.
