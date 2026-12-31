"""Run with: python -m unittest -v (no internet connection is used)"""
import gzip
import json
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path

import history as h

HEADER = "Index Name,Index Date,Open Index Value,High Index Value,Low Index Value,Closing Index Value,Points Change,Change(%),Volume\n"
MARKET = {"indices": {"NIFTY": {"weights": {"A": 0.6, "B": 0.4}}, "BANKNIFTY": {"weights": {"B": 1.0}},
                      "SENSEX": {"weights": {"A": 1.0}}}}


def nse(day, nifty=25250.0, points=250.0):
    return HEADER + f"Nifty 50,{day},1,1,1,{nifty},{points},1.0,5\nNifty Next 50,{day},1,1,1,9,1,1,5\nNifty Bank,{day},1,1,1,50500,-500,-1,5\n"


def at(text):
    return datetime.fromisoformat(text + "+05:30")


def empty(**parts):
    return {"version": 1, "sessions": {}, "closed": [], "stories": [], **parts}


def session(change, **more):
    return {index: {"change": change, **more} for index in h.INDICES}


def story(found, url="https://a.example/1"):
    return {"url": url, "found": at(found).isoformat()}


def item(url="https://a.example/1", status="published", **more):
    return {"url": url, "title": "RBI cuts the repo rate", "source_name": "RBI", "summary": "Not to be kept",
            "published": None, "found": "2026-12-28T04:00:00+00:00", "status": status, **more}


def view(*items, now="2026-12-28T04:00:00+00:00"):
    return {"items": list(items), "last_refresh": {"at": now}}


class Stories(unittest.TestCase):
    def test_keeps_what_readers_see_and_no_article_text(self):
        history = empty()
        self.assertEqual(h.add_stories(history, view(item(), item("https://a.example/2", "off_topic"), item("https://a.example/3", "fake"))), 2)
        self.assertNotIn("Not to be kept", json.dumps(history))

    def test_the_size_is_kept_with_the_rating_it_belongs_to(self):
        history = empty()
        h.add_stories(history, view(item(tarkaVerdict="Matters", tarkaSize="about 56 NIFTY points")))
        h.add_stories(history, view(item(tarkaVerdict="Matters", tarkaSize="about 20 NIFTY points")))
        self.assertEqual(history["stories"][0]["tarka"]["size"], "about 56 NIFTY points")

    def test_the_first_rating_stays(self):
        history = empty()
        h.add_stories(history, view(item()))
        h.add_stories(history, view(item(tarkaVerdict="Matters", pramaan="Unverified. No other report."), now="2026-12-28T05:00:00+00:00"))
        h.add_stories(history, view(item(tarkaVerdict="Watch"), now="2026-12-28T06:00:00+00:00"))
        [saved] = history["stories"]
        self.assertEqual(saved["tarka"], {"verdict": "Matters", "at": "2026-12-28T05:00:00+00:00"})
        self.assertEqual(saved["pramaan"]["verdict"], "Unverified")


