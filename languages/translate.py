"""Writes headlines in Hindi, Telugu and Marathi with IndicTrans2 (AI4Bharat, IIT Madras), on the processor, without any paid service.

The model writes several versions of each headline, and the first that passes checks.py is kept. If none passes, there is no translation.
"""
import re
from collections import Counter
from pathlib import Path

import checks

SURE = .9      # below this, the page keeps the English headline

LANG = {'hi': 'hin_Deva', 'te': 'tel_Telu', 'mr': 'mar_Deva'}      # those on the page. The rules below also know ml, kn and ta, which the page had until 1 January 2027
SCRIPT = {'te': 0xc00, 'ml': 0xd00, 'kn': 0xc80, 'ta': 0xb80}     # where the letters of a language begin. Hindi and Marathi share 0x900
# Headline language the model takes literally ("tanks 10%", "Fed minutes"), in plain words. Only what was seen to go wrong.
PLAIN = [(r'\b(\d+(?:\.\d+)?) ?(?:mn|mln)\b', r'\1 million'), (r'\b(\d+(?:\.\d+)?) ?bn\b', r'\1 billion'), (r'\b(\d+(?:\.\d+)?) ?(?:cr|Cr)\b', r'\1 crore'), (r'\bpts\b', 'points'),
         (r'\b(\d\d)K\b(?=.*\b[Gg]old\b)|(?<=[Gg]old )(\d\d)K\b', lambda m: f'{m[1] or m[2]} carat'), (r'\bYTD\b', 'this year'), (r'\b[Tt]ank(?:s|ed)\b', 'falls'), (r'\b[Ss]lump(?:s|ed)\b', 'falls'),
         (r'\bFed [Mm]inutes\b', "US Federal Reserve meeting report"), (r'\b[Hh]ouse [Pp]anel\b', 'parliamentary panel'), (r'\b[Bb]ags\b', 'wins'), (r'\b[Ee]yes (?=[Ll]ongest|[Ww]orst|[Bb]iggest|[Ww]eakest|[Bb]est|[Ff]irst)', 'is about to record '), (r'\b[Ee]yes\b(?= )', 'aims for'), (r'\b[Ee]ye (?=[$₹\d]|Rs)', 'aim for '), (r'\b[Ff]ootprint\b', 'presence'), (r' & ', ' and '), (r'\b(\d+(?:\.\d+)?)x\b', r'\1 times'), (r'\btrn\b', 'trillion'), (r'\bmkts?\b', 'market'),
         (r'(?i)\bgold rate today,? (in [\w ,&-]+?|),? ?(?:on )?((?:december|january|february|march|april|may|june|july|august|september|october|november) \d+):', r"Today's gold rate \1, \2:"),
         # one word, several meanings
         (r'\b[Ff]alls through\b', 'collapses'), (r'\b(crude|oil|gasoline|fuel) stocks\b', r'\1 inventories'), (r'\b[Ff]lags\b', 'warns of'), (r'\b[Ww]eighs (?=\w+ing\b)', 'considers '), (r'\b[Ee]dges? (?:up|higher)\b', 'rises slightly'), (r'\b[Ee]dges? (?:down|lower)\b', 'falls slightly'),
         (r'\b([Tt]rump|[Gg]ovt|[Gg]overnment|[Cc]entre|RBI|[Ss]ebi|SEBI|US|China|India) weighs\b', r'\1 considers'), (r'\b[Bb]uck(?:s|ed)? (?:[Tt]he )?[Tt]rend\b', 'rise against the trend'), (r'\bcompounds\b', 'adds to'),
         (r'\barms (?=quit|resign|merge|to\b)', 'subsidiaries '), (r'(?<=oil, )(\w+) arms\b', r'\1 subsidiaries'), (r'^Surrenders\b', 'Policy surrenders'), (r'\bconflict risks\b', 'conflict of interest risks'), (r'\bpalatable\b', 'acceptable'),
         (r'\b[Tt]ight (?=(?:\w+ )?supply\b)', 'short '), (r'\b[Ll]imits? [Uu]pside\b', 'limits gains'),
         (r'\b[Gg]ains (?=(?:[Aa]s|[Oo]n|[Aa]fter)\b)', 'rises '), (r'\b[Ss]lips\b', 'falls'), (r'\b(senior-level|senior|top-level) exits\b', r'\1 resignations'),
         (r'\b[Mm]uted\b', 'weak'), (r'\b[Ss]oft start\b', 'weak start'), (r'\b[Ss]lides\b', 'falls'), (r'\b[Ss]kyrockets?\b', 'jumps'), (r'\b[Bb]uoys?\b', 'lifts'), (r'\b[Cc]apex\b', 'capital spending'), (r'\bEAM\b', 'foreign minister'),
         (r'\b[Rr]ecord [Dd]ate\b', 'eligibility date'), (r'\b[Cc]lass [Aa]ction\b(?: (?:law)?suit)?', 'joint lawsuit'), (r'\b[Rr]ais(?:e|es|ing) (?:the )?[Ss]takes\b', 'increases the pressure'), (r'\b[Ff]uels\b(?= )', 'increases'), (r'\b[Dd]rags? (?=[A-Z])', 'pulls down '),
         (r'\b[Rr]attles?\b', 'unsettle'), (r'\b[Mm]aterial ([Ii]mpact|[Ee]ffect)\b', r'significant \1'), (r'\b[Tt]olerance [Bb]and\b', 'target range'), (r'\b[Ii]n (?:[Tt]he )?[Rr]ed\b(?! [Ss]ea)', 'with losses'), (r'\b[Ff]iles (?=DRHP|[Pp]apers|[Ff]or\b)', 'submits '),
         (r'\b[Rr]everses? [Cc]ourse\b', 'change direction'), (r'\b[Oo]ffsets\b', 'makes up for'), (r'\b[Dd]ebt [Rr]aise\b', 'fundraising'), (r'\b[Dd]ecent (?=[Dd]ebut|[Gg]ains|[Ll]isting)', 'good '), (r'\b[Bb]uckles?\b', 'fall'), (r'\b(18|22|24)K\b', r'\1 carat'), (r' \| ', '; '),
         (r'\b[Ii]nch(?:es)? (?:up|higher)\b', 'rises slightly'), (r'\b[Ii]nch(?:es)? (?:down|lower)\b', 'falls slightly'), (r'(?<=\d%) to (?:an? )?(\d+-(?:week|month|year) (?:high|low))\b', r' and reaches \1'), (r'\b[Mm]andates (?=[a-z])', 'makes mandatory a '),
         (r'\b([Cc]rude|[Oo]il|[Gg]old|[Pp]rices)((?: \w+)?) ease\b', r'\1\2 fall'), (r'\b[Ss]urplus builds\b', 'surplus grows'), (r'\b[Pp]rices [Cc]orrect\b', 'prices fall'), (r'\b[Cc]aps (?=(?:price )?gains)', 'limits '), (r'\b([Hh]ike|[Cc]ut) [Bb]ets\b', r'\1 expectations'),
         (r'\b[Tt]raders [Oo]n [Ee]dge\b', 'traders nervous'), (r'\b[Oo]vernight (?=[Vv]ariable)', 'one-day '), (r'\b([Mm]anagers|[Aa]nalysts|[Ee]xperts) [Ff]lag\b', r'\1 warn of'), (r'\bFed (\w+) [Mm]inutes\b', r'US Federal Reserve \1 meeting report'),
         (r'(?<=\d%) to (?=[$₹]|Rs)', ' and reach '), (r'\bcuts (notice(?: period)?|repo rate|rates?|stake|target price|target) to\b', r'reduces \1 down to'),
         # seen on the live page
         (r'\b([Dd]eploy(?:s|ed)?|[Ll]ay(?:s|ing)?|[Pp]lant(?:s|ed)?|[Ss]ea|[Nn]aval) [Mm]ines\b', r'\1 naval mine explosives'), (r'\b[Ff]uel(?=s? (?:fears|concerns|worries|hopes|speculation|doubts|growth)\b)', 'increase'),
         (r'\b([Yy]ields?|[Pp]rices?|[Nn]ifty|[Dd]ata) to ([Gg]old|[Cc]rude|[Oo]il|[Bb]rent|[Rr]upee) (rates?|prices?)(?=[;:,-])', r'\1 and \2 \3'), (r'\b[Oo]utperforms\b', 'does better than the market'), (r'\b[Oo]utperform\b', 'do better than the market'), (r'\b[Ll]eads? (?:the )?[Ll]osses\b', 'fall the most'),
         (r'\b[Ww]arns of being dragged into\b', 'says it could be pulled into'),
         (r"\b([Ww]on['’]t|[Ww]ill [Nn]ot|not) [Vv]eto\b", 'will not reject'), (r'\b[Vv]eto(?:es)? (?=\w)', 'reject '), (r'\b[Hh]ealthy (?=outlook|growth|demand|results|gains)', 'good '), (r'\b[Zz]ooms?\b(?= \d)', 'jumps'), (r"\b[Hh]ere['’]s [Ww]hy\b", 'know the reason'),
         (r'\b[Mm]aking (?:the )?Street\b', 'making the market'), (r'\b[Aa]s (\w+) [Rr]allies\b', r'as \1 rises'), (r'\b[Ss]tockpiles\b', 'inventories'),
         (r"\b[Mm]oves (SAT|NCLT|NCLAT) (?=against|over)", r'appeals to the tribunal \1 '), (r'\b[Mm]oves ((?:[Hh]igh |[Ss]upreme )?[Cc]ourt|HC|SC) (?=against|over)', r'appeals to the \1 '),
         (r"\b(Sebi|SEBI|RBI|CCI|ED)'s (₹ ?[\d.,]+(?: (?:lakh|crore|million|billion))*|Rs\.? ?[\d.,]+(?: (?:lakh|crore|million|billion))*|) ?(penalty|fine)\b", r'the \2 \3 imposed by \1'),
         (r'\b[Hh]ead (?:for|to) (?=(?:its |their |the |a )?(?:biggest|weakest|worst|best|longest|sharpest|steepest))', 'are about to record '), (r'\b[Hh]eads (?:for|to) (?=(?:its |their |the |a )?(?:biggest|weakest|worst|best|longest|first|second|third|sharpest|steepest|largest|highest|lowest|annual|weekly|monthly))', 'is about to record '),
         (r'\b[Rr]ule (20\d\d) return charts\b', r'gave the highest returns in \1'), (r'\b[Ww]rong-?foot\b', 'surprise'), (r'\b[Tt]enures\b', 'time periods'), (r'\b[Tt]enure (?=cap|limit)', 'term '),
         (r'\b[Ff]ails? to lift\b', 'does not boost'), (r'\bon reports? (?=[A-Z])', 'on report that '), (r'\b[Ss]lip\b', 'fall'), (r'\b[Ww]eighs [Oo]n\b', 'puts pressure on'), (r'\b[Ww]eigh [Oo]n\b', 'put pressure on'), (r'\b[Ww]eighing [Oo]n\b', 'putting pressure on'), (r'\b[Ww]eigh(?=$|[,.;:])', 'put pressure'), (r'\b[Ii]s weighing\b', 'is considering'),
         (r'\b[Ss]een at (?=[\d₹$])', 'expected at '), (r'\b(Budget 20\d\d): (?=\d)', r'\1 - '), (r'\b([Ss]ervices|[Aa]pp|[Ww]ebsite|[Ss]erver) [Dd]own\b', r'\1 not working'), (r'\b[Nn]et [Bb]anking [Hh]it\b', 'internet banking disrupted'),
         (r'\b[Ee]xits (?=[Ii]n\b)', 'resignations '), (r'\b[Hh]it [Ww]ith (?=(?:Rs|₹|GST|\w+ demand|\w+ notice))', 'receives '), (r'\bhits? (?=\d+(?:\.\d+)?% (?:lower|upper) circuit)', 'reaches '), (r'\b[Hh]it (?=(?:a )?(?:new|record|fresh|\d+-)[\w -]*(?:high|low)\b)', 'reach '), (r'\b[Hh]its (?=(?:a )?(?:new|record|fresh|\d+-)[\w -]*(?:high|low)\b)', 'reaches '),
         (r'\b([Aa]ir|[Mm]issile|[Dd]rone) ?strikes?\b', r'\1 attacks')]
