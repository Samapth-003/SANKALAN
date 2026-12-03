# SANKALAN 2.0

The Python backend serves the uploaded HTML byte for byte at `/Sankalan.html`. Open `/` to run that page with its database connection. The same-origin host and its external adapter connect the existing news panels, date controls and article dialog to the Python service. Opening the HTML directly runs the original offline snapshot.

The original HTML, historical charts and heatmap snapshots are preserved. The connected app collects news and filings and exposes the latest official market observations through `/api/quotes`. These are dated observations, not streaming or intraday quotes; check a value's observation date before using it. A missing observation is not zero. The charts and heatmaps should not be read as live market data.

Choose **India → Government bodies**, **Foreign → All foreign news**, or **NIFTY → NIFTY news** for stored releases. The date defaults to the most recent eligible publication in that section. **Summarize / ask** opens the existing article dialog with source-linked excerpts or answers. Basic source Q&A runs without an API key and does not place trades or predict prices. The host refreshes open news panels while the app runs. The workbook registry and company names stay out of news cards unless a release mentions them.

Use **Other → Watchlist** to reopen companies saved from a directory detail. Use **Other → Customize** and the edit controls on supported views to hide and restore navigation entries, home quote widgets, supported source links, and heatmap sectors or companies without deleting underlying data. The watchlist, visibility choices and P&L calendar are browser-local and are not synced across devices.

See [Release validation](RELEASE_VALIDATION.md) for what ran, what passed, and the remaining coverage limits.

### December update: company news and market data

