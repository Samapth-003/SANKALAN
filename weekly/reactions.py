"""How each stock moved after its news. Standard library only.

    python reactions.py remember --data ../sankalan-2.1/site/data --site ../online --previous https://name.github.io/repository/

The page deletes a story three days after its own day. The weekly report needs a whole week, so this step first writes down
one short line per story in api/week-news.json: company, headline, link, time and kind of news. No summary and no article text.
A line is deleted once a published report has used it. README.md explains the rest.
"""
import argparse, csv, io, json, re, sys, urllib.error, urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

IST = timezone(timedelta(hours=5, minutes=30))
CLOSE = '15:30'
FILE = 'api/week-news.json'
KEEP_AT_MOST = 16            # days. Only if reports fail for a long time: nothing may pile up
PRICES = 'https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_{:%d%m%Y}.csv'
ACTIONS = 'https://www.nseindia.in/api/corporates-corporateActions?index=equities&from_date={:%d-%m-%Y}&to_date={:%d-%m-%Y}'
SERIES = ('EQ', 'BE', 'BZ', 'SM', 'ST')
USUAL_DAYS = 20              # sessions that tell how much a stock usually moves in a day
TRADED = 100                 # lakh rupees (1 crore) traded on the day. Below that a few orders move the price

# ---------- kinds of news. The first one that fits counts ----------
KINDS = {
    'orders': 'Orders and tenders', 'problems': 'Problems, penalties and disputes', 'world': 'Government rules and other countries',
    'results': 'Results, dividends and ratings', 'growth': 'Deals, expansion and new products', 'money': 'Raising money, and share deals by owners',
    'people': 'Changes at the top', 'said': 'Other company statements', 'asked': 'Companies asked to explain',
}
# The subject under which the company filed at the NSE is surer than any word in the text.
SUBJECTS = [
    ('asked', r'rumou?r|news verification|price movement|spurt in volume|movement in price'),   # the answer comes after the move, so it is shown apart
    (None, r'change in auditor|clarification.*financial|^reply to clarification|compliance|name change|committee meeting updates|amendment to a'),
    ('orders', r'bagging|awarding of order'),
    ('problems', r'litigation|action\(s\)|insolvency|disruption|default|fraud|disclosure of material issue|strike|lock ?out|one time settlement'),
    ('results', r'credit rating|dividend|bonus|stock split|financial result'),
    ('growth', r'acquisition|commencement of commercial|capacity addition|amalgamation|merger|joint venture|product launch|agreements|sale or disposal'),
    ('money', r'allotment|issue of securities|buyback|takeover regulations|rights issue|preferential'),
    ('people', r'resignation|appointment|change in (?:management|director)|cessation|retirement|demise'),
]
WORDS = [
    ('asked', r'\brumou?rs?\b|significant (?:increase in volume|movement in price)|\bnews item captioned\b|volume movement|price movement|media reports?'),
    ('money', r'\bpromoters?(?: group)?\b.{0,60}\b(?:purchased|acquired|sold|sale|transfer\w*)\b|\bopen market\b|takeover|regulation 29|inter se transfer'),
    ('problems', r'\bpenalt\w+|\bshow cause\b|\b(?:tax|GST|demand|adjudication|assessment|appellate|appeal|court|tribunal) (?:order|notice|demand)|\border (?:was )?(?:passed|from the|dated|imposing|under section|issued by)'),
    ('orders', r'\b(?:(?:bag|win|secur|receiv|get|land)\w*|won|got|awarded)\b.{0,70}\b(?:orders?|contracts?|tenders?|projects?)\b(?! (?:passed|from the office))|\bletters? of (?:award|acceptance|intent)\b|\blowest bidder\b|\bL1 bidder\b|\bwork orders?\b|\bpurchase orders?\b|\btenders?\b|\border (?:win|book)\b|\border worth\b'),
    ('problems', r'\b(?:penalt\w+|fined?|tax demand|demand (?:order|notice)|show cause|litigation|insolvency|NCLT.{0,40}(?:petition|insolvency)|CIRP|default\w*|fraud\w*|cyber\w*|raids?|search(?:es)? (?:and|&) seizure|GST (?:order|demand)|recall\w*|fire (?:broke|incident|at)|accident|shut ?down|strike|defects?|probe|warning letter|suspend\w*|dispute\w*|lawsuit|sues?|sued)\b'),
    ('world', r'\b(?:tariffs?|sanctions?|export (?:ban|curb|restriction|dut)\w*|import (?:dut|curb|restriction)\w*|anti-?dumping|countervailing|safeguard dut\w+|visa (?:rules?|fees?)|H-1B|ceasefire|Hormuz|Red Sea|geopolitic\w*|government (?:policy|notif\w+|approv\w+)|PLI|price cap|RBI (?:norms|rules|approv\w+|direct\w+)|SEBI (?:norms|rules))\b'),
    ('results', r'\b(?:(?:net )?profits?|revenue|EBITDA|results?|dividend|bonus (?:issue|shares?)|stock split|rating (?:upgrade|downgrade|action)|assigned? .{0,40}rating|upgrad\w+|downgrad\w+|(?:business|sales|quarterly) update|sales (?:volume|rose|grew|fell))\b'),
    ('growth', r'\b(?:acqui\w+|merger|demerger|amalgamation|joint venture|MoU|memorandum of understanding|agreement|partner\w*|collaborat\w*|launch\w*|new (?:plant|store|facility|unit|product|branch)\w*|capacity|commission\w*|commercial (?:production|operations?)|expan\w+|invest\w*|US ?FDA|ANDA|patent|stake|approval (?:from|for)|inaugurat\w+)\b'),
    ('money', r'\b(?:allot\w*|preferential issue|QIP|rights issue|warrants?|debentures?|NCDs?|bonds?|fund ?rais\w*|rais\w+ (?:rs|₹|up to)|buy ?back|offer for sale|OFS|block deal|promoters? (?:sell|sold|buy|bought))\b'),
    ('people', r'\b(?:resign\w*|appoint\w*|steps? down|superannuat\w+|retire\w*|CEO|CFO|managing director)\b'),
]
SUBJECTS = [(k, re.compile(p, re.I)) for k, p in SUBJECTS]
WORDS = [(k, re.compile(p, re.I)) for k, p in WORDS]
DULL = re.compile(r'newspaper|public notice|trading window|loss of share|as per the (?:annexure|attach)|enclosed|proceedings of|scrutini|voting result|e-voting|closure of register|monitoring agency|statement of deviation|utili[sz]ation of (?:issue )?proceeds|compliance (?:officer|certificate)|analyst|investor (?:meet|present|conference)|earnings call|'
                  r'board (?:of directors )?meeting (?:is |has been )?(?:scheduled|to be held)|registered office|ESOP|stock options?|debenture trustee|(?:statutory|secretarial|internal|cost) auditors?|private placement|interest payment|record date|commercial papers?', re.I)
