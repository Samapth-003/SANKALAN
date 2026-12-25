"""Market relevance, editorial priority and conservative event grouping."""
import csv
import json
import re
from collections import defaultdict
from datetime import datetime
from difflib import SequenceMatcher
from .common import IST, canonical, digest, eligible, floor_date, host, on_domain, stamp
from .db import ROOT

MARKET = re.compile(r"\b(earnings|revenues?|profits?|loss(?:es)?|dividends?|results|buyback|capital expenditure|capex|merger|acqui\w+|stake|tariffs?|sanctions?|exports?|imports?|contracts?|order wins?|order worth|order received|orders? (?:from|for)|letter of (?:award|intent)|allotment|fundrais\w*|bond[s]?|interest rates?|repo rate|policy rates?|monetary policy|inflation|consumer price|producer price|payrolls?|crude|brent|liquidity|reserves?|exchange rate|rupee|gdp|industrial production|tax(?:es|ation)?|levy|subsid\w+|investment|bank credit|lending|banking|capital markets?|securities market|regulat(?:ion|ory)|circular|penalt(?:y|ies)|default|insolvency|approv(?:ed|al)|production|guidance|financial statements?|credit ratings?|supply disruption|capacity expansion|interest margin|turnover|sharehold\w*|stock split)\b",re.I)
RUMOUR = re.compile(r"\brumou?rs?\b|\bunconfirmed\b|\bunverified\b|sources (?:say|said)|people familiar|reportedly|according to people|is speculated|fake news",re.I)
FOREIGN_CHANNELS = [
    (r"\b(?:tariffs?|export controls?|duties|sanctions?|trade restrictions?)\b.{0,100}\b(?:India|Indian)\b|\b(?:India|Indian)\b.{0,100}\b(?:tariffs?|export controls?|duties|sanctions?)\b","The measure names India. Check the affected products, effective date and exemptions for exposure among Indian exporters or importers."),
    (r"\b(?:U\.?S\.?|United States)\s+(?:producer price index|consumer price index|employment situation|nonfarm payrolls?|PCE price index)\b","This U.S. economic release can change rate expectations and the dollar, with potential effects on the rupee and Indian bond yields."),
    (r"\b(?:brent|crude oil|oil supply|oil prices?|oil exports?|oil shipments?)\b","India imports crude oil. A price or supply change can affect refiners, airlines and the import bill."),
    (r"\b(?:strait of hormuz|red sea|suez canal)\b.{0,100}\b(?:freight|shipping|oil|tankers?|transit|closure)\b|\b(?:shipping|tankers?)\b.{0,100}\b(?:hormuz|red sea|suez)\b","Disruption on this route can change freight, insurance and delivery costs for Indian importers and exporters."),
    (r"\b(?:federal funds|fomc|federal reserve.{0,45}(?:rate|monetary policy)|treasury yields?|dollar index|u\.?s\.? (?:consumer prices?|inflation|payrolls)|personal consumption expenditures)\b","U.S. rates and dollar expectations can affect the rupee, Indian bond yields and foreign portfolio flows."),
    (r"\b(?:india|indian)\b.{0,80}\b(?:tariffs?|duties|exports?|imports?|suppliers?|manufacturing|investment|plants?|semiconductors?|outsourcing|contracts?|sales)\b|\b(?:tariffs?|suppliers?|exports?|investments?|manufacturing|plants?|contracts?)\b.{0,80}\b(?:india|indian)\b","The report identifies Indian trade, production or investment exposure. The financial effect depends on the terms described."),
    (r"\b(?:usd/inr|indian rupee)\b","Changes in the rupee can affect import costs, exporter receipts and currency hedges."),
]
FOREIGN_CHANNELS=[(re.compile(pattern,re.I),why) for pattern,why in FOREIGN_CHANNELS]
STOP=set("the a an of to at in for as from its by is with and that on new has have had said says announces announced announcement informed informs exchange regarding company limited ltd results release press issued board meeting filing under regulation read more".split())
ALIASES={"RELIANCE":["Reliance Industries","RIL","Reliance Jio Infocomm","Jio Platforms","Reliance Retail Ventures","Reliance Retail"],
         "ADANIPORTS":["Adani Ports"],"ADANIENSOL":["Adani Energy Solutions"],"ADANIENT":["Adani Enterprises"],
         "LT":["Larsen and Toubro","L&T"],"SBIN":["State Bank of India","SBI"],
         "TCS":["Tata Consultancy Services","TCS"],"M&M":["Mahindra and Mahindra"],
         "SBILIFE":["SBI Life"],"SBICARD":["SBI Cards","SBI Card"],
         "AAPL":["Apple Inc","Apple","AAPL"],"NVDA":["Nvidia","NVDA"],"MSFT":["Microsoft","MSFT"],
         "AMZN":["Amazon.com","Amazon","AMZN"],"GOOGL":["Alphabet Inc","Alphabet","Google"],
         "AVGO":["Broadcom"],"META":["Meta Platforms"],"LLY":["Eli Lilly"],"TSLA":["Tesla"]}
