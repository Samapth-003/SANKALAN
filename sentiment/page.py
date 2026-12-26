"""Writes the sentiment of each story and announcement into the page's own files.

    python page.py --data ../sankalan-2.1/site/data

Each item gets tone: [label (positive, negative, neutral or unsure), the rule that decided, the words it found, how sure the model was]. Items that the page does
not show get none. The page falls back to its word lists (site/tone.js) for an item without one.
"""
import argparse
import json
import os
from pathlib import Path

from reader import read

SHOWN = ("published", "unsure")


def add(items, filing):
    for x in items: x.pop("tone", None)                       # an earlier reading may be of other words
    items = [x for x in items if filing or x.get("sort") in SHOWN]
    texts = [(x.get("title") or "", x.get("text") or x.get("summary") or "", filing) for x in items]
    for x, (label, reason, words, sure) in zip(items, read(texts)): x["tone"] = [label, reason, " ".join(words.split())[:80], sure]
    return items


def save(path, data):
    """One item in a line, as sankalan-2.1/build/collect.py writes it, and never half a file."""
    line = lambda x: json.dumps(x, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    head = line({k: v for k, v in data.items() if k != "items"})[:-1]
    temporary = path.with_suffix(".tmp")
    temporary.write_text(head + (',' if len(head) > 1 else '') + '"items":[\n' + ",\n".join(map(line, data["items"])) + "\n]}", encoding="utf-8")
    os.replace(temporary, path)


def main():
    parser = argparse.ArgumentParser(description="Read the sentiment of the page's stories.")
    parser.add_argument("--data", required=True)
    folder = Path(parser.parse_args().data)
    files = [(folder / name, json.loads((folder / name).read_text(encoding="utf-8")), filing) for name, filing in (("news.json", False), ("company.json", True))]
    done = [add(data["items"], filing) for _, data, filing in files]      # both are read before anything is written
    for path, data, _ in files: save(path, data)
    for name, items in zip(("stories", "announcements"), done):
        print(len(items), name + ":", ", ".join(f"{sum(x['tone'][0] == k for x in items)} {k}" for k in ("positive", "negative", "neutral", "unsure")))


if __name__ == "__main__":
    main()
