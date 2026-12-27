import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from sample import sites
from sankalan import extract, fetch, judge
from sankalan.server import App, BadSettings, clean_settings, make_server, site_of
from sankalan.store import Store

SAMPLE_TOPICS = json.loads((Path(__file__).parent.parent / "sample" / "topics.json").read_text("utf-8"))
DEFAULTS = json.loads((Path(__file__).parent.parent / "defaults.json").read_text("utf-8"))
NOW = datetime(2026, 1, 10, 12, tzinfo=timezone.utc)


def news(id, source, title, summary="", hours=1, **more):
    when = (NOW - timedelta(hours=hours)).isoformat()
    return {"id": id, "source": source, "url": f"https://x/{id}", "title": title, "summary": summary,
            "published": when, "found": when, "choice": None, **more}


def source(id, trust, kind="news"):
    return {"id": id, "name": id.title(), "trust": trust, "kind": kind, "site": id}


SOURCES = [source("good", "high"), source("okay", "medium"), source("other", "medium"),
           source("poor", "low"), source("facts", "high", "checker"), source("nse", "high", "filings"), source("bse", "high", "filings")]
TOPICS = [{"name": "Tools", "keywords": ["AI", "database"], "ignore": ["football"]}]


def judged(*items, topics=TOPICS):
    return {i["id"]: i for i in judge.judge_all(list(items), SOURCES, topics, NOW)}


class Extract(unittest.TestCase):
    def test_rss_with_markup_and_tracking(self):
        got = extract.parse_feed(b"""<rss><channel><item><title>A &amp; B</title><link>https://n.com/a?id=1&amp;utm_source=x</link>
            <description><![CDATA[<p>Hello <b>there</b>.</p><script>bad()</script>]]></description>
            <pubDate>Sat, 10 Jan 2026 10:00:00 +0530</pubDate></item></channel></rss>""", "https://n.com/f")
        self.assertEqual(got, [{"title": "A & B", "url": "https://n.com/a?id=1", "summary": "Hello there.",
                                "published": "2026-01-10T04:30:00+00:00"}])

    def test_a_summary_that_repeats_the_headline_is_left_out(self):
        got = extract.parse_feed(b"<rss><channel><item><title>Fed issues statement</title><link>https://n.com/a</link>"
                                 b"<description>Fed issues statement</description></item></channel></rss>", "https://n.com/f")
        self.assertEqual(got[0]["summary"], "")

    def test_unsafe_links_and_entities_are_refused(self):
        bad = b"<rss><channel><item><title>T</title><link>javascript:alert(1)</link></item></channel></rss>"
        self.assertEqual(extract.parse_feed(bad, "https://n.com/f"), [])
        self.assertIsNone(extract.parse_feed(b'<!DOCTYPE x [<!ENTITY a "b">]><rss/>', "https://n.com/f"))

    def test_programme_names_are_not_stories(self):
        self.assertFalse(extract.is_story({"title": "Tech Life"}))
        self.assertTrue(extract.is_story({"title": "Bank chief resigns"}))

    def test_paid_releases_are_not_stories(self):
        for start, kept in (("VMPL Gurugram (Haryana) [India], December 26: ", False), ("NewsVoir Pune [India], December 26: ", False),
                            ("New Delhi [India], December 26 (ANI): ", True)):
            self.assertEqual(extract.is_story({"title": "New loans for small businesses", "summary": start + "Text"}), kept)

    def test_long_feeds_are_read_as_far_as_the_setting_says(self):
        feed = "<rss><channel>" + "".join(
            f"<item><title>Markets story number {n}</title><link>https://x.com/{n}</link></item>" for n in range(90)) + "</channel></rss>"
        with mock.patch.object(extract, "fetch", return_value=("https://x.com/feed", feed.encode(), "text/xml")):
            self.assertEqual([len(extract.extract("https://x.com/feed")), len(extract.extract("https://x.com/feed", limit=100))], [40, 90])

    def test_an_empty_list_is_asked_for_again(self):
        def answers(*bodies):
            return mock.patch.object(extract, "fetch", side_effect=[("https://x.com/feed", b, "text/xml") for b in bodies])
        full = b"<rss><item><title>RBI holds the repo rate</title><link>https://x.com/1</link></item></rss>"
        with mock.patch.object(extract, "EMPTY_WAIT", 0):
            with answers(b"<rss/>", full):
                self.assertEqual(len(extract.extract("https://x.com/feed")), 1)
            with answers(b"<rss/>", b"<rss/>"), self.assertRaises(fetch.FetchError):
                extract.extract("https://x.com/feed")

    def test_bad_dates(self):
        for text in ("", "yesterday", "0001-01-01T00:00:00+14:00"):
            self.assertIsNone(extract.parse_date(text))

    def test_page_headlines_and_article(self):
        page = extract.read_page(b"""<nav><h3><a href=/about>About us and everyone here</a></h3></nav>
            <a href=/one><img src=x><span>Politics</span><h3>A headline inside a link here</h3></a>
            <h2><a href=/two>Another headline of good length</a></h2><h2><a href=https://ads.com/x>Buy this lovely thing today now</a></h2>""")
        self.assertEqual([(i["title"], i["url"]) for i in extract.headline_links(page, "https://n.com/")],
                         [("A headline inside a link here", "https://n.com/one"), ("Another headline of good length", "https://n.com/two")])
        article = extract.read_page(b"""<meta name=description content="Short."><script type="application/ld+json">
            {"@graph":[{"@type":"NewsArticle","datePublished":"2026-01-02T03:04:05Z"}]}</script>""")
        self.assertEqual(extract.article_details(article), ("Short.", "2026-01-02T03:04:05+00:00"))


    def test_indian_times_and_filings(self):
        self.assertEqual(extract.parse_date("Fri, 25 Dec 2026 18:30:00", extract.INDIA), "2026-12-25T13:00:00+00:00")
        self.assertEqual(extract.parse_date("Fri, 25 Dec 2026 18:30:00 IST"), "2026-12-25T13:00:00+00:00")
        got = extract.parse_filings(json.dumps([{"symbol": "TCS", "sm_name": "Tata Consultancy Services", "desc": "Dividend",
            "attchmntText": "Declared", "attchmntFile": "https://a.in/x.pdf", "exchdisstime": "25-Dec-2026 18:30:00"}, {}]).encode(), "https://a.in/")
        self.assertEqual(got, [{"title": "Tata Consultancy Services: Dividend", "url": "https://a.in/x.pdf",
                                "summary": "Declared", "published": "2026-12-25T13:00:00+00:00"}])
        self.assertIsNone(extract.parse_filings(b"<html>", "https://a.in/"))


