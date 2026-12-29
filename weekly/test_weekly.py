import json, tempfile, unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock
import sys
import reactions as R, report

HEAD = 'SYMBOL, SERIES, DATE1, PREV_CLOSE, CLOSE_PRICE, TURNOVER_LACS\n'
def file(day, **stocks): return HEAD + ''.join(f'{s}, EQ, {day:%d-%b-%Y}, {a}, {b}, 500\n' for s, (a, b) in stocks.items())
def line(s, at, k='orders', t='Won an order', id=None): return dict(u='https://www.nseindia.in/x', s=s, t=t, at=at + ':00+05:30', k=k, by='NSE filing', id=id or s + at)

def fake(url):
    """Every weekday is a session except Friday 25 December, when the NSE sends Thursday's file again."""
    if 'corporateActions' in url: return json.dumps([dict(symbol='SPLIT', subject='Face Value Split', exDate='22-Dec-2026'), dict(symbol='ABC', subject='Interim Dividend - Rs 2', exDate='22-Dec-2026')])
    if 'sec_bhavdata' not in url: return None
    d = datetime.strptime(url[-12:-4], '%d%m%Y').date()
    if d.weekday() > 4: return None
    if d == date(2026, 12, 25): d -= timedelta(days=1)
    big = d == date(2026, 12, 22)
    return file(d, ABC=(100, 110 if big else 101), SPLIT=(100, 20 if big else 101), QUIET=(100, 101))

class Reactions(unittest.TestCase):
    def test_first_day_changes_at_the_close(self):
        self.assertEqual(R.first_day(line('A', '2026-12-22T15:29')), '2026-12-22'); self.assertEqual(R.first_day(line('A', '2026-12-22T15:30')), '2026-12-23')
    def test_week_is_sunday_to_saturday(self):
        for d in ('2026-12-27T00:05', '2026-12-29T12:00', '2027-01-02T23:59'): self.assertEqual(R.week(datetime.fromisoformat(d + ':00+05:30')), (date(2026, 12, 20), date(2026, 12, 26)))
    def test_holiday_file_is_not_a_session(self):
        days = R.prices(date(2026, 12, 20), date(2026, 12, 26), fake); self.assertIn('2026-12-24', days); self.assertNotIn('2026-12-25', days); self.assertEqual(sum(d < '2026-12-20' for d in days), R.USUAL_DAYS)
    def test_move_against_the_index_and_split_left_out(self):
        first, last = date(2026, 12, 20), date(2026, 12, 26); days = R.prices(first, last, fake); skip = R.adjusted(first, last, fake); self.assertEqual(skip, {('SPLIT', '2026-12-22')})
        rows = [line('ABC', '2026-12-21T16:00'), line('ABC', '2026-12-22T10:00', 'said'), line('SPLIT', '2026-12-21T16:00'), line('ABC', '2026-12-24T18:00')]
        out, quiet, waiting = R.react(rows, days, {d: 0.5 for d in days}, skip, str(first), str(last))
        self.assertEqual([(r['symbol'], r['day'], round(r['against'], 1), r['kind'], r['big']) for r in out], [('ABC', '2026-12-22', 9.5, 'orders', True)]); self.assertEqual(waiting, 1); self.assertTrue(all(r['symbol'] != 'ABC' or r['day'] != '2026-12-22' for r in quiet))
    def test_news_before_a_long_weekend_is_in_the_next_report(self):
        first, last = date(2026, 12, 27), date(2027, 1, 2); days = R.prices(first, last, fake); rows = [line('ABC', '2026-12-24T18:00'), line('ABC', '2026-12-24T11:00')]
        out, _, waiting = R.react(rows, days, {d: 0.5 for d in days}, set(), str(first), str(last)); self.assertEqual(([(r['day'], r['more']) for r in out], waiting), ([('2026-12-28', 0)], 0))
    def test_kinds(self):
        for subject, text, k in (('Bagging/Receiving of orders/contracts', 'X', 'orders'), ('General Updates', 'ABC Limited secured a contract worth Rs 20 crore', 'orders'), ('Updates', 'ABC Limited received a penalty order from the tax office', 'problems'), ('Trading Window', 'Trading window closure', None),
                                 ('Rumour Verification - Regulation 30(11)', 'x', 'asked'), ('General Updates', 'The Ministry of Finance imposed anti-dumping duty on imports', 'world'), ('Press Release', 'ABC Limited resigns itself to nothing', 'people')): self.assertEqual(R.kind(subject, text), k, text)
    def test_a_line_keeps_its_first_time_and_goes_after_its_report(self):
        now = datetime.fromisoformat('2026-12-27T00:10:00+05:30'); a, b = line('ABC', '2026-12-22T10:00', id='1'), line('ABC', '2026-12-23T10:00', id='1') | {'t': 'Better words'}
        l = R.remember([a], [b], now); self.assertEqual((len(l), l[0]['at'], l[0]['t']), (1, a['at'], 'Better words'))
        self.assertEqual(R.remember([a, line('X', '2026-12-24T16:00')], [], now, '2026-12-24')[0]['s'], 'X')
    def test_an_unreadable_page_stops_the_step(self):
        def broken(_): raise OSError('no answer')
        with self.assertRaises(RuntimeError): R.earlier('https://x.example', None, broken)

