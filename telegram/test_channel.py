"""Run: python3 -m unittest   (in this folder). Nothing is sent: a stand-in answers instead of Telegram."""
import contextlib, io, json, threading, unittest, urllib.error
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import patch
import channel as c

NOW = datetime(2026, 12, 31, 14, 0, tzinfo=c.IST)
TARKA = 'Matters. If the report is true: Tariffs change exports. Such news typically adds a move of about 56 NIFTY points, up or down. This is about the size of a move.'
def story(n=1, **more):
    return dict(id=f'https://bs.com/{n}', url=f'https://bs.com/{n}', title=f'Tariff {n}', source='Business Standard', page='media', sort='published', tarkaVerdict='Matters', tarka=TARKA,
                pramaan='Partially Verified. Supported by NDTV Profit.', time='2026-12-31T10:46:56+05:30', seen='2026-12-31T11:04:00+05:30') | more
def box(*stories, welcome=False): return {'welcome': welcome, 'stories': c.pick(stories, NOW)}

class Telegram:
    """Notes what it is asked, and refuses what is named."""
    def __init__(self, refuse=(), pinned=False): self.calls, self.refuse, self.pinned = [], refuse, pinned
    def __call__(self, token, method, **fields):
        self.calls.append((method, fields))
        if any(r in method + fields.get('text', '') for r in self.refuse): raise c.Refused('400 Bad Request')
        return {'message_id': 7} | ({'pinned_message': {'message_id': 7}} if self.pinned else {})
    def methods(self): return [m for m, _ in self.calls]
def send(b, t, now=NOW):
    with contextlib.redirect_stdout(io.StringIO()): return c.send(b, 'T', '@x', now, t, lambda s: None)

class Choice(unittest.TestCase):
    def test_only_confirmed_enough_stories_that_matter(self):
        for more in (dict(sort='unsure'), dict(sort='repeat'), dict(tarkaVerdict='Watch'), dict(tarkaVerdict=None), dict(pramaan='Conflicting Evidence. Supported by X.'), dict(pramaan='Contradicted.'), dict(pramaan='Outdated. Supported by X.'),
                     dict(pramaan='Unverified. X may say otherwise.'), dict(pramaan='Not checked. This headline is a prediction, not a statement of fact.'), dict(time='2026-12-30T10:00:00+05:30'), dict(url='javascript:1')):
            self.assertEqual(c.pick([story(**more)], NOW), [], more)
        self.assertEqual(len(c.pick([story()], NOW)), 1)
    def test_what_is_said_about_other_sources(self):
        for text, said in (('Verified. Supported by Economic Times, Investing.com.', 'Also reported by Economic Times, Investing.com.'), ("Verified. Supported by India's News.Net. More.", "Also reported by India's News.Net."),
                           ('Unverified. No other website on the list confirms or contradicts this headline.', 'Not confirmed by another source yet.')): self.assertEqual(c.support(story(pramaan=text)), said)
        self.assertEqual(c.support(story(pramaan=None, page='government')), 'From the official source.')
    def test_no_points_in_the_reason(self):
        self.assertEqual(c.reason(TARKA), 'Tariffs change exports.')
        self.assertEqual(c.reason('Matters. HDFCBANK is 18.9% of Bank Nifty. After news like this, its own move typically shifts Bank Nifty by about 97 points.'), '')
        self.assertEqual(c.reason('Matters. A new wording about 40 points.'), '')
    def test_tarka_still_writes_what_reason_reads(self):
        text = (c.Path(__file__).parent.parent / 'tarka/tarka/judge.py').read_text(encoding='utf-8')
        for words in (' Such news typically', 'If the report is true: '): self.assertIn(words, text)
    def test_message(self):
        [s] = c.pick([story(title='A < B & "C"')], NOW)
        self.assertTrue(c.message(s).startswith('<b><a href="https://bs.com/1">A &lt; B &amp; &quot;C&quot;</a></b>\nBusiness Standard, 31 Dec, 10:46 AM\nAlso reported by NDTV Profit.\n\n<b>Why it may matter:</b> Tariffs change exports.\n'))
        [s] = c.pick([story(time='2026-12-31')], NOW); self.assertIn('\nBusiness Standard\n', c.message(s))

