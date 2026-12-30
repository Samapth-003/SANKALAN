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
import prices
from judge import judge
DATA, HISTORY = ROOT / 'site/data', ROOT / 'history'
KEEP_DAYS = 3                      # Sam's rule: Monday's news goes when Thursday begins, Tuesday's when Friday begins, and so on
# News from after the close, such as Friday evening's, stays until the first session after it has closed (Sam's choice, 29 December 2026).
# False deletes it strictly after three days, which is before the market opens on Monday.
KEEP_FOR_OPENING = True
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
    ('pulse', 'media', 'Zerodha Pulse', 'https://pulse.zerodha.com/feed.php', False),
]
# Publishers whose terms forbid automatic reading. Zerodha Pulse passes on some of them.
BARRED = re.compile(r'https?://([^/]+\.)?(businesstoday\.in|tradebrains\.in|thehindu\.com|thehindubusinessline\.com)(/|$)', re.I)
# The websites of each publisher. A story whose link leads anywhere else is left out, so that a feed that was
# tampered with cannot send readers to another website under a trusted name.
HOMES = {
    'The White House': ['whitehouse.gov'], 'US Federal Register': ['federalregister.gov'], 'US Federal Reserve': ['federalreserve.gov'], 'US Bureau of Labor Statistics': ['bls.gov'],
    'European Central Bank': ['ecb.europa.eu', 'bankingsupervision.europa.eu'], 'BBC': ['bbc.co.uk', 'bbc.com'], 'CNBC': ['cnbc.com'], 'Investing.com': ['investing.com'],
    'Reserve Bank of India': ['rbi.org.in'], 'SEBI': ['sebi.gov.in'], 'Press Information Bureau': ['pib.gov.in'], 'NSE': ['nseindia.in', 'nseindia.com'], 'BSE': ['bseindia.com'],
    'Business Standard': ['business-standard.com'], 'NDTV Profit': ['ndtvprofit.com'], 'Mint': ['livemint.com'], 'Moneycontrol': ['moneycontrol.com'], 'Economic Times': ['economictimes.indiatimes.com', 'economictimes.com'],
    'CNBC-TV18': ['cnbctv18.com'], 'Financial Express': ['financialexpress.com'], "India's News.Net": ['indiasnews.net'], 'Alt News': ['altnews.in'], 'Snopes': ['snopes.com'],
}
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

# Some sources are read less often than the page is updated. The NSE has been asked for permission to read it about every
# 30 minutes. The Indian basket changes about once per working day, and the two price files once a day. The feeds named here
# ask for an hour themselves.
# source: (minutes until it is read again, its names in the list of errors)
REST = {
    'nse': (30, ('nse', 'holidays', 'nse status', 'stock prices', 'price: NSE index levels')), 'Indian basket': (30, ('price: Indian basket',)),
    'US Treasury': (60, ('price: US Treasury',)), 'European Central Bank': (60, ('price: European Central Bank',)),
} | {feed: (60, (feed,)) for feed in ('white-house', 'sebi', 'alt-news', 'snopes')}

# A website that refuses to be read is left alone for an hour. Asking on every 15 minutes would only prolong a block.
REFUSED, PAUSE = re.compile(r'HTTP Error (401|403|418|429)\b'), 60
# Business Standard has refused the plain name 'Mozilla/5.0' since 29 December 2026, 14:54 IST. In the same updates it answered
# sankalan-2, which says what it is, so this reader now gives the same name there.
READER = 'Mozilla/5.0 (compatible; SankalanNewsReader/2.0)'

# The switch in ../nse.txt, which the workflow hands on. 'off' means that nothing is read from the NSE and none of its data stays on the page.
# The BSE's announcements then stand in for companies that trade on both, and TradingView's charts for the prices (site/app.js).
NSE = os.environ.get('SANKALAN_NSE', 'on').strip().lower() != 'off'
HOLIDAYS = ROOT.parent / 'tarka/config/settings.json'          # only used without the NSE, whose list names the holidays

