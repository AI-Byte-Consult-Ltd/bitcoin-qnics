// Copyright (c) 2026 AI Byte Consult Ltd
// Distributed under the MIT software license, see the accompanying
// file COPYING or http://www.opensource.org/licenses/mit-license.php.

// Bitcoin Quantum hard fork: difficulty reset/adjustment and replay protection.

#include <arith_uint256.h>
#include <chain.h>
#include <chainparams.h>
#include <key.h>
#include <pow.h>
#include <primitives/transaction.h>
#include <script/interpreter.h>
#include <script/script.h>
#include <script/sign.h>
#include <script/signingprovider.h>
#include <test/util/setup_common.h>
#include <util/chaintype.h>

#include <boost/test/unit_test.hpp>

#include <vector>

BOOST_FIXTURE_TEST_SUITE(btq_fork_tests, BasicTestingSetup)

namespace {
//! Chain of `count` blocks spaced `spacing` seconds apart, all with `bits`.
std::vector<CBlockIndex> MakeChain(int count, int64_t spacing, uint32_t bits)
{
    std::vector<CBlockIndex> blocks(count);
    for (int i = 0; i < count; ++i) {
        blocks[i].pprev = i ? &blocks[i - 1] : nullptr;
        blocks[i].nHeight = i;
        blocks[i].nTime = 1700000000 + i * spacing;
        blocks[i].nBits = bits;
    }
    return blocks;
}
} // namespace

