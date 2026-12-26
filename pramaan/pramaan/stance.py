"""Decides whether one passage supports, contradicts or does not settle a claim.

The open NLI model gives three scores. A layer that PRAMAAN trained itself combines them with exact checks of
numbers, dates, names, negation and direction words.
"""
import re

import numpy as np

from . import models
from .claims import sentences, shared_names
from .duplicates import normal
from .numbers import compare_dates, compare_quantities

STANCES = ("supports", "neutral", "contradicts")
_NEGATION = re.compile(r"\b(?:not|no|never|none|nor|neither|without|denied|denies|deny|refused|rejected|fail(?:s|ed)?|\w+n[’']t)\b", re.I)
_UP = re.compile(r"\b(?:rise|rises|rose|risen|rising|gain\w*|grew|grow\w*|increas\w*|jump\w*|climb\w*|surg\w*|soar\w*|higher|up|rall\w*|"
                 r"rebound\w*|accelerat\w*|hik\w*|rais\w*|advanc\w*|more|over|above|at least)\b", re.I)
_DOWN = re.compile(r"\b(?:fall|falls|fell|fallen|falling|declin\w*|drop\w*|decreas\w*|slip\w*|slid\w*|lower\w*|down|plung\w*|tumbl\w*|"
                   r"slump\w*|cuts?|cutting|reduc\w*|slow\w*|eas\w*|shed|loss\w*|less|under|below|fewer|at most)\b", re.I)
# Word pairs that turn a statement around. The open model sometimes misses them.
_OPPOSITES = [(re.compile(rf"\b(?:{a})\w*", re.I), re.compile(rf"\b(?:{b})\w*", re.I)) for a, b in (
    ("appoint|join|hired", "resign|quit|step\\w* down|sacked|removed"), ("approv|clear(?:s|ed)|pass(?:es|ed)", "reject|veto|den(?:y|ied)|block"),
    ("buy|bought|acquir", "sell|sold|divest|exit"), ("launch|open(?:s|ed)|start", "cancel|shut|clos(?:es|ed|ure)|scrap|end(?:s|ed)"),
    ("profit", "loss"), ("premium", "discount"), ("upgrad", "downgrad"), ("beat", "miss"), ("extend", "end(?:s|ed)|terminat"))]
FEATURES = ["nli supports", "nli neutral", "nli contradicts", "numbers matched", "numbers differ", "numbers missing",
            "dates matched", "dates differ", "dates missing", "words shared", "names shared", "claim has names",
            "negation differs", "direction differs", "numbers differ x nli contradicts", "numbers missing x nli supports",
            "words shared x nli contradicts"]


def _direction(text):
    return bool(_UP.search(text)) - bool(_DOWN.search(text))


def _opposite(claim, evidence):
    """True when the claim uses one word of a pair and the evidence only the other."""
    for a, b in _OPPOSITES:
        for one, other in ((a, b), (b, a)):
            if one.search(claim) and not other.search(claim) and other.search(evidence) and not one.search(evidence):
                return True
    return False


def features(claim, evidence, logits):
    logp = np.log(models.softmax(np.asarray(logits, dtype=float)) + 1e-6)
    p = np.exp(logp)
    q, d = compare_quantities(claim, evidence), compare_dates(claim, evidence)
    words = set(re.findall(r"\w+", claim.lower()))
    share = len(words & set(re.findall(r"\w+", evidence.lower()))) / max(1, len(words))
    names = shared_names(claim, evidence)
    differs, missing = min(len(q["conflicts"]), 2), min(len(q["missing"]), 2)
    return [*logp, min(len(q["matched"]), 3), differs, missing,
            len(d["matched"]) > 0, len(d["conflicts"]) > 0, len(d["missing"]) > 0, share,
            0 if names is None else names, names is not None,
            bool(_NEGATION.search(claim)) != bool(_NEGATION.search(evidence)),
            _direction(claim) * _direction(evidence) < 0,
            differs * p[2], missing * p[0], share * p[2]]