class Sessions(unittest.TestCase):
    def test_reads_the_official_file(self):
        values = h.read_nse(nse("28-12-2026"), date(2026, 12, 28))
        self.assertEqual(values, {"NIFTY": {"close": 25250.0, "change": 1.0}, "BANKNIFTY": {"close": 50500.0, "change": -0.98}})

    def test_refuses_another_day_and_other_pages(self):
        for text in (nse("24-12-2026"), "<html>Resource not found</html>", "", nse("28-12-2026", nifty="-")):
            self.assertIsNone(h.read_nse(text, date(2026, 12, 28)))

    def test_estimate_uses_the_weights_and_needs_nearly_all_companies(self):
        values = h.estimate({"companies": [{"symbol": "A", "change": 1.0}, {"symbol": "B"}]}, MARKET)
        self.assertEqual(values, {"SENSEX": {"change": 1.0, "estimate": True}})

    def test_official_values_replace_estimates_and_stay(self):
        heatmap = {"date": "2026-12-28", "companies": [{"symbol": "A", "change": 3.0}, {"symbol": "B", "change": 3.0}]}
        history = empty()
        for _ in range(2):
            h.add_sessions(history, heatmap, MARKET, at("2026-12-28T20:00"), lambda url: nse("28-12-2026") if "28122026" in url else None)
            self.assertEqual(history["sessions"]["2026-12-28"]["NIFTY"], {"close": 25250.0, "change": 1.0})
            self.assertEqual(history["sessions"]["2026-12-28"]["SENSEX"], {"change": 3.0, "estimate": True})

    def test_a_day_without_a_file_counts_as_closed_only_after_two_days(self):
        history = empty()
        h.add_sessions(history, None, MARKET, at("2026-12-28T20:00"), lambda url: None)
        self.assertEqual(history["closed"], [])  # no file was ever read, so the address may be wrong
        history["sessions"]["2026-12-24"] = session(1, close=100)
        h.add_sessions(history, None, MARKET, at("2026-12-28T20:00"), lambda url: None)
        self.assertIn("2026-12-25", history["closed"])
        self.assertNotIn("2026-12-26", history["closed"])

    def test_a_failed_download_is_not_a_closed_day_and_estimates_remain(self):
        def fail(url):
            raise h.Unavailable("no connection")
        heatmap = {"date": "2026-12-24", "companies": [{"symbol": "A", "change": 1.0}, {"symbol": "B", "change": 1.0}]}
        history = empty()
        h.add_sessions(history, heatmap, MARKET, at("2026-12-28T20:00"), fail)
        self.assertEqual((history["closed"], list(history["sessions"])), ([], ["2026-12-24"]))

    def test_rests_when_the_heatmap_was_not_read_in_this_run(self):
        for asked, times in (("2026-12-28T19:58", 1), ("2026-12-28T19:44", 0)):
            addresses, heatmap = [], {"date": "2026-12-24", "companies": [], "asked": at(asked).isoformat()}
            h.add_sessions({"sessions": {}, "closed": []}, heatmap, MARKET, at("2026-12-28T20:00"), lambda url: addresses.append(url))
            self.assertEqual(bool(addresses), bool(times))

    def test_does_not_ask_for_today_before_the_close(self):
        asked = []
        h.add_sessions(empty(), None, MARKET, at("2026-12-28T15:29"), lambda url: asked.append(url))
        self.assertFalse([url for url in asked if "28122026" in url])


class Moves(unittest.TestCase):
    def after(self, found, sessions, closed=()):
        history = empty(sessions=sessions, closed=list(closed), stories=[story(found)])
        h.add_moves(history)
        return history["stories"][0].get("after")

    def test_a_session_that_had_closed_is_never_afterwards(self):
        self.assertIsNone(self.after("2026-12-24T15:30", {"2026-12-24": session(1)}))
        self.assertEqual(self.after("2026-12-24T15:29", {"2026-12-24": session(1)})["session"], "2026-12-24")

    def test_marks_stories_found_while_the_market_was_open(self):
        day = {"2026-12-24": session(1)}
        self.assertNotIn("during", self.after("2026-12-24T09:14", day))
        self.assertTrue(self.after("2026-12-24T09:15", day)["during"])

    def test_the_time_in_india_decides(self):
        history = empty(sessions={"2026-12-28": session(1), "2026-12-29": session(2)},
                        stories=[{"url": "u", "found": "2026-12-28T19:00:00+00:00"}])  # 00:30 on the 29th in India
        h.add_moves(history)
        self.assertEqual(history["stories"][0]["after"]["session"], "2026-12-29")

    def test_five_sessions_are_joined_and_wait_until_all_exist(self):
        days = {f"2026-12-{n}": session(1) for n in (21, 22, 23, 24)}
        self.assertNotIn("five", self.after("2026-12-21T08:00", days))
        days["2026-12-28"] = session(1)
        after = self.after("2026-12-21T08:00", days, ["2026-12-25"])
        self.assertEqual(after["five"]["NIFTY"], 5.101)
        self.assertNotIn("unaccounted", after)

    def test_says_when_a_session_may_be_missing(self):
        after = self.after("2026-12-24T18:00", {"2026-12-28": session(1)})
        self.assertEqual(after["unaccounted"], ["2026-12-25"])  # the weekend is not listed

    def test_a_first_day_that_is_missing_is_reported_too(self):
        self.assertEqual(self.after("2026-12-23T08:00", {"2026-12-24": session(1)})["unaccounted"], ["2026-12-23"])


