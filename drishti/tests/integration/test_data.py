"""JSON, CSV and PDF, from download to checked result."""

import json

import pytest
from conftest import Site
from fpdf import FPDF

from drishti import Drishti, Settings, Status
from drishti.models import Method

FILINGS = [
    {
        "symbol": "ABC", "sm_name": "Abc Industries Limited", "desc": "Trading Window", "dt": "26122026131336",
        "attchmntFile": "https://files.example/abc.pdf", "an_dt": "26-Dec-2026 13:13:36", "seq_id": 7,
        "attchmntText": "Abc Industries Limited has informed the Exchange about closure of the trading window",
    },
    {
        "symbol": "XYZ", "sm_name": "Xyz Limited", "desc": "Press Release", "dt": "26122026120000",
        "attchmntFile": "https://files.example/xyz.pdf", "an_dt": "26-Dec-2026 12:00:00", "seq_id": 6,
        "attchmntText": "Xyz Limited has informed the Exchange about a press release dated December 26, 2026",
    },
]  # fmt: skip


def test_list_of_filings(site: Site, engine: Drishti) -> None:
    site.add("/api", json.dumps(FILINGS), "application/json")
    result = engine.extract(site.url + "/api", "title, link, date, summary, symbol and sm name")
    assert (result.status, result.method, len(result.records)) == (Status.OK, Method.DATA, 2)
    first = result.records[0]
    assert {k: v.value for k, v in first.fields.items()} == {
        "title": "Trading Window",
        "url": "https://files.example/abc.pdf",
        "summary": "Abc Industries Limited has informed the Exchange about closure of the trading window",
        "symbol": "ABC",
        "sm name": "Abc Industries Limited",
    }
    assert first.published is not None
    assert (first.published.value, first.published.timezone_stated) == ("2026-12-26T13:13:36", False)
    assert first.published.evidence.json_pointer == "/0/an_dt"
    assert first.published.evidence.xpath is None


def test_list_inside_an_object_is_found_among_others(site: Site, engine: Drishti) -> None:
    data = {
        "menu": [{"name": f"Section {i}", "id": i} for i in range(30)],
        "data": {"news": [
            {"headline": "Rates <b>held</b> &amp; steady", "webUrl": "/a/1", "image": "https://x.example/a.jpg",
             "updatedAt": "2026-12-27T00:00:00Z", "publishedAt": "2026-12-26T00:00:00Z",
             "authors": [{"name": "A. Rao"}]},
            {"headline": "Exports rise in November", "webUrl": "/a/2", "updatedAt": "2026-12-27T00:00:00Z"},
        ]},
    }  # fmt: skip
    site.add("/api", json.dumps(data), "text/html")
    result = engine.extract(site.url + "/api", "headlines, dates and authors")
    first, second = result.records
    assert first.fields["url"].value == site.url + "/a/1"
    assert first.fields["author"].value == "A. Rao"
    assert first.published is not None
    assert first.published.value == "2026-12-26T00:00:00+00:00"
    assert second.published is None  # an update time is not a publication time


def test_one_object_and_data_without_stories(site: Site, engine: Drishti) -> None:
    site.add(
        "/one", '{"title": "A single notice", "isin": "INE000A01001", "price": 12.5, "live": true}', "application/json"
    )
    result = engine.extract(site.url + "/one", "title, isin, price, live")
    assert {k: v.value for k, v in result.records[0].fields.items()} == {
        "title": "A single notice", "isin": "INE000A01001", "price": "12.5",
    }  # fmt: skip
    for body in ("[]", "[1, 2]", "{}", "null", '"text"', "7"):
        site.add("/none", body, "application/json")
        assert engine.extract(site.url + "/none", "headlines").status is Status.MISSING


def test_csv(site: Site, engine: Drishti) -> None:
    site.add(
        "/a.csv", 'Headline;Date;Link;Sector\n"Steel; iron up";4 Dec 2026;/s/1;Metals\n\nRates held;;/s/2\n', "text/csv"
    )
    result = engine.extract(site.url + "/a.csv", "headline, date, link and sector")
    assert [r.fields["title"].value for r in result.records] == ["Steel; iron up", "Rates held"]
    assert result.records[0].fields["sector"].value == "Metals"
    assert result.records[0].fields["sector"].evidence.json_pointer == "/0/Sector"
    assert [m.field for m in result.records[1].missing] == ["published", "sector"]
    site.add("/b", "title,date\nOne story here,2026-12-04\nAnother story,2026-12-05\n", "text/plain")
    assert len(engine.extract(site.url + "/b", "titles").records) == 2


