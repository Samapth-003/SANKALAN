"""The calculations. Everything here is arithmetic on numbers from models/; no text model makes up a number."""

import json
import math
from pathlib import Path

from .schemas import Market
from .story import ROOT
from .textmodel import ReactionModel

INDICES = ("NIFTY", "BANKNIFTY", "SENSEX")
SESSIONS = 252


class ModelsMissing(RuntimeError):
    """A file in models/ or config/ is missing or damaged."""


def _load(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ModelsMissing(f"{path.name} cannot be read. Unzip the whole package again. ({type(error).__name__})") from error


class Estimator:
    def __init__(self, root: Path = ROOT):
        self.settings = _load(root / "config" / "settings.json")
        self.assumed = _load(root / "config" / "market_events.json")
        self.market = _load(root / "models" / "market.json")
        self.impact = _load(root / "models" / "impact.json")
        try:
            self.model = ReactionModel(root / "models" / "reaction.json")
        except (OSError, ValueError, KeyError) as error:
            raise ModelsMissing(f"reaction.json cannot be read. Unzip the whole package again. ({type(error).__name__})") from error

    def normal(self, index: str, now: Market) -> float:
        """The size of a normal session (one standard deviation), as a fraction of the level."""
        saved = self.market["indices"][index]["usual_move"]
        if now.vix is None:
            return saved
        # India VIX is NIFTY's expected yearly move. The other two keep their usual proportion to NIFTY.
        return now.vix / 100 / math.sqrt(SESSIONS) * saved / self.market["indices"]["NIFTY"]["usual_move"]

    def level(self, index: str, now: Market) -> float:
        return now.levels.get(index, self.market["indices"][index]["level"])

    def weight(self, symbol: str, index: str) -> float:
        return self.market["indices"][index]["weights"].get(symbol, 0.0)

    def company(self, symbol: str, variance: float, index: str, now: Market) -> float:
        """Typical move of the index through one company's own move after such news, as a share of a normal session."""
        return self.weight(symbol, index) * self.market["own_move"].get(symbol, 0.0) * math.sqrt(variance) / self.normal(index, now)

    def kind(self, kind: str, index: str) -> dict:
        # SENSEX moves almost exactly as NIFTY does, so NIFTY's measurement is used for it.
        return self.impact["kinds"][kind]["NIFTY" if index == "SENSEX" else index]
