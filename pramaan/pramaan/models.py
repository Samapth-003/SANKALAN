"""Loads the small open models from disk and runs them with ONNX Runtime, on the CPU and without internet."""
import hashlib
import json
import os
import zipfile
from functools import lru_cache
from pathlib import Path

import numpy as np

_INSIDE = Path(__file__).resolve().parent / "files"  # after pip install; in the repository the folders are beside the package
ROOT = _INSIDE if _INSIDE.is_dir() else _INSIDE.parent.parent
FOLDER = ROOT / "models"


class ModelMissing(RuntimeError):
    pass


def _open(name):
    import onnxruntime
    from tokenizers import Tokenizer
    folder = Path(os.environ.get("PRAMAAN_MODELS") or FOLDER) / name  # the two large models may be kept elsewhere
    for file in ("model.onnx", "tokenizer.json"):
        if not (folder / file).is_file():
            raise ModelMissing(f"The model file {folder / file} is missing. Unzip the whole PRAMAAN package again, set PRAMAAN_MODELS to the folder that has nli and encoder, "
                               "or see documentation/TRAINING.md.")
    tokenizer = Tokenizer.from_file(str(folder / "tokenizer.json"))
    tokenizer.enable_truncation(256)
    tokenizer.enable_padding()
    options = onnxruntime.SessionOptions()
    options.log_severity_level = 3
    session = onnxruntime.InferenceSession(str(folder / "model.onnx"), options, providers=["CPUExecutionProvider"])
    return tokenizer, session, {i.name for i in session.get_inputs()}


def _run(model, texts, batch=16):
    """Run in batches of similar length, and return the outputs in the order of the texts."""
    tokenizer, session, names = model
    order = sorted(range(len(texts)), key=lambda i: len(texts[i][0]) + len(texts[i][1]) if isinstance(texts[i], tuple) else len(texts[i]))
    out = [None] * len(texts)
    for start in range(0, len(order), batch):
        part = order[start:start + batch]
        coded = tokenizer.encode_batch([texts[i] for i in part])
        inputs = {"input_ids": np.array([c.ids for c in coded], dtype=np.int64),
                  "attention_mask": np.array([c.attention_mask for c in coded], dtype=np.int64),
                  "token_type_ids": np.array([c.type_ids for c in coded], dtype=np.int64)}
        result = session.run(None, {k: v for k, v in inputs.items() if k in names})[0]
        for row, i in enumerate(part):
            if result.ndim == 3:  # token vectors: average those that are not padding
                mask = inputs["attention_mask"][row][:, None]
                vector = (result[row] * mask).sum(0) / mask.sum()
                out[i] = vector / np.linalg.norm(vector)
            else:
                out[i] = result[row]
    return np.array(out, dtype=np.float64)


@lru_cache(1)
def _nli():
    return _open("nli")


@lru_cache(1)
def _encoder():
    return _open("encoder")


def softmax(x):
    x = np.exp(x - x.max(-1, keepdims=True))
    return x / x.sum(-1, keepdims=True)


class Scores:
    """Remembers what the nli model answered for a pair of texts, so that the next run need not calculate it again.

    Only pairs that were asked for since the start are saved, so the file does not grow with old news.
    """
    def __init__(self, path):
        self.path, self.old, self.used = Path(path), {}, {}
        try:
            with np.load(self.path, allow_pickle=False) as saved:
                keys, values = saved["keys"], saved["values"]
            if values.shape == (len(keys), 3) and np.isfinite(values).all():
                self.old = {k.tobytes(): v for k, v in zip(keys, values)}
        except (OSError, ValueError, KeyError, EOFError, zipfile.BadZipFile):
            pass  # no file yet, or a damaged one: everything is calculated again

    @staticmethod
    def key(pair):
        return hashlib.sha256(json.dumps(pair).encode()).digest()[:16]

    def answer(self, pairs, calculate):
        keys = [self.key(p) for p in pairs]
        for k in keys:
            if k in self.old:
                self.used[k] = self.old[k]
        new = {k: p for k, p in zip(keys, pairs) if k not in self.used}
        if new:
            self.used.update(zip(new, calculate(list(new.values()))))
        return np.array([self.used[k] for k in keys])

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        part = self.path.with_name("part.npz")
        np.savez_compressed(part, keys=np.frombuffer(b"".join(self.used), dtype=np.uint8).reshape(-1, 16),
                            values=np.array(list(self.used.values())).reshape(-1, 3))
        os.replace(part, self.path)


scores = None  # a Scores object, when answers are to be remembered


def nli(pairs):
    """For (evidence, claim) pairs return scores in the order supports, neutral, contradicts."""
    if not pairs:
        return np.zeros((0, 3))
    calculate = lambda missing: _run(_nli(), missing)
    return scores.answer(pairs, calculate) if scores else calculate(pairs)


def embed(texts):
    return _run(_encoder(), list(texts), 32) if len(texts) else np.zeros((0, 384))


@lru_cache(8)
def trained(name):
    """The weights of a small model that PRAMAAN trained itself."""
    path = FOLDER / f"{name}.json"
    if not path.is_file():
        raise ModelMissing(f"The model file {path} is missing.")
    data = json.loads(path.read_text("utf-8"))
    data["weights"], data["bias"] = np.array(data["weights"]), np.array(data["bias"])
    data["mean"], data["scale"] = np.array(data["mean"]), np.array(data["scale"])
    return data


def predict(name, features):
    model = trained(name)
    x = (np.asarray(features) - model["mean"]) / model["scale"]
    return softmax((x @ model["weights"].T + model["bias"]) / model["temperature"])
