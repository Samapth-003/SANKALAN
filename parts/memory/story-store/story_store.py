"""Keeps collected stories in one small file: new ones are added, changed ones marked, old ones deleted by a rule. Needs only Python.

    from story_store import Store
    store = Store("stories.json", days=3, zone="Asia/Kolkata")
    new, updated = store.add(stories)       # each story: a dict with an id or a url
    print(len(store.items))
"""
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo


class Store:
    def __init__(self, path, days=3, zone="UTC", fields=("title", "text")):
        """days: a story is deleted at midnight, this many days after its own day began. With 3, Monday's goes when Thursday begins.
        fields: a story counts as updated when one of these changes."""
        self.path, self.days, self.zone, self.fields = Path(path), days, ZoneInfo(zone), fields
        data = json.loads(self.path.read_text("utf-8")) if self.path.exists() else {}   # a damaged file raises, so that it is never overwritten by an empty one
        self.items, self.gone = data.get("items", []), data.get("gone", {})

    def _moment(self, text):
        t = datetime.fromisoformat(text)
        return t if t.tzinfo else t.replace(tzinfo=self.zone)

    def expires(self, story):
        """The publication time counts, but never a time after the story was first seen."""
        seen = self._moment(story["seen"])
        day = min(self._moment(story["time"]), seen) if story.get("time") else seen
        return datetime.combine(day.astimezone(self.zone).date() + timedelta(days=self.days), datetime.min.time(), self.zone)

    def add(self, stories, now=None):
        """Adds stories, deletes old ones and saves. Returns (new, updated)."""
        now = now or datetime.now(timezone.utc)
        stamp = now.astimezone(self.zone).isoformat(timespec="seconds")
        known, new, updated = {x["id"]: x for x in self.items}, [], []
        for story in stories:
            story = dict(story, id=story.get("id") or story["url"])
            old = known.get(story["id"])
            if not old:
                story["seen"] = stamp
                if story["id"] in self.gone or self.expires(story) <= now:
                    continue
                new.append(story)
            elif any(old.get(f) != story.get(f) for f in self.fields):
                story |= {"seen": old["seen"], "updated": stamp}
                updated.append(story)
            else:
                continue
            known[story["id"]] = story
        self.items = [x for x in known.values() if self.expires(x) > now]
        kept = {x["id"] for x in self.items}
        # A source without publication times can send a deleted story again, so the ids of those are remembered for 30 days.
        limit = (now - timedelta(days=30)).date().isoformat()
        self.gone = {k: v for k, v in self.gone.items() if v > limit} | {k: now.date().isoformat() for k, x in known.items() if k not in kept and not x.get("time")}
        self.save()
        alive = lambda l: [x for x in l if x["id"] in kept]
        return alive(new), alive(updated)

    def save(self):
        """Through a second file, so that a reader never finds half of it."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        part = self.path.with_name(self.path.name + ".tmp")
        part.write_text(json.dumps({"items": self.items, "gone": self.gone}, ensure_ascii=False, allow_nan=False, indent=1), "utf-8")
        os.replace(part, self.path)
