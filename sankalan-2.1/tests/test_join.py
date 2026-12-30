"""Run: python3 tests/test_join.py"""
import json, sys, tempfile, unittest
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'build'))
import collect, join

STAMP = '2026-12-26T16:30:00+05:30'
ET, NSE = 'https://economictimes.indiatimes.com/feed', 'https://www.nseindia.in/api'
def item(n, name='Economic Times', source=ET, **more):
    return dict(id=n, source=source, source_name=name, url=f'https://economictimes.indiatimes.com/{n}', title=f'Nifty slips on day {n}', summary='Banks fell.',
                published='2026-12-26T09:00:00+00:00', found='2026-12-26T10:59:00+00:00', status='published', choice=None) | more
def view(*items):
    return dict(items=list(items), last_refresh={'at': STAMP, 'sources': {ET: {'error': None}, NSE: {'error': 'timed out'}}},
                settings={'sources': [dict(id=ET, name='Economic Times', kind='news'), dict(id=NSE, name='NSE', kind='filings')]})
def story(**more):
    return dict(id='https://www.ecb.europa.eu/1', feed='ecb', page='foreign', source='European Central Bank', title='Euro area inflation rises', url='https://www.ecb.europa.eu/1', seen=STAMP, status='New',
                time='2026-12-26', countries=['Europe'], topics=[]) | more
def page(*items): return {'updated': STAMP, 'checks': [], 'items': list(items)}
def joined(news, *items):
    runs = [dict(new=0, updated=0, errors={}, message='NO NEW VERIFIED INFORMATION')]
    join.add_stories(news, runs, view(*items))
    return news['items'], runs[0]

class Join(unittest.TestCase):
    def test_a_story_that_only_sankalan_2_reads(self):
        items, run = joined(page(), item(1))
        self.assertEqual([(x['page'], x['source'], x['time'], x['seen'], x['sort']) for x in items], [('media', 'Economic Times', '2026-12-26T14:30:00+05:30', STAMP, 'published')])
        self.assertEqual((run['new'], run['message'], run['errors']), (1, '', {'NSE (second reader)': 'timed out'}))
    def test_found_in_an_earlier_run(self):
        items, run = joined(page(), item(1, found='2026-12-26T08:00:00+00:00'))
        self.assertEqual((items[0]['seen'], run['new'], run['message']), ('2026-12-26T13:30:00+05:30', 0, 'NO NEW VERIFIED INFORMATION'))
    def test_the_same_story_is_not_added_twice(self):
        both = story(id='https://economictimes.indiatimes.com/1', url='https://economictimes.indiatimes.com/1', source='Economic Times', page='media', title='Nifty slips on day 1')
        self.assertEqual(len(joined(page(both), item(1), item(2, title='NIFTY slips on day 1'))[0]), 1)
    def test_filings_old_news_and_other_subjects_stay_out(self):
        self.assertEqual(joined(page(), item(1, name='NSE', source=NSE), item(2, published='2026-12-10T09:00:00+00:00'), item(3, name='CNBC World', title='A singer returns', summary=''))[0], [])
    def test_a_summary_does_not_look_like_a_rewritten_story(self):
        x = story(); items, _ = joined(page(x), item(1, name='ECB', url=x['url'], title=x['title'], summary='Prices rose by 2%.'))
        self.assertEqual((items[0]['summary'], 'text' in items[0]), ('Prices rose by 2%.', False))
        _, new, updated = collect.merge(items, [{k: v for k, v in story().items() if k not in ('seen', 'status')}], ('title', 'text'))
        self.assertEqual((new, updated), ([], []))
    def test_dates_without_a_time(self):
        self.assertEqual([join.moment(t) for t in ('2026-12-26T00:00:00+00:00', '2026-12-25T18:30:00+00:00', '2026-12-26T04:00:00+00:00', None)], ['2026-12-26', '2026-12-26', '2026-12-26T09:30:00+05:30', None])
        self.assertEqual(join.moment(join.utc('2026-12-26')), '2026-12-26')
    def test_the_models_get_every_story_and_the_page_gets_their_results(self):
        news = page(story()); v = view(item(1), item(2, name='NSE', source=NSE, url='https://n.in/2')); joined(news, *v['items'])
        models, evidence = join.for_models(news, v, {'items': v['items'], 'last_refresh': {}})
        self.assertEqual([i['id'] for i in models['items']], ['https://economictimes.indiatimes.com/1', 'https://www.ecb.europa.eu/1', 2])
        self.assertEqual({i['source'] for i in models['items']}, {s['id'] for s in models['settings']['sources']})
        self.assertEqual(len(evidence['items']), 3)
        for i in models['items'][:1]: i.update(tarka='Matters.', tarkaVerdict='Matters', tarkaSize='about 50 NIFTY points')
        news['items'][1]['tarka'] = 'from an earlier run'
        self.assertEqual(join.add_checks(news['items'], models), 1)
        self.assertEqual([x.get('tarkaSize') for x in news['items']], ['about 50 NIFTY points', None]); self.assertNotIn('tarka', news['items'][1])

