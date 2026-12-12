// Copyright (c) 2026 AI Byte Consult Ltd
// Distributed under the MIT software license, see the accompanying
// file COPYING or http://www.opensource.org/licenses/mit-license.php.

#include <btqwallet.h>

#include <addresstype.h>
#include <chain.h>
#include <chainparams.h>
#include <coins.h>
#include <common/args.h>
#include <consensus/amount.h>
#include <consensus/consensus.h>
#include <core_io.h>
#include <crypto/mldsa44.h>
#include <httpserver.h>
#include <key_io.h>
#include <logging.h>
#include <node/blockstorage.h>
#include <node/context.h>
#include <node/transaction.h>
#include <policy/feerate.h>
#include <policy/policy.h>
#include <primitives/block.h>
#include <primitives/transaction.h>
#include <pubkey.h>
#include <rpc/request.h>
#include <rpc/server.h>
#include <script/interpreter.h>
#include <script/quantum.h>
#include <script/script.h>
#include <script/solver.h>
#include <sync.h>
#include <txmempool.h>
#include <uint256.h>
#include <univalue.h>
#include <util/any.h>
#include <util/fs.h>
#include <util/moneystr.h>
#include <util/readwritefile.h>
#include <util/strencodings.h>
#include <validation.h>

#include <algorithm>
#include <map>
#include <optional>
#include <string>
#include <vector>

using node::NodeContext;

