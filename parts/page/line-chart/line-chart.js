// A small line chart in an <svg>, with a scale, dates and the value under the cursor. No library.
// lineChart(svg, [['2026-12-29', 81.2], ['2026-12-30', 82.4]], {unit: '$'}) draws it, redraws it when its size changes, and returns a function that removes it.
// Give the svg a width and a height in CSS. Colours: --line (the line), --grid, and the text colour of the svg.
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));

// The round numbers beside the chart, about three of them
export function ticks(low, high) {
  const raw = (high - low) / 3, size = 10 ** Math.floor(Math.log10(raw)), step = [1, 2, 5, 10].map(k => k * size).find(s => s >= raw), out = [];
  for (let n = Math.ceil(low / step); n * step <= high; n++) out.push(+(n * step).toPrecision(12));
  return out;
}

export function lineChart(svg, days, {unit = '', axis = true, label = 'Chart', locale = 'en-IN', digits = 2} = {}) {
  const date = d => new Date(d + 'T12:00:00Z').toLocaleDateString(locale, {day: 'numeric', month: 'short', timeZone: 'UTC'});
  const number = v => { const n = v.toLocaleString(locale, {minimumFractionDigits: digits, maximumFractionDigits: digits}); return unit === '%' ? n + '%' : unit + n; };
  const v = days.map(d => d[1]), tip = Object.assign(document.createElement('div'), {hidden: true, className: 'chart-tip'});
  if (v.length < 2) throw Error('A line needs at least two days');
  tip.style.cssText = 'position:fixed;z-index:9;padding:4px 10px;border-radius:4px;background:#1a1a1a;color:#fff;font:14px/1.4 system-ui,sans-serif;pointer-events:none;white-space:nowrap'; document.body.append(tip);
  svg.setAttribute('role', 'img'); svg.setAttribute('aria-label', `${label}, from ${number(v[0])} on ${date(days[0][0])} to ${number(v.at(-1))} on ${date(days.at(-1)[0])}`);
  let place = null;
  function draw() {
    const w = svg.clientWidth, h = svg.clientHeight, left = axis ? 52 : 6, foot = axis ? 24 : 6; if (!w || !h) return;
    let low = Math.min(...v), high = Math.max(...v); const room = (high - low || Math.abs(high) || 1) * .1; low -= room; high += room;
    const x = i => left + i / (v.length - 1) * (w - left - 8), y = n => 8 + (high - n) / (high - low) * (h - 8 - foot);
    const grid = axis ? ticks(low, high).map(n => `<line x1="${left}" x2="${w}" y1="${y(n)}" y2="${y(n)}" stroke="var(--grid,#ddd)"/><text x="0" y="${y(n) + 4}" fill="currentColor" font-size="13">${unit === '%' ? n + '%' : esc(unit) + n}</text>`).join('')
      + `<text x="${left}" y="${h - 4}" fill="currentColor" font-size="13">${date(days[0][0])}</text><text x="${w - 8}" y="${h - 4}" text-anchor="end" fill="currentColor" font-size="13">${date(days.at(-1)[0])}</text>` : '';
    svg.innerHTML = `${grid}<path d="${v.map((n, i) => `${i ? 'L' : 'M'}${x(i).toFixed(1)} ${y(n).toFixed(1)}`).join('')}" fill="none" stroke="var(--line,#1f4e82)" stroke-width="2" stroke-linejoin="round"/><circle r="4.5" cx="${x(v.length - 1)}" cy="${y(v.at(-1))}" fill="var(--line,#1f4e82)"/><line class="cursor" y1="8" y2="${h - foot}" stroke="currentColor" visibility="hidden"/>`;
    place = {x, y, w, left};
  }
  const move = e => {
    if (!place) return; const r = svg.getBoundingClientRect(), {x, y, w, left} = place, i = Math.max(0, Math.min(v.length - 1, Math.round((e.clientX - r.left - left) / (w - left - 8) * (v.length - 1)))), c = svg.querySelector('.cursor');
    c.setAttribute('x1', x(i)); c.setAttribute('x2', x(i)); c.setAttribute('visibility', 'visible'); tip.textContent = `${date(days[i][0])}: ${number(v[i])}`; tip.hidden = false;
    tip.style.left = Math.max(8, Math.min(innerWidth - tip.offsetWidth - 8, r.left + x(i) - tip.offsetWidth / 2)) + 'px'; tip.style.top = r.top + y(v[i]) - 42 + 'px';
  };
  const leave = () => { svg.querySelector('.cursor')?.setAttribute('visibility', 'hidden'); tip.hidden = true; };
  svg.addEventListener('pointermove', move); svg.addEventListener('pointerleave', leave);
  const size = new ResizeObserver(draw); size.observe(svg); draw();
  return () => { size.disconnect(); svg.removeEventListener('pointermove', move); svg.removeEventListener('pointerleave', leave); tip.remove(); svg.replaceChildren(); };
}
