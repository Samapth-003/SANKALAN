"""Installs every Python part alone in a fresh environment, imports it from an empty folder and runs its tests: python parts/test.py [NAME ...]

So a part that quietly needs another part, or a file outside its own folder, fails here.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PARTS = {  # folder: what to try after installing it alone
    "parts/extract/feed-reader": "from feed_reader import parse; assert parse(b'<rss><item><title>A</title><link>https://a.example</link></item></rss>')[0]['title'] == 'A'",
    "parts/extract/price-reader": "from price_reader import make; assert make('oil', 'x', '$', {'a': 2.0, 'b': 2.1}, '', '')['pct'] == 5",
    "parts/check/news-judge": "from news_judge import Judge; assert Judge().sort([dict(title='A', source='B', url='c', time='2026-12-31')])[0]['sort'] == 'unsure'",
    "parts/memory/story-store": "from story_store import Store; assert len(Store('s.json', zone='Asia/Kolkata').add([dict(url='a', title='b')])[0]) == 1",
    "parts/memory/smriti-ai": "from smriti import Smriti, NewMemory\nwith Smriti(':memory:') as s:\n p = s.space('a', agent='b'); p.remember(NewMemory(content='Rain in Pune')); assert p.search('Pune').hits",
    "drishti": "from drishti import Drishti; Drishti().close()",
    "pramaan": "from pramaan.numbers import find_quantities, compare_quantities; assert find_quantities('up 5%')[0].value == 5\nfrom pramaan import models, sources; models.trained('stance'); sources._known()",
    "tarka": "from tarka.judge import Tarka; from tarka.schemas import Story; assert Tarka().judge(Story(title='RBI cuts repo rate by 25 bps')).verdict == 'Matters'",
    "sentiment": "from india_sentiment import read; assert [r[0] for r in read([('Oil prices fall 3%', '', False), ('Shares plunge 12% after weak results', '', False)])] == ['positive', 'negative']",
}


def test(part):
    with tempfile.TemporaryDirectory() as folder:
        copy, empty, home = Path(folder, "copy"), Path(folder, "empty"), Path(folder, "env")
        shutil.copytree(ROOT / part, copy, ignore=shutil.ignore_patterns("__pycache__", "nli", "encoder")); empty.mkdir()
        venv.create(home, with_pip=True)
        python = str(home / ("Scripts/python.exe" if os.name == "nt" else "bin/python"))
        run = lambda *a, cwd: subprocess.run([python, *a], cwd=cwd, check=True)
        run("-m", "pip", "install", "--quiet", str(copy), cwd=empty)
        run("-c", PARTS[part], cwd=empty)
        if part.startswith("parts/") and not (copy / "src").exists():
            run("-m", "unittest", "-q", cwd=copy)
        elif part.endswith("smriti-ai"):      # the tests of the others run in tests.yml
            run("-m", "pip", "install", "--quiet", "pytest", "httpx", f"{copy}[models,server]", cwd=empty)
            run("-m", "pytest", "-q", cwd=copy)


if __name__ == "__main__":
    for part in [p for p in PARTS if not sys.argv[1:] or Path(p).name in sys.argv[1:]]:
        print(part, flush=True)
        test(part)
    print("Every part works on its own.")
