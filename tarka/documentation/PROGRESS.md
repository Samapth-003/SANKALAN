# Progress on 26 December 2026

## Results on news from January 2025 to March 2026

Training used nothing from this period. `evaluation/evaluate.py` writes everything to `evaluation/results.json`.

| Question | Result |
|---|---|
| Unusually large moves of index members (3,925 company days) | They came in 25% of the fifth that TARKA rated highest and 11% of the fifth rated lowest. AUC 0.60 (95% interval 0.57 to 0.63); 0.50 is chance |
| Choosing the three companies that then moved NIFTY most | Average effect 5.10 hundredths of a percent, against 5.16 for simply taking the largest companies, 4.04 for those with the most stories and 2.61 by chance |
| Market-wide news | After higher-rated days NIFTY's moves had 1.33 times the variance of other days, but the interval is 0.90 to 1.92, so this may be chance. AUC 0.56; India VIX alone 0.64 |
| Up or down | Companies 50.2% right, NIFTY 49.7%. No better than a coin, so TARKA does not say it |
| Is a headline about an index member or the whole market? (120 headlines, labelled by Claude, not by Sam) | 80.8% right in the first run, 81.7% after one correction; it finds 93% of them, and 74% of what it picks is right |

- The first run of the second question gave 3.79 for TARKA against 5.13 for company size. TARKA had counted only the part of a
  move above normal. 2024 showed the same fault, and the calculation was changed on 2024. So the 5.10 is not a first look at the
  test period. The first results are kept in `results_first_run.json` and `reading_first_run.json`.
- News dates have no time of day, so the tests use the next session. Reactions within minutes are not measured.
- 64 automated tests pass on Linux with Python 3.13. PRAMAAN 0.1.1 and SMRITI 0.2 were tried with version 0.1.0 for real.
- 0.1.3: readers see "No clear effect on the indices" instead of "Does not matter". The verdict in the data keeps its name.
- 0.1.2: the ECB's notice "Monetary policy decisions", which raised rates, was rated "Does not matter", because its title names
  no event. Such plain titles now count when the central bank itself publishes them. Speeches
  and other notices that the ECB publishes are at most "Watch". No training was repeated.
- 0.1.1: a country's name alone no longer counts as war news, because a story about SpaceX drones and Ukraine was rated as
  war news. The models were trained again, and the results above did not change.
- 0.1.3, central banks: a story that only names a central bank is at most "Watch". It needs a decision on interest rates, liquidity, bank
  capital or lending to be "Matters". Penalties on banks outside the indices, statistical tables and calls for comments do not
  matter. On 1,112 headlines of 25 to 31 December 2026 this changed 42, all from "Matters" downwards. The rule was written
  while looking at these headlines, so this is not a test on new data. No training was repeated.

**What this means.** TARKA leaves out what cannot reach the indices, and it explains itself. Its rating of company news holds up
on new data. Its rating of market-wide news is not proven. For the size of tomorrow's move, India VIX is the better guide.

## Modules of the brief

| Module | State |
|---|---|
| 1 Problem understanding | Completed and tested for market news. Other problems: not implemented |
| 2 Logical reasoning | Completed and tested: rules, measured rates, Bayes' rule, limits; fact, assumption, hypothesis and conclusion are kept apart. Abductive reasoning: not implemented |
| 3 Mathematics | In progress: only the calculations that the judgement needs. SymPy and general problems: not implemented |
| 4 Planning | Not implemented |
| 5 Decisions | In progress: one criterion, size, with limits and sensitivity. Comparing alternatives by several criteria: not implemented |
| 6 Uncertainty and risk | Completed and tested for stories |
| 7 Self-evaluation | Completed and tested. It withdraws a wrong verdict; it does not repair it |
| 8 Learning and feedback | Implemented: record, outcomes, feedback, score. Learning from them: not implemented |
| PRAMAAN and TARKA together | Contract implemented and tried. SANKALAN shows TARKA's line on story cards and in story windows |
| Dashboard, user accounts, backups | Not implemented |
| Windows files | Implemented but not tested on Windows |

## Known limits

- Kinds of news are found by word patterns, so some are wrong: "ITC" in a GST article counts as the company.
- The estimate for one kind of market news is the same for a small story and a historic one.
- A story about a sector, such as "FMCG margins under pressure", is not linked to its companies.
- What the market expected beforehand is not known, and it often decides the move.
- Weights and usual moves are from 13 November 2026 and age. `training/` renews them.
- SENSEX has no free price series after August 2026. Its weights follow NIFTY's proportions; over April to August 2026 they
  followed SENSEX with an error of 0.13% a day.

## Roadmap

1. List the stories that matter on SANKALAN's home page, once the rating of market-wide news is proven.
2. Collect outcomes every day from the prices that SANKALAN already reads, and compare after about 100 sessions.
3. Reactions within an hour, using minute prices and the exact times in SANKALAN's stories.
4. Links from sectors to companies, and a trained reader for kinds of news, with labels from Sam.
5. Comparing alternatives and planning, the mathematics workspace, and the dashboard.
