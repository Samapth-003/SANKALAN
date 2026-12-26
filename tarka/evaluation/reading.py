"""Does TARKA see whether a headline is about something that can reach the indices?

120 headlines of 2025 and 2026 were drawn at random, 50 of them from those that name an index member or market-wide news. Claude
labelled them from the headline alone, before seeing TARKA's answers. They are not Sam's labels. The texts belong to the
publishers and are not in this package: datasets/reading_labels.json holds a fingerprint and a label for each.

    python -m evaluation.reading DATA_FOLDER
"""

import hashlib
import json
import sys
from pathlib import Path

import pandas as pd

from tarka.judge import Tarka
from tarka.rules import RULES
from tarka.schemas import Story, Verdict
from tarka.story import ROOT


def fingerprint(title: str) -> str:
    return hashlib.sha256(title.encode()).hexdigest()[:16]


LEFT_OUT = {r.name for r in RULES if r.ceiling is Verdict.NO}


def measure(titles: dict[str, str], by_size: bool) -> tuple[dict, list]:
    """by_size: also count a story as left out when the company is too small to matter, which the labels do not ask."""
    labels = json.loads((ROOT / "datasets" / "reading_labels.json").read_text(encoding="utf-8"))["labels"]
    tarka, wrong = Tarka(), []
    count = {"found": 0, "missed": 0, "false_alarm": 0, "rightly_left_out": 0}
    for key, reaches in labels.items():
        j = tarka.judge(Story(title=titles[key]))
        said = j.verdict is not Verdict.NO if by_size else not LEFT_OUT & set(j.rules)
        name = ("found" if said else "missed") if reaches else ("false_alarm" if said else "rightly_left_out")
        count[name] += 1
        if said != reaches:
            wrong.append((name, titles[key]))
    precision = count["found"] / (count["found"] + count["false_alarm"])
    recall = count["found"] / (count["found"] + count["missed"])
    right = (count["found"] + count["rightly_left_out"]) / len(labels)
    return {"headlines": len(labels), "right": round(right, 3), "precision": round(precision, 3), "recall": round(recall, 3), **count}, wrong


if __name__ == "__main__":
    d = pd.read_parquet(Path(sys.argv[1]) / "read.pq", columns=["title"])
    titles = {fingerprint(t): t for t in d.title}
    result, wrong = measure(titles, by_size=False)
    result = {"subject_only": result, "with_size": measure(titles, by_size=True)[0]}
    (ROOT / "evaluation" / "reading.json").write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=1))
    for name, title in wrong:
        print(name, "|", title)
