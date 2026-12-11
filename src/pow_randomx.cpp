// Copyright (c) 2026 AI Byte Consult Ltd
// Distributed under the MIT software license, see the accompanying
// file COPYING or http://www.opensource.org/licenses/mit-license.php.

#include <pow_randomx.h>

#include <arith_uint256.h>
#include <chain.h>
#include <consensus/params.h>
#include <pow.h>
#include <primitives/block.h>
#include <streams.h>
#include <sync.h>
#include <util/check.h>

#include <randomx.h>

#include <algorithm>
#include <array>
#include <cstring>
#include <memory>
#include <stdexcept>

namespace {

struct RxCache {
    uint256 seed;
    randomx_flags flags{RANDOMX_FLAG_DEFAULT};
    randomx_cache* cache{nullptr};
    RxCache() = default;
    RxCache(const RxCache&) = delete;
    RxCache& operator=(const RxCache&) = delete;
    ~RxCache() { if (cache) randomx_release_cache(cache); }
};

Mutex g_rx_mutex;
//! The two most recent keys (current and previous epoch), newest first.
std::array<std::shared_ptr<RxCache>, 2> g_rx_caches GUARDED_BY(g_rx_mutex);

std::shared_ptr<RxCache> GetCache(const uint256& seed) EXCLUSIVE_LOCKS_REQUIRED(!g_rx_mutex)
{
    LOCK(g_rx_mutex);
    for (size_t i{0}; i < g_rx_caches.size(); ++i) {
        if (g_rx_caches[i] && g_rx_caches[i]->seed == seed) {
            if (i != 0) std::swap(g_rx_caches[0], g_rx_caches[i]);
            return g_rx_caches[0];
        }
    }
    auto entry{std::make_shared<RxCache>()};
    entry->seed = seed;
    entry->flags = randomx_get_flags();
    entry->cache = randomx_alloc_cache(entry->flags);
    if (!entry->cache) {
        // JIT can be refused by the system (W^X policies): fall back to the interpreter.
        entry->flags = static_cast<randomx_flags>(entry->flags & ~RANDOMX_FLAG_JIT);
        entry->cache = randomx_alloc_cache(entry->flags);
    }
    if (!entry->cache) throw std::runtime_error("RandomX: cannot allocate the cache (256 MiB)");
    randomx_init_cache(entry->cache, seed.data(), seed.size());
    g_rx_caches[1] = std::move(g_rx_caches[0]);
    g_rx_caches[0] = entry;
    return entry;
}

//! One light-mode virtual machine per thread, re-keyed when the seed changes.
struct RxThreadVM {
    std::shared_ptr<RxCache> cache;
    randomx_vm* vm{nullptr};
    ~RxThreadVM() { if (vm) randomx_destroy_vm(vm); }
};
thread_local RxThreadVM t_rx_vm;

} // namespace

int BTQRandomXSeedHeight(int height, const Consensus::Params& params)
{
    int seed_height{height - BTQ_RANDOMX_EPOCH_LAG};
    seed_height -= seed_height % BTQ_RANDOMX_EPOCH;
    return std::max(seed_height, params.BTQRandomXHeight - 1);
}

uint256 BTQRandomXSeed(const CBlockIndex* pindex_prev, const Consensus::Params& params)
{
    const CBlockIndex* seed_block{Assert(pindex_prev)->GetAncestor(BTQRandomXSeedHeight(pindex_prev->nHeight + 1, params))};
    return Assert(seed_block)->GetBlockHash();
}

uint256 BTQRandomXHash(const uint256& seed, const CBlockHeader& header)
{
    auto cache{GetCache(seed)};
    RxThreadVM& t{t_rx_vm};
    if (t.cache != cache) {
        if (t.vm && t.cache && t.cache->flags == cache->flags) {
            randomx_vm_set_cache(t.vm, cache->cache);
        } else {
            if (t.vm) randomx_destroy_vm(t.vm);
            t.vm = randomx_create_vm(cache->flags, cache->cache, nullptr);
            if (!t.vm) throw std::runtime_error("RandomX: cannot create a virtual machine");
        }
        t.cache = cache;
    }
    DataStream ss{};
    ss << header;
    uint256 out;
    randomx_calculate_hash(t.vm, ss.data(), ss.size(), out.data());
    return out;
}

bool BTQCheckRandomXPoW(const uint256& seed, const CBlockHeader& header, const Consensus::Params& params)
{
    const auto target{DeriveTarget(header.nBits, params.powLimitRandomX)};
    if (!target) return false;
    return UintToArith256(BTQRandomXHash(seed, header)) <= *target;
}
