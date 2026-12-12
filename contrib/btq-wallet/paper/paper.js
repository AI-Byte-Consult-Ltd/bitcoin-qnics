// Bitcoin Qnics origami paper wallet. Runs offline from a single HTML file:
// the key is made here, printed, and never stored or sent anywhere.
'use strict';
(function () {
  const $ = (id) => document.getElementById(id);
  const NS = 'http://www.w3.org/2000/svg';
  const hex = (b) => Array.from(b, (x) => x.toString(16).padStart(2, '0')).join('');
  const unhex = (s) => { const a = new Uint8Array(s.length / 2); for (let i = 0; i < a.length; i++) a[i] = parseInt(s.substr(i * 2, 2), 16); return a; };

  // --- ML-DSA-44 (WebAssembly, same build as the web wallet) ---------------
  let ml = null;
  async function loadWasm() {
    const bin = Uint8Array.from(atob(window.BTQ_WASM_B64), (c) => c.charCodeAt(0));
    const { instance } = await WebAssembly.instantiate(bin, {});
    ml = instance.exports;
  }
  function publicKey(seed) {
    const m = new Uint8Array(ml.memory.buffer);
    m.set(seed, ml.seed_ptr());
    if (ml.keypair() !== 0) throw new Error('Не удалось вычислить ключ');
    const pk = new Uint8Array(ml.memory.buffer).slice(ml.pk_ptr(), ml.pk_ptr() + 1312);
    new Uint8Array(ml.memory.buffer).fill(0, ml.seed_ptr(), ml.seed_ptr() + 32);
    return pk;
  }

  // --- address: witness v2, program = SHA256(pubkey), bech32m (BIP350) -------
  const CHARSET = 'qpzry9x8gf2tvdw0s3jn54khce6mua7l';
  function polymod(values) {
    const G = [0x3b6a57b2, 0x26508e6d, 0x1ea119fa, 0x3d4233dd, 0x2a1462b3];
    let chk = 1;
    for (const v of values) { const b = chk >>> 25; chk = ((chk & 0x1ffffff) << 5) ^ v; for (let i = 0; i < 5; i++) if ((b >>> i) & 1) chk ^= G[i]; }
    return chk >>> 0;
  }
  const hrpExpand = (h) => [...[...h].map((c) => c.charCodeAt(0) >> 5), 0, ...[...h].map((c) => c.charCodeAt(0) & 31)];
  function convertBits(data, from, to) {
    let acc = 0, bits = 0; const out = [];
    for (const v of data) { acc = (acc << from) | v; bits += from; while (bits >= to) { bits -= to; out.push((acc >> bits) & ((1 << to) - 1)); } }
    if (bits) out.push((acc << (to - bits)) & ((1 << to) - 1));
    return out;
  }
  function segwitAddress(hrp, version, program) {
    const data = [version, ...convertBits(program, 8, 5)];
    const pm = polymod([...hrpExpand(hrp), ...data, 0, 0, 0, 0, 0, 0]) ^ 0x2bc830a3;
    const chk = []; for (let i = 0; i < 6; i++) chk.push((pm >>> (5 * (5 - i))) & 31);
    return hrp + '1' + [...data, ...chk].map((d) => CHARSET[d]).join('');
  }
  async function quantumAddress(hrp, pk) {
    const prog = new Uint8Array(await crypto.subtle.digest('SHA-256', pk));
    return segwitAddress({ bc: 'bqn', tq: 'tqn', bcrt: 'bqnrt' }[hrp] || hrp, 2, prog);  // own prefix for quantum addresses
  }

  // --- 24 words: the 32-byte key written with the BIP39 word list ----------
  // (the words ARE the key; they are not run through BIP39's PBKDF2)
  async function toWords(seed) {
    const cs = new Uint8Array(await crypto.subtle.digest('SHA-256', seed))[0];
    let bits = ''; for (const b of seed) bits += b.toString(2).padStart(8, '0');
    bits += cs.toString(2).padStart(8, '0');
    const w = []; for (let i = 0; i < 24; i++) w.push(window.BTQ_WORDS[parseInt(bits.slice(i * 11, i * 11 + 11), 2)]);
    return w;
  }
  async function fromWords(text) {
    const words = text.trim().toLowerCase().split(/\s+/);
    if (words.length !== 24) throw new Error('Нужно ровно 24 слова');
    let bits = '';
    for (const w of words) { const i = window.BTQ_WORDS.indexOf(w); if (i < 0) throw new Error('Неизвестное слово: ' + w); bits += i.toString(2).padStart(11, '0'); }
    const seed = new Uint8Array(32); for (let i = 0; i < 32; i++) seed[i] = parseInt(bits.slice(i * 8, i * 8 + 8), 2);
    const cs = new Uint8Array(await crypto.subtle.digest('SHA-256', seed))[0];
    if (cs !== parseInt(bits.slice(256), 2)) throw new Error('Ошибка в словах: не сходится контрольная сумма');
    return seed;
  }
  async function parseKey(text) {
    const t = text.trim().toLowerCase();
    const h = t.replace(/\s+/g, '');
    if (/^[0-9a-f]{64}$/.test(h)) return unhex(h);
    return fromWords(t);
  }

  // --- SVG helpers -----------------------------------------------------------
  function el(name, attrs, parent) {
    const e = document.createElementNS(NS, name);
    for (const k in attrs) e.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(e);
    return e;
  }
  const pts = (p) => p.map((v) => v[0] + ',' + v[1]).join(' ');
  function qrGroup(text, parent, attrs) {
    const m = window.BTQQR.encode(text, 'M'); const n = m.length, q = 2, N = n + 2 * q;
    const g = el('g', attrs, parent);
    el('rect', { x: 0, y: 0, width: 1, height: 1, fill: '#fff' }, g);
    let d = '';
    for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) if (m[y][x]) d += `M${(x + q) / N} ${(y + q) / N}h${1 / N}v${1 / N}h${-1 / N}z`;
    el('path', { d, fill: '#000', 'shape-rendering': 'crispEdges' }, g);
    return g;
  }

  // Page 1: the square to cut out and fold (side A, printed side).
  let clipN = 0;
  function sheetSVG(t, key, oneSheet) {
    const svg = el('svg', { viewBox: '0 0 210 297', width: '210mm', height: '297mm', class: 'page' });
    const g = el('g', { transform: 'translate(5 5) scale(200)' }, svg);
    const bw = $('color').value === 'bw';
    el('rect', { x: 0, y: 0, width: 1, height: 1, fill: bw ? '#fff' : t.color }, g);
    // face decorations (only on faces that end up on top of the front)
    for (const d of t.decor) {
      const id = 'clip' + (++clipN);
      const cp = el('clipPath', { id }, g); el('polygon', { points: pts(d.clip) }, cp);
      const outer = el('g', { 'clip-path': `url(#${id})` }, g);
      const inner = el('g', { transform: `matrix(${d.m.join(' ')})` }, outer);
      const s = d.shape;
      if (s.t === 'c') {
        // black-and-white: dark dots stay solid (eyes, nose), everything else is a contour
        const dark = /^#2/.test(s.f);
        if (!bw) el('circle', { cx: s.c[0], cy: s.c[1], r: s.r, fill: s.f }, inner);
        else if (dark) el('circle', { cx: s.c[0], cy: s.c[1], r: s.r, fill: '#000' }, inner);
        else el('circle', { cx: s.c[0], cy: s.c[1], r: s.r * 0.95, fill: 'none', stroke: '#000', 'stroke-width': 0.0025 }, inner);
      }
      // contour of the animal: a dotted line, so it is never mistaken for the cutting line
      else if (s.o) el('line', { x1: s.a[0], y1: s.a[1], x2: s.b[0], y2: s.b[1], stroke: '#222', 'stroke-width': s.w, 'stroke-linecap': 'round', 'stroke-dasharray': `0 ${+(s.w * 2).toFixed(4)}` }, inner);
      else el('line', { x1: s.a[0], y1: s.a[1], x2: s.b[0], y2: s.b[1], stroke: '#333', 'stroke-width': s.w, 'stroke-linecap': 'round' }, inner);
    }
    // receive address QR (outside of the figure)
    qrGroup(key.address.toUpperCase(), g, { transform: `matrix(${t.qr.m.join(' ')})` });
    // secret box (inside of the figure)
    const w = t.words;
    const box = el('g', { transform: `translate(${w.x} ${w.y})` }, g);
    el('rect', { x: 0, y: 0, width: w.w, height: w.h, rx: 0.01, fill: '#fff', stroke: '#c00', 'stroke-width': 0.002 }, box);
    const fs = Math.min(w.h / 13, w.w / 26);
    const txt = (x, y, s, size, extra) => { const e = el('text', Object.assign({ x, y, 'font-size': size, 'font-family': 'Arial, sans-serif', fill: '#111' }, extra || {}), box); e.textContent = s; return e; };
    txt(w.w / 2, fs * 1.4, 'СЕКРЕТ BQN · НИКОМУ НЕ ПОКАЗЫВАЙТЕ', fs * 0.85, { 'text-anchor': 'middle', 'font-weight': 'bold', fill: '#c00' });
    const qrSide = Math.min(w.h * 0.55, w.w * 0.3);
    const colW = (w.w - qrSide - fs * 1.5) / 3;
    key.words.forEach((word, i) => {
      const c = Math.floor(i / 8), r = i % 8;
      txt(fs * 0.6 + c * colW, fs * (3 + r * 1.25), (i + 1) + '. ' + word, fs, {});
    });
    const hx = hex(key.seed);
    txt(fs * 0.6, w.h - fs * 1.55, hx.slice(0, 32), fs * 0.72, { 'font-family': 'Consolas, monospace' });
    txt(fs * 0.6, w.h - fs * 0.6, hx.slice(32), fs * 0.72, { 'font-family': 'Consolas, monospace' });
    qrGroup(hx.toUpperCase(), box, { transform: `translate(${w.w - qrSide - fs * 0.6} ${fs * 2.2}) scale(${qrSide})` });
    // fold lines
    for (const c of t.creases) {
      el('line', { x1: c.a[0], y1: c.a[1], x2: c.b[0], y2: c.b[1], stroke: '#555', 'stroke-width': 0.0015,
        'stroke-dasharray': c.k === 'v' ? '0.012 0.008' : '0.012 0.005 0.002 0.005' }, g);
    }
    el('rect', { x: 0, y: 0, width: 1, height: 1, fill: 'none', stroke: '#000', 'stroke-width': 0.0012 }, g);
    // footer
    const f = el('g', { transform: 'translate(5 212)' }, svg);
    const ft = (x, y, s, size, extra) => { const e = el('text', Object.assign({ x, y, 'font-size': size, 'font-family': 'Arial, sans-serif', fill: '#222' }, extra || {}), f); e.textContent = s; return e; };
    if (oneSheet) {
      ft(0, 4.5, 'BQN оригами-кошелёк «' + t.name + '» · печать 100 %, отрезок = 50 мм:', 3.4, { 'font-weight': 'bold' });
      el('line', { x1: 140, y1: 3.4, x2: 190, y2: 3.4, stroke: '#000', 'stroke-width': 0.5 }, f);
      ft(0, 9.5, 'Вырежьте квадрат и сложите по схеме. Пунктир = «долина» (к себе), штрих-точка = «гора» (от себя). Секрет внутри, QR снаружи.', 2.8);
      const n = t.steps.length + 1, cols = Math.ceil(n / 2), cw = 200 / cols;
      drawFrames(f, t, 0, 12, cols, cw, 36, Math.min(cw - 5, 27), 2.1);
      ft(0, 85.5, 'Кто прочитает 24 слова внутри, тот распоряжается монетами. Храните сухо, сделайте вторую копию слов.', 2.6, { fill: '#c00' });
    } else {
      ft(0, 6, 'Bitcoin Qnics · оригами-кошелёк «' + t.name + '»', 6, { 'font-weight': 'bold' });
      ft(0, 15, '1. Печатайте в масштабе 100 % (без «по размеру страницы»). Отрезок ниже должен быть ровно 50 мм.', 3.6);
      el('line', { x1: 0, y1: 19, x2: 50, y2: 19, stroke: '#000', 'stroke-width': 0.6 }, f);
      ft(0, 27, '2. Вырежьте квадрат по сплошной линии. Это лист со стороной 200 мм.', 3.6);
      el('line', { x1: 0, y1: 33, x2: 18, y2: 33, stroke: '#555', 'stroke-width': 0.4, 'stroke-dasharray': '2.4 1.6' }, f);
      ft(21, 34.2, 'сгиб «долиной» (складка внутрь, к вам)', 3.4);
      el('line', { x1: 100, y1: 33, x2: 118, y2: 33, stroke: '#555', 'stroke-width': 0.4, 'stroke-dasharray': '2.4 1 0.4 1' }, f);
      ft(121, 34.2, 'сгиб «горой» (складка от вас)', 3.4);
      ft(0, 43, '3. Сложите по схеме на втором листе. Секретные слова окажутся внутри, QR-код адреса снаружи.', 3.6);
      ft(0, 52, '4. Перед тем как дарить: отправьте BQN на адрес с QR-кода и проверьте баланс.', 3.6);
      ft(0, 61, 'Кто развернёт фигурку и прочитает 24 слова, тот распоряжается монетами. Храните сухо, сделайте вторую копию слов.', 3.4, { fill: '#c00' });
      ft(0, 75, 'Сделано в кошельке Bitcoin Qnics · ключ создан на этом компьютере и никуда не отправлялся', 3, { fill: '#777' });
      ft(0, 80, 'NICS AI ECOSYSTEM powered by AI Byte Consult Ltd', 3, { fill: '#777' });
    }
    return svg;
  }

  // thin diagonal lines marking the printed side in black-and-white diagrams
  function hatch(svg) {
    const root = svg.ownerSVGElement || svg;
    let p = root.querySelector('#hatch');
    if (!p) {
      const defs = el('defs', {}, null); root.insertBefore(defs, root.firstChild);
      p = el('pattern', { id: 'hatch', width: 1.6, height: 1.6, patternUnits: 'userSpaceOnUse', patternTransform: 'rotate(45)' }, defs);
      el('line', { x1: 0, y1: 0, x2: 0, y2: 1.6, stroke: '#999', 'stroke-width': 0.25 }, p);
    }
    return 'url(#hatch)';
  }

  // Folding diagrams: the state before each fold with the fold line, then the result.
  function drawFrames(svg, t, x0, y0, cols, cw, ch, box, fsz) {
    const frames = [];
    t.steps.forEach((s, i) => {
      if (s.line) frames.push({ state: t.steps[i - 1] || null, line: s.line, dir: s.dir, label: s.label });
      else frames.push({ state: s, label: s.label });
    });
    frames.push({ state: t.steps[t.steps.length - 1], label: 'Готово! QR-код на спинке.' });
    const maxc = Math.floor(cw / (fsz * 0.52));
    frames.forEach((fr, i) => {
      const cx = x0 + (i % cols) * cw, cy = y0 + Math.floor(i / cols) * ch;
      const g = el('g', { transform: `translate(${cx} ${cy})` }, svg);
      const text = (i + 1) + '. ' + fr.label;
      const lab = el('text', { x: 0, y: fsz * 1.2, 'font-size': fsz, 'font-family': 'Arial, sans-serif', fill: '#222' }, g);
      if (text.length > maxc) {
        const cut = text.lastIndexOf(' ', maxc);
        lab.textContent = text.slice(0, cut);
        const l2 = el('text', { x: fsz, y: fsz * 2.45, 'font-size': fsz, 'font-family': 'Arial, sans-serif', fill: '#222' }, g);
        l2.textContent = text.slice(cut + 1);
      } else lab.textContent = text;
      const top = fsz * 3;
      const polys = fr.state ? fr.state.polys : [{ p: [[0, 0], [1, 0], [1, 1], [0, 1]], a: true }];
      let bx0 = 1e9, by0 = 1e9, bx1 = -1e9, by1 = -1e9;
      for (const p of polys) for (const v of p.p) { bx0 = Math.min(bx0, v[0]); by0 = Math.min(by0, v[1]); bx1 = Math.max(bx1, v[0]); by1 = Math.max(by1, v[1]); }
      const sc = box / Math.max(bx1 - bx0, by1 - by0, 0.3);
      const ox = 2 + (box - (bx1 - bx0) * sc) / 2, oy = top + (box - (by1 - by0) * sc) / 2;
      const P = (v) => [(ox + (v[0] - bx0) * sc).toFixed(2), (oy + (by1 - v[1]) * sc).toFixed(2)];
      const sw = box / 160;
      const fillA = $('color').value === 'bw' ? hatch(svg) : t.color;
      for (const p of polys) el('polygon', { points: p.p.map((v) => P(v).join(',')).join(' '), fill: p.a ? fillA : '#fff', stroke: '#333', 'stroke-width': sw, 'stroke-linejoin': 'round' }, g);
      if (fr.line) {
        const [a, b] = fr.line; const d = [b[0] - a[0], b[1] - a[1]];
        const A = P([a[0] - d[0] * 5, a[1] - d[1] * 5]), B = P([a[0] + d[0] * 6, a[1] + d[1] * 6]);
        const cid = 'fc' + (++clipN); const cp = el('clipPath', { id: cid }, g); el('rect', { x: 0, y: top - 1, width: box + 4, height: box + 2 }, cp);
        const u = box / 16;
        el('line', { x1: A[0], y1: A[1], x2: B[0], y2: B[1], stroke: '#d00', 'stroke-width': sw * 1.8, 'clip-path': `url(#${cid})`,
          'stroke-dasharray': fr.dir === 'mountain' ? `${u} ${u * 0.4} ${u * 0.15} ${u * 0.4}` : `${u} ${u * 0.65}` }, g);
      }
    });
    return frames;
  }

  // Page 2: folding steps (no secrets), plus the public address.
  function stepsSVG(t, key) {
    const svg = el('svg', { viewBox: '0 0 210 297', width: '210mm', height: '297mm', class: 'page' });
    const head = (x, y, s, size, extra) => { const e = el('text', Object.assign({ x, y, 'font-size': size, 'font-family': 'Arial, sans-serif', fill: '#222' }, extra || {}), svg); e.textContent = s; return e; };
    head(10, 14, 'Как сложить: «' + t.name + '»', 7, { 'font-weight': 'bold' });
    const frames = drawFrames(svg, t, 10, 22, 4, 47.5, 56, 40, 3.1);
    const cols = 4, ch = 56, y0 = 22;
    const yA = y0 + Math.ceil(frames.length / cols) * ch + 4;
    head(10, yA, 'Адрес кошелька (для получения BQN):', 4, { 'font-weight': 'bold' });
    head(10, yA + 7, key.address, 3.6, { 'font-family': 'Consolas, monospace' });
    head(10, yA + 15, 'Красная линия на схеме: пунктир = «долина», штрих-точка = «гора». Цветная сторона = напечатанная.', 3.2, { fill: '#555' });
    return svg;
  }

  // --- page logic ------------------------------------------------------------
  let current = null; // { seed, words, address }
  let model = null;

  function thumbs() {
    const box = $('animals'); box.textContent = '';
    for (const t of window.BTQ_ORIGAMI) {
      const b = document.createElement('button'); b.className = 'animal'; b.type = 'button';
      const s = el('svg', { viewBox: '0 0 100 100', width: 64, height: 64 }, null);
      const last = t.steps[t.steps.length - 1].polys;
      let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
      for (const p of last) for (const v of p.p) { x0 = Math.min(x0, v[0]); y0 = Math.min(y0, v[1]); x1 = Math.max(x1, v[0]); y1 = Math.max(y1, v[1]); }
      const sc = 90 / Math.max(x1 - x0, y1 - y0);
      for (const p of last) el('polygon', { points: p.p.map((v) => (5 + (v[0] - x0) * sc + (90 - (x1 - x0) * sc) / 2) + ',' + (5 + (y1 - v[1]) * sc)).join(' '), fill: p.a ? t.color : '#fff', stroke: '#333', 'stroke-width': 1 }, s);
      b.appendChild(s);
      const l = document.createElement('span'); l.textContent = t.name; b.appendChild(l);
      b.onclick = () => { model = t; document.querySelectorAll('.animal').forEach((x) => x.classList.toggle('on', x === b)); render(); };
      box.appendChild(b);
    }
  }

  async function makeKey(seed) {
    const hrp = $('net').value;
    const pk = publicKey(seed);
    return { seed, words: await toWords(seed), address: await quantumAddress(hrp, pk) };
  }

  function render() {
    const out = $('pages'); out.textContent = '';
    $('print').disabled = !(current && model);
    if (!current || !model) return;
    const one = $('sheets').value === '1';
    out.appendChild(sheetSVG(model, current, one));
    if (!one) out.appendChild(stepsSVG(model, current));
    $('print').textContent = one ? 'Печать (1 лист)' : 'Печать (2 листа)';
    $('addr').textContent = current.address;
  }

  $('newKey').onclick = async () => {
    current = await makeKey(crypto.getRandomValues(new Uint8Array(32)));
    $('keyInfo').textContent = 'Создан новый ключ. Он есть только на этой странице: после печати закройте её.';
    render();
  };
  $('useKey').onclick = async () => {
    try { current = await makeKey(await parseKey($('keyText').value)); $('keyText').value = ''; $('keyInfo').textContent = 'Ключ принят.'; render(); }
    catch (e) { $('keyInfo').textContent = e.message; }
  };
  $('net').onchange = async () => { if (current) { current = await makeKey(current.seed); render(); } };
  $('print').onclick = () => window.print();
  $('sheets').onchange = render;
  $('color').onchange = render;
  window.addEventListener('afterprint', () => { $('keyInfo').textContent = 'Напечатано. Закройте страницу, чтобы ключ исчез из памяти.'; });

  // exported for tests
  window.BTQPaper = { toWords, fromWords, quantumAddress, segwitAddress, publicKey: (s) => publicKey(s), makeKey, setModel: (i) => { model = window.BTQ_ORIGAMI[i]; render(); }, setSheets: (n) => { $('sheets').value = String(n); render(); }, setColor: (c) => { $('color').value = c; render(); }, setKey: async (h) => { current = await makeKey(unhex(h)); render(); } };

  loadWasm().then(() => { thumbs(); $('status').textContent = ''; }).catch((e) => { $('status').textContent = 'Ошибка: ' + e.message; });
})();
