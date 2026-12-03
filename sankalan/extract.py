"""Fetch publisher-owned feeds, filings and dated article pages. No browser cookies required."""
import io
import json
import os
import re
import threading
import time
from dataclasses import dataclass
from urllib.error import HTTPError
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from urllib.robotparser import RobotFileParser

from lxml import etree, html
from pypdf import PdfReader
from .common import canonical, host, on_domain, stamp, eligible
from .filings import parse_pdf

UA = "SankalanResearch/1.0"
MAX_BYTES = 4_000_000
EXCHANGE = {"NSE": ("nseindia.in","nseindia.com"), "BSE": ("bseindia.com",)}
class Unavailable(Exception):
    pass

@dataclass
class Item:
    title: str
    body: str
    url: str
    raw_time: str
    symbol: str = ""
    results: dict | None = None

def allowed(url, job):
    url = canonical(url)
    configured = host(job["url"])
    domains = (configured,)
    if job["kind"]=="edgar" and on_domain(configured,"sec.gov"):
        domains = ("sec.gov",)
    elif any(on_domain(configured,d) for d in EXCHANGE.get(job["label"],())):
        domains = EXCHANGE[job["label"]]
    return bool(url.startswith("https://") and any(on_domain(host(url),d) for d in domains))

class Redirects(HTTPRedirectHandler):
    def __init__(self, job):
        self.job = job
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not allowed(newurl,self.job):
            raise Unavailable("Redirect outside publisher")
        return super().redirect_request(req,fp,code,msg,headers,newurl)

_sec_lock=threading.Lock()
_sec_last=0.0

def fetch(url,job):
    global _sec_last
    agent=UA
    if on_domain(host(url),"sec.gov"):
        contact=os.getenv("SEC_CONTACT","").strip()
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+",contact):
            raise Unavailable("Set SEC_CONTACT on the worker for EDGAR access")
        agent=f"{UA} {contact}"
        with _sec_lock:
            time.sleep(max(0,0.22-(time.monotonic()-_sec_last)))
            _sec_last=time.monotonic()
    if not allowed(url,job):
        raise Unavailable("Outside publisher")
    req = Request(url,headers={"User-Agent":agent,"Accept":"*/*","Accept-Encoding":"identity"})
    with build_opener(Redirects(job)).open(req, timeout=6) as r:
        data = r.read(MAX_BYTES+1)
        if len(data)>MAX_BYTES: raise Unavailable("Publisher file exceeds size limit")
        return data, canonical(r.geturl())

_robots = {}
_robots_lock = threading.Lock()

def page_allowed(url, job):
    site = urlsplit(url)
    base = f"{site.scheme}://{site.netloc}"
    with _robots_lock:
        entry = _robots.get(base)
    if not entry or entry[0] < time.monotonic():
        try:
            data,_ = fetch(base+"/robots.txt",job)
            policy = RobotFileParser()
            policy.parse(data.decode("utf-8","replace").splitlines())
        except HTTPError as e:
            policy = e.code in (404,410)
        except (OSError,ValueError,Unavailable):
            policy = False
        with _robots_lock:
            _robots[base] = (time.monotonic() + (3600 if policy is not False else 300), policy)
    else:
        policy = entry[1]
    return policy if isinstance(policy,bool) else policy.can_fetch(UA,url)

def tidy(value):
    return re.sub(r"\s+"," ",str(value or "")).strip()

def plain(value):
    if not value: return ""
    try: return tidy(html.fragment_fromstring(value,create_parent="div").text_content())
    except (ValueError,etree.ParserError): return tidy(value)

