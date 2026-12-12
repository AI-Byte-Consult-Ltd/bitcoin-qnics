// Copyright (c) 2026 AI Byte Consult Ltd
// Distributed under the MIT software license, see the accompanying
// file COPYING or http://www.opensource.org/licenses/mit-license.php.

// Bitcoin Quantum witness v2 outputs (ML-DSA-44): who can spend and who cannot.

#include <chainparams.h>
#include <consensus/params.h>
#include <crypto/mldsa44.h>
#include <key_io.h>
#include <primitives/transaction.h>
#include <script/descriptor.h>
#include <script/interpreter.h>
#include <script/quantum.h>
#include <script/script.h>
#include <script/script_error.h>
#include <script/sign.h>
#include <script/signingprovider.h>
#include <util/strencodings.h>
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

BOOST_AUTO_TEST_CASE(qr_descriptor)
{
    const auto seed{Seed(7)};
    quantum::KeyPair keys;
    BOOST_REQUIRE(quantum::DeriveKeyPair(seed, keys));
    const CScript spk{quantum::OutputScript(keys.pk)};
    const uint256 program{quantum::Program(keys.pk)};

    // qr(SEED): private descriptor, the provider gets the seed and the public key.
    FlatSigningProvider keys_out;
    std::string error;
    auto descs{Parse("qr(" + HexStr(seed) + ")", keys_out, error)};
    BOOST_REQUIRE_MESSAGE(descs.size() == 1, error);
    const auto& desc{descs[0]};
    BOOST_CHECK(desc->IsSolvable());
    BOOST_CHECK(!desc->IsRange());
    BOOST_CHECK(desc->HavePrivateKeys(keys_out));
    BOOST_CHECK_EQUAL(keys_out.quantum_seeds.count(program), 1U);
    BOOST_CHECK(keys_out.keys.empty()); // no secp256k1 key is made from the seed

    // Public string holds the ML-DSA-44 key only; private string gives back the seed.
    const std::string pub{desc->ToString()};
    BOOST_CHECK(pub.find(HexStr(keys.pk)) != std::string::npos);
    BOOST_CHECK(pub.find(HexStr(seed)) == std::string::npos);
    std::string priv;
    BOOST_CHECK(desc->ToPrivateString(keys_out, priv));
    const std::string priv_plain{"qr(" + HexStr(seed) + ")"};
    BOOST_CHECK_EQUAL(priv, priv_plain + "#" + GetDescriptorChecksum(priv_plain));
    FlatSigningProvider none;
    BOOST_CHECK(!desc->ToPrivateString(none, priv));

    std::vector<CScript> scripts;
    FlatSigningProvider expanded;
    BOOST_REQUIRE(desc->Expand(0, none, scripts, expanded));
    BOOST_REQUIRE_EQUAL(scripts.size(), 1U);
    BOOST_CHECK(scripts[0] == spk);
    BOOST_CHECK(expanded.quantum_seeds.empty()); // Expand never carries secrets
    desc->ExpandPrivate(0, keys_out, expanded);
    BOOST_CHECK_EQUAL(expanded.quantum_seeds.count(program), 1U);

    // qr(PUBKEY) parses to the same public descriptor, watch-only.
    FlatSigningProvider pub_out;
    auto watch{Parse(pub, pub_out, error, /*require_checksum=*/true)};
    BOOST_REQUIRE_MESSAGE(watch.size() == 1, error);
    BOOST_CHECK_EQUAL(watch[0]->ToString(), pub);
    BOOST_CHECK(!watch[0]->HavePrivateKeys(pub_out));

    // InferDescriptor knows the key from the provider, else it is just an address.
    BOOST_CHECK_EQUAL(InferDescriptor(spk, pub_out)->ToString(), pub);
    BOOST_CHECK(InferDescriptor(spk, none)->ToString().starts_with("addr("));

    // Bad keys
    FlatSigningProvider bad;
    BOOST_CHECK(Parse("qr(00)", bad, error).empty());
    BOOST_CHECK(Parse("qr(xyz)", bad, error).empty());
    BOOST_CHECK(Parse("sh(qr(" + HexStr(seed) + "))", bad, error).empty());
    BOOST_CHECK(Parse("wsh(qr(" + HexStr(seed) + "))", bad, error).empty());
}

