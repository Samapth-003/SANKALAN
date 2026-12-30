"""Looks for problems that nobody would notice on the page, and says them in plain words.

    python3 build/health.py --site ../online          in every update: writes data/health.json, which the owner's page shows
    python3 build/health.py --page https://name.github.io/repository/     once a day (.github/workflows/self-check.yml): fails when something is wrong

A page that is a little incomplete looks normal: a source that stays silent, checks that are missing, a report that never came.
Only Python's standard library is needed.
"""
import argparse, json, sys, time, urllib.error, urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

IST = timezone(timedelta(hours=5, minutes=30))
SILENT = 12                        # hours without an answer before a source is named
LARGE = 10_000_000                 # bytes. collect.py refuses files of 20 MB, so there is time to act
# When data/members.json, tarka/models/market.json and frontend/web/market-data.mjs were last compared with the official lists.
# Change this date after each comparison.
LISTS_CHECKED = '2026-12-26'
REVIEWS = ('01-08', '04-01', '07-08', '10-01')      # shortly after AMFI's company sizes, the Nifty indices or the Sensex change
SETTINGS = Path(__file__).resolve().parents[2] / 'tarka/config/settings.json'
FILES = {'runs': 'data/runs.json', 'news': 'data/news.json', 'market': 'data/market.json', 'history': 'api/story-history.json', 'week': 'api/week-news.json', 'reports': 'reports/index.json'}
NAMES = {'bbc-mideast': 'BBC, Middle East', 'bbc-us': 'BBC, United States', 'bbc-asia': 'BBC, Asia', 'bbc-europe': 'BBC, Europe',
         'nse': 'NSE announcements', 'bse': 'BSE announcements', 'bs-world': 'Business Standard, world', 'bs-markets': 'Business Standard, markets', 'bs-companies': 'Business Standard, companies', 'bs-economy': 'Business Standard, economy',
         'bs-finance': 'Business Standard, finance', 'pulse': 'Zerodha Pulse', 'rbi': 'RBI press releases', 'rbi-rules': 'RBI rules', 'sebi': 'SEBI', 'pib': 'Press Information Bureau', 'white-house': 'White House', 'us-register': 'US Federal Register',
         'fed': 'US Federal Reserve', 'ecb': 'European Central Bank', 'oil': 'Investing.com, oil', 'world-economy': 'Investing.com, economy', 'forex': 'Investing.com, currencies', 'alt-news': 'Alt News', 'snopes': 'Snopes'}

def silent(runs, now):
    """{source: hours}: the sources that failed in every update of the last SILENT hours."""
    at = lambda r: datetime.fromisoformat(r['time'])
    recent = [r for r in runs if now - at(r) <= timedelta(hours=SILENT)]
    if len(recent) < 5 or now - at(runs[-1]) < timedelta(hours=SILENT): return {}
    out = {}
    for name in set.intersection(*(set(r['errors']) for r in recent)):
        first = recent[-1]
        for r in runs[len(recent):]:
            if name not in r['errors']: break
            first = r
        out[name] = round((now - at(first)).total_seconds() / 3600)
    return out

