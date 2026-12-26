"""The test on news from January 2025 to March 2026, which nothing in training/ has used.

    python -m evaluation.evaluate DATA_FOLDER

The first run (results_first_run.json) showed that TARKA put the wrong companies first: it counted only the part of a
move above normal, which made most stories about the largest companies look like nothing. The same fault shows on 2024, where
the calculation was then changed. So question 2 is no longer a first look at this period. The other three are.

It answers four questions:
1. When TARKA says that a company's share may move unusually, does it?
2. Do the company stories that it puts first move NIFTY more than those that simpler ways of choosing put first?
3. Does NIFTY move more after market-wide news that TARKA rates higher?
4. Can the headlines tell up from down? (TARKA does not claim it. This is the reason.)
"""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score

from tarka.estimate import Estimator
from tarka.story import ROOT
from training.prepare import load
from training.train import FLAGS, company_days, topic_shares, usual

START = "2025-01-01"
RNG = np.random.default_rng(11)


def interval(days: np.ndarray, score, times: int = 500) -> list[float]:
    """95% interval. Whole sessions are drawn again, because the stories of one day are not independent."""
    groups = {d: np.flatnonzero(days == d) for d in np.unique(days)}
    keys = list(groups)
    got = []
    for _ in range(times):
        rows = np.concatenate([groups[keys[i]] for i in RNG.integers(0, len(keys), len(keys))])
        try:
            got.append(score(rows))
        except ValueError:
            continue
    return [round(float(x), 3) for x in np.nanpercentile(got, [2.5, 97.5])]


def reactions(test: pd.DataFrame, model) -> tuple[dict, np.ndarray, np.ndarray]:
    answers = [
        model.predict(row["text"].split(" . "), {k: row[k] for k in FLAGS} | {"stories": row["stories"]})
        for row in test[["text", "stories", *FLAGS]].to_dict("records")
    ]
    p = np.array([a["probability"] for a in answers])
    variance = np.array([a["variance"] for a in answers])
    y, days = test.big.to_numpy(), test.session.to_numpy()
    fifths = pd.qcut(p, 5, labels=False)
    out = {
        "company_days": len(test), "sessions": int(test.session.nunique()), "share_with_big_move": round(float(y.mean()), 3),
        "auc": round(roc_auc_score(y, p), 3), "auc_95": interval(days, lambda r: roc_auc_score(y[r], p[r])),
        "auc_number_of_stories_only": round(roc_auc_score(y, test.stories), 3),
        "auc_is_it_about_results_only": round(roc_auc_score(y, test.results), 3),
        "average_precision": round(average_precision_score(y, p), 3),
        "fifths_from_lowest": [{"said": round(float(p[fifths == f].mean()), 3), "happened": round(float(y[fifths == f].mean()), 3)} for f in range(5)],
    }
    return out, p, variance


def ranking(test: pd.DataFrame, variance: np.ndarray, folder: Path) -> dict:
    published = pd.read_csv(folder / "w20.csv", parse_dates=["DATE"]).set_index("DATE").rename(columns={"BAJAJAUTO": "BAJAJ-AUTO", "TATAMOTORS": "TMPV"}) / 100
    t = test.assign(variance=variance)
    # The last weights published before that day. The free series ends in August 2025, so later days use that month.
    at = published.index.searchsorted(t.date, side="right") - 1
    t["weight"] = [published[c].iat[i] if c in published else 0.0 for c, i in zip(t.companies, at)]
    t = t[t.weight > 0]
    t["real"] = (t.weight * t.move).abs() * 1e4
    t["tarka"] = t.weight * t.usual * np.sqrt(t.variance)
    t["size_only"] = t.weight * t.usual
    t["count"] = t.stories + t.weight * 1e-6
    t = t[t.groupby("session").companies.transform("size") >= 6]
    n = t.session.nunique()
    per_day = pd.DataFrame({
        "tarka": t.sort_values("tarka", ascending=False).groupby("session").head(3).groupby("session").real.mean(),
        "company size": t.sort_values("size_only", ascending=False).groupby("session").head(3).groupby("session").real.mean(),
        "most stories": t.sort_values("count", ascending=False).groupby("session").head(3).groupby("session").real.mean(),
        "by chance": t.groupby("session").real.mean(),
        "best possible": t.sort_values("real", ascending=False).groupby("session").head(3).groupby("session").real.mean(),
    })
    gain = (per_day["tarka"] - per_day["company size"]).to_numpy()
    draws = [gain[RNG.integers(0, n, n)].mean() for _ in range(2000)]
    return {
        "sessions": int(n), "what": "mean size of the later effect on NIFTY of the three companies put first, in hundredths of a percent",
        **{k: round(float(v), 2) for k, v in per_day.mean().items()},
        "tarka_minus_company_size_95": [round(float(x), 2) for x in np.percentile(draws, [2.5, 97.5])],
    }


