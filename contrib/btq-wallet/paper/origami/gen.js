'use strict';
// Precompute origami templates for the BQN paper wallet.
const F = require('./fold.js'); const { MODELS } = require('./models.js'); const { findQR } = require('./place.js');
const S = [1, 0, 0, -1, 0, 1];               // sheet (y up) -> svg (y down)
const svgM = (A) => [A[0], A[2], A[1], A[3], A[4], A[5]].map((v) => +v.toFixed(6));
const r6 = (p) => [+p[0].toFixed(5), +p[1].toFixed(5)];
// mouth: "ω" under the nose at (cx, cy), made of short line segments (normalized face coords, y up)
function arc(cx, cy, rx, ry, a0, a1, w) {
  const out = []; const n = 6;
  for (let k = 0; k < n; k++) {
    const t0 = a0 + (a1 - a0) * k / n, t1 = a0 + (a1 - a0) * (k + 1) / n;
    out.push({ t: 'l', a: [cx + rx * Math.cos(t0), cy + ry * Math.sin(t0)], b: [cx + rx * Math.cos(t1), cy + ry * Math.sin(t1)], w });
  }
  return out;
}
function mouth(cx, cy, s) {
  const w = 0.008, r = 0.035 * s;
  return [{ t: 'l', a: [cx, cy], b: [cx, cy - r], w }]
    .concat(arc(cx - r, cy - r, r, r * 0.8, 0, -Math.PI, w), arc(cx + r, cy - r, r, r * 0.8, Math.PI, 2 * Math.PI, w));
}
const INFO = {
  cat: { name: 'Кот', color: '#b9c0c9', decor: [
    { t: 'c', c: [0.38, 0.58], r: 0.06, f: '#8fd16a' }, { t: 'c', c: [0.62, 0.58], r: 0.06, f: '#8fd16a' },
    { t: 'c', c: [0.38, 0.58], r: 0.025, f: '#222' }, { t: 'c', c: [0.62, 0.58], r: 0.025, f: '#222' },
    { t: 'c', c: [0.5, 0.42], r: 0.035, f: '#e58fa0' },
    { t: 'l', a: [0.30, 0.40], b: [0.12, 0.44], w: 0.008 }, { t: 'l', a: [0.30, 0.37], b: [0.12, 0.34], w: 0.008 },
    { t: 'l', a: [0.70, 0.40], b: [0.88, 0.44], w: 0.008 }, { t: 'l', a: [0.70, 0.37], b: [0.88, 0.34], w: 0.008 }].concat(mouth(0.5, 0.385, 1)) },
  fox: { name: 'Лиса', color: '#ec8b3c', decor: [
    { t: 'c', c: [0.36, 0.52], r: 0.045, f: '#222' }, { t: 'c', c: [0.64, 0.52], r: 0.045, f: '#222' },
    { t: 'c', c: [0.5, 0.06], r: 0.045, f: '#222' }] },
  dog: { name: 'Собака', color: '#d8b48a', decor: [
    { t: 'c', c: [0.38, 0.70], r: 0.05, f: '#222' }, { t: 'c', c: [0.62, 0.70], r: 0.05, f: '#222' },
    { t: 'c', c: [0.5, 0.53], r: 0.045, f: '#222' }] },
  bear: { name: 'Мишка', color: '#9c6b45', decor: [
    { t: 'c', c: [0.38, 0.55], r: 0.045, f: '#222' }, { t: 'c', c: [0.62, 0.55], r: 0.045, f: '#222' },
    { t: 'c', c: [0.5, 0.30], r: 0.12, f: '#e2c29f' }, { t: 'c', c: [0.5, 0.35], r: 0.045, f: '#222' }].concat(mouth(0.5, 0.305, 1)) },
  pig: { name: 'Свинка', color: '#f4b3c0', decor: [
    { t: 'c', c: [0.38, 0.74], r: 0.035, f: '#222' }, { t: 'c', c: [0.62, 0.74], r: 0.035, f: '#222' },
    { t: 'c', c: [0.25, 0.52], r: 0.05, f: '#ee8fa6' }, { t: 'c', c: [0.75, 0.52], r: 0.05, f: '#ee8fa6' },
    { t: 'c', c: [0.5, 0.575], r: 0.075, f: '#ee8fa6' },
    { t: 'c', c: [0.47, 0.575], r: 0.016, f: '#222' }, { t: 'c', c: [0.53, 0.575], r: 0.016, f: '#222' }] },
  koala: { name: 'Коала', color: '#a3abb5', decor: [
    { t: 'c', c: [0.13, 0.80], r: 0.07, f: '#e9ecef' }, { t: 'c', c: [0.87, 0.80], r: 0.07, f: '#e9ecef' },
    { t: 'c', c: [0.38, 0.56], r: 0.035, f: '#222' }, { t: 'c', c: [0.62, 0.56], r: 0.035, f: '#222' },
    { t: 'c', c: [0.5, 0.38], r: 0.085, f: '#2b2b2b' }].concat(mouth(0.5, 0.295, 1.1)) },
  kangaroo: { name: 'Кенгуру', color: '#c98a50', decor: [
    { t: 'c', c: [0.38, 0.55], r: 0.04, f: '#222' }, { t: 'c', c: [0.62, 0.55], r: 0.04, f: '#222' },
    { t: 'c', c: [0.5, 0.07], r: 0.045, f: '#222' }] },
};


