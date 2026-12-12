#!/usr/bin/env python3
# Copyright (c) 2026 AI Byte Consult Ltd
# Distributed under the MIT software license, see the accompanying
# file COPYING or http://www.opensource.org/licenses/mit-license.php.
"""Bitcoin Qnics network protections: reorg depth limit and the coinbase message.

-btqmaxreorg=N: a synced node never reorganizes away more than N blocks of its
active chain; the other branch is parked (kept, visible in getchaintips) and is
followed after a restart with -btqmaxreorg=0. Short reorgs still happen.

setcoinbasetext: the next mined block whose timestamp is at or after not_before
carries the message in its coinbase; then the message is cleared.
"""
import time

from test_framework.test_framework import BitcoinTestFramework
from test_framework.util import assert_equal, assert_raises_rpc_error

LIMIT = 3


class BTQProtectTest(BitcoinTestFramework):
    def set_test_params(self):
        self.num_nodes = 3
        self.setup_clean_chain = True
        self.extra_args = [[f"-btqmaxreorg={LIMIT}"], [], []]

    def setup_network(self):
        self.setup_nodes()
        self.connect_nodes(0, 1)
        self.connect_nodes(1, 2)

    def coinbase_hex(self, node, blockhash):
        return node.getblock(blockhash, 2)["tx"][0]["vin"][0]["coinbase"]

    def run_test(self):
        n0, n1, n2 = self.nodes
        self.generate(n0, 10)

        self.log.info("A reorganization within the limit happens")
        self.disconnect_nodes(0, 1)
        self.generate(n0, 2, sync_fun=self.no_op)
        self.generate(n1, LIMIT, sync_fun=self.no_op)
        self.connect_nodes(0, 1)
        self.sync_blocks([n0, n1, n2])

        self.log.info("A deeper reorganization is refused: headers forking below the final block")
        assert "refused_fork" not in n0.getsecurityinfo()
        assert_equal(n0.getsecurityinfo()["max_reorg"], LIMIT)
        self.disconnect_nodes(0, 1)
        self.generate(n0, LIMIT + 1, sync_fun=self.no_op)
        own_tip = n0.getbestblockhash()
        fork_height = n0.getblockcount() - (LIMIT + 1)
        self.generate(n1, LIMIT + 3, sync_fun=self.no_op)
        with n0.assert_debug_log(["refused a branch that forks off"]):
            self.connect_nodes(0, 1)
            self.sync_blocks([n1, n2])
            self.wait_until(lambda: "refused_fork" in n0.getsecurityinfo())
        assert_equal(n0.getbestblockhash(), own_tip)
        info = n0.getsecurityinfo()["refused_fork"]
        assert_equal(info["fork_height"], fork_height)
        assert_equal(info["depth"], LIMIT + 1)

        self.log.info("New blocks on the other branch do not move the node either")
        self.generate(n1, 1, sync_fun=lambda: self.sync_blocks([n1, n2]))
        assert_equal(n0.getbestblockhash(), own_tip)

        self.log.info("After a restart with -btqmaxreorg=0 the node follows the most work")
        self.restart_node(0, extra_args=["-btqmaxreorg=0"])
        assert_equal(n0.getsecurityinfo(), {"max_reorg": 0})
        self.connect_nodes(0, 1)
        self.sync_blocks()

        self.log.info("setcoinbasetext refuses long or non-printable text")
        assert_raises_rpc_error(-8, "at most 80", n0.setcoinbasetext, "x" * 81)
        assert_raises_rpc_error(-8, "printable ASCII", n0.setcoinbasetext, "line\nbreak")
        assert_equal(n0.setcoinbasetext(), {"text": "", "not_before": 0})

        text = "The Test Times 03/Jan/2027 Opening of the Bitcoin Qnics network"
        self.log.info("Blocks before not_before do not carry the message")
        later = int(time.time()) + 100_000
        assert_equal(n0.setcoinbasetext(text, later), {"text": text, "not_before": later})
        h = self.generate(n0, 1)[0]
        assert text.encode().hex() not in self.coinbase_hex(n0, h)
        self.log.info("The first block at or after not_before carries it, then it is cleared")
        n0.setcoinbasetext(text, 0)
        h = self.generate(n0, 1)[0]
        assert text.encode().hex() in self.coinbase_hex(n0, h)
        assert_equal(n0.setcoinbasetext()["text"], "")
        h = self.generate(n0, 1)[0]
        assert text.encode().hex() not in self.coinbase_hex(n0, h)


if __name__ == "__main__":
    BTQProtectTest(__file__).main()