- **NIFTY 50, Large Cap, Mid Cap, and Small Cap** show extracted, source-linked disclosures only. Company and source counters are not shown on these news views. With no matching items, the page shows **No results found** and the feed returns `results: null`. Company lookup remains a separate tab for searching companies or saving them to your watchlist.
- The supplied workbook rosters determine coverage: NIFTY 50, NIFTY 50 plus NIFTY Next 50 for Large Cap, NIFTY Midcap 150, and NIFTY Smallcap 250. These are distinct news groups; mid- and small-cap companies are not presented as NIFTY 50 members. The rosters are saved input, not automatically refreshed index membership.
- **Brent crude futures** links to the [TradingView ICEEUR:BRN1! quote](https://www.tradingview.com/symbols/ICEEUR-BRN1%21/) and [ICE futures market data](https://www.ice.com/products/219/Brent-Crude-Futures/data). The in-app futures price is unavailable (`null`), not copied from either website or filled with an EIA spot price. [TradingView's terms](https://in.tradingview.com/policies/) restrict automated extraction and [ICE Report Center terms](https://www.ice.com/report/100) restrict redistribution. The existing chart is explicitly labeled saved Brent spot history; it is not a futures quote.
- **U.S. Treasury 1Y, 2Y, 3Y, 5Y and 10Y** use the [official Treasury daily par yield XML feed](https://home.treasury.gov/resource-center/data-chart-center/interest-rates/current-month/par-yield-curve/xml/current-month.xml), with a separately labeled [Federal Reserve H.15](https://www.federalreserve.gov/releases/h15/) fallback when appropriate. Quote refresh is cached and nonblocking; each value includes its source and observation date. The home page shows 1Y, 5Y and 10Y as before. These are daily reference rates, not intraday quotes.

## Run on Windows in Visual Studio or VS Code

1. Install Python 3.13 or 3.12. Extract the ZIP, then choose **File → Open → Folder** and select the folder containing `run.cmd` and `start.py`.
2. Open a PowerShell terminal in that folder and run the command below. The launcher creates a project-local Python environment and installs the dependencies. The first installation needs internet access.
3. When Uvicorn prints its address, open [NIFTY news](http://127.0.0.1:8000/#nifty/news). Leave the terminal running for collection. New installations start with an empty news database. The [local collection status](http://127.0.0.1:8000/api/status) shows when the worker last checked its publishers. Press **Ctrl+C** to stop.

```powershell
.\run.cmd
```

If port 8000 is occupied, use `.\run.cmd --port 8001` and open [SANKALAN on port 8001](http://127.0.0.1:8001/#nifty/news). For phone access on your own Wi-Fi, use `.\run.cmd --lan` and open `http://<laptop-LAN-IP>:8000/#nifty/news` on the phone. Windows may ask to allow access on private networks.

The same project can be run directly from Python. On Windows, after setup, use `.\.venv\Scripts\python.exe start.py`. On macOS or Linux use `python3 -m venv .venv`, then `.venv/bin/python -m pip install -r requirements.txt` and `.venv/bin/python start.py`. Locally the database is `sankalan.sqlite3`. For PostgreSQL install `requirements-render.txt` and set `DATABASE_URL`.

## VS Code setup and environment

Use **Terminal → Run Task → SANKALAN: run local web and collector** or the terminal commands above. For Run and Debug, select the project's `.venv` Python interpreter, install Microsoft's Python debugger if needed, and choose **SANKALAN: web and collector**. To pass local settings to the debugger, copy `.env.example` to `.env` and uncomment only what you need. The terminal launcher reads exported variables, not the file itself. `.env` is ignored by Git. Use trusted home Wi-Fi for the LAN option; use HTTPS and authentication for hosting, not an internet-exposed `start.py --lan`.

## Private GitHub and deployment

Nothing in this package creates, purchases, publishes, updates, or deploys remote resources by itself. Run locally with SQLite before setting up hosting. GitHub Actions allowances and Render services are separate from ChatGPT Plus.

### Add to private GitHub only after approval

Use the existing private repository and a new review branch rather than replacing `main` or force-pushing. After approval, one safe starting point is:

```powershell
git clone https://github.com/Samapth-003/SANKALAN.git
cd SANKALAN
git switch -c sankalan-2-release origin/sankalan-2-python-news
# Copy this ZIP's project contents into the checkout, including hidden config,
# but not .git, .env, .venv, local databases or deployment credentials.
# Remove the superseded root render.yaml explicitly in this branch.
git rm --ignore-unmatch render.yaml
git status --short
git diff --check
git add -A
git diff --cached --stat
git commit -m "Prepare and validate SANKALAN 2.0 release"
git push -u origin sankalan-2-release
```

Before pushing, verify the repo's **Private** visibility, the staged files, its Actions cost controls, and any existing linked hosting/automatic deploy settings. Do not push without approval. Do not enable an existing provider to auto-sync this branch. No workflow publishes by push or pull request. In **Actions → SANKALAN release verification**, manually run the checks once the workflow is present on the default branch. The release workflow also re-runs verification on the exact commit it requests to deploy.

### Optional Render hosting, separately approved

1. Review [Render compute options](https://render.com/docs/compute-plans) and the total cost for a web service, always-on worker, and persistent PostgreSQL database. The opt-in example references paid plans, not a free deployment. Do not apply it before approving those costs. Set a GitHub spending budget and Render cost expectations separately.
2. If approved, connect the private repo in Render and create a Blueprint using your approved branch and custom path `deploy/render.opt-in.yaml`. Keep Blueprint auto-sync disabled and in each service verify **Auto-Deploy → Off**. Initial Blueprint use can provision and deploy immediately; it is not a dry run. The example places the services and database together in Singapore and disables direct public database access.
3. Enter `APP_EMAIL` and a strong `APP_PASSWORD` directly in Render. The app is password-protected, but the web service still has an internet-reachable HTTPS address. Keep `SEC_CONTACT` separate if SEC coverage needs it. The article assistant uses local evidence matching by default; do not configure an OpenAI API key without separate approval of API usage.
4. For later approved releases, either choose **Manual Deploy → Deploy a specific commit** for both services, or use the manual GitHub Actions workflow. For Actions, set up a `render-production` GitHub environment and restrict deployable branches to the approved branch. If required reviewers are supported by your repository's plan, enable them. If your plan cannot enforce the review you need, keep the deploy hook secrets unset and deploy from Render manually. Set `RENDER_WEB_DEPLOY_HOOK` and `RENDER_WORKER_DEPLOY_HOOK` as environment secrets, not files or regular variables. Treat each hook URL as a password. Only after approval, select the reviewed ref in **Actions → Request an approved Render deploy** and type `DEPLOY`. Verification must pass before the job requests the exact Git SHA for both services.
5. Confirm both services reach **Live** for that same SHA in Render. The workflow reports only whether Render accepted the requests, not whether deployment succeeded. Test `/healthz`, confirm an anonymous request to a protected route gets 401, sign in through HTTPS, and verify collection status and a source-linked article. Check both services before retrying a partial request. To roll back, select the last working commit for both services and check database compatibility first.

[Render Blueprint reference](https://render.com/docs/blueprint-spec) · [Commit-specific Render deploys](https://render.com/docs/deploys#deploy-a-specific-commit)

## Edit your Excel links

Keep the Excel files in `data/workbooks/`. Replace an existing workbook or add more rows to a recognized sheet, commit the files and redeploy both services. Local users restart `start.py`. Changes are imported transactionally at startup. The importer reads hyperlinks, plain URL cells and literal Excel HYPERLINK formulas. Each unique URL retains its originating workbook, sheet, row and column.

The included index sheets join securities by ISIN and preserve overlapping index memberships. Exchange links feed common announcement collectors. Company press rooms and government release pages use their own domains. The workbook URL count is a catalogue count, not the number of endpoints polled. Market-data downloads, landing pages, unsupported links and other entries without a configured collector job do not produce stories.

To add a publisher or change the fetch format explicitly, create a sheet named **Sources** with the following exact column names. Each row authorizes the listed publisher. Verify domain ownership before marking a publisher primary.

| Publisher | URL | Role | Region | Format | Symbol |
| --- | --- | --- | --- | --- | --- |
| Reserve Bank of India | https://rbi.org.in/pressreleases_rss.xml | primary | India | rss | |
| U.S. Federal Reserve | https://www.federalreserve.gov/feeds/press_all.xml | primary | Global | rss | |

Supported roles are `primary` and `media`. Formats are `rss`, `atom` and `html`. Region is `India` or `Global`. Symbol is optional. Use a publisher's HTTPS news or release page. Pages requiring a subscription, JavaScript rendering, permission or an unavailable feed can yield no articles. Review status after adding a source.

## What appears in the feed

- **Unavailable sources.** Each publisher has an independent retry timer. NSE’s RSS and announcement API and configured issuer press rooms supply their own copies of disclosures when reachable. Exchange endpoints may time out, change, or deny access from one host while responding from another; the worker logs these failures, and does not work around denied access. A BSE-only story can be absent during a BSE outage. The Federal Reserve monetary-policy feed runs alongside its general feed. PIB has an official English release listing alongside RSS. Missing dates, unreadable text and unpublished documents can still reduce coverage.
- **Source and time.** A dated official release, issuer publication or exchange filing must have sufficient evidence, market relevance and a publisher-supplied clock. The feed displays IST. Hover over its timestamp for the publisher's value. An exchange filing time or SEC acceptance time means publication through that channel. A date without a clock stays out of the feed.
- **Independent reporting.** A matching media item can appear under Sources. Only a matching primary publication opens a public-facing story. Original documents and related reporting retain separate source links.
- **Duplicates.** Canonical URLs make re-fetches idempotent. Cross-source clustering compares the company or topic, title, disclosure text, material amounts, currencies, direction and publication times. Conflicting claims remain separate. Paraphrases can escape matching. Provenance and rumour filters reduce false reports, but cannot establish that every statement in an official release is true.
- **Foreign impact.** A foreign release needs an identifiable India connection, such as oil supply, freight routes, U.S. rates or inflation, or trade and investment that names India. Cards label the possible Indian-market impact separately from the source facts. Relevance rules currently operate on English text.
- **Priority.** A star marks Reliance Industries and its named operating businesses, the designated research companies from your workbook, the top five names by weight in NIFTY 50, Bank Nifty and SENSEX, and the supplied top ten S&P 500 share classes. The star’s tooltip gives the reason. Ranking uses dated snapshots in `data/index_priority.csv`. Refresh these rows using the linked index-provider factsheets when weights change. S&P 500 corporate collection focuses on the heavyweight issuers. Their releases still need Indian-market relevance.
- **Inline chat.** Choose **Summarize / ask** or enter a question. Answers use evidence from primary releases in that story, with publisher links. An optional AI model can select evidence sentences by ID. The server renders their original text. Queries lacking evidence receive an explicit unanswered result.
- **Publication windows.** Day includes **09:00 through 16:00 IST**. Overnight runs from **after 16:00 to before 09:00 IST the next day**. When filtering overnight by date, select the morning date that ends the window. A publication clock from the source is required for these buckets; the reporting period in an earnings table is not a publication timestamp.

## Verify the facts-only filing parser

The structured parser supports the recognized layout of Reliance Industries' consolidated quarterly PDF, not all companies' PDFs or every Reliance filing. It checks the current-quarter header, consolidation scope, units and totals, then yields figures and exact PDF-page links only where checks pass. It does not add analyst commentary, sentiment, stock forecasts, recommendations, or `impact_hypothesis`. If a document has an unsupported layout or cannot be validated, it does not invent a value. News is still handled separately by the collector's source and timestamp rules.

To reproduce the September 2026 check, save the [original Reliance PDF](https://www.ril.com/sites/default/files/2026-10/30102026_Media%20Release_RIL_Q2_FY2026-27_Financial_and_Operational_Performance.pdf) as `reliance.pdf` in the project folder. Run this in Windows PowerShell with the project's environment installed:

```powershell
$source = 'https://www.ril.com/sites/default/files/2026-10/30102026_Media%20Release_RIL_Q2_FY2026-27_Financial_and_Operational_Performance.pdf'
.\.venv\Scripts\python.exe -m sankalan.filings .\reliance.pdf --source-url $source
$env:SANKALAN_RELIANCE_TEST_PDF = (Resolve-Path .\reliance.pdf).Path
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_filings.py -v
```

On Linux/macOS set `SANKALAN_RELIANCE_TEST_PDF="$PWD/reliance.pdf"` for the same test with `.venv/bin/python`. The test takes the PDF from disk and uses a controlled exchange response; it does not prove that the live exchange endpoint is reachable. The real PDF is not bundled; without the variable, the synthetic regression tests run and the real-document test is skipped.

## Weekly retention

| Time in India | News retained |
| --- | --- |
| Monday through Friday | Eligible weekday publications since Monday at 00:00 IST |
| Saturday and Sunday | Friday's releases only |
| Next Monday at 00:00 IST | New week's releases only |

The worker stops fetching on weekends, physically purges expired article rows every 15 seconds while running and catches up after a restart. The API applies the cutoff immediately, even if the worker is offline. Excerpts, article-specific source links and duplicate records expire with each article. Chat exchanges stay in the current browser page. The reusable Excel registry and company mappings survive cleanup. Render's own backup retention follows the database plan. Local collection stops when the launcher or laptop stops; independent 24/7 operation requires an approved host and persistent database.

## Source code and verification

| Path | Purpose |
| --- | --- |
| `web/Sankalan.html` | Exact supplied HTML, including its embedded snapshots and responsive layout |
| `sankalan/page.py`, `web/app.js` | Python-rendered article cards and a same-origin adapter for the original news panels and dialog |
| `sankalan/catalog.py`, `data/workbooks/` | Workbook import and publisher configuration |
| `sankalan/extract.py`, `sankalan/filings.py`, `sankalan/worker.py` | Publisher fetches, PDF text, source-linked Reliance results, RSS/Atom, HTML, NSE announcements, SEC submissions, retry and retention |
| `sankalan/common.py`, `sankalan/news.py` | Timestamp normalization, relevance, priority and duplicate grouping |
| `sankalan/assistant.py`, `sankalan/app.py` | Source-grounded answers, authentication and HTTP API |
| `sankalan/db.py`, `deploy/render.opt-in.yaml` | Shared database schema, indexes and Render configuration |

Run `python -m pip install -r requirements-dev.txt`, then `python -m unittest discover -s tests -v`. Tests use isolated SQLite storage. To repeat with PostgreSQL, install `requirements-render.txt` and set `TEST_POSTGRES_URL` to a disposable test database. The suite creates and removes its own schema. Run `python -m sankalan.worker --once` to check one bounded collection batch. Publisher outages are tracked per target; the application never seeds the news feed with test stories.

Run `python tests/launcher_smoke.py` to check the local web server and collector with a temporary SQLite database. On Windows this exercises `run.cmd` from a real Command Prompt process.

Run `python tests/live_publishers.py` for a bounded network check against the configured official RSS feeds and NSE announcement API. The probe creates a temporary database, reports how many feeds responded and how many eligible stories were stored, then removes that database. It obeys the weekday schedule. The probe is not part of release CI because publisher availability varies independently of the code.
