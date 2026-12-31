"""Is a translated headline safe to show? Compares it with the English one: numbers and their units, money, per cent,
company names, up against down, and "not". Whatever fails is not shown, and the page keeps the English headline.

The checks look for the mistakes that could mislead a trader. They cannot tell whether a sentence reads well.
"""
import re
from collections import Counter

# ---------- numbers ----------
REST = '[\u0900-\u0d7f]*'                                  # the endings that these languages put behind a word
UNITS = {1e3: r'thousand|हज़ार|हजार|వేల|వెయ్యి|ആയിര|ಸಾವಿರ|ஆயிர', 1e5: r'lakhs?|लाख|लक्ष(?!्|ण|ा)|లక్ష(?!్|ణ)|ലക്ഷ(?!്|ണ)|ಲಕ್ಷ(?!್|ಣ)|இ?லட்ச', 1e6: r'million|mn|मिलियन|दशलक्ष|మిలియన్|ദശലക്ഷ|മില്യ|മില്ല്യ|ಮಿಲಿಯ|ದಶಲಕ್ಷ|மில்லிய',
         1e7: r'crores?|cr|करोड़|करोड|कोटी|కోట్ల|కోటి|കോടി|ಕೋಟಿ|கோடி', 1e9: r'billion|bn|बिलियन|अरब|अब्ज|బిలియన్|ബില്യ|ബില്ല്യ|ശതകോടി|ಬಿಲಿಯ|ಶತಕೋಟಿ|பில்லிய', 1e12: r'trillion|trn|ट्रिलियन|ట్రిలియన్|ട്രില്യ|ട്രില്ല്യ|ಟ್ರಿಲಿಯ|டிரில்லிய|ட்ரில்லிய'}
UNIT = re.compile(r'[\s-]*(?:' + '|'.join(f'(?P<u{i}>(?:{p}){REST})' for i, p in enumerate(UNITS.values())) + r')(?![A-Za-z])', re.I)
UNITLIST = list(UNITS)
DIGITS = str.maketrans('०१२३४५६७८९౦౧౨౩౪౫౬౭౮౯൦൧൨൩൪൫൬൭൮൯೦೧೨೩೪೫೬೭೮೯௦௧௨௩௪௫௬௭௮௯', '0123456789' * 5)
SMALL = {w: n for n, l in enumerate(('zero', 'one first single', 'two second twin double', 'three third triple', 'four fourth', 'five fifth', 'six sixth', 'seven seventh', 'eight eighth', 'nine ninth', 'ten tenth', 'eleven', 'twelve dozen')) for w in l.split()}

def numbers(text):
    """The values in a text, with their units: 1.5 lakh crore is one value."""
    text = re.sub(r'(?<=\d), (?=\d{2,3}(?!\d))', ',', text.translate(DIGITS)); out = []
    for m in re.finditer(r'\d+(?:,\d{2,3}(?!\d))*(?:\.\d+)?', text):
        v, at = float(m[0].replace(',', '')), m.end()
        while u := UNIT.match(text, at): v *= UNITLIST[int(u.lastgroup[1:])]; at = u.end()
        out.append(float(f'{v:.6g}'))
    return Counter(out)

def same_numbers(en, out):
    a, b = numbers(en), numbers(out); more = b - a
    spelled = Counter(float(SMALL[w]) for w in re.findall(r'[a-z]+', en.lower()) if w in SMALL)
    return not (a - b) and not (more - spelled)

