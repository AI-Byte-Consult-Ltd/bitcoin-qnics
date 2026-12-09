# Bitcoin Quantum: hard fork

Independent hard fork of Bitcoin Core by AI Byte Consult Ltd. Not affiliated
with the Bitcoin Core project.

Decisions of the owner (2026-12-08):
- fork from Bitcoin's history (not a new genesis): the chain is shared up to
  block 981 499, Bitcoin Quantum rules apply from block **981 500**, so every
  Bitcoin balance at that height also exists on Bitcoin Quantum;
- exchanges are out of scope for now;
- post-quantum signatures come later as a separate network upgrade.

## Status

Built and covered by tests (`src/test/btq_fork_tests.cpp`,
`test/functional/feature_btq_fork.py`):

- [x] **Fork height** `consensus.BTQForkHeight = 981500` on mainnet. Test
      networks are not forked; regtest takes `-btqforkheight=<n>`.
- [x] **Two-way replay protection** from the fork height
      (`SCRIPT_ENABLE_FORKID`). Every signature must carry
      `SIGHASH_FORKID` (0x40):
  - legacy and segwit v0 (ECDSA): the 32-bit hash type the signature hash
    commits to is `sighash_byte | (BTQ_FORK_ID << 8)` with
    `BTQ_FORK_ID = 0x425451` ("BTQ");
  - Taproot (Schnorr): 65-byte signatures with the 0x40 bit, hashed with the
    tagged hash `BTQ/TapSighash` instead of `TapSighash`;
  - a Bitcoin-signed transaction is invalid on Bitcoin Quantum, a Bitcoin
    Quantum-signed transaction is invalid on Bitcoin.
- [x] **Clean split**: the fork block must reset the difficulty to the
      minimum (`powLimit`), which Bitcoin nodes reject.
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
      seeds, so Bitcoin Quantum and Bitcoin nodes never connect to each other.
- [x] Bitcoin block files (magic `f9beb4d9`) can be imported on mainnet with
      `-loadblock`, to get the shared history.

Not built yet:

- [ ] Own address formats. Addresses and private keys are still Bitcoin's
      formats (`1...`, `3...`, `bc1...`): the same keys own coins on both
      chains and replay protection keeps transactions apart, but a user can
      confuse the two. Changing it needs the Bitcoin test vectors regenerated.
- [ ] Post-quantum signatures (ML-DSA / FIPS 204 or SLH-DSA / FIPS 205 from an
      audited library; no home-made cryptography), new output type, wallet
      support, migration of coins in ECDSA/Schnorr outputs.
- [ ] Seed nodes / DNS seeds for the Bitcoin Quantum network.
- [ ] Renamed binaries, GUI branding, release builds.
- [ ] Headers-sync anti-DoS bounds for post-fork difficulty (2016-block bounds
      are skipped after the fork).

## Launch procedure (mainnet)

1. Run a normal Bitcoin Core node until Bitcoin block 981 499 exists. Its
   block files must not be XOR-obfuscated: start it with `-blocksxor=0`
   from an empty blocks directory (Bitcoin Core 28+ obfuscates by default).
2. Start `bitcoind` (Bitcoin Quantum build) with
   `-loadblock=<bitcoin datadir>/blocks/blk*.dat` for each file to import
   the shared history up to block 981 499.
3. Mine block 981 500 with this build (difficulty resets to the minimum).
4. Connect Bitcoin Quantum nodes to each other with `-addnode` / `-connect`
   on port 8433 until seed nodes exist.
