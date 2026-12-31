"""Understanding a story: what kind of event it reports, about whom, and whether the market has already reacted."""

import json
import re
from functools import cache
from pathlib import Path

_INSIDE = Path(__file__).resolve().parent / "files"  # after pip install; in the repository the folders are beside the package
ROOT = _INSIDE if _INSIDE.is_dir() else _INSIDE.parent.parent

_PLACES = r"\biran|\bisrael|\bhamas\b|\bhezbollah|\bhouthi|\bgaza\b|\bukrain|\blebanon|\btehran\b|\bhormuz\b|\bred sea\b"
_FIGHTING = r"attack|strikes?\b|struck|troops|sanction|retaliat|escalat|truce|peace|conflict|talks|tension|military|action|hostilit|clash|bomb|fighting|offensive|crisis"

# Kinds of event that can reach the whole market. The order matters: the first match in the title is the main one.
MARKET_EVENTS: dict[str, str] = {
    "rbi_policy": r"repo rate|monetary policy committee|\bmpc\b|rbi (?:monetary )?policy|credit policy|rbi (?:rate|cuts?|hikes?|holds?|keeps?|raises?|pauses?)|(?:rate (?:cut|hike|pause)s? by rbi)",
    "budget_tax": r"union budget|\bbudget (?:20\d\d|session|day|speech)|interim budget|finance bill|\bstt\b|securities transaction tax|capital gains? tax|\bltcg\b|\bstcg\b|gst council|corporate tax",
    "india_election": r"exit polls?|lok sabha (?:election|poll|result)|general elections?|election results?|assembly (?:election|poll)s?",
    "us_fed": r"\bfomc\b|federal reserve|\bfed\b(?! ?ex)|jerome powell|\bpowell\b|fed (?:rate|chair)",
    "us_data": r"\bus (?:cpi|inflation|jobs|payrolls?|gdp|retail sales)|u\.s\. (?:cpi|inflation|jobs|payrolls?|gdp)|nonfarm|non-farm|\bpce\b|core inflation",
    "india_inflation": r"\bcpi\b|\bwpi\b|retail inflation|wholesale inflation|india'?s? inflation|food inflation",
    "india_growth": r"\bgdp\b|\biip\b|industrial (?:production|output)|\bpmi\b|economic growth|fiscal deficit|core sector",
    "trade_tariff": r"tariffs?\b|trade (?:war|deal|truce|pact|talks|agreement)|import dut(?:y|ies)|export (?:ban|dut(?:y|ies))",
    # The name of a country is not enough: a story can name Ukraine or Iran without being about the fighting.
    "war_security": r"(?<!trade )(?<!price )(?<!bidding )(?<!tariff )\bwars?\b(?! (?:criminals?|crimes?|veterans?|hero(?:es)?|memorials?|rooms?|chests?)\b)|missiles?|air ?strikes?|military (?:action|strike|operation)|cease-?fire|invasion|invades?|terror(?:ist)? attack|strait of hormuz|border (?:clash|tension)|geopolitical|operation sindoor|nuclear (?:test|weapon|strike|deal|talks|site|threat|programme|program)"
    rf"|(?:{_PLACES}).{{0,60}}\b(?:{_FIGHTING})|\b(?:{_FIGHTING}).{{0,60}}(?:{_PLACES})",
    "crude_oil": r"crude|\boil (?:price|prices|supply|slips?|falls?|drops?|rises?|gains?|jumps?|climbs?|surges?|settles?|spike)|\bbrent\b|\bopec",
    "health_shock": r"covid|coronavirus|lockdown|(?<!since )(?<!since the )(?<!post-)pandemic|omicron|delta variant",
    "banking_stress": r"bank (?:collapse|failure|run|crisis)|silicon valley bank|credit suisse|moratorium|banking crisis|financial crisis",
    "sovereign_rating": r"(?:moody'?s|fitch|s&p global|s&p ratings?|\bs&p\b).{0,60}(?:india|sovereign|outlook).{0,60}(?:rating|outlook|upgrade|downgrade|gdp)|sovereign rating",
    "market_rules": r"\bsebi\b.{0,80}(?:f&o|derivativ|margin|expiry|lot size|short.?selling|insider|circular|curbs?|norms?|rules?|proposes?)|weekly expir|index rejig|index (?:rebalanc|reshuffl)",
    "foreign_flows": r"\bfpis?\b|\bfiis?\b|foreign (?:portfolio )?(?:investors?|inflows?|outflows?|funds?)",
    "rupee": r"\brupee\b|forex reserves?|usd/inr",
    "bond_yields": r"bond yields?|treasury yields?|\bg-?secs?\b|10-year|india bonds?|gilt",
    "global_markets": r"wall street|\bnasdaq\b|dow jones|\bdow\b|s&p 500|asian (?:shares|stocks|markets)|global (?:markets|stocks|shares|equities|cues)|world stocks|us stocks|\bem stocks|emerging markets?|\bnikkei\b|european shares",
    "monsoon": r"\bmonsoon\b|el ni[nñ]o",
    "central_bank_other": r"\brbi\b|reserve bank|\becb\b|bank of (?:japan|england)|\bboj\b|\bpboc\b",
}