BOOST_AUTO_TEST_CASE(mainnet_fork_height)
{
    const auto params = CreateChainParams(*m_node.args, ChainType::MAIN);
    BOOST_CHECK_EQUAL(params->GetConsensus().BTQForkHeight, 981500);
    BOOST_CHECK(!params->GetConsensus().BTQForkActive(981499));
    BOOST_CHECK(params->GetConsensus().BTQForkActive(981500));
    // Test networks are not forked.
    for (const auto chain : {ChainType::TESTNET, ChainType::TESTNET4, ChainType::SIGNET, ChainType::REGTEST}) {
        BOOST_CHECK(!CreateChainParams(*m_node.args, chain)->GetConsensus().BTQForkActive(1'000'000'000));
    }
}

BOOST_AUTO_TEST_CASE(difficulty_reset_and_adjustment)
{
    auto consensus = CreateChainParams(*m_node.args, ChainType::MAIN)->GetConsensus();
    consensus.BTQForkHeight = 2016 * 3 + 5; // not a 2016-block retarget boundary
    const uint32_t btc_bits{0x17027ef1}; // a realistic recent Bitcoin difficulty
    const uint32_t pow_limit_bits{UintToArith256(consensus.powLimit).GetCompact()};

    // Fork block: difficulty resets to the minimum and is not a Bitcoin-valid transition.
    auto blocks = MakeChain(consensus.BTQForkHeight, consensus.nPowTargetSpacing, btc_bits);
    BOOST_CHECK_EQUAL(GetNextWorkRequired(&blocks.back(), nullptr, consensus), pow_limit_bits);
    BOOST_CHECK(PermittedDifficultyTransition(consensus, consensus.BTQForkHeight, btc_bits, pow_limit_bits));
    consensus.BTQForkHeight = std::numeric_limits<int>::max();
    BOOST_CHECK_EQUAL(GetNextWorkRequired(&blocks.back(), nullptr, consensus), btc_bits);
    consensus.BTQForkHeight = 2016 * 3 + 5; // not a 2016-block retarget boundary

    const int fork{consensus.BTQForkHeight};
    const uint32_t start_bits{0x1c00ffff}; // some post-fork difficulty
    arith_uint256 start_target;
    start_target.SetCompact(start_bits);

    // On-target spacing keeps the difficulty.
    blocks = MakeChain(fork + 200, consensus.nPowTargetSpacing, start_bits);
    arith_uint256 next;
    next.SetCompact(GetNextWorkRequired(&blocks.back(), nullptr, consensus));
    BOOST_CHECK(next == start_target || (next > start_target ? next - start_target : start_target - next) < start_target / 1000);

    // Blocks twice as fast: target halves (difficulty doubles), clamped at 1/2.
    blocks = MakeChain(fork + 200, consensus.nPowTargetSpacing / 4, start_bits);
    next.SetCompact(GetNextWorkRequired(&blocks.back(), nullptr, consensus));
    BOOST_CHECK(next < start_target);
    BOOST_CHECK(next >= start_target / 2 - start_target / 1000);

    // Slow blocks: target grows, clamped at 2x and never above the pow limit.
    blocks = MakeChain(fork + 200, consensus.nPowTargetSpacing * 10, start_bits);
    next.SetCompact(GetNextWorkRequired(&blocks.back(), nullptr, consensus));
    BOOST_CHECK(next > start_target);
    BOOST_CHECK(next <= start_target * 2);
    blocks = MakeChain(fork + 200, consensus.nPowTargetSpacing * 10, pow_limit_bits);
    BOOST_CHECK_EQUAL(GetNextWorkRequired(&blocks.back(), nullptr, consensus), pow_limit_bits);

    // Right after the fork the window only covers post-fork blocks.
    blocks = MakeChain(fork + 1, consensus.nPowTargetSpacing / 4, pow_limit_bits);
    blocks.back().nBits = pow_limit_bits;
    next.SetCompact(GetNextWorkRequired(&blocks.back(), nullptr, consensus));
    BOOST_CHECK(next < UintToArith256(consensus.powLimit));
}

namespace {
struct SpendFixture {
    CKey key{GenerateRandomKey()};
    CScript spk;
    CMutableTransaction credit, spend;
    CAmount amount{50000};

    explicit SpendFixture(bool witness)
    {
        spk = witness ? GetScriptForDestination(WitnessV0KeyHash(key.GetPubKey())) : GetScriptForDestination(PKHash(key.GetPubKey()));
        credit.vout.emplace_back(amount, spk);
        spend.vin.emplace_back(COutPoint{credit.GetHash(), 0});
        spend.vout.emplace_back(amount - 1000, CScript() << OP_TRUE);
    }

    bool Sign()
    {
        FillableSigningProvider keystore;
        keystore.AddKey(key);
        SignatureData sigdata;
        PrecomputedTransactionData txdata;
        txdata.Init(spend, {credit.vout[0]}, /*force=*/true);
        const bool ok{ProduceSignature(keystore, MutableTransactionSignatureCreator(spend, 0, amount, &txdata, {.sighash_type = SIGHASH_ALL}), spk, sigdata)};
        UpdateInput(spend.vin[0], sigdata);
        return ok;
    }

    bool Verify(script_verify_flags flags) const
    {
        PrecomputedTransactionData txdata;
        txdata.Init(spend, {credit.vout[0]}, /*force=*/true);
        return VerifyScript(spend.vin[0].scriptSig, spk, &spend.vin[0].scriptWitness, flags,
                            MutableTransactionSignatureChecker(&spend, 0, amount, txdata, MissingDataBehavior::FAIL));
    }
};
} // namespace

BOOST_AUTO_TEST_CASE(replay_protection)
{
    const script_verify_flags base{SCRIPT_VERIFY_P2SH | SCRIPT_VERIFY_WITNESS | SCRIPT_VERIFY_STRICTENC};
    for (const bool witness : {false, true}) {
        // Bitcoin signature: valid without the fork flag, invalid with it.
        g_btq_forkid_signing = false;
        SpendFixture btc{witness};
        BOOST_CHECK(btc.Sign());
        BOOST_CHECK(btc.Verify(base));
        BOOST_CHECK(!btc.Verify(base | SCRIPT_ENABLE_FORKID));

        // Bitcoin Quantum signature: carries SIGHASH_FORKID, valid only with the fork flag.
        g_btq_forkid_signing = true;
        SpendFixture btq{witness};
        BOOST_CHECK(btq.Sign());
        const CTxIn& in{btq.spend.vin[0]};
        const std::vector<unsigned char> sig{witness ? std::vector<unsigned char>(in.scriptWitness.front().begin(), in.scriptWitness.front().end()) :
                                                       std::vector<unsigned char>(in.scriptSig.begin() + 1, in.scriptSig.begin() + 1 + in.scriptSig[0])};
        BOOST_CHECK_EQUAL(sig.back(), SIGHASH_ALL | SIGHASH_FORKID);
        BOOST_CHECK(btq.Verify(base | SCRIPT_ENABLE_FORKID));
        BOOST_CHECK(!btq.Verify(base));
        // Without STRICTENC (pure consensus) it still fails on Bitcoin: the hash differs.
        BOOST_CHECK(!btq.Verify(SCRIPT_VERIFY_P2SH | SCRIPT_VERIFY_WITNESS));
        g_btq_forkid_signing = false;
    }
}

BOOST_AUTO_TEST_SUITE_END()