def feed_root(data, job):
    strict = etree.XMLParser(no_network=True, resolve_entities=False)
    try:
        return etree.fromstring(data, parser=strict)
    except etree.XMLSyntaxError as error:
        # A malformed NSE filing must not suppress other complete, independently
        # parseable items. Do not recover field boundaries or infer missing text.
        if job["label"] != "NSE" or not re.match(br"(?:\xef\xbb\xbf)?\s*(?:<\?xml[^?]*\?>\s*)?<rss\b", data, re.I):
            raise Unavailable(f"Unreadable XML feed: {error.msg[:96]}") from error
        root = etree.Element("rss")
        fragments = re.split(br"(?=<item\b)", data, flags=re.I)
        for block in fragments[1:1001]:
            close = re.search(br"</item\s*>", block, re.I)
            if not close:
                continue
            fragment = block[:close.end()]
            # Escape only bare ampersands outside CDATA and leave existing XML entities intact.
            sections = re.split(br"(<!\[CDATA\[.*?\]\]>)", fragment, flags=re.S)
            for i in range(0, len(sections), 2):
                sections[i] = re.sub(br"&(?!amp;|lt;|gt;|apos;|quot;|#\d+;|#x[\da-fA-F]+;)", b"&amp;", sections[i])
            try:
                root.append(etree.fromstring(b"".join(sections), parser=strict))
            except etree.XMLSyntaxError:
                continue
        if not len(root):
            raise Unavailable(f"No complete exchange RSS entries: {error.msg[:96]}") from error
        return root

def xml_items(data, base, job):
    root = feed_root(data, job)
    if etree.QName(root).localname.lower() not in {"rss","rdf","feed"}:
        raise Unavailable("Publisher did not return RSS or Atom")
    def field(node, *names):
        for name in names:
            nodes = node.xpath('./*[local-name()=$key]',key=name)
            if nodes: return "".join(nodes[0].itertext()).strip()
        return ""
    entries = root.xpath('//*[local-name()="item" or local-name()="entry"]')
    for node in entries[:1000]:
        link = field(node,"link")
        if not link:
            hrefs = node.xpath('./*[local-name()="link" and (not(@rel) or @rel="alternate")]/@href')
            link = hrefs[0] if hrefs else ""
        raw = field(node,"pubDate","published","date")
        body = field(node,"encoded","content","description","summary")
        title = plain(field(node,"title"))
        # Some filing feeds put the attachment inside the description and use a shared archive as link.
        if job["label"] in EXCHANGE:
            attachments=re.findall(r'https?://[^\s"<>]+?\.pdf(?:\?[^\s"<>]*)?',body,re.I)
            link = next((a for a in attachments if allowed(a,job)),link)
            if re.search(r"/(ann\.html|corporate-filings-announcements|corporatehome\.html)(?:[?#]|$)",link,re.I): continue
        if not link: continue
        url = canonical(urljoin(base,link))
        if url == base or (urlsplit(url).path == "/" and not urlsplit(url).query):
            continue
        if allowed(url,job):
            yield Item(title,plain(body),url,raw)

def nse_items(data,job):
    entries=json.loads(data)
    if not isinstance(entries,list): raise Unavailable("Exchange JSON unavailable")
    for row in entries[:1500]:
        link=canonical(row.get("attchmntFile",""))
        # an_dt / sort_date are the exchange receipt time. Only exchdisstime
        # establishes when this filing became publicly available on NSE.
        broadcast = row.get("exchdisstime")
        if not broadcast or not allowed(link,job): continue
        name = row.get("sm_name") or row.get("symbol","")
        title = tidy(f"{name} — {row.get('desc') or 'Exchange filing'}")
        yield Item(title,plain(row.get("attchmntText") or row.get("desc") or ""),link,
                   broadcast,row.get("symbol",""))

