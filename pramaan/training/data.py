"""Reads the labelled datasets. Where they come from, versions and licences: datasets/DATASETS.json."""
import hashlib
import json
import random
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REGISTER = ROOT / "datasets" / "DATASETS.json"
LABELS = {"SUPPORTS": 0, "NOT ENOUGH INFO": 1, "REFUTES": 2}


def download():
    """Fetch the datasets at their fixed versions and check that every file is the one that was used."""
    for data in json.loads(REGISTER.read_text("utf-8"))["datasets"]:
        for file in data["files"]:
            path = ROOT / "datasets" / "raw" / file["name"]
            if not path.is_file():
                path.parent.mkdir(parents=True, exist_ok=True)
                print("Downloading", file["name"])
                urllib.request.urlretrieve(file["url"], path)
            if hashlib.sha256(path.read_bytes()).hexdigest() != file["sha256"]:
                raise SystemExit(f"{path} is not the version that was used. Delete it and try again.")


def _group(key, parts):
    return int(hashlib.sha256(key.encode()).hexdigest(), 16) % parts


def stance_rows(split, size):
    """split: train and calibrate come from VitaminC dev, on separate Wikipedia pages. test is VitaminC test.

    The open NLI model has seen VitaminC's own train part, so that part is not used here.
    """
    name = "vc_test.jsonl" if split == "test" else "vc_dev.jsonl"
    rows = [json.loads(line) for line in (ROOT / "datasets" / "raw" / name).open(encoding="utf-8")]
    if split != "test":
        rows = [r for r in rows if (_group(r["page"], 5) == 0) == (split == "calibrate")]
    seen, clean = set(), []
    for r in rows:
        key = (r["claim"], r["evidence"])
        if r["label"] in LABELS and key not in seen:
            seen.add(key)
            clean.append({"claim": r["claim"], "evidence": r["evidence"], "label": LABELS[r["label"]], "page": r["page"]})
    random.Random(7).shuffle(clean)
    return clean[:size]


def claim_type_rows():
    """ClaimBuster sentences as (text, label, part): 0 unimportant fact, 1 fact worth checking, 2 not a fact."""
    import pandas
    data = pandas.read_parquet(ROOT / "datasets" / "raw" / "claimbuster.parquet").drop_duplicates("text")
    rows = []
    for text, label in zip(data["text"], data["checkworthiness"]):
        part = _group(text.lower().strip(), 10)
        rows.append((text, int(label), "test" if part < 2 else "calibrate" if part == 2 else "train"))
    return rows
