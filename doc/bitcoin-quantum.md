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

Not built yet:

- [ ] Own network identity for mainnet: magic bytes, ports, `btq1` addresses,
      data directory, import of Bitcoin block files (next step, in progress).
- [ ] Post-quantum signatures (ML-DSA / FIPS 204 or SLH-DSA / FIPS 205 from an
      audited library; no home-made cryptography), new output type, wallet
      support, migration of coins in ECDSA/Schnorr outputs.
- [ ] Seed nodes / DNS seeds for the Bitcoin Quantum network.
- [ ] Renamed binaries, GUI branding, release builds.
- [ ] Headers-sync anti-DoS bounds for post-fork difficulty (2016-block bounds
      are skipped after the fork).

## Launch procedure (mainnet)

Written once the network identity step is merged.