namespace {

constexpr const char* PREFIX{"/btqwallet/"};
constexpr size_t MAX_STATIC_FILE{4 * 1024 * 1024};

fs::path g_wallet_dir;

struct StaticFile {
    const char* name;
    const char* type;
};
//! Only these files are served from -btqwallet=<dir>; nothing else on disk is reachable.
constexpr StaticFile STATIC_FILES[]{
    {"index.html", "text/html; charset=utf-8"},
    {"app.js", "text/javascript; charset=utf-8"},
    {"btq_mldsa.wasm", "application/wasm"},
    {"manifest.json", "application/manifest+json"},
    {"icon.svg", "image/svg+xml"},
};

bool Reply(HTTPRequest* req, HTTPStatusCode status, const UniValue& body)
{
    req->WriteHeader("Cache-Control", "no-store");
    req->WriteHeader("Content-Type", "application/json");
    req->WriteReply(status, body.write() + "\n");
    return status == HTTP_OK;
}

bool Error(HTTPRequest* req, HTTPStatusCode status, const std::string& message)
{
    UniValue obj{UniValue::VOBJ};
    obj.pushKV("error", message);
    return Reply(req, status, obj);
}

std::string Btq(CAmount sats) { return FormatMoney(sats); }

// --- Index of quantum (witness v2) outputs created since the fork -----------

struct QuantumOutput {
    COutPoint outpoint;
    CTxOut txout;
    int height;
    bool coinbase;
};

Mutex g_index_mutex;
//! Hash of every block scanned, from the fork block on, to notice a reorg.
std::vector<uint256> g_scanned GUARDED_BY(g_index_mutex);
int g_scan_start GUARDED_BY(g_index_mutex){0};
std::vector<QuantumOutput> g_outputs GUARDED_BY(g_index_mutex);

bool IsQuantumScript(const CScript& script)
{
    int version;
    std::vector<unsigned char> program;
    return script.IsWitnessProgram(version, program) && version == 2 && program.size() == WITNESS_V2_QUANTUM_SIZE;
}

//! Bring the index up to the active tip. Rescans from the fork block after a reorg.
bool UpdateIndex(ChainstateManager& chainman, std::string& error) EXCLUSIVE_LOCKS_REQUIRED(g_index_mutex)
{
    const int fork_height{std::max(1, chainman.GetConsensus().BTQForkHeight)};
    std::vector<const CBlockIndex*> todo;
    {
        LOCK(::cs_main);
        const CChain& chain{chainman.ActiveChain()};
        if (g_scan_start != fork_height ||
            (!g_scanned.empty() && chain[g_scan_start + int(g_scanned.size()) - 1] == nullptr) ||
            (!g_scanned.empty() && chain[g_scan_start + int(g_scanned.size()) - 1]->GetBlockHash() != g_scanned.back())) {
            g_scanned.clear();
            g_outputs.clear();
            g_scan_start = fork_height;
        }
        for (int h = g_scan_start + int(g_scanned.size()); h <= chain.Height(); ++h) todo.push_back(chain[h]);
    }
    for (const CBlockIndex* index : todo) {
        CBlock block;
        if (!chainman.m_blockman.ReadBlock(block, *index)) {
            error = "Cannot read block " + index->GetBlockHash().GetHex();
            return false;
        }
        for (const auto& tx : block.vtx) {
            for (uint32_t n = 0; n < tx->vout.size(); ++n) {
                if (IsQuantumScript(tx->vout[n].scriptPubKey)) {
                    g_outputs.push_back({COutPoint{tx->GetHash(), n}, tx->vout[n], index->nHeight, tx->IsCoinBase()});
                }
            }
        }
        g_scanned.push_back(index->GetBlockHash());
    }
    return true;
}

struct Coins {
    std::vector<QuantumOutput> spendable; //!< confirmed, mature, not spent in the mempool
    CAmount confirmed{0};
    CAmount immature{0};
    CAmount pending_in{0};  //!< unconfirmed outputs to this address
    CAmount pending_out{0}; //!< confirmed outputs already spent by a mempool transaction
    int tip_height{0};
    std::vector<QuantumOutput> received; //!< every output to this address, newest first
};

bool LoadCoins(NodeContext& node, const CScript& script, Coins& coins, std::string& error)
{
    ChainstateManager& chainman{*node.chainman};
    std::vector<QuantumOutput> mine;
    {
        LOCK(g_index_mutex);
        if (!UpdateIndex(chainman, error)) return false;
        for (const auto& out : g_outputs) {
            if (out.txout.scriptPubKey == script) mine.push_back(out);
        }
    }
    std::vector<QuantumOutput> unspent;
    {
        LOCK(::cs_main);
        coins.tip_height = chainman.ActiveChain().Height();
        CCoinsViewCache& view{chainman.ActiveChainstate().CoinsTip()};
        for (const auto& out : mine) {
            if (view.HaveCoin(out.outpoint)) unspent.push_back(out);
        }
    }
    for (const auto& out : unspent) {
        if (out.coinbase && coins.tip_height + 1 - out.height < COINBASE_MATURITY) {
            coins.immature += out.txout.nValue;
        } else if (node.mempool && node.mempool->isSpent(out.outpoint)) {
            coins.pending_out += out.txout.nValue;
        } else {
            coins.confirmed += out.txout.nValue;
            coins.spendable.push_back(out);
        }
    }
    if (node.mempool) {
        for (const auto& info : node.mempool->infoAll()) {
            for (uint32_t n = 0; n < info.tx->vout.size(); ++n) {
                if (info.tx->vout[n].scriptPubKey == script) {
                    coins.pending_in += info.tx->vout[n].nValue;
                    coins.received.push_back({COutPoint{info.tx->GetHash(), n}, info.tx->vout[n], -1, false});
                }
            }
        }
    }
    for (auto it = mine.rbegin(); it != mine.rend() && coins.received.size() < 50; ++it) coins.received.push_back(*it);
    return true;
}

// --- Helpers ----------------------------------------------------------------

NodeContext* Node(const std::any& context, HTTPRequest* req)
{
    auto node{util::AnyPtr<NodeContext>(context)};
    if (!node || !node->chainman) {
        Error(req, HTTP_INTERNAL_SERVER_ERROR, "Node not ready");
        return nullptr;
    }
    std::string status;
    if (RPCIsInWarmup(&status)) {
        Error(req, HTTP_SERVICE_UNAVAILABLE, "Node is starting: " + status);
        return nullptr;
    }
    return node;
}

std::optional<UniValue> JsonBody(HTTPRequest* req)
{
    if (req->GetRequestMethod() != HTTPRequestMethod::POST) {
        Error(req, HTTP_BAD_METHOD, "POST expected");
        return std::nullopt;
    }
    UniValue body;
    if (!body.read(req->ReadBody()) || !body.isObject()) {
        Error(req, HTTP_BAD_REQUEST, "JSON object expected");
        return std::nullopt;
    }
    return body;
}

std::optional<CScript> QuantumScriptOfAddress(HTTPRequest* req, const std::string& address)
{
    std::string error;
    const CTxDestination dest{DecodeDestination(address, error)};
    if (!IsValidDestination(dest)) {
        Error(req, HTTP_BAD_REQUEST, "Invalid address: " + error);
        return std::nullopt;
    }
    CScript script{GetScriptForDestination(dest)};
    if (!IsQuantumScript(script)) {
        Error(req, HTTP_BAD_REQUEST, "Not a quantum (witness v2) address");
        return std::nullopt;
    }
    return script;
}

UniValue OutputJson(const QuantumOutput& out, int tip_height)
{
    UniValue obj{UniValue::VOBJ};
    obj.pushKV("txid", out.outpoint.hash.GetHex());
    obj.pushKV("vout", out.outpoint.n);
    obj.pushKV("sats", out.txout.nValue);
    obj.pushKV("amount", Btq(out.txout.nValue));
    obj.pushKV("height", out.height);
    obj.pushKV("confirmations", out.height < 0 ? 0 : tip_height - out.height + 1);
    obj.pushKV("coinbase", out.coinbase);
    return obj;
}

// --- Handlers ---------------------------------------------------------------

bool HandleStatic(HTTPRequest* req, const std::string& name_in)
{
    const std::string name{name_in.empty() ? "index.html" : name_in};
    for (const auto& file : STATIC_FILES) {
        if (name != file.name) continue;
        const auto [ok, data]{ReadBinaryFile(g_wallet_dir / fs::u8path(file.name), MAX_STATIC_FILE)};
        if (!ok) return Error(req, HTTP_NOT_FOUND, std::string{"Missing wallet file "} + file.name);
        req->WriteHeader("Content-Type", file.type);
        req->WriteHeader("Cache-Control", "no-cache");
        req->WriteHeader("X-Content-Type-Options", "nosniff");
        req->WriteHeader("Content-Security-Policy",
                         "default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; style-src 'self' 'unsafe-inline'; "
                         "img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'");
        req->WriteHeader("Referrer-Policy", "no-referrer");
        req->WriteReply(HTTP_OK, data);
        return true;
    }
    return Error(req, HTTP_NOT_FOUND, "Not found");
}

bool HandleInfo(NodeContext& node, HTTPRequest* req)
{
    const auto& consensus{node.chainman->GetConsensus()};
    UniValue obj{UniValue::VOBJ};
    obj.pushKV("chain", node.chainman->GetParams().GetChainTypeString());
    obj.pushKV("hrp", node.chainman->GetParams().Bech32HRP());
    obj.pushKV("qhrp", node.chainman->GetParams().Bech32QuantumHRP());
    obj.pushKV("height", WITH_LOCK(::cs_main, return node.chainman->ActiveChain().Height()));
    obj.pushKV("fork_height", consensus.BTQForkHeight);
    obj.pushKV("quantum_height", consensus.BTQQuantumHeight);
    obj.pushKV("coinbase_maturity", COINBASE_MATURITY);
    return Reply(req, HTTP_OK, obj);
}

bool HandleAddress(NodeContext& node, HTTPRequest* req)
{
    const auto body{JsonBody(req)};
    if (!body) return false;
    const UniValue& pk_hex{body->find_value("pubkey")};
    if (!pk_hex.isStr() || !IsHex(pk_hex.get_str())) return Error(req, HTTP_BAD_REQUEST, "pubkey (hex) expected");
    const auto pk{ParseHex(pk_hex.get_str())};
    if (pk.size() != mldsa44::PUBLIC_KEY_SIZE) return Error(req, HTTP_BAD_REQUEST, "pubkey must be 1312 bytes");
    const CScript script{quantum::OutputScript(std::span<const uint8_t, mldsa44::PUBLIC_KEY_SIZE>{pk.data(), pk.size()})};
    CTxDestination dest;
    if (!ExtractDestination(script, dest)) return Error(req, HTTP_INTERNAL_SERVER_ERROR, "Cannot encode address");
    UniValue obj{UniValue::VOBJ};
    obj.pushKV("address", EncodeDestination(dest));
    obj.pushKV("scriptPubKey", HexStr(script));
    return Reply(req, HTTP_OK, obj);
}

bool HandleBalance(NodeContext& node, HTTPRequest* req)
{
    std::optional<std::string> address;
    try {
        address = req->GetQueryParameter("address");
    } catch (const std::exception& e) {
        return Error(req, HTTP_BAD_REQUEST, e.what());
    }
    if (!address) return Error(req, HTTP_BAD_REQUEST, "address expected");
    const auto script{QuantumScriptOfAddress(req, *address)};
    if (!script) return false;
    Coins coins;
    std::string error;
    if (!LoadCoins(node, *script, coins, error)) return Error(req, HTTP_INTERNAL_SERVER_ERROR, error);
    UniValue obj{UniValue::VOBJ};
    obj.pushKV("height", coins.tip_height);
    obj.pushKV("spendable_sats", coins.confirmed);
    obj.pushKV("spendable", Btq(coins.confirmed));
    obj.pushKV("immature_sats", coins.immature);
    obj.pushKV("immature", Btq(coins.immature));
    obj.pushKV("incoming_sats", coins.pending_in);
    obj.pushKV("incoming", Btq(coins.pending_in));
    obj.pushKV("outgoing_sats", coins.pending_out);
    obj.pushKV("outgoing", Btq(coins.pending_out));
    UniValue received{UniValue::VARR};
    for (const auto& out : coins.received) received.push_back(OutputJson(out, coins.tip_height));
    obj.pushKV("received", std::move(received));
    return Reply(req, HTTP_OK, obj);
}

CFeeRate DefaultFeeRate(const NodeContext& node)
{
    CFeeRate rate{1000}; // 1 sat/vB
    if (node.mempool) {
        rate = std::max(rate, node.mempool->m_opts.min_relay_feerate);
        rate = std::max(rate, node.mempool->GetMinFee());
    }
    return rate;
}

void SetDummyWitness(CMutableTransaction& tx)
{
    for (auto& in : tx.vin) {
        in.scriptWitness = CScriptWitness{{std::vector<unsigned char>(mldsa44::SIGNATURE_SIZE), std::vector<unsigned char>(mldsa44::PUBLIC_KEY_SIZE)}};
    }
}

bool HandlePrepare(NodeContext& node, HTTPRequest* req)
{
    const auto body{JsonBody(req)};
    if (!body) return false;
    const UniValue& from{body->find_value("from")};
    const UniValue& to{body->find_value("to")};
    const UniValue& amount{body->find_value("amount")};
    if (!from.isStr() || !to.isStr() || !amount.isStr()) return Error(req, HTTP_BAD_REQUEST, "from, to and amount (strings) expected");
    const auto from_script{QuantumScriptOfAddress(req, from.get_str())};
    if (!from_script) return false;
    std::string error;
    const CTxDestination to_dest{DecodeDestination(to.get_str(), error)};
    if (!IsValidDestination(to_dest)) return Error(req, HTTP_BAD_REQUEST, "Invalid recipient address: " + error);
    const CScript to_script{GetScriptForDestination(to_dest)};

    const bool send_all{amount.get_str() == "all"};
    CAmount value{0};
    if (!send_all) {
        const auto parsed{ParseMoney(amount.get_str())};
        if (!parsed || *parsed <= 0 || !MoneyRange(*parsed)) return Error(req, HTTP_BAD_REQUEST, "Invalid amount");
        value = *parsed;
    }
    CFeeRate fee_rate{DefaultFeeRate(node)};
    if (const UniValue& r{body->find_value("feerate")}; r.isNum()) {
        const int64_t sat_vb{r.getInt<int64_t>()};
        if (sat_vb < 1 || sat_vb > 1000) return Error(req, HTTP_BAD_REQUEST, "feerate must be 1..1000 sat/vB");
        fee_rate = std::max(fee_rate, CFeeRate{sat_vb * 1000});
    }

    Coins coins;
    if (!LoadCoins(node, *from_script, coins, error)) return Error(req, HTTP_INTERNAL_SERVER_ERROR, error);
    std::sort(coins.spendable.begin(), coins.spendable.end(), [](const auto& a, const auto& b) { return a.txout.nValue > b.txout.nValue; });

    // Change below the dust limit of the change output goes to the fee instead; a
    // payment below the dust limit of its output would not be relayed.
    const CFeeRate dust_rate{node.mempool ? node.mempool->m_opts.dust_relay_feerate : CFeeRate{DUST_RELAY_TX_FEE}};
    const CAmount MIN_CHANGE{GetDustThreshold(CTxOut{0, *from_script}, dust_rate)};
    const CAmount min_payment{GetDustThreshold(CTxOut{0, to_script}, dust_rate)};
    if (!send_all && value < min_payment) {
        return Error(req, HTTP_BAD_REQUEST, strprintf("Amount too small: at least %s Bitcoin Qnics to this address", Btq(min_payment)));
    }
    CMutableTransaction tx;
    tx.version = 2;
    tx.nLockTime = coins.tip_height;
    std::vector<CTxOut> spent;
    CAmount in_sum{0}, fee{0}, change{0};
    bool done{false};
    for (const auto& out : coins.spendable) {
        tx.vin.emplace_back(out.outpoint, CScript{}, CTxIn::MAX_SEQUENCE_NONFINAL);
        spent.push_back(out.txout);
        in_sum += out.txout.nValue;
        if (send_all) continue;
        CMutableTransaction trial{tx};
        trial.vout = {CTxOut{value, to_script}, CTxOut{0, *from_script}};
        SetDummyWitness(trial);
        fee = fee_rate.GetFee(GetVirtualTransactionSize(CTransaction{trial}));
        if (in_sum >= value + fee) {
            change = in_sum - value - fee;
            if (change < MIN_CHANGE) change = 0;
            done = true;
            break;
        }
    }
    if (send_all) {
        if (tx.vin.empty()) return Error(req, HTTP_BAD_REQUEST, "Nothing to send yet");
        CMutableTransaction trial{tx};
        trial.vout = {CTxOut{0, to_script}};
        SetDummyWitness(trial);
        fee = fee_rate.GetFee(GetVirtualTransactionSize(CTransaction{trial}));
        value = in_sum - fee;
        if (value < min_payment) return Error(req, HTTP_BAD_REQUEST, "Balance too small to pay the fee");
        done = true;
    }
    if (!done) {
        return Error(req, HTTP_BAD_REQUEST, strprintf("Not enough spendable coins: have %s BTQ, need %s BTQ plus fee", Btq(coins.confirmed), Btq(value)));
    }
    tx.vout.emplace_back(value, to_script);
    if (change > 0) tx.vout.emplace_back(change, *from_script);
    fee = in_sum - value - change;

    PrecomputedTransactionData txdata;
    txdata.Init(tx, std::vector<CTxOut>{spent}, /*force=*/true);
    UniValue sighashes{UniValue::VARR};
    for (unsigned int i = 0; i < tx.vin.size(); ++i) {
        ScriptExecutionData execdata;
        execdata.m_annex_init = true;
        execdata.m_annex_present = false;
        uint256 sighash;
        if (!SignatureHashSchnorr(sighash, execdata, tx, i, SIGHASH_DEFAULT | SIGHASH_FORKID, SigVersion::QUANTUM, txdata, MissingDataBehavior::FAIL, /*forkid=*/true)) {
            return Error(req, HTTP_INTERNAL_SERVER_ERROR, "Cannot compute signature hash");
        }
        sighashes.push_back(HexStr(sighash));
    }
    UniValue obj{UniValue::VOBJ};
    obj.pushKV("tx", EncodeHexTx(CTransaction{tx}));
    obj.pushKV("sighashes", std::move(sighashes));
    obj.pushKV("to", to.get_str());
    obj.pushKV("amount_sats", value);
    obj.pushKV("amount", Btq(value));
    obj.pushKV("fee_sats", fee);
    obj.pushKV("fee", Btq(fee));
    obj.pushKV("change_sats", change);
    obj.pushKV("inputs", (int)tx.vin.size());
    // The coins being spent, so the wallet can check the transaction and
    // compute the signature hashes itself (BIP341-style hashes commit to them).
    UniValue spent_json{UniValue::VARR};
    for (const auto& out : spent) {
        UniValue o{UniValue::VOBJ};
        o.pushKV("amount_sats", out.nValue);
        o.pushKV("script", HexStr(out.scriptPubKey));
        spent_json.push_back(std::move(o));
    }
    obj.pushKV("spent", std::move(spent_json));
    return Reply(req, HTTP_OK, obj);
}

bool HandleSend(NodeContext& node, HTTPRequest* req)
{
    const auto body{JsonBody(req)};
    if (!body) return false;
    const UniValue& tx_hex{body->find_value("tx")};
    const UniValue& sigs{body->find_value("signatures")};
    const UniValue& pk_hex{body->find_value("pubkey")};
    if (!tx_hex.isStr() || !sigs.isArray() || !pk_hex.isStr() || !IsHex(pk_hex.get_str())) {
        return Error(req, HTTP_BAD_REQUEST, "tx, signatures and pubkey expected");
    }
    CMutableTransaction mtx;
    if (!DecodeHexTx(mtx, tx_hex.get_str(), /*try_no_witness=*/true, /*try_witness=*/false)) return Error(req, HTTP_BAD_REQUEST, "Bad transaction");
    if (sigs.size() != mtx.vin.size()) return Error(req, HTTP_BAD_REQUEST, "One signature per input expected");
    const auto pk{ParseHex(pk_hex.get_str())};
    if (pk.size() != mldsa44::PUBLIC_KEY_SIZE) return Error(req, HTTP_BAD_REQUEST, "pubkey must be 1312 bytes");
    for (unsigned int i = 0; i < mtx.vin.size(); ++i) {
        if (!sigs[i].isStr() || !IsHex(sigs[i].get_str())) return Error(req, HTTP_BAD_REQUEST, "Signature must be hex");
        auto sig{ParseHex(sigs[i].get_str())};
        if (sig.size() != mldsa44::SIGNATURE_SIZE) return Error(req, HTTP_BAD_REQUEST, "Signature must be 2420 bytes");
        mtx.vin[i].scriptWitness = CScriptWitness{{std::move(sig), pk}};
    }
    const CTransactionRef tx{MakeTransactionRef(std::move(mtx))};
    std::string err_string;
    const auto err{node::BroadcastTransaction(node, tx, err_string, /*max_tx_fee=*/0, node::DEFAULT_MAX_RAW_TX_FEE_RATE,
                                              node::TxBroadcast::MEMPOOL_AND_BROADCAST_TO_ALL, /*wait_callback=*/true)};
    if (err != node::TransactionError::OK) {
        return Error(req, HTTP_BAD_REQUEST, "Rejected: " + (err_string.empty() ? std::string{"transaction error"} : err_string));
    }
    UniValue obj{UniValue::VOBJ};
    obj.pushKV("txid", tx->GetHash().GetHex());
    return Reply(req, HTTP_OK, obj);
}

// --- Moving coins from old (pre-quantum) addresses ----------------------------
//
// The browser derives secp256k1 keys from an old Bitcoin key or seed phrase and
// never sends them. It sends public keys; the node returns their addresses, finds
// their coins, builds one transaction that moves everything to a bqn1z (quantum) address,
// returns the signature hashes (with SIGHASH_FORKID), and finally assembles the
// signatures the browser made into scriptSig / witness and broadcasts.

enum class LegacyType { P2PKH, P2WPKH, P2SH_P2WPKH, P2TR };

const char* LegacyTypeName(LegacyType t)
{
    switch (t) {
    case LegacyType::P2PKH: return "p2pkh";
    case LegacyType::P2WPKH: return "p2wpkh";
    case LegacyType::P2SH_P2WPKH: return "p2sh-p2wpkh";
    case LegacyType::P2TR: return "p2tr";
    }
    return "?";
}

//! Output script of `pubkey` for type `t`; nullopt if the key cannot have that type.
std::optional<CScript> LegacyScript(const CPubKey& pubkey, LegacyType t)
{
    if (!pubkey.IsFullyValid()) return std::nullopt;
    switch (t) {
    case LegacyType::P2PKH: return GetScriptForDestination(PKHash(pubkey));
    case LegacyType::P2WPKH:
        if (!pubkey.IsCompressed()) return std::nullopt;
        return GetScriptForDestination(WitnessV0KeyHash(pubkey));
    case LegacyType::P2SH_P2WPKH:
        if (!pubkey.IsCompressed()) return std::nullopt;
        return GetScriptForDestination(ScriptHash(GetScriptForDestination(WitnessV0KeyHash(pubkey))));
    case LegacyType::P2TR: {
        if (!pubkey.IsCompressed()) return std::nullopt;
        const auto tweaked{XOnlyPubKey{pubkey}.CreateTapTweak(nullptr)};
        if (!tweaked) return std::nullopt;
        return GetScriptForDestination(WitnessV1Taproot{tweaked->first});
    }
    }
    return std::nullopt;
}

std::optional<CPubKey> ParsePubKey(const UniValue& v)
{
    if (!v.isStr() || !IsHex(v.get_str())) return std::nullopt;
    const auto bytes{ParseHex(v.get_str())};
    CPubKey pk{bytes};
    if (!pk.IsFullyValid()) return std::nullopt;
    return pk;
}

std::optional<LegacyType> ParseLegacyType(const UniValue& v)
{
    if (!v.isStr()) return std::nullopt;
    for (LegacyType t : {LegacyType::P2PKH, LegacyType::P2WPKH, LegacyType::P2SH_P2WPKH, LegacyType::P2TR}) {
        if (v.get_str() == LegacyTypeName(t)) return t;
    }
    return std::nullopt;
}

bool HandleLegacyAddresses(NodeContext& node, HTTPRequest* req)
{
    const auto body{JsonBody(req)};
    if (!body) return false;
    const UniValue& keys{body->find_value("pubkeys")};
    if (!keys.isArray() || keys.size() > 1000) return Error(req, HTTP_BAD_REQUEST, "pubkeys (array of up to 1000 hex keys) expected");
    UniValue out{UniValue::VARR};
    for (size_t i = 0; i < keys.size(); ++i) {
        const auto pk{ParsePubKey(keys[i])};
        if (!pk) return Error(req, HTTP_BAD_REQUEST, "Invalid public key");
        UniValue obj{UniValue::VOBJ};
        for (LegacyType t : {LegacyType::P2PKH, LegacyType::P2WPKH, LegacyType::P2SH_P2WPKH, LegacyType::P2TR}) {
            const auto script{LegacyScript(*pk, t)};
            CTxDestination dest;
            if (script && ExtractDestination(*script, dest)) obj.pushKV(LegacyTypeName(t), EncodeDestination(dest));
        }
        if (pk->IsCompressed()) obj.pushKV("taptweak", HexStr(XOnlyPubKey{*pk}.ComputeTapTweakHash(nullptr)));
        out.push_back(std::move(obj));
    }
    UniValue obj{UniValue::VOBJ};
    obj.pushKV("addresses", std::move(out));
    return Reply(req, HTTP_OK, obj);
}

//! Coins of up to 500 old addresses: one pass over the UTXO set (scantxoutset).
bool HandleLegacyScan(NodeContext& node, HTTPRequest* req)
{
    const auto body{JsonBody(req)};
    if (!body) return false;
    const UniValue& addrs{body->find_value("addresses")};
    if (!addrs.isArray() || addrs.empty() || addrs.size() > 500) return Error(req, HTTP_BAD_REQUEST, "addresses (array of 1..500) expected");
    UniValue descs{UniValue::VARR};
    for (size_t i = 0; i < addrs.size(); ++i) {
        std::string error;
        if (!addrs[i].isStr() || !IsValidDestination(DecodeDestination(addrs[i].get_str(), error))) return Error(req, HTTP_BAD_REQUEST, "Invalid address");
        descs.push_back("addr(" + addrs[i].get_str() + ")");
    }
    JSONRPCRequest rpc;
    rpc.context = &node;
    rpc.strMethod = "scantxoutset";
    rpc.params = UniValue{UniValue::VARR};
    rpc.params.push_back("start");
    rpc.params.push_back(std::move(descs));
    UniValue res;
    try {
        res = tableRPC.execute(rpc);
    } catch (const UniValue& e) {
        return Error(req, HTTP_SERVICE_UNAVAILABLE, e.find_value("message").isStr() ? e.find_value("message").get_str() : "Scan failed");
    }
    const int tip{res.find_value("height").getInt<int>()};
    UniValue coins{UniValue::VARR};
    CAmount spendable{0}, immature{0};
    for (const UniValue& u : res.find_value("unspents").getValues()) {
        const bool coinbase{u.find_value("coinbase").get_bool()};
        const int height{u.find_value("height").getInt<int>()};
        const CAmount sats{AmountFromValue(u.find_value("amount"))};
        const bool mature{!coinbase || tip + 1 - height >= COINBASE_MATURITY};
        CTxDestination dest;
        const auto spk{ParseHex(u.find_value("scriptPubKey").get_str())};
        ExtractDestination(CScript(spk.begin(), spk.end()), dest);
        UniValue c{UniValue::VOBJ};
        c.pushKV("txid", u.find_value("txid").get_str());
        c.pushKV("vout", u.find_value("vout").getInt<int>());
        c.pushKV("address", EncodeDestination(dest));
        c.pushKV("sats", sats);
        c.pushKV("amount", Btq(sats));
        c.pushKV("height", height);
        c.pushKV("mature", mature);
        (mature ? spendable : immature) += sats;
        coins.push_back(std::move(c));
    }
    UniValue obj{UniValue::VOBJ};
    obj.pushKV("height", tip);
    obj.pushKV("coins", std::move(coins));
    obj.pushKV("spendable_sats", spendable);
    obj.pushKV("spendable", Btq(spendable));
    obj.pushKV("immature_sats", immature);
    obj.pushKV("immature", Btq(immature));
    return Reply(req, HTTP_OK, obj);
}

struct LegacyInput {
    COutPoint outpoint;
    CTxOut txout;
    CPubKey pubkey;
    LegacyType type;
};

//! Reads [{txid, vout, pubkey, type}], checks each coin is unspent and belongs to that key and type.
bool ReadLegacyInputs(NodeContext& node, HTTPRequest* req, const UniValue& arr, std::vector<LegacyInput>& out)
{
    if (!arr.isArray() || arr.empty() || arr.size() > 500) return Error(req, HTTP_BAD_REQUEST, "inputs (array of 1..500) expected");
    LOCK(::cs_main);
    ChainstateManager& chainman{*node.chainman};
    CCoinsViewCache& view{chainman.ActiveChainstate().CoinsTip()};
    const int tip{chainman.ActiveChain().Height()};
    for (size_t i = 0; i < arr.size(); ++i) {
        const UniValue& in{arr[i]};
        if (!in.isObject() || !in.find_value("txid").isStr() || !in.find_value("vout").isNum()) return Error(req, HTTP_BAD_REQUEST, "input: txid and vout expected");
        const auto txid{Txid::FromHex(in.find_value("txid").get_str())};
        if (!txid) return Error(req, HTTP_BAD_REQUEST, "input: bad txid");
        const COutPoint op{*txid, (uint32_t)in.find_value("vout").getInt<int>()};
        const auto pk{ParsePubKey(in.find_value("pubkey"))};
        const auto type{ParseLegacyType(in.find_value("type"))};
        if (!pk || !type) return Error(req, HTTP_BAD_REQUEST, "input: pubkey and type expected");
        const auto coin{view.GetCoin(op)};
        if (!coin) return Error(req, HTTP_BAD_REQUEST, "Coin already spent or unknown: " + op.ToString());
        if (coin->IsCoinBase() && tip + 1 - (int)coin->nHeight < COINBASE_MATURITY) return Error(req, HTTP_BAD_REQUEST, "Mining reward not mature yet: " + op.ToString());
        if (node.mempool && node.mempool->isSpent(op)) return Error(req, HTTP_BAD_REQUEST, "Coin is already being spent: " + op.ToString());
        const auto script{LegacyScript(*pk, *type)};
        if (!script || *script != coin->out.scriptPubKey) return Error(req, HTTP_BAD_REQUEST, "Coin does not belong to this key: " + op.ToString());
        out.push_back({op, coin->out, *pk, *type});
    }
    return true;
}

//! Fills scriptSig / witness of input i from a signature (with its hash type byte).
void PutLegacySig(CMutableTransaction& tx, size_t i, const LegacyInput& in, const std::vector<unsigned char>& sig)
{
    const std::vector<unsigned char> pk(in.pubkey.begin(), in.pubkey.end());
    tx.vin[i].scriptSig = CScript{};
    tx.vin[i].scriptWitness = CScriptWitness{};
    switch (in.type) {
    case LegacyType::P2PKH: tx.vin[i].scriptSig = CScript{} << sig << pk; break;
    case LegacyType::P2WPKH: tx.vin[i].scriptWitness = CScriptWitness{{sig, pk}}; break;
    case LegacyType::P2SH_P2WPKH: {
        const CScript redeem{GetScriptForDestination(WitnessV0KeyHash(in.pubkey))};
        tx.vin[i].scriptSig = CScript{} << std::vector<unsigned char>(redeem.begin(), redeem.end());
        tx.vin[i].scriptWitness = CScriptWitness{{sig, pk}};
        break;
    }
    case LegacyType::P2TR: tx.vin[i].scriptWitness = CScriptWitness{{sig}}; break;
    }
}

bool HandleLegacyPrepare(NodeContext& node, HTTPRequest* req)
{
    const auto body{JsonBody(req)};
    if (!body) return false;
    const UniValue& to{body->find_value("to")};
    if (!to.isStr()) return Error(req, HTTP_BAD_REQUEST, "to expected");
    const auto to_script{QuantumScriptOfAddress(req, to.get_str())};  // moving is only to a quantum address
    if (!to_script) return false;
    std::vector<LegacyInput> ins;
    if (!ReadLegacyInputs(node, req, body->find_value("inputs"), ins)) return false;
    CFeeRate fee_rate{DefaultFeeRate(node)};
    if (const UniValue& r{body->find_value("feerate")}; r.isNum()) {
        const int64_t sat_vb{r.getInt<int64_t>()};
        if (sat_vb < 1 || sat_vb > 1000) return Error(req, HTTP_BAD_REQUEST, "feerate must be 1..1000 sat/vB");
        fee_rate = std::max(fee_rate, CFeeRate{sat_vb * 1000});
    }
    CMutableTransaction tx;
    tx.version = 2;
    tx.nLockTime = WITH_LOCK(::cs_main, return node.chainman->ActiveChain().Height());
    CAmount in_sum{0};
    std::vector<CTxOut> spent;
    for (const auto& in : ins) {
        tx.vin.emplace_back(in.outpoint, CScript{}, CTxIn::MAX_SEQUENCE_NONFINAL);
        spent.push_back(in.txout);
        in_sum += in.txout.nValue;
    }
    tx.vout.emplace_back(0, *to_script);
    CMutableTransaction trial{tx};
    for (size_t i = 0; i < ins.size(); ++i) {
        PutLegacySig(trial, i, ins[i], std::vector<unsigned char>(ins[i].type == LegacyType::P2TR ? 65 : 73));
    }
    const CAmount fee{fee_rate.GetFee(GetVirtualTransactionSize(CTransaction{trial}))};
    const CAmount value{in_sum - fee};
    if (value < 1000) return Error(req, HTTP_BAD_REQUEST, "Balance too small to pay the fee");
    tx.vout[0].nValue = value;

    PrecomputedTransactionData txdata;
    txdata.Init(tx, std::vector<CTxOut>{spent}, /*force=*/true);
    UniValue sighashes{UniValue::VARR};
    for (size_t i = 0; i < ins.size(); ++i) {
        UniValue h{UniValue::VOBJ};
        uint256 sighash;
        if (ins[i].type == LegacyType::P2TR) {
            ScriptExecutionData execdata;
            execdata.m_annex_init = true;
            execdata.m_annex_present = false;
            if (!SignatureHashSchnorr(sighash, execdata, tx, i, SIGHASH_DEFAULT | SIGHASH_FORKID, SigVersion::TAPROOT, txdata, MissingDataBehavior::FAIL, /*forkid=*/true)) {
                return Error(req, HTTP_INTERNAL_SERVER_ERROR, "Cannot compute signature hash");
            }
            h.pushKV("scheme", "schnorr");
            h.pushKV("hashtype", SIGHASH_DEFAULT | SIGHASH_FORKID);
        } else {
            const int hashtype{SIGHASH_ALL | SIGHASH_FORKID};
            const bool witness{ins[i].type != LegacyType::P2PKH};
            const CScript code{witness ? GetScriptForDestination(PKHash(ins[i].pubkey)) : ins[i].txout.scriptPubKey};
            sighash = SignatureHash(code, tx, i, BTQForkIdHashType(hashtype), ins[i].txout.nValue,
                                    witness ? SigVersion::WITNESS_V0 : SigVersion::BASE, &txdata);
            h.pushKV("scheme", "ecdsa");
            h.pushKV("hashtype", hashtype);
        }
        h.pushKV("sighash", HexStr(sighash));
        h.pushKV("type", LegacyTypeName(ins[i].type));
        sighashes.push_back(std::move(h));
    }
    UniValue obj{UniValue::VOBJ};
    obj.pushKV("tx", EncodeHexTx(CTransaction{tx}));
    obj.pushKV("sighashes", std::move(sighashes));
    obj.pushKV("to", to.get_str());
    obj.pushKV("amount_sats", value);
    obj.pushKV("amount", Btq(value));
    obj.pushKV("fee_sats", fee);
    obj.pushKV("fee", Btq(fee));
    obj.pushKV("inputs", (int)ins.size());
    return Reply(req, HTTP_OK, obj);
}

bool HandleLegacySend(NodeContext& node, HTTPRequest* req)
{
    const auto body{JsonBody(req)};
    if (!body) return false;
    const UniValue& tx_hex{body->find_value("tx")};
    const UniValue& sigs{body->find_value("signatures")};
    if (!tx_hex.isStr() || !sigs.isArray()) return Error(req, HTTP_BAD_REQUEST, "tx, inputs and signatures expected");
    CMutableTransaction mtx;
    if (!DecodeHexTx(mtx, tx_hex.get_str(), /*try_no_witness=*/true, /*try_witness=*/false)) return Error(req, HTTP_BAD_REQUEST, "Bad transaction");
    std::vector<LegacyInput> ins;
    if (!ReadLegacyInputs(node, req, body->find_value("inputs"), ins)) return false;
    if (ins.size() != mtx.vin.size() || sigs.size() != mtx.vin.size()) return Error(req, HTTP_BAD_REQUEST, "One input description and one signature per input expected");
    for (size_t i = 0; i < ins.size(); ++i) {
        if (mtx.vin[i].prevout != ins[i].outpoint) return Error(req, HTTP_BAD_REQUEST, "Inputs do not match the transaction");
        if (!sigs[i].isStr() || !IsHex(sigs[i].get_str())) return Error(req, HTTP_BAD_REQUEST, "Signature must be hex");
        const auto sig{ParseHex(sigs[i].get_str())};
        if (sig.empty() || sig.size() > 73) return Error(req, HTTP_BAD_REQUEST, "Bad signature size");
        PutLegacySig(mtx, i, ins[i], sig);
    }
    const CTransactionRef tx{MakeTransactionRef(std::move(mtx))};
    std::string err_string;
    const auto err{node::BroadcastTransaction(node, tx, err_string, /*max_tx_fee=*/0, node::DEFAULT_MAX_RAW_TX_FEE_RATE,
                                              node::TxBroadcast::MEMPOOL_AND_BROADCAST_TO_ALL, /*wait_callback=*/true)};
    if (err != node::TransactionError::OK) {
        return Error(req, HTTP_BAD_REQUEST, "Rejected: " + (err_string.empty() ? std::string{"transaction error"} : err_string));
    }
    UniValue obj{UniValue::VOBJ};
    obj.pushKV("txid", tx->GetHash().GetHex());
    return Reply(req, HTTP_OK, obj);
}

bool Handle(const std::any& context, HTTPRequest* req, const std::string& path_in)
{
    const std::string path{path_in.substr(0, path_in.find('?'))};
    if (path.rfind("api/", 0) != 0) {
        if (req->GetRequestMethod() != HTTPRequestMethod::GET) return Error(req, HTTP_BAD_METHOD, "GET expected");
        return HandleStatic(req, path);
    }
    NodeContext* node{Node(context, req)};
    if (!node) return false;
    try {
        if (path == "api/info") return HandleInfo(*node, req);
        if (path == "api/address") return HandleAddress(*node, req);
        if (path == "api/balance") return HandleBalance(*node, req);
        if (path == "api/prepare") return HandlePrepare(*node, req);
        if (path == "api/send") return HandleSend(*node, req);
        if (path == "api/legacy/addresses") return HandleLegacyAddresses(*node, req);
        if (path == "api/legacy/scan") return HandleLegacyScan(*node, req);
        if (path == "api/legacy/prepare") return HandleLegacyPrepare(*node, req);
        if (path == "api/legacy/send") return HandleLegacySend(*node, req);
    } catch (const std::exception& e) {
        return Error(req, HTTP_BAD_REQUEST, e.what());
    }
    return Error(req, HTTP_NOT_FOUND, "Unknown API call");
}

} // namespace

void StartBTQWallet(const std::any& context)
{
    g_wallet_dir = gArgs.GetPathArg("-btqwallet");
    LogInfo("Bitcoin Quantum web wallet: http://<this computer>:<rpcport>%s (files in %s)\n", PREFIX, fs::PathToString(g_wallet_dir));
    RegisterHTTPHandler(PREFIX, false, [context](HTTPRequest* req, const std::string& path) { return Handle(context, req, path); });
}

void StopBTQWallet()
{
    UnregisterHTTPHandler(PREFIX, false);
}
