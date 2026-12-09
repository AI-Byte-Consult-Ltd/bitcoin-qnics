// Copyright (c) 2026 AI Byte Consult Ltd
// Distributed under the MIT software license, see the accompanying
// file COPYING or http://www.opensource.org/licenses/mit-license.php.

#ifndef BITCOIN_CRYPTO_MLDSA44_H
#define BITCOIN_CRYPTO_MLDSA44_H

#include <cstddef>
#include <cstdint>
#include <span>
#include <string_view>

/** Bitcoin Quantum post-quantum signatures: thin wrapper around the vendored
 *  mldsa-native implementation of ML-DSA-44 (NIST FIPS 204, pure ML-DSA).
 *  No cryptography is implemented here; see src/crypto/mldsa/README.md. */
namespace mldsa44 {

static constexpr size_t SEED_SIZE{32};
static constexpr size_t RND_SIZE{32};
static constexpr size_t PUBLIC_KEY_SIZE{1312};
static constexpr size_t SECRET_KEY_SIZE{2560};
static constexpr size_t SIGNATURE_SIZE{2420};

/** FIPS 204 context string binding every Bitcoin Quantum signature to this use. */
static constexpr std::string_view CONTEXT{"BitcoinQuantum/tx/v1"};

/** ML-DSA.KeyGen_internal from a 32-byte seed. Deterministic. */
[[nodiscard]] bool KeyPairFromSeed(std::span<const uint8_t, SEED_SIZE> seed,
                                   std::span<uint8_t, PUBLIC_KEY_SIZE> pk,
                                   std::span<uint8_t, SECRET_KEY_SIZE> sk);

/** ML-DSA.Sign (hedged when rnd is random, deterministic when rnd is all zero) of msg with CONTEXT. */
[[nodiscard]] bool Sign(std::span<const uint8_t, SECRET_KEY_SIZE> sk,
                        std::span<const uint8_t> msg,
                        std::span<const uint8_t, RND_SIZE> rnd,
                        std::span<uint8_t, SIGNATURE_SIZE> sig);

/** ML-DSA.Verify of msg with CONTEXT. */
[[nodiscard]] bool Verify(std::span<const uint8_t, PUBLIC_KEY_SIZE> pk,
                          std::span<const uint8_t> msg,
                          std::span<const uint8_t, SIGNATURE_SIZE> sig);

/** Same as Sign/Verify with an explicit FIPS 204 context string (at most 255 bytes). For tests against NIST vectors. */
[[nodiscard]] bool SignWithContext(std::span<const uint8_t, SECRET_KEY_SIZE> sk, std::span<const uint8_t> msg, std::span<const uint8_t> ctx,
                                   std::span<const uint8_t, RND_SIZE> rnd, std::span<uint8_t, SIGNATURE_SIZE> sig);
[[nodiscard]] bool VerifyWithContext(std::span<const uint8_t, PUBLIC_KEY_SIZE> pk, std::span<const uint8_t> msg, std::span<const uint8_t> ctx,
                                     std::span<const uint8_t, SIGNATURE_SIZE> sig);

} // namespace mldsa44

#endif // BITCOIN_CRYPTO_MLDSA44_H
