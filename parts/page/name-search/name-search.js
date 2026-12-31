// Finds names while someone types: exact code, start of the name, any word, initials, and the nearest spelling when nothing matches.
const plain = s => String(s ?? '').toLowerCase().replace(/['’.]/g, '').replace(/[^\p{L}\p{M}\d]+/gu, ' ').trim(), tight = s => plain(s).replace(/ /g, '');
const starts = (text, words) => { const l = text.split(' '); return words.every(w => l.some(t => t.startsWith(w))); };
// How many letters have to change to get from one word to the other
export function apart(a, b) { let row = [...Array(b.length + 1).keys()]; for (let i = 1; i <= a.length; i++) { const next = [i]; for (let j = 1; j <= b.length; j++) next[j] = Math.min(row[j] + 1, next[j - 1] + 1, row[j - 1] + (a[i - 1] !== b[j - 1])); row = next; } return row.at(-1); }

// entries: [{name, codes?: ['TCS', '532540'], ...anything}]. Returns find(text), which gives {hits: [entries, best first], close}.
// close is true when nothing is spelled like the text and the hits are only the nearest names.
export function nameSearch(entries) {
  const book = entries.map(entry => { const text = plain(entry.name), l = text.split(' '); return {entry, text, codes: (entry.codes || []).map(tight), short: l.length > 1 ? l.map(w => w[0]).join('') : ''}; });
  return typed => {
    const t = plain(typed), words = t.split(' '), code = tight(typed); if (code.length < 2) return {hits: [], close: false};
    const rank = c => c.codes.includes(code) || c.text === t ? 0 : c.short === code ? 1 : c.text.startsWith(t) || c.codes.some(k => k.startsWith(code)) ? 2 : starts(c.text, words) ? 4 : code.length > 3 && c.text.includes(t) ? 5 : 9;
    let close = false, l = book.map(c => [c, rank(c)]).filter(x => x[1] < 9);
    if (!l.length && code.length > 3) {
      const far = code.length > 6 ? 2 : 1;
      l = book.map(c => { const w = c.text.split(' '); return [c, Math.min(...c.codes.map(k => apart(code, k)), ...w.map(v => apart(code, v)), apart(t, w.slice(0, words.length).join(' ')))]; }).filter(x => x[1] <= far);
      close = l.length > 0;
    }
    return {hits: l.sort((a, b) => a[1] - b[1]).map(x => x[0].entry), close};      // equal ranks keep the order of your list
  };
}

// Joins the search to an <input> and an empty element for the results. onPick(entry) is called with the chosen one.
export function searchBox(input, results, entries, onPick, {most = 12, label = e => e.name} = {}) {
  const find = nameSearch(entries); let shown = [];
  const draw = () => {
    const {hits, close} = find(input.value); shown = hits.slice(0, most); results.replaceChildren();
    const say = t => results.append(Object.assign(document.createElement('p'), {textContent: t}));
    if (close) say('Nothing is spelled exactly like this. The nearest names:');
    for (const e of shown) results.append(Object.assign(document.createElement('button'), {type: 'button', textContent: label(e), onclick: () => onPick(e)}));
    if (!hits.length && tight(input.value).length > 1) say('No name matches. Check the spelling.'); else if (hits.length > most) say(`${hits.length - most} more. Type more of the name to see fewer.`);
  };
  input.addEventListener('input', draw);
  const keys = e => {
    const l = [input, ...results.querySelectorAll('button')], i = l.indexOf(document.activeElement);
    if (e.key === 'Enter' && !i && shown[0]) { e.preventDefault(); onPick(shown[0]); }
    else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); l[Math.max(0, Math.min(l.length - 1, i + (e.key === 'ArrowDown' ? 1 : -1)))].focus(); }
    else if (e.key === 'Escape') { input.value = ''; draw(); input.focus(); }
  };
  input.addEventListener('keydown', keys); results.addEventListener('keydown', keys); draw();
}
