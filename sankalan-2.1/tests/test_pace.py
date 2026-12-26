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
            for clock, nse, hourly in (('10:00', 5, True), ('10:16', 0, False), ('10:31', 5, False), ('10:47', 0, False), ('11:02', 5, True)):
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

if __name__ == '__main__': unittest.main()
