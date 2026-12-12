// Copyright (c) 2026 AI Byte Consult Ltd
// Distributed under the MIT software license, see the accompanying
// file COPYING or http://www.opensource.org/licenses/mit-license.php.

// Bitcoin Quantum hard fork: difficulty reset/adjustment and replay protection.

#include <arith_uint256.h>
#include <chain.h>
#include <chainparams.h>
#include <consensus/consensus.h>
#include <key.h>
#include <node/mempool_args.h>
#include <policy/policy.h>
#include <pow.h>
#include <txmempool.h>
#include <kernel/mempool_options.h>
#include <pow_randomx.h>
#include <randomx.h>
#include <rpc/util.h>
#include <primitives/transaction.h>
#include <script/interpreter.h>
#include <script/script.h>
#include <script/sign.h>
#include <script/signingprovider.h>
#include <test/util/setup_common.h>
#include <util/chaintype.h>
#include <util/fs.h>
#include <util/strencodings.h>
#include <validation.h>

#include <cstdio>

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
    BOOST_CHECK_EQUAL(params->GetConsensus().BTQForkHeight, 979500);
    BOOST_CHECK(!params->GetConsensus().BTQForkActive(979499));
    BOOST_CHECK(params->GetConsensus().BTQForkActive(979500));
    // Test networks are not forked.
    for (const auto chain : {ChainType::TESTNET, ChainType::TESTNET4, ChainType::SIGNET, ChainType::REGTEST}) {
        BOOST_CHECK(!CreateChainParams(*m_node.args, chain)->GetConsensus().BTQForkActive(1'000'000'000));
    }
}

BOOST_AUTO_TEST_CASE(mainnet_big_blocks_from_980000)
{
    const auto& c = CreateChainParams(*m_node.args, ChainType::MAIN)->GetConsensus();
    BOOST_CHECK_EQUAL(c.BTQBigBlockHeight, 980000);
    BOOST_CHECK_EQUAL(c.MaxBlockWeight(979999), 4'000'000u);
    BOOST_CHECK_EQUAL(c.MaxBlockSigOpsCost(979999), 80'000);
    BOOST_CHECK_EQUAL(c.MaxBlockWeight(980000), 16'000'000u);
    BOOST_CHECK_EQUAL(c.MaxBlockSigOpsCost(980000), 320'000);
    BOOST_CHECK_EQUAL(c.MaxBlockWeight(980000), MAX_BLOCK_WEIGHT_BTQ);
    BOOST_CHECK(MAX_BLOCK_SERIALIZED_SIZE >= MAX_BLOCK_WEIGHT_BTQ / WITNESS_SCALE_FACTOR);
    // Bitcoin and the test networks keep 4M at every height.
    for (const auto chain : {ChainType::TESTNET, ChainType::TESTNET4, ChainType::SIGNET, ChainType::REGTEST, ChainType::BTQTEST}) {
        const auto& t = CreateChainParams(*m_node.args, chain)->GetConsensus();
        BOOST_CHECK_EQUAL(t.MaxBlockWeight(1'000'000'000), MAX_BLOCK_WEIGHT);
        BOOST_CHECK_EQUAL(t.MaxBlockSigOpsCost(1'000'000'000), MAX_BLOCK_SIGOPS_COST);
    }
}

BOOST_AUTO_TEST_CASE(mainnet_relay_fee_and_quantum_dust)
{
    // 1 sat/vB minimum relay fee on mainnet, Bitcoin's 0.1 sat/vB elsewhere.
    for (const auto chain : {ChainType::MAIN, ChainType::REGTEST}) {
        const auto params{CreateChainParams(*m_node.args, chain)};
        ArgsManager args;
        CTxMemPool::Options opts;
        BOOST_REQUIRE(ApplyArgsManOptions(args, *params, opts));
        const CAmount expected{chain == ChainType::MAIN ? 1000 : 100};
        BOOST_CHECK_EQUAL(opts.min_relay_feerate.GetFeePerK(), expected);
        BOOST_CHECK_EQUAL(opts.incremental_relay_feerate.GetFeePerK(), expected);
    }
    // Spending a quantum output needs ~975 vB, so its dust limit is higher.
    const CFeeRate dust{DUST_RELAY_TX_FEE};
    CScript quantum;
    quantum << OP_2 << std::vector<unsigned char>(32, 0x11);
    BOOST_CHECK_EQUAL(GetDustThreshold(CTxOut{0, quantum}, dust), 3054);
    CScript p2wpkh;
    p2wpkh << OP_0 << std::vector<unsigned char>(20, 0x11);
    BOOST_CHECK_EQUAL(GetDustThreshold(CTxOut{0, p2wpkh}, dust), 294);
}

BOOST_AUTO_TEST_CASE(difficulty_reset_and_adjustment)
{
    auto consensus = CreateChainParams(*m_node.args, ChainType::MAIN)->GetConsensus();
    consensus.BTQForkHeight = 2016 * 3 + 5; // not a 2016-block retarget boundary
    const uint32_t btc_bits{0x17027ef1}; // a realistic recent Bitcoin difficulty
    const uint32_t pow_limit_bits{UintToArith256(consensus.powLimit).GetCompact()};

    // Mainnet fork block: 1/1000 of Bitcoin's difficulty (target x1000), and not a
    // Bitcoin-valid transition.
    BOOST_CHECK_EQUAL(consensus.nBTQForkDifficultyDivisor, 0); // mainnet: minimum (laptop launch)
    consensus.nBTQForkDifficultyDivisor = 1000;
    auto blocks = MakeChain(consensus.BTQForkHeight, consensus.nPowTargetSpacing, btc_bits);
    arith_uint256 btc_target, fork_target;
    btc_target.SetCompact(btc_bits);
    fork_target.SetCompact(GetNextWorkRequired(&blocks.back(), nullptr, consensus));
    BOOST_CHECK(fork_target <= btc_target * 1000);
    BOOST_CHECK(fork_target > btc_target * 999); // compact rounding only
    BOOST_CHECK(PermittedDifficultyTransition(consensus, consensus.BTQForkHeight, btc_bits, fork_target.GetCompact()));
    // Near the minimum difficulty the fork target is capped at powLimit.
    blocks.back().nBits = 0x1c00ffff;
    BOOST_CHECK_EQUAL(GetNextWorkRequired(&blocks.back(), nullptr, consensus), pow_limit_bits);
    blocks.back().nBits = btc_bits;
    // Divisor 0: reset to the minimum (test networks).
    consensus.nBTQForkDifficultyDivisor = 0;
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

BOOST_AUTO_TEST_CASE(randomx_vendored_library_vector)
{
    // Upstream RandomX test vector (tevador/RandomX src/tests/tests.cpp, test a):
    // key "test key 000", input "This is a test".
    const randomx_flags flags{RANDOMX_FLAG_DEFAULT};
    randomx_cache* cache{randomx_alloc_cache(flags)};
    BOOST_REQUIRE(cache);
    const std::string key{"test key 000"}, input{"This is a test"};
    randomx_init_cache(cache, key.data(), key.size());
    randomx_vm* vm{randomx_create_vm(flags, cache, nullptr)};
    BOOST_REQUIRE(vm);
    unsigned char out[RANDOMX_HASH_SIZE];
    randomx_calculate_hash(vm, input.data(), input.size(), out);
    BOOST_CHECK_EQUAL(HexStr(out), "639183aae1bf4c9a35884cb46b09cad9175f04efd7684e7262a0ac1c2f0b4e3f");
    randomx_destroy_vm(vm);
    randomx_release_cache(cache);

    // Our wrapper (JIT if available) gives the same result as the interpreter
    // for a header, and a different key gives a different hash.
    CBlockHeader header;
    header.nVersion = BTQ_RANDOMX_VERSION_BIT;
    header.nTime = 1765500000;
    header.nBits = 0x1f0fffff;
    header.nNonce = 42;
    const uint256 seed_a{uint256::ONE}, seed_b{};
    const uint256 h1{BTQRandomXHash(seed_a, header)};
    BOOST_CHECK(h1 == BTQRandomXHash(seed_a, header));
    BOOST_CHECK(h1 != BTQRandomXHash(seed_b, header));
    BOOST_CHECK(h1 != header.GetHash());

    // The miner's full mode (2 GiB dataset) gives exactly the validation hash;
    // without the memory it falls back to light mode, same result.
    for (uint32_t nonce : {42u, 43u, 1000000u}) {
        header.nNonce = nonce;
        BOOST_CHECK(BTQRandomXMiningHash(seed_a, header) == BTQRandomXHash(seed_a, header));
    }
    header.nNonce = 42;
    BOOST_CHECK(BTQRandomXMiningHash(seed_b, header) == BTQRandomXHash(seed_b, header)); // new key: dataset rebuilt
    BTQRandomXSetMiningFullMem(false);
    BOOST_CHECK(BTQRandomXMiningHash(seed_a, header) == h1);
    BTQRandomXSetMiningFullMem(true);
}

BOOST_AUTO_TEST_CASE(randomx_difficulty_and_seed)
{
    auto consensus = CreateChainParams(*m_node.args, ChainType::MAIN)->GetConsensus();
    BOOST_CHECK_EQUAL(consensus.BTQRandomXHeight, 979650); // owner's choice 2026-12-12
    consensus.BTQForkHeight = 100;
    consensus.BTQRandomXHeight = 300;
    const arith_uint256 rx_limit{UintToArith256(consensus.powLimitRandomX)};
    const uint32_t sha_bits{0x1c00ffff};

    // The switch block resets to the RandomX limit.
    auto blocks = MakeChain(300, consensus.nPowTargetSpacing, sha_bits);
    BOOST_CHECK_EQUAL(GetNextWorkRequired(&blocks.back(), nullptr, consensus), rx_limit.GetCompact());

    // Right after it only RandomX blocks count: fast first block halves the target,
    // the SHA-256d targets before the switch do not drag it down.
    blocks = MakeChain(301, consensus.nPowTargetSpacing / 10, sha_bits);
    blocks.back().nBits = rx_limit.GetCompact();
    arith_uint256 next;
    next.SetCompact(GetNextWorkRequired(&blocks.back(), nullptr, consensus));
    BOOST_CHECK(next < rx_limit);
    BOOST_CHECK(next >= rx_limit / 2 - rx_limit / 1000);

    // Seed epochs: switch-1 until the first epoch boundary + lag.
    BOOST_CHECK_EQUAL(BTQRandomXSeedHeight(300, consensus), 299);
    BOOST_CHECK_EQUAL(BTQRandomXSeedHeight(2048 + 63, consensus), 299);
    BOOST_CHECK_EQUAL(BTQRandomXSeedHeight(2048 + 64, consensus), 2048);
    BOOST_CHECK_EQUAL(BTQRandomXSeedHeight(4096 + 100, consensus), 4096);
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

BOOST_AUTO_TEST_CASE(test_network_params)
{
    const auto params = CreateChainParams(*m_node.args, ChainType::BTQTEST);
    const Consensus::Params& c{params->GetConsensus()};
    BOOST_CHECK(c.hashGenesisBlock == uint256{"0000077759509873482694613ad9106fd1b790a1e94859d6824a3e9d4d2e4895"});
    BOOST_CHECK(CheckProofOfWork(c.hashGenesisBlock, params->GenesisBlock().nBits, c));
    BOOST_CHECK_EQUAL(c.BTQForkHeight, 1);
    BOOST_CHECK_EQUAL(c.BTQQuantumHeight, 1);
    BOOST_CHECK(BTQScriptFlags(c, 1) & SCRIPT_VERIFY_QUANTUM);
    const MessageStartChars magic{0xb7, 0x51, 0x74, 0x71};
    BOOST_CHECK(params->MessageStart() == magic);
    BOOST_CHECK_EQUAL(params->GetDefaultPort(), 18433);
    BOOST_CHECK_EQUAL(params->Bech32HRP(), "tq");
    BOOST_CHECK(GetNetworkForMagic(magic) == ChainType::BTQTEST);
    BOOST_CHECK(ChainTypeFromString("btqtest") == ChainType::BTQTEST);
}

BOOST_AUTO_TEST_CASE(btcsync_uses_bitcoin_network_only)
{
    const MessageStartChars btq_magic{0xbf, 0x71, 0xa4, 0xd5};
    const MessageStartChars btc_magic{0xf9, 0xbe, 0xb4, 0xd9};
    const auto own{CChainParams::Main({})};
    BOOST_CHECK(own->NetMessageStart() == btq_magic);
    BOOST_CHECK(own->MessageStart() == btq_magic);
    CChainParams::MainNetOptions opts{};
    opts.bitcoin_network = true;
    const auto sync{CChainParams::Main(opts)};
    // P2P speaks Bitcoin's protocol, storage keeps Bitcoin Quantum's magic, so
    // block files written during -btcsync are read normally afterwards.
    BOOST_CHECK(sync->NetMessageStart() == btc_magic);
    BOOST_CHECK(sync->MessageStart() == btq_magic);
    BOOST_CHECK_EQUAL(sync->GetDefaultPort(), 8333);
    BOOST_CHECK(!sync->DNSSeeds().empty());
    BOOST_CHECK(!sync->FixedSeeds().empty());
    // Consensus is identical.
    BOOST_CHECK_EQUAL(sync->GetConsensus().BTQForkHeight, own->GetConsensus().BTQForkHeight);
    BOOST_CHECK(sync->GetConsensus().hashGenesisBlock == own->GetConsensus().hashGenesisBlock);
}

BOOST_AUTO_TEST_CASE(mainnet_network_identity)
{
    const auto params = CreateChainParams(*m_node.args, ChainType::MAIN);
    const MessageStartChars btq_magic{0xbf, 0x71, 0xa4, 0xd5};
    BOOST_CHECK(params->MessageStart() == btq_magic);
    BOOST_CHECK_EQUAL(params->GetDefaultPort(), 8433);
    BOOST_CHECK(params->DNSSeeds().empty());
    BOOST_CHECK(params->FixedSeeds().empty());
    // Genesis (and so the whole pre-fork history) is Bitcoin's.
    BOOST_CHECK_EQUAL(params->GetConsensus().hashGenesisBlock.GetHex(), "000000000019d6689c085ae165831e934ff763ae46a2a6c172b3f1b60a8ce26f");
}

BOOST_FIXTURE_TEST_CASE(import_bitcoin_block_file, TestingSetup)
{
    // A Bitcoin block file (magic f9beb4d9) with Bitcoin block 1, preceded by junk.
    const std::vector<unsigned char> block1{ParseHex("010000006fe28c0ab6f1b372c1a6a246ae63f74f931e8365e15a089c68d6190000000000982051fd1e4ba744bbbe680e1fee14677ba1a3c3540bf7b1cdb606e857233e0e61bc6649ffff001d01e362990101000000010000000000000000000000000000000000000000000000000000000000000000ffffffff0704ffff001d0104ffffffff0100f2052a0100000043410496b538e853519c726a2c91e61ec11600ae1390813a627c66fb8be7947be63c52da7589379515d4e0a604f8141781e62294721166bf621e73a82cbf2342c858eeac00000000")};
    const fs::path path{m_args.GetDataDirBase() / "btc_blk.dat"};
    {
        AutoFile out{fsbridge::fopen(path, "wb")};
        const std::vector<unsigned char> junk{0xf9, 0x00, 0xbf, 0x71, 0x12};
        out.write(std::as_bytes(std::span{junk}));
        const std::vector<unsigned char> magic{0xf9, 0xbe, 0xb4, 0xd9};
        out.write(std::as_bytes(std::span{magic}));
        out << uint32_t(block1.size());
        out.write(std::as_bytes(std::span{block1}));
        BOOST_REQUIRE_EQUAL(out.fclose(), 0);
    }
    AutoFile in{fsbridge::fopen(path, "rb")};
    m_node.chainman->LoadExternalBlockFile(in);
    BlockValidationState state;
    BOOST_CHECK(m_node.chainman->ActiveChainstate().ActivateBestChain(state));
    LOCK(cs_main);
    BOOST_CHECK_EQUAL(m_node.chainman->ActiveChain().Height(), 1);
    BOOST_CHECK_EQUAL(m_node.chainman->ActiveChain().Tip()->GetBlockHash().GetHex(), "00000000839a8e6886ab5951d76f411475428afc90947ee320161bbf18eb6048");
}

BOOST_AUTO_TEST_CASE(rpc_target_of_randomx_block)
{
    // getblockheader/getblock/getmininginfo report a block's target through
    // GetTarget(); a RandomX block's nBits lies above the SHA-256 powLimit.
    const auto& consensus{Params().GetConsensus()};
    CBlockIndex index;
    index.nHeight = consensus.BTQRandomXHeight;
    index.nBits = UintToArith256(consensus.powLimitRandomX).GetCompact();
    BOOST_CHECK(GetTarget(index, consensus.powLimit) == ArithToUint256(arith_uint256{}.SetCompact(index.nBits)));
    // A SHA-256 block keeps the SHA-256 limit.
    index.nHeight = consensus.BTQRandomXHeight - 1;
    index.nBits = UintToArith256(consensus.powLimit).GetCompact();
    BOOST_CHECK(GetTarget(index, consensus.powLimit) == ArithToUint256(arith_uint256{}.SetCompact(index.nBits)));
}

BOOST_AUTO_TEST_SUITE_END()
