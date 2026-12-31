from datetime import date

import pytest
from conftest import story, when

from smriti import Fact, NewMemory, RelationKind
from smriti.facts import extract
from smriti.text import content_hash, find_date, find_period, name_key, query_span, same_value, value_key


def values(space, question, **options):
    return [(a.status, [i.value for i in a.values]) for a in space.search(question, **options).answers]


def test_the_example_from_the_brief(space):
    space.remember(story("Kaveri Steel appoints Meera Nair as CEO from 1 January 2026.", "2025-12-20"))
    space.remember(story("Kaveri Steel appoints Arjun Rao as CEO from 1 June 2026.", "2026-05-20"))
    assert values(space, "Who is the CEO of Kaveri Steel?") == [("known", ["Arjun Rao"])]
    assert values(space, "Who was the CEO of Kaveri Steel in March 2026?") == [("known", ["Meera Nair"])]
    assert values(space, "Who was the CEO of Kaveri Steel in 2026?") == [("known", ["Arjun Rao", "Meera Nair"])]
    assert values(space, "Who was the CEO of Kaveri Steel in 2024?") == [("unknown", [])]
    assert values(space, "CEO of Kaveri Steel", as_of=date(2026, 5, 31)) == [("known", ["Meera Nair"])]


def test_known_at_never_sees_the_future(space):
    space.remember(story("Kaveri Steel appoints Meera Nair as CEO from 1 January 2026.", "2025-12-20"))
    later = space.remember(story("Kaveri Steel appoints Arjun Rao as CEO from 1 June 2026.", "2026-05-20")).memory
    space.verify(later.id, "verified", at=when("2026-08-01"))
    result = space.search("Who is the CEO of Kaveri Steel?", known_at=when("2026-05-01"))
    assert result.answers[0].values[0].value == "Meera Nair"
    assert len(result.hits) == 1
    [t] = space.timeline("Kaveri Steel", known_at=when("2026-07-01"))
    assert t.intervals[-1].verification == "unverified"
    [t] = space.timeline("Kaveri Steel", known_at=when("2026-08-02"))
    assert t.intervals[-1].verification == "verified"
    with pytest.raises(ValueError):
        space.search("x", known_at=when("2026-05-01").replace(tzinfo=None))


def test_a_late_report_about_the_past_does_not_replace_the_present(space):
    space.remember(story("Kaveri Steel appoints Arjun Rao as CEO from 1 June 2026.", "2026-05-20"))
    space.remember(story("Kaveri Steel appoints Meera Nair as CEO from 1 January 2024.", "2026-09-01"))
    assert values(space, "Who is the CEO of Kaveri Steel?") == [("known", ["Arjun Rao"])]


def test_a_dispute_is_kept_and_a_check_settles_it(space):
    a = space.remember(story("Kaveri Steel appoints Arjun Rao as CEO from 1 June 2026.", "2026-05-20", "a.in")).memory
    stored = space.remember(story("Kaveri Steel appoints Meera Nair as CEO from 1 June 2026.", "2026-05-21", "b.in"))
    assert set(stored.conflicts[0].values) == {"Arjun Rao", "Meera Nair"}
    [(status, both)] = values(space, "Who is the CEO of Kaveri Steel?")
    assert status == "disputed" and len(both) == 2
    context = space.context("Who is the CEO of Kaveri Steel?")
    assert context.conflicts and context.text.count('"disputed": true') == 2
    space.verify(a.id, "verified")
    assert space.conflicts() == []
    assert values(space, "Who is the CEO of Kaveri Steel?") == [("known", ["Arjun Rao"])]
    [t] = space.timeline("Kaveri Steel")
    assert [i.value for i in t.rejected] == ["Meera Nair"]


def test_a_contradicted_claim_is_not_an_answer(space):
    m = space.remember(story("Kaveri Steel appoints Arjun Rao as CEO from 1 June 2026.", "2026-05-20")).memory
    space.verify(m.id, "contradicted")
    assert values(space, "Who is the CEO of Kaveri Steel?") == [("unknown", [])]


def test_leaving_without_a_successor_then_an_undated_successor(space):
    space.remember(story("Kaveri Steel appoints Arjun Rao as CEO from 1 January 2026.", "2025-12-20"))
    space.remember(story("Arjun Rao resigned as CEO of Kaveri Steel with effect from 30 June 2026.", "2026-06-10"))
    assert values(space, "Who is the CEO of Kaveri Steel?") == [("unknown", [])]
    space.remember(story("Kaveri Steel CEO Meera Nair said demand was good.", "2026-08-10"))
    assert space.conflicts() == []
    assert values(space, "Who is the CEO of Kaveri Steel?") == [("known", ["Meera Nair"])]


def test_still_reported_after_the_stated_end(space):
    space.remember(story("Arjun Rao resigned as CEO of Kaveri Steel with effect from 30 June 2026.", "2026-06-10"))
    space.remember(story("Kaveri Steel CEO Arjun Rao said demand was good.", "2026-09-10"))
    space.remember(story("Kaveri Steel CEO Arjun Rao said supply was good.", "2026-03-10"))
    assert "after its stated end" in space.conflicts()[0].reason


