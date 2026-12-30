"""Run: python3 tests/test_health.py"""
import sys, unittest
from datetime import datetime, timedelta
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'build'))
import health

t = lambda s: datetime.fromisoformat(s + '+05:30')
def page(now, errors=lambda hours_ago: {}, **more):
    """A page on which everything works, updated every 15 minutes for two days."""
    runs = [dict(time=(now - timedelta(minutes=15 * n)).isoformat(), errors=errors(n / 4)) for n in range(200)]
    return dict(runs=runs, news={'items': [dict(sort='published', pramaan='x', tarka='y')] * 30}, market={'holidays': {'2026-12-25': 'Christmas', '2027-01-26': 'Republic Day'}},
                history={'sessions': {d: {'NIFTY': {'close': 1}} for d in ('2026-12-24', '2026-12-28', '2026-12-31', '2027-01-01')}}, week={'since': '2026-12-22'}, reports=[{'last': '2027-01-02'}]) | more
def look(now, data=None, sizes=None, settings=('2027-01-26', '2028-01-26')): return health.look(data or page(now), sizes or {}, now, settings)

class Health(unittest.TestCase):
    sunday = t('2027-01-03T09:00:00')
    def test_a_good_day_is_quiet(self): self.assertEqual(look(self.sunday), ([], []))
    def test_a_source_is_named_only_after_a_long_silence(self):
        self.assertEqual(look(self.sunday, page(self.sunday, lambda h: {'bs-markets': '403'} if h < 8 else {}))[0], [])
        self.assertEqual(look(self.sunday, page(self.sunday, lambda h: {} if h == 3 else {'bse': 'empty'}))[0], [])
        [text] = look(self.sunday, page(self.sunday, lambda h: {'bs-markets': 'HTTP Error 403'} if h < 20 else {}))[0]
        self.assertEqual(text, 'Business Standard, markets has not answered for 20 hours (HTTP Error 403).')
    def test_checks_that_are_missing(self):
        [text] = look(self.sunday, page(self.sunday, news={'items': [dict(sort='published', tarka='y')] * 30}))[0]; self.assertIn('PRAMAAN', text)
    def test_a_report_that_did_not_come(self):
        late = page(self.sunday, reports=[]); self.assertIn('27 December to 02 January 2027', look(self.sunday, late)[0][0])
        early = t('2027-01-03T02:00:00'); self.assertEqual(look(early, page(early, reports=[]))[0], [])
        before = t('2026-12-29T22:00:00'); self.assertEqual(look(before, page(before, reports=[], week={'since': '2026-12-01'}))[0], ['The weekly report for 20 December to 26 December 2026 was not written.'])
        self.assertEqual(look(before, page(before, reports=[], week={'since': '2026-12-22'}))[0], [])
    def test_an_old_page_a_missing_close_and_a_large_file(self):
        self.assertIn('last updated 5 hours ago', look(self.sunday + timedelta(hours=5), page(self.sunday))[0][0])
        self.assertIn('01 January 2027 is missing', look(self.sunday, page(self.sunday, history={'sessions': {}}))[0][0])
        self.assertIn('12 MB', look(self.sunday, sizes={'data/news.json': 12_000_000})[0][0])
        self.assertEqual(look(self.sunday, dict.fromkeys(health.FILES))[0], ['The page has no record of its updates.'])
    def test_without_the_nse_there_is_no_close_and_no_report(self):
        data = page(self.sunday, reports=[], history=None); data['market']['withoutNse'] = True; self.assertEqual(look(self.sunday, data)[0], [])
    def test_reminders(self):
        day = t('2027-12-15T09:00:00'); self.assertTrue(any('2028' in r for r in look(day, settings=())[1]))
        self.assertEqual(look(t('2027-01-07T09:00:00'))[1], []); self.assertIn('Ask Claude', look(t('2027-01-08T09:00:00'))[1][0])
    def test_every_feed_has_a_name(self):
        import collect; self.assertEqual({f[0] for f in collect.FEEDS + collect.CHECKERS} - set(health.NAMES), set())

if __name__ == '__main__': unittest.main()
