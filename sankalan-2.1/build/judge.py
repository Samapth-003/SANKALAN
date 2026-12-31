"""Sorts the collected stories: which matter to retail traders, which need a look, which are likely fake, which are left out.

The rules come from Sam's first SANKALAN 2.0 page. They look for warning signs and prove nothing, so every
story keeps its reasons and the site shows them. The topics and the trust in each publisher are in topics.json.
A story about a listed company counts when its headline reports an event. Stock tips are left out (Sam's decision, 26 December 2026).
"""
import json, re
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit

SET = json.loads((Path(__file__).parent / 'topics.json').read_text(encoding='utf-8'))
START = {'official': 90, 'high': 75, 'medium': 50, 'low': 25}
SAYS = {'official': '{} is an official source', 'high': '{} is an established news source', 'medium': '{} needs a second source to confirm it', 'low': '{} is a low-trust source'}
OFFICIAL = set(SET['trust']['official'])                            # their notices often share one title, such as an auction's
PUBLISH_AT, FAKE_BELOW = 60, 35

STOP = set("""a an and are as at be been but by can could did do does for from had has have how if in into is it its may more new no not of on or our out
over said says she he than that the their them they this to up was we were what when which who why will with would you your after about before just now all also amid""".split())
HYPE = re.compile(r"you won.t believe|shocking|jaw.?dropping|mind.?blowing|what happens next|this one (?:weird )?trick|doctors hate|gone viral|goes viral|miracle|secret they|blows? up the internet", re.I)
PRESSURE = re.compile(r"share (?:this )?before|before (?:it.s|it is|this is|this gets) (?:deleted|removed|taken down)|they don.t want you to know|media (?:won.t|will not|refuses to) (?:tell|report|cover)|"
                      r"forward(?:ed)? (?:this )?to (?:everyone|all)|wake up,? (?:people|sheeple)|100% (?:true|proven|guaranteed)", re.I)
FALSE = re.compile(r"\b(false|falsely|fake|hoax|misleading|untrue|debunk\w*|fabricated|doctored|no evidence|not true|scam|satire|altered|unrelated|didn.t|did not|never)\b", re.I)

def words(text):
    """The words that carry meaning, with simple endings removed."""
    out = set()
    for w in re.findall(r'\w+', text.lower()):
        if len(w) < 2 or w in STOP: continue
        if w.isascii() and len(w) > 3: w = re.sub(r'([bdfglmnprst])\1$', r'\1', re.sub(r'(?<=\w{3})(?:ing|ed|es|s)$', '', w))
        out.add(w)
    return out

def same_story(a, b):
    n = len(a & b)
    return n >= 3 and n / min(len(a), len(b)) >= .5 and n / len(a | b) >= .3

def finder(phrases):
    """Whole words only. A phrase with a capital, such as Titan or ITC, must have the same capitals in the story,
    except in a small word: some publishers write Bank Of Baroda."""
    def write(p): return re.sub(r'\b(of|and|the)\b', lambda m: f'[{m[1][0].upper()}{m[1][0]}]{m[1][1:]}', re.escape(p)) if p != p.lower() else re.escape(p)
    def make(l, flags): return re.compile(r'(?<!\w)(?:' + '|'.join(write(p) for p in sorted(l, key=len, reverse=True)) + r')(?!\w)', flags) if l else None
    pats = [p for p in (make([p for p in phrases if p != p.lower()], 0), make([p for p in phrases if p == p.lower()], re.I)) if p]
    return lambda text: list({m.lower(): m for p in pats for m in p.findall(text)}.values())
TOPICS = [(name, finder(phrases)) for name, phrases in SET['topics'].items()]
IGNORE = finder(SET['ignore'])

def listed():
    """The names of the listed companies as headlines write them. One-word names are too often ordinary words, so topics.json lists the useful ones."""
    names = set(SET['companies'])
    for r in json.loads((Path(__file__).parent.parent / 'site/data/members.json').read_text(encoding='utf-8')):
        name = re.sub(r'\s+(?:Limited|Ltd\.?)$', '', re.sub(r'\s*\((?:India|I)\)', '', r[1]).strip(), flags=re.I)
        if ' ' in name: names.add(name)
        short = re.sub(r'\s+(?:Company|Corporation|Industries|Technologies|India|Enterprises)$', '', name)
        if ' ' in short and not re.search(r' (?:of|and|&)$', short, re.I): names.add(short)
    return finder(sorted(names - set(SET['not_companies'])))
