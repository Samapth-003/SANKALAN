"""Import workbook hyperlinks and security identifiers without executing spreadsheet formulas."""
import json
import hashlib
import os
import re
from pathlib import Path
from openpyxl import load_workbook
from .common import canonical, digest, host, on_domain
from .db import ROOT, session

DATA = ROOT / "data"
NIFTY_CAP_SHEETS = {
    "NIFTY Next 50": "NIFTY Next 50", "Large Cap - Next 50": "NIFTY Next 50",
    "Midcap 150": "NIFTY Midcap 150", "Mid Cap - 150": "NIFTY Midcap 150",
    "Smallcap 250": "NIFTY Smallcap 250", "Small Cap - 250": "NIFTY Smallcap 250",
}
# Each adapter is enabled by a matching workbook publisher. Many exchange links share a national feed.
ADAPTERS = [
    ("sec.gov", "SEC EDGAR", "https://www.sec.gov/files/company_tickers.json", "edgar", "Global", "primary", 3600),
    ("rbi.org.in", "Reserve Bank of India", "https://rbi.org.in/pressreleases_rss.xml", "rss", "India", "primary", 60),
    ("rbi.org.in", "Reserve Bank of India", "https://rbi.org.in/notifications_rss.xml", "rss", "India", "primary", 300),
    ("pib.gov.in", "Press Information Bureau", "https://www.pib.gov.in/RssMain.aspx?ModId=6&Lang=1&Regid=3", "rss", "India", "primary", 300),
    ("pib.gov.in", "Press Information Bureau", "https://www.pib.gov.in/AllReleasem.aspx?lang=1&reg=3", "discover", "India", "primary", 600),
    ("sebi.gov.in", "SEBI", "https://www.sebi.gov.in/sebirss.xml", "rss", "India", "primary", 300),
    ("nseindia.in", "NSE", "https://nsearchives.nseindia.com/content/RSS/Online_announcements.xml", "rss", "India", "primary", 120),
    ("nseindia.in", "NSE", "https://www.nseindia.in/api/corporate-announcements?index=equities", "nse", "India", "primary", 300),
    ("bseindia.com", "BSE", "https://www.bseindia.com/data/xml/announcements.xml", "rss", "India", "primary", 180),
    ("federalreserve.gov", "Federal Reserve", "https://www.federalreserve.gov/feeds/press_all.xml", "rss", "Global", "primary", 600),
    ("federalreserve.gov", "Federal Reserve", "https://www.federalreserve.gov/feeds/press_monetary.xml", "rss", "Global", "primary", 600),
    ("bls.gov", "U.S. Bureau of Labor Statistics", "https://www.bls.gov/feed/bls_latest.rss", "rss", "Global", "primary", 900),
    ("bls.gov", "U.S. Bureau of Labor Statistics", "https://www.bls.gov/feed/cpi.rss", "rss", "Global", "primary", 900),
    ("bls.gov", "U.S. Bureau of Labor Statistics", "https://www.bls.gov/feed/ppi.rss", "rss", "Global", "primary", 900),
    ("ecb.europa.eu", "European Central Bank", "https://www.ecb.europa.eu/rss/press.html", "rss", "Global", "primary", 900),
    ("moneycontrol.com", "Moneycontrol", "https://www.moneycontrol.com/rss/latestnews.xml", "rss", "India", "media", 600),
    ("business-standard.com", "Business Standard", "https://www.business-standard.com/rss/markets-106.rss", "rss", "India", "media", 600),
    ("indiatimes.com", "The Economic Times", "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms", "rss", "India", "media", 600),
    ("cnbc.com", "CNBC", "https://www.cnbc.com/id/100727362/device/rss/rss.html", "rss", "Global", "media", 900),
]
MEDIA = {"Market news links", "International News", "US Media"}
GLOBAL = {"Foreign Releases","US Official","Global Official","US Media","International News","Iran and Shipping"}
GOV = {"Government sources","India Authorities","India Market Data","US Official","Global Official","Foreign Releases","Iran and Shipping"}
GOV_DOMAINS = {"rbi.org.in","sebi.gov.in","europa.eu","bankofengland.co.uk","bankofcanada.ca","imf.org",
               "worldbank.org","ukmto.org","iaea.org","federalreserve.gov","boj.or.jp","wto.org","opec.org"}