PERCENT = re.compile(r'%|per ?cent|\d ?pc\b|प्रतिशत|फीसदी|फ़ीसदी|శాతం|శాతా\w+|పర్సెంట్|ശതമാന|ಶೇಕಡ|ಶೇ\.?(?= ?\d)|ಪ್ರತಿಶತ|சதவீத|சதவிகித|விழுக்காடு|टक्[कक्]', re.I)
MONEY = {'dollar': r'\$|dollars?|USD|डॉलर|డాలర|ഡോള|(?<![ಀ-೿])ಡಾಲ|(?<![஀-௿])டால', 'euro': r'€|\beuros?\b|यूरो(?!प)|యూరో(?!ప|పి)|युरो(?!प)|യൂറോ(?!പ)|ಯುರೋ(?!ಪ)|ಯೂರೋ(?!ಪ)|யூரோ', 'pound': r'£|\bpounds?\b|पाउंड|పౌండ|पौंड|പൗണ്ട|പൌണ്ട|ಪೌಂಡ|பவுண்ட', 'yen': r'¥|\byen\b|(?<!\w)येन(?!\w)|యెన్|(?<![\u0900-\u0d7f])(?:യെ(?:ൻ|ന്)|ಯೆನ್|யென்)(?![\u0900-\u0d7f]{3})'}
RUPEE = r'₹|\brs\b|rupees?|\bINR\b|रुपय|रुपए|रूपय|रुपये|रु\.|రూపాయ|రూ\.|(?<![ഀ-ൿ])രൂപ(?!്|ീ|ക|രേ|പ)|ರೂಪಾಯ|(?<![ಀ-೿])(?:ರೂ|ರು)(?![ಀ-೿])|ரூபாய|(?<![஀-௿])ரூ(?![஀-௿])'

def same_money(en, out):
    has = lambda p, t: bool(re.search(p, t, re.I))
    return all(has(p, en) == has(p, out) for p in MONEY.values()) and (has(RUPEE, en) or not has(RUPEE, out))

# ---------- up and down ----------
UP = {'en': r"\b(?:up(?! to\b)|ris(?:e|es|en|ing)|rose|gain(?:s|ed|ing)?|jump\w*|surg\w+|soar\w*|rall(?:y|ies|ied)|climb\w*|zoom\w*|higher|increas\w+|spurt\w*|grow(?:s|n|ing)?|grew|rebound\w*|recover(?:s|ed|y)?|strengthen\w*|skyrocket\w*|advanc(?:es|ed))\b",
      'hi': r'बढ़|चढ़|उछ[ला]|उछाल|तेज[ीि]|ऊपर|मजबूत|मज़बूत|बढ|चढ|लाभ(?!ांश)|उठ|वृद्धि|इजाफ|ऊंच|उच्च|सुधार|रिकवर|रैली|फायदा|मुनाफ|विकास|छलांग|ज्यादा|अधिक|पलट|उबर|वापसी|महंग(?!ाई)',
      'te': r'పెరి|పెరు|పెంచ|పెంపు|పెర|లాభ|ఎగబా|ఎగిస|దూసుక|జంప్|ర్యాలీ|వృద్ధి|పుంజు|అధిక|బలప|బలో|ఎక్కువ|పైకి|పైచి|ఎగువ|పురోగ|కోలుక|ఎత్తు|ఎదుగ|మెరుగ|గరిష్|ఎగసి|ఎగిర|పైన|జోరు|మించ',
      'ml': r'ഉയര|ഉയർ|വർദ്ധ|വർധ|കൂടുത|കൂട്ട|കൂടിയ|കൂടിക്കൊ|കൂടുന്ന|കൂടും|കുതി|മുന്നേ|നേട്ട|ലാഭ(?!വിഹ)|വളർ|വളര|ശക്തി|ശക്തമ|മെച്ചപ്പ|റാലി|കയറ(?!്റുമ)|മുകളി|അധിക|വീണ്ടെ|തിരിച്ചുവര|ചെലവേറ|മികച്ച',
      'kn': r'ಏರಿ|ಏರು|ಹೆಚ್ಚ|ಜಿಗಿ|ಲಾಭ(?!ಾಂಶ)|ಗಳಿಕೆ|ಗಳಿಸ|ವೃದ್ಧಿ|ಬೆಳವಣಿಗ|ಬೆಳೆಯ|ಬಲಗ|ಬಲವ|ಬಲಪ|ಮೇಲಕ್ಕೆ|ಮೇಲೇ|ಚೇತರ|ಸುಧಾರ|ರ್ಯಾಲಿ|ಜಂಪ್|ಅಧಿಕ|ಎತ್ತರ|ಗರಿಷ್ಠ|ಉತ್ತಮ|ಮುನ್ನಡೆ|ಉನ್ನತ|ದುಬಾರಿ',
      'ta': r'உயர|உயர்|அதிகரி|அதிக|லாப|ஏற்ற|ஏறி|ஏறு|எழுச்சி|வளர்|மேலே|வலுவ|வலுப்ப|முன்னேற|மீட்|மீள|பேரணி|பாய்|உச்ச|ஆதாய|எகிற|சிறந்த',
      'mr': r'वाढ|वधार|उसळ|तेजी|नफा|नफ्य|उंच|उच्च|मजबूत|वृद्धी|चढ|झेप|सुधार|वरच्या|उभारी|लाभ(?!ांश)|जास्त|अधिक|रॅली|रिकव्ह|सावर|महाग(?!ाई)|फायद|विकास|उडी|बळकट'}
