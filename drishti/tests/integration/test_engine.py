import json

import pytest
from conftest import Site

from drishti import Drishti, ExtractionResult, FailureCategory, Status, TaskSpec
from drishti.cli import main
from drishti.models import Method


def values(result: ExtractionResult) -> list[dict[str, str]]:
    return [
        {k: v.value for k, v in r.fields.items()} | ({"published": r.published.value} if r.published else {})
        for r in result.records
    ]


def check_contract(result: ExtractionResult) -> None:
    """What must hold for every result: evidence for each value, and a reason for each gap."""
    assert ExtractionResult.model_validate_json(result.model_dump_json()) == result
    assert result.confidence is None
    for record in result.records:
        found = [*record.fields.values(), *([record.published] if record.published else [])]
        assert found
        assert all(v.verified and v.evidence.text and v.evidence.xpath for v in found)
        assert all(m.reason for m in record.missing)
    if result.status is Status.OK:
        assert not any(r.missing for r in result.records)
    if not result.records:
        assert result.missing


def test_article(site: Site, engine: Drishti) -> None:
    site.add_file("/rbi-holds", "article.html")
    result = engine.extract(site.url + "/rbi-holds", "title, author, date and full text of this article")
    check_contract(result)
    assert result.status is Status.OK
    assert values(result)[0]["title"] == "RBI keeps repo rate at 5.25%"
    assert result.method is Method.JSON_LD
    assert [s.name for s in result.steps] == [
        "interpret_task", "fetch", "classify_page", "extract_article", "verify_evidence",
    ]  # fmt: skip


def test_missing_information_is_reported_and_not_made_up(site: Site, engine: Drishti) -> None:
    site.add("/x", "<body><h1>Notice to all members</h1><p>The office is closed on Friday.</p></body>")
    result = engine.extract(site.url + "/x", "title, date, author, face value of this page")
    check_contract(result)
    assert result.status is Status.PARTIAL
    assert [m.field for m in result.records[0].missing] == ["published", "author", "face value"]
    nothing = engine.extract(site.url + "/x", "face value and ISIN")
    check_contract(nothing)
    assert (nothing.status, len(nothing.missing)) == (Status.MISSING, 2)


def test_feed_with_duplicates(site: Site, engine: Drishti) -> None:
    site.add_file("/rss", "feed.xml", "text/xml")
    result = engine.extract(site.url + "/rss", "headlines with dates")
    check_contract(result)
    assert result.status is Status.PARTIAL
    assert [r.duplicate.status for r in result.records] == ["unique", "unique", "duplicate"]
    assert (result.records[2].duplicate.of, result.records[2].duplicate.matched_on) == (0, "url")


def test_same_story_at_two_addresses(site: Site, engine: Drishti) -> None:
    item = "<item><title>Same words here</title><description>Same text</description><link>{}</link></item>"
    site.add("/rss", f"<rss>{item.format('/1')}{item.format('/2')}</rss>", "text/xml")
    result = engine.extract(site.url + "/rss", "titles and summaries")
    assert result.records[1].duplicate.matched_on == "content"


def test_listing_opens_stories_for_what_is_missing(site: Site, engine: Drishti) -> None:
    site.add_file("/markets", "listing.html")
    site.add_file("/2026/12/gold-flat", "article.html")
    alone = engine.extract(site.url + "/markets", "headlines with dates")
    check_contract(alone)
    assert (alone.status, len(alone.records), alone.method) == (Status.PARTIAL, 4, Method.REPEATED_LINKS)
    more = engine.extract(site.url + "/markets", "headlines with dates", details=5)
    check_contract(more)
    assert more.status is Status.OK
    published = more.records[3].published
    assert published is not None
    assert published.evidence.source_url == site.url + "/2026/12/gold-flat"


def test_story_that_cannot_be_opened_is_explained(site: Site, engine: Drishti) -> None:
    site.add_file("/markets", "listing.html")
    result = engine.extract(site.url + "/markets", "headlines with dates", details=5)
    check_contract(result)
    assert result.errors[0].category is FailureCategory.NOT_FOUND
    assert "could not be read" in result.records[3].missing[0].reason


def test_announced_feed_is_preferred_and_can_be_declined(site: Site, engine: Drishti) -> None:
    page = '<link rel=alternate type="application/rss+xml" href="/rss">' + "".join(
        f"<h3><a href='/news/story-number-{i}'>A headline that is number {i}</a></h3>" for i in range(4)
    )
    site.add("/", page)
    broken = engine.extract(site.url, "headlines")
    assert (broken.method, len(broken.warnings)) == (Method.REPEATED_LINKS, 1)
    site.add_file("/rss", "feed.xml", "text/xml")
    assert engine.extract(site.url, "headlines").method is Method.FEED
    assert engine.extract(site.url, "headlines", use_feeds=False).method is Method.REPEATED_LINKS


def test_limit(site: Site, engine: Drishti) -> None:
    site.add_file("/rss", "feed.xml", "text/xml")
    assert len(engine.extract(site.url + "/rss", "latest 1 headlines").records) == 1