# ---------- helpers ----------
MAX_BYTES = 20_000_000

class SecureRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.lower().startswith('https://'): raise ValueError('redirected to an address without encryption')
        return super().redirect_request(req, fp, code, msg, headers, newurl)
OPENER = urllib.request.build_opener(SecureRedirects)

def get(url, tries=2, agent='Mozilla/5.0', data=None):
    if not url.startswith('https://'): raise ValueError('only addresses with https are read')
    req = urllib.request.Request(url, data.encode() if data else None, headers={'Accept': '*/*'} | ({'User-Agent': agent} if agent else {}))
    for n in range(tries):
        try:
            with OPENER.open(req, timeout=30) as reply: body = reply.read(MAX_BYTES + 1)
            if len(body) > MAX_BYTES: raise ValueError('the answer is too large')
            return body
        except OSError:
            if n == tries - 1: raise
            time.sleep(2)

def xml(body):
    """A feed. Entities are refused: no real feed defines any, and a small file can use them to fill the memory."""
    if b'<!ENTITY' in body.replace(b'\0', b''): raise ValueError('the feed defines entities')
    return ET.fromstring(body.decode('utf-8-sig').strip())

def host(url):
    """The website that a browser opens for an address, or '' when the address is not plain enough to be sure."""
    try: parts = urllib.parse.urlsplit(url)
    except ValueError: return ''
    plain = parts.scheme in ('http', 'https') and re.fullmatch(r'[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+', parts.netloc) and not re.search(r'[\s\\<>"]', url)
    return parts.netloc.lower() if plain else ''

def belongs(url, who):
    """Whether a link leads to the publisher that the page names beside it. A publisher that is not in HOMES is named by its address."""
    h = host(url)
    return bool(h) and (who not in HOMES or any(h == d or h.endswith('.' + d) for d in HOMES[who]))

def load(name, default):
    try: return json.loads((DATA / name).read_text(encoding='utf-8'))
    except (OSError, ValueError): return default

def save(name, data, rows=None):
    """Writes through a temporary file, so the site never reads half a file."""
    tmp = DATA / (name + '.tmp')
    line = lambda x: json.dumps(x, ensure_ascii=False, allow_nan=False, separators=(',', ':'))      # a browser cannot read NaN
    if rows is None: text = line(data)
    else: text = line(data)[:-1] + (',' if data else '') + '"items":[\n' + ',\n'.join(map(line, rows)) + '\n]}'
    tmp.write_text(text, encoding='utf-8')
    os.replace(tmp, DATA / name)

# Characters that cannot be seen. They can turn the order of the letters around, split a word so that the rules miss it, or hide
# instructions for AI programs that read the page. The two joiners are kept beside Indian and Arabic letters, which need them.
HIDDEN = re.compile('[\x00-\x08\x0e-\x1f\x7f-\x84\x86-\x9f\xad\u061c\u180e\u200b\u200e\u200f\u202a-\u202e\u2060-\u206f\ufeff\U000e0000-\U000e007f]|(?<![\u0600-\u0dff])[\u200c\u200d]')

