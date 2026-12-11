#!/usr/bin/env python3
# Copyright (c) 2026 AI Byte Consult Ltd
# Distributed under the MIT software license, see the accompanying
# file COPYING or http://www.opensource.org/licenses/mit-license.php.
"""Web wallet: moving coins from old addresses to a quantum address.

The browser (contrib/btq-wallet) signs with secp256k1 in WebAssembly; here the
test framework's secp256k1 code stands in for it through the same API calls:
api/legacy/addresses, scan, prepare and send, for P2PKH (compressed and
uncompressed), P2WPKH, P2SH-P2WPKH and P2TR (BIP86 key path).
"""
import http.client
import json
import os
import urllib.parse

from test_framework.key import ECKey, compute_xonly_pubkey, sign_schnorr, tweak_add_privkey
from test_framework.test_framework import BitcoinTestFramework
from test_framework.util import assert_equal


class BTQWebWalletLegacyTest(BitcoinTestFramework):
    def set_test_params(self):
        self.num_nodes = 1
        self.setup_clean_chain = True

    def setup_network(self):
        d = os.path.join(self.options.tmpdir, "web")
        os.makedirs(d)
        self.extra_args = [["-btqforkheight=1", "-btqquantumheight=1", f"-btqwallet={d}"]]
        self.setup_nodes()

    def api(self, path, body, status=200):
        url = urllib.parse.urlparse(self.nodes[0].url)
        conn = http.client.HTTPConnection(url.hostname, url.port, timeout=300)
        conn.request("POST", "/btqwallet/api/" + path, json.dumps(body), {"Content-Type": "application/json"})
        resp = conn.getresponse()
        data = json.loads(resp.read())
        conn.close()
        assert_equal(resp.status, status)
        return data

    def sign(self, key, h):
        msg = bytes.fromhex(h["sighash"])
        if h["scheme"] == "ecdsa":
            return (key.sign_ecdsa(msg, rfc6979=True) + bytes([h["hashtype"]])).hex()
        tweaked = tweak_add_privkey(key.get_bytes(), bytes.fromhex(self.tweak[key.get_bytes()]))
        return (sign_schnorr(tweaked, msg) + bytes([h["hashtype"]])).hex()

    def run_test(self):
        node = self.nodes[0]
        self.tweak = {}
        keys = []
        for compressed in (True, False):
            k = ECKey()
            k.generate(compressed)
            keys.append(k)
        k_c, k_u = keys
        pubs = [k.get_pubkey().get_bytes().hex() for k in keys]

        self.log.info("Addresses of public keys equal the node's descriptors")
        addrs = self.api("legacy/addresses", {"pubkeys": pubs})["addresses"]
        c, u = addrs
        assert_equal(c["p2pkh"], node.deriveaddresses(node.getdescriptorinfo(f"pkh({pubs[0]})")["descriptor"])[0])
        assert_equal(c["p2wpkh"], node.deriveaddresses(node.getdescriptorinfo(f"wpkh({pubs[0]})")["descriptor"])[0])
        assert_equal(c["p2sh-p2wpkh"], node.deriveaddresses(node.getdescriptorinfo(f"sh(wpkh({pubs[0]}))")["descriptor"])[0])
        assert_equal(c["p2tr"], node.deriveaddresses(node.getdescriptorinfo(f"tr({pubs[0][2:]})")["descriptor"])[0])
        assert_equal(u["p2pkh"], node.deriveaddresses(node.getdescriptorinfo(f"pkh({pubs[1]})")["descriptor"])[0])
        assert "p2wpkh" not in u and "p2tr" not in u   # uncompressed keys: legacy P2PKH only
        self.tweak[k_c.get_bytes()] = c["taptweak"]

        self.log.info("Coins on every old address type (mined there, then matured)")
        owned = [(k_c, "p2pkh", c["p2pkh"]), (k_c, "p2wpkh", c["p2wpkh"]), (k_c, "p2sh-p2wpkh", c["p2sh-p2wpkh"]),
                 (k_c, "p2tr", c["p2tr"]), (k_u, "p2pkh", u["p2pkh"])]
        for _, _, a in owned:
            self.generatetoaddress(node, 1, a)
        self.generatetoaddress(node, 100, "bcrt1qjqmxmkpmxt80xz4y3746zgt0q3u3ferr34acd5")

        scan = self.api("legacy/scan", {"addresses": [a for _, _, a in owned]})
        assert_equal(len(scan["coins"]), len(owned))
        assert all(x["mature"] for x in scan["coins"])
        total = scan["spendable_sats"]
        by_addr = {x["address"]: x for x in scan["coins"]}

        q = node.createquantumkey()
        inputs = []
        for k, t, a in owned:
            x = by_addr[a]
            inputs.append({"txid": x["txid"], "vout": x["vout"], "pubkey": k.get_pubkey().get_bytes().hex(), "type": t})

        self.log.info("Refusals: not a quantum destination, a coin of another key, another key's signature")
        self.api("legacy/prepare", {"to": c["p2wpkh"], "inputs": inputs}, status=400)
        bad = dict(inputs[0], pubkey=pubs[1])
        assert "does not belong" in self.api("legacy/prepare", {"to": q["address"], "inputs": [bad]}, status=400)["error"]
        prep = self.api("legacy/prepare", {"to": q["address"], "inputs": inputs})
        other = ECKey()
        other.generate()
        sigs = [self.sign(k, h) for (k, _, _), h in zip(owned, prep["sighashes"])]
        wrong = list(sigs)
        wrong[1] = (other.sign_ecdsa(bytes.fromhex(prep["sighashes"][1]["sighash"]), rfc6979=True) + b"\x41").hex()
        assert "Rejected" in self.api("legacy/send", {"tx": prep["tx"], "inputs": inputs, "signatures": wrong}, status=400)["error"]

        self.log.info("Signature without SIGHASH_FORKID (a Bitcoin-style signature) is refused")
        nofork = list(sigs)
        nofork[1] = (k_c.sign_ecdsa(bytes.fromhex(prep["sighashes"][1]["sighash"]), rfc6979=True) + b"\x01").hex()
        self.api("legacy/send", {"tx": prep["tx"], "inputs": inputs, "signatures": nofork}, status=400)

        self.log.info("All five coins move to the quantum address in one transaction")
        assert_equal([h["scheme"] for h in prep["sighashes"]], ["ecdsa", "ecdsa", "ecdsa", "schnorr", "ecdsa"])
        txid = self.api("legacy/send", {"tx": prep["tx"], "inputs": inputs, "signatures": sigs})["txid"]
        block = self.generatetoaddress(node, 1, "bcrt1qjqmxmkpmxt80xz4y3746zgt0q3u3ferr34acd5")[0]
        tx = node.getrawtransaction(txid, True, block)
        assert tx["confirmations"] == 1
        assert_equal(len(tx["vin"]), 5)
        assert_equal(tx["vout"][0]["scriptPubKey"]["address"], q["address"])
        got = round(float(node.scantxoutset("start", [f"addr({q['address']})"])["total_amount"]) * 1e8)
        assert_equal(got, total - prep["fee_sats"])
        assert_equal(self.api("legacy/scan", {"addresses": [a for _, _, a in owned]})["coins"], [])

        self.log.info("The moved coins cannot be moved again")
        self.api("legacy/prepare", {"to": q["address"], "inputs": inputs}, status=400)


if __name__ == "__main__":
    BTQWebWalletLegacyTest(__file__).main()
