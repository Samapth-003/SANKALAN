# Progress on 26 December 2026

## Results

Measured by `training/train.py` and `evaluation/evaluate.py`. `evaluation/evaluate.py` writes the full output to `evaluation/results.json`.

**Claim against evidence, 2,000 unseen VitaminC pairs**

| | Accuracy | Calibration error |
|---|---|---|
| Always the most common answer | 49.2% | |
| Open model alone | 75.2% | 7.9 points |
| With PRAMAAN's trained layer | 78.7% | 0.9 points |

When it says "contradicts", it is right 79% of the time, and it finds 76% of the contradictions.

**48 claims about real SANKALAN stories, 24 true and 24 false, written by hand**

| | True claims supported | False claims contradicted | False claims supported |
|---|---|---|---|
| PRAMAAN, first run | 20 of 24 | 19 of 24 | 1 |
| PRAMAAN after the fix below | 20 of 24 | 19 of 24 | 0 |
| Open model alone, closest passage | 24 of 24 | 22 of 24 | 1 |

- The first run marked one false claim ("was appointed" for a director who resigned) as Verified. A check for opposite words was added after that, so the second row is no longer a clean test.
- On these easy claims the open model alone finds more than PRAMAAN does. PRAMAAN gives up some answers to be careful.
- Two true claims also got contradicting evidence, so they came out as Conflicting Evidence.
- The final status is stricter still: 6 of the 24 false claims became Contradicted and 18 Unverified, because one news source alone is not enough.

**185 real headlines, each checked against the other websites**

None was called Contradicted. 2 were Verified, 12 Partially Verified, 1 Conflicting and 170 Unverified. Most headlines have no second report in the 399 short summaries that SANKALAN holds. More evidence is what would help most.

**Claim sorting on ClaimBuster**: 82.2% for fact or not a fact, against 65.7% for always giving the most common answer.

**Search**: the right document is first for 95.8% of the 48 claims and in the first five for all. Keyword search alone does as well on this small set.

**Tests**: 75 automated tests pass on Linux with Python 3.13.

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
- An amount in dollars is not compared with the same amount in rupees.
- "Verified" from one official source rests on the model reading it correctly. Look at the evidence shown before acting on it.

## Roadmap

1. Full article text and official notices as evidence, through DRISHTI.
2. A larger labelled set of Indian market claims, then tune and calibrate on it.
3. A trained name finder, and reading of tables.
4. The dashboard, user accounts and backups.
5. TARKA, using contract 1.0.
