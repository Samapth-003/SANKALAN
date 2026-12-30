# SMRITI in SANKALAN: the story history

Remembers every story on the page together with how NIFTY 50, Bank Nifty and SENSEX moved afterwards, so that TARKA can
later be tested on what really happened. This is the only part of SMRITI in this repository. Its search and its
memory for full articles are a separate package.

`history.py` runs at the end of every news update and writes `api/story-history.json` on the page. It needs only Python.

    python -m unittest -v      # the tests, without internet

## What the file holds

- `stories`: headline, link, website, `published`, `found` (when SANKALAN first saw it) and `status`. Summaries and
  article texts are not kept. Off-topic stories and repeats are left out. Stories stay after the page drops them.
- `tarka` and `pramaan` in a story: the first verdict, and the time (`at`) it was given. Later verdicts do not replace it.
- `after` in a story, in percent:
  - `session` and `next`: the first session that closed after the story was found, and each index's change in it.
  - `five`: the change over five sessions together, starting with that one. It appears once all five are over.
  - `during`: the story was found while the market was open, so part of the move came before it.
  - `unaccounted`: weekdays in between of which it is not known whether the exchange was open. A session may be missing.
- `sessions`: the daily changes that the moves are calculated from. `closed`: days on which the exchange was closed.

- `months`: the months that have a file of their own. A story moves there 21 days after it was found, when its five
  sessions are over: `api/story-history-2026-12.json.gz` and so on, packed, with the same fields. For a test of TARKA, read
  those files too.

## Where the prices come from

- NIFTY and Bank Nifty: NSE's free daily index file, from the same website as the page's heatmap.
- SENSEX: BSE gives no file that this may read, so its change is **calculated** from its 30 companies' NSE prices and
  TARKA's weights, and marked `estimate`. TARKA measured an error of 0.13% a day for this in April to August 2026.
- If NSE's index file cannot be read, NIFTY and Bank Nifty are calculated in the same way and also marked `estimate`.

The weights in `tarka/models/market.json` need an update when an index changes its members.

## Before using it to test TARKA

- Leave out stories whose verdict was given (`tarka.at`) after `after.session` had closed, and look at `during` and
  `unaccounted`. The first stories were saved some time after they were found.
- Many stories share one session, so count sessions and not stories. TARKA's journal needs about 100 sessions per verdict.
- A move after a story is not proof that the story caused it.

## If something fails

The page is published in any case. If the earlier history cannot be read, nothing is written, so that an almost empty file
never replaces it. The next run continues from the online file or from a copy that GitHub's cache keeps once a day.
