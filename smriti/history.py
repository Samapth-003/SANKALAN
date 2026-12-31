"""Remember every story with how NIFTY, Bank Nifty and SENSEX moved afterwards (SMRITI).

    python history.py --news ../news --site ../site --previous https://name.github.io/repository/ --backup backup

Runs after the page has been written and adds one file to it, api/story-history.json. There is no database:
the earlier history comes from the page that is online, or from the backup copy when the page has none.
README.md explains every field. Only Python's standard library is needed.
"""
import argparse
import csv
import gzip
import io
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

INDIA = timezone(timedelta(hours=5, minutes=30))
OPEN, CLOSE = "09:15", "15:30"
VERSION = 1
FILE = "api/story-history.json"
MONTH = "api/story-history-{}.json.gz"  # the finished stories of a month
RECENT = 21  # days that a story stays in FILE. Its five sessions are over by then, also after a missed one was filled in
WEIGHTS = Path(__file__).resolve().parent.parent / "tarka" / "models" / "market.json"
INDICES = ("NIFTY", "BANKNIFTY", "SENSEX")
NSE_NAMES = {"Nifty 50": "NIFTY", "Nifty Bank": "BANKNIFTY"}
NSE_FILE = "https://nsearchives.nseindia.com/content/indices/ind_close_all_{:%d%m%Y}.csv"
LOOK_BACK = 10  # days in which a session that was missed can still be filled in
# Publishers whose terms forbid automatic reading. Sam had them removed on 26 December 2026, also from the history.
REMOVED = re.compile(r"https?://([^/]+\.)?(businesstoday\.in|tradebrains\.in|thehindu\.com|thehindubusinessline\.com)(/|$)", re.I)
KEPT = ("published", "fake", "unsure")  # what readers see. Off-topic stories and repeats are left out


class Unavailable(Exception):
    """The address could not be read now. This says nothing about whether the file exists."""


def download(address, tries=1, packed=False):
    """The text at an address, or None when the website answers that there is no such file."""
    for attempt in range(tries):
        try:
            request = urllib.request.Request(address, headers={"User-Agent": "Sankalan/2.0"})
            with urllib.request.urlopen(request, timeout=10) as reply:
                body = reply.read()
                return (gzip.decompress(body) if packed else body).decode("utf-8-sig")
        except (OSError, ValueError, EOFError) as error:  # URLError and timeouts are kinds of OSError
            if isinstance(error, urllib.error.HTTPError) and error.code == 404:
                return None
            if attempt + 1 == tries:
                raise Unavailable(f"{address}: {error}") from error
            time.sleep(3)


# ---- The history that exists already ----

def read_history(text):
    """A saved history. Raises ValueError for anything else, so that a damaged copy is never built upon."""
    history = json.loads(text)
    if not isinstance(history, dict) or history.get("version") != VERSION:
        raise ValueError(f"This is not a story history of version {VERSION}")
    return history


def earlier(previous, backup, get=download):
    """The page's history joined with the backup, so that nothing is lost when the last page was written without it."""
    online = unreadable = None
    if previous:
        try:
            text = get(previous.rstrip("/") + "/" + FILE, 3)
            online = read_history(text) if text else None
        except (Unavailable, ValueError) as error:
            unreadable = error
    kept = read_history(backup.read_text("utf-8")) if backup and backup.exists() else None
    if unreadable and not kept:
        # Starting again here would replace the online history with an almost empty one
        raise RuntimeError(f"The earlier history could not be read, so nothing was written. {unreadable}")
    history = {"version": VERSION, "sessions": {}, "closed": [], "stories": []}
    for copy in filter(None, (kept, online)):  # the page is newer, so it comes last
        history["sessions"].update(copy["sessions"])
        history["closed"] = sorted({*history["closed"], *copy["closed"]})
        if copy.get("months"):
            history["months"] = sorted({*history.get("months", []), *copy["months"]})
        history["stories"] = list({s["url"]: s for s in history["stories"] + copy["stories"]
                                   if not REMOVED.match(s["url"])}.values())
    return history


# ---- Stories ----

def add_stories(history, view):
    """Add the stories on the page. What was known at first is never changed later; only empty ratings are filled in."""
    now = view["last_refresh"]["at"]
    known = {story["url"]: story for story in history["stories"]}
    added = 0
    for item in view["items"]:
        if item["status"] not in KEPT:
            continue
        story = known.get(item["url"])
        if not story:
            story = known[item["url"]] = {
                "url": item["url"], "title": item["title"], "source": item["source_name"],
                "published": item["published"], "found": item["found"], "status": item["status"]}
            history["stories"].append(story)
            added += 1
        for system, text in (("tarka", item.get("tarkaVerdict")), ("pramaan", (item.get("pramaan") or "").split(".")[0])):
            if text and system not in story:
                story[system] = {"verdict": text, "at": now}
                if system == "tarka" and item.get("tarkaSize"):
                    story[system]["size"] = item["tarkaSize"]  # such as "about 56 NIFTY points"
    history["stories"].sort(key=lambda story: (story["found"], story["url"]))
    return added


