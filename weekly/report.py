"""Writes the weekly PDF: how stocks reacted to their news.

    python report.py --site ../online --members ../sankalan-2.1/site/data/members.json --previous https://name.github.io/repository/

Runs in every update and does something only when the last week, Sunday to Saturday, has no report yet: in the first update of
each Sunday. The earlier PDFs come from the page that is online. Needs reportlab (requirements.lock).
"""
import argparse, json, re, statistics, sys
from datetime import date, datetime, timedelta
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import BaseDocTemplate, CondPageBreak, Flowable, Frame, KeepTogether, PageTemplate, Paragraph, Spacer, Table, TableStyle

import reactions as R

FONTS = Path(__file__).resolve().parent / 'fonts'
for name, file in (('Head', 'Newsreader-SemiBold'), ('Text', 'SourceSans3-Regular'), ('Bold', 'SourceSans3-SemiBold')): pdfmetrics.registerFont(TTFont(name, FONTS / f'{file}.ttf'))
# the page's light colours, see sankalan-2.1/site/app.css
INK, MUTE, LINE, UP, DOWN = map(HexColor, ('#1a1a1a', '#5e5e5a', '#dad9d5', '#1d6b3f', '#a3271f'))
W, H = A4; SIDE = 17 * mm; WIDE = W - 2 * SIDE
def style(name, font='Text', size=9.6, lead=None, color=INK, **k): return ParagraphStyle(name, fontName=font, fontSize=size, leading=lead or size * 1.34, textColor=color, **k)
BODY, SMALL, CELL = style('body', size=10.4), style('small', size=8.6, color=MUTE), style('cell', size=9.2, lead=11.6)
RIGHT, RHEAD, THEAD = style('right', 'Bold', 9.4, 11.6, alignment=2), style('rhead', 'Bold', 8.2, 10, MUTE, alignment=2), style('thead', 'Bold', 8.2, 10, MUTE)
H1, H2 = style('h1', 'Head', 28, 31), style('h2', 'Head', 17, 20, spaceBefore=13, spaceAfter=3)
SIZES = {'L': 'Large cap', 'M': 'Mid cap', 'S': 'Small cap'}
INDICES = (('NIFTY', 'Nifty 50'), ('BANKNIFTY', 'Bank Nifty'), ('SENSEX', 'Sensex'))
FILE = 'reports/index.json'
KEEP_REPORTS = 52
ROWS = 6                     # companies shown for each kind of news

day = lambda d, year=False: (d := date.fromisoformat(str(d))) and f'{d:%A} {d.day} {d:%B}' + (f' {d.year}' if year else '')
def pct(v, tag=True):
    v = round(v, 1) + 0.0
    text = f'{"▲" if v > 0 else "▼" if v < 0 else "■"} {abs(v):.1f}%'
    return f'<font color="#{(UP if v > 0 else DOWN if v < 0 else MUTE).hexval()[2:]}">{text}</font>' if tag else text
def nice(name):
    name = re.sub(r'\s+(?:Limited|Ltd\.?)$', '', name, flags=re.I)
    return name if re.search('[a-z]', name) else name.title()

class Bars(Flowable):
    """One bar from a zero line, for a median move. The number stands beside it in the table."""
    def __init__(self, value, most, width=50 * mm, height=9): super().__init__(); self.value, self.most, self.width, self.height = value, most, width, height
    def draw(self):
        c, mid = self.canv, self.width / 2; length = self.value / self.most * (mid - 2)
        c.setStrokeColor(LINE); c.setLineWidth(.8); c.line(mid, -4, mid, self.height + 4)
        c.setFillColor(UP if length > 0 else DOWN)
        if abs(length) > .3: c.rect(min(mid, mid + length), 0, abs(length), self.height, stroke=0, fill=1)