NEWS_WORDS = re.compile(r"press|news|announc|releases?|filings?|circular|notification|recent action|regulatory update|market news|earnings|communiqu", re.I)
HYPER = re.compile(r'^\s*=\s*HYPERLINK\s*\(\s*"((?:[^"]|"")+)"', re.I)

def link_value(cell):
    if cell.hyperlink and cell.hyperlink.target:
        return canonical(cell.hyperlink.target)
    value = str(cell.value or "")
    match = HYPER.match(value)
    return canonical(match[1].replace('""','"') if match else value)

def get_fields(sheet, row_no):
    headers = [str(c.value or c.column_letter).strip() for c in sheet[row_no]]
    return headers

def discover_role(sheet, fields, col, url):
    h = host(url)
    if sheet == "Company websites" and col in {"Press releases","Investor relations"}:
        if not any(on_domain(h, d) for d in ("youtube.com","facebook.com","linkedin.com","bseindia.com","nseindia.in")):
            return "primary", fields.get("Symbol or code",""), "India"
    if sheet in MEDIA:
        return "media", "", "India" if sheet == "Market news links" else "Global"
    if sheet in GOV:
        primary = (h.endswith((".gov",".gov.in",".nic.in",".gov.uk",".go.jp")) or
                   any(on_domain(h, d) for d in GOV_DOMAINS))
        if primary:
            return "primary", "", "Global" if sheet in GLOBAL else "India"
    return "", "", ""

def extract(folder):
    origins, modes, firms, jobs = [], {}, {}, {}
    explicit_jobs = {}
    for path in sorted(folder.glob("*.xlsx")):
        wb = load_workbook(path, data_only=False)
        for s in wb.worksheets:
            # The supplied books put headers in row 4 or 5. Detect both plus simple row-1 replacements.
            header_no = next((n for n in range(1,min(s.max_row,8)+1)
                              if sum(c.value is not None for c in s[n]) >= 3), None)
            if not header_no:
                continue
            headers = get_fields(s,header_no)
            for cells in s.iter_rows(min_row=header_no+1):
                fields = {k:str(c.value or "").strip() for k,c in zip(headers,cells)}
                first = str(cells[0].value or "")
                isin = fields.get("ISIN") or fields.get("Equity ISIN","")
                if re.fullmatch(r"IN[A-Z0-9]{10}",isin):
                    symbol = fields.get("NSE symbol","")
                    firm = firms.setdefault(isin, dict(name=first, symbol=symbol, bse=fields.get("BSE code",""),indices=set(),priority=0))
                    if symbol:
                        firm["symbol"] = symbol
                    if s.title == "NIFTY 50": firm["indices"].add("NIFTY 50")
                    cap_index = NIFTY_CAP_SHEETS.get(s.title)
                    if cap_index: firm["indices"].add(cap_index)
                    if s.title == "SENSEX 30": firm["indices"].add("SENSEX")
                    if fields.get("NIFTY Bank member","").lower()=="yes": firm["indices"].add("Bank Nifty")
                    if fields.get("Research list","").lower()=="priority": firm["priority"]=1
                for c,col in zip(cells,headers):
                    url = link_value(c)
                    if not url: continue
                    origins.append((path.name,s.title,c.row,col,url))
                    modes.setdefault(url,"reference")
                    if isin and col in {"NSE disclosures","NSE filings","BSE disclosures","BSE filings"}:
                        modes[url]="exchange feed"
                        continue
                    # Optional editor-owned table in any book. An unclassified URL
                    # remains a reference until the operator gives it a source role.
                    if s.title.casefold() == "sources" and col == "URL":
                        role = fields.get("Role", "").casefold()
                        region = fields.get("Region", "").title()
                        kind = fields.get("Format", "").casefold()
                        label = fields.get("Publisher", "")
                        if role in {"primary", "media"} and region in {"India", "Global"} and label and kind in {"rss","atom","html"}:
                            kind = "discover" if kind == "html" else "rss"
                            explicit_jobs[url] = (label, kind, region, role, fields.get("Symbol",""), 3600 if kind == "discover" else 300)
                            modes[url] = "publisher page" if kind == "discover" else "publisher feed"
                        continue
                    role, issuer, region = discover_role(s.title,fields,col,url)
                    context = " ".join(fields.get(k,"") for k in
                                       ("Publication","Publication or dataset","Release or dataset","Destination","Navigation page","Coverage"))
                    if not role or (not issuer and not NEWS_WORDS.search(context+" "+url)): continue
                    if re.search(r"\.(pdf|xlsx?|csv|zip|mp4)$|live-tv|livestream|/live/|youtube\.com",url,re.I):
                        continue
                    if on_domain(host(url), "tataplay.com"):
                        continue  # A channel subscription page, not its newsroom.
                    label = next((fields[k] for k in ("Authority or portal","Publisher","Source","Company") if fields.get(k)),host(url))
                    # A group newsroom can serve multiple issuers; infer those from the article itself.
                    if on_domain(host(url), "pib.gov.in"):
                        label = "Press Information Bureau"
                    if on_domain(host(url), "adani.com"):
                        label, issuer = "Adani Group", ""
                    if url in jobs and jobs[url][4] != issuer:
                        label, issuer = host(url), ""
                    jobs[url] = (label, "discover", region, role, issuer, 3600)
                    modes[url] = "publisher page"
        wb.close()
    hosts = {host(u) for u in modes}
    for domain, name, url, kind, region, role, period in ADAPTERS:
        if any(on_domain(h,domain) for h in hosts):
            jobs[url] = (name,kind,region,role,"",period)
    jobs.update(explicit_jobs)
    return origins,modes,firms,jobs

