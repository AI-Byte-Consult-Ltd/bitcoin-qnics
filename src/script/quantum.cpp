// Copyright (c) 2026 AI Byte Consult Ltd
// Distributed under the MIT software license, see the accompanying
// file COPYING or http://www.opensource.org/licenses/mit-license.php.

#include <script/quantum.h>

#include <crypto/sha256.h>
#include <primitives/transaction.h>
#include <random.h>
#include <script/interpreter.h>
#include <support/cleanse.h>
#include <uint256.h>

namespace quantum {

bool DeriveKeyPair(std::span<const uint8_t, mldsa44::SEED_SIZE> seed, KeyPair& out)
{
    return mldsa44::KeyPairFromSeed(seed, out.pk, out.sk);
}

CScript OutputScript(std::span<const uint8_t, mldsa44::PUBLIC_KEY_SIZE> pk)
{
    uint256 hash;
    CSHA256().Write(pk.data(), pk.size()).Finalize(hash.begin());
    return CScript() << OP_2 << std::vector<unsigned char>(hash.begin(), hash.end());
}

uint256 Program(std::span<const uint8_t> pk)
{
    uint256 hash;
    CSHA256().Write(pk.data(), pk.size()).Finalize(hash.begin());
    return hash;
}

bool CreateSignature(const CMutableTransaction& tx, unsigned int in, const PrecomputedTransactionData& txdata,
                     const uint256& program, std::span<const uint8_t, mldsa44::SEED_SIZE> seed, uint8_t hashtype,
                     std::vector<unsigned char>& sig, std::vector<unsigned char>& pk, std::string& error)
{
    if (in >= tx.vin.size() || !txdata.m_spent_outputs_ready || txdata.m_spent_outputs.size() != tx.vin.size()) {
        error = "Spent outputs must be known for every input";
        return false;
    }
    if (hashtype & SIGHASH_FORKID) {
        error = "SIGHASH_FORKID is implied for quantum signatures and must not be set";
        return false;
    }
    KeyPair keys;
    if (!DeriveKeyPair(seed, keys)) {
        error = "Key derivation failed";
        return false;
    }
    if (Program(keys.pk) != program || txdata.m_spent_outputs[in].scriptPubKey != OutputScript(keys.pk)) {
        memory_cleanse(keys.sk.data(), keys.sk.size());
        error = "Input does not spend an output of this quantum key";
        return false;
    }
    ScriptExecutionData execdata;
    execdata.m_annex_init = true;
    execdata.m_annex_present = false;
    uint256 sighash;
    if (!SignatureHashSchnorr(sighash, execdata, tx, in, hashtype | SIGHASH_FORKID, SigVersion::QUANTUM, txdata, MissingDataBehavior::FAIL, /*forkid=*/true)) {
        memory_cleanse(keys.sk.data(), keys.sk.size());
        error = "Invalid hash type";
        return false;
    }
    std::array<uint8_t, mldsa44::RND_SIZE> rnd;
    GetStrongRandBytes(rnd);
    sig.assign(mldsa44::SIGNATURE_SIZE, 0);
    const bool ok{mldsa44::Sign(keys.sk, std::span<const uint8_t>{sighash.data(), sighash.size()},
                                rnd, std::span<uint8_t, mldsa44::SIGNATURE_SIZE>{sig.data(), mldsa44::SIGNATURE_SIZE})};
    memory_cleanse(keys.sk.data(), keys.sk.size());
    if (!ok) {
        sig.clear();
        error = "Signing failed";
        return false;
    }
    if (hashtype != SIGHASH_DEFAULT) sig.push_back(hashtype);
    pk.assign(keys.pk.begin(), keys.pk.end());
    return true;
}

bool SignInput(CMutableTransaction& tx, unsigned int in, const std::vector<CTxOut>& spent_outputs,
               std::span<const uint8_t, mldsa44::SEED_SIZE> seed, uint8_t hashtype, std::string& error)
{
    if (in >= tx.vin.size() || spent_outputs.size() != tx.vin.size()) {
        error = "Spent outputs must be known for every input";
        return false;
    }
    int version;
    std::vector<unsigned char> prog;
    if (!spent_outputs[in].scriptPubKey.IsWitnessProgram(version, prog) || version != 2 || prog.size() != 32) {
        error = "Input does not spend an output of this quantum key";
        return false;
    }
    PrecomputedTransactionData txdata;
    txdata.Init(tx, std::vector<CTxOut>{spent_outputs}, /*force=*/true);
    std::vector<unsigned char> sig, pk;
    if (!CreateSignature(tx, in, txdata, uint256{std::span<const unsigned char>{prog}}, seed, hashtype, sig, pk, error)) return false;
    tx.vin[in].scriptWitness = CScriptWitness{{std::move(sig), std::move(pk)}};
    return true;
}
} // namespace quantum
