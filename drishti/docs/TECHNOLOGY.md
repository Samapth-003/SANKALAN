# Technology choices

Versions and licences were looked up on 2026-12-26.

| Need | Choice | Licence | Why |
|---|---|---|---|
| HTTP | httpx2 | BSD-3 | Pydantic's continuation of HTTPX, which its page says has had limited activity. Needs Python 3.11. |
| HTML and XML | lxml | BSD-3 | One tree for pages and feeds, and XPath for evidence. BeautifulSoup has no XPath. |
| robots.txt | Protego | BSD-3 | Wildcards and crawl delay. |
| PDF | pypdfium2 (PDFium) | BSD-3 and Apache-2.0 | Permissive licence, letter sizes, used in Chrome. PyMuPDF is AGPL and would bind everyone who uses DRISHTI. |
| Browser, optional | Playwright | Apache-2.0 | Its request routing lets DRISHTI answer every request. Uses the installed Chrome or Edge. |
| Data contract | Pydantic | MIT | As in the brief. |
| CLI | argparse | Python | Nothing to install. |
| Tests, types, style | pytest, mypy, ruff | MIT | fpdf2 (LGPL-3.0) makes PDF files in tests only. |

Planned, to be checked again when the phase starts: SQLite before PostgreSQL, because there is no server;
FastAPI for REST; sentence embeddings only if they beat simple word matching on a labelled set.

**Licence of DRISHTI: Apache-2.0.** All dependencies allow it, it permits any use, and it includes a patent grant.
