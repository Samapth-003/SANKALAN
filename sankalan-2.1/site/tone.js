// The built-in sentiment reader, without any outside service. It runs in the reader's own browser.
// Each update reads the sentiment of every item beforehand (folder sentiment/) and stores it as tone. The word lists below
// are for items without one. Neither says anything about a price.
self.TONE = (() => {
'use strict';
// [pattern, weight]. Longer phrases come first, and a stretch of text is counted once.
const LIST = s => s.trim().split('\n').flatMap(l => { const i = l.indexOf(': '), w = l.slice(0, i); return l.slice(i + 2).split(', ').map(p => [p, +w]); });
const PAIRS = [...LIST(`
0: falls? (?:under|within|on|due), positive pay, profit sharing, profit and loss, loss of share certificates?, loss of certificates?, growth fund, risk management, dispute resolution, debt funds?, debt securities, gains? tax, war memorial, record date, share certificates?, fall due, risk factors?, no impact, credit rating agency, strike price, default option, war room
2: letter of award, snaps? (?:\\S+ ){0,2}(?:slide|losing streak|loss(?:es)?), dropped? (?:all )?(?:the )?(?:allegations|charges|proceedings|demand), positive order, favou?rable order, (?:order|demand|penalty) (?:was |has been |is |stands )?(?:set aside|quashed|dropped|deleted), rating upgrade[ds]?, upgrade[ds]? (?:the |its )?(?:credit |long-term )?ratings?, (?:receiv|secur|bagg|win|won|award)\\w*(?: (?!order|notice)\\S+){0,6} (?:orders?|contracts?)(?!.{0,90}(?:commissioner|tribunal|court|tax|gst|cgst|officer|authority|sebi|department|adjudicat|penalty|customs)), record (?:high|profit|revenue|sales|production|growth), all-time high, beats? estimates, turn(?:s|ed)? profitable, returns? to profit, narrow(?:s|ed) (?:its )?loss, loss(?:es)? narrow(?:s|ed)?, inflation (?:eases|eased|cools|cooled|slows|slowed), ceasefire, peace (?:deal|agreement|talks), trade (?:deal|agreement|pact), rate cuts?, cuts? tariffs?, tariff (?:cut|relief|exemption)s?, tensions? eas\\w+, eas(?:e|es|ed|ing) tensions?, sanctions? (?:relief|lifted|eased), lifts? sanctions, bonus (?:issue|shares?)
-2: (?:rating|outlook) downgrade[ds]?, downgrade[ds]? (?:the |its )?(?:credit )?(?:ratings?|outlook), show cause notice, corporate insolvency, insolvency, liquidation, bankrupt\\w*, wilful defaulter, data (?:leak|breach)s?, cyber ?(?:attack|security incident)s?, rate hikes?, trade war, military (?:action|strikes?), record low, all-time low, misses? estimates, net loss(?:es)?, loss(?:es)? widen\\w*, widen(?:s|ed)? loss(?:es)?, forensic audit, money laundering, enforcement directorate, search and seizure, new tariffs?, tariff (?:hike|threat|increase)s?, (?:raises?|impos\\w+|threat\\w+) (?:\\S+ ){0,3}(?:tariffs?|sanctions), supply disruptions?, profit (?:falls?|fell|drops?|declin\\w+|slump\\w*), fire (?:incident|accident|broke out), disruption of operations
2: surge[sd]?, soar(?:s|ed|ing)?, rall(?:y|ies|ied), jump(?:s|ed)?, boom(?:s|ing)?, breakthrough, outperform\\w*, acquitted
0.5: approv(?:al|als|ed|es), signed, invest(?:s|ment|ments)?, support(?:s|ed)?, best, launch(?:es|ed)?, mou, record
-0.5: risks?, appeal, inspection, concerns?, pressure
1: gains?, gained, rises?, rose, rising, climb(?:s|ed)?, growth, grow(?:s|n)?, grew, profits?, profitable, improv(?:e|es|ed|ing|ement), strong(?:er|est)?, robust, resilient, boost(?:s|ed|ing)?, expan(?:d|ds|ded|ding|sion), wins?, won, success(?:ful|fully)?, recover(?:s|ed|y|ing)?, rebound(?:s|ed)?, dividends?, buyback, upgrade[ds]?, awarded, commission(?:ed|ing), commence[ds]?, commencement, partnership, partners with, optimis\\w+, relief, benefits?, milestone, exceed(?:s|ed)?, higher demand, eases?, eased, infus(?:e|es|ed|ion), bags, bagged, stable outlook, reaffirmed, settle(?:d|ment), reforms?
-2: crash(?:es|ed)?, plunge[sd]?, slump(?:s|ed)?, plummet\\w*, tumble[sd]?, collapse[sd]?, fraud\\w*, scams?, default(?:s|ed)?, war, wars, attacks?, attacked, missiles?, killed, deaths?, blockade, recession, crisis, raids?, embezzle\\w*, blacklist\\w*, debarred, terminat(?:ed|ion|es), sanctions?
-1: orders? demands, demand of rs, tax demands?, loss(?:es)?, los(?:es|ing), lost, falls?, fell, falling, drops?, dropped, declin(?:e|es|ed|ing), slides?, slid, slips?, slipped, weak(?:er|ness|ens|ened)?, slow(?:s|er|ed|down|ing)?, cuts?, penalt(?:y|ies), fined, violat\\w+, non-compliance, delay(?:s|ed)?, resign(?:s|ed|ation|ations)?, demise, dispute[sd]?, litigation, lawsuit, demand notice, bans?, banned, curbs?, restrict(?:s|ed|ion|ions)?, tariffs?, warn(?:s|ed|ing)?, threat(?:s|en|ens|ened)?, fears?, worr(?:y|ies|ied), tensions?, conflict, strikes?, shortages?, tight supply, debt, stressed, probe[sd]?, investigat\\w+, arrest(?:s|ed)?, reject(?:s|ed)?, suspend(?:s|ed)?, suspension, halt(?:s|ed)?, shut(?:s|down)?, closure, withdr(?:aw|awn|ew), under ?perform\\w*, volatil\\w+, sell-?off, outage, fire, accident, wrong, negative, adverse(?:ly)?, downgrade[ds]?, limits upside`)];
const RX = new RegExp('(?<![\\w-])(?:' + PAIRS.map(p => `(${p[0]})`).join('|') + ')(?![\\w-])', 'gi');
const NOT = /\b(?:no|not|never|without|nor|deni(?:es|ed)|false|falsely|baseless|neither|rul(?:es|ed) out|avoid(?:s|ed)?|end(?:s|ed|ing)?|avert(?:s|ed)?|prevent(?:s|ed|ing)?|against|despite|dropped (?:all|the)(?:\W+\w+){0,4}|quash\w+)\b(?:\W+\w+){0,4}\W*$/i;

// What the update found: [label, the rule for India that decided, the words it found, how sure the model was from 0 to 1]. 'unsure' is shown as 'not sure'.
const stored = t => Array.isArray(t) && ['positive', 'negative', 'neutral', 'unsure'].includes(t[0]);
const plain = s => String(s || '').replace(/[|[\]*"\n]+/g, ' ').trim();
// One item: {score, label, why: [the words that decided it]}, and rule when a rule for India decided
function read(title, text, tone) {
  if (stored(tone)) {
    const [found, rule, words, sure] = tone, label = found === 'unsure' ? 'not sure' : found, size = 1 + (Number(sure) || 0) + (rule ? .5 : 0);
    return {score: label === 'positive' ? size : label === 'negative' ? -size : 0, label, why: words ? [plain(words)] : [], rule: plain(rule)};
  }
  let score = 0; const seen = new Map();
  for (const [s, k] of [[title || '', title && text ? 1.5 : 1], [text || '', 1]]) for (const m of s.matchAll(RX)) {
    const w = PAIRS[m.slice(1).findIndex(Boolean)][1], key = m[0].toLowerCase();
    if (!w || seen.has(key) || /[.;!?]/.test(m[0]) || NOT.test(s.slice(Math.max(0, m.index - 60), m.index).split(/[.;!?]\s/).pop())) continue;
    seen.set(key, w * k); score += w * k;
  }
  const label = score >= 1 ? 'positive' : score <= -1 ? 'negative' : 'neutral';
  const why = [...seen].filter(([, w]) => label === 'neutral' || (w > 0) === (score > 0)).sort((a, b) => Math.abs(b[1]) - Math.abs(a[1])).slice(0, 3).map(a => a[0]);
  return {score, label, why};
}

// ---------- the question ----------
const STOP = new Set(`a about after against all am an and any are as at be because been before being between both but by can compare compared could did different do does doing down each every explain feel feeling find for from full get give good bad had has have hello help hey hi how i if in information into is it item items its just kind know latest least less let list look market markets me mean mood more most much my name need negative neutral new news no not now of ok on one only opinion or other our out over overall please positive read reading recent reason reasons say see sentiment sentiments sentimental share shares should show so some source sources stock stocks summarise summarize summary tell than thank thanks that the their them then there these they thing think this those to today tone top up us use very view want was we week were what whats when where whether which who why will with worst best would yes yesterday you your company companies analyse analyze analysis check article articles story stories happening going affect affects impact impacts around do does limited ltd india indian buy buying sell selling hold invest tomorrow predict prediction forecast target price prices going rise fall bullish bearish mood tell`.split(' '));
const ALIAS = {'l&t': 'larsen', ril: 'reliance', hul: 'unilever', 'm&m': 'mahindra', crude: 'oil', banks: 'bank'};
const words = q => [...new Set((q.toLowerCase().match(/[a-z0-9]+(?:[&-][a-z0-9]+)*/g) || []).filter(w => w.length > 1 && !STOP.has(w)).map(w => ALIAS[w] || w))];
const TRADE = /\b(?:should (?:i|we)|buy|sell(?!-?\s?off)|invest in|target price|price target|predict\w*|forecast|tomorrow|next week|good time to|multibagger|which (?:stock|share)s?|recommend\w*|(?:will|going to)\b.*\b(?:rise|fall|up|down|crash|rally|open|gain|drop))\b/i;
const asksTrade = q => TRADE.test(q);
// How well an item answers the words of a question: [score, words found]. A company's own name or exchange code counts most.
const PLAIN = new Set('oil gold silver bank power steel energy trade finance industries global sugar coal cement gas auto pharma'.split(' '));
function match(ws, name, code, body) {
  const flat = v => ' ' + v.toLowerCase().replace(/[^a-z0-9&-]+/g, ' ') + ' ', t = flat(name + ' ' + body), n = flat(name), c = (code || '').toLowerCase();
  const got = ws.map(w => {
    const k = w.length > 4 ? w.replace(/([^s])s$/, '$1') : w, on = v => v.includes(` ${k} `) || v.includes(` ${k}s `);
    return !PLAIN.has(k) && c && (c === w || w.length > 2 && c.startsWith(w) || on(n)) ? 3 : on(t) ? 1 : 0;
  });
  return [got.reduce((a, b) => a + b, 0), got.filter(Boolean).length];
}

// ---------- the answer: items are [{name, title, text}] in the order they are numbered ----------
const many = (n, w) => `${n} ${w}`;
function answer(q, items) {
  const r = items.map((x, i) => ({...read(x.title, x.text, x.tone), i: i + 1, x})), of = l => r.filter(a => a.label === l), P = of('positive'), N = of('negative'), O = of('neutral'), U = of('not sure'), clear = items.length - U.length;
  const lead = a => { const t = (a.x.title || a.x.text || '').replace(/[*\[\]]/g, '').replace(/\s*\|\s*/g, ', '); return `${a.label[0].toUpperCase() + a.label.slice(1)} | ${a.i} | ${t.length > 150 ? t.slice(0, 148).replace(/\s+\S*$/, '') + '…' : t} | ${a.label === 'neutral' || a.label === 'not sure' ? '' : (a.rule ? a.rule + ': ' : '') + a.why.map(w => `"${w}"`).join(', ')}`; };
  const once = l => { const seen = new Set(); return l.filter(a => { const k = (a.x.title || a.x.text || '').toLowerCase(); return !seen.has(k) && seen.add(k); }); };
  const strong = l => once([...l].sort((a, b) => Math.abs(b.score) - Math.abs(a.score) || a.i - b.i));
  const mood = (p, n, all) => !all ? 'not clear' : p === n ? (p ? 'mixed' : 'neutral') : Math.max(p, n) < all * .25 ? 'mostly neutral' : p > n ? (p > 2 * n ? 'positive' : 'slightly positive') : n > 2 * p ? 'negative' : 'slightly negative';
  const tally = `${many(P.length, 'positive')}, ${many(N.length, 'negative')}${U.length ? ', ' : ' and '}${many(O.length, 'neutral')}${U.length ? ` and ${many(U.length, 'not sure')}` : ''}, from ${items.length} ${items.length === 1 ? 'item' : 'items'}.`;
  const out = [], low = q.toLowerCase();
  if (asksTrade(q)) out.push('I only read sentiment, so I cannot predict prices or suggest trades. Here is the sentiment reading instead.');
  if (items.length <= 3) return [...out, `The sentiment is **${mood(P.length, N.length, clear)}**: ${tally}`, ...r.map(lead)].join('\n');
  if (/\bcompar\w*|\b(?:each|by|per|different) (?:source|compan|sector)\w*|\bversus\b|\bvs\b/.test(low)) {
    const g = new Map(); for (const a of r) { const e = g.get(a.x.name) || [0, 0, 0, [], 0]; e[a.label === 'positive' ? 0 : a.label === 'negative' ? 1 : a.label === 'neutral' ? 2 : 4]++; e[3].push(a.i); g.set(a.x.name, e); }
    const l = [...g].sort((a, b) => b[1][3].length - a[1][3].length);
    out.push(`Overall the sentiment is **${mood(P.length, N.length, clear)}**: ${tally}`, ...l.slice(0, 10).map(([k, e]) => `- **${k}:** ${mood(e[0], e[1], e[3].length - e[4])}. ${e[0]} positive, ${e[1]} negative, ${e[2]} neutral${e[4] ? `, ${e[4]} not sure` : ''} [${e[3].slice(0, 3).join(', ')}]`));
    if (l.length > 10) out.push(`The other ${l.length - 10} have fewer items.`);
    return out.join('\n');
  }
  const neg = /\b(?:negative|worst|bad|weak\w*|risk\w*|concern\w*|bearish)\b/.test(low), pos = /\b(?:positive|best|good|strong\w*|bullish)\b/.test(low), neu = /\bneutral\b/.test(low);
  if (neg !== pos || neu && !neg) {
    const l = neg ? N : pos ? P : O, k = neg ? 'negative' : pos ? 'positive' : 'neutral';
    return [...out, l.length ? `The most ${k} items, out of ${l.length} ${k}:` : `No item here is clearly ${k}. ${tally}`, ...strong(l).slice(0, 10).map(lead)].join('\n');
  }
  out.push(`Overall the sentiment is **${mood(P.length, N.length, clear)}**: ${tally}`);
  out.push(...strong(P).slice(0, 5).map(lead), ...strong(N).slice(0, 5).map(lead), ...once(O).slice(0, 3).map(lead), ...once(U).slice(0, 3).map(lead));
  if (P.length > 5 || N.length > 5) out.push('These are the clearest ones. Ask for the most positive or the most negative to see more.');
  return out.join('\n');
}

// ---------- the layout: every answer, from this reader or an AI, becomes one story per line ----------
const ITEM = /^[\s>*•-]*\**(positive|negative|neutral|mixed|not sure)\**\s*\|\s*\[?(\d+)\]?\s*\|\s*([^|]+?)\s*(?:\|\s*(.*?)\s*\|?\s*)?$/i;
const CITE = /\[\d+(?:, ?\d+)*\](?:,? ?\[\d+(?:, ?\d+)*\])*/g;
const cites = s => (s.match(CITE) || []).length;
// A line that packs several stories together is cut into sentences, and then after each source it names.
function cut(s) {
  if (cites(s) < 2 && s.length < 220) return [s];
  return s.split(/(?<=[^A-Z.][.!?]["”']?)\s+(?=["“']?[A-Z])/).flatMap(p => {
    const out = []; let from = 0;
    for (const m of p.matchAll(CITE)) {
      const end = m.index + m[0].length, gap = p.slice(end).match(/^(?:[,;]\s*(?:and\s+|but\s+|while\s+)?|\s+and\s+)/);
      if (gap && cites(p.slice(end))) { out.push(p.slice(from, end)); from = end + gap[0].length; }
    }
    return [...out, p.slice(from)];
  }).map(x => x.trim()).filter(Boolean).map(x => x[0].toUpperCase() + x.slice(1));
}
function layout(text) {
  const out = [], groups = {}; let last = null;
  for (const raw of text.split('\n')) {
    const line = raw.trim(), m = line.match(ITEM); if (!line || /^[-|: ]+$/.test(line)) continue;
    if (m) {
      const k = m[1].toLowerCase(); if (!groups[k]) out.push(groups[k] = {kind: 'group', label: k, items: []});
      if (!groups[k].items.some(x => x.n === +m[2])) groups[k].items.push({n: +m[2], text: m[3], why: m[4] || ''}); last = null; continue;
    }
    let body = line.replace(/^#+\s*/, '').replace(/^(?:[-•*]|\d+[.)])\s+/, ''); const listed = body !== line && !/^#/.test(line);
    const many = cites(body) > 1, h = many && body.match(/^\**([^:.\["“]{3,70}):\**\s+(.+)$/);
    if (/^#/.test(line) || /^\**(?:most |mostly |strongest )?(?:positive|negative|neutral|mixed)\**:?\**$/i.test(body)) { out.push({kind: 'head', text: body.replace(/\*|:$/g, '')}); last = null; continue; }
    if (h) { out.push({kind: 'head', text: h[1]}); body = h[2]; last = null; }
    const parts = cut(body);
    if (!listed && !h && parts.length === 1) { out.push({kind: 'text', text: body}); last = null; continue; }
    if (!last) out.push(last = {kind: 'list', items: []});
    last.items.push(...parts);
  }
  const rank = ['positive', 'negative', 'neutral', 'mixed', 'not sure'], g = out.filter(b => b.kind === 'group').sort((a, b) => rank.indexOf(a.label) - rank.indexOf(b.label));
  return out.map(b => b.kind === 'group' ? g.shift() : b);
}
return {read, words, match, asksTrade, answer, layout};
})();
