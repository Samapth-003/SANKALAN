import pytest

from smriti.adapters import from_drishti, from_sankalan, save_drishti, save_pramaan, to_pramaan


def field(value):
    return {"value": value, "method": "feed", "evidence": {"xpath": "/rss/item[1]", "document_sha256": "ab" * 32}}


@pytest.fixture
def result():
    record = {
        "source_url": "https://www.rbi.org.in/1",
        "fields": {"title": field("RBI cuts repo rate to 5.00%."), "url": field("https://www.rbi.org.in/1")},
        "published": field("2026-12-04T10:00:00+05:30"),
        "duplicate": {"status": "unique"},
    }
    return {
        "schema_version": "2.0",
        "task_id": "t1",
        "status": "ok",
        "instruction": "latest headlines",
        "requested_url": "https://www.rbi.org.in/feed",
        "retrieved_at": "2026-12-04T06:00:00+00:00",
        "method": "feed",
        "records": [record, record | {"duplicate": {"status": "duplicate"}}],
        "errors": [],
        "duration_ms": 12.5,
    }


def test_drishti_results_and_their_strategy(space, result):
    stored = save_drishti(space, result)
    assert [s.outcome for s in stored] == ["created", "created"]
    news = stored[0].memory
    assert news.source.location == "/rss/item[1]" and news.source.name == "rbi.org.in"
    assert news.facts[0].value == "5.00%"
    assert [s.outcome for s in save_drishti(space, result)] == ["unchanged", "unchanged"]
    save_drishti(space, result | {"task_id": "t2", "status": "failed", "records": [], "errors": [{"category": "timeout"}]})
    [p] = space.procedures("read www.rbi.org.in feed latest headlines")
    assert (p.tried, p.succeeded, p.last_failure) == (2, 1, "timeout")


def test_a_date_without_time_is_not_made_into_a_moment(result):
    result["records"][0]["published"] = field("2026-12-04")
    [m] = from_drishti(result)
    assert m.source.published_at is None and m.metadata == {"published_as_stated": "2026-12-04"}


def test_unknown_contracts_are_refused(space, result):
    with pytest.raises(ValueError, match="contract"):
        from_drishti(result | {"schema_version": "9.0"})
    with pytest.raises(ValueError, match="contract"):
        save_pramaan(space, "x", {"schema_version": "9.0", "status": "Verified"})


def test_pramaan_both_ways(space, result):
    m = space.remember_many(from_drishti(result))[0].memory
    assert save_pramaan(space, m.id, {"schema_version": "1.0", "status": "Partially Verified"}).verification == "partially_verified"
    [d] = to_pramaan([m])["documents"]
    assert d["url"] == "https://www.rbi.org.in/1" and d["published"].startswith("2026-12-04T")


def test_sankalan_uses_the_time_it_was_found():
    item = {
        "url": "https://www.livemint.com/a",
        "title": "Rates fall",
        "summary": "More.",
        "published": "2026-12-01T00:00:00+00:00",
        "found": "2026-12-02T00:00:00+00:00",
        "source": "feed",
        "choice": "publish",
    }
    [m] = from_sankalan({"items": [item]})
    assert (m.content, m.source.name, m.importance) == ("Rates fall. More.", "livemint.com", 0.9)
    assert m.observed_at.day == 2 and m.source.published_at.day == 1


def test_two_readers_of_one_page_do_not_overwrite_each_other(space, result):
    item = {"url": "https://www.rbi.org.in/1", "title": "RBI cuts repo rate to 5.00%", "summary": "Short.", "source": "f"}
    story = from_sankalan({"items": [item | {"published": "2026-12-04T04:30:00+00:00", "found": "2026-12-04T05:00:00+00:00"}]})
    for _ in range(2):
        space.remember_many(story)
        save_drishti(space, result)
    assert space.stats().versions == 3  # two stories and one procedure
    [t] = space.timeline("RBI")
    assert t.intervals[0].independent_sources == 1  # one website, read twice
