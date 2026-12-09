# Bitcoin Quantum web wallet

A minimal wallet for Android, iPhone and desktop that runs in the browser and
talks to one Bitcoin Quantum node. Status: **prototype, tested on regtest only**
(see Tests). Not reviewed by an independent security auditor.

## What it does

- Creates or restores a quantum key: a 32-byte ML-DSA-44 (FIPS 204) seed.
- Shows the bc1z address of that key (witness v2, program = SHA256(public key)),
  its spendable, immature (mined, < 100 confirmations) and pending balance, and
  the last outputs it received.
- Sends BTQ to any address of the network, or the whole balance.

## How it works

| Part | Where | What |
|---|---|---|
| `contrib/btq-wallet/web/` | browser | page, `app.js`, `btq_mldsa.wasm` |
| `contrib/btq-wallet/wasm/` | build | ML-DSA-44 compiled to WebAssembly from the vendored, unmodified mldsa-native (`src/crypto/mldsa`), same context string as the node |
| `src/btqwallet.cpp` | node | `-btqwallet=<dir>` serves the page at `/btqwallet/` on the RPC port, with a JSON API |

The key never leaves the device. The browser derives the key pair, asks the node
for the address, the balance and an unsigned transaction with the signature
hash of every input, signs those hashes in WebAssembly and sends back only the
signatures and the public key. The node puts `[signature, public key]` into each
witness, and the normal mempool rules verify the transaction before it is relayed.

API (no authentication; it holds no secrets and can only read the chain and
broadcast a transaction that already passes consensus):

- `GET api/info`: chain, height, fork and quantum heights.
- `POST api/address {pubkey}`: the bc1z address of a public key.
- `GET api/balance?address=`: balance and received outputs of a bc1z address.
  The node indexes witness v2 outputs created from the fork block on, in memory,
  and checks them against the UTXO set and the mempool.
- `POST api/prepare {from, to, amount|"all", feerate?}`: unsigned transaction,
  change back to `from`, and the sighashes (BIP341-style, `SigVersion::QUANTUM`,
  SIGHASH_DEFAULT with the implied FORKID).
- `POST api/send {tx, signatures, pubkey}`: broadcasts; returns the txid.

## Limits (honest list)

- The page trusts the node it talks to for the transaction it signs. Use it only
  with your own node.
- Plain HTTP on the local network: the seed is kept in the browser's
  localStorage without a password. Anyone with the unlocked device can spend.
- Phones see the wallet only on the same Wi-Fi as the node until the node is
  reachable from the internet (router port or our server, with HTTPS).
- One address per wallet. No QR codes yet. No app-store apps yet.

## Tests

- `contrib/btq-wallet/test-wasm.mjs`: the WebAssembly key pair equals the node's
  `createquantumkey` for the same seed; a signature verifies, a changed message fails.
- `test/functional/feature_btq_webwallet.py`: static files, address, balance,
  maturity, prepare, wrong-signature rejection, signed spend mined, send-all.
- Manual end-to-end on regtest in headless Chromium: create wallet, mine to it,
  send 12.5 BTQ, send all; both spends were accepted and mined.