class Announcements(unittest.TestCase):
    def filing(self, symbol='GRASIM', time='2026-12-25T12:16:00+05:30', **more):
        return dict(id='1', nse=symbol, subject='Issue of Securities', text='The committee approved debentures of up to Rs. 1,380 crores.', url='https://nsearchives.nseindia.in/1.pdf', time=time, seen=time) | more
    def found(self, title, *filings):
        x = story(title=title, time='2026-12-26T15:16:00+05:30')
        return [a['company'] for a in join.announcements([x], filings).get(x['id'], [])]
    def test_the_company_in_the_headline(self):
        self.assertEqual(self.found('Grasim Industries plans to raise up to ₹1,380 crore', self.filing()), ['Grasim Industries Limited'])
        self.assertEqual(self.found('Tata Power plans to raise ₹1,380 crore', self.filing(), self.filing('TATATECH')), [])          # Tata alone is no company
        self.assertEqual(self.found('Gold prices rise', self.filing()), [])
        self.assertEqual(self.found('Adani Ports shares rise', self.filing('ADANIENT')), [])
        self.assertEqual(self.found('Reserve Bank of India (Digital Payments) Directions, 2026', self.filing('BANKINDIA')), [])
    def test_only_the_same_days(self):
        self.assertEqual(self.found('Grasim Industries plans to raise money', self.filing(time='2026-12-18T12:16:00+05:30')), [])
    def test_an_exchange_can_be_left_out(self):
        kept = join.ANNOUNCEMENTS
        try:
            join.ANNOUNCEMENTS = ('BSE',); self.assertEqual(self.found('Grasim Industries plans to raise money', self.filing()), [])
        finally: join.ANNOUNCEMENTS = kept
    def test_the_models_get_them(self):
        news = page(story(title='Grasim Industries plans to raise money', time='2026-12-26', sort='published'))
        models, _ = join.for_models(news, view(), {'items': []}, [self.filing()])
        self.assertEqual([a['exchange'] for a in models['items'][0]['announcements']], ['NSE'])

class Start(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory(); self.kept, collect.DATA = collect.DATA, Path(self.folder.name)
    def tearDown(self): collect.DATA = self.kept; self.folder.cleanup()
    def test_the_first_run_begins_with_the_other_page(self):
        get = lambda url: b'{"a":1}' if url.startswith('https://first/') else None
        self.assertEqual(join.start('https://own/', 'https://first/', get), 'https://first/'); self.assertEqual(len(list(collect.DATA.iterdir())), 5)
    def test_an_error_stops_the_run(self):
        def get(url): raise OSError('timed out')
        with self.assertRaises(OSError): join.start('https://own/', 'https://first/', get)
    def test_a_history_that_cannot_be_read_does_not_stop_the_news(self):
        def get(url):
            if 'story-history' in url: raise ValueError('the answer is too large')
            return b'{"a":1}'
        with mock.patch('builtins.print'): self.assertEqual(join.start('https://own/', '', get), 'https://own/')

if __name__ == '__main__': unittest.main()