WAR = re.compile(r'\b(?:Iran|Israel|Cuba|Ukraine|Russia|Gaza|Hormuz|military|US|Trump|Houthi|Lebanon|Yemen|Tehran|deadly)\b', re.I)
LABOUR = re.compile(r'\b(?:workers?|unions?|employees|staff|pilots|bandh)\b', re.I)

def common_words(texts):
    """The words that running text writes small, to tell the names in A Headline Written Like This from the rest."""
    small, big = Counter(), Counter()
    for t in texts:
        for before, w in re.findall(r'(\S?\s?)\b([A-Za-z][a-z]+)\b', t):
            if w.islower(): small[w] += 1
            elif before and before[0] not in '.!?:"': big[w.lower()] += 1
    return {w for w in small if small[w] > 2 * big[w]}

def plain(title, names, common):
    """The headline as the model gets it: plain words, and capitals only on names."""
    t = re.sub(r'[‘’]', "'", re.sub(r'[“”]', '"', title)).strip()
    keep = [m.span() for n in names for m in re.finditer(re.escape(n), t)]
    letters = [w for w in re.findall(r"[A-Za-z]+", t) if len(w) > 3]
    if letters and sum(w[0].isupper() for w in letters) / len(letters) > .6:
        t = re.sub(r"[A-Za-z]+", lambda m: m[0].lower() if m.start() and m[0].lower() in common and (not m[0].isupper() or t.isupper() or len(m[0]) == 1) and not any(a <= m.start() < b for a, b in keep) else m[0], t)
    if WAR.search(t) and not LABOUR.search(t): t = re.sub(r'\b[Ss]trike(s?)\b', r'attack\1', t)
    for a, b in PLAIN: t = re.sub(a, b, t)
    return t