def clean(s, n=400):
    s = re.sub(r'\s+', ' ', HIDDEN.sub('', html.unescape(re.sub(r'<[^>]+>', ' ', html.unescape(s or ''))))).strip()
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
        body, out = get(addr, agent=READER if who == 'Business Standard' else 'Mozilla/5.0'), []
        if fid == 'us-register':
            raw = [(r['title'], r['html_url'], r.get('abstract'), r['publication_date']) for r in json.loads(body)['results']]
        else:
            raw = [(i.findtext('title'), i.findtext('link'), i.findtext('description'), i.findtext('pubDate'))
                   for i in xml(body).iter('item')]
        strays = 0
        for title, link, text, pub in raw:
            title, link = clean(title), (link or '').strip().split('#')[0].split('?at_medium')[0]
            text = '' if fid in ('rbi', 'rbi-rules', 'oil', 'world-economy', 'forex') else clean(text)
            if not title or BARRED.match(link): continue
            if not belongs(link, who): strays += 1; continue
            hay = title + ' ' + text
            if strict and not MARKET.search(hay): continue
            x = dict(id=link, feed=fid, page=page, source=who, title=title, url=link)
            if fid == 'pulse':
                x['source'] = {'ndtvprofit.com': 'NDTV Profit', 'livemint.com': 'Mint', 'moneycontrol.com': 'Moneycontrol',
                    'economictimes.indiatimes.com': 'Economic Times', 'cnbctv18.com': 'CNBC-TV18', 'financialexpress.com': 'Financial Express', 'business-standard.com': 'Business Standard'
                    }.get(h := re.sub(r'^www\.', '', host(link)), h)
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
        return fid, out, 'empty feed' if not raw else 'its links lead to another website' if strays == len(raw) else None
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
            if not re.search(r'\.\w+$', link) or not belongs(link, 'NSE'): link = 'https://www.nseindia.in/companies-listing/corporate-filings-announcements?symbol=' + urllib.parse.quote(r['symbol'])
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

def read_bse(wait=5):
    """Companies that trade only on the BSE, and without the NSE every company. The feed carries about one day, so a rare run can miss some.
    The BSE sometimes sends a feed without any announcements (13 of 75 runs on 26 and 27 December 2026), so an empty one is asked for again."""
    try:
        only = {m[0]: m[0] for m in load('members.json', []) if m[0].isdigit()}               # BSE code: the page's name of the company
        if not NSE: only |= {m[7]: m[0] for m in load('members.json', []) if len(m) > 7 and m[7]}
        for n in range(3):
            if n: time.sleep(wait * n)
            if rows := list(xml(get('https://www.bseindia.com/data/xml/announcements.xml')).iter('item')): break
        out = []
        for i in rows:
            code, text, link = (i.findtext('scripcode') or '').strip(), clean(i.findtext('description')), (i.findtext('link') or '').strip()
            if code not in only or not text or ROUTINE.search(text) or BSE_ROUTINE.search(text) or not belongs(link, 'BSE'): continue
            x = dict(id=link, nse=only[code], subject='BSE filing', text=text, url=link)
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
def rbi_rates():
    """Policy rates, as printed on the RBI home page."""
    t = clean(re.sub(r'<(script|style).*?</\1>', ' ', get('https://www.rbi.org.in/').decode('utf-8', 'replace'), flags=re.S), 10 ** 6)
    t = t[t.index('Policy Repo Rate'):]
    pick = lambda name: (m := re.search(re.escape(name) + r' : ([\d.]+)%', t)) and float(m[1])
    out = dict(rates=[[n, pick(n)] for n in ('Policy Repo Rate', 'Standing Deposit Facility Rate', 'Marginal Standing Facility Rate', 'Bank Rate', 'CRR', 'SLR') if pick(n)], seen=STAMP, url='https://www.rbi.org.in/')
    return out

def read_status(state, market, quotes, errors):
    """The NSE's market status, and the GIFT Nifty that comes with it."""
    try:
        s = state.result(); g = s.get('giftnifty') or {}
        market['nse'] = dict(status=next(m['marketStatus'] for m in s['marketState'] if m['market'] == 'Capital Market'), seen=STAMP)
        if prices.number(g.get('LASTPRICE')):
            quotes.append(dict(group='world', label='GIFT Nifty', unit='', value=float(g['LASTPRICE']), change=float(g['DAYCHANGE']), pct=float(g['PERCHANGE']), source='NSE', url='https://www.nseindia.in/',
                               time=datetime.strptime(g['TIMESTMP'], '%d-%b-%Y %H:%M').replace(tzinfo=IST).isoformat(), seen=STAMP))
    except Exception as e: errors['nse status'] = str(e)[:160]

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

