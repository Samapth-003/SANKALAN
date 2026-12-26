"""Reads the sentiment of a story: first the fixed rules for India, then the model for what no rule covers."""
import math
from functools import lru_cache
from pathlib import Path

from india import rule

FOLDER = Path(__file__).resolve().parent / "model"
LABELS = ("negative", "neutral", "positive")


@lru_cache(1)
def _model():
    import onnxruntime
    from tokenizers import Tokenizer
    tokenizer = Tokenizer.from_file(str(FOLDER / "tokenizer.json"))
    tokenizer.enable_truncation(128)
    tokenizer.enable_padding()
    options = onnxruntime.SessionOptions()
    options.log_severity_level = 3
    return tokenizer, onnxruntime.InferenceSession(str(FOLDER / "model.onnx"), options, providers=["CPUExecutionProvider"])


def model(texts, batch=16):
    """[(label, how sure from 0 to 1)] for each text."""
    import numpy as np
    if not texts: return []
    tokenizer, session = _model()
    order, out = sorted(range(len(texts)), key=lambda i: len(texts[i])), [None] * len(texts)
    for start in range(0, len(order), batch):
        part = order[start:start + batch]
        coded = tokenizer.encode_batch([texts[i] for i in part])
        rows = session.run(None, {"input_ids": np.array([c.ids for c in coded], dtype=np.int64), "attention_mask": np.array([c.attention_mask for c in coded], dtype=np.int64),
                                  "token_type_ids": np.array([c.type_ids for c in coded], dtype=np.int64)})[0]
        for i, row in zip(part, rows.tolist()):
            top = max(row); e = [math.exp(v - top) for v in row]
            out[i] = LABELS[row.index(top)], round(1 / sum(e), 2)
    return out


def read(items):
    """items: [(title, text, is it a company announcement?)]. Gives [(label, reason, words, how sure)], where a rule is fully sure."""
    ruled = [rule(title, text, filing) for title, text, filing in items]
    open_ = [i for i, r in enumerate(ruled) if not r]
    read_ = iter(model([". ".join(filter(None, items[i][:2])) for i in open_]))
    return [(*r, 1.0) if r else (lambda m: (m[0], "", "", m[1]))(next(read_)) for r in ruled]