# ---- Trading sessions ----

def read_nse(text, day):
    """Closing level and change in percent of NIFTY and Bank Nifty from NSE's daily index file, or None."""
    out = {}
    for row in csv.DictReader(io.StringIO(text)):
        index = NSE_NAMES.get((row.get("Index Name") or "").strip())
        if not index or (row.get("Index Date") or "").strip() != f"{day:%d-%m-%Y}":
            continue
        try:
            close, points = float(row["Closing Index Value"]), float(row["Points Change"])
        except (KeyError, TypeError, ValueError):
            continue
        if 0 < close < float("inf") and abs(points) < close / 2:
            out[index] = {"close": close, "change": round(points / (close - points) * 100, 3)}
    return out if len(out) == len(NSE_NAMES) else None


def estimate(heatmap, market):
    """Each index's change calculated from its companies' changes, for when no official value is available."""
    changes = {c["symbol"]: c["change"] for c in heatmap["companies"] if isinstance(c.get("change"), (int, float))}
    out = {}
    for index in INDICES:
        weights = market["indices"][index]["weights"]
        found = {symbol: weight for symbol, weight in weights.items() if symbol in changes}
        if sum(found.values()) >= 0.97 * sum(weights.values()):
            change = sum(weight * changes[symbol] for symbol, weight in found.items()) / sum(found.values())
            out[index] = {"change": round(change, 3), "estimate": True}
    return out


def resting(heatmap, now):
    """The step before this one notes in the heatmap when it last asked the NSE, at most every 30 minutes. This step asks in the same runs."""
    asked = (heatmap or {}).get("asked")
    return bool(asked) and now - datetime.fromisoformat(asked) > timedelta(minutes=10)


def add_sessions(history, heatmap, market, now, get=download):
    """Add the sessions since the last run. An official value replaces an estimate, never the other way round."""
    today = now.astimezone(INDIA).date()
    first = today - timedelta(days=LOOK_BACK)
    sessions = history["sessions"]
    if heatmap and first.isoformat() <= heatmap["date"] <= today.isoformat():
        session = sessions.setdefault(heatmap["date"], {})
        for index, value in estimate(heatmap, market).items():
            if session.get(index, value).get("estimate"):
                session[index] = value
    without = os.environ.get("SANKALAN_NSE", "on").strip().lower() == "off"  # the switch in sankalan-2.1/nse.txt
    for offset in range(0 if without or resting(heatmap, now) else LOOK_BACK + 1):
        day = first + timedelta(days=offset)
        name = day.isoformat()
        if "close" in sessions.get(name, {}).get("NIFTY", {}) or name in history["closed"]:
            continue
        if day == today and f"{now.astimezone(INDIA):%H:%M}" < CLOSE:
            continue
        try:
            text = get(NSE_FILE.format(day))
        except Unavailable as error:
            print("NSE's index file could not be read now:", error)
            break  # the other days would fail in the same way
        if text is None:
            # The exchange was closed. Wait two days before believing it, because a file can come late. If no
            # file was ever read, the address may be wrong, and then a missing file says nothing.
            works = any("close" in value for session in sessions.values() for value in session.values())
            if works and name not in sessions and (today - day).days > 2:
                history["closed"].append(name)
        elif values := read_nse(text, day):
            sessions.setdefault(name, {}).update(values)
        else:
            print("NSE's index file for", name, "was not in the expected form")
    history["closed"].sort()
    history["sessions"] = {day: sessions[day] for day in sorted(sessions) if sessions[day]}


# ---- What happened after each story ----

def unaccounted(start, end, sessions, closed):
    """Weekdays between two dates of which it is not known whether the exchange was open."""
    days = (start + timedelta(days=n) for n in range(1, (end - start).days))
    return [d.isoformat() for d in days if d.weekday() < 5 and d.isoformat() not in sessions and d.isoformat() not in closed]


def moves(days, sessions):
    """Each index's change over these sessions together, in percent."""
    out = {}
    for index in INDICES:
        total = 1.0
        for day in days:
            if index not in sessions[day]:
                break
            total *= 1 + sessions[day][index]["change"] / 100
        else:
            out[index] = round((total - 1) * 100, 3)
    return out


