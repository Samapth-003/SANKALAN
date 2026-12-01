"""Data and HTML fragments for the controls in the user's original offline page."""
import base64
import hashlib
import json
import re
from collections import defaultdict
from datetime import datetime
from functools import lru_cache
from html import escape
from urllib.parse import urlsplit

from .common import IST, floor_date, on_domain
from .db import ROOT, session
from .news import story

ORIGINAL = ROOT / "web" / "Sankalan.html"
INDEX = {"nifty": "NIFTY 50", "banks": "Bank Nifty", "sensex": "SENSEX"}
SESSIONS = (("pre", "Pre-market", "Before 8:30 AM"), ("present", "Present market", "8:30 AM to 3:30 PM"),
            ("post", "Post-market", "After 3:30 PM"))
# No injected scripts, third-party navigation or blanket unsafe-inline script permission.
@lru_cache(maxsize=1)
def snapshot_assets():
    raw = ORIGINAL.read_bytes()
    script, = re.findall(rb"<script>(.*?)</script>", raw, re.S)
    script = script.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    csp_hash = base64.b64encode(hashlib.sha256(script).digest()).decode()
    def value(name):
        match = re.search(rb"^const " + name + rb" = (.+);$", raw, re.M)
        return json.loads(match[1]) if match else {}
    return csp_hash, value(b"offlineTrends"), value(b"offlineMaps")

