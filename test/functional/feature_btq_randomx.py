#!/usr/bin/env python3
# Copyright (c) 2026 AI Byte Consult Ltd
# Distributed under the MIT software license, see the accompanying
# file COPYING or http://www.opensource.org/licenses/mit-license.php.
"""Bitcoin Qnics RandomX proof of work (-btqrandomxheight on regtest).

Below the switch height blocks use SHA-256d; from it they carry the RandomX
version bit, the difficulty resets to the RandomX limit and the nonce must
give a RandomX hash under the target (key = hash of the seed block). A second
node syncs the chain over P2P, so headers and blocks are validated with
RandomX; a node restart reloads the block index.
"""
import threading

from test_framework.authproxy import AuthServiceProxy, JSONRPCException
from test_framework.messages import CBlock, CBlockHeader, from_hex
from test_framework.test_framework import BitcoinTestFramework
from test_framework.util import assert_equal

FORK = 50
RX = 120
RX_BIT = 1 << 27


class BTQRandomXTest(BitcoinTestFramework):
    def set_test_params(self):
        self.num_nodes = 2
        self.setup_clean_chain = True
        self.extra_args = [[f"-btqforkheight={FORK}", f"-btqrandomxheight={RX}"]] * 2

    def run_test(self):
        node, other = self.nodes
        addr = node.get_deterministic_priv_key().address

        self.log.info("SHA-256d below the switch height")
        self.generatetoaddress(node, RX - 1, addr)
        assert_equal(node.getblockheader(node.getbestblockhash())["version"] & RX_BIT, 0)

        self.log.info("RandomX from the switch height: version bit and RandomX difficulty")
        self.generatetoaddress(node, 15, addr)
        for h in (RX, RX + 14):
            hdr = node.getblockheader(node.getblockhash(h))
            assert hdr["version"] & RX_BIT, h
            assert_equal(hdr["bits"], "207fffff")
        assert_equal(other.getbestblockhash(), node.getbestblockhash())

        self.log.info("A wrong RandomX nonce is refused (headers only, the chain does not move)")
        good = from_hex(CBlock(), self.generateblock(node, addr, [], submit=False, sync_fun=self.no_op)["hex"])
        refused = False
        for nonce in range(1, 200):
            hdr = CBlockHeader(good)
            hdr.nNonce = (good.nNonce + nonce) & 0xffffffff
            try:
                node.submitheader(hdr.serialize().hex())
            except JSONRPCException as e:
                assert_equal(e.error["message"], "high-hash")
                refused = True
                break
        assert refused

        self.log.info("A RandomX header without the version bit is refused")
        # Without the bit the context-free SHA-256d check runs first (half the
        # nonces pass it on regtest); those that pass must hit the RandomX rule.
        seen = set()
        for nonce in range(200):
            hdr = CBlockHeader(good)
            hdr.nVersion &= ~RX_BIT
            hdr.nNonce = nonce
            try:
                node.submitheader(hdr.serialize().hex())
                raise AssertionError("header without the RandomX bit accepted")
            except JSONRPCException as e:
                seen.add(e.error["message"])
            if "bad-randomx-version" in seen:
                break
        assert seen <= {"high-hash", "bad-randomx-version"}, seen
        assert "bad-randomx-version" in seen

        self.log.info("The good block is accepted and both nodes follow it")
        assert_equal(node.submitblock(good.serialize().hex()), None)
        self.sync_blocks()
        height = node.getblockcount()

        self.log.info("Restart: the block index with RandomX blocks loads again")
        self.restart_node(1, extra_args=self.extra_args[1])
        assert_equal(other.getblockcount(), height)
        self.connect_nodes(0, 1)
        self.generatetoaddress(node, 3, addr)
        assert_equal(other.getblockcount(), height + 3)

        self.log.info("Each generatetoaddress call mines its own block: a random extra nonce in the coinbase")
        sigs = set()
        for h in range(height + 1, height + 4):
            cb = node.getblock(node.getblockhash(h), 2)["tx"][0]["vin"][0]["coinbase"]
            assert_equal(cb[-18:-16], "08")  # last push: 8 random bytes
            sigs.add(cb[-16:])
        assert_equal(len(sigs), 3)

        self.log.info("Parallel generatetoaddress calls mine their blocks and each block is flushed")
        start = node.getblockcount()
        results = []
        threads = []
        rpcs = [AuthServiceProxy(node.url, timeout=600) for _ in range(3)]
        for rpc in rpcs:
            t = threading.Thread(target=lambda r=rpc: results.append(r.generatetoaddress(8, addr)))
            t.start()
            threads.append(t)
        for t in threads:
            t.join()
        found = [h for r in results for h in r]
        assert_equal(len(found), 24)
        # On regtest a RandomX block is found at the first hash, so two calls can
        # still find a block at the same height at the same moment; on mainnet the
        # stale check before each hash stops the search on an old tip.
        assert node.getblockcount() >= start + 12
        tip = node.getblockcount()
        node.process.kill()  # a crash: no shutdown flush
        node.process.wait()
        node.running = False
        node.rpc_connected = False
        node.rpc = None
        self.start_node(0, extra_args=self.extra_args[0])
        assert_equal(node.getblockcount(), tip)  # every mined block was already on disk


if __name__ == '__main__':
    BTQRandomXTest(__file__).main()