def read_holidays(known, now):
    """The NSE's trading holidays. Its list has the current year only, so in December the next year is asked for as well, until it is known."""
    year = now.year + 1; ask = [''] + ([f'&year={year}'] if now.month == 12 and not any(d.startswith(str(year)) for d in known) else [])
    return [h for more in ask for h in json.loads(get('https://www.nseindia.in/api/holiday-master?type=trading' + more))['CM']]

def other_exchange(x):
    """Whether an announcement comes from the exchange that is not read for this company now, so that switching never shows one twice."""
    return (x['subject'] != 'BSE filing') if not NSE else (x['subject'] == 'BSE filing' and not x['nse'].isdigit())

def listed_holidays():
    return {d: 'Market holiday' for d in json.loads(HOLIDAYS.read_text(encoding='utf-8'))['holidays']}

def pausing(refused, now):
    """The feeds that refused to be read less than an hour ago. refused: {feed: when}."""
    return {f for f, t in refused.items() if now - datetime.fromisoformat(t) < timedelta(minutes=PAUSE - 3)}

def resting(asked, now):
    """The sources that were read too recently to be read again. asked: {source: when}. Three minutes are allowed for runs that start unevenly."""
    return {name for name, (minutes, _) in REST.items() if name in asked and now - datetime.fromisoformat(asked[name]) < timedelta(minutes=minutes - 3)}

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

def expires(x, holidays):
    """When an item is deleted: at midnight, KEEP_DAYS days after its own day began."""
    d = at(x).astimezone(IST); end = datetime.combine(d.date() + timedelta(days=KEEP_DAYS), datetime.min.time(), IST)
    if not KEEP_FOR_OPENING: return end
    day = d.date() + timedelta(days=d.strftime('%H:%M') >= '15:30')
    while day.weekday() > 4 or day.isoformat() in holidays: day += timedelta(days=1)
    return max(end, datetime.combine(day, datetime.strptime('15:30', '%H:%M').time(), IST))

def forget(news, items, now, holidays):
    """Leaves out what is over. A source without publication times can send a deleted item again, so the addresses of those are
    remembered for 30 days in news['gone'], without any of their words."""
    kept = [x for x in items if expires(x, holidays) > now]; ids = {x['id'] for x in kept}
    gone = {k: v for k, v in news.get('gone', {}).items() if v > (now - timedelta(days=30)).date().isoformat()}
    gone.update({x['id']: now.date().isoformat() for x in items if x['id'] not in ids and not x.get('time')})
    news['gone'] = gone
    return kept

