"""Compare the article text that DRISHTI reads from a page with the full text in the website's own feed.

Only websites whose feed carries the whole text can be used. Uses the network, politely.
python benchmarks/live_text.py [--stories 8] [--output FILE]
"""

import argparse
import json
import re
import statistics
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from drishti import Drishti, DrishtiError, Settings, article
from drishti.candidates import choose
from drishti.document import TRANSFORMS, Document, tag, visible_text
from drishti.fetch import Budget

FEEDS = {
    "Alt News": ("https://www.altnews.in/feed/", "encoded"),
    "RBI": ("https://rbi.org.in/pressreleases_rss.xml", "description"),
}


def words(text: str) -> Counter[str]:
    return Counter(re.findall(r"\w+", text.casefold()))


def overlap(found: str, truth: str) -> tuple[float, float]:
    a, b = words(found), words(truth)
    both = sum((a & b).values())
    return (both / max(1, sum(a.values())), both / max(1, sum(b.values())))


def measure(name: str, stories: int) -> dict[str, Any]:
    address, element = FEEDS[name]
    settings = Settings(task_seconds=300)
    rows = []
    with Drishti(settings) as engine:
        budget = Budget(settings)
        feed = Document.from_page(engine.fetcher.get(address, budget))
        for item in [n for n in feed.root.iter() if tag(n) == "item"][:stories]:
            parts = {tag(child): "".join(child.itertext()) for child in item}
            truth = TRANSFORMS["markup_text"](parts.get(element, ""), address)
            try:
                page = Document.from_page(engine.fetcher.get(parts["link"].strip(), budget))
            except DrishtiError as err:
                rows.append({"url": parts["link"].strip(), "error": err.message})
                continue
            body = choose(page, article.candidates(page)).get("body")
            rough = visible_text(page.root)
            scores = {
                "DRISHTI": overlap(body.value if body else "", truth),
                "all text of the page": overlap(rough, truth),
            }
            rows.append({"url": page.url, "words": sum(words(truth).values()),
                         **{k: [round(x, 3) for x in v] for k, v in scores.items()}})  # fmt: skip
    return {"pages": rows}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--stories", type=int, default=8)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    with ThreadPoolExecutor(len(FEEDS)) as pool:
        report = dict(zip(FEEDS, pool.map(lambda n: measure(n, args.stories), FEEDS), strict=True))
    for name, result in report.items():
        good = [r for r in result["pages"] if "words" in r]
        print(f"\n{name}: {len(good)} of {len(result['pages'])} pages")
        for system in ("DRISHTI", "all text of the page"):
            precision, recall = (statistics.mean(r[system][i] for r in good) for i in (0, 1))
            result[system] = {"precision": round(precision, 3), "recall": round(recall, 3)}
            print(f"  {system:22} precision {precision:.3f}  recall {recall:.3f}")
        for r in sorted(good, key=lambda r: min(r["DRISHTI"]))[:4]:
            print("   lowest:", r["DRISHTI"], r["words"], "words", r["url"][-90:])
    if args.output:
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