BOOST_AUTO_TEST_CASE(sign_with_provider)
{
    const auto seed{Seed(9)};
    quantum::KeyPair keys;
    BOOST_REQUIRE(quantum::DeriveKeyPair(seed, keys));
    const CScript spk{quantum::OutputScript(keys.pk)};
    FlatSigningProvider provider;
    std::string error;
    auto descs{Parse("qr(" + HexStr(seed) + ")", provider, error)};
    BOOST_REQUIRE(descs.size() == 1);
    std::vector<CScript> scripts;
    BOOST_REQUIRE(descs[0]->Expand(0, provider, scripts, provider));

    CMutableTransaction tx;
    tx.vin.emplace_back(COutPoint{Txid::FromUint256(uint256::ONE), 0});
    tx.vout.emplace_back(49 * COIN, CScript() << OP_TRUE);
    std::map<COutPoint, Coin> coins;
    coins.emplace(tx.vin[0].prevout, Coin{CTxOut{50 * COIN, spk}, 1, false});

    const bool old{g_btq_forkid_signing.exchange(true)};
    std::map<int, bilingual_str> input_errors;
    // Without the seed: not signed.
    FlatSigningProvider public_only;
    public_only.quantum_pubkeys = provider.quantum_pubkeys;
    CMutableTransaction unsigned_tx{tx};
    BOOST_CHECK(!SignTransaction(unsigned_tx, &public_only, coins, {}, input_errors));
    // With the seed: witness [signature, pubkey], valid under the quantum rules.
    input_errors.clear();
    BOOST_CHECK(SignTransaction(tx, &provider, coins, {}, input_errors));
    g_btq_forkid_signing = old;
    BOOST_REQUIRE_EQUAL(tx.vin[0].scriptWitness.size(), 2U);
    BOOST_CHECK_EQUAL(tx.vin[0].scriptWitness[0].size(), mldsa44::SIGNATURE_SIZE);
    BOOST_CHECK(tx.vin[0].scriptWitness.ToVectors()[1] == std::vector<unsigned char>(keys.pk.begin(), keys.pk.end()));
    const CTransaction ctx{tx};
    PrecomputedTransactionData txdata;
    txdata.Init(ctx, {CTxOut{50 * COIN, spk}}, /*force=*/true);
    ScriptError serror;
    BOOST_CHECK(VerifyScript(ctx.vin[0].scriptSig, spk, &ctx.vin[0].scriptWitness, QUANTUM,
                             TransactionSignatureChecker(&ctx, 0, 50 * COIN, txdata, MissingDataBehavior::FAIL), &serror));
    // The same signature does not cover another amount.
    PrecomputedTransactionData other;
    other.Init(ctx, {CTxOut{51 * COIN, spk}}, /*force=*/true);
    BOOST_CHECK(!VerifyScript(ctx.vin[0].scriptSig, spk, &ctx.vin[0].scriptWitness, QUANTUM,
                              TransactionSignatureChecker(&ctx, 0, 51 * COIN, other, MissingDataBehavior::FAIL), &serror));
}

BOOST_AUTO_TEST_CASE(quantum_address_prefix)
{
    SelectParams(ChainType::MAIN);
    // His mining address: the same witness v2 program in the new and the older spelling.
    const std::string old_form{"bc1zj0wlg4sjc3x73cqhre4m0zz62uxmfpcs7ga8xe9vnl57ke8vp80sy6m6h6"};
    const std::string new_form{"bqn1zj0wlg4sjc3x73cqhre4m0zz62uxmfpcs7ga8xe9vnl57ke8vp80sx3hvte"};
    const CTxDestination a{DecodeDestination(old_form)};
    const CTxDestination b{DecodeDestination(new_form)};
    BOOST_CHECK(IsValidDestination(a));
    BOOST_CHECK(a == b);
    BOOST_CHECK_EQUAL(EncodeDestination(a), new_form);
    BOOST_CHECK(GetScriptForDestination(b) == GetScriptForDestination(a));
    // The quantum prefix is only for witness v2 with a 32-byte program.
    BOOST_CHECK(!IsValidDestination(DecodeDestination("bqn1qw508d6qejxtdg4y5r3zarvary0c5xw7khkchzy"))); // v0 program, bqn prefix
    BOOST_CHECK(!IsValidDestination(DecodeDestination("bqn1zw508d6qejxtdg4y5r3zarvaryvvklecf"))); // v2, 16 bytes
    BOOST_CHECK(!IsValidDestination(DecodeDestination("bqn1pqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqqrtv00c"))); // v1 (Taproot)
    // Other outputs keep Bitcoin's formats.
    BOOST_CHECK(EncodeDestination(DecodeDestination("bc1qw508d6qejxtdg4y5r3zarvary0c5xw7kv8f3t4")).starts_with("bc1q"));
    BOOST_CHECK(EncodeDestination(DecodeDestination("bc1zw508d6qejxtdg4y5r3zarvaryvaxxpcs")).starts_with("bc1z"));
    SelectParams(ChainType::REGTEST);
    BOOST_CHECK(EncodeDestination(a).starts_with("bqnrt1z"));
}

BOOST_AUTO_TEST_SUITE_END()