def test_figures(space):
    space.remember(story("Sone Chemicals posts net profit of Rs 95 crore for Q3 FY26.", "2026-02-01", "a.in"))
    space.remember(story("Sone Chemicals posts net profit of ₹950 million for Q3 FY26.", "2026-02-01", "b.in"))
    [t] = space.timeline("Sone Chemicals")
    assert t.intervals[0].independent_sources == 2 and not t.conflicts
    space.remember(story("Sone Chemicals posts net profit of Rs 59 crore for Q3 FY26.", "2026-02-02", "c.in"))
    assert len(space.conflicts()) == 1
    assert values(space, "Net profit of Sone Chemicals in Q4 FY26?") == [("unknown", [])]
    assert values(space, "Sone Chemicals net profit")[0][0] == "disputed"


def test_a_source_that_corrects_itself(space):
    space.remember(story("Sone Chemicals posts net profit of Rs 95 crore for Q3 FY26.", "2026-02-01", "a.in"))
    space.remember(story("Correction: no.\nSone Chemicals net profit was Rs 59 crore for Q3 FY26.", "2026-02-03", "a.in"))
    assert space.conflicts() == []
    assert values(space, "Net profit of Sone Chemicals in Q3 FY26?") == [("known", ["Rs 59 crore"])]


def test_supplied_facts_and_the_graph(space):
    def acquired(a, b):
        return Fact(subject=a, relation="acquired", value=b, kind=RelationKind.MULTI)

    space.remember(
        NewMemory(content="Two deals.", facts=[acquired("Beas Retail", "Sutlej Stores"), acquired("Sutlej Stores", "Ravi Mart")])
    )
    assert space.conflicts() == []
    assert len(space.related("Beas Retail Ltd")) == 1
    assert {r.other for r in space.related("Beas Retail", steps=2)} == {"Sutlej Stores", "Ravi Mart"}


def test_exchange_notices():
    text = (
        "Akg Exim Limited: Resignation. Akg Exim Limited has informed the Exchange regarding Resignation of Mr. Rakesh Mohan"
        " as Independent Director of the company w.e.f. December 16, 2026."
    )
    [fact], _ = extract(text, date(2026, 12, 26))
    assert (fact.subject, fact.relation, fact.value, fact.valid_to) == (
        "Akg Exim Limited",
        "independent_director",
        "Rakesh Mohan",
        date(2026, 12, 16),
    )
    two = (
        "Jhaveri Credits Ltd (531550). Appointment of Mr. Ashok Khandelwal (DIN: 12029740)"
        " as an Additional Director (Non- Executive) of the Company"
    )
    assert [f.relation for f in extract(two, date(2026, 12, 26))[0]] == ["director"]


@pytest.mark.parametrize(
    "text",
    [
        "Periyar Bank may appoint Nisha Kulkarni as CEO from January 2027.",
        "Periyar Bank denied that it appointed Nisha Kulkarni as CEO.",
        "Former Periyar Bank CEO Nisha Kulkarni said growth would slow.",
        "RBI is expected to cut the repo rate to 5.00%.",
        "Periyar Bank net profit rises to Rs 20 crore.",  # no period
        "Did Periyar Bank appoint Nisha Kulkarni as CEO?",
    ],
)
def test_hedged_or_incomplete_sentences_give_no_fact(text):
    assert extract(text, date(2026, 12, 1))[0] == []


def test_two_posts_and_a_loss():
    facts, names = extract("Betwa Insurance appoints Farhan Ali as MD & CEO effective 20 November 2026.")
    assert {f.relation for f in facts} == {"managing_director", "chief_executive"}
    assert {(n.name, n.type) for n in names} >= {("Betwa Insurance", "organisation"), ("Farhan Ali", "person")}
    [loss], _ = extract("Teesta Hotels Q1 FY27 net loss widens to Rs 14 crore.")
    assert loss.value == "-Rs 14 crore"


def test_dates_and_periods():
    today = date(2026, 12, 26)
    assert find_date("on 3 January", today).start == date(2027, 1, 3)  # the nearest year
    assert find_date("31 June 2026") is None
    assert find_date("2 March") is None
    assert find_date("Mar 2nd, 2025").start == date(2025, 3, 2)
    assert find_period("in Q2 of FY2027") == "Q2 FY27"
    assert find_period("for FY 26") == "FY26"
    assert find_period("in October 2026") == "2026-10"
    spans = {
        "yesterday": (date(2026, 12, 25), date(2026, 12, 25)),
        "last week": (date(2026, 12, 14), date(2026, 12, 20)),
        "last month": (date(2026, 11, 1), date(2026, 11, 30)),
        "this year": (date(2026, 1, 1), date(2026, 12, 31)),
        "past week": (date(2026, 12, 19), today),
        "in 2025": (date(2025, 1, 1), date(2025, 12, 31)),
    }
    for text, (start, end) in spans.items():
        span = query_span(f"what happened {text}", today)
        assert (span.start, span.end) == (start, end), text
    assert query_span("what happened", today) is None


def test_names_and_amounts():
    assert name_key("The Reserve Bank of India") == name_key("RBI") == "rbi"
    assert name_key("Kaveri Steel Pvt. Ltd.") == name_key("kaveri steel")
    assert content_hash("RBI  cuts rate.") == content_hash("rbi cuts rate")
    assert same_value(value_key("Rs 95 crore"), value_key("₹950 million"))
    assert same_value(value_key("Rs 412 crore"), value_key("Rs 412.3 crore"))
    assert not same_value(value_key("5%"), value_key("5.25%"))
    assert not same_value(value_key("$5 billion"), value_key("Rs 5 billion"))