def article_page(tree, url):
    def objects(obj):
        if isinstance(obj,list):
            for x in obj: yield from objects(x)
        if isinstance(obj,dict):
            yield obj
            if "@graph" in obj: yield from objects(obj["@graph"])
    def first(xpath):
        result = tree.xpath(xpath)
        return tidy(result[0]) if result else ""
    title = raw = body = ""
    for script in tree.xpath('//script[contains(@type,"ld+json")]/text()'):
        try:
            for node in objects(json.loads(script)):
                t=node.get("@type","")
                if not any(x in ("Article","NewsArticle","Report","PressRelease","ReportageNewsArticle") for x in (t if isinstance(t,list) else [t])): continue
                raw, title, body = node.get("datePublished",""),node.get("headline",""),node.get("articleBody","")
                if raw and title: break
        except (TypeError,ValueError): pass
        if raw and title: break
    raw = raw or first('//meta[@property="article:published_time" or @itemprop="datePublished" or @name="datePublished"]/@content') or first('//*[@itemprop="datePublished"]/@datetime | //article//time[@pubdate]/@datetime')
    # PIB labels local release time in the article masthead.
    if on_domain(host(url),"pib.gov.in"):
        match=re.search(r"Posted\s+On\s*:\s*(\d{1,2}\s+[A-Z]+\s+\d{4}\s+\d{1,2}:\d{2}\s*[AP]M)",tidy(tree.text_content()),re.I)
        raw = raw or (match[1] if match else "")
        title = (title or first('//meta[@property="og:title"]/@content') or
                 tidy(" ".join(tree.xpath('//*[contains(@class,"ReleaseTitle") or contains(@class,"release-title") or @id="ContentPlaceHolder1_Titleh2"]//text()'))))
    title = title or tidy(" ".join(tree.xpath("//h1//text()"))) or first('//meta[@property="og:title"]/@content')
    paragraphs=tree.xpath('//article//p | //*[@itemprop="articleBody"]//p | //main//p | //*[contains(@class,"ReleaseText") or contains(@class,"release-text") or contains(@class,"PressReleasePage") or @id="contentdiv"]//p')
    body=plain(body) if body else tidy(" ".join(tidy(p.text_content()) for p in paragraphs[:18]))
    return Item(tidy(title),body[:6500],url,str(raw))

def parse_html(data):
    try:
        data.decode("utf-8")
        encoding="utf-8"
    except UnicodeDecodeError:
        encoding=None
    return html.fromstring(data,parser=html.HTMLParser(no_network=True,encoding=encoding))

def discover(data, base, job, get_page):
    tree = parse_html(data)
    result=article_page(tree,base)
    if result.title and result.raw_time and result.body:
        return [result],0
    feed_links=tree.xpath('//link[contains(@type,"rss") or contains(@type,"atom")]/@href')
    for ref in feed_links[:2]:
        url=canonical(urljoin(base,ref))
        if not allowed(url,job): continue
        try:
            data,final=get_page(url)
            return list(xml_items(data,final,job)),0
        except (OSError,ValueError,etree.Error,Unavailable): continue
    candidates={}
    for a in tree.xpath("//a[@href]"):
        u=canonical(urljoin(base,a.get("href")))
        label=tidy(a.text_content())
        if (u and u!=base and allowed(u,job) and len(label)>=22 and
            (re.search(r"news|press|releas|/media/|article|/20\d\d/|prid=|PR\\.aspx|/circular|notification",u,re.I)
             or a.xpath('ancestor::article')) and not u.lower().endswith((".pdf",".zip",".csv")) and u not in candidates):
            candidates[u] = label
    # A multi-ministry listing often leads with ceremonial events. Spend the
    # bounded article-read budget on market headlines before checking the rest.
    from .news import MARKET
    ordered = sorted(candidates, key=lambda u: not MARKET.search(candidates[u]))
    items=[]
    errors=0
    for u in ordered[:6]:
        try:
            body,final=get_page(u)
            item=article_page(parse_html(body),final)
            if item.title and item.raw_time and item.body: items.append(item)
        except (OSError,ValueError,etree.Error,Unavailable): errors+=1
    return items,errors

def zone_for(job):
    return "Asia/Kolkata" if job["region"]=="India" else ""

