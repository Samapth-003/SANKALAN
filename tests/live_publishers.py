"""Probe a bounded set of primary-source feeds in a throwaway database."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import os
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sankalan.catalog import sync
from sankalan.common import IST, now
from sankalan.db import initialize, session
from sankalan.extract import collect
from sankalan.news import Classifier, ingest


def probe():
    moment = now()
    if moment.astimezone(IST).weekday() >= 5:
        print("Weekend in India. Publisher polling is paused.")
        return
    initialize()
    sync()
    with session() as db:
        classifier = Classifier(db)
        jobs = db.rows("SELECT * FROM jobs WHERE kind IN ('rss','nse') AND role='primary' ORDER BY url")
    reached = 0
    with ThreadPoolExecutor(max_workers=4) as pool:
        tasks = {pool.submit(collect, job, moment): job for job in jobs}
        for future in as_completed(tasks):
            job = tasks[future]
            try:
                items = future.result()
            except Exception as error:
                print(f"{job['label']} | {job['url']} | unavailable ({type(error).__name__}: {str(error)[:128]})", flush=True)
                continue
            reached += 1
            with session() as db:
                counts = Counter(ingest(db, classifier, job, article, moment) for article in items)
            print(f"{job['label']} | {job['url']} | reached | {dict(counts)}", flush=True)
    with session() as db:
        stories = db.rows("SELECT COUNT(DISTINCT cluster) AS n FROM articles WHERE role='primary'")[0]["n"]
    print(f"Reached {reached}/{len(jobs)} primary feeds. Stored {stories} eligible distinct stories.", flush=True)
    if os.getenv("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
            print(f"stories={stories}", file=output)
    if not reached:
        raise RuntimeError("No primary RSS feed could be reached from this runner")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {
        "DATABASE_URL": "", "RENDER": "", "SQLITE_PATH": str(Path(folder)/"probe.sqlite3")
    }):
        probe()
