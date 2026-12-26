"""Finds the passages that bear on a claim, by keywords (BM25) and by meaning (vectors) together."""
import math
import re
from collections import Counter

import numpy as np

from . import models

_STOP = set("a an and are as at be been by for from has have in into is it its of on or said says that the their this to was were will with".split())


def words(text):
    return [re.sub(r"(?<=\w{3})(?:ing|ed|es|s)$", "", w) for w in re.findall(r"[\w&]+", text.lower()) if w not in _STOP]


class Index:
    def __init__(self, rows, matrix):
        self.rows, self.matrix = rows, matrix
        self.bags = [Counter(words(r["text"])) for r in rows]
        self.lengths = np.array([sum(b.values()) for b in self.bags] or [1.0])
        self.found_in = Counter(w for b in self.bags for w in b)

    def keyword_scores(self, query, k=1.5, b=0.75):
        scores, average = np.zeros(len(self.rows)), max(1.0, self.lengths.mean())
        for w in set(words(query)):
            if n := self.found_in.get(w):
                weight = math.log(1 + (len(self.rows) - n + 0.5) / (n + 0.5))
                for i, bag in enumerate(self.bags):
                    if f := bag.get(w):
                        scores[i] += weight * f * (k + 1) / (f + k * (1 - b + b * self.lengths[i] / average))
        return scores

    def search(self, query, limit=12, least=0.45, how="both"):
        """Return [(row, closeness in meaning)], best first. Both rankings are joined by reciprocal rank fusion."""
        if not self.rows:
            return []
        meaning = self.matrix @ models.embed([query])[0]
        keyword = self.keyword_scores(query)
        joined = np.zeros(len(self.rows))
        for scores in ([meaning] if how == "meaning" else [keyword] if how == "keyword" else [meaning, keyword]):
            joined[np.argsort(-scores, kind="stable")] += 1 / (60 + np.arange(len(self.rows)))
        best = [i for i in np.argsort(-joined, kind="stable") if meaning[i] >= least][:limit]
        return [(self.rows[i], float(meaning[i])) for i in best]
