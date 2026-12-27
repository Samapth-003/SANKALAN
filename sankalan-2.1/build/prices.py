"""Prices from official sources. They replace Yahoo Finance, which does not allow automatic reading.

- Bond yields: the US Treasury's daily file.
- Currencies: the European Central Bank's daily reference rates. Rupee values are calculated from its two rates.
- Oil: the US Energy Information Administration's spot prices, from the file that FRED offers. Two to five days old.
- Indian basket crude oil: the oil ministry's Petroleum Planning & Analysis Cell (PPAC), which posts it about once per working day.
- Nifty 50 and Bank Nifty: the NSE's market status, which collect.py reads anyway, and the closing levels that SMRITI keeps.
There is no such source for gold, for foreign share indices or for the level of the Sensex, so they are not shown.
The live Brent price is not collected here: the reader's browser loads it from TradingView, see site/app.js.
"""
import csv, io, json, math, re
from datetime import datetime, timedelta

KEEP = 23                          # days in a chart
JUMP = .4                          # a larger move in one step is more likely an error or tampering than a price
OIL_EVERY = timedelta(hours=6)     # the file changes once a day at most
ECB = 'https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist-90d.xml'
TREASURY = 'https://home.treasury.gov/resource-center/data-chart-center/interest-rates/'
FRED = 'https://fred.stlouisfed.org/graph/fredgraph.csv?id=DCOILBRENTEU,DCOILWTICO&cosd='
NSE = 'https://www.nseindia.in/'
PPAC = 'https://ppac.gov.in/'
BASKET = 'Indian basket crude'
OIL = {'DCOILBRENTEU': 'Brent crude', 'DCOILWTICO': 'WTI crude'}
YIELDS = {'10 Yr': 'US 10-year', '5 Yr': 'US 5-year', '30 Yr': 'US 30-year'}
LABELS = [*OIL.values(), BASKET, *YIELDS.values(), 'US dollar', 'Euro', 'British pound', 'Japanese yen (100)', 'Chinese yuan', 'Euro in dollars', 'Nifty 50', 'Bank Nifty']

def make(group, label, unit, days, source, url, stamp, old=None, time=None, move=None):
    """One price with its last days. days: {date: value}. Days that the source no longer lists come from the earlier page."""
    if not days: raise ValueError('no values')
    if old and old.get('source') == source: days = dict(old['days']) | days
    rows = sorted(days.items())[-KEEP:]
    last = rows[-1][1]
    if not math.isfinite(last) or last <= 0 or len(rows) > 1 and abs(last / rows[-2][1] - 1) > JUMP: raise ValueError(f'{label} of {last} does not look right')
    q = dict(group=group, label=label, unit=unit, value=rows[-1][1], time=time or rows[-1][0], seen=stamp, source=source, url=url, days=[list(r) for r in rows])
    if move is None and len(rows) > 1: move = rows[-1][1] - rows[-2][1]
    if move is not None: q['change'], q['pct'] = round(move, 4), round(move / (q['value'] - move) * 100, 2)
    return q

def number(text):
    """None for anything that is not a number, such as 'nan'."""
    try: return n if math.isfinite(n := float(text)) else None
    except (TypeError, ValueError): return None

def oil(text, stamp, old):
    rows = list(csv.DictReader(io.StringIO(text)))
    day = lambda r: r.get('observation_date') or r.get('DATE')
    return [make('oil', label, '$', {day(r): v for r in rows if (v := number(r.get(key))) is not None}, 'US Energy Information Administration, from FRED', 'https://fred.stlouisfed.org/series/' + key, stamp, old.get(label))
            for key, label in OIL.items()]

def basket(post, now, stamp, old):
    """The newest daily price stands in a note under PPAC's table of monthly averages."""
    year = now.year - (now.month < 4)          # April to March
    for y in (year, year - 1):                 # in the first days of April the new year has no table yet
        rows = json.loads(post(PPAC + 'AjaxController/getInternationalPricesCrudeOil', f'financialYear={y}-{y + 1}&reportBy=4&pageId=30'))['result']
        rows = list(rows.values()) if isinstance(rows, dict) else rows
        if rows: break
    day, value = re.search(r'Indian Basket as on (\d\d?\.\d\d?\.\d{4}) is \$\s*([\d.]+\d)', ' '.join(r['title'] for r in rows), re.I).groups()
    if not 5 < float(value) < 500: raise ValueError(f'{value} is not a price')
    q = make('basket', BASKET, '$', {datetime.strptime(day, '%d.%m.%Y').date().isoformat(): float(value)}, 'Petroleum Planning & Analysis Cell', PPAC + 'prices/international-prices-of-crude-oil', stamp, old.get(BASKET))
    names = ['april', 'may', 'june', 'july', 'august', 'september', 'october', 'november', 'december', 'january', 'february', 'march']
    q['months'] = [[m.capitalize(), v] for m in names if (v := number(rows[0].get(m)))][-2:]
    return [q]

