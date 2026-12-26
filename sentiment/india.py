"""Fixed rules for India, applied before the model. A rule says who it is about and what happened, so the page can show the reason.

Prices and rates are read by what a move means for India, not by whether the word sounds good: India buys most of its oil,
so "oil prices fall" is good news here. Gold and metals are left neutral, because India both buys and produces them.
"""
import re

UP = r'''ris(?:e|es|en|ing)|rose|jump\w*|surg\w+|soar\w*|spik\w+|climb\w*|gain(?:s|ed|ing)?|rall(?:y|ies|ied)|firms?|firmed|firmer|higher|high|highs|harden\w*|
accelerat\w+|quicken\w*|widen\w*|swell\w*|entrenched|sticky|persistent|elevated|costlier|hik(?:e|es|ed|ing)|increas\w+|rais(?:e|es|ed|ing)|worsen\w*|strengthen\w*|recover\w*|rebound\w*|appreciat\w+|tops?|up'''
DOWN = r'''falls?|fell|falling|fallen|drop\w*|declin\w+|slid(?:e|es|ing)?|slip\w*|slump\w*|plung\w+|plummet\w*|tumbl\w+|sinks?|sank|eas(?:e|es|ed|ing)|cool\w*|soften\w*|lower|low|lows|
cut|cuts|cutting|slash\w*|narrow\w*|shrink\w*|shrank|moderat\w+|retreat\w*|los(?:e|es|ing)|lost|loss(?:es)?|dip\w*|crash\w*|weak\w*|cheaper|softer|slow(?:s|ed|ing)?|depreciat\w+|below|down'''
UP, DOWN = (s.replace('\n', '') for s in (UP, DOWN))
MOVE = re.compile(rf'\b(?:(?P<up>{UP})|(?P<down>{DOWN}))\b(?!-)', re.I)
STOP = re.compile(r'[;:?!|]|, |\. | [–—-] |\b(?:as|after|amid|while|but|despite|with|for|before|ahead|due|because|since|over|when|if|may|might|could|will|likely|to|on|and|can)\b', re.I)

# (what the reader sees, the thing, sentiment when it rises, when it falls)
THINGS = [
    ('Oil price', r'crude(?: oil)?(?: prices?| futures)?|oil(?: prices?)?|brent(?: crude)?', 'negative', 'positive'),
    ('Gas price', r'(?:lng|gas) prices?|(?:european|asian) gas', 'negative', 'positive'),
    ('Inflation', r'(?:core |retail |wholesale |food |headline |consumer )?inflation|cpi|wpi|food prices|price pressures?|inflation(?:ary)? pressures?', 'negative', 'positive'),
    ('Bond yields', r'(?:bond|treasury|u\.?s\.?|10-year|g-sec|gilt) yields?', 'negative', 'positive'),
    ('Deficit', r'(?:fiscal|trade|current account|budget) deficit', 'negative', 'positive'),
    ('Unemployment', r'unemployment(?: rate)?|jobless (?:rate|claims)', 'negative', 'positive'),
    ('Interest rates', r'repo rate|interest rates?', 'negative', 'positive'),
    ('Rupee', r'(?:indian )?rupee', 'positive', 'negative'),
    ('Dollar', r'(?:u\.?s\.? )?dollar(?: index)?', 'neutral', 'neutral'),
    ('Metal price', r'(?:gold(?: and silver)?|silver|copper|zinc|alumini?um|nickel|platinum)(?: (?:prices?|rates?|futures))?', 'neutral', 'neutral'),
]
THINGS = [(n, re.compile(rf'(?<![\w-])(?:{t})(?![\w-])', re.I), u, d) for n, t, u, d in THINGS]
# "Oil" and "gold" are also parts of names: Oil India, gold loans.
NAMES = re.compile(r'\b(?:oil (?:india|marketing|and natural gas|companies|firms|tankers?|imports?|exports?|refiner\w*|stocks|shares|minist\w+|block|field)|(?:indian|castor|palm|soya|soy|mentha|sunflower|mustard|edible|vegetable|hindustan|bharat) oil|oil ?&|(?:sri lankan|pakistani|nepalese) rupee|gold (?:loans?|etfs?|bonds?|funds?|reserves?|imports?)|copper (?:mine|demand)|hindustan (?:zinc|copper))\b', re.I)

MARKET = re.compile(r'\b(?:sensex|nifty|stocks?|shares?|markets?|equities|index|indices|bourses|wall street|d-street)\b', re.I)