DOWN = {'en': r"\b(?:down(?!stream|load)|falls?|fell|fallen|falling|drop(?:s|ped|ping)?|slip\w*|slump\w*|tank(?:s|ed)|plung\w+|plummet\w*|buckl\w+|crash\w*|sink(?:s|ing)?|sank|declin\w+|decreas\w+|lower|slid(?:e|es|ing)?|dips?|dipped|tumbl\w+|shed(?:s|ding)?|eas(?:es|ed)|weaken\w*|contract(?:s|ed) \d|shrink\w*|shrank|loses|lost)\b",
        'hi': r'गिर|टूट|लुढ़क|लुढक|घट(?!न|क)|कम(?!ा)|नीचे|नुकसान|फिसल|मंद|कमजोर|कमज़ोर|डूब|उतर|सस्त|नरम|निचल|धड़ाम|ढह|क्रैश|खोय|खोए|(?<!\w)हार|गंवा|सिकुड़|संकुच|न्यून|ढील',
        'te': r'తగ్గ|పడిప|పతన|క్షీణ|నష్ట|కోల్పో|దిగువ|కనిష్|బలహీన|జార(?!ీ)|కుప్ప|దిగజ|దిగి|దిగొ|పడిం|పడత|తక్కువ|కింద|క్రింద|కుంగ|కుదే|క్రాష్|డౌన్|కూలి|సడల|మందగ|పోగొట్ట|తగ్గు',
      'ml': r'ഇടി|കുറ(?!ി)|താഴ|വീണ(?!്ട)|വീഴ|തകർ|തകര|നഷ്ട|ദുർബല|ദൗർബ|ദൌർബ|മന്ദ|ചുരുങ|ഇറങ്ങ|മുങ്ങ|അയവ|പതന|വിലകുറ',
      'kn': r'ಕುಸಿ|ಇಳಿಕ|ಇಳಿಯ|ಇಳಿದ|ಕಡಿಮೆ|ಕಡಿತ|ನಷ್ಟ|ಕೆಳ|ದುರ್ಬಲ|ದೌರ್ಬಲ್ಯ|ಪತನ|ಕ್ಷೀಣ|ಕಳೆದುಕೊ|ಮಂದ|ಜಾರಿದ|ತಗ್ಗ|ಕನಿಷ್ಠ|ಕುಂಠ|ಸಡಿಲ|ಅಗ್ಗ',
      'ta': r'சரிவ|சரிந்|சரியும்|வீழ்|குறை|இழ|நஷ்ட|கீழ|பலவீன|தணி|தளர்|விழு(?!க்)|மந்த|நலிவ|தாழ்|இறங்|மலிவ',
      'mr': r'घसर|घट(?!न|क)|कमी|कोसळ|पडल|पडत|पडझ|तोट|नुकसान|खाली|मंद|कमकुवत|गमाव|बुड|उतर|नीचांक|ढासळ|आपट|स्वस्त|कपात|गडगड|शिथिल|नरम'}
def turns(text, lang): return bool(re.search(UP[lang], text, re.I)), bool(re.search(DOWN[lang], text, re.I))

def same_way(en, out, lang):
    """The direction in the English headline has to be in the translation, and the opposite one may not be there alone."""
    up, down = turns(en, 'en'); a, b = turns(out, lang)
    return not (up and not a) and not (down and not b) and not (up and not down and b and not a)

