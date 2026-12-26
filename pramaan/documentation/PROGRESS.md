# Progress on 26 December 2026

## Results

Measured by `training/train.py` and `evaluation/evaluate.py`. `evaluation/evaluate.py` writes the full output to `evaluation/results.json`.

**Claim against evidence, 2,000 unseen VitaminC pairs**

| | Accuracy | Calibration error |
|---|---|---|
| Always the most common answer | 49.2% | |
| Open model alone | 77.4% | 9.6 points |
| With PRAMAAN's trained layer | 78.9% | 2.1 points |

When it says "contradicts", it is right 81% of the time, and it finds 75% of the contradictions.

**48 claims about real SANKALAN stories, 24 true and 24 false, written by hand**

| | True claims supported | False claims contradicted | False claims supported |
|---|---|---|---|
| PRAMAAN, first run | 20 of 24 | 19 of 24 | 1 |
| PRAMAAN 0.1.1, after the changes below | 20 of 24 | 21 of 24 | 0 |
| Open model alone, closest passage | 24 of 24 | 22 of 24 | 1 |

- The first run marked one false claim ("was appointed" for a director who resigned) as Verified. A check for opposite words was added after that, so the second row is no longer a clean test.
- On these easy claims the open model alone finds more than PRAMAAN does. PRAMAAN gives up some answers to be careful.
- Two true claims also got contradicting evidence, so they came out as Conflicting Evidence.
- The final status is stricter still: 7 of the 24 false claims became Contradicted and 17 Unverified, because one news source alone is not enough.

**185 real headlines, each checked against the other websites**

None was called Contradicted. 1 was Verified, 9 Partially Verified, 1 Conflicting and 174 Unverified. Most headlines have no second report in the 399 short summaries that SANKALAN holds. More evidence is what would help most.

**Claim sorting on ClaimBuster**: 82.2% for fact or not a fact, against 65.7% for always giving the most common answer.

**Search**: the right document is first for 95.8% of the 48 claims and in the first five for all. Keyword search alone does as well on this small set.

**Full article text**: DRISHTI collected the text of 47 stories from RBI, SEBI, Alt News, the Federal Reserve and the ECB. Added to the evidence, it verified no more of the 159 news headlines: 10 with it and 10 without. Those websites wrote about other subjects.

**Full text of other news websites**: DRISHTI then collected 33 articles from Business Today and Goodreturns and matched them by hand to 36 SANKALAN headlines. With them, 5 of the 36 were verified or partially verified, against 2 without them; of all 185 headlines, 14 against 11. The articles also showed a fault: some that agree with a headline were read as contradicting it. Two rules now prevent most of this: a source that gives the same figures cannot contradict, and a contradiction without a differing figure needs a source closer in meaning. Contradicting passages fell from 18 to 11. The rules were chosen on these same headlines, so new ones may do worse. On the market claims the found evidence did not change, but one false claim fell from Contradicted to Unverified (6 of 24 now).

**Two reports of the same event**: PRAMAAN used to find support in one direction only. "US and China extend their truce" was confirmed by the longer CNBC headline, but not the other way round, because the longer one says more. Now the check is also turned around, and such a report is shown as "reports the same event". It does not change the status. Names such as AI, IPO and CEO no longer count as a shared name, because they made a report on OpenAI confirm one on Anthropic.

| Measured on | Before | Now |
|---|---|---|
| 10 same-event pairs of SANKALAN stories, both directions | 7 of 20 | 12 of 20 |
| Headlines confirmed by a story on another subject, among the same stories | 2 | 0 |
| HLGD, 2,495 unseen pairs of world news headlines: same-event pairs found | 27.1% | 37.3% |
| HLGD: how many of the found pairs are right | 88.4% | 88.4% |

The SANKALAN pairs were labelled by hand from 188 stories and also used to choose the rule. A separate model trained on HLGD found nothing more in them, so it is not used. On the live page of 26 December, one more of 63 headlines shows another report.

**A company's own announcement**: a headline that names a listed company is compared with that company's stock exchange announcements, up to five days older and two days newer. An announcement that states the headline gives "Verified". One that only gives the same amount of money gives "Partially Verified". An announcement never counts against a headline, because a company files many on other matters.

| Live page of 26 December 2026 | Result |
|---|---|
| News stories that PRAMAAN compares | 211 |
| With a matching announcement | 10: 3 confirmed, 7 with the same figure |
| Matches that were wrong, read by eye | 0 of 10 |
| Stories with any support from another website or the company | 28, against 20 without the announcements |
| Stories with an announcement that covers the same fact, but not matched | 5 or 6, for example Indian Bank and Canara Bank, whose ₹9,000 crore is a sum of two amounts |

The rules were chosen on these same stories, so new ones may do worse. In a harder test, the first sentences of 225 announcements were compared with other announcements of the same company: 36 matched, of which about 6 were doubtful. The check depends on NSE and BSE data that SANKALAN already collects. `ANNOUNCEMENTS` in `sankalan-2.1/build/join.py` turns it off.

**Tests**: 93 automated tests pass on Linux with Python 3.13.

**Changes in 0.1.1**

- The first conversion of the language model calculated in whole numbers. On GitHub, 4 headlines lost the support that they had on the test computer. The likely reason is that such calculations differ on processors without VNNI. This was not reproduced on such a processor. Now only the word table is compressed. The file grew from 172 MB to 273 MB, and a check takes about twice as long.
- Company filings that name SEBI's insider trading rules had "verified" a story about new SEBI proposals. Evidence must now be closer to the claim before it can confirm it.

## Modules

| Module in the brief | State |
|---|---|
| 1 Claim extraction | Completed and tested. Names are found by capital letters, not by a trained model. Extraction accuracy has not been measured |
| 2 Source intelligence | Completed and tested for source type, dates and independence. Authors and supporting documents: not implemented |
| 3 Fact verification | Completed and tested. No knowledge graph and no text generation |
| 4 Contradiction detection | Completed and tested. Corrections issued by a publisher are only seen as new versions |
| 5 Numbers and dates | Completed and tested for money, percentages, basis points, multiples, durations, dates and "rose X% to B from A". Time zones: only in publication times |
| 6 Confidence | Completed and tested. Calibrated on Wikipedia claims, not on market news |
| 7 Duplicates | Implemented. Copies and versions are tested, but accuracy on labelled data has not been measured |
| 8 Evidence memory | Completed and tested |
| Training and evaluation | Completed and tested for two small models |
| Windows files | Implemented but not tested on Windows |
| Dashboard, user accounts, backups | Not implemented |
| SANKALAN | `pramaan/sankalan.py` adds the result to each news story on the live page |
| Links to DRISHTI, SMRITI, TARKA | Not implemented. The API is ready for them |

## Known problems

- English only.
- Prices that change during the day look like contradictions when the claim has no date. Send `claim_date`.
- Tables, such as RBI auction results, are read poorly.
- Two companies that do similar things on the same days can look like a contradiction, when their stories share a name. One such case (two share sales of "-backed" companies) and one wrong direction word ("under scrutiny") were corrected on 26 December. The 48 test claims gave the same results before and after.
- An amount in dollars is not compared with the same amount in rupees.
- "Verified" from one official source rests on the model reading it correctly. Look at the evidence shown before acting on it.

## Roadmap

1. Full article text and official notices as evidence, through DRISHTI.
2. A larger labelled set of Indian market claims, then tune and calibrate on it.
3. A trained name finder, and reading of tables.
4. The dashboard, user accounts and backups.
5. TARKA, using contract 1.0.