# Events, most telling first. Each is (what the reader sees, pattern, sentiment).
EVENTS = [
    ('Official notice', r'^(?:reserve bank of india \(.*directions|auction of|.*government (?:stock|securities).*auction|government stock|reserve money|notice of ofac|additions and revisions|money market operations|.*weekly statistical supplement|rbi bulletin)', 'neutral'),
    ('Truce refused or ended', r'(?:dismiss\w*|reject\w*|refus\w+|end of|ends?|ended|violat\w+|break\w*|collapse\w*)\W+(?:\S+\s+){0,5}?(?:truce|ceasefire|peace (?:deal|plan|talks))|(?:truce|ceasefire|peace talks?) (?:ends?|ended|collapse\w*|expire\w*|breaks? down|fails?)', 'negative'),
    ('Truce or trade agreement', r'(?:trade (?:truce|deal|pact|agreement)|truce|ceasefire|peace deal|peace agreement)\W+(?:\S+\s+){0,3}?(?:exten\w+|agreed|signed|holds?|holding|reached|lifts?|lifted|boosts?)|(?:agree\w*|extend\w*|sign\w*|reach\w*|clinch\w*|seal\w*|conclude\w*)\W+(?:\S+\s+){0,5}?(?:trade (?:truce|deal|pact|agreement)|truce|ceasefire|peace deal|fta)\b', 'positive'),
    ('No military action', r'(?:no (?:immediate )?(?:plan\w* for )?(?:further )?|rules out (?:immediate )?|calls? off )(?:military )?(?:action|strikes?|attack)', 'positive'),
    ('Attack or war', r'\b(?:air ?strikes?|drone strikes?|missile|bomb(?:s|ed|ing)|(?:deadly|israeli|russian|u\.?s\.?|iranian|resumes?) strikes?|strikes? (?:kills?|on|across|hits?)|(?:ship|tanker|vessel|base|militant|terror) attacks?|attacks? on (?:\S+ ){0,3}(?:base|ship|tanker|vessel|port)|struck (?:\S+ ){0,2}(?:port|at)|(?:tanker|ship|vessel)s? (?:\S+ )?(?:struck|explo\w+|seized)|(?:blockade|clos\w+) (?:of )?(?:the )?(?:strait of )?hormuz|escalat\w+)\b', 'negative'),
    ('Trade barrier', r'\b(?:trade war|(?:impos\w+|threat\w*|rais\w+|hik\w+|new|slaps?|steeper) (?:\S+ ){0,3}tariffs?|(?:chip|export) (?:export )?(?:curbs?|controls?|restrictions?)|warns? of (?:retaliation|chaos)|offshoring)\b', 'negative'),
]
EVENTS += [
    ('New order or contract', r'\b(?:bags?|bagged|secures?|secured|wins?|won)\b (?:[^\s,;:]+ ){0,6}?(?:orders?|contracts?)\b(?! (?:case|dispute|against))', 'positive'),
    ('Tax, penalty or legal demand', r'^(?!.*\b(?:quash\w*|sets? aside|relief|drop\w*|stay\w*|waive\w*|withdr\w+)\b).*\b(?:gst|tax|customs|excise) (?:demand|penalty)\b', 'negative'),
    ('Security incident', r'\b(?:cyber ?attack|cyber scare|cyber (?:security )?incident|data breach|security (?:event|breach))\b(?! (?:fears?|waves?|stocks?|shares?|insurance))', 'negative'),
    ('Tension', r'\btensions? (?:high|ris\w+|escalat\w+|flar\w+|mount\w*|soar\w*)\b', 'negative'),
]
EVENTS = [(n, re.compile(p, re.I), s) for n, p, s in EVENTS]

