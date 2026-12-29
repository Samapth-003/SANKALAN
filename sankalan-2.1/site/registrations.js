'use strict';
// The owner's own page: who registered, and when. Nothing links to it. Its address is no secret and needs none:
// firestore.rules give the list to the owner's confirmed email alone, whoever opens the page.
{
const S = self.SERVICE, main = document.querySelector('#main'), KEY = 'sankalan-registrations-seen';
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const when = t => new Date(t).toLocaleString('en-IN', {timeZone: 'Asia/Kolkata', day: 'numeric', month: 'short', year: 'numeric', hour: 'numeric', minute: '2-digit', second: '2-digit'});
let seen = ''; try { seen = localStorage.getItem(KEY) || ''; } catch {}
let note = '', timer = 0;
const paint = (lead, body) => { main.innerHTML = `<h1>Registrations</h1><p class="lead">${lead}</p>${body}${note ? `<p class="answer wrong" role="status">${esc(note)}</p>` : ''}`; };
const door = () => paint('Only the owner of SANKALAN 2.0 can see this list. Sign in with your own email.', `<div class="account"><form><label for="email">Email</label><input id="email" type="email" autocomplete="username" required><label for="password">Password</label><input id="password" type="password" autocomplete="current-password" required><button class="chip solid">Sign in</button></form></div>`);
function list(all) {
  all.sort((a, b) => String(b.registeredAt).localeCompare(String(a.registeredAt)));
  const fresh = all.filter(p => seen && p.registeredAt > seen).length, sure = all.filter(p => p.confirmedAt).length;
  document.title = fresh ? `(${fresh} new) Registrations` : 'Registrations';
  paint(`<b>${all.length}</b> registered, <b>${sure}</b> of them with a confirmed email. Newest first, in Indian time. This page checks for new people every minute.`,
    `${all.length ? `<div class="scroll"><table class="quotes people"><thead><tr><th scope="col">Email</th><th scope="col">User name</th><th scope="col">Registered</th><th scope="col">Email confirmed</th></tr></thead><tbody>${all.map(p => `<tr><th scope="row">${esc(p.email)}${seen && p.registeredAt > seen ? ' <span class="flag">New</span>' : ''}</th><td data-l="User name">${p.name ? esc(p.name) : '<span class="mute">None</span>'}</td><td data-l="Registered">${when(p.registeredAt)}</td><td data-l="Confirmed">${p.confirmedAt ? when(p.confirmedAt) : '<span class="mute">Not yet</span>'}</td></tr>`).join('')}</tbody></table></div>` : '<p class="empty">Nobody has registered yet.</p>'}
    <p class="stamp">"Not yet" means that the link in the email was not pressed, or that the person has not opened the website since. Until then the address may not be theirs. People who delete their account leave this list. Checked at ${when(Date.now())}.</p><div class="row"><button class="chip" id="out">Sign out</button></div>`);
  if (all[0]) try { localStorage.setItem(KEY, all[0].registeredAt); } catch {}
}
async function load() {
  clearTimeout(timer); if (!S.me) { door(); return; }
  try { if (await S.check()) await S.record(); const all = await S.people(); note = ''; list(all); timer = setTimeout(load, 60000); }
  catch (e) {
    if (e.code === 'SIGNED_OUT') { note = 'You were signed out. Sign in again.'; door(); }
    else if (e.code === 'PERMISSION_DENIED') { note = ''; paint(`You are signed in as ${esc(S.me.email)}. This list is only for the owner of SANKALAN 2.0${S.me.confirmed ? '' : ', and this email is not confirmed yet'}.`, '<div class="row"><button class="chip" id="out">Sign out</button></div>'); }
    else { if (!main.querySelector('table')) paint('The list did not load. This page tries again by itself.', ''); timer = setTimeout(load, 15000); }
  }
}
main.addEventListener('submit', async e => { e.preventDefault(); const f = e.target, b = f.querySelector('button'), m = f.email.value.trim(); b.disabled = true; note = ''; try { await S.signIn(m, f.password.value); load(); } catch (x) { note = x.message; door(); main.querySelector('#email').value = m; } });
main.addEventListener('click', e => { if (e.target.id === 'out') { S.signOut(); note = ''; door(); } });
addEventListener('account', load); document.addEventListener('visibilitychange', () => { if (!document.hidden && S.me) load(); });
if (S.ready) load(); else paint('Registration is not switched on yet.', '');
}
