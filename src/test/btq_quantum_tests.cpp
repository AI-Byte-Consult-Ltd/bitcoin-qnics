// Copyright (c) 2026 AI Byte Consult Ltd
// Distributed under the MIT software license, see the accompanying
// file COPYING or http://www.opensource.org/licenses/mit-license.php.

// Bitcoin Quantum witness v2 outputs (ML-DSA-44): who can spend and who cannot.

#include <chainparams.h>
#include <consensus/params.h>
#include <crypto/mldsa44.h>
#include <primitives/transaction.h>
#include <script/interpreter.h>
#include <script/quantum.h>
#include <script/script.h>
#include <script/script_error.h>
#include <test/util/setup_common.h>
#include <util/chaintype.h>
#include <validation.h>

#include <boost/test/unit_test.hpp>

#include <array>
#include <vector>

BOOST_FIXTURE_TEST_SUITE(btq_quantum_tests, BasicTestingSetup)

namespace {
const script_verify_flags BASE{SCRIPT_VERIFY_P2SH | SCRIPT_VERIFY_WITNESS | SCRIPT_VERIFY_TAPROOT | SCRIPT_ENABLE_FORKID};
const script_verify_flags QUANTUM{BASE | SCRIPT_VERIFY_QUANTUM};

std::array<uint8_t, mldsa44::SEED_SIZE> Seed(uint8_t b)
{
    std::array<uint8_t, mldsa44::SEED_SIZE> s;
    s.fill(b);
    return s;
}

struct Spend {
    quantum::KeyPair keys;
    std::vector<CTxOut> spent;
    CMutableTransaction tx;

    explicit Spend(uint8_t seed_byte, CAmount amount = 50000)
    {
        BOOST_REQUIRE(quantum::DeriveKeyPair(Seed(seed_byte), keys));
        spent = {CTxOut{amount, quantum::OutputScript(keys.pk)}};
        tx.version = 2;
        tx.vin.emplace_back(COutPoint{Txid::FromUint256(uint256::ONE), 0});
        tx.vout.emplace_back(amount - 1000, CScript() << OP_TRUE);
    }

    bool Verify(script_verify_flags flags, ScriptError* err = nullptr) const
    {
        PrecomputedTransactionData txdata;
        txdata.Init(tx, std::vector<CTxOut>{spent}, /*force=*/true);
        return VerifyScript(tx.vin[0].scriptSig, spent[0].scriptPubKey, &tx.vin[0].scriptWitness, flags,
                            MutableTransactionSignatureChecker(&tx, 0, spent[0].nValue, txdata, MissingDataBehavior::FAIL), err);
    }
};
template <typename F>
void EditWitness(CMutableTransaction& tx, F f)
{
    auto stack{tx.vin[0].scriptWitness.ToVectors()};
    f(stack);
    tx.vin[0].scriptWitness = CScriptWitness{stack};
}
} // namespace

BOOST_AUTO_TEST_CASE(output_script)
{
    Spend s{1};
    const CScript& spk{s.spent[0].scriptPubKey};
    int version;
    std::vector<unsigned char> program;
    BOOST_CHECK(spk.IsWitnessProgram(version, program));
    BOOST_CHECK_EQUAL(version, 2);
    BOOST_CHECK_EQUAL(program.size(), WITNESS_V2_QUANTUM_SIZE);
}

BOOST_AUTO_TEST_CASE(valid_spend)
{
    for (const uint8_t hashtype : {uint8_t{SIGHASH_DEFAULT}, uint8_t{SIGHASH_ALL}, uint8_t{SIGHASH_SINGLE | SIGHASH_ANYONECANPAY}}) {
        Spend s{2};
        std::string error;
        BOOST_REQUIRE_MESSAGE(quantum::SignInput(s.tx, 0, s.spent, Seed(2), hashtype, error), error);
        const auto stack{s.tx.vin[0].scriptWitness.ToVectors()};
        BOOST_REQUIRE_EQUAL(stack.size(), 2U);
        BOOST_CHECK_EQUAL(stack[0].size(), mldsa44::SIGNATURE_SIZE + (hashtype == SIGHASH_DEFAULT ? 0 : 1));
        BOOST_CHECK_EQUAL(stack[1].size(), mldsa44::PUBLIC_KEY_SIZE);
        ScriptError err;
        BOOST_CHECK_MESSAGE(s.Verify(QUANTUM, &err), ScriptErrorString(err));
    }
}