# Tamil writes one letter where Devanagari has up to four: k for k, kh, g and gh.
TAMIL = str.maketrans('खगघछझठडढथदधफबभश', 'कककचजटटटतततपपपष')
def letters(text, lang):
    """The model writes every language in Devanagari letters. These are the language's own."""
    if lang not in SCRIPT: return text
    if lang == 'ta': text = text.translate(TAMIL)
    return ''.join(chr(ord(c) - 0x900 + SCRIPT[lang]) if 0x900 <= ord(c) < 0x970 and c not in '।॥' else c for c in text)

def tidy(text, lang):
    text = ''.join(text).replace('▁', ' ')
    text = letters(text, lang)
    if lang == 'kn': text = re.sub(r'್(?=(?:ನಲ್ಲಿ|ನಿಂದ|ಗಳ|ಗಾಗಿ)(?!್))|(?<!ಗ)್(?=ಗೆ(?![ಀ-೿]))|(?<!ನ)್(?=ನ(?![ಀ-೿]))', '್\u200c', text)
    if lang == 'te':
        text = re.sub(r'(?<![ళలస])్(?=(?:లో|తో)(?:ని|నే|నూ)?(?!\w))', '్\u200c', text)      # keeps an ending apart from an English word
    text = re.sub(r'(?<!अत)(?<!पुन)(?<!प्राय)(?<!छ)[ःఃഃಃஃ](?=\s|$)', ':', text)              # it writes a colon as the similar letter
    text = re.sub(r'\s+([,.;:!?%)\]।])', r'\1', re.sub(r'([(\[₹$€£])\s+', r'\1', text))
    text = re.sub(r"\s*([-/])\s*(?=\S)", lambda m: m[1] if m[0] == m[1] else m[0], text)
    text = re.sub(r"(?<!\w)' (?=\d\d(?!\d))", "'", re.sub(r'(?<=\d)\. (?=\d)', '.', text))
    text = re.sub(r'(?:(?<!\S)[\u0900-\u0d7f]{1,5}\. ?){2,}(?:[\u0900-\u0d7f]{1,3}(?!\S))?', lambda m: re.sub(r'\. ?', '', m[0]) + (' ' if m[0].endswith(' ') else ''), text)     # एफ. आई. आई.
    text = re.sub(r"(?<!\S)(['\"]) ([^'\"]+?) ?\1(?=[\s:,.;!?]|$)", r'\1\2\1', text)
    text = re.sub(r':(?=\d\d (?:കാര|ಕ್ಯಾ|காரட்|कैरेट|कॅरेट|క్యా))', ': ', text)
    if lang == 'ta': text = re.sub(r'(?<=\d) - (?=(?:ல்|இல்|வது|ம்|ஆம்|க்கு|ஐ)(?!\S))', '-', text)
    text = re.sub(r'(?<=\d),(?=20\d\d(?!\d))', ', ', text)
    return re.sub(r'(?<=\d), (?=\d{2,3}(?!\d))', ',', re.sub(r'\s+', ' ', text)).strip()

