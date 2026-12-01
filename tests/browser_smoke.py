"""Run the normal web app against isolated news at desktop and phone widths."""
import os
import shutil
import socket
import sys
import tempfile
import threading
import time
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
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(address + "/#nifty/news")
    frame = page.frame_locator("#workspace")
    card = frame.locator(".story-card").filter(has_text="Reliance Industries")
    expect(card).to_have_count(1)
    expect(card.locator("[aria-label='Priority']")).to_be_visible()
    inner = page.frames[1]
    assert inner.evaluate("document.documentElement.scrollWidth <= innerWidth")
    expect(frame.locator("#feed-date")).to_have_value("2026-11-27")
    card.get_by_role("button", name="Summarize / ask").click()
    dialog = frame.locator("#article")
    citation = dialog.locator("[data-answer] a").first
    expect(citation).to_have_attribute("href", item().url)
    dialog.get_by_role("textbox").fill("Who is the auditor?")
    dialog.get_by_role("button", name="Ask", exact=True).click()
    expect(dialog).to_contain_text("The available sources do not answer that question.")
    dialog.get_by_role("button", name="Close details").click()
    frame.get_by_role("button", name="Pre-market", exact=True).click()
    expect(frame.locator(".story-card")).to_have_count(0)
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
    assert not errors, errors
    page.close()
    print(f"Passed browser checks at {width}px", flush=True)


def run():
    initialize()
    sync()
    with session() as db:
        classifier = Classifier(db)
        ingest(db, classifier, job(), item(), FRI)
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
