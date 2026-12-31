"""Makes the downloads of all parts in the folder dist: python parts/build.py

A zip for each part, and for the page parts also a .tgz for npm. .github/workflows/parts.yml puts them on GitHub's Releases page.
Only files that are committed go in.
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WHOLE = ("drishti", "pramaan", "tarka", "sentiment", "smriti", "weekly")     # parts that the live page runs from their own folder


def folders():
    return [ROOT / f for f in WHOLE] + sorted(p.parent for p in (ROOT / "parts").glob("*/*/README.md"))


def build(out):
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    for folder in folders():
        where = folder.relative_to(ROOT).as_posix()
        subprocess.run(["git", "archive", "--format=zip", f"--prefix={folder.name}/", "-o", str(out / f"{folder.name}.zip"), f"HEAD:{where}"], cwd=ROOT, check=True)
        if (folder / "package.json").exists():
            npm = shutil.which("npm") or sys.exit("npm is not installed")
            made = json.loads(subprocess.run([npm, "pack", "--json", "--pack-destination", str(out)], cwd=folder, check=True, capture_output=True, text=True).stdout)[0]["filename"]
            (out / made).rename(out / f"{folder.name}.tgz")     # a name without the version, so that the address stays the same


if __name__ == "__main__":
    build(ROOT / "dist")
    for file in sorted((ROOT / "dist").iterdir()):
        print(f"{file.stat().st_size / 1000:>10,.0f} KB  {file.name}")