NOT = {'en': r"\b(?:no|not|never|without|cannot|none|nor|neither)\b|n['’]t\b",
       'hi': r'नहीं|(?<!\w)न(?!\w)|(?<!\w)ना(?!\w)|बिना|मत(?!\w)|कोई|इनकार|इंकार|गैर|नॉन|नो(?!\w)|कभी',
       'te': r'లేద|లేవు|లేరు|లేని|లేకు|లేన|కాద|కాని|కావు|కాకు|వద్ద[ున]|కుండా|నో(?!\w)|రాద|లేమ|లేను|ఎప్పుడూ|దు(?!\w)|వు(?!\w)|నాన్',
      'ml': r'ഇല്ല|ില്ല|അല്ല|നിഷേധ|നിരസ|ലല്ല|ല്ലെന്ന|കൂടാതെ|ാതെ|ാത്ത|വേണ്ട|അരുത്|ഒരിക്കലും|നോൺ|രഹിത',
      'kn': r'ಇಲ್ಲ|ಿಲ್ಲ|ಅಲ್ಲ|ಬೇಡ|ರಹಿತ|ಾರದು|ಬಾರದು|ನಿರಾಕ|ಎಂದಿಗೂ|ಯಾವುದೇ|ನಾನ್|ುವುದಿಲ್ಲ',
      'ta': r'இல்லை|இல்லா|அல்ல|வில்லை|மாட்ட|ாது|ாத|இன்றி|வேண்டாம்|மறு|ஒருபோதும்|கூடாது',
      'mr': r'नाही|नको|विना|शिवाय|नकार|नाकार|(?<!\w)ना?(?!\w)|कधीही|गैर|बिगर|नसल|नव्ह|नये|नसत'}
def same_not(en, out, lang): return bool(re.search(NOT[lang], out)) or not re.search(NOT['en'], en, re.I)

# ---------- names ----------
# Names are written by sound in the Indian languages, so they are compared by their consonants: Infosys, इन्फोसिस, ఇన్ఫోసిస్ are all n-f-s-s.
GENERIC = set('''and of the ltd limited company corporation industries technologies technology enterprises bank finance financial services india indian power energy motors steel cement foods food paints life insurance
infrastructure pharma pharmaceuticals solutions systems ventures group holdings international global oil gas metal metals chemicals construction engineering electronics capital consumer products ports'''.split())
SOUND = {**{c: 'k' for c in 'कखक़ख़'}, **{c: 'g' for c in 'गघग़'}, 'ङ': 'n', 'च': 'c', 'छ': 'c', 'ज': 'j', 'झ': 'j', 'ज़': 'j', 'ञ': 'n', 'ट': 't', 'ठ': 't', 'ड': 'd', 'ढ': 'd', 'ड़': 'd', 'ढ़': 'd',
         'ण': 'n', 'त': 't', 'थ': 't', 'द': 'd', 'ध': 'd', 'न': 'n', 'प': 'p', 'फ': 'f', 'फ़': 'f', 'ब': 'b', 'भ': 'b', 'म': 'm', 'य': 'y', 'र': 'r', 'ऱ': 'r', 'ल': 'l', 'ळ': 'l', 'व': 'v', 'श': 's', 'ष': 's', 'स': 's', 'ह': 'h', 'ं': 'n', 'ँ': 'n'}
LETTERS = {k.replace('्', ''): v for k, v in {**{'एच्च': 'h', 'एं': 'm', 'एःप': 'f', 'एःफ': 'f', 'ची': 'c', 'ओय': 'y', 'व्ही': 'v', 'हेच': 'h', 'ऐ': 'i', 'आय': 'i', 'वै': 'y', 'जि': 'g', 'झेड': 'z','ए': 'a', 'बी': 'b', 'सी': 'c', 'डी': 'd', 'ई': 'e', 'एफ': 'f', 'जी': 'g', 'एच': 'h', 'आई': 'i', 'जे': 'j', 'के': 'k', 'एल': 'l', 'एम': 'm', 'एन': 'n', 'ओ': 'o', 'पी': 'p', 'क्यू': 'q', 'आर': 'r', 'एस': 's', 'टी': 't', 'यू': 'u', 'वी': 'v', 'डब्ल्यू': 'w', 'एक्स': 'x', 'वाई': 'y', 'जेड': 'z'}}.items()}
SAME = [set('bv'), set('kc'), set('cs'), set('js'), set('jg'), set('pf'), set('td'), set('cj'), set('nm'), set('hg'), set('fv'), set('kg'), set('bp')]

