"""Sends the stories that matter to a Telegram channel. See README.md.

    python3 channel.py pick --news news.json                    the stories for the channel, as one line of JSON
    python3 channel.py plan --ledger ledger.json --box box.json  chooses the new ones and notes them as sent (reads STORIES)
    python3 channel.py send --ledger ledger.json --box box.json  sends them (reads TELEGRAM_BOT_TOKEN and TELEGRAM_CHANNEL)

They are noted before they are sent, and the note is taken back if Telegram refuses one. So a failure can cost a message
but never sends the same one every 15 minutes. Only Python's standard library is needed.
"""
import argparse, json, os, re, sys, time, urllib.error, urllib.request
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'sankalan-2.1/build'))
from judge import same_story, words

IST = timezone(timedelta(hours=5, minutes=30))
FRESH = timedelta(hours=12)        # older news is not sent, for example after a pause
AT_ONCE = 5                        # messages in one update. The others follow in the next
ONE_EVENT = timedelta(hours=24)    # within this time a second headline about the same event is not sent
KEEP = timedelta(days=10)          # how long a sent story is remembered. The page keeps news for less than that
QUIET = (22, 7)                    # from 10 pm to 7 am messages arrive without a sound
PAGE = 'https://samapth-003.github.io/SANKALAN/'
DOUBTFUL = re.compile(r'(?:Contradicted|Conflicting|Outdated|Not checked)|.*may say otherwise', re.S)   # "Not checked" are questions and predictions
WELCOME = f'''<b>Welcome to SANKALAN 2.0</b>

This channel sends the market news that could move the Nifty, Bank Nifty or Sensex, usually a few stories a day. All other news is on <a href="{PAGE}">the SANKALAN page</a>.

Each message gives the headline, its publisher and whether another source reports the same. The stories are chosen by a program, which can be wrong. It cannot say whether prices will rise or fall.

This is information, not advice to buy or sell. SANKALAN never asks for money and never sends private messages.'''

# ---------- choosing ----------
def when(x):
    """The publication time, or the time when we read it if the source gives only a date."""
    d = datetime.fromisoformat(x['time'] if len(x.get('time') or '') > 10 else x['seen'])
    return d if d.tzinfo else d.replace(tzinfo=IST)

def reason(tarka):
    """TARKA's reason alone. The size of the move is left out: it is not proven, and the NSE has not yet allowed the use of its data."""
    text = re.sub(r'^Matters\. (?:If the report is true: )?', '', tarka or '')
    text, cut, _ = text.partition(' Such news typically')
    return text if cut else ''

def support(x):
    checked = x.get('pramaan') or ''
    if x.get('pramaanLink'): return 'The company itself has announced it.'
    if m := re.search(r'Supported by ([^.]*(?:\.\w[^.]*)*)\.', checked): return f'Also reported by {m[1]}.'
    if checked: return 'Not confirmed by another source yet.'
    return 'From the official source.' if x.get('page') == 'government' else 'Not compared with other sources.'

def pick(items, now):
    chosen = [x for x in items if x.get('sort') == 'published' and x.get('tarkaVerdict') == 'Matters' and not DOUBTFUL.match(x.get('pramaan') or '')
              and x['url'].startswith('https://') and now - when(x) < FRESH]
    return [dict(id=x['id'], title=x['title'], url=x['url'], source=x['source'], at=when(x).isoformat(), clock=len(x.get('time') or '') > 10,
                 support=support(x), reason=reason(x.get('tarka'))) for x in sorted(chosen, key=when)][-40:]

def message(s):
    """Headline, link and publisher only. The publisher's own text belongs to it."""
    at = datetime.fromisoformat(s['at']).astimezone(IST)
    clock = f", {at.day} {at:%b}, {at:%I:%M %p}".replace(', 0', ', ') if s['clock'] else ''
    why = f"\n\n<b>Why it may matter:</b> {escape(s['reason'])}" if s['reason'] else ''
    return (f"<b><a href=\"{escape(s['url'])}\">{escape(s['title'])}</a></b>\n{escape(s['source'])}{clock}\n{escape(s['support'])}{why}"
            f'\n\n<i>Information, not advice.</i> <a href="{PAGE}">All news on SANKALAN</a>')

