"""One extraction run: reads every feed, keeps what is new or changed, and writes the files the site loads.

Run: python3 build/collect.py             (standard library only, Python 3.9+)
     python3 build/collect.py --if-due    does nothing unless the timetable in every() says so
Writes site/data/{news,company,market,prices,runs}.json and appends every new or changed item to history/YYYY-MM.jsonl.
An item keeps two times: `time`, when the source published it, and `seen`, when it was first extracted here.
A feed that fails keeps its earlier items and is named in runs.json. Nothing is filled in by guesswork.
"""
import re, json, html, os, sys, time, urllib.request, urllib.parse
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'build'))
from judge import judge
DATA, HISTORY = ROOT / 'site/data', ROOT / 'history'
KEEP_DAYS = 7
IST = timezone(timedelta(hours=5, minutes=30))
NOW = datetime.now(IST)
STAMP = NOW.isoformat(timespec='seconds')

# ---------- what is read ----------
BS = 'https://www.business-standard.com/rss/'
BBC = 'https://feeds.bbci.co.uk/news/'
INV = 'https://in.investing.com/rss/'
FEEDS = [  # id, page of the site, publisher, address, keep only market items?
    ('white-house', 'foreign', 'The White House', 'https://www.whitehouse.gov/presidential-actions/feed/', True),
    ('us-register', 'foreign', 'US Federal Register', 'https://www.federalregister.gov/api/v1/documents.json?per_page=20&order=newest'
        + ''.join('&conditions%5Bagencies%5D%5B%5D=' + a for a in ('trade-representative-office-of-united-states', 'foreign-assets-control-office', 'industry-and-security-bureau')), False),
    ('fed', 'foreign', 'US Federal Reserve', 'https://www.federalreserve.gov/feeds/press_all.xml', False),
    ('ecb', 'foreign', 'European Central Bank', 'https://www.ecb.europa.eu/rss/press.html', False),
    ('bbc-mideast', 'foreign', 'BBC', BBC + 'world/middle_east/rss.xml', True),
    ('bbc-us', 'foreign', 'BBC', BBC + 'world/us_and_canada/rss.xml', True),
    ('bbc-asia', 'foreign', 'BBC', BBC + 'world/asia/rss.xml', True),
    ('bbc-europe', 'foreign', 'BBC', BBC + 'world/europe/rss.xml', True),
    ('bs-world', 'foreign', 'Business Standard', BS + 'world-news-221.rss', True),
    ('oil', 'foreign', 'Investing.com', INV + 'news_11.rss', False),
    ('world-economy', 'foreign', 'Investing.com', INV + 'news_14.rss', False),
    ('forex', 'foreign', 'Investing.com', INV + 'news_1.rss', False),
    ('rbi', 'government', 'Reserve Bank of India', 'https://www.rbi.org.in/pressreleases_rss.xml', False),
    ('rbi-rules', 'government', 'Reserve Bank of India', 'https://www.rbi.org.in/notifications_rss.xml', False),
    ('sebi', 'government', 'SEBI', 'https://www.sebi.gov.in/sebirss.xml', False),
    ('pib', 'government', 'Press Information Bureau', 'https://www.pib.gov.in/RssMain.aspx?ModId=6&reg=3&lang=1', False),
    ('bs-markets', 'media', 'Business Standard', BS + 'markets-106.rss', False),
    ('bs-companies', 'media', 'Business Standard', BS + 'companies-101.rss', False),
    ('bs-economy', 'media', 'Business Standard', BS + 'economy-102.rss', False),
    ('bs-finance', 'media', 'Business Standard', BS + 'finance-103.rss', False),
    ('business-today', 'media', 'Business Today', 'https://www.businesstoday.in/rssfeeds/?id=225346', False),
    ('trade-brains', 'media', 'Trade Brains', 'https://tradebrains.in/feed/', False),
    ('pulse', 'media', 'Zerodha Pulse', 'https://pulse.zerodha.com/feed.php', False),
]
CHECKERS = [('alt-news', '', 'Alt News', 'https://www.altnews.in/feed/', False), ('snopes', '', 'Snopes', 'https://www.snopes.com/feed/', False)]   # fact-checkers, used only to catch false stories
MARKET = re.compile(r'\b(oil|crude|brent|opec|gas|lng|tariffs?|sanction\w*|trade|export\w*|import\w*|econom\w+|inflation|interest rates?|central bank|currenc\w+|dollar|yuan|rupee|bonds?|'
                    r'stocks?|markets?|bank\w*|chips?|semiconductors?|rare earths?|offshor\w+|outsourc\w+|visas?|h-1b|india\w*|hormuz|red sea|houthi\w*|iran\w*|israel\w*|'
                    r'missiles?|strikes?|ceasefire|truce|war|nuclear|shipping|tankers?|ukrain\w+|russia\w*|taiwan\w*|china|chinese|billion)\b', re.I)