def edgar_items(data,job,moment,get_page):
    from .news import US, FOREIGN_CHANNELS
    tickers=json.loads(data)
    issuers={v["cik_str"]:v for v in tickers.values() if v.get("ticker") in US}
    items=[]
    errors=0
    for cik,company in issuers.items():
        try:
            encoded,_=fetch(f"https://data.sec.gov/submissions/CIK{int(cik):010d}.json",job)
            recent=json.loads(encoded)["filings"]["recent"]
            for pos,form in enumerate(recent["form"][:60]):
                if form not in ("8-K","8-K/A","10-Q","10-K"): continue
                raw=recent["acceptanceDateTime"][pos]
                ts=stamp(raw)
                if not ts or not eligible(ts,moment): continue
                acc=recent["accessionNumber"][pos].replace("-","")
                file=recent["primaryDocument"][pos]
                url=f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc}/{file}"
                detail,final=get_page(url)
                doc=parse_html(detail)
                for node in doc.xpath('//script|//style|//*[local-name()="ix:hidden"]'): node.drop_tree()
                blocks=[tidy(p.text_content()) for p in doc.xpath("//p|//div[not(div or p)]")]
                passages=[p for p in blocks if len(p)>40 and any(rx.search(p) for rx,_ in FOREIGN_CHANNELS)]
                if passages:
                    title=f"{company['title']} — {form} filing"
                    items.append(Item(title," ".join(passages)[:6500],final,raw,company["ticker"]))
        except (OSError,ValueError,KeyError,Unavailable,etree.Error):
            errors+=1
    if issuers and errors==len(issuers): raise Unavailable("SEC company filings unavailable")
    return items

def collect(job,moment):
    def get_page(u):
        if not page_allowed(u,job): raise Unavailable("Publisher crawl policy or access unavailable")
        return fetch(u,job)
    if job["kind"]=="edgar":
        data,_=fetch(job["url"],job)
        return edgar_items(data,job,moment,get_page)
    if job["kind"]=="discover":
        data,base=get_page(job["url"])
        if re.search(br"<(?:rss|feed|rdf:RDF)(?:\s|>)",data[:2048],re.I):
            items,errors=list(xml_items(data,base,job)),0
        else:
            items,errors=discover(data,base,job,get_page)
        if errors and not items: raise Unavailable("Publisher article pages unavailable")
    else:
        data,base=fetch(job["url"],job)
        items=list(nse_items(data,job) if job["kind"]=="nse" else xml_items(data,base,job))
    # Read primary documents when a release has a thin description or lacks publisher time.
    # A feed-supplied timestamp still belongs to the publisher.
    budget=6
    result=[]
    for item in items:
        ts=stamp(item.raw_time,zone_for(job))
        if ts and not eligible(ts,moment): continue
        # A long feed caption is not a source for structured financial figures.
        # Prioritize known Reliance filings within the existing request budget.
        financial_pdf = (
            urlsplit(item.url).path.lower().endswith(".pdf")
            and (item.symbol or job.get("issuer") or "").upper() in ("", "RELIANCE")
            and re.search(r"\b(?:reliance industries|reliance industries limited|financial results|integrated filing)\b",
                          item.title + " " + item.body[:500], re.I)
            and ((item.symbol or job.get("issuer") or "").upper() == "RELIANCE"
                 or re.search(r"\bReliance Industries\b",item.title + " " + item.body[:500],re.I))
        )
        if budget and job["role"]=="primary" and job["kind"]!="discover" and (not ts or len(item.body)<140 or financial_pdf):
            budget-=1
            try:
                detail,final=get_page(item.url)
                if detail.startswith(b"%PDF") and ts:
                    reader=PdfReader(io.BytesIO(detail))
                    excerpt=tidy(" ".join(p.extract_text() or "" for p in reader.pages[:2]))
                    item.body=tidy(item.body+" "+excerpt)[:6500]
                    if financial_pdf and allowed(final,job):
                        item.results=parse_pdf(detail,final)
                elif not detail.startswith(b"%PDF"):
                    full=article_page(parse_html(detail),final)
                    item.body=full.body or item.body
                    if not ts: item.raw_time=full.raw_time
            except Exception:
                pass  # A blocked attachment can still have a usable original feed description.
        result.append(item)
    return result

