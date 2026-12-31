"""Run: python3 tests/test_judge.py"""
import sys, unittest
from datetime import datetime, timedelta
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'build'))
from judge import judge

NOW = datetime.fromisoformat('2026-12-24T12:00:00+05:30')
def story(source, title, text='', **more): return dict(id=source + title, source=source, title=title, text=text, url='https://x.in', time=NOW.isoformat(), seen=NOW.isoformat(), **more)
def sort(*items, checks=()): return judge(list(items), list(checks), NOW, lambda x: datetime.fromisoformat(x.get('time') or x['seen']))

class Judge(unittest.TestCase):
    def test_published(self): self.assertEqual(sort(story('Mint', 'Nifty slips as crude jumps'))[0]['sort'], 'published')
    def test_other_subject(self): self.assertEqual(sort(story('Mint', 'Ten films to watch this weekend'))[0]['sort'], 'off_topic')
    def test_ignored(self): self.assertEqual(sort(story('SEBI', 'SEBI Completion Order for Recovery Certificate No. 4'))[0]['sort'], 'off_topic')
    def test_sebi_rules_and_orders(self):
        def notice(section, title): return sort(story('SEBI', title) | dict(url=f'https://www.sebi.gov.in/{section}/dec-2026/x_1.html'))[0]
        name = 'Securities and Exchange Board of India '
        for section, t in (('legal/regulations', name + '(Listing Obligations and Disclosure Requirements) (Fourth Amendment) Regulations, 2026'), ('legal/regulations', name + '(Mutual Funds) (Amendment) Regulations, 2026'),
                           ('legal/circulars', 'Framework for deployment of funds by Clearing Corporations'), ('legal/master-circulars', 'Master Circular for Stock Brokers'),
                           ('enforcement/orders', 'Settlement Order in the matter of Axis Bank'), ('media-and-notifications/press-releases', 'SEBI Board Meeting')):
            x = notice(section, t); self.assertEqual(x['sort'], 'published', t)
            if section.startswith('legal'): self.assertIn('Rules and policy', x['on'], t)
        for section, t in (('legal/regulations', name + '(Mutual Funds) Regulations, 1996 [Last amended on December 29, 2026]'), ('legal/regulations', name + "(Employees' Service) (Third Amendment) Regulations, 2026"),
                           ('legal/regulations', name + '(Employees’ Service) (Third Amendment) Regulations, 2026'), ('enforcement/orders', 'Order in Respect of Wealth Factor Proprietor Mr. Snehil Sharma'),
                           ('enforcement/orders', 'Adjudication Order in the matter of Dealing in Illiquid Stock Options at BSE'), ('enforcement/recovery-proceedings', 'Completion of Recovery Certificate No. RC9331 of 2026')):
            x = notice(section, t); self.assertEqual((x['sort'], x['why']), ('off_topic', ['A routine notice from SEBI']), t)
    def test_needs_a_second_source(self):
        self.assertEqual(sort(story('Trade Brains', 'RBI holds repo rate at 6% in December review'))[0]['sort'], 'unsure')
        a, b = sort(story('Trade Brains', 'RBI holds repo rate at 6% in December review'), story('Mint', 'RBI holds repo rate steady at 6% in December'))
        self.assertEqual((a['sort'], b['sort'], b['also'][0][0]), ('repeat', 'published', 'Trade Brains'))
    def test_fact_checker(self):
        c = dict(source='Alt News', title='No, RBI has not banned 500 rupee notes; viral claim is false', url='https://c.in')
        x = sort(story('Mint', 'RBI bans 500 rupee notes from January'), checks=[c])[0]
        self.assertEqual((x['sort'], x['check']), ('fake', 'https://c.in')); self.assertIn('Alt News disputes a similar claim', x['why'])
    def test_warning_signs(self):
        x = sort(story('Trade Brains', 'SHOCKING!! Nifty secret they hide, share before deleted'))[0]
        self.assertEqual(x['sort'], 'fake'); self.assertGreaterEqual(len(x['why']), 4)
    def test_names_need_their_capitals(self): self.assertEqual(sort(story('Mint', 'A titan of the stage returns'))[0]['sort'], 'off_topic')
    def test_company_news(self):
        for t in ('Jubilant Ingrevia up 13% on personal care deal', 'BEL bags fresh orders worth ₹1,035 crore', 'Mankind Pharma Q3 Results: Date, Time, Dividend News', 'Paytm, Pine Labs fall up to 5% as fee rollout is deferred'):
            self.assertEqual(sort(story('Mint', t))[0]['sort'], 'published', t)
    def test_a_company_name_alone_is_not_news(self): self.assertEqual(sort(story('Mint', 'Bank of Maharashtra contributes to drought relief fund'))[0]['sort'], 'off_topic')
    def test_stock_tips_are_left_out(self):
        for t in ('3 alcohol stocks to buy before 2027', 'Top stock picks for 2027: HDFC Bank, Adani Ports', 'Carlsberg India shares can brew up to 41% returns amid \'Buy\' calls', 'HDFC Bank shares fall 1%. Should you buy, sell or hold?', 'Buy Infosys; target of Rs 1650: ICICI Direct', 'REC stock falls 30% from its high, time to buy?'):
            x = sort(story('Mint', t))[0]; self.assertEqual((x['sort'], x.get('tip')), ('off_topic', True), t)
        for t in ('Alpha among 4 stocks flashing RSI Trending Up signal', 'Alpha among 3 stocks closed crossing above VWAP. Do you own any?', 'Positive Breakout: These 4 stocks closed above their 200-DMAs', 'HPCL stock flags \'Golden Crossover\'; here is what charts say', 'BSE, M&M: an analyst bullish on 2 stocks'):
            x = sort(story('Mint', t))[0]; self.assertEqual((x['sort'], x.get('tip')), ('off_topic', True), t)
    def test_names_with_capital_small_words(self):
        for t in ('Bank Of Maharashtra Cyberattack: Police Freeze Rs 20 Crore', 'Bank Of Baroda Raises Deposit Rates'): self.assertEqual(sort(story('NDTV Profit', t))[0]['sort'], 'published', t)
    def test_words_with_another_meaning(self):
        for t in ('Alleged war criminal to be extradited', 'Interpol issues Silver Notice against a man'): self.assertEqual(sort(story('BBC', t))[0]['sort'], 'off_topic', t)
    def test_one_website_two_addresses(self):
        def pair(who, title, days=0):
            b = story(who, title); b['id'] += '2'; b['time'] = (NOW - timedelta(days=days)).isoformat(); return sorted(x['sort'] for x in sort(story(who, title), b))
        self.assertEqual(pair('BBC', 'Ukraine war: truce ends'), ['published', 'repeat'])
        self.assertEqual(pair('BBC', 'Ukraine war: truce ends', 4), ['published', 'published'])
        self.assertEqual(pair('Reserve Bank of India', 'Auction of Government Stock'), ['published', 'published'])
    def test_news_that_is_not_a_tip(self):
        for t in ('TCS board recommends final dividend of Rs 30 a share', 'Reliance Industries to buy 26% stake in Nauyaan', 'Infosys share buyback opens on Monday'):
            self.assertEqual(sort(story('Mint', t))[0]['sort'], 'published', t)
        self.assertEqual(sort(story('SEBI', 'SEBI warns investors about stocks to buy lists on social media'))[0]['sort'], 'published')
    def test_old_news_does_not_confirm(self):
        old = story('Mint', 'RBI holds repo rate steady at 6% in December'); old['time'] = (NOW - timedelta(days=9)).isoformat()
        self.assertEqual(sort(story('Trade Brains', 'RBI holds repo rate at 6% in December review'), old)[0]['sort'], 'unsure')

if __name__ == '__main__': unittest.main()
