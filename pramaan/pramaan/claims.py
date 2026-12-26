"""Splits text into single claims and sorts them into facts, opinions, predictions and assumptions."""
import re

from . import models
from .numbers import find_dates, find_quantities
from .schemas import Claim

_ABBREVIATION = re.compile(r"\b(?:mr|mrs|ms|dr|prof|st|vs|etc|inc|ltd|co|corp|no|rs|sr|jr|gen|sen|rep|gov|e\.g|i\.e|u\.s|u\.k|[a-z])\.$", re.I)
_VERB = (r"(?:is|are|was|were|has|have|had|will|would|rose|fell|said|says|grew|cut|cuts|raised|raises|posted|reported|approved|announced|"
         r"declined|dropped|gained|jumped|closed|opened|opens|won|signed|plans?|expects?|\w{3,}ed)")
_SPLIT = re.compile(rf";\s+|,?\s+(?:while|whereas|but)\s+|,?\s+and\s+(?=(?:(?:the|its|a|an)\s+)?(?:[\w&'-]+\s+){{1,4}}?{_VERB}\b)", re.I)
_ASSUMPTION = re.compile(r"^\s*(?:if|assuming|suppose|supposing|provided that|in case|were)\b|\bassum(?:e|es|ing|ption)\b|\bhypothetical", re.I)
_PREDICTION = re.compile(r"\b(?:will|won't|shall|going to|(?:is|are|was|were) (?:expected|likely|set|poised|projected|forecast|slated|due|tipped) to|"
                         r"(?:expects?|forecasts?|predicts?|projects|sees|anticipates?|estimates?)\b.*\b(?:to|will|by|in)|(?<!till )(?<!until )(?<!in )(?<!by )(?<!from )(?<!since )may(?! \d)|might|could|"
                         r"target price|price target|outlook|next (?:week|month|quarter|year)|by (?:FY)?20[3-9]\d|likely to|set to|to (?:rise|fall|grow|hit|reach|launch|open))\b", re.I)
_OPINION = re.compile(r"\b(?:i|we) (?:think|believe|feel|hope|suspect)\b|\b(?:should|must|ought|best|worst|great|terrible|awful|amazing|beautiful|"
                      r"excellent|disappointing|attractive|worrying|unfair|wonderful|horrible|sadly|unfortunately|arguably|perhaps|seems?|appears?|"
                      r"too (?:cheap|expensive|high|low|late)|too good|deserves?|stocks? to (?:buy|sell)|buy or sell|worth (?:buying|it))\b", re.I)
_SPEAKER = re.compile(r"\b(?:i|we|my|our|you|your|let's)\b", re.I)
_SAID = re.compile(r"(?:according to|as per|said by)\s+(?P<a>(?:the\s+)?[A-Z][\w&.'-]*(?:\s+(?:of|and|for|the)?\s*[A-Z][\w&.'-]*){0,5})|"
                   r"(?P<b>[A-Z][\w&.'-]*(?:\s+(?:of\s+|and\s+)?[A-Z][\w&.'-]*){0,5})\s+(?:said|says|told|announced|claims?|claimed|stated)\b")
_QUESTION = re.compile(r"\?\s*$|^(?:what|why|how|who|when|where|which|should|can|is|are|do|does|did|will)\b[^.]*\?", re.I)
_LOWER_JOIN = {"of", "and", "for", "the", "&"}
_NOT_NAMES = set("""the a an this that these those it he she they we i in on at for from with and but or if as by to of after before when while
its his her their our how why what who which where here there is are was were has have had will would can could may might should
monday tuesday wednesday thursday friday saturday sunday january february march april may june july august september october november december
rs inr usd fy q1 q2 q3 q4 new old also more most some many all no not according shares stock stocks market markets update watch live""".split())
_ACRONYMS = {"rbi": "reserve bank of india", "sebi": "securities and exchange board of india", "nse": "national stock exchange",
             "bse": "bombay stock exchange", "ecb": "european central bank", "fed": "federal reserve", "bls": "bureau of labor statistics",
             "sbi": "state bank of india", "tcs": "tata consultancy services", "ril": "reliance industries", "lic": "life insurance corporation",
             "uk": "united kingdom", "us": "united states", "eu": "european union", "imf": "international monetary fund",
             "cci": "competition commission of india", "l&t": "larsen toubro", "hul": "hindustan unilever", "boe": "bank of england"}


