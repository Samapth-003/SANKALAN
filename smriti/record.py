"""Compare TARKA's ratings with what the indices did afterwards: TARKA's track record.

    python record.py --site ../site

Runs after history.py, reads its files in the finished page and adds api/tarka-record.json. README.md explains the fields.
Only Python's standard library is needed.
"""
import argparse
import gzip
import json
import re
import statistics
import sys
from datetime import datetime
from pathlib import Path

from history import FILE, INDIA, MONTH, OPEN, WEIGHTS, read_history

RECORD = "api/tarka-record.json"
LISTED = 5  # days whose headlines are listed. For older days only the numbers stay
GROUP = 10  # days that each side of the comparison needs before it is shown
SHOWN = ("NIFTY", "BANKNIFTY")  # SENSEX is only an estimate


def saved(site):
    """Every remembered story: the finished months first, then the main file, which is newer."""
    main = read_history((site / FILE).read_text("utf-8"))
    stories = {}
    for name in main.get("months", []):
        packed = (site / MONTH.format(name)).read_bytes()
        stories |= {s["url"]: s for s in read_history(gzip.decompress(packed).decode("utf-8"))["stories"]}
    return main, list((stories | {s["url"]: s for s in main["stories"]}).values())


def in_time(story):
    """Was the story rated before the session that followed it opened, with no session missing in between?"""
    after, rating = story.get("after"), story.get("tarka")
    if not after or not rating or "NIFTY" not in after["next"] or after.get("unaccounted"):
        return False
    opened = datetime.fromisoformat(f"{after['session']}T{OPEN}:00").replace(tzinfo=INDIA)
    return datetime.fromisoformat(rating["at"]) < opened


def points(story):
    """The Nifty points in "about 56 NIFTY points", or None. A size in Bank Nifty points means less than one Nifty point."""
    found = re.search(r"([\d.,]+) NIFTY points", story["tarka"].get("size", ""))
    return float(found[1].replace(",", "")) if found else None


def compare(days):
    """Did Nifty move more on the days for which TARKA gave a larger size? None while there are too few days."""
    known = [d for d in days if "size" in d]
    if not known:
        return None
    middle = statistics.median(d["size"] for d in known)
    larger = [abs(d["NIFTY"]) for d in known if d["size"] > middle]
    others = [abs(d["NIFTY"]) for d in known if d["size"] <= middle]
    if min(len(larger), len(others)) < GROUP:
        return None
    return {"larger": {"days": len(larger), "move": round(statistics.mean(larger), 2)},
            "others": {"days": len(others), "move": round(statistics.mean(others), 2)}}


def usual():
    """The average move of a day in percent, up or down, by the numbers that TARKA itself uses."""
    share = json.loads((WEIGHTS.parent.parent / "config" / "settings.json").read_text("utf-8"))["usual_absolute_share"]
    indices = json.loads(WEIGHTS.read_text("utf-8"))["indices"]
    return {i: round(indices[i]["usual_move"] * share * 100, 2) for i in SHOWN}


def record(main, stories):
    by_day = {}
    for story in filter(in_time, stories):
        by_day.setdefault(story["after"]["session"], []).append(story)
    days = []
    for name in sorted(by_day):
        rated = by_day[name]
        count = {}
        for story in rated:
            count[story["tarka"]["verdict"]] = count.get(story["tarka"]["verdict"], 0) + 1
        day = {"day": name, "count": count, **{i: main["sessions"][name][i]["change"] for i in SHOWN if i in main["sessions"][name]}}
        hits = [s for s in rated if s["tarka"]["verdict"] == "Matters"]
        # A day on which nothing was rated Matters has the size 0. A Matters without any size was rated before sizes were kept.
        if all("size" in s["tarka"] for s in hits):
            day["size"] = max((points(s) or 0 for s in hits), default=0)
        day["stories"] = [{"title": s["title"], "url": s["url"], "source": s["source"], **({"size": s["tarka"]["size"]} if "size" in s["tarka"] else {})}
                          for s in sorted(hits, key=lambda s: -(points(s) or 0))]
        days.append(day)
    for day in days[:-LISTED]:
        del day["stories"]
    return {"version": 1, "updated": main["updated"], "need": GROUP, "usual": usual(), "days": days[::-1], "compare": compare(days)}


def main(args=None):
    parser = argparse.ArgumentParser(description="Compare TARKA's ratings with what the indices did afterwards.")
    parser.add_argument("--site", required=True, help="folder with the finished page")
    site = Path(parser.parse_args(args).site)
    out = record(*saved(site))
    (site / RECORD).write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print(f"TARKA's record: {len(out['days'])} trading days;", "compared" if out["compare"] else "too few to compare")


if __name__ == "__main__":
    sys.exit(main())
