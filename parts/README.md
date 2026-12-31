# The parts of SANKALAN

Everything SANKALAN is built from, divided by type. Take only the part you need for something new. No part needs another one.

## Choose a part

### 1. Extract: get information from websites

| Part | Main role | Get it |
|---|---|---|
| [feed-reader](extract/feed-reader) | Reads the news feed of a website into clean stories: title, text, link, time | [zip](https://github.com/Samapth-003/SANKALAN/releases/download/parts/feed-reader.zip) |
| [DRISHTI](../drishti) | Reads whole web pages, articles, PDF, JSON and CSV files, and shows where on the page each value stood. Obeys robots.txt | [zip](https://github.com/Samapth-003/SANKALAN/releases/download/parts/drishti.zip) |
| [price-reader](extract/price-reader) | Reads oil prices, currency values and bond yields from official free sources | [zip](https://github.com/Samapth-003/SANKALAN/releases/download/parts/price-reader.zip) |

### 2. Check: find out what can be believed

| Part | Main role | Get it |
|---|---|---|
| [news-judge](check/news-judge) | Sorts stories into published, unsure, likely fake, off topic and repeat, with reasons. Your own topics and sources | [zip](https://github.com/Samapth-003/SANKALAN/releases/download/parts/news-judge.zip) |
| [PRAMAAN](../pramaan) | Compares a claim with other texts and shows what supports or contradicts it | [zip](https://github.com/Samapth-003/SANKALAN/releases/download/parts/pramaan.zip) and [models](https://github.com/Samapth-003/SANKALAN/releases/download/parts/pramaan-models.zip) |

### 3. Memory: remember

| Part | Main role | Get it |
|---|---|---|
| [story-store](memory/story-store) | Keeps stories in one file, marks new and changed ones, deletes old ones after some days | [zip](https://github.com/Samapth-003/SANKALAN/releases/download/parts/story-store.zip) |
| [SMRITI](memory/smriti-ai) | A memory for AI agents: answers questions for today or an earlier day | [zip](https://github.com/Samapth-003/SANKALAN/releases/download/parts/smriti-ai.zip) |
| [Story history](../smriti) | Notes how the Indian indices moved after each story. Made for SANKALAN's own files, so use it as an example | [zip](https://github.com/Samapth-003/SANKALAN/releases/download/parts/smriti.zip) |

### 4. Reason: say what it means

| Part | Main role | Get it |
|---|---|---|
| [TARKA](../tarka) | Rates how much a story could move NIFTY 50, Bank Nifty and SENSEX, with reasons. Never says up or down | [zip](https://github.com/Samapth-003/SANKALAN/releases/download/parts/tarka.zip) |
| [Sentiment](../sentiment) | Says whether a headline is good news, bad news or neither, for India or for a company | [zip](https://github.com/Samapth-003/SANKALAN/releases/download/parts/sentiment.zip) |

### 5. Page: pieces for a website

| Part | Main role | Get it |
|---|---|---|
| [accounts](page/accounts) | Registration with a confirmed email, a private list for each person, and a visitor count | [zip](https://github.com/Samapth-003/SANKALAN/releases/download/parts/accounts.zip) |
| [name-search](page/name-search) | Finds a company or any name while someone types, also with a spelling mistake | [zip](https://github.com/Samapth-003/SANKALAN/releases/download/parts/name-search.zip) |
| [read-marks](page/read-marks) | Shows which stories were read | [zip](https://github.com/Samapth-003/SANKALAN/releases/download/parts/read-marks.zip) |
| [theme-switch](page/theme-switch) | Button for light and dark mode | [zip](https://github.com/Samapth-003/SANKALAN/releases/download/parts/theme-switch.zip) |
| [line-chart](page/line-chart) | Draws a price or another value over days | [zip](https://github.com/Samapth-003/SANKALAN/releases/download/parts/line-chart.zip) |
| [oil-drum](page/oil-drum) | Animation for the time while something loads | [zip](https://github.com/Samapth-003/SANKALAN/releases/download/parts/oil-drum.zip) |

### 6. Report and automation

| Part | Main role | Get it |
|---|---|---|
| [Weekly report](../weekly) | Measures how shares moved after their news and writes a PDF. `python example.py` shows it with made-up data | [zip](https://github.com/Samapth-003/SANKALAN/releases/download/parts/weekly.zip) |
| [News timer](../.github/workflows/news-timer.yml) | Starts a job on GitHub every 15 or 30 minutes for free, because GitHub's own schedule skips most runs | copy the file |
| [Publishing](../.github/workflows/publish-news.yml) | Collects, checks and puts a website online with GitHub Pages, without a server | copy the file |

## How to use a part

**Python parts** (types 1 to 4), like any library:

    pip install "git+https://github.com/Samapth-003/SANKALAN#subdirectory=parts/extract/feed-reader"

Change the end of the address to the folder that you want: `drishti`, `pramaan`, `tarka`, `sentiment`, `parts/check/news-judge`, and so on. They need Python 3.12 (the four small ones 3.11).

| Installed from | Import |
|---|---|
| `parts/extract/feed-reader` | `from feed_reader import read` |
| `parts/extract/price-reader` | `from price_reader import read` |
| `parts/check/news-judge` | `from news_judge import Judge` |
| `parts/memory/story-store` | `from story_store import Store` |
| `parts/memory/smriti-ai` | `from smriti import Smriti, NewMemory` |
| `drishti` | `from drishti import Drishti` |
| `pramaan` | `from pramaan.verify import Pramaan` |
| `tarka` | `from tarka.judge import Tarka` |
| `sentiment` | `from india_sentiment import read` |

**Page parts** (type 5), with npm or without:

    npm install https://github.com/Samapth-003/SANKALAN/releases/download/parts/name-search.tgz

The weekly report and the story history are folders to download and change, not installable libraries.

## Example: a small news program from three parts

```python
from feed_reader import read
from news_judge import Judge
from story_store import Store

judge = Judge(topics={"Money": ["inflation", "interest rate", "monetary policy"]}, trust={"official": ["ECB"]})
stories = [dict(s, source="ECB") for s in read("https://www.ecb.europa.eu/rss/press.html")]
new, updated = Store("stories.json", days=30).add(judge.sort(stories))
for s in new:
    if s["sort"] == "published":
        print(s["title"], s["url"])
```

## Good to know

- **PRAMAAN needs its models.** Unzip `pramaan-models.zip` somewhere and set `PRAMAAN_MODELS` to that folder. Its number and date checks work without them.
- **The live page keeps its own code.** DRISHTI, PRAMAAN, TARKA, the story history and the weekly report are the very folders that the page runs. The small parts here and the page pieces are cleaned-up copies, so a change in one does not reach the other.
- **Websites have rules.** A part that can read a website does not give you the right to. Look at its terms first.
- **Licences.** DRISHTI and SMRITI are under Apache 2.0. For the rest no licence has been chosen, so other people may look but not reuse until Sam decides. The open models and fonts inside keep their own licences, named in each README.
- The downloads are renewed by `.github/workflows/parts.yml` after each change on `main`. It also installs every Python part alone and tests it.
