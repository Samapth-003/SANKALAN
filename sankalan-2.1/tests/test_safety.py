"""Run: python3 tests/test_safety.py. What a feed that was tampered with could send."""
import sys, unittest, urllib.request
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'build'))
import collect, join, prices
from judge import SET

FEED = ('bbc-asia', 'foreign', 'BBC', 'https://feeds.bbci.co.uk/news/world/asia/rss.xml', True)
def rss(*links, title='China cuts oil imports', head=''):
    return (head + '<rss><channel>' + ''.join(f'<item><title>{title}</title><link>{l}</link></item>' for l in links) + '</channel></rss>').encode()
def read(body, feed=FEED):
    with patch.object(collect, 'get', lambda *a, **k: body): return collect.read_feed(feed)

class Safety(unittest.TestCase):
    def test_only_links_to_the_publisher_named_beside_them(self):
        for url in ('https://www.bbc.co.uk/news/1', 'https://bbc.com/news/1'): self.assertTrue(collect.belongs(url, 'BBC'), url)
        for url in ('https://bbc.co.uk.evil.com/1', 'https://evilbbc.com/1', 'https://bbc.com@evil.com/', 'https://evil.com\\.bbc.com/', 'https://evil.com/?bbc.com', 'https://bbc.com:8443/', 'javascript:alert(1)//bbc.com',
                    'https://bbc.com/a b', 'https://bbс.com/', 'https://[bbc.com/', 'https:///bbc.com', ''): self.assertFalse(collect.belongs(url, 'BBC'), url)
    def test_strange_links_of_a_feed(self):
        _, items, error = read(rss('https://www.bbc.co.uk/news/1', 'https://evil.com/2')); self.assertEqual(([x['url'] for x in items], error), (['https://www.bbc.co.uk/news/1'], None))
        self.assertEqual(read(rss('https://evil.com/2'))[1:], ([], 'its links lead to another website'))
    def test_every_publisher_has_its_websites(self):
        named = {f[2] for f in collect.FEEDS + collect.CHECKERS} | {who for _, who, _ in join.SOURCES.values()} | {who for l in ('official', 'high', 'medium', 'low') for who in SET['trust'][l]}
        self.assertEqual(named - set(collect.HOMES), {'Zerodha Pulse'})          # it passes on other publishers, which are named by their address
    def test_a_story_of_the_second_reader(self):
        item = dict(source_name='CNBC World', title='China cuts oil imports', url='https://evil.com/1', found='2026-12-26T10:59:00+00:00')
        self.assertIsNone(join.extra(item, '2026-12-26T16:30:00+05:30')); self.assertTrue(join.extra(item | {'url': 'https://www.cnbc.com/1'}, '2026-12-26T16:30:00+05:30'))
    def test_an_empty_bse_feed_is_asked_for_again(self):
        full = b'<rss><item><scripcode>500001</scripcode><description>Order received from a customer</description><link>https://www.bseindia.com/a.pdf</link></item></rss>'
        for answers, count, error in (([b'<rss/>', full], 1, None), ([b'<rss/>'] * 3, 0, 'no announcements returned')):
            with patch.object(collect, 'get', side_effect=answers), patch.object(collect, 'load', return_value=[['500001', 'Alpha']]): _, items, wrong = collect.read_bse(0)
            self.assertEqual((len(items), wrong), (count, error))
    def test_entities_are_refused(self):
        self.assertIn('entities', read(rss('https://www.bbc.co.uk/1', title='&a;', head='<!DOCTYPE rss [<!ENTITY a "oil">]>'))[2])
    def test_characters_that_cannot_be_seen(self):
        self.assertEqual(collect.clean('Oil \u202eesir\u202c pr\u200bices\U000e0041\u00ad &#8238;up\x07'), 'Oil esir prices up')
        for word in ('क्‍ष', 'می‌خواهم'): self.assertEqual(collect.clean(word), word)      # joiners that these letters need
    def test_downloads(self):
        with self.assertRaises(ValueError): collect.get('file:///etc/passwd')
        with self.assertRaises(ValueError): collect.SecureRedirects().redirect_request(urllib.request.Request('https://a.com/'), None, 302, '', {}, 'http://169.254.169.254/')
    def test_prices_that_do_not_look_right(self):
        make = lambda *v: prices.make('oil', 'Brent crude', '$', {f'2026-12-{20 + i}': x for i, x in enumerate(v)}, 'EIA', '', '')
        self.assertEqual(make(90., 93.)['value'], 93.)
        for v in ((90., 930.), (90., 9.), (0.,), (-4.,), (float('inf'),)): self.assertRaises(ValueError, make, *v)
        self.assertEqual([prices.number(x) for x in ('nan', 'inf', None, '', '4.5')], [None, None, None, None, 4.5])
    def test_the_page_loads_scripts_from_this_site_alone(self):
        page = (ROOT / 'site/index.html').read_text(encoding='utf-8')
        self.assertIn("default-src 'none'; script-src 'self';", page); self.assertNotIn('<script>', page); self.assertLess(page.index('Content-Security-Policy'), page.index('<link'))
        owner = (ROOT / 'site/registrations.html').read_text(encoding='utf-8')
        self.assertIn("default-src 'none'; script-src 'self';", owner); self.assertNotIn('<script>', owner); self.assertIn('noindex', owner)
    def test_no_email_address_is_published(self):
        self.assertIn("'OWNER_EMAIL'", (ROOT / 'firebase/firestore.rules').read_text(encoding='utf-8'))
        for f in ('account.js', 'account-service.js', 'registrations.js', 'registrations.html', 'config.js'): self.assertNotRegex((ROOT / 'site' / f).read_text(encoding='utf-8'), r'[\w.]+@[\w-]+\.(com|in|org)', f)

if __name__ == '__main__': unittest.main()
