'use strict';
// Counts how many people open the page and how many use it. It only adds 1 to the numbers of the day in Firebase:
// no email, name, address or number that stands for a person is sent or saved. The browser itself remembers the day it was last counted.
{
const S = self.SERVICE, KEY = 'sankalan-visits', today = () => new Date(Date.now() + 330 * 60000).toISOString().slice(0, 10);   // the day in India
const read = () => JSON.parse(localStorage.getItem(KEY) || '{}'), save = v => localStorage.setItem(KEY, JSON.stringify({...read(), ...v}));
const robot = navigator.webdriver || /bot|crawl|spider|slurp|headless/i.test(navigator.userAgent);
// Remembered before it is sent, so that a quick reload does not count twice, and taken back only if Firebase refused it
async function once(mark, before, what) { save(mark); try { await S.count(today(), what); } catch (e) { if (e.code === 'NOT_COUNTED') save(before); throw e; } }
async function add(used) {
  if (document.hidden) return;
  try {
    const day = today(), v = read(); save({});   // a browser that saves nothing would be counted at every visit, so it is not counted at all
    if (!v.own) {   // the owner's browsers, see registrations.js
      if (v.day !== day) await once({day}, {day: v.day}, v.day ? ['people'] : ['people', 'first']);
      if (used && v.used !== day) await once({used: day}, {used: v.used}, ['used']);
    }
  } catch {}   // counting never disturbs the page
}
let line = Promise.resolve(); const count = used => { line = line.then(() => add(used)); };   // one after the other, so that nobody is counted twice
if (S.ready && !robot && location.hostname === self.SANKALAN.site) {
  count(); document.addEventListener('visibilitychange', () => count());
  addEventListener('hashchange', () => count(true));
  addEventListener('click', e => { if (e.target.closest?.('a,button,summary')) count(true); }, true);
}
}
