#!/usr/bin/env python3
# Copyright (c) 2026 AI Byte Consult Ltd
# Distributed under the MIT software license, see the accompanying
# file COPYING or http://www.opensource.org/licenses/mit-license.php.
"""BTQ Explorer (contrib/btq-explorer) against a regtest node.

Runs the explorer as a separate process, lets it index the BTQ blocks and
checks the home, block, transaction, address and search pages and the JSON
API, including a quantum (witness v2) address.
"""
import importlib.util
import json
import os
import subprocess
import sys
import time
import urllib.request
import urllib.parse

from test_framework.test_framework import BitcoinTestFramework
from test_framework.util import assert_equal, p2p_port


class BTQExplorerTest(BitcoinTestFramework):
    def set_test_params(self):
        self.num_nodes = 1
        self.setup_clean_chain = True
        self.extra_args = [["-btqforkheight=1", "-btqquantumheight=1"]]

    def get(self, path):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{self.port}{path}", timeout=30) as r:
                return r.status, r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode()

    def wait_api(self, path, pred, timeout=120):
        end = time.time() + timeout
        while time.time() < end:
            try:
                j = json.loads(self.get(path)[1])
                if pred(j):
                    return j
            except Exception:
                pass
            time.sleep(0.5)
        raise AssertionError(f"timeout waiting for {path}")

    def test_dead_branches(self, script):
        """Which side branches are worth a warning, against a fake node."""
        spec = importlib.util.spec_from_file_location("btq_explorer", script)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        now, day = int(time.time()), 86400

        class FakeRPC:
            def __init__(self):
                self.tips = []

            def call(self, method, *params):
                if method == "getchaintips":
                    return self.tips
                if method == "getblockheader":
                    age = next(t["age"] for t in self.tips if t["hash"] == params[0])
                    if age is None:
                        raise RuntimeError("no header")
                    return {"time": now - age}
                return {}

        class Indexer:
            tip = 1000

        def branch(name, height, age):
            return {"hash": name, "height": height, "branchlen": 2, "status": "valid-fork", "age": age}

        def warned(app):
            app._alerts = None  # drop the 60 s cache
            return [a["id"] for a in app.alerts()]

        def new_app(*tips):
            rpc = FakeRPC()
            rpc.tips = list(tips)
            return mod.App(rpc, None, Indexer(), None)

        assert_equal(warned(new_app(branch("dead", 992, 3 * day))), [])
        assert_equal(warned(new_app(branch("edge", 994, 3 * day))), [])
        assert_equal(warned(new_app(branch("near", 995, 3 * day))), ["tip:near"])
        assert_equal(warned(new_app(branch("fresh", 992, 3600))), ["tip:fresh"])
        assert_equal(warned(new_app(branch("unknown", 992, None))), ["tip:unknown"])
        # a dead branch that grows again warns, even if its new block carries an old time
        app = new_app(branch("dead", 991, 3 * day))
        assert_equal(warned(app), [])
        app.rpc.tips = [branch("grown", 992, 3 * day)]
        assert_equal(warned(app), ["tip:grown"])
        assert_equal(warned(app), ["tip:grown"])

    def run_test(self):
        self.log.info("Old side branches that stopped growing are not a warning")
        self.test_dead_branches(os.path.join(self.config["environment"]["SRCDIR"], "contrib", "btq-explorer", "btq_explorer.py"))

        node = self.nodes[0]
        key = node.createquantumkey()
        qaddr = key["address"]
        assert qaddr.startswith("bqnrt1z")
        legacy = "bcrt1qjqmxmkpmxt80xz4y3746zgt0q3u3ferr34acd5"   # P2WPKH, no key needed to mine to it
        self.generatetoaddress(node, 5, qaddr)
        self.generatetoaddress(node, 3, legacy)
        height = node.getblockcount()

        script = os.path.join(self.config["environment"]["SRCDIR"], "contrib", "btq-explorer", "btq_explorer.py")
        self.port = p2p_port(5)
        url = urllib.parse.urlparse(node.url)
        datadir = os.path.join(node.datadir_path, "regtest")
        db = os.path.join(self.options.tmpdir, "explorer.sqlite")
        proc = subprocess.Popen([sys.executable, script, "--datadir", datadir, "--rpcurl", f"http://127.0.0.1:{url.port}/",
                                 "--port", str(self.port), "--db", db, "--fork-height", "1", "--hrp", "bcrt"],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            self.log.info("Indexer catches up with the node")
            self.wait_api("/api/status", lambda j: j.get("blocks") == height and j.get("indexer") == "synced")

            self.log.info("Home, block and transaction pages")
            code, page = self.get("/")
            assert_equal(code, 200)
            assert "BQN Explorer" in page and "not affiliated with Bitcoin Core" in page
            assert 'href="/favicon.ico"' in page and 'href="/favicon.svg"' in page

            self.log.info("Favicon and logo files")
            for path, ctype, magic in (("/favicon.ico", "image/x-icon", b"\x00\x00\x01\x00"),
                                       ("/favicon.svg", "image/svg+xml", b"<svg"),
                                       ("/favicon-32.png", "image/png", b"\x89PNG"),
                                       ("/apple-touch-icon.png", "image/png", b"\x89PNG"),
                                       ("/icon-192.png", "image/png", b"\x89PNG")):
                with urllib.request.urlopen(f"http://127.0.0.1:{self.port}{path}", timeout=30) as r:
                    assert_equal(r.status, 200)
                    assert_equal(r.headers["Content-Type"], ctype)
                    assert r.read().startswith(magic)
            code, page = self.get("/block/1")
            assert_equal(code, 200)
            block = node.getblock(node.getblockhash(1))
            assert block["hash"] in page
            code, page = self.get("/tx/" + block["tx"][0])
            assert_equal(code, 200)
            assert qaddr in page and "quantum" in page

            self.log.info("Quantum address: balance from the node's UTXO scan plus indexed blocks")
            j = self.wait_api(f"/api/address/{qaddr}", lambda j: "balance_sat" in j)
            expect = round(float(node.scantxoutset("start", [f"addr({qaddr})"])["total_amount"]) * 1e8)
            assert_equal(j["balance_sat"], expect)
            assert_equal(j["type"], "quantum")
            code, page = self.get(f"/address/{qaddr}")
            assert_equal(code, 200)
            assert "quantum-safe" in page

            j = self.wait_api(f"/api/address/{legacy}", lambda j: "balance_sat" in j)
            assert_equal(j["type"], "p2wpkh")
            assert_equal(j["balance_sat"], round(float(node.scantxoutset("start", [f"addr({legacy})"])["total_amount"]) * 1e8))

            self.log.info("Search and invalid input")
            assert_equal(self.get("/search?q=2")[0], 200)  # redirect followed to /block/2
            code, page = self.get("/address/bqnrt1zinvalid")
            assert "Invalid address" in page
            assert_equal(self.get("/nothing")[0], 404)
            bad = qaddr[:-1] + ("q" if qaddr[-1] != "q" else "p")
            assert_equal(json.loads(self.get(f"/api/address/{bad}")[1]), {"error": "invalid address"})

            self.log.info("No network warnings on a quiet chain")
            assert_equal(json.loads(self.get("/api/alerts")[1])["alerts"], [])

            self.log.info("New blocks are picked up; a coinbase message is shown on the block page")
            msg = "The Test Times 03/Jan/2027 Bitcoin Qnics opens"
            node.setcoinbasetext(msg)
            self.generatetoaddress(node, 2, qaddr)
            self.wait_api("/api/status", lambda j: j.get("blocks") == height + 2)
            code, page = self.get(f"/block/{height + 1}")
            assert "Message in the coinbase" in page and msg in page
            code, page = self.get(f"/block/{height + 2}")
            assert "Message in the coinbase" not in page

            self.log.info("A 1-block stale branch is not a warning")
            old2 = node.getblockhash(height + 2)
            node.invalidateblock(old2)
            self.generatetoaddress(node, 2, legacy)  # the old block height+2 is now a 1-block side branch
            node.reconsiderblock(old2)
            self.wait_api("/api/status", lambda j: j.get("blocks") == height + 3)
            time.sleep(61)  # alerts are cached for 60 s
            assert_equal(json.loads(self.get("/api/alerts")[1])["alerts"], [])

            self.log.info("A competing branch of 2+ blocks shows a network warning")
            fork = node.getblockhash(height + 2)
            node.invalidateblock(fork)
            self.generatetoaddress(node, 3, qaddr)  # heights +2..+3 are now a 2-block side branch
            node.reconsiderblock(fork)
            j = self.wait_api("/api/alerts", lambda j: any(a["kind"] == "competing_branch" for a in j["alerts"]), timeout=90)
            code, page = self.get("/")
            assert "Network warning" in page
        finally:
            proc.terminate()
            proc.wait(timeout=10)


if __name__ == "__main__":
    BTQExplorerTest(__file__).main()
