"""Run the normal web app against isolated news at desktop and phone widths."""
import os
import re
import shutil
import socket
import sys
import tempfile
import threading
import time
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import uvicorn
from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from test_app import FRI, item, job
from sankalan.app import app
from sankalan.catalog import sync
from sankalan.db import initialize, session
from sankalan.news import Classifier, ingest


def check_layout(browser, address, width):
    page = browser.new_page(viewport={"width": width, "height": 844})
    page.set_default_timeout(7000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(address + "/#nifty/news")
    frame = page.frame_locator("#workspace")
    card = frame.locator(".story-card").filter(has_text=item().title)
    expect(card).to_have_count(1)
    expect(card.locator("[aria-label='Priority']")).to_be_visible()
    inner = page.frames[1]
    assert inner.evaluate("document.documentElement.scrollWidth <= innerWidth")
    expect(frame.locator("#feed-date")).to_have_value("2026-11-27")
    card.get_by_role("button", name="Summarize / ask").click()
    dialog = frame.locator("#article")
    citation = dialog.locator("[data-answer] a").first
    expect(citation).to_have_attribute("href", item().url)
    results = dialog.get_by_role("region", name="Reported quarterly results")
    expect(results).to_contain_text("Quarter ended 2026-09-30")
    expect(results).to_contain_text("332861 INR crore")
    expect(results.get_by_role("link", name="Filing evidence")).to_have_attribute("href", item().url + "#page=23")
    dialog.get_by_role("textbox").fill("Who is the auditor?")
    dialog.get_by_role("button", name="Ask", exact=True).click()
    expect(dialog).to_contain_text("The available sources do not answer that question.")
    dialog.get_by_role("button", name="Close details").click()
    frame.get_by_role("button", name="Overnight", exact=True).click()
    expect(card).to_have_count(0)
    expect(frame.locator(".story-card").filter(has_text="After-hours release")).to_have_count(1)
    frame.get_by_role("button", name="Market hours", exact=True).click()
    expect(card).to_be_visible()
    expect(frame.locator(".story-card").filter(has_text="After-hours release")).to_have_count(0)
    expect(frame.get_by_role("button", name="Post-market", exact=True)).to_have_count(0)
    frame.get_by_role("button", name="All sessions", exact=True).click()
    expect(card).to_be_visible()
    frame.locator("#feed-date").fill("2026-11-26")
    expect(frame.locator(".story-card")).to_have_count(0)
    frame.locator("#feed-date").fill("2026-11-27")
    expect(card).to_be_visible()
    menu = frame.get_by_role("button", name="Toggle navigation")
    if menu.is_visible():
        menu.click()
    frame.locator('#site-nav .nav-entry > a[href="#foreign"]').click()
    global_card = frame.locator(".story-card").filter(has_text="manufacturing investment in India")
    expect(global_card).to_contain_text("Possible Indian-market impact")
    assert inner.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert page.url.endswith("#foreign")
    page.goto(address + "/#nifty/index")
    tabs = frame.get_by_role("navigation", name="NIFTY sections")
    expect(tabs.get_by_role("link", name="NIFTY 50", exact=True)).to_have_attribute("aria-current", "location")
    expect(card).to_be_visible()
    expect(card.get_by_role("link", name="Read source")).to_have_attribute("href", item().url)
    expect(frame.locator("#company-count")).to_have_count(0)
    expect(frame.get_by_role("searchbox", name="Search companies")).to_have_count(0)
    tabs.get_by_role("link", name="Large Cap", exact=True).click()
    expect(frame.locator("[data-nifty-feed]")).to_have_attribute("data-nifty-feed", "large")
    expect(card).to_be_visible()
    for scope, label in [("mid", "Mid Cap"), ("small", "Small Cap")]:
        tabs.get_by_role("link", name=label, exact=True).click()
        expect(frame.locator("[data-nifty-feed]")).to_have_attribute("data-nifty-feed", scope)
        expect(frame.locator("#feed-results")).to_contain_text("No results found")
        expect(frame.locator(".story-card")).to_have_count(0)
        expect(frame.locator("#company-count")).to_have_count(0)
        assert inner.evaluate("document.documentElement.scrollWidth <= innerWidth")
    tabs.get_by_role("link", name="Company lookup").click()
    expect(frame.locator("#company-count")).to_have_count(0)
    frame.get_by_role("searchbox", name="Search companies").fill("RELIANCE")
    company = frame.locator("[data-company='RELIANCE']")
    expect(company).to_have_count(1)
    company.click()
    expect(dialog.get_by_text("Recent articles and disclosures")).to_be_visible()
    expect(dialog.locator(".story-card").filter(has_text=item().title)).to_be_visible()
    dialog.get_by_role("button", name="Add to watchlist").click()
    expect(dialog.get_by_role("button", name="Remove from watchlist")).to_be_visible()
    dialog.get_by_role("button", name="Close details").click()
    expect(company).to_be_focused()
    page.goto(address + "/#other/watchlist")
    expect(frame.get_by_role("heading", name="Watchlist")).to_be_visible()
    saved = frame.get_by_role("list", name="Saved companies")
    expect(saved).to_contain_text("RELIANCE")
    saved.get_by_role("button", name=re.compile(r"Reliance.+\(RELIANCE\)", re.I)).click()
    expect(dialog.locator(".story-card").filter(has_text=item().title)).to_be_visible()
    dialog.get_by_role("button", name="Close details").click()
    page.goto(address + "/#other/pnl")
    frame.locator("#ledger-form input[name=amount]").fill("1200.25")
    frame.locator("#ledger-form input[name=note]").fill("Test ledger")
    frame.get_by_role("button", name="Save entry").click()
    expect(frame.get_by_text("Test ledger", exact=True)).to_be_visible()
    page.goto(address + "/#other/customize")
    expect(frame.get_by_role("heading", name="Customize")).to_be_visible()
    frame.get_by_role("button", name="Hide NIFTY", exact=True).click()
    expect(frame.get_by_role("button", name="Restore NIFTY", exact=True)).to_be_visible()
    expect(frame.locator('#site-nav .nav-entry > a[href="#nifty"]')).to_be_hidden()
    frame.get_by_role("button", name="Undo last change").click()
    expect(frame.get_by_role("button", name="Hide NIFTY", exact=True)).to_be_visible()
    frame.get_by_role("button", name="Hide Brent crude").click()
    requested_quotes = []
    def quote_fixture(route):
        requested_quotes.append(route.request.url)
        route.fulfill(json={"observed": {
        "brent":{"value":None, "unit":"USD/barrel", "observationDate":None, "status":"unavailable", "sourceLinks":[
            {"label":"TradingView", "url":"https://www.tradingview.com/symbols/ICEEUR-BRN1%21/"},
            {"label":"ICE Futures Europe", "url":"https://www.ice.com/products/219/Brent-Crude-Futures/data"}
        ]},
        "treasury1y":{"value":4.01, "unit":"%", "observationDate":"2026-11-27", "status":"latest",
                      "sourceUrl":"https://www.federalreserve.gov/releases/h15/"},
        "treasury5y":{"value":4.15, "unit":"%", "observationDate":"2026-11-26", "status":"stale",
                      "sourceUrl":"https://www.federalreserve.gov/releases/h15/", "sourceLabel":"Federal Reserve H.15"},
        "treasury10y":{"value":4.44, "unit":"%", "observationDate":"2026-11-27", "status":"latest",
                       "sourceUrl":"https://www.federalreserve.gov/releases/h15/"},
        "usdInr":{"value":92.43, "unit":"INR/USD", "observationDate":"2026-11-27",
                  "sourceUrl":"https://fred.stlouisfed.org/series/DEXINUS", "status":"latest"}
        }})
    page.route("**/api/quotes", quote_fixture)
    page.goto(address + "/#home")
    brent = frame.locator(".quote").filter(has_text="Brent crude")
    expect(brent).to_be_hidden()
    expect(frame.locator(".quote").filter(has_text="USD/INR")).to_contain_text("₹92.43")
    bond = frame.locator(".quote").filter(has_text="U.S. Treasury 5Y")
    expect(bond).to_contain_text("4.15%")
    expect(bond.get_by_role("link", name="2026-11-26 · Stale")).to_have_attribute(
        "href", "https://www.federalreserve.gov/releases/h15/")
    expect(bond.get_by_role("link", name="2026-11-26 · Stale")).to_have_attribute("title", "Federal Reserve H.15")
    refresh = frame.get_by_role("button", name="Refresh observations")
    expect(refresh).to_be_enabled()
    assert len(requested_quotes) == 1, requested_quotes
    page.goto(address + "/#other/customize")
    frame.get_by_role("button", name="Restore all").click()
    page.goto(address + "/#home")
    expect(brent).to_be_visible()
    expect(brent.get_by_role("heading")).to_have_text("Brent crude futures")
    expect(brent.locator(".quote-value")).to_have_text("—")
    expect(brent.get_by_role("link", name="TradingView")).to_have_attribute(
        "href", "https://www.tradingview.com/symbols/ICEEUR-BRN1%21/")
    expect(brent.get_by_role("link", name="ICE Futures Europe")).to_have_attribute(
        "href", "https://www.ice.com/products/219/Brent-Crude-Futures/data")
    expect(brent.locator("a[href*=eia]")).to_have_count(0)
    expect(frame.locator("#brent-trend").get_by_role("heading")).to_have_text("Saved Brent spot history")
    page.goto(address + "/#other/pnl")
    expect(frame.get_by_text("Test ledger", exact=True)).to_be_visible()
    page.goto(address + "/#other/watchlist")
    saved.get_by_role("button", name="Remove RELIANCE").click()
    expect(frame.get_by_text("No companies in your watchlist.")).to_be_visible()
    page.goto(address + "/#other/sources")
    expect(frame.get_by_role("heading", name="Source Directory")).to_be_visible()
    frame.get_by_role("button", name="Edit visibility").click()
    rbi_source = frame.locator(".source-list").get_by_role("link",name="RBI",exact=True)
    expect(rbi_source).to_be_visible()
    frame.get_by_role("button", name="Hide RBI", exact=True).click()
    expect(rbi_source).to_be_hidden()
    frame.get_by_role("button", name="Done editing").click()
    page.reload()
    expect(rbi_source).to_be_hidden()
    frame.get_by_role("button", name="Edit visibility").click()
    frame.get_by_role("button", name="Restore RBI", exact=True).click()
    expect(rbi_source).to_be_visible()
    page.goto(address + "/#nifty/heatmap")
    heat_root = frame.locator("#heat-results")
    tile = heat_root.locator('.heat-tile').filter(has_text="RELIANCE")
    expect(tile).to_be_visible()
    tile_label = tile.get_attribute("aria-label")
    frame.get_by_role("button", name="Edit visibility").click()
    frame.get_by_role("button", name="Hide RELIANCE", exact=True).click()
    expect(tile).to_be_hidden()
    frame.get_by_role("button", name="Restore RELIANCE", exact=True).click()
    expect(tile).to_be_visible()
    expect(tile).to_have_attribute("aria-label",tile_label)
    sector = heat_root.locator(".heat-sector").filter(
        has=frame.locator(".heat-tile").filter(has_text="RELIANCE"))
    sector_label = sector.locator("h3 > span").first.inner_text()
    frame.get_by_role("button", name="Hide " + sector_label, exact=True).click()
    frame.get_by_role("button", name="Done editing").click()
    expect(sector).to_be_hidden()
    page.goto(address + "/#other/customize")
    frame.get_by_role("button", name="Restore all").click()
    page.goto(address + "/#nifty/heatmap")
    expect(sector).to_be_visible()
    assert not errors, errors
    page.close()
    print(f"Passed browser checks at {width}px", flush=True)


def run():
    initialize()
    sync()
    with session() as db:
        classifier = Classifier(db)
        assert ingest(db, classifier, job(), replace(item(), results={
            "period_end":"2026-09-30", "scope":"consolidated", "currency":"INR", "source_url":item().url,
            "metrics":{"revenue_from_operations":{
                "value":"332861", "unit":"crore", "source_url":item().url + "#page=23", "page":23}}
        }), FRI) == "stored"
        assert ingest(db, classifier, job(), item(
            title="Reliance after-hours release",
            body="Reliance Industries disclosed an infrastructure investment. Site preparations have started.",
            page="/evening", when="2026-11-26T18:42:30+05:30"), FRI) == "stored"
        global_item = item(title="Apple announces manufacturing investment in India",
                           body="Apple announced a manufacturing investment in India. The investment covers new suppliers in India.",
                           page="/global")
        ingest(db, classifier, job(region="Global"), global_item, FRI)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        address = f"http://127.0.0.1:{sock.getsockname()[1]}"
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            for _ in range(200):
                if server.started:
                    break
                time.sleep(0.05)
            assert server.started, "Web server did not start"
            with sync_playwright() as pw:
                binary = os.getenv("CHROME_BINARY") or shutil.which("google-chrome") or shutil.which("chromium")
                browser = pw.chromium.launch(executable_path=binary, args=["--no-sandbox"])
                try:
                    for width in (1440, 390, 320):
                        check_layout(browser, address, width)
                finally:
                    browser.close()
        finally:
            server.should_exit = True
            thread.join(10)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {
        "DATABASE_URL": "", "RENDER": "", "SQLITE_PATH": str(Path(folder) / "news.db"),
        "APP_PASSWORD": "", "APP_EMAIL": "", "OPENAI_API_KEY": ""
    }), patch("sankalan.app.now", return_value=FRI):
        run()
