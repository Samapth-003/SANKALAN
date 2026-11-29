# SANKALAN 2.0 frontend

## Run locally

From this directory, run `python -m http.server 8000 --directory dist` (or use `py` on Windows), then open [http://localhost:8000](http://localhost:8000). No build step or dependencies are required. Run `node --test tests/frontend.test.mjs` to check publication windows, deduplication and CSV export.

## Project phases

1. **Frontend.** News Desk combines sample releases and filings. Use Indian News for official notices, the company pages for issuer and exchange links, and Feature Review for review status and filtered CSV export. Review status is browser-local. A filing shown on both exchanges has one record with both exchange links and their publication times. The combined desk uses the first publication time. The SENSEX register uses BSE’s publication time.
2. **Backend and news extraction.** Connect official feeds or permitted source adapters. Capture publication timestamps, original document links and source identifiers. Deduplicate new filings and provide a feed API.
3. **Training and testing.** Collect and label real records, then split them by date before training. Evaluate extraction and classification on held-out data.

The sample edition uses 27 November 2026 IST. The overnight window covers publications after 4:00 PM on the prior day and before 9:00 AM on the edition day. The day window includes 9:00 AM through 4:00 PM IST. Companies and size groups reflect curated demo coverage. Sample article links go to real publication portals. Exported rows include a sample flag and link type.
