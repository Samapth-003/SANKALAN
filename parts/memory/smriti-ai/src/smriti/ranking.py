"""How candidates are ordered. The weights were chosen on the development data in benchmarks/, see BENCHMARKS.md."""

import math
import re
from dataclasses import dataclass
from datetime import date

from .models import Memory, Signals, Verification
from .text import Span, fold

_STOP = frozenset(
    [
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "been",
        "but",
        "by",
        "did",
        "do",
        "does",
        "for",
        "from",
        "had",
        "has",
        "have",
        "how",
        "i",
        "if",
        "in",
        "is",
        "it",
        "its",
        "me",
        "my",
        "of",
        "on",
        "or",
        "our",
        "s",
        "she",
        "so",
        "that",
        "the",
        "their",
        "them",
        "they",
        "this",
        "to",
        "us",
        "was",
        "we",
        "were",
        "what",
        "when",
        "where",
        "which",
        "who",
        "whom",
        "why",
        "will",
        "with",
        "would",
        "you",
        "your",
        "he",
        "his",
        "her",
    ]
)
_EVIDENCE = {
    Verification.VERIFIED: 1.0,
    Verification.PARTIAL: 0.75,
    Verification.UNVERIFIED: 0.5,
    Verification.CONFLICTING: 0.4,
    Verification.OUTDATED: 0.25,
    Verification.CONTRADICTED: 0.0,
}

READ = 30  # hits that the reranking model reads


@dataclass(frozen=True)
class Weights:
    semantic: float = 1.0
    keyword: float = 0.1
    coverage: float = 1.0
    temporal: float = 0.4
    importance: float = 0.05
    evidence: float = 0.3  # chosen, not calibrated: the development data has no checked claims
    reading: float = 0.4  # for each point of the reranking model

    def score(self, s: Signals) -> float:
        return (
            self.semantic * s.semantic
            + self.keyword * s.keyword
            + self.coverage * s.coverage
            + self.temporal * s.temporal
            + self.importance * s.importance
            + self.evidence * s.evidence
            + (self.reading * max(0.0, s.reading + 11) if s.reading is not None else 0.0)  # its scale starts near -11
        )


def query_words(query: str) -> list[str]:
    words = [w for w in re.findall(r"\w+", fold(query)) if w not in _STOP]
    return list(dict.fromkeys(words)) or re.findall(r"\w+", fold(query))


def match_expression(words: list[str]) -> str:
    """For the word index. Every word is quoted, so nothing in a question can act as an operator."""
    return " OR ".join(f'"{w}"' for w in words[:64])


def coverage(words: list[str], content: str) -> float:
    """The share of the question's words that the memory has. The first five letters stand for the word."""
    if not words:
        return 0.0
    have = {w[:5] for w in re.findall(r"\w+", fold(content))}
    return sum(w[:5] in have for w in words) / len(words)


def temporal(memory_day: date, wanted: Span | None, intent: str, today: date) -> float:
    """1 inside the days asked for, falling with the distance. For 'now' questions newer is better; else no opinion."""
    if wanted and intent != "current":
        if wanted.start <= memory_day <= wanted.end:
            return 1.0
        gap = (wanted.start - memory_day).days if memory_day < wanted.start else (memory_day - wanted.end).days
        return math.exp(-gap / 30)
    if intent == "current":
        return math.exp(-max(0, (today - memory_day).days) / 90)
    return 0.0


def evidence(memory: Memory) -> float:
    return _EVIDENCE[memory.verification]


def fuse_ranks(*orders: list[int], constant: int = 60) -> dict[int, float]:
    """Reciprocal rank fusion: only the places count, not the scores."""
    score: dict[int, float] = {}
    for order in orders:
        for place, row in enumerate(order, 1):
            score[row] = score.get(row, 0.0) + 1 / (constant + place)
    return score


def wilson(succeeded: int, tried: int) -> float:
    """The success rate that is supported with 95% confidence. One success of one try gives 0.21, not 1."""
    if not tried:
        return 0.0
    z, rate = 1.96, succeeded / tried
    middle = rate + z * z / (2 * tried)
    spread = z * math.sqrt(rate * (1 - rate) / tried + z * z / (4 * tried * tried))
    return (middle - spread) / (1 + z * z / tried)