@pytest.mark.parametrize(
    ("body", "category", "status"),
    [
        ("<div id=root></div><script src=app.js></script>", FailureCategory.NEEDS_BROWSER, Status.FAILED),
        ("<title>Just a moment...</title><p>Checking</p>", FailureCategory.ACCESS_DENIED, Status.BLOCKED),
    ],
)
def test_pages_that_cannot_be_read(
    site: Site, engine: Drishti, body: str, category: FailureCategory, status: Status
) -> None:
    site.add("/x", body)
    result = engine.extract(site.url + "/x", "headlines")
    check_contract(result)
    assert (result.status, result.errors[0].category) == (status, category)


def test_blocked_and_failed(site: Site, engine: Drishti) -> None:
    site.add("/robots.txt", "User-agent: *\nDisallow: /no", "text/plain")
    blocked = engine.extract(site.url + "/no")
    gone = engine.extract(site.url + "/gone")
    bad = engine.extract("file:///etc/passwd")
    for result in (blocked, gone, bad):
        check_contract(result)
    assert [r.status for r in (blocked, gone, bad)] == [Status.BLOCKED, Status.FAILED, Status.FAILED]
    assert gone.errors[0].http_status == 404


def test_list_that_scripts_may_fill_is_pointed_out(site: Site, engine: Drishti) -> None:
    site.add("/x", f"<h1>Press</h1><p>{'About this office and its work. ' * 12}</p><script>load()</script>")
    result = engine.extract(site.url + "/x", "list the headlines")
    assert result.status is Status.MISSING
    assert "JavaScript" in result.warnings[-1]


def test_paywalled_story_is_marked(site: Site, engine: Drishti) -> None:
    data = json.dumps({"@type": "NewsArticle", "headline": "Paid story", "isAccessibleForFree": "False"})
    site.add("/x", f'<script type="application/ld+json">{data}</script><p>Start.</p>')
    assert "not free" in engine.extract(site.url + "/x", "title").warnings[0]


def test_value_whose_evidence_does_not_hold_is_dropped(site: Site, engine: Drishti, monkeypatch) -> None:
    site.add_file("/rbi-holds", "article.html")
    monkeypatch.setattr("drishti.engine.verify", lambda document, value: value.value != "Asha Rao, Vikram Shah")
    result = engine.extract(site.url + "/rbi-holds", "title and author")
    assert result.validation.fields_rejected == 1
    assert (result.status, result.records[0].missing[0].field) == (Status.PARTIAL, "author")


def test_hand_written_task(site: Site, engine: Drishti) -> None:
    site.add_file("/rbi-holds", "article.html")
    result = engine.run(site.url + "/rbi-holds", TaskSpec(fields=("title",), mode="single"))
    assert values(result) == [{"title": "RBI keeps repo rate at 5.25%"}]


# -- command line -------------------------------------------------------------------------------------------


@pytest.fixture
def environment(site: Site, monkeypatch) -> None:
    monkeypatch.setenv("DRISHTI_ALLOW_PRIVATE_NETWORK", "1")
    monkeypatch.setenv("DRISHTI_ALLOWED_PORTS", str(site.port))
    monkeypatch.setenv("DRISHTI_HOST_INTERVAL", "0")


@pytest.mark.usefixtures("environment")
def test_cli_extract(site: Site, capsys, tmp_path) -> None:
    site.add_file("/rss", "feed.xml", "text/xml")
    assert main(["extract", site.url + "/rss", "-i", "headlines with dates", "-v"]) == 0
    captured = capsys.readouterr()
    assert len(json.loads(captured.out)["records"]) == 3
    assert any(json.loads(line)["event"] == "step" for line in captured.err.splitlines())
    assert main(["extract", site.url + "/rss", "--format", "text"]) == 0
    assert "same as number 1" in capsys.readouterr().out
    output = tmp_path / "out.json"
    assert main(["extract", site.url + "/rss", "-o", str(output)]) == 0
    before = output.read_bytes()
    assert main(["extract", site.url + "/rss", "-o", str(output)]) == 2
    assert output.read_bytes() == before
    assert main(["extract", site.url + "/gone"]) == 5


@pytest.mark.usefixtures("environment")
def test_cli_check_and_plan(site: Site, capsys, monkeypatch) -> None:
    site.add("/robots.txt", "User-agent: *\nDisallow: /no", "text/plain")
    assert main(["check", site.url + "/yes"]) == 0
    assert main(["check", site.url + "/no"]) == 4
    assert main(["check", "http://127.0.0.1:1/"]) == 5
    assert main(["plan", "headlines"]) == 0
    assert '"title"' in capsys.readouterr().out
    monkeypatch.setenv("DRISHTI_MAX_BYTES", "lots")
    assert main(["extract", site.url]) == 2


def test_a_defect_is_reported_and_does_not_escape(site: Site, engine: Drishti, monkeypatch) -> None:
    def broken(document: object) -> None:
        raise ZeroDivisionError

    monkeypatch.setattr("drishti.engine.article.candidates", broken)
    site.add_file("/rbi-holds", "article.html")
    result = engine.extract(site.url + "/rbi-holds", "title")
    assert (result.status, result.errors[0].category) == (Status.FAILED, FailureCategory.INTERNAL)
