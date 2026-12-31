"""Run with: python -m unittest -v (no internet connection is used)"""
import gzip
import json
import tempfile
import unittest
from pathlib import Path

import record as r


def story(day, at, verdict="Matters", size="about 56 NIFTY points", nifty=0.5, **after):
    url = f"https://a.example/{day}/{at}/{verdict}/{size}"
    return {"url": url, "title": "Oil jumps", "source": "A", "found": at, "tarka": {"verdict": verdict, "at": at, **({"size": size} if size else {})},
            "after": {"session": day, "next": {"NIFTY": nifty}, **after}}


def history(*days):
    return {"version": 1, "updated": "2027-01-10T00:00:00+00:00", "closed": [], "stories": [],
            "sessions": {d: {"NIFTY": {"change": c}, "BANKNIFTY": {"change": c}, "SENSEX": {"change": c, "estimate": True}} for d, c in days}}


class Record(unittest.TestCase):
    def test_only_ratings_from_before_the_opening_count(self):
        before, during = story("2026-12-30", "2026-12-30T03:44:59+00:00"), story("2026-12-30", "2026-12-30T03:45:00+00:00")
        gap = story("2026-12-30", "2026-12-29T12:00:00+00:00", unaccounted=["2026-12-29"])
        [day] = r.record(history(("2026-12-30", -0.8)), [before, during, gap, {"url": "x", "title": "Not rated"}])["days"]
        self.assertEqual((day["count"], day["NIFTY"], day["size"]), ({"Matters": 1}, -0.8, 56))

    def test_a_day_without_matters_is_kept_and_has_the_size_zero(self):
        [day] = r.record(history(("2026-12-30", 0.0)), [story("2026-12-30", "2026-12-30T01:00:00+00:00", "Watch", "", 0.0)])["days"]
        self.assertEqual((day["count"], day["size"], day["stories"]), ({"Watch": 1}, 0, []))

    def test_a_rating_from_before_sizes_were_kept_has_none(self):
        [day] = r.record(history(("2026-12-30", 0.1)), [story("2026-12-30", "2026-12-30T01:00:00+00:00", size="")])["days"]
        self.assertNotIn("size", day)

    def test_a_size_in_bank_nifty_points_is_not_read_as_nifty_points(self):
        self.assertIsNone(r.points(story("d", "t", size="about 30 Bank Nifty points")))

    def test_the_comparison_waits_for_enough_days(self):
        days = [{"size": 60, "NIFTY": -2.0}] * 10 + [{"size": 20, "NIFTY": 1.0}] * 10
        self.assertEqual(r.compare(days), {"larger": {"days": 10, "move": 2.0}, "others": {"days": 10, "move": 1.0}})
        self.assertIsNone(r.compare(days[1:]))
        self.assertIsNone(r.compare([{"NIFTY": 1.0}] * 40))
        self.assertIsNone(r.compare([{"size": 60, "NIFTY": 1.0}] * 40))      # always the same size: nothing to compare

    def test_reads_the_finished_months_and_lists_headlines_only_for_the_last_days(self):
        names = [f"2026-12-{d:02}" for d in (21, 22, 23, 24, 28, 29)]
        stories = [story(d, d + "T01:00:00+00:00") for d in names]
        with tempfile.TemporaryDirectory() as folder:
            site = Path(folder)
            (site / "api").mkdir()
            (site / "api/story-history-2026-12.json.gz").write_bytes(gzip.compress(json.dumps({"version": 1, "stories": stories[:2]}).encode()))
            (site / r.FILE).write_text(json.dumps(history(*[(d, 0.5) for d in names]) | {"stories": stories[2:], "months": ["2026-12"]}))
            r.main(["--site", folder])
            days = json.loads((site / r.RECORD).read_text("utf-8"))["days"]
        self.assertEqual([d["day"] for d in days], names[::-1])
        self.assertEqual(["stories" in d for d in days], [True] * 5 + [False])


if __name__ == "__main__":
    unittest.main()
