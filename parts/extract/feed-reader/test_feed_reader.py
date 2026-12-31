import unittest
from datetime import timedelta, timezone

from feed_reader import clean, fetch, parse, when

RSS = b"""<?xml version="1.0" encoding="ISO-8859-1"?><rss version="2.0"><channel><title>T</title>
<item><title>Repo rate &lt;b&gt;cut&lt;/b&gt; \xa3</title><link>/a</link><description>Text</description><pubDate>Thu, 31 Dec 2026 10:00:00 +0530</pubDate></item>
<item><title>Script</title><link>javascript:alert(1)</link></item></channel></rss>"""
ATOM = b"""<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>One</title><link rel="self" href="https://x.example/self"/>
<link href="https://x.example/1"/><summary>One</summary><updated>2026-12-31T04:30:00Z</updated></entry></feed>"""


class Feeds(unittest.TestCase):
    def test_rss(self):
        self.assertEqual(parse(RSS, "https://x.example/feed"), [dict(title="Repo rate cut £", url="https://x.example/a", text="Text", time="2026-12-31T10:00:00+05:30")])

    def test_atom(self):
        self.assertEqual(parse(ATOM), [dict(title="One", url="https://x.example/1", text="", time="2026-12-31T04:30:00+00:00")])

    def test_unsafe(self):
        with self.assertRaises(ValueError): parse(b'<!DOCTYPE x [<!ENTITY a "b">]><rss/>')
        with self.assertRaises(ValueError): fetch("http://x.example")

    def test_words(self):
        self.assertEqual(clean("fa\u200bke &amp;amp; <i>true</i>"), "fake & true")
        self.assertEqual(clean("First one. " + "word " * 5, 20), "First one.")
        self.assertIsNone(when("soon"))
        self.assertEqual(when("31-Dec-2026 09:00:00", timezone(timedelta(hours=5, minutes=30))).isoformat(), "2026-12-31T09:00:00+05:30")


if __name__ == "__main__":
    unittest.main()
