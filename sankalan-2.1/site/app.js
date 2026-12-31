'use strict';
{
// The files in data/ are written by build/collect.py. This page re-reads them every minute.
const FILES = ['news', 'company', 'market', 'members', 'prices'];
const C = self.SANKALAN || {}, hosted = !!C.minutes;       // config.js: the address of the helper, and the minutes between extractions
let D = {}, member = new Map(), byQuote = {}, sources = null;

// ---------- helpers ----------
const $ = s => document.querySelector(s), main = $('#main');
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const web = u => /^https?:\/\/[\w.-]+(?:[/?#]|$)/i.test(u || '') ? esc(u) : '#';      // no names or passwords before the website's name
const IN = {timeZone: 'Asia/Kolkata'};
const clock = t => new Date(t).toLocaleTimeString('en-IN', {...IN, hour: 'numeric', minute: '2-digit'});
const date = (t, o = {day: 'numeric', month: 'short'}) => new Date(t.length === 10 ? t + 'T12:00:00+05:30' : t).toLocaleDateString('en-IN', {...IN, ...o});
const both = t => t.length === 10 ? date(t) : `${date(t)}, ${clock(t)}`;
const num = (v, d = 2) => Number(v).toLocaleString('en-IN', {minimumFractionDigits: d, maximumFractionDigits: d});
const count = (n, one, many = one + 's') => `${Number(n).toLocaleString('en-IN')} ${n === 1 ? one : many}`;
const nice = s => (/[a-z]/.test(s) ? s : s.toLowerCase().replace(/\b[a-z]/g, c => c.toUpperCase())).replace(/\s+(Limited|Ltd\.?)$/i, '');
const CAP = {L: 'Large cap', M: 'Mid cap', S: 'Small cap'};
const move = q => q.pct == null ? '<span class="mute">No earlier value yet</span>' : `<span class="${q.pct > 0 ? 'up' : q.pct < 0 ? 'down' : 'mute'}">${q.pct > 0 ? '▲' : q.pct < 0 ? '▼' : '■'} ${num(Math.abs(q.pct))}%</span>`;
const chips = (list, val, key) => list.map(([v, l, off, own]) => `<button class="chip${own ? ' own ' + own : ''}" data-set="${key}" data-val="${esc(v)}" aria-pressed="${v === val}"${off ? ' disabled' : ''}>${esc(l)}</button>`).join('');

// ---------- remembered in this browser ----------
const KEY = 'sankalan-v2';
const st = {watch: [], country: '', topic: '', body: '', outlet: '', day: '', choice: {}, linkSize: '', linkSet: 'bse', linkFind: '', lang: '', langAsked: false, read: {}};
try { for (const [k, v] of Object.entries(JSON.parse(localStorage.getItem(KEY) || '{}'))) if (typeof v === typeof st[k] && v && Array.isArray(v) === Array.isArray(st[k])) st[k] = v; } catch {}
const keep = () => { try { localStorage.setItem(KEY, JSON.stringify(st)); } catch {} };
let shown = 40, view = '', cap = '', part = '';

// ---------- one extracted item ----------
const lastRun = () => D.runs[0]?.time, first = () => D.runs.length < 2;
const flag = x => x.updated && x.updated === lastRun() ? '<span class="flag">Updated</span>' : !first() && x.seen === lastRun() ? '<span class="flag">New</span>' : '';
// A closed envelope is an item not read yet, an open one was read. Kept in this browser only.
const MAIL = ['<path d="M2 5h20v14H2z" fill="currentColor"/><path d="M2.5 6l9.5 7.5L21.5 6" fill="none" stroke="var(--under,var(--bg))" stroke-width="1.8"/>', '<path d="M2.5 9.5L12 3l9.5 6.5v11h-19zM2.5 9.5L12 16l9.5-6.5" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/>'];
const seen = x => st.read[x.id] ? ' seen' : '', say = on => on ? 'Read. Mark as unread' : 'Unread. Mark as read';
const mail = x => { const on = !!st.read[x.id]; return `<button class="mail" data-mail title="${say(on)}" aria-label="${say(on)}"><svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true">${MAIL[+on]}</svg></button>`; };
const tag = x => `data-id="${esc(x.id)}"`;
function mark(id, on) {
  if (!!st.read[id] === on) return; if (on) st.read[id] = 1; else delete st.read[id]; keep();
  for (const el of main.querySelectorAll('[data-id]')) if (el.dataset.id === id) { el.classList.toggle('seen', on); el.querySelector('.mail').outerHTML = mail({id}); }
}
const times = x => `<span><b>Extracted ${both(x.updated || x.seen)}</b></span><span>${x.time ? (x.time.slice(0, 10) > x.seen.slice(0, 10) ? 'To be published ' : 'Published ') + both(x.time) : 'Source gives no publication time'}</span>`;
// What the models found: PRAMAAN compares the story with the other sources, TARKA rates how much it could move the indices
const impact = x => x.tarkaVerdict === 'Matters' ? `TARKA: Matters, ${esc(x.tarkaSize)}, up or down` : x.tarkaVerdict === 'Watch' ? 'TARKA: Watch' : '';
const checks = x => x.pramaan || x.tarka ? `<details class="checks${x.tarkaVerdict === 'Matters' ? ' lead-story' : ''}"><summary>${impact(x) || 'Checks'}</summary>
  ${x.pramaan ? `<p><b>PRAMAAN, other sources:</b> ${esc(x.pramaan)}${x.pramaanLink ? ` <a href="${web(x.pramaanLink)}" target="_blank" rel="noopener">Read the announcement</a>` : ''}</p>` : ''}${x.tarka ? `<p><b>TARKA's rating:</b> ${esc(x.tarka)}${without() ? '' : ' <a href="#record">How far to trust it</a>'}</p>` : ''}</details>` : '';
// The headline in the reader's language (../languages). The English one always stands under it, because a translation can be wrong.
const told = x => st.lang && x.tr?.of === x.title ? x.tr[st.lang] || '' : '';
const head = x => { const t = told(x); return `<h3><a href="${web(x.url)}" target="_blank" rel="noopener"${t ? ` lang="${st.lang}"` : ''}>${esc(t || x.title)}</a></h3>${t ? `<p class="orig"><b>Machine translation.</b> Original: ${esc(x.title)}</p>` : ''}`; };
// Announcements: one file per language, loaded only for a reader who chose it. stamp() is mark() in ../languages/filings.py:
// a translation is shown only with the very text that it was made from.
const stamp = t => { let h = 0; for (let i = 0; i < t.length; i++) h = (Math.imul(h, 31) + t.charCodeAt(i)) >>> 0; return h; };
const filed = x => { const t = st.lang && D.filed?.lang === st.lang ? D.filed.items[x.id] : 0; return t && t[1] && t[0] === stamp(x.text) ? t[1] : ''; };
const said = x => { const t = filed(x); return t ? `<p class="t" lang="${st.lang}">${esc(t)}</p><details class="orig"><summary><b>Machine translation.</b> Show the English original</summary><p>${esc(x.text)}</p></details>` : `<p class="t">${esc(x.text)}</p>`; };
const newsItem = x => `<article class="item${seen(x)}" ${tag(x)}>${mail(x)}${head(x)}${x.text || x.summary ? `<p class="t">${esc(x.text || x.summary)}</p>` : ''}
  <p class="meta">${flag(x)}<span>${esc(x.source)}</span>${times(x)}</p>${checks(x)}</article>`;
function companyItem(x) {
  const m = member.get(x.nse), name = m ? nice(m[1]) : x.nse, on = st.watch.includes(x.nse);
  return `<article class="item${seen(x)}" ${tag(x)}>${mail(x)}<h3><span class="name">${esc(name)}</span>${m?.[2] ? ` <small>${CAP[m[2]]}</small>` : ''}</h3>${said(x)}<p class="meta">${flag(x)}${times(x)}
    <a href="${web(x.url)}" target="_blank" rel="noopener" aria-label="Open the filing from ${esc(name)}">Open filing</a>${m ? `<button class="star" data-watch="${esc(x.nse)}" aria-pressed="${on}">${on ? 'Watching' : 'Watch'}</button>` : ''}</p>${checks(x)}</article>`;
}
const list = (items, draw, cls = 'list') => items.length ? `<div class="${cls}">${items.slice(0, shown).map(draw).join('')}</div>${items.length > shown ? `<button class="chip more" data-more>Show ${Math.min(40, items.length - shown)} more</button>` : ''}` : '<p class="empty">Nothing extracted here in the last 3 days.</p>';

// ---------- charts ----------
function line(svg, q, axis) {
  const w = svg.clientWidth, h = svg.clientHeight, d = q.days, l = axis ? 46 : 2, b = axis ? 24 : 4, v = d.map(p => p[1]);
  if (!w || d.length < 2) return;
  let lo = Math.min(...v), hi = Math.max(...v); const pad = (hi - lo || 1) * .1; lo -= pad; hi += pad;
  const x = i => l + i / (d.length - 1) * (w - l - 8), y = n => 8 + (hi - n) / (hi - lo) * (h - 8 - b);
  const path = d.map((p, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)} ${y(p[1]).toFixed(1)}`).join('');
  let g = '';
  if (axis) {
    const raw = (hi - lo) / 3, mag = 10 ** Math.floor(Math.log10(raw)), step = [1, 2, 5, 10].map(k => k * mag).find(s => s >= raw);
    for (let n = Math.ceil(lo / step) * step; n <= hi; n += step) g += `<line x1="${l}" x2="${w}" y1="${y(n)}" y2="${y(n)}" stroke="var(--line)"/><text x="0" y="${y(n) + 4}">${esc(q.unit)}${+n.toFixed(2)}</text>`;
    g += `<text x="${l}" y="${h - 4}">${date(d[0][0])}</text><text x="${w - 8}" y="${h - 4}" text-anchor="end">${date(d.at(-1)[0])}</text>`;
  }
  svg.innerHTML = `${g}<path d="${path}" fill="none" stroke="var(--link)" stroke-width="2" stroke-linejoin="round"/><circle r="4.5" cx="${x(d.length - 1)}" cy="${y(v.at(-1))}" fill="var(--link)" stroke="var(--bg)" stroke-width="2"/><line class="c" y1="8" y2="${h - b}" stroke="var(--mute)" visibility="hidden"/>`;
  const c = svg.querySelector('.c'), tip = $('#tip');
  svg.onpointermove = e => { const r = svg.getBoundingClientRect(), i = Math.max(0, Math.min(d.length - 1, Math.round((e.clientX - r.left - l) / (w - l - 8) * (d.length - 1))));
    c.setAttribute('x1', x(i)); c.setAttribute('x2', x(i)); c.setAttribute('visibility', 'visible'); tip.textContent = `${date(d[i][0])}: ${q.unit === '%' ? num(d[i][1]) + '%' : q.unit + num(d[i][1])}`; tip.hidden = false;
    tip.style.left = Math.max(8, Math.min(innerWidth - tip.offsetWidth - 8, r.left + x(i) - tip.offsetWidth / 2)) + 'px'; tip.style.top = r.top + y(d[i][1]) - 42 + 'px'; };
  svg.onpointerleave = () => { c.setAttribute('visibility', 'hidden'); tip.hidden = true; };
}
const drawAll = () => document.querySelectorAll('svg[data-q]').forEach(s => byQuote[s.dataset.q]?.days && line(s, byQuote[s.dataset.q], 'axis' in s.dataset));
const sizes = new ResizeObserver(drawAll);
const svg = (q, cls, axis) => q?.days?.length > 1 ? `<svg class="${cls}" data-q="${esc(q.label)}"${axis ? ' data-axis' : ''} role="img" aria-label="${esc(q.label)} over the last month, from ${num(q.days[0][1])} to ${num(q.value)}"></svg>` : '';
const show = q => q.unit === '%' ? num(q.value, 3) + '%' : esc(q.unit) + num(q.value, q.group === 'fx' && q.value < 10 ? 4 : 2);
// Each currency, bond and so on keeps one colour (app.css, .c1 to .c8). The figures stay white, or black in the light theme.
const SIGN = {'US dollar': '$', Euro: '€', 'British pound': '£', 'Japanese yen (100)': '¥', 'Chinese yuan': '元', 'Euro in dollars': '€/$'};
const table = (title, qs) => qs.length ? `<table class="quotes"><caption>${title}</caption><tbody>${qs.map((q, i) => `<tr class="c${i % 8 + 1}"><th scope="row">${SIGN[q.label] ? `<i class="sign" aria-hidden="true">${SIGN[q.label]}</i>` : ''}<span class="own">${esc(q.label)}</span><small>${esc(both(q.time))}</small></th><td><b>${show(q)}</b></td><td>${move(q)}</td></tr>`).join('')}</tbody></table><p class="stamp">Extracted ${both(qs.map(q => q.seen).sort()[0])}. Change is from the previous close.${[...new Map(qs.map(q => [q.source, q.url]))].map(([n, u]) => ` <a href="${web(u)}" target="_blank" rel="noopener">Source: ${esc(n)}</a>`).join('')}</p>` : '';
const group = g => D.market.quotes.filter(q => q.group === g);

// ---------- directory of official pages, loaded when opened ----------
const directory = (set, title) => `<details data-dir="${set}"><summary>${title}</summary><div class="dir"><p>Loading…</p></div></details>`;
main.addEventListener('toggle', async e => {
  const el = e.target; if (!el.dataset.dir || !el.open) return;
  try { sources ||= await (await fetch('data/sources.json')).json(); } catch { el.lastElementChild.textContent = 'The list did not load. Close it and open it again.'; return; }
  const m = new Map(); for (const s of sources) if (s.set === el.dataset.dir) m.has(s.body) ? m.get(s.body).push(s) : m.set(s.body, [s]);
  el.lastElementChild.innerHTML = [...m].map(([b, l]) => `<div><b>${esc(b)}</b><br>${l.map(s => `<a href="${web(s.url)}" target="_blank" rel="noopener">${esc(s.page)}</a>`).join('')}</div>`).join('');
}, true);

// ---------- the panel: which collected stories matter ----------
const GROUPS = {published: ['published', ['published']], check: ['need a look', ['unsure']], fake: ['likely fake', ['fake']], other: ['other subjects, stock tips, repeats or hidden', ['off_topic', 'repeat', 'hidden']]};
const sorted = x => st.choice[x.id] || x.sort;
function panel(on, low = '') {
  const all = D.news.items.filter(x => x.sort), n = Object.fromEntries(Object.entries(GROUPS).map(([k, [, l]]) => [k, all.filter(x => l.includes(sorted(x))).length]));
  if (!all.length) return '';
  return `<section class="panel ${low}" aria-label="How the collected stories were sorted"><div class="wrap"><h2>${n.published.toLocaleString('en-IN')} of ${count(all.length, 'story', 'stories')} matter to retail traders</h2>
    <div class="split">${Object.entries(GROUPS).map(([k, [l]]) => `<a href="#stories/${k}" class="${k}${n[k] ? '' : ' none'}" style="flex-grow:${n[k]}"${on === k ? ' aria-current="true"' : ''}><i></i><b>${n[k]}</b>${l}</a>`).join('')}</div>
    <p>Market news for retail traders in India, from every story collected in the last 3 days. Sorted ${both(D.news.updated)}. This is information, not advice to buy or sell.</p></div></section>`;
}
const storyItem = x => { const now = sorted(x), mine = st.choice[x.id]; return newsItem(x).replace('</article>', `<p class="why">${mine ? (mine === 'hidden' ? 'You hid this story.' : 'You published this story.') + ' ' : ''}${x.why.map(w => esc(w) + '.').join(' ')}${x.check ? ` <a href="${web(x.check)}" target="_blank" rel="noopener">Read the fact-check</a>` : ''}${x.also.length ? ` Also at ${x.also.map(([w, u]) => `<a href="${web(u)}" target="_blank" rel="noopener">${esc(w)}</a>`).join(', ')}.` : ''}
  <button class="star" data-pick="${esc(x.id)}" data-as="${mine ? '' : now === 'published' ? 'hidden' : 'published'}">${mine ? 'Undo' : now === 'published' ? 'Hide' : 'Publish'}</button></p></article>`); };

// ---------- before the market opens: the news since the last close that could move the indices ----------
// Until the close, the opening is today's. After it, the next one.
function opening(now = new Date()) {
  const here = new Date(+now + 198e5).toISOString(), today = here.slice(0, 10);
  let day = here.slice(11, 16) < '15:30' ? today : shift(today, 1); while (closed(day)) day = shift(day, 1);
  let last = shift(day, -1); while (closed(last)) last = shift(last, -1);
  return {day, last, from: Date.parse(last + 'T15:30:00+05:30'), to: Date.parse(day + 'T09:15:00+05:30')};
}
function morning() {
  const w = opening(), long = d => date(d, {weekday: 'long', day: 'numeric', month: 'short'}), opened = Date.now() >= w.to;
  const since = D.news.items.filter(x => { const at = Date.parse(x.time?.length > 10 ? x.time : x.seen); return sorted(x) === 'published' && at > w.from && at <= w.to && !(x.time?.length === 10 && x.time < w.last); });
  const points = x => (/ NIFTY /.test(x.tarkaSize) ? 1e6 : 0) + (parseFloat(x.tarkaSize?.replace(/[^\d.]/g, '')) || 0);     // NIFTY points first, then Bank Nifty's
  const hit = since.filter(x => x.tarkaVerdict === 'Matters').sort((a, b) => points(b) - points(a)), watch = since.filter(x => x.tarkaVerdict === 'Watch').length;
  const support = x => x.pramaanLink ? ', matched by an announcement of the company' : /Supported by /.test(x.pramaan) ? ', also reported by another source' : /No other website/.test(x.pramaan) ? ', not confirmed by another source' : '';
  return `<section class="morning" aria-label="Before the market opens"><h2>Before the market ${opened ? 'opened' : 'opens'} on ${long(w.day)}</h2>
    <p class="stamp">News since the close on ${long(w.last)} that could move the indices, as rated by TARKA, a program of this site. The sizes are typical moves, up or down. TARKA cannot say which way prices will go, and its ratings of market-wide news are not proven yet.${without() ? '' : ' <a href="#record">See its track record</a>.'}</p>
    ${hit.length ? `<ol>${hit.slice(0, 5).map(x => `<li class="note${seen(x)}" ${tag(x)}>${mail(x)}${head(x)}<p><b>${esc(x.tarkaSize)}</b>${support(x)}</p><p class="meta"><span>${esc(x.source)}</span><span>${x.time ? 'Published ' + both(x.time) : 'Extracted ' + both(x.seen)}</span></p></li>`).join('')}</ol>`
    : `<p class="empty">${Date.parse(D.news.updated) <= w.from ? 'No news has been read since the close yet.' : opened ? 'No story was rated Matters.' : 'No story is rated Matters so far.'}</p>`}
    ${hit.length > 5 || watch ? `<p class="stamp">${hit.length > 5 ? `${hit.length - 5} more rated Matters. ` : ''}${watch ? `${watch} rated Watch.` : ''}</p>` : ''}</section>`;
}

// ---------- pages ----------
const BODY = {'Reserve Bank of India': 'c4', SEBI: 'c3', 'Press Information Bureau': 'c2'};
const news = page => D.news.items.filter(x => x.page === page);
const tally = (items, f) => { const n = {}; for (const x of items) for (const k of f(x)) n[k] = (n[k] || 0) + 1; return Object.entries(n).sort((a, b) => b[1] - a[1]); };
// PPAC's monthly averages, the current month last
const means = m => m.length ? `Average so far in ${esc(m.at(-1)[0])}: $${num(m.at(-1)[1])}${m.length > 1 ? `, in ${esc(m[0][0])}: $${num(m[0][1])}` : ''}. ` : '';
// Without the NSE (../nse.txt) TradingView's free frames (keep the links to TradingView, the condition for using them) show the Sensex and share prices of the BSE, at the end of the day. NSE prices are not allowed in them.
const without = () => D.market.withoutNse;
const frame = (s, name, chart) => `<iframe class="tvq${chart ? ' tall' : ''}" loading="lazy" sandbox="allow-scripts allow-same-origin allow-popups allow-popups-to-escape-sandbox" title="${esc(name)}, BSE price from TradingView" src="${TV}/embed-widget/${chart ? 'mini-symbol-overview' : 'single-quote'}/?locale=en#${esc(encodeURIComponent(JSON.stringify({symbol: 'BSE:' + s, width: '100%', ...(chart ? {height: '100%', autosize: true, dateRange: '12M'} : {}), colorTheme: dark() ? 'dark' : 'light', isTransparent: true})))}"></iframe>`;
const sensex = () => `<div class="tvbox">${frame('SENSEX', 'Sensex', true)}</div><p class="stamp"><a href="https://www.tradingview.com/symbols/BSE-SENSEX/" target="_blank" rel="noopener">Sensex chart</a> by TradingView, at the end of the last trading day.</p>`;
const bseName = s => (/^\d{6}$/.test(s) ? official?.[s]?.[0]?.split('/')[1] || '' : s).toUpperCase().replace(/[^A-Z0-9]/g, '_');
const pages = {
  stories() {
    const k = part || 'published', [name, sorts] = GROUPS[k], hit = D.news.items.filter(x => sorts.includes(sorted(x)));
    const about = {published: 'These touch one of the market topics, and come from an official or established source or from two sources.', check: 'These touch one of the market topics, but only one less certain source reports them. Read them before you rely on them.',
      fake: 'These touch one of the market topics, but a fact-checker disputes a similar claim or they show several warning signs. This is a warning, not proof.', other: 'These touch none of the market topics, tell readers what to buy or sell, repeat a story already published, or were hidden by you.'}[k];
    return `${panel(k)}<h1>${{published: 'Stories that matter', check: 'Stories that need a look', fake: 'Likely fake stories', other: 'Other subjects, stock tips, repeats and hidden'}[k]}</h1><p class="lead">${about}</p>
      ${list(hit, storyItem).replace('Nothing extracted here in the last 3 days.', k === 'fake' ? 'No collected story looks fake.' : 'No stories here.')}
      <details><summary>How stories are sorted</summary><p class="lead">A program sorts each story by fixed rules. It does not use AI, and it cannot prove that a story is true or false.</p><ul class="rules">
      <li><b>Market topics.</b> Indian markets, index companies, news of listed companies such as results, dividends, orders, deals and share moves, RBI and interest rates, the economy, rules and policy, commodities, oil and world events. A story counts when it uses a word on the topic list, or when its headline reports such news about a listed company.</li>
      <li><b>Published.</b> Official bodies and established news sources count on their own. Other sources need a second publisher with the same story.</li>
      <li><b>Likely fake.</b> Alt News or Snopes disputes a similar claim, or the story has several warning signs: pressure to share it, clickbait wording, shouting headlines or no publication time.</li>
      <li><b>Checks.</b> PRAMAAN compares a story with the other sources. TARKA rates how much it could move NIFTY, Bank Nifty and Sensex, but not in which direction. Neither changes how a story is sorted.</li>
      <li><b>Stock tips.</b> Headlines that tell readers what to buy or sell are left out, and so are lists of shares made from chart signals. The rule can miss some. A tip is the publisher's view, and this site does not recommend any share.</li>
      <li><b>Your choices.</b> Hide and Publish change the count only in this browser.</li></ul></details>`;
  },
  home() {
    const b = byQuote['Brent crude'];
    const oil = group('oil').map(q => q === b ? {...q, label: 'Brent, official daily price'} : q), bond = group('bond'), basket = group('basket')[0];
    return `<h1 class="home">Prices and markets</h1><div class="front"><section class="card"><div class="again"><h2>Brent crude oil</h2><button class="chip" data-brent>Refresh price</button></div><p class="stamp" id="said" role="status"></p><div id="live"><div class="well"><div id="tv"></div>${tank}</div>
      <p class="stamp"><a href="https://www.tradingview.com/symbols/BCOUSD/?exchange=OANDA" target="_blank" rel="noopener">Brent crude chart</a> by TradingView, live, in dollars a barrel. This is a contract for difference (CFD) on Brent at the broker OANDA. It changes by itself while that market is open, stands still at other times, and can differ a little from the Brent futures price at ICE.</p></div>
      <div id="daily" hidden><p class="stamp">The live price did not load. This is the official daily price.</p>${b ? `<div class="price"><span class="big">${show(b)}</span><b>${move(b)}</b><span class="mute">a barrel</span></div>
      <p class="stamp">Extracted ${both(b.seen)}. Price as of ${both(b.time)}.</p>${svg(b, 'chart', true)}` : '<p class="empty">The Brent price has not been extracted yet.</p>'}</div></section>
      <div class="pile">${basket ? `<section class="card"><h2>Indian basket crude oil</h2><div class="price"><span class="big mid">${show(basket)}</span>${basket.pct == null ? '' : `<b>${move(basket)}</b>`}<span class="mute">a barrel</span></div>
      <p class="stamp">Price of ${both(basket.time)}, checked ${both(basket.seen)}. ${means(basket.months)}This is the mix of Brent, Oman and Dubai crude that Indian refineries import. <a href="${web(basket.url)}" target="_blank" rel="noopener">Source: PPAC, oil ministry</a></p></section>` : ''}<section class="card">${table('Bond yields', bond)}</section></div></div>
      <div class="three"><section class="card">${table('Currency values', group('fx'))}</section><div class="pile"><section class="card">${without() ? '<h2>Share indices</h2>' + sensex() + '<p class="stamp">The Nifty 50, Bank Nifty and GIFT Nifty belong to the NSE and are not shown. <a href="https://www.nseindia.com/" target="_blank" rel="noopener">See them at the NSE</a>.</p>' : table('Share indices', [...group('india'), ...group('world')])}</section><section class="card">${table('Other commodities', oil)}</section></div></div>
      ${morning()}${panel('', 'low')}`;
  },
  foreign() {
    const all = news('foreign'), hit = all.filter(x => (!st.country || x.countries.includes(st.country)) && (!st.topic || x.topics.includes(st.topic)));
    return `<h1>Foreign</h1><p class="lead">News from other countries that can matter to Indian markets.</p>
      <div class="row" role="group" aria-label="Country">${chips([['', 'All countries'], ...tally(all, x => x.countries).map(([k, n]) => [k, `${k} (${n})`])], st.country, 'country')}</div>
      <div class="row" role="group" aria-label="Topic">${chips([['', 'All topics'], ...tally(all, x => x.topics).map(([k]) => [k, k])], st.topic, 'topic')}</div>
      <div class="read">${list(hit, newsItem)}</div>${directory('world', 'Official foreign pages to check yourself')}`;
  },
  government() {
    const all = news('government'), r = D.market.rbi, hit = all.filter(x => !st.body || x.source === st.body);
    return `<h1>Indian government bodies</h1><p class="lead">Releases from the RBI, SEBI and the Press Information Bureau, which carries news from every ministry.</p>
      ${r ? `<div class="rates">${r.rates.map(([n, v], i) => `<div class="c${i % 8 + 1}"><span>${esc(n)}</span><b>${num(v)}%</b></div>`).join('')}</div><p class="stamp">RBI rates, extracted ${both(r.seen)}.</p>` : ''}
      <div class="row head" role="group" aria-label="Government body">${chips([['', 'All bodies'], ...tally(all, x => [x.source]).map(([k, n]) => [k, `${k} (${n})`, false, BODY[k]])], st.body, 'body')}</div>
      <div class="read">${list(hit, x => newsItem(x).replace('<span>' + esc(x.source), `<span class="own ${BODY[x.source] || ''}">` + esc(x.source)))}</div>${directory('gov', 'Official pages of every ministry, regulator and state')}`;
  },
  nifty: () => index('nifty', 'Nifty 50'), sensex: () => index('sensex', 'Sensex'), banknifty: () => index('banknifty', 'Bank Nifty'), companies: () => index('companies'),
  media() {
    const all = news('media').filter(x => !x.tip), hit = all.filter(x => !st.outlet || x.source === st.outlet);
    return `<h1>Indian media</h1><p class="lead">Market, company and economy stories, without stock tips. Some channels do not allow automatic reading, such as Business Today, Trade Brains, The Hindu, Mint and CNBC-TV18, so their pages are linked at the end.</p>
      <div class="row" role="group" aria-label="Channel">${chips([['', 'All channels'], ...tally(all, x => [x.source]).map(([k, n]) => [k, `${k} (${n})`])], st.outlet, 'outlet')}</div>
      ${list(hit, newsItem)}${directory('media', 'Every news channel, with its market pages')}`;
  },
  links() {
    if (!official) { fetch('data/links.json').then(r => { if (!r.ok) throw 0; return r.json(); }).then(d => { official = d; if (view === 'links') draw(); }).catch(() => { if (view === 'links') $('#linklist').innerHTML = '<p class="empty">The links did not load. Reload the page to try again.</p>'; }); }
    const only = D.members.filter(m => /^\d{6}$/.test(m[0])).length;
    return `<h1>Direct links</h1><p class="lead">Open a company's own announcements, results, press releases and tenders from here, without searching the NSE or BSE website.</p>
      <p class="lead">Companies that trade only on the BSE are listed first because this site can read just part of their news. The BSE shares about one day of announcements at a time, and blocks automatic reading of the rest.</p>
      <div class="row" role="group" aria-label="Which companies">${chips([['bse', `Only on the BSE (${only.toLocaleString('en-IN')})`], ['all', `Every company (${D.members.length.toLocaleString('en-IN')})`]], st.linkSet, 'linkSet')}</div>
      <div class="row" role="group" aria-label="Company size">${chips([['', 'All sizes'], ...['large', 'mid', 'small', 'other'].map(k => [k, SIZE[k]])], st.linkSize, 'linkSize')}</div>
      <div class="add"><input id="find" type="search" placeholder="Find a company by name, symbol or code" aria-label="Find a company" autocomplete="off" value="${esc(st.linkFind)}"></div>
      <div id="linklist">${official ? linkList() : '<p class="empty">Loading the links…</p>'}</div>`;
  },
  watchlist() {
    const hit = D.company.items.filter(x => st.watch.includes(x.nse)), P = D.prices.stocks || {};
    const rows = st.watch.map(s => { const m = member.get(s), p = P[s]; return `<tr><th scope="row">${esc(m ? nice(m[1]) : s)}<small>${esc([s, CAP[m?.[2]]].filter(Boolean).join(', '))}</small></th><td>${p ? `<b>₹${num(p[0])}</b>` : '<span class="mute">No price</span>'}</td><td>${p ? move({pct: p[1]}) : ''}</td><td><button class="star" data-watch="${esc(s)}" aria-label="Remove ${esc(s)}">Remove</button></td></tr>`; });
    return ACCOUNT.gate() || `<h1>Watchlist</h1><p class="lead">${ACCOUNT.lead()}</p>${ACCOUNT.trouble()}
      <div class="add"><input id="add" type="search" placeholder="Add a company by name, NSE symbol or BSE code" aria-label="Add a company" autocomplete="off"><div class="pick" id="pick" hidden></div></div>
      ${rows.length && without() ? bsePrices() : rows.length ? `<div class="scroll"><table class="quotes" style="margin-top:26px"><caption>Prices</caption><tbody>${rows.join('')}</tbody></table></div><p class="stamp">Extracted ${D.prices.seen ? both(D.prices.seen) : 'never'}. Change is from the previous close.</p>` : '<p class="empty">Nothing here yet. Add a company above, or press Watch beside any extracted item.</p>'}
      ${rows.length ? `<h2 class="head">What was extracted about them</h2>${list(hit, companyItem)}` : ''}`;
  },
  ...(ACCOUNT.on ? {account: () => ACCOUNT.page()} : {}),
  report() {
    if (without()) return '<h1>Weekly report</h1><p class="lead">The weekly report is paused. It needs the daily prices of all shares, and we have no source for them that allows automatic reading.</p>';
    const l = D.reports || [], [top, ...rest] = l, span = r => `${date(r.first, {weekday: 'long', day: 'numeric', month: 'long'})} to ${date(r.last, {weekday: 'long', day: 'numeric', month: 'long', year: 'numeric'})}`;
    const now = new Date(Date.now() + 198e5).toISOString().slice(0, 10), next = shift(now, 7 - new Date(now + 'T00:00:00Z').getUTCDay());
    return `<h1>Weekly report</h1><p class="lead">How stocks moved after their news: orders and tenders, problems and penalties, results, deals, government rules, and news from other countries. A new PDF comes every Sunday and covers the week from Sunday to Saturday.</p>
      ${top ? `<section class="paper"><h2>${span(top)}</h2><p>${count(top.cases, 'case')} in which a stock had news before a close.</p><a class="open" href="reports/${esc(top.file)}" target="_blank" rel="noopener">Open the PDF</a></section>` : '<p class="empty">No report has been made yet.</p>'}
      <p class="stamp">The next report comes on ${date(next, {weekday: 'long', day: 'numeric', month: 'long'})}. It looks back and does not predict prices. A move after news is not proof that the news caused it.</p>
      ${rest.length ? `<h2 class="head">Earlier reports</h2><ul class="papers">${rest.map(r => `<li><a href="reports/${esc(r.file)}" target="_blank" rel="noopener">${span(r)}</a></li>`).join('')}</ul>` : ''}`;
  },
};

// ---------- TARKA's ratings against what the indices did next (../smriti/record.py) ----------
pages.record = () => {
  const r = D.record, days = r?.days || [], c = r?.compare, n = days.length, always = days.every(d => d.count.Matters), sized = days.filter(d => 'size' in d).length;
  const total = d => Object.values(d.count).reduce((a, b) => a + b, 0);
  const top = `<h1>TARKA's track record</h1><p class="lead">TARKA rates how much a story could move the indices, up or down. It never says which way. Here its ratings from before the market opened stand beside what the indices did that day.</p>`;
  const tests = `<h2 class="head">What the tests showed before TARKA went online</h2><p class="lead">With Indian headlines from January 2025 to the start of April 2026, which TARKA had not learned from:</p><ul class="rules">
    <li><b>Company news: works modestly.</b> Of the fifth that TARKA rated highest, 25% were followed by an unusually large move of the share. Of the fifth rated lowest, 11%.</li>
    <li><b>Market-wide news: not proven.</b> Nifty moved a little more after days with higher ratings, but this can be chance.</li>
    <li><b>Up or down: no use.</b> Headlines pointed the right way in 50% of cases, the same as tossing a coin. That is why TARKA gives no direction.</li></ul>`;
  if (without()) return `${top}<p class="empty">The daily comparison is paused. It needs the closing levels of the NSE.</p>${tests}`;
  if (!n) return `${top}<p class="empty">The comparison is not available at the moment.</p>${tests}`;
  const verdict = c ? `<h2>${c.larger.move > c.others.move ? 'Nifty moved more on days with larger ratings' : 'Nifty did not move more on days with larger ratings'}</h2><p>On the ${c.larger.days} days for which TARKA gave the largest sizes, Nifty moved ${num(c.larger.move)}% on average, up or down. On the other ${c.others.days} days it moved ${num(c.others.move)}%.${n < 100 ? ' With fewer than 100 days, this can still be chance.' : ''}</p>`
    : `<h2>Too early to judge</h2><p>${n === 1 ? 'Only 1 trading day has' : `Only ${n} trading days have`} been compared so far.${always ? ` ${n === 1 ? 'It' : 'Each of them'} had stories rated Matters, so there is no quiet day to compare with.` : ''} From now on TARKA's sizes are kept too. The first comparison of days with large and small sizes needs at least ${2 * r.need} days with a size, and there ${sized === 1 ? 'is 1' : `are ${sized}`}. A fair answer needs about 100.</p>`;
  return `${top}<section class="paper">${verdict}</section>
    <div class="scroll"><table class="quotes record"><caption>Day by day</caption><thead><tr><th scope="col">Trading day</th><th scope="col">Rated Matters</th><th scope="col">Largest size</th><th scope="col">Nifty</th><th scope="col">Bank Nifty</th></tr></thead><tbody>${days.map(d => `<tr><th scope="row">${date(d.day, LONG)}</th><td>${d.count.Matters || 0} of ${total(d)}</td><td>${'size' in d ? d.size ? num(d.size, 0) + ' points' : 'None' : '<span class="mute">Not kept</span>'}</td><td>${move({pct: d.NIFTY})}</td><td>${move({pct: d.BANKNIFTY})}</td></tr>`).join('')}</tbody></table></div>
    <p class="stamp">Only stories rated after the last close and before 9:15 am count. The size is what TARKA expects from one story, so the whole day can move far more or less. On average, a day moves Nifty by about ${num(r.usual.NIFTY, 1)}% and Bank Nifty by about ${num(r.usual.BANKNIFTY, 1)}%, up or down. A move after a story is not proof that the story caused it.</p>
    <h2 class="head">Stories rated Matters</h2><p class="stamp">For the last ${days.filter(d => d.stories).length === 1 ? 'trading day' : `${days.filter(d => d.stories).length} trading days`}.</p>
    ${days.filter(d => d.stories).map(d => `<details class="checks rated"><summary>Before ${date(d.day, LONG)}: ${count(d.stories.length, 'story', 'stories')}</summary><ul class="papers">${d.stories.map(s => `<li><a href="${web(s.url)}" target="_blank" rel="noopener">${esc(s.title)}</a> <span class="mute">${esc(s.source)}${s.size ? ', ' + esc(s.size) : ''}</span></li>`).join('')}</ul></details>`).join('')}
    ${tests}`;
};

// ---------- direct links to the official pages of each company ----------
let official = null;
const links = page => fetch('data/links.json').then(r => { if (!r.ok) throw 0; return r.json(); }).then(d => { official = d; if (view === page) draw(); });
function bsePrices() {
  if (!official) { links('watchlist').catch(() => {}); }          // the BSE's own short names of companies that trade only there
  return `<h2 class="head">Prices</h2><div class="tvs">${st.watch.map(s => { const m = member.get(s), name = m ? nice(m[1]) : s, at = official?.[s]?.[0], b = bseName(s);
    return `<div class="card"><div class="again"><b>${esc(name)}</b><button class="star" data-watch="${esc(s)}" aria-label="Remove ${esc(name)}">Remove</button></div>${b && (!official || at) ? frame(b, name) : `<p class="stamp">${official ? 'This company does not trade on the BSE, so its price is not shown.' : 'Loading the price…'}</p>`}</div>`; }).join('')}</div>
    <p class="stamp">Prices at the BSE at the end of the last trading day, by <a href="https://www.tradingview.com/" target="_blank" rel="noopener">TradingView</a>. They can differ a little from those at the NSE.</p>`;
}
function linkList() {
  const q = st.linkFind.trim().toLowerCase(), hit = D.members.filter(m => (st.linkSet === 'all' || /^\d{6}$/.test(m[0])) && ofSize('companies', st.linkSize, m) && (!q || m[1].toLowerCase().includes(q) || m[0].toLowerCase().startsWith(q) || m[7]?.startsWith(q)));
  if (!hit.length) return `<p class="empty">No company matches.${st.linkSet === 'bse' ? ' Try "Every company".' : ''}</p>`;
  const a = (u, l, name, cls = '') => `<a href="${web(u)}" target="_blank" rel="noopener"${cls} aria-label="${esc(l)}, ${esc(name)}">${l}</a>`;
  return `<p class="stamp">${count(hit.length, 'company', 'companies')}. Links marked "Search" open a Google search, because we have no confirmed page for that company.</p><div class="scroll"><table class="quotes links"><thead><tr><th scope="col">Company</th><th scope="col">Announcements</th><th scope="col">Results</th><th scope="col">Press releases</th><th scope="col">Tenders</th><th scope="col">Company website</th></tr></thead><tbody>${hit.slice(0, shown).map(m => {
    const [path, pr, tn, ir, home, sme] = official[m[0]] || [], name = nice(m[1]), nse = !/^\d{6}$/.test(m[0]) && encodeURIComponent(m[0]) + '&tabIndex=' + (sme ? 'sme' : 'equity'), bse = path && 'https://www.bseindia.com/stock-share-price/' + path;
    const two = (n, b) => [nse && a('https://www.nseindia.in/companies-listing/' + n + '?symbol=' + nse, 'NSE', name), bse && a(bse + b, 'BSE', name)].filter(Boolean).join(' ') || '<span class="mute">None</span>';
    const look = w => a('https://www.google.com/search?q=' + encodeURIComponent(`"${name}" ${w}`), 'Search', name + ' ' + w, ' class="look"');
    return `<tr><th scope="row">${esc(name)}<small>${esc([m[0], CAP[m[2]]].filter(Boolean).join(', '))}</small></th><td data-l="Announcements">${two('corporate-filings-announcements', '/corp-announcements')}</td><td data-l="Results">${two('corporate-integrated-filing', '/financials-results')}</td><td data-l="Press releases">${pr ? a(pr, 'Open', name) : look('press release')}</td><td data-l="Tenders">${tn ? a(tn, 'Open', name) : look('tender')}</td><td data-l="Website">${home || ir ? [home && a(home, 'Website', name), ir && a(ir, 'Investors', name)].filter(Boolean).join(' ') : '<span class="mute">Not confirmed</span>'}</td></tr>`; }).join('')}</tbody></table></div>${hit.length > shown ? `<button class="chip more" data-more>Show ${Math.min(40, hit.length - shown)} more</button>` : ''}`;
}

// ---------- company pages, each with its sizes as a menu in the navigation ----------
// A company is on the Nifty page or the Sensex page, never both. Banks can also be on the Bank Nifty page.
const INDEX = {nifty: ['Nifty', 'N', 'Nifty 50', 50], sensex: ['Sensex', 'S', 'Sensex 30', 30], banknifty: ['Bank Nifty', 'B', 'Bank Nifty', 14], companies: ['All companies']};
const SIZE = {index: 'In the index', large: 'Large cap', mid: 'Mid cap', small: 'Small cap', other: 'Size not known'};
const label = (page, k) => k === 'index' ? 'In the ' + INDEX[page][2] : SIZE[k];
const onPage = (page, m) => page === 'companies' || !!m && (page === 'banknifty' ? m[3].includes('K') : m[5] === INDEX[page][1]);
const ofSize = (page, k, m) => !k || (!m ? k === 'other' : k === 'index' ? m[3].includes(INDEX[page][1]) : k === 'other' ? !m[2] : m[2] === k[0].toUpperCase());
const within = (page, k) => k === 'index' && !INDEX[page][1] ? 0 : D.members.filter(m => onPage(page, m) && ofSize(page, k, m)).length;
const tier = x => member.get(x.nse)?.[6] ?? 6;
function about(page) {
  const [, mark, full, size] = INDEX[page], n = within(page, cap), c = count(n, 'company', 'companies');
  if (cap === 'index') return n === size ? `All ${n} companies in the ${full} index.` : `${n} of the ${full} companies. The other ${size - n} are under ${mark === 'N' ? 'Sensex' : 'Nifty'}, so that no company appears twice.`;
  if (cap === 'other') return `${c} whose size is not known, most of them very small.${page === 'nifty' ? '' : ' Many trade only on the BSE, so little of their news can be read here. <a href="#links">Open their official pages</a>.'}`;
  if (!cap && page === 'companies') return `Every listed Indian company we track, ${n.toLocaleString('en-IN')} in all.`;
  if (page === 'banknifty') return cap ? `${count(n, 'bank')}, ${SIZE[cap].toLowerCase()}.` : `The 14 Bank Nifty banks first, then ${n - 14} other listed banks.`;
  const inside = cap && mark ? D.members.filter(m => onPage(page, m) && ofSize(page, cap, m) && m[3].includes(mark)).length : 0;
  return cap ? `${count(n, SIZE[cap].toLowerCase() + ' company', SIZE[cap].toLowerCase() + ' companies')}${mark ? inside ? `, of which ${inside} are in the ${full} index` : `. None is in the ${full} index, which holds only bigger companies` : ''}.`
    : `The ${full} companies first, then the rest of the market. A company appears under Nifty or Sensex, not both.`;
}
const holiday = d => D.market.holidays?.[d], dayOf = x => (x.time || x.seen).slice(0, 10);
const shift = (d, n) => new Date(Date.parse(d + 'T00:00:00Z') + n * 864e5).toISOString().slice(0, 10);
const closed = d => [0, 6].includes(new Date(d + 'T00:00:00Z').getUTCDay()) || !!holiday(d);
const LONG = {weekday: 'long', day: 'numeric', month: 'short'}, weekday = d => new Date(d + 'T00:00:00Z').getUTCDay();
const tab = x => x.part === 'closed' ? dayOf(x) : x.day;       // the collector files a weekend under its last day, the page gives every day a tab of its own
function index(page, quote) {
  const [title] = INDEX[page], q = byQuote[quote], all = D.company.items.filter(x => onPage(page, member.get(x.nse)));
  const hit = all.filter(x => ofSize(page, cap, member.get(x.nse))).sort((a, b) => tier(a) - tier(b));      // items arrive newest first, and the sort keeps that order inside a tier
  const days = [...new Set(D.company.items.map(tab))].sort().slice(-7), today = lastRun()?.slice(0, 10) || '';      // seven days at most, so that no weekday and no colour comes twice
  const day = days.includes(st.day) ? st.day : days.filter(d => hit.some(x => tab(x) === d)).at(-1) || days.at(-1) || today;
  const part = (p, name, when) => { const l = hit.filter(x => tab(x) === day && x.part === p); return `<section><h2>${name}</h2><p>${when}</p>${list(l, companyItem, '').replace('in the last 3 days', 'for this day')}</section>`; };
  return `<div class="level"><div><h1>${title}${cap ? ` <span class="size">${label(page, cap)}</span>` : ''}</h1><p class="lead">${about(page)}</p>${q ? `<div class="price"><span class="big">${num(q.value)}</span><b>${move(q)}</b></div><p class="stamp">Extracted ${both(q.seen)}. Level as of ${both(q.time)}.</p>` : without() && page === 'sensex' ? sensex() : without() && page !== 'companies' ? '<p class="stamp">The level of this index belongs to the NSE and is not shown. <a href="https://www.nseindia.com/" target="_blank" rel="noopener">See it at the NSE</a>.</p>' : page === 'sensex' ? '<p class="stamp">We have no source for the Sensex level that allows automatic reading. <a href="https://www.bseindia.com/" target="_blank" rel="noopener">See it at the BSE</a>.</p>' : ''}</div>${q ? svg(q, 'spark') : ''}</div>
    <div class="days" role="group" aria-label="Day">${days.map(d => `<button class="d${weekday(d)}" data-set="day" data-val="${esc(d)}" aria-pressed="${d === day}"><b>${date(d, {weekday: 'long'})}</b><span>${date(d)}, ${count(hit.filter(x => tab(x) === d).length, 'item')}${closed(d) ? '<br>Market closed' : ''}</span></button>`).join('')}</div>
    <div class="day d${weekday(day)}"><h2>${date(day, LONG)}</h2>${closed(day) ? before(day, hit.filter(x => tab(x) === day)) : `<div class="parts">${part('pre', 'Pre-market', 'Before 9:15 am')}${part('live', 'Market hours', '9:15 am to 3:30 pm')}${part('post', 'Post-market', 'After 3:30 pm')}</div>`}</div>`;
}
function before(day, items) {   // a weekend day or market holiday: the news of that day alone
  let open = shift(day, 1); while (closed(open)) open = shift(open, 1);
  return `<p class="mute">${holiday(day) ? 'Market holiday: ' + esc(holiday(day)) : 'Weekend'}. The market opens next on ${date(open, LONG)} at 9:15 am.</p>${list(items, companyItem).replace('in the last 3 days', 'for this day')}`;
}

// ---------- size menus: open on hover, tap or keyboard ----------
const bar = $('nav .wrap'), mast = $('.mast');
let open = null, wait = 0, press = '';
function close() { clearTimeout(wait); if (!open) return; open.classList.remove('on'); open.firstElementChild.setAttribute('aria-expanded', 'false'); open = null; }
function reveal(li) {
  clearTimeout(wait); if (open === li) return; close(); open = li; const a = li.firstElementChild, d = li.lastElementChild, r = a.getBoundingClientRect();
  d.style.top = bar.getBoundingClientRect().bottom + 'px'; d.style.left = Math.max(12, Math.min(r.left - 18, document.documentElement.clientWidth - d.offsetWidth - 12)) + 'px';
  li.classList.add('on'); a.setAttribute('aria-expanded', 'true');
}
function menus() {
  for (const [page, [title]] of Object.entries(INDEX)) {
    const a = bar.querySelector(`a[href="#${page}"]`), li = document.createElement('div'), row = (h, l, n) => n ? `<a href="#${h}">${l}<small>${count(n, 'company', 'companies')}</small></a>` : `<p>${l}<small>None</small></p>`;
    li.className = 'sub'; a.replaceWith(li); a.setAttribute('aria-expanded', 'false'); a.setAttribute('aria-controls', 'drop-' + page); a.insertAdjacentHTML('beforeend', '<svg viewBox="0 0 10 6" width="10" height="6" aria-hidden="true"><path d="M1 1l4 4 4-4" fill="none" stroke="currentColor" stroke-width="1.6"/></svg>');
    li.append(a); li.insertAdjacentHTML('beforeend', `<div class="drop" id="drop-${page}" role="group" aria-label="${title} by company size">${row(page, 'All', within(page))}${Object.entries(SIZE).filter(([k]) => k !== 'index' && k !== 'other' || within(page, k)).map(([k]) => row(`${page}/${k}`, label(page, k), within(page, k))).join('')}</div>`);
    li.addEventListener('pointerenter', e => { if (e.pointerType === 'mouse') { clearTimeout(wait); wait = setTimeout(reveal, open ? 0 : 70, li); } });
    li.addEventListener('pointerleave', e => { if (e.pointerType === 'mouse') { clearTimeout(wait); wait = setTimeout(close, 220); } });
    li.addEventListener('focusout', e => { if (open === li && e.relatedTarget && !li.contains(e.relatedTarget)) close(); });
    // A mouse click opens the whole index. A tap or the Enter key opens the menu first.
    a.addEventListener('click', e => { if (e.detail && press === 'mouse') close(); else { e.preventDefault(); open === li ? close() : reveal(li); } });
    li.lastElementChild.addEventListener('click', e => { if (e.target.closest('a')) close(); });
    li.addEventListener('keydown', e => {
      const l = [...li.querySelectorAll('.drop a')], i = l.indexOf(document.activeElement), k = e.key;
      if (k === 'Escape') { close(); a.focus(); }
      else if (k === 'ArrowDown' || k === 'ArrowUp') { e.preventDefault(); reveal(li); l[(i + (k === 'ArrowDown' ? 1 : i < 0 ? 0 : -1) + l.length) % l.length].focus(); }
    });
  }
}
addEventListener('pointerdown', e => { press = e.pointerType; if (open && !open.contains(e.target)) close(); }, true);
for (const [el, ev] of [[bar, 'scroll'], [window, 'resize']]) el.addEventListener(ev, close, {passive: true});
addEventListener('scroll', () => { if (open) open.lastElementChild.style.top = bar.getBoundingClientRect().bottom + 'px'; }, {passive: true});
new ResizeObserver(() => document.documentElement.style.setProperty('--mast', mast.offsetHeight + 'px')).observe(mast);

// ---------- the live Brent price: TradingView's free mini chart in a frame, which TradingView keeps up to date ----------
// The frame belongs to TradingView's own address, so its program cannot reach this page. Keep the TradingView link under it: it is the condition for the free use.
const dark = () => document.documentElement.dataset.mode === 'dark';
const TV = 'https://www.tradingview-widget.com';
// While the chart loads, the drum of drum.js lies over it. The chart must not be hidden, or it never reports that it is ready.
const tank = '<div id="tank" aria-hidden="true"><canvas></canvas></div>';
let poured = 0, halt = null;               // a pressed button shows the drum filling up once, however fast the answer is
function pour() { const t = $('#tank'); if (!t) return; halt?.(); poured = Date.now(); t.className = 'on'; halt = self.drum(t.firstChild, still.matches); }
let asked = null, late;                    // what waits for the frame's answer, and for how long
function live() {
  const box = $('#tv'); if (!box || box.firstChild) return;
  const f = document.createElement('iframe'), set = {symbol: 'OANDA:BCOUSD', width: '100%', height: '100%', dateRange: '1D', colorTheme: dark() ? 'dark' : 'light', isTransparent: true, autosize: true,
    utm_source: location.hostname, utm_medium: 'widget', utm_campaign: 'mini-symbol-overview', 'page-uri': location.host + location.pathname};
  f.title = 'Live Brent crude oil price from TradingView'; f.setAttribute('sandbox', 'allow-scripts allow-same-origin allow-popups allow-popups-to-escape-sandbox');
  pour(); f.src = TV + '/embed-widget/mini-symbol-overview/?locale=en#' + encodeURIComponent(JSON.stringify(set)); box.append(f);
  clearTimeout(late); late = setTimeout(brentIs, 20000, false);
}
function brentIs(ok) { clearTimeout(late); $('#tank')?.classList.replace('on', 'full'); setTimeout(() => { if (!$('#tank.on')) halt?.(); }, 500); if ($('#live')) { $('#live').hidden = !ok; $('#daily').hidden = ok; if (!ok) drawAll(); } asked?.(ok); asked = null; }
// TradingView reports that it is ready a few seconds before its price appears (measured), so the drum stays until then.
addEventListener('message', e => { if (e.origin === TV && e.source === $('#tv iframe')?.contentWindow && e.data?.name === 'tv-widget-ready') { clearTimeout(late); late = setTimeout(brentIs, Math.max(2500, asked && !still.matches ? poured + 4400 - Date.now() : 0), true); } });
// The button beside the price. A new frame asks TradingView for the present price, and nothing else on the page changes.
async function refreshBrent(button) {
  button.disabled = true; $('#said').textContent = 'Asking TradingView for the present price…';
  $('#live').hidden = false; $('#daily').hidden = true; $('#tv').replaceChildren();      // a hidden chart never reports that it is ready
  const answer = new Promise(r => asked = r); live(); const ok = await answer;
  button.disabled = false; if (!$('#said')) return;
  $('#said').textContent = ok ? `Loaded again at ${new Date().toLocaleTimeString('en-IN', {timeZone: 'Asia/Kolkata', hour: 'numeric', minute: '2-digit', second: '2-digit'})}. The price stays the same while the oil market is closed.` : 'TradingView did not answer. Try again in a minute.';
}
// Draws a page. The live chart stays where it is when only something else on its page changes.
function paint(html) {
  const old = $('.front'), t = document.createElement('template'); t.innerHTML = html; const next = t.content.querySelector('.front');
  if (!old || !next) { main.replaceChildren(t.content); return; }
  const all = [...t.content.childNodes], at = all.indexOf(next);
  for (const n of [...main.childNodes]) if (n !== old) n.remove();
  old.before(...all.slice(0, at)); old.after(...all.slice(at + 1)); old.lastElementChild.replaceWith(next.lastElementChild); $('#daily').innerHTML = next.querySelector('#daily').innerHTML;
}

// ---------- the search beside the title of each news page: from a company's name to its information ----------
const SEARCHED = ['foreign', 'stories', 'government', 'nifty', 'sensex', 'banknifty', 'companies', 'media'];
const LENS = '<svg viewBox="0 0 24 24" width="21" height="21" aria-hidden="true"><path d="M10.5 17.5a7 7 0 100-14 7 7 0 000 14zM15.7 15.7L21 21" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/></svg>';
const seek = {on: false, q: '', all: ''};          // open or not, what was typed, and the company whose whole list is shown
let trail = null;                                  // where a search led: the items of that company, and the one shown now
const plain = s => s.toLowerCase().replace(/['’.]/g, '').replace(/[^\p{L}\p{M}\d]+/gu, ' ').trim(), tight = s => plain(s).replace(/ /g, '');
const starts = (text, words) => { const l = text.split(' '); return words.every(w => l.some(t => t.startsWith(w))); };
// How many letters have to change to get from one word to the other. Only for words that match nothing.
function apart(a, b) { let row = [...Array(b.length + 1).keys()]; for (let i = 1; i <= a.length; i++) { const next = [i]; for (let j = 1; j <= b.length; j++) next[j] = Math.min(row[j] + 1, next[j - 1] + 1, row[j - 1] + (a[i - 1] !== b[j - 1])); row = next; } return row.at(-1); }
let book = null, bookOf = null;                    // every company as it is searched, made once for each extraction
function companies() {
  if (bookOf === D) return book; bookOf = D; const own = new Map();
  for (const x of D.company.items) own.has(x.nse) ? own.get(x.nse).push(x) : own.set(x.nse, [x]);
  const known = [...D.members, ...[...own.keys()].filter(k => !member.has(k)).map(k => [k, k, '', '', '', '', 6])], n = {};
  book = known.map(m => { const name = nice(m[1]), text = plain(name); return {m, name, text, code: tight(m[0]), short: m[2] === 'L' ? plain(m[1]).split(' ').map(w => w[0]).join('') : '', items: own.get(m[0]) || []}; });
  for (const c of book) { const w = c.text.split(' ')[0]; n[w] = (n[w] || 0) + 1; }
  for (const c of book) { const w = c.name.split(/[^\p{L}\p{M}\d]+/u)[0]; if (w.length > 4 && n[w.toLowerCase()] === 1) c.word = w; }      // a first word that no other company has, such as Cupid
  return book;
}
function find(q) {
  const t = plain(q), words = t.split(' '), code = tight(q); if (code.length < 2) return null;
  const rank = c => c.code === code || c.text === t || c.m[7] === code ? 0 : c.short === code ? 1 : c.text.startsWith(t) ? 2 : c.code.startsWith(code) || c.m[7]?.startsWith(code) ? 2 : starts(c.text, words) ? 4 : code.length > 3 && c.text.includes(t) ? 5 : 9;
  let close = false, l = companies().map(c => [c, rank(c)]).filter(x => x[1] < 9);
  const told = D.news.items.filter(x => !x.tip && route(x) && starts(plain(x.title), words));
  if (!l.length && !told.length && code.length > 3) {              // nothing is spelled like this: the nearest names
    const far = code.length > 6 ? 2 : 1; close = true;
    l = companies().map(c => { const w = c.text.split(' '); return [c, Math.min(apart(code, c.code), ...w.map(v => apart(code, v)), apart(t, w.slice(0, words.length).join(' ')))]; }).filter(x => x[1] <= far);
  }
  l.sort((a, b) => !!a[1] - !!b[1] || !a[0].items.length - !b[0].items.length || a[1] - b[1] || a[0].m[6] - b[0].m[6]);
  const hit = l.map(x => x[0]), one = hit.length === 1 || l[0]?.[1] === 0 ? hit[0] : null;
  const word = one?.word && RegExp(`(^|[^\\p{L}])${one.word}(?![\\p{L}])`, 'u');
  return {hit, news: word ? D.news.items.filter(x => !x.tip && route(x) && (word.test(x.title) || told.includes(x))) : told, close};
}
// The page on which an item stands: the page that is open now if it is there too
function route(x) {
  if (x.nse) { const m = member.get(x.nse); if (INDEX[view] && onPage(view, m)) return view + (cap && ofSize(view, cap, m) ? '/' + cap : ''); return m ? m[5] === 'N' ? 'nifty' : 'sensex' : 'companies'; }
  const k = Object.keys(GROUPS).find(g => GROUPS[g][1].includes(sorted(x))); if (view === 'stories' && k && k !== 'other') return k === 'published' ? 'stories' : 'stories/' + k;
  return ['foreign', 'government', 'media'].includes(x.page) ? x.page : '';
}
const pageName = r => ({foreign: 'Foreign', stories: 'Stories', government: 'Government', media: 'Media'})[r.split('/')[0]] || INDEX[r.split('/')[0]][0];
const session = x => closed(tab(x)) ? '' : {pre: ', pre-market', live: ', market hours', post: ', post-market'}[x.part] || '';
const cut = s => s.length > 130 ? s.slice(0, 130).replace(/\s+\S*$/, '') + '…' : s;
function results() {
  const r = find(seek.q); if (!r) return `<p class="hint">Type the name of a company, its NSE symbol or its BSE code.</p>`;
  const row = (x, key) => `<button type="button" class="to" data-to="${esc(x.id)}" data-from="${esc(key)}"><span>${esc(cut(x.nse ? x.text : x.title))}</span><small>${x.nse ? `${pageName(route(x))}, ${date(tab(x), LONG)}${session(x)}` : `${pageName(route(x))}, ${esc(x.source)}, ${both(x.time || x.seen)}`}</small></button>`;
  const firms = r.hit.slice(0, 12).map(c => { const all = seek.all === c.m[0] || r.hit.length === 1, few = all ? c.items : c.items.slice(0, 3);
    return `<div class="firm"><h3>${esc(c.name)} <small>${esc(c.m[0])}</small></h3>${few.map(x => row(x, c.m[0])).join('')}${c.items.length > few.length ? `<button type="button" class="star" data-every="${esc(c.m[0])}">Show all ${c.items.length} about ${esc(c.name)}</button>` : ''}
      ${c.items.length ? '' : `<p>No announcement in the last 3 days.${member.has(c.m[0]) ? ` <button type="button" class="star" data-official="${esc(c.m[0])}">Open its official pages</button>` : ''}</p>`}</div>`; });
  const stories = r.news.length ? `<div class="firm"><h3>In the news</h3>${r.news.slice(0, 20).map(x => row(x, '')).join('')}${r.news.length > 20 ? `<p>${r.news.length - 20} more. Type more of the name to see fewer.</p>` : ''}</div>` : '';
  if (!firms.length && !stories) return '<p class="hint">No company and no story matches. Check the spelling, or try the NSE symbol.</p>';
  return `${r.close && firms.length ? '<p class="hint">Nothing is spelled exactly like this. The nearest names:</p>' : ''}${r.hit.length && !r.hit[0].items.length ? firms[0] + stories + firms.slice(1).join('') : firms.join('') + stories}${r.hit.length > 12 ? `<p class="hint">${count(r.hit.length - 12, 'more company', 'more companies')}. Type more of the name to see fewer.</p>` : ''}`;
}
// Puts the search beside the title of the page that was just drawn
function searchBox() {
  const h = SEARCHED.includes(view) && main.querySelector('h1'); if (!h) return;
  const box = document.createElement('div'); box.className = 'title'; h.replaceWith(box); box.append(h);
  box.insertAdjacentHTML('beforeend', seek.on ? `<div class="seek" role="search"><span class="lens">${LENS}</span><input id="seek" type="search" placeholder="Company name, such as Cupid" aria-label="Search for a company" aria-controls="found" autocomplete="off" spellcheck="false" enterkeyhint="search" value="${esc(seek.q)}"><button type="button" class="shut" data-shut aria-label="Close the search">✕</button><div id="found">${results()}</div></div>`
    : `<button type="button" class="chip lens-button" data-seek title="Search for a company" aria-label="Search for a company">${LENS}<span>Search</span></button>`);
}
function seeking(on) {
  seek.on = on; seek.all = ''; const t = main.querySelector('.title'); if (!t) return; t.replaceWith(t.firstElementChild); searchBox();
  const i = $('#seek'); if (i) { i.focus(); i.select(); } else $('[data-seek]')?.focus();
}
// Goes to an item: its page, its day and its place in the list
function reach(id, list, name) {
  const x = [...D.company.items, ...D.news.items].find(x => x.id === id); if (!x) return; const to = '#' + route(x);
  trail = {id, list, name}; seek.on = false; shown = 40;
  if (x.nse) st.day = tab(x);
  else if (x.page === 'foreign') { if (st.country && !x.countries.includes(st.country)) st.country = ''; if (st.topic && !x.topics.includes(st.topic)) st.topic = ''; }
  else if (x.page === 'government') { if (st.body !== x.source) st.body = ''; } else if (st.outlet !== x.source) st.outlet = '';
  keep(); if (location.hash !== to) history.pushState(null, '', to);
  go(() => {
    draw(); let el; while (!(el = target()) && shown < 5000) { shown *= 2; draw(); }      // further down than the first 40
    if (el) { el.tabIndex = -1; el.focus({preventScroll: true}); el.scrollIntoView({block: 'center'}); }
  });
}
const target = () => trail && [...main.querySelectorAll('[data-id]')].find(el => el.dataset.id === trail.id);
const steps = document.body.appendChild(Object.assign(document.createElement('div'), {id: 'steps', hidden: true}));
function showTrail() {      // after each drawing: the frame around the item, and the bar with the company's other items
  target()?.classList.add('here'); const l = trail?.list || [], i = l.indexOf(trail?.id); steps.hidden = !trail; if (!trail) return;
  steps.innerHTML = `<b>${esc(trail.name)}</b>${l.length > 1 ? `<span>${i + 1} of ${l.length}</span><button type="button" class="chip" data-step="-1"${i ? '' : ' disabled'}>Newer</button><button type="button" class="chip" data-step="1"${i < l.length - 1 ? '' : ' disabled'}>Older</button>` : ''}<button type="button" class="chip" data-again>${LENS}<span>Search again</span></button><button type="button" class="shut" data-end aria-label="Close">✕</button>`;
}
const leave = () => { trail = null; main.querySelector('.here')?.classList.remove('here'); showTrail(); };
steps.addEventListener('click', e => {
  const d = e.target.closest('button')?.dataset; if (!d) return;
  if (d.step) { reach(trail.list[trail.list.indexOf(trail.id) + +d.step], trail.list, trail.name); steps.querySelector(`[data-step="${d.step}"]:enabled`)?.focus(); }
  else { leave(); if ('again' in d) { scrollTo(0, 0); seeking(true); } }
});
main.addEventListener('click', e => {
  const b = e.target.closest('button'), d = b?.dataset; if (!d) return;
  if ('seek' in d) seeking(true); else if ('shut' in d) seeking(false);
  else if (d.every) { seek.all = d.every; $('#found').innerHTML = results(); $('#seek').focus(); }
  else if (d.official) { const m = member.get(d.official); Object.assign(st, {linkSet: 'all', linkSize: '', linkFind: nice(m[1])}); seek.on = false; keep(); location.hash = 'links'; }
  else if (d.to) { const c = companies().find(c => c.m[0] === d.from); reach(d.to, c ? c.items.map(x => x.id) : [...b.parentNode.querySelectorAll('.to')].map(x => x.dataset.to), c ? c.name : `“${seek.q.trim()}” in the news`); }
});
main.addEventListener('input', e => { if (e.target.id === 'seek') { seek.q = e.target.value; seek.all = ''; const f = $('#found'); f.innerHTML = results(); f.scrollTop = 0; } });
main.addEventListener('keydown', e => {
  if (!e.target.closest('.seek')) return; const l = [$('#seek'), ...main.querySelectorAll('#found button')], i = l.indexOf(document.activeElement);
  if (e.key === 'Escape') { e.preventDefault(); seeking(false); }
  else if (e.key === 'Enter' && !i) { e.preventDefault(); $('#found .to')?.click(); }
  else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); l[Math.max(0, Math.min(l.length - 1, i + (e.key === 'ArrowDown' ? 1 : -1)))].focus(); }
});
addEventListener('pointerdown', e => { if (seek.on && !e.target.closest('.seek')) { seek.on = false; const t = main.querySelector('.title'); if (t) { t.replaceWith(t.firstElementChild); searchBox(); } } });

// ---------- drawing and moving between pages ----------
const still = matchMedia('(prefers-reduced-motion:reduce)');
function draw() {
  const [h, c] = location.hash.slice(1).split('/'); view = pages[h] ? h : 'home'; cap = INDEX[view] && SIZE[c] ? c : ''; part = view === 'stories' && GROUPS[c] ? c : '';
  paint(pages[view]()); searchBox(); showTrail();
  for (const a of bar.querySelectorAll('a')) a.toggleAttribute('aria-current', a.hash === '#' + view + (cap && a.closest('.drop') ? '/' + cap : ''));
  const a = bar.querySelector(`a[href="#${view === 'account' ? 'watchlist' : view}"]`), r = a.getBoundingClientRect(), w = bar.getBoundingClientRect(); if (r.left < w.left || r.right > w.right) bar.scrollLeft += r.left - w.left - 40;
  live();
  const t = $('.days [aria-pressed=true]'); if (t) t.parentNode.scrollLeft = t.offsetLeft - t.parentNode.offsetLeft - 40;
  sizes.disconnect(); document.querySelectorAll('svg[data-q]').forEach(x => sizes.observe(x)); drawAll();
}
const go = (fn, top) => { const f = () => { fn(); if (top) scrollTo(0, 0); }; document.startViewTransition && !still.matches ? document.startViewTransition(f) : f(); };
function redraw() { const y = scrollY; go(() => { draw(); scrollTo(0, y); }); }
addEventListener('hashchange', () => { shown = 40; seek.on = false; trail = null; go(draw, view !== 'stories' || !location.hash.startsWith('#stories')); });

// The cursor on the words of a headline marks the item as read, after a short moment, so that headlines only passed over stay unread.
// The text under it does not. On a phone, a tap on the headline does it. Opening the story or the filing counts as reading too.
let rest = 0, over = null;
const heading = e => e.target.closest('[data-id] h3 :is(a,.name)'), idOf = el => el.closest('[data-id]').dataset.id;
main.addEventListener('pointerover', e => { if (e.pointerType !== 'mouse') return; const el = heading(e); if (el === over) return; clearTimeout(rest); over = el; if (el) rest = setTimeout(mark, 350, idOf(el), true); });
main.addEventListener('pointerleave', () => { clearTimeout(rest); over = null; });
const opens = e => heading(e) || e.target.closest('[data-id] .meta a');
main.addEventListener('click', e => {
  const m = e.target.closest('.mail'), el = m || opens(e); if (!el) return; const id = idOf(el), item = el.closest('[data-id]');
  clearTimeout(rest); if (m) { mark(id, !st.read[id]); item.querySelector('.mail').focus(); } else mark(id, true);
});
main.addEventListener('auxclick', e => { const el = opens(e); if (el && e.target.closest('a')) mark(idOf(el), true); });
main.addEventListener('click', e => {
  const b = e.target.closest('button'); if (!b) return; const d = b.dataset;
  if ('brent' in d) refreshBrent(b);
  else if (d.set) { st[d.set] = d.val; shown = 40; keep(); redraw(); }
  else if ('more' in d) { shown += 40; redraw(); }
  else if ((d.watch || d.add) && !ACCOUNT.may(d.watch || d.add)) return;       // a watchlist needs a registered person
  else if (d.watch) { const i = st.watch.indexOf(d.watch); i < 0 ? st.watch.unshift(d.watch) : st.watch.splice(i, 1); keep(); ACCOUNT.change(d.watch, i < 0);
    if (view === 'watchlist') redraw(); else for (const x of main.querySelectorAll('[data-watch]')) if (x.dataset.watch === d.watch) { x.textContent = i < 0 ? 'Watching' : 'Watch'; x.setAttribute('aria-pressed', i < 0); } }
  else if (d.add) { if (!st.watch.includes(d.add)) { st.watch.unshift(d.add); ACCOUNT.change(d.add, true); } keep(); redraw(); }
  else if (d.pick) { if (d.as) st.choice[d.pick] = d.as; else delete st.choice[d.pick]; keep(); redraw(); }
});
main.addEventListener('input', e => {
  if (e.target.id === 'find') { st.linkFind = e.target.value; shown = 40; keep(); if (official) $('#linklist').innerHTML = linkList(); }
  if (e.target.id !== 'add') return;
  const q = e.target.value.trim().toLowerCase(), p = $('#pick');
  const l = q.length < 2 ? [] : D.members.filter(m => m[0].toLowerCase().startsWith(q) || m[1].toLowerCase().includes(q)).sort((a, b) => b[0].toLowerCase().startsWith(q) - a[0].toLowerCase().startsWith(q)).slice(0, 7);
  p.hidden = q.length < 2; p.innerHTML = l.map(m => `<button type="button" data-add="${esc(m[0])}">${esc(nice(m[1]))} <span class="mute">${esc(m[0])}</span></button>`).join('') || '<p class="empty" style="margin:0">No listed company matches.</p>';
});

// ---------- dark mode, remembered in this browser (mode.js sets it before the page is drawn) ----------
const mode = $('#mode');
const named = () => { mode.querySelector('span').textContent = mode.title = dark() ? 'Light mode' : 'Dark mode'; mode.setAttribute('aria-label', mode.title); mode.querySelector('path').setAttribute('d', dark() ? 'M12 7a5 5 0 100 10 5 5 0 000-10zM12 1v3M12 20v3M1 12h3M20 12h3M4.2 4.2l2.1 2.1M17.7 17.7l2.1 2.1M4.2 19.8l2.1-2.1M17.7 6.3l2.1-2.1' : 'M20.5 14.5A8.5 8.5 0 019.5 3.5a8.5 8.5 0 1011 11z'); };
mode.addEventListener('click', () => {
  if (dark()) delete document.documentElement.dataset.mode; else document.documentElement.dataset.mode = 'dark';
  try { localStorage.setItem('sankalan-mode', dark() ? 'dark' : 'light'); } catch {}
  named(); if ($('#tv')) { $('#tv').replaceChildren(); $('#live').hidden = false; $('#daily').hidden = true; live(); }       // TradingView's chart gets its colours when it loads
});
named();

// ---------- the language of the headlines and announcements, remembered in this browser ----------
// English until the reader chooses. Someone whose browser asks for Hindi, Telugu or Marathi is offered it once.
const lang = $('#lang'), offer = $('#offer'), spoken = [...lang.options].map(o => o.value).filter(Boolean);
if (!spoken.includes(st.lang)) st.lang = '';
lang.value = st.lang;
const speak = l => { st.lang = lang.value = l; st.langAsked = true; offer.hidden = true; keep(); if (!D.news) return; draw(); if (l) filings(l).then(f => { if (st.lang !== l) return; D.filed = f; const y = scrollY; draw(); scrollTo(0, y); }); };
lang.addEventListener('change', () => speak(lang.value));
const mine = (navigator.languages || []).map(l => l.slice(0, 2).toLowerCase()).find(l => spoken.includes(l));
if (mine && !st.lang && !st.langAsked) {
  const own = lang.querySelector(`[value=${mine}]`).textContent;
  offer.innerHTML = `<span>Read the news in <span lang="${mine}">${own}</span>?</span><button type="button" lang="${mine}">${own}</button><button type="button">Keep English</button>`;
  offer.hidden = false;
  offer.querySelectorAll('button').forEach((b, i) => b.addEventListener('click', () => speak(i ? '' : mine)));
}

// ---------- the "Extract now" button ----------

const pull = $('#pull');
pull.hidden = !hosted;
// Without the helper nothing can start an extraction from the page, so the button gets the newest one and says when the next is due.
async function newest(say) {
  pull.disabled = true; pull.textContent = 'Checking…'; say('Checking for newer information…');
  try {
    const [fresh] = await Promise.all([load(), new Promise(r => setTimeout(r, 600))]), last = Date.parse(lastRun()), next = last + (C.minutes + 4) * 60000;   // a run takes about four minutes to be online
    if (fresh) { status(); redraw(); }
    say(`${fresh ? 'New information loaded, extracted' : 'You have the newest information, extracted'} ${both(lastRun())}. ${next > Date.now() ? `The next automatic extraction should be here at about ${clock(next)}.` : 'The next automatic extraction is due any minute.'}`);
  } catch { say('The page could not be reached. Check your connection and try again.'); }
  pull.disabled = false; pull.textContent = 'Extract now';
}
pull.addEventListener('click', async () => {
  const say = t => { $('#run').textContent = t; };
  if (!C.helper) { newest(say); return; }
  pull.disabled = true; pull.textContent = 'Extracting…'; say('Starting an extraction…');
  try {
    const r = await fetch(C.helper + '/run', {method: 'POST'}); if (!r.ok) throw 0;
    const {state} = await r.json(), end = Date.now() + (state === 'recent' ? 1 : 6) * 60000;
    say(state === 'started' ? 'Reading every source now. This takes about two minutes.' : state === 'recent' ? 'An extraction ran less than two minutes ago. Checking for its results…' : 'An extraction is already under way. Its results will appear here.');
    for (;;) {
      await new Promise(r => setTimeout(r, 10000));
      if (await load().catch(() => false)) { status(); redraw(); break; }
      if (Date.now() > end) { if (state === 'recent') status(); else say('This is taking longer than usual. New information will appear here by itself.'); break; }
    }
  } catch { say('The extraction did not start. Try again in a minute.'); }
  pull.disabled = false; pull.textContent = 'Extract now';
});

// ---------- data ----------
// Without the file, or while it loads, the announcements stay in English.
const filings = l => fetch(`data/company-${l}.json${hosted ? '?t=' + Date.now() : ''}`, {cache: 'no-cache'}).then(r => r.ok ? r.json() : {}).catch(() => ({})).then(f => ({lang: l, items: f.items || {}}));
async function load() {
  const read = async f => { const r = await fetch(`data/${f}.json${hosted ? '?t=' + Date.now() : ''}`, {cache: 'no-cache'}); if (!r.ok) throw Error(f); return r.json(); };
  const runs = await read('runs'); if (runs[0]?.time === D.runs?.[0]?.time) return false;       // the small log first, the rest only after a new run
  const got = await Promise.all(FILES.map(f => D[f] && f === 'members' ? D[f] : read(f))), n = {runs, ...Object.fromEntries(FILES.map((f, i) => [f, got[i]]))};
  n.reports = await fetch('reports/index.json' + (hosted ? '?t=' + Date.now() : ''), {cache: 'no-cache'}).then(r => r.ok ? r.json() : []).catch(() => D.reports || []);
  n.record = await fetch('api/tarka-record.json' + (hosted ? '?t=' + Date.now() : ''), {cache: 'no-cache'}).then(r => r.ok ? r.json() : null).catch(() => D.record);
  if (st.lang) n.filed = await filings(st.lang);
  D = n; member = new Map(D.members.map(m => [m[0], m])); byQuote = Object.fromEntries(D.market.quotes.map(q => [q.label, q]));
  const here = new Set([...D.news.items, ...D.company.items].map(x => x.id)); for (const id in st.read) if (!here.has(id)) delete st.read[id];      // forget items that are gone
  return true;
}
// The extractions run on GitHub. If they stop, the page must not pass old news and prices off as new.
function old() {
  const age = Date.now() - Date.parse(lastRun()), late = hosted && age > 3 * C.minutes * 60000, el = $('#old');
  if (late) el.textContent = `This information is old. The last extraction was ${age < 36e5 * 48 ? count(Math.floor(age / 36e5), 'hour') : count(Math.floor(age / 864e5), 'day')} ago, and new ones should come every ${C.minutes} minutes. Check prices and news at their source.`;
  if (el.hidden === late) el.hidden = !late;
}
function status() {
  const r = D.runs[0];
  $('#run').innerHTML = `Last extraction <b>${both(r.time)}</b>. ${r.message ? 'No new verified information.' : first() ? count(r.new, 'item') + ' extracted.' : `${count(r.new, 'new item')}, ${num(r.updated, 0)} updated.`}`;
  old();
}
(async () => {
  try { await load(); } catch { main.innerHTML = '<p class="empty">The information did not load. Check your connection and reload the page.</p>'; $('#run').textContent = ''; return; }
  try { const o = JSON.parse(localStorage.getItem('sankalan-v1') || 'null'); if (o && !localStorage.getItem(KEY)) { const m = new Map(D.members.map(x => [x[0].replace(/[^A-Za-z0-9]+/g, '-'), x[0]])); st.watch = o.saved.map(i => m.get(i)).filter(Boolean); keep(); } } catch {}
  ACCOUNT.start({get: () => st.watch, set: l => { st.watch = l; keep(); }, name: s => { const m = member.get(s); return m ? nice(m[1]) : s; }, view: () => view, redraw: () => { const y = scrollY; draw(); scrollTo(0, y); }});
  menus(); status(); draw();
  setInterval(async () => { old(); if (document.hidden) return; try { if (await load()) { status(); if (!/^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement.tagName) && !seek.on && !ACCOUNT.typing()) redraw(); } } catch {} }, 60000);
})();
}