// Silhouette of the folded figure: boundary of the union of all facets,
// returned as closed loops (inside on the left), inset by d.
function silhouette(m, d) {
  const E = 1e-7, segs = [];
  const edges = [];
  for (const f of m.facets) for (let i = 0; i < f.poly.length; i++) edges.push([f.poly[i], f.poly[(i + 1) % f.poly.length]]);
  const inUnion = (x) => m.facets.some((f) => F.inside(f.poly, x));
  for (const [a, b] of edges) {
    const dx = b[0] - a[0], dy = b[1] - a[1], L = Math.hypot(dx, dy); if (L < 1e-9) continue;
    // split the edge where other edges cross or touch it
    const ts = [0, 1];
    for (const [c, e] of edges) {
      for (const p of [c, e]) { const t = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (L * L); const off = Math.abs((p[0] - a[0]) * dy - (p[1] - a[1]) * dx) / L; if (t > E && t < 1 - E && off < 1e-6) ts.push(t); }
      const ex = e[0] - c[0], ey = e[1] - c[1], den = dx * ey - dy * ex; if (Math.abs(den) < 1e-12) continue;
      const t = ((c[0] - a[0]) * ey - (c[1] - a[1]) * ex) / den, u = ((c[0] - a[0]) * dy - (c[1] - a[1]) * dx) / den;
      if (t > E && t < 1 - E && u > -E && u < 1 + E) ts.push(t);
    }
    ts.sort((x, y) => x - y);
    const nx = -dy / L, ny = dx / L, eps = 1e-4;
    for (let k = 0; k + 1 < ts.length; k++) {
      if (ts[k + 1] - ts[k] < 1e-6) continue;
      const tm = (ts[k] + ts[k + 1]) / 2, mx = a[0] + dx * tm, my = a[1] + dy * tm;
      const left = inUnion([mx + nx * eps, my + ny * eps]), right = inUnion([mx - nx * eps, my - ny * eps]);
      if (left === right) continue;
      const p = [a[0] + dx * ts[k], a[1] + dy * ts[k]], q = [a[0] + dx * ts[k + 1], a[1] + dy * ts[k + 1]];
      segs.push(left ? [p, q] : [q, p]);
    }
  }
  const key = (p) => p[0].toFixed(5) + ',' + p[1].toFixed(5);
  const uniq = new Map(); for (const s of segs) uniq.set(key(s[0]) + '>' + key(s[1]), s);
  const from = new Map(); for (const s of uniq.values()) from.set(key(s[0]), s);
  const loops = [], used = new Set();
  for (const s0 of uniq.values()) {
    if (used.has(s0)) continue;
    const loop = []; let s = s0;
    while (s && !used.has(s)) { used.add(s); loop.push(s[0]); s = from.get(key(s[1])); }
    // merge collinear points
    const pts = loop.filter((p, i) => { const a = loop[(i + loop.length - 1) % loop.length], b = loop[(i + 1) % loop.length]; return Math.abs((p[0] - a[0]) * (b[1] - a[1]) - (p[1] - a[1]) * (b[0] - a[0])) > 1e-9; });
    if (pts.length >= 3) loops.push(pts);
  }
  // inset: intersect neighbouring edges moved inward (to the left) by d
  return loops.map((P) => P.map((p, i) => {
    const a = P[(i + P.length - 1) % P.length], b = P[(i + 1) % P.length];
    const n1 = norm([-(p[1] - a[1]), p[0] - a[0]]), n2 = norm([-(b[1] - p[1]), b[0] - p[0]]);
    const bis = norm([n1[0] + n2[0], n1[1] + n2[1]]), cos = bis[0] * n1[0] + bis[1] * n1[1];
    const k = d / Math.max(cos, 0.35);
    return [p[0] + bis[0] * k, p[1] + bis[1] * k];
  }));
}
function norm(v) { const l = Math.hypot(v[0], v[1]) || 1; return [v[0] / l, v[1] / l]; }

