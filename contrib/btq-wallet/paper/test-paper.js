// Tests for the origami paper wallet. Needs Node and Playwright (Chromium);
// decodes the QR codes too if the optional "jsqr" and "pngjs" packages are installed.
//   ./build.sh && node test-paper.js
'use strict';
const path = require('path');
const assert = require('assert');
const F = require('./origami/fold.js');
const { MODELS } = require('./origami/models.js');
const TEMPLATES = require('./origami.json');
let chromium; try { ({ chromium } = require('playwright')); } catch (e) { console.error('playwright is required'); process.exit(1); }
let jsQR = null, PNG = null; try { jsQR = require('jsqr'); PNG = require('pngjs').PNG; } catch (e) { /* optional */ }

const SEED = '11'.repeat(32);
const ADDR = 'bqn1z4rajxnm364pf0syfx6ly4ng7d5sut0qpg0035l556fglz9chdq4qzsrptl'; // = bc1z4rajxnm…m0hhu of the node's /btqwallet/api/address, with the quantum prefix

(async () => {
  // 1. geometry: the secret box is hidden by >= 2 sheets on both sides, nothing of it is outside
  for (const t of TEMPLATES) {
    const m = new F.Model(1); MODELS[t.id](m);
    const w = t.words;
    for (let i = 0; i <= 30; i++) for (let j = 0; j <= 30; j++) {
      const u = [w.x + w.w * i / 30, 1 - (w.y + w.h * j / 30)];
      const r = m.classify(u);
      assert(r && !r.visible && r.front >= 2 && r.back >= 2, `${t.id}: secret visible at ${u}`);
    }
  }
  console.log('ok  secret box hidden in all', TEMPLATES.length, 'models');

  const browser = await chromium.launch();
  const page = await browser.newPage();
  const errors = []; page.on('pageerror', (e) => errors.push(e.message));
  await page.goto('file://' + path.join(__dirname, 'btq-paper-wallet.html'));
  await page.waitForFunction(() => document.getElementById('status').textContent === '');

  // 2. words and address
  const r = await page.evaluate(async (seed) => {
    const z = await BTQPaper.toWords(new Uint8Array(32));
    const k = await BTQPaper.makeKey(new Uint8Array(seed.match(/../g).map((x) => parseInt(x, 16))));
    const back = await BTQPaper.fromWords(k.words.join(' '));
    let bad = ''; try { await BTQPaper.fromWords(z.slice(0, 23).concat(['zoo']).join(' ')); } catch (e) { bad = e.message; }
    return { zero: z.join(' '), addr: k.address, back: Array.from(back, (x) => x.toString(16).padStart(2, '0')).join(''), bad };
  }, SEED);
  assert.strictEqual(r.zero, 'abandon '.repeat(23) + 'art', 'BIP39 test vector');
  assert.strictEqual(r.addr, ADDR, 'address');
  assert.strictEqual(r.back, SEED, 'words round trip');
  assert(r.bad.includes('контрольная'), 'checksum error detected');
  console.log('ok  words, checksum and address');

  // 3. fold the printed sheet virtually; the back must show a readable QR of the address
  const views = await browser.newPage({ viewport: { width: 900, height: 500 } });
  const COLOR = process.env.BTQ_PAPER_COLOR || 'bw';
  await page.evaluate((c) => BTQPaper.setColor(c), COLOR);
  for (let idx = 0; idx < TEMPLATES.length; idx++) {
    const t = TEMPLATES[idx];
    await page.evaluate(async ([i, s]) => { BTQPaper.setModel(i); await BTQPaper.setKey(s); }, [idx, SEED]);
    const svg = await page.evaluate(() => { const s = document.querySelector('#pages svg').cloneNode(true); s.setAttribute('viewBox', '5 5 200 200'); s.setAttribute('width', '2000'); s.setAttribute('height', '2000'); return new XMLSerializer().serializeToString(s); });
    assert(svg.includes(r.addr) === false, 'the sheet itself carries the address only as QR');
    const href = 'data:image/svg+xml;base64,' + Buffer.from(svg).toString('base64');
    const m = new F.Model(1); MODELS[t.id](m);
    const bb = m.bounds(); const S = Math.max(bb[2] - bb[0], bb[3] - bb[1]) * 1.1; const cx = (bb[0] + bb[2]) / 2, cy = (bb[1] + bb[3]) / 2, W = 420;
    let html = '<body style="margin:0">';
    for (const view of ['front', 'back']) {
      const sx = view === 'front' ? 1 : -1;
      const D = [sx * W / S, 0, 0, -W / S, W / 2 - sx * cx * W / S, W / 2 + cy * W / S];
      let out = `<svg id="${view}" xmlns="http://www.w3.org/2000/svg" width="${W}" height="${W}"><rect width="${W}" height="${W}" fill="#fff"/>`;
      m.facets.slice().sort((a, c) => view === 'front' ? a.z - c.z : c.z - a.z).forEach((f, i) => {
        const poly = f.poly.map((v) => F.apply(D, v).join(',')).join(' ');
        if ((F.det(f.M) > 0) === (view === 'front')) {
          const T = F.mul(D, F.mul(f.M, [1, 0, 0, -1, 0, 1]));
          out += `<clipPath id="${view}${i}"><polygon points="${poly}"/></clipPath><g clip-path="url(#${view}${i})"><image href="${href}" width="1" height="1" preserveAspectRatio="none" transform="matrix(${T[0]} ${T[2]} ${T[1]} ${T[3]} ${T[4]} ${T[5]})"/></g>`;
        } else out += `<polygon points="${poly}" fill="#fafaf5"/>`;
      });
      html += out + '</svg>';
    }
    await views.setContent(html); await views.waitForTimeout(300);
    await views.screenshot({ path: path.join(require('os').tmpdir(), `btq-origami-${t.id}.png`) });
    if (jsQR) {
      const png = PNG.sync.read(await (await views.$('#back')).screenshot());
      const q = jsQR(new Uint8ClampedArray(png.data), png.width, png.height);
      assert(q && q.data === ADDR.toUpperCase(), `${t.id}: QR on the folded figure not readable`);
    }
  }
  console.log('ok  virtual fold of', TEMPLATES.length, 'models' + (jsQR ? ', QR read on every back' : ' (install jsqr pngjs to read the QR)'));
  assert.deepStrictEqual(errors, []);
  await browser.close();
  console.log('all tests passed');
})().catch((e) => { console.error(e); process.exit(1); });