def add_moves(history):
    """Work out the moves again for every story, so that a session that was filled in late is counted."""
    sessions, closed = history["sessions"], set(history["closed"])
    days = sorted(sessions)
    done = 0
    for story in history["stories"]:
        story.pop("after", None)
        found = datetime.fromisoformat(story["found"]).astimezone(INDIA)
        day, clock = found.date(), f"{found:%H:%M}"
        # The first session that closed after SANKALAN found the story. Nothing earlier can be "afterwards".
        start = day if clock < CLOSE else day + timedelta(days=1)
        following = [d for d in days if d >= start.isoformat()][:5]
        if not following:
            continue
        story["after"] = {"session": following[0], "next": moves(following[:1], sessions)}
        if following[0] == day.isoformat() and clock >= OPEN:
            story["after"]["during"] = True
        if len(following) == 5:
            story["after"]["five"] = moves(following, sessions)
        if gap := unaccounted(start - timedelta(days=1), date.fromisoformat(following[-1]), sessions, closed):
            story["after"]["unaccounted"] = gap
        done += 1
    return done


# ---- Finished months ----

def put_away(history, site, previous, backup, now, get=download):
    """Move finished stories out of the main file into one packed file for each month, and carry the earlier months along.

    Without this the main file would grow by about 0.1 MB a day. Every update reads it, so that would slow the updates and
    use up the free traffic of the website. Raises Unavailable when a month cannot be read, so that none is ever lost.
    """
    limit = (now.astimezone(INDIA).date() - timedelta(days=RECENT)).isoformat()
    month = lambda story: datetime.fromisoformat(story["found"]).astimezone(INDIA).strftime("%Y-%m")
    done = [s for s in history["stories"] if datetime.fromisoformat(s["found"]).astimezone(INDIA).date().isoformat() < limit]
    changed, files = {month(s) for s in done}, {}
    settled = min(changed | {(date.fromisoformat(limit) - timedelta(days=7)).strftime("%Y-%m")})
    for name in sorted({*history.get("months", []), *changed}):
        copy = backup.with_name(Path(MONTH.format(name)).name) if backup else None
        if copy and copy.exists() and name < settled:  # nothing in it can change any more
            files[name] = (copy.read_bytes(), None)
            continue
        stories, found = {}, False
        if copy and copy.exists():
            try:
                stories = {s["url"]: s for s in read_history(gzip.decompress(copy.read_bytes()).decode("utf-8"))["stories"]}
                found = True
            except (OSError, ValueError, EOFError):
                print("The copy of", name, "is damaged")
        # The copy is saved once a day, so the page can have more
        if name in history.get("months", []) and previous:
            text = get(previous.rstrip("/") + "/" + MONTH.format(name), 3, True)
            if text:
                stories.update({s["url"]: s for s in read_history(text)["stories"]})
                found = True
        if name in history.get("months", []) and not found:
            raise Unavailable(f"The stories of {name} are neither on the page nor in the copy")
        for story in done:
            if month(story) == name:
                stories.setdefault(story["url"], story)
        text = json.dumps({"version": VERSION, "stories": sorted(stories.values(), key=lambda s: (s["found"], s["url"]))},
                          ensure_ascii=False, separators=(",", ":"))
        files[name] = (gzip.compress(text.encode("utf-8"), mtime=0), copy)
    for name, (body, copy) in files.items():  # only now, when every month is complete
        for path in filter(None, (site / MONTH.format(name), copy)):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(body)
    if files:
        history["months"] = sorted(files)
        away = {s["url"] for s in done}
        history["stories"] = [s for s in history["stories"] if s["url"] not in away]
    return len(done)


def main(args=None, get=download, now=None):
    parser = argparse.ArgumentParser(description="Remember each story with how the indices moved afterwards.")
    parser.add_argument("--news", required=True, help="folder with view.json")
    parser.add_argument("--site", required=True, help="folder with the finished page")
    parser.add_argument("--previous", default="", help="address of the page that is online now")
    parser.add_argument("--backup", default="", help="folder for a second copy")
    args = parser.parse_args(args)
    site, now = Path(args.site), now or datetime.now(timezone.utc)
    backup = Path(args.backup) / "story-history.json" if args.backup else None

    history = earlier(args.previous, backup, get)
    added = add_stories(history, json.loads((Path(args.news) / "view.json").read_text("utf-8")))
    heatmap = site / "api" / "heatmap" / "nifty500"
    market = json.loads(WEIGHTS.read_text("utf-8"))
    add_sessions(history, json.loads(heatmap.read_text("utf-8")) if heatmap.exists() else None, market, now, get)
    done = add_moves(history)
    put_away(history, site, args.previous, backup, now, get)
    history["updated"] = now.isoformat(timespec="seconds")

    text = json.dumps(history, ensure_ascii=False, separators=(",", ":"))
    for path in filter(None, (site / FILE, backup)):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, "utf-8")
    print(f"{len(history['stories'])} stories remembered, {added} of them new; {done} have a session afterwards;",
          f"{len(history['sessions'])} sessions, the last on {max(history['sessions'], default='none')}")


if __name__ == "__main__":
    sys.exit(main())