HOST_PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>SANKALAN</title>
<style>html,body,iframe{width:100%;height:100%;margin:0;border:0;display:block;background:#101819}</style>
<script src="/bridge.js" defer></script></head><body><iframe id="workspace" title="SANKALAN market dashboard"></iframe>
<noscript>SANKALAN requires JavaScript.</noscript></body></html>"""

def publisher_group(row):
    domain = (urlsplit(row["url"]).hostname or "").lower()
    if row["region"] == "Global":
        us = any(on_domain(domain, site) for site in ("federalreserve.gov", "bls.gov", "bea.gov", "sec.gov",
                 "treasury.gov", "eia.gov", "whitehouse.gov", "ustr.gov"))
        return "us" if us else "world"
    if row["role"] == "media":
        return "channels"
    if (row["publisher"] in {"NSE", "BSE"} or on_domain(domain, "nseindia.com") or
            on_domain(domain, "bseindia.com")):
        return "filings"
    if row["symbols"] != "[]" and not domain.endswith((".gov.in", ".nic.in")) and not any(
            on_domain(domain, d) for d in ("rbi.org.in", "sebi.gov.in")):
        return "filings"
    return "government"

def snapshot(moment, cluster=None):
    lower, upper = floor_date(moment), int(moment.timestamp())
    with session() as db:
        sql = "SELECT * FROM articles WHERE published BETWEEN ? AND ?"
        args = [lower, upper]
        if cluster:
            sql += " AND cluster=?"
            args.append(cluster)
        entries = db.rows(sql + " ORDER BY published,id", args)
        jobs = [] if cluster else db.rows("SELECT label,region,role,url,last_checked,last_ok,failures,status FROM jobs WHERE last_checked>0")
    by_cluster = defaultdict(list)
    for row in entries:
        by_cluster[row["cluster"]].append(row)
    articles = []
    for members in by_cluster.values():
        primary = next((row for row in members if row["role"] == "primary"), None)
        if primary is None:
            continue
        record = story(primary)
        raw = primary["raw_time"]
        source = "RBI" if on_domain(urlsplit(record["url"]).hostname or "", "rbi.org.in") else primary["publisher"]
        dt = datetime.fromtimestamp(primary["published"], IST)
        clock = dt.time().isoformat(timespec="seconds")
        section = "pre" if clock < "08:30:00" else "present" if clock <= "15:30:00" else "post"
        links = [dict(name=r["publisher"], url=r["url"], role=r["role"],
                      publishedAt=datetime.fromtimestamp(r["published"], IST).isoformat()) for r in members]
        articles.append(dict(record, source=source, group=publisher_group(primary), publishedAt=record["published_at"],
                             publicationRaw=raw, publicationPrecision="second" if re.search(r"\d:\d\d:\d\d", raw) else "minute",
                             timeLabel="Exchange broadcast" if primary["publisher"] in {"NSE","BSE"} else "Published",
                             indexes=[k for k,v in INDEX.items() if v in record["indices"]], links=links,
                             channels=any(r["role"]=="media" and r["region"]=="India" for r in members),
                             day=dt.date().isoformat(), session=section, score=primary["score"]))
    articles.sort(key=lambda a: (a["score"], a["publishedAt"], a["id"]), reverse=True)
    checked = max((j["last_checked"] for j in jobs), default=0)
    statuses = [dict(name=j["label"], url=j["url"], available=not j["failures"], message=j["status"],
                     group=publisher_group(dict(j, publisher=j["label"], symbols="[]"))) for j in jobs]
    return dict(articles=articles, observed={}, statuses=statuses,
                refreshedAt=datetime.fromtimestamp(checked, IST).isoformat() if checked else "")

def in_section(item, section):
    if section in INDEX:
        return section in item["indexes"] or (section == "banks" and item["source"] == "RBI")
    if section == "rbi":
        return item["source"] == "RBI"
    if section == "channels":
        return item["channels"]
    if section == "foreign":
        return item["region"] == "Global"
    return item["group"] == section

def source_link(url, label):
    return f'<a href="{escape(url, quote=True)}" target="_blank" rel="noopener noreferrer">{escape(label)}</a>'

def card(item):
    star = f'<span title="{escape(item["reason"])}" aria-label="Priority" style="color:#f0cb76">★</span> ' if item["priority"] else ""
    clock = item["publishedAt"][11:19] if item["publicationPrecision"]=="second" else item["publishedAt"][11:16]
    impact = f'<p><strong>Possible Indian-market impact</strong> · {escape(item["impact"])}</p>' if item["impact"] else ""
    return (f'<article class="story-card"><div class="story-meta"><span>{escape(item["source"])}</span>'
            f'<time title="{escape(item["publicationRaw"])}" datetime="{item["publishedAt"]}">{clock} IST</time></div>'
            f'<h3><button type="button" class="story-title" data-news-id="{item["id"]}">{star}{escape(item["title"])}</button></h3>'
            f'<p>{escape(item["summary"])}</p>{impact}<div class="source-strip">{source_link(item["url"], "Read source")}'
            f'<button type="button" class="text-button" data-news-id="{item["id"]}">Summarize / ask</button></div></article>')

def feed_fragment(data, section, day, period, moment, symbol=""):
    if symbol:
        matches = (item for item in data["articles"] if symbol in item["symbols"])
        return dict(html="".join(card(x) for x in matches) or '<p class="empty">No current sourced articles for this company.</p>')
    items = [item for item in data["articles"] if in_section(item, section)]
    date = day or max((item["day"] for item in items), default=moment.astimezone(IST).date().isoformat())
    panels = []
    for key, name, hours in SESSIONS:
        if period and period != key:
            continue
        visible = [i for i in items if i["day"] == date and i["session"] == key]
        body = "".join(card(i) for i in visible) or '<p class="empty">No sourced articles for this window.</p>'
        panels.append(f'<section class="session-column"><div class="session-label {key}"><div><h2>{name}</h2>'
                      f'<p>{hours} IST</p></div><span>{len(visible)}</span></div>{body}</section>')
    checked = data["refreshedAt"]
    state = ("Last source check " + checked[:10] + " · " + checked[11:16] + " IST") if checked else "Waiting for the first source check"
    return dict(day=date, html='<div class="sessions">'+"".join(panels)+'</div>'
                +f'<p class="feed-status">{escape(state)} · <a href="/api/status" target="_blank" rel="noopener">Collection status</a></p>')

def details(item):
    links = "".join(f'<li>{source_link(r["url"],r["name"])} · {escape(r["role"])}</li>' for r in item["links"])
    impact = f'<p><strong>Possible Indian-market impact</strong> · {escape(item["impact"])}</p>' if item["impact"] else ""
    return (f'<div class="dialog-inner"><button class="button dialog-close" aria-label="Close details" autofocus>×</button>'
            f'<div class="story-meta">{escape(item["source"])}</div><h2 id="article-title">{escape(item["title"])}</h2>'
            f'<p>{escape(item["summary"])}</p>{impact}<dl><dt>{escape(item["timeLabel"])} · IST</dt>'
            f'<dd>{escape(item["publishedAt"].replace("T"," ").split("+")[0])}</dd><dt>Publisher timestamp</dt>'
            f'<dd>{escape(item["publicationRaw"])}</dd></dl><ul class="article-sources">{links}</ul>'
            f'<form data-news-chat="{item["id"]}"><label>Ask about this release <input name="question" required maxlength="400"></label> '
            '<button class="button" type="submit">Ask</button></form><div data-answer role="status" aria-live="polite"></div></div>')
