import re
from collections.abc import Iterator
from datetime import UTC, datetime

import numpy as np
import pytest

from smriti import NewMemory, Smriti, Source


class WordVectors:
    """A deterministic stand-in for a model: each word adds one fixed direction."""

    name = "words"

    def embed(self, texts: list[str]) -> np.ndarray:
        out = np.zeros((len(texts), 256), dtype=np.float32)
        for row, text in enumerate(texts):
            for word in re.findall(r"\w+", text.lower()):
                out[row, sum(map(ord, word)) * 31 % 256] += 1
            out[row] /= np.linalg.norm(out[row]) or 1
        return out


@pytest.fixture
def smriti(tmp_path) -> Iterator[Smriti]:
    with Smriti(tmp_path / "memory.db", embedder=WordVectors(), timezone="Asia/Kolkata") as s:
        yield s


@pytest.fixture
def space(smriti):
    return smriti.space("sankalan", agent="reader")


def when(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(hour=6, tzinfo=UTC)


def story(text: str, day: str, source: str = "bseindia.com", **fields) -> NewMemory:
    return NewMemory(content=text, source=Source(name=source, published_at=when(day)), observed_at=when(day), **fields)
