// Copyright (c) 2026 AI Byte Consult Ltd
// Distributed under the MIT software license, see the accompanying
// file COPYING or http://www.opensource.org/licenses/mit-license.php.

// Bitcoin Quantum: RPCs for witness v2 outputs locked to ML-DSA-44 keys.

#include <rpc/register.h> // IWYU pragma: associated

#include <addresstype.h>
#include <coins.h>
#include <core_io.h>
#include <crypto/mldsa44.h>
#include <key_io.h>
#include <node/coin.h>
#include <node/context.h>
#include <policy/policy.h>
#include <primitives/transaction.h>
#include <random.h>
#include <rpc/protocol.h>
#include <rpc/rawtransaction_util.h>
#include <rpc/request.h>
#include <rpc/server.h>
#include <rpc/server_util.h>
#include <rpc/util.h>
#include <script/interpreter.h>
#include <script/quantum.h>
#include <script/script.h>
#include <script/script_error.h>
#include <support/cleanse.h>
#include <univalue.h>
#include <util/strencodings.h>
#include <util/translation.h>

#include <array>
#include <map>
#include <string>
#include <vector>

namespace {
std::array<uint8_t, mldsa44::SEED_SIZE> ParseSeed(const UniValue& v)
{
    std::vector<unsigned char> bytes{ParseHexV(v, "seed")};
    if (bytes.size() != mldsa44::SEED_SIZE) {
        memory_cleanse(bytes.data(), bytes.size());
        throw JSONRPCError(RPC_INVALID_ADDRESS_OR_KEY, strprintf("Quantum key seed must be %d bytes (hex)", mldsa44::SEED_SIZE));
    }
    std::array<uint8_t, mldsa44::SEED_SIZE> seed;
    std::copy(bytes.begin(), bytes.end(), seed.begin());
    memory_cleanse(bytes.data(), bytes.size());
    return seed;
}
} // namespace

static RPCMethod createquantumkey()
{
    return RPCMethod{
        "createquantumkey",
        "Create a post-quantum ML-DSA-44 (FIPS 204) key and its Bitcoin Quantum witness v2 address.\n"
        "The key is not stored anywhere: keep the returned seed, it is the private key.\n"
        "With a seed given, derive the same key and address again.\n"
        "Witness v2 outputs are protected by ML-DSA-44 only from the Bitcoin Quantum activation height.\n",
        {
            {"seed", RPCArg::Type::STR_HEX, RPCArg::Optional::OMITTED, "32-byte hex seed of an existing key"},
        },
        RPCResult{
            RPCResult::Type::OBJ, "", "",
            {
                {RPCResult::Type::STR_HEX, "seed", "The private key seed (secret)"},
                {RPCResult::Type::STR_HEX, "pubkey", "The ML-DSA-44 public key (1312 bytes)"},
                {RPCResult::Type::STR, "address", "The witness v2 address"},
                {RPCResult::Type::STR_HEX, "scriptPubKey", "The output script: OP_2 SHA256(pubkey)"},
            }},
        RPCExamples{HelpExampleCli("createquantumkey", "") + HelpExampleRpc("createquantumkey", "")},
        [](const RPCMethod& self, const JSONRPCRequest& request) -> UniValue {
            std::array<uint8_t, mldsa44::SEED_SIZE> seed;
            if (request.params[0].isNull()) {
                GetStrongRandBytes(seed);
            } else {
                seed = ParseSeed(request.params[0]);
            }
            quantum::KeyPair keys;
            if (!quantum::DeriveKeyPair(seed, keys)) {
                memory_cleanse(seed.data(), seed.size());
                throw JSONRPCError(RPC_INTERNAL_ERROR, "Key derivation failed");
            }
            memory_cleanse(keys.sk.data(), keys.sk.size());
            const CScript spk{quantum::OutputScript(keys.pk)};
            CTxDestination dest;
            if (!ExtractDestination(spk, dest)) throw JSONRPCError(RPC_INTERNAL_ERROR, "Cannot encode address");

            UniValue result(UniValue::VOBJ);
            result.pushKV("seed", HexStr(seed));
            result.pushKV("pubkey", HexStr(keys.pk));
            result.pushKV("address", EncodeDestination(dest));
            result.pushKV("scriptPubKey", HexStr(spk));
            memory_cleanse(seed.data(), seed.size());
            return result;
        },
    };
}

