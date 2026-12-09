// Copyright (c) 2026 AI Byte Consult Ltd
// Distributed under the MIT software license, see the accompanying
// file COPYING or http://www.opensource.org/licenses/mit-license.php.

#include <crypto/mldsa44.h>

#include <array>
#include <string_view>

#define MLD_CONFIG_FILE "btq_mldsa_config.h"
#include <mldsa_native.h>

static_assert(mldsa44::PUBLIC_KEY_SIZE == MLDSA44_PUBLICKEYBYTES);
static_assert(mldsa44::SECRET_KEY_SIZE == MLDSA44_SECRETKEYBYTES);
static_assert(mldsa44::SIGNATURE_SIZE == MLDSA44_BYTES);
static_assert(mldsa44::SEED_SIZE == MLDSA_SEEDBYTES);
static_assert(mldsa44::RND_SIZE == MLDSA_RNDBYTES);
static_assert(MLD_CONFIG_PARAMETER_SET == 44);
static_assert(mldsa44::CONTEXT.size() <= 255);

namespace mldsa44 {

bool KeyPairFromSeed(std::span<const uint8_t, SEED_SIZE> seed, std::span<uint8_t, PUBLIC_KEY_SIZE> pk, std::span<uint8_t, SECRET_KEY_SIZE> sk)
{
    return btq_mldsa_keypair_internal(pk.data(), sk.data(), seed.data()) == 0;
}

bool SignWithContext(std::span<const uint8_t, SECRET_KEY_SIZE> sk, std::span<const uint8_t> msg, std::span<const uint8_t> ctx,
                     std::span<const uint8_t, RND_SIZE> rnd, std::span<uint8_t, SIGNATURE_SIZE> sig)
{
    if (ctx.size() > 255) return false;
    // Pure ML-DSA message prefix M' = 0x00 || len(ctx) || ctx (FIPS 204, Algorithm 2).
    std::array<uint8_t, 2 + 255> pre{};
    pre[0] = 0x00;
    pre[1] = static_cast<uint8_t>(ctx.size());
    for (size_t i = 0; i < ctx.size(); ++i) pre[2 + i] = ctx[i];
    return btq_mldsa_signature_internal(sig.data(), msg.data(), msg.size(), pre.data(), 2 + ctx.size(), rnd.data(), sk.data(), /*externalmu=*/0) == 0;
}

bool VerifyWithContext(std::span<const uint8_t, PUBLIC_KEY_SIZE> pk, std::span<const uint8_t> msg, std::span<const uint8_t> ctx,
                       std::span<const uint8_t, SIGNATURE_SIZE> sig)
{
    if (ctx.size() > 255) return false;
    return btq_mldsa_verify(sig.data(), msg.data(), msg.size(), ctx.data(), ctx.size(), pk.data()) == 0;
}

static std::span<const uint8_t> ContextBytes()
{
    return {reinterpret_cast<const uint8_t*>(CONTEXT.data()), CONTEXT.size()};
}

bool Sign(std::span<const uint8_t, SECRET_KEY_SIZE> sk, std::span<const uint8_t> msg, std::span<const uint8_t, RND_SIZE> rnd, std::span<uint8_t, SIGNATURE_SIZE> sig)
{
    return SignWithContext(sk, msg, ContextBytes(), rnd, sig);
}

bool Verify(std::span<const uint8_t, PUBLIC_KEY_SIZE> pk, std::span<const uint8_t> msg, std::span<const uint8_t, SIGNATURE_SIZE> sig)
{
    return VerifyWithContext(pk, msg, ContextBytes(), sig);
}

} // namespace mldsa44