class Report(unittest.TestCase):
    def run_at(self, site, now, get=fake):
        with mock.patch.object(sys, 'argv', ['report.py', '--site', str(site), '--members', str(site / 'members.json')]): report.main(datetime.fromisoformat(now), get)
    def test_one_report_a_week_and_then_the_lines_go(self):
        with tempfile.TemporaryDirectory() as f:
            site = Path(f); (site / 'api').mkdir(); (site / 'members.json').write_text('[["ABC","ABC & Sons <b> Limited","S"]]')
            (site / R.FILE).write_text(json.dumps(dict(version=1, items=[line('ABC', '2026-12-21T16:00', t='Won <i>an order & more'), line('', '2026-12-21T17:00', 'market') | {'top': True}, line('ABC', '2026-12-24T18:00')])))
            (site / 'api/story-history.json').write_text(json.dumps(dict(sessions={f'2026-12-{d}': {'NIFTY': {'change': .5}} for d in (21, 22, 23, 24)})))
            self.run_at(site, '2026-12-27T00:10:00+05:30')
            made = json.loads((site / report.FILE).read_text()); self.assertEqual([r['file'] for r in made], ['sankalan-week-2026-12-26.pdf']); self.assertTrue((site / 'reports' / made[0]['file']).read_bytes().startswith(b'%PDF'))
            left = json.loads((site / R.FILE).read_text()); self.assertEqual((left['reported'], [x['at'][:10] for x in left['items']]), ('2026-12-24', ['2026-12-24']))
    def test_a_week_with_holes_gets_no_report(self):
        with tempfile.TemporaryDirectory() as f:
            site = Path(f); (site / 'api').mkdir(); (site / 'members.json').write_text('[]'); (site / R.FILE).write_text(json.dumps(dict(version=1, since='2026-12-22', items=[line('ABC', '2026-12-22T10:00')])))
            self.run_at(site, '2026-12-29T18:00:00+05:30'); self.assertEqual(json.loads((site / report.FILE).read_text()), [])
    def test_earlier_reports_survive_a_page_that_lost_them(self):
        with tempfile.TemporaryDirectory() as f:
            site, copy = Path(f) / 'site', Path(f) / 'copy'; (site / 'api').mkdir(parents=True); (copy / 'reports').mkdir(parents=True); (site / 'members.json').write_text('[]'); (site / R.FILE).write_text('{"version":1,"items":[]}')
            (copy / 'reports/index.json').write_text('[{"file":"a.pdf","last":"2026-12-19"}]'); (copy / 'reports/a.pdf').write_bytes(b'%PDF')
            with mock.patch.object(sys, 'argv', ['report.py', '--site', str(site), '--members', str(site / 'members.json'), '--previous', 'https://x.example', '--backup', str(copy)]): report.main(datetime.fromisoformat('2026-12-29T18:00:00+05:30'), lambda url: None)
            self.assertTrue((site / 'reports/a.pdf').exists()); self.assertEqual(len(json.loads((site / report.FILE).read_text())), 1)
    def test_without_an_index_value_it_waits(self):
        with tempfile.TemporaryDirectory() as f:
            site = Path(f); (site / 'api').mkdir(); (site / 'members.json').write_text('[]'); (site / 'api/story-history.json').write_text('{"sessions":{}}')
            text = json.dumps(dict(version=1, items=[line('ABC', '2026-12-21T16:00')])); (site / R.FILE).write_text(text)
            with self.assertRaises(RuntimeError): self.run_at(site, '2026-12-27T00:10:00+05:30')
            self.assertEqual((site / R.FILE).read_text(), text)
    def test_a_session_without_share_prices_is_not_left_out(self):
        with tempfile.TemporaryDirectory() as f:
            site = Path(f); (site / 'api').mkdir(); (site / 'members.json').write_text('[]'); (site / R.FILE).write_text(json.dumps(dict(version=1, items=[line('ABC', '2026-12-21T16:00')])))
            (site / 'api/story-history.json').write_text(json.dumps(dict(sessions={f'2026-12-{d}': {'NIFTY': {'change': .5}} for d in (21, 22, 23, 24)})))
            with self.assertRaisesRegex(RuntimeError, '2026-12-23'): self.run_at(site, '2026-12-27T00:10:00+05:30', lambda url: None if '23122026' in url else fake(url))

if __name__ == '__main__': unittest.main()
