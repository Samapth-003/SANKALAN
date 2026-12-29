"""Adds PRAMAAN's result to the stories that SANKALAN is about to publish.

    python -m pramaan.sankalan --news ../news

It reads state.json (all collected stories, the evidence) and view.json (what SANKALAN decided), and writes a short
text into every news story in view.json. A story about a listed company also carries the company's own stock exchange
announcements ("announcements", from sankalan-2.1/build/join.py), and the best match is linked. It never changes SANKALAN's own score or decision.

On a day with much news the comparisons take longer than an update has time for. So --scores keeps the answers of the language
model for the next update, and after --minutes the newest stories have their result and the rest follow in the next update.
"""
import argparse
import json
import time
from collections import Counter
from pathlib import Path

from . import company, feed, models
from .claims import rule_kind
from .memory import Memory
from .retrieval import Index
from .schemas import Status
from .sources import source_type
from .verify import Pramaan

SHOWN = ("published", "unsure", "fake")


def _names(evidence, sources):
    return ", ".join(dict.fromkeys(sources.get(e.url) or e.source for e in evidence))


def describe(result, sources):
    """One or two plain sentences for the story window. sources: story address to website name."""
    text = f"{result.status.value}. "
    if result.status is Status.UNVERIFIED and not result.contradicting and result.same_event:
        one = len(names := list(dict.fromkeys(sources.get(e.url) or e.source for e in result.same_event))) == 1
        return text + f"{', '.join(names)} report{'s' if one else ''} the same event, but do{'es' if one else ''} not confirm every detail of this headline."
    if result.status in (Status.INSUFFICIENT, Status.UNVERIFIED) and not result.contradicting:
        return text + "No other website on the list confirms or contradicts this headline."
    if result.supporting:
        text += f"Supported by {_names(result.supporting, sources)}. "
    if result.contradicting:
        notes = next((e.notes for e in result.contradicting if e.notes), [])
        text += f"{_names(result.contradicting, sources)} may say otherwise" + (f": {notes[0].replace('The claim', 'the headline')}" if notes else "") + ". "
    if result.status is Status.OUTDATED:
        text += "The support is older."
    return text.strip()


def with_announcement(text, found):
    """Put what the company itself announced before what other websites say. text: the result of describe()."""
    status, own = company.sentence(found)
    old, _, rest = text.partition(". ")
    others = rest if rest.startswith("Supported by") or "may say otherwise" in rest else ""
    return f"{old if old == Status.VERIFIED.value else status}. {own} {others}".strip()


def add_results(folder, seconds=float("inf"), clock=time.monotonic):
    """seconds: when this time is over, the stories that are left keep no result. The newest come first."""
    folder, end = Path(folder), clock() + seconds
    view = json.loads((folder / "view.json").read_text("utf-8"))
    kinds = {s["id"]: s["kind"] for s in view["settings"]["sources"]}
    memory = Memory(":memory:")
    memory.add(feed.stories(str(folder / "state.json")))
    engine, index, count = Pramaan(memory), Index(*memory.passages()), Counter()
    names = {i["url"]: i["source_name"] for i in view["items"]}
    for item in sorted(view["items"], key=lambda i: i["published"] or i["found"] or "", reverse=True):
        if item["status"] not in SHOWN or kinds.get(item["source"]) != "news" or source_type(item["url"]) == "official":
            continue  # filings and official notices are the original source themselves
        announced = item.pop("announcements", [])
        if clock() > end:
            count["Left for the next update"] += 1
            continue
        own = company.check(item["title"], announced)
        kind = rule_kind(item["title"])
        if kind and kind != "opinion" and not own:  # words such as "should know" are also common in headlines that state facts
            item["pramaan"] = f"Not checked. This headline is {'an' if kind[0] == 'a' else 'a'} {kind}, not a statement of fact."
            count["Not checked"] += 1
            continue
        result = engine.check(item["title"], own_url=item["url"], claim_date=item["published"], skip_own=True, index=index, record=False)
        item["pramaan"] = describe(result, names)
        if own:
            item["pramaan"], item["pramaanLink"] = with_announcement(item["pramaan"], own), own[1]["url"]
            count[f"announcement {own[0]}"] += 1
        count[item["pramaan"].partition(".")[0]] += 1
    memory.close()
    (folder / "view.json").write_text(json.dumps(view), "utf-8")
    return count


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Add PRAMAAN's result to SANKALAN's news.")
    parser.add_argument("--news", required=True, help="the folder that sankalan-2/publish.py wrote")
    parser.add_argument("--scores", default="", help="file that keeps the language model's answers for the next run")
    parser.add_argument("--minutes", type=float, default=float("inf"), help="stop after this time and leave the rest for the next run")
    args = parser.parse_args()
    models.scores = models.Scores(args.scores) if args.scores else None
    print(dict(add_results(args.news, args.minutes * 60)))
    if models.scores:
        models.scores.save()
        print(f"{len(models.scores.used)} answers of the language model kept, {len(models.scores.used.keys() - models.scores.old.keys())} of them new")