COUNTRIES = [
    ('United States', r'\bU\.?S\.?A?\b|United States|America\w*|Trump|White House|Federal Reserve|Washington|Wall St'), ('Iran', r'\bIran\w*|Tehran|Hormuz'),
    ('Israel', r'\bIsrael\w*|Gaza|Netanyahu|Hezbollah|Lebanon|Lebanese'), ('Yemen and Red Sea', r'Houthi\w*|Yemen\w*|Red Sea'),
    ('Gulf states', r'Saudi|\bUAE\b|Emirat\w*|Qatar\w*|Kuwait\w*|Oman\b|Iraq\w*|\bOPEC\b'), ('China', r'\bChin(?:a|ese)\b|Beijing|yuan|Hong Kong'),
    ('Russia and Ukraine', r'Russia\w*|Ukrain\w*|Putin|Zelensky\w*|Moscow|Kyiv'), ('Europe', r'\bEU\b|Europe\w*|euro\b|\bECB\b|German\w*|France|French|Ital(?:y|ian)|Poland|Turk\w+'),
    ('United Kingdom', r'\bU\.?K\.?\b|Britain|British|Bank of England|sterling'), ('Japan and Korea', r'Japan\w*|Korea\w*|\byen\b|Tokyo'),
    ('Pakistan', r'Pakistan\w*'), ('India', r'\bIndia\w*|rupee|New Delhi|\bModi\b'),
]
TOPICS = [
    ('Oil and Hormuz', r'\b(oil|crude|brent|opec|lng|natural gas|hormuz|tankers?|refin\w+)\b'), ('Tariffs and trade', r'\b(tariffs?|trade|exports?|imports?|duties|chips?|offshor\w+|visas?|h-1b)\b'),
    ('War and conflict', r'\b(war|missiles?|strikes?|attack\w*|ceasefire|truce|military|houthi\w*|drones?|troops|nuclear|gaza)\b'), ('Sanctions', r'\b(sanction\w*|ofac|embargo|blacklist\w*)\b'),
    ('Rates and currency', r'\b(interest rates?|inflation|central bank|federal reserve|ecb|monetary|dollar|yuan|rupee|yen|euro|currenc\w+|bonds?|yields?)\b'),
]
# NSE subjects that seldom move a price
ROUTINE = re.compile(r'newspaper|trading window|loss of share|duplicate share|certificate under|reg(ulation)?\.? ?74|investor presentation|analysts?/|con\.? ?call|'
                     r'shareholders? meeting|book closure|esop|esps|compliance|postal ballot|address change|voting result|scrutini|annual general|record date', re.I)
