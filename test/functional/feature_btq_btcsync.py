#!/usr/bin/env python3
# Copyright (c) 2026 AI Byte Consult Ltd
# Distributed under the MIT software license, see the accompanying
# file COPYING or http://www.opensource.org/licenses/mit-license.php.
"""-btcsync: download the shared history up to the block before the fork, from
peers that are already past the fork, without disconnecting or punishing them.

On mainnet -btcsync also switches to the Bitcoin P2P network; on regtest it only
turns on the history-only behaviour tested here. node0 plays a Bitcoin node
(no fork), node1 the Bitcoin Quantum node that syncs from it.
"""
from test_framework.test_framework import BitcoinTestFramework
from test_framework.util import assert_equal

FORK_HEIGHT = 110


class BTQBTCSyncTest(BitcoinTestFramework):
    def set_test_params(self):
        self.num_nodes = 2
        self.setup_clean_chain = True
        self.extra_args = [[], [f"-btqforkheight={FORK_HEIGHT}", "-btcsync"]]

    def setup_network(self):
        self.setup_nodes()  # not connected yet

    def run_test(self):
        btc, btq = self.nodes
        addr = btc.get_deterministic_priv_key().address

        self.log.info("Peer already past the fork: sync stops at the block before it")
        self.generatetoaddress(btc, FORK_HEIGHT + 40, addr, sync_fun=self.no_op)
        self.connect_nodes(1, 0)
        self.wait_until(lambda: btq.getblockcount() == FORK_HEIGHT - 1)
        assert_equal(btq.getbestblockhash(), btc.getblockhash(FORK_HEIGHT - 1))
        assert_equal(btq.getblockchaininfo()["headers"], FORK_HEIGHT - 1)

        self.log.info("New blocks past the fork are ignored and the peer stays connected")
        self.generatetoaddress(btc, 5, addr, sync_fun=self.no_op)
        # The announcement reaches node1 and is processed before this ping returns.
        btc.ping()
        self.wait_until(lambda: all(p["pingwait"] == 0 if "pingwait" in p else True for p in btc.getpeerinfo()))
        btq.syncwithvalidationinterfacequeue()
        assert_equal(btq.getblockcount(), FORK_HEIGHT - 1)
        assert_equal(len(btq.getpeerinfo()), 1)
        assert_equal(len(btc.getpeerinfo()), 1)
        assert_equal(btq.listbanned(), [])

        self.log.info("Fresh restart: same result")
        self.restart_node(1, extra_args=[f"-btqforkheight={FORK_HEIGHT}", "-btcsync"])
        self.connect_nodes(1, 0)
        btc.ping()
        self.wait_until(lambda: "pingwait" not in btc.getpeerinfo()[0])
        assert_equal(btq.getblockcount(), FORK_HEIGHT - 1)
        assert_equal(len(btq.getpeerinfo()), 1)

        self.log.info("Without -btcsync the same node follows the peer past the fork (control)")
        self.restart_node(1, extra_args=[f"-btqforkheight={FORK_HEIGHT}"])
        self.connect_nodes(1, 0)
        self.wait_until(lambda: btq.getblockcount() == btc.getblockcount())


if __name__ == '__main__':
    BTQBTCSyncTest(__file__).main()
