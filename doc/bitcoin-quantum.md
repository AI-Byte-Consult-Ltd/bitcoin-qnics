# Bitcoin Quantum: hard fork plan

Independent fork of Bitcoin Core by AI Byte Consult Ltd. Not affiliated with the
Bitcoin Core project. Nothing below is implemented yet unless marked done.

## Step 1. Own network identity (required for any hard fork)
- [ ] New chain params in `src/kernel/chainparams.cpp`: message start (magic
      bytes), default P2P/RPC ports, Bech32 HRP and Base58 prefixes, DNS seeds
      removed, checkpoints/assumevalid/assumeutxo reset.
- [ ] Data directory and binary names (`bitcoinq`), ticker in wallet/GUI.
- [ ] Either a new genesis block, or a fork height on BTC history with
      replay protection (open decision of the owner).

## Step 2. Post-quantum signatures
- [ ] Choose a NIST-standardised scheme (ML-DSA / FIPS 204 or SLH-DSA / FIPS 205)
      from an audited library; no home-made cryptography.
- [ ] New output/witness version for PQ public keys, consensus validation,
      block weight accounting for larger signatures, wallet support.
- [ ] Migration path for coins held in ECDSA/Schnorr outputs.

## Step 3. Testing
- [ ] Functional tests on a private regtest/testnet before any mainnet.