class Plan(unittest.TestCase):
    def test_first_time_sends_only_the_welcome(self):
        ledger, b = c.plan(c.pick([story()], NOW), None, NOW); self.assertEqual(b, {'welcome': True, 'stories': []})
        self.assertEqual(c.plan(c.pick([story()], NOW), ledger, NOW)[1], {'welcome': False, 'stories': []})
    def test_each_story_once_and_five_at_a_time(self):
        stories, ledger, seen = c.pick([story(n, title=f'Event{n} place{n} person{n} thing{n}') for n in range(12)], NOW), {'welcome': True, 'sent': {}}, []
        for size in (5, 5, 2, 0):
            ledger, b = c.plan(stories, ledger, NOW); self.assertEqual(len(b['stories']), size); seen += [s['id'] for s in b['stories']]
        self.assertEqual(len(set(seen)), 12)
    def test_one_event_once_a_day(self):
        a, b = 'RBI raises WMA limit for states and UTs to ₹67,839 crore from ₹61,008 crore', "RBI raises states' WMA limit by 11.2% to ₹67,839 crore from January 1, 2027"
        one, two, other = (c.pick([story(n, title=t)], NOW) for n, t in ((1, a), (2, b), (3, 'Fiscal deficit stands at ₹10.71 trn in April-November')))
        ledger, got = c.plan(one, {'welcome': True, 'sent': {}}, NOW); self.assertEqual(got['stories'], one)      # a ledger from before titles were kept
        ledger, got = c.plan(two + other, ledger, NOW); self.assertEqual(got['stories'], other)
        self.assertEqual(c.plan(two, ledger, NOW)[1]['stories'], [])
        ledger['sent'].pop(two[0]['id']); self.assertEqual(c.plan(two, ledger, NOW + timedelta(hours=25))[1]['stories'], two)
        self.assertEqual(c.plan(one + two, {'welcome': True, 'sent': {}}, NOW)[1]['stories'], one)
    def test_old_notes_are_forgotten(self): self.assertEqual(c.plan([], {'welcome': True, 'sent': {'a': (NOW - timedelta(days=11)).isoformat()}}, NOW)[0]['sent'], {})

class Send(unittest.TestCase):
    def test_welcome_is_sent_and_pinned_once(self):
        t = Telegram(); send(box(welcome=True), t); self.assertEqual(t.methods(), ['getChat', 'sendMessage', 'pinChatMessage'])
        t = Telegram(pinned=True); send(box(welcome=True), t); self.assertEqual(t.methods(), ['getChat'])
        self.assertFalse(send(box(welcome=True), Telegram(refuse=['pin']))['welcome']); self.assertTrue(send(box(welcome=True), Telegram(refuse=['getChat']))['welcome'])
    def test_a_refused_story_is_left_and_the_others_go(self):
        t = Telegram(refuse=['Tariff 1']); self.assertEqual([s['title'] for s in send(box(story(1), story(2)), t)['stories']], ['Tariff 1']); self.assertEqual(len(t.calls), 2)
    def test_quiet_at_night(self):
        for hour, quiet in ((6, True), (7, False), (21, False), (22, True)):
            t = Telegram(); send(box(story()), t, NOW.replace(hour=hour)); self.assertEqual(t.calls[0][1]['disable_notification'], quiet)
    def test_channel_names(self):
        for name in ('sankalan', '@sankalan', ' https://t.me/sankalan/ \n', 't.me/sankalan'): self.assertEqual(c.channel(name), '@sankalan')

class Connection(unittest.TestCase):
    """telegram() against a small server of its own."""
    def ask(self, *answers):
        answers, got = list(answers), []
        class H(BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def do_POST(self):
                got.append((self.path, json.loads(self.rfile.read(int(self.headers['Content-Length']))))); code, body = answers.pop(0)
                self.send_response(code); self.end_headers(); self.wfile.write(json.dumps(body).encode())
        server = HTTPServer(('127.0.0.1', 0), H); threading.Thread(target=server.serve_forever, daemon=True).start()
        real = c.urllib.request.Request
        try:
            with patch.object(c.urllib.request, 'Request', lambda url, *a: real(url.replace('https://api.telegram.org', f'http://127.0.0.1:{server.server_port}'), *a)), patch.dict('os.environ', {'no_proxy': '127.0.0.1'}), patch.object(c.time, 'sleep'):
                return c.telegram('SECRET', 'sendMessage', chat_id='@x', text='é'), got
        finally: server.shutdown(); server.server_close()
    def test_answer(self): self.assertEqual(self.ask((200, {'ok': True, 'result': {'message_id': 1}})), ({'message_id': 1}, [('/botSECRET/sendMessage', {'chat_id': '@x', 'text': 'é'})]))
    def test_waits_when_asked_to(self): self.assertEqual(len(self.ask((429, {'parameters': {'retry_after': 2}}), (200, {'result': {}}))[1]), 2)
    def test_the_token_is_in_no_error(self):
        with self.assertRaises(c.Refused) as e: self.ask((401, {'description': 'Unauthorized'}))
        self.assertEqual(str(e.exception), '401 Unauthorized')
        with patch.object(c.urllib.request, 'urlopen', side_effect=urllib.error.URLError('x')), self.assertRaises(c.Refused) as e: c.telegram('SECRET', 'getChat')
        self.assertNotIn('SECRET', str(e.exception))

if __name__ == '__main__': unittest.main()