def whole_market(news: pd.DataFrame, close: pd.DataFrame, change: pd.DataFrame, numbers: Estimator) -> dict:
    shares = topic_shares(news[news.date >= START])
    z2 = ((change["NIFTY"] / usual(change)["NIFTY"]) ** 2).clip(upper=16).to_numpy()
    normal = change["NIFTY"].ewm(halflife=20).std().to_numpy() * np.sqrt(252) * 100
    rows = []
    for day, row in shares.iterrows():
        if day + 1 < len(z2):
            extra = max(numbers.kind(k, "NIFTY")["extra"] for k in row.index[row > 0]) if (row > 0).any() else 0.0
            rows.append((day, extra, z2[day + 1], close["INDIA VIX"].iloc[day] / normal[day]))
    d = pd.DataFrame(rows, columns=["day", "extra", "z2", "vix"])
    high = d.extra >= d.extra.median()
    big = (d.z2 > 1.3**2).astype(int)
    draw = [(lambda s: s.z2[s.extra >= d.extra.median()].mean() / s.z2[s.extra < d.extra.median()].mean())(d.iloc[RNG.integers(0, len(d), len(d))]) for _ in range(2000)]
    return {
        "sessions": len(d), "variance_after_higher_rated_days_against_lower": round(float(d.z2[high].mean() / d.z2[~high].mean()), 2),
        "variance_ratio_95": [round(float(x), 2) for x in np.percentile(draw, [2.5, 97.5])],
        "auc_tarka": round(roc_auc_score(big, d.extra), 3), "auc_tarka_95": interval(d.day.to_numpy(), lambda r: roc_auc_score(big.to_numpy()[r], d.extra.to_numpy()[r])),
        "auc_india_vix": round(roc_auc_score(big, d.vix), 3),
    }


def direction(days: pd.DataFrame, news: pd.DataFrame, close: pd.DataFrame, change: pd.DataFrame) -> dict:
    whole = news[news.date >= "2020-01-01"].groupby("session").title.agg(" . ".join).reset_index(name="text")
    whole = whole[whole.session + 1 < len(close)]
    whole["move"] = change["NIFTY"].to_numpy()[whole.session + 1]
    whole["date"], whole["next_date"] = close.index[whole.session], close.index[whole.session + 1]
    out = {}
    for name, d in (("company", days), ("NIFTY", whole)):
        train, test = d[(d.date >= "2020-01-01") & (d.next_date < START)], d[d.date >= START]
        vector = TfidfVectorizer(min_df=20, ngram_range=(1, 2), sublinear_tf=True)
        model = LogisticRegression(alpha=3.3, max_iter=1000).fit(vector.fit_transform(train.text), train.move > 0)
        p, y = model.predict_proba(vector.transform(test.text))[:, 1], (test.move > 0).to_numpy()
        out[name] = {"cases": len(test), "right": round(float(((p > 0.5) == y).mean()), 3), "always_saying_the_most_common": round(float(max(y.mean(), 1 - y.mean())), 3), "auc": round(roc_auc_score(y, p), 3)}
    return out


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    news, close, change = load(folder)
    numbers = Estimator()
    days = company_days(news, close, change)
    test = days[days.date >= START].reset_index(drop=True)
    first, _, variance = reactions(test, numbers.model)
    results = {
        "period": f"{test.date.min():%Y-%m-%d} to {test.next_date.max():%Y-%m-%d}", "reaction_model": numbers.model.version,
        "1_unusual_moves": first, "2_ranking": ranking(test, variance, folder),
        "3_whole_market": whole_market(news, close, change, numbers), "4_up_or_down": direction(days, news, close, change),
    }
    (ROOT / "evaluation" / "results.json").write_text(json.dumps(results, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(results, indent=1))
