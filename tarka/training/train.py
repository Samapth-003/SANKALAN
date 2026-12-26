"""Fit everything that TARKA knows from data, and write it to models/.

    python -m training.train DATA_FOLDER

1. Index weights: how many points of an index one rupee of each member's price is worth.
2. Impact rates: how much larger than normal the index moved after each kind of news, 2020 to 2024.
3. Reaction model: words that came before unusually large moves of a company's share. Fitted on 2020 to 2023; its
   settings and scale are chosen on 2024. Data from 2025 on is not used here at all.
"""

import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import nnls
from scipy.sparse import csr_matrix, hstack
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score

from tarka.story import COMPANY_EVENTS, MARKET_EVENTS, ROOT
from training.prepare import load

BIG = 1.5  # an unusually large move: more than 1.5 times the share's usual daily move
FLAGS = [*COMPANY_EVENTS, "report", "surprise", "hedged"]
NIFTY50 = """ADANIENT ADANIPORTS APOLLOHOSP ASIANPAINT AXISBANK BAJAJ-AUTO BAJAJFINSV BAJFINANCE BEL BHARTIARTL CIPLA COALINDIA
DRREDDY EICHERMOT ETERNAL GRASIM HCLTECH HDFCBANK HDFCLIFE HINDALCO HINDUNILVR ICICIBANK INDIGO INFY ITC JIOFIN JSWSTEEL
KOTAKBANK LT M&M MARUTI MAXHEALTH NESTLEIND NTPC ONGC POWERGRID RELIANCE SBILIFE SBIN SHRIRAMFIN SUNPHARMA TATACONSUM TATASTEEL
TCS TECHM TITAN TMPV TRENT ULTRACEMCO WIPRO""".split()  # up to 29 September 2026; then BSE replaced WIPRO
BANKS = """HDFCBANK ICICIBANK SBIN KOTAKBANK AXISBANK FEDERALBNK INDUSINDBK AUBANK IDFCFIRSTB BANKBARODA PNB CANBK UNIONBANK
YESBANK""".split()
SENSEX = """ADANIPORTS ASIANPAINT AXISBANK BAJFINANCE BAJAJFINSV BEL BHARTIARTL ETERNAL HCLTECH HDFCBANK HINDUNILVR ICICIBANK INDIGO
INFY ITC KOTAKBANK LT M&M MARUTI NTPC POWERGRID RELIANCE SBIN SUNPHARMA TCS TATASTEEL TECHM TITAN SHRIRAMFIN
ULTRACEMCO""".split()  # from 21 December 2026, when SHRIRAMFIN replaced TRENT


def usual(change: pd.DataFrame) -> pd.DataFrame:
    """The usual daily move before each day: recent days count more (half-life 20 sessions). The day itself is not in it."""
    return change.ewm(halflife=20, min_periods=20).std().shift(1)


def points_per_rupee(close: pd.DataFrame, index: str, members: list[str], start: str, end: str) -> tuple[pd.Series, float]:
    """An index is a fixed number of each share until its next review, so its changes give those numbers exactly."""
    d = close.loc[start:end, [*members, index]].dropna().diff().dropna()
    scale = close[members].loc[:end].iloc[-1]
    solved, _ = nnls((d[members] / scale).to_numpy(), d[index].to_numpy())
    units = pd.Series(solved, index=members) / scale
    error = ((d[members] @ units - d[index]) / close[index].loc[d.index]).std()
    return units, float(error * 1e4)


def weights(close: pd.DataFrame) -> dict:
    last = close.index[-1]
    price = close.iloc[-1]
    out = {}
    units, error = points_per_rupee(close, "NIFTY", NIFTY50, "2025-10-29", "2026-09-29")
    review = close.loc["2026-09-29"]
    review_weights = (units * review[NIFTY50] / review["NIFTY"]).to_dict()
    units = units.drop("WIPRO")
    after = close.loc["2026-09-30":, [*units.index, "BSE", "NIFTY"]].dropna().diff().dropna()
    rest = after[units.index] @ units
    # After the review: all others keep their proportions (one scale), and BSE joins.
    (scale, bse), _ = nnls(np.column_stack([rest, after["BSE"]]), after["NIFTY"].to_numpy())
    units = pd.concat([units * scale, pd.Series({"BSE": bse})])
    after_error = ((after[units.index] @ units - after["NIFTY"]) / close["NIFTY"].loc[after.index]).std() * 1e4
    nifty = units * price[units.index] / price["NIFTY"]
    out["NIFTY"] = {"weights": nifty, "tracking_error_bp": round(float(after_error), 2), "tracking_error_before_review_bp": round(error, 2)}
    units, error = points_per_rupee(close, "BANKNIFTY", BANKS, "2026-09-30", str(last.date()))
    earlier, before = points_per_rupee(close, "BANKNIFTY", BANKS, "2026-04-01", "2026-09-29")
    out["BANKNIFTY"] = {"weights": units * price[BANKS] / price["BANKNIFTY"], "tracking_error_bp": round(error, 2), "tracking_error_before_review_bp": round(before, 2)}
    # SENSEX and NIFTY both weigh by free-float market value, so NIFTY's proportions are used for the 30 members.
    share = nifty[SENSEX] / nifty[SENSEX].sum()
    change = np.log(close.loc["2026-04-01":"2026-08-10", [*SENSEX, "SENSEX"]]).diff().dropna()
    error = ((np.exp(change[SENSEX]) - 1) @ share - (np.exp(change["SENSEX"]) - 1)).std() * 1e4
    out["SENSEX"] = {"weights": share, "tracking_error_bp": round(float(error), 2)}
    out["_nifty_at_29_sep_2026"] = {k: round(v, 5) for k, v in review_weights.items()}
    return out


