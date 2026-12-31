import pytest

from tarka.rules import RULES, Rule, run
from tarka.schemas import Verdict
from tarka.story import companies, read
from tarka.textmodel import terms

BASE = {"form": "event", "companies": [], "market_events": [], "company_events": [], "surprise": False, "hedged": False, "from_summary": False, "bank_only_named": False, "bank_notice": False, "narrow": False, "status": None, "official": False, "old": False, "follows": False, "filing": False}


@pytest.mark.parametrize("title, expected", [
    ("HDFC Bank and Infosys lead gains", ["HDFCBANK", "INFY"]),
    ("HDFC Life premium grows", ["HDFCLIFE"]),
    ("M&M Financial Services Q2 profit up", []),
    ("M&M tractor sales rise", ["M&M"]),
    ("PNB Housing Finance raises funds", []),
    ("L&T Technology Services wins deal", []),
    ("SBI Cards tanks 15%", []),
    ("SBI cuts deposit rates", ["SBIN"]),
    ("Label maker expands in Belgium", []),
    ("A titanic struggle for growth", []),
])
def test_company_names(title, expected):
    assert companies(title) == expected


@pytest.mark.parametrize("title, form", [
    ("Sensex ends 500 points higher", "market_report"),
    ("Stocks to watch: TCS, Infosys", "tips"),
    ("Budget 2027: Mutual Fund Investors' Wishlist, From Debt Fund Tax To ELSS", "tips"),
    ("Infosys shares in focus as board approves buyback", "event"),
    ("Closure of Trading Window", "routine_filing"),
    ("Money Market Operations as on December 24, 2026", "routine_filing"),
    ("XYZ IPO subscribed 12 times", "ipo"),
    ("RBI cuts repo rate by 25 bps", "event"),
    ("Rupee rises 8 paise in early trade", "market_report"),
])
def test_form(title, form):
    assert read(title)["form"] == form


def test_words_with_another_meaning():
    assert read("Alleged war criminal to be extradited")["market_events"] == []
    fee = read("Alpha, Beta fall up to 5% as Centre defers the UPI MDR rollout")
    assert fee["form"] == "market_report" and fee["market_events"] == []
    assert read("Hormuz ship attacks reach new record")["market_events"] == ["war_security"]
    for title in ("US tariffs on Indian goods to rise up to 50%", "Import duty on steel to climb up to 12%", "GDP growth may rise up to 7%"):
        assert read(title)["form"] == "event", title


def test_news_about_one_firm_or_product():
    for title in ("Reserve Bank of India (Regional Rural Banks - Governance) Directions, 2026", "Alpha gets RBI nod to own its lending arm", "Price-based beef safeguard under the U.S.-Australia Free Trade Agreement"):
        assert read(title)["narrow"], title
    for title in ("Reserve Bank of India (Commercial Banks - Lending) Directions, 2026", "RBI cuts repo rate by 25 bps", "US raises tariffs on India", "India imposes anti-dumping duty on steel"):
        assert not read(title)["narrow"], title


def test_kinds_of_market_news():
    assert "rbi_policy" in read("RBI cuts repo rate by 25 bps")["market_events"]
    assert read("US-China trade war deepens")["market_events"] == ["trade_tariff"]  # not a war
    assert read("UK GDP shrinks in October")["market_events"] == ["global_markets"]  # not India's growth
    assert "india_growth" in read("India's GDP grows 7.2%")["market_events"]
    assert read("Hollywood takings best since pandemic")["market_events"] == []


def test_naming_a_country_is_not_war_news():
    for title in ("SpaceX says it found ‘extensive’ unauthorized drone use by Ukraine after Starlink speed limits", "Iran beat Qatar in football", "Israeli software firm opens an office in Pune"):
        assert "war_security" not in read(title)["market_events"], title
    for title in ("Israel strikes targets in Lebanon", "Trump rules out immediate action against Iran", "Ukraine peace talks resume", "Missiles hit a port", "Russia-Ukraine war enters fourth year"):
        assert "war_security" in read(title)["market_events"], title


def test_the_careful_side_wins_whatever_the_order():
    rules = [Rule("a", lambda k: True, "", floor=Verdict.WATCH), Rule("b", lambda k: True, "", ceiling=Verdict.NO)]
    for order in (rules, rules[::-1]):
        assert run(order, {}).limit(Verdict.MATTERS) is Verdict.NO


def test_rules_chain():
    rules = [Rule("second", lambda k: k.get("x"), "", {"y": 1}), Rule("first", lambda k: True, "", {"x": True})]
    result = run(rules, {})
    assert result.known["y"] == 1 and [r.name for r in result.fired] == ["first", "second"]


def test_rules_that_contradict_are_an_error():
    with pytest.raises(ValueError, match="contradicts"):
        run([Rule("a", lambda k: True, "", {"x": 1}), Rule("b", lambda k: True, "", {"x": 2})], {})


def test_real_rules_never_contradict_each_other():
    from itertools import product
    for form, who, kinds, status, official, filing, summary in product(("event", "tips", "ipo", "routine_filing", "market_report"), ([], ["TCS"]), ([], ["us_fed"]), (None, "Verified", "Contradicted", "Unverified"), (True, False), (True, False), (True, False)):
        run(RULES, BASE | {"form": form, "companies": who, "market_events": kinds, "status": status, "official": official, "filing": filing, "from_summary": summary})


def test_terms_are_words_and_pairs():
    assert set(terms("Q3 net profit")) == {"q3", "net", "profit", "q3 net", "net profit"}