# Kinds of event about one company.
COMPANY_EVENTS: dict[str, str] = {
    "regulatory_or_fraud": r"fraud|\bscam\b|probe|raids?\b|show.?cause|penalt(?:y|ies)|\bfine[ds]?\b|\bban(?:s|ned)?\b|\bcbi\b|enforcement directorate|\bed\b (?:raid|summon|probe|attach)|hindenburg|short.?seller|whistle|irregularit|default(?:s|ed)?\b|insolvency|\bnclt\b|tax (?:demand|notice)|lawsuit|sues?\b|court|usfda|warning letter|form 483|accounting lapse|bribery|indict",
    "results": r"\bq[1-4]\b|quarter(?:ly)?\b|net profit|\bpat\b|profit (?:rises?|falls?|jumps?|drops?|surges?|declines?|up|down|zooms?)|earnings|results?\b|net loss|\bebitda\b|revenue (?:rises?|up|grows?|falls?)",
    "business_update": r"(?:sales|deliveries|output|production|volumes?) (?:rises?|falls?|up|down|grows?|jumps?|declines?|drops?|surges?|in )|auto sales|guidance|business update|\baum\b|deposits? (?:grow|rise)|advances (?:grow|rise)|price hike|hikes? prices?|cuts? prices?|raises? prices?|tariff hike",
    "deal_or_split": r"acqui(?:re|res|red|sition)|merger|demerger|\bmerges?\b|amalgamat|takeover|joint venture|buys? .{0,30}stake|stake (?:buy|purchase|sale)|divest|hive off|spin.?off",
    "block_or_stake_sale": r"block deal|bulk deal|offload|sells? .{0,30}(?:stake|shares)|\bofs\b|offer for sale|lock-in|promoters? (?:sell|pledge)",
    "management_change": r"resign|steps? down|appoint|new (?:ceo|md|cfo|chairman)|successor|\bquits?\b|re-?appoint",
    "payout_or_capital": r"dividend|bonus (?:issue|share)|buy.?back|stock split|rights issue|\bqip\b|raise(?:s)? (?:rs|₹|funds|\$)|fund.?rais|\bncds?\b|bonds? issue",
    "order_or_launch": r"\border\b|orders worth|contract|\bbags?\b|\bwins?\b|\bpartner|\bmou\b|launch(?:es|ed)?|unveil|to invest|capex|new plant|expansion|ties? up|collaborat",
    "broker_view": r"target price|\brating\b|brokerages?|upgrade[sd]?|downgrade[sd]?|overweight|underweight|\bbuy\b.{0,30}(?:rating|call)|jefferies|morgan stanley|goldman|\bclsa\b|nomura|motilal|bernstein|\bubs\b|macquarie",
    "disruption": r"accident|\bfire\b|outage|strike\b|shut ?down|crash(?:es|ed)? (?:kills|site)|explosion|recall|grounded|cyber.?attack|data breach|flight cancell?ations?",
}

