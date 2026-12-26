import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import page
from india import rule
from reader import read


class Rules(unittest.TestCase):
    def label(self, expected, *titles, filing=False):
        for t in titles: self.assertEqual((rule(t, "", filing) or ("no rule",))[0], expected, t)

    def test_what_a_price_move_means_for_india(self):
        self.label("positive", "Oil prices fall over 3% as Trump rules out action", "Brent crude slips below $80", "Retail inflation eases to 3%", "RBI cuts repo rate by 25 bps", "Rupee rises 8 paise against US dollar")
        self.label("negative", "Crude oil jumps 5% on supply fears", "Rupee hits record low", "US bond yields rise", "Core inflation accelerated to a three-year high", "RBI hikes repo rate")
        self.label("neutral", "Gold prices rise as dollar retreats", "Copper falls in thin trade")

    def test_names_that_only_look_like_prices(self):
        self.label("no rule", "Oil India shares fall 3%", "Gold loan companies gain", "Refined soya oil futures fall", "Sensex slides as oil surges")

    def test_company_announcements(self):
        self.label("negative", "The company received an order from the Commissioner of State Tax with a penalty of Rs 4 lakh", "India Ratings revised the credit rating to IND AA- with a Negative Outlook", filing=True)
        self.label("positive", "The tax demand has been nullified", "The company secured a contract worth Rs 234 crore", "Crisil upgraded the long-term rating", filing=True)
        self.label("neutral", "Record date for the maturity of commercial paper", "Crisil has reaffirmed the credit rating", "Appointment of a company secretary", filing=True)


class Files(unittest.TestCase):
    def test_model(self):
        got = [r[0] for r in read([("Company reports 40% jump in net profit", "", False), ("Shares plunge 12% after weak results", "", False), ("Board to meet on Monday", "", False)])]
        self.assertEqual(got, ["positive", "negative", "neutral"])
        self.assertEqual(read([]), [])

    def test_page_files(self):
        with tempfile.TemporaryDirectory() as folder:
            news = {"updated": "x", "items": [{"id": 1, "title": "Oil prices fall 3%", "sort": "published"}, {"id": 2, "title": "Cricket", "sort": "off_topic", "tone": ["positive", "", "", 1]}]}
            for name, data in (("news", news), ("company", {"items": [{"id": 3, "text": "Rs 5 crore ₹ order"}]})):
                Path(folder, name + ".json").write_text(json.dumps(data), encoding="utf-8")
            sys.argv = ["page.py", "--data", folder]; page.main()
            got = json.loads(Path(folder, "news.json").read_text(encoding="utf-8"))
            self.assertEqual(got["updated"], "x"); self.assertEqual(got["items"][0]["tone"], ["positive", "Oil price", "Oil prices fall", 1.0]); self.assertNotIn("tone", got["items"][1])
            self.assertIn("tone", json.loads(Path(folder, "company.json").read_text(encoding="utf-8"))["items"][0])


if __name__ == "__main__":
    unittest.main()
