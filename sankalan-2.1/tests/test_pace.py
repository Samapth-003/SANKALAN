"""Run: python3 tests/test_pace.py"""
import json, sys, tempfile, unittest
from datetime import datetime
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'build'))
import collect

NSE = {'marketStatus': {'marketState': [{'market': 'Capital Market', 'marketStatus': 'Open', 'index': 'NIFTY 50', 'last': 25280.4, 'variation': 10, 'tradeDate': '28-Dec-2026 10:00'}],
                        'giftnifty': {'LASTPRICE': 25300, 'DAYCHANGE': '5', 'PERCHANGE': '.02', 'TIMESTMP': '28-Dec-2026 10:00'}},
       'holiday-master': {'CM': []}, 'corporate-announcements': [], 'stocksTraded': {'total': {'data': [{'symbol': 'TCS', 'series': 'EQ', 'lastPrice': 3000, 'pchange': 1}]}}}

class Pace(unittest.TestCase):
    def run_at(self, clock, folder, nse=True):
        """One extraction in which only the NSE answers. Gives the addresses that were read, the market file and the run's report."""
        asked, now = [], datetime.fromisoformat(f'2026-12-28T{clock}:00+05:30')
        def get(url, *_, **__):
            asked.append(url)
            for part, answer in NSE.items():
                if nse and part in url: return json.dumps(answer).encode()
            raise OSError('no answer')
        with mock.patch.multiple(collect, DATA=Path(folder), HISTORY=Path(folder), NOW=now, STAMP=now.isoformat(), get=get), mock.patch('builtins.print'): collect.main()
        return asked, collect.json.loads(Path(folder, 'market.json').read_text()), collect.json.loads(Path(folder, 'runs.json').read_text())[0]

    def test_the_nse_rests_while_the_news_goes_on(self):
        with tempfile.TemporaryDirectory() as folder:
            # five addresses, and in December a sixth for the holidays of the next year
            for clock, nse, hourly in (('10:00', 6, True), ('10:16', 0, False), ('10:31', 6, False), ('10:47', 0, False), ('11:02', 6, True)):
                asked, market, _ = self.run_at(clock, folder)
                self.assertEqual(sum('nseindia' in u for u in asked), nse, clock)
                self.assertEqual(any('sebi.gov.in' in u for u in asked), hourly, clock)
                self.assertTrue(any('bbci' in u for u in asked) and any('business-standard' in u for u in asked), clock)
                self.assertEqual({q['label']: q['value'] for q in market['quotes']}, {'Nifty 50': 25280.4, 'GIFT Nifty': 25300.0})
                self.assertEqual(json.loads(Path(folder, 'prices.json').read_text())['seen'][11:16], clock if nse else before)
                before = clock if nse else before

    def test_a_refusal_counts_as_a_reading_and_stays_in_the_report(self):
        with tempfile.TemporaryDirectory() as folder:
            first = self.run_at('10:00', folder, nse=False); second = self.run_at('10:15', folder)
            self.assertIn('nse', first[2]['errors']); self.assertFalse(any('nseindia' in u for u in second[0]))
            self.assertTrue({'nse', 'holidays', 'nse status', 'stock prices', 'sebi'} <= set(second[2]['errors']))
            self.assertNotIn('nse status', self.run_at('10:31', folder)[2]['errors'])

    def test_a_website_that_refuses_is_left_alone_for_an_hour(self):
        with tempfile.TemporaryDirectory() as folder:
            asked = []
            def get(url, *_, **more):
                asked.append((url, more.get('agent'))); raise OSError('HTTP Error 403: Forbidden' if 'business-standard' in url else 'no answer')
            for clock, count in (('10:00', 5), ('10:15', 0), ('10:45', 0), ('11:00', 5)):
                asked.clear(); now = datetime.fromisoformat(f'2026-12-28T{clock}:00+05:30')
                with mock.patch.multiple(collect, DATA=Path(folder), HISTORY=Path(folder), NOW=now, STAMP=now.isoformat(), get=get), mock.patch('builtins.print'): collect.main()
                bs = [a for u, a in asked if 'business-standard' in u]; self.assertEqual(bs, [collect.READER] * count, clock)
                self.assertTrue(any('bbci' in u for u, _ in asked))                # no answer is not a refusal
                errors = json.loads(Path(folder, 'runs.json').read_text())[0]['errors']; self.assertIn('403', errors['bs-markets']); self.assertIn('bbc-us', errors)

    def test_the_holidays_of_the_next_year(self):
        for day, known, years in (('2026-11-30', {}, 1), ('2026-12-29', {}, 2), ('2026-12-29', {'2027-01-26': 'Republic Day'}, 1), ('2027-01-04', {}, 1)):
            asked = []
            with mock.patch.object(collect, 'get', lambda url: asked.append(url) or b'{"CM": [1]}'): self.assertEqual(len(collect.read_holidays(known, datetime.fromisoformat(day))), years)
            self.assertEqual(any('year=2027' in u for u in asked), years == 2)

    def test_without_the_nse(self):
        feed = '<rss>' + ''.join(f'<item><scripcode>{c}</scripcode><description>Order received from a large customer</description><link>https://www.bseindia.com/{c}.pdf</link><pubDate>28-Dec-2026 09:00:00</pubDate></item>' for c in ('500325', '512431', '999999')) + '</rss>'
        members = [['RELIANCE', 'Reliance', 'L', '', '', '', 0, '500325'], ['512431', 'White Hall', '', '', '', '', 6]]
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, 'members.json').write_text(json.dumps(members))
            _, market, _ = self.run_at('10:00', folder); self.assertFalse(market['withoutNse'])
            stamp = dict(seen='2026-12-28T09:00:00+05:30', time='2026-12-28T09:00:00+05:30', url='https://a.in')
            Path(folder, 'company.json').write_text(json.dumps({'items': [dict(id='1', nse='RELIANCE', subject='Order', text='x', **stamp)]}))
            asked, now = [], datetime.fromisoformat('2026-12-28T10:45:00+05:30')
            def get(url, *_, **__):
                asked.append(url)
                if 'announcements.xml' in url: return feed.encode()
                raise OSError('no answer')
            with mock.patch.multiple(collect, NSE=False, DATA=Path(folder), HISTORY=Path(folder), NOW=now, STAMP=now.isoformat(), get=get), mock.patch('builtins.print'): collect.main()
            read = lambda f: json.loads(Path(folder, f).read_text())
            self.assertFalse([u for u in asked if 'nseindia' in u]); self.assertEqual({x['nse'] for x in read('company.json')['items']}, {'RELIANCE', '512431'}); self.assertEqual({x['subject'] for x in read('company.json')['items']}, {'BSE filing'})
            market = read('market.json'); self.assertTrue(market['withoutNse']); self.assertNotIn('nse', market); self.assertFalse([q for q in market['quotes'] if q['source'] == 'NSE']); self.assertIn('2027-01-26', market['holidays'])
            self.assertEqual(read('prices.json'), {}); self.assertFalse([e for e in read('runs.json')[0]['errors'] if 'nse' in e.lower()])
            self.run_at('11:30', folder); self.assertEqual([x['nse'] for x in read('company.json')['items']], ['512431'])      # and back again

if __name__ == '__main__': unittest.main()
