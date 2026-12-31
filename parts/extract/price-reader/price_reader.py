"""Reads oil prices, currency values and US bond yields from official free sources. Needs only Python, no key or account.

    from price_reader import read
    prices, errors = read()
    for p in prices: print(p["label"], p["unit"], p["value"], p["time"], p["source"])
"""
import csv
import io
import json
import math
import re
import urllib.request
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))
KEEP = 23   # days that come with each price, enough for a chart of one month
JUMP = .4   # a larger move in one step is more likely an error or tampering than a price
ECB = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist-90d.xml"
TREASURY = "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
FRED = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DCOILBRENTEU,DCOILWTICO&cosd="
PPAC = "https://ppac.gov.in/"
OIL = {"DCOILBRENTEU": "Brent crude", "DCOILWTICO": "WTI crude"}
YIELDS = {"10 Yr": "US 10-year", "5 Yr": "US 5-year", "30 Yr": "US 30-year"}
MONTHS = ["april", "may", "june", "july", "august", "september", "october", "november", "december", "january", "february", "march"]


def get(url, data=None, agent="Mozilla/5.0"):
    headers = {"Accept": "*/*"} | ({"User-Agent": agent} if agent else {})
    with urllib.request.urlopen(urllib.request.Request(url, data.encode() if data else None, headers), timeout=30) as reply:
        return reply.read(20_000_000).decode("utf-8-sig")


def number(text):
    """None for anything that is not a number, such as 'nan'."""
    try:
        return n if math.isfinite(n := float(text)) else None
    except (TypeError, ValueError):
        return None


def make(group, label, unit, days, source, url):
    """One price with its last days. days: {date: value}."""
    if not days:
        raise ValueError("no values")
    rows = sorted(days.items())[-KEEP:]
    last = rows[-1][1]
    if last <= 0 or len(rows) > 1 and abs(last / rows[-2][1] - 1) > JUMP:
        raise ValueError(f"{label} of {last} does not look right")
    change = last - rows[-2][1] if len(rows) > 1 else None
    return dict(group=group, label=label, unit=unit, value=last, time=rows[-1][0], source=source, url=url, days=[list(r) for r in rows],
                change=None if change is None else round(change, 4), pct=None if change is None else round(change / rows[-2][1] * 100, 2))


def oil(text):
    """Spot prices of the US Energy Information Administration, two to five days old."""
    rows = list(csv.DictReader(io.StringIO(text)))
    day = lambda r: r.get("observation_date") or r.get("DATE")
    return [make("oil", label, "$", {day(r): v for r in rows if (v := number(r.get(key))) is not None},
                 "US Energy Information Administration, from FRED", "https://fred.stlouisfed.org/series/" + key) for key, label in OIL.items()]


def yields(text):
    rows = [(datetime.strptime(r["Date"], "%m/%d/%Y").date().isoformat(), r) for r in csv.DictReader(io.StringIO(text))]
    return [make("bond", label, "%", {d: v for d, r in rows if (v := number(r.get(key))) is not None}, "US Treasury",
                 TREASURY + "TextView?type=daily_treasury_yield_curve") for key, label in YIELDS.items()]


def treasury(now, get=get):
    """The Treasury has one file for each year. That of a new year is missing until its first trading day is over."""
    file = lambda year: get(f"{TREASURY}daily-treasury-rates.csv/{year}/all?type=daily_treasury_yield_curve&field_tdr_date_value={year}&_format=csv")
    try:
        return yields(file(now.year))
    except (OSError, ValueError):
        if now.month > 1:
            raise
        return yields(file(now.year - 1))


def currencies(text):
    """Daily reference rates of the European Central Bank. Rupee values are calculated from two of its rates."""
    days = {d: {c: float(r) for c, r in re.findall(r'currency="(\w+)" rate="([\d.]+)"', part)}
            for d, part in re.findall(r'<Cube time="([\d-]+)">(.*?)</Cube>\s*(?=<Cube time|</Cube>)', text, re.S)}
    def pair(label, unit, value, *needs):
        return make("fx", label, unit, {d: round(value(r), 4) for d, r in days.items() if all(c in r for c in needs)}, "European Central Bank",
                    "https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates/html/index.en.html")
    return [pair("US dollar", "₹", lambda r: r["INR"] / r["USD"], "INR", "USD"), pair("Euro", "₹", lambda r: r["INR"], "INR"),
            pair("British pound", "₹", lambda r: r["INR"] / r["GBP"], "INR", "GBP"), pair("Japanese yen (100)", "₹", lambda r: 100 * r["INR"] / r["JPY"], "INR", "JPY"),
            pair("Chinese yuan", "₹", lambda r: r["INR"] / r["CNY"], "INR", "CNY"), pair("Euro in dollars", "$", lambda r: r["USD"], "USD")]


def basket(now, get=get):
    """The mix of crude oil that Indian refineries import, from the oil ministry. The day's price stands in a note under its table."""
    year = now.year - (now.month < 4)       # April to March
    for y in (year, year - 1):              # in the first days of April the new year has no table yet
        rows = json.loads(get(PPAC + "AjaxController/getInternationalPricesCrudeOil", f"financialYear={y}-{y + 1}&reportBy=4&pageId=30"))["result"]
        rows = list(rows.values()) if isinstance(rows, dict) else rows
        if rows:
            break
    day, value = re.search(r"Indian Basket as on (\d\d?\.\d\d?\.\d{4}) is \$\s*([\d.]+\d)", " ".join(r["title"] for r in rows), re.I).groups()
    price = make("oil", "Indian basket crude", "$", {datetime.strptime(day, "%d.%m.%Y").date().isoformat(): float(value)},
                 "Petroleum Planning & Analysis Cell", PPAC + "prices/international-prices-of-crude-oil")
    price["months"] = [[m.capitalize(), v] for m in MONTHS if (v := number(rows[0].get(m)))][-2:]
    return [price]


def read(now=None, get=get):
    """All prices, and the errors by source. One source that fails does not stop the others."""
    now = now or datetime.now(IST)
    start = (now - timedelta(days=45)).date().isoformat()
    jobs = {"oil": lambda: oil(get(f"{FRED}{start},{start}", agent=None)),   # FRED lets a program that calls itself a browser wait
            "Indian basket": lambda: basket(now, get), "bonds": lambda: treasury(now, get), "currencies": lambda: currencies(get(ECB))}
    prices, errors = [], {}
    for name, job in jobs.items():
        try:
            prices += job()
        except Exception as e:
            errors[name] = f"{type(e).__name__}: {e}"[:160]
    return prices, errors


if __name__ == "__main__":
    found, failed = read()
    for p in found:
        print(f"{p['label']:<22}{p['unit']} {p['value']:<10}{p['time']}  {p['source']}")
    for name, error in failed.items():
        print("Not read:", name, "-", error)
