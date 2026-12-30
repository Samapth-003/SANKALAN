"""Joins the news of the 2.1 collector with the checks of this repository (DRISHTI, PRAMAAN, TARKA and SMRITI).

    python3 build/join.py start  --previous https://name.github.io/repository/ --first https://name.github.io/other/
        gets the news that is still kept back from the page that is online, before collect.py runs
    python3 build/join.py join   --news ../news --out ../joined
        adds the stories that only sankalan-2 reads, and writes all stories in the form that the models read
    python3 build/join.py finish --news ../news --joined ../joined
        puts what the models found into the page's news

Only Python's standard library is needed. judge.py started as that of the 2.1 project.
"""
import argparse, json, re, sys, urllib.error, urllib.request
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
import collect
from judge import SET, finder, judge

FILES = ('news', 'company', 'market', 'prices', 'runs')
# sankalan-2's name of a website: its page here, its name here, keep only market news?
SOURCES = {
    'Economic Times': ('media', 'Economic Times', False), 'Business Standard': ('media', 'Business Standard', False),
    "India's News.Net": ('media', "India's News.Net", False), 'RBI': ('government', 'Reserve Bank of India', False),
    'CNBC U.S.': ('foreign', 'CNBC', True), 'CNBC World': ('foreign', 'CNBC', True), 'BBC Business': ('foreign', 'BBC', True),
    'Federal Reserve': ('foreign', 'US Federal Reserve', False), 'U.S. BLS': ('foreign', 'US Bureau of Labor Statistics', False), 'ECB': ('foreign', 'European Central Bank', False),
}
CHECKS = ('pramaan', 'pramaanLink', 'tarka', 'tarkaVerdict', 'tarkaSize')
# PRAMAAN checks a company story against the company's own announcements to these exchanges. If one of them does not
# allow it, take it out here: ('BSE',) leaves out the NSE, and () switches the check off. Nothing extra is read for it.
ANNOUNCEMENTS = ('NSE', 'BSE')
BEFORE, AFTER = timedelta(days=5), timedelta(days=2)     # how much older or newer than the story an announcement may be

def address(url):
    """As collect.py writes it, so that a story from both collectors is one story."""
    return url.strip().split('#')[0].split('?at_medium')[0]

def moment(text):
    """A publication time as the page writes it. Midnight in UTC or India means that the source gave a date only."""
    if not text: return None
    if re.search(r'T00:00:00', text): return text[:10]
    d = datetime.fromisoformat(text).astimezone(collect.IST)
    return d.date().isoformat() if f'{d:%H%M%S}' == '000000' else d.isoformat(timespec='seconds')

def utc(text):
    """A time of the page as the models read it."""
    if not text: return None
    d = datetime.fromisoformat(text)
    return (d if d.tzinfo else d.replace(tzinfo=collect.IST)).astimezone(timezone.utc).isoformat()

def read(path): return json.loads(Path(path).read_text(encoding='utf-8'))

# ---------- before collecting ----------
def fetch(url):
    """The text at an address, or None when there is no such file."""
    try: return collect.get(url)
    except urllib.error.HTTPError as e:
        if e.code == 404: return None
        raise

def start(previous, first='', get=fetch):
    """All five files come from one page. The first time, that is the 2.1 page, so that this one begins with its news.
    An error stops the run: going on would put a page online without the news that is still kept."""
    for page in filter(None, (previous, first)):
        texts = {f: get(f'{page.rstrip("/")}/data/{f}.json') for f in FILES}
        if all(texts.values()):
            for f, text in texts.items(): json.loads(text); (collect.DATA / f'{f}.json').write_bytes(text)
            try:                                                                # SMRITI's closing levels of the indices, only for the charts
                if text := get(f'{page.rstrip("/")}/api/story-history.json'):
                    json.loads(text); collect.HISTORY.mkdir(exist_ok=True); (collect.HISTORY / 'indices.json').write_bytes(text)
            except (OSError, ValueError) as e: print('The charts keep their earlier days:', e)
            return page
    return None

