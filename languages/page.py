"""Adds headlines in six Indian languages to the page's news.

    python page.py --news <folder with news.json> [--most 120]

A story gets "tr": {"of": the English headline, "hi": ..., "te": ..., and so on}. An empty text means that no version was safe to show.
Stories keep it from one update to the next, so each headline is translated once, and again when its source changes it.
"""
import argparse, json, os, re, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
RULES = 2      # raise it when the rules change, and all headlines are translated again. Until then the page shows the old translation
sys.path[1:1] = [str(HERE.parent / 'pramaan'), str(HERE.parent / 'sankalan-2.1/build')]
import translate
from judge import finder
from join import companies

def finder_of_names(members, common):
    """Company names as headlines write them. Here also names of one word, such as Cupid, if it is not an everyday word."""
    bare = lambda n: re.sub(r'\s+(?:Limited|Ltd\.?)$', '', re.sub(r'\s*\((?:India|I)\)', '', n).strip(), flags=re.I)
    one = {n for m in members if ' ' not in (n := bare(m[1])) and len(n) > 2 and n.lower() not in common}
    return finder(sorted(set(companies()[0]) | one | {n.capitalize() for n in one if n.isupper() and len(n) > 4}))       # the exchange writes ETERNAL, headlines Eternal

def surely():
    """PRAMAAN's language model: how surely does the first text say the second?"""
    import numpy as np
    from pramaan import models
    def same(pairs):
        if not pairs: return []
        z = models.nli(pairs); e = np.exp(z - z.max(1, keepdims=True)); return (e / e.sum(1, keepdims=True))[:, 0]
    return same

def waiting(items, languages):
    """The shown stories without a translation of their present headline, the newest first."""
    for x in items:
        if x.get('tr') and x['tr'].get('of') != x['title']: del x['tr']
    return [x for x in items if x['sort'] in ('published', 'unsure') and (x.get('tr', {}).get('v') != RULES or any(l not in x['tr'] for l in languages))]

def add(items, translator, find, common, most, minutes, languages=tuple(translate.LANG)):
    end = time.monotonic() + minutes * 60; rows = waiting(items, languages)[:most]
    for start in range(0, len(rows), 10):
        if time.monotonic() > end: break
        part = rows[start:start + 10]; titles = [x['title'] for x in part]
        new = [{'of': t, 'v': RULES} for t in titles]
        for l in languages:
            for tr, r in zip(new, translator.headlines(titles, l, find, common)): tr[l] = r['text'] if r['sure'] >= translate.SURE else ''
        for x, tr in zip(part, new): x['tr'] = tr

def main():
    p = argparse.ArgumentParser(); p.add_argument('--news', required=True); p.add_argument('--models', default=str(HERE / 'models'))
    p.add_argument('--most', type=int, default=120); p.add_argument('--minutes', type=float, default=4)
    a = p.parse_args(); file = Path(a.news) / 'news.json'; news = json.loads(file.read_text('utf-8')); items = news['items']
    if waiting(items, translate.LANG):
        common = translate.common_words([x.get('text') or '' for x in items])
        members = json.loads((HERE.parent / 'sankalan-2.1/site/data/members.json').read_text('utf-8'))
        add(items, translate.Translator(f'{a.models}/there', f'{a.models}/back', surely()), finder_of_names(members, common), common, a.most, a.minutes)
    line = lambda x: json.dumps(x, ensure_ascii=False, separators=(',', ':')); head = line({k: v for k, v in news.items() if k != 'items'})
    part = file.with_suffix('.part'); part.write_text(head[:-1] + ',"items":[\n' + ',\n'.join(map(line, items)) + '\n]}', 'utf-8'); os.replace(part, file)
    shown = [x for x in items if x['sort'] in ('published', 'unsure')]
    print(len(shown), 'headlines;', ', '.join(f"{sum(bool(x.get('tr', {}).get(l)) for x in shown)} in {l}" for l in translate.LANG), ';', len(waiting(items, translate.LANG)), 'waiting')

if __name__ == '__main__': main()