# These names contain a listed company's name but belong to somebody else.
NOT_COMPANIES=["Reserve Bank of India"]
US=set("AAPL NVDA MSFT AMZN GOOGL AVGO META LLY TSLA".split())

def words(text):
    return set(re.findall(r"[a-z0-9]+",text.lower()))-STOP

def sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9₹\"(])|\n+",text) if len(s.strip())>=15]

class Classifier:
    def __init__(self,db):
        self.companies={}
        self.alias={}
        for f in db.rows("SELECT * FROM companies"):
            sym=f["symbol"] or f["bse"]
            if not sym: continue
            f["indices"]=json.loads(f["indices"])
            self.companies[sym]=f
            name=re.sub(r"\s+(limited|ltd\.?)$", "", f["name"],flags=re.I).strip()
            # Long legal names are safer than short common ticker words such as IT or IDEA.
            if len(name)>=6 and (len(name.split())>1 or f["indices"]):
                self.alias[name.lower()]=sym
            # Headlines drop "The" and "Company": The South Indian Bank, SBI Life Insurance Company.
            short=re.sub(r"^the\s+|(?:\s+(?:&|and))?\s+company$","",name,flags=re.I).strip()
            if len(short.split())>1 and (f["indices"] or re.search(r"\bbank\b",short,re.I)):
                self.alias.setdefault(short.lower(),sym)
            if f["indices"] and len(sym)>4 and sym not in {"RELIANCE","ETERNAL","TITAN","TRENT","INDIGO"}:
                self.alias[sym.lower()]=sym
        for sym,names in ALIASES.items():
            for name in names:self.alias[name.lower()]=sym
        for name in NOT_COMPANIES:self.alias[name.lower()]=""
        self.by_first=defaultdict(list)
        for name,sym in self.alias.items():
            first=re.match(r"\w+",name)
            if first:self.by_first[first[0]].append((re.compile(r"(?<!\w)"+re.escape(name)+r"(?!\w)",re.I),sym))
        self.weights=defaultdict(list)
        with (ROOT/"data"/"index_priority.csv").open(encoding="utf-8") as f:
            for r in csv.DictReader(f): self.weights[r["symbol"]].append(r)

    def identify(self,text,hint):
        syms={hint} if hint and (hint in self.companies or hint in US) else set()
        spans=[]
        for word in set(re.findall(r"\w+",text.lower())):
            for rx,s in self.by_first.get(word,()):
                if s=="AAPL" and re.search(r"\bapples? (?:growers?|orchards?|harvest|fruit|juice)\b",text,re.I): continue
                spans.extend((m.start(),m.end(),s) for m in rx.finditer(text))
        # A shorter name inside a longer one is a different company. "State Bank of India"
        # is not "Bank of India", and neither is the Reserve Bank of India.
        for start,end,s in spans:
            if s and not any(a<=start and end<=b and b-a>end-start for a,b,_ in spans): syms.add(s)
        return sorted(syms)

    def classify(self,item,job,moment):
        text=item.title+" "+item.body[:1600]
        symbols=self.identify(text,(item.symbol or job.get("issuer","")))
        impact=""
        global_story=(job["region"]=="Global")
        if global_story:
            subject=text
            if on_domain(host(job["url"]), "bls.gov"):
                subject="U.S. "+subject
            impact=next((why for rx,why in FOREIGN_CHANNELS if rx.search(subject)),"")
            if not impact: return None
        if not (MARKET.search(text) or impact): return None
        if RUMOUR.search(text): return None
        indices=set()
        marked=[]
        for s in symbols:
            f=self.companies.get(s,{})
            indices.update(f.get("indices",[]))
            if s=="RELIANCE": marked.append((1000,"Reliance group priority",""))
            elif f.get("priority"): marked.append((650,"Workbook research priority · "+s,""))
            for w in self.weights.get(s,[]):
                indices.add(w["index"])
                rank=int(w["rank"])
                if rank<=5 or (w["index"]=="S&P 500" and rank<=10):
                    weight = f" ({w['weight_pct']}%)" if w['weight_pct'] else ""
                    reason=f"{s} · {w['index']} rank {rank}{weight} · {w['as_of']}"
                    marked.append((800-rank,reason,w["source"]))
        score,reason,rank_url=max(marked,default=(30 if indices else 0,"",""))
        return symbols,sorted(indices),impact,score,reason,rank_url

