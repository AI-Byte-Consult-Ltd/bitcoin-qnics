// Copyright (c) 2009-2010 Satoshi Nakamoto
// Copyright (c) 2009-present The Bitcoin Core developers
// Distributed under the MIT software license, see the accompanying
// file COPYING or http://www.opensource.org/licenses/mit-license.php.

#include <pow.h>

#include <arith_uint256.h>
#include <chain.h>
#include <primitives/block.h>
#include <uint256.h>
#include <util/check.h>

#include <algorithm>
#include <cstdint>

unsigned int GetBTQNextWorkRequired(const CBlockIndex* pindexLast, const Consensus::Params& params)
{
    assert(pindexLast != nullptr);
    const int height{pindexLast->nHeight + 1};
    assert(params.BTQForkActive(height));
    // From the RandomX switch the target is in RandomX hashes: its own limit,
    // and only RandomX blocks count in the average.
    const bool randomx{params.BTQRandomXActive(height)};
    const arith_uint256 pow_limit{UintToArith256(randomx ? params.powLimitRandomX : params.powLimit)};

    // The fork block lowers the difficulty. Hash power on the new chain starts
    // near zero, so keeping Bitcoin's difficulty would stall it; starting at
    // the minimum would let the first blocks be mined almost for free. With
    // nBTQForkDifficultyDivisor the fork block needs 1/divisor of Bitcoin's
    // last difficulty (0: the minimum). Either way the fork block is invalid
    // for Bitcoin nodes (wrong nBits), so the two chains split cleanly.
    if (params.fPowNoRetargeting) return pow_limit.GetCompact();
    if (randomx && height == params.BTQRandomXHeight) return pow_limit.GetCompact();
    if (height == params.BTQForkHeight) {
        if (params.nBTQForkDifficultyDivisor <= 0) return pow_limit.GetCompact();
        arith_uint256 target;
        target.SetCompact(pindexLast->nBits);
        // Multiply in steps that cannot overflow: anything above powLimit is capped.
        if (target > pow_limit / static_cast<uint64_t>(params.nBTQForkDifficultyDivisor)) return pow_limit.GetCompact();
        target *= static_cast<uint64_t>(params.nBTQForkDifficultyDivisor);
        return target.GetCompact();
    }

    // Per-block adjustment: average target over the last `window` blocks
    // (only blocks at or above the fork height), scaled by how long those
    // blocks actually took versus the target spacing.
    const int start{randomx ? params.BTQRandomXHeight : params.BTQForkHeight};
    const int64_t window{std::min<int64_t>(params.nBTQDAAWindow, height - start)};
    const CBlockIndex* first{pindexLast->GetAncestor(pindexLast->nHeight - window)};
    assert(first);

    arith_uint256 sum_target{0};
    for (const CBlockIndex* pindex{pindexLast}; pindex != first; pindex = pindex->pprev) {
        arith_uint256 target;
        target.SetCompact(pindex->nBits);
        sum_target += target / window;
    }

    const int64_t expected_timespan{window * params.nPowTargetSpacing};
    int64_t actual_timespan{pindexLast->GetBlockTime() - first->GetBlockTime()};
    actual_timespan = std::clamp(actual_timespan, expected_timespan / 2, expected_timespan * 2);

    arith_uint256 next_target{sum_target};
    // Divide first to avoid overflow near the pow limit.
    next_target /= expected_timespan;
    next_target *= actual_timespan;
    if (next_target > pow_limit || next_target == 0) next_target = pow_limit;
    return next_target.GetCompact();
}

unsigned int GetNextWorkRequired(const CBlockIndex* pindexLast, const CBlockHeader *pblock, const Consensus::Params& params)
{
    assert(pindexLast != nullptr);
    if (params.BTQForkActive(pindexLast->nHeight + 1)) return GetBTQNextWorkRequired(pindexLast, params);

    unsigned int nProofOfWorkLimit = UintToArith256(params.powLimit).GetCompact();

    // Only change once per difficulty adjustment interval
    if ((pindexLast->nHeight+1) % params.DifficultyAdjustmentInterval() != 0)
    {
        if (params.fPowAllowMinDifficultyBlocks)
        {
            // Special difficulty rule for testnet:
            // If the new block's timestamp is more than 2* 10 minutes
            // then it MUST be a min-difficulty block.
            if (pblock->GetBlockTime() > pindexLast->GetBlockTime() + params.nPowTargetSpacing*2)
                return nProofOfWorkLimit;
            else
            {
                // Return the last non-special-min-difficulty-rules-block
                const CBlockIndex* pindex = pindexLast;
                while (pindex->pprev && pindex->nHeight % params.DifficultyAdjustmentInterval() != 0 && pindex->nBits == nProofOfWorkLimit)
                    pindex = pindex->pprev;
                return pindex->nBits;
            }
        }
        return pindexLast->nBits;
    }

    // Go back by what we want to be 14 days worth of blocks
    int nHeightFirst = pindexLast->nHeight - (params.DifficultyAdjustmentInterval()-1);
    assert(nHeightFirst >= 0);
    const CBlockIndex* pindexFirst = pindexLast->GetAncestor(nHeightFirst);
    assert(pindexFirst);

    return CalculateNextWorkRequired(pindexLast, pindexFirst->GetBlockTime(), params);
}

