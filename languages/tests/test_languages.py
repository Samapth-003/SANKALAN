"""Run: python3 languages/tests/test_languages.py (needs no models)"""
import json, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import checks, filings, page, translate

class Checks(unittest.TestCase):
    def bad(self, en, out, lang='hi', names=(), common=()): return checks.problems(en, out, lang, names, common)
    def test_right(self):
        self.assertEqual(self.bad('Rupee gains 14 paise to 93.85 against US dollar', 'डॉलर के मुकाबले रुपया 14 पैसे मजबूत होकर 93.85 के स्तर पर'), [])
        self.assertEqual(self.bad('Bandhan Bank shares plunge over 2% after disclosure', 'వెల్లడి తర్వాత బంధన్ బ్యాంక్ షేర్లు 2 శాతానికి పైగా పడిపోయాయి', 'te', ['Bandhan Bank']), [])
    def test_numbers(self):
        self.assertIn('numbers', self.bad('Company wins ₹375 crore order', 'कंपनी को मिला 357 करोड़ का ऑर्डर'))
        self.assertIn('numbers', self.bad('Company wins ₹375 crore order', 'कंपनी को मिला 375 लाख का ऑर्डर'))
        self.assertIn('numbers', self.bad('Check 22 carat prices', 'चेक करें 22 हजार सोने के दाम'))
        self.assertEqual(checks.numbers('4 million shares'), checks.numbers('40 लाख शेयर'))
        self.assertEqual(checks.numbers('Rs 1.5 lakh crore'), checks.numbers('1.5 लाख करोड़'))
    def test_direction(self):
        self.assertIn('up or down', self.bad('India bonds buckle on last day', 'आखिरी दिन भारत के बॉन्ड में उछाल'))
        self.assertIn('up or down', self.bad('Silver falls today', 'నేడు వెండి పెరిగింది', 'te'))
    def test_not(self): self.assertIn('not', self.bad('No plan to merge public banks', 'सरकारी बैंकों के विलय की योजना'))
    def test_money(self): self.assertIn('money', self.bad('ONGC raises stake to $50,000', 'ओएनजीसी ने हिस्सेदारी बढ़ाकर 50,000 रुपये की'))
    def test_names(self):
        self.assertIn('name: Hindustan Copper', self.bad('Hindustan Copper plans mines', 'హిందూస్తాన్ రాగి గనుల ప్రణాళిక', 'te', ['Hindustan Copper']))
        self.assertIn('name: Cupid', self.bad('Cupid wins an order', 'कामदेव को मिला ऑर्डर', names=['Cupid']))
        for name, out in (('Infosys', 'इन्फोसिस को ऑर्डर'), ('HDFC Bank', 'హెచ్డిఎఫ్సి బ్యాంకుపై'), ('BHEL', 'బీహెచ్ఈఎల్ షేర్'), ('NDL Ventures', 'एनडीएल वेंचर्स'), ('TCS', 'TCS के शेयर')): self.assertTrue(checks.has_name(name, out), name)
    def test_index(self): self.assertIn('Nifty 500', self.bad('BEL among 38 Nifty 500 stocks', 'निफ्टी के 38 500 शेयरों में बीईएल'))
    def test_other_meaning(self):
        self.assertIn('wrong meaning', self.bad('US strikes on Cuba', 'क्यूबा पर अमेरिकी हड़ताल'))
        self.assertNotIn('wrong meaning', self.bad('Bank workers begin strike', 'बैंक कर्मचारियों की हड़ताल शुरू'))
    def test_all_languages(self):
        en = 'Silver falls 2% to Rs 5,000 crore'
        good = {'hi': 'चांदी 2 फीसदी गिरकर 5,000 करोड़ रुपये', 'te': 'వెండి 2 శాతం తగ్గి 5,000 కోట్ల రూపాయలు', 'ml': 'വെള്ളി 2 ശതമാനം ഇടിഞ്ഞ് 5,000 കോടി രൂപ', 'kn': 'ಬೆಳ್ಳಿ ಶೇ 2ರಷ್ಟು ಕುಸಿದು 5,000 ಕೋಟಿ ರೂಪಾಯಿ', 'ta': 'வெள்ளி 2 சதவீதம் சரிந்து 5,000 கோடி ரூபாய்', 'mr': 'चांदी 2 टक्क्यांनी घसरून 5,000 कोटी रुपये'}
        rose = {'hi': ('गिरकर', 'बढ़कर'), 'te': ('తగ్గి', 'పెరిగి'), 'ml': ('ഇടിഞ്ഞ്', 'ഉയർന്ന്'), 'kn': ('ಕುಸಿದು', 'ಏರಿಕೆ'), 'ta': ('சரிந்து', 'உயர்ந்து'), 'mr': ('घसरून', 'वाढून')}
        self.assertLessEqual(set(translate.LANG), set(good))
        for l, out in good.items():
            self.assertEqual(self.bad(en, out, l), [], l); self.assertIn('up or down', self.bad(en, out.replace(*rose[l]), l), l); self.assertIn('numbers', self.bad(en, out.replace('5,000', '500'), l), l)
        for l, name in (('ml', 'ഇൻഫോസിസ്'), ('kn', 'ಇನ್ಫೋಸಿಸ್'), ('ta', 'இன்ஃபோசிஸ்'), ('mr', 'इन्फोसिस')): self.assertTrue(checks.has_name('Infosys', name), l); self.assertFalse(checks.has_name('Wipro', name), l)
        self.assertIn('money', self.bad('Adani Group wins', 'அதானி குழுமம் 5 டாலர்', 'ta')); self.assertNotIn('money', self.bad('Adani Group land', 'അദാനി ഗ്രൂപ്പ്', 'ml'))
    def test_left_in_english(self): self.assertIn('left in English', self.bad('Gold rate today: Check prices', 'Gold Rate Today: चेक करें दाम', common={'rate', 'today'}))