def material_amounts(text):
    text=text.lower().replace(",","")
    hits=re.findall(r"(?:₹|\brs\.?\s*|\busd\s*|\binr\s*|\$)\s*(\d+(?:\.\d+)?)\s*(crores?|lakhs?|billions?|millions?)?|(\d+(?:\.\d+)?)\s*(%|crores?|lakhs?|billions?|millions?|basis points?|bps)",text)
    return sorted({(a or c)+" "+(b or d).rstrip("s") for a,b,c,d in hits})

def signature(title,body):
    # Include the filing description to disambiguate generic exchange headlines.
    content=(title+" "+body[:250]) if len(words(title))<5 else title
    amounts = material_amounts(title+" "+body[:400])
    # A revised figure or unit can turn a matching headline into a separate event.
    currencies = sorted(set(re.findall(r"₹|\$|€|£|\b(?:USD|INR|EUR|GBP|Rs\.?)\b", title+" "+body[:400], re.I)))
    units = {"₹":"INR", "RS":"INR", "RS.":"INR", "$":"USD", "€":"EUR", "£":"GBP"}
    codes = sorted({units.get(c.upper(), c.upper()) for c in currencies})
    return " ".join(sorted(words(content)))+"|"+",".join(amounts)+"|" + ",".join(codes)

def similar(a,b):
    a,_,units_a=a.partition("|")
    b,_,units_b=b.partition("|")
    amounts_a,_,currency_a=units_a.partition("|")
    amounts_b,_,currency_b=units_b.partition("|")
    if currency_a and currency_b and currency_a != currency_b:return False
    if amounts_a and amounts_b and amounts_a!=amounts_b:return False
    left,right=set(a.split()),set(b.split())
    if min(len(left),len(right))<4: return False
    numbers=lambda t: set(re.findall(r"\d+(?:\.\d+)?",t))
    if numbers(a)!=numbers(b):return False
    # Conflicting actions must retain independent records.
    opposites=({"cut","cuts","reduced","decline","falls","lower","down"},{"hike","hikes","raises","increase","rises","higher","up"})
    if any(left & x and right & y for x,y in (opposites,opposites[::-1])):return False
    qualifiers = {"no","not","denies","denied","cancels","withdraws","withdrawn","cancelled","revised","revises","correction","corrected","proposed","proposes"}
    if (left & qualifiers) != (right & qualifiers):return False
    return len(left&right)/len(left|right)>=.72 or SequenceMatcher(None,a,b).ratio()>=.91

