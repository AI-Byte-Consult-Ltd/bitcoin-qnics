// Copyright (c) 2026 AI Byte Consult Ltd
// Distributed under the MIT software license, see the accompanying
// file COPYING or http://www.opensource.org/licenses/mit-license.php.

#ifndef BITCOIN_BTQWALLET_H
#define BITCOIN_BTQWALLET_H

#include <any>

/**
 * Bitcoin Quantum web wallet bridge (-btqwallet=<dir>).
 *
 * Serves the browser wallet in <dir> under /btqwallet/ and a small public JSON
 * API next to it: chain info, address of a quantum public key, the coins of a
 * bc1z address, an unsigned spend with the sighash of every input, and the
 * broadcast of that spend once the browser has signed it. No key ever reaches
 * the node: the browser derives the ML-DSA-44 key pair and signs by itself.
 * See doc/bitcoin-quantum-wallet.md.
 */
void StartBTQWallet(const std::any& context);
void StopBTQWallet();

#endif // BITCOIN_BTQWALLET_H