def table(rows, widths, extra=()):
    return Table(rows, widths, repeatRows=1, style=TableStyle([('VALIGN', (0, 0), (-1, -1), 'TOP'), ('LINEBELOW', (0, 0), (-1, 0), 1, INK), ('LINEBELOW', (0, 1), (-1, -1), .5, LINE), ('LEFTPADDING', (0, 0), (0, -1), 0), ('LEFTPADDING', (1, 0), (-1, -1), 6),
        ('RIGHTPADDING', (0, 0), (-1, -1), 0), ('TOPPADDING', (0, 0), (-1, -1), 4), ('BOTTOMPADDING', (0, 0), (-1, -1), 5), *extra]))

def stocks(results, members):
    """The table of companies: what was said, when it reached the market, and the move."""
    rows = [[Paragraph('Company', THEAD), Paragraph('News', THEAD), Paragraph('Session', THEAD), Paragraph('Stock', RHEAD), Paragraph('Against Nifty', RHEAD), Paragraph('Usual day', RHEAD)]]
    for r in results:
        m, x = members.get(r['symbol']), r['news']
        about = [f'<a href="{escape(x["u"], {chr(34): "&quot;"})}" color="#1f4e82">{"Open the filing" if x["by"] == "NSE filing" else "Read at " + escape(x["by"])}</a>']
        if r['more']: about.append(f'{r["more"]} more item{"s" if r["more"] > 1 else ""} that day')
        if r['during']: about.append('came during market hours')
        rows.append([Paragraph(f'<font name="Bold">{escape(nice(m[1]) if m else r["symbol"])}</font><br/><font size="8.2" color="#5e5e5a">{SIZES.get(m[2] if m else "", "Size not known")}</font>', CELL),
                     Paragraph(f'{escape(x["t"])}<br/><font size="8.2" color="#5e5e5a">{". ".join(a[0].upper() + a[1:] if i else a for i, a in enumerate(about))}</font>', CELL),
                     Paragraph(f'{date.fromisoformat(r["day"]):%a} {int(r["day"][8:])}', CELL), Paragraph(pct(r['change']), RIGHT), Paragraph(pct(r['against']), RIGHT), Paragraph(f'<font name="Text">{r["usual"]:.1f}%</font>', RIGHT)])
    return table(rows, [36 * mm, None or WIDE - 107 * mm, 15 * mm, 18 * mm, 21 * mm, 17 * mm])

def finding(results, quiet):
    """The first paragraph. Every sentence is counted, none is a forecast."""
    share = lambda l: sum(r['big'] for r in l) / len(l) * 100
    a, b = share(results), share(quiet)
    text = f'{len(results):,} times this week a traded stock had news before a close. It then moved unusually far in <font name="Bold">{a:.0f}%</font> of cases, against <font name="Bold">{b:.0f}%</font> for stocks without news. '
    if a < b * 1.2: return text + 'So this week, news made little difference to how far stocks moved.'
    big = [r for r in results if r['big']]; ups = sum(r['against'] > 0 for r in big)
    return text + f'Of the {len(big)} unusual moves after news, {ups} were better than the Nifty 50 and {len(big) - ups} were worse.'

