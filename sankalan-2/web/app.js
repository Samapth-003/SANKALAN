'use strict';
{
  const $ = id => document.getElementById(id);
  const esc = v => String(v ?? '').replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
  const send = async (path, body) => {
    const reply = await fetch(path, body === undefined ? {} :
      { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    if (reply.status === 401) location.reload();
    const data = await reply.json();
    if (!reply.ok) throw new Error(data.error || 'Something went wrong');
    return data;
  };
  // The published preview supplies its own version of these four calls.
  const api = window.sankalanApi || {
    view: () => send('/api/view'),
    refresh: () => send('/api/refresh', {}),
    choose: (id, choice) => send('/api/choose', { id, choice }),
    save: settings => send('/api/settings', settings),
  };

  const PAGES = {
    published: { has: ['published'], about: 'Stories that affect the team and passed the checks.',
      empty: 'Nothing to publish yet. When a story matches one of your topics and passes the checks, it appears here.' },
    check: { has: ['unsure'], about: 'These match your topics, but there is not enough to say they are true. They stay unpublished until you decide.',
      empty: 'Nothing is waiting for you.' },
    'left-out': { has: ['fake', 'hidden', 'off_topic', 'duplicate'], about: 'Not published, with the reason. The checks look for warning signs, so they can be wrong. Publish a story here if you know better.',
      empty: 'Nothing has been left out.' },
    tracking: {}, setup: {},
  };
  const WHY = { fake: 'Likely fake', hidden: 'Hidden by you', off_topic: 'Does not touch your topics', duplicate: 'Same story is already published' };
  const ORDER = ['fake', 'hidden', 'off_topic', 'duplicate'];
  let view = null, topic = '', days = 1, draft = null, timer = 0;

  const page = () => PAGES[location.hash.slice(1)] ? location.hash.slice(1) : 'published';
  const notice = text => { $('notice').textContent = text; $('notice').hidden = !text; };
  const ago = iso => {
    const minutes = Math.round((Date.now() - new Date(iso)) / 60000);
    if (minutes < 0) return new Date(iso).toLocaleDateString();
    if (minutes < 60) return `${minutes} min ago`;
    if (minutes < 1440) return `${Math.floor(minutes / 60)} h ago`;
    return new Date(iso).toLocaleDateString(undefined, { day: 'numeric', month: 'short' });
  };
  const clock = iso => new Date(iso).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
  const when = item => new Date(item.published || item.found);
  try { days = Number(localStorage.getItem('sankalan-days')) || 1; } catch { /* private window */ }
  $('period').value = String(days);
  const link = (url, text) => `<a href="${/^https?:/i.test(url) ? esc(url) : '#'}" target="_blank" rel="noopener noreferrer">${esc(text)}</a>`;

  function story(item, lead) {
    const bad = item.status === 'fake';
    const label = WHY[item.status] || item.topics.map(t => t[0]).join(', ');
    const buttons = item.choice
      ? `<button type="button" data-id="${item.id}" data-choice="">Undo my choice</button>`
      : (item.status === 'published' ? '' : `<button type="button" data-id="${item.id}" data-choice="publish">Publish</button> `)
        + (['published', 'unsure'].includes(item.status) ? `<button type="button" data-id="${item.id}" data-choice="hide">Hide</button>` : '');
    const words = item.topics.map(t => t[1].join(', ')).join(', ');
    return `<article class="${lead ? 'lead' : ''}"><div><span class="tag">${esc(label)}</span>
      <h2>${link(item.url, item.title)}</h2><p>${esc(item.summary)}</p>
      <p class="meta">${esc(item.source_name)}, ${item.published ? `${ago(item.published)}, ${clock(item.published)}` : 'no date given'}${
        item.also.length ? '. Also on ' + item.also.map(a => link(a.url, a.name)).join(', ') : ''}</p></div>
      <aside class="${bad ? 'bad' : ''}"><strong>Credibility ${item.score} of 100</strong>
      <ul>${item.reasons.map(r => `<li>${esc(r)}</li>`).join('')}${item.check_url ? `<li>${link(item.check_url, 'Read the fact-check')}</li>` : ''}
      ${words ? `<li>Mentions ${esc(words)}</li>` : ''}</ul>${buttons}</aside></article>`;
  }

  function draw() {
    if (!view) return;
    const name = page(), since = Date.now() - days * 864e5, recent = view.items.filter(i => when(i) >= since);
    const of = (...s) => recent.filter(i => s.includes(i.status));
    document.querySelectorAll('nav a').forEach(a => a.hash === '#' + name ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current'));
    for (const key of ['published', 'check', 'left-out']) $('n-' + key).textContent = of(...PAGES[key].has).length;
    const total = recent.length, good = of('published').length;
    $('headline').textContent = total ? `${good} of ${total} stories matter to ${view.settings.team}` : view.refreshing ? 'Reading your websites' : `No stories in the last ${days === 1 ? '24 hours' : days + ' days'}`;
    $('bar').innerHTML = total ? [['published', 'published', good, ''], ['check', 'need a look', of('unsure').length, ''],
      ['left-out', 'likely fake', of('fake').length, 'fake'], ['left-out', 'other subjects, repeats or hidden', of('off_topic', 'duplicate', 'hidden').length, '']]
      .map(([to, text, n, kind]) => `<a href="#${to}" class="${kind}" style="--n:${n}"><i></i><b>${n}</b>${text}</a>`).join('') : '';
    $('updated').textContent = view.refreshing ? 'Reading websites' : view.last_refresh ? 'Checked ' + ago(view.last_refresh.at) : '';
    $('refresh').disabled = view.refreshing;
    $('refresh').hidden = Boolean(api.static);
    $('news').hidden = name === 'setup' || name === 'tracking';
    $('tracking').hidden = name !== 'tracking';
    $('settings').hidden = name !== 'setup';
    if (name === 'tracking') return drawTracking();
    if (name === 'setup') { if (!draft) openSettings(); return; }
    const query = $('search').value.trim().toLowerCase(), here = of(...PAGES[name].has);
    const topics = view.settings.topics.map(t => t.name).filter(t => here.some(i => i.topics.some(x => x[0] === t)));
    if (!topics.includes(topic)) topic = '';
    $('about').textContent = PAGES[name].about;
    $('topics').innerHTML = topics.length > 1 ? ['', ...topics].map(t =>
      `<button type="button" data-topic="${esc(t)}" aria-pressed="${t === topic}">${esc(t || 'All topics')}</button>`).join('') : '';
    const shown = here.filter(i => (!topic || i.topics.some(t => t[0] === topic)) &&
      (!query || `${i.title} ${i.summary} ${i.source_name}`.toLowerCase().includes(query)));
    if (name === 'left-out') shown.sort((a, b) => ORDER.indexOf(a.status) - ORDER.indexOf(b.status));
    $('list').innerHTML = shown.map((i, n) => story(i, name === 'published' && !n && !query && !topic)).join('') ||
      `<p class="empty">${here.length ? 'No stories match your search.' : PAGES[name].empty}</p>`;
  }

  function drawTracking() {
    const N = 14, dayOf = d => new Date(d.getFullYear(), d.getMonth(), d.getDate());
    const today = dayOf(new Date()), list = [...Array(N)].map((_, n) => new Date(today.getFullYear(), today.getMonth(), today.getDate() - N + 1 + n));
    const good = view.items.filter(i => i.status === 'published');
    const rows = view.settings.topics.map(t => {
      const counts = list.map(d => good.filter(i => +dayOf(when(i)) === +d && i.topics.some(x => x[0] === t.name)).length);
      return { name: t.name, counts, total: counts.reduce((a, b) => a + b, 0) };
    }).sort((a, b) => b.total - a.total);
    const top = Math.max(1, ...rows.flatMap(r => r.counts)), label = d => d.toLocaleDateString(undefined, { day: 'numeric', month: 'short' });
    const status = view.last_refresh?.sources || {};
    $('tracking').innerHTML = `<h2>Published stories by topic</h2><p>One bar for each day, from ${label(list[0])} to today. A story can count for more than one topic.</p>
      ${rows.map(r => `<div class="trend"><strong>${esc(r.name)}</strong><div class="days" role="img" aria-label="${esc(r.name)}: ${r.counts.join(', ')}">${
        r.counts.map((n, i) => `<i class="${n ? '' : 'none'}" style="--h:${n / top * 100}%" title="${label(list[i])}: ${n}"></i>`).join('')}</div><b>${r.total}</b></div>`).join('')}
      <h2 style="margin-top:40px">Websites</h2><p>${api.static ? 'GitHub updates the page about every 15 minutes, day and night. Now and then an update comes late.' : `The app reads every website each ${view.settings.refresh_minutes} minutes, day and night.`} Counts cover the last 30 days.</p>
      <table><thead><tr><th>Website</th><th>Last read</th><th>Stories</th><th>Published</th></tr></thead><tbody>${view.settings.sources.map(s => {
        const r = status[s.id] || {}, mine = view.items.filter(i => i.source === s.id), news = s.kind !== 'checker';
        return `<tr class="${r.error ? 'err' : ''}"><td>${esc(s.name)}${r.error ? `<br>${esc(r.error)}` : ''}</td><td>${r.last_ok ? ago(r.last_ok) : 'Not yet'}</td>
          <td>${news ? mine.length : 'Checks'}</td><td>${news ? mine.filter(i => i.status === 'published').length : ''}</td></tr>`; }).join('')}</tbody></table>
      ${view.sign_in ? '<button type="button" id="sign-out">Sign out</button>' : ''}`;
  }

  function openSettings() {
    const s = view.settings;
    draft = { team: s.team, refresh_minutes: s.refresh_minutes, sources: s.sources.map(x => ({ ...x })),
      topics: s.topics.map(t => ({ name: t.name, keywords: t.keywords.join(', '), ignore: t.ignore.join(', ') })) };
    drawSettings();
  }
  const field = (label, id, value, extra = '') => `<label>${label}<input id="${id}" data-path="${id}" value="${esc(value)}" ${extra}></label>`;
  const select = (label, id, value, options) => `<label>${label}<select id="${id}" data-path="${id}">${
    options.map(([v, t]) => `<option value="${v}"${v === value ? ' selected' : ''}>${t}</option>`).join('')}</select></label>`;

  function drawSettings() {
    const status = view.last_refresh?.sources || {};
    $('settings').innerHTML = `<h2>Team</h2><div class="row pair">${field('Team name', 'team', draft.team, 'required')}
      ${field('Check every (minutes)', 'refresh_minutes', draft.refresh_minutes, 'type="number" min="5" max="1440" required')}</div>
      <h2>Websites</h2><p>Add a news feed or the address of a page with headlines. High trust is published on its own. Medium trust needs a second website to report the same story. Fact-checkers are not published. They are used to catch false stories. Company filings are kept when their title names a company or word you follow.</p>
      ${draft.sources.map((s, i) => { const r = status[s.id];
        return `<div class="row site">${field('Name', `sources.${i}.name`, s.name, 'required')}${field('Address', `sources.${i}.url`, s.url, 'type="url" required')}
        ${select('Trust', `sources.${i}.trust`, s.trust, [['high', 'High'], ['medium', 'Medium'], ['low', 'Low']])}
        ${select('Used for', `sources.${i}.kind`, s.kind, [['news', 'News'], ['filings', 'Company filings'], ['checker', 'Fact-checking']])}
        <button type="button" data-remove="sources.${i}" aria-label="Remove ${esc(s.name || 'website')}">Remove</button>
        ${r ? `<small class="${r.error ? 'err' : ''}">${r.error ? esc(r.error) : `${r.count} ${r.count === 1 ? 'story' : 'stories'} read at the last check`}</small>` : ''}</div>`; }).join('')}
      <button type="button" data-add="sources">Add a website</button>
      <h2>What affects the team</h2><p>A story is kept when it mentions a word from any topic. Put commas between words. A story with an ignored word does not count for that topic.</p>
      ${draft.topics.map((t, i) => `<div class="row topic">${field('Topic', `topics.${i}.name`, t.name, 'required')}
        ${field('Words to look for', `topics.${i}.keywords`, t.keywords, 'required')}${field('Words to ignore', `topics.${i}.ignore`, t.ignore)}
        <button type="button" data-remove="topics.${i}" aria-label="Remove ${esc(t.name || 'topic')}">Remove</button></div>`).join('')}
      <button type="button" data-add="topics">Add a topic</button>
      ${api.static ? `<p style="margin-top:32px">This page cannot save changes. ${view.edit_url ? link(view.edit_url, 'Edit the list on GitHub') : 'Edit defaults.json'}, and the next update uses it.</p>` : ''}
      <div class="save"${api.static ? ' hidden' : ''}><button class="main">Save</button><button type="button" data-cancel>Discard changes</button></div>`;
  }

  async function load() {
    clearTimeout(timer);
    try {
      view = await api.view();
      notice(view.sample || (view.settings.guesses && !api.static ? 'The websites and topics are starting guesses. Change them under Websites and topics.' : ''));
      draw();
    } catch { notice('The app is not answering. Check that it is still running.'); }
    timer = setTimeout(load, view?.refreshing ? 2000 : 60000);
  }
  async function act(work) {
    try { await work(); await load(); return true; } catch (err) { notice(err.message); return false; }
  }

  addEventListener('hashchange', () => { draw(); });
  $('search').addEventListener('input', draw);
  $('period').addEventListener('change', e => {
    days = Number(e.target.value);
    try { localStorage.setItem('sankalan-days', days); } catch { /* private window */ }
    draw();
  });
  $('tracking').addEventListener('click', e => { if (e.target.id === 'sign-out') send('/api/logout', {}).finally(() => location.reload()); });
  $('refresh').addEventListener('click', () => act(async () => {
    $('refresh').disabled = true;
    await api.refresh();
    await new Promise(done => setTimeout(done, 400));
  }));
  $('topics').addEventListener('click', e => { const b = e.target.closest('button'); if (b) { topic = b.dataset.topic; draw(); } });
  $('list').addEventListener('click', e => {
    const b = e.target.closest('button[data-id]');
    if (b) act(() => api.choose(Number(b.dataset.id), b.dataset.choice || null,
      view.items.find(i => i.id === Number(b.dataset.id))?.url));
  });
  $('settings').addEventListener('input', e => {
    const path = e.target.dataset.path?.split('.');
    if (path) path.length === 1 ? draft[path[0]] = e.target.value : draft[path[0]][path[1]][path[2]] = e.target.value;
  });
  $('settings').addEventListener('click', e => {
    const { add, remove, cancel } = e.target.dataset;
    if (add) {
      draft[add].push(add === 'sources' ? { name: '', url: '', trust: 'medium', kind: 'news' } : { name: '', keywords: '', ignore: '' });
      drawSettings();
      $(`${add}.${draft[add].length - 1}.name`).focus();
    } else if (remove) {
      const [list, index] = remove.split('.');
      draft[list].splice(index, 1);
      drawSettings();
    } else if (cancel !== undefined) openSettings();
  });
  $('settings').addEventListener('submit', async e => {
    e.preventDefault();
    const list = text => text.split(',').map(w => w.trim()).filter(Boolean);
    const saved = await act(() => api.save({ ...draft, topics: draft.topics.map(t => ({ name: t.name, keywords: list(t.keywords), ignore: list(t.ignore) })) }));
    if (saved) { draft = null; location.hash = '#published'; scrollTo(0, 0); }
    else scrollTo(0, 0);
  });
  load();
}