def back_letters(text, lang):
    """A translation as the model reads it: every language in Devanagari letters, words and signs apart."""
    text = text.replace('\u200c', '')
    if lang in SCRIPT: text = ''.join(chr(ord(c) - SCRIPT[lang] + 0x900) if SCRIPT[lang] <= ord(c) < SCRIPT[lang] + 0x70 else c for c in text)
    return re.sub(r'\s+', ' ', re.sub(r'(?<!\d)([,.])|([,.])(?!\d)|([;:!?()"\'%₹$€£/-])', r' \1\2\3 ', text)).strip()

class Model:
    def __init__(self, folder, threads):
        import ctranslate2, sentencepiece
        self.pieces = sentencepiece.SentencePieceProcessor(model_file=str(Path(folder) / 'vocab/model.SRC'))
        self.model = ctranslate2.Translator(str(folder), device='cpu', compute_type='int8', intra_threads=threads)
    def __call__(self, texts, tags, versions=1, beam=5):
        given = [tags + self.pieces.encode(t, out_type=str) for t in texts]
        return [d.hypotheses for d in self.model.translate_batch(given, beam_size=beam, num_hypotheses=versions, max_batch_size=1024, batch_type='tokens', max_decoding_length=160)] if given else []

class Translator:
    """there: English to Indian languages. back: the other way. same(pairs) says for (text, text) pairs how surely the first says the second, 0 to 1."""
    def __init__(self, there, back, same, threads=4):
        from sacremoses import MosesPunctNormalizer, MosesTokenizer
        self.there, self.back, self.same = Model(there, threads), Model(back, threads), same
        self.normal, self.tokens = MosesPunctNormalizer('en'), MosesTokenizer('en')

    def write(self, texts, lang, versions=5):
        clean = [' '.join(self.tokens.tokenize(self.normal.normalize(t), escape=False)) for t in texts]
        out = [[tidy(h, lang) for h in l] for l in self.there(clean, ['eng_Latn', LANG[lang]], versions)]
        return [l if re.search(r'\s[-–—/]\s', t) else [re.sub(r'(?<=\S) ([-/]) (?=\S)', r'\1', h) for h in l] for t, l in zip(texts, out)]      # 2022 - 23 is 2022-23

    def english(self, texts, lang):
        return [''.join(l[0]).replace('▁', ' ').strip() for l in self.back([back_letters(t, lang) for t in texts], [LANG[lang], 'eng_Latn'], beam=2)]

    def headlines(self, titles, lang, find, common, tries=3):
        """One dict per headline: text (or '' if no version is safe to show), sure (0 to 1), and for the tests why and first."""
        names = [find(t) for t in titles]; asked = [plain(t, n, common) for t, n in zip(titles, names)]
        out, wait = [], []
        for i, (t, a, n, versions) in enumerate(zip(titles, asked, names, self.write(asked, lang))):
            bad = [checks.problems(a, v, lang, n, common) for v in versions]
            out.append(dict(text='', sure=0., why=bad[0], first=versions[0], back=''))
            wait += [(i, v) for v in [v for v, b in zip(versions, bad) if not b][:tries]]
        english = self.english([v for _, v in wait], lang)
        a = self.same([(asked[i], e) for (i, _), e in zip(wait, english)] + [(e, asked[i]) for (i, _), e in zip(wait, english)])
        for k, ((i, v), e) in enumerate(zip(wait, english)):
            sure = float(min(a[k], a[k + len(wait)])) if checks.turns(asked[i], 'en') == checks.turns(e, 'en') else 0.
            if not out[i]['text'] or sure > out[i]['sure'] + .1: out[i].update(text=v, sure=sure, back=e)      # the model's own order counts, unless a later version is clearly closer
        return out
