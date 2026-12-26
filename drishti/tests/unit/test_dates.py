import pytest

from drishti.dates import parse


@pytest.mark.parametrize(
    ("text", "value", "precision", "zone"),
    [
        ("2026-12-04", "2026-12-04", "date", False),
        ("2026-12-04T10:05:00+05:30", "2026-12-04T04:35:00+00:00", "datetime", True),
        ("2026-12-04T10:05:00Z", "2026-12-04T10:05:00+00:00", "datetime", True),
        ("2026-12-04 10:05:00 +0530", "2026-12-04T04:35:00+00:00", "datetime", True),
        ("2026-12-04T10:05", "2026-12-04T10:05:00", "datetime", False),
        ("Fri, 04 Dec 2026 16:10:00 +0530", "2026-12-04T10:40:00+00:00", "datetime", True),
        ("Fri, 04 Dec 2026 16:10:00 GMT", "2026-12-04T16:10:00+00:00", "datetime", True),
        ("04 Dec 2026 16:10:00", "2026-12-04T16:10:00", "datetime", False),
        ("December 4, 2026", "2026-12-04", "date", False),
        ("4th December 2026", "2026-12-04", "date", False),
        ("Published: Friday, 4 Dec 2026, 9:05 p.m. IST", "2026-12-04T15:35:00+00:00", "datetime", True),
        ("Dec 04, 2026 12:30 AM", "2026-12-04T00:30:00", "datetime", False),
        ("24 Dec, 2026 +0530", "2026-12-24", "date", False),
        ("NEW DELHI, November 18, 2026", "2026-11-18", "date", False),
        ("12/21/2026", "2026-12-21", "date", False),
        ("21.12.2026", "2026-12-21", "date", False),
        ("12/12/2026", "2026-12-12", "date", False),
        ("04-Dec-2026 18:20:11", "2026-12-04T18:20:11", "datetime", False),
    ],
)
def test_reads(text: str, value: str, precision: str, zone: bool) -> None:
    found = parse(text)
    assert found is not None
    assert (found.value, found.precision, found.timezone_stated) == (value, precision, zone)


@pytest.mark.parametrize(
    "text",
    [
        "", "today", "2 hours ago", "03/04/2026", "2026-13-40", "13/14/2026", "31/02/2026",
        "31 February 2026", "Smarch 4, 2026", "4 December",
        "Updated: 4 December 2026", "The bank met on 4 December 2026", "4 December 2026 and later",
        "4 December 2026 25:00", "4 December 2026 13:00 pm", "4 December 2026 10:00 XYZ", "x" * 500,
        "0001-01-01T00:00:00+05:30",
    ],
)  # fmt: skip
def test_does_not_guess(text: str) -> None:
    assert parse(text) is None
