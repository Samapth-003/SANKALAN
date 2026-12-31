# Sentiment

Says for each story whether it is good news, bad news or neither: for India, or for the company that the story is about. It does not say what a price will do, and it is not advice.

1. `india.py` holds fixed rules. India buys most of its oil, so "oil prices fall" is good news. The same goes for inflation, bond yields and the deficit. A rising rupee is good news. Gold and metals are neutral. Set phrases of company announcements, such as tax demands, new orders and rating changes, have rules too.
2. `reader.py` lets a small model read what no rule covers. It was trained on SEntFiN, about 7,900 Indian business headlines labelled by people, and then on 1,079 stories and announcements like those of the page, labelled by Claude. Where the model is less than 70% sure, the page says "not sure" instead of guessing.
3. `page.py` writes the result into the page's files as `tone`. The GitHub workflow runs it in each update.

## Use it in another project

    pip install "git+https://github.com/Samapth-003/SANKALAN#subdirectory=sentiment"

```python
from india_sentiment import read

# (headline, text, is it a company announcement?)
for label, reason, words, sure in read([("Oil prices fall 3%", "", False), ("Shares plunge 12% after weak results", "", False)]):
    print(label, reason, sure)
```

## Second test of 26 December 2026

257 new items that were kept aside: 7 stories of the page, 170 headlines of February and March 2026 chosen by the page's own rules, and 80 announcements. The labels were written before any reader's answers were seen, and the test was run once, after everything was settled.

| Reader | Right | Wrong | Not sure | Good and bad mixed up |
|---|---|---|---|---|
| Before (pull request 18) | 218 | 39 | 0 | 3 |
| **This reader** | **215** | **20** | **22** | **2** |
| This reader, made to answer always | 228 | 29 | 0 | 3 |

- Of the 235 items it answers, 91% are right (95% range 88 to 95%). The reader before was right on 85% of all items, and on 88% of those same 235.
- The better model alone gives about 4 points (95% range 0 to 8). The rest comes from saying "not sure".
- News: 148 right, 17 wrong, 12 not sure. Announcements: 67 right, 3 wrong, 10 not sure.
- Claude wrote the labels of this test and also those that the model learned from, and nobody else has checked them. So the model has partly learned Claude's way of judging, and a person would probably agree with it less often than 91%.
- The limit of 70% and the choice of model were made on the practice items, by training on three quarters of them and reading the last quarter. There the larger model was right on 87% of the new headlines, and the small one on 85%.
- These 257 items are used up now. The next test needs new ones.

## First test of 26 December 2026

The first version, a smaller model, on 359 other items: word lists 214 (60%), FinBERT 230 (64%), FinBERT with the rules for India 253 (70%), that version 261 (73%). Those items were harder and are not comparable with the test above; they are part of the practice items now.

## Why not FinBERT

ProsusAI/finbert has been under a non-commercial licence (CC BY-NC-SA 4.0) since 12 October 2026, and so is the data that it and most similar models were trained on. This model uses only MIT and Apache 2.0 parts: SEntFiN and distilroberta-base.

## Cost

86 MB in the repository. It read 1,555 items in about 8 seconds on 4 processor cores. It needs no server, key or outside service, and the browser runs no new kind of code.

Tests: `pip install -r ../pramaan/requirements.txt`, then `python -m unittest discover tests`. Training: `training/train.py`, then `training/adapt.py`, then `training/export.py`. A new training will not give exactly the same model: the learning rate of the first step was not written down and is a guess in the file, and the texts of the second step belong to their publishers and are not in this repository.
