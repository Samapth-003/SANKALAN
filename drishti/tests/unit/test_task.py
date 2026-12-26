import pytest

from drishti import interpret


@pytest.mark.parametrize(
    ("instruction", "fields", "mode", "limit"),
    [
        ("", ("title", "url", "published", "summary"), "auto", None),
        ("Get the latest 10 headlines with their dates", ("title", "published", "url"), "list", 10),
        ("title, author and publication date", ("title", "author", "published"), "auto", None),
        ("Extract the full text of this article", ("body",), "single", None),
        ("Please give me all news titles, links and short descriptions", ("title", "url", "summary"), "list", None),
        ("Find the face value and ISIN", ("face value", "isin"), "auto", None),
        ("5 press releases", ("title", "url"), "list", 5),
        ("title, title, headline", ("title",), "auto", None),
    ],
)
def test_interprets(instruction: str, fields: tuple[str, ...], mode: str, limit: int | None) -> None:
    spec = interpret(instruction)
    assert (spec.fields, spec.mode, spec.limit) == (fields, mode, limit)


def test_says_which_parts_it_does_not_apply() -> None:
    spec = interpret("headlines about inflation since Monday")
    assert spec.fields[0] == "title"
    assert len(spec.notes) == 2
    assert "since Monday" in spec.notes[0]
    assert "about inflation" in spec.notes[1]


def test_falls_back_openly() -> None:
    spec = interpret("the one that my colleague in the other office was talking of")
    assert spec.fields == ("title", "url", "published", "summary")
    assert spec.notes


def test_hostile_length_is_cut() -> None:
    assert len(interpret("a, " * 100_000 + "b" * 100_000).fields) <= 20
