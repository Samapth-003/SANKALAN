# Changelog

## 0.2.1 (2026-12-26)

- `python -m drishti.sankalan` writes the missing summaries of Federal Reserve and ECB notices for SANKALAN's page.

## 0.2.0 (2026-12-26, not released)

- Reads JSON, CSV and PDF files, and pages that JavaScript builds.
- Full text from listed stories, also from PDFs that a page shows. Rows of data tables are part of the text.
- Dates such as 21/12/2026, where only one reading is possible.
- Result schema 2.0: `xpath` can be null; `page` and `rendered` are new.
- Fixed: "latest 5 headlines with full text" was read as a request for one story.

## 0.1.0 (2026-12-26, not released)

First version: static extraction from feeds, article pages and listing pages, with evidence, CLI and Python SDK.
