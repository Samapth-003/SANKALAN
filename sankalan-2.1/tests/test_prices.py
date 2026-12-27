"""Run: python3 tests/test_prices.py"""
import sys, unittest
from datetime import datetime
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'build'))
import collect, prices

NOW = datetime.fromisoformat('2026-12-26T17:00:00+05:30'); STAMP = NOW.isoformat(timespec='seconds')
OIL = 'observation_date,DCOILBRENTEU,DCOILWTICO\n2026-12-21,91.00,80.10\n2026-12-22,93.05,.\n2026-12-23,.,.\n'
YIELDS = 'Date,"1 Mo","5 Yr","10 Yr","30 Yr"\n12/24/2026,4.5,4.86,5.04,5.43\n12/23/2026,4.5,4.87,5.03,5.43\n'
ECB = '<Cube><Cube time="2026-12-24"><Cube currency="USD" rate="1.0695"/><Cube currency="JPY" rate="173.21"/><Cube currency="GBP" rate="0.83718"/><Cube currency="CNY" rate="7.1433"/><Cube currency="INR" rate="99.3505"/></Cube>\n' \
      '<Cube time="2026-12-23"><Cube currency="USD" rate="1.0678"/><Cube currency="JPY" rate="172.73"/><Cube currency="GBP" rate="0.8367"/><Cube currency="CNY" rate="7.1400"/><Cube currency="INR" rate="99.0000"/></Cube></Cube>'
STATUS = {'marketState': [{'market': 'Capital Market', 'index': 'NIFTY 50', 'last': 25280.4, 'variation': -245.6, 'tradeDate': '24-Dec-2026 15:40'}, {'market': 'Currency', 'index': '', 'last': ''}]}
SESSIONS = {'2026-12-23': {'NIFTY': {'close': 25526.0, 'change': .239}, 'BANKNIFTY': {'close': 62990.5, 'change': .401}},
            '2026-12-24': {'NIFTY': {'close': 25280.4, 'change': -.962}, 'BANKNIFTY': {'close': 62977.1, 'change': -.021}, 'SENSEX': {'change': -1.057, 'estimate': True}}}
PPAC = '{"result":{"1":{"title":"2026-27","october":119.91,"november":93.28,"december":91.73,"january":""},"5":{"title":"- Crude Oil Indian Basket as on 23.12.2026 is $90.00/bbl."}}}'
def get(url, **more):
    return (PPAC if 'ppac' in url else OIL if 'fred' in url else YIELDS if 'treasury' in url else ECB).encode()
def read(old=None, get=get, status=lambda: STATUS):
    found, errors = prices.read(get, status, SESSIONS, NOW, old or {})
    return {q['label']: q for q in found}, errors

class Prices(unittest.TestCase):
    def test_every_source(self):
        q, errors = read(); self.assertEqual((list(q), errors), (prices.LABELS, {}))
        self.assertEqual([(q[l]['value'], q[l]['time'], q[l]['pct']) for l in ('Brent crude', 'US 10-year', 'US dollar', 'Nifty 50', 'Bank Nifty')],
            [(93.05, '2026-12-22', 2.25), (5.04, '2026-12-24', .2), (92.8943, '2026-12-24', .19), (25280.4, '2026-12-24T15:40:00+05:30', -.96), (62977.1, '2026-12-24T15:30:00+05:30', -.02)])
        self.assertEqual(q['WTI crude']['days'], [['2026-12-21', 80.1]]); self.assertNotIn('pct', q['WTI crude'])
        self.assertEqual(q['Nifty 50']['days'], [['2026-12-23', 25526.0], ['2026-12-24', 25280.4]])
    def test_a_source_that_fails_keeps_its_earlier_price(self):
        old = {'US 10-year': dict(read()[0]['US 10-year'], seen='2026-12-25T09:00:00+05:30')}
        def broken(url, **more):
            if 'treasury' in url: raise OSError('timed out')
            return get(url)
        q, errors = read(old, broken)
        self.assertEqual((q['US 10-year']['seen'], list(errors)), ('2026-12-25T09:00:00+05:30', ['price: US Treasury'])); self.assertNotIn('US 5-year', q)
    def test_the_first_days_of_a_year(self):
        asked = []
        def text(url):
            asked.append(url)
            if '/2027/' in url: raise OSError('HTTP Error 404')
            return YIELDS
        q = prices.treasury(text, datetime.fromisoformat('2027-01-02T09:00:00+05:30'), STAMP, {})
        self.assertEqual((q[0]['value'], len(asked)), (5.04, 2)); self.assertIn('/2026/', asked[1])
        with self.assertRaises(OSError): prices.treasury(text, datetime.fromisoformat('2027-03-02T09:00:00+05:30'), STAMP, {})
    def test_indian_basket(self):
        q = read({prices.BASKET: dict(source='Petroleum Planning & Analysis Cell', days=[['2026-12-22', 92.5]])})[0][prices.BASKET]
        self.assertEqual((q['value'], q['time'], q['pct'], q['months']), (90.0, '2026-12-23', -2.7, [['November', 93.28], ['December', 91.73]]))
        q, errors = read(get=lambda url, **more: b'{"result":[]}' if 'ppac' in url else get(url)); self.assertEqual((prices.BASKET in q, list(errors)), (False, ['price: Indian basket']))
        asked = []; prices.basket(lambda url, data: asked.append(data) or PPAC, NOW.replace(month=2), STAMP, {}); self.assertIn('2025-2026', asked[0])
    def test_oil_is_read_every_six_hours(self):
        asked = []; q, _ = read(); old = {l: dict(q[l], seen='2026-12-26T12:00:00+05:30') for l in prices.OIL.values()}
        read(old, lambda url, **more: asked.append(url) or get(url)); self.assertFalse([u for u in asked if 'fred' in u])
        old['Brent crude']['seen'] = '2026-12-26T10:00:00+05:30'
        read(old, lambda url, **more: asked.append(url) or get(url)); self.assertTrue([u for u in asked if 'fred' in u])
    def test_days_build_up_from_one_source_only(self):
        q = read({'Bank Nifty': dict(source='NSE', days=[['2026-12-01', 60000.0]]), 'Euro': dict(source='Yahoo Finance', days=[['2026-12-01', 1.0]])})[0]
        self.assertEqual((q['Bank Nifty']['days'][0], len(q['Euro']['days'])), (['2026-12-01', 60000.0], 2))

class Barred(unittest.TestCase):
    def test_publishers_that_forbid_it(self):
        for u in ('https://www.thehindu.com/business/1', 'https://tradebrains.in/x', 'https://www.businesstoday.in/x', 'https://www.thehindubusinessline.com/x'): self.assertTrue(collect.BARRED.match(u), u)
        for u in ('https://www.ndtvprofit.com/tradebrains.in/', 'https://www.business-standard.com/x', 'https://notthehindu.com/x'): self.assertFalse(collect.BARRED.match(u), u)

if __name__ == '__main__': unittest.main()