BSE_ROUTINE = re.compile(r'regulation\s*(29|31|40|7\s?\()|closure of|prohibition of insider trading', re.I)
QUOTES = [  # group, label, unit, Yahoo symbol
    ('oil', 'Brent crude', '$', 'BZ'), ('oil', 'WTI crude', '$', 'CL'), ('oil', 'Gold', '$', 'GC=F'),
    ('bond', 'US 10-year', '%', '^TNX'), ('bond', 'US 5-year', '%', '^FVX'), ('bond', 'US 30-year', '%', '^TYX'),
    ('fx', 'US dollar', '₹', 'INR=X'), ('fx', 'Euro', '₹', 'EURINR=X'), ('fx', 'British pound', '₹', 'GBPINR=X'), ('fx', 'Japanese yen (100)', '₹', 'JPYINR=X'),
    ('fx', 'UAE dirham', '₹', 'AEDINR=X'), ('fx', 'Chinese yuan', '₹', 'CNYINR=X'), ('fx', 'Euro in dollars', '$', 'EURUSD=X'), ('fx', 'Dollar index', '', 'DX-Y.NYB'),
    ('world', 'S&P 500', '', '^GSPC'), ('world', 'Nasdaq', '', '^IXIC'), ('world', 'Dow Jones', '', '^DJI'), ('world', 'Nikkei 225', '', '^N225'), ('world', 'Hang Seng', '', '^HSI'),
    ('india', 'Nifty 50', '', '^NSEI'), ('india', 'Sensex', '', '^BSESN'), ('india', 'Bank Nifty', '', '^NSEBANK'),
]

