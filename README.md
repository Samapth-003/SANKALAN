# SANKALAN 2.0

The Python backend serves the uploaded HTML byte for byte at `/Sankalan.html`. Open `/` to run that page with its database connection. The same-origin host and its external adapter connect the existing news panels, date controls and article dialog to the Python service. Opening the HTML directly runs the original offline snapshot.

The home board, charts and heatmaps retain their dated snapshot values. Live collection in this version covers news and filings. Choose **India → Government bodies**, **Foreign → All foreign news**, or **NIFTY → NIFTY news** for stored releases. The date defaults to the most recent eligible publication in that section. **Summarize / ask** opens the existing article dialog with a source-linked summary. The host refreshes open news panels every 30 seconds. The workbook registry and company names stay out of news cards unless a release mentions them.

## Run on Windows in Visual Studio or VS Code

1. Install Python 3.13 or 3.12. Extract the ZIP, then choose **File → Open → Folder** and select the folder containing `run.cmd` and `start.py`.
2. Open a PowerShell terminal in that folder and run the command below. The launcher creates a project-local Python environment and installs the dependencies. The first installation needs internet access.
3. When Uvicorn prints its address, open [NIFTY news](http://127.0.0.1:8000/#nifty/news). Leave the terminal running for collection. New installations start with an empty news database. The **Collection status** link shows when the worker last checked its publishers. Press **Ctrl+C** to stop.

```powershell
.\run.cmd
```

If port 8000 is occupied, use `.\run.cmd --port 8001` and open [SANKALAN on port 8001](http://127.0.0.1:8001/#nifty/news). For phone access on your own Wi-Fi, use `.\run.cmd --lan` and open `http://<laptop-LAN-IP>:8000/#nifty/news` on the phone. Windows may ask to allow access on private networks.

The same project can be run directly from Python. On Windows, after setup, use `.\.venv\Scripts\python.exe start.py`. On macOS or Linux use `python3 -m venv .venv`, then `.venv/bin/python -m pip install -r requirements.txt` and `.venv/bin/python start.py`. Locally the database is `sankalan.sqlite3`. For PostgreSQL install `requirements-render.txt` and set `DATABASE_URL`.

## Deploy this branch on Render

1. Sign in to Render and connect your GitHub account with access to the private **Samapth-003/SANKALAN** repository.
2. Choose **New → Blueprint**, select the repository and branch **sankalan-2-python-news**, and use `render.yaml` at the repository root. Use this branch for both services.
3. Set `APP_EMAIL` and a strong `APP_PASSWORD` when prompted. Review the costs for the web service, always-on background worker and persistent PostgreSQL database before clicking **Deploy Blueprint**. The blueprint places them together in Singapore and restricts database access to the Render network.
4. For primary U.S. corporate filings, add `SEC_CONTACT` with your real contact email on the **worker**. For AI sentence selection, add `OPENAI_API_KEY` on the **web service**. You may set `OPENAI_MODEL` to a Responses API model supporting Structured Outputs. Save and redeploy the affected service. With no model key, the article chat answers with locally selected source excerpts. Enter credentials directly in Render.
5. Open the web service’s HTTPS address and sign in on mobile or desktop. Use the **Collection status** link under a news panel to inspect the worker, last checks and publisher errors. The first qualifying primary release appears after collection. The background worker polls independently of any browser.

The published branch and ZIP are deployable source code. Provisioning in your Render account creates the running service and database. [Render Blueprint documentation](https://render.com/docs/blueprint-spec)

## Edit your Excel links

Keep the Excel files in `data/workbooks/`. Replace an existing workbook or add more rows to a recognized sheet, commit the files and redeploy both services. Local users restart `start.py`. Changes are imported transactionally at startup. The importer reads hyperlinks, plain URL cells and literal Excel HYPERLINK formulas. Each unique URL retains its originating workbook, sheet, row and column.

The included index sheets join securities by ISIN and preserve overlapping index memberships. Exchange links feed common announcement collectors. Company press rooms and government release pages use their own domains. Market-data downloads, landing pages and unsupported links remain available to the catalogue. They do not create stories by themselves.

To add a publisher or change the fetch format explicitly, create a sheet named **Sources** with the following exact column names. Each row authorizes the listed publisher. Verify domain ownership before marking a publisher primary.

| Publisher | URL | Role | Region | Format | Symbol |
| --- | --- | --- | --- | --- | --- |
| Reserve Bank of India | https://rbi.org.in/pressreleases_rss.xml | primary | India | rss | |
| U.S. Federal Reserve | https://www.federalreserve.gov/feeds/press_all.xml | primary | Global | rss | |

Supported roles are `primary` and `media`. Formats are `rss`, `atom` and `html`. Region is `India` or `Global`. Symbol is optional. Use a publisher's HTTPS news or release page. Pages requiring a subscription, JavaScript rendering, permission or an unavailable feed can yield no articles. Review status after adding a source.

## What appears in the feed

- **Unavailable sources.** Each publisher has an independent retry timer. NSE’s RSS and announcement API and the workbook issuer press rooms supply their own copies of disclosures. A BSE-only story can be absent during a BSE outage. The Federal Reserve monetary-policy feed runs alongside its general feed. PIB has an official English release listing alongside RSS. Missing dates, unreadable text and unpublished documents can still reduce coverage.
- **Source and time.** A dated official release, issuer publication or exchange filing must have sufficient evidence, market relevance and a publisher-supplied clock. The feed displays IST. Hover over its timestamp for the publisher's value. An exchange filing time or SEC acceptance time means publication through that channel. A date without a clock stays out of the feed.
- **Independent reporting.** A matching media item can appear under Sources. Only a matching primary publication opens a public-facing story. Original documents and related reporting retain separate source links.
- **Duplicates.** Canonical URLs make re-fetches idempotent. Cross-source clustering compares the company or topic, title, disclosure text, material amounts, currencies, direction and publication times. Conflicting claims remain separate. Paraphrases can escape matching. Provenance and rumour filters reduce false reports, but cannot establish that every statement in an official release is true.
- **Foreign impact.** A foreign release needs an identifiable India connection, such as oil supply, freight routes, U.S. rates or inflation, or trade and investment that names India. Cards label the possible Indian-market impact separately from the source facts. Relevance rules currently operate on English text.
- **Priority.** A star marks Reliance Industries and its named operating businesses, the designated research companies from your workbook, the top five names by weight in NIFTY 50, Bank Nifty and SENSEX, and the supplied top ten S&P 500 share classes. The star’s tooltip gives the reason. Ranking uses dated snapshots in `data/index_priority.csv`. Refresh these rows using the linked index-provider factsheets when weights change. S&P 500 corporate collection focuses on the heavyweight issuers. Their releases still need Indian-market relevance.
- **Inline chat.** Choose **Summarize / ask** or enter a question. Answers use evidence from primary releases in that story, with publisher links. An optional AI model can select evidence sentences by ID. The server renders their original text. Queries lacking evidence receive an explicit unanswered result.
- **Publication windows.** The original page keeps its pre-market, present-market and post-market controls at 08:30 and 15:30 IST. On the JSON news endpoint, day includes exactly 09:00 through 16:00 IST. Overnight runs from just after 16:00 to just before 09:00 the next day. When filtering overnight by date, select the ending date.

## Weekly retention

| Time in India | News retained |
| --- | --- |
| Monday through Friday | Eligible weekday publications since Monday at 00:00 IST |
| Saturday and Sunday | Friday's releases only |
| Next Monday at 00:00 IST | New week's releases only |

The worker stops fetching on weekends, physically purges expired article rows every 15 seconds while running and catches up after a restart. The API applies the cutoff immediately, even if the worker is offline. Excerpts, article-specific source links and duplicate records expire with each article. Chat exchanges stay in the current browser page. The reusable Excel registry and company mappings survive cleanup. Render's own backup retention follows the database plan.

## Source code and verification

| Path | Purpose |
| --- | --- |
| `web/Sankalan.html` | Exact supplied HTML, including its embedded snapshots and responsive layout |
| `sankalan/page.py`, `web/app.js` | Python-rendered article cards and a same-origin adapter for the original news panels and dialog |
| `sankalan/catalog.py`, `data/workbooks/` | Workbook import and publisher configuration |
| `sankalan/extract.py`, `sankalan/worker.py` | Publisher fetches, PDF text, RSS/Atom, HTML, NSE announcements, SEC submissions, retry and retention |
| `sankalan/common.py`, `sankalan/news.py` | Timestamp normalization, relevance, priority and duplicate grouping |
| `sankalan/assistant.py`, `sankalan/app.py` | Source-grounded answers, authentication and HTTP API |
| `sankalan/db.py`, `render.yaml` | Shared database schema, indexes and Render configuration |

Run `python -m pip install -r requirements-dev.txt`, then `python -m unittest discover -s tests -v`. Tests use isolated SQLite storage. To repeat with PostgreSQL, install `requirements-render.txt` and set `TEST_POSTGRES_URL` to a disposable test database. The suite creates and removes its own schema. Run `python -m sankalan.worker --once` to check one bounded collection batch. Publisher outages are tracked per target; the application never seeds the news feed with test stories.

Run `python tests/launcher_smoke.py` to check the local web server and collector with a temporary SQLite database. On Windows this exercises `run.cmd` from a real Command Prompt process.

Run `python tests/live_publishers.py` for a bounded network check against the configured official RSS feeds and NSE announcement API. The probe creates a temporary database, reports how many feeds responded and how many eligible stories were stored, then removes that database. It obeys the weekday schedule. In GitHub Actions the live probe is informational, because publisher availability varies independently of the code.