class Judge(unittest.TestCase):
    def test_trust_and_second_source(self):
        got = judged(news(1, "good", "New AI rules agreed in capital"), news(2, "okay", "Database firm hires new chief"),
                     news(3, "okay", "Acme AI model beats records in chess"), news(4, "other", "Acme AI model beats chess records"))
        self.assertEqual([got[n]["status"] for n in (1, 2)], ["published", "unsure"])
        self.assertEqual(sorted(got[n]["status"] for n in (3, 4)), ["duplicate", "published"])
        lead = got[3] if got[3]["status"] == "published" else got[4]
        self.assertEqual(len(lead["also"]), 1)

    def test_warning_signs(self):
        got = judged(news(1, "okay", "SHOCKING!! AI eats homework", "Share this before it gets deleted"))
        self.assertEqual(got[1]["status"], "fake")

    def test_low_trust_websites_do_not_back_each_other_up(self):
        got = judged(news(1, "okay", "Acme AI model beats records in chess"), news(2, "poor", "Acme AI model beats records in chess"))
        self.assertEqual(got[1]["status"], "unsure")

    def test_fact_check_overrules_trust(self):
        got = judged(news(1, "good", "AI will replace every teacher in Norway"),
                     news(2, "facts", "False: AI will not replace every teacher in Norway"))
        self.assertEqual(got[1]["status"], "fake")
        self.assertNotIn(2, got)

    def test_same_story_in_other_words(self):
        self.assertTrue(judge.same_story(judge.words("Sale of Meta smart glasses banned in Netherlands"), judge.words(
            "Dutch court bans sale of Meta 'pervert glasses,' citing public privacy risks")))
        self.assertFalse(judge.same_story(judge.words("KFC Japan warns of data breach affecting customers"), judge.words(
            "Singapore healthcare data breach impacts 1.1 million people")))

    def test_one_website_with_the_same_headline_twice(self):
        got = judged(news(1, "good", "AI rules agreed"), news(2, "good", "AI rules agreed", hours=2), news(3, "nse", "AI Works: Update"),
                     news(4, "nse", "AI Works: Update"))
        self.assertEqual([got[n]["status"] for n in (1, 2, 3, 4)], ["published", "duplicate", "published", "published"])

    def test_topics(self):
        got = judged(news(1, "good", "Minister said it would rain"), news(2, "good", "AI picks football team"))
        self.assertEqual([i["status"] for i in got.values()], ["off_topic"] * 2)

    def test_filings_count_by_title_and_are_never_merged(self):
        got = judged(news(1, "nse", "Acme Power Limited: Trading window", "Under AI rules"), news(2, "nse", "AI Works India Limited: Dividend"),
                     news(3, "bse", "AI Works India Limited (500001)"))
        self.assertEqual([got[n]["status"] for n in (1, 2, 3)], ["off_topic", "published", "published"])

    def test_a_person_decides(self):
        got = judged(news(1, "poor", "Rain tomorrow", choice="publish"), news(2, "good", "AI news", choice="hide"))
        self.assertEqual([got[1]["status"], got[2]["status"]], ["published", "hidden"])

    def test_hiding_a_story_hides_its_copies(self):
        got = judged(news(1, "good", "Acme AI model beats records in chess", choice="hide"),
                     news(2, "other", "Acme AI model beats chess records"), news(3, "good", "AI rules agreed in capital"))
        self.assertEqual([got[n]["status"] for n in (1, 2, 3)], ["hidden", "hidden", "published"])
        got = judged(news(1, "good", "Acme AI model beats records in chess", choice="hide"),
                     news(2, "other", "Acme AI model beats chess records", choice="publish"))
        self.assertEqual(got[2]["status"], "published")

    def test_no_date_and_future_date(self):
        got = judged(news(1, "good", "AI one", published=None), news(2, "good", "AI two", hours=-100))
        self.assertEqual([got[1]["score"], got[2]["score"]], [70, 55])


