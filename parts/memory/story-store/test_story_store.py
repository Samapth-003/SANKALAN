import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from story_store import Store

at = datetime.fromisoformat


class Stories(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(); self.addCleanup(folder.cleanup); self.path = Path(folder.name) / "s.json"

    def store(self): return Store(self.path, days=3, zone="Asia/Kolkata")

    def test_new_updated_and_kept(self):
        monday = at("2026-12-28T10:00:00+05:30")
        self.assertEqual(len(self.store().add([dict(url="a", title="One", time="2026-12-28T09:00:00+05:30")], monday)[0]), 1)
        self.assertEqual(self.store().add([dict(url="a", title="One")], monday), ([], []))
        new, updated = self.store().add([dict(url="a", title="Two")], monday)
        self.assertEqual((new, updated[0]["title"], self.store().items[0]["title"]), ([], "Two", "Two"))

    def test_mondays_story_goes_when_thursday_begins(self):
        self.store().add([dict(url="a", title="One")], at("2026-12-28T23:00:00+05:30"))
        self.store().add([], at("2026-12-30T23:59:00+05:30")); self.assertEqual(len(self.store().items), 1)
        self.store().add([], at("2026-12-31T00:00:00+05:30")); self.assertEqual(self.store().items, [])
        self.assertEqual(self.store().add([dict(url="a", title="One")], at("2026-12-31T01:00:00+05:30")), ([], []))

    def test_old_stories_are_not_added(self):
        self.assertEqual(self.store().add([dict(url="a", title="One", time="2026-12-01")], at("2026-12-28T10:00:00+05:30")), ([], []))

    def test_a_damaged_file_is_not_replaced(self):
        self.path.write_text("{")
        with self.assertRaises(ValueError): self.store()


if __name__ == "__main__":
    unittest.main()