BLOCKS = {'te': 0xc00, 'ml': 0xd00, 'kn': 0xc80, 'ta': 0xb80}
def deva(text):
    """Any of the six languages in Devanagari letters, and one letter for the long and the short e and o."""
    for a, b in (('റ്റ', 'ട്ട'), ('ന്റ', 'ന്ട'), ('ൻറ', 'ന്ട'), ('ൽ', 'ല്'), ('ൻ', 'ന്'), ('ർ', 'ര്'), ('ൺ', 'ണ്'), ('ൾ', 'ള്')): text = text.replace(a, b)
    text = ''.join(next((chr(ord(c) - b + 0x900) for b in BLOCKS.values() if b <= ord(c) < b + 0x70), c) for c in text)
    return text.translate(str.maketrans('ऎऒॆॊऩऱऴ', 'एओेोनरल', '\u200c\u200d'))

def sounds(word):
    """The consonants of a word, in English or in Devanagari letters."""
    if re.search('[a-z]', word, re.I):
        w = word.lower()
        for a, b in (('tion', 'sn'), ('sch', 's'), ('ph', 'f'), ('ch', 'c'), ('sh', 's'), ('th', 't'), ('ck', 'k'), ('x', 'ks'), ('qu', 'kv'), ('q', 'k'), ('w', 'v'), ('z', 'j'), ('dge', 'j')): w = w.replace(a, b)
        w = re.sub(r'c(?=[eiy])', 's', re.sub(r'c(?![eiy])(?!$)', 'k', w) if 'ch' not in word.lower() else w)
        out = [c for c in w if c in 'bcdfghjklmnprstvy']
    else: out = [SOUND[c] for c in word if c in SOUND]
    out = [c for c in out if c not in 'yhv'] or out                                 # often silent or left out
    return ''.join(c for i, c in enumerate(out) if not i or c != out[i - 1])

def apart(a, b):
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        old, row[0] = row[0], i
        for j, y in enumerate(b, 1): old, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, old + (0 if x == y else .4 if {x, y} in SAME else 1))
    return row[-1]

def spelled(word):
    """एचडीएफसी is HDFC read letter by letter."""
    word = word.replace('्', '').replace('ि', 'ी').replace('ु', 'ू').replace('इ', 'ई')
    m = re.match('(?:' + '|'.join(sorted(LETTERS, key=len, reverse=True)) + ')+', word)
    return ''.join(LETTERS[x] for x in re.findall('|'.join(sorted(LETTERS, key=len, reverse=True)), m[0])) if m else ''

HARD = str.maketrans('dbg', 'tpk')                       # Tamil writes d and t, b and p, g and k with the same letter
def has_name(name, out):
    """Each word of a name has to be there, as it is or by its sound."""
    if name == 'Reserve Bank of India' and re.search('रिजर्व बैंक|रिज़र्व बैंक|रिझर्व्ह बँक|റിസർവ് ബാങ്ക|ರಿಸರ್ವ್ ಬ್ಯಾಂಕ|ரிசர்வ் வங்கி', out): return True
    low = out.lower(); text = deva(out); words = re.findall(r'[\u0900-\u097f]+', text)
    joined = words + [a + b for a, b in zip(words, words[1:])] + [a + b + c for a, b, c in zip(words, words[1:], words[2:])]
    for w in re.findall(r"[A-Za-z0-9]+", name):
        if (w.lower() in GENERIC and w.lower() != name.lower()) or re.search(r'(?<![a-z0-9])' + w.lower() + r'(?![a-z0-9])', low): continue
        want = sounds(w)
        if w.isupper() and len(w) <= 6 and any(l.translate(HARD).startswith(w.lower().translate(HARD)) for x in joined if (l := spelled(x))): continue
        if want and any(min(apart(want, s), apart(want, s[:len(want)])) <= (.4 if len(want) < 3 else .8 if len(want) < 5 else 1.4) for x in joined if (s := sounds(x))): continue
        return False
    return True