# A headline that already reports the move cannot be tested against it.
MOVED = re.compile(r"\b(?:shares?|stocks?|scrip)\b.{0,60}\b(?:up|down|jump\w*|surg\w*|slip\w*|tank\w*|gain\w*|rall\w+|soar\w*|plung\w*|drop\w*|sink\w*|zoom\w*|climb\w*|declin\w*|fall\w*|fell|ris\w+|rose|crash\w*|hit\w* (?:a )?(?:\d+|record|fresh|upper|lower)|end\w*|settle\w*|in focus|to watch)\b|"
                   r"\b(?:sensex|nifty)\b|\bstocks? to watch\b|\bwhy .{0,40}\b(?:shares?|stock)\b|\bm-?cap\b|\btarget price\b|\bmarket (?:wrap|live|closing)\b", re.I)

def kind(subject, text):
    """The kind of news, or None for routine paperwork."""
    for k, p in SUBJECTS:
        if p.search(subject or ''):
            return k if k in ('problems', 'asked') or not DULL.search(text) else None
    if DULL.search(text): return None
    return next((k for part in (short(text), text) for k, p in WORDS if p.search(part)), 'said')

CUTS = [re.compile(p, re.I) for p in (
    r"^(?:the )?[a-z][\w.&'() -]{2,70}? (?:limited|ltd\.?)(?: \([^)]*\))?,? (?:has |have )?(?=[a-z])",
    r'^(?:has )?(?:informed|notified|intimated|submitted to|informs|intimates|discloses|disclosed|announces|announced)(?: to)?(?: (?:the )?(?:(?:national stock )?exchanges?|(?:national )?stock exchanges?(?: of india)?(?: limited)?|nse|bse(?: limited)?)(?:,| and)?)* (?:that|about|regarding) (?:the company |it |its )?',
    r'^(?:has )?submitted (?:to the exchange )?(?:a copy of |an? )?', r'^(?:a )?press release (?:under .{5,60}? )?(?:dated [\w ]+, \d{4},? )?(?:titled|on|about)[: ]*', r'^with respect to recent news item captioned ', r'^(?:general )?updates? (?:regarding|on) ',
    r'^(?:intimation|disclosure|announcement) (?:under|pursuant to) .{5,260}?regulations?,? ?(?:19|20)\d\d\W+(?=\w)')]
