// Check btq_mldsa.wasm against the node: node test-wasm.mjs <wasm> <createquantumkey JSON file>
// The JSON comes from `bitcoin-cli createquantumkey <seed>`; the public key must match and
// a signature must verify, and fail after one changed message bit.
import fs from 'fs';
const [wasm, keyfile] = process.argv.slice(2);
const key = JSON.parse(fs.readFileSync(keyfile));
const { instance } = await WebAssembly.instantiate(fs.readFileSync(wasm), {});
const e = instance.exports, mem = () => new Uint8Array(e.memory.buffer);
const hex = (b) => Buffer.from(b).toString('hex');
mem().set(Buffer.from(key.seed, 'hex'), e.seed_ptr());
if (e.keypair() !== 0) throw new Error('keypair failed');
if (hex(mem().slice(e.pk_ptr(), e.pk_ptr() + 1312)) !== key.pubkey) throw new Error('public key differs from the node');
mem().set(Buffer.alloc(32, 7), e.msg_ptr());
mem().set(Buffer.alloc(32, 9), e.rnd_ptr());
if (e.sign(32) !== 0 || e.verify(32) !== 0) throw new Error('sign/verify failed');
mem()[e.msg_ptr()] ^= 1;
if (e.verify(32) === 0) throw new Error('tampered message verified');
console.log('btq_mldsa.wasm OK: public key matches the node, signature verifies');