class Earlier(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.backup = self.folder / "story-history.json"

    def test_starts_empty_only_when_the_page_says_there_is_none(self):
        self.assertEqual(h.earlier("https://a.example", self.backup, lambda *a: None)["stories"], [])

    def test_never_starts_again_when_the_page_cannot_be_read(self):
        def fail(*a):
            raise h.Unavailable("no connection")
        for get in (fail, lambda *a: "<html>", lambda *a: '{"version": 2}'):
            with self.assertRaises(RuntimeError):
                h.earlier("https://a.example", self.backup, get)

    def test_the_backup_fills_what_the_page_lost(self):
        self.backup.write_text(json.dumps(empty(stories=[story("2026-12-24T18:00")], closed=["2026-12-25"])), "utf-8")
        self.assertEqual(len(h.earlier("https://a.example", self.backup, lambda *a: None)["stories"]), 1)
        online = json.dumps(empty(stories=[story("2026-12-26T18:00", "https://a.example/2")]))
        both = h.earlier("https://a.example", self.backup, lambda *a: online)
        self.assertEqual((len(both["stories"]), both["closed"]), (2, ["2026-12-25"]))

    def test_two_runs_from_beginning_to_end(self):
        (self.folder / "api" / "heatmap").mkdir(parents=True)
        companies = [{"symbol": s, "change": 1.0} for i in json.loads(h.WEIGHTS.read_text("utf-8"))["indices"].values() for s in i["weights"]]
        (self.folder / "view.json").write_text(json.dumps(view(item(title="₹500 crore order"))), "utf-8")
        options = ["--news", str(self.folder), "--site", str(self.folder), "--previous", "https://a.example/", "--backup", str(self.folder / "copy")]
        saved = self.folder / h.FILE
        for day in ("2026-12-24", "2026-12-28"):
            (self.folder / "api" / "heatmap" / "nifty500").write_text(json.dumps({"date": day, "companies": companies}), "utf-8")
            online = saved.read_text("utf-8") if saved.exists() else None
            h.main(options, lambda url, *a: online if "a.example" in url else None, at("2026-12-28T20:00"))
        result = json.loads(saved.read_text("utf-8"))
        self.assertEqual(result["stories"][0]["after"], {"session": "2026-12-28", "next": dict.fromkeys(h.INDICES, 1.0), "during": True})
        self.assertEqual(result["stories"][0]["title"], "₹500 crore order")


class Months(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.site, self.copy = Path(folder.name) / "site", Path(folder.name) / "copy" / "story-history.json"

    def put(self, history, day, get=lambda *a: None, copy=True):
        return h.put_away(history, self.site, "https://a.example/", self.copy if copy else None, at(day + "T10:00"), get)

    def read(self, month):
        return h.read_history(gzip.decompress((self.site / h.MONTH.format(month)).read_bytes()).decode("utf-8"))["stories"]

    def online(self, address, *a):
        path = self.site / address.removeprefix("https://a.example/")
        return gzip.decompress(path.read_bytes()).decode("utf-8") if path.exists() else None

    def test_finished_stories_move_and_none_is_lost(self):
        history = empty(stories=[story("2026-12-24T18:00", "a"), story("2027-01-02T18:00", "b"), story("2027-01-20T18:00", "c")])
        self.assertEqual(self.put(history, "2027-01-05"), 0)
        self.assertNotIn("months", history)
        self.assertEqual(self.put(history, "2027-01-15"), 1)
        for copy in (True, False):  # the copy of the last update, or the page alone
            history["stories"].append(story("2027-01-01T18:00", f"d{copy}"))
            self.put(history, "2027-01-24", self.online, copy)
            self.assertEqual((history["months"], [s["url"] for s in history["stories"]]), (["2026-12", "2027-01"], ["c"]))
            self.assertEqual([s["url"] for s in self.read("2026-12")], ["a"])
        self.assertEqual({s["url"] for s in self.read("2027-01")}, {"b", "dTrue", "dFalse"})

    def test_a_month_that_cannot_be_read_stops_the_step(self):
        for get in (lambda *a: None, lambda *a: "<html>"):
            with self.assertRaises((h.Unavailable, ValueError)):
                self.put(empty(months=["2026-12"]), "2027-02-20", get)
            self.assertFalse(self.site.exists())


if __name__ == "__main__":
    unittest.main()