COMPANY = listed()
EVENT = re.compile(r"\b(?:orders?|contracts?|acqui\w+|stakes?|merge\w*|deals?|profits?|loss(?:es)?|revenue|results?|bonus|split|resigns?|quits|steps? down|appoint\w*|CEO|CFO|plants?|capacity|launch\w*|penalty|fined?|defaults?|fraud|cyber\s?attack|probe|raises?|sells|settlement|invests?|shares?|stocks?|analysts?|"
                   r"(?:up|down|falls?|rises?|jumps?|surges?|slips?|tanks?|gains?|rall(?:y|ies)|soars?|plunges?|drops?|sinks?|zooms?|climbs?|declines?)\s+(?:up to |by |nearly |over |around |about )?\d+(?:\.\d+)?%)", re.I)

# Headlines whose point is to tell the reader what to trade. News about a share that also names a broker's rating is not one.
TIP = re.compile(r"\b(?:stocks?|shares?|scrips?|funds?) to (?:buy|sell|bet on|add|accumulate)\b|\b(?:stock|top|share) picks?\b|\bbuy(?: more)?,? (?:sell,? )?or (?:sell|hold|avoid|book)\b|\btime to (?:buy|invest)\b|\bbuy (?:the|this) dips?\b|\b(?:should|must) (?:you|investors|i|we)\b.{0,20}\b(?:buy|sell|hold|subscribe|invest)\b|"
                 r"\b(?:multibagger\w*|upside potential|trade spotlight|trading guide|trading ideas?|stock radar|stock of the day|ideas for profit|stock bets|check target)\b|['‘’\"]buy['‘’\"]|\bhow should you trade\b|\d+% (?:upside|returns? potential)|\bupside of\b|\b(?:shares?|stocks?) can (?:gain|rally|rise|jump|surge)\b|"
                 r"\b(?:buy|sell|hold|accumulate)\b.{0,60}\btarget\b|\btarget (?:price )?of (?:rs|₹)|\b(?:experts?|analysts?|brokerages?)\b.{0,30}\b(?:recommends?|suggests?|picks?)\b|\btop \w+ bets\b|\bbuy these\b|"
                 # Lists of shares made from chart patterns are tips too, in other words.
                 r"\b(?:bullish|bearish) on\b.{0,30}\bstocks?\b|\b(?:golden|death) cross\w*|\b(?:RSI|VWAP|MACD)\b|\b\d+[- ]?DMAs?\b|\bmarubozu\b|\bcandlesticks?\b|\b(?:positive|bullish|bearish) breakouts?\b|\bbreakout stocks?\b|"
                 r"\b(?:do you )?own any\b\?|\bconcurrent gainers\b|\bMCX \w+ outlook\b", re.I)

# SEBI's feed mixes new rules with routine orders, and few titles say what they are about. Its addresses do: /legal/ has the
# regulations and circulars, /enforcement/ the orders. Sam's decision, 31 December 2026: show new rules, leave routine orders out.
SEBI_ROUTINE = re.compile(r"\[\s*last amended|\bemployees.{0,3}\s*service\b", re.I)    # an old rule printed again with its changes, and SEBI's own staff
def sebi(x, hits):
    """The topics of a notice from SEBI. A new rule always has one. An order has one only when it names a large company."""
    path = urlsplit(x['url']).path
    if path.startswith('/legal/'):
        if SEBI_ROUTINE.search(x['title']): return []
        return hits if any(name == 'Rules and policy' for name, _ in hits) else [('Rules and policy', ['new SEBI rule'])] + hits
    if path.startswith('/enforcement/'): return [(name, found) for name, found in hits if name in ('Index companies', 'Other companies')]
    return hits