def make_pdf(
    pages: int = 3, title: str = "Directions on the capital buffers of regional lenders in the coming year"
) -> bytes:
    pdf = FPDF()
    pdf.set_auto_page_break(False)
    for number in range(pages):
        pdf.add_page()
        pdf.set_font("Helvetica", size=8)
        pdf.cell(0, 6, "Central Office, Department of Regulation", new_x="LMARGIN", new_y="NEXT")
        if number == 0:
            pdf.set_font("Helvetica", size=11)
            pdf.cell(0, 8, "December 24, 2026", new_x="LMARGIN", new_y="NEXT")
            pdf.set_font("Helvetica", "B", 20)
            pdf.multi_cell(0, 10, title, new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", size=11)
        pdf.multi_cell(0, 6, f"Part {number + 1}. " + "Lenders must hold the buffer from the first day of April. " * 6)
        pdf.set_y(-25)
        pdf.cell(0, 6, f"Page {number + 1} of {pages}")
    return bytes(pdf.output())


def test_pdf(site: Site, engine: Drishti) -> None:
    site.add("/a.pdf", make_pdf(), "application/pdf")
    result = engine.extract(site.url + "/a.pdf", "title, date and full text")
    assert (result.status, result.method) == (Status.OK, Method.PDF)
    record = result.records[0]
    assert record.fields["title"].value == "Directions on the capital buffers of regional lenders in the coming year"
    assert record.fields["title"].evidence.page == 1
    assert record.published is not None
    assert record.published.value == "2026-12-24"
    body = record.fields["body"].value
    assert "Part 3. Lenders must hold" in body
    assert "Page 2 of 3" not in body
    assert "Central Office" not in body
    assert result.validation.fields_rejected == 0


def test_pdf_limits_and_pictures(site: Site, settings: Settings) -> None:
    blank = FPDF()
    blank.add_page()
    site.add("/blank.pdf", bytes(blank.output()), "application/pdf")
    site.add("/long.pdf", make_pdf(5), "application/pdf")
    with Drishti(settings.model_copy(update={"pdf_pages": 2})) as engine:
        empty = engine.extract(site.url + "/blank.pdf", "title and full text")
        assert empty.status is Status.MISSING
        assert "pictures" in empty.warnings[0]
        long = engine.extract(site.url + "/long.pdf", "full text")
        assert "first 2 of 5" in long.warnings[0]


def test_filing_text_comes_from_its_pdf(site: Site, engine: Drishti) -> None:
    site.add("/api", json.dumps([{"title": "Capital buffers", "file": "/a.pdf"}] * 1), "application/json")
    site.add("/a.pdf", make_pdf(), "application/pdf")
    result = engine.extract(site.url + "/api", "latest 5 filings: title, date and full text", details=5)
    record = result.records[0]
    assert record.fields["title"].value == "Capital buffers"
    assert record.fields["body"].evidence.source_url == site.url + "/a.pdf"
    assert record.published is not None


@pytest.mark.parametrize("cut", [100, 1000, 5000])
def test_damaged_pdf(site: Site, engine: Drishti, cut: int) -> None:
    whole = make_pdf()
    for body in (whole[:cut], whole[:cut] + b"\x00" * 200 + whole[cut + 200 :]):
        site.add("/a.pdf", body, "application/pdf")
        assert "internal" not in [e.category for e in engine.extract(site.url + "/a.pdf", "title, full text").errors]


def test_story_page_that_shows_a_pdf(site: Site, engine: Drishti) -> None:
    page = "<h1>Order in the matter of some lenders</h1><iframe src='/viewer/?file={}'></iframe>"
    site.add("/order", page.format(site.url + "/a.pdf"))
    site.add("/a.pdf", make_pdf(), "application/pdf")
    record = engine.extract(site.url + "/order", "title and full text of this order").records[0]
    assert record.fields["title"].value == "Order in the matter of some lenders"
    assert "Lenders must hold" in record.fields["body"].value
    assert record.fields["body"].evidence.source_url == site.url + "/a.pdf"

    blank = FPDF()
    blank.add_page()
    site.add("/a.pdf", bytes(blank.output()), "application/pdf")
    record = engine.extract(site.url + "/order", "title and full text of this order").records[0]
    assert "pictures" in record.missing[0].reason


def test_rows_of_data_are_part_of_the_text(site: Site, engine: Drishti) -> None:
    site.add(
        "/x",
        "<h1>Auction of state securities</h1><div><p>The states below offer stock for 100 crore rupees.</p>"
        "<table><tr><th>State</th><th>Amount</th></tr><tr><td>Delhi</td><td>500</td></tr></table></div>",
    )
    body = engine.extract(site.url + "/x", "full text of this article").records[0].fields["body"].value
    assert body.endswith("State | Amount\nDelhi | 500")
