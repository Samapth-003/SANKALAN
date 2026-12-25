import base64
import binascii
import os
import secrets
from contextlib import asynccontextmanager
from datetime import date, datetime, time, timedelta
from threading import BoundedSemaphore
from typing import Literal
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, HTMLResponse
from pydantic import BaseModel, Field
from . import catalog, page
from .assistant import answer
from .common import IST, floor_date, now
from .db import ROOT, initialize, session
from .metrics import latest_market
from .news import earliest_primary, result_data, story

@asynccontextmanager
async def startup(app):
    if os.getenv("RENDER") and not all(os.getenv(k) for k in ("DATABASE_URL","APP_EMAIL","APP_PASSWORD")):
        raise RuntimeError("Set DATABASE_URL, APP_EMAIL and APP_PASSWORD on the Render web service")
    if bool(os.getenv("APP_EMAIL"))!=bool(os.getenv("APP_PASSWORD")):
        raise RuntimeError("Set both APP_EMAIL and APP_PASSWORD")
    initialize()
    catalog.sync()
    yield

app=FastAPI(lifespan=startup,docs_url=None,redoc_url=None,openapi_url=None)
WEB=ROOT/"web"
ai_slots=BoundedSemaphore(3)

@app.exception_handler(RequestValidationError)
async def invalid_request(request:Request,exc:RequestValidationError):
    # Leave the rejected input out. It can hold text that cannot be sent back as UTF-8.
    return JSONResponse({"detail":[{"loc":list(e["loc"]),"msg":e["msg"],"type":e["type"]} for e in exc.errors()]},422)

@app.middleware("http")
async def access(request:Request,call_next):
    if os.getenv("APP_PASSWORD") and request.url.path!="/healthz":
        auth=request.headers.get("authorization","")
        supplied=b""
        if auth.startswith("Basic "):
            try: supplied=base64.b64decode(auth[6:],validate=True)
            except (ValueError,binascii.Error):pass
        expected=(os.environ["APP_EMAIL"]+":"+os.environ["APP_PASSWORD"]).encode()
        if not secrets.compare_digest(supplied,expected):
            return JSONResponse({"detail":"Sign in to SANKALAN"},401,headers={"WWW-Authenticate":'Basic realm="SANKALAN", charset="UTF-8"'})
    origin = request.headers.get("origin")
    if request.method == "POST" and origin:
        try:
            parsed = urlsplit(origin)
            valid = (
                parsed.scheme == ("https" if os.getenv("RENDER") else request.url.scheme)
                and parsed.scheme in {"http", "https"}
                and parsed.netloc.lower() == request.headers.get("host", "").lower()
                and not (parsed.username or parsed.password or parsed.path or parsed.query or parsed.fragment)
            )
        except ValueError:
            valid = False
        if not valid:
            return JSONResponse({"detail":"Invalid origin"}, 403)
    response=await call_next(request)
    policy = "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    if request.url.path == "/Sankalan.html":
        policy = policy.replace("script-src 'self'", f"script-src 'sha256-{page.snapshot_assets()[0]}'")
        policy = policy.replace("frame-ancestors 'none'", "frame-ancestors 'self'").replace("frame-src 'self'", "frame-src https://www.tradingview-widget.com")
    response.headers.update({"Cache-Control":"no-store", "X-Content-Type-Options":"nosniff",
                             "Referrer-Policy":"no-referrer", "Content-Security-Policy":policy})
    return response

@app.get("/", response_class=HTMLResponse)
def home():
    return page.HOST_PAGE

@app.get("/Sankalan.html")
def original():
    return FileResponse(page.ORIGINAL, media_type="text/html")

@app.get("/bridge.js")
def javascript():
    return FileResponse(WEB/"app.js", media_type="text/javascript")

@app.get("/api/market")
def market():
    moment = now()
    return {**page.snapshot(moment), "observed": latest_market(moment)}

@app.get("/api/quotes")
def quotes():
    return {"observed": latest_market(now())}

@app.get("/api/history")
def history():
    return {**page.snapshot_assets()[1], "saved": True}

@app.get("/api/heatmap/{index}")
def heatmap(index: Literal["nifty50", "nifty500", "sensex30"]):
    return {**page.snapshot_assets()[2][index], "saved": True}

@app.get("/ui/feed")
def panel(section: Literal["government","channels","rbi","foreign","world","us","nifty","banks","sensex"]="government",
          day: date | None = None, period: Literal["","day","overnight","pre","present","post"]="",
          symbol: str=Query("",max_length=35), scope: Literal["nifty50","large","mid","small"] | None=None):
    moment = now()
    nifty_scope = (scope or "nifty50") if section == "nifty" and not symbol else None
    return page.feed_fragment(page.snapshot(moment, nifty_scope=nifty_scope), section,
                              day.isoformat() if day else "", period, moment, symbol, nifty_scope=nifty_scope)

@app.get("/ui/story/{cluster}", response_class=HTMLResponse)
def detail(cluster: str):
    item = next(iter(page.snapshot(now(), cluster)["articles"]), None)
    if item is None:
        raise HTTPException(404, "Story expired or unavailable")
    return page.details(item)

@app.get("/healthz")
def health():
    with session() as db: db.run("SELECT 1").fetchone()
    return {"ok":True}