LATIN = re.compile(r"[A-Za-z][A-Za-z.&'’-]*")
def leftovers(en, out, common=()):
    """English words that were not translated. Short forms in capitals and names from the headline may stay."""
    have = set(LATIN.findall(en)); extra = [w for w in LATIN.findall(out) if w not in have and not (w.isupper() and w in en.upper())]
    return extra or [w for w in LATIN.findall(out) if w.islower() and w != 'vs' or not w.isupper() and w.lower() in common]

# ---------- words with two meanings, where the model took the wrong one ----------
SENSE = [(r'\bstrikes?\b', r'സമര|പണിമുടക്ക|ಮುಷ್ಕರ|வேலைநிறுத்த|வேலை நிறுத்த|हरताळ|संपा|संप(?![ऀ-ॿ])|हड़ताल|హర్తాళ|సమ్మె', r'\b(?:workers?|union|unions|employees|staff|bank strike|bandh|unpaid)\b'), (r'\b(?:crude|oil|fuel|gasoline|distillate) (?:stocks|stockpiles|inventories)\b', r'ഓഹരി|ಷೇರು|பங்கு|शेअर|शेयर|स्टॉक(?!पाइल)|షేర్|స్టాక్(?!పైల్)', None),
         (r'\bflag(?:s|ged)?\b', r'പതാക|ಧ್ವಜ|ಬಾವುಟ|கொடி(?!ய)|झेंड|झंड|ध्वज|జెండా', r'national flag|tricolou?r'), (r'\btank(?:s|ed)?\b', r'ടാങ്ക|ಟ್ಯಾಂಕ|டேங்க்|தொட்டி|टँक|टाकी|टैंक|ట్యాంక', r'think tank|storage|tanks? (?:battalion|regiment)'), (r'\bminutes\b', r'മിനിറ്റ|ನಿಮಿಷ|நிமிட|मिनिट|मिनट|నిమిష', r'\b\d+ minutes'),
         (r'\bfootprints?\b', r'കാൽപ്പാട|ಹೆಜ್ಜೆಗುರುತ|தடம்|पाऊलखुण|पदचिन्ह|पदचिह्न|పాదముద్ర', r'carbon'), (r'\bweigh(?:s|ed|ing)?\b', r'वजन|వెయిట్|బరువ', None), (r'\bbets?\b', r'सट्टा', None), (r'\bbonds?\b', r'बंधन|బంధ', None), (r'\byields?\b', r'വിളവ|விளைச்சல்|उत्पादन|पैदावार|उपज', r'crop|farm'),
         (r'\binterest\b', r'താൽപ്പര്യ|താല്പര്യ|ಆಸಕ್ತಿ|ஆர்வ|स्वारस्य|रुचि|दिलचस्पी|ఆసక్తి', r'interest in'), (r'\bbear(?:s|ish)?\b|\bbulls?\b', r'കരടി|കാള|ಕರಡಿ|ಗೂಳಿ|கரடி|காளை|अस्वल|भालू|भालु|बैल|ఎలుగు|ఎద్దు', None)]
SENSE += [(r'\bmines?\b', r'खदान|खाण|खनि|గను|గని(?!ం)|ಗಣಿ|ಖನಿ|ഖനി|சுரங்க', r'coal|ore|copper|gold|iron|zinc|chile|mining|miner|shutdown|output|lithium|bauxite|company|mines ministry'), (r'\bfuel(?:s|led)?\b', r'எரிபொருள்|ഇന്ധന|ಇಂಧನ|ఇంధన|ईंधन|इंधन', r'fuel (?:price|crunch|cost|demand|stock|inventor|suppl|cess|tax|export|sale|retail|oil|station|duty|shortage)|(?:jet|aviation|diesel|petrol|clean|fossil|crude|cooking|nuclear|bio)[ -]?(?:\w+ )?fuel|energy|LNG|gas'), (r'\b[Bb]ills\b.*\b[Aa]uction|\b[Tt](?:reasury )?-?[Bb]ills?\b', r'ಮಸೂದೆ|மசோதா|विधेयक|బిల్లుల చట్ట', None), (r'\bGift Nifty\b', r'பரிச|उपहार|भेट|ಉಡುಗೊರೆ|സമ്മാന|బహుమతి', None), (r'\brecord date\b', r'विक्रमी|சாதனை|റെക്കോർഡ് ഉയര', None), (r'\barms\b', r'हथियार|शस्त्र|ఆయుధ|ആയുധ|ಶಸ್ತ್ರ|ஆயுத', r'weapon|military|defen[cs]e|war|army'), (r'\bsurrenders?\b', r'आत्मसमर्पण|లొంగి|കീഴടങ്ങ|ಶರಣಾ|சரணடை|शरण', r'army|militant|police|court')]
def wrong_sense(en, out): return any(re.search(a, en, re.I) and re.search(b, out) and not (c and re.search(c, en, re.I)) for a, b, c in SENSE)

