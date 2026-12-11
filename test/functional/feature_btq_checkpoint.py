#!/usr/bin/env python3
# Copyright (c) 2026 AI Byte Consult Ltd
# Distributed under the MIT software license, see the accompanying
# file COPYING or http://www.opensource.org/licenses/mit-license.php.
"""Bitcoin Quantum checkpoints (-btqcheckpoint on regtest, built in on mainnet).

node0 mines the honest chain A. node1, disconnected, mines a longer chain B with
more work. node0 knows a checkpoint on chain A: it must refuse chain B (headers
at the checkpoint height with another hash and headers that fork off below a
known checkpoint), while a node without the checkpoint follows the most work.
"""
from test_framework.messages import CBlockHeader, from_hex
from test_framework.p2p import P2PInterface, msg_headers
from test_framework.test_framework import BitcoinTestFramework
from test_framework.util import assert_equal, assert_raises_rpc_error

CP_HEIGHT = 5


class BTQCheckpointTest(BitcoinTestFramework):
    def set_test_params(self):
        self.num_nodes = 3
        self.setup_clean_chain = True

    def setup_network(self):
        self.setup_nodes()  # not connected

    def header(self, node, height):
        return from_hex(CBlockHeader(), node.getblockheader(node.getblockhash(height), False))

    def run_test(self):
        a, b, plain = self.nodes
        self.generatetoaddress(a, 10, a.get_deterministic_priv_key().address, sync_fun=self.no_op)
        self.generatetoaddress(b, 20, b.get_deterministic_priv_key().address, sync_fun=self.no_op)
        assert a.getblockhash(1) != b.getblockhash(1)
        cp_hash = a.getblockhash(CP_HEIGHT)
        tip_a = a.getbestblockhash()

        self.log.info("Bad checkpoint argument is refused")
        a.stop_node()
        a.assert_start_raises_init_error(["-btqcheckpoint=5"], "Error: Invalid -btqcheckpoint (5), expected <height>:<hash>.")
        self.start_node(0, [f"-btqcheckpoint={CP_HEIGHT}:{cp_hash}"])

        self.log.info("Headers that fork off below a known checkpoint are refused, the sender is dropped")
        peer = a.add_p2p_connection(P2PInterface())
        peer.send_without_ping(msg_headers([self.header(b, h) for h in range(1, CP_HEIGHT + 1)]))
        peer.wait_for_disconnect()
        assert_equal(a.getbestblockhash(), tip_a)
        assert_equal(a.getblockchaininfo()["headers"], 10)
        assert_raises_rpc_error(-25, "bad-fork-prior-to-btq-checkpoint", a.submitheader, b.getblockheader(b.getblockhash(2), False))

        self.log.info("node0 stays on chain A after meeting the longer chain B")
        self.connect_nodes(0, 1)
        self.connect_nodes(1, 2)
        # node2 (no checkpoint) follows the most work: chain B.
        self.wait_until(lambda: plain.getbestblockhash() == b.getbestblockhash())
        a.ping()
        assert_equal(a.getbestblockhash(), tip_a)
        assert all(t["hash"] != b.getbestblockhash() for t in a.getchaintips())

        self.log.info("The checkpoint is enforced at its own height too (fresh node)")
        plain.stop_node()
        self.start_node(2, [f"-btqcheckpoint={CP_HEIGHT}:{cp_hash}", "-reindex"])
        self.wait_until(lambda: plain.getblockcount() == CP_HEIGHT - 1)
        assert_equal(plain.getblockhash(CP_HEIGHT - 1), b.getblockhash(CP_HEIGHT - 1))
        # Block 5 of chain B is refused at its own height, so chain B stops at 4.
        assert_raises_rpc_error(-25, "bad-btq-checkpoint", plain.submitheader, b.getblockheader(b.getblockhash(CP_HEIGHT), False))
        assert_equal(plain.getblockcount(), CP_HEIGHT - 1)


if __name__ == '__main__':
    BTQCheckpointTest(__file__).main()