# ---------- after collecting ----------
def extra(item, stamp):
    """A story of sankalan-2 in the page's form, or None when it does not belong on the page."""
    if item['source_name'] not in SOURCES: return None
    page, who, strict = SOURCES[item['source_name']]
    url, title, text = address(item['url']), item['title'][:400], item.get('summary') or ''
    if not collect.belongs(url, who): return None
    hay = title + ' ' + text
    if strict and not collect.MARKET.search(hay): return None
    found = datetime.fromisoformat(item['found']).astimezone(collect.IST)
    new = datetime.fromisoformat(stamp) - found < timedelta(minutes=10)          # read in this run, a moment before
    x = dict(id=url, feed='sankalan-2', page=page, source=who, title=title, url=url, seen=stamp if new else found.isoformat(timespec='seconds'), status='New')
    if text and text != title: x['text'] = text
    if time := moment(item.get('published')): x['time'] = time
    if page == 'foreign':
        x['countries'] = collect.tags(collect.COUNTRIES, hay)
        home = {'US Federal Reserve': 'United States', 'US Bureau of Labor Statistics': 'United States', 'European Central Bank': 'Europe'}.get(who)
        if home and home not in x['countries']: x['countries'].insert(0, home)
        x['topics'] = collect.tags(collect.TOPICS, hay, re.I)
        if strict and not x['topics']: return None
    return x

def add_stories(news, runs, view, holidays=()):
    """Adds what only sankalan-2 has read, sorts everything again and brings the run's own report up to date."""
    stamp = news['updated']; now = datetime.fromisoformat(stamp)
    known = {x['id']: x for x in news['items']}
    titles = {(x['source'], x['title'].lower()) for x in news['items']}          # one website, one headline, two addresses
    kinds = {s['id']: s['kind'] for s in view['settings']['sources']}
    for item in view['items']:
        if kinds.get(item['source']) != 'news': continue
        x = extra(item, stamp)
        if not x or x['id'] in news.get('gone', {}) or collect.expires(x, holidays) <= now: continue
        if same := known.get(x['id']):
            # A summary that only sankalan-2 has, such as DRISHTI's of an official notice. In its own field, because
            # collect.py would take a changed text for news that the source has rewritten.
            if x.get('text') and not same.get('text'): same['summary'] = x['text']
        elif (x['source'], x['title'].lower()) not in titles:
            known[x['id']] = x; titles.add((x['source'], x['title'].lower()))
            if x['seen'] == stamp: runs[0]['new'] += 1; runs[0]['message'] = ''
    for s in view['settings']['sources']:
        if error := view['last_refresh']['sources'].get(s['id'], {}).get('error'): runs[0]['errors'][s['name'] + ' (second reader)'] = str(error)[:160]
    items = sorted(known.values(), key=lambda x: (collect.at(x), x['id']), reverse=True)
    news['items'] = judge(items, news['checks'], now, collect.at)

def companies():
    """The listed companies as headlines name them: {name: symbol}. One-word names only when topics.json lists them."""
    known = {n for l in (SET['companies'], SET['topics']['Index companies'], SET['topics']['Other companies']) for n in l}
    names, members = {}, read(collect.DATA / 'members.json')
    firsts = Counter(m[1].split()[0] for m in members)                           # Adani alone can be any of several companies
    for symbol, full, *_ in reversed(members):                                   # the largest companies come first, so they win a shared name
        name = re.sub(r'\s+(?:Limited|Ltd\.?)$', '', re.sub(r'\s*\((?:India|I)\)', '', full).strip(), flags=re.I)
        short = re.sub(r'\s+(?:Company|Corporation|Industries|Technologies|India|Enterprises)$', '', name)
        for n in (name, short, symbol):
            if (n in known and (n in (name, symbol) or ' ' in n or firsts[n] == 1)) or (' ' in n and n not in SET['not_companies'] and not re.search(r' (?:of|and|&)$', n, re.I)): names[n] = symbol
    for n in known - set(names):                                                 # Adani Ports, Tata Consultancy
        if ' ' in n and (symbol := next((m[0] for m in members if m[1].startswith(n + ' ')), None)): names[n] = symbol
    return names | {'Reserve Bank of India': ''}, {m[0]: m[1] for m in members}   # which is not Bank of India

def exchange(a): return 'BSE' if a.get('subject') == 'BSE filing' or a['nse'].isdigit() else 'NSE'

