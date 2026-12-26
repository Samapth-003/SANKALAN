"""Score extraction on the labelled pages in datasets. No network.

python benchmarks/labelled.py [--split round2] [--sankalan FOLDER] [--output FILE]
"""

import argparse
import json
import statistics
import time
from collections import defaultdict
from collections.abc import Callable
from pathlib import Path
from typing import Any

from baselines import Sankalan, simple_article, simple_listing

from drishti import article, dates, listing
from drishti.candidates import choose, verify
from drishti.document import Document
from drishti.fetch import Page
from drishti.models import utc_now

DATA = Path(__file__).parent.parent / "datasets"
Row = dict[str, str | None]


def drishti_article(document: Document) -> Row:
    return {k: v.value for k, v in choose(document, article.candidates(document)).items()}


def drishti_listing(document: Document) -> list[Row]:
    return [{k: v.value for k, v in choose(document, r).items()} for r in listing.stories(document)]


def same(field: str, found: str | None, gold: str | None) -> bool:
    if found is None or gold is None:
        return found == gold
    if field.endswith("published"):  # the labels give the day
        return gold in (found[:10], (d.value[:10] if (d := dates.parse(found)) else None))
    return " ".join(found.split()) == gold


class Score:
    def __init__(self) -> None:
        self.right: dict[str, int] = defaultdict(int)
        self.found: dict[str, int] = defaultdict(int)
        self.gold: dict[str, int] = defaultdict(int)
        self.wrong: list[str] = []

    def add(self, page: str, field: str, found: str | None, gold: str | None) -> None:
        self.found[field] += found is not None
        self.gold[field] += gold is not None
        if found is not None and same(field, found, gold):
            self.right[field] += 1
        elif found is not None or gold is not None:
            self.wrong.append(f"{page} {field}: found {found!r}, expected {gold!r}")

    def table(self) -> dict[str, dict[str, float | int]]:
        rows = {}
        fields = [f for f in self.gold if self.found[f] or self.gold[f]]
        for name in [*fields, "all fields"]:
            pick = fields if name == "all fields" else [name]
            right, found, gold = (sum(d[f] for f in pick) for d in (self.right, self.found, self.gold))
            precision, recall = right / found if found else 0.0, right / gold if gold else 0.0
            f1 = 2 * precision * recall / (precision + recall) if right else 0.0
            rows[name] = {"right": right, "found": found, "expected": gold, "precision": round(precision, 3),
                          "recall": round(recall, 3), "f1": round(f1, 3)}  # fmt: skip
        return rows


def score(
    pages: dict[str, tuple[Document, dict[str, Any]]],
    read_article: Callable[[Document], Row],
    read_listing: Callable[[Document], list[Row]],
    fields: tuple[str, ...] = ("title", "published", "author"),
) -> Score:
    result = Score()
    for name, (document, gold) in pages.items():
        if gold["kind"] == "article":
            row = read_article(document)
            for field in fields:
                result.add(name, field, row.get(field), gold[field])
            if "body" in row:
                text = row["body"] or ""
                good = gold["body_has"] in text and not (gold["body_lacks"] and gold["body_lacks"] in text)
                result.add(name, "body", "right" if good else "wrong", "right")
        else:
            rows = {r["url"]: r for r in read_listing(document)}
            for story in gold["stories"]:
                row = rows.pop(story["url"], {})
                for field in ("url", "title", "published"):
                    result.add(name, f"listed {field}", row.get(field), story[field])
            for extra in rows.values():
                result.add(name, "listed url", extra["url"], None)
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=("dev", "round2"), default="dev")
    parser.add_argument("--sankalan", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    gold = json.loads((DATA / args.split / "gold.json").read_text(encoding="utf-8"))
    pages = {}
    for name, labels in gold.items():
        url = f"https://news.example/{name}"
        body = (DATA / args.split / f"{name}.html").read_bytes()
        pages[name] = (Document.from_page(Page(url, url, 200, "text/html; charset=utf-8", body, utc_now())), labels)

    systems = {
        "DRISHTI": score(pages, drishti_article, drishti_listing),
        "Simple rules": score(pages, simple_article, simple_listing),
    }
    if args.sankalan:
        old = Sankalan(args.sankalan)  # it does not read titles or authors from article pages
        systems["SANKALAN today"] = score(pages, old.article, old.listing, ("published",))
    report: dict[str, Any] = {"pages": len(pages), "systems": {k: v.table() for k, v in systems.items()}}

    checked = held = 0
    times = []
    for document, labels in pages.values():
        started = time.perf_counter()
        article_page = labels["kind"] == "article"
        rows = [article.candidates(document)] if article_page else listing.stories(document)
        chosen = [choose(document, r) for r in rows]
        times.append((time.perf_counter() - started) * 1000)
        for value in (v for row in chosen for v in row.values()):
            checked += 1
            held += verify(document, value)
    report["evidence"] = {"values": checked, "verified": held}
    report["milliseconds_per_page"] = {"median": round(statistics.median(times), 2), "max": round(max(times), 2)}
    report["mistakes"] = systems["DRISHTI"].wrong

    for system, table in report["systems"].items():
        print(f"\n{system}\n{'field':18}{'right':>6}{'found':>6}{'gold':>6}{'prec':>8}{'recall':>8}{'F1':>8}")
        for field, r in table.items():
            numbers = f"{r['right']:6}{r['found']:6}{r['expected']:6}"
            print(f"{field:18}{numbers}{r['precision']:8.3f}{r['recall']:8.3f}{r['f1']:8.3f}")
    print("\nEvidence verified:", held, "of", checked, "| ms per page:", report["milliseconds_per_page"])
    print("\nDRISHTI's mistakes:", *(report["mistakes"] or ["none"]), sep="\n  ")
    if args.output:
        args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
