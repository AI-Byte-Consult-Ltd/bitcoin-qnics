#!/usr/bin/env python3
# Copyright (c) 2026 AI Byte Consult Ltd
# Distributed under the MIT software license, see the accompanying
# file COPYING or http://www.opensource.org/licenses/mit-license.php.
"""Test the Bitcoin Quantum hard fork on regtest.

Nodes 0 and 1 run with -btqforkheight=FORK_HEIGHT, node 2 follows Bitcoin rules.
Checks:
- before the fork, signatures are plain Bitcoin signatures;
- when the next block is the fork block, the mempool is cleared and local
  signing switches to SIGHASH_FORKID;
- two-way replay protection: a Bitcoin-signed transaction is rejected by a
  fork node and accepted by a Bitcoin node, a fork-signed transaction is
  accepted by a fork node and rejected by a Bitcoin node;
- a block with a Bitcoin-signed transaction is invalid after the fork;
- ECDSA (P2WPKH) and Schnorr (P2TR) spends work after the fork.
"""

from decimal import Decimal

from test_framework.test_framework import BitcoinTestFramework
from test_framework.util import (
    assert_equal,
    assert_raises_rpc_error,
)

FORK_HEIGHT = 210
SIGHASH_ALL = 0x01
SIGHASH_FORKID = 0x40


class BTQForkTest(BitcoinTestFramework):
    def set_test_params(self):
        self.num_nodes = 3
        self.extra_args = [
            [f"-btqforkheight={FORK_HEIGHT}"],
            [f"-btqforkheight={FORK_HEIGHT}"],
            [],
        ]

    def skip_test_if_missing_module(self):
        self.skip_if_no_wallet()

    def input_sighash_bytes(self, node, txhex):
        """Return the hash type byte of the first signature of every input."""
        result = []
        for vin in node.decoderawtransaction(txhex)["vin"]:
            witness = vin.get("txinwitness")
            if not witness:
                # Legacy input: the signature is the first push of the scriptSig.
                script_sig = bytes.fromhex(vin["scriptSig"]["hex"])
                result.append(script_sig[script_sig[0]])
                continue
            sig = bytes.fromhex(witness[0])
            if len(witness) == 1 and len(sig) == 64:
                result.append(None)  # Schnorr signature without hash type byte
            else:
                result.append(sig[-1])
        return result

    def mine_empty_to(self, node, height, sync_fun=None):
        address = node.getnewaddress()
        while node.getblockcount() < height:
            self.generateblock(node, output=address, transactions=[], sync_fun=sync_fun)

    def run_test(self):
        fork, fork2, btc = self.nodes
        assert_equal(fork.getblockcount(), 200)

        self.log.info("Before the fork, signatures are plain Bitcoin signatures")
        txid = fork.sendtoaddress(fork2_addr := fork2.getnewaddress(address_type="bech32"), 1)
        sighashes = self.input_sighash_bytes(fork, fork.gettransaction(txid)["hex"])
        assert all(b in (None, SIGHASH_ALL) for b in sighashes), sighashes
        self.generate(fork, 1)

        self.log.info("Prepare a Bitcoin-signed transaction for the replay test")
        raw = fork.createrawtransaction([], [{fork.getnewaddress(): 2}])
        funded = fork.fundrawtransaction(raw, {"lockUnspents": True})["hex"]
        btc_signed = fork.signrawtransactionwithwallet(funded)
        assert btc_signed["complete"]
        btc_hex = btc_signed["hex"]
        assert all(b in (None, SIGHASH_ALL) for b in self.input_sighash_bytes(fork, btc_hex))

        self.log.info("A pre-fork transaction waits in all mempools")
        pending = fork.sendtoaddress(fork2_addr, 0.5)
        self.sync_mempools()
        assert pending in btc.getrawmempool()

        self.log.info("Tip one below the fork: fork nodes clear their mempool, the Bitcoin node keeps it")
        self.mine_empty_to(fork, FORK_HEIGHT - 1, sync_fun=lambda: self.sync_blocks())
        assert_equal(fork.getblockcount(), FORK_HEIGHT - 1)
        assert_equal(fork.getrawmempool(), [])
        assert_equal(fork2.getrawmempool(), [])
        assert pending in btc.getrawmempool()
        self.disconnect_nodes(1, 2)

        self.log.info("Replay protection: Bitcoin-signed transaction")
        res = fork.testmempoolaccept([btc_hex])[0]
        assert not res["allowed"]
        assert "script-verify-flag" in res["reject-reason"], res
        assert btc.testmempoolaccept([btc_hex])[0]["allowed"]

        self.log.info("Replay protection: fork-signed transaction")
        fork.lockunspent(True)
        txid = fork.sendtoaddress(fork2_addr, 3)
        fork_hex = fork.gettransaction(txid)["hex"]
        sighashes = self.input_sighash_bytes(fork, fork_hex)
        assert all(b is not None and b & SIGHASH_FORKID for b in sighashes), sighashes
        res = btc.testmempoolaccept([fork_hex])[0]
        assert not res["allowed"]
        assert "script-verify-flag" in res["reject-reason"], res

        self.log.info("Fork block contains the fork-signed transaction")
        block = self.generate(fork, 1, sync_fun=lambda: self.sync_blocks(self.nodes[:2]))[0]
        assert_equal(fork.getblockcount(), FORK_HEIGHT)
        assert txid in fork.getblock(block)["tx"]
        assert_equal(fork2.getbestblockhash(), block)

        self.log.info("A block with a Bitcoin-signed transaction is invalid after the fork")
        assert_raises_rpc_error(-25, None, self.generateblock, fork, output=fork.getnewaddress(), transactions=[btc_hex], sync_fun=self.no_op)

        self.log.info("ECDSA (P2WPKH) and Schnorr (P2TR) spends after the fork")
        tr_addr = fork2.getnewaddress(address_type="bech32m")
        fork.sendtoaddress(tr_addr, 5)
        self.generate(fork, 1, sync_fun=lambda: self.sync_blocks(self.nodes[:2]))
        utxo = next(u for u in fork2.listunspent() if u["address"] == tr_addr)
        raw = fork2.createrawtransaction([{"txid": utxo["txid"], "vout": utxo["vout"]}],
                                         [{fork.getnewaddress(): utxo["amount"] - Decimal("0.00001")}])
        signed = fork2.signrawtransactionwithwallet(raw)
        assert signed["complete"]
        witness = fork2.decoderawtransaction(signed["hex"])["vin"][0]["txinwitness"]
        sig = bytes.fromhex(witness[0])
        assert_equal(len(sig), 65)
        assert_equal(sig[-1], SIGHASH_FORKID)
        spend = fork2.sendrawtransaction(signed["hex"])

        wpkh_addr = fork2.getnewaddress(address_type="bech32")
        txid = fork2.sendtoaddress(wpkh_addr, 1)
        block = self.generate(fork2, 1, sync_fun=lambda: self.sync_blocks(self.nodes[:2]))[0]
        assert spend in fork.getblock(block)["tx"]
        assert txid in fork.getblock(block)["tx"]
        assert_equal(fork.getblockcount(), FORK_HEIGHT + 2)


if __name__ == '__main__':
    BTQForkTest(__file__).main()
