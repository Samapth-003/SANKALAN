# Benchmarks, 26 December 2026

Measured in a cloud container with 4 CPU cores and Python 3.13. The full output is in `benchmarks/results/`.

## Against the targets of the brief

| Target | Result | Reached |
|---|---|---|
| Recall@5 at least 90% | 65.2% on LoCoMo (0.1: 58.8%); 100% on 25 questions into full articles and on 24 easy market searches | **No** on the established test |
| Temporal accuracy at least 90% | 92% (23 of 25), first run on held-out questions | Yes, on a small set |
| Contradiction F1 at least 90% | 93.3% on 20 held-out pairs, first run | Yes, on a small set |
| Isolation and deletion tests 100% | all pass | Yes |
| Test coverage at least 85% | 95% | Yes |

## Search: LoCoMo

[LoCoMo](https://github.com/snap-research/locomo) is an established set of long conversations. Each turn is one memory,
and a question must find the turns that hold its answer. Weights were chosen on conversations 1 to 5. The figures are
for conversations 6 to 10: 774 questions, 3,122 memories. Questions without an answer (category 5) are left out.

| | Recall@5 | Precision@5 | MRR (first 60) | nDCG@5 |
|---|---|---|---|---|
| Words only (BM25) | 52.9% | 13.1% | 0.449 | 0.434 |
| Vectors only | 31.5% | 8.1% | 0.261 | 0.241 |
| Reciprocal rank fusion | 45.1% | 11.8% | 0.372 | 0.357 |
| Weighted ranking | 58.7% | 14.9% | 0.519 | 0.500 |
| **Weighted ranking, then a model reads the best 30** (0.2) | **65.2%** | **16.9%** | **0.616** | **0.586** |

The test half was used once for 0.1 and again for 0.2. No setting was chosen on it. Most questions have one right turn,
so precision@5 cannot go much above 20%.

What was compared for 0.2, Recall@5 on conversations 1 to 5 only:

| Vectors | Weighted | After reading 30 |
|---|---|---|
| all-MiniLM-L6-v2 (kept) | 62.1% | 68.9% |
| bge-small-en-v1.5 | 62.5% | 69.7% |
| e5-small-v2 | 65.3% | 69.2% |

The differences after reading are too small to be worth new vectors. The right turn is among the first 60 for 86% of the
answers, so a better order alone cannot reach 90% here.

## Search: full articles

25 questions about details inside 47 full articles that DRISHTI collected, mixed with 369 headlines. The questions were
written by hand from passages of the articles, by the author of SMRITI, and used for no setting.

| | Recall@5 | MRR |
|---|---|---|
| Words only | 96% (24 of 25) | 0.916 |
| Vectors only | 100% | 0.868 |
| Weighted ranking, with or without the reading model | 100% | 0.960 |

## Search: market news

24 claims about real stories, among 399 headlines and summaries: every method finds each story in the first five. The set is too
easy to tell methods apart. No setting was chosen on it.

## Dates and contradictions

Invented companies; the test files were written before the rules, by the same author.

| Held-out, first run | SMRITI | Baseline |
|---|---|---|
| Temporal questions, 25 | 92% | 44%, answering with the value stored last |
| Contradictions, 20 pairs, F1 | 93.3% (7 found, 1 missed, 0 false) | 57.1%, always saying contradiction |

All three mistakes had one cause: 5% and 5.25% were taken as the same after rounding. With that fixed both sets give 100%, but that is no
longer a clean test, so the first run is what counts.

## Speed and size

20,000 random memories of 40 words, each with one vector (`benchmarks/scale.py`):

| | |
|---|---|
| Storing, without the model | 326 a second |
| Search, median and slowest | 68 ms and 83 ms, without the model |
| Erasing one memory | 63 ms |
| Size | 4.1 KB for each memory |

With the model, 454 real SANKALAN stories were stored in 6 seconds. The reading model adds about 75 ms
to a search among short texts. Search time grows with the number of memories in
the namespace.

## Repeat

```
python benchmarks/temporal.py --split test
python benchmarks/market.py
python benchmarks/articles.py pramaan-documents.json
python benchmarks/scale.py --memories 20000
python benchmarks/locomo.py locomo10.json --split test
```
