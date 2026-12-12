#!/usr/bin/env python3
# Copyright (c) 2026 AI Byte Consult Ltd
# Distributed under the MIT software license, see the accompanying
# file COPYING or http://www.opensource.org/licenses/mit-license.php.
"""Bitcoin Qnics big blocks: 4M weight before -btqbigblockheight, 16M from it.

The limit change is a flag day at a height set in advance. A block over 4M
weight is refused below the height and accepted (and relayed) at it; a block
over 16M is refused at any height.
"""
from test_framework.blocktools import create_block, create_coinbase
from test_framework.descriptors import descsum_create
from test_framework.messages import COutPoint, CTransaction, CTxIn, CTxOut
from test_framework.script import CScript, OP_RETURN, OP_TRUE
from test_framework.test_framework import BitcoinTestFramework
from test_framework.util import assert_equal

FORK = 10
BIG = 150
PAD = 950_000  # bytes of OP_RETURN data per tx: ~3.8M weight, under the 4M tx limit


class BTQBigBlockTest(BitcoinTestFramework):
    def set_test_params(self):
        self.num_nodes = 2
        self.setup_clean_chain = True
        self.extra_args = [[f"-btqforkheight={FORK}", f"-btqbigblockheight={BIG}"]] * 2
        self.rpc_timeout = 240

    def mine(self, node, n):
        self.generatetodescriptor(node, n, descsum_create("raw(51)"))

    def big_block(self, node, spend_heights):
        tip = node.getbestblockhash()
        height = node.getblockcount() + 1
        txs = []
        for h in spend_heights:
            cb = node.getblock(node.getblockhash(h), 2)["tx"][0]
            value = int(round(cb["vout"][0]["value"] * 100_000_000))
            tx = CTransaction()
            tx.vin = [CTxIn(COutPoint(int(cb["txid"], 16), 0), b"")]
            tx.vout = [CTxOut(value - 10_000, CScript([OP_TRUE])), CTxOut(0, CScript([OP_RETURN, b"\x00" * PAD]))]
            txs.append(tx)
        coinbase = create_coinbase(height, script_pubkey=CScript([OP_TRUE]), fees=10_000 * len(txs))
        coinbase.vout[0].nValue = 0  # never claim more than the subsidy
        block = create_block(int(tip, 16), coinbase, ntime=node.getblock(tip)["time"] + 1, txlist=txs)
        block.solve()
        return block

    def run_test(self):
        node, other = self.nodes
        self.mine(node, 140)

        self.log.info("getblocktemplate shows the 4M limit before the height")
        tmpl = node.getblocktemplate({"rules": ["segwit"]})
        assert_equal(tmpl["weightlimit"], 4_000_000)
        assert_equal(tmpl["sigoplimit"], 80_000)

        self.log.info("A block over 4M weight is refused below the height")
        block = self.big_block(node, [1, 2])
        assert block.get_weight() > 4_000_000
        assert_equal(node.submitblock(block.serialize().hex()), "bad-blk-length")
        assert_equal(node.getblockcount(), 140)

        self.mine(node, BIG - 1 - 140)
        assert_equal(node.getblockcount(), BIG - 1)
        self.log.info("getblocktemplate shows the 16M limit for the next block")
        tmpl = node.getblocktemplate({"rules": ["segwit"]})
        assert_equal(tmpl["height"], BIG)
        assert_equal(tmpl["weightlimit"], 16_000_000)
        assert_equal(tmpl["sigoplimit"], 320_000)
        assert_equal(tmpl["sizelimit"], 16_000_000)

        self.log.info("A block over 16M weight is refused at the height")
        huge = self.big_block(node, [3, 4, 5, 6, 7])
        assert huge.get_weight() > 16_000_000
        assert_equal(node.submitblock(huge.serialize().hex()), "bad-blk-length")
        assert_equal(node.getblockcount(), BIG - 1)

        self.log.info("A block over 4M weight is accepted at the height and relayed")
        block = self.big_block(node, [1, 2])
        weight = block.get_weight()
        assert 4_000_000 < weight <= 16_000_000
        assert_equal(node.submitblock(block.serialize().hex()), None)
        assert_equal(node.getblockcount(), BIG)
        self.sync_blocks()
        assert_equal(other.getbestblockhash(), block.hash_hex)
        assert_equal(other.getblock(block.hash_hex)["weight"], weight)


if __name__ == "__main__":
    BTQBigBlockTest(__file__).main()
