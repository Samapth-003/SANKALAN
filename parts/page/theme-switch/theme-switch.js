// A light and dark mode button that remembers the choice in the browser. Your CSS does the colours, for example:
//   :root{--paper:#fff;--ink:#1a1a1a}  :root[data-mode=dark]{--paper:#171717;--ink:#ededea}
const root = document.documentElement;
const SUN = 'M12 7a5 5 0 100 10 5 5 0 000-10zM12 1v3M12 20v3M1 12h3M20 12h3M4.2 4.2l2.1 2.1M17.7 17.7l2.1 2.1M4.2 19.8l2.1-2.1M17.7 6.3l2.1-2.1', MOON = 'M20.5 14.5A8.5 8.5 0 019.5 3.5a8.5 8.5 0 1011 11z';

// button: an empty <button>. store: the name in the browser's memory, the same as in early.js. onChange(dark): for charts that need new colours.
export function themeSwitch(button, {store = 'mode', labels = ['Dark mode', 'Light mode'], onChange = () => {}} = {}) {
  button.innerHTML = '<svg viewBox="0 0 24 24" width="19" height="19" aria-hidden="true"><path fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg> <span></span>';
  const dark = () => root.dataset.mode === 'dark';
  const set = on => { if (on) root.dataset.mode = 'dark'; else delete root.dataset.mode; button.querySelector('span').textContent = labels[+on]; button.querySelector('path').setAttribute('d', on ? SUN : MOON); };
  let saved = null; try { saved = localStorage.getItem(store); } catch {}
  set(saved ? saved === 'dark' : dark());
  button.addEventListener('click', () => { set(!dark()); try { localStorage.setItem(store, dark() ? 'dark' : 'light'); } catch {} onChange(dark()); });
}
