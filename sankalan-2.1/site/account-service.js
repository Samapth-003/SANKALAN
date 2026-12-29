'use strict';
// Accounts and watchlists in Firebase (Google), through its web addresses, so that no outside script runs on the page.
// The key in config.js only names the project and is public by design. What protects the data is ../firebase/firestore.rules.
{
const A = self.SANKALAN?.account || {}, KEY = 'sankalan-account';
const ID = 'https://identitytoolkit.googleapis.com/v1/accounts:', TOKEN = 'https://securetoken.googleapis.com/v1/token', ROOT = `projects/${A.project}/databases/(default)/documents`, DB = 'https://firestore.googleapis.com/v1/' + ROOT;
const SAY = {
  EMAIL_EXISTS: 'This email is already registered. Sign in instead.', INVALID_EMAIL: 'This is not a valid email address.', MISSING_EMAIL: 'Type your email address first.',
  INVALID_LOGIN_CREDENTIALS: 'The email or the password is not right.', INVALID_PASSWORD: 'The email or the password is not right.', EMAIL_NOT_FOUND: 'The email or the password is not right.',
  WEAK_PASSWORD: 'Choose a longer password.', PASSWORD_DOES_NOT_MEET_REQUIREMENTS: 'Choose a stronger password.', USER_DISABLED: 'This account has been switched off.',
  TOO_MANY_ATTEMPTS_TRY_LATER: 'Too many tries. Wait a few minutes and try again.', QUOTA_EXCEEDED: "Today's limit for emails is reached. Try again tomorrow.", RESET_PASSWORD_EXCEED_LIMIT: "Today's limit for emails is reached. Try again tomorrow.", PERMISSION_DENIED: 'This is not allowed for your account.',
};
const fault = code => Object.assign(Error(SAY[code] || 'That did not work. Check your connection and try again.'), {code});
let me = null;
const read = () => { try { me = JSON.parse(localStorage.getItem(KEY) || 'null'); } catch { me = null; } };
const save = v => { me = v; try { v ? localStorage.setItem(KEY, JSON.stringify(v)) : localStorage.removeItem(KEY); } catch {} };
read(); addEventListener('storage', e => { if (e.key === KEY) { read(); dispatchEvent(new Event('account')); } });

async function call(url, body, head = {}, method = 'POST') {
  let r, j; try { r = await fetch(url, {method, headers: {...(body && !(body instanceof URLSearchParams) ? {'Content-Type': 'application/json'} : {}), ...head}, body: !body ? undefined : body instanceof URLSearchParams ? body : JSON.stringify(body)}); j = await r.json(); } catch { throw fault('OFFLINE'); }
  if (!r.ok) throw fault(j.error?.status === 'PERMISSION_DENIED' ? 'PERMISSION_DENIED' : r.status === 404 ? 'NOT_FOUND' : String(j.error?.message || '').split(/[\s:]/)[0]);
  return j;
}
const id = (what, body) => call(`${ID}${what}?key=${A.key}`, body);
const until = s => Date.now() + (Number(s) - 60) * 1000;
async function token(fresh) {
  if (!me) throw fault('SIGNED_OUT');
  if (fresh || me.until < Date.now()) {
    const uid = me.uid;
    try { const j = await call(`${TOKEN}?key=${A.key}`, new URLSearchParams({grant_type: 'refresh_token', refresh_token: me.refresh})); if (me?.uid !== uid) throw fault('SIGNED_OUT'); save({...me, token: j.id_token, refresh: j.refresh_token, until: until(j.expires_in)}); }
    catch (e) { if (/^(TOKEN_EXPIRED|USER_DISABLED|USER_NOT_FOUND|INVALID_REFRESH_TOKEN)$/.test(e.code)) { if (me?.uid === uid) save(null); throw fault('SIGNED_OUT'); } throw e; }
  }
  return me.token;
}
const db = async (path, body, method) => call(DB + path, body, {Authorization: 'Bearer ' + await token()}, method);
const enter = j => save({uid: j.localId, email: j.email, token: j.idToken, refresh: j.refreshToken, until: until(j.expiresIn), confirmed: false, moved: false});
const now = field => ({fieldPath: field, setToServerValue: 'REQUEST_TIME'});
const person = d => ({name: d.fields.name?.stringValue || '', email: d.fields.email?.stringValue || '', registeredAt: d.fields.registeredAt?.timestampValue, confirmedAt: d.fields.confirmedAt?.timestampValue});
const get = async path => { try { return await db(path, null, 'GET'); } catch (e) { if (e.code === 'NOT_FOUND') return null; throw e; } };
const write = w => db(':commit', {writes: [w]});

self.SERVICE = {
  ready: !!(A.project && A.key),
  get me() { return me; },
  note(v) { if (me) save({...me, ...v}); },
  async register(email, password, name) { enter(await id('signUp', {email, password, returnSecureToken: true})); if (name) save({...me, name, rename: true}); await this.record(); await this.sendLink(); },
  async signIn(email, password) { enter(await id('signInWithPassword', {email, password, returnSecureToken: true})); await this.check(); },
  signOut() { save(null); },
  async sendLink() { await id('sendOobCode', {requestType: 'VERIFY_EMAIL', idToken: await token()}); },
  async sendReset(email) { try { await id('sendOobCode', {requestType: 'PASSWORD_RESET', email}); } catch (e) { if (e.code !== 'EMAIL_NOT_FOUND') throw e; } },   // never says whether an email is registered
  // Has the link in the email been pressed? It can be pressed on another device, so the page has to ask.
  async check() {
    if (me?.confirmed) return true;
    const uid = me?.uid, u = (await id('lookup', {idToken: await token()})).users?.[0]; if (me?.uid !== uid) return false;
    if (u?.emailVerified) { await token(true); save({...me, confirmed: true}); }
    return !!me?.confirmed;
  },
  // The entry that the owner sees. Written at registration, and completed with the time of confirmation.
  async record() {
    const path = `/people/${me.uid}`, name = ROOT + path; let d = await get(path);
    if (!d) { await write({update: {name, fields: {email: {stringValue: me.email}}}, updateTransforms: [now('registeredAt')], currentDocument: {exists: false}}); d = await get(path); }
    if (me.confirmed && !d.fields.confirmedAt) { await write({update: {name, fields: {}}, updateMask: {fieldPaths: []}, updateTransforms: [now('confirmedAt')], currentDocument: {exists: true}}); d = await get(path); }
    // A user name that could not be saved yet is tried again at each visit, and never stops the registration
    if (me.rename) try { await this.setName(me.name); } catch (e) { if (e.code === 'SIGNED_OUT') throw e; } else if (person(d).name !== (me.name || '')) save({...me, name: person(d).name});
    return {...person(d), name: me.name || ''};
  },
  async setName(name) { await write({update: {name: `${ROOT}/people/${me.uid}`, fields: {name: {stringValue: name}}}, updateMask: {fieldPaths: ['name']}, currentDocument: {exists: true}}); save({...me, name, rename: false}); },
  async list() { const d = await get(`/watchlists/${me.uid}`); return (d?.fields.companies?.arrayValue?.values || []).map(v => v.stringValue).filter(Boolean).reverse(); },   // newest first
  // Adds or takes out single companies, so that two open devices never undo each other's changes
  async change(companies, on) { const l = {values: companies.map(c => ({stringValue: c}))}; await write({update: {name: `${ROOT}/watchlists/${me.uid}`, fields: {}}, updateMask: {fieldPaths: []}, updateTransforms: [{fieldPath: 'companies', [on ? 'appendMissingElements' : 'removeAllFromArray']: l}]}); },
  async remove(password) {
    const keep = me; const j = await id('signInWithPassword', {email: me.email, password, returnSecureToken: true}); save({...keep, token: j.idToken, refresh: j.refreshToken, until: until(j.expiresIn)});
    if (me.confirmed) await db(`/watchlists/${me.uid}`, null, 'DELETE'); await db(`/people/${me.uid}`, null, 'DELETE');
    await id('delete', {idToken: me.token}); save(null);
  },
  // Visitors, as numbers per day (visits.js). Adding 1 needs no account; reading is for the owner.
  async count(day, what) { const r = await fetch(DB + ':commit', {method: 'POST', keepalive: true, headers: {'Content-Type': 'application/json'}, body: JSON.stringify({writes: [{update: {name: `${ROOT}/visits/${day}`, fields: {}}, updateMask: {fieldPaths: []}, updateTransforms: what.map(w => ({fieldPath: w, increment: {integerValue: '1'}}))}]})}); if (!r.ok) throw fault('NOT_COUNTED'); },
  async visits(days) {
    const row = d => [d.name.split('/').pop(), Object.fromEntries(Object.entries(d.fields || {}).map(([k, v]) => [k, Number(v.integerValue)]))];
    if (days) return (await Promise.all(days.map(d => get('/visits/' + d)))).filter(Boolean).map(row);
    const all = []; let next = ''; do { const j = await db(`/visits?pageSize=300${next && '&pageToken=' + encodeURIComponent(next)}`, null, 'GET'); all.push(...(j.documents || []).map(row)); next = j.nextPageToken || ''; } while (next); return all;
  },
  async people() { const all = []; let next = ''; do { const j = await db(`/people?pageSize=300${next && '&pageToken=' + encodeURIComponent(next)}`, null, 'GET'); all.push(...(j.documents || []).map(person)); next = j.nextPageToken || ''; } while (next); return all; },
};
}