# ---------- helpers ----------
def get(url, tries=2):
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0', 'Accept': '*/*'})
    for n in range(tries):
        try: return urllib.request.urlopen(req, timeout=30).read()
        except OSError:
            if n == tries - 1: raise
            time.sleep(2)

def load(name, default):
    try: return json.loads((DATA / name).read_text(encoding='utf-8'))
    except (OSError, ValueError): return default

def save(name, data, rows=None):
    """Writes through a temporary file, so the site never reads half a file."""
    tmp = DATA / (name + '.tmp')
    line = lambda x: json.dumps(x, ensure_ascii=False, separators=(',', ':'))
    if rows is None: text = line(data)
    else: text = line(data)[:-1] + (',' if data else '') + '"items":[\n' + ',\n'.join(map(line, rows)) + '\n]}'
    tmp.write_text(text, encoding='utf-8')
    os.replace(tmp, DATA / name)

def clean(s, n=400):
    s = re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', html.unescape(s or '')))).strip()
    if len(s) <= n: return s
    cut = s[:n]; end = max(cut.rfind(p) for p in ('. ', '? '))
    return cut[:end + 1] if end > n * .4 else cut.rsplit(' ', 1)[0] + '…'

def when(s):
    s = (s or '').strip()
    for f in ('%d-%b-%Y %H:%M:%S', '%d %b, %Y %z', '%a, %d %b %Y %H:%M:%S'):
        try:
            d = datetime.strptime(s, f)
            return d if d.tzinfo else d.replace(tzinfo=IST)
        except ValueError: pass
    for f in (datetime.fromisoformat, parsedate_to_datetime):
        try:
            d = f(s)
            return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
        except (ValueError, TypeError, IndexError): pass

def tags(table, text, flags=0):
    return [name for name, pat in table if re.search(pat, text, flags)]

# ---------- news feeds ----------
def read_feed(feed):
    fid, page, who, addr, strict = feed
    try:
        body, out = get(addr), []
        if fid == 'us-register':
            raw = [(r['title'], r['html_url'], r.get('abstract'), r['publication_date']) for r in json.loads(body)['results']]
        else:
            raw = [(i.findtext('title'), i.findtext('link'), i.findtext('description'), i.findtext('pubDate'))
                   for i in ET.fromstring(body.decode('utf-8-sig').strip()).iter('item')]
        for title, link, text, pub in raw:
            title, link = clean(title), (link or '').strip().split('#')[0].split('?at_medium')[0]
            text = '' if fid in ('rbi', 'rbi-rules', 'oil', 'world-economy', 'forex') else clean(text)
            if not title or not re.match(r'https?://', link): continue
            hay = title + ' ' + text
            if strict and not MARKET.search(hay): continue
            x = dict(id=link, feed=fid, page=page, source=who, title=title, url=link)
            if fid == 'pulse':
                x['source'] = {'ndtvprofit.com': 'NDTV Profit', 'thehindu.com': 'The Hindu', 'livemint.com': 'Mint', 'thehindubusinessline.com': 'BusinessLine', 'moneycontrol.com': 'Moneycontrol',
                    'economictimes.indiatimes.com': 'Economic Times', 'cnbctv18.com': 'CNBC-TV18', 'financialexpress.com': 'Financial Express', 'business-standard.com': 'Business Standard'
                    }.get(h := re.sub(r'^www\.', '', urllib.parse.urlparse(link).netloc), h)
            if text and text != title: x['text'] = text
            d = when(pub)
            if d:
                d = d.astimezone(IST)
                x['time'] = d.isoformat(timespec='seconds')
                if fid in ('us-register', 'sebi'): x['time'] = x['time'][:10]      # these give a date only
            if page == 'foreign':
                x['countries'] = tags(COUNTRIES, hay) or (['United States'] if fid in ('white-house', 'us-register', 'fed') else ['Europe'] if fid == 'ecb' else [])
                if fid in ('white-house', 'us-register', 'fed') and 'United States' not in x['countries']: x['countries'].insert(0, 'United States')
                x['topics'] = tags(TOPICS, hay, re.I)
                if strict and not x['topics']: continue
            out.append(x)
        return fid, out, None if raw else 'empty feed'
    except Exception as e: return fid, [], f'{type(e).__name__}: {e}'[:160]

# ---------- company announcements ----------
def read_nse(days):
    try:
        q = f'&from_date={NOW - timedelta(days=days):%d-%m-%Y}&to_date={NOW:%d-%m-%Y}'
        out, rows = [], [r for board in ('equities', 'sme') for r in json.loads(get(f'https://www.nseindia.in/api/corporate-announcements?index={board}{q}'))]
        for r in rows:
            subject = clean(re.sub(r'\s*\((Sub-)?para.*?\)|-XBRL$', '', r['desc'] or '', flags=re.I))
            if ROUTINE.search(subject): continue
            said = clean(re.sub(r'^.*?has informed the Exchange\s*(about|regarding|that|of)?\s*', '', r['attchmntText'] or '', flags=re.I | re.S))
            link = r['attchmntFile'] or ''
            if not re.match(r'https?://\S+\.\w+$', link): link = 'https://www.nseindia.in/companies-listing/corporate-filings-announcements?symbol=' + urllib.parse.quote(r['symbol'])
            x = dict(id=str(r['seq_id']), nse=r['symbol'], subject=subject, text=clean(r.get('voiceSummary')) or said, url=link)
            d = when(r['an_dt'])
            if d: x['time'] = d.isoformat(timespec='seconds')
            out.append(x)
        seen, uniq = set(), []                                                    # the NSE lists some announcements twice
        for x in out:
            k = (x['nse'], x['text'][:120])
            if k not in seen: seen.add(k); uniq.append(x)
        return 'nse', uniq, None if rows else 'no announcements returned'
    except Exception as e: return 'nse', [], f'{type(e).__name__}: {e}'[:160]

def read_bse():
    """Companies that trade only on the BSE. The feed carries about one day, so a rare run can miss some. Others are read from the NSE."""
    try:
        only = {m[0]: m[1] for m in load('members.json', []) if m[0].isdigit()}
        rows, out = list(ET.fromstring(get('https://www.bseindia.com/data/xml/announcements.xml').decode('utf-8-sig').strip()).iter('item')), []
        for i in rows:
            code, text, link = (i.findtext('scripcode') or '').strip(), clean(i.findtext('description')), (i.findtext('link') or '').strip()
            if code not in only or not text or ROUTINE.search(text) or BSE_ROUTINE.search(text) or not re.match(r'https?://', link): continue
            x = dict(id=link, nse=code, subject='BSE filing', text=text, url=link)
            d = when(i.findtext('pubDate'))
            if d: x['time'] = d.replace(tzinfo=IST).isoformat(timespec='seconds')
            out.append(x)
        return 'bse', out, None if rows else 'no announcements returned'
    except Exception as e: return 'bse', [], f'{type(e).__name__}: {e}'[:160]

def session(x, holidays):
    """The day tab and part of day an announcement belongs to. News from a run of closed days shares one tab, dated the last closed day before the market reopens."""
    d = datetime.fromisoformat(x.get('time') or x['seen'])
    off = lambda day: day.weekday() > 4 or day.isoformat() in holidays
    day = d.date()
    if off(day):
        while off(day + timedelta(days=1)): day += timedelta(days=1)
        return day.isoformat(), 'closed'
    t = d.strftime('%H:%M')
    return day.isoformat(), 'pre' if t < '09:15' else 'live' if t < '15:30' else 'post'

# ---------- prices ----------
def yahoo(sym, rng='1mo'):
    r = json.loads(get(f'https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}?range={rng}&interval=1d'))['chart']['result'][0]
    m = r['meta']; tz = timezone(timedelta(seconds=m.get('gmtoffset', 0)))
    day = lambda t: datetime.fromtimestamp(t, tz).date().isoformat()
    bars = [[day(t), c] for t, c in zip(r.get('timestamp', []), r['indicators']['quote'][0].get('close', [])) if c is not None]
    return m['regularMarketPrice'], m['regularMarketTime'], day(m['regularMarketTime']), bars, m.get('regularMarketChangePercent')

def quote(q):
    group, label, unit, sym = q
    try:
        if sym in ('BZ', 'CL'):       # the continuous series jumps when it moves to the next month, so follow one contract
            price = yahoo(sym + '=F')[0]; got = None
            for k in range(1, 6):
                y, m = divmod(NOW.month - 1 + k, 12)
                try: c = yahoo(f'{sym}{"FGHJKMNQUVXZ"[m]}{(NOW.year + y) % 100}.NYM')
                except Exception: continue
                if abs(c[0] - price) < .011: got = c; break
            if not got: return label, None, 'no matching contract'
        else: got = yahoo(sym)
        last, at, today, bars, moved = got
        if bars and bars[-1][0] >= today: last = bars.pop()[1]                   # today's bar carries the latest or closing price
        prev = bars[-1][1] if bars else None
        k = 100 if 'yen' in label else 1
        x = dict(group=group, label=label, unit=unit, value=round(last * k, 4), time=datetime.fromtimestamp(at, IST).isoformat(timespec='seconds'), seen=STAMP,
                 source='Yahoo Finance', url='https://finance.yahoo.com/quote/' + urllib.parse.quote(sym + ('=F' if sym in ('BZ', 'CL') else '')))
        if prev: x['change'], x['pct'] = round((last - prev) * k, 4), round((last / prev - 1) * 100, 2)
        elif moved is not None: x['change'], x['pct'] = round((last - last / (1 + moved / 100)) * k, 4), round(moved, 2)   # no daily history: the source's own change
        x['days'] = [[d, round(c * k, 4)] for d, c in bars[-22:]] + [[today, x['value']]]
        return label, x, None
    except Exception as e: return label, None, f'{type(e).__name__}: {e}'[:160]

def rbi_rates():
    """Policy rates, as printed on the RBI home page."""
    t = clean(re.sub(r'<(script|style).*?</\1>', ' ', get('https://www.rbi.org.in/').decode('utf-8', 'replace'), flags=re.S), 10 ** 6)
    t = t[t.index('Policy Repo Rate'):]
    pick = lambda name: (m := re.search(re.escape(name) + r' : ([\d.]+)%', t)) and float(m[1])
    out = dict(rates=[[n, pick(n)] for n in ('Policy Repo Rate', 'Standing Deposit Facility Rate', 'Marginal Standing Facility Rate', 'Bank Rate', 'CRR', 'SLR') if pick(n)], seen=STAMP, url='https://www.rbi.org.in/')
    return out

# ---------- timetable ----------
def every(now, holidays):
    """Minutes between extractions. The same rule is in cloud/worker.js: change both."""
    if now.weekday() > 4 or now.date().isoformat() in holidays: return 540
    return 5 if '09:30' <= now.strftime('%H:%M') <= '15:30' else 360

def due(now, last, holidays):
    return not last or now - last >= timedelta(minutes=every(now, holidays) - 1.5)

def tell(ran):
    """Lets the GitHub workflow know whether there is anything to put online."""
    if os.environ.get('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'], 'a') as f: f.write(f"ran={'yes' if ran else 'no'}\n")

# ---------- one run ----------
def merge(old, got, fields):
    """NEW if never seen, UPDATED if the source changed its words, otherwise left as it was."""
    items, new, upd = {x['id']: x for x in old}, [], []
    for x in got:
        o = items.get(x['id'])
        if o is None:
            x.update(seen=STAMP, status='New'); items[x['id']] = x; new.append(x)
        elif any(o.get(f) != x.get(f) for f in fields):
            x.update(seen=o['seen'], updated=STAMP, status='Updated'); items[x['id']] = x; upd.append(x)
    return items, new, upd

def at(x):
    seen, t = datetime.fromisoformat(x['seen']), x.get('time')
    if not t: return seen
    t = datetime.fromisoformat(t)
    return min(t if t.tzinfo else t.replace(tzinfo=IST), seen)

def main():
    DATA.mkdir(parents=True, exist_ok=True); HISTORY.mkdir(exist_ok=True)
    news, comp, market, runs = load('news.json', {'items': []}), load('company.json', {'items': []}), load('market.json', {}), load('runs.json', [])
    if '--if-due' in sys.argv and not due(NOW, runs and datetime.fromisoformat(runs[0]['time']), market.get('holidays', {})):
        print('Not due yet.'); tell(False); return 0
    limit = NOW - timedelta(days=KEEP_DAYS)
    errors, holidays, got = {}, market.get('holidays', {}), []
    old_quotes = {q['label']: q for q in market.get('quotes', [])}
    with ThreadPoolExecutor(12) as pool:
        nse = pool.submit(read_nse, 2 if comp['items'] and runs and NOW - datetime.fromisoformat(runs[0]['time']) < timedelta(days=1.5) else KEEP_DAYS)
        bse = pool.submit(read_bse)
        rbi = pool.submit(rbi_rates)
        hol = pool.submit(lambda: json.loads(get('https://www.nseindia.in/api/holiday-master?type=trading'))['CM'])
        state = pool.submit(lambda: json.loads(get('https://www.nseindia.in/api/marketStatus')))
        stocks = pool.submit(lambda: json.loads(get('https://www.nseindia.in/api/live-analysis-stocksTraded'))['total']['data'])
        quotes = list(pool.map(quote, QUOTES))
        checked = list(pool.map(read_feed, CHECKERS))
        for fid, items, err in pool.map(read_feed, FEEDS):
            got += items
            if err: errors[fid] = err
    # items
    # a page that was too old when first read must not come back as new on each run
    dated = lambda x: not x.get('time') or at({**x, 'seen': STAMP}) > limit
    once = {}                                                   # two feeds of one publisher can carry the same story
    for x in got: once.setdefault(x['id'], x)
    items, new, upd = merge(news['items'], filter(dated, once.values()), ('title', 'text'))
    _, cgot, err = nse.result()
    if err: errors['nse'] = err
    _, bgot, err = bse.result()
    if err: errors['bse'] = err
    citems, cnew, cupd = merge(comp['items'], filter(dated, cgot + bgot), ('subject', 'text'))
    # fact-checks of the last 30 days, then sort every story
    checks = {c['url']: c for c in news.get('checks', []) if at(c) > NOW - timedelta(days=30)}
    for fid, found, err in checked:
        if err: errors[fid] = err
        for c in found: checks.setdefault(c['url'], {k: c[k] for k in ('source', 'title', 'text', 'url', 'time') if k in c} | {'seen': STAMP})
    # prices
    qs = []
    for label, q, err in quotes:
        if err: errors['price: ' + label] = err
        if q and 'pct' not in q and label in old_quotes:                          # the source gives no history, so use earlier extractions
            days = [d for d in old_quotes[label]['days'] if d[0] < q['days'][-1][0]][-22:]
            if days: q['days'], q['change'], q['pct'] = days + q['days'], round(q['value'] - days[-1][1], 4), round((q['value'] / days[-1][1] - 1) * 100, 2)
        if q or label in old_quotes: qs.append(q or old_quotes[label])            # an old quote keeps its old extraction time
    try: market['rbi'] = rbi.result()
    except Exception as e: errors['rbi rates'] = str(e)[:160]
    try: holidays.update({datetime.strptime(h['tradingDate'], '%d-%b-%Y').date().isoformat(): h['description'].strip('*') for h in hol.result()})
    except Exception as e: errors['holidays'] = str(e)[:160]
    try:
        s = state.result(); g = s.get('giftnifty') or {}
        market['nse'] = dict(status=next(m['marketStatus'] for m in s['marketState'] if m['market'] == 'Capital Market'), seen=STAMP)
        if g.get('LASTPRICE'):
            qs.append(dict(group='world', label='GIFT Nifty', unit='', value=g['LASTPRICE'], change=float(g['DAYCHANGE']), pct=float(g['PERCHANGE']), source='NSE', url='https://www.nseindia.in/',
                           time=datetime.strptime(g['TIMESTMP'], '%d-%b-%Y %H:%M').replace(tzinfo=IST).isoformat(), seen=STAMP))
    except Exception as e: errors['nse status'] = str(e)[:160]
    try: save('prices.json', {'seen': STAMP, 'stocks': {r['symbol']: [r['lastPrice'], r['pchange']] for r in stocks.result() if r['series'] in ('EQ', 'BE', 'SM', 'ST', 'BZ')}})
    except Exception as e: errors['stock prices'] = str(e)[:160]
    market.update(quotes=qs, holidays=holidays, updated=STAMP)
    # write
    keep = lambda d: sorted((x for x in d.values() if at(x) > limit), key=lambda x: (at(x), x['id']), reverse=True)
    for x in citems.values(): x['day'], x['part'] = session(x, holidays)
    save('news.json', {'updated': STAMP, 'checks': list(checks.values())}, judge(keep(items), checks.values(), NOW, at)); save('company.json', {'updated': STAMP}, keep(citems)); save('market.json', market)
    changed = new + upd + cnew + cupd
    with open(HISTORY / f'{NOW:%Y-%m}.jsonl', 'a', encoding='utf-8') as f:
        for x in changed: f.write(json.dumps({**x, 'run': STAMP}, ensure_ascii=False) + '\n')
    run = dict(time=STAMP, set='weekend' if NOW.weekday() > 4 else 'holiday' if NOW.date().isoformat() in holidays else 'working day', new=len(new) + len(cnew), updated=len(upd) + len(cupd), errors=errors,
               message='' if changed else 'NO NEW VERIFIED INFORMATION')
    save('runs.json', [run] + runs[:299])
    print(json.dumps(run, indent=1)); print(len(keep(items)), 'news,', len(keep(citems)), 'company items kept')
    ok = len(errors) < len(FEEDS); tell(ok)
    return 0 if ok else 1

if __name__ == '__main__': sys.exit(main())
