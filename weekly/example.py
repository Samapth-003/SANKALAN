"""The report with made-up companies, news and prices, without internet: python example.py  (writes example.pdf)"""
from datetime import date, timedelta

import reactions as R
import report

first, last = date(2026, 12, 20), date(2026, 12, 26)
days = [d.isoformat() for n in range(35) if (d := date(2026, 11, 22) + timedelta(days=n)).weekday() < 5 and d != date(2026, 12, 25)]
# {day: {share: (change in percent, lakh rupees traded, closing price)}}
prices = {d: {s: ((i * 7 + n * 3) % 5 / 2 - 1, 900, 100 + i) for i, s in enumerate(('KAVERI', 'NILGIRI', 'SAHYA'))} for n, d in enumerate(days)}
prices['2026-12-22']['KAVERI'] = (7.5, 4000, 108.0)
prices['2026-12-24']['NILGIRI'] = (-6.0, 2500, 95.0)
indices = {d: {k: {'change': round(n % 3 / 2 - .4, 2)} for k in ('NIFTY', 'BANKNIFTY', 'SENSEX')} for n, d in enumerate(days)}
news = [dict(s='KAVERI', k=R.kind('', 'Kaveri Steel bags order worth Rs 900 crore'), t='Kaveri Steel bags order worth Rs 900 crore', at='2026-12-22T09:40:00+05:30', by='Example News', u='https://example.com/1', id='1'),
        dict(s='NILGIRI', k=R.kind('', 'Nilgiri Tea faces tax penalty'), t='Nilgiri Tea faces tax penalty', at='2026-12-23T18:00:00+05:30', by='Example News', u='https://example.com/2', id='2')]
for x in news: x['k'] = x['k'] or 'said'
members = {s: [s, name, size] for s, name, size in (('KAVERI', 'Kaveri Steel Limited', 'M'), ('NILGIRI', 'Nilgiri Tea Limited', 'S'), ('SAHYA', 'Sahya Foods Limited', 'S'))}

results, quiet, waiting = R.react(news, prices, {d: v['NIFTY']['change'] for d, v in indices.items()}, set(), str(first), str(last))
for r in results: print(f"{r['symbol']}, {r['day']}: {r['change']:+.1f}%, against the Nifty {r['against']:+.1f}%, usual day {r['usual']:.1f}%")
report.write('example.pdf', first, last, news, results, quiet, waiting, list(prices), indices, members, sample=True)
print('Wrote example.pdf')