# Company announcements are written in set phrases.
FILING = [
    ('Rumour denied', r'\brumou?rs?\b[^.]*\b(?:social media|circulat\w+)|\b(?:posts?|reports?|news)\b[^.]{0,120}\b(?:baseless|unfounded|factually incorrect)\b', 'neutral'),
    ('Insolvency plan', r'\bapprov\w+[^.]{0,60}\bresolution plan', 'neutral'),
    ('Rating watch ended', r'\b(?:resolved|removed)\b[^.]{0,30}\brating watch with negative', 'neutral'),
    ('New order or contract', r'\b(?:receiv|secur|bagg)\w*[^.]{0,40}\bletters? of (?:award|intent|acceptance)\b', 'positive'),
    ('Order in its favour', r'(?:court|tribunal)[^.]{0,60}\bstayed\b|\bstayed the\b|\brevok\w+ the (?:termination|suspension)|in fav(?:ou)?r of the company|favou?rable order|(?:demand|penalty|order|proceedings?|notice)[^.]{0,80}\b(?:nullified|quashed|set aside|withdrawn|dropped|deleted|annulled|waived)|(?:dropped|quashed|set aside|deleted|withdr[ae]wn?)[^.]{0,40}\b(?:demand|penalty|order|proceedings|notice)', 'positive'),
    ('Rating raised', r'(?:upgrad\w+|raised|improved)[^.]{0,120}\b(?:ratings?|outlook)|(?:ratings?|outlook)[^.]{0,160}\bupgrad\w+', 'positive'),
    ('Rating cut', r'downgrad\w+|ratings?[^.]{0,160}(?:negative outlook|watch with negative)', 'negative'),
    ('Rating unchanged', r'(?:re-?affirm\w*|affirm\w*|assigned)[^.]{0,160}\bratings?|ratings?[^.]{0,200}(?:re-?affirm\w*|affirm\w*|assigned)', 'neutral'),
    ('Tax, penalty or legal demand', r'(?:order|demand|notice|intimation)[^.]{0,220}\b(?:tax|gst|cgst|penalty|customs|excise|labour|income tax)\b|\bpenalty (?:of|was|has)|levy\w* a penalty|show cause notice|(?:tax|gst) (?:demand|order)', 'negative'),
    ('Regulator or investigators', r'\b(?:search (?:proceeding|and seizure|operation)|inspection and search|raid|prohibit\w* the sale|prohibition order|provisional attachment|administrative warning|warning letter|complete response letter|form 483|import alert|insolvency|default(?:ed|s)? (?:on|in)|fraud|fire (?:broke|incident|accident)|cyber\w*|security (?:event|incident|breach)|data breach)\b', 'negative'),
    ('Operations stopped', r'\b(?:discontinu\w+|shut ?down|suspen\w+|terminat\w+|clos(?:ure|ed) of|strike|lock-?out)\b[^.]{0,60}\b(?:operations?|plant|store|production|contract|order|agreement|unit)', 'negative'),
    ('New order or contract', r'\b(?:letter of (?:award|intent|acceptance)|notification of award|work order|purchase order(?! placed)|(?:secur|bagg|w[io]n|award|receiv|obtain)\w*[^.]{0,60}\b(?:contract|orders?) (?:worth|valued|from(?! [^.]{0,80}\b(?:tribunal|court|commissioner|director|nclt|nclat|sebi|department|registrar of companies)\b)|for|aggregating|of|amounting))', 'positive'),
    ('New capacity', r'\b(?:commercial (?:operation|production)|commenc\w+ (?:of )?(?:commercial|production|operations)|commission(?:ed|ing) of)\b', 'positive'),
    ('Bonus, buyback or dividend', r'\b(?:bonus (?:issue|shares?)|buy-?back of|(?:declar|recommend|approv)\w*[^.]{0,40}dividend)\b', 'positive'),
    ('Insider buying', r'\b(?:promoter|managing director|chairman)\b[^.]{0,90}\b(?:purchased|bought|acquired)\b[^.]{0,60}(?:open market|shares)', 'positive'),
]
FILING = [(n, re.compile(p, re.I), s) for n, p, s in FILING]
ROUTINE = re.compile(r'\b(?:record date|newspaper|trading window|analysts?|stock options?|esop|employee stock|clarification|errata|commercial paper|company secretary|resign\w*|appoint\w*|exchange has sought|regulation 10|loss of share|duplicate)\b', re.I)


def moves(title):
    """The first thing of THINGS that is said to move, as (name, sentiment, words)."""
    names = [m.span() for m in NAMES.finditer(title)]
    found = []
    for name, thing, up, down in THINGS:
        for m in thing.finditer(title):
            if any(a <= m.start() < b for a, b in names): continue
            if MARKET.search(title[:m.start()]): continue          # "Stocks fall as oil rises" is about stocks: the model reads it
            if near := re.search(r'\b(softer|lower|cheaper|falling|easing|weaker|higher|rising|costlier|soaring|surging|firmer)\s+$', title[:m.start()], re.I):
                found.append((m.start(), name, down if MOVE.fullmatch(near[1])['down'] else up, near[1] + ' ' + m[0])); continue
            rest = title[m.end():]; cut = STOP.search(rest); part = rest[:cut.start()] if cut else rest
            v = MOVE.search(part) if len(part) < 90 and not re.search(r'\btrims?\b', part, re.I) else None
            if v: words = title[m.start():m.end() + v.end()]
            elif name in ('Inflation', 'Interest rates', 'Deficit'):    # "cuts repo rate", "easing inflation"
                before = title[max(0, m.start() - 24):m.start()]; v = None
                for v in MOVE.finditer(before): pass
                if v and STOP.search(before[v.end():]): v = None
                words = title[max(0, m.start() - 24) + v.start():m.end()] if v else ''
            if v: found.append((m.start(), name, up if v['up'] else down, words.strip()))
    return min(found)[1:] if found else None


def rule(title, text='', filing=False):
    """(sentiment, reason, the words) or None when no rule fits and the model has to read it."""
    if filing:
        t = f'{title} {text}'
        if re.search(r'\b(?:errata|corrigendum|typographical)\b', t, re.I): return 'neutral', 'Routine notice', ''
        if re.search(r'announcement under regulation 30 of sebi \(lodr\)\W*$', t, re.I): return 'neutral', 'Routine notice', ''     # nothing but the law's name
        for name, rx, s in FILING:
            if m := rx.search(t): return s, name, m[0]
        return ('neutral', 'Routine notice', '') if ROUTINE.search(t) else None
    for name, rx, s in EVENTS[:1]:
        if m := rx.search(title): return s, name, m[0]
    if m := moves(title): return m[1], m[0], m[2]
    for name, rx, s in EVENTS[1:]:
        if m := rx.search(title): return s, name, m[0]
    return None
