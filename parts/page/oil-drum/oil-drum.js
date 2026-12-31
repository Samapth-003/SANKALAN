// A black steel oil drum is tossed in like a coin, its round end first, lands on its base, and crude oil spills from the top of the box into it.
// oilDrum(canvas) starts it and returns a function that stops it. oilDrum(canvas, true) draws one still picture. The drum is a real cylinder: its round ends are ellipses that open and close as it turns.
export function oilDrum(canvas, still = matchMedia('(prefers-reduced-motion:reduce)').matches) {
  const g = canvas.getContext('2d'), T = Math.PI * 2, R = 55, L = 164, END = 73 * Math.PI / 180;      // R half the width, L the height: a real drum is about one and a half times as tall as it is wide
  const FLY = 1.45, POUR = 1.9, FULL = 1.9, HOOPS = [-.17, .17];
  const d = Math.min(devicePixelRatio || 1, 2), w = canvas.clientWidth, h = canvas.clientHeight, k = h / 270, X = w / 2, Y = 163 * k;
  canvas.width = w * d; canvas.height = h * d;
  const layer = document.createElement('canvas'); layer.width = canvas.width; layer.height = canvas.height;
  let frame = 0, c = g;                      // c: where the drum is drawn, the page or the layer for the blur
  const oval = (x, y, rx, ry, a = 0, b = T) => { c.beginPath(); c.ellipse(x, y, Math.max(rx, 0), Math.max(ry, 0), 0, a, b); };
  const across = (x, r, stops) => { const s = c.createLinearGradient(x - r, 0, x + r, 0); stops.forEach(([at, v]) => s.addColorStop(at, v)); return s; };
  const line = (style, wide) => { c.strokeStyle = style; c.lineWidth = wide; c.stroke(); };
  const PAINT = [[0, '#020202'], [.05, '#1b1b1c'], [.13, '#3d3e40'], [.2, '#8d9093'], [.235, '#b9bcbf'], [.28, '#6a6c6f'], [.38, '#2a2b2c'], [.55, '#111112'], [.75, '#0b0b0c'], [.88, '#232425'], [.95, '#4b4d50'], [.985, '#1a1a1b'], [1, '#050505']];
  const EDGE = [[0, '#1c1c1d'], [.12, '#6f7275'], [.23, '#f3f4f5'], [.36, '#7d8083'], [.6, '#3c3d3f'], [.85, '#8a8d90'], [1, '#222']];
  const chance = i => { const v = Math.sin(i * 127.1) * 43758.5; return v - Math.floor(v); };     // the same scratches every time

  // The drum with its middle at x, y, turned by the angle a. s: its size, rest: 0 in flight to 1 standing, t: seconds since the oil began, or -1
  function barrel(x, y, a, s, rest, t) {
    const face = Math.cos(a), up = Math.sin(a), r = R * k * s, len = L * k * s, flat = r * Math.abs(face), low = flat * (1 + .22 * rest), top = y - len / 2 * up, foot = y + len / 2 * up;
    const at = v => y - len * v * up, squash = v => flat + (low - flat) * (.5 - v), front = face * up > 0;
    // the wall
    c.fillStyle = across(x, r, PAINT);
    c.beginPath(); c.ellipse(x, foot, r, low, 0, 0, T); c.fill(); c.fillRect(x - r, Math.min(top, foot), 2 * r, Math.abs(top - foot)); oval(x, top, r, flat); c.fill();
    if (rest) {      // darker towards the ground, and worn paint
      c.save(); c.beginPath(); c.moveTo(x - r, top); c.lineTo(x - r, foot); c.ellipse(x, foot, r, low, 0, Math.PI, 0, true); c.lineTo(x + r, top); c.clip();
      const dim = c.createLinearGradient(0, top, 0, foot + low); dim.addColorStop(0, 'rgba(255,255,255,.07)'); dim.addColorStop(.45, 'rgba(0,0,0,0)'); dim.addColorStop(1, 'rgba(0,0,0,.6)'); c.fillStyle = dim; c.fillRect(x - r, top, 2 * r, foot - top + low);
      for (let i = 0; i < 46; i++) { const f = (chance(i) - .5) * 2.7, px = x + r * Math.sin(f), py = top + flat * Math.cos(f) + (foot - top) * chance(i + 60), l = (2 + 9 * chance(i + 120)) * k; c.beginPath(); c.moveTo(px, py); c.lineTo(px + (chance(i + 180) - .5) * 3 * k, py + l); line(`rgba(${i % 4 ? '210,212,215' : '0,0,0'},${.08 + .16 * chance(i + 240)})`, (.4 + .6 * chance(i + 300)) * k); }
      c.restore();
    }
    // the two rolled hoops, and the rims
    const arc = (v, out, dy) => oval(x, at(v) + dy * k * s, r + out * k * s, squash(v), front ? 0 : Math.PI, front ? Math.PI : T);
    for (const v of HOOPS) { arc(v, -1.4, 3.2); line('rgba(0,0,0,.75)', 3 * k * s); arc(v, .6, 0); line(across(x, r, PAINT), 5 * k * s); arc(v, .8, -1.5); line(across(x, r, EDGE), 1.3 * k * s); }
    arc(-.5, .4, -1.5); line(across(x, r, PAINT), 4 * k * s); arc(-.5, .4, -3.2); line(across(x, r, EDGE), 1 * k * s);
    arc(.5, .5, 5); line('rgba(0,0,0,.6)', 2 * k * s);
    // the end that faces the reader: the open mouth, or the plate at the bottom
    const e = face > 0 ? top : foot, ry = face > 0 ? flat : low;
    if (face <= 0) { oval(x, e, r, ry); c.fillStyle = across(x, r, PAINT); c.fill(); coin(x, e, r, ry, s); }
    else {
      c.save(); oval(x, e, r * .95, ry * .92); c.clip();
      c.fillStyle = across(x, r, [[0, '#0b0b0c'], [.35, '#1e1f20'], [.7, '#4c4e51'], [.86, '#7f8285'], [1, '#2c2d2e']]); c.fillRect(x - r, e - ry, 2 * r, 2 * ry);
      const deep = c.createLinearGradient(0, e - ry, 0, e + ry); deep.addColorStop(0, 'rgba(0,0,0,0)'); deep.addColorStop(1, 'rgba(0,0,0,.92)'); c.fillStyle = deep; c.fillRect(x - r, e - ry, 2 * r, 2 * ry);
      if (t > .28) oil(x, level(e, ry, t), r * .95, ry * .92, t);
      c.restore();
    }
    oval(x, e, r + .8 * k * s, ry + .6 * k * s); line('#0a0a0a', 5 * k * s); oval(x, e, r + .6 * k * s, ry + .4 * k * s); line(across(x, r, EDGE), 2 * k * s);
    if (face > 0) { oval(x, e, r * .95, ry * .92); line('rgba(0,0,0,.8)', 1.2 * k * s); }
  }
  // The plate at the bottom is stamped like a coin: a milled edge, a raised ring, and a drop of oil between two bars
  function coin(x, y, r, ry, s) {
    c.save(); c.translate(x, y); c.scale(1, ry / r); const lit = c.createLinearGradient(-r, -r, r, r);
    [[0, '#5d6063'], [.3, '#2a2b2d'], [.46, '#7b7e82'], [.56, '#2f3032'], [1, '#0e0e0f']].forEach(([at, v]) => lit.addColorStop(at, v));
    c.beginPath(); c.arc(0, 0, r * .97, 0, T); c.fillStyle = lit; c.fill();
    c.beginPath(); for (let i = 0; i < 72; i++) { const f = i / 72 * T; c.moveTo(Math.cos(f) * r * .9, Math.sin(f) * r * .9); c.lineTo(Math.cos(f) * r * .97, Math.sin(f) * r * .97); } line('rgba(215,218,222,.5)', 1.1 * k * s);
    for (const [q, dark, light] of [[.86, 2.6, 1.3], [.62, 2.2, 1.1]]) { c.beginPath(); c.arc(1.2 * k, 1.2 * k, r * q, 0, T); line('rgba(0,0,0,.8)', dark * k * s); c.beginPath(); c.arc(0, 0, r * q, 0, T); line('#c3c6ca', light * k * s); }
    const u = r * .3; for (const [o, v] of [[1.5 * k * s, 'rgba(0,0,0,.85)'], [0, '#c9ccd0']]) { c.beginPath(); c.moveTo(o, o - u * 1.35); c.bezierCurveTo(o + u * .3, o - u * .7, o + u * .85, o - u * .1, o + u * .85, o + u * .4); c.arc(o, o + u * .4, u * .85, 0, Math.PI); c.bezierCurveTo(o - u * .85, o - u * .1, o - u * .3, o - u * .7, o, o - u * 1.35); c.fillStyle = v; c.fill(); }
    c.beginPath(); c.ellipse(-u * .32, u * .45, u * .14, u * .34, .3, 0, T); c.fillStyle = '#fff'; c.fill();
    c.fillStyle = '#d5d8db'; c.font = `700 ${r * .15}px "Arial Narrow", "Roboto Condensed", Arial, sans-serif`; c.textAlign = 'center'; c.textBaseline = 'middle';
    for (const [word, mid, way] of [['BRENT', -Math.PI / 2, 1], ['CRUDE OIL', Math.PI / 2, -1]]) [...word].forEach((l, i) => { const f = mid + way * (i - (word.length - 1) / 2) * .2; c.save(); c.translate(Math.cos(f) * r * .745, Math.sin(f) * r * .745); c.rotate(f + way * Math.PI / 2); c.fillText(l, 0, 0); c.restore(); });
    c.restore();
  }
  const level = (e, ry, t) => e + (3 + 30 * (1 - Math.min(t / FULL, 1)) ** 1.4) * k;          // where the surface of the oil stands below the rim
  function oil(x, y, rx, ry, t) {
    oval(x, y, rx, ry); c.fillStyle = '#040404'; c.fill(); c.fillRect(x - rx, y, 2 * rx, 90 * k);
    const shine = c.createLinearGradient(x - rx, y - ry, x + rx, y + ry); shine.addColorStop(0, 'rgba(255,255,255,0)'); shine.addColorStop(.32, 'rgba(255,255,255,.34)'); shine.addColorStop(.42, 'rgba(255,255,255,.05)'); shine.addColorStop(.72, 'rgba(255,255,255,0)'); shine.addColorStop(.85, 'rgba(255,255,255,.16)'); shine.addColorStop(1, 'rgba(255,255,255,0)');
    oval(x, y, rx, ry); c.fillStyle = shine; c.fill();
    for (let i = 0; i < 3; i++) { const q = (t * .9 + i / 3) % 1; oval(x, y, rx * (.08 + .9 * q), ry * (.08 + .9 * q)); line(`rgba(255,255,255,${.42 * (1 - q) ** 1.6})`, 1.2 * k); }
  }
  // Letters painted on the round wall
  function paint(text, y, size, ry, alpha) {
    c.font = `700 ${size * k}px "Arial Narrow", "Roboto Condensed", Arial, sans-serif`; c.textAlign = 'center'; c.textBaseline = 'middle'; c.fillStyle = `rgba(238,238,234,${alpha})`;
    const gap = 1.6 * k, wide = [...text].map(l => c.measureText(l).width + gap); let at = -wide.reduce((a, b) => a + b) / 2;
    [...text].forEach((l, i) => { const f = (at + wide[i] / 2) / (R * k); at += wide[i]; c.save(); c.translate(X + R * k * Math.sin(f), y + ry * Math.cos(f)); c.transform(Math.cos(f), -.26 * Math.sin(f), 0, 1, 0, 0); c.fillText(l, 0, 0); c.restore(); });
  }
  // The oil comes out of the Brent box itself: it gathers along the top edge, sags in the middle, and runs back when the drum is full
  function spill(t) {
    const grow = Math.min(1, Math.max(0, (t + .55) / .55)), gone = Math.min(1, Math.max(0, (t - FULL + .1) / .7)), a = grow * (1 - gone * .8); if (a <= 0) return;
    const ease = a * a * (3 - 2 * a), half = (22 + 112 * ease) * k, deep = (3 + 9 * ease) * k, sag = 11 * ease * (1 - gone) * k;
    const under = x => { const q = Math.abs(x) / half; return q >= 1 ? 0 : deep * Math.sqrt(1 - q ** 2.4) * (1 + .22 * Math.sin(x / k / 9 + 1) + .15 * Math.sin(x / k / 4.3 + t * 3)) + sag * Math.exp(-((x / (13 * k)) ** 2)) + [[-74, 9, 5], [-41, 5, 4], [52, 7, 5], [88, 5, 4]].reduce((v, [at, l, wide]) => v + l * k * ease * Math.exp(-(((x / k - at) / wide) ** 2)), 0) * Math.sqrt(1 - q); };
    c.beginPath(); c.moveTo(X - half, -1); for (let x = -half; x <= half; x += 1.5 * k) c.lineTo(X + x, under(x)); c.lineTo(X + half, -1); c.closePath();
    const s = c.createLinearGradient(0, 0, 0, 24 * k); s.addColorStop(0, '#000'); s.addColorStop(.35, '#262626'); s.addColorStop(.6, '#070707'); s.addColorStop(1, '#000'); c.fillStyle = s; c.fill(); line('rgba(125,125,125,.55)', .7 * k);
    c.beginPath(); for (let x = -half * .9; x <= half * .75; x += 1.5 * k) { const y = under(x) * .62; x === -half * .9 ? c.moveTo(X + x, y) : c.lineTo(X + x, y); } line('rgba(255,255,255,.38)', 1.2 * k);
  }
  // The oil in the air: a thick stream that thins as it speeds up, then single drops
  function falling(t, mouth, ry, end) {
    c.save(); c.beginPath(); c.rect(X - R * k, -5, 2 * R * k, mouth + 5); c.ellipse(X, mouth, R * k * .95, ry * .92, 0, 0, T); c.clip();
    const G = 900 * k, y = s => s <= 0 ? 4 * k : 4 * k + 60 * k * s + G * s * s / 2, head = Math.min(y(t), end), tail = y(t - FULL + .15);
    if (tail < end) {
      const half = v => (7.2 * Math.sqrt(60 / (60 + Math.max(v / k - 4, 0) * 1.15)) + 1.5 + .7 * Math.sin(v / k / 13 - t * 26)) * k, sway = v => X + Math.sin(v / k / 38 - t * 7) * 1.1 * k, left = [], right = [];
      for (let v = tail; v <= head; v += 3 * k) { const thin = Math.min(1, (v - tail) / (26 * k) + (t < FULL - .15 ? 1 : 0)); left.push([sway(v) - half(v) * thin, v]); right.unshift([sway(v) + half(v) * thin, v]); }
      if (left.length > 1) {
        c.beginPath(); [...left, ...right].forEach(([a, b], i) => i ? c.lineTo(a, b) : c.moveTo(a, b)); c.closePath(); c.fillStyle = across(X, 9 * k, [[0, '#000'], [.3, '#2b2b2b'], [.42, '#0a0a0a'], [1, '#000']]); c.fill(); line('rgba(125,125,125,.55)', .7 * k);
        c.beginPath(); left.forEach(([a, b], i) => { const m = a + (sway(b) - a) * .55; i ? c.lineTo(m, b) : c.moveTo(m, b); }); line('rgba(255,255,255,.5)', 1.3 * k);
      }
      if (head < end) bead(sway(head), head, 7.5 * k, 1.15);
    }
    for (let i = 0; i < 2; i++) { const s = t - FULL - .1 - i * .45; if (s > 0) { const v = y(s % .9); if (v < end) bead(X, v, (5 + i) * k, 1.12 + (s % .9) * .5); } }
    if (t > .32 && t < FULL + .2) for (let i = 0; i < 7; i++) { const q = (t * 2.3 + chance(i)) % 1, side = (chance(i + 9) - .5) * 44 * k; oval(X + side * q, end - 22 * k * chance(i + 5) * 4 * q * (1 - q), 1.5 * k, 1.5 * k); c.fillStyle = '#060606'; c.fill(); line('rgba(150,150,150,.5)', .5 * k); }
    c.restore();
  }
  function bead(x, y, r, tall) {      // one drop: round below, drawn out above, with the light on its left
    c.beginPath(); c.moveTo(x, y - r * tall * 1.75); c.bezierCurveTo(x + r * .22, y - r * tall, x + r, y - r * .62, x + r, y); c.arc(x, y, r, 0, Math.PI); c.bezierCurveTo(x - r, y - r * .62, x - r * .22, y - r * tall, x, y - r * tall * 1.75); c.closePath();
    const s = c.createRadialGradient(x - r * .35, y - r * .3, r * .05, x, y, r * 1.3); s.addColorStop(0, '#6d6d6d'); s.addColorStop(.3, '#1d1d1d'); s.addColorStop(1, '#000'); c.fillStyle = s; c.fill(); line('rgba(125,125,125,.6)', .7 * k);
    oval(x - r * .4, y - r * .15, r * .13, r * .34); c.fillStyle = 'rgba(255,255,255,.85)'; c.fill();
  }

  // Where the drum is in flight, u from 0 to 1. It starts close to the reader with its stamped round end in full view, turns over end by end like a tossed coin, and lands upright.
  const FROM = -5 * Math.PI, pose = u => { const v = Math.max(0, (u - .18) / .82), turn = 1 - (1 - v) ** 1.45, q = 1 - (1 - v) ** 1.7; return [X, 135 * k + (Y - 135 * k) * q - 46 * k * Math.sin(Math.PI * v) * v, FROM + (END - FROM) * turn, 2.05 - 1.05 * q]; };
  function ground(on, wide = 1) {      // its shadow
    const foot = Y + L / 2 * k * Math.sin(END);
    c.save(); c.translate(X + 12 * k, foot + 6 * k); c.scale(wide, .3 * wide); const dark = c.createRadialGradient(0, 0, R * k * .6, 0, 0, R * k * 1.55); dark.addColorStop(0, `rgba(0,0,0,${.6 * on})`); dark.addColorStop(1, 'rgba(0,0,0,0)'); c.fillStyle = dark; c.beginPath(); c.arc(0, 0, R * k * 1.6, 0, T); c.fill(); c.restore();
  }
  function draw(t) {
    g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, canvas.width, canvas.height); g.scale(d, d); c = g;
    if (t < FLY) {
      const near = Math.max(0, t / FLY - .55) / .45, n = 5; if (near) ground(near * near * .8, 1.5 - .5 * near);
      for (let i = 0; i < n; i++) {      // a few positions of the same moment laid over each other, as a camera would see the quick turn
        const u = Math.min(1, Math.max(0, t - .016 * (1 - (i + 1) / n)) / FLY); c = layer.getContext('2d'); c.setTransform(1, 0, 0, 1, 0, 0); c.clearRect(0, 0, layer.width, layer.height); c.scale(d, d); barrel(...pose(u), 0, -1);
        g.save(); g.setTransform(1, 0, 0, 1, 0, 0); g.globalAlpha = Math.min(1, t / .08) / (i + 1); g.drawImage(layer, 0, 0); g.restore();
      }
      return;
    }
    const s = t - FLY, jolt = Math.exp(-s * 13), lean = Math.sin(s * 34) * .055 * jolt, hop = Math.abs(Math.sin(s * 17)) * 9 * k * jolt, face = Math.cos(END), up = Math.sin(END), ry = R * k * face, top = Y - L / 2 * k * up, foot = Y + L / 2 * k * up;
    ground(.8 + .2 * Math.min(1, s / .12));
    c.save(); c.translate(X, foot); c.rotate(lean); c.translate(-X, -foot - hop);
    const o = t - POUR; barrel(X, Y, END, 1, 1, o); paint('BRENT', Y - 4 * k, 25, ry * 1.1, .92); paint('CRUDE OIL', Y + 42 * k, 11.5, ry * 1.15, .8);
    c.restore();
    if (o > 0) falling(o, top, ry, level(top, ry, o));
    spill(o);
  }
  if (still) { draw(POUR + FULL - .4); return () => {}; }
  const from = performance.now(), step = now => { draw(Math.max(0, now - from) / 1000); frame = requestAnimationFrame(step); };
  frame = requestAnimationFrame(step);
  return () => cancelAnimationFrame(frame);
}