EMPTY = {   # filings that say nothing more than their subject
    'orders': 'Received an order or a contract', 'growth': 'Update on a deal, an expansion or a product', 'money': 'Update on shares or on raising money', 'people': 'Change of a director or a senior manager',
    'problems': 'Update on a dispute, an order or a penalty', 'results': 'Update on results, a dividend or a rating', 'asked': 'Answered a question from the exchange about a report or a price move', 'said': 'Company statement', 'world': 'Update on a government rule or another country'}
BARE = re.compile(r"^(?:with [^.]{0,80}limited.*|please find .*|pendency of litigation.*|delay/default in.*|disclosure under regulation.*|.*regulations?, ?(?:19|20)\d\d|[\w/() ,.-]{0,60}(?:orders?/contracts?|bagging(?: of orders?)?|action\(s\).*|rumou?r verification.*|regulation 30.*|director/kmp/smp|change in management|updates?|press release|outcome of board meeting.*|acquisition|buyback|allotment of securities|board meeting on.{0,25}))\W*$", re.I)

def short(text, n=170, k=None):
    """An announcement has no headline. Its first sentence, without the company's name and the formal opening, stands in for one."""
    text = text.strip()
    for cut in CUTS:
        rest = cut.sub('', text).strip(' "\'“”')
        if len(rest) > 12: text = rest
    text = re.sub(r'^[^()]{0,40}\) ?', '', text)
    text = re.sub(r'^(?:on )?[A-Z][a-z]+ \d{1,2}, \d{4}[.,] +', '', text)
    end = re.search(r'(?<!w\.e\.f)(?<![A-Z.])(?<!\bRs)(?<!\bMr)(?<!\bMs)(?<!\bMrs)(?<!\bDr)(?<!\bNo)(?<!\bLtd)(?<!\bPvt)[.?](?=\s+[A-Z]|$)', text)
    if end and end.start() > 25: text = text[:end.start()]
    if len(text) > n: text = text[:n].rsplit(' ', 1)[0].rstrip(',;') + '…'
    text = text.strip(' "\'“”')
    return EMPTY[k] + '. The filing has the details' if k and BARE.match(text) else text[:1].upper() + text[1:]

def moment(x):
    """When the market could know it."""
    seen, t = datetime.fromisoformat(x['seen']), x.get('time')
    if not t or len(t) == 10: return seen
    return min(datetime.fromisoformat(t), seen)

def lines(company, news, names, find):
    """One short line for each story that can be tested. names: {name in a headline: symbol}, find: the names in a text."""
    out, lower = [], {n.lower(): s for n, s in names.items()}
    for x in company:
        if x['nse'].isdigit(): continue                                     # trades only on the BSE, whose prices this does not read
        k = kind(x['subject'], x['text'])
        if k: out.append(dict(u=x['url'], s=x['nse'], t=short(x['text'], k=k), at=moment(x).isoformat(timespec='seconds'), k=k, by='NSE filing', id=x['id']))
    for x in news:
        if x.get('sort') != 'published' or x.get('tip') or MOVED.search(x['title']): continue
        symbols = [s for s in dict.fromkeys(names.get(n) or lower.get(n.lower()) for n in find(x['title'])) if s]
        row = dict(u=x['url'], t=x['title'][:220], at=moment(x).isoformat(timespec='seconds'), by=x['source'], id=x['id'])
        if len(symbols) == 1 and x['page'] == 'media' and not symbols[0].isdigit(): out.append(row | dict(s=symbols[0], k=kind('', x['title']) or 'said'))
        elif not symbols and x.get('tarkaVerdict') in ('Matters', 'Watch'): out.append(row | dict(s='', k='market', top=x['tarkaVerdict'] == 'Matters'))
    return out

