// Run: node --test tests/*.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
globalThis.self = globalThis;
await import('../site/tone.js');
const {read, words, match, asksTrade, answer, layout} = globalThis.TONE;
const is = (label, ...l) => { for (const t of l) assert.equal(read(t).label, label, t + ' ' + JSON.stringify(read(t))); };

test('clear wording', () => {
  is('positive', 'Asian shares rise on US-China trade truce extension', 'Company bags order worth Rs 500 crore', 'BEL receives orders worth Rs 1,035 crore', 'Net profit jumps 40% to a record high', 'Received a Letter of Award from K. Raheja Corp', 'The order dropped all allegations raised in a show cause notice');
  is('negative', 'Hormuz ship attacks reach new weekly record', 'Company reports net loss', 'The Chief Executive resigned', 'Oil prices fall over 3%', 'Rating downgraded to BB', 'Trump threatens new tariffs on India');
  is('neutral', 'RBI Bulletin, December 2026', 'The board approved the grant of stock options', 'Loss of share certificates', 'Record date for the meeting');
});
test('a tax or court order is not a customer order', () => {
  assert.notEqual(read('', 'The company received an order from the Deputy Commissioner of State Tax. The order demands tax of Rs. 8,25,974 and a penalty.').label, 'positive');
  is('negative', 'The company received an order from the Commissioner with a penalty of Rs 4 lakh');
});
test('denied bad news is not negative', () => is('neutral', 'The bank stated there is no evidence of fraud', 'Company denies raids'));
test('the reading of the update comes before the word lists', () => {
  const oil = ['positive', 'Oil price', 'Oil prices fall', 1];
  assert.equal(read('Oil prices fall over 3%').label, 'negative'); assert.equal(read('Oil prices fall over 3%', '', oil).label, 'positive');
  assert.match(answer('Why?', [{name: 'Mint', title: 'Oil prices fall over 3%', tone: oil}]), /^Positive \| 1 \| Oil prices fall over 3% \| Oil price: "Oil prices fall"$/m);
  assert.equal(read('Net profit jumps', '', ['neutral', '', '', 0.6]).label, 'neutral');
  assert.equal(read('Net profit jumps', '', ['great']).label, 'positive');
  assert.deepEqual(read('x', '', ['negative', 'a|b', 'c [1] "d"', 1]).why, ['c  1   d']);
});
test('a reading that the model was not sure of', () => {
  const l = [['Alpha to invest more', 'unsure'], ['Beta wins order', 'positive'], ['Gamma profit falls', 'negative'], ['Delta wins order', 'positive']].map(([title, k]) => ({name: 'Mint', title, tone: [k, '', '', k === 'unsure' ? 0.4 : 0.9]}));
  assert.deepEqual([read('Net profit jumps', '', ['unsure', '', '', 0.4]).label, read('Net profit jumps', '', ['unsure', '', '', 0.4]).score], ['not sure', 0]);
  const a = answer('What is the overall sentiment?', l);
  assert.match(a, /2 positive, 1 negative, 0 neutral and 1 not sure, from 4 items/); assert.match(a, /^Not sure \| 1 \| Alpha to invest more \| $/m);
  assert.deepEqual(layout(a).map(b => b.label || b.kind), ['text', 'positive', 'negative', 'not sure']);
  assert.match(answer('Compare the sources', l), /2 positive, 1 negative, 0 neutral, 1 not sure \[/);
  assert.match(answer('Why?', l.slice(0, 1)), /The sentiment is \*\*not clear\*\*: 0 positive, 0 negative, 0 neutral and 1 not sure, from 1 item\./);
});
test('words of a question', () => {
  assert.deepEqual(words('What is the overall sentiment, and why?'), []);
  assert.deepEqual(words('Compare the sentiment of the different sources or companies.'), []);
  assert.deepEqual(words('What about TCS and L&T?'), ['tcs', 'larsen']);
  assert.ok(match(['tcs'], 'Tata Consultancy Services Limited', 'TCS', '')[0] >= 3);
  assert.equal(match(['infosys'], 'HCL Infosystems Limited', 'HCL-INSYS', '')[0], 0);
  assert.equal(match(['oil'], 'Oil India Limited', 'OIL', '')[0], 1);
  assert.equal(match(['itc'], 'Mint', '', 'The switch was made')[0], 0);
});
test('no predictions or trades', () => {
  for (const q of ['Should I buy Reliance?', 'Will Nifty go up tomorrow?', 'Which stocks are good to buy?']) assert.ok(asksTrade(q), q);
  assert.ok(!asksTrade('What is the sentiment on Reliance?')); assert.ok(!asksTrade('Why the sell-off?'));
  assert.match(answer('Should I buy?', [{name: 'Mint', title: 'Shares rally'}]), /cannot predict prices or suggest trades/);
});
test('counts and item numbers', () => {
  const l = ['Shares rally', 'Profit jumps', 'War fears rise', 'RBI Bulletin'].map(title => ({name: 'Mint', title}));
  const a = answer('What is the overall sentiment?', l);
  assert.match(a, /2 positive, 1 negative and 1 neutral, from 4 items/); assert.match(a, /^Negative \| 3 \| War fears rise \| /m);
  assert.match(answer('Which items are the most negative?', l), /^Negative \| 3 \| War fears rise/m);
  assert.match(answer('Compare the sources', l), /\*\*Mint:\*\*.*2 positive, 1 negative, 1 neutral/);
});
test('one story per line, whatever the AI writes', () => {
  const g = layout('Mostly negative: 1 positive, 2 negative.\nNegative | 2 | Ship attacks rise | "attacks"\n- **Positive** | [3] | Truce extended | "truce"\nNegative | 5 | Oil slips');
  assert.deepEqual(g.map(b => b.label || b.kind), ['text', 'positive', 'negative']);
  assert.deepEqual(g[2].items.map(x => [x.n, x.text, x.why]), [[2, 'Ship attacks rise', '"attacks"'], [5, 'Oil slips', '']]);
  const old = layout('- Mild positive, commodities: gold rising [19], silver gaining [30], zinc gaining [29] and copper gaining [32]. Each is paired with a caution, such as weak demand limiting zinc\'s upside [29] or a mine suspension behind copper\'s rise [32], so they are mixed.\n- Positive, diplomacy: Trump saying there are "no immediate plans" [37] [39], and Ukrainians enjoying calm during the ceasefire [23]. Item [23] is positive only for the calm.');
  assert.deepEqual(old.map(b => b.kind), ['head', 'list', 'head', 'list']);
  assert.deepEqual(old[1].items.slice(0, 4), ['Gold rising [19]', 'Silver gaining [30]', 'Zinc gaining [29]', 'Copper gaining [32].']);
  assert.deepEqual(old[3].items, ['Trump saying there are "no immediate plans" [37] [39]', 'Ukrainians enjoying calm during the ceasefire [23].', 'Item [23] is positive only for the calm.']);
  assert.deepEqual(layout('I only read sentiment.').map(b => b.kind), ['text']);
});
