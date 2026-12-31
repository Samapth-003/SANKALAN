"""Adds the headlines and the company announcements in Hindi, Telugu and Marathi to the page.

    python page.py --news <folder with news.json and company.json> [--most 120] [--minutes 5]

A story gets "tr": {"of": the English headline, "hi": ..., "te": ..., and so on}. An empty text means that no version was safe to show.
Stories keep it from one update to the next, so each headline is translated once, and again when its source changes it.
Announcements are longer, so they are in a file for each language that the page reads only when it is chosen:
company-hi.json is {"rules": 1, "items": {id: [mark of the English text, translation]}}. The files of the last update have to be in the folder.
"""
import argparse, json, os, re, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
FILINGS = 1    # the same for the announcements
RULES = 2      # raise it when the rules change, and all headlines are translated again. Until then the page shows the old translation
sys.path[1:1] = [str(HERE.parent / 'pramaan'), str(HERE.parent / 'sankalan-2.1/build')]
import filings, translate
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

def order(items, members):
    """The announcements in the order in which readers look: Nifty, Sensex and Bank Nifty, then by size, and the newest first."""
    who = {m[0]: m for m in members}
    def rank(x): m = who.get(x['nse']); return 9 if not m else 0 if m[3] else {'L': 1, 'M': 2}.get(m[2], 3)
    return sorted(sorted(items, key=lambda x: x['seen'], reverse=True), key=rank)

def announce(items, folder, members, translator, find, common, end, languages=tuple(translate.LANG)):
    """Writes company-<language>.json. What is over is left out, and what is not translated yet waits for the next update."""
    told = {}
    for l in languages:
        try: old = json.loads((folder / f'company-{l}.json').read_text('utf-8'))
        except (OSError, ValueError): old = {}
        old = old.get('items', {}) if old.get('rules') == FILINGS else {}
        told[l] = {x['id']: old[x['id']] for x in items if old.get(x['id'], [None])[0] == filings.mark(x['text'])}
    rows = [x for x in order(items, members) if any(x['id'] not in told[l] for l in languages)]; left = len(rows)
    for start in range(0, len(rows), 8):
        if not translator or time.monotonic() > end: break
        part = rows[start:start + 8]; cut = {x['id']: filings.sentences(x['text']) for x in part}
        said = list(dict.fromkeys(s for l in cut.values() for s in l if not filings.alone(s)))
        for l in languages:
            done = dict(zip(said, translator.headlines([filings.plain(s) for s in said], l, find, common)))
            for x in part: told[l][x['id']] = [filings.mark(x['text']), filings.whole(cut[x['id']], done, translate.SURE)]
        left -= len(part)
    for l in languages: write(folder / f'company-{l}.json', json.dumps({'rules': FILINGS, 'items': told[l]}, ensure_ascii=False, separators=(',', ':')))
    print(len(items), 'announcements;', ', '.join(f'{sum(bool(e[1]) for e in told[l].values())} in {l}' for l in languages), ';', left, 'waiting')

def write(file, text): part = file.with_suffix('.part'); part.write_text(text, 'utf-8'); os.replace(part, file)

def main():
    p = argparse.ArgumentParser(); p.add_argument('--news', required=True); p.add_argument('--models', default=str(HERE / 'models'))
    p.add_argument('--most', type=int, default=120); p.add_argument('--minutes', type=float, default=4.5)
    a = p.parse_args(); folder = Path(a.news); news = json.loads((folder / 'news.json').read_text('utf-8')); items = news['items']; end = time.monotonic() + a.minutes * 60
    company = json.loads((folder / 'company.json').read_text('utf-8'))['items']
    common = translate.common_words([x.get('text') or '' for x in items])
    members = json.loads((HERE.parent / 'sankalan-2.1/site/data/members.json').read_text('utf-8')); find = finder_of_names(members, common)
    translator = translate.Translator(f'{a.models}/there', f'{a.models}/back', surely())
    if waiting(items, translate.LANG): add(items, translator, find, common, a.most, a.minutes * .7)       # headlines first, but some time stays for the announcements
    for x in items:
        if 'tr' in x: x['tr'] = {k: v for k, v in x['tr'].items() if k in ('of', 'v', *translate.LANG)}
    line = lambda x: json.dumps(x, ensure_ascii=False, separators=(',', ':')); head = line({k: v for k, v in news.items() if k != 'items'})
    write(folder / 'news.json', head[:-1] + ',"items":[\n' + ',\n'.join(map(line, items)) + '\n]}')
    shown = [x for x in items if x['sort'] in ('published', 'unsure')]
    print(len(shown), 'headlines;', ', '.join(f"{sum(bool(x.get('tr', {}).get(l)) for x in shown)} in {l}" for l in translate.LANG), ';', len(waiting(items, translate.LANG)), 'waiting')
    announce(company, folder, members, translator, find, common, end)

if __name__ == '__main__': main()