# ---------- credit ratings: BBB is not BB, and A1+ is not A1 ----------
GRADE = re.compile(r'(?<![\w&])(AAA|AA|A|BBB|BB|B|C|D)([1-4]?)([+-]?)(?![\w&])')
SPOKEN = {'A': '(?:ए|अे)', 'B': 'ब[िी]', 'C': 'स[िी]', 'D': 'ड[िी]'}
def same_grades(en, out):
    if not re.search(r'\brat(?:ing|ings|ed)\b|crisil|icra|\bcare\b|\bind\b|acuit', en, re.I): return True
    text = deva(out)
    for l, n, sign in GRADE.findall(re.sub(r'\bA (?=[a-z])', '', en)):
        own = '[ .-]?'.join(SPOKEN[c] for c in l); more = {'+': r' ?(?:\+|प्लस्?)', '-': r' ?(?:-|मा[इय]नस|म[ैा]इ?नस)्?', '': r'(?! ?(?:\+|प्लस|मा[इय]नस|मैनस))'}[sign]
        if not re.search(rf'(?<![A-Za-z]){l}{n}{more}(?![A-Za-z\d])', text) and not re.search(rf'(?<![\u0900-\u097f]){own} ?{n}{more}(?![\u0900-\u097f\d])', text): return False
    return True

def problems(en, out, lang, names=(), common=()):
    """What is wrong with a translation, in words. An empty list means that it may be shown."""
    bad = []
    own = '\u0900-\u097f' if lang not in BLOCKS else f'{chr(BLOCKS[lang])}-{chr(BLOCKS[lang] + 0x7f)}\u0964'
    if not re.search(f'[{own}]', out): return ['not translated']
    if not same_numbers(en, out): bad.append('numbers')
    if len(PERCENT.findall(en)) != len(PERCENT.findall(out)): bad.append('per cent')
    if not same_money(en, out): bad.append('money')
    if not same_way(en, out, lang): bad.append('up or down')
    if not same_not(en, out, lang): bad.append('not')
    bad += ['name: ' + n for n in names if not has_name(n, out)]
    for index, n in re.findall(r'\b(Nifty|BSE|S&P) (50|100|200|500)\b', en):                 # the number belongs to the name of the index
        if not re.search({'Nifty': 'Nifty|निफ्टी|నిఫ్టీ|നിഫ്റ്റി|ನಿಫ್ಟಿ|நிஃப்டி', 'BSE': 'BSE|बीएसई|బీఎస్ఈ|బిఎస్ఇ|బీఎస్ఇ|ബിഎസ്ഇ|ಬಿಎಸ್ಇ|பிஎஸ்இ', 'S&P': 'S ?& ?P|पी|పి|పీ|പി|ಪಿ|பி'}[index].join(('(?:', ')')) + rf'[ -]?{n}(?!\d)', out) or re.search(rf'\d {n}(?!\d)', out): bad.append(f'{index} {n}')
    if not same_grades(en, out): bad.append('rating')
    if wrong_sense(en, out): bad.append('wrong meaning')
    if re.search(f'[^\u0000-\u024f{own}\u200b-\u206f\u20a0-\u20bf]', out): bad.append('strange letters')
    if leftovers(en, out, common): bad.append('left in English')
    if not .35 < len(out) / len(en) < 2.8: bad.append('length')
    return bad