class Page(unittest.TestCase):
    class Fake:
        def headlines(self, titles, lang, find, common): return [dict(text=lang + ' ' + t, sure=.95 if 'good' in t else .5) for t in titles]
    def test_once_and_again_when_changed(self):
        rows = [dict(title=t, sort=s) for t, s in (('good', 'published'), ('doubtful', 'unsure'), ('good, hidden', 'off_topic'))]
        page.add(rows, self.Fake(), None, None, 10, 1)
        self.assertEqual(rows[0]['tr'], {'of': 'good', 'v': page.RULES, **{l: l + ' good' for l in ('hi', 'te', 'mr')}}); self.assertEqual(rows[1]['tr']['hi'], ''); self.assertNotIn('tr', rows[2])
        self.assertEqual(page.waiting(rows, ('hi', 'te')), [])
        rows[0]['title'] = 'good, changed'; self.assertEqual(page.waiting(rows, ('hi', 'te')), [rows[0]])
    def test_plain_words(self):
        self.assertEqual(translate.plain('Kaynes tanks 10% on 4 mn shares', [], set()), 'Kaynes falls 10% on 4 million shares')
        self.assertIn('attacks', translate.plain('Houthi strikes on Saudi oil', [], set())); self.assertIn('strike', translate.plain('Bank unions begin strike', [], set()))

    def test_again_when_the_rules_change(self):
        rows = [dict(title='good', sort='published', tr={'of': 'good', 'hi': 'old', 'te': '', 'ml': '', 'kn': '', 'ta': '', 'mr': ''})]
        self.assertEqual(page.waiting(rows, translate.LANG), rows); self.assertEqual(rows[0]['tr']['hi'], 'old')            # shown until the new one is there
        page.add(rows, self.Fake(), None, None, 10, 1); self.assertEqual(rows[0]['tr']['hi'], 'hi good'); self.assertEqual(page.waiting(rows, translate.LANG), [])
    def test_names_the_exchange_writes_in_capitals(self):
        find = page.finder_of_names([['ETERNAL', 'ETERNAL LIMITED']], set())
        self.assertEqual(find('Eternal receives GST demand'), ['Eternal']); self.assertIn('name: Eternal', checks.problems('Eternal receives GST demand', 'शाश्वत को जीएसटी मांग', 'hi', ['Eternal']))
    def test_live_mistakes(self):
        for a, b in (("Chang moves SAT against Sebi's ₹20 lakh penalty", 'Chang appeals to the tribunal SAT against the ₹20 lakh penalty imposed by Sebi'), ('S&P 500 eyes longest losing streak', 'S&P 500 is about to record longest losing streak'),
                     ('Rupee seen at 96.50 by Dec 2027', 'Rupee expected at 96.50 by Dec 2027'), ("Trump won't veto curbs", 'Trump will not reject curbs'), ('Tata Power eyes 3,800 MW', 'Tata Power aims for 3,800 MW')): self.assertEqual(translate.plain(a, [], set()), b)
        self.assertIn('wrong meaning', checks.problems('Houthis deploy mines in Red Sea', 'हाउती ने लाल सागर में खदानें तैनात कीं', 'hi')); self.assertNotIn('wrong meaning', checks.problems('Hindustan Copper plans mines', 'हिंदुस्तान कॉपर की खदानें', 'hi'))

