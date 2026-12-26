"""Decide which items to publish: likely true, and about something that affects the team.

These are warning signs, not proof. Every decision carries its reasons, so that a
person can see why an item was left out and overrule it.
"""
import re
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

TRUST_START = {"high": 75, "medium": 50, "low": 25}
PUBLISH_AT = 60   # credibility needed to be published
REJECT_BELOW = 35  # below this an item is treated as likely fake
SAME_STORY_DAYS = 5

STOP = set("""a an and are as at be been but by can could did do does for from had has have how if in into is it its
may more new no not of on or our out over said says she he than that the their them they this to up was we were what
when which who why will with would you your after about before just now all also amid""".split())

HYPE = re.compile(
    r"you won.t believe|shocking|jaw.?dropping|mind.?blowing|what happens next|this one (?:weird )?trick|"
    r"doctors hate|gone viral|goes viral|miracle|secret they|blows? up the internet", re.I)
PRESSURE = re.compile(
    r"share (?:this )?before|before (?:it.s|it is|this is|this gets) (?:deleted|removed|taken down)|"
    r"they don.t want you to know|media (?:won.t|will not|refuses to) (?:tell|report|cover)|"
    r"forward(?:ed)? (?:this )?to (?:everyone|all)|wake up,? (?:people|sheeple)|100% (?:true|proven|guaranteed)", re.I)
FALSE_CLAIM = re.compile(
    r"\b(false|fake|hoax|misleading|untrue|debunk\w*|fabricated|doctored|no evidence|not true|scam|satire|"
    r"altered|pants on fire|didn.t|did not|never)\b", re.I)


def words(text):
    """The words that carry meaning, with simple endings removed."""
    found = set()
    for word in re.findall(r"\w+", text.lower()):
        if len(word) < 2 or word in STOP:
            continue
        if word.isascii() and len(word) > 3:
            word = re.sub(r"(?<=\w{3})(?:ing|ed|es|s)$", "", word)
            word = re.sub(r"([bdfglmnprst])\1$", r"\1", word)  # banned -> bann -> ban
        found.add(word)
    return found


def same_story(a, b, share=0.5):
    """True when two headlines have enough words in common."""
    common = len(a & b)
    return common >= 3 and common / min(len(a), len(b)) >= share and common / len(a | b) >= share * 0.6


def _when(item):
    return datetime.fromisoformat(item["published"] or item["found"])


class Similar:
    """Finds headlines about the same story without comparing every pair."""

    def __init__(self, items):
        self.items = {i["id"]: i for i in items}
        self.bags = {i["id"]: words(i["title"]) for i in items}
        self.when = {i["id"]: _when(i) for i in items}
        self.index = defaultdict(set)
        for id, bag in self.bags.items():
            for word in bag:
                self.index[word].add(id)

    def to(self, item, days=SAME_STORY_DAYS):
        bag, when = self.bags[item["id"]], self.when[item["id"]]
        shared = Counter(id for word in bag for id in self.index[word])
        return [self.items[id] for id, n in shared.items()
                if n >= 3 and self.items[id]["source"] != item["source"]
                and abs(when - self.when[id]) <= timedelta(days=days) and same_story(bag, self.bags[id])]


def finder(phrases):
    """A whole-word search for any of the phrases, so that 'AI' does not match 'said'."""
    phrases = sorted({p.strip() for p in phrases if p.strip()}, key=len, reverse=True)
    return re.compile(r"(?<!\w)(?:" + "|".join(map(re.escape, phrases)) + r")(?!\w)", re.I) if phrases else None


def relevance(item, finders, filing=False):
    """Return [(topic name, matched words)] for the topics that this item touches."""
    # Company filings quote SEBI rules in nearly every text, so only their titles count.
    text = item["title"] if filing else item["title"] + " . " + item["summary"]
    hits = []
    for name, wanted, ignored in finders:
        found = list({w.lower(): w for w in wanted.findall(text)}.values())
        if found and not (ignored and ignored.search(text)):
            hits.append((name, found[:4]))
    return hits