class Safety(unittest.TestCase):
    def test_addresses(self):
        with mock.patch.dict(os.environ, {"SANKALAN_ALLOW_PRIVATE": ""}):
            for url in ("file:///etc/passwd", "ftp://x.com", "http://127.0.0.1/", "http://10.0.0.1/", "http://[::1]/", "nonsense"):
                with self.assertRaises(fetch.FetchError):
                    fetch.check_url(url)

    def test_settings_are_checked(self):
        good = clean_settings(DEFAULTS)
        self.assertEqual(len(good["sources"]), len(DEFAULTS["sources"]))
        for change in ({"team": ""}, {"sources": [{"name": "x"}]}, {"topics": [{"name": "x", "keywords": []}]},
                       {"sources": [{**DEFAULTS["sources"][0], "read": 0}]}, {"sources": [{**DEFAULTS["sources"][0], "read": "all"}]},
                       {"sources": [{**DEFAULTS["sources"][0], "every": -5}]},
                       {"refresh_minutes": "soon"}, {"sources": DEFAULTS["sources"][:1] * 2}, {"topics": None}):
            with self.assertRaises(BadSettings):
                clean_settings({**DEFAULTS, **change})

    def test_site_names(self):
        self.assertEqual(site_of("https://feeds.bbci.co.uk/x"), "bbci.co.uk")
        self.assertEqual(site_of("https://www.snopes.com/feed"), "snopes.com")