def remember(old, new, now, reported=''):
    """Adds the new lines. The time stays the first one known; the words follow the source, which often adds a summary later. reported: the last session of the newest published report, whose lines are done."""
    known = {x['id']: x for x in old}
    for x in new: known[x['id']] = x | {'at': min(x['at'], known.get(x['id'], x)['at'])}
    oldest = (now - timedelta(days=KEEP_AT_MOST)).isoformat()
    done = lambda x: reported and first_day(x) <= reported
    return sorted((x for x in known.values() if x['at'] > oldest and not done(x)), key=lambda x: (x['at'], x['id']))

def first_day(x):
    """The first calendar day whose close comes after the news."""
    d = datetime.fromisoformat(x['at']).astimezone(IST)
    return (d.date() if f'{d:%H:%M}' < CLOSE else d.date() + timedelta(days=1)).isoformat()

def session_of(x, days):
    """The first session that closed after the news, or None when there was none yet. A holiday or a weekend can lie between them."""
    return next((d for d in sorted(days) if d >= first_day(x)), None)

# ---------- prices ----------
def download(url):
    """The text at an address, or None when there is no such file."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'}), timeout=30) as reply: return reply.read(20_000_000).decode('utf-8-sig')
    except urllib.error.HTTPError as e:
        if e.code == 404: return None
        raise

def session(text, day):
    """{symbol: (change in percent, lakh rupees traded, close)} of one day, or None. On a holiday the NSE sends the file of the day before."""
    out = {}
    for row in csv.DictReader(io.StringIO(text)):
        row = {k.strip(): (v or '').strip() for k, v in row.items() if k}
        if row.get('SERIES') not in SERIES: continue
        if datetime.strptime(row['DATE1'], '%d-%b-%Y').date() != day: return None
        try: before, close, traded = float(row['PREV_CLOSE']), float(row['CLOSE_PRICE']), float(row['TURNOVER_LACS'])
        except ValueError: continue
        if before > 0 and close > 0: out[row['SYMBOL']] = ((close / before - 1) * 100, traded, close)
    return out or None

def prices(first, last, get=download):
    """The sessions from first to last, and the USUAL_DAYS sessions before them."""
    found, before, day = {}, 0, last
    while (day >= first or before < USUAL_DAYS) and (first - day).days < 45:
        if (text := get(PRICES.format(day))) and (s := session(text, day)):
            found[day.isoformat()] = s; before += day < first
        day -= timedelta(days=1)
    return dict(sorted(found.items()))

def adjusted(first, last, get=download):
    """{(symbol, day)} on which the price changed because of a split, bonus or rights issue. NSE's file does not correct for that."""
    rows = json.loads(get(ACTIONS.format(first, last)))
    plain = re.compile(r'^\W*(?:(?:interim|final|special|annual|general|meeting|and|/|-|&)\W*)*(?:dividend|interest payment)', re.I)
    return {(r['symbol'], datetime.strptime(r['exDate'], '%d-%b-%Y').date().isoformat()) for r in rows
            if not plain.search(r['subject']) or re.search(r'split|bonus|rights|demerger|consolidation', r['subject'], re.I)}

