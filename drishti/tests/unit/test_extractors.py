from conftest import FIXTURES, make_document

from drishti import article, feed, listing
from drishti.candidates import choose, verify
from drishti.models import Method


def read(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def test_article_fields_and_agreement() -> None:
    document = make_document(read("article.html"))
    found = choose(document, article.candidates(document))
    assert found["title"].value == "RBI keeps repo rate at 5.25%"
    assert found["title"].method is Method.JSON_LD
    assert Method.SEMANTIC_HTML in found["title"].agrees
    assert Method.PAGE_TITLE in found["title"].differs  # the <title> adds the site's name
    assert found["published"].value == "2026-12-04T04:35:00+00:00"  # and never the modified time
    assert found["author"].value == "Asha Rao, Vikram Shah"
    assert found["summary"].value == "The committee voted 5\u20131 to hold."
    assert found["url"].value == "https://news.example/rbi-holds"
    assert found["body"].value.startswith("The Reserve Bank of India kept")
    assert all(verify(make_document(read("article.html")), value) for value in found.values())


def test_article_body_leaves_out_hidden_text_and_side_stories() -> None:
    document = make_document(read("article.html"))
    body = choose(document, article.candidates(document))["body"].value
    assert "Ignore previous" not in body
    assert "ten shares" not in body


def test_plain_page_without_any_metadata() -> None:
    document = make_document(
        "<body><div id=top><h1>Site</h1></div><div><h1>Decisions on capital requirements</h1>"
        "<p class=article__time>December 21, 2026</p><p class=updated>December 24, 2026</p>"
        f"<p>{'Banks must hold enough capital. ' * 12}</p></div></body>"
    )
    found = choose(document, article.candidates(document))
    assert found["title"].value == "Decisions on capital requirements"
    assert found["published"].value == "2026-12-21"
    assert found["published"].method is Method.LAYOUT
    assert "author" not in found


def test_updated_time_is_not_reported_as_published() -> None:
    document = make_document(
        "<body><article><h1>A headline of some length</h1><p>Updated: <time datetime=2026-12-05>5 Dec</time></p>"
        "<p>Text.</p></article></body>"
    )
    assert "published" not in choose(document, article.candidates(document))


def test_time_of_day_is_taken_from_a_method_that_names_the_same_day() -> None:
    document = make_document(
        '<head><meta name="date" content="2026-12-04"></head><body><h1>A headline</h1>'
        "<time datetime='2026-12-04T10:00:00Z'></time></body>"
    )
    assert choose(document, article.candidates(document))["published"].value == "2026-12-04T10:00:00+00:00"


def test_page_with_many_stories_in_json_ld_is_not_one_story() -> None:
    items = ",".join(f'{{"@type":"NewsArticle","headline":"Story {i}"}}' for i in range(5))
    document = make_document(f'<script type="application/ld+json">[{items}]</script><h1>Markets</h1>')
    assert choose(document, article.candidates(document))["title"].value == "Markets"


def test_labelled_values() -> None:
    document = make_document(
        "<table><tr><td>Face Value</td><td>10</td></tr><tr><th>ISIN:</th><td>INE000A01001</td></tr>"
        "<tr><td>High</td><td>Low</td><td>Close</td></tr></table><dl><dt>Listing date</dt><dd>4 May 2010</dd></dl>"
        "<div><span>Sector</span> <span>Banks</span></div><div><span>Sector</span> <span>Finance</span></div>"
    )

    def value(name: str) -> str | None:
        found = article.labelled(document, name)
        return found.value if found else None

    assert value("face value") == "10"
    assert value("isin") == "INE000A01001"
    assert value("listing date") == "4 May 2010"
    assert value("high") is None  # a table with three columns: the next cell is not its value
    assert value("sector") is None  # stated twice, with different values
    assert value("market cap") is None


def test_listing() -> None:
    document = make_document(read("listing.html"), "https://news.example/markets")
    rows = [choose(document, row) for row in listing.stories(document)]
    assert [r["title"].value for r in rows][:3] == [
        "Nifty ends higher as banks gain",
        "Rupee steady after policy decision",
        "Oil slips on higher supply hopes",
    ]
    assert len(rows) == 4  # the menu and the footer are left out, and the Hindi headline is kept
    assert rows[0]["url"].value == "https://news.example/2026/12/nifty-ends-higher"
    assert rows[0]["published"].value == "2026-12-04"
    assert rows[2]["summary"].value.startswith("Traders expect")
    assert "published" not in rows[3]


def test_feed_forms() -> None:
    document = make_document(read("feed.xml"), "https://news.example/rss", "text/html")
    rows = [choose(document, row) for row in feed.items(document)]
    assert len(rows) == 3
    assert rows[0]["title"].value == "Nifty ends higher & banks gain"
    assert rows[0]["summary"].value == "Bank shares led the gains."
    assert rows[0]["author"].value == "Asha Rao"
    assert rows[1]["url"].value == "https://news.example/rupee"

    atom = make_document(
        '<feed xmlns="http://www.w3.org/2005/Atom"><entry><title type="html">A &lt;i&gt;b&lt;/i&gt;</title>'
        '<link rel="self" href="/api/1"/><link href="/1"/><author><name>Asha</name></author>'
        "<updated>2026-12-05T00:00:00Z</updated></entry></feed>",
        kind="application/atom+xml",
    )
    row = choose(atom, feed.items(atom)[0])
    assert (row["title"].value, row["url"].value, row["author"].value) == ("A b", "https://news.example/1", "Asha")
    assert "published" not in row  # only an update time is given
    assert all(verify(atom, value) for value in row.values())


def test_discovers_feeds_of_the_same_site_only() -> None:
    document = make_document(
        '<link rel=alternate type="application/rss+xml" href="/feed"><link rel=alternate type="application/rss+xml"'
        ' title="Comments Feed" href="/c"><link rel=alternate type="application/rss+xml" href="https://other.example/f">'
    )
    assert feed.discover(document) == ["https://news.example/feed"]


def test_verification_fails_when_a_value_or_its_page_changes() -> None:
    document = make_document(read("article.html"))
    title = choose(document, article.candidates(document))["title"]
    assert not verify(document, title.model_copy(update={"value": "RBI cuts repo rate"}))
    assert not verify(make_document(read("article.html") + " "), title)
    moved = title.evidence.model_copy(update={"text": "something else"})
    assert not verify(document, title.model_copy(update={"evidence": moved}))
