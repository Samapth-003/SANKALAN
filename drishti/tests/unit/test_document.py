import pytest
from conftest import make_document

from drishti import DrishtiError, FailureCategory
from drishti.document import Place, visible_text


def test_decodes_by_header_then_page_then_guess() -> None:
    page = "<html><body><p>caf\u00e9 \u201cquoted\u201d</p></body></html>"
    for body, kind in (
        (page.encode("cp1252"), "text/html; charset=iso-8859-1"),
        (b'<meta charset="windows-1252">' + page.encode("cp1252"), "text/html"),
        (page.encode("cp1252"), "text/html"),
        (page.encode("utf-16"), "text/html"),
        (page.encode("utf-8"), "text/html; charset=nonsense"),
    ):
        assert visible_text(make_document(body, kind=kind).root) == "caf\u00e9 \u201cquoted\u201d"


def test_visible_text_leaves_out_what_a_visitor_does_not_see() -> None:
    document = make_document(
        "<body><p>One<br>two <b>th</b>ree</p><script>x()</script><!-- note --><p hidden>a</p>"
        "<p aria-hidden=true>b</p><p style='visibility: hidden'>c</p><p style='display : none'>d</p>\u202eend</body>"
    )
    assert visible_text(document.root) == "One two three end"


def test_keeps_joiners_that_indian_scripts_need() -> None:
    text = "\u0915\u094d\u200d\u0937"
    assert visible_text(make_document(f"<p>{text}</p>").root) == text


@pytest.mark.parametrize(
    ("body", "kind", "category"),
    [
        (b"%PDF-1.7 damaged", "text/html", FailureCategory.PARSE),
        (b'{"a": ', "application/json", FailureCategory.PARSE),
        (b"[" * 100_000, "text/html", FailureCategory.PARSE),
        (b"", "text/csv", FailureCategory.PARSE),
        (b"some words\nmore words\n", "text/plain", FailureCategory.UNSUPPORTED_CONTENT),
        (b"\x89PNG", "image/png", FailureCategory.UNSUPPORTED_CONTENT),
        (b"", "text/html", FailureCategory.PARSE),
        (b'<!DOCTYPE r [<!ENTITY a "b">]><rss>&a;</rss>', "text/xml", FailureCategory.PARSE),
    ],
)
def test_refuses_what_it_cannot_read(body: bytes, kind: str, category: FailureCategory) -> None:
    with pytest.raises(DrishtiError) as err:
        make_document(body, kind=kind)
    assert err.value.category is category


def test_external_entities_are_not_loaded(tmp_path) -> None:
    secret = tmp_path / "secret"
    secret.write_text("SECRET")
    padding = " " * 30_000  # past the part of the file where the quick check looks
    body = f'<rss><!--{padding}--></rss><!DOCTYPE r [<!ENTITY a SYSTEM "file://{secret}">]><rss><item>&a;</item></rss>'
    assert "SECRET" not in "".join(make_document(body, kind="text/xml").root.itertext())


def test_locates_elements_attributes_and_json() -> None:
    document = make_document(
        '<html><head><script type="application/ld+json">{"a/b": [{"c": "d"}]}</script>'
        '<script type="application/ld+json">{broken</script></head><body><a href="/x">L</a></body></html>'
    )
    script = document.xpath(next(document.root.iter("script")))
    assert document.locate(Place(script, json_pointer="/a~1b/0/c")) == "d"
    assert document.locate(Place(script, json_pointer="/a~1b/7")) is None
    assert document.derive(Place("/html/body/a", "href"), "url") == "https://news.example/x"
    assert document.locate(Place("/html/body/table")) is None
    assert len(document.json_ld) == 1


def test_places_with_names_that_xpath_cannot_write() -> None:
    document = make_document("<body><p>a</p><o:p>b</o:p><div><o:p><b>c</b></o:p></div></body>")
    for text, element in zip("abc", document.root.iter("p", "o:p", "b"), strict=False):
        path = document.xpath(element)
        assert document.locate(Place(path)) is element, (text, path)


def test_base_element_is_used_for_links() -> None:
    document = make_document(
        '<html><head><base href="https://cdn.example/"></head><body><a href="x">L</a></body></html>'
    )
    assert document.derive(Place("/html/body/a", "href"), "url") == "https://cdn.example/x"
