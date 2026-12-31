"""Embedding models are interchangeable. Anything with `name` and `embed` works."""

import os
from pathlib import Path
from typing import Any, Protocol

import numpy as np
import numpy.typing as npt

from .errors import ModelMissing

Matrix = npt.NDArray[np.float32]


class Embedder(Protocol):
    name: str  # stored with every vector; vectors of different models are never compared

    def embed(self, texts: list[str]) -> Matrix:
        """One row of length 1 for each text."""
        ...


class Reranker(Protocol):
    def score(self, query: str, texts: list[str]) -> list[float]:
        """How well each text answers the query. Higher is better; the scale does not matter to a caller."""
        ...


class _Onnx:
    """A model in ONNX format with its tokenizer, run on the CPU without internet."""

    def __init__(self, folder: str | Path) -> None:
        folder = Path(folder)
        for file in ("model.onnx", "tokenizer.json"):
            if not (folder / file).is_file():
                raise ModelMissing(f"{folder / file} is missing")
        try:
            import onnxruntime
            from tokenizers import Tokenizer
        except ImportError as error:
            raise ModelMissing(f'{error}. Install the model tools with: pip install "smriti-ai[models]"') from error
        self.name = folder.resolve().name
        self._tokenizer: Any = Tokenizer.from_file(str(folder / "tokenizer.json"))
        self._tokenizer.enable_truncation(256)
        self._tokenizer.enable_padding()
        options = onnxruntime.SessionOptions()
        options.log_severity_level = 3
        self._session: Any = onnxruntime.InferenceSession(str(folder / "model.onnx"), options, providers=["CPUExecutionProvider"])
        self._inputs = {i.name for i in self._session.get_inputs()}

    def _run(self, texts: list[Any]) -> tuple[Any, Any]:
        coded = self._tokenizer.encode_batch(texts)
        mask = np.array([c.attention_mask for c in coded], dtype=np.int64)
        feed = {
            "input_ids": np.array([c.ids for c in coded], dtype=np.int64),
            "attention_mask": mask,
            "token_type_ids": np.array([c.type_ids for c in coded], dtype=np.int64),
        }
        return self._session.run(None, {k: v for k, v in feed.items() if k in self._inputs})[0], mask[:, :, None]


class OnnxEmbedder(_Onnx):
    """Sentence vectors. Made for all-MiniLM-L6-v2."""

    def embed(self, texts: list[str]) -> Matrix:
        out: list[Any] = [None] * len(texts)
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))  # similar lengths together: less padding
        for start in range(0, len(order), 32):
            part = order[start : start + 32]
            tokens, mask = self._run([texts[i] for i in part])
            mean = (tokens * mask).sum(1) / mask.sum(1)
            for i, vector in zip(part, mean / np.linalg.norm(mean, axis=1, keepdims=True), strict=True):
                out[i] = vector
        return np.array(out, dtype=np.float32) if out else np.zeros((0, 0), dtype=np.float32)


class OnnxReranker(_Onnx):
    """Reads the question and a text together, which is slower and better than comparing vectors. Made for ms-marco-MiniLM-L-6-v2."""

    def score(self, query: str, texts: list[str]) -> list[float]:
        out = [0.0] * len(texts)
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
        for start in range(0, len(order), 16):
            part = order[start : start + 16]
            for i, row in zip(part, self._run([(query, texts[i]) for i in part])[0], strict=True):
                out[i] = float(row[0])
        return out


def _find[T: _Onnx](kind: type[T], setting: str, name: str) -> T | None:
    named = os.environ.get(setting)
    if named:
        return kind(named)  # a wrong setting should be heard, not passed over
    for folder in (Path("models") / name, Path(__file__).resolve().parents[2] / "models" / name):
        if (folder / "model.onnx").is_file():
            try:
                return kind(folder)
            except ModelMissing:  # the files are here but not the tools; a search then says what it had to do without
                return None
    return None


def find_embedder() -> Embedder | None:
    """The model in SMRITI_MODEL, or in models/ here or in the project folder. None: search by words only."""
    return _find(OnnxEmbedder, "SMRITI_MODEL", "all-MiniLM-L6-v2")


def find_reranker() -> Reranker | None:
    """The model in SMRITI_RERANKER, or in models/ here or in the project folder."""
    return _find(OnnxReranker, "SMRITI_RERANKER", "ms-marco-MiniLM-L-6-v2")
