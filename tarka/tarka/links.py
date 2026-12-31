"""Links to the other SANKALAN systems. Only their JSON is used, so none of them needs to be installed."""

import json
from datetime import datetime
from pathlib import Path

from .schemas import Judgement, Story, Verdict

# What pramaan.sankalan writes at the start of its text for the page
_ON_PAGE = ("Partially Verified", "Verified", "Contradicted", "Conflicting Evidence", "Outdated", "Unverified", "Insufficient Evidence")


def from_sankalan(state: dict) -> list[Story]:
    """The stories in SANKALAN's state.json."""
    return [
        Story(id=str(i["id"]), title=i["title"][:1000], summary=(i.get("summary") or "")[:20_000], url=i["url"][:2000], source=i["source"][:300], published=i.get("published"))
        for i in state["items"]
        if i["title"].strip()
    ]


def checks_on_page(view: dict) -> dict[str, dict]:
    """PRAMAAN's status for each story, read back from the text that it added to view.json."""
    out = {}
    for item in view["items"]:
        text = item.get("pramaan") or ""
        if status := next((s for s in _ON_PAGE if text.startswith(s + ".")), None):
            out[str(item["id"])] = {"schema_version": "1.0", "status": status}
    return out


# What readers see. The verdict itself keeps its name, because other systems read it. “Does not matter” was wrong for them:
# a new SEBI rule can matter to a trader although TARKA sees nothing in it that moves an index.
_FOR_READERS = {Verdict.NO: "No clear effect on the indices"}


def describe(j: Judgement) -> str:
    """One or two plain sentences for a story window."""
    return f"{_FOR_READERS.get(j.verdict, j.verdict)}. {j.reason}" + ("" if j.leads else " Another story on the page covers the same topic more directly.")


def size(j: Judgement) -> str:
    """Such as “about 56 NIFTY points”, for the index on which the effect is largest among NIFTY and Bank Nifty."""
    if j.verdict is not Verdict.MATTERS:  # the size of a watched story is often of a move that is over or has not begun
        return ""
    index, name = ("NIFTY", "NIFTY") if j.effects["NIFTY"].points >= 1 else ("BANKNIFTY", "Bank Nifty")
    return f"about {j.effects[index].points:.0f} {name} points"


def on_page(j: Judgement) -> dict[str, str]:
    """The fields for a story on the page. They say what the rating is about and how far it has been proven."""
    rated = j.verdict in (Verdict.MATTERS, Verdict.WATCH)
    proven = ""
    if rated and j.topic and j.topic.startswith("market:"):
        proven = " The rating of market-wide news is not proven yet."
    elif rated:
        proven = " The rating of company news worked modestly on new data."
    direction = " This is about the size of a move, not its direction." if rated else ""
    return {"tarkaVerdict": str(j.verdict), "tarkaSize": size(j), "tarka": describe(j) + direction + proven}


def to_smriti(j: Judgement) -> dict:
    """A NewMemory for SMRITI (contract 1.1), so that later questions can find what was judged and why."""
    return {
        "content": f"TARKA judged “{j.title}”: {describe(j)}",
        "category": "episodic",
        "key": f"tarka:{j.story}"[:2000],
        "source": {"name": "TARKA"},
        "observed_at": j.judged_at.isoformat(),
        "importance": {Verdict.MATTERS: 0.9, Verdict.WATCH: 0.6}.get(j.verdict, 0.2),
        "metadata": {"verdict": str(j.verdict), "if_true": j.if_true, "tarka": j.versions["tarka"]},
    }


def add_to_page(folder: str | Path, tarka, at=None) -> dict[str, int]:
    """Write TARKA's text into view.json, next to PRAMAAN's. It never changes SANKALAN's own score or decision."""
    folder = Path(folder)
    view = json.loads((folder / "view.json").read_text("utf-8"))
    state = json.loads((folder / "state.json").read_text("utf-8"))
    checks = checks_on_page(view)
    stories = [s.model_copy(update={"check": checks.get(s.id)}) for s in from_sankalan(state)]
    # Only stories that readers see, so that the main story of a topic is one of them
    shown = {str(i["id"]) for i in view["items"] if i["status"] == "published"}
    at = at or datetime.fromisoformat(view["last_refresh"]["at"])
    judged = {j.story: j for j in tarka.judge_all([s for s in stories if s.id in shown], at=at)}
    count: dict[str, int] = {}
    for item in view["items"]:
        if j := judged.get(str(item["id"])):
            item.update(on_page(j))
            count[str(j.verdict)] = count.get(str(j.verdict), 0) + 1
    (folder / "view.json").write_text(json.dumps(view), "utf-8")
    return count
