#!/usr/bin/env python3
# Copyright (c) 2026 AI Byte Consult Ltd
# Distributed under the MIT software license, see the accompanying
# file COPYING or http://www.opensource.org/licenses/mit-license.php.
"""Full address index (contrib/btq-explorer/btq_utxo_index.py) against a regtest node.

Builds the index from a dumptxoutset file, checks every balance against the
node's own scantxoutset and the total against gettxoutsetinfo, then runs BTQ
Explorer with --addr-index and checks that balances come from the index and
stay right after more blocks are mined on top of the snapshot.
"""
import json
import os
import sqlite3
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from decimal import Decimal

from test_framework.segwit_addr import encode_segwit_address
from test_framework.test_framework import BitcoinTestFramework
from test_framework.util import assert_equal, p2p_port


class BTQAddrIndexTest(BitcoinTestFramework):
    def set_test_params(self):
        self.num_nodes = 1
        self.setup_clean_chain = True
        self.extra_args = [["-btqforkheight=1", "-btqquantumheight=1"]]

    def get(self, path):
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}{path}", timeout=30) as r:
            return r.read().decode()

    def wait_api(self, path, pred, timeout=120):
        end = time.time() + timeout
        while time.time() < end:
            try:
                j = json.loads(self.get(path))
                if pred(j):
                    return j
            except Exception:
                pass
            time.sleep(0.5)
        raise AssertionError(f"timeout waiting for {path}")

    def scan(self, addr):
        return round(float(self.nodes[0].scantxoutset("start", [f"addr({addr})"])["total_amount"]) * 1e8)

    def run_test(self):
        node = self.nodes[0]
        key = node.createquantumkey()
        qaddr = key["address"]
        wpkh = "bcrt1qjqmxmkpmxt80xz4y3746zgt0q3u3ferr34acd5"
        unused = encode_segwit_address("bcrt", 0, bytes([0x11] * 20))   # never used: balance 0
        self.generatetoaddress(node, 4, qaddr)
        self.generatetoaddress(node, 3, wpkh)
        base = node.getblockcount()
        base_hash = node.getbestblockhash()

        srcdir = os.path.join(self.config["environment"]["SRCDIR"], "contrib", "btq-explorer")
        dump = os.path.join(self.options.tmpdir, "utxo.dat")
        out = os.path.join(self.options.tmpdir, "addrindex.sqlite")
        node.dumptxoutset(dump, "latest")

        self.log.info("Build the index from the snapshot")
        subprocess.run([sys.executable, os.path.join(srcdir, "btq_utxo_index.py"), "--dump", dump, "--out", out,
                        "--base-height", str(base), "--base-hash", base_hash, "--hrp", "bcrt"],
                       check=True, stdout=subprocess.DEVNULL)
        con = sqlite3.connect(out)
        meta = dict(con.execute("SELECT k, v FROM meta").fetchall())
        rows = dict(con.execute("SELECT address, total FROM addr").fetchall())
        con.close()
        assert_equal(meta["complete"], "1")
        assert_equal(meta["base_hash"], base_hash)
        assert_equal(int(meta["total_sat"]), round(float(node.gettxoutsetinfo()["total_amount"]) * 1e8))
        # The index keeps quantum addresses in their older spelling (bcrt1z…, mainnet bc1z…)
        qprog = bytes.fromhex(key["scriptPubKey"])[2:]
        qold = encode_segwit_address("bcrt", 2, qprog)
        assert qaddr.startswith("bqnrt1z")
        assert qold in rows and wpkh in rows
        for a, total in rows.items():
            assert_equal(total, self.scan(a))

        self.log.info("--check mode reads one address without writing")
        res = subprocess.run([sys.executable, os.path.join(srcdir, "btq_utxo_index.py"), "--dump", dump,
                              "--base-height", str(base), "--hrp", "bcrt", "--check", qaddr],
                             check=True, capture_output=True, text=True).stdout
        assert f"check {qaddr} {rows[qold]} sat" in res

        self.log.info("Explorer answers from the index, also after new blocks")
        self.generatetoaddress(node, 2, qaddr)
        self.port = p2p_port(5)
        url = urllib.parse.urlparse(node.url)
        proc = subprocess.Popen([sys.executable, os.path.join(srcdir, "btq_explorer.py"),
                                 "--datadir", os.path.join(node.datadir_path, "regtest"),
                                 "--rpcurl", f"http://127.0.0.1:{url.port}/", "--port", str(self.port),
                                 "--db", os.path.join(self.options.tmpdir, "explorer.sqlite"),
                                 "--addr-index", out, "--fork-height", "1", "--hrp", "bcrt"],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            st = self.wait_api("/api/status", lambda j: j.get("blocks") == base + 2 and j.get("indexer") == "synced")
            assert_equal(st["address_index"], {"height": base, "addresses": int(meta["addresses"])})
            for a in (qaddr, wpkh, unused):
                j = json.loads(self.get(f"/api/address/{a}"))
                assert_equal(j["source"], "index")
                assert_equal(j["balance_sat"], self.scan(a))
            assert "Full address index at block" in self.get(f"/address/{qaddr}")

            self.log.info("Quantum-protected coins: matches the node's scan of the bc1z address")
            q = st["quantum"]
            assert_equal(q["sat"], self.scan(qaddr))
            assert_equal(q["addresses"], 1)
            assert_equal(q["supply_sat"], round(float(node.gettxoutsetinfo()["total_amount"]) * 1e8))
            assert "Quantum-protected" in self.get("/")

            self.log.info("An unconfirmed quantum spend shows on the Unconfirmed page and its tx page")
            self.generatetoaddress(node, 100, wpkh)   # the first quantum coinbase matures
            cb = node.getblock(node.getblockhash(1))["tx"][0]
            raw = node.createrawtransaction([{"txid": cb, "vout": 0}], [{wpkh: Decimal("49.999")}])
            signed = node.signrawtransactionwithquantumkey(raw, [key["seed"]])
            assert signed["complete"]
            txid = node.sendrawtransaction(signed["hex"])
            mp = self.wait_api("/api/mempool", lambda j: any(t["txid"] == txid for t in j["transactions"]))
            assert_equal(next(t for t in mp["transactions"] if t["txid"] == txid)["fee"], 100000)
            assert txid in self.get("/mempool")
            page = self.get(f"/tx/{txid}")
            assert "unconfirmed" in page and wpkh in page
            self.generatetoaddress(node, 1, wpkh)
            tip = node.getblockcount()
            st = self.wait_api("/api/status", lambda j: j.get("blocks") == tip and j["quantum"]["sat"] == self.scan(qaddr), timeout=150)
            assert_equal(st["quantum"]["supply_sat"], round(float(node.gettxoutsetinfo()["total_amount"]) * 1e8))
            assert "unconfirmed" not in self.get(f"/tx/{txid}")
        finally:
            proc.terminate()
            proc.wait(timeout=10)


if __name__ == "__main__":
    BTQAddrIndexTest(__file__).main()