static RPCMethod signrawtransactionwithquantumkey()
{
    return RPCMethod{
        "signrawtransactionwithquantumkey",
        "Sign the inputs of a raw transaction that spend Bitcoin Quantum witness v2 (ML-DSA-44) outputs.\n"
        "The outputs spent by ALL inputs must be known (in the UTXO set, the mempool or prevtxs),\n"
        "because the signature commits to every spent amount and script.\n"
        "Other inputs are left as they are; sign them with signrawtransactionwithkey or a wallet.\n",
        {
            {"hexstring", RPCArg::Type::STR, RPCArg::Optional::NO, "The transaction hex string"},
            {"seeds", RPCArg::Type::ARR, RPCArg::Optional::NO, "Quantum key seeds (from createquantumkey)",
                {
                    {"seed", RPCArg::Type::STR_HEX, RPCArg::Optional::OMITTED, "32-byte hex seed"},
                }},
            {"prevtxs", RPCArg::Type::ARR, RPCArg::Optional::OMITTED, "Previous outputs not yet in the chain",
                {
                    {"", RPCArg::Type::OBJ, RPCArg::Optional::OMITTED, "",
                        {
                            {"txid", RPCArg::Type::STR_HEX, RPCArg::Optional::NO, "The transaction id"},
                            {"vout", RPCArg::Type::NUM, RPCArg::Optional::NO, "The output number"},
                            {"scriptPubKey", RPCArg::Type::STR_HEX, RPCArg::Optional::NO, "output script"},
                            {"amount", RPCArg::Type::AMOUNT, RPCArg::Optional::NO, "the amount spent"},
                        }},
                }},
            {"sighashtype", RPCArg::Type::STR, RPCArg::Default{"DEFAULT"}, "DEFAULT, ALL, NONE, SINGLE, ALL|ANYONECANPAY, NONE|ANYONECANPAY or SINGLE|ANYONECANPAY. SIGHASH_FORKID is always implied."},
        },
        RPCResult{
            RPCResult::Type::OBJ, "", "",
            {
                {RPCResult::Type::STR_HEX, "hex", "The hex-encoded raw transaction with signature(s)"},
                {RPCResult::Type::BOOL, "complete", "If every input now passes script verification under Bitcoin Quantum rules"},
                {RPCResult::Type::ARR, "errors", /*optional=*/true, "Script verification errors (if there are any)",
                    {
                        {RPCResult::Type::OBJ, "", "",
                            {
                                {RPCResult::Type::STR_HEX, "txid", "The hash of the referenced, previous transaction"},
                                {RPCResult::Type::NUM, "vout", "The index of the output to spent and used as input"},
                                {RPCResult::Type::ARR, "witness", "", {{RPCResult::Type::STR_HEX, "witness", ""}}},
                                {RPCResult::Type::STR_HEX, "scriptSig", "The hex-encoded signature script"},
                                {RPCResult::Type::NUM, "sequence", "Script sequence number"},
                                {RPCResult::Type::STR, "error", "Verification or signing error related to the input"},
                            }},
                    }},
            }},
        RPCExamples{HelpExampleCli("signrawtransactionwithquantumkey", "\"myhex\" \"[\\\"seed\\\"]\"")},
        [](const RPCMethod& self, const JSONRPCRequest& request) -> UniValue {
            CMutableTransaction mtx;
            if (!DecodeHexTx(mtx, request.params[0].get_str())) {
                throw JSONRPCError(RPC_DESERIALIZATION_ERROR, "TX decode failed. Make sure the tx has at least one input.");
            }

            int hashtype{SIGHASH_DEFAULT};
            if (!request.params[3].isNull()) {
                const auto parsed{ParseSighashString(request.params[3])};
                if (!parsed) throw JSONRPCError(RPC_INVALID_PARAMETER, "Invalid sighash type");
                hashtype = *parsed;
            }

            std::map<COutPoint, Coin> coins;
            for (const CTxIn& txin : mtx.vin) coins[txin.prevout];
            node::NodeContext& node = EnsureAnyNodeContext(request.context);
            node::FindCoins(node, coins);
            ParsePrevouts(request.params[2], /*keystore=*/nullptr, coins);

            std::vector<CTxOut> spent;
            for (const CTxIn& txin : mtx.vin) {
                const Coin& coin{coins.at(txin.prevout)};
                if (coin.IsSpent()) {
                    throw JSONRPCError(RPC_INVALID_PARAMETER, strprintf("Output %s:%d is unknown or spent; give it in prevtxs", txin.prevout.hash.GetHex(), txin.prevout.n));
                }
                spent.push_back(coin.out);
            }

            std::map<int, bilingual_str> input_errors;
            const UniValue& seeds{request.params[1].get_array()};
            for (unsigned int i = 0; i < mtx.vin.size(); ++i) {
                int version;
                std::vector<unsigned char> program;
                if (!spent[i].scriptPubKey.IsWitnessProgram(version, program) || version != 2 || program.size() != WITNESS_V2_QUANTUM_SIZE) continue;
                bool signed_input{false};
                for (const UniValue& s : seeds.getValues()) {
                    auto seed{ParseSeed(s)};
                    std::string error;
                    signed_input = quantum::SignInput(mtx, i, spent, seed, static_cast<uint8_t>(hashtype), error);
                    memory_cleanse(seed.data(), seed.size());
                    if (signed_input) break;
                    if (error != "Input does not spend an output of this quantum key") {
                        input_errors[i] = Untranslated(error);
                        break;
                    }
                }
            }

            // Check every input under Bitcoin Quantum rules, like a node after activation would.
            const CTransaction tx{mtx};
            PrecomputedTransactionData txdata;
            txdata.Init(tx, std::vector<CTxOut>{spent}, /*force=*/true);
            const script_verify_flags flags{STANDARD_SCRIPT_VERIFY_FLAGS | SCRIPT_ENABLE_FORKID | SCRIPT_VERIFY_QUANTUM};
            for (unsigned int i = 0; i < tx.vin.size(); ++i) {
                if (input_errors.contains(i)) continue;
                ScriptError serror{SCRIPT_ERR_OK};
                if (!VerifyScript(tx.vin[i].scriptSig, spent[i].scriptPubKey, &tx.vin[i].scriptWitness, flags,
                                  TransactionSignatureChecker(&tx, i, spent[i].nValue, txdata, MissingDataBehavior::FAIL), &serror)) {
                    input_errors[i] = Untranslated(ScriptErrorString(serror));
                }
            }

            UniValue result(UniValue::VOBJ);
            SignTransactionResultToJSON(mtx, input_errors.empty(), coins, input_errors, result);
            return result;
        },
    };
}

void RegisterQuantumRPCCommands(CRPCTable& t)
{
    static const CRPCCommand commands[]{
        {"rawtransactions", &createquantumkey},
        {"rawtransactions", &signrawtransactionwithquantumkey},
    };
    for (const auto& c : commands) {
        t.appendCommand(c.name, &c);
    }
}
