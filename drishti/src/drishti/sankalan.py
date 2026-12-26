"""Write summaries for official notices whose feed gives only a headline, for SANKALAN's page.

    python -m drishti.sankalan --settings defaults.json --previous https://name.github.io/page/ --out new.json

The Federal Reserve's feed repeats the headline as the summary, and the ECB's feed has none. DRISHTI opens each new
notice once and takes the first sentences of its text, word for word. SANKALAN's own reader still finds the stories, so
the page works without this file. Only the short beginning is written, never a whole text.
"""

import argparse
import json
import logging
import re
import urllib.request
from collections.abc import Collection, Iterable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from . import Drishti, Settings, TaskSpec
from .models import Method

log = logging.getLogger(__name__)
# Public offices that let DRISHTI in and whose notices may be quoted. News publishers do not belong here.
OFFICIAL = (
    "https://www.federalreserve.gov/feeds/press_all.xml",
    "https://www.ecb.europa.eu/rss/press.html",
)
LENGTH = 320  # as SANKALAN's own summaries
PAGES = 10  # opened for each website in one run; the rest follow in the next runs
_CONTACT = re.compile(r"^(?:for media (?:inquiries|queries|contacts?)|media contacts?\b)|\[email", re.IGNORECASE)


def same_address(url: str) -> str:
    """The ECB's feed writes "//press" where the page is "/press"."""
    return re.sub(r"(?<!:)/{2,}", "/", url)


def beginning(text: str, length: int = LENGTH) -> str:
    """The first sentences, without places, dates and contact lines, cut at a word."""
    kept = ""
    for line in text.split("\n"):
        if _CONTACT.search(line):
            break
        if len(line) < 40:
            continue
        stop = "" if not kept or kept[-1] in '.!?:;”"' else "."
        kept = f"{kept}{stop} {line}".strip()
        if len(kept) > length:
            return kept[:length].rsplit(" ", 1)[0].rstrip(".,;: ") + "…"
    return kept


def has_summary(item: dict[str, Any]) -> bool:
    return bool(item["summary"]) and item["summary"] != item["title"]


def summaries(feed: str, known: Collection[str], engine: Drishti, pages: int = PAGES) -> dict[str, str]:
    """Summaries of the newest notices in a feed that are not known yet, by address."""
    listed = engine.run(feed, TaskSpec(fields=("title", "url"), mode="list", limit=40))
    for failure in listed.errors:
        log.warning("%s: %s", feed, failure.message)
    addresses = [r.fields["url"].value for r in listed.records if "url" in r.fields]
    addresses = [u for u in addresses if not u.lower().endswith(".pdf")]  # slides have no first sentences
    found: dict[str, str] = {}
    for url in [u for u in addresses if same_address(u) not in known][:pages]:
        page = engine.run(url, TaskSpec(fields=("body",), mode="single"))
        body = page.records[0].fields.get("body") if page.records else None
        if body and body.method != Method.PDF:
            text = beginning(body.value)
            if text:
                found[same_address(url)] = text
    return found


def earlier(address: str) -> list[dict[str, Any]]:
    """The stories on the page that is online now. Without them, notices are only opened once more."""
    try:
        with urllib.request.urlopen(address.rstrip("/") + "/state.json", timeout=30) as reply:  # noqa: S310
            items: list[dict[str, Any]] = json.load(reply)["items"]
            return items
    except (OSError, ValueError, KeyError) as err:
        log.warning("The earlier stories could not be read: %s", err)
        return []


def collect(feeds: Iterable[str], items: list[dict[str, Any]], settings: Settings | None = None) -> dict[str, str]:
    known = {same_address(i["url"]) for i in items if has_summary(i)}

    def read(feed: str) -> dict[str, str]:
        with Drishti(settings) as engine:
            return summaries(feed, known, engine)

    found: dict[str, str] = {}
    with ThreadPoolExecutor(4) as pool:
        for part in pool.map(read, feeds):
            found |= part
    return found


def main() -> None:
    parser = argparse.ArgumentParser(description="Write summaries of official notices for SANKALAN.")
    parser.add_argument("--settings", type=Path, required=True, help="SANKALAN's defaults.json")
    parser.add_argument("--previous", default="", help="address of the page that is online now")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    listed = {s["url"] for s in json.loads(args.settings.read_text("utf-8"))["sources"]}
    found = collect([f for f in OFFICIAL if f in listed], earlier(args.previous) if args.previous else [])
    args.out.write_text(json.dumps(found, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"DRISHTI wrote {len(found)} new summaries")


if __name__ == "__main__":
    main()
