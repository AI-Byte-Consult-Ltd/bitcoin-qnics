// Copyright (c) 2026 AI Byte Consult Ltd
// Distributed under the MIT software license, see the accompanying
// file COPYING or http://www.opensource.org/licenses/mit-license.php.

#ifndef BITCOIN_POW_RANDOMX_H
#define BITCOIN_POW_RANDOMX_H

#include <uint256.h>

#include <cstdint>

class CBlockHeader;
class CBlockIndex;
namespace Consensus { struct Params; }

/**
 * Bitcoin Qnics proof of work for ordinary computers: RandomX (the CPU
 * algorithm of Monero) from consensus.BTQRandomXHeight. The block hash, the
 * chain links and the merkle tree stay SHA-256d; only the proof of work
 * changes: RandomX(seed, 80-byte header) <= target.
 *
 * Headers that use RandomX set this version bit so that the context-free
 * header check can skip the SHA-256d proof of work; the contextual check
 * (which knows the height) then requires RandomX from the switch height and
 * SHA-256d below it, whatever the bit says.
 */
static constexpr int32_t BTQ_RANDOMX_VERSION_BIT{1 << 27};

/** Seed epochs of 2048 blocks, lagging 64 blocks (as in Monero). */
static constexpr int BTQ_RANDOMX_EPOCH{2048};
static constexpr int BTQ_RANDOMX_EPOCH_LAG{64};

inline bool BTQUsesRandomX(int32_t version) { return (version & BTQ_RANDOMX_VERSION_BIT) != 0; }

/** Height of the block whose hash is the RandomX key for a block at `height`. */
int BTQRandomXSeedHeight(int height, const Consensus::Params& params);

/** RandomX key for the block that follows pindex_prev. */
uint256 BTQRandomXSeed(const CBlockIndex* pindex_prev, const Consensus::Params& params);

/** RandomX hash of the 80-byte serialized header under the given key. */
uint256 BTQRandomXHash(const uint256& seed, const CBlockHeader& header);

/** nBits must be a valid target not above powLimitRandomX, and the RandomX hash at most that target. */
bool BTQCheckRandomXPoW(const uint256& seed, const CBlockHeader& header, const Consensus::Params& params);

#endif // BITCOIN_POW_RANDOMX_H