function wordsRect(m) {
  const N = 100; const bad = new Int32Array((N + 1) * (N + 1));
  for (let j = 0; j < N; j++) for (let i = 0; i < N; i++) {
    const r = m.classify([(i + 0.5) / N, (j + 0.5) / N]);
    const ok = r && !r.visible && r.front >= 2 && r.back >= 2;
    bad[(j + 1) * (N + 1) + i + 1] = (ok ? 0 : 1) + bad[j * (N + 1) + i + 1] + bad[(j + 1) * (N + 1) + i] - bad[j * (N + 1) + i];
  }
  const sum = (i0, j0, i1, j1) => bad[j1 * (N + 1) + i1] - bad[j0 * (N + 1) + i1] - bad[j1 * (N + 1) + i0] + bad[j0 * (N + 1) + i0];
  let best = null;
  for (let w = N; w >= 10; w--) {
    const h = Math.round(w / 1.45);
    for (let j = 0; j + h <= N; j++) for (let i = 0; i + w <= N; i++) {
      if (sum(i, j, i + w, j + h) === 0) {
        const cx = (i + w / 2) / N, cy = (j + h / 2) / N, d = Math.hypot(cx - 0.5, cy - 0.5);
        if (!best || d < best.d) best = { x: i / N, y: j / N, w: w / N, h: h / N, d };
      }
    }
    if (best) break;
  }
  // shrink by a margin, convert to svg (y down)
  const mg = 0.015;
  return { x: +(best.x + mg).toFixed(4), y: +(1 - best.y - best.h + mg).toFixed(4), w: +(best.w - 2 * mg).toFixed(4), h: +(best.h - 2 * mg).toFixed(4) };
}

function topFacet(m, x, view) {
  let best = null;
  for (const f of m.facets) if (F.inside(f.poly, x)) if (!best || (view === 'front' ? f.z > best.z : f.z < best.z)) best = f;
  return best;
}

