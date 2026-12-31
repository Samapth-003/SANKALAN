"""Reads the sentiment of a story: first the fixed rules for India, then the model for what no rule covers."""
import math
from functools import lru_cache
from pathlib import Path

try:
    from .india import rule    # installed with pip
except ImportError:
    from india import rule     # run from this folder

FOLDER = Path(__file__).resolve().parent / "model"
LABELS = ("negative", "neutral", "positive")
SURE = 0.7    # below this the model says "unsure" instead of guessing; chosen on practice items, see README.md


@lru_cache(1)
def _model():
    import onnxruntime
    from tokenizers import Tokenizer
    tokenizer = Tokenizer.from_file(str(FOLDER / "tokenizer.json"))
    tokenizer.enable_truncation(128)
    options = onnxruntime.SessionOptions()
    options.log_severity_level = 3
    return tokenizer, onnxruntime.InferenceSession(str(FOLDER / "model.onnx"), options, providers=["CPUExecutionProvider"])


def model(texts):
    """[(label, how sure from 0 to 1)] for each text.

    One text at a time: the model is stored in small whole numbers, and in a batch the other texts change its rounding,
    so the same headline could get another label at the next update."""
    import numpy as np
    if not texts: return []
    tokenizer, session = _model()
    out = []
    for c in map(tokenizer.encode, texts):
        row = session.run(None, {"input_ids": np.array([c.ids], dtype=np.int64), "attention_mask": np.array([c.attention_mask], dtype=np.int64)})[0][0].tolist()
        top = max(row); e = [math.exp(v - top) for v in row]
        out.append((LABELS[row.index(top)], round(1 / sum(e), 2)))
    return out


def read(items):
    """items: [(title, text, is it a company announcement?)]. Gives [(label, reason, words, how sure)], where a rule is fully sure.
    The label is positive, negative, neutral or unsure."""
    ruled = [rule(title, text, filing) for title, text, filing in items]
    open_ = [i for i, r in enumerate(ruled) if not r]
    read_ = iter(model([". ".join(filter(None, items[i][:2])) for i in open_]))
    return [(*r, 1.0) if r else (lambda m: (m[0] if m[1] >= SURE else "unsure", "", "", m[1]))(next(read_)) for r in ruled]
