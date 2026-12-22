# Bitcoin Qnics: hard fork

Independent hard fork of Bitcoin Core by AI Byte Consult Ltd. Not affiliated
with the Bitcoin Core project.

Decisions of the owner (2026-12-08):
- fork from Bitcoin's history (not a new genesis): the chain is shared up to
  block 979 499, Bitcoin Qnics rules apply from block **979 500**, so every
  Bitcoin balance at that height also exists on Bitcoin Qnics;
- exchanges are out of scope for now;
- post-quantum signatures come later as a separate network upgrade.

Decisions of the owner (2026-12-09): post-quantum signatures are the next
work item and activate **at the fork block 981 500**, through their own
height parameter so that they can be moved without touching the fork.

## Status

Built and covered by tests (`src/test/btq_fork_tests.cpp`,
`test/functional/feature_btq_fork.py`):

- [x] **Fork height** `consensus.BTQForkHeight = 979500` on mainnet (was 981500 until 2026-12-09). Test
      networks are not forked; regtest takes `-btqforkheight=<n>`.
- [x] **RandomX proof of work for ordinary computers** (owner's decision 2026-12-12,
      «mining for ordinary people»): from `consensus.BTQRandomXHeight` the proof of work
      is RandomX v1.2.3 (the CPU algorithm of Monero, vendored unchanged in
      `src/crypto/randomx`, licence BSD-3-Clause) instead of SHA-256d, so Bitcoin ASIC
      farms cannot mine the chain and GPUs have little advantage. Block hashes, links and
      merkle trees stay SHA-256d; the proof is `RandomX(key, 80-byte header) <= target`.
      Key = hash of the seed block: the block before the switch, then every 2048 blocks
      with a 64-block lag (as in Monero). RandomX headers set version bit 27; from the
      switch height the bit and a valid RandomX hash are required, below it SHA-256d is
      required whatever the bit says. At the switch block the difficulty resets to
      `powLimitRandomX` (mainnet `000fff…`, ~4096 hashes) and only RandomX blocks count in
      the per-block adjustment. Validation uses RandomX light mode (256 MiB per key, two
      keys cached). `generatetoaddress` searches in full mode (2 GiB dataset built once per
      key on all cores, ~8× more tries per thread; `-btqminefullmem=0` or too little memory
      → light mode, same hash) and puts 8 random bytes at the end of the coinbase
      scriptSig, so parallel calls (one per thread) never repeat each other's work. Mainnet height: **979 650** (owner's choice 2026-12-12).
      Regtest: `-btqrandomxheight=<n>`. Tests: `btq_fork_tests` (upstream RandomX test
      vector, difficulty reset, seed epochs), `test/functional/feature_btq_randomx.py`.
      Limits: a farm of ordinary servers or a botnet is still stronger than one home PC;
      checkpoints protect the history, more independent miners protect the tip.
- [x] **Bigger blocks: 16 million weight units from block 980 000** (owner's decision
      2026-12-12). A quantum transaction (ML-DSA-44: 2420-byte signature + 1312-byte key)
      is about 7× larger than a Bitcoin one, so with Bitcoin's 4M limit a block would hold
      only ~930 of them; 16M holds ~3700 (16 MB worst case per block). The change is a flag
      day set in advance, the way Satoshi described raising the limit in 2010: blocks up to
      979 999 keep 4M weight / 80 000 sigops, from `consensus.BTQBigBlockHeight` (980 000)
      the limit is 16M weight / 320 000 sigops. The per-transaction limits (standard
      400 000 weight, consensus 4M) do not change. P2P messages may be up to 16 MB. The
      miner and `getblocktemplate` use the limit of the next block's height. Regtest:
      `-btqbigblockheight=<n>`. Tests: `btq_fork_tests/mainnet_big_blocks_from_980000`,
      `test/functional/feature_btq_bigblock.py` (a 7.6M block is refused before the
      height, accepted and relayed at it; a 19M block is refused).