BOOST_AUTO_TEST_CASE(refusals)
{
    Spend good{3};
    std::string error;
    BOOST_REQUIRE(quantum::SignInput(good.tx, 0, good.spent, Seed(3), SIGHASH_ALL, error));
    ScriptError err;

    // Another key's signature and public key: the output commits to SHA256(pk).
    {
        Spend s{3};
        Spend other{4};
        BOOST_REQUIRE(quantum::SignInput(other.tx, 0, other.spent, Seed(4), SIGHASH_ALL, error));
        s.tx.vin[0].scriptWitness = other.tx.vin[0].scriptWitness;
        BOOST_CHECK(!s.Verify(QUANTUM, &err));
        BOOST_CHECK_EQUAL(err, SCRIPT_ERR_WITNESS_PROGRAM_MISMATCH);
    }
    // The wallet refuses to sign an output of another key.
    {
        Spend s{3};
        BOOST_CHECK(!quantum::SignInput(s.tx, 0, s.spent, Seed(5), SIGHASH_ALL, error));
    }
    // A changed output after signing: the signature covers the outputs.
    {
        Spend s{good};
        s.tx.vout[0].nValue -= 1;
        BOOST_CHECK(!s.Verify(QUANTUM, &err));
        BOOST_CHECK_EQUAL(err, SCRIPT_ERR_QUANTUM_SIG);
    }
    // A changed spent amount: the signature covers all spent amounts.
    {
        Spend s{good};
        s.spent[0].nValue += 1;
        BOOST_CHECK(!s.Verify(QUANTUM, &err));
        BOOST_CHECK_EQUAL(err, SCRIPT_ERR_QUANTUM_SIG);
    }
    // One flipped bit in the signature.
    {
        Spend s{good};
        EditWitness(s.tx, [](auto& st) { st[0][100] ^= 1; });
        BOOST_CHECK(!s.Verify(QUANTUM, &err));
        BOOST_CHECK_EQUAL(err, SCRIPT_ERR_QUANTUM_SIG);
    }
    // Hash type byte rewritten (ALL -> NONE): the hash type is signed.
    {
        Spend s{good};
        EditWitness(s.tx, [](auto& st) { st[0].back() = SIGHASH_NONE; });
        BOOST_CHECK(!s.Verify(QUANTUM, &err));
        BOOST_CHECK_EQUAL(err, SCRIPT_ERR_QUANTUM_SIG);
    }
    // An explicit SIGHASH_FORKID or 0x00 byte is a second encoding: refused.
    for (const uint8_t bad : {uint8_t{SIGHASH_ALL | SIGHASH_FORKID}, uint8_t{SIGHASH_DEFAULT}}) {
        Spend s{good};
        EditWitness(s.tx, [bad](auto& st) { st[0].back() = bad; });
        BOOST_CHECK(!s.Verify(QUANTUM, &err));
        BOOST_CHECK_EQUAL(err, SCRIPT_ERR_QUANTUM_SIG_HASHTYPE);
    }
    // Truncated signature, missing public key, extra witness item.
    {
        Spend s{good};
        EditWitness(s.tx, [](auto& st) { st[0].resize(64); });
        BOOST_CHECK(!s.Verify(QUANTUM, &err));
        BOOST_CHECK_EQUAL(err, SCRIPT_ERR_QUANTUM_SIG_SIZE);
    }
    {
        Spend s{good};
        EditWitness(s.tx, [](auto& st) { st.pop_back(); });
        BOOST_CHECK(!s.Verify(QUANTUM, &err));
        BOOST_CHECK_EQUAL(err, SCRIPT_ERR_WITNESS_PROGRAM_MISMATCH);
    }
    {
        Spend s{good};
        EditWitness(s.tx, [](auto& st) { st.emplace_back(); });
        BOOST_CHECK(!s.Verify(QUANTUM, &err));
        BOOST_CHECK_EQUAL(err, SCRIPT_ERR_WITNESS_PROGRAM_MISMATCH);
    }
    // Empty witness: no longer anyone-can-spend once the rule is active.
    {
        Spend s{3};
        BOOST_CHECK(!s.Verify(QUANTUM, &err));
        // Before activation the output follows the old rule for unknown witness versions.
        BOOST_CHECK(s.Verify(BASE, &err));
        BOOST_CHECK(!s.Verify(BASE | SCRIPT_VERIFY_DISCOURAGE_UPGRADABLE_WITNESS_PROGRAM, &err));
    }
    // A Bitcoin-style signature (the ML-DSA hash without the Bitcoin Quantum
    // fork id) is a different message and does not verify. Simulated by
    // signing a different transaction version.
    {
        Spend s{good};
        s.tx.version = 1;
        BOOST_CHECK(!s.Verify(QUANTUM, &err));
    }
    BOOST_CHECK(good.Verify(QUANTUM, &err));
}

BOOST_AUTO_TEST_CASE(activation_height)
{
    const auto main{CreateChainParams(*m_node.args, ChainType::MAIN)};
    const Consensus::Params& p{main->GetConsensus()};
    BOOST_CHECK_EQUAL(p.BTQQuantumHeight, 979500);
    BOOST_CHECK(!(BTQScriptFlags(p, 979499) & SCRIPT_VERIFY_QUANTUM));
    BOOST_CHECK(BTQScriptFlags(p, 979500) & SCRIPT_VERIFY_QUANTUM);

    // Quantum rules never activate before the fork, even if set lower.
    Consensus::Params q{p};
    q.BTQQuantumHeight = 100;
    BOOST_CHECK(!(BTQScriptFlags(q, 200) & SCRIPT_VERIFY_QUANTUM));
    // And can be moved past the fork on its own.
    q.BTQQuantumHeight = 990000;
    BOOST_CHECK(BTQScriptFlags(q, 979500) & SCRIPT_ENABLE_FORKID);
    BOOST_CHECK(!(BTQScriptFlags(q, 979500) & SCRIPT_VERIFY_QUANTUM));
    BOOST_CHECK(BTQScriptFlags(q, 990000) & SCRIPT_VERIFY_QUANTUM);

    const auto test{CreateChainParams(*m_node.args, ChainType::TESTNET4)};
    BOOST_CHECK(!(BTQScriptFlags(test->GetConsensus(), 1'000'000) & SCRIPT_VERIFY_QUANTUM));
}

BOOST_AUTO_TEST_SUITE_END()
