"""Measures the whole pipeline on market news and writes evaluation/results.json.

    python -m evaluation.evaluate
"""
import json
import time
from collections import Counter
from pathlib import Path

from pramaan import models
from pramaan.memory import Memory, now
from pramaan.retrieval import Index
from pramaan.sources import site_of
from pramaan.verify import Pramaan

HERE = Path(__file__).resolve().parent


def side(result):
    if result.supporting and result.contradicting:
        return "both"
    return "supports" if result.supporting else "contradicts" if result.contradicting else "neither"


def main():
    if not (HERE / "data" / "market_documents.json").is_file():
        raise SystemExit("evaluation/data/market_documents.json is missing. See documentation/TRAINING.md.")
    documents = json.loads((HERE / "data" / "market_documents.json").read_text("utf-8"))
    claims = json.loads((HERE / "data" / "market_test.json").read_text("utf-8"))["claims"]
    memory = Memory(":memory:")
    memory.add(documents)
    engine, index = Pramaan(memory), Index(*memory.passages())

    search = {}
    for how in ("keyword", "meaning", "both"):
        ranks = [[r["url"] for r, _ in index.search(c["claim"], 5, -1, how)] for c in claims]
        search[how] = {f"recall@{k}": round(sum(c["url"] in r[:k] for c, r in zip(claims, ranks)) / len(claims), 3) for k in (1, 5)}

    start, table, statuses, wrong = time.time(), Counter(), Counter(), []
    for c in claims:
        r = engine.check(c["claim"], index=index, record=False)
        table[c["label"], side(r)] += 1
        statuses[c["label"], r.status.value] += 1
        if side(r) != c["label"]:
            wrong.append({"claim": c["claim"], "should be": c["label"], "found": side(r), "status": r.status.value})
    seconds = (time.time() - start) / len(claims)

    # The open model alone, on the passage that is closest in meaning.
    top = [index.search(c["claim"], 1, -1, "meaning")[0][0]["text"] for c in claims]
    alone = Counter((c["label"], ("supports", "neither", "contradicts")[int(s.argmax())])
                    for c, s in zip(claims, models.nli([(t, c["claim"]) for t, c in zip(top, claims)])))

    # Real headlines from news websites, checked against all other websites. Hardly any of them should be called false.
    news = [d for d in documents if any(s in d["url"] for s in ("indiatimes", "business-standard", "bbc.co", "cnbc"))]
    headlines, called, plain = Counter(), [], 0
    for d in news:
        near = next((r["text"] for r, _ in index.search(d["title"], 12, -1, "meaning") if site_of(r["url"]) != site_of(d["url"])), None)
        plain += near is not None and int(models.nli([(near, d["title"])])[0].argmax()) == 2
        r = engine.check(d["title"], own_url=d["url"], claim_date=d["published"], index=index, record=False)
        headlines[r.status.value] += 1
        if r.contradicting:
            called.append({"headline": d["title"], "status": r.status.value, "by": r.contradicting[0].title, "notes": r.contradicting[0].notes})

    def share(t):
        rows = {}
        for label in ("supports", "contradicts"):
            n = sum(v for (l, _), v in t.items() if l == label)
            rows[label] = {f: t[label, f] for f in ("supports", "contradicts", "neither", "both") if t[label, f]} | {"total": n}
        said = {f: sum(v for (_, x), v in t.items() if x == f) for f in ("supports", "contradicts")}
        rows["precision"] = {f: round(t[f, f] / said[f], 3) if said[f] else None for f in said}
        rows["recall"] = {f: round(t[f, f] / rows[f]["total"], 3) for f in said}
        return rows

    trained = {n: json.loads((models.FOLDER / f"{n}.json").read_text("utf-8"))["test"] for n in ("stance", "claim_type")}
    results = {"measured": now(), "documents": len(documents), "market claims": {
        "PRAMAAN": share(table), "open model alone": share(alone), "statuses": {f"{a} -> {b}": n for (a, b), n in sorted(statuses.items())},
        "seconds per claim": round(seconds, 2), "mistakes": wrong},
        "search": search, "real headlines": {"total": len(news), "statuses": dict(headlines),
                                                    "contradicted by the closest story, open model alone": plain, "with contradicting evidence": called},
        "trained models": trained}
    (HERE / "results.json").write_text(json.dumps(results, indent=1, ensure_ascii=False), "utf-8")
    print(json.dumps({k: v for k, v in results.items() if k != "trained models"}, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
