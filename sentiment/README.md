# Sentiment

Says for each story whether it is good news, bad news or neither: for India, or for the company that the story is about. It does not say what a price will do, and it is not advice.

1. `india.py` holds fixed rules. India buys most of its oil, so "oil prices fall" is good news. The same goes for inflation, bond yields and the deficit. A rising rupee is good news. Gold and metals are neutral. Set phrases of company announcements, such as tax demands, new orders and rating changes, have rules too.
2. `reader.py` lets a small model read what no rule covers. It was trained on SEntFiN, about 7,900 Indian business headlines labelled by people.
3. `page.py` writes the result into the page's files as `tone`. The GitHub workflow runs it in each update.

## Test of 26 December 2026

359 items that were kept aside while the rules were written: 119 stories and 60 announcements of the page, and 180 headlines from October 2025 to March 2026.

| Reader | Right | Good and bad mixed up |
|---|---|---|
| Word lists used until now | 214 (60%) | 20 |
| FinBERT (ProsusAI) | 230 (64%) | 14 |
| FinBERT with the rules for India | 253 (70%) | 10 |
| **This reader** | **261 (73%)** | **7** |

- By kind: stories 80 of 119 (word lists 68), announcements 54 of 60 (37), older headlines 127 of 180 (109).
- The gain over the word lists is 13 points, with a 95% range of 7 to 20. The lead over FinBERT with the same rules is too small to be sure of.
- Claude wrote the labels, before seeing any reader's answers. Nobody else has checked them, and people would disagree on some.
- Claude labelled the page's items before writing the rules, so those could be a little flattering. The older headlines were first seen after the rules were finished; there the rules made no difference, and the gain comes from the model.
- On 933 headlines of SEntFiN that were kept out of training, the model alone is right in 86%.

## Why not FinBERT

ProsusAI/finbert has been under a non-commercial licence (CC BY-NC-SA 4.0) since 12 October 2026, and so is the data that it and most similar models were trained on. This model uses only MIT and Apache 2.0 parts: SEntFiN and all-MiniLM-L12-v2.

## Cost

34 MB in the repository. It read 1,559 items in about 7 seconds on 4 processor cores. It needs no server, key or outside service, and the browser runs no new kind of code.

Tests: `pip install -r ../pramaan/requirements.txt`, then `python -m unittest discover tests`. Training: `training/train.py`.
