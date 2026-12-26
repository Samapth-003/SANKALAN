"""Reads the stories that SANKALAN 2.0 has collected, so that they can serve as evidence."""
import json
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

LIVE = "https://samapth-003.github.io/SANKALAN/state.json"
MOST = 30_000_000


def stories(place=LIVE):
    """place: the https address of a state.json file, or a file on this computer."""
    if urlsplit(place).scheme in ("http", "https"):
        if not place.startswith("https://"):
            raise ValueError("Only https addresses can be read")
        with urllib.request.urlopen(urllib.request.Request(place, headers={"User-Agent": "Mozilla/5.0 (compatible; PRAMAAN)"}), timeout=30) as reply:
            body = reply.read(MOST + 1)
        if len(body) > MOST:
            raise ValueError("The file is too large")
    else:
        body = Path(place).read_bytes()
    out = []
    for item in json.loads(body)["items"]:
        site = (urlsplit(item["source"]).hostname or item["source"]).removeprefix("www.")
        out.append({"title": item["title"], "text": item["summary"] or item["title"], "url": item["url"], "source": site, "published": item["published"]})
    return out
