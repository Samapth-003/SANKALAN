// Runs against a small stand-in for Firebase, never the real one.
import test from 'node:test';
import assert from 'node:assert/strict';
import {accounts} from './accounts.js';

const memory = new Map();
Object.defineProperty(globalThis, 'localStorage', {value: {getItem: k => memory.get(k) ?? null, setItem: (k, v) => memory.set(k, v), removeItem: k => memory.delete(k)}, configurable: true});
let verified = false, people = null, list = [], sent = [];
globalThis.fetch = async (url, {method, body, headers}) => {
  const reply = (j, status = 200) => ({ok: status < 400, status, json: async () => j}), data = typeof body === 'string' ? JSON.parse(body) : {};
  sent.push(url);
  if (url.includes(':signUp') || url.includes(':signInWithPassword')) return data.password === 'secret1' ? reply({localId: 'u1', email: data.email, idToken: 't', refreshToken: 'r', expiresIn: '3600'}) : reply({error: {message: 'INVALID_LOGIN_CREDENTIALS'}}, 400);
  if (url.includes(':sendOobCode')) return reply({});
  if (url.includes(':lookup')) return reply({users: [{emailVerified: verified}]});
  if (url.includes('securetoken')) return reply({id_token: 't2', refresh_token: 'r2', expires_in: '3600'});
  assert.match(headers.Authorization, /^Bearer t/);
  if (method === 'GET') { const d = url.includes('/people/') ? people : list.length ? {fields: {companies: {arrayValue: {values: list.map(v => ({stringValue: v}))}}}} : null; return d ? reply(d) : reply({error: {status: 'NOT_FOUND'}}, 404); }
  const w = data.writes[0], change = w.updateTransforms?.[0];
  if (w.update.name.includes('/people/')) people ??= {fields: {email: w.update.fields.email}};
  if (w.update.name.includes('/people/') && change?.fieldPath === 'confirmedAt') people.fields.confirmedAt = {timestampValue: '2026-12-31T00:00:00Z'};
  if (change?.appendMissingElements) list.push(...change.appendMissingElements.values.map(v => v.stringValue));
  if (change?.removeAllFromArray) list = list.filter(x => !change.removeAllFromArray.values.some(v => v.stringValue === x));
  return reply({});
};

test('from registering to a saved list', async () => {
  const s = accounts({project: 'p', key: 'k'});
  assert.ok(s.ready); assert.equal(accounts({project: '', key: ''}).ready, false);
  await s.register('a@b.example', 'secret1'); assert.equal(s.me.confirmed, false); assert.equal(await s.check(), false);
  assert.ok(sent.some(u => u.includes(':sendOobCode')));
  verified = true; assert.equal(await s.check(), true); assert.ok((await s.record()).confirmedAt);
  await s.change(['One', 'Two'], true); assert.deepEqual(await s.list(), ['Two', 'One']);
  await s.change(['One'], false); assert.deepEqual(await s.list(), ['Two']);
  assert.equal(accounts({project: 'p', key: 'k'}).me.email, 'a@b.example');      // remembered in the browser
  s.signOut(); assert.equal(s.me, null); await assert.rejects(s.list(), {code: 'SIGNED_OUT'});
});
test('a wrong password is said in words', async () => { await assert.rejects(accounts({project: 'p', key: 'k'}).signIn('a@b.example', 'wrong'), {code: 'INVALID_LOGIN_CREDENTIALS', message: 'The email or the password is not right.'}); });