def ingest(db, classifier, job, item, moment):
    from .extract import allowed, zone_for
    url=canonical(item.url)
    if not allowed(url,job):return "off-domain"
    uid=digest(url)
    published=stamp(item.raw_time,zone_for(job))
    if published is None or not eligible(published,moment):return "outside window or missing clock"
    if len(item.title)<4 or len(item.body.strip())<24:return "insufficient text"
    info=classifier.classify(item,job,moment)
    if not info:
        db.run("DELETE FROM articles WHERE id=? AND publisher=?",(uid,job["label"]))
        return "held"
    syms,indices,impact,score,reason,rank_url=info
    sig=signature(item.title,item.body)
    anchor=",".join(syms) or next((k for k in ("repo","inflation","brent","tariff","fomc","liquidity","gdp","crude","monetary","sebi") if k in sig),"general")
    old=db.run("SELECT cluster,signature,role,financial_results FROM articles WHERE id=?",(uid,)).fetchone()
    if old and old["role"]=="primary" and job["role"]!="primary":return "already stored"
    cluster=uid
    if old and old["signature"]==sig:
        cluster=old["cluster"]
    else:
        if old and old["cluster"]==uid and db.run("SELECT 1 FROM articles WHERE cluster=? AND id<>? LIMIT 1",(uid,uid)).fetchone():
            cluster=digest(uid+sig)
        rows=db.rows("""SELECT cluster,signature,publisher,published FROM articles WHERE anchor=? AND published BETWEEN ? AND ? AND id<>?
                        ORDER BY published DESC""",(anchor,published-36*3600,published+36*3600,uid))
        for r in rows:
            if similar(sig,r["signature"]):
                cluster=r["cluster"]
                break
    financial_results = (
        json.dumps(item.results, ensure_ascii=False, allow_nan=False)
        if job["role"] == "primary" and getattr(item, "results", None) else
        old["financial_results"] if old and old["signature"] == sig else None
    )
    fields=(uid,cluster,url,job["label"],item.title[:500],item.body[:6500],published,item.raw_time,
            int(moment.timestamp()),job["role"],job["region"],impact,json.dumps(syms),json.dumps(indices),score,reason,rank_url,sig,anchor,financial_results)
    cols="id cluster url publisher title evidence published raw_time first_seen role region impact symbols indices score reason rank_url signature anchor financial_results".split()
    mutable=[c for c in cols if c not in {"id","first_seen"}]
    db.run(f"INSERT INTO articles ({','.join(cols)}) VALUES ({','.join('?' for _ in cols)}) ON CONFLICT(id) DO UPDATE SET "+
           ",".join(f"{c}=excluded.{c}" for c in mutable),fields)
    return "stored"

def purge(db,moment):
    return db.run("DELETE FROM articles WHERE published<?",(floor_date(moment),)).rowcount

def earliest_primary(db,moment,cluster):
    return db.rows("""SELECT * FROM articles WHERE cluster=? AND published BETWEEN ? AND ? AND role='primary'
                     ORDER BY published ASC,id""",(cluster,floor_date(moment),int(moment.timestamp())))

def result_data(row):
    value = row.get("financial_results")
    return json.loads(value) if value else None


def story(row):
    dt=datetime.fromtimestamp(row["published"],IST)
    window="day" if (9,0,0)<=(dt.hour,dt.minute,dt.second)<=(16,0,0) else "overnight"
    parts=sentences(row["evidence"])
    brief=next((p for p in parts if MARKET.search(p)),next(iter(parts),row["evidence"]))
    return dict(id=row["cluster"],title=row["title"],summary=brief[:420],url=row["url"],
                publisher=row["publisher"],published_at=dt.isoformat(),publisher_time=row["raw_time"],region=row["region"],
                window=window,impact=row["impact"],symbols=json.loads(row["symbols"]),
                indices=json.loads(row["indices"]),priority=row["score"]>=600,reason=row["reason"],rank_url=row["rank_url"],
                financial_results=result_data(row))

