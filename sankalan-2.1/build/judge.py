"""Sorts the collected stories: which matter to retail traders, which need a look, which are likely fake, which are left out.

The rules come from Sam's first SANKALAN 2.0 page. They look for warning signs and prove nothing, so every
story keeps its reasons and the site shows them. The topics and the trust in each publisher are in topics.json.
"""
import json, re
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path

SET = json.loads((Path(__file__).parent / 'topics.json').read_text(encoding='utf-8'))
START = {'official': 90, 'high': 75, 'medium': 50, 'low': 25}
SAYS = {'official': '{} is an official source', 'high': '{} is an established news source', 'medium': '{} needs a second source to confirm it', 'low': '{} is a low-trust source'}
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
    """Whole words only. A phrase with a capital, such as Titan or ITC, must have the same capitals in the story."""
    def make(l, flags): return re.compile(r'(?<!\w)(?:' + '|'.join(re.escape(p) for p in sorted(l, key=len, reverse=True)) + r')(?!\w)', flags) if l else None
    pats = [p for p in (make([p for p in phrases if p != p.lower()], 0), make([p for p in phrases if p == p.lower()], re.I)) if p]
    return lambda text: list({m.lower(): m for p in pats for m in p.findall(text)}.values())
TOPICS = [(name, finder(phrases)) for name, phrases in SET['topics'].items()]
IGNORE = finder(SET['ignore'])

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
        x['on'] = [name for name, _ in hits]
        x['also'] = []
        if hits: why.insert(0, 'About ' + '; '.join(f"{name} ({', '.join(found[:3])})" for name, found in hits[:3]))
        else: why = ['Touches none of the market topics']
        x['why'], x['score'] = why, score
        x['sort'] = 'off_topic' if not hits else 'published' if score >= PUBLISH_AT else 'fake' if score < FAKE_BELOW else 'unsure'
    kept = set()                                                    # one entry per story: the most trusted, then the newest
    for x in sorted((x for x in items if x['sort'] == 'published'), key=lambda x: (x['score'], pool[x['id']][2]), reverse=True):
        lead = next((o for o in alike(x) if o['id'] in kept), None)
        if lead:
            x['sort'] = 'repeat'; x['why'] = [f"Same story as the one from {lead['source']}"]
            if x['source'] not in [a[0] for a in lead['also']]: lead['also'].append([x['source'], x['url']])
        else: kept.add(x['id'])
    for x in items: del x['score']
    return items
