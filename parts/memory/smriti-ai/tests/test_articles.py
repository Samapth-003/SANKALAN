"""Full articles: collecting them, reading them again for the ranking, and the facts that they state."""

import sys
import types
from datetime import date
from zoneinfo import ZoneInfo

import pytest
from conftest import WordVectors, story
from test_adapters import field

from smriti import Smriti, SmritiError
from smriti.adapters import from_drishti
from smriti.collect import Site, collect
from smriti.facts import extract

RATES = (
    "Accordingly, the interest rates on the deposit facility, the main refinancing operations and the marginal lending facility will be"
    " increased to 2.75%, 2.90% and 3.15% respectively, with effect from 23 December 2026."
)
RESERVES = """2. Foreign Exchange Reserves*
Item | As on December 18, 2026 | Variation over
Week | Year
₹ Cr. | US$ Mn. | ₹ Cr. | US$ Mn.
1 | 2 | 3 | 4
1 Total Reserves | 6471516 | 700869 | -18716 | -1173"""


def test_statements_of_central_banks(space):
    fed = "The Committee decided to raise the target range for the federal funds rate by 1/4 percentage point to 4 to 4-1/4 percent."
    space.remember(story(fed, "2026-12-09"))
    space.remember(story("Monetary policy decisions\nToday we act. " + RATES, "2026-12-17"))
    space.remember(story(RESERVES, "2026-12-25"))
    for question, value in {
        "What is the Fed rate?": "4.00% to 4.25%",
        "What is the ECB deposit rate?": "2.75%",
        "main refinancing rate": "2.90%",
        "What are the forex reserves?": "US$ 700,869 million",
    }.items():
        options = {"as_of": date(2026, 12, 24)}
        [answer] = space.search(question, **options).answers
        assert [v.value for v in answer.values] == [value], question
    [answer] = space.search("ECB deposit rate", as_of=date(2026, 12, 20)).answers
    assert answer.status == "unknown"  # decided, but not yet in force


def test_a_rate_that_is_held_has_no_stated_start():
    [fact], _ = extract("We decided to maintain the target range for the federal funds rate at 4 to 4-1/4 percent.", date(2027, 1, 27))
    assert fact.valid_from is None


def test_sebi_orders():
    [fact], _ = extract("Final Order in respect of Mr. A in the matter of Magnox Infraprojects Limited\nBEFORE THE BOARD")
    assert (fact.subject, fact.relation, fact.value) == ("Magnox Infraprojects Limited", "sebi_order", "Final Order")
    assert extract("Order in the matter of certain Investment Advisers and Research Analysts")[0] == []


class Reads:
    def __init__(self):
        self.seen = []

    def score(self, query, texts):
        self.seen = texts
        return [5.0 if "answer" in t else -20.0 for t in texts]


def test_the_reading_model_reorders_and_reads_the_right_part(tmp_path):
    reader = Reads()
    with Smriti(tmp_path / "m.db", embedder=WordVectors(), reranker=reader) as s:
        space = s.space("a")
        space.remember("Tapti plant output Tapti plant output")
        buried = space.remember(
            "Filler sentence here. " * 200 + "The answer about the Tapti plant is here. " + "More filler. " * 200
        ).memory
        hits = space.search("Tapti plant output").hits
        assert hits[0].memory.id == buried.id and hits[0].signals.reading == 5
        assert all(len(t) < 800 for t in reader.seen)
        assert space.search("Tapti plant output", method="weighted").hits[0].signals.reading is None


@pytest.fixture
def drishti(monkeypatch):
    """A stand-in for the package. It fails on addresses with 'bad' in them."""
    module = types.ModuleType("drishti")
    module.TaskSpec = lambda **fields: fields
    calls = []

    class Result(dict):
        def model_dump(self, mode):
            return dict(self)

    class Drishti:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def run(self, url, task, *, instruction, details):
            calls.append(url)
            bad = "bad" in url
            record = {
                "source_url": url + "/1",
                "fields": {"title": field("RBI news"), "body": field("RBI cuts repo rate to 5.00%.")},
                "published": field("2026-12-04T10:00:00"),
                "duplicate": {"status": "unique"},
            }
            return Result(
                schema_version="2.0",
                task_id=f"t{len(calls)}",
                status="blocked" if bad else "ok",
                instruction=instruction,
                requested_url=url,
                retrieved_at="2026-12-04T06:00:00+00:00",
                method=None if bad else "feed",
                records=[] if bad else [record],
                errors=[{"category": "access_denied", "message": "refused"}] if bad else [],
                duration_ms=1.0,
            )

    module.Drishti = Drishti
    monkeypatch.setitem(sys.modules, "drishti", module)
    return calls


def test_collect_stores_articles_and_learns_which_sites_never_answer(space, drishti):
    sites = (Site("Good", "https://good.in/feed", "Asia/Kolkata"), Site("Bad", "https://bad.in/feed"))
    first = {c.site: c for c in collect(space, sites)}
    assert (first["Good"].new, first["Good"].with_text, first["Good"].facts) == (1, 1, 1)
    assert (first["Bad"].status, first["Bad"].note) == ("blocked", "refused")
    assert {c.site: c.new for c in collect(space, sites)} == {"Good": 0, "Bad": 0}
    collect(space, sites)
    before = len(drishti)
    last = {c.site: c for c in collect(space, sites)}
    assert last["Bad"].status == "skipped" and len(drishti) == before + 1
    [stored] = space.recent(category="episodic")
    assert stored.source.published_at.isoformat() == "2026-12-04T04:30:00+00:00"
    assert stored.metadata["time_zone_assumed"] == "Asia/Kolkata"


def test_collect_without_drishti(space, monkeypatch):
    monkeypatch.setitem(sys.modules, "drishti", None)
    with pytest.raises(SmritiError, match="not installed"):
        collect(space)


def test_a_stated_zone_is_not_replaced(space, drishti):
    result = sys.modules["drishti"].Drishti().run("https://a.in", {}, instruction="", details=1).model_dump("json")
    result["records"][0]["published"] = field("2026-12-04T10:00:00+00:00")
    [m] = from_drishti(result, ZoneInfo("Asia/Kolkata"))
    assert m.source.published_at.hour == 10 and "time_zone_assumed" not in m.metadata
