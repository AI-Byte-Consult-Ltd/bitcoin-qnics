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
#include <rpc/server.h>
#include <script/interpreter.h>
#include <script/quantum.h>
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

    // Witness v2 outputs are 43 bytes; anything below this as change goes to the fee instead.
    constexpr CAmount MIN_CHANGE{1000};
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
        if (value < MIN_CHANGE) return Error(req, HTTP_BAD_REQUEST, "Balance too small to pay the fee");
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
