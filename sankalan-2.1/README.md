# The SANKALAN page (2.1)

The page at https://samapth-003.github.io/SANKALAN/. It comes from the [SANKALAN-2.0 repository](https://github.com/Samapth-003/SANKALAN-2.0) of the 2.1 project, copied on 26 December 2026 at commit 6c4df1e, with the checks of this repository added.

## What is different from the 2.1 project

- More stories: `build/join.py` adds those that only `sankalan-2` reads, such as Economic Times, CNBC and the US Bureau of Labor Statistics.
- Fewer publishers: Business Today, Trade Brains, The Hindu and BusinessLine are left out, because their terms forbid automatic reading (Sam's decision, 26 December 2026). `BARRED` in `build/collect.py` also keeps them out of other feeds. Moneycontrol is not read either: its feed stopped in April 2024 and there is no newer one.
- Prices come from official sources instead of Yahoo Finance, for the same reason. `build/prices.py` says which. Gold, foreign share indices, the dollar index, the UAE dirham and the Sensex level have no such source and are not shown.
- **Live Brent**: TradingView's free mini chart in a frame (`live()` in `site/app.js`). "Refresh price" loads that frame again and nothing else. Keep the TradingView link, which is the condition for using it. ICE forbids reading its website.
- **Indian basket crude oil**: from PPAC, read about every 30 minutes. PPAC's terms allow reuse with the source named. Its website policy also asks for permission by e-mail, which has not been requested.
- **Checks** under a story: what PRAMAAN found at the other sources and in the company's own NSE announcements, and how TARKA rates its effect on the indices.
- **Home page** (`#home`): all prices, each in a box of its own. Under them **Before the market opens**: up to five stories since the last close that TARKA rates Matters.
- **Look**: black on white, with a dark mode. `site/mode.js` sets it before the page is drawn. Do not use `light-dark()` in `site/app.css`.
- **One tab per day** on the company pages, and an envelope on each story, closed until it is read. Read marks stay in the browser. Only the cursor on the words of the headline, a tap on it, or opening the story marks it as read, not the text under it (Sam's wish, 30 December 2026).
- **Search** beside the title of every news page: `find()` and `reach()` in `site/app.js`. It searches every listed company by name, symbol or code, and the headlines, whichever page is open, and goes to the item on its own page and day.
- **Headlines and company announcements in Hindi, Telugu and Marathi**: English unless the reader chooses another language at the top of the page, which the browser remembers. A reader whose browser is set to one of the three is offered it once. A machine writes them (`../languages`), so the English headline stands under each one, and the English announcement opens with a click. Summaries, company names, menu, titles and buttons stay in English.
- **The drum** over the Brent chart while it loads: `site/drum.js`. If TradingView does not answer in 20 seconds, the official daily price is shown.
- **Registration**: see below.
- **Extract now** never leaves the page. It loads the newest extraction and says when the next is due. Starting one from the page needs the helper of the 2.1 project.
- It updates about every 15 minutes on every day, started by `.github/workflows/news-timer.yml`. The wait timer of the environment `news-timer` (Settings, Environments) sets the time, and the page takes it over by itself (`minutes` in `site/config.js`). The NSE and the Indian basket are read about every 30 minutes and some other sources every hour: `REST` in `build/collect.py`, `every` in `../sankalan-2/defaults.json`.
- There is no `data` branch. Each run takes the kept news back from the page that is online.
- **Deletion after three days** (Sam's rule, 29 December 2026): Monday's news goes when Thursday begins in India, Tuesday's when Friday begins, and so on, in the first update after midnight. `expires()` in `build/collect.py`. News from after the close stays until the next session has closed (`KEEP_FOR_OPENING`, Sam's choice), so Friday evening's is there on Monday. The other reader follows the same rule in `../sankalan-2/sankalan/store.py`. Kept longer: the short lines for the weekly report, SMRITI's headlines with index moves, and the false claims of the fact-checkers (30 days).
- The page is for retail traders in India, not for a team (Sam's decision, 26 December 2026). `build/judge.py` also counts news about any listed company, such as results, orders and share moves, and leaves out stock tips, including lists of shares made from chart signals.

- **Weekly report**: a PDF every Sunday on how stocks moved after their news, see `../weekly`. It replaced the sentiment chat (Sam's decision, 29 December 2026). `../sentiment` is no longer used.
- **TARKA's record** (`#record`): TARKA's ratings from before each opening beside what Nifty and Bank Nifty did that day, see `../smriti/record.py`. The headlines rated Matters stay there for five trading days. Readers see "No clear effect on the indices" where the data says `Does not matter`, because news such as a new SEBI rule can matter to a trader without moving an index.

To take over a newer version of the 2.1 project, compare `build/judge.py`, `build/collect.py`, `site/app.js`, `site/app.css`, `site/index.html`, `site/config.js` and `build/topics.json` by hand.

## One update

1. `build/join.py start` gets the earlier news from the page.
2. `build/collect.py` reads the feeds, the NSE and BSE announcements and the prices.
3. `build/join.py join` adds the stories from `sankalan-2`, sorts all of them and writes them for the models.
4. PRAMAAN and TARKA add their results, and `build/join.py finish` puts them into the page's news.
5. SMRITI remembers the stories in `api/story-history.json` and compares TARKA's ratings with the indices in `api/tarka-record.json`.
6. `../weekly/reactions.py` notes one line per story, and `../weekly/report.py` writes the report on Sundays.
7. Once the page is online, `../telegram/channel.py` sends the new stories that TARKA rates Matters to the Telegram channel, see `../telegram`.

If PRAMAAN, TARKA, SMRITI or the weekly report fails, the page goes online without that part. If the collecting fails, the page that is online stays.

## Registration and watchlists

The news is open to everyone. A watchlist needs a registered person: an email that was confirmed through a link, and a password. Accounts and lists are in the Firebase project `sankalan-2` (Google, free Spark plan), never in this repository.

- `site/account-service.js` talks to Firebase through its web addresses, so no outside script runs. `site/account.js` has the forms and keeps the list of each person. If `account` in `site/config.js` is empty, there is no registration and the watchlist stays in the browser.
- A person can choose a user name, which the page shows in place of the email. It is saved in the person's entry, need not be unique, and is not for signing in.
- `site/registrations.html` is the owner's page: who registered, with the user name, when, and when the email was confirmed. Nothing links to it. Firebase gives the list only to the owner's confirmed email.
- `firebase/firestore.rules` decides who may read what. A change here does nothing by itself: paste it in the Firebase console (Firestore Database, Rules) with the owner's email in place of `OWNER_EMAIL`. Never commit an email address.
- "Confirmed" is the time when the page notices that the link was pressed.
- Free limits on 29 December 2026: 1,000 confirmation emails and 150 password emails a day, 50,000 reads and 20,000 writes a day.

## Visitor counter

`site/visits.js` counts how many people open the page, how many are there for the first time, and how many use it (open another section or press something). The owner sees the numbers per day on `site/registrations.html`.

- Firebase holds three numbers for each Indian day (`visits` in `firebase/firestore.rules`), and nothing about a person: no email, name, address or identifier. The browser itself remembers the day when it was last counted.
- It counts browsers. Someone with a phone and a computer counts twice, and someone who clears the browser's data counts as new. Known robots, browsers that save nothing, and every browser in which the owner has opened `registrations.html` are left out.
- Anyone may add 1, because visitors have no account, so somebody could raise the numbers on purpose. They cannot lower them, change earlier days or read the list. Firebase's answer to an added 1 does contain that day's new number.
- A visitor costs one or two of the 20,000 free writes a day, which registrations and watchlists share.
- Until the rules are pasted in the Firebase console, nothing is counted.

## What is watched, and what needs a hand

`build/health.py` looks for problems that nobody would notice on the page: a source silent for 12 hours, checks that are missing, a Nifty close or a weekly report that did not come, files that grow too large. The owner sees the result on `site/registrations.html`. Once a day `.github/workflows/self-check.yml` looks at the page that is online, and a failed run means that something needs attention.

- A website that refuses to be read (errors 401, 403, 418 and 429) is left alone for an hour.
- PRAMAAN keeps the language model's answers from one update to the next in GitHub's cache. If its five minutes are over, the newest stories have a result and the others follow in the next update.
- The NSE's holidays of the next year are read in December. TARKA and the earlier page have a list of their own, which ends in 2027.
- Index companies and company sizes are lists in `site/data/members.json`, `tarka/models/market.json` and `frontend/web/market-data.mjs`. The official ones change in January, March, June or July, and September. After comparing them, change `LISTS_CHECKED` in `build/health.py`.
- The owner's page reads the list of registered people less often as it grows (`wait()` in `site/registrations.js`), because Firebase's free readings are shared with every watchlist.

## Without the NSE

`nse.txt` holds one word. With `off` in place of `on`, the next update reads nothing from the NSE and its data leaves the page. It is there in case the NSE refuses its permission.

- Kept: all news, prices of oil, currencies and bonds, PRAMAAN, TARKA, watchlists, registration.
- Replaced: announcements come from the BSE's feed for every company listed there. TradingView's free frames show the Sensex and BSE share prices at the end of the day (`frame()` in `site/app.js`). TradingView does not allow NSE prices in them.
- Lost: Nifty 50, Bank Nifty and GIFT Nifty levels, the weekly report, the earlier page with its heatmaps, new index moves in the story history, and announcements of companies listed only on the NSE.
- What the story history already holds stays there. If the NSE also wants that removed, delete its `sessions` and `after`.

The rest of the program finds the switch in the environment variable `SANKALAN_NSE`. To try it: `SANKALAN_NSE=off python3 build/collect.py`.

## Safety

- The page has no server of its own and nothing secret in it. The Firebase key in `site/config.js` only names the project and is public by design. Never put any other key into `site/`.
- The browser runs scripts of this site alone (Content-Security-Policy in `site/index.html`). TradingView's chart stays in a frame of its own.
- `HOMES` in `build/collect.py` lists the websites of each publisher. Links to other addresses are left out. A new feed needs its publisher there.
- Text loses characters that cannot be seen. A price that moves by more than 40% in one step (`JUMP` in `build/prices.py`) is held back, and the earlier one stays.
- A yellow notice appears when the last extraction is more than 90 minutes old.
- On GitHub, the job that reads the websites cannot change anything. The actions and Python packages are fixed to exact versions, see `.github/workflows/publish-news.yml`.

## Change it

- What matters to retail traders, and the trust in each publisher: `build/topics.json`. Notices from SEBI are sorted by their section on its website (`sebi` in `build/judge.py`): new rules are shown, routine orders, reprints and staff rules are left out.
- Company announcements for PRAMAAN: `ANNOUNCEMENTS` in `build/join.py`. `('BSE',)` leaves out NSE and `()` turns this check off. The page's own list of announcements is not affected.
- The feeds: `FEEDS` in `build/collect.py`. The extra websites: `sankalan-2/defaults.json`, and `SOURCES` in `build/join.py`.

Tests: `python3 tests/test_join.py`, `test_judge.py`, `test_days.py`, `test_prices.py` and `test_safety.py`.
On your own computer: `python3 build/collect.py`, then `python3 -m http.server -d site 8000`.