# ---------- what happened ----------
ORDER = list(KINDS)
def react(rows, days, nifty, skip, first, last):
    """One result per company and session: the news that came before that close, and the stock's move against the NIFTY 50.
    Returns (results, how the stocks without news moved, rows that wait for a session after `last`)."""
    names = [d for d in days if first <= d <= last]
    before = {d: [x for x in days if x < d][-USUAL_DAYS:] for d in names}
    def usual(symbol, day):
        moves = [abs(days[d][symbol][0]) for d in before[day] if symbol in days[d] and (symbol, d) not in skip]
        return sum(moves) / len(moves) if len(moves) >= USUAL_DAYS // 2 else None
    def result(symbol, day):
        if day not in nifty or symbol not in days[day] or (symbol, day) in skip: return None
        change, traded, close = days[day][symbol]; u = usual(symbol, day)
        if traded < TRADED or not u: return None
        against = change - nifty[day]
        return dict(symbol=symbol, day=day, change=change, against=against, usual=u, close=close, traded=traded, big=abs(against) >= 2 * u)
    groups, waiting = {}, 0
    for x in rows:
        if not x['s']: continue
        day = session_of(x, days)
        if not day: waiting += 1
        elif day >= first: groups.setdefault((x['s'], day), []).append(x)
    out = []
    for (symbol, day), l in groups.items():
        r = result(symbol, day)
        if not r: continue
        l.sort(key=lambda x: (ORDER.index(x['k']), x['at']))
        at = datetime.fromisoformat(l[0]['at']).astimezone(IST)
        same = {re.sub(r'\W+', '', x['t'].lower())[:60] for x in l}
        out.append(r | dict(news=l[0], kind=l[0]['k'], more=len(same) - 1, during=at.date().isoformat() == day and f'{at:%H:%M}' >= '09:15'))
    quiet = [r for d in names for s in days[d] if (s, d) not in groups and (r := result(s, d))]
    return sorted(out, key=lambda r: -abs(r['against'])), quiet, waiting

def week(now):
    """The Sunday and Saturday of the last week that is over."""
    today = now.astimezone(IST).date(); sunday = today - timedelta(days=(today.weekday() + 1) % 7 + 7)
    return sunday, sunday + timedelta(days=6)

def read_lines(text):
    data = json.loads(text)
    if data.get('version') != 1: raise ValueError('not a list of week news of version 1')
    return data

def earlier(previous, backup, get=download):
    """The lines of the page that is online joined with the backup. Raises when neither can be read, so that a week is never lost."""
    page, trouble = None, None
    if previous:
        try: page = read_lines(t) if (t := get(previous.rstrip('/') + '/' + FILE)) else None
        except (OSError, ValueError) as e: trouble = e
    kept = read_lines(backup.read_text('utf-8')) if backup and backup.exists() else None
    if trouble and not kept: raise RuntimeError(f'The earlier lines could not be read, so nothing was written. {trouble}')
    copies = [c for c in (kept, page) if c]
    return ([x for c in copies for x in c['items']], max((c.get('reported', '') for c in copies), default=''), min((c['since'] for c in copies if c.get('since')), default=''))

def main():
    p = argparse.ArgumentParser(); p.add_argument('step', choices=['remember']); p.add_argument('--data', required=True); p.add_argument('--site', required=True)
    p.add_argument('--previous', default=''); p.add_argument('--backup', default=''); a = p.parse_args()
    build = Path(__file__).resolve().parent.parent / 'sankalan-2.1/build'; sys.path.insert(0, str(build))
    import join
    data, now = Path(a.data), datetime.now(IST); join.collect.DATA = data
    backup = Path(a.backup) / 'week-news.json' if a.backup else None
    old, reported, since = earlier(a.previous, backup)
    names, _ = join.companies(); load = lambda f: json.loads((data / f).read_text('utf-8'))['items']
    company, news = load('company.json'), load('news.json')
    if a.previous and not old and not reported:                             # the first time: the page that is online still has a week of news
        try: company, news = (json.loads(download(a.previous.rstrip('/') + f'/data/{f}.json'))['items'] + l for f, l in (('company', company), ('news', news)))
        except (OSError, ValueError, TypeError) as e: print('The news that is online could not be read:', e)
    rows = remember(old, lines(company, news, names, join.finder(sorted(names))), now, reported)
    text = json.dumps(dict(version=1, reported=reported, since=since or min((x['at'][:10] for x in rows), default=now.date().isoformat()), updated=now.isoformat(timespec='seconds'), items=rows), ensure_ascii=False, separators=(',', ':'))
    for path in filter(None, (Path(a.site) / FILE, backup)): path.parent.mkdir(parents=True, exist_ok=True); path.write_text(text, 'utf-8')
    print(len(rows), 'lines kept for the weekly report;', round(len(text.encode()) / 1000), 'KB')

if __name__ == '__main__': main()
