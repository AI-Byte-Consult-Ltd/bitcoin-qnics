// Check the wallet's own transaction check (the tx-verify block of web/app.js) against
// the node: node test-verify.mjs <case JSON file>
// The case holds {prepare, pubkey, hrp, address, to, amount}: the node's answer to
// api/prepare and what the user typed. The honest case must pass with the node's own
// signature hashes; every tampered variant must be refused.
import fs from 'fs';
const src = fs.readFileSync(new URL('./web/app.js', import.meta.url), 'utf8');
const block = src.slice(src.indexOf('// ---- BEGIN tx-verify'), src.indexOf('// ---- END tx-verify'));
new Function(block)();
const V = globalThis.BTQVerify;
const c = JSON.parse(fs.readFileSync(process.argv[2]));
const typed = { to: c.to, amountSats: c.amount === 'all' ? 'all' : V.parseAmount(c.amount) };
const fail = (m) => { console.error('FAIL: ' + m); process.exit(1); };

if (await V.ownAddress(c.pubkey, c.hrp) !== c.address) fail('own address differs from the node');
const ok = await V.check(c.prepare, typed, c.pubkey, c.hrp);
if (ok.sighashes.join() !== c.prepare.sighashes.join()) fail('sighashes differ');
if (ok.amount + ok.fee + ok.change !== c.prepare.spent.reduce((n, s) => n + BigInt(s.amount_sats), 0n)) fail('sums');

const tx = V.parseTx(c.prepare.tx);
const enc = (t) => {   // re-serialise a parsed transaction (no witness)
  const h = (n, b) => n.toString(16).padStart(b * 2, '0').match(/../g).reverse().join('');
  const vi = (n) => n < 0xfd ? h(n, 1) : 'fd' + h(n, 2);
  let s = h(t.version >>> 0, 4) + vi(t.vin.length);
  for (const i of t.vin) s += Buffer.from(i.prevout).toString('hex') + '00' + h(i.seq, 4);
  s += vi(t.vout.length);
  for (const o of t.vout) s += h(BigInt.asUintN(64, o.value), 8) + vi(o.script.length / 2) + o.script;
  return s + h(t.locktime, 4);
};
if (enc(tx) !== c.prepare.tx) fail('re-serialisation');
const evil = '0014' + '11'.repeat(20);
const variants = {
  'recipient swapped': () => { const t = structuredClone(tx); t.vout[0].script = evil; return { ...c.prepare, tx: enc(t) }; },
  'amount changed': () => { const t = structuredClone(tx); t.vout[0].value -= 1000n; return { ...c.prepare, tx: enc(t) }; },
  'extra output': () => { const t = structuredClone(tx); t.vout.push({ value: 5000n, script: evil }); return { ...c.prepare, tx: enc(t) }; },
  'change to stranger': () => { const t = structuredClone(tx); if (t.vout.length < 2) t.vout.push({ value: 1000n, script: evil }); else t.vout[1].script = evil; return { ...c.prepare, tx: enc(t) }; },
  'spent amount lie': () => ({ ...c.prepare, spent: c.prepare.spent.map((s, i) => i ? s : { ...s, amount_sats: s.amount_sats + 5000 }) }),
  'foreign input': () => ({ ...c.prepare, spent: c.prepare.spent.map((s, i) => i ? s : { ...s, script: evil }) }),
  'sighash of another tx': () => ({ ...c.prepare, sighashes: c.prepare.sighashes.map((h, i) => i ? h : '00'.repeat(32)) }),
  'time lock': () => { const t = structuredClone(tx); t.locktime = 600000000; return { ...c.prepare, tx: enc(t) }; },
  'huge fee': () => { const t = structuredClone(tx); t.vout[t.vout.length - 1].value -= 2000000n; return { ...c.prepare, tx: enc(t) }; },
};
for (const [name, make] of Object.entries(variants)) {
  let refused = false;
  try { await V.check(make(), typed, c.pubkey, c.hrp); } catch (e) { refused = true; }
  if (!refused) fail('accepted: ' + name);
}
console.log('tx-verify OK: honest transaction passes with the node\'s hashes, ' + Object.keys(variants).length + ' tampered variants refused');
