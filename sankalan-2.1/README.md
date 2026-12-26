# The SANKALAN page (2.1)

The page at https://samapth-003.github.io/SANKALAN/. It comes from the [SANKALAN-2.0 repository](https://github.com/Samapth-003/SANKALAN-2.0) of the 2.1 project, copied on 26 December 2026 at commit 6c4df1e, with the checks of this repository added.

## What is different from the 2.1 project

- More stories: `build/join.py` adds those that only `sankalan-2` reads, such as Economic Times, CNBC and the US Bureau of Labor Statistics.
- Fewer publishers: Business Today, Trade Brains, The Hindu and BusinessLine are left out, because their terms forbid automatic reading (Sam's decision, 26 December 2026). `BARRED` in `build/collect.py` also keeps them out of other feeds. Moneycontrol is not read either: its feed stopped in April 2024 and there is no newer one.
- Prices come from official sources instead of Yahoo Finance, for the same reason. `build/prices.py` says which. Gold, foreign share indices, the dollar index, the UAE dirham and the Sensex level have no such source and are not shown.
- **Live Brent**: TradingView's free mini chart in a frame (`live()` in `site/app.js`). "Refresh price" loads that frame again and nothing else. Keep the TradingView link, which is the condition for using it. ICE forbids reading its website.
- **Indian basket crude oil**: from PPAC, read about every 30 minutes. PPAC's terms allow reuse with the source named. Its website policy also asks for permission by e-mail, which has not been requested.
- **Checks** under a story: what PRAMAAN found at the other sources and in the company's own NSE announcements, and how TARKA rates its effect on the indices.
- **Before the market opens** at the top of the first page: up to five stories since the last close that TARKA rates Matters.
- **Extract now** never leaves the page. It loads the newest extraction and says when the next is due. Starting one from the page needs the helper of the 2.1 project.
- It updates about every 15 minutes on every day, started by `.github/workflows/news-timer.yml`. The wait timer of the environment `news-timer` (Settings, Environments) sets the time, and the page takes it over by itself (`minutes` in `site/config.js`). The NSE and the Indian basket are read about every 30 minutes and some other sources every hour: `REST` in `build/collect.py`, `every` in `../sankalan-2/defaults.json`.
- There is no `data` branch. Each run takes the news of the last 7 days back from the page that is online.
- The page is for retail traders in India, not for a team (Sam's decision, 26 December 2026). `build/judge.py` also counts news about any listed company, such as results, orders and share moves, and leaves out stock tips, including lists of shares made from chart signals.

- **Sentiment chat**: each update reads every item with the small model and the rules for India of `../sentiment` and stores the result as `tone`. `site/tone.js` uses it, and its word lists only for items without one.

To take over a newer version of the 2.1 project, compare `site/tone.js`, `build/judge.py`, `build/collect.py`, `site/app.js`, `site/app.css`, `site/index.html`, `site/config.js` and `build/topics.json` by hand.

## One update

1. `build/join.py start` gets the earlier news from the page.
2. `build/collect.py` reads the feeds, the NSE and BSE announcements and the prices.
3. `build/join.py join` adds the stories from `sankalan-2`, sorts all of them and writes them for the models.
4. PRAMAAN and TARKA add their results, `../sentiment/page.py` adds the sentiment, and `build/join.py finish` puts them into the page's news.
5. SMRITI remembers the stories in `api/story-history.json`.

If PRAMAAN, TARKA, the sentiment or SMRITI fails, the page goes online without that part. If the collecting fails, the page that is online stays.

## Safety

- The page has no server, no sign-in and no key, so there is nothing secret in it. Never put a key into `site/`.
- The browser runs scripts of this site alone (Content-Security-Policy in `site/index.html`). TradingView's chart stays in a frame of its own.
- `HOMES` in `build/collect.py` lists the websites of each publisher. Links to other addresses are left out. A new feed needs its publisher there.
- Text loses characters that cannot be seen. A price that moves by more than 40% in one step (`JUMP` in `build/prices.py`) is held back, and the earlier one stays.
- A yellow notice appears when the last extraction is more than 90 minutes old.
- On GitHub, the job that reads the websites cannot change anything. The actions and Python packages are fixed to exact versions, see `.github/workflows/publish-news.yml`.

## Change it

- What matters to retail traders, and the trust in each publisher: `build/topics.json`.
- Company announcements for PRAMAAN: `ANNOUNCEMENTS` in `build/join.py`. `('BSE',)` leaves out NSE and `()` turns this check off. The page's own list of announcements is not affected.
- The feeds: `FEEDS` in `build/collect.py`. The extra websites: `sankalan-2/defaults.json`, and `SOURCES` in `build/join.py`.

Tests: `node --test tests/*.mjs`, and `python3 tests/test_join.py`, `test_judge.py`, `test_days.py`, `test_prices.py` and `test_safety.py`.
On your own computer: `python3 build/collect.py`, then `python3 -m http.server -d site 8000`.