def market(close: pd.DataFrame, change: pd.DataFrame) -> dict:
    fitted = weights(close)
    normal = change.ewm(halflife=20, min_periods=20).std().iloc[-1]
    alone = change.sub(change["NIFTY"], axis=0).ewm(halflife=20, min_periods=20).std().iloc[-1]
    members = sorted({s for i in ("NIFTY", "BANKNIFTY", "SENSEX") for s in fitted[i]["weights"].index})
    level = {i: float(close[i].dropna().iloc[-1]) for i in ("NIFTY", "BANKNIFTY", "SENSEX")}
    sensex_ratio = float((close["SENSEX"] / close["NIFTY"]).dropna().iloc[-1])
    level["SENSEX"] = level["NIFTY"] * sensex_ratio  # the free SENSEX series ends earlier than the others
    return {
        "as_of": str(close.index[-1].date()),
        "indices": {
            i: {
                "level": round(level[i], 2),
                "usual_move": round(float(normal["NIFTY" if i == "SENSEX" else i]), 6),
                "weights": {k: round(float(v), 5) for k, v in fitted[i]["weights"].sort_values(ascending=False).items() if v > 0},
                "tracking_error_bp": fitted[i]["tracking_error_bp"],
            }
            for i in ("NIFTY", "BANKNIFTY", "SENSEX")
        },
        "own_move": {s: round(float(alone[s]), 6) for s in members},
        "checked": {"nifty_weights_at_29_sep_2026": fitted["_nifty_at_29_sep_2026"]},
        "notes": "usual_move: the usual change in one session. own_move: the same for a share, without the part that it shares with NIFTY.",
    }


def topic_shares(news: pd.DataFrame) -> pd.DataFrame:
    """For each session, how much of the market-wide news was about each kind."""
    m = news[(news.form == "event") & (news.companies.str.len() == 0)].explode("market_events").dropna(subset=["market_events"])
    n = m.groupby(["session", "market_events"]).size().unstack(fill_value=0)
    return n.div(n.sum(axis=1), axis=0)


def impact_rates(news: pd.DataFrame, close: pd.DataFrame, change: pd.DataFrame, start: str, end: str) -> dict:
    """Extra variance of the index around news of each kind, as a share of normal, with its uncertainty."""
    news = news[(news.date >= start) & (news.date <= end)]
    prior = json.loads((ROOT / "config" / "market_events.json").read_text(encoding="utf-8"))
    shares = topic_shares(news)
    rng = np.random.default_rng(7)
    period = (close.index >= start) & (close.index <= end)
    out = {}
    for index in ("NIFTY", "BANKNIFTY"):
        z2 = ((change[index] / usual(change)[index]) ** 2).clip(upper=16).to_numpy()
        base = np.nanmean(z2[period])
        spread = float(np.nanstd(z2[period]) / base)
        for kind in MARKET_EVENTS:
            row = out.setdefault(kind, {})
            share = shares[kind] if kind in shares else pd.Series(dtype=float)
            known = prior["kinds"][kind]
            expected, sure = known["expected_extra"], prior["how_sure"]
            days = np.array([d for d in share[share > 0].index if d + 1 < len(z2)], dtype=int)
            if len(days) < 8:
                row[index] = {"days": len(days), "measured": None, "error": None, "extra": expected}
                continue
            # The date has no time of day. Only for events with a fixed date is the same session counted too, because for
            # the others a large move is itself a reason for more such news.
            series = [z2[days + 1], z2[days]] if known["scheduled"] else [z2[days + 1]]
            best = series[int(np.argmax([np.nanmean(s) for s in series]))]
            measured = float(np.nanmean(best) / base - 1)
            again = [np.nanmean(rng.choice(best, len(best))) / base - 1 for _ in range(500)]
            # Large moves are rare, so a small sample without one looks too certain. The spread of all days is the least error.
            error = max(float(np.std(again)), spread / len(best) ** 0.5)
            # Bayes' rule for two normal distributions: the assumption and the measurement, each by its certainty.
            trust = (1 / error**2) / (1 / error**2 + 1 / sure**2)
            row[index] = {
                "days": len(days), "measured": round(measured, 4), "error": round(error, 4),
                "extra": round(max(0.0, trust * measured + (1 - trust) * expected), 4),
            }
    return out


