"""Collect full texts and write them as documents for PRAMAAN's POST /v1/documents.

python examples/for_pramaan.py documents.json [--stories 10]

Nothing is sent anywhere: the file is yours to check and load. Only websites that answer DRISHTI are listed. A story
without its text is left out and counted, because a headline alone is weak evidence.
"""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from drishti import Drishti, ExtractionResult, TaskSpec

SOURCES = {
    "RBI": "https://rbi.org.in/pressreleases_rss.xml",
    "SEBI": "https://www.sebi.gov.in/sebirss.xml",
    "Alt News": "https://www.altnews.in/feed/",
    "Federal Reserve": "https://www.federalreserve.gov/feeds/press_all.xml",
    "ECB": "https://www.ecb.europa.eu/rss/press.html",
}
LONGEST = 200_000  # characters that PRAMAAN 0.1 takes in one document


def documents(source: str, result: ExtractionResult) -> list[dict[str, str | None]]:
    return [
        {
            "text": record.fields["body"].value[:LONGEST],
            "title": record.fields["title"].value[:1000] if "title" in record.fields else "",
            "url": record.source_url,
            "source": source,
            "published": record.published.value if record.published else None,
        }
        for record in result.records
        if "body" in record.fields and record.duplicate.status == "unique"
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("output", type=Path)
    parser.add_argument("--stories", type=int, default=10, help="for each website")
    args = parser.parse_args()
    if args.output.exists():
        parser.error(f"{args.output} already exists, and is not overwritten")
    task = TaskSpec(fields=("title", "url", "published", "body"), mode="list", limit=args.stories)

    def read(url: str) -> ExtractionResult:
        with Drishti() as engine:
            return engine.run(url, task, details=args.stories)

    found: list[dict[str, str | None]] = []
    with ThreadPoolExecutor(len(SOURCES)) as pool:
        for (name, _), result in zip(SOURCES.items(), pool.map(read, SOURCES.values()), strict=True):
            texts = documents(name, result)
            found += texts
            print(f"{name:16} {len(texts)} of {len(result.records)} stories with their text")
    args.output.write_text(json.dumps({"documents": found}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
