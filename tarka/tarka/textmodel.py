"""The small trained model: how likely is a company's share to make an unusually large move in the next session?

It is a logistic regression over words, kinds of event and the number of stories. It runs in plain Python, and each
answer can be taken apart into the words that raised or lowered it.
"""

import json
import math
import re
from collections import Counter
from pathlib import Path

WORD = re.compile(r"\b\w\w+\b")


def terms(text: str) -> Counter:
    """Single words and pairs, the same way as scikit-learn's TfidfVectorizer(ngram_range=(1, 2))."""
    words = WORD.findall(text.lower())
    return Counter(words + [f"{a} {b}" for a, b in zip(words, words[1:])])


class ReactionModel:
    def __init__(self, path: Path):
        data = json.loads(path.read_text(encoding="utf-8"))
        self.version = data["version"]
        self.words: dict[str, list[float]] = data["words"]  # term -> [idf, weight]
        self.features: dict[str, float] = data["features"]
        self.intercept: float = data["intercept"]
        self.usual: float = data["usual_probability"]
        self.size: list[float] = data["size_line"]  # variance = a + b * probability

    def predict(self, titles: list[str], features: dict[str, float]) -> dict:
        counts = {t: n for t, n in terms(" . ".join(titles)).items() if t in self.words}
        raw = {t: (1 + math.log(n)) * self.words[t][0] for t, n in counts.items()}
        norm = math.sqrt(sum(v * v for v in raw.values())) or 1.0
        parts = {t: v / norm * self.words[t][1] for t, v in raw.items()}
        parts |= {f"[{k}]": v * self.features[k] for k, v in features.items() if v and k in self.features}
        p = 1 / (1 + math.exp(-(self.intercept + sum(parts.values()))))
        a, b = self.size
        reasons = sorted(parts.items(), key=lambda kv: -abs(kv[1]))[:5]
        return {
            "probability": p,
            "usual": self.usual,
            "variance": max(0.05, a + b * p),  # 1 is a normal session of this share
            "reasons": [[t, round(v, 3)] for t, v in reasons if abs(v) >= 0.02],
        }