@app.get("/api/status")
def status():
    with session() as db:
        t=int(now().timestamp())
        s=db.rows("""SELECT COUNT(*) AS sources,COALESCE(SUM(CASE WHEN failures>0 THEN 1 ELSE 0 END),0) AS errors,
                     COALESCE(SUM(CASE WHEN last_ok>0 THEN 1 ELSE 0 END),0) AS reached,
                     MAX(last_checked) AS checked FROM jobs""")[0]
        last=int(db.get("worker_seen",0))
        issues=db.rows("""SELECT label,url,status,last_checked FROM jobs WHERE failures>0
                          ORDER BY CASE WHEN role='primary' THEN 0 ELSE 1 END,last_checked DESC,url LIMIT 8""")
        return {**s,"issues":issues,"worker":"waiting" if not last else ("running" if t-last<150 else "delayed"),
                "last_check":s["checked"] or None,"books":int(db.get("book_count",0)),
                "registered_links":int(db.get("source_count",0)),"weekend":now().astimezone(IST).weekday()>=5}

@app.get("/api/news")
def feed(region:Literal["all","India","Global"]="all",index:Literal["all","NIFTY 50","Bank Nifty","SENSEX","S&P 500"]="all",
         window:Literal["all","day","overnight"]="all",day:date|None=None,priority:bool=False,
         q:str=Query(default="",max_length=120),offset:int=Query(default=0,ge=0,le=1_000_000),limit:int=Query(default=25,ge=1,le=80)):
    moment=now()
    args=[floor_date(moment),int(moment.timestamp())]
    where=["rn=1"]
    if region!="all":where.append("region=?");args.append(region)
    if index!="all":where.append("indices LIKE ?");args.append('%"'+index+'"%')
    if priority:where.append("score>=600")
    if q.strip():
        like="%"+q.strip().lower().replace("!","!!").replace("%","!%").replace("_","!_")+"%"
        where.append("(LOWER(title) LIKE ? ESCAPE '!' OR LOWER(symbols) LIKE ? ESCAPE '!' OR LOWER(evidence) LIKE ? ESCAPE '!')")
        args.extend([like]*3)
    if day and not 2000<=day.year<=2100:
        raise HTTPException(422,"Choose a date between 2000 and 2100")
    if day:
        lo=datetime.combine(day,time.min,IST)
        hi=lo+timedelta(days=1)
        if window=="overnight":
            lo=lo-timedelta(hours=8)+timedelta(seconds=1)
            hi=datetime.combine(day,time(9),IST)
        where.append("published>=? AND published<?");args.extend([int(lo.timestamp()),int(hi.timestamp())])
    # IST has a fixed UTC+05:30 offset. The modulo expression works in SQLite and Postgres.
    if window!="all":
        op="BETWEEN" if window=="day" else "NOT BETWEEN"
        where.append(f"((published+19800) % 86400) {op} 32400 AND 57600")
    query="""WITH ranked AS (SELECT *,ROW_NUMBER() OVER(PARTITION BY cluster ORDER BY published,id) AS rn
             FROM articles WHERE role='primary' AND published BETWEEN ? AND ?)
             SELECT * FROM ranked WHERE """+" AND ".join(where)+" ORDER BY score DESC,published DESC,id LIMIT ? OFFSET ?"
    with session() as db:
        rows=db.rows(query,(*args,limit+1,offset))
        items = [story(r) for r in rows[:limit]]
        missing = {item["id"]: item for item in items if not item["financial_results"]}
        if missing:
            placeholders = ",".join("?" for _ in missing)
            for row in db.rows(
                f"SELECT cluster,financial_results FROM articles WHERE cluster IN ({placeholders}) "
                "AND role='primary' AND financial_results IS NOT NULL AND published BETWEEN ? AND ? "
                "ORDER BY published,id",
                (*missing, *args[:2]),
            ):
                item = missing.pop(row["cluster"], None)
                if item is not None:
                    item["financial_results"] = result_data(row)
    return {"items":items,"more":len(rows)>limit}

class Question(BaseModel):
    question:str=Field(min_length=1,max_length=400)

@app.get("/api/news/{cluster}/sources")
def sources(cluster:str):
    moment=now()
    with session() as db:
        if not earliest_primary(db,moment,cluster):raise HTTPException(404,"Story expired or unavailable")
        rows=db.rows("""SELECT publisher,url,published,raw_time,role FROM articles WHERE cluster=? AND published BETWEEN ? AND ?
                        ORDER BY CASE WHEN role='primary' THEN 0 ELSE 1 END,published""",(cluster,floor_date(moment),int(moment.timestamp())))
    return {"items":[dict(r,published_at=datetime.fromtimestamp(r["published"],IST).isoformat()) for r in rows]}

@app.post("/api/news/{cluster}/ask")
def ask(cluster:str,data:Question):
    with session() as db: docs=earliest_primary(db,now(),cluster)
    if not docs:raise HTTPException(404,"Story expired or unavailable")
    if not ai_slots.acquire(blocking=False):raise HTTPException(429,"Assistant is busy. Try again shortly.")
    try:return answer(data.question.strip(),docs)
    finally:ai_slots.release()