def credibility(item, source, others, checks, now=None):
    """Return (score 0-100, verdict, reasons). Verdict: ok, unsure or fake."""
    now = now or datetime.now(timezone.utc)
    trust = source["trust"]
    score = TRUST_START[trust]
    reasons = [f"{source['name']} is set to {trust} trust"]
    text = item["title"] + " " + item["summary"]

    if others:
        score += min(len(others), 2) * 15
        reasons.append("Also reported by " + ", ".join(sorted(others)))
    elif trust != "high" and source["kind"] == "news":
        reasons.append("No other website on your list reports this")
    if PRESSURE.search(text):
        score -= 35
        reasons.append("Pushes people to share it or claims a cover-up")
    if HYPE.search(text):
        score -= 15
        reasons.append("Uses clickbait wording")
    letters = [c for c in item["title"] if c.isalpha()]
    if len(letters) > 15 and sum(c.isupper() for c in letters) / len(letters) > 0.6:
        score -= 10
        reasons.append("Headline is mostly in capitals")
    if re.search(r"[!?]{2,}", item["title"]) or item["title"].count("!") > 1:
        score -= 10
        reasons.append("Headline uses repeated ! or ? marks")
    if not item["published"]:
        score -= 5
        reasons.append("No publication date")
    elif datetime.fromisoformat(item["published"]) > now + timedelta(days=1):
        score -= 20
        reasons.append("Dated in the future")
    score = max(0, min(100, score))
    if checks:
        score = min(score, 10)
        reasons.append("A fact-checker disputes a similar claim: " + checks[0]["title"])
    verdict = "ok" if score >= PUBLISH_AT else "fake" if score < REJECT_BELOW else "unsure"
    return score, verdict, reasons


def judge_all(items, sources, topics, now=None):
    """Add score, verdict, reasons, topics, status and duplicates to every item."""
    by_id = {s["id"]: s for s in sources}
    items = [i for i in items if i["source"] in by_id]
    similar = Similar(items)
    finders = [(t["name"], finder(t["keywords"]), finder(t.get("ignore", []))) for t in topics]
    news = [i for i in items if by_id[i["source"]]["kind"] != "checker"]

    for item in news:
        source = by_id[item["source"]]
        alike = similar.to(item, 30)
        twins = [o for o in alike if by_id[o["source"]]["kind"] == "news" and by_id[o["source"]]["trust"] != "low"
                 and by_id[o["source"]]["site"] != source["site"]
                 and abs(similar.when[o["id"]] - similar.when[item["id"]]) <= timedelta(days=SAME_STORY_DAYS)]
        against = [c for c in alike if by_id[c["source"]]["kind"] == "checker"
                   and FALSE_CLAIM.search(c["title"] + " " + c["summary"])]
        item["score"], item["verdict"], item["reasons"] = credibility(
            item, source, {by_id[t["source"]]["name"] for t in twins}, against, now)
        item["check_url"] = against[0]["url"] if against else None
        item["topics"] = relevance(item, finders, source["kind"] == "filings")
        item["also"] = []
        if item.get("choice") in ("publish", "hide"):
            item["status"] = "published" if item["choice"] == "publish" else "hidden"
        elif not item["topics"]:
            item["status"] = "off_topic"
        else:
            item["status"] = {"ok": "published", "unsure": "unsure", "fake": "fake"}[item["verdict"]]

    # Hiding a story hides it everywhere. Otherwise the next website's copy would take its place.
    for item in news:
        if (item["status"] in ("published", "unsure") and not item.get("choice") and by_id[item["source"]]["kind"] == "news"
                and any(o.get("choice") == "hide" and by_id[o["source"]]["kind"] == "news" for o in similar.to(item))):
            item["status"] = "hidden"

    # One entry per story: keep the most credible version and name the other websites.
    kept, told = set(), set()
    for item in sorted((i for i in news if i["status"] == "published"),
                       key=lambda i: (i.get("choice") == "publish", i["score"], similar.when[i["id"]]), reverse=True):
        # Two filings by one company look alike but are separate announcements.
        again = (item["source"], item["title"].lower())
        if again in told and item.get("choice") != "publish":
            item["status"] = "duplicate"  # one website, one headline, two addresses
            continue
        lead = next((o for o in similar.to(item) if o["id"] in kept and by_id[o["source"]]["kind"] == "news"
                     and by_id[item["source"]]["kind"] == "news"), None)
        if lead and item.get("choice") != "publish":
            item["status"] = "duplicate"
            lead["also"].append({"name": by_id[item["source"]]["name"], "url": item["url"]})
        else:
            kept.add(item["id"])
            if by_id[item["source"]]["kind"] == "news":
                told.add(again)
    return news
