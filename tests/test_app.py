"""Offline regression tests. No fixture is loaded by the shipped application."""
import json
import os
import tempfile
import unittest
import uuid
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from sankalan import app as web
from sankalan import catalog
from sankalan.common import IST, eligible, stamp
from sankalan.db import SCHEMA, initialize, session
from sankalan.extract import Item, article_page, collect, parse_html, xml_items, nse_items, discover
from sankalan.news import Classifier, ingest, purge
from sankalan.worker import claim, finish

def at(day,clock="12:00:00"):
    return datetime.fromisoformat(day+"T"+clock).replace(tzinfo=IST)
FRI=at("2026-11-27","18:00:00")
def job(label="Exchange Desk",role="primary",region="India",domain="issuer.example",kind="rss"):
    return dict(url="https://"+domain+"/feed",role=role,region=region,label=label,issuer="",kind=kind)
def item(title="Reliance Industries wins contract worth 125 crore",body=None,page="/a",when="2026-11-27T10:30:00+05:30",domain="issuer.example"):
    return Item(title,body or "Reliance Industries disclosed a contract worth 125 crore. Deliveries begin in the second quarter.",
                "https://"+domain+page,when)

class Integration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        test_url=os.getenv("TEST_POSTGRES_URL","")
        if test_url:
            import psycopg
            from psycopg.conninfo import make_conninfo
            schema="sankalan_test_"+uuid.uuid4().hex
            with psycopg.connect(test_url,autocommit=True) as conn:
                conn.execute(f"CREATE SCHEMA {schema}")
            def remove_schema():
                with psycopg.connect(test_url,autocommit=True) as conn:
                    conn.execute(f"DROP SCHEMA {schema} CASCADE")
            cls.addClassCleanup(remove_schema)
            test_url=make_conninfo(test_url,options=f"-c search_path={schema}")
        cls.env=patch.dict(os.environ,{"SQLITE_PATH":str(Path(cls.tmp.name)/"test.db"),"DATABASE_URL":test_url,
                  "APP_EMAIL":"","APP_PASSWORD":"","RENDER":"","OPENAI_API_KEY":""})
        cls.env.start()
        cls.addClassCleanup(cls.env.stop)
        initialize();catalog.sync()
        with session() as db: cls.classifier=Classifier(db)
        original_metrics = web.latest_market
        metrics = patch("sankalan.app.latest_market", side_effect=lambda moment: original_metrics(moment, refresh=False))
        metrics.start()
        cls.addClassCleanup(metrics.stop)
        cls.client=TestClient(web.app)
        cls.client.__enter__()
    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None,None,None)
    def setUp(self):
        with session() as db:db.run("DELETE FROM articles")
        self.clock=patch("sankalan.app.now",return_value=FRI)
        self.clock.start();self.addCleanup(self.clock.stop)
    def add(self,j=None,it=None):
        with session() as db:return ingest(db,self.classifier,j or job(),it or item(),FRI)
    def news(self,**params):
        response=self.client.get("/api/news",params=params)
        self.assertEqual(response.status_code,200,response.text)
        return response.json()["items"]
    def test_all_workbooks_and_membership(self):
        with session() as db:
            self.assertEqual(db.get("book_count"),"7")
            self.assertGreater(int(db.get("source_count")),8500)
            self.assertEqual(db.rows("SELECT COUNT(DISTINCT book) n FROM origins")[0]["n"],7)
            self.assertEqual(len(json.loads(db.rows("SELECT indices FROM companies WHERE symbol='HDFCBANK'")[0]["indices"])),3)
            self.assertIn("SENSEX",json.loads(db.rows("SELECT indices FROM companies WHERE symbol='RELIANCE'")[0]["indices"]))
            self.assertTrue(db.rows("SELECT url FROM jobs WHERE kind='edgar'"))
        self.assertEqual(self.news(),[])
    def test_claim_evidence_and_chat(self):
        self.add()
        result=self.news(priority=True,index="NIFTY 50")[0]
        self.assertTrue(result["priority"]);self.assertEqual(result["window"],"day")
        path="/api/news/"+result["id"]
        self.assertEqual(len(self.client.get(path+"/sources").json()["items"]),1)
        out=self.client.post(path+"/ask",json={"question":"Summarize what changed."}).json()
        self.assertEqual(out["parts"][0]["url"],item().url)
        unknown=self.client.post(path+"/ask",json={"question":"Who is the auditor?"}).json()
        self.assertFalse(unknown["parts"])
    def test_syndication_needs_primary_and_repeat_poll_is_idempotent(self):
        j=job("Media","media",domain="media.example")
        it=item(page="/wire",domain="media.example")
        self.add(j,it)
        self.assertFalse(self.news())
        self.add();self.add(it=item(page="/a?utm_source=mail"))
        rows=self.news();self.assertEqual(len(rows),1)
        sources=self.client.get("/api/news/"+rows[0]["id"]+"/sources").json()["items"]
        self.assertEqual(len(sources),2)
        self.assertEqual(sources[0]["role"],"primary")
    def test_distinct_amounts_and_corrections_remain_separate(self):
        self.add()
        self.add(it=item(title="Reliance Industries wins contract worth 155 crore",body="The company announced a 155 crore order.",page="/b"))
        self.assertEqual(len(self.news()),2)
    def test_held_off_domain_date_only_rumours_and_unrelated_global(self):
        self.add(it=item(domain="wrong.example"))
        self.add(it=item(when="27 November 2026"))
        self.add(it=item(body="An unconfirmed rumour about a contract was published."))
        self.add(job(region="Global"),item(title="Apple announces US profit",body="Apple announced higher profits on domestic American sales."))
        self.assertFalse(self.news())
    def test_global_impact_required_even_for_priority_companies(self):
        self.add(job(region="Global"),item(title="Apple announces manufacturing investment in India",body="Apple will expand manufacturing in India under a new investment programme."))
        result=self.news(region="Global",index="S&P 500")[0]
        self.assertTrue(result["priority"]);self.assertTrue(result["impact"])
        self.assertFalse(self.news(region="India"))
    def test_clocks_and_cross_midnight_windows(self):
        for i,t in enumerate(["2026-11-26T16:00:01+05:30","2026-11-27T08:59:59+05:30","2026-11-27T09:00:00+05:30","2026-11-27T16:00:00+05:30","2026-11-27T16:00:01+05:30"]):
            self.add(it=item(title=f"Reliance Industries wins contract worth {i+10} crore",page=f"/{i}",when=t))
        self.assertEqual(len(self.news(day="2026-11-27",window="overnight")),2)
        self.assertEqual(len(self.news(day="2026-11-27",window="day")),2)
        self.assertEqual(len(self.news(day="2026-11-28",window="overnight")),1)
        friday = self.client.get("/ui/feed?section=nifty&day=2026-11-27").json()["html"]
        self.assertEqual(friday.count('class="story-card"'), 4)
        self.assertIn("Market hours", friday)
        self.assertIn("Overnight", friday)
        self.assertEqual(self.client.get("/ui/feed?section=nifty&day=2026-11-27&period=overnight").json()["html"].count('class="story-card"'), 2)
        self.assertEqual(self.client.get("/ui/feed?section=nifty&day=2026-11-28&period=overnight").json()["html"].count('class="story-card"'), 1)
        self.assertEqual(stamp("Fri, 27 Nov 2026 05:00:00 GMT"),stamp("27-Nov-2026 10:30:00","Asia/Kolkata"))
        self.assertIsNone(stamp("2026-11-27T10:30:00"))
    def test_weekend_retention_and_restart(self):
        self.add(it=item(when="2026-11-26T12:05:00+05:30"))
        self.add(it=item(title="Reliance Industries wins contract worth 200 crore",page="/fri"))
        sat=at("2026-11-28","00:00:00");mon=at("2026-11-30","00:00:00")
        with patch("sankalan.app.now",return_value=sat):self.assertEqual(len(self.news()),1)
        with session() as db:
            self.assertEqual(purge(db,sat),1)
            self.assertEqual(purge(db,sat),0)
            self.assertEqual(purge(db,mon),1)
            self.assertGreater(int(db.get("source_count")),8500)
        self.assertFalse(eligible(stamp("2026-11-27T23:59:59+05:30"),mon))
        self.assertEqual(claim("rss",3,sat),[])
    def test_rss_atom_and_html(self):
        rss=b'<rss><channel><item><title>Release</title><link>https://issuer.example/a</link><pubDate>Fri, 27 Nov 2026 05:00:00 GMT</pubDate><description>Release body.</description></item></channel></rss>'
        node=list(xml_items(rss,job()["url"],job()))[0]
        self.assertEqual(node.url,item().url)
        atom=b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Decision</title><link href="/a"/><published>2026-11-27T05:00:00Z</published><summary>Body</summary></entry></feed>'
        self.assertEqual(list(xml_items(atom,job()["url"],job()))[0].raw_time,"2026-11-27T05:00:00Z")
        html=b'<html><head><meta property="article:published_time" content="2026-11-27T10:30:00+05:30"></head><body><article><h1>Release</h1><p>Important original article text.</p></article></body></html>'
        out=article_page(parse_html(html),item().url)
        self.assertEqual(out.body,"Important original article text.")
        listing=b'<html><body><a href="/news/a">Read the original company announcement</a></body></html>'
        result,_=discover(listing,job()["url"],job(),lambda url:(html,url))
        self.assertEqual(result[0].url,"https://issuer.example/news/a")
    def test_worker_fetch_to_ui(self):
        j=job("Demo publisher",domain="source.example")
        j.update(period=60,failures=0)
        body="Reliance Industries published its quarterly results. Revenue and operating profit increased during the quarter. The original filing includes the reported figures and the comparative period."
        xml=f'<rss><channel><item><title>Reliance Industries publishes quarterly results</title><link>https://source.example/releases/1</link><pubDate>Fri, 27 Nov 2026 05:00:00 GMT</pubDate><description>{body}</description></item></channel></rss>'
        with patch("sankalan.extract.fetch",return_value=(xml.encode(),j["url"])):
            rows=collect(j,FRI)
        finish(j,rows,self.classifier,FRI)
        self.assertEqual(self.news()[0]["publisher"],"Demo publisher")
    def test_model_can_only_return_existing_evidence(self):
        self.add()
        story=self.news()[0]
        path="/api/news/"+story["id"]+"/ask"
        with patch("sankalan.assistant.select_with_model",return_value=[0]):
            r=self.client.post(path,json={"question":"Summarize"}).json()
            self.assertEqual(r["mode"],"AI-selected source excerpts")
            self.assertIn(r["parts"][0]["text"],item().body)
        with patch("sankalan.assistant.select_with_model",side_effect=ValueError()):
            self.assertIn("unavailable",self.client.post(path,json={"question":"Summarize"}).json()["mode"])
    def test_assistant_rejects_untrusted_and_malformed_origins(self):
        self.add()
        endpoint = "/api/news/" + self.news()[0]["id"] + "/ask"
        for origin in ("https://other.example", "http://[", "null"):
            response = self.client.post(endpoint, json={"question":"Summarize"}, headers={"Origin":origin})
            self.assertEqual(response.status_code,403)
        response = self.client.post(endpoint, json={"question":"Summarize"}, headers={"Origin":"http://testserver"})
        self.assertEqual(response.status_code,200)

    def test_private_mode_and_health(self):
        with patch.dict(os.environ,{"APP_EMAIL":"reader@example.org","APP_PASSWORD":"test-credential"}):
            self.assertEqual(self.client.get("/").status_code,401)
            self.assertEqual(self.client.get("/healthz").status_code,200)
            self.assertEqual(self.client.get("/",auth=("reader@example.org","test-credential")).status_code,200)
    def test_correction_withdraws_article(self):
        self.add();self.add(it=item(body="The unconfirmed rumour about this contract is under review."))
        self.assertEqual(self.news(),[])

    def test_publisher_clock_and_missing_calendar_fields(self):
        self.assertEqual(stamp("27 NOV 2026 4:40 PM","Asia/Kolkata"),int(at("2026-11-27","16:40:00").timestamp()))
        self.assertIsNone(stamp("2026 14:10","Asia/Kolkata"))
        self.assertIsNone(stamp("November 2026 14:10","Asia/Kolkata"))
        self.assertIsNone(stamp("27 November 2026 14:10 XYZ","Asia/Kolkata"))

    def test_currency_and_withdrawal_do_not_merge(self):
        self.add(it=item(title="Reliance Industries wins export contract worth USD 125 million",body="Reliance Industries disclosed an export contract worth USD 125 million."))
        self.add(it=item(title="Reliance Industries wins export contract worth INR 125 million",body="Reliance Industries disclosed an export contract worth INR 125 million.",page="/rupees"))
        self.assertEqual(len(self.news()),2)

    def test_newsroom_attribution_and_robots_block(self):
        with session() as db:
            for row in db.rows("SELECT label FROM jobs WHERE url LIKE '%pib.gov.in/%'"):
                self.assertEqual(row["label"],"Press Information Bureau")
            self.assertTrue(db.rows("SELECT url FROM jobs WHERE kind='rss' AND url LIKE '%pib.gov.in/%'"))
        from sankalan.extract import Unavailable
        with patch("sankalan.extract.page_allowed",return_value=False):
            with self.assertRaises(Unavailable):collect(job(kind="discover"),FRI)

    def test_corrected_original_does_not_reuse_the_old_cluster(self):
        self.add()
        self.add(job("Second issuer",domain="second.example"),item(domain="second.example"))
        self.add(it=item(title="Reliance Industries revises contract value to 155 crore",body="The revised contract amount is 155 crore."))
        self.assertEqual(len(self.news()),2)

    def test_source_table_in_an_operator_workbook(self):
        from openpyxl import Workbook
        with tempfile.TemporaryDirectory() as folder:
            book=Workbook()
            sheet=book.active
            sheet.title="Sources"
            sheet.append(["Publisher","URL","Role","Region","Format","Symbol"])
            sheet.append(["Issuer","https://issuer.example/rss","primary","India","Atom","RELIANCE"])
            sheet.append(["Unclassified","https://unknown.example/","","India","HTML",""])
            book.save(Path(folder)/"sources.xlsx")
            origins,links,_,jobs=catalog.extract(Path(folder))
            self.assertEqual(len(origins),2)
            self.assertEqual(jobs["https://issuer.example/rss"],("Issuer","rss","India","primary","RELIANCE",300))
            self.assertEqual(links["https://unknown.example/"],"reference")

    def test_nse_complete_items_survive_malformed_neighbour(self):
        source=job(label="NSE",domain="nsearchives.nseindia.com")
        xml=b'<rss><channel><item><title>Missing end</title><item><title>Terms & conditions</title><link>https://nsearchives.nseindia.com/current.pdf</link><description><![CDATA[Profits rose & dividends increased.]]></description><pubDate>Fri, 27 Nov 2026 05:00:00 GMT</pubDate></item></channel></rss>'
        entries=list(xml_items(xml,source["url"],source))
        self.assertEqual(len(entries),1)
        self.assertEqual(entries[0].title,"Terms & conditions")
        self.assertEqual(entries[0].body,"Profits rose & dividends increased.")

    def test_pib_uses_release_headline_within_the_publisher_page(self):
        html = b'<html><head><meta property="og:title" content="India releases GDP estimates"></head><body><h1>Press Information Bureau</h1><main><p>Real GDP grew during the September quarter.</p></main><div>Posted On: 01 DEC 2026 2:07PM by PIB Delhi</div></body></html>'
        parsed = article_page(parse_html(html), "https://www.pib.gov.in/PressReleseDetailm.aspx?PRID=1")
        self.assertEqual(parsed.title, "India releases GDP estimates")
        self.assertEqual(parsed.raw_time, "01 DEC 2026 2:07PM")

    def test_official_quotes_are_separate_from_saved_history(self):
        observed = {"brent":{"value":63.1,"unit":"USD/barrel","observationDate":"2026-11-25",
                             "sourceUrl":"https://www.eia.gov/dnav/pet/hist/rbrted.htm","status":"latest"}}
        with patch("sankalan.app.latest_market", return_value=observed):
            self.assertEqual(self.client.get("/api/quotes").json(), {"observed":observed})
            self.assertEqual(self.client.get("/api/market").json()["observed"], observed)
            self.assertTrue(self.client.get("/api/history").json()["saved"])

    def test_original_page_and_snapshot_contracts(self):
        import hashlib
        r = self.client.get("/Sankalan.html")
        self.assertEqual(hashlib.sha256(r.content).hexdigest(), "45f5f8e672d96d6428dab3cd9135bdb6def18e8135d5769418a2c033b56e8bb9")
        self.assertIn("sha256-", r.headers["Content-Security-Policy"])
        self.assertIn("workspace", self.client.get("/").text)
        self.assertIn("treasury", self.client.get("/api/history").json())
        self.assertTrue(self.client.get("/api/heatmap/nifty50").json()["companies"])

    def test_nifty_company_scopes_are_distinct_and_results_only(self):
        cases = (
            ("RELIANCE", "Reliance Industries", "/nifty"),
            ("ADANIPOWER", "Adani Power", "/next"),
            ("INDHOTEL", "Indian Hotels Company", "/mid"),
            ("CYIENT", "Cyient Limited", "/small"),
        )
        for symbol, name, path in cases:
            article = item(title=f"{name} reports quarterly financial results",
                           body=f"{name} published signed statements with revenue and operating profit for the quarter.", page=path)
            article.symbol = symbol
            self.assertEqual(self.add(it=article), "stored")
        # A government release mentioning a constituent is not an issuer result.
        government = item(title="Reliance Industries named in a ministry production update",
                          body="Reliance Industries is named in the ministry's latest industrial production report.",
                          domain="ministry.gov.in", page="/policy")
        self.assertEqual(self.add(job(label="Ministry", domain="ministry.gov.in"),government), "stored")
        for scope, expected in {
            "nifty50":["Reliance Industries"],
            "large":["Reliance Industries","Adani Power"],
            "mid":["Indian Hotels Company"],
            "small":["Cyient Limited"],
        }.items():
            response = self.client.get("/ui/feed", params={"section":"nifty","scope":scope,"day":"2026-11-27"})
            self.assertEqual(response.status_code,200)
            pane = response.json()
            self.assertEqual(sorted(row["title"] for row in pane["results"]),
                             sorted(f"{name} reports quarterly financial results" for name in expected))
            self.assertIn("Read source",pane["html"])
            self.assertNotIn("Collection status",pane["html"])
            self.assertNotIn("ministry production",pane["html"])
            self.assertNotIn("</div><span>0</span></div>",pane["html"])
        empty = self.client.get("/ui/feed?section=nifty&scope=small&day=2026-11-26").json()
        self.assertIsNone(empty["results"])
        self.assertIn("No results found",empty["html"])
        self.assertNotIn('class="story-card"',empty["html"])

    def test_article_detail_does_not_invent_timestamp_seconds(self):
        self.add(it=item(when="2026-11-27T10:31+05:30"))
        api_news, = self.news()
        details = self.client.get("/ui/story/" + api_news["id"]).text
        self.assertIn("2026-11-27 10:31</dd>", details)
        self.assertNotIn("2026-11-27 10:31:00</dd>", details)

    def test_original_news_panels_and_company_dialog(self):
        self.add()
        record, = self.client.get("/api/market").json()["articles"]
        self.assertEqual(record["session"], "day")
        self.assertTrue(record["priority"])
        pane = self.client.get("/ui/feed", params={"section":"nifty"}).json()
        self.assertEqual(pane["day"], "2026-11-27")
        self.assertIn("★", pane["html"])
        self.assertIn(record["id"], self.client.get("/ui/feed?symbol=RELIANCE").json()["html"])
        self.assertNotIn(record["id"], self.client.get("/ui/feed?section=foreign").json()["html"])
        self.assertNotIn(record["id"], self.client.get("/ui/feed?section=nifty&period=pre").json()["html"])
        path = "/ui/story/" + record["id"]
        self.assertIn("data-news-chat", self.client.get(path).text)
        with patch("sankalan.app.now",return_value=at("2026-11-30")):
            self.assertEqual(self.client.get(path).status_code, 404)
            self.assertEqual(self.client.get("/api/market").json()["articles"], [])

    def test_structured_results_from_primary_member_survive_repeat_poll(self):
        title = "Reliance Industries publishes consolidated financial results"
        original = item(title=title)
        self.add(it=original)
        followup = item(title=title, page="/filing.pdf", when="2026-11-27T10:30:01+05:30")
        results = {"period_end":"2026-09-30","scope":"consolidated","currency":"INR",
                   "source_url":followup.url,"metrics":{
                       "revenue_from_operations":{"value":"332861","unit":"crore",
                                                  "source_url":followup.url+"#page=23","page":23}}}
        followup.results = results
        self.add(it=followup)
        followup.results = None
        self.add(it=followup)
        (record,) = self.news()
        self.assertEqual(record["url"],original.url)
        self.assertEqual(record["financial_results"],results)
        self.assertNotIn("impact_hypothesis",record["financial_results"])
        snapshot, = self.client.get("/api/market").json()["articles"]
        self.assertEqual(snapshot["financial_results"],results)
        details = self.client.get("/ui/story/"+record["id"]).text
        self.assertIn("Quarter ended 2026-09-30", details)
        self.assertIn("332861 INR crore", details)
        self.assertIn(followup.url+"#page=23", details)

    def test_nse_publication_uses_dissemination_clock(self):
        j = job(label="NSE",domain="www.nseindia.in",kind="nse")
        row = {"attchmntFile":"https://nsearchives.nseindia.com/company.pdf","symbol":"RELIANCE",
               "desc":"Earnings release","an_dt":"27-Nov-2026 10:29:05"}
        self.assertEqual(list(nse_items(json.dumps([row]), j)), [])
        row["exchdisstime"] = "27-Nov-2026 10:30:00"
        record, = nse_items(json.dumps([row]), j)
        self.assertEqual(record.raw_time, row["exchdisstime"])

    def test_longer_names_win_over_the_companies_inside_them(self):
        for text, symbols in {
            "Reserve Bank of India imposes a penalty on a lender": [],
            "State Bank of India reports results": ["SBIN"],
            "Union Bank of India raises funds": ["UNIONBANK"],
            "Bank of India cuts lending rates": ["BANKINDIA"],
            "State Bank of India and Bank of India sign a pact": ["BANKINDIA", "SBIN"],
            "South Indian Bank profit rises": ["SOUTHBANK"],
            "Indian Bank profit rises": ["INDIANB"],
            "SBI Life Insurance premium grows": ["SBILIFE"],
            "SBI raises funds": ["SBIN"],
        }.items():
            self.assertEqual(self.classifier.identify(text, ""), symbols, text)

    def test_out_of_range_requests_are_client_errors(self):
        for query in ("day=0001-01-01&window=overnight", "day=9999-12-31", "offset=99999999999999999999"):
            self.assertEqual(self.client.get("/api/news?" + query).status_code, 422, query)
        reply = self.client.post("/api/news/none/ask", content=r'{"question":"\ud800"}',
                                 headers={"Content-Type": "application/json"})
        self.assertEqual(reply.status_code, 422)


class SchemaMigration(unittest.TestCase):
    def test_legacy_sqlite_database_upgrades_without_data_loss(self):
        import sqlite3
        from contextlib import closing
        with tempfile.TemporaryDirectory() as folder:
            db_path = str(Path(folder) / "legacy.sqlite3")
            with closing(sqlite3.connect(db_path)) as conn, conn:
                conn.executescript(SCHEMA.replace(",\n financial_results TEXT", ""))
                conn.execute("INSERT INTO settings VALUES ('legacy', 'preserved')")
                conn.execute("INSERT INTO articles VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                             ("id","cluster","https://issuer.example/","Source","Title","Evidence",
                              1,"Original time",1,"primary","India","", "[]","[]",0,"","","",""))
            with patch.dict(os.environ, {"SQLITE_PATH":db_path,"DATABASE_URL":"","RENDER":""}):
                initialize()
                initialize()
                with session() as db:
                    self.assertEqual(db.get("legacy"),"preserved")
                    row, = db.rows("SELECT id,financial_results FROM articles")
                    self.assertEqual(row,{"id":"id","financial_results":None})


if __name__=="__main__":unittest.main()