def write(path, first, last, rows, results, quiet, waiting, traded, sessions, members, sample=False):
    """traded: every session whose prices were read, also those before this week."""
    main = [r for r in results if r['kind'] != 'asked']; asked = [r for r in results if r['kind'] == 'asked']
    days = [d for d in sorted(sessions) if str(first) <= d <= str(last)]
    s = [Spacer(1, 2), Paragraph('How stocks reacted to their news', H1), Spacer(1, 3), Paragraph(f'Week from {day(first)} to {day(last, True)}', style('sub', size=12.5, color=MUTE)), Spacer(1, 9)]
    # the market, session by session
    if days:
        head = [Paragraph('The market', THEAD)] + [Paragraph(f'{date.fromisoformat(d):%A} {int(d[8:])}', RHEAD) for d in days]
        body = [[Paragraph(f'<font name="Bold">{name}</font>', CELL)] + [Paragraph(pct(sessions[d][k]['change']) if k in sessions[d] else '<font name="Text" color="#5e5e5a">No data</font>', RIGHT) for d in days] for k, name in INDICES]
        s += [table([head] + body, [34 * mm] + [(WIDE - 34 * mm) / len(days)] * len(days)), Spacer(1, 9)]
    if not main:
        s.append(Paragraph('No stock with enough trading had news that could be compared with a session this week.', BODY)); build(path, s, first, last, sample); return
    s += [Paragraph(finding(main, quiet) if quiet else f'{len(main):,} times this week a traded stock had news before a close.', style('lead', size=12, lead=16.5)), Spacer(1, 4),
          Paragraph('A move after news is not proof that the news caused it. This report looks back and predicts nothing. It is information, not advice to buy or sell.', SMALL)]
    big = [r for r in main if r['big']]; rise, fall = [r for r in big if r['against'] > 0][:5], [r for r in big if r['against'] < 0][:5]
    for title, l in (('Strongest rises after news', rise), ('Sharpest falls after news', fall)):
        if l: s += [CondPageBreak(60 * mm), Paragraph(title, H2), stocks(l, members)]
    known = [r for r in main if (m := members.get(r['symbol'])) and m[2] in ('L', 'M') and r not in rise + fall][:6]
    if known: s += [CondPageBreak(60 * mm), Paragraph('Largest moves among large and mid caps', H2), stocks(known, members)]
    # kinds of news
    kinds = [(k, l) for k in R.KINDS if k != 'asked' and (l := [r for r in main if r['kind'] == k])]
    medians = {k: statistics.median(r['against'] for r in l) for k, l in kinds}; most = max([abs(v) for v in medians.values()] + [.5])
    rows_ = [[Paragraph('Kind of news', THEAD), Paragraph('Cases', RHEAD), Paragraph('Beat the Nifty', RHEAD), Paragraph('Moved unusually far', RHEAD), Paragraph('Middle move against the Nifty', RHEAD), Paragraph('', RHEAD)]]
    for k, l in kinds:
        few = len(l) < 10; n = len(l)
        rows_.append([Paragraph(f'<font name="Bold">{R.KINDS[k]}</font>', CELL), Paragraph(str(n), RIGHT), Paragraph(f'{sum(r["against"] > 0 for r in l)} of {n}', RIGHT), Paragraph(f'{sum(r["big"] for r in l)} of {n}', RIGHT),
                      Paragraph('<font name="Text" color="#5e5e5a">Too few to say</font>' if few else pct(medians[k]), RIGHT), '' if few else Bars(medians[k], most, 34 * mm)])
    s.append(KeepTogether([Paragraph('Which kinds of news moved stocks', H2), table(rows_, [WIDE - 139 * mm, 14 * mm, 24 * mm, 29 * mm, 34 * mm, 38 * mm], [('VALIGN', (0, 1), (-1, -1), 'MIDDLE')]), Spacer(1, 4),
        Paragraph('Half of the cases did better than the middle move and half did worse. One week holds few cases, so do not read a rule into it.', SMALL)]))
    shown = {(r['symbol'], r['day']) for r in rise + fall + known}
    for k, l in kinds:
        l = [r for r in l if r['big'] and (r['symbol'], r['day']) not in shown] or [r for r in l if (r['symbol'], r['day']) not in shown][:3]
        if l: s += [CondPageBreak(45 * mm), Paragraph(R.KINDS[k], H2), stocks(l[:ROWS], members)]
    if asked:
        s += [CondPageBreak(50 * mm), Paragraph(R.KINDS['asked'], H2), Paragraph('The exchange asked these companies about a report, a rumour or a sudden move, or they answered one on their own. The answer usually comes after the move, so they are not counted above.', SMALL), Spacer(1, 4), stocks(asked[:ROWS], members)]
    # the whole market
    wide = [x for x in rows if not x['s'] and R.session_of(x, traded) in days]
    if wide and days:
        s += [CondPageBreak(50 * mm), Paragraph('India and the world', H2), Paragraph('News about the whole market that TARKA rated Matters or Watch, with the session that followed. Many things move an index on one day.', SMALL), Spacer(1, 4)]
        t = [[Paragraph('Session', THEAD), Paragraph('News before its close', THEAD), Paragraph('Nifty 50', RHEAD), Paragraph('Bank Nifty', RHEAD)]]
        for d in days:
            l = [x for x in wide if R.session_of(x, traded) == d]; seen, l2 = set(), []
            for x in l:
                if (key := re.sub(r'\W+', '', x['t'].lower())) not in seen: seen.add(key); l2.append(x)
            l2 = sorted(sorted(l2, key=lambda x: x['at'], reverse=True), key=lambda x: not x['top'])[:6]
            if l2: t.append([Paragraph(f'<font name="Bold">{date.fromisoformat(d):%a} {int(d[8:])}</font>', CELL), [Paragraph(f'{escape(x["t"])} <font size="8.2"><a href="{escape(x["u"], {chr(34): "&quot;"})}" color="#1f4e82">{escape(x["by"])}</a></font>', style('n', size=9.2, lead=11.6, spaceAfter=3)) for x in l2],
                             *(Paragraph(pct(sessions[d][i]['change']) if i in sessions[d] else '', RIGHT) for i in ('NIFTY', 'BANKNIFTY'))])
        s.append(table(t, [17 * mm, WIDE - 57 * mm, 20 * mm, 20 * mm]))
    s.append(KeepTogether([Paragraph('How this was measured', H2)] + [Paragraph(p, style('how', size=9.6, spaceAfter=4)) for p in (
        '<font name="Bold">News.</font> Company filings at the NSE, and headlines about one listed company from the news websites on SANKALAN. Fixed rules sort them into kinds and can be wrong. Routine paperwork, stock tips and headlines that only report a share move are left out.',
        '<font name="Bold">Session.</font> The first session that closed after the news. News after 3:30 pm counts for the next session. When it came during market hours, part of the move may have happened before it.',
        '<font name="Bold">Move.</font> The change from the close before to the close of that session, and the same minus the change of the Nifty 50.',
        f'<font name="Bold">Usual day.</font> The average daily move of that stock, up or down, over the {R.USUAL_DAYS} sessions before. A move is called unusual when it is at least twice as large, against the Nifty 50.',
        'When a company had several items before one close, the most important kind is shown and the others are counted beside it. '
        'Left out: stocks with less than ₹1 crore traded that day, stocks on the day of a split, bonus or rights issue, and companies listed only on the BSE.',
        f'Prices are from the NSE. {waiting} item{" was" if waiting == 1 else "s were"} published after the last session of this week and will be in the next report.' if waiting else 'Prices are from the NSE.')]))
    build(path, s, first, last, sample)

