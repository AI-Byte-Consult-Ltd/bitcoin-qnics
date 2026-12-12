// Copyright (c) 2026 AI Byte Consult Ltd
// Distributed under the MIT software license, see the accompanying
// file COPYING or http://www.opensource.org/licenses/mit-license.php.

#ifndef BITCOIN_SCRIPT_QUANTUM_H
#define BITCOIN_SCRIPT_QUANTUM_H

// Bitcoin Quantum witness v2 outputs locked to an ML-DSA-44 (FIPS 204) key.
// See doc/bitcoin-quantum.md for the rules.

#include <crypto/mldsa44.h>
#include <script/script.h>

#include <array>
#include <cstdint>
#include <span>
#include <string>
#include <vector>

struct CMutableTransaction;
struct PrecomputedTransactionData;
class CTxOut;
class uint256;

namespace quantum {

/** A quantum key is kept as its 32-byte FIPS 204 seed; the key pair is derived from it. */
struct KeyPair {
    std::array<uint8_t, mldsa44::PUBLIC_KEY_SIZE> pk;
    std::array<uint8_t, mldsa44::SECRET_KEY_SIZE> sk;
};

[[nodiscard]] bool DeriveKeyPair(std::span<const uint8_t, mldsa44::SEED_SIZE> seed, KeyPair& out);

/** OP_2 <SHA256(pk)>: the witness v2 output for this public key. */
CScript OutputScript(std::span<const uint8_t, mldsa44::PUBLIC_KEY_SIZE> pk);

/**
 * Sign input `in` of `tx`, which spends a witness v2 output of the key derived
 * from `seed`. `spent_outputs` must hold the output spent by every input.
 * `hashtype` is a BIP341 hash type without SIGHASH_FORKID (that bit is implied);
 * SIGHASH_DEFAULT writes no hash type byte. On success the input's witness is
 * set to [signature, public key].
 */
[[nodiscard]] bool SignInput(CMutableTransaction& tx, unsigned int in, const std::vector<CTxOut>& spent_outputs,
                             std::span<const uint8_t, mldsa44::SEED_SIZE> seed, uint8_t hashtype, std::string& error);

/** SHA256(pk): the 32-byte witness v2 program of this public key. */
uint256 Program(std::span<const uint8_t> pk);

/**
 * Make the ML-DSA-44 signature for input `in` of `tx`, which spends the witness v2
 * output of `program`, with the key derived from `seed`. `txdata` must be
 * initialised with the outputs spent by every input. `hashtype` as for SignInput.
 * On success `sig` holds the witness signature element and `pk` the public key.
 */
[[nodiscard]] bool CreateSignature(const CMutableTransaction& tx, unsigned int in, const PrecomputedTransactionData& txdata,
                                   const uint256& program, std::span<const uint8_t, mldsa44::SEED_SIZE> seed, uint8_t hashtype,
                                   std::vector<unsigned char>& sig, std::vector<unsigned char>& pk, std::string& error);

} // namespace quantum

#endif // BITCOIN_SCRIPT_QUANTUM_H
