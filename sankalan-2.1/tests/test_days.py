"""Run: python3 tests/test_days.py"""
import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'build'))
from collect import session

HOLIDAYS = {'2026-12-25': 'Christmas', '2026-11-10': 'Diwali', '2026-09-14': 'Ganesh Chaturthi', '2026-10-20': 'Dussehra', '2026-10-21': 'Made up'}
def tab(time): return session({'time': time + ':00+05:30'}, HOLIDAYS)

class Days(unittest.TestCase):
    def test_holiday_and_weekend_share_the_last_closed_day(self):
        for t in ('2026-12-25T08:00', '2026-12-26T14:12', '2026-12-27T23:59'): self.assertEqual(tab(t), ('2026-12-27', 'closed'))
    def test_working_day_keeps_its_own_news(self):
        self.assertEqual(tab('2026-12-24T18:00'), ('2026-12-24', 'post'))
        self.assertEqual(tab('2026-12-28T00:00'), ('2026-12-28', 'pre'))
        self.assertEqual(tab('2026-12-28T09:15'), ('2026-12-28', 'live'))
        self.assertEqual(tab('2026-12-28T15:30'), ('2026-12-28', 'post'))
    def test_ordinary_weekend(self): self.assertEqual(tab('2026-12-19T10:00'), ('2026-12-20', 'closed'))
    def test_single_midweek_holiday(self): self.assertEqual(tab('2026-11-10T10:00'), ('2026-11-10', 'closed'))
    def test_two_midweek_holidays(self): self.assertEqual(tab('2026-10-20T10:00'), ('2026-10-21', 'closed'))
    def test_monday_holiday_after_a_weekend(self): self.assertEqual(tab('2026-09-12T10:00'), ('2026-09-14', 'closed'))

if __name__ == '__main__': unittest.main()