def build(path, story, first, last, sample):
    def page(c, doc):
        c.saveState(); c.setFillColor(INK); c.setStrokeColor(INK)
        for y, thick in ((15, 1.1), (15.9, .5)): c.setLineWidth(thick); c.line(SIDE, H - y * mm, W - SIDE, H - y * mm)
        c.setFont('Head', 17); c.drawString(SIDE, H - 11.6 * mm, 'SANKALAN 2.0'); c.setFont('Text', 9.5); c.drawRightString(W - SIDE, H - 11.6 * mm, ('Sample of the weekly report' if sample else f'Weekly report of {day(last + timedelta(days=1), True)}'))
        c.setStrokeColor(LINE); c.setLineWidth(.6); c.line(SIDE, 13 * mm, W - SIDE, 13 * mm); c.setFillColor(MUTE); c.setFont('Text', 8.4)
        c.drawString(SIDE, 8.6 * mm, 'Information for retail traders in India. Not investment advice.'); c.drawRightString(W - SIDE, 8.6 * mm, f'Page {doc.page}'); c.restoreState()
    doc = BaseDocTemplate(str(path), pagesize=A4, title=f'How stocks reacted to their news, {first} to {last}', author='SANKALAN 2.0', invariant=1)
    doc.addPageTemplates(PageTemplate('all', [Frame(SIDE, 17 * mm, WIDE, H - 17 * mm - 21 * mm, 0, 0, 0, 0)], onPage=page)); doc.build(story)