function build(id) {
  const m = new F.Model(1); MODELS[id](m);
  const info = INFO[id];
  const out = { id, name: info.name, color: info.color };
  out.steps = m.steps.map((s) => ({ label: s.label, dir: s.dir || null, line: s.line ? s.line.map(r6) : null,
    polys: s.facets.slice().sort((a, b) => a.z - b.z).map((f) => ({ p: f.poly.map(r6), a: F.det(f.M) > 0 })) }));
  out.creases = m.creases.map((k) => ({ a: r6([k.a[0], 1 - k.a[1]]), b: r6([k.b[0], 1 - k.b[1]]), k: k.kind === 'valley' ? 'v' : 'm', s: k.step }));
  // QR: prefer the back (keeps the face clean)
  const q = findQR(m, 300); let pick = q.find((x) => x.view === 'back' && x.size >= 0.15) || q[0];
  const f = m.facets[pick.facet];
  const V = pick.view === 'front' ? [1, 0, 0, 1, 0, 0] : [-1, 0, 0, 1, 0, 0];
  const [x0, y0, x1, y1] = pick.rect;           // in view coords (y up); for back view x is already mirrored? no: rect is in model coords
  // rect was found in model coords; express QR local (u,v y-down in [0,1]) -> model coords, then -> sheet -> svg
  const inset = pick.size * 0.06, s = pick.size - 2 * inset;
  // local (u,v) -> view coords: for back view the viewer sees x mirrored, so map u along -x
  let L;
  if (pick.view === 'front') L = [s, 0, 0, -s, x0 + inset, y1 - inset];
  else L = [-s, 0, 0, -s, x1 - inset, y1 - inset];
  const T = F.mul(S, F.mul(F.inv(f.M), L));
  out.qr = { view: pick.view, m: svgM(T), mm: +(s * 200).toFixed(1) };
  out.words = wordsRect(m);
  // decorations on the front face
  const b = m.bounds(); const W = b[2] - b[0], H = b[3] - b[1];
  const toModel = (c) => [b[0] + c[0] * W, b[1] + c[1] * H];
  out.decor = [];
  // contour of the animal: silhouette lines just inside the paper edge
  const outline = [];
  for (const P of silhouette(m, 0.012 * W)) for (let i = 0; i < P.length; i++) outline.push({ t: 'l', a: P[i], b: P[(i + 1) % P.length], w: 0.008 * W, raw: true });
  for (const d of outline.concat(info.decor)) {
    const shape = d.raw ? { t: 'l', a: r6(d.a), b: r6(d.b), w: +d.w.toFixed(4), o: 1 } : d.t === 'c' ? { t: 'c', c: r6(toModel(d.c)), r: +(d.r * W).toFixed(4), f: d.f } : { t: 'l', a: r6(toModel(d.a)), b: r6(toModel(d.b)), w: +(d.w * W).toFixed(4) };
    // sample the shape and draw it into every front-visible facet it touches
    const samples = [];
    if (shape.t === 'c') { samples.push(shape.c); for (let k = 0; k < 16; k++) for (const rr of [0.5, 0.95]) samples.push([shape.c[0] + rr * shape.r * Math.cos(k * Math.PI / 8), shape.c[1] + rr * shape.r * Math.sin(k * Math.PI / 8)]); }
    else for (let k = 0; k <= 16; k++) samples.push([shape.a[0] + (shape.b[0] - shape.a[0]) * k / 16, shape.a[1] + (shape.b[1] - shape.a[1]) * k / 16]);
    const seen = new Set();
    for (const c of samples) {
      const g = topFacet(m, c, 'front');
      if (!g || F.det(g.M) <= 0 || seen.has(g)) continue;
      seen.add(g);
      const Mi = F.inv(g.M);
      const clip = g.poly.map((v) => r6(F.apply(S, F.apply(Mi, v))));
      out.decor.push({ m: svgM(F.mul(S, Mi)), clip, shape });
    }
  }
  return out;
}
const ids = process.argv.slice(2).length ? process.argv.slice(2) : Object.keys(INFO);
const all = ids.map(build);
require('fs').writeFileSync(require('path').join(__dirname, '..', 'origami.json'), JSON.stringify(all));
for (const o of all) console.log(o.id, 'steps', o.steps.length, 'qr', o.qr.view, o.qr.mm + 'mm', 'words', JSON.stringify(o.words), 'decor', o.decor.length);