SURE = 0.6        # confidence needed before a passage counts for or against a claim
CLOSE = 0.5        # a passage must be this close in meaning before it can contradict a claim
CLOSE_SUPPORT = 0.6  # and this close before it can confirm one: company filings that name a regulator are not about its plans
CLOSE_CONTRADICT = 0.6  # the same for a contradiction in which no figure differs: market reports share many words
HALF_SURE = 0.5    # what it must give when only a direction word or a "not" differs: "under scrutiny" is no fall
VERY_SURE = 0.9    # what the open model must give when no exact check points to a difference


def _guard(claim, unit, chance, raw, closeness):
    """Apply the exact rules to one model answer. They can only take a decision away, never add one."""
    stance, notes = STANCES[int(chance.argmax())], []
    q, d, names = compare_quantities(claim, unit), compare_dates(claim, unit), shared_names(claim, unit)
    differences = [f"The claim says {a}, this source says {b}" for a, b in q["conflicts"]]
    if stance == "neutral":
        return stance, notes
    if chance.max() < SURE:
        return "neutral", ["The model is not sure enough to count this"]
    if names is not None and names < 0.5:
        return "neutral", ["This source may be about someone or something else"]
    if stance == "supports":
        if closeness is not None and closeness < CLOSE_SUPPORT:
            return "neutral", ["This source seems to be about another subject"]
        if q["conflicts"] or q["missing"] or d["conflicts"]:
            return "neutral", differences + [f"This source does not state {m}" for m in q["missing"]]
        if _opposite(claim, unit):
            return "neutral", ["This source seems to state the opposite event, so it cannot confirm the claim"]
        return stance, notes
    if d["conflicts"] and not d["matched"] and not q["matched"]:
        return "neutral", ["This source is about another date, so it may be another event"]
    differs = q["conflicts"] or _direction(claim) * _direction(unit) < 0 or bool(_NEGATION.search(claim)) != bool(_NEGATION.search(unit)) or _opposite(claim, unit)
    if not differs and q["matched"] and not q["missing"]:
        return "neutral", ["This source gives the same figures, so it does not contradict the claim"]
    if not q["conflicts"] and raw[2] < HALF_SURE and not _opposite(claim, unit):
        return "neutral", ["The language model does not see a contradiction"]
    if closeness is not None and (closeness < (CLOSE if q["conflicts"] else CLOSE_CONTRADICT) or (not differs and raw[2] < VERY_SURE)):
        return "neutral", ["This source seems to be about a related but different event"]
    return stance, differences


def judge(claim, passages, closeness=None):
    """Return one (stance, confidence, notes) for each passage.

    Every sentence is compared on its own, and the passage as a whole, because the model was trained on single sentences.
    """
    units = [(i, u) for i, p in enumerate(passages) for u in dict.fromkeys([p, *sentences(p)[:6]])]
    if not units:
        return []
    logits = models.nli([(u, claim) for _, u in units])
    raw = models.softmax(logits)
    chances = models.predict("stance", [features(claim, u, l) for (_, u), l in zip(units, logits)])
    best = [None] * len(passages)
    wanted = normal(claim)
    for (i, unit), chance, r in zip(units, chances, raw):
        stance, notes = _guard(claim, unit, chance, r, closeness[i] if closeness is not None else None)
        sure = float(chance[STANCES.index(stance)])
        if normal(unit) == wanted:
            stance, sure, notes = "supports", 1.0, ["This source states the claim word for word"]
        # A sentence that confirms the claim outweighs another sentence that only seems to differ from it.
        rank = ({"supports": 2, "contradicts": 1, "neutral": 0}[stance], sure)
        if best[i] is None or rank > best[i][0]:
            best[i] = (rank, stance, sure, notes)
    return [b[1:] for b in best]
