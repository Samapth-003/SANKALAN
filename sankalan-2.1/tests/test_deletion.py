"""Run: python3 tests/test_deletion.py"""
import sys, unittest
from datetime import datetime
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'build'))
import collect

t = lambda s: datetime.fromisoformat(s + '+05:30')
def item(time, seen=None): return dict(id=time, time=time + ':00+05:30', seen=(seen or time) + ':00+05:30')
def end(x, holidays=()): return collect.expires(x, holidays).isoformat()[:16]

class Deletion(unittest.TestCase):
    def test_monday_goes_when_thursday_begins(self):
        for time, gone in (('2026-12-28T00:00', '2026-12-31'), ('2026-12-28T23:59', '2026-12-31'), ('2026-12-29T10:00', '2027-01-01'), ('2026-12-30T10:00', '2027-01-02'), ('2026-12-31T10:00', '2027-01-03')): self.assertEqual(end(item(time)), gone + 'T00:00')
    def test_exact_moment(self):
        x = item('2026-12-28T18:00'); self.assertEqual(len(collect.forget({}, [x], t('2026-12-30T23:59:59'), {})), 1); self.assertEqual(collect.forget({}, [x], t('2026-12-31T00:00:00'), {}), [])
    def test_an_undated_item_does_not_come_back(self):
        x, news = dict(id='pib', seen='2026-12-28T10:00:00+05:30'), {}; self.assertEqual(collect.forget(news, [x], t('2026-12-31T00:05:00'), {}), []); self.assertEqual(news['gone'], {'pib': '2026-12-31'})
        collect.forget(news, [], t('2027-02-05T00:05:00'), {}); self.assertEqual(news['gone'], {})
    def test_strict_rule(self):
        with mock.patch.object(collect, 'KEEP_FOR_OPENING', False): self.assertEqual(end(item('2027-01-01T18:00')), '2027-01-04T00:00')
    def test_wait_for_the_next_session(self):
        self.assertEqual(end(item('2027-01-01T18:00')), '2027-01-04T15:30'); self.assertEqual(end(item('2027-01-01T11:00')), '2027-01-04T00:00'); self.assertEqual(end(item('2026-12-24T18:00'), {'2026-12-25': 'Christmas'}), '2026-12-28T15:30')

if __name__ == '__main__': unittest.main()