def plan(stories, ledger, now):
    """(ledger, box). Without a ledger this is the first time: what is already on the page is not sent, only the welcome."""
    first = ledger is None
    ledger = ledger or {'welcome': False, 'sent': {}}
    sent = {i: day for i, day in ledger['sent'].items() if now - datetime.fromisoformat(day) < KEEP}
    titles = {i: t for i, t in ledger.get('titles', {}).items() if i in sent and now - datetime.fromisoformat(sent[i]) < ONE_EVENT}
    new = []
    for s in stories:
        if s['id'] in sent or len(new) == AT_ONCE: continue
        sent[s['id']] = now.isoformat(timespec='seconds')
        # A publisher often writes about one event twice, and TARKA then rates the newer headline Matters.
        if first or any(same_story(words(s['title']), words(t)) for t in titles.values()): continue
        new.append(s); titles[s['id']] = s['title']
    return {'welcome': True, 'sent': sent, 'titles': titles}, {'welcome': not ledger['welcome'], 'stories': new}

# ---------- sending ----------
class Refused(Exception): pass

def telegram(token, method, **fields):
    """Telegram's answer. Refused when it did certainly not do it. No error may show the address, because the token is part of it."""
    request = urllib.request.Request(f'https://api.telegram.org/bot{token}/{method}', json.dumps(fields).encode(), {'Content-Type': 'application/json'})
    for attempt in (1, 2):
        try:
            with urllib.request.urlopen(request, timeout=30) as r: return json.load(r)['result']
        except urllib.error.HTTPError as e:
            try: answer = json.loads(e.read())
            except ValueError: answer = {}
            wait = (answer.get('parameters') or {}).get('retry_after', 99)
            if e.code != 429 or wait > 60 or attempt == 2: raise Refused(f"{e.code} {answer.get('description', '')}") from None
            time.sleep(wait + 1)
        except urllib.error.URLError: raise Refused('no connection to Telegram') from None
        except (OSError, ValueError): print('Telegram did not answer in time. The message counts as sent.'); return {}

def channel(name):
    """@name, from whatever was pasted: name, @name or https://t.me/name."""
    name = re.sub(r'^(?:https?://)?(?:t\.me|telegram\.me)/', '', name.strip()).strip('/')
    return name if name.startswith(('@', '-')) else '@' + name

def send(box, token, to, now, call=telegram, pause=time.sleep):
    """What Telegram refused, in the form of the box."""
    left, silent = {'welcome': False, 'stories': []}, now.astimezone(IST).hour >= QUIET[0] or now.astimezone(IST).hour < QUIET[1]
    say = lambda text: call(token, 'sendMessage', chat_id=to, text=text, parse_mode='HTML', link_preview_options={'is_disabled': True}, disable_notification=silent)
    if box['welcome']:
        try:
            if not call(token, 'getChat', chat_id=to).get('pinned_message'):        # a lost ledger does not bring a second welcome
                sent = say(WELCOME)
                try: call(token, 'pinChatMessage', chat_id=to, message_id=sent.get('message_id'), disable_notification=True)
                except Refused as e: print('The welcome could not be pinned:', e)
        except Refused as e: print('The welcome was refused:', e); left['welcome'] = True
    for n, s in enumerate(box['stories']):
        if n: pause(3)
        try: say(message(s)); print('Sent:', s['title'])
        except Refused as e: print('Refused:', e, '|', s['title']); left['stories'].append(s)
    return left

def main():
    parser = argparse.ArgumentParser(description='Send the stories that matter to a Telegram channel.')
    parser.add_argument('step', choices=('pick', 'plan', 'send'))
    for name in ('news', 'ledger', 'box'): parser.add_argument('--' + name, type=Path)
    a, now = parser.parse_args(), datetime.now(IST)
    if a.step == 'pick': print(json.dumps(pick(json.loads(a.news.read_text(encoding='utf-8'))['items'], now))); return
    if a.step == 'plan':
        old = json.loads(a.ledger.read_text(encoding='utf-8')) if a.ledger.exists() else None
        ledger, box = plan(json.loads(os.environ.get('STORIES') or '[]'), old, now)
        a.ledger.parent.mkdir(parents=True, exist_ok=True)
        a.ledger.write_text(json.dumps(ledger), encoding='utf-8'); a.box.write_text(json.dumps(box), encoding='utf-8')
        print('send=' + str(bool(box['welcome'] or box['stories'])).lower()); return
    box = json.loads(a.box.read_text(encoding='utf-8'))
    left = send(box, os.environ['TELEGRAM_BOT_TOKEN'].strip(), channel(os.environ['TELEGRAM_CHANNEL']), now)
    if left['welcome'] or left['stories']:
        ledger = json.loads(a.ledger.read_text(encoding='utf-8'))
        if left['welcome']: ledger['welcome'] = False
        for s in left['stories']: ledger['sent'].pop(s['id'], None)
        a.ledger.write_text(json.dumps(ledger), encoding='utf-8')
        sys.exit('Telegram refused a message. It is tried again in the next update. telegram/README.md says what the errors mean.')

if __name__ == '__main__': main()
