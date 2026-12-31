# News judge

**Main role:** decides which stories to show, which need a look, and which are likely fake.

- You give it your topics and how far you trust each source. It works for any subject, not only for markets.
- It adds up warning signs: pressure to share, clickbait, capitals, no date, an untrusted source, a fact-checker who disagrees.
- A second source with the same story raises the trust, and repeats are joined into one entry.
- Every story keeps its reasons in words, so that you can show them.

## Get it

    pip install "git+https://github.com/Samapth-003/SANKALAN#subdirectory=parts/check/news-judge"

Or [download the zip](https://github.com/Samapth-003/SANKALAN/releases/download/parts/news-judge.zip), or copy the one file `news_judge.py` into your project.

Needs: Python 3.11 or newer. No other package.

## Use it

```python
from news_judge import Judge

judge = Judge(topics={"Interest rates": ["repo rate", "RBI"], "Health": ["vaccine", "hospital"]},
              trust={"official": ["Reserve Bank of India"], "high": ["BBC"], "low": ["Rumour Daily"]})
for story in judge.sort(stories):      # dicts with title, url and source, and if known text and time
    print(story["sort"], story["title"], story["why"])
```

`sort` is `published`, `unsure`, `fake`, `off_topic` or `repeat`. `python example.py` shows all five. Pass stories of fact-checkers as `judge.sort(stories, checks)`.

These are fixed rules, not AI. They cannot prove that a story is true or false. To compare a claim with evidence, use [PRAMAAN](../../../pramaan). The live page has its own copy in `sankalan-2.1/build/judge.py`, with extra rules for Indian companies, stock tips and SEBI.

Test: `python -m unittest` in this folder.