def company_days(news: pd.DataFrame, close: pd.DataFrame, change: pd.DataFrame) -> pd.DataFrame:
    """One row for each company and session with news: the headlines, and the size of the share's own move in the next session."""
    own = change.sub(change["NIFTY"], axis=0)
    size = usual(own)
    c = news[news.companies.str.len().between(1, 2) & ~news.form.isin(["tips", "routine_filing"])].explode("companies")
    c = c[c.companies.isin(close.columns)].copy()
    for k in COMPANY_EVENTS:
        c[k] = c.company_events.map(lambda found, k=k: float(k in found))
    c["report"] = (c.form == "market_report").astype(float)
    c["surprise"], c["hedged"] = c.surprise.astype(float), c.hedged.astype(float)
    g = c.groupby(["session", "companies"])
    u = g[FLAGS].max()
    u["stories"] = np.log1p(g.size())
    u["text"] = g.title.agg(" . ".join)
    u = u.reset_index()
    u = u[u.session + 1 < len(close)]
    column = {s: i for i, s in enumerate(own.columns)}
    rows, cols = u.session.to_numpy() + 1, u.companies.map(column).to_numpy()
    u["move"] = own.to_numpy()[rows, cols]
    u["usual"] = size.to_numpy()[rows, cols]
    u["z"] = u.move / u.usual
    u["next_date"] = close.index[rows]
    u["date"] = close.index[u.session]
    u = u[np.isfinite(u.z)]
    u["big"] = (u.z.abs() > BIG).astype(int)
    return u


def reaction_model(days: pd.DataFrame) -> tuple[dict, dict]:
    columns = [*FLAGS, "stories"]
    # next_date, so that no row of one part uses a price of the next part
    train = days[(days.date >= "2020-01-01") & (days.next_date < "2024-01-01")]
    choose = days[(days.date >= "2024-01-01") & (days.next_date < "2025-01-01")]
    tried, best = [], None
    for alpha in (30, 10, 3.3, 1):
        vector = TfidfVectorizer(min_df=20, ngram_range=(1, 2), sublinear_tf=True)
        x = hstack([vector.fit_transform(train.text), csr_matrix(train[columns].to_numpy())])
        model = LogisticRegression(alpha=alpha, max_iter=1000).fit(x, train.big)
        p = model.predict_proba(hstack([vector.transform(choose.text), csr_matrix(choose[columns].to_numpy())]))[:, 1]
        score = roc_auc_score(choose.big, p)
        tried.append({"alpha": alpha, "auc_2024": round(score, 3), "average_precision_2024": round(average_precision_score(choose.big, p), 3)})
        if best is None or score > best[0]:
            best = (score, vector, model, p, alpha)
    _, vector, model, p, alpha = best
    z2 = (choose.z**2).clip(upper=16)
    b, a = np.polyfit(p, z2, 1)
    coef = model.coef_[0]
    names = vector.get_feature_names_out()
    n = len(names)
    saved = {
        "version": f"reaction-{date.today():%Y%m%d}",
        "trained_on": "2020-2023, settings chosen on 2024",
        "target": f"the share's own move in the next session is more than {BIG} times its usual size",
        "intercept": round(float(model.intercept_[0]), 5),
        "usual_probability": round(float(train.big.mean()), 4),
        # variance relative to a day with average news of a company, so that 1 is normal for that company
        "size_line": [round(float(a), 4), round(float(b), 4)],
        "features": {k: round(float(v), 4) for k, v in zip(columns, coef[n:])},
        "words": {w: [round(float(i), 4), round(float(v), 4)] for w, i, v in zip(names, vector.idf_, coef[:n]) if abs(v) >= 0.005},
    }
    return saved, {"rows_train": len(train), "rows_choose": len(choose), "tried": tried, "alpha": alpha}


def save(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1 if path.stem != "reaction" else None) + "\n", encoding="utf-8")


if __name__ == "__main__":
    news, close, change = load(Path(sys.argv[1]))
    models = ROOT / "models"
    save(models / "market.json", market(close, change))
    save(models / "impact.json", {"fitted_on": "2020-2024", "kinds": impact_rates(news, close, change, "2020-01-01", "2024-12-31")})
    saved, report = reaction_model(company_days(news, close, change))
    save(models / "reaction.json", saved)
    save(models / "training_report.json", report)
    print(json.dumps(report, indent=1))
