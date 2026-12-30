"""Rules that need no model."""
import pytest

from pramaan.claims import entities, rule_kind, sentences, shared_names, split_claims
from pramaan.duplicates import content_hash, contained, minhash, overlap, similarity
from pramaan.numbers import agree, check_arithmetic, check_change, compare_dates, compare_quantities, dates_agree, find_dates, find_quantities
from pramaan.schemas import Document, Evidence, Status
from pramaan.sources import origins, site_of, source_type
from pramaan.verify import decide


@pytest.mark.parametrize("text, expected", [
    ("Rs 21.8 crore", [(2.18e8, "INR")]), ("₹1,234.5 crore", [(1.2345e10, "INR")]), ("$1.2 billion", [(1.2e9, "USD")]),
    ("₹10.7K crore", [(1.07e11, "INR")]), ("32 lakh shares", [(3.2e6, "count")]), ("up 3-4%", [(3, "percent"), (4, "percent")]),
    ("25 bps", [(0.25, "percent")]), ("8.5x bids", [(8.5, "times")]), ("six months", [(6, "months")]), ("a 30-day window", [(30, "days")]),
    ("£30bn takeover", [(3e10, "GBP")]), ("fell -0.1%", [(-0.1, "percent")]), ("Nifty 50 and Q3 FY27", []), ("in 2026", []),
    ("on December 30, 2026", []), ("35 per cent", [(35, "percent")]), ("cost $90, he said", [(90, "USD")]), ("no numbers", []),
])
def test_quantities(text, expected):
    found = [(round(q.value, 6), q.unit) for q in find_quantities(text)]
    assert found == [(pytest.approx(v), u) for v, u in expected]


@pytest.mark.parametrize("a, b, same", [
    ("7%", "7.2%", True), ("7%", "8%", False), ("₹525 crore", "₹524.80 crore", True), ("$1.2 billion", "₹1.2 billion", False),
    ("25 bps", "0.25%", True), ("₹1,000 crore", "₹10 billion", True), ("3.1%", "3.2%", False), ("₹10.7K crore", "Rs 10,766 crore", True),
])
def test_quantities_agree(a, b, same):
    assert agree(find_quantities(a)[0], find_quantities(b)[0]) is same


def test_compare_quantities_keeps_missing_apart_from_different():
    r = compare_quantities("Profit rose 35% to Rs 21 crore in 3 months", "Profit rose 20%")
    assert r["conflicts"] == [("35%", "20%")] and len(r["missing"]) == 2
    assert compare_quantities("rose over 5%", "rose 7%")["matched"] == ["5%"]


def test_dates():
    assert [d for d, *_ in find_dates("On 5 June 2026, then March 2027, then 2026-12-30 and June 7")] == ["2026-06-05", "2027-03", "2026-12-30", "--06-07"]
    assert find_dates("31 February 2026")[0][0] == "2026-02"  # there is no such day, so only the month counts
    assert dates_agree("2026", "2026-06-05") and dates_agree("--06-05", "2026-06-05") and not dates_agree("2026-06", "2026-07-01")
    assert compare_dates("on 5 June 2026", "on 6 June 2026")["conflicts"] == [("2026-06-05", "2026-06-06")]


def test_arithmetic():
    assert check_change(120, 150, 25)["agrees"] and check_change(0, 5, 10) is None
    assert check_arithmetic("Profit rose 25% to Rs 150 crore from Rs 120 crore")[0]["agrees"]
    wrong = check_arithmetic("Profit rose 40% to Rs 150 crore from Rs 120 crore")[0]
    assert not wrong["agrees"] and wrong["actual_percent"] == 25
    assert check_arithmetic("Profit fell 20% to Rs 80 crore from Rs 100 crore")[0]["agrees"]
    assert check_arithmetic("Profit rose 25%") == []


def test_sentences_and_claims():
    assert sentences("Dr. Rao spoke. The U.S. fell. Rs. 5 rose!") == ["Dr. Rao spoke.", "The U.S. fell.", "Rs. 5 rose!"]
    assert split_claims("The RBI cut rates by 25 bps and the rupee fell to 92.71 per dollar.") == [
        "The RBI cut rates by 25 bps", "the rupee fell to 92.71 per dollar."]
    assert len(split_claims("Brent and WTI prices fell on Thursday")) == 1


@pytest.mark.parametrize("text, kind", [
    ("Infosys will buy back shares next year", "prediction"), ("I think banks are too expensive", "opinion"),
    ("If rates fall, banks gain", "assumption"), ("Should you buy gold?", "question"), ("Yes Bank shares rose 7%", None)])
def test_kinds(text, kind):
    assert rule_kind(text) == kind


def test_names():
    assert entities("The Reserve Bank of India fined Yes Bank on Monday") == ["Reserve Bank of India", "Yes Bank"]
    assert shared_names("RBI cut rates", "The Reserve Bank of India lowered its rate") == 1
    assert shared_names("Infosys profit rose", "TCS profit rose") == 0 and shared_names("prices rose", "x") is None


def test_duplicates():
    a = "The company reported a net profit of Rs 21 crore for the quarter, up from Rs 15 crore a year earlier, on strong demand"
    assert content_hash("Hello,  World!") == content_hash("hello world")
    assert overlap(a, a) == 1 and overlap(a, "Rain is expected across the northern states this week") == 0
    near = a.replace("strong", "steady")
    assert abs(similarity(minhash(a), minhash(near)) - overlap(a, near)) < 0.15
    assert contained(a, "Mumbai: " + a + " and more text follows here") == 1