def judge(items, checks, now, at):
    """Adds to every story: sort (published, unsure, fake, off_topic or repeat), why, topics, and also (others with the same story)."""
    trust = {who: level for level, l in SET['trust'].items() for who in l}
    pool = {x['id']: (x, words(x['title']), at(x)) for x in items}
    index = defaultdict(set)
    for i, (_, bag, _) in pool.items():
        for w in bag: index[w].add(i)
    def alike(x, days=5):
        _, bag, when = pool[x['id']]
        shared = Counter(i for w in bag for i in index[w])
        return [pool[i][0] for i, n in shared.items() if n >= 3 and pool[i][0]['source'] != x['source'] and abs(when - pool[i][2]) <= timedelta(days=days) and same_story(bag, pool[i][1])]
    against = [(c, words(c['title'])) for c in checks if FALSE.search(c['title'] + ' ' + c.get('text', ''))]
    for x in items:
        level = trust.get(x['source'], 'medium'); score = START[level]
        text = x['title'] + ' . ' + x.get('text', '')
        others = sorted({o['source'] for o in alike(x) if trust.get(o['source'], 'medium') != 'low'})
        why = [SAYS[level].format(x['source'])]
        if others: score += min(len(others), 2) * 15; why = ([] if level == 'medium' else why) + ['Also reported by ' + ' and '.join(others[:3])]
        if PRESSURE.search(text): score -= 35; why.append('Pushes people to share it, or claims a cover-up')
        if HYPE.search(text): score -= 15; why.append('Uses clickbait wording')
        letters = [c for c in x['title'] if c.isalpha()]
        if level != 'official' and len(letters) > 15 and sum(c.isupper() for c in letters) / len(letters) > .6: score -= 10; why.append('Headline is mostly in capitals')
        if re.search(r'[!?]{2,}', x['title']) or x['title'].count('!') > 1: score -= 10; why.append('Headline repeats ! or ?')
        if not x.get('time'): score -= 5; why.append('Gives no publication time')
        c = next((c for c, bag in against if same_story(words(x['title']), bag)), None)
        x.pop('check', None)
        if c: score = min(score, 10); why.append(f"{c['source']} disputes a similar claim"); x['check'] = c['url']
        hits = [] if IGNORE(text) else [(name, found) for name, f in TOPICS if (found := f(text))]
        if x['source'] == 'SEBI' and not IGNORE(text): hits = sebi(x, hits)
        if not hits and not IGNORE(text) and level != 'official' and EVENT.search(x['title']) and (found := COMPANY(x['title'])): hits = [('Listed companies', found)]
        tip = level != 'official' and TIP.search(x['title']); x.pop('tip', None)
        x['on'] = [name for name, _ in hits]
        x['also'] = []
        if hits: why.insert(0, 'About ' + '; '.join(f"{name} ({', '.join(found[:3])})" for name, found in hits[:3]))
        else: why = ['A routine notice from SEBI' if x['source'] == 'SEBI' else 'Touches none of the market topics']
        if tip and hits: x['tip'], why, hits = True, ['Tells readers what to buy or sell, and this page leaves out stock tips'], []
        x['why'], x['score'] = why, score
        x['sort'] = 'off_topic' if not hits else 'published' if score >= PUBLISH_AT else 'fake' if score < FAKE_BELOW else 'unsure'
    plain = lambda x: ' '.join(re.findall(r'\w+', x['title'].lower()))
    kept, titles = set(), {}                                                    # one entry per story: the most trusted, then the newest
    for x in sorted((x for x in items if x['sort'] == 'published'), key=lambda x: (x['score'], pool[x['id']][2]), reverse=True):
        lead = next((o for o in alike(x) if o['id'] in kept), None)
        if lead:
            x['sort'] = 'repeat'; x['why'] = [f"Same story as the one from {lead['source']}"]
            if x['source'] not in [a[0] for a in lead['also']]: lead['also'].append([x['source'], x['url']])
        elif x['source'] not in OFFICIAL and (first := titles.get((x['source'], plain(x)))) and abs(pool[x['id']][2] - pool[first][2]) <= timedelta(days=2):
            x['sort'] = 'repeat'; x['why'] = [f"{x['source']} published this story under two addresses"]
        else: kept.add(x['id']); titles[x['source'], plain(x)] = x['id']
    for x in items: del x['score']
    return items
