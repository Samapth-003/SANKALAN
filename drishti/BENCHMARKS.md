# Benchmarks

Measured on 2026-12-26, Python 3.13, Linux. Version 0.1.0, or 0.2.0 where it says so. Raw results are in `benchmarks/results/`.

**In short:** on pages that the rules had not been written for, DRISHTI 0.1 reaches the precision target only in part and
misses the recall target. On pages that were then used to improve it, it is right almost everywhere, which shows that
the fixes work and says little about new websites.

Targets from the brief: field precision 95%, recall 90%.

## Labelled pages, first look (the fair number)

10 pages of `datasets/round2`, 42 values, before any rule was changed for them.

| System | Precision | Recall | F1 |
|---|---|---|---|
| DRISHTI | 93.9% | 73.8% | 0.827 |
| Simple rules (first h1, first time, all long links) | 90.5% | 51.4% | 0.655 |

Simple rules do not read the article text, so their score covers 37 values and not 42.

SANKALAN's reader finds 1 of its 29 values here. That comparison is not fair to it: it was built to read feeds, and
these pages have layouts chosen to be difficult.

After the mistakes were fixed: 42 of 42, and 63 of 63 on the 14 pages of `dev`. These are now regression tests.

## Real article pages, with the website's own feed as the answer key

A title must be the same apart from punctuation and case. A date must be the same day, give or take one for time zones.
The extractor does not see the feed.

First look, before fixes for that website:

| Website | Pages | Titles right | Dates right |
|---|---|---|---|
| RBI | 8 | 0 | 8 |
| ECB | 7 | 5 | 7 |
| Snopes | 8 | 8 | 8 |
| SEBI (added last, after those fixes) | 10 | 9 | 9 |

RBI's `h1` is "Press Releases" on every page, which led to the scored heading. For SEBI, a fix to read the dates in
its feed was made first, because the feed is the answer key; no article rule was changed before the first look.

Final version, 47 pages of six websites (the Federal Reserve, Alt News, RBI, ECB, Snopes, SEBI):

| System | Titles right | Dates right |
|---|---|---|
| DRISHTI | 45 | 47 |
| Simple rules | 29 | 8 |
| SANKALAN's reader | does not read them | 23 |

SANKALAN takes titles and dates from feeds, so it rarely needs what is measured here. In one of the two remaining
"wrong" titles the feed adds the speaker's name to the page's own heading; the other is the same, for a press conference.

## Full article text (0.2.0)

The website's own feed carries the whole text, and is the answer key. Words are compared, with how often each occurs.
"All text of the page" is what a program gets that does not look for the article.

| Website | Pages | System | Precision | Recall |
|---|---|---|---|---|
| Alt News | 8 | DRISHTI | 98.2% | 99.0% |
| | | All text of the page | 61.6% | 99.8% |
| RBI | 8 | DRISHTI | 100% | 100% |
| | | All text of the page | 38.4% | 100% |

Both websites were known while the rules were written, and one rule (rows of tables) was made for pages like RBI's.
So this shows that these two sources can be used, and not how other websites will do.

With the titles and dates of 47 pages, 0.2.0 scores the same as 0.1.0 above: 45 and 47.

In a separate run, `examples/for_pramaan.py` got the text of 47 of 50 stories: all 10 each from RBI, Alt News, the Federal
Reserve and the ECB, and 7 of 10 from SEBI. The other three are scanned PDFs.

## Same feeds, both readers

For the seven of SANKALAN's websites that both could read, both returned the same number of stories. RBI: all 10 titles
the same; RBI gives times without a zone, which SANKALAN reads as Indian time and DRISHTI marks as unstated.
BBC, Federal Reserve, BLS, Alt News and Snopes: all 91 titles and dates the same. ECB: 15 stories each, not compared
one by one, because DRISHTI removes a double slash from the addresses. Three more websites answer only SANKALAN's
reader: see KNOWN_ISSUES.md.

## Other measures

- Evidence: 109 of 109 values on labelled pages, and every value on the 47 real pages, verified again.
- Speed without the network: 0.6 ms for a typical short labelled page, 1.3 ms at most.
- Cost: nothing. No paid service is used.
- Not measured yet: PDF, JSON and CSV on labelled files, navigation, near duplicates, memory use, large labelled sets.

## Limits of these numbers

The labelled sets are small, and the author of the rules wrote the pages. The real websites are few, and most are official
or well built. A larger set, labelled by someone else, is needed before any claim about websites in general.
