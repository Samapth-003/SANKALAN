"""Trains PRAMAAN's own two small models and measures them on data that they never saw.

    python -m training.train stance
    python -m training.train claim_type

A new model is written to models/candidate. It only replaces the one in use with --approve.
"""
import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report, confusion_matrix
from sklearn.preprocessing import StandardScaler

from pramaan import models
from pramaan.stance import FEATURES, STANCES, features

from .data import ROOT, claim_type_rows, stance_rows


def _score(rows):
    logits = models.nli([(r["evidence"], r["claim"]) for r in rows])
    return logits, [features(r["claim"], r["evidence"], l) for r, l in zip(rows, logits)]


def stance_features(split, size, workers=2):
    """Model scores are kept in datasets/cache, because they take the longest."""
    rows = stance_rows(split, size)
    cache = ROOT / "datasets" / "cache" / f"nli-{split}-{size}-{(models.FOLDER / 'nli' / 'model.onnx').stat().st_size}.npy"
    if cache.is_file():
        logits = np.load(cache)
        x = [features(r["claim"], r["evidence"], l) for r, l in zip(rows, logits)]
    else:
        step = -(-len(rows) // workers)
        with ProcessPoolExecutor(workers) as pool:
            parts = list(pool.map(_score, [rows[i:i + step] for i in range(0, len(rows), step)]))
        logits, x = np.vstack([p[0] for p in parts]), sum((p[1] for p in parts), [])
        cache.parent.mkdir(parents=True, exist_ok=True)
        np.save(cache, logits)
    return np.array(x, dtype=float), np.array([r["label"] for r in rows]), logits


def calibration_error(p, y, bins=10):
    """How far the stated confidence is from how often it is right, on average."""
    top, right = p.max(1), p.argmax(1) == y
    which = np.minimum((top * bins).astype(int), bins - 1)
    return float(sum(abs(top[which == b].mean() - right[which == b].mean()) * (which == b).mean() for b in range(bins) if (which == b).any()))


def fit(x, y, x_cal, y_cal, balance=None):
    scaler = StandardScaler().fit(x)
    model = LogisticRegression(C=0.3, max_iter=3000, class_weight=balance).fit(scaler.transform(x), y)
    raw = scaler.transform(x_cal) @ model.coef_.T + model.intercept_
    loss = lambda t: -np.log(models.softmax(raw / t)[np.arange(len(y_cal)), y_cal] + 1e-12).mean()
    return {"weights": model.coef_, "bias": model.intercept_, "mean": scaler.mean_, "scale": scaler.scale_,
            "temperature": float(min(np.arange(0.4, 4, 0.02), key=loss))}


def apply(m, x):
    return models.softmax(((x - m["mean"]) / m["scale"] @ m["weights"].T + m["bias"]) / m["temperature"])


def report(p, y, names):
    r = classification_report(y, p.argmax(1), target_names=names, output_dict=True, zero_division=0)
    return {"accuracy": round(float((p.argmax(1) == y).mean()), 4), "macro_f1": round(r["macro avg"]["f1-score"], 4),
            "calibration_error": round(calibration_error(p, y), 4), "test_rows": len(y),
            "per_label": {n: {k: round(r[n][k], 3) for k in ("precision", "recall", "f1-score")} for n in names},
            "confusion": confusion_matrix(y, p.argmax(1)).tolist()}


def save(name, m, info, approve):
    target = models.FOLDER if approve else models.FOLDER / "candidate"
    target.mkdir(exist_ok=True)
    old = target / f"{name}.json"
    if approve and old.is_file():
        keep = models.FOLDER / "previous"
        keep.mkdir(exist_ok=True)
        old.replace(keep / f"{name}-{datetime.now():%Y%m%d%H%M%S}.json")
    data = {k: v.tolist() if hasattr(v, "tolist") else v for k, v in m.items()}
    old.write_text(json.dumps({**data, "trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), **info}), "utf-8")
    print("Saved", old)


def train_stance(approve):
    x, y, _ = stance_features("train", 4000)
    x_cal, y_cal, _ = stance_features("calibrate", 1000)
    x_test, y_test, raw = stance_features("test", 2000)
    m = fit(x, y, x_cal, y_cal)
    result = {"open model alone": report(models.softmax(raw), y_test, STANCES), "with PRAMAAN layer": report(apply(m, x_test), y_test, STANCES),
              "always the most common label": round(float(np.bincount(y_test).max() / len(y_test)), 4)}
    save("stance", m, {"inputs": FEATURES, "outputs": STANCES, "trained_on": "VitaminC dev, 4000 pairs", "test": result}, approve)
    return result


def train_claim_type(approve):
    rows = claim_type_rows()
    x = models.embed([r[0] for r in rows])
    y, part = np.array([r[1] for r in rows]), np.array([r[2] for r in rows])
    names = ["unimportant fact", "fact to check", "not a fact"]
    m = fit(x[part == "train"], y[part == "train"], x[part == "calibrate"], y[part == "calibrate"])
    p, t = apply(m, x[part == "test"]), y[part == "test"]
    binary = (p.argmax(1) == 2) == (t == 2)
    result = {"model": report(p, t, names), "fact or not a fact accuracy": round(float(binary.mean()), 4),
              "always the most common label": round(float(np.bincount(t).max() / len(t)), 4)}
    save("claim_type", m, {"outputs": names, "trained_on": "ClaimBuster (US election debates)", "test": result}, approve)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("model", choices=["stance", "claim_type"])
    parser.add_argument("--approve", action="store_true", help="use the new model; the old one is kept in models/previous")
    args = parser.parse_args()
    print(json.dumps((train_stance if args.model == "stance" else train_claim_type)(args.approve), indent=1))
