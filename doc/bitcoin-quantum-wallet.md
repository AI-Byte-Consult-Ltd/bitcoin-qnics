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
- Keeps the key on the device only encrypted with the wallet password.
- English or Russian: the browser's language, or the switch at the top (saved).
- Moves BTQ from old Bitcoin addresses to the wallet's bc1z address (below).

## Moving coins from old Bitcoin addresses

Every Bitcoin balance at block 979 499 exists on BTQ at the same address and stays
spendable with the old key; moving it to bc1z is optional and protects it with
ML-DSA-44. In the wallet card "Перенести BTQ со старого адреса Bitcoin":

- Input: a WIF private key (compressed: P2PKH, P2WPKH, P2SH-P2WPKH and P2TR are
  checked; uncompressed: P2PKH), or a BIP39 seed phrase of 12-24 words with an
  optional passphrase. For a seed phrase the wallet checks BIP44/49/84/86, account
  0, receive and change chains, indexes 0-19 (coin type 0 on mainnet, 1 on test chains).
- In the browser: BIP39 seed (PBKDF2-HMAC-SHA512, Web Crypto), BIP32 derivation and
  all secp256k1 work (public keys, ECDSA, BIP340 Schnorr with the BIP86 tweak) in
  WebAssembly built from Bitcoin Core's vendored, unmodified libsecp256k1
  (`contrib/btq-wallet/wasm/btq_secp_wasm.c`). Private keys are never sent; they are
  wiped after signing, on cancel and on lock.
- Node API (all POST, JSON):
  - `api/legacy/addresses {pubkeys}`: P2PKH / P2WPKH / P2SH-P2WPKH / P2TR addresses
    of each key and its BIP86 `taptweak`.
  - `api/legacy/scan {addresses}` (1..500): their coins via `scantxoutset`
    (about 2 minutes on mainnet), with maturity.
  - `api/legacy/prepare {to, inputs[{txid, vout, pubkey, type}]}`: checks every
    coin is unspent, mature and belongs to that key and type; builds one transaction
    moving everything to `to`, which must be a quantum (bc1z) address; returns the
    signature hashes: ECDSA with SIGHASH_ALL|FORKID (BIP143 for segwit v0), Schnorr
    with SIGHASH_DEFAULT|FORKID under the BTQ Taproot tag.
  - `api/legacy/send {tx, inputs, signatures}`: builds scriptSig / witness and
    broadcasts through the normal mempool checks.
- Signatures without SIGHASH_FORKID are invalid on BTQ, and BTQ signatures are invalid
  on Bitcoin, so the move does not touch the coins on the Bitcoin network.
- Tests: `test/functional/feature_btq_webwallet_legacy.py` (all five address/key
  types in one transaction, refusals: non-quantum destination, coin of another key,
  another key's signature, a signature without FORKID, moving twice). Manual
  end-to-end in headless Chromium on regtest (11.12.2026): a WIF key with coins on
  P2WPKH, P2PKH and P2TR, and the BIP39 test phrase "abandon … about" with coins on
  BIP84 index 3, BIP44 change 0, BIP86 index 5 and BIP49 index 19: everything found,
  moved and mined; a phrase with a bad checksum refused. The WebAssembly secp256k1
  gives the known public key of secret 1 and the known RFC 6979 signature of
  "Satoshi Nakamoto".

## Wallet password

The 32-byte seed is stored in localStorage only encrypted: PBKDF2-SHA256 with
600 000 rounds and a random 16-byte salt derives an AES-256-GCM key; a random
12-byte IV per save. Both are the browser's Web Crypto API, no own cryptography.
Stored as `btq-vault-<chain>` = `{v, kdf, rounds, salt, iv, ct}`.

- Create or restore: the wallet asks for a password (at least 8 characters,
  typed twice) before it opens; the encrypted copy is read back before use.
- Open: the password decrypts the seed; a wrong password fails the GCM tag
  ("Неверный пароль"). Unlocked, the seed is held in memory only.
- "Закрыть кошелёк" and 15 idle minutes drop the seed from memory.
- Showing the 24 words and changing the password ask for the current password.
- A wallet saved by an older version unencrypted (`btq-seed-<chain>`) asks for a
  password on its next start; the plain copy is deleted after the encrypted one
  is read back.
- Forgotten password: delete the wallet from the device and restore it from the
  24 words. The password does not replace the words.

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
- The password protects the stored key against someone who copies the browser's
  files or opens the page later. It does not protect against malware on the
  device while the wallet is open, and a short password can be guessed offline
  from a copied vault (600 000 PBKDF2 rounds slow that down, they do not stop it).
- Phones see the wallet only on the same Wi-Fi as the node until the node is
  reachable from the internet (router port or our server, with HTTPS).
- One address per wallet. No QR scanning in the wallet yet. No app-store apps yet.

## 24 words and the origami paper wallet

The 32-byte key can be written as 24 words: the BIP39 English list and checksum
over the key itself (no PBKDF2). The words are the key, so they restore a BTQ wallet
but are not a Bitcoin seed phrase, and a Bitcoin seed phrase does not open a BTQ
wallet. The wallet shows the words when it creates a key and restores from words or
from the 64-character key.

`contrib/btq-wallet/paper/btq-paper-wallet.html` is an offline page that prints a
paper wallet as an origami animal (cat, fox, dog, bear, pig, koala, kangaroo): the words end up
inside the folded figure, the address QR outside on its back. See
`contrib/btq-wallet/paper/README.md`.

## Tests

- `contrib/btq-wallet/test-wasm.mjs`: the WebAssembly ML-DSA-44 key pair equals the node's
  `createquantumkey` for the same seed; a signature verifies, a changed message fails.
- `test/functional/feature_btq_webwallet.py`: static files, address, balance,
  maturity, prepare, wrong-signature rejection, signed spend mined, send-all.
- Manual end-to-end on regtest in headless Chromium: create wallet, mine to it,
  send 12.5 BTQ, send all; both spends were accepted and mined.
- Manual end-to-end of the password (11.12.2026, headless Chromium, regtest):
  short and mismatched passwords refused; localStorage holds only the vault;
  wrong password refused, right one opens the same address; send after unlock
  mined; password change (old refused, new opens); 24 words shown only with the
  password; an old unencrypted wallet is migrated and its plain copy removed.
- `contrib/btq-wallet/paper/test-paper.js`: BIP39 test vector and checksum, the
  printed address equals the node's, the secret box is hidden by at least two
  sheets on both sides in every model, and each printed sheet folded virtually
  shows a readable address QR on its back.
