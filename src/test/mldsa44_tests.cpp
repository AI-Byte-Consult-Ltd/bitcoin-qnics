// Copyright (c) 2026 AI Byte Consult Ltd
// Distributed under the MIT software license, see the accompanying
// file COPYING or http://www.opensource.org/licenses/mit-license.php.

// ML-DSA-44 (FIPS 204) wrapper checked against NIST ACVP vectors.

#include <crypto/mldsa44.h>
#include <test/data/mldsa44_acvp.json.h>
#include <test/util/setup_common.h>
#include <univalue.h>
#include <util/strencodings.h>

#include <boost/test/unit_test.hpp>

#include <array>
#include <vector>

BOOST_FIXTURE_TEST_SUITE(mldsa44_tests, BasicTestingSetup)

namespace {
template <size_t N>
std::array<uint8_t, N> Fixed(const std::string& hex)
{
    const auto bytes{ParseHex(hex)};
    BOOST_REQUIRE_EQUAL(bytes.size(), N);
    std::array<uint8_t, N> out;
    std::copy(bytes.begin(), bytes.end(), out.begin());
    return out;
}
UniValue ReadVectors()
{
    UniValue v;
    BOOST_REQUIRE(v.read(json_tests::mldsa44_acvp) && v.isObject());
    return v;
}
} // namespace

BOOST_AUTO_TEST_CASE(acvp_keygen)
{
    const UniValue tests{ReadVectors()};
    const UniValue& keygen{tests.find_value("keygen")};
    BOOST_REQUIRE(keygen.size() > 0);
    for (const auto& t : keygen.getValues()) {
        const auto seed{Fixed<mldsa44::SEED_SIZE>(t[0].get_str())};
        std::array<uint8_t, mldsa44::PUBLIC_KEY_SIZE> pk;
        std::array<uint8_t, mldsa44::SECRET_KEY_SIZE> sk;
        BOOST_REQUIRE(mldsa44::KeyPairFromSeed(seed, pk, sk));
        BOOST_CHECK_EQUAL(HexStr(pk), ToLower(t[1].get_str()));
        BOOST_CHECK_EQUAL(HexStr(sk), ToLower(t[2].get_str()));
    }
}

BOOST_AUTO_TEST_CASE(acvp_siggen)
{
    const UniValue tests{ReadVectors()};
    const UniValue& siggen{tests.find_value("siggen")};
    BOOST_REQUIRE(siggen.size() > 0);
    for (const auto& t : siggen.getValues()) {
        const auto sk{Fixed<mldsa44::SECRET_KEY_SIZE>(t[0].get_str())};
        const auto msg{ParseHex(t[1].get_str())};
        const auto ctx{ParseHex(t[2].get_str())};
        const auto rnd{Fixed<mldsa44::RND_SIZE>(t[3].get_str())};
        std::array<uint8_t, mldsa44::SIGNATURE_SIZE> sig;
        BOOST_REQUIRE(mldsa44::SignWithContext(sk, msg, ctx, rnd, sig));
        BOOST_CHECK_EQUAL(HexStr(sig), ToLower(t[4].get_str()));
    }
}

BOOST_AUTO_TEST_CASE(acvp_sigver)
{
    const UniValue tests{ReadVectors()};
    const UniValue& sigver{tests.find_value("sigver")};
    BOOST_REQUIRE(sigver.size() > 0);
    int passed{0}, failed{0};
    for (const auto& t : sigver.getValues()) {
        const auto pk{Fixed<mldsa44::PUBLIC_KEY_SIZE>(t[0].get_str())};
        const auto msg{ParseHex(t[1].get_str())};
        const auto ctx{ParseHex(t[2].get_str())};
        const auto sig_bytes{ParseHex(t[3].get_str())};
        const bool expected{t[4].get_bool()};
        bool ok{false};
        if (sig_bytes.size() == mldsa44::SIGNATURE_SIZE) {
            std::array<uint8_t, mldsa44::SIGNATURE_SIZE> sig;
            std::copy(sig_bytes.begin(), sig_bytes.end(), sig.begin());
            ok = mldsa44::VerifyWithContext(pk, msg, ctx, sig);
        }
        BOOST_CHECK_EQUAL(ok, expected);
        (expected ? passed : failed)++;
    }
    BOOST_CHECK(passed > 0 && failed > 0);
}

BOOST_AUTO_TEST_CASE(sign_verify_roundtrip)
{
    std::array<uint8_t, mldsa44::SEED_SIZE> seed{};
    seed[0] = 1;
    std::array<uint8_t, mldsa44::PUBLIC_KEY_SIZE> pk;
    std::array<uint8_t, mldsa44::SECRET_KEY_SIZE> sk;
    BOOST_REQUIRE(mldsa44::KeyPairFromSeed(seed, pk, sk));
    const std::vector<uint8_t> msg(32, 0xab);
    std::array<uint8_t, mldsa44::RND_SIZE> rnd{};
    std::array<uint8_t, mldsa44::SIGNATURE_SIZE> sig;
    BOOST_REQUIRE(mldsa44::Sign(sk, msg, rnd, sig));
    BOOST_CHECK(mldsa44::Verify(pk, msg, sig));
    // Wrong message, wrong context, tampered signature: all rejected.
    std::vector<uint8_t> other{msg};
    other[0] ^= 1;
    BOOST_CHECK(!mldsa44::Verify(pk, other, sig));
    const std::vector<uint8_t> empty_ctx;
    BOOST_CHECK(!mldsa44::VerifyWithContext(pk, msg, empty_ctx, sig));
    auto bad{sig};
    bad[100] ^= 1;
    BOOST_CHECK(!mldsa44::Verify(pk, msg, bad));
}

BOOST_AUTO_TEST_SUITE_END()