def yields(text, stamp, old):
    rows = [(datetime.strptime(r['Date'], '%m/%d/%Y').date().isoformat(), r) for r in csv.DictReader(io.StringIO(text))]
    return [make('bond', label, '%', {d: v for d, r in rows if (v := number(r.get(key))) is not None}, 'US Treasury', TREASURY + 'TextView?type=daily_treasury_yield_curve', stamp, old.get(label))
            for key, label in YIELDS.items()]

def treasury(text, now, stamp, old):
    """The Treasury has one file for each year. That of a new year is missing until its first trading day is over."""
    file = lambda year: text(f'{TREASURY}daily-treasury-rates.csv/{year}/all?type=daily_treasury_yield_curve&field_tdr_date_value={year}&_format=csv')
    try: return yields(file(now.year), stamp, old)
    except (OSError, ValueError):
        if now.month > 1: raise
        return yields(file(now.year - 1), stamp, old)

def currencies(text, stamp, old):
    days = {d: {c: float(r) for c, r in re.findall(r'currency="(\w+)" rate="([\d.]+)"', part)} for d, part in re.findall(r'<Cube time="([\d-]+)">(.*?)</Cube>\s*(?=<Cube time|</Cube>)', text, re.S)}
    def pair(label, unit, value, needs):
        return make('fx', label, unit, {d: round(value(r), 4) for d, r in days.items() if all(c in r for c in needs)}, 'European Central Bank', 'https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates/html/index.en.html', stamp, old.get(label))
    return [pair('US dollar', '₹', lambda r: r['INR'] / r['USD'], ('INR', 'USD')), pair('Euro', '₹', lambda r: r['INR'], ('INR',)), pair('British pound', '₹', lambda r: r['INR'] / r['GBP'], ('INR', 'GBP')),
            pair('Japanese yen (100)', '₹', lambda r: 100 * r['INR'] / r['JPY'], ('INR', 'JPY')), pair('Chinese yuan', '₹', lambda r: r['INR'] / r['CNY'], ('INR', 'CNY')), pair('Euro in dollars', '$', lambda r: r['USD'], ('USD',))]

def india(status, sessions, stamp, old):
    """status: the NSE's market status. sessions: SMRITI's closing levels, {date: {'NIFTY': {'close', 'change'}}}."""
    closes = lambda index: {d: s[index]['close'] for d, s in sessions.items() if 'close' in s.get(index, {})}
    out = []
    m = next((m for m in status.get('marketState', []) if m.get('index') == 'NIFTY 50' and number(m.get('last'))), None)
    if m:
        t = datetime.strptime(m['tradeDate'], '%d-%b-%Y %H:%M')
        out.append(make('india', 'Nifty 50', '', closes('NIFTY') | {t.date().isoformat(): float(m['last'])}, 'NSE', NSE, stamp, old.get('Nifty 50'), t.isoformat(timespec='seconds') + '+05:30', number(m.get('variation'))))
    if days := closes('BANKNIFTY'):
        last = max(days); change = sessions[last]['BANKNIFTY'].get('change')
        out.append(make('india', 'Bank Nifty', '', days, 'NSE', NSE, stamp, old.get('Bank Nifty'), last + 'T15:30:00+05:30', None if change is None else round(days[last] - days[last] / (1 + change / 100), 2)))
    return out

def read(get, status, sessions, now, old, rest=()):
    """All prices, and the errors by source. A source that fails, or is named in rest, keeps its earlier prices, with their earlier extraction time."""
    stamp, found, errors = now.isoformat(timespec='seconds'), {}, {}
    text = lambda url, **more: get(url, **more).decode('utf-8-sig')
    start = (now - timedelta(days=45)).date().isoformat()
    start = f'{start},{start}'          # one for each series, or FRED sends all days since 1986
    waited = lambda: not all(l in old for l in OIL.values()) or now - datetime.fromisoformat(old['Brent crude']['seen']) >= OIL_EVERY
    jobs = {
        'US Treasury': lambda: treasury(text, now, stamp, old),
        'European Central Bank': lambda: currencies(text(ECB), stamp, old),
        # FRED answers Python under its own name, and lets a program that calls itself a browser wait
        'oil prices': lambda: oil(text(FRED + start, agent=None), stamp, old) if waited() else [],
        'Indian basket': lambda: basket(lambda url, data: text(url, data=data), now, stamp, old),
        'NSE index levels': lambda: india(status(), sessions, stamp, old),
    }
    for name, job in jobs.items():
        if name in rest: continue
        try: found |= {q['label']: q for q in job()}
        except Exception as e: errors['price: ' + name] = f'{type(e).__name__}: {e}'[:160]
    return [q for label in LABELS if (q := found.get(label) or old.get(label))], errors
