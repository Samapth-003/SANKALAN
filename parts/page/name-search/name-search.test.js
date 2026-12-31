import test from 'node:test';
import assert from 'node:assert/strict';
import {apart, nameSearch} from './name-search.js';

const find = nameSearch([{name: 'Tata Motors', codes: ['TATAMOTORS']}, {name: 'Tata Consultancy Services', codes: ['TCS', '532540']}, {name: 'Honasa Consumer', codes: ['HONASA']}, {name: "Dr. Reddy's Laboratories"}]);
const names = t => find(t).hits.map(x => x.name);

test('codes, starts, words and initials', () => {
  assert.deepEqual(names('tcs'), ['Tata Consultancy Services']); assert.deepEqual(names('532540'), ['Tata Consultancy Services']);
  assert.deepEqual(names('tata'), ['Tata Motors', 'Tata Consultancy Services']); assert.deepEqual(names('consumer hon'), ['Honasa Consumer']); assert.deepEqual(names('drl'), ["Dr. Reddy's Laboratories"]);
  assert.deepEqual(names('dr reddys'), ["Dr. Reddy's Laboratories"]);
});
test('a wrong spelling finds the nearest name', () => { const r = find('honsa'); assert.equal(r.hits[0].name, 'Honasa Consumer'); assert.ok(r.close); assert.equal(apart('infosis', 'infosys'), 1); });
test('nothing', () => { assert.deepEqual(find('t').hits, []); assert.deepEqual(find('zzzzzz'), {hits: [], close: false}); });