- [x] **Network protections before the opening** (owner's decision 2026-12-12):
      *Fees:* on mainnet `-minrelaytxfee` and `-incrementalrelayfee` default to 1 sat/vB
      (Bitcoin: 0.1), so a ~1070 vB quantum transaction pays at least 1070 sat. *Dust:* a
      quantum (witness v2) output needs ~975 vB to spend, so its dust limit is 3054 sat at
      the default `-dustrelayfee`; the web wallet never makes change or payments below it.
      *Reorg depth limit* (`-btqmaxreorg`, default 10 on mainnet, 0 = off; like the
      finalization of Bitcoin Cash): once synced, the block 10 below the tip is final and
      headers forking off at or below it are refused (`bad-fork-prior-finalized`); natural
      races are 1–2 blocks. A node cut off for longer than that follows the network again
      after a restart with `-btqmaxreorg=0`. `getsecurityinfo` shows the limit and the last
      refused branch. *Alerts:* the explorer's `/api/alerts` (and a banner on its home page)
      reports a refused branch, a competing branch next to the tip (not one 6+ blocks behind
      that has not grown for 24 h) and a hashrate spike
      (last 12 blocks over 3× the last 144); a bot job sends each new alert to the owner.
      *Coinbase message:* `setcoinbasetext "<text>" <not_before>` puts up to 80 printable
      bytes into the coinbase of the first mined block whose time is at or after
      `not_before`, like the headline in Bitcoin's block 0; the explorer shows it on the
      block page. Tests: `feature_btq_protect.py`, `feature_btq_explorer.py`,
      `btq_fork_tests/mainnet_relay_fee_and_quantum_dust`.
- [x] **Opening of the network: 3 January 2027, 20:15 Sofia (18:15 UTC)**, the minute of
      Bitcoin's block 0. The opening block is the first block whose timestamp is at or
      after that minute (not a fixed height); its coinbase carries a newspaper headline of
      that day, and it becomes a checkpoint in the public release.
- [x] **Checkpoints** (`consensus.BTQCheckpoints`, owner's decision 2026-12-12):
      979 499 (last shared Bitcoin block), 979 500 (fork block) and 979 540. A header
      at a checkpoint height must carry exactly that hash, and once a checkpoint block
      is known no new header may fork off below it (`bad-btq-checkpoint`,
      `bad-fork-prior-to-btq-checkpoint`), so nobody can rewrite the chain from before
      the last checkpoint, whatever their hash power. New checkpoints are added with
      each release. Regtest: `-btqcheckpoint=<height>:<hash>`;
      test `test/functional/feature_btq_checkpoint.py`. This does not protect the
      blocks after the last checkpoint: that needs more independent miners.
- [x] **Two-way replay protection** from the fork height
      (`SCRIPT_ENABLE_FORKID`). Every signature must carry
      `SIGHASH_FORKID` (0x40):
  - legacy and segwit v0 (ECDSA): the 32-bit hash type the signature hash
    commits to is `sighash_byte | (BTQ_FORK_ID << 8)` with
    `BTQ_FORK_ID = 0x425451` ("BQN");
  - Taproot (Schnorr): 65-byte signatures with the 0x40 bit, hashed with the
    tagged hash `BQN/TapSighash` instead of `TapSighash`;
  - a Bitcoin-signed transaction is invalid on Bitcoin Qnics, a Bitcoin
    Quantum-signed transaction is invalid on Bitcoin.
- [x] **Clean split and start difficulty**: the fork block needs 1/1000 of
      Bitcoin's difficulty (`nBTQForkDifficultyDivisor`; was 1000, now 0 = minimum for the laptop launch,
      owner's decision 2026-12-09, so the first blocks are not almost free).
      Bitcoin nodes reject that nBits. Test networks reset to the minimum.
      Risk: 1/1000 of Bitcoin's hash power is needed for 10-minute blocks at
      the start; with less, the first blocks are slow (the target can at most
      double per block until the adjustment catches up).
- [x] **Difficulty after the fork**: adjusted every block from the average
      target and the actual time of the last up to 144 post-fork blocks
      (change bounded to 1/2..2x of the window), so the chain recovers quickly
      whatever hash power joins.
- [x] **Mempool and wallet at the boundary**: when the tip crosses the fork
      height the mempool is cleared and the wallet/RPC signing switches to
      `SIGHASH_FORKID` automatically.
- [x] **Own network (mainnet)**: magic bytes `bf71a4d5`, P2P port 8433,
      RPC port 8432, data directory `~/.bitcoinquantum`
      (`%LOCALAPPDATA%\BitcoinQuantum` on Windows), no Bitcoin DNS or fixed
      seeds, so Bitcoin Qnics and Bitcoin nodes never connect to each other.
- [x] Bitcoin block files (magic `f9beb4d9`) can be imported on mainnet with
      `-loadblock`, to get the shared history.

- [x] **Post-quantum outputs (ML-DSA-44, FIPS 204)** from
      `consensus.BTQQuantumHeight = 979500` (`SCRIPT_VERIFY_QUANTUM`; never
      before the fork; regtest `-btqquantumheight=<n>`, default the fork
      height). Covered by `src/test/mldsa44_tests.cpp`,
      `src/test/btq_quantum_tests.cpp`, `test/functional/feature_btq_quantum.py`.
  - Library: [mldsa-native](https://github.com/pq-code-package/mldsa-native)
    v2.1.0, vendored unmodified in `src/crypto/mldsa/` (portable C, its
    core is formally verified with CBMC; Apache-2.0 / ISC / MIT). No
    home-made cryptography. Our wrapper `src/crypto/mldsa44.{h,cpp}` is
    checked against NIST ACVP test vectors (key generation, signing,
    verification) in `src/test/data/mldsa44_acvp.json`.
  - Output: witness version 2 with a 32-byte program = `SHA256(public key)`
    (`OP_2 <32 bytes>`, bech32m address `bc1z...`).
  - Spend: witness exactly `[signature, public key]`: signature 2420 bytes
    (hash type DEFAULT) or 2421 (hash type byte appended), public key 1312
    bytes. About 3.7 KB of witness, ~975 vbytes per input (P2WPKH: ~68).
  - Message: the BIP341 signature hash with the `BQN/TapSighash` tag, spend
    type 4 (`ext_flag = 2`), `SIGHASH_FORKID` implied (writing it, or a 0x00
    byte, is invalid so each signature has one encoding). ML-DSA-44 context
    string `BitcoinQuantum/tx/v1`. Hedged signing (fresh randomness).
  - Before activation such outputs follow Bitcoin's rule for unknown witness
    versions (spendable by anyone, not relayed). Note: anything already sent to
    a 32-byte witness v2 program on Bitcoin becomes locked to the key whose
    SHA256 it is.
  - RPCs (node, no wallet needed): `createquantumkey ( "seed" )` returns a
    new key as a 32-byte seed (the secret; it is not stored), its public key
    and address; `signrawtransactionwithquantumkey "hex" ["seed",...] ( prevtxs "sighashtype" )`
    signs the inputs that spend this key's outputs and checks every input
    under Bitcoin Qnics rules.

- [x] **Test network** `-chain=btqtest`: own genesis (09.12.2026), all
      Bitcoin Qnics rules (replay protection, per-block difficulty, ML-DSA-44)
      from block 1, minimum difficulty low enough for a laptop CPU, 2-minute
      target spacing, magic `b7517471`, P2P port 18433, RPC port 18432,
      addresses `tq1...`. Coins have no value. Windows package scripts and a
      Russian guide: `contrib/btq-windows/`.

- [x] **Launch on one laptop (owner's decision 2026-12-09 evening):** the
      fork moved to the already mined Bitcoin block **979 500** (balances as of
      979 499), quantum signatures from the same block, fork block at the
      minimum difficulty so one CPU can mine it. `-btcsync` makes the node
      download the shared history straight from the Bitcoin P2P network
      (Bitcoin magic, port 8333, Bitcoin seeds); its data on disk stays Bitcoin
      Quantum's. After the history is in, restart without `-btcsync` and with
      `-connect=0` to mine alone.

Not built yet:

- [x] **Own prefix for quantum addresses** (owner's word 2026-12-12): witness v2
      outputs with a 32-byte program are written `bqn1z...` (test chains
      `tqn1z...`, regtest `bqnrt1z...`, testnet/signet `tbqn1z...`). Same
      program, only the prefix and the 6-character checksum differ. The older
      spelling `bc1z...` (printed paper wallets, early addresses) still decodes
      everywhere: node, web wallet, explorer (which shows it as bqn1z with a
      note). Only display/encoding; scripts and consensus are unchanged.
- [ ] Other address formats are still Bitcoin's (`1...`, `3...`, `bc1q...`,
      `bc1p...`): the same keys own coins on both chains and replay protection
      keeps transactions apart, but a user can confuse the two.
- [x] **Web wallet (prototype)** for phones and desktop, keys in the browser,
      node bridge `-btqwallet`: see [bitcoin-quantum-wallet.md](bitcoin-quantum-wallet.md).
- [x] **Quantum keys in the node wallet and PSBT.** Descriptor `qr(SEED)` (32-byte
      hex seed, private) or `qr(PUBKEY)` (1312-byte ML-DSA-44 key, watch-only)
      for one witness v2 output. No secp256k1 key is ever derived from the seed.
      `importdescriptors` takes it; `getnewquantumaddress ( "label" )` makes a
      new one inside the wallet. The wallet stores the seed in its own records
      (`walletdescriptorqseed`, encrypted as `walletdescriptorcqseed` with the
      wallet's master key once a passphrase is set), shows the balance and
      spends with `sendtoaddress`, `send`, `sendall`, `walletprocesspsbt`.
      PSBT: quantum inputs use SIGHASH_DEFAULT, need the UTXO of every input
      (`utxoupdatepsbt`, as for Taproot), and are always written as the final
      witness `[signature, public key]` (there is no partial-signature field:
      one key, one signature). Several wallets can each sign their own quantum
      inputs of one transaction. Tests: `wallet_btq_quantum.py`,
      `btq_quantum_tests` (qr_descriptor, sign_with_provider).
- [ ] Migration policy for coins still in ECDSA/Schnorr outputs (today they
      remain spendable with their old keys; users move them with a normal
      transaction to a quantum address).
- [ ] Independent security review of the integration. mldsa-native is
      verified upstream; our consensus glue is covered only by our own tests.
- [ ] Seed nodes / DNS seeds for the Bitcoin Qnics network.
- [ ] Renamed binaries, GUI branding, release builds.
- [ ] Headers-sync anti-DoS bounds for post-fork difficulty (2016-block bounds
      are skipped after the fork).

## Launch procedure (mainnet)

0. Simplest: `bitcoind -btcsync` until block 979 499 is in, then restart without it.
1. Or run a normal Bitcoin Core node until Bitcoin block 979 499 exists. Its
   block files must not be XOR-obfuscated: start it with `-blocksxor=0`
   from an empty blocks directory (Bitcoin Core 28+ obfuscates by default).
2. Start `bitcoind` (Bitcoin Qnics build) with
   `-loadblock=<bitcoin datadir>/blocks/blk*.dat` for each file to import
   the shared history up to block 979 499.
3. Mine block 979 500 with this build (minimum difficulty).
4. Connect Bitcoin Qnics nodes to each other with `-addnode` / `-connect`
   on port 8433 until seed nodes exist.