def sync(force=False):
    folder = Path(os.getenv("WORKBOOK_DIR",DATA/"workbooks"))
    files = sorted(folder.glob("*.xlsx"))
    if not files:
        raise RuntimeError(f"No Excel workbooks in {folder}")
    fingerprint = digest("v9|"+"|".join(f.name+":"+hashlib.sha256(f.read_bytes()).hexdigest() for f in files))
    with session() as db:
        if not force and db.get("catalog")==fingerprint: return
    origins,modes,firms,jobs=extract(folder)
    with session(schema_lock=True) as db:
        if not force and db.get("catalog")==fingerprint: return
        for table in ("origins","links","companies"): db.run("DELETE FROM "+table)
        db.many("INSERT INTO origins VALUES (?,?,?,?,?) ON CONFLICT DO NOTHING",origins)
        db.many("INSERT INTO links VALUES (?,?)",modes.items())
        db.many("INSERT INTO companies VALUES (?,?,?,?,?,?)",(
            (k,v["name"],v["symbol"],v["bse"],json.dumps(sorted(v["indices"])),v["priority"]) for k,v in firms.items()))
        for old in db.rows("SELECT url FROM jobs"):
            if old["url"] not in jobs: db.run("DELETE FROM jobs WHERE url=?",(old["url"],))
        db.many("""INSERT INTO jobs (url,label,kind,region,role,issuer,period) VALUES (?,?,?,?,?,?,?)
                   ON CONFLICT(url) DO UPDATE SET label=excluded.label,kind=excluded.kind,region=excluded.region,
                   role=excluded.role,issuer=excluded.issuer,period=excluded.period""",
                ((url,*values) for url,values in jobs.items()))
        db.set("catalog",fingerprint)
        db.set("book_count",len(files))
        db.set("source_count",len(modes))
        db.set("job_count",len(jobs))
        db.set("company_count",len(firms))

