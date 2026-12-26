"""Checks a headline about a listed company against the company's own stock exchange announcements.

An announcement is the original source, so it counts more than another website. It can only support a headline here. When it
says something else, it is usually about another matter: a company files many in a week.
"""
import re
from datetime import timedelta, timezone

import numpy as np

from . import models, stance
from .memory import utc
from .numbers import find_quantities

INDIA = timezone(timedelta(hours=5, minutes=30))
MONEY = {"INR", "USD", "EUR", "GBP", "JPY"}
SPECIFIC = 3        # a figure with this many digits, such as 1,380 or 17.16, is hardly ever the same by chance
NEAR, NEARER = 0.4, 0.6    # closeness in meaning that is needed beside such a figure, and beside a rounder one such as 800 crore


def _digits(quantity):
    number = re.search(r"\d[\d,]*(?:\.\d+)?", quantity.text)
    return len(number[0].replace(",", "").replace(".", "").strip("0")) if number else 0


def same_figure(headline, text, closeness):
    """The amount of money in the headline that the announcement also gives, or None.

    Headlines write 5,600 crore for 5,600.99 crore, so a difference below one unit of the last digit is allowed.
    """
    amounts = [q for q in find_quantities(text) if q.unit in MONEY]
    for q in sorted((q for q in find_quantities(headline) if q.unit in MONEY and q.value), key=_digits, reverse=True):
        if closeness >= (NEAR if _digits(q) >= SPECIFIC else NEARER) and any(a.unit == q.unit and abs(a.value - q.value) < 1.99 * q.tolerance for a in amounts):
            return q.text
    return None


def check(headline, announcements):
    """Return (what, announcement, figure) for the announcement that says most, or None.

    what is "confirms" when the announcement states the headline, and "figure" when it gives the same amount of money.
    announcements: those of the company in the headline, as {"company", "exchange", "text", "url", "published"}.
    """
    texts = [f"{a['company']}: {a['text']}" for a in announcements]
    if not texts:
        return None
    vectors = models.embed([headline, *texts])
    closeness = (vectors[1:] @ vectors[0]).tolist()
    best = None
    for i in np.argsort([-c for c in closeness], kind="stable")[:5]:
        figure = same_figure(headline, texts[i], closeness[i])
        side = stance.judge(headline, [texts[i]], [closeness[i]])[0][0]
        if side == "supports":
            return "confirms", announcements[i], figure
        if figure and not best:
            best = "figure", announcements[i], figure
    return best


def sentence(found):
    """The status and a plain sentence for the story window, from what check() returned."""
    what, a, figure = found
    day = utc(a["published"]).astimezone(INDIA)
    start = f"The company's own {a['exchange']} announcement of {day.day} {day:%B} "
    return ("Verified", start + "confirms it.") if what == "confirms" else ("Partially Verified", start + f"gives the same figure, {figure}.")