# The story tells of a move that has already happened, or of chart levels and tips. It is not a new cause.
_MOVED = r"(?:jump|surge|rall|soar|zoom|gain|climb|rise|rose|fall|fell|drop|slip|slide|slump|plunge|tank|crash|tumble|sink|sank|shed|decline|end|settle|close|open|hit|scal|spurt|advance|retreat|up|down|higher|lower)\w*"
MARKET_REPORT = re.compile(
    r"(?:sensex|nifty|market|markets|indices|d-?street|dalal street)\b.{0,50}\b" + _MOVED
    + r"|\b(?:shares?|stocks?|scrips?)\b.{0,40}\b" + _MOVED + r"\b.{0,40}(?:\d|%|high|low|circuit)"
    + r"|^(?!.*\b(?:tariffs?|tax(?:es)?|dut(?:y|ies)|levy|cess|gst|rates?|yields?|inflation|gdp|prices?)\b).*\b" + _MOVED + r" up to \d+(?:\.\d+)?%"      # "A and B fall up to 5%" is about shares without the word
    + r"|(?:52|fifty.two).?week|upper circuit|lower circuit|record high|all.time high|market (?:wrap|update|live|close|closing|ahead)"
    + r"|little changed|\bpaise\b|early trade|\bsubdued\b|(?:trades?|trading) flat"
    + r"|(?:top|biggest|worst) .{0,20}(?:gainers?|losers?)|stock market (?:live|update|today|highlights)|closing bell|share market|m-?cap|market cap(?:italisation)?|bloodbath"
    + r"|gold (?:and silver )?(?:price|rate|declines?|rises?|gains?)|silver (?:price|rate)|(?:petrol|diesel)",
    re.I,
)
TIPS = re.compile(
    r"stocks? to (?:watch|buy|sell|track)|trade setup|trading (?:guide|ideas?|strategy)|technical|chart|breakout|resistance|support (?:at|for|level|seen|zone)|f&o|option(?:s)? (?:data|strategy)|\bvwap\b|\bmacd\b|\brsi\b|crossover|multibagger|top picks?|should you (?:buy|sell|invest)|stocks in (?:focus|news|radar)|in focus(?! (?:as|after|on)\b)|buzzing|trending stocks?|how to|explained|key things|things to know|what to expect|wish ?lists?|market holiday|markets? closed|podcast|podcasts?|wealth (?:creators?|destroyers?)|stock (?:ideas?|picks?|recommendations?)|(?:buy|sell) or (?:sell|hold|buy)|do you own|returns? in|outlook for|market prediction|strategy",
    re.I,
)
ROUTINE_FILING = re.compile(
    r"trading window|newspaper (?:publication|advertisement)|loss of (?:share )?certificate|duplicate (?:share )?certificate|analysts?.{0,20}(?:meet|call)|investor (?:meet|presentation)|book closure|compliance certificate|regulation (?:74|7\(3\)|40|39|30\b.{0,30}newspaper)|scrutini[sz]er|voting results|annual general meeting|shareholding pattern|\besop\b|esps?|postal ballot|record date|change (?:in|of) (?:address|registrar)|secretarial|board meeting intimation|general updates?|copy of",
    re.I,
)
# Regular notices of central banks, which are published every day or week.
ROUTINE_OFFICIAL = re.compile(
    r"statistical supplement|\bauctions?\b|reserve money|money supply|treasury bills?|money market operations|bulletin|enforcement actions?|approval of application|invites? (?:public )?comment|banknotes?|directions under section|(?:rbi|reserve bank of india) imposes monetary penalt|statistical tables|customer service|working paper",
    re.I,
)
# What a central bank must do, and not only be named with, before its news can reach the whole market.
CENTRAL_BANK_ACTS = re.compile(
    r"interest rates?|(?:policy|key|benchmark|bank|deposit|lending|borrowing) (?:rates?|costs?)|\brates?\b.{0,20}\b(?:cut|hike|unchanged|hold)|\b(?:cuts?|hikes?|raises?|holds?|keeps?|lowers?)\b.{0,20}\brates?\b|basis points|\bbps\b"
    r"|cash reserve|\bcrr\b|\bslr\b|reserve ratio|liquidity|open market operation|\bomo\b|quantitative (?:easing|tightening)"
    r"|capital (?:adequacy|buffers?|norms?|rules?|requirements?)|risk weights?|provisioning|credit risk|large exposures?|lending (?:norms?|rules?|curbs?|limits?)",
    re.I,
)
# RBI's rules for one kind of institution carry a set title. Rules on lending, capital or liquidity can still move the banks.
RBI_DIRECTIONS = re.compile(r"^reserve bank of india \((?!.*(?:commercial banks|lending|capital|liquidity|reserve ratio|risk|provision)).*\bdirections\b", re.I)
# A permission for one firm, or a duty on one product that does not concern India.
ONE_FIRM = re.compile(r"\b(?:gets?|got|receives?|wins?|secures?|given)\b.{0,40}\b(?:nod|approval|licen[cs]e|permission|clearance)\b", re.I)
ONE_PRODUCT = re.compile(r"\bsafeguard\b|\banti-?dumping\b|\bcountervailing\b", re.I)
# A central bank gives its own decision a plain title. Who publishes it says whose decision it is.
POLICY_NOTICE = re.compile(r"^monetary policy decisions?$|monetary policy statement|^governor[’']?s statement\b", re.I)
ABROAD = re.compile(r"\b(?:uk|u\.k\.|britain|british|us|u\.s\.|america[n]?|china|chinese|japan|japanese|germany|german|france|french|euro(?: ?zone| area)?|europe(?:an)?|ecb|spain|russia[n]?|pakistan|sri lanka|bangladesh)\b", re.I)
INDIA_NAMED = re.compile(r"\bindia|\brbi\b|\bcentre\b|\bnirmala\b|\bmodi\b|\brupee\b", re.I)
IPO = re.compile(r"\bipos?\b|\bgmp\b|grey market|anchor investors?|listing (?:gain|day|price)|makes? .{0,20}debut|\bdrhp\b|subscri(?:bed|ption)", re.I)