def look(data, sizes, now, settings=()):
    """(problems, reminders), each a list of sentences. data: the files named in FILES, None for one that is missing."""
    wrong, remind = [], []
    runs, news, market = data['runs'] or [], data['news'] or {'items': []}, data['market'] or {}
    today, holidays = now.astimezone(IST).date(), market.get('holidays', {})
    if not runs: return ['The page has no record of its updates.'], []
    age = now - datetime.fromisoformat(runs[0]['time'])
    if age > timedelta(hours=2): wrong.append(f'The news was last updated {round(age.total_seconds() / 3600)} hours ago. It should be about every 15 minutes. On GitHub, open Actions, News timer, and press Run workflow.')
    for name, hours in sorted(silent(runs, now).items()):
        wrong.append(f"{NAMES.get(name, name[:1].upper() + name[1:])} has not answered for {hours} hours ({runs[0]['errors'].get(name, 'no answer')}).")
    shown = [x for x in news['items'] if x.get('sort') == 'published']
    for key, name in (('pramaan', 'PRAMAAN'), ('tarka', 'TARKA')):
        if len(shown) >= 20 and not any(key in x for x in shown): wrong.append(f'No story has a result of {name}. This part of the last update failed.')
    # the closing levels of the last session that ended at least a day ago
    day = today - timedelta(days=2)
    while day.weekday() > 4 or day.isoformat() in holidays: day -= timedelta(days=1)
    sessions = (data['history'] or {}).get('sessions', {})
    without = market.get('withoutNse')          # then there are no closing levels and no report
    if not without and 'close' not in sessions.get(day.isoformat(), {}).get('NIFTY', {}): wrong.append(f'The Nifty close of {day:%d %B %Y} is missing. The weekly report and the story history need it.')
    # Sunday's report
    sunday = today - timedelta(days=(today.weekday() + 1) % 7); first, last = sunday - timedelta(days=7), sunday - timedelta(days=1)
    due = datetime.combine(sunday, datetime.min.time(), IST) + timedelta(hours=6)
    since = (data['week'] or {}).get('since', '')
    if not without and now >= due and since and since <= first.isoformat() and not any(r['last'] == last.isoformat() for r in data['reports'] or []): wrong.append(f'The weekly report for {first:%d %B} to {last:%d %B %Y} was not written.')
    for name, size in sizes.items():
        if size > LARGE: wrong.append(f'{name} has grown to {size / 1e6:.0f} MB. At 20 MB the updates would stop.')
    # what has to be done by hand
    if today.month == 12 and today.day >= 10:
        year = str(today.year + 1)
        if not any(d.startswith(year) for d in holidays): remind.append(f"The NSE's holidays of {year} are not on the page yet.")
        if not any(d.startswith(year) for d in settings): remind.append(f"TARKA and the earlier page need the NSE's holidays of {year} (tarka/config/settings.json and frontend/web/model.mjs).")
    dates = [f'{y}-{d}' for y in range(int(LISTS_CHECKED[:4]), today.year + 1) for d in REVIEWS]
    if any(LISTS_CHECKED < d <= today.isoformat() for d in dates):
        remind.append(f'The lists of index companies and company sizes were last checked on {datetime.fromisoformat(LISTS_CHECKED):%d %B %Y}, and the official ones have been reviewed since. Ask Claude to compare them.')
    return wrong, remind

def from_page(page):
    def get(path):
        for n in range(3):
            try:
                with urllib.request.urlopen(urllib.request.Request(page.rstrip('/') + '/' + path, headers={'User-Agent': 'Sankalan/2.0'}), timeout=30) as reply: return reply.read()
            except urllib.error.HTTPError as e:
                if e.code == 404: return None
                if n == 2: raise
            except OSError:
                if n == 2: raise
            time.sleep(5)
    return get

def main():
    p = argparse.ArgumentParser(); p.add_argument('--site', default=''); p.add_argument('--page', default=''); a = p.parse_args()
    now, site = datetime.now(IST), Path(a.site)
    get = from_page(a.page) if a.page else lambda path: (site / path).read_bytes() if (site / path).exists() else None
    raw = {k: get(path) for k, path in FILES.items()}
    settings = json.loads(SETTINGS.read_text(encoding='utf-8'))['holidays']
    wrong, remind = look({k: json.loads(v) if v else None for k, v in raw.items()}, {FILES[k]: len(v) for k, v in raw.items() if v}, now, settings)
    for text in wrong: print(('::error::' if a.page else 'Problem: ') + text)
    for text in remind: print(('::notice::' if a.page else 'Reminder: ') + text)
    if not wrong: print('No problem was found.')
    if not a.page: (site / 'data/health.json').write_text(json.dumps(dict(checked=now.isoformat(timespec='seconds'), problems=wrong, reminders=remind), ensure_ascii=False), encoding='utf-8')
    return 1 if a.page and wrong else 0

if __name__ == '__main__': sys.exit(main())