def announcements(items, company):
    """{story id: the announcements of the companies in its headline from the same days}"""
    own = {}
    for a in company:
        if exchange(a) in ANNOUNCEMENTS and a.get('time') and len(a['text']) > 40: own.setdefault(a['nse'], []).append(a)
    if not own: return {}
    names, full = companies(); find, out = finder(sorted(names)), {}
    lower = {n.lower(): s for n, s in names.items()}
    for x in items:
        symbols = dict.fromkeys(names.get(n) or lower.get(n.lower()) for n in find(x['title']))
        near = [a for s in symbols for a in own.get(s, ()) if -AFTER <= collect.at(x) - collect.at(a) <= BEFORE]
        if near: out[x['id']] = [dict(company=full[a['nse']], exchange=exchange(a), text=a['text'], url=a['url'], published=a['time']) for a in near]
    return out

def for_models(news, view, state, company=()):
    """view.json and state.json as sankalan-2 writes them, with every news story of the page and sankalan-2's own company filings."""
    kinds = {s['id']: s['kind'] for s in view['settings']['sources']}
    filings = [i for i in view['items'] if kinds.get(i['source']) == 'filings']
    ids = {i['id'] for i in filings}
    site = lambda x: 'https://' + (urlsplit(x['url']).hostname or x['source'])   # a feed such as Zerodha Pulse passes on other publishers
    stories = [dict(id=x['id'], source=site(x), source_name=x['source'], url=x['url'], title=x['title'], summary=x.get('text') or x.get('summary') or '',
                    published=utc(x.get('time')), found=utc(x['seen']), status=x['sort'], choice=None) for x in news['items']]
    said = announcements(news['items'], company)
    for i in stories:
        if i['id'] in said: i['announcements'] = said[i['id']]
    sources = {i['source']: dict(id=i['source'], name=i['source_name'], kind='news') for i in stories}
    settings = view['settings'] | {'sources': [s for s in view['settings']['sources'] if s['kind'] == 'filings'] + list(sources.values())}
    keep = ('id', 'source', 'url', 'title', 'summary', 'published', 'found', 'choice')
    evidence = [i for i in state['items'] if kinds.get(i['source']) != 'news']   # filings and fact-checks
    return (view | {'items': stories + filings, 'settings': settings},
            state | {'items': [{k: i[k] for k in keep} for i in stories] + evidence})

def add_checks(items, joined):
    """Copies what the models found to the same stories. What an earlier run found is removed, because a rating depends on the other news."""
    found = {address(i['url']): {k: i[k] for k in CHECKS if i.get(k)} for i in joined['items']}
    for x in items:
        for k in CHECKS: x.pop(k, None)
        x.update(found.get(address(x['url']), {}))
    return sum('tarka' in x or 'pramaan' in x for x in items)

def head(d): return {k: v for k, v in d.items() if k != 'items'}

def main():
    parser = argparse.ArgumentParser(description='Join the news of the 2.1 collector with the checks of this repository.')
    parser.add_argument('step', choices=('start', 'join', 'finish'))
    for name in ('previous', 'first', 'news', 'joined', 'out'): parser.add_argument('--' + name, default='')
    a = parser.parse_args()
    if a.step == 'start':
        print('Earlier news from', start(a.previous, a.first) or 'nowhere: this is the first run'); return
    news, view = read(collect.DATA / 'news.json'), read(Path(a.news) / 'view.json')
    if a.step == 'join':
        runs, out = read(collect.DATA / 'runs.json'), Path(a.out); before = len(news['items'])
        add_stories(news, runs, view, read(collect.DATA / 'market.json').get('holidays', {}))
        collect.save('news.json', head(news), news['items']); collect.save('runs.json', runs)
        out.mkdir(parents=True, exist_ok=True)
        for name, data in zip(('view', 'state'), for_models(news, view, read(Path(a.news) / 'state.json'), read(collect.DATA / 'company.json')['items'])): (out / f'{name}.json').write_text(json.dumps(data), encoding='utf-8')
        print(f"{len(news['items'])} stories, {len(news['items']) - before} of them only from sankalan-2;", ', '.join(f"{sum(x['sort'] == k for x in news['items'])} {k}" for k in ('published', 'unsure', 'fake', 'repeat', 'off_topic')))
    else:
        joined, company = read(Path(a.joined) / 'view.json'), read(collect.DATA / 'company.json')
        print(add_checks(news['items'], joined), 'stories and', add_checks(company['items'], joined), 'announcements with checks')
        collect.save('news.json', head(news), news['items']); collect.save('company.json', head(company), company['items'])
        add_checks(view['items'], joined)                                        # for the earlier page
        (Path(a.news) / 'view.json').write_text(json.dumps(view), encoding='utf-8')

if __name__ == '__main__': main()