SURPRISE = re.compile(r"surpris|unexpected|emergency|shock|sudden|unscheduled|out.of.turn|beats? estimates?|miss(?:es)? estimates?|above estimates?|below estimates?|first time (?:in|since)|highest (?:in|since)|lowest (?:in|since)", re.I)
HEDGED = re.compile(r"\b(?:may|might|could|likely|expected to|expects?|mulls?|plans? to|considering|considers|reportedly|sources|proposes?|proposal|draft|rumou?rs?|speculation|hopes?|fears?|expectations?|ahead of|preview|seeks? (?:details|information|clarity)|sounds? out|will .{0,40}\?)\b|\?$", re.I)

_MARKET = {k: re.compile(v, re.I) for k, v in MARKET_EVENTS.items()}
_COMPANY = {k: re.compile(v, re.I) for k, v in COMPANY_EVENTS.items()}


@cache
def _names() -> list[tuple[str, re.Pattern[str], re.Pattern[str] | None]]:
    data = json.loads((ROOT / "config" / "companies.json").read_text(encoding="utf-8"))
    out = []
    for symbol, names in data["names"].items():
        # Short names such as ITC or BEL are only matched in capitals, because "bel" and "titan" are also words.
        pattern = re.compile("|".join(rf"(?<![\w&]){re.escape(n)}(?![\w&])" if len(n) < 5 else rf"(?<!\w){re.escape(n)}" for n in names))
        others = data["not_the_same"].get(symbol)
        out.append((symbol, pattern, re.compile("|".join(map(re.escape, others))) if others else None))
    return out


def companies(text: str) -> list[str]:
    """Index members that the text names, in the order in which they appear."""
    found = []
    for symbol, pattern, others in _names():
        cleaned = others.sub(" ", text) if others else text
        if m := pattern.search(cleaned):
            found.append((m.start(), symbol))
    return [s for _, s in sorted(found)]


def _market_kinds(text: str) -> list[str]:
    found = [k for k, p in _MARKET.items() if p.search(text)]
    if ABROAD.search(text) and not INDIA_NAMED.search(text):
        # Growth, inflation, taxes and bonds of another country are news about markets abroad.
        there = {"india_growth", "india_inflation", "budget_tax", "india_election", "bond_yields"}
        if there & set(found):
            found = [k for k in found if k not in there] or ["global_markets"]
    return found


def read(title: str, summary: str = "", bank: str | None = None) -> dict:
    """What the story is about. The title decides; the summary is used only when the title names no event.

    bank is the kind of event that a policy decision is when a central bank itself publishes the story."""
    title, summary = title.strip(), summary.strip()
    who = companies(title)
    market = _market_kinds(title)
    decision = bool(bank and POLICY_NOTICE.search(title))
    if decision and bank not in market:
        market.insert(0, bank)
    company = [k for k, p in _COMPANY.items() if p.search(title)]
    from_summary = False
    if not market and not who and summary:
        who = companies(summary[:300])[:3]
        market = _market_kinds(summary[:300])
        from_summary = bool(who or market)
    if who and not company and summary:
        company = [k for k, p in _COMPANY.items() if p.search(summary[:300])]
    text = f"{title} {summary}"
    if ROUTINE_FILING.search(title) or (ROUTINE_FILING.search(text) and not market and not company):
        form = "routine_filing"
    elif ROUTINE_OFFICIAL.search(title) and not who:
        form = "routine_filing"
    elif TIPS.search(title):
        form = "tips"
    elif IPO.search(title):
        form = "ipo"
    elif MARKET_REPORT.search(title):
        form = "market_report"
    else:
        form = "event"
    return {
        "form": form,
        "companies": who,
        "market_events": market,
        "company_events": company if who else [],
        "surprise": bool(SURPRISE.search(title)),
        "hedged": bool(HEDGED.search(title)),
        "from_summary": from_summary,
        "narrow": bool(RBI_DIRECTIONS.search(title) or (market == ["central_bank_other"] and ONE_FIRM.search(title)) or (market == ["trade_tariff"] and ONE_PRODUCT.search(title) and not INDIA_NAMED.search(title))),
        "bank_only_named": market == ["central_bank_other"] and not who and not decision and not CENTRAL_BANK_ACTS.search(title),
        "bank_notice": bank == "central_bank_other" and not decision and market == [bank] and not who,
    }
