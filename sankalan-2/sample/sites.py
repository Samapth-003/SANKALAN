"""Five made-up news websites, to try and test the app without the internet.

Every name and story here is invented.
"""
import threading
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SITES = {
    "/morning-ledger/feed.xml": ("rss", [
        (2, "Critical vulnerability found in Kestrel web server, patch released", "The flaw lets an attacker run code on unpatched machines. The maintainers ask everyone to update to version 4.2 today."),
        (5, "New privacy law requires firms to report a data breach within 48 hours", "The rule starts in March and covers any company that stores customer records."),
        (7, "Harbour bridge reopens after two months of repairs", "Traffic returned to normal on Thursday morning."),
        (9, "Northwind cloud outage took thousands of websites offline for three hours", "The company blames a faulty configuration change and says no data was lost."),
        (12, "City orchestra announces spring season", "Twelve concerts are planned, with two free outdoor evenings."),
        (20, "Food prices rise for a third month", "Bread and dairy led the increase."),
    ]),
    "/stack-report/atom.xml": ("atom", [
        (1, "Kestrel web server patch released for critical vulnerability", "Administrators should update now, the project says."),
        (4, "Open source database Quillstore 9 cuts storage use by a third", "The release also drops support for older systems."),
        (6, "Regulator opens inquiry into AI hiring tools", "Officials will look at whether automated screening treats applicants fairly."),
        (30, "Five keyboards we liked this year", "From quiet to very loud."),
    ]),
    "/city-desk/": ("html", [
        (6, "Regulator opens an inquiry into AI hiring tools used by large employers", "The inquiry follows complaints from job applicants."),
        (8, "Local school wins national robotics contest", "Students built a robot that sorts recycling."),
        (11, "Ransomware attack closes Fenwick council offices for a second day", "Staff are working on paper while systems are restored."),
    ]),
    "/buzz-wire/feed.xml": ("rss", [
        (3, "SHOCKING!! AI chatbot secretly deletes all bank accounts at midnight", "Share this before it gets deleted. The media won't tell you."),
        (10, "Open source software to be banned worldwide next month", "A leaked memo says every free program will become illegal."),
        (14, "This one trick doubles your phone battery", "Experts hate it."),
    ]),
    "/fact-room/feed.xml": ("rss", [
        (8, "False: open source software will not be banned worldwide next month", "The memo is fabricated. No government has proposed such a ban."),
    ]),
}


def _render(path, base):
    kind, stories = SITES[path]
    now, root = datetime.now(timezone.utc), base + path.rsplit("/", 1)[0]
    rows = [(now - timedelta(hours=h), escape(t), escape(s), f"{root}/{n}") for n, (h, t, s) in enumerate(stories, 1)]
    if kind == "rss":
        return "application/rss+xml", "<rss version='2.0'><channel><title>Sample</title>" + "".join(
            f"<item><title>{t}</title><link>{u}?utm_source=rss</link><description>{s}</description>"
            f"<pubDate>{format_datetime(d)}</pubDate></item>" for d, t, s, u in rows) + "</channel></rss>"
    if kind == "atom":
        return "application/atom+xml", "<feed xmlns='http://www.w3.org/2005/Atom'><title>Sample</title>" + "".join(
            f"<entry><title>{t}</title><link rel='alternate' href='{u}'/><summary>{s}</summary>"
            f"<published>{d.isoformat()}</published></entry>" for d, t, s, u in rows) + "</feed>"
    return "text/html", ("<html><body><nav><a href='/city-desk/about'>About this website and its people</a></nav>" + "".join(
        f"<h2><a href='{u}'>{t}</a></h2>" for _, t, _, u in rows) + "</body></html>")


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        path, base = self.path.split("?")[0], "http://" + self.headers["Host"]
        kind, body = "text/plain", None
        if path in SITES:
            kind, body = _render(path, base)
        else:
            folder, _, number = path.rpartition("/")
            stories = next((v[1] for k, v in SITES.items() if k.rsplit("/", 1)[0] == folder), [])
            if number.isdigit() and 0 < int(number) <= len(stories):
                hours, title, summary = stories[int(number) - 1]
                date = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()
                kind, body = "text/html", (
                    f"<html><head><meta property='og:description' content='{escape(summary)}'>"
                    f"<meta property='article:published_time' content='{date}'></head>"
                    f"<body><h1>{escape(title)}</h1><p>{escape(summary)}</p><p>This is an invented sample story.</p></body></html>")
        self.send_response(200 if body else 404)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.end_headers()
        self.wfile.write((body or "Not found").encode())


def start():
    """Serve each sample website on its own free local port. Returns {path: address}."""
    addresses = {}
    for path in SITES:
        server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        addresses[path] = f"http://127.0.0.1:{server.server_port}{path}"
    return addresses


def settings(addresses, topics):
    def site(name, path, trust, kind="news"):
        return {"name": name, "url": addresses[path], "trust": trust, "kind": kind}
    return {"team": "our team", "refresh_minutes": 60, "topics": topics, "sources": [
        site("Morning Ledger", "/morning-ledger/feed.xml", "high"),
        site("Stack Report", "/stack-report/atom.xml", "medium"),
        site("City Desk", "/city-desk/", "medium"),
        site("Buzz Wire", "/buzz-wire/feed.xml", "low"),
        site("Fact Room", "/fact-room/feed.xml", "high", "checker"),
    ]}
