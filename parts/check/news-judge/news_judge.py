"""Sorts news stories by fixed rules: which matter to you, which need a look, and which are likely fake. Needs only Python.

    from news_judge import Judge
    judge = Judge(topics={"Cricket": ["test match", "IPL"]}, trust={"high": ["BBC"], "low": ["Rumour Daily"]})
    judge.sort(stories)     # each story: a dict with title, url and source, and if known text and time (ISO)

Each story gets:
    sort   published, unsure, fake, off_topic or repeat
    why    the reasons in words
    score  0 to 100, how far the rules trust it
    on     the topics it touches
    also   [source, url] of others with the same story
The rules look for warning signs. They prove nothing, so show the reasons to your readers.
"""
import re
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

START = {'official': 90, 'high': 75, 'medium': 50, 'low': 25}      # a source that is not in your lists is medium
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
    """Whole words only. A phrase with a capital, such as Titan or ITC, must have the same capitals in the story,
    except in a small word: some publishers write Bank Of Baroda."""
    def write(p): return re.sub(r'\b(of|and|the)\b', lambda m: f'[{m[1][0].upper()}{m[1][0]}]{m[1][1:]}', re.escape(p)) if p != p.lower() else re.escape(p)
    def make(l, flags): return re.compile(r'(?<!\w)(?:' + '|'.join(write(p) for p in sorted(l, key=len, reverse=True)) + r')(?!\w)', flags) if l else None
    pats = [p for p in (make([p for p in phrases if p != p.lower()], 0), make([p for p in phrases if p == p.lower()], re.I)) if p]
    return lambda text: list({m.lower(): m for p in pats for m in p.findall(text)}.values())


def moment(story):
    """When a story was published, or now when it does not say."""
    try: t = datetime.fromisoformat(story.get('time') or '')
    except ValueError: return datetime.now(timezone.utc)
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)

class Judge:
    def __init__(self, topics=None, trust=None, ignore=(), publish_at=PUBLISH_AT, fake_below=FAKE_BELOW):
        """topics: {name: [words or phrases]}. Without topics every story counts. trust: {'official', 'high', 'medium' or 'low': [source names]}.
        ignore: a story with one of these words is left out."""
        if wrong := set(trust or {}) - set(START): raise ValueError(f'unknown trust level: {", ".join(sorted(wrong))}')
        self.topics = None if topics is None else [(name, finder(phrases)) for name, phrases in topics.items()]
        self.trust = {who: level for level, l in (trust or {}).items() for who in l}
        self.ignore, self.publish_at, self.fake_below = finder(ignore), publish_at, fake_below

    def sort(self, items, checks=()):
        """Judges the stories together, because a second source raises the trust. checks: stories of fact-checkers, such as from Alt News."""
        level = lambda x: self.trust.get(x['source'], 'medium')
        pool = [(x, words(x['title']), moment(x)) for x in items]
        index = defaultdict(set)
        for i, (_, bag, _) in enumerate(pool):
            for w in bag: index[w].add(i)
        def alike(i, days=5):
            x, bag, when = pool[i]
            shared = Counter(o for w in bag for o in index[w])
            return [o for o, n in shared.items() if n >= 3 and pool[o][0]['source'] != x['source'] and abs(when - pool[o][2]) <= timedelta(days=days) and same_story(bag, pool[o][1])]
        near = [alike(i) for i in range(len(pool))]
        against = [(c, words(c['title'])) for c in checks if FALSE.search(c['title'] + ' ' + (c.get('text') or ''))]
        for i, (x, bag, _) in enumerate(pool):
            trust = level(x); score = START[trust]
            text = x['title'] + ' . ' + (x.get('text') or '')
            others = sorted({pool[o][0]['source'] for o in near[i] if level(pool[o][0]) != 'low'})
            why = [SAYS[trust].format(x['source'])]
            if others: score += min(len(others), 2) * 15; why = ([] if trust == 'medium' else why) + ['Also reported by ' + ' and '.join(others[:3])]
            if PRESSURE.search(text): score -= 35; why.append('Pushes people to share it, or claims a cover-up')
            if HYPE.search(text): score -= 15; why.append('Uses clickbait wording')
            letters = [c for c in x['title'] if c.isalpha()]
            if trust != 'official' and len(letters) > 15 and sum(c.isupper() for c in letters) / len(letters) > .6: score -= 10; why.append('Headline is mostly in capitals')
            if re.search(r'[!?]{2,}', x['title']) or x['title'].count('!') > 1: score -= 10; why.append('Headline repeats ! or ?')
            if not x.get('time'): score -= 5; why.append('Gives no publication time')
            x.pop('check', None)
            if c := next((c for c, other in against if same_story(bag, other)), None): score = min(score, 10); why.append(f"{c['source']} disputes a similar claim"); x['check'] = c['url']
            left_out = bool(self.ignore(text))
            hits = [] if left_out or self.topics is None else [(name, found) for name, find in self.topics if (found := find(text))]
            if hits: why.insert(0, 'About ' + '; '.join(f"{name} ({', '.join(found[:3])})" for name, found in hits[:3]))
            on_topic = not left_out and (self.topics is None or bool(hits))
            if not on_topic: why = ['Has a word that you ignore' if left_out else 'Touches none of your topics']
            score = max(0, min(100, score))
            x.update(sort='off_topic' if not on_topic else 'published' if score >= self.publish_at else 'fake' if score < self.fake_below else 'unsure',
                     why=why, score=score, on=[name for name, _ in hits], also=[])
        kept = set()                    # one entry per story: the most trusted, then the newest
        for i in sorted((i for i, (x, _, _) in enumerate(pool) if x['sort'] == 'published'), key=lambda i: (pool[i][0]['score'], pool[i][2]), reverse=True):
            x, lead = pool[i][0], next((pool[o][0] for o in near[i] if o in kept), None)
            if not lead: kept.add(i); continue
            x.update(sort='repeat', why=[f"Same story as the one from {lead['source']}"])
            if x['source'] not in [a[0] for a in lead['also']]: lead['also'].append([x['source'], x['url']])
        return items
