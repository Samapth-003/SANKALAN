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
from playwright.sync_api import sync_playwright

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
    page.goto(address)
    page.wait_for_selector("#stories article")
    assert page.locator("#stories article").count() == 2
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    card = page.locator("article").filter(has_text="Reliance Industries")
    assert card.locator(".star").is_visible()
    card.get_by_role("button", name="Summarize / ask").click()
    citation = card.locator(".messages a").first
    citation.wait_for()
    assert citation.get_attribute("href") == item().url
    card.get_by_role("textbox").fill("Who is the auditor?")
    card.get_by_role("button", name="Ask", exact=True).click()
    card.get_by_text("The available sources do not answer that question.").wait_for()
    card.locator(".source-details summary").click()
    card.locator(".source-details li").wait_for()
    if width <= 760:
        page.locator("#filter-panel > summary").click()
    page.locator("#index").select_option("NIFTY 50")
    page.wait_for_function("document.querySelectorAll('#stories article').length === 1")
    assert card.is_visible()
    page.get_by_role("button", name="Clear filters").click()
    page.wait_for_function("document.querySelectorAll('#stories article').length === 2")
    menu = page.get_by_role("button", name="Menu", exact=True)
    if menu.is_visible():
        menu.click()
    page.get_by_role("link", name="Global impact").click()
    page.wait_for_selector("#stories .impact")
    assert page.locator("#stories article").count() == 1
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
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
                binary = os.getenv("CHROME_BINARY") or shutil.which("google-chrome")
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
