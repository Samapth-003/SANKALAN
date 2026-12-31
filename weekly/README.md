# The weekly report

Every Sunday a PDF about the week from Sunday to Saturday: how each stock moved after its news. It replaced the sentiment chat.

- `reactions.py remember` runs in every update. The page deletes news after three days, so this writes one short line per story into
  `api/week-news.json`: company, headline or first sentence, link, time and kind. The lines of a week are deleted once its report exists.
- `report.py` runs in every update too and writes a PDF only when the last week has none yet, which is in the first update of a Sunday.
  `reports/index.json` lists the PDFs. The last 52 are kept.

What the numbers mean stands on the last page of each report. Kinds of news and what counts as paperwork: `KINDS`, `SUBJECTS`, `WORDS` and `DULL`
in `reactions.py`. They are fixed rules, not AI, and can sort a story wrongly.

Prices: the NSE's daily file of all shares. On a holiday the NSE sends the file of the day before, so its date is checked. That file does not correct
for splits and bonus shares, so the days named in the NSE's list of corporate actions are left out.

Not covered: companies listed only on the BSE, and moves over several days. A move after a story is not proof that the story caused it.

To reuse it: `python example.py` writes a report from made-up companies, news and prices, without internet. `react()` in `reactions.py` measures the moves, `write()` in `report.py` makes the PDF. The name at the top of the pages is in `build()`.

Tests: `python -m unittest` (needs `pip install -r requirements.txt`). Fonts: Newsreader and Source Sans 3, SIL Open Font License, cut down to Latin letters.
