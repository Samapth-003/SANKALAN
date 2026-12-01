"""A continuous collector with bounded parallelism and a separate fast-feed lane."""
import argparse
import logging
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from urllib.error import HTTPError
from . import catalog
from .common import IST, now
from .db import initialize, session
from .extract import collect, Unavailable
from .news import Classifier, ingest, purge

log=logging.getLogger("sankalan.worker")

def claim(kind,limit,moment):
    if limit<=0 or moment.astimezone(IST).weekday()>=5:return []
    tick=int(moment.timestamp())
    kind_test="=" if kind=="discover" else "<>"
    with session(schema_lock=True) as db:
        jobs=db.rows(f"""SELECT * FROM jobs WHERE due<=? AND kind{kind_test}'discover'
                       ORDER BY due,period,url LIMIT ?""",(tick,limit))
        for j in jobs:
            db.run("UPDATE jobs SET due=? WHERE url=?",(tick+900,j["url"]))
    return jobs

def finish(job,outcome,classifier,moment):
    tick=int(moment.timestamp())
    with session(schema_lock=True) as db:
        if isinstance(outcome,Exception):
            n=job["failures"]+1
            message=("HTTP "+str(outcome.code)) if isinstance(outcome,HTTPError) else (
                str(outcome)[:100] if isinstance(outcome,Unavailable) else type(outcome).__name__)
            delay=min(4*3600,max(job["period"],60)*2**min(n,5))
            retry=getattr(outcome,"headers",{}) or {}
            if str(retry.get("Retry-After","")).isdigit():
                delay=max(delay,int(retry["Retry-After"]))
            db.run("UPDATE jobs SET failures=?,status=?,last_checked=?,due=? WHERE url=?",
                   (n,message,tick,tick+delay,job["url"]))
            return
        counts=Counter()
        if moment.astimezone(IST).weekday()<5:
            for item in outcome: counts[ingest(db,classifier,job,item,moment)]+=1
        note=", ".join(f"{v} {k}" for k,v in counts.items()) or "No eligible timestamped items"
        db.run("UPDATE jobs SET failures=0,status=?,last_checked=?,last_ok=?,due=? WHERE url=?",
               (note,tick,tick,tick+job["period"],job["url"]))

def maintain(moment):
    with session(schema_lock=True) as db:
        removed=purge(db,moment)
        db.set("worker_seen",int(moment.timestamp()))
        if removed:log.info("Expired %d publisher records",removed)

def run(once=False):
    initialize()
    catalog.sync()
    with session() as db: classifier=Classifier(db)
    active={}
    last_maintenance=0
    with ThreadPoolExecutor(6) as fast, ThreadPoolExecutor(4) as pages:
        while True:
            moment=now()
            if time.monotonic()-last_maintenance>=15 or not last_maintenance:
                maintain(moment)
                last_maintenance=time.monotonic()
            for future in list(active):
                if not future.done(): continue
                job=active.pop(future)
                try: result=future.result()
                except Exception as error: result=error
                finish(job,result,classifier,now())
            for lane,pool,capacity in (("rss",fast,6),("discover",pages,4)):
                busy=sum((j["kind"]=="discover")==(lane=="discover") for j in active.values())
                for job in claim(lane,capacity-busy,moment):
                    # Avoid two simultaneous discovery crawls of the same publisher.
                    if lane=="discover" and any(j["kind"]=="discover" and catalog.host(j["url"])==catalog.host(job["url"]) for j in active.values()):
                        with session() as db:db.run("UPDATE jobs SET due=? WHERE url=?",(int(moment.timestamp())+45,job["url"]))
                        continue
                    active[pool.submit(collect,job,moment)]=job
            if once:
                for future,job in active.items():
                    try:result=future.result()
                    except Exception as error:result=error
                    finish(job,result,classifier,now())
                return
            time.sleep(2)

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--once",action="store_true",help="Process one bounded batch of due work")
    args=parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    run(args.once)

