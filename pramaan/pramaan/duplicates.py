"""Exact and near-duplicate detection with SHA-256 and MinHash."""
import hashlib
import re

import numpy as np

_PRIME = (1 << 61) - 1
_HASHES = 128
_RNG = np.random.default_rng(20)
_A = [int(x) for x in _RNG.integers(1, 1 << 60, _HASHES)]
_B = [int(x) for x in _RNG.integers(0, 1 << 60, _HASHES)]


def normal(text):
    return " ".join(re.findall(r"\w+", text.lower()))


def content_hash(text):
    return hashlib.sha256(normal(text).encode()).hexdigest()


def shingles(text, size=3):
    words = normal(text).split()
    return {" ".join(words[i:i + size]) for i in range(max(1, len(words) - size + 1))}


def minhash(text):
    """A 128-number signature. The share of equal numbers estimates how much two texts overlap."""
    codes = [int.from_bytes(hashlib.blake2b(s.encode(), digest_size=7).digest()) for s in shingles(text)]
    return tuple(min((a * c + b) % _PRIME for c in codes) for a, b in zip(_A, _B))


def similarity(a, b):
    return sum(x == y for x, y in zip(a, b)) / _HASHES


def overlap(a, b):
    """Exact share of three-word runs that two texts have in common (Jaccard)."""
    x, y = shingles(a), shingles(b)
    return len(x & y) / len(x | y)


def contained(a, b):
    """How much of the shorter text also stands in the longer one. Finds copied passages."""
    x, y = shingles(a), shingles(b)
    return len(x & y) / min(len(x), len(y))
