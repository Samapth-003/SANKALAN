"""Loads the small open models from disk and runs them with ONNX Runtime, on the CPU and without internet."""
import json
from functools import lru_cache
from pathlib import Path

import numpy as np

FOLDER = Path(__file__).resolve().parent.parent / "models"


class ModelMissing(RuntimeError):
    pass


def _open(name):
    import onnxruntime
    from tokenizers import Tokenizer
    folder = FOLDER / name
    for file in ("model.onnx", "tokenizer.json"):
        if not (folder / file).is_file():
            raise ModelMissing(f"The model file {folder / file} is missing. Unzip the whole PRAMAAN package again, "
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


def nli(pairs):
    """For (evidence, claim) pairs return scores in the order supports, neutral, contradicts."""
    return _run(_nli(), pairs) if pairs else np.zeros((0, 3))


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
