import unittest

from news_judge import Judge

T = "2026-12-30T10:00:00+05:30"


def story(title, source, **more):
    return dict(title=title, source=source, url=f"https://{source.lower()}.example/x", time=T) | more


class Sorting(unittest.TestCase):
    judge = Judge(topics={"Rates": ["repo rate"], "Firms": ["Titan"]}, trust={"high": ["BBC"], "low": ["Rumour"]}, ignore=["horoscope"])

    def sorts(self, *stories, checks=()):
        return [x["sort"] for x in self.judge.sort(list(stories), checks)]

    def test_trust(self):
        self.assertEqual(self.sorts(story("Repo rate unchanged", "BBC"), story("Repo rate may change", "Blog"), story("Repo rate gone", "Rumour")), ["published", "unsure", "fake"])

    def test_a_second_source_confirms_and_repeats_are_joined(self):
        a, b = self.judge.sort([story("Bank cuts repo rate by quarter point", "Blog"), story("Bank cuts repo rate by quarter point today", "BBC")])
        self.assertEqual((a["sort"], b["sort"], b["also"]), ("repeat", "published", [["Blog", "https://blog.example/x"]]))

    def test_warning_signs(self):
        self.assertEqual(self.sorts(story("Repo rate secret: share this before it is deleted!!", "Blog")), ["fake"])

    def test_fact_checker(self):
        x = story("Bank sets repo rate to zero percent", "BBC")
        self.judge.sort([x], [story("False claim: bank sets repo rate to zero percent", "Checker")])
        self.assertEqual((x["sort"], x["check"]), ("fake", "https://checker.example/x"))

    def test_topics(self):
        self.assertEqual(self.sorts(story("A titan of music", "BBC"), story("Titan opens shops", "BBC"), story("Repo rate horoscope", "BBC")), ["off_topic", "published", "off_topic"])
        self.assertEqual(Judge(trust={"high": ["BBC"]}).sort([story("Anything", "BBC")])[0]["sort"], "published")
        with self.assertRaises(ValueError): Judge(trust={"hihg": ["BBC"]})


if __name__ == "__main__":
    unittest.main()
