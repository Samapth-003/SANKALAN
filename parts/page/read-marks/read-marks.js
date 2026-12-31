// A closed or open envelope on each story. A story becomes read when the cursor rests on its headline, or when it is opened.
// Each story needs data-id, and its headline data-headline:
//   <article data-id="1"><h3><a data-headline href="…">Title</a></h3></article>
// Kept in this browser only, so nobody has to register.
const MAIL = ['<path d="M2 5h20v14H2z" fill="currentColor"/><path d="M2.5 6l9.5 7.5L21.5 6" fill="none" stroke="var(--under,#fff)" stroke-width="1.8"/>', '<path d="M2.5 9.5L12 3l9.5 6.5v11h-19zM2.5 9.5L12 16l9.5-6.5" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round"/>'];
const say = on => on ? 'Read. Mark as unread' : 'Unread. Mark as read';

// list: the element that holds the stories. rest: milliseconds the cursor has to stay. Read stories get the class "seen".
// Call draw() after you add stories, and keep(ids) with the ids that still exist, to forget the others.
export function readMarks(list, {store = 'read-marks', rest = 350} = {}) {
  let read = {}; try { read = JSON.parse(localStorage.getItem(store) || '{}') || {}; } catch {}
  const save = () => { try { localStorage.setItem(store, JSON.stringify(read)); } catch {} };
  const show = item => {
    const on = !!read[item.dataset.id]; let b = item.querySelector('.mail');
    if (!b) { b = Object.assign(document.createElement('button'), {type: 'button', className: 'mail'}); item.prepend(b); }
    if (b.title === say(on)) return; b.title = say(on); b.setAttribute('aria-label', b.title); b.innerHTML = `<svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true">${MAIL[+on]}</svg>`; item.classList.toggle('seen', on);
  };
  const draw = () => list.querySelectorAll('[data-id]').forEach(show);
  const mark = (id, on = true) => { if (on) read[id] = 1; else delete read[id]; save(); draw(); };
  const idOf = el => el.closest('[data-id]').dataset.id, headline = e => e.target.closest('[data-id] [data-headline]');
  let timer = 0, over = null;
  list.addEventListener('pointerover', e => { if (e.pointerType !== 'mouse') return; const el = headline(e); if (el === over) return; clearTimeout(timer); over = el; if (el) timer = setTimeout(mark, rest, idOf(el)); });
  list.addEventListener('pointerleave', () => { clearTimeout(timer); over = null; });
  list.addEventListener('click', e => { const m = e.target.closest('.mail'), el = m || headline(e); if (!el) return; clearTimeout(timer); const id = idOf(el); mark(id, m ? !read[id] : true); });
  list.addEventListener('auxclick', e => { const el = headline(e); if (el) mark(idOf(el)); });
  draw();
  return {draw, mark, isRead: id => !!read[id], keep: ids => { const here = new Set([...ids].map(String)); for (const id in read) if (!here.has(id)) delete read[id]; save(); }};
}
