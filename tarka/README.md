# TARKA 0.1.3

TARKA judges which news stories matter for NIFTY 50, Bank Nifty and SENSEX, and shows why. It runs on your own computer
without a graphics card, and needs no paid service. It supports decisions; it does not promise profit.

**It does not say up or down.** On 2025 and 2026 news, headlines told the direction of the next session no better than a coin
(50.2% for companies, 49.7% for NIFTY). So TARKA gives the typical size of a move, never its direction.

## Start on Windows

1. Install Python 3.12 or newer from python.org.
2. Unzip the package and run `setup.bat`.
3. Run `judge_news.bat`. It reads the stories on the live SANKALAN page and shows those that matter, with the reasoning.
4. Run `start_tarka.bat` for the web service at http://localhost:8300/docs.

The .bat files have not been run on Windows yet. On any system: `python -m tarka --help`.

## What an answer holds

| Part | Meaning |
|---|---|
| `verdict` | Matters, Watch, Does not matter (readers see “No clear effect on the indices”), or Cannot judge |
| `if_true` | the verdict holds only if the report is true, because nobody has confirmed it |
| `effects` | typical size of the move of each index, in points, percent, and as a share of a normal session |
| `statements` | each step, marked as fact, assumption, hypothesis or conclusion, and where it comes from |
| `missing`, `could_change` | what TARKA did not know, and what would give another verdict |
| `checks`, `corrected` | its own check of the finished answer. If one fails, the verdict is withdrawn |

## The service (contract 1.0)

| Call | Does |
|---|---|
| `POST /v1/judge` | one story: `{"story": {"title": ..., "published": ..., "url": ..., "check": <PRAMAAN's Result>}, "market": {"vix": 14, "levels": {"NIFTY": 25100}}}` |
| `POST /v1/judge-batch` | many stories; those on one topic count as one event |
| `GET /v1/history`, `POST /v1/feedback` | past judgements, and what you think of them |
| `POST /v1/outcomes`, `GET /v1/score` | what the indices did afterwards, and how they moved after each verdict |

`tarka/links.py` reads SANKALAN's `state.json`, takes PRAMAAN's status, makes a memory for SMRITI, and can add a line to each
story in SANKALAN's `view.json`. None of the other systems has to be installed.

See `documentation/ARCHITECTURE.md` for how it works and `documentation/PROGRESS.md` for results, limits and the roadmap.

## Use it in another project

    pip install "git+https://github.com/Samapth-003/SANKALAN#subdirectory=tarka"

```python
from tarka.judge import Tarka
from tarka.schemas import Story

answer = Tarka().judge(Story(title="RBI cuts repo rate by 25 bps"))
print(answer.verdict, answer.reason, answer.effects)
```

## Tests and training

```
pip install -r requirements-dev.txt        # then: python -m pytest
pip install -r requirements-training.txt   # then, with about 1 GB of downloads:
python -m training.prepare  FOLDER
python -m training.train    FOLDER
python -m evaluation.evaluate FOLDER
```

No licence has been chosen yet, so no one else may reuse this code until Sam decides.