class WholeApp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.enterClassContext(mock.patch.dict(os.environ, {"SANKALAN_ALLOW_PRIVATE": "1"}))
        folder = cls.enterClassContext(tempfile.TemporaryDirectory())
        cls.settings = clean_settings(sites.settings(sites.start(), SAMPLE_TOPICS))
        cls.app = App(Store(folder + "/t.db", cls.settings))
        cls.addClassCleanup(cls.app.store.db.close)  # Windows cannot delete a file that is still open
        cls.app.refresh()
        cls.server = make_server(cls.app, port=0)
        cls.addClassCleanup(cls.server.server_close)
        cls.addClassCleanup(cls.server.shutdown)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    def call(self, path, body=None, **headers):
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(f"http://127.0.0.1:{self.server.server_port}{path}", data,
                                     {"Content-Type": "application/json", **headers})
        try:
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req) as reply:
                return reply.status, reply.read()
        except urllib.error.HTTPError as err:
            return err.code, err.read()

    def items(self):
        return {i["title"]: i for i in json.loads(self.call("/api/view")[1])["items"]}

    def test_every_website_is_read(self):
        report = self.app.store.get("last_refresh")["sources"]
        self.assertEqual([r["count"] for r in report.values()], [len(s[1]) for s in sites.SITES.values()])
        self.assertFalse([r for r in report.values() if r["error"]])

    def test_the_right_stories_come_out(self):
        got = self.items()
        status = lambda start: next(i["status"] for t, i in got.items() if t.startswith(start))
        self.assertEqual(status("Critical vulnerability"), "published")
        self.assertEqual(status("Kestrel web server"), "duplicate")
        self.assertEqual(status("SHOCKING"), "fake")
        self.assertEqual(status("Open source software to be banned"), "fake")
        self.assertEqual(status("Harbour bridge"), "off_topic")
        self.assertEqual(status("Ransomware"), "unsure")
        self.assertIsNotNone(next(i for t, i in got.items() if t.startswith("Ransomware"))["published"])

    def test_choice_survives_a_refresh(self):
        item = next(i for t, i in self.items().items() if t.startswith("Food prices"))
        self.assertEqual(self.call("/api/choose", {"id": item["id"], "choice": "publish"})[0], 200)
        self.app.refresh()
        self.assertEqual(self.items()[item["title"]]["status"], "published")
        self.call("/api/choose", {"id": item["id"], "choice": None})
        self.assertEqual(self.items()[item["title"]]["status"], "off_topic")

    def test_requests_from_elsewhere_are_refused(self):
        self.assertEqual(self.call("/api/view", Host="evil.com")[0], 403)
        self.assertEqual(self.call("/api/refresh", {}, Origin="https://evil.com")[0], 403)
        self.assertEqual(self.call("/../run.py")[0], 404)
        self.assertEqual(self.call("/api/settings", {"team": "x"})[0], 400)

    def test_malformed_requests_get_an_answer(self):
        self.assertEqual(self.call("/api/refresh", {}, Origin="http://[")[0], 403)
        for id in (10**30, -1, 0, True, 1.5, "1", None):
            self.assertEqual(self.call("/api/choose", {"id": id, "choice": None})[0], 400, id)

    def test_unchanged_view_is_not_sent_twice(self):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.server.server_port}/api/view") as reply:
            tag = reply.headers["ETag"]
        self.assertEqual(self.call("/api/view", **{"If-None-Match": tag}), (304, b""))

    def test_a_failed_refresh_does_not_stop_the_timer(self):
        app = App(Store(tempfile.mkdtemp() + "/t.db", self.settings))
        calls = []

        def refresh():
            calls.append(1)
            app.wake.set()
            if len(calls) == 3:
                raise SystemExit
            raise RuntimeError("disk full")

        app.refresh = refresh
        with self.assertLogs("sankalan", "ERROR"), self.assertRaises(SystemExit):
            app.run_timer()
        self.assertEqual(len(calls), 3)

    def test_one_broken_website_does_not_stop_the_rest(self):
        broken = dict(self.settings["sources"][0], id="b", url="http://127.0.0.1:9/")
        folder = tempfile.mkdtemp()
        app = App(Store(folder + "/b.db", {**self.settings, "sources": [broken, self.settings["sources"][1]]}))
        app.refresh()
        report = app.store.get("last_refresh")["sources"]
        self.assertTrue(report["b"]["error"])
        self.assertEqual(len(app.store.items()), 4)