class Filings(unittest.TestCase):
    def test_sentences(self):
        self.assertEqual(filings.sentences('Paid to Mr. A. Rao. Rs. 5 was paid. Interest of Rs.'), ['Paid to Mr. A. Rao.', 'Rs. 5 was paid.', 'Interest of Rs.'])
        self.assertEqual(len(filings.sentences('Shares of Re. 1 each. See Ref. 5.')), 2)
        self.assertTrue(filings.alone('Interest of Rs.')); self.assertTrue(filings.alone('Mr.')); self.assertTrue(filings.alone('The Board approved the appointment of Mr. V.')); self.assertFalse(filings.alone('Rs. 5 was paid.'))
    def test_plain(self):
        self.assertEqual(filings.plain('Paid on 30.12.2026 at an exercise price of INR 10/-'), 'Paid on 30 December 2026 at an fixed purchase price of Rs. 10')
        for number in ('Letter number 15/1/2025-Vig', 'Order No. 15/1/2025', 'Form 7/12/2026/4'): self.assertEqual(filings.plain(number), number)
    def test_ratings(self):
        en = 'India Ratings assigned an IND BBB/Stable rating'
        self.assertIn('rating', checks.problems(en, 'इंडिया रेटिंग्स ने आईएनडीबीबी/स्थिर रेटिंग दी', 'hi')); self.assertNotIn('rating', checks.problems(en, 'इंडिया रेटिंग्स ने आईएनडी बीबीबी/स्थिर रेटिंग दी', 'hi'))
        self.assertIn('rating', checks.problems('Crisil rating is A1+', 'क्रिसिल रेटिंग ए1 है', 'hi')); self.assertNotIn('rating', checks.problems('Crisil rating is A1+', 'క్రిసిల్ రేటింగ్ ఏ1 ప్లస్', 'te'))
    def test_mark(self): self.assertEqual(filings.mark('Rs. 5 – ₹'), 3816711566)
    def test_mixed(self):
        class Fake:
            def headlines(self, texts, lang, find, common): return [dict(text=lang + ':' + t, sure=.2 if 'bad' in t else .99) for t in texts]
        with tempfile.TemporaryDirectory() as d:
            d = Path(d); rows = [dict(id='1', nse='SMALL', seen='2', text='One is good. Two is bad.'), dict(id='2', nse='BIG', seen='1', text='All bad.'), dict(id='3', nse='BIG', seen='1', text='Three is good.')]
            who = [['SMALL', '', 'S', ''], ['BIG', '', 'L', 'NS']]; self.assertEqual([x['id'] for x in page.order(rows, who)], ['2', '3', '1'])
            run = lambda t, end: (page.announce(rows, d, who, t, None, None, end, ('hi',)), json.loads((d / 'company-hi.json').read_text('utf-8'))['items'])[1]
            self.assertEqual(run(Fake(), 0), {})                                              # no time left: everything waits
            got = run(Fake(), 1e12); self.assertEqual({k: v[1] for k, v in got.items()}, {'1': 'hi:One is good. Two is bad.', '2': '', '3': 'hi:Three is good.'})
            self.assertEqual(run(None, 0), got); rows[0]['text'] = 'One is better.'; del rows[2]; self.assertEqual(set(run(None, 0)), {'2'})     # kept, but not for another text or a deleted item

if __name__ == '__main__': unittest.main()
