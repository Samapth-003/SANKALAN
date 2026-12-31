# SANKALAN 2.0

Market news for retail traders in India, checked for signs of fake news.

**Open it: https://samapth-003.github.io/SANKALAN/**

**Build something new with it: [the reusable parts](parts).** Extraction, fact checks, memory, reasoning and page pieces, each on its own like a library, with what it does and its main role.

The page is in [sankalan-2.1](sankalan-2.1), the design of the 2.1 project. It is updated about every 15 minutes by `.github/workflows/publish-news.yml`, and its README explains how. The rest of this file is about the first prototype, `index.html`.

## The first prototype: SANKALAN — Financial news intelligence (development prototype)

Public GitHub repository for the SANKALAN news-only web application. The starting site preserves the Global News, Indian News, Sub Nifty/NSE, BSE/Sensex, Watchlist, Sector Heatmap, and Calendar/P&L pages.

## Launch locally

Open **index.html** in a browser. No package installation is required for this first static prototype. For a local HTTP server, run `python -m http.server 8000` in the repository and open `http://localhost:8000`.

## Customize

**In the website:** Select **Source Manager**. Add news-channel websites, government organizations, exchange filing pages, or companies. Save and remove records. Click **Export JSON** to back up your browser-local edits. Use **Import JSON** to restore them. Changes made in the browser do **not** update the GitHub repository.

**In the code:**
- `data/sources.js` — editable reference catalog of global and Indian government sources, regulators, exchanges, and official release entry points.
- `data/companies.js` — editable curated NSE Nifty 50 / large / mid / small cap and BSE large / mid / small cap company lists; their names and sectors.
- `index.html` — UI, Source Manager, watchlist, calendars, filing-directory links, and timezone converter.

To permanently add a new company to code defaults, add its name/sector in `SANKALAN_COMPANIES.info`, then include its symbol in the applicable `SANKALAN_COMPANIES.universes.nifty` and/or `.bse` bucket. BSE's 60-company curated priority list is **not** a claim of official BSE SENSEX Sixty constituent membership. For new default sources, add an object to `SANKALAN_SOURCES` with `id, name, region, type, category, url, priority`.

The company's exchange announcement link opens the **official filing portal**; it does not yet automatically resolve a company-specific announcement or numeric BSE security code. Verify all capitalization/index classifications with exchange-published constituent files before publishing them as facts.

## Government source coverage (seeded)

Indian: RBI, SEBI, PIB, Ministry of Finance, MoSPI, MCA, CCI, IRDAI, PFRDA, DGFT, NSE, BSE. Global: White House, U.S. State Department, U.S. Department of Defense, Federal Reserve, U.S. Treasury, SEC, Israeli PMO, Israeli Foreign Affairs, Iranian Foreign Affairs.

These are **navigation links**, not active RSS collectors. Validate official URLs when onboarding or refreshing sources.

## Status and architecture

- **Implemented:** working static dashboard, editable browser-local source directory, custom company additions, JSON configuration backup/restore, official-link directory, watchlist, manual P&L, example heatmap, Eastern Time to IST session conversion.
- **Not implemented:** continuously refreshed articles, crawling or RSS ingestion, persistent multi-device accounts/database, GitHub synchronization of user-edited sources, official index refresh, licensed/live quotes, push notifications, factual event and impact classification.
- **Privacy:** browser `localStorage` is device/browser-profile-local. It is **not encrypted** and does not sync to GitHub.
- **Market sessions:** 00:00–09:14 IST pre-market, 09:15–15:29 IST present session, 15:30–23:59 IST after-market; exchange pre-open is 09:00–09:15 IST. Exchange holidays/weekends need a calendar feed for full automatic classification.
- **Priority editorial topics:** United States, U.S.–Iran developments, Israeli government/Benjamin Netanyahu, geopolitical risk, oil, U.S. rates and monetary policy. Distinguish reporting from official assertions.

## Next production milestone

Create a backend with persistent source registry and change history, then attach per-source RSS/official APIs or compliant website adapters. Store exact source URL, publication time, fetched time, normalized IST time, document hash, event type, company/exchange identifiers, and source status. Avoid scraping restricted sites without permission. Use a scheduler/worker for continuous collection and a front-end API for live views. Add index-membership reconciliation from official NSE/BSE constituent files.

This prototype deliberately does not show unverified "live" facts or made-up prices.
