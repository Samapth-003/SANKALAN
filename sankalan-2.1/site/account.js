'use strict';
// Registering, signing in, and the watchlist of each person. account-service.js does the talking to the outside service.
// Without a project in config.js nothing here shows, and the watchlist stays in the browser as before.
{
const S = self.SERVICE, on = S.ready, $ = s => document.querySelector(s);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const when = t => t ? new Date(t).toLocaleString('en-IN', {timeZone: 'Asia/Kolkata', day: 'numeric', month: 'long', year: 'numeric', hour: 'numeric', minute: '2-digit'}) : '';
let app = null, want = 'register', email = '', user = '', wish = '', note = '', bad = false, busy = false, entry = null, failed = '', closing = false, timer = 0;
const say = (t, wrong = false) => { note = t; bad = wrong; };
const field = (id, label, type, fill, value = '') => `<label for="${id}">${label}</label><input id="${id}" type="${type}" autocomplete="${fill}" value="${esc(value)}" required${type === 'password' ? ` minlength="${fill === 'new-password' ? 8 : 1}" maxlength="128"` : ' maxlength="254" inputmode="email" spellcheck="false" autocapitalize="none"'}>`;
const nameField = (value, label) => `<label for="user">${label}</label><input id="user" type="text" autocomplete="nickname" maxlength="30" spellcheck="false" value="${esc(value)}">`;
const clean = s => s.replace(/\p{C}/gu, '').replace(/\s+/g, ' ').trim().slice(0, 30);
const answer = () => `<p class="answer${bad ? ' wrong' : ''}" role="status">${esc(note)}</p>`;
const card = (title, lead, body) => `<section class="account"><h1>${title}</h1><p class="lead">${lead}</p>${body}</section>`;

function form() {
  const reg = want === 'register', left = app.get().length;
  return card(reg ? 'Register for your own watchlist' : want === 'reset' ? 'Choose a new password' : 'Sign in to your watchlist',
    want === 'reset' ? 'Type your email. If it is registered, you get a link to choose a new password.' : `${wish ? `Then ${esc(app.name(wish))} is added to your list. ` : ''}Each person has their own list, on every phone and computer they sign in on. All the news stays open without registering.`,
    `${want === 'reset' ? '' : `<div class="row" role="group" aria-label="New or registered">${[['register', 'I am new here'], ['signin', 'I am registered']].map(([k, l]) => `<button type="button" class="chip" data-account="${k}" aria-pressed="${k === want}">${l}</button>`).join('')}</div>`}
    <form data-form="${want}">${reg ? nameField(user, 'User name, shown in place of your email (optional)') : ''}${field('email', 'Email', 'email', 'username', email)}${want === 'reset' ? '' : field('password', reg ? 'Password, at least 8 characters' : 'Password', 'password', reg ? 'new-password' : 'current-password')}
    <button class="chip solid"${busy ? ' disabled' : ''}>${reg ? 'Register' : want === 'reset' ? 'Send the link' : 'Sign in'}</button>${reg ? '' : `<button type="button" class="star" data-account="${want === 'reset' ? 'signin' : 'reset'}">${want === 'reset' ? 'Back to sign in' : 'I forgot my password'}</button>`}</form>${answer()}
    ${reg ? `<p class="stamp">We send a link to your email to confirm that it is yours.${left ? ` The ${left === 1 ? 'company' : left + ' companies'} already saved in this browser will move to your list.` : ''}</p><details class="privacy"><summary>Privacy</summary><p>Your email is only for signing in and for the links you ask us to send. The person who runs this website can see your user name, your email and when you registered. Other visitors cannot. You can delete your account at any time.</p></details>` : ''}`);
}
const wait = () => card('Confirm your email', `We sent a link to <b>${esc(S.me.email)}</b>. Press it, then come back here. This page notices it by itself.`,
  `<p class="lead">No email? Look in the spam folder, and check that the address above is right.</p><div class="row"><button class="chip" data-account="again"${busy ? ' disabled' : ''}>Send the link again</button><button class="chip" data-account="out">Use another email</button></div>${answer()}`);
function mine() {
  return card(S.me.name ? esc(S.me.name) : 'Your account', 'You sign in with your email. The website shows your user name.', `<form data-form="name">${nameField(S.me.name || '', 'User name, shown in place of your email')}<button class="chip"${busy ? ' disabled' : ''}>Save the name</button></form>
    <table class="quotes"><tbody><tr><th scope="row">Email</th><td>${esc(S.me.email)}</td></tr><tr><th scope="row">Registered</th><td>${when(entry?.registeredAt) || 'Loading…'}</td></tr><tr><th scope="row">Email confirmed</th><td>${when(entry?.confirmedAt) || 'Loading…'}</td></tr><tr><th scope="row">Companies on your watchlist</th><td><a href="#watchlist">${app.get().length}</a></td></tr></tbody></table>
    <div class="row"><button class="chip" data-account="out">Sign out</button><button class="chip" data-account="password"${busy ? ' disabled' : ''}>Change password</button><button class="chip" data-account="close" aria-expanded="${closing}">Delete my account</button></div>
    ${closing ? `<form data-form="remove"><p>This deletes your account, your email and your watchlist. It cannot be undone.</p>${field('password', 'Password', 'password', 'current-password')}<button class="chip solid"${busy ? ' disabled' : ''}>Delete everything</button></form>` : ''}${answer()}`);
}
const signed = () => !!S.me?.confirmed;
function header() { const a = $('#who'); if (!a) return; a.hidden = !on; a.querySelector('span').textContent = a.title = S.me ? S.me.name || 'Your account' : 'Register or sign in'; a.setAttribute('aria-label', S.me?.name ? 'Your account, ' + S.me.name : a.title); }
const show = () => { header(); if (['account', 'watchlist'].includes(app.view())) app.redraw(); };

// Brings the list of this person into the page. A list kept in the browser before registering moves along once.
async function sync() {
  clearTimeout(timer); if (!S.me) return;
  const uid = S.me.uid, same = () => S.me?.uid === uid;
  try {
    if (!S.me.confirmed && !await S.check()) { if (same()) timer = setTimeout(sync, document.hidden ? 30000 : 5000); return; }
    if (!same()) return; const e = await S.record(); if (!same()) return; entry = e;
    const add = [...new Set([wish, ...(S.me.moved ? [] : app.get())])].filter(Boolean); if (add.length) await S.change(add.reverse(), true);
    const l = await S.list(); if (!same()) return; wish = ''; app.set(l); S.note({moved: true}); failed = ''; show();
  } catch (e) {
    if (e.code === 'SIGNED_OUT') { leave('You were signed out. Sign in again.'); return; }
    if (same()) { if (S.me.confirmed) { failed = 'Your list could not be loaded just now. This page tries again by itself.'; show(); } timer = setTimeout(sync, 30000); }
  }
}
function leave(text = '') { clearTimeout(timer); S.signOut(); app.set([]); entry = null; closing = false; wish = ''; failed = ''; want = 'signin'; say(text, !!text); show(); }
async function act(work) { if (busy) return; busy = true; say(''); for (const b of document.querySelectorAll('.account button')) b.disabled = true; try { await work(); } catch (e) { say(e.message, true); } busy = false; show(); }

self.ACCOUNT = {
  on,
  // The page to show in place of the watchlist, or nothing for a signed-in person
  gate: () => !on || signed() && S.me.moved ? '' : signed() ? card('Watchlist', failed ? esc(failed) : 'Loading your list…', '') : S.me ? wait() : form(),
  page: () => !on ? '' : signed() ? mine() : S.me ? wait() : form(),
  lead: () => on ? `Companies you follow, saved ${S.me.name ? 'for ' + esc(S.me.name) : 'in your account'}. <a href="#account">Your account</a>` : 'Companies you follow, kept in this browser.',
  trouble: () => failed ? `<p class="answer wrong" role="status">${esc(failed)}</p>` : '',
  typing: () => [...document.querySelectorAll('.account input')].some(i => i.value !== i.defaultValue),
  may(company) { if (!on || signed() && S.me.moved) return true; wish = company; say(''); location.hash = 'watchlist'; return false; },
  // The page shows the change at once. If it cannot be saved, the list goes back to what is saved.
  async change(company, added) {
    if (!on) return;
    try { await S.change([company], added); if (failed) { failed = ''; show(); } }
    catch (e) { if (e.code === 'SIGNED_OUT') { leave('You were signed out. Sign in again.'); return; } const l = app.get(); app.set(added ? l.filter(x => x !== company) : [company, ...l]); failed = e.code === 'PERMISSION_DENIED' && l.length > 200 ? 'A watchlist holds up to 200 companies. Remove one first.' : `${app.name(company)} could not be ${added ? 'added' : 'removed'}. Check your connection and try again.`; app.redraw(); }
  },
  start(a) { app = a; if (!on) return; header(); sync(); },
};
if (on) {
  addEventListener('account', () => { if (!S.me) { app.set([]); entry = null; } show(); sync(); });      // signed in or out in another tab
  document.addEventListener('visibilitychange', () => { if (!document.hidden && S.me && !busy) sync(); });
  addEventListener('hashchange', () => { closing = false; say(''); });
  document.addEventListener('submit', e => {
    const what = e.target.dataset?.form; if (!what) return; e.preventDefault(); const pw = $('#password')?.value || '';
    if ($('#user')) user = clean($('#user').value);
    if (what === 'name') { act(async () => { await S.setName(user); say(user ? 'Saved. The website now shows this name.' : 'Saved. The website shows no name.'); }); return; }
    if (what !== 'remove') { email = $('#email').value.trim(); if (!/^[^\s@]+@[^\s@]+\.[^\s@.]{2,}$/.test(email)) { say('This is not a complete email address.', true); show(); return; } }
    act(async () => {
      if (what === 'reset') { await S.sendReset(email); say('If this email is registered, the link is on its way. Look in the spam folder too.'); }
      else if (what === 'remove') { await S.remove(pw); leave(); want = 'register'; say('Your account, your email and your watchlist are deleted.'); }
      else { try { await (what === 'register' ? S.register(email, pw, user) : S.signIn(email, pw)); } catch (x) { if (x.code === 'EMAIL_EXISTS') want = 'signin'; if (S.me && what === 'register') x.message = 'You are registered, but the email could not be sent. Press "Send the link again" in a minute.'; throw x; } finally { if (S.me) sync(); } }
    });
  });
  document.addEventListener('click', e => {
    const what = e.target.closest('[data-account]')?.dataset.account; if (!what) return;
    if (['register', 'signin', 'reset'].includes(what)) { email = $('#email')?.value || email; user = $('#user')?.value || user; want = what; say(''); show(); $('#user, #email')?.focus(); }
    else if (what === 'out') leave();
    else if (what === 'close') { closing = !closing; say(''); show(); }
    else if (what === 'again') act(async () => { await S.sendLink(); say('Sent again.'); });
    else if (what === 'password') act(async () => { await S.sendReset(S.me.email); say('We sent you an email with a link to choose a new password.'); });
  });
}
}
