# SANKALAN 2.0 release validation

## Company news and market data update

- 47 automated tests passed on SQLite and 47 on PostgreSQL 16. Chromium passed at 320, 390 and 1440 pixels. Local launcher and collector heartbeat passed.

- Verified NIFTY 50, large-, mid- and small-cap scopes against the bundled workbook rosters. Scope-specific tests cover populated results, a non-issuer mention, and a genuinely empty result returning `null` without a count or placeholder headline.
- Verified the U.S. Treasury current-month feed over the network: on the test run it supplied all five dated maturities. USD/INR continued to fetch from the Fed H.10 release. The dashboard does not scrape or serve a Brent futures quote; tested the two outbound provider links and explicitly labeled saved spot history.
- The revision preserves the original HTML and uses the existing local launcher. The update was tested in Linux; the earlier package was also started on Windows. No GitHub change or deployment was performed.

## Prior release-candidate baseline


Validated on 3 December 2026. The starting point was the latest full-stack SANKALAN export and its seven workbooks. The standalone extraction prototype was reviewed separately; its synthetic training data and impact-assessment output were not imported. The original approved HTML remains byte-for-byte unchanged (SHA-256 `45f5f8e672d96d6428dab3cd9135bdb6def18e8135d5769418a2c033b56e8bb9`). The connected features live in the backend and external browser bridge.

| Check | Result |
| --- | --- |
| Automated regression and integration | 43 tests passed with Python 3.13 on Linux using SQLite, and 43 passed on the PostgreSQL 16 test run. Included the optional real Reliance PDF regression. |
| Local launcher | Verified fresh SQLite startup, collector heartbeat, seven workbooks and the occupied-port error. |
| Browser smoke | Passed at 320, 390 and 1440 px with Chromium, including navigation, company and article dialogs, dated windows, source-grounded Ask, quote rendering, watchlist, P&L persistence and reversible visibility controls. Browser quote responses were deterministic fixtures. |
| Live primary-source probe | A full local run reached 13 of 13 configured primary RSS/exchange feeds in the probe and stored 256 distinct eligible stories. Reaching a feed is not the same as accepting every item. Dates without reliable clocks, insufficient evidence and ineligible items are excluded. |
| Live official reference observations | Seven dated series returned: Brent spot price, USD/INR and Treasury 1Y/2Y/3Y/5Y/10Y. Sources: [EIA Brent](https://www.eia.gov/dnav/pet/hist/rbrted.htm), [Fed H.10](https://www.federalreserve.gov/releases/h10/hist/dat00_in.htm), [Fed H.15](https://www.federalreserve.gov/releases/h15/). These are latest published observations, not intraday quotes. |
| Dependency checks | The clean Python 3.13 environment resolved successfully. Compatibility check passed. The public advisory scan found no known vulnerabilities in the 25 installed packages checked; this is not a full security audit. |
| Release workflows | Configuration parsed locally. Four mocked deploy-hook tests passed. No GitHub push, external repository edit, deployment, provisioning or purchase was made. |

## Filing checked against the original

The [Reliance consolidated filing](https://www.ril.com/sites/default/files/2026-10/30102026_Media%20Release_RIL_Q2_FY2026-27_Financial_and_Operational_Performance.pdf#page=23) returned:

- Quarter ended **30 September 2026**.
- Revenue from operations **₹3,32,861 crore**; this is not the headline gross revenue of ₹3,62,268 crore.
- Total profit **₹29,550 crore**, profit attributable to owners **₹25,548 crore**, and basic EPS **₹18.88**.

The [official NSE filing](https://nsearchives.nseindia.com/corporate/ixbrl/INTEGRATED_FILING_INDAS_207709_30102026213255_iXBRL_WEB.html) is an independent publication channel for the same company disclosure. The test ran the actual PDF offline and exercised collection using a simulated exchange transport; it did not verify live delivery of that historical PDF. Portfolio or price predictions are not generated from these fields.

## Limits before production sign-off

- Windows launcher and GitHub CI are configured for this revision but were not run on Windows or GitHub in this delivery. Linux Python 3.13 startup does not substitute for that check. The hosting definition needs a separately approved destination, costs (if any), and a post-deployment verification.
- Structured results extraction is intentionally limited to the tested Reliance layout. Other PDFs, scanned pages and changed layouts need dedicated parsers or review. The app does not claim all companies, releases or exchange data are available.
- Date-only announcements are not assigned invented times; they do not enter an IST bucket. Publisher reachability, crawl permissions, rate limits and source licensing can limit coverage. Duplicate grouping is conservative and can miss paraphrased copies.
- Heatmaps and historical charts are the approved saved snapshots; they are not live. Local browser settings, watchlist and P&L do not sync between devices. Continuous collection requires a running collector with network access.