@pytest.mark.parametrize("url, kind", [
    ("https://www.rbi.org.in/x", "official"), ("https://pib.gov.in/a", "official"), ("https://www.altnews.in/a", "fact_checker"),
    ("https://economictimes.indiatimes.com/a", "news"), ("https://rbi.org.in.evil.com/a", "unknown"), ("https://notrbi.org.in/", "unknown"),
    ("https://t.me/tips", "social"), ("", "unknown"), ("https://[broken", "unknown"), ("https://fakegov.in/", "unknown")])
def test_source_type(url, kind):
    assert source_type(url) == kind


def test_same_origin_is_not_independent():
    body = "Quest Global has filed draft papers with the regulator to raise up to Rs 10,766 crore through a public offering of shares"
    groups = origins([Document(text=body, url="https://a.com/1"), Document(text=body + " this week", url="https://b.com/2"),
                      Document(text="Something else entirely", url="https://feeds.a.com/3"), Document(text="An unrelated story", url="https://c.com")])
    assert groups[0] == groups[1] == groups[2] != groups[3]
    agency = origins([Document(text="Oil fell, Reuters reported", url="https://a.com"), Document(text="Crude dropped (Reuters)", url="https://b.com")])
    assert agency[0] == agency[1]
    assert site_of("https://feeds.bbci.co.uk/x") == "bbci.co.uk"


def piece(stance, kind="news", origin=0, day=None):
    return Evidence(text="t", title="", url="", source="", source_type=kind, published=day, stance=stance, stance_confidence=0.9, relevance=0.8, origin=origin)


@pytest.mark.parametrize("yes, no, related, status", [
    ([], [], [], Status.INSUFFICIENT), ([], [], [piece("neutral")], Status.UNVERIFIED),
    ([piece("supports")], [], [], Status.PARTIAL), ([piece("supports", origin=1), piece("supports", origin=1)], [], [], Status.PARTIAL),
    ([piece("supports", origin=1), piece("supports", origin=2)], [], [], Status.VERIFIED), ([piece("supports", "official")], [], [], Status.VERIFIED),
    ([], [piece("contradicts")], [], Status.UNVERIFIED), ([], [piece("contradicts", "fact_checker")], [], Status.CONTRADICTED),
    ([], [piece("contradicts", origin=1), piece("contradicts", origin=2)], [], Status.CONTRADICTED),
    ([piece("supports")], [piece("contradicts", origin=1)], [], Status.CONFLICTING),
    ([piece("supports", day="2026-01-05")], [piece("contradicts", "official", 1, "2026-06-05")], [], Status.OUTDATED),
    ([piece("supports", "official", day="2026-01-05")], [piece("contradicts", "news", 1, "2026-06-05")], [], Status.CONFLICTING),
])
def test_status_rules(yes, no, related, status):
    assert decide(yes, no, related)[0] is status


def test_answers_of_the_language_model_are_kept(tmp_path):
    from pramaan.models import Scores
    asked = []
    def calculate(pairs):
        asked.append(pairs)
        return [[len(a), len(b), 0.5] for a, b in pairs]
    first = Scores(tmp_path / "x" / "nli.npz")
    a, b, c = ("one", "claim"), ("three", "claim"), ("sixsix", "claim")
    assert first.answer([a, b, a], calculate).tolist() == [[3, 5, 0.5], [5, 5, 0.5], [3, 5, 0.5]]
    first.save()
    second = Scores(tmp_path / "x" / "nli.npz")
    assert second.answer([b, c], calculate).tolist() == [[5, 5, 0.5], [6, 5, 0.5]]
    second.save()
    assert asked == [[a, b], [c]]
    assert len(Scores(tmp_path / "x" / "nli.npz").old) == 2  # a is no longer asked for, so it is gone
    (tmp_path / "x" / "nli.npz").write_bytes(b"damaged")
    assert Scores(tmp_path / "x" / "nli.npz").old == {}


def test_when_the_time_is_over_the_newest_stories_have_their_result(tmp_path, monkeypatch):
    import json
    from pramaan import sankalan
    class Quick:
        def __init__(self, memory): pass
        def check(self, title, **more): return title
    monkeypatch.setattr(sankalan, "Pramaan", Quick)
    monkeypatch.setattr(sankalan, "Index", lambda *a: None)
    monkeypatch.setattr(sankalan, "describe", lambda result, names: "Checked.")
    monkeypatch.setattr(sankalan.feed, "stories", lambda place: [])
    items = [{"source": "a", "source_name": "A", "title": f"Sales rose {n}%", "url": f"https://a.com/{n}", "status": "published", "announcements": [],
              "published": f"2026-12-2{n}T10:00:00+00:00", "found": None} for n in (3, 5, 4)]
    (tmp_path / "view.json").write_text(json.dumps({"items": items, "settings": {"sources": [{"id": "a", "kind": "news"}]}}))
    ticks = iter(range(10))
    count = sankalan.add_results(tmp_path, seconds=2, clock=lambda: next(ticks))
    done = json.loads((tmp_path / "view.json").read_text())["items"]
    assert [i.get("pramaan") for i in done] == [None, "Checked.", "Checked."]
    assert count["Left for the next update"] == 1 and not any("announcements" in i for i in done)
