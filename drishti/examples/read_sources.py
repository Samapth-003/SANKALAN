"""Read the latest stories from a list of websites, such as SANKALAN's defaults.json.

python examples/read_sources.py PATH/defaults.json [--limit 40]
"""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from drishti import Drishti, ExtractionResult, TaskSpec


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("sources", type=Path)
    parser.add_argument("--limit", type=int, default=40)
    args = parser.parse_args()
    sources = json.loads(args.sources.read_text(encoding="utf-8"))["sources"]
    task = TaskSpec(fields=("title", "url", "published", "summary"), mode="list", limit=args.limit)

    def read(url: str) -> ExtractionResult:
        with Drishti() as engine:
            return engine.run(url, task)

    with ThreadPoolExecutor(8) as pool:
        for source, result in zip(sources, pool.map(lambda s: read(s["url"]), sources), strict=True):
            dated = sum(r.published is not None for r in result.records)
            problem = f"  {result.errors[-1].message}" if result.errors else ""
            print(f"{source['name'][:26]:27}{result.status:9}{len(result.records):4} stories,{dated:4} dated{problem}")


if __name__ == "__main__":
    main()
