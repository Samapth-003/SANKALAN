"""Compare what article pages say with what the same websites' own feeds say. Uses the network, politely.

The feed is the answer key: nobody labels these pages by hand, and the extractor does not see the feed.
python benchmarks/live.py [--stories 8] [--sankalan FOLDER] [--output FILE]
"""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import Any

from baselines import Sankalan, simple_article

from drishti import Drishti, DrishtiError, Settings, TaskSpec, article, dates, urls
from drishti.candidates import choose, verify
from drishti.document import Document
from drishti.fetch import Budget

FEEDS = {
    # Looked at while the rules were written.
    "Federal Reserve": ("dev", "https://www.federalreserve.gov/feeds/press_all.xml"),
    "Alt News": ("dev", "https://www.altnews.in/feed/"),
    "RBI": ("dev", "https://rbi.org.in/pressreleases_rss.xml"),
    "ECB": ("dev", "https://www.ecb.europa.eu/rss/press.html"),
    "Snopes": ("dev", "https://www.snopes.com/feed/"),
    # Was held out for 0.1: its first run is in results/live-sebi-first-run.json.
    "SEBI": ("dev", "https://www.sebi.gov.in/sebirss.xml"),
}


def squeeze(text: str | None) -> str:
    return "".join(c for c in (text or "").casefold() if c.isalnum())


def day_apart(found: str | None, truth: str) -> float | None:
    """Days between two dates; a page often states the day in its own time zone, so one is accepted."""
    stated = dates.parse(found or "") or (dates.parse(found[:19]) if found else None)
    if not stated:
        return None
    return abs((datetime.fromisoformat(stated.value[:10]) - datetime.fromisoformat(truth[:10])).days)


def measure(name: str, stories: int, old: Sankalan | None) -> dict[str, Any]:
    split, feed = FEEDS[name]
    row: dict[str, Any] = {"split": split, "pages": 0, "mistakes": []}
    totals = {s: {f: [0, 0] for f in ("title", "published")} for s in ("DRISHTI", "Simple rules", "SANKALAN today")}
    settings = Settings(task_seconds=300)
    with Drishti(settings) as engine:
        listed = engine.run(feed, TaskSpec(fields=("title", "url", "published"), limit=stories))
        if not listed.records:
            return row | {"error": listed.errors[0].message if listed.errors else "nothing in the feed"}
        budget = Budget(settings)
        for record in listed.records:
            if record.published is None or not urls.same_site(record.source_url, feed.replace("feeds.", "www.")):
                continue
            try:
                page = engine.fetcher.get(record.source_url, budget)
                document = Document.from_page(page)
            except DrishtiError as err:
                row["mistakes"].append(f"{urls.redact(record.source_url)}: {err.message}")
                continue
            row["pages"] += 1
            if document.kind != "html":
                row["pages"] -= 1  # some feeds link to PDF files, which the other systems cannot read
                continue
            chosen = choose(document, article.candidates(document))
            row["evidence_ok"] = row.get("evidence_ok", True) and all(verify(document, v) for v in chosen.values())
            answers = {
                "DRISHTI": {k: v.value for k, v in chosen.items()},
                "Simple rules": simple_article(document),
                "SANKALAN today": old.article(document) if old else {},
            }
            truth = {"title": record.fields["title"].value, "published": record.published.value}
            for system, answer in answers.items():
                for field, count in totals[system].items():
                    found = answer.get(field)
                    count[1] += found is not None
                    if field == "title":
                        good = found is not None and squeeze(found) == squeeze(truth[field])
                    else:
                        gap = day_apart(found, truth[field])
                        good = gap is not None and gap <= 1
                    count[0] += good
                    if system == "DRISHTI" and not good:
                        row["mistakes"].append(f"{record.source_url} {field}: {found!r}, feed says {truth[field]!r}")
    if not old:
        del totals["SANKALAN today"]
    else:
        del totals["SANKALAN today"]["title"]  # it does not read titles from article pages
    row["right_and_found"] = totals
    return row


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--stories", type=int, default=8)
    parser.add_argument("--sankalan", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--only", nargs="*", choices=FEEDS, default=list(FEEDS))
    args = parser.parse_args()
    old = Sankalan(args.sankalan) if args.sankalan else None
    with ThreadPoolExecutor(len(args.only)) as pool:  # one website per thread, so each is still asked slowly
        rows = dict(zip(args.only, pool.map(lambda n: measure(n, args.stories, old), args.only), strict=True))
    for name, row in rows.items():
        print(f"\n{name} ({row['split']}), {row['pages']} pages {row.get('error', '')}")
        for system, fields in row.get("right_and_found", {}).items():
            print(
                "  ", system.ljust(15), *(f"{f}: {r}/{row['pages']} right, {n} found;" for f, (r, n) in fields.items())
            )
        print(*(f"   - {m[:260]}" for m in row["mistakes"][:4]), sep="\n")
    if args.output:
        args.output.write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
