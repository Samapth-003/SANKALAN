# DRISHTI

DRISHTI reads web pages, news feeds, JSON, CSV and PDF files, and returns structured results. Each value comes with evidence: the exact place
in the page where it was found, checked a second time before it is returned. When something is not on the page, the
result says so. Nothing is filled in by guessing.

**Version 0.2** also reads pages that JavaScript builds. It has no language model and no memory yet, and does not
explore websites on its own. See [ROADMAP.md](ROADMAP.md) for what comes next, and
[docs/CAPABILITIES.md](docs/CAPABILITIES.md) for what works today.

## Install

In another project: `pip install "git+https://github.com/Samapth-003/SANKALAN#subdirectory=drishti"`. To work on DRISHTI itself, read on.

You need Python 3.11 or later. For pages built by JavaScript you also need Chrome or Edge, which Windows has. No
server, database, account or paid service is needed.

Windows (or run `scripts\setup.bat`, which does all of this):

```bat
py -3 -m venv .venv
.venv\Scripts\activate
python -m pip install -e ".[dev]"
```

Linux and macOS:

```sh
python3 -m venv .venv && . .venv/bin/activate
python -m pip install -e ".[dev]"
```

In VS Code, open this folder and choose `.venv` with *Python: Select Interpreter*.

## Use

```sh
drishti extract https://www.altnews.in/ -i "latest 5 headlines with dates" --format text
drishti extract https://www.federalreserve.gov/newsevents/pressreleases/bcreg20261217a.htm -i "title, date and full text"
drishti extract URL -i "headlines with dates" --details 5   # open up to 5 stories for dates the list leaves out
drishti extract https://rbi.org.in/pressreleases_rss.xml -i "latest 5 headlines, dates and full text" --details 5
drishti plan "latest 10 headlines about inflation"          # how an instruction is understood
drishti check URL                                           # does robots.txt allow programs here?
```

The default output is JSON. Exit codes: 0 found, 2 wrong use, 3 not on the page, 4 blocked, 5 failed.

```python
from drishti import Drishti

with Drishti() as engine:
    result = engine.extract("https://www.altnews.in/", "headlines with dates")
    for record in result.records:
        title = record.fields["title"]
        print(title.value, title.evidence.xpath, record.published and record.published.value)
```

[docs/API.md](docs/API.md) explains the result. `examples/read_sources.py` reads a list of websites, and
`examples/for_pramaan.py` collects full texts in the form that PRAMAAN 0.1 takes. `python -m drishti.sankalan` writes
short summaries for official notices whose feed gives only a headline; SANKALAN's publishing workflow runs it.

## Test

```sh
pytest --cov                      # uses a small website on your own computer, never the internet
python benchmarks/labelled.py     # score on labelled pages, against two baselines
python benchmarks/live.py         # score on real websites, using their own feeds as the answer key
python benchmarks/live_text.py    # the same for the full text of articles
```

[TEST_REPORT.md](TEST_REPORT.md) and [BENCHMARKS.md](BENCHMARKS.md) have the results as measured.

## Docker

`docker build -t drishti . && docker run --rm drishti extract URL` (written, but not yet built or run; see
[KNOWN_ISSUES.md](KNOWN_ISSUES.md)). The image has no browser.

## Troubleshooting

| Message | Meaning |
|---|---|
| `robots_disallowed` | The website asks programs not to read this page. DRISHTI does not go around that. |
| `access_denied` | The website refused, or your network's proxy did. The message says which. |
| `needs_browser` | JavaScript builds the page, and no browser was found, it is off, or the page stayed empty. |
| `unsafe_address` | The address leads into a private network, or uses a port other than 80, 443, 8080 or 8443. |
| `unsupported_content` | It is a kind of file that DRISHTI does not read, such as a picture or a Word file. |

Licence: Apache-2.0.
