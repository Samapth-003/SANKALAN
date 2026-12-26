import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import page
from india import rule
import reader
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

    def test_company_headlines(self):
        self.label("positive", "Alpha bags fresh orders worth Rs 900 crore", "Beta Defence bags Rs 750 crore order to build ships")
        self.label("negative", "Alpha Bank faces Rs 17 crore GST demand", "Beta Bank halts transfers after cyber scare", "Why are tensions high between A and B?")
        self.label("no rule", "Court sets aside GST demand on Alpha", "Cyberattack fears spark a rally in paper stocks")

    def test_who_gave_the_order(self):
        self.label("positive", "The company received a Letter of Award from a developer. The order value is Rs 321 crore excluding GST", "The company received a letter revoking the termination of the contract",
                   "The High Court has stayed proceedings regarding a proposed penalty under the Income-tax Act", filing=True)
        self.label("neutral", "The company received an order from the National Company Law Tribunal approving the Resolution Plan", "Clarification on rumours circulating on social media about a raid. The posts are false",
                   "The agency has resolved the Rating Watch with Negative Implications and affirmed the ratings", "Alpha Limited- Announcement under Regulation 30 of SEBI (LODR)", filing=True)
        self.label("no rule", "The company received an order from the Regional Director, Ministry of Corporate Affairs", filing=True)
        self.label("negative", "The rating was reaffirmed with a Negative outlook and removed from Rating Watch with Developing Implications", filing=True)


class Files(unittest.TestCase):
    def test_model(self):
        got = [r[0] for r in read([("Company reports 40% jump in net profit", "", False), ("Shares plunge 12% after weak results", "", False), ("Board to meet on Monday", "", False)])]
        self.assertEqual(got, ["positive", "negative", "neutral"])
        self.assertEqual(read([]), [])

    def test_not_sure(self):
        items = [("Shares plunge 12% after weak results", "", False), ("Oil prices fall 3%", "", False)]
        before = reader.SURE
        try:
            reader.SURE = 1.01                                 # no answer of the model is sure enough, but a rule still counts
            self.assertEqual([r[0] for r in read(items)], ["unsure", "positive"])
        finally: reader.SURE = before
        self.assertEqual([r[0] for r in read(items)], ["negative", "positive"])

    def test_other_stories_do_not_change_an_answer(self):
        titles = ["Higher growth may give states fiscal room", "Firms face a funding need of Rs 1.4 trillion; debt may rise", "Alpha calls the claims false and says revival efforts are on", "Board to meet on Monday", "Shares plunge 12% after weak results " * 6]
        items = [(t, "", False) for t in titles]
        self.assertEqual(read(items), [read([i])[0] for i in items]); self.assertEqual(read(items[::-1])[::-1], read(items))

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
