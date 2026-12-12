#!/usr/bin/env python3
# Copyright (c) 2026 AI Byte Consult Ltd
# Distributed under the MIT software license, see the accompanying
# file COPYING or http://www.opensource.org/licenses/mit-license.php.
"""Bitcoin Quantum web wallet bridge (-btqwallet): static files and JSON API.

Signing with ML-DSA-44 happens in the browser (contrib/btq-wallet); here the
node's own quantum signer stands in for it, through the same API calls.
"""
import http.client
import json
import os
import shutil
import subprocess
import urllib.parse

from test_framework.test_framework import BitcoinTestFramework
from test_framework.util import assert_equal


class BTQWebWalletTest(BitcoinTestFramework):
    def set_test_params(self):
        self.num_nodes = 1
        self.setup_clean_chain = True

    def setup_network(self):
        self.wallet_dir = os.path.join(self.options.tmpdir, "web")
        os.makedirs(self.wallet_dir)
        with open(os.path.join(self.wallet_dir, "index.html"), "w") as f:
            f.write("<!DOCTYPE html>BTQ")
        with open(os.path.join(self.wallet_dir, "secret.txt"), "w") as f:
            f.write("not served")
        self.extra_args = [["-btqforkheight=1", "-btqquantumheight=1", f"-btqwallet={self.wallet_dir}"]]
        self.setup_nodes()

    def call(self, path, body=None):
        url = urllib.parse.urlparse(self.nodes[0].url)
        conn = http.client.HTTPConnection(url.hostname, url.port)
        if body is None:
            conn.request("GET", "/btqwallet/" + path)
        else:
            conn.request("POST", "/btqwallet/" + path, json.dumps(body), {"Content-Type": "application/json"})
        resp = conn.getresponse()
        data = resp.read()
        conn.close()
        return resp.status, data

    def api(self, path, body=None, status=200):
        code, data = self.call("api/" + path, body)
        result = json.loads(data)
        assert_equal(code, status)
        return result

    def run_test(self):
        node = self.nodes[0]

        self.log.info("Static files: only the listed wallet files, without credentials")
        code, data = self.call("")
        assert_equal(code, 200)
        assert data.startswith(b"<!DOCTYPE html>")
        assert_equal(self.call("secret.txt")[0], 404)
        assert_equal(self.call("app.js")[0], 404)  # listed, but missing in this directory

        info = self.api("info")
        assert_equal(info["chain"], "regtest")
        assert_equal(info["fork_height"], 1)

        self.log.info("Address of a public key matches the node's quantum key")
        key = node.createquantumkey("07" * 32)
        assert_equal(self.api("address", {"pubkey": key["pubkey"]})["address"], key["address"])
        assert "error" in self.api("address", {"pubkey": "00"}, status=400)

        self.log.info("Balance: mined coins are immature until 100 confirmations")
        self.generatetoaddress(node, 105, key["address"])
        bal = self.api("balance?address=" + key["address"])
        assert_equal(bal["spendable_sats"], 6 * 50 * 100_000_000)
        assert_equal(bal["immature_sats"], 99 * 50 * 100_000_000)
        assert "error" in self.api("balance?address=bcrt1qw508d6qejxtdg4y5r3zarvary0c5xw7kygt080", status=400)

        self.log.info("Prepare a spend; a wrong signature is rejected")
        dest = node.createquantumkey("08" * 32)
        prep = self.api("prepare", {"from": key["address"], "to": dest["address"], "amount": "60"})
        assert_equal(prep["amount_sats"], 60 * 100_000_000)
        assert_equal(len(prep["sighashes"]), 2)
        assert_equal(len(prep["spent"]), 2)
        self.check_in_wallet(prep, key, dest["address"], "60")
        bad = self.api("send", {"tx": prep["tx"], "signatures": ["11" * 2420] * 2, "pubkey": key["pubkey"]}, status=400)
        assert "Rejected" in bad["error"]

        self.log.info("Signed spend is accepted and mined")
        tx = node.decoderawtransaction(prep["tx"])
        spent = []
        for vin in tx["vin"]:
            prev = node.gettxout(vin["txid"], vin["vout"])
            spent.append({"txid": vin["txid"], "vout": vin["vout"], "scriptPubKey": prev["scriptPubKey"]["hex"], "amount": prev["value"]})
        signed = node.signrawtransactionwithquantumkey(prep["tx"], [key["seed"]], spent)
        assert signed["complete"]
        sigs = [w["txinwitness"][0] for w in node.decoderawtransaction(signed["hex"])["vin"]]
        txid = self.api("send", {"tx": prep["tx"], "signatures": sigs, "pubkey": key["pubkey"]})["txid"]
        assert txid in node.getrawmempool()
        assert_equal(self.api("balance?address=" + dest["address"])["incoming_sats"], 60 * 100_000_000)
        self.generatetoaddress(node, 1, key["address"])
        assert_equal(self.api("balance?address=" + dest["address"])["spendable_sats"], 60 * 100_000_000)

        self.log.info("Send all")
        prep = self.api("prepare", {"from": dest["address"], "to": key["address"], "amount": "all"})
        assert_equal(prep["change_sats"], 0)
        assert_equal(prep["amount_sats"] + prep["fee_sats"], 60 * 100_000_000)
        self.check_in_wallet(prep, dest, key["address"], "all")

    def check_in_wallet(self, prep, key, to, amount):
        """The browser wallet's own check (contrib/btq-wallet/test-verify.mjs, Node.js)
        must accept the node's transaction with the same signature hashes and refuse
        tampered variants."""
        node_js = shutil.which("node")
        if not node_js:
            self.log.info("  (Node.js not found: wallet-side check skipped)")
            return
        case = os.path.join(self.options.tmpdir, "verify-case.json")
        with open(case, "w") as f:
            json.dump({"prepare": prep, "pubkey": key["pubkey"], "hrp": "bcrt", "address": key["address"], "to": to, "amount": amount}, f)
        script = os.path.join(self.config["environment"]["SRCDIR"], "contrib", "btq-wallet", "test-verify.mjs")
        out = subprocess.run([node_js, script, case], capture_output=True, text=True)
        assert out.returncode == 0, out.stderr + out.stdout
        self.log.info("  " + out.stdout.strip())


if __name__ == '__main__':
    BTQWebWalletTest(__file__).main()