def main():
    DATA.mkdir(parents=True, exist_ok=True); HISTORY.mkdir(exist_ok=True)
    news, comp, market, runs = load('news.json', {'items': []}), load('company.json', {'items': []}), load('market.json', {}), load('runs.json', [])
    if '--if-due' in sys.argv and not due(NOW, runs and datetime.fromisoformat(runs[0]['time']), market.get('holidays', {})):
        print('Not due yet.'); tell(False); return 0
    rest = resting(market.get('asked', {}), NOW); nse_too = 'nse' not in rest
    refused = {f: t for f, t in market.get('refused', {}).items() if f in pausing(market['refused'], NOW)}
    market['asked'] = {name: market['asked'][name] if name in rest else STAMP for name in REST}
    # a source that did not answer is still named while it rests
    errors = {k: v for name in rest for k in REST[name][1] if (v := (runs[0]['errors'] if runs else {}).get(k))}
    errors.update({f: v for f in refused if (v := (runs[0]['errors'] if runs else {}).get(f))})
    rest |= refused.keys()
    holidays, got = market.get('holidays', {}), []
    comp['items'] = [x for x in comp['items'] if not other_exchange(x)]
    if not NSE:
        nse_too, holidays = False, listed_holidays() | holidays
        errors = {k: v for k, v in errors.items() if k not in REST['nse'][1]}
        market.pop('nse', None); save('prices.json', {})
    market['withoutNse'] = not NSE
    news['items'] = [x for x in news['items'] if not BARRED.match(x['url']) and belongs(x['url'], x['source'])]
    old_quotes = {q['label']: q for q in market.get('quotes', []) if q['source'] != 'Yahoo Finance' and (NSE or q['source'] != 'NSE')}
    try: sessions = json.loads((HISTORY / 'indices.json').read_text(encoding='utf-8'))['sessions'] if NSE else {}
    except (OSError, ValueError, KeyError): sessions = {}
    with ThreadPoolExecutor(12) as pool:
        # the NSE
        nse = nse_too and pool.submit(read_nse, 2 if comp['items'] and runs and NOW - datetime.fromisoformat(runs[0]['time']) < timedelta(days=1.5) else KEEP_DAYS)
        hol = nse_too and pool.submit(read_holidays, dict(holidays), NOW)
        state = nse_too and pool.submit(lambda: json.loads(get('https://www.nseindia.in/api/marketStatus')))
        stocks = nse_too and pool.submit(lambda: json.loads(get('https://www.nseindia.in/api/live-analysis-stocksTraded'))['total']['data'])
        # everything else
        bse = pool.submit(read_bse)
        rbi = pool.submit(rbi_rates)
        quotes = pool.submit(prices.read, get, state.result if state else dict, sessions, NOW, old_quotes, rest if NSE else rest | {'NSE index levels'})
        checked = list(pool.map(read_feed, (f for f in CHECKERS if f[0] not in rest)))
        for fid, items, err in pool.map(read_feed, (f for f in FEEDS if f[0] not in rest)):
            got += items
            if err: errors[fid] = err
    # items
    # a page that was too old when first read must not come back as new on each run
    dated = lambda x: x['id'] not in news.get('gone', {}) and (not x.get('time') or expires({**x, 'seen': STAMP}, holidays) > NOW)
    once = {}                                                   # two feeds of one publisher can carry the same story
    for x in got: once.setdefault(x['id'], x)
    items, new, upd = merge(news['items'], filter(dated, once.values()), ('title', 'text'))
    _, cgot, err = nse.result() if nse else ('nse', [], None)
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
    qs, wrong = quotes.result(); errors.update(wrong)
    try: market['rbi'] = rbi.result()
    except Exception as e: errors['rbi rates'] = str(e)[:160]
    try: holidays.update({datetime.strptime(h['tradingDate'], '%d-%b-%Y').date().isoformat(): h['description'].strip('*') for h in (hol.result() if hol else [])})
    except Exception as e: errors['holidays'] = str(e)[:160]
    if state: read_status(state, market, qs, errors)
    if 'GIFT Nifty' in old_quotes and not any(q['label'] == 'GIFT Nifty' for q in qs): qs.append(old_quotes['GIFT Nifty'])   # the NSE did not answer, or was not asked
    try:
        if stocks: save('prices.json', {'seen': STAMP, 'stocks': {r['symbol']: [r['lastPrice'], r['pchange']] for r in stocks.result() if r['series'] in ('EQ', 'BE', 'SM', 'ST', 'BZ') and all(isinstance(r[k], (int, float)) for k in ('lastPrice', 'pchange'))}})
    except Exception as e: errors['stock prices'] = str(e)[:160]
    market['refused'] = refused | {f[0]: STAMP for f in FEEDS + CHECKERS if f[0] not in rest and REFUSED.search(errors.get(f[0], ''))}
    market.update(quotes=qs, holidays=holidays, updated=STAMP)
    # write
    keep = lambda d: sorted((x for x in d.values() if expires(x, holidays) > NOW), key=lambda x: (at(x), x['id']), reverse=True)
    forget(news, items.values(), NOW, holidays)
    for x in citems.values(): x['day'], x['part'] = session(x, holidays)
    save('news.json', {'updated': STAMP, 'checks': list(checks.values()), 'gone': news['gone']}, judge(keep(items), checks.values(), NOW, at)); save('company.json', {'updated': STAMP}, keep(citems)); save('market.json', market)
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
