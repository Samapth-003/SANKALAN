"""Company announcements in Hindi, Telugu and Marathi. They are longer than headlines, so each sentence is translated and checked by itself.
A sentence that is not safe to show stays in English, between the translated ones."""
import re

SHORT = r'(?:Mr|Mrs|Ms|Dr|Shri|Sh|Smt|M/s|Messrs|Rs|Re|Ref|No|Nos|Pvt|Ltd|Co|Corp|Inc|Pte|vs|viz|i\.e|e\.g|w\.e\.f|approx|Prof|CA|CS|Adv|St|Reg|Sr|Jr|Gen|Col|Hon|FY|F|[A-Z])'
END = re.compile(r'(?<=[.!?])\s+(?=["(\'₹]?[A-Z0-9])')

def sentences(text):
    """Cuts at the end of a sentence, but not after Mr. or Rs."""
    out = []
    for part in END.split(text.strip()):
        if out and re.search(r'(?:^|[\s(.])' + SHORT + r'\.$', out[-1]): out[-1] += ' ' + part
        else: out.append(part)
    return out

# Words of the filings that the model takes literally, and forms that the checks cannot compare. In plain words before translating.
MONTHS = 'January February March April May June July August September October November December'.split()
def day(m): return f'{int(m[1])} {MONTHS[int(m[2]) - 1]} {m[3]}' if 1 <= int(m[2]) <= 12 and 1 <= int(m[1]) <= 31 else m[0]
PLAIN = [(r'(?<![\w./-])(?<![Nn]umber )(?<![Nn]o )(?<![Nn]o\. )(\d\d?)[./-](\d\d?)[./-](20\d\d)(?![\w/-])', day), (r'\bINR\.? ?(?=\d)', 'Rs. '), (r'(?<=\d) ?/-', ''), (r'\b[Uu]pto\b', 'up to'), (r'\bw\.e\.f\.?', 'with effect from'),
         (r'\b[Mm]aterial (?=price|movement|event|information|change|development|impact|effect)', 'significant '), (r'\b([Pp]rice) [Mm]ovement\b', r'\1 change'), (r'\b([Tt]riggered|[Cc]aused|[Ii]nfluenced) (this|the) movement\b', r'\1 \2 change'),
         (r'\b[Oo]rder[ -][Ii]n[ -][Oo]riginal\b', 'original order'), (r'\b[Ee]xercise [Pp]rice\b', 'fixed purchase price'), (r'\b([Uu]pon|[Tt]o|[Oo]n|[Oo]f)( the)? exercise of\b', r'\1\2 use of'), (r'\bexercised (?=their|his|her|stock|options)', 'used '),
         (r'\b[Tt]he (?:total |aggregate |cash |purchase )?consideration (?=for|is|was|of|amounts|paid)', 'the amount paid '), (r'\b[Pp]aid[ -]up\b', 'paid'), (r'\b[Ss]hort [Pp]ayment\b', 'underpayment'), (r'\b[Ss]uperannuat(?:ion|ing)\b', 'retirement'), (r'\bhas superannuated\b', 'has retired'),
         (r'\bdrops (the )?(?=proceeding|demand|penalt|show)', r'cancels \1'), (r'\b(has been|have been|was|were|been) dropped\b', r'\1 cancelled'), (r'\bdropp(?:ed|ing) (?=the (?:proceeding|demand|penalt)|proceeding|demand)', 'cancelled '),
         (r'\breaffirmed\b', 'kept unchanged'), (r'\b[Pp]ostal [Bb]allot\b', 'vote by post'), (r'\b[Ii]ntimat(?:es|ed) (?=the|that|about|to|its|a\b)', 'informs about ')]
PLAIN[-1:] = [(r'\battributable to\b', 'related to'), (r'\b[Rr]ead with\b', 'and'), (r'\bPlease find (?:attached|enclosed)(?: herewith)?(?: the| an?)?\b', 'Attached is the'), (r'\bQE (?=[A-Z\d])', 'the quarter ended '), (r'\b[Rr]ock detachment struck\b', 'falling rock injured'), (r'\bstruck (?=an? |the |\w+ (?:worker|employee|people|person|member))', 'hit '),
              (r'\bdebt ?/ ?interest carrying instruments\b', 'debt securities'), (r'\b([Dd]ebt|[Ii]nterest[ -]carrying|[Ff]inancial) instruments?\b', r'\1 securities'), (r'\b([Tt]he|[Tt]hese) instruments\b', r'\1 debt securities'), (r'\b[Ii]nterest frequency is (monthly|quarterly|yearly|annual)\b', r'interest is paid on a \1 basis'),
              (r'\bfrom this exercise\b', 'from this'), (r'\bexercise (?=an? |its |their )', 'use '), (r'\bretired (?:on|upon|due to) superannuation\b', 'retired'), (r'\b[Oo]vernight (?=MCLR)', 'one-day '), (r'\bMarginal Cost of Funds Based Lending Rates?\b(?: \(MCLR\))?', 'MCLR lending rates'), (r'\b([Tt]he|[Tt]his) instrument (?=is|has|was)', r'\1 debt security '), (r'\b[Rr]e-?lodge?ment\b', 'resubmission'), (r'\bshut ?down\b', 'switched off'), (r'\b[Ss]tep-?down\b', 'indirect'), (r'(?<![Cc]ertificate of )\b[Ii]ncorporation of (?=[A-Zaits])', 'formation of '), (r'\b(was|were|is|been) incorporated (in|on|as|under)\b', r'\1 newly formed \2'),
              (r'\b[Ii]ntimates that\b', 'informs that'), (r'\b[Ii]ntimated that\b', 'informed that'), (r'\b[Ii]ntimates (?=the|its|an?\b)', 'gives notice of '), (r'\b[Hh]as intimated (?=the|its|an?\b)', 'has given notice of ')]
def plain(sentence):
    for a, b in PLAIN: sentence = re.sub(a, b, sentence)
    return sentence[:1].upper() + sentence[1:]

def alone(sentence):
    """Not a whole sentence: the source cuts off long texts, and then the last one ends with Mr. or with 'interest of Rs.'"""
    return bool(re.search(r'(?:^|\s)(?:(?:Mr|Mrs|Ms|Dr|Rs|Shri|Sh|Smt|No)\.?|Re\.|Ref\.|(?:Mr|Mrs|Ms|Dr|Shri|Smt)\.? [A-Z]\.?)$', sentence) or re.fullmatch(r'[\d\W]*', sentence))

def mark(text):
    """A short number for a text, the same as stamp() in the page's app.js: does this translation belong to this text?"""
    h = 0; b = text.encode('utf-16-le')
    for i in range(0, len(b), 2): h = (h * 31 + b[i] + 256 * b[i + 1]) & 0xffffffff
    return h

def whole(parts, done, sure):
    """The announcement again: the translated sentences, and in English those that were not safe. '' if none was."""
    good = {s for s in parts if not alone(s) and done[s]['text'] and done[s]['sure'] >= sure}
    return ' '.join(done[s]['text'] if s in good else s for s in parts) if good else ''
