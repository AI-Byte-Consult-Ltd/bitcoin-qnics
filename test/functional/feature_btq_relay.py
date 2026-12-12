#!/usr/bin/env python3
# Copyright (c) 2026 AI Byte Consult Ltd
# Distributed under the MIT software license, see the accompanying
# file COPYING or http://www.opensource.org/licenses/mit-license.php.
"""BTQ block relay (contrib/btq-explorer/relay): blocks of a node that accepts
no connections reach a second node over the token-protected HTTP relay, and
so do its unconfirmed transactions."""
import hashlib
import os
import subprocess
import sys
import time
import urllib.parse
import urllib.request

from test_framework.test_framework import BitcoinTestFramework
from test_framework.util import assert_equal, p2p_port
from test_framework.wallet import MiniWallet


class BTQRelayTest(BitcoinTestFramework):
    def set_test_params(self):
        self.num_nodes = 2
        self.setup_clean_chain = True
        self.extra_args = [["-btqforkheight=1", "-btqquantumheight=1"]] * 2

    def setup_network(self):
        self.setup_nodes()   # the two nodes are NOT connected

    def run_test(self):
        miner, server = self.nodes
        addr = miner.createquantumkey()["address"]
        wallet = MiniWallet(miner)
        self.generate(wallet, 2, sync_fun=self.no_op)
        self.generatetoaddress(miner, 110, addr, sync_fun=self.no_op)
        assert_equal(server.getblockcount(), 0)

        relay = os.path.join(self.config["environment"]["SRCDIR"], "contrib", "btq-explorer", "relay")
        token = os.path.join(self.options.tmpdir, "token.txt")
        with open(token, "w") as f:
            f.write("t" * 40)
        port = p2p_port(6)
        srv = subprocess.Popen([sys.executable, os.path.join(relay, "btq_relay_server.py"),
                                "--datadir", os.path.join(server.datadir_path, "regtest"),
                                "--rpcurl", f"http://127.0.0.1:{urllib.parse.urlparse(server.url).port}/",
                                "--token-sha256", hashlib.sha256(b"t" * 40).hexdigest(), "--port", str(port)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        push = None
        try:
            time.sleep(1)
            self.log.info("Requests without the token are refused")
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/relay/height", timeout=10)
                raise AssertionError("no 401")
            except urllib.error.HTTPError as e:
                assert_equal(e.code, 401)

            self.log.info("The pusher brings the server to the miner's tip")
            push = subprocess.Popen([sys.executable, os.path.join(relay, "btq_relay_push.py"),
                                     "--datadir", os.path.join(miner.datadir_path, "regtest"),
                                     "--rpcurl", f"http://127.0.0.1:{urllib.parse.urlparse(miner.url).port}/",
                                     "--server", f"http://127.0.0.1:{port}", "--token-file", token, "--interval", "1"],
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self.wait_until(lambda: server.getbestblockhash() == miner.getbestblockhash(), timeout=60)

            self.log.info("New blocks follow")
            self.generatetoaddress(miner, 3, addr, sync_fun=self.no_op)
            self.wait_until(lambda: server.getbestblockhash() == miner.getbestblockhash(), timeout=60)
            assert_equal(server.getblockcount(), 115)

            self.log.info("Unconfirmed transactions reach the server's mempool")
            txid = wallet.send_self_transfer(from_node=miner)["txid"]
            self.wait_until(lambda: txid in server.getrawmempool(), timeout=60)
            self.generatetoaddress(miner, 1, addr, sync_fun=self.no_op)
            self.wait_until(lambda: server.getbestblockhash() == miner.getbestblockhash(), timeout=60)
            assert_equal(server.getrawmempool(), [])
        finally:
            for p in (push, srv):
                if p:
                    p.terminate()
                    p.wait(timeout=10)


if __name__ == "__main__":
    BTQRelayTest(__file__).main()