def main(now=None, get=R.download):
    import urllib.request
    p = argparse.ArgumentParser(); p.add_argument('--site', required=True); p.add_argument('--members', required=True); p.add_argument('--previous', default=''); p.add_argument('--backup', default=''); a = p.parse_args()
    site, now = Path(a.site), now or datetime.now(R.IST); folder = site / 'reports'; folder.mkdir(parents=True, exist_ok=True)
    backup = Path(a.backup) / 'reports' if a.backup else None
    first, last = R.week(now)
    # the earlier reports
    base = a.previous.rstrip('/') + '/'; done = []
    if a.previous:
        listed = get(base + FILE)                                               # an error stops this step, and the next update uses the copy
        if not listed and backup and (backup / 'index.json').exists(): listed = (backup / 'index.json').read_text('utf-8')
        done = json.loads(listed or '[]')
    for r in done[:KEEP_REPORTS]:
        kept = backup and backup / r['file']
        if kept and kept.exists(): (folder / r['file']).write_bytes(kept.read_bytes()); continue
        with urllib.request.urlopen(base + 'reports/' + r['file'], timeout=30) as reply: (folder / r['file']).write_bytes(reply.read())
    def finish():
        kept = done[:KEEP_REPORTS]; (site / FILE).write_text(json.dumps(kept), 'utf-8')
        if not backup: return
        backup.mkdir(parents=True, exist_ok=True); names = {r['file'] for r in kept}
        for f in backup.glob('*.pdf'):
            if f.name not in names: f.unlink()
        for n in names: (backup / n).write_bytes((folder / n).read_bytes())
        (backup / 'index.json').write_text(json.dumps(kept), 'utf-8')
    finish()                                                                    # the earlier reports stay online even if the new one fails
    lines = site / R.FILE; data = R.read_lines(lines.read_text('utf-8'))
    # a week that began before this program did would be a report with holes
    if data['items'] and data.get('since', '') <= str(first) and not any(r['last'] == str(last) for r in done) and min(R.first_day(x) for x in data['items']) <= str(last):
        members = {m[0]: m for m in json.loads(Path(a.members).read_text('utf-8'))}
        sessions = json.loads((site / 'api/story-history.json').read_text('utf-8'))['sessions']
        days = R.prices(first, last, get); skip = R.adjusted(first - timedelta(days=45), last, get)
        inside = [d for d in days if str(first) <= d <= str(last)]
        if missing := [d for d in inside if 'NIFTY' not in sessions.get(d, {})]: raise RuntimeError(f'No Nifty value for {missing}. The next update tries again')
        if lost := [d for d in sessions if str(first) <= d <= str(last) and d not in days]: raise RuntimeError(f'No share prices for {lost}. The next update tries again')
        if not inside: raise RuntimeError('No prices for this week. The next update tries again')
        results, quiet, waiting = R.react(data['items'], days, {d: v['NIFTY']['change'] for d, v in sessions.items() if 'NIFTY' in v}, skip, str(first), str(last))
        name = f'sankalan-week-{last}.pdf'; write(folder / name, first, last, data['items'], results, quiet, waiting, list(days), sessions, members)
        done.insert(0, dict(file=name, first=str(first), last=str(last), made=now.isoformat(timespec='seconds'), cases=sum(r['kind'] != 'asked' for r in results)))
        # the lines of this week have done their work. Those that wait for the next session stay
        data['reported'] = inside[-1]; data['items'] = [x for x in data['items'] if R.first_day(x) > inside[-1]]
        text = json.dumps(data, ensure_ascii=False, separators=(',', ':')); lines.write_text(text, 'utf-8')
        if a.backup: (Path(a.backup) / 'week-news.json').write_text(text, 'utf-8')
        print('Wrote', name)
    finish()

if __name__ == '__main__': sys.exit(main())