class PlainFiles(unittest.TestCase):
    """The page without a server."""

    def test_only_missing_summaries_are_filled_in(self):
        with tempfile.TemporaryDirectory() as folder:
            store = Store(folder + "/s.db", {})
            store.add_items("a", [{"url": f"https://bank.example//press/{n}", "title": "Notice", "summary": text, "published": None}
                                  for n, text in enumerate(("", "Notice", "Its own words"))])
            store.add_summaries({f"https://bank.example/press/{n}": "Rates go up." for n in range(3)})
            self.assertEqual(sorted(i["summary"] for i in store.items()), ["Its own words", "Rates go up.", "Rates go up."])
            store.add_items("a", [{"url": "https://bank.example//press/0", "title": "Notice", "summary": "", "published": None}])
            self.assertNotIn("", [i["summary"] for i in store.items()])  # the next refresh keeps it
            store.db.close()

    def test_a_missing_or_broken_summary_file_changes_nothing(self):
        import publish
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(publish.written_summaries(folder + "/none.json"), {})
            Path(folder, "bad.json").write_text("[1]", "utf-8")
            self.assertEqual(publish.written_summaries(folder + "/bad.json"), {})
            Path(folder, "good.json").write_text('{"https://a.eu/1": "Up <b>now</b><script>x()</script>"}', "utf-8")
            self.assertEqual(publish.written_summaries(folder + "/good.json"), {"https://a.eu/1": "Up now"})

    def test_a_feed_that_was_left_behind_is_reported(self):
        from sankalan import server
        def story(day):
            return {"url": "https://x.example/" + str(day), "title": "Nifty ends higher", "summary": "", "published": day}
        for days, error in ((["2024-04-23T10:00:00+00:00", "2024-04-24T10:00:00+00:00"], "Its newest story is from 2024-04-24"),
                            (["2024-04-23T10:00:00+00:00", None], None), ([], None)):
            with tempfile.TemporaryDirectory() as folder:
                store = Store(folder + "/news.db", clean_settings({**DEFAULTS, "sources": DEFAULTS["sources"][:1]}))
                with mock.patch.object(server, "extract", lambda *_: [story(day) for day in days]):
                    App(store).refresh()
                self.assertEqual([r["error"] for r in store.get("last_refresh")["sources"].values()], [error])
                store.db.close()

    def test_some_websites_are_read_less_often(self):
        from sankalan import server
        with tempfile.TemporaryDirectory() as folder:
            store = Store(folder + "/news.db", clean_settings({**DEFAULTS, "sources": [{**s, "every": e} for s, e in zip(DEFAULTS["sources"], (0, 30))]}))
            always, seldom = (s["id"] for s in store.get("settings")["sources"])
            read = []
            with mock.patch.object(server, "extract", lambda url, *_: read.append(url) or []):
                app = App(store)
                app.refresh()
                app.refresh()
                self.assertEqual((read.count(always), read.count(seldom)), (2, 1))
                report = store.get("last_refresh")
                report["sources"][seldom]["asked"] = "2026-01-01T00:00:00+00:00"
                store.set("last_refresh", report)
                app.refresh()
                self.assertEqual((read.count(always), read.count(seldom)), (3, 2))
            store.db.close()

    def test_second_run_keeps_earlier_stories(self):
        import publish
        with mock.patch.dict(os.environ, {"SANKALAN_ALLOW_PRIVATE": "1"}), tempfile.TemporaryDirectory() as out:
            settings = clean_settings(sites.settings(sites.start(), SAMPLE_TOPICS))
            first = publish.publish(out, settings, None, "https://github.com/x")
            state = json.loads(Path(out, "state.json").read_text("utf-8"))
            old = dict(state["items"][0], id=999, url="https://old.example/1", title="An older story about a data breach")
            state["items"].append(old)
            second = publish.publish(out, settings, state)
            self.assertEqual(len(second["items"]), len(first["items"]) + 1)
            self.assertIn(old["title"], [i["title"] for i in second["items"]])
            self.assertIn("static.js", Path(out, "index.html").read_text("utf-8"))
            broken = {**settings, "sources": [dict(settings["sources"][0], id="b", url="http://127.0.0.1:9/")]}
            before = Path(out, "view.json").read_bytes()
            with self.assertRaises(RuntimeError):
                publish.publish(out, broken, state)
            self.assertEqual(Path(out, "view.json").read_bytes(), before)


class SignIn(WholeApp):
    """The same app with a password."""

    test_every_website_is_read = test_the_right_stories_come_out = test_choice_survives_a_refresh = None
    test_requests_from_elsewhere_are_refused = test_one_broken_website_does_not_stop_the_rest = None
    test_unchanged_view_is_not_sent_twice = test_a_failed_refresh_does_not_stop_the_timer = None

    def test_sign_in(self):
        self.app.password = "a long team password"
        self.assertEqual(self.call("/healthz", Host="anything")[0], 200)
        self.assertIn(b"Team password", self.call("/")[1])
        for path, body in (("/api/view", None), ("/app.js", None), ("/api/refresh", {}), ("/api/settings", {}), ("/api/choose", {})):
            self.assertEqual(self.call(path, body)[0], 401, path)
        with mock.patch("sankalan.server.time.sleep"):
            for wrong in ({"password": "no"}, {"password": None}, [], {}):
                self.assertEqual(self.call("/api/login", wrong)[0], 403)
        self.assertEqual(self.call("/api/login", {"password": self.app.password})[0], 200)
        good = self.app.token(9999999999)
        self.assertEqual(self.call("/api/view", Cookie="sankalan=" + good)[0], 200)
        for bad in (self.app.token(1), good[:-1] + ("0" if good[-1] != "0" else "1"), "9999999999.", ""):
            self.assertEqual(self.call("/api/view", Cookie="sankalan=" + bad)[0], 401)
        self.app.password = "another team password"
        self.assertEqual(self.call("/api/view", Cookie="sankalan=" + good)[0], 401)


if __name__ == "__main__":
    unittest.main()
