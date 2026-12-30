"""Read the websites once and write the page as plain files, for free hosting without a server.

    python3 publish.py --out site --previous https://name.github.io/repository/

The earlier stories come from the page that is already online, so nothing else has to be stored.
"""
import argparse
import json
import os
import shutil
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

from sankalan.extract import SUMMARY_LENGTH, plain
from sankalan.server import App, clean_settings
from sankalan.store import Store

HERE = Path(__file__).resolve().parent


def earlier(address):
    """The stories saved by the last run. None only when nothing is online yet."""
    try:
        with urllib.request.urlopen(address.rstrip("/") + "/state.json", timeout=30) as reply:
            return json.load(reply)
    except urllib.error.HTTPError as err:
        if err.code == 404:
            return None
        raise


def written_summaries(path):
    """What DRISHTI wrote for official notices that come without a summary. The page works without it."""
    try:
        found = json.loads(Path(path).read_text("utf-8"))
        return {str(url): plain(str(text), SUMMARY_LENGTH + 1) for url, text in found.items()}
    except (OSError, ValueError, AttributeError) as err:
        print(f"No summaries from DRISHTI: {err}")
        return {}


def publish(out, settings, state, edit_url="", summaries=None):
    """Collect the news, write the site and return the view that it shows."""
    with tempfile.TemporaryDirectory() as folder:
        store = Store(folder + "/news.db", settings)
        try:
            if state:
                store.load(state["items"])
                store.set("last_refresh", state["last_refresh"])
                store.forget_sources_except([s["id"] for s in settings["sources"]])
            app = App(store)
            app.refresh()
            store.add_summaries(summaries or {})
            view = app.view()
            state = {"items": store.items(), "last_refresh": view["last_refresh"]}
        finally:
            store.db.close()  # Windows cannot delete a file that is still open
    if all(r["error"] for r in view["last_refresh"]["sources"].values()):
        raise RuntimeError("No website could be read, so the page was left as it is")
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    for name in ("style.css", "app.js", "font.woff2", "font-LICENSE.txt"):
        shutil.copy(HERE / "web" / name, out / name)
    shutil.copy(HERE / "web" / "static.js", out / "static.js")
    page = (HERE / "web" / "index.html").read_text("utf-8")
    page = page.replace('<script src="app.js">', '<script src="static.js"></script>\n<script src="app.js">')
    (out / "index.html").write_text(page, "utf-8")
    view.update(refreshing=False, edit_url=edit_url)
    (out / "view.json").write_text(json.dumps(view), "utf-8")
    (out / "state.json").write_text(json.dumps(state), "utf-8")
    return view


def main():
    parser = argparse.ArgumentParser(description="Write SANKALAN 2.0 as plain files.")
    parser.add_argument("--out", default="site", help="folder for the page")
    parser.add_argument("--previous", default="", help="address of the page that is online now")
    parser.add_argument("--edit-url", default="", help="where the team can change defaults.json")
    parser.add_argument("--summaries", default="", help="file that DRISHTI wrote, see drishti/src/drishti/sankalan.py")
    args = parser.parse_args()
    settings = {**clean_settings(json.loads((HERE / "defaults.json").read_text("utf-8"))), "refresh_minutes": 60}
    if os.environ.get("SANKALAN_NSE", "on").strip().lower() == "off":  # the switch in sankalan-2.1/nse.txt
        settings["sources"] = [s for s in settings["sources"] if "nseindia" not in s["url"]]
    state = earlier(args.previous) if args.previous else None
    view = publish(args.out, settings, state, args.edit_url,
                   written_summaries(args.summaries) if args.summaries else None)
    for source in settings["sources"]:
        report = view["last_refresh"]["sources"][source["id"]]
        print(f"{source['name']}: {report['error'] or str(report['count']) + ' read'}")
    print(f"{sum(i['status'] == 'published' for i in view['items'])} of {len(view['items'])} stories published")


if __name__ == "__main__":
    sys.exit(main())
