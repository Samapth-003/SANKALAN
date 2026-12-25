"""Load index.html in Chrome and check that its script ran to the end.

    python tests/check_dashboard.py [path to index.html]
"""
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# What each part of the page shows once its script has run.
PARTS = {
    "news cards": 'class="news-card"',
    "time converter": "Converted from America/New_York",
    "sector heatmap": 'class="heat-tile"',
    "calendar": 'data-day="',
    "Source Manager": 'data-remove-source="',
}


def main():
    page = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "index.html").resolve()
    chrome = next(filter(None, map(shutil.which, ("google-chrome", "chromium", "chrome"))), None)
    if not chrome:
        sys.exit("Google Chrome was not found")
    shown = subprocess.run(
        [chrome, "--headless", "--no-sandbox", "--disable-gpu", "--virtual-time-budget=5000", "--dump-dom", page.as_uri()],
        capture_output=True, encoding="utf-8", timeout=60, check=True).stdout
    # The script's own source contains the same words, so only look outside it.
    shown = re.sub(r"<script\b.*?</script>", "", shown, flags=re.S | re.I)
    missing = [name for name, text in PARTS.items() if text not in shown]
    if missing:
        sys.exit("index.html did not load completely. Missing: " + ", ".join(missing))
    print("index.html loaded completely:", ", ".join(PARTS))


if __name__ == "__main__":
    main()