def sentences(text):
    parts, out = re.split(r"(?<=[.!?])[\"'”’)]*\s+(?=[\"'“‘(]?[A-Z0-9₹$])|\n+", text), []
    for part in parts:
        part = part.strip()
        if part and out and _ABBREVIATION.search(out[-1]):
            out[-1] += " " + part
        elif part:
            out.append(part)
    return out


def split_claims(sentence):
    """Split a sentence that states several things. A part with no subject of its own stays with the one before."""
    pieces, last = [], 0
    for m in _SPLIT.finditer(sentence):
        left, right = sentence[last:m.start()].strip(" ,;"), sentence[m.end():].strip(" ,;")
        if len(left.split()) >= 4 and len(right.split()) >= 4 and re.search(rf"\b{_VERB}\b", left, re.I) and re.search(rf"\b{_VERB}\b", right, re.I):
            pieces.append(left)
            last = m.end()
    return pieces + [sentence[last:].strip(" ,;")]


def entities(text):
    """Names in the text, by capital letters. Headlines In Title Case give weaker results."""
    found, run = [], []

    def close():
        while run and run[-1].lower() in _LOWER_JOIN:
            run.pop()
        if run and not (len(run) == 1 and (run[0].lower() in _NOT_NAMES or len(run[0]) < 2)):
            name = " ".join(run)
            if name not in found:
                found.append(name)
        run.clear()

    for token in re.findall(r"[A-Za-z][\w&.'’-]*|\d[\d.,]*%?|[^\w\s]", text):
        word = re.sub(r"['’]s$", "", token).strip(".'’-")
        if word[:1].isupper() and not (word.lower() in _NOT_NAMES and not run):
            run.append(word)
        elif run and word.lower() in _LOWER_JOIN:
            run.append(word)
        else:
            close()
        if token.endswith(("'s", "’s")):
            close()
    close()
    return found


def name_keys(name):
    """Words that identify a name, with common short forms written out, so that RBI meets Reserve Bank of India."""
    words = re.findall(r"[\w&]+", name.lower())
    keys = set()
    for w in words:
        keys |= {w} | set(_ACRONYMS.get(w, "").split())
    return {k for k in keys if k not in _LOWER_JOIN and len(k) > 1} - {"ltd", "limited", "inc", "corp", "company", "bank", "india", "group", "plc", "ai", "ipo", "ceo",
                                                                      "backed", "led", "owned", "based", "linked"}  # EQT-backed and Carlyle-backed share no name


def shared_names(claim, evidence):
    """Share of the claim's names that the evidence also mentions. None when the claim has no names."""
    names = [k for k in (name_keys(e) for e in entities(claim)) if k]
    if not names:
        return None
    words = set(re.findall(r"[\w&]+", evidence.lower()))
    for w in list(words):
        words |= set(_ACRONYMS.get(w, "").split())
    long_form = evidence.lower()
    words |= {short for short, long in _ACRONYMS.items() if long in long_form}
    return sum(bool(k & words) for k in names) / len(names)


def rule_kind(text):
    if _ASSUMPTION.search(text):
        return "assumption"
    if _QUESTION.search(text):
        return "question"
    if _PREDICTION.search(text):
        return "prediction"
    return "opinion" if _OPINION.search(text) else None


def describe(texts):
    """Turn single statements into Claim records."""
    texts = [t for t in texts if t.strip()]
    if not texts:
        return []
    scores = models.predict("claim_type", models.embed(texts))  # columns: unimportant fact, fact to check, not a fact
    found = []
    for text, score in zip(texts, scores):
        numbers, dates = find_quantities(text), [d for d, *_ in find_dates(text)]
        # The model learned from debates, where "not a fact" mostly means a speaker's own view. In headlines it is not
        # reliable alone, so it only decides when somebody speaks for themselves.
        kind = rule_kind(text) or ("opinion" if score[2] > 0.5 and not numbers and _SPEAKER.search(text) else "fact")
        said = _SAID.search(text)
        found.append(Claim(
            text=text, kind=kind, check_worthy=round(float(score[1]), 3),
            needs_check=kind == "fact" and len(text.split()) >= 4,
            attributed_to=(said["a"] or said["b"]) if said else None,
            entities=entities(text), quantities=numbers, dates=dates))
    return found


def extract_claims(text):
    return describe([c for s in sentences(text) for c in split_claims(s)])