unsigned int CalculateNextWorkRequired(const CBlockIndex* pindexLast, int64_t nFirstBlockTime, const Consensus::Params& params)
{
    if (params.fPowNoRetargeting)
        return pindexLast->nBits;

    // Limit adjustment step
    int64_t nActualTimespan = pindexLast->GetBlockTime() - nFirstBlockTime;
    if (nActualTimespan < params.nPowTargetTimespan/4)
        nActualTimespan = params.nPowTargetTimespan/4;
    if (nActualTimespan > params.nPowTargetTimespan*4)
        nActualTimespan = params.nPowTargetTimespan*4;

    // Retarget
    const arith_uint256 bnPowLimit = UintToArith256(params.powLimit);
    arith_uint256 bnNew;

    // Special difficulty rule for Testnet4
    if (params.enforce_BIP94) {
        // Here we use the first block of the difficulty period. This way
        // the real difficulty is always preserved in the first block as
        // it is not allowed to use the min-difficulty exception.
        int nHeightFirst = pindexLast->nHeight - (params.DifficultyAdjustmentInterval()-1);
        const CBlockIndex* pindexFirst = pindexLast->GetAncestor(nHeightFirst);
        bnNew.SetCompact(pindexFirst->nBits);
    } else {
        bnNew.SetCompact(pindexLast->nBits);
    }

    bnNew *= nActualTimespan;
    bnNew /= params.nPowTargetTimespan;

    if (bnNew > bnPowLimit)
        bnNew = bnPowLimit;

    return bnNew.GetCompact();
}

// Check that on difficulty adjustments, the new difficulty does not increase
// or decrease beyond the permitted limits.
bool PermittedDifficultyTransition(const Consensus::Params& params, int64_t height, uint32_t old_nbits, uint32_t new_nbits)
{
    if (params.fPowAllowMinDifficultyBlocks) return true;
    // After the Bitcoin Quantum fork the difficulty changes every block
    // (see GetBTQNextWorkRequired), so the 2016-block bounds do not apply.
    if (height >= params.BTQForkHeight) return true;

    if (height % params.DifficultyAdjustmentInterval() == 0) {
        int64_t smallest_timespan = params.nPowTargetTimespan/4;
        int64_t largest_timespan = params.nPowTargetTimespan*4;

        const arith_uint256 pow_limit = UintToArith256(params.powLimit);
        arith_uint256 observed_new_target;
        observed_new_target.SetCompact(new_nbits);

        // Calculate the largest difficulty value possible:
        arith_uint256 largest_difficulty_target;
        largest_difficulty_target.SetCompact(old_nbits);
        largest_difficulty_target *= largest_timespan;
        largest_difficulty_target /= params.nPowTargetTimespan;

        if (largest_difficulty_target > pow_limit) {
            largest_difficulty_target = pow_limit;
        }

        // Round and then compare this new calculated value to what is
        // observed.
        arith_uint256 maximum_new_target;
        maximum_new_target.SetCompact(largest_difficulty_target.GetCompact());
        if (maximum_new_target < observed_new_target) return false;

        // Calculate the smallest difficulty value possible:
        arith_uint256 smallest_difficulty_target;
        smallest_difficulty_target.SetCompact(old_nbits);
        smallest_difficulty_target *= smallest_timespan;
        smallest_difficulty_target /= params.nPowTargetTimespan;

        if (smallest_difficulty_target > pow_limit) {
            smallest_difficulty_target = pow_limit;
        }

        // Round and then compare this new calculated value to what is
        // observed.
        arith_uint256 minimum_new_target;
        minimum_new_target.SetCompact(smallest_difficulty_target.GetCompact());
        if (minimum_new_target > observed_new_target) return false;
    } else if (old_nbits != new_nbits) {
        return false;
    }
    return true;
}

// Bypasses the actual proof of work check during fuzz testing with a simplified validation checking whether
// the most significant bit of the last byte of the hash is set.
bool CheckProofOfWork(uint256 hash, unsigned int nBits, const Consensus::Params& params)
{
    if (EnableFuzzDeterminism()) return (hash.data()[31] & 0x80) == 0;
    return CheckProofOfWorkImpl(hash, nBits, params);
}

std::optional<arith_uint256> DeriveTarget(unsigned int nBits, const uint256 pow_limit)
{
    bool fNegative;
    bool fOverflow;
    arith_uint256 bnTarget;

    bnTarget.SetCompact(nBits, &fNegative, &fOverflow);

    // Check range
    if (fNegative || bnTarget == 0 || fOverflow || bnTarget > UintToArith256(pow_limit))
        return {};

    return bnTarget;
}

bool CheckProofOfWorkImpl(uint256 hash, unsigned int nBits, const Consensus::Params& params)
{
    auto bnTarget{DeriveTarget(nBits, params.powLimit)};
    if (!bnTarget) return false;

    // Check proof of work matches claimed amount
    if (UintToArith256(hash) > bnTarget)
        return false;

    return true;
}
