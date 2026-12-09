#!/usr/bin/env python3
# Copyright (c) 2026 AI Byte Consult Ltd
# Distributed under the MIT software license, see the accompanying
# file COPYING or http://www.opensource.org/licenses/mit-license.php.
"""Test Bitcoin Quantum post-quantum outputs (witness v2, ML-DSA-44) on regtest.

The quantum rules activate together with the fork (-btqforkheight), as on mainnet.
Checks:
- createquantumkey makes a witness v2 address and derives it again from the seed;
- coins sent to a quantum address before the fork can be spent after the fork
  only with an ML-DSA-44 signature of that key;
- wrong key, damaged signature and an empty witness are refused by the mempool,
  and a block that spends a quantum output without a signature is invalid;
- the ALL|ANYONECANPAY hash type works and writes its byte;
- before activation a quantum spend is not relayed.
"""

from decimal import Decimal

from test_framework.test_framework import BitcoinTestFramework
from test_framework.util import (
    assert_equal,
    assert_raises_rpc_error,
)

FORK_HEIGHT = 210
MLDSA44_SIG = 2420
MLDSA44_PK = 1312


class BTQQuantumTest(BitcoinTestFramework):
    def set_test_params(self):
        self.num_nodes = 1
        self.extra_args = [[f"-btqforkheight={FORK_HEIGHT}"]]

    def skip_test_if_missing_module(self):
        self.skip_if_no_wallet()

    def mine_empty_to(self, node, height):
        address = node.getnewaddress()
        while node.getblockcount() < height:
            self.generateblock(node, output=address, transactions=[])

    def fund(self, node, address, amount):
        txid = node.sendtoaddress(address, amount)
        tx = node.getrawtransaction(txid, True)
        vout = next(o["n"] for o in tx["vout"] if o["scriptPubKey"].get("address") == address)
        return {"txid": txid, "vout": vout}

    def spend(self, node, utxo, amount):
        return node.createrawtransaction([utxo], [{node.getnewaddress(): amount}])

    def run_test(self):
        node = self.nodes[0]
        assert_equal(node.getblockcount(), 200)

        self.log.info("createquantumkey: new key, and the same key again from its seed")
        k1 = node.createquantumkey()
        again = node.createquantumkey(k1["seed"])
        assert_equal(again, k1)
        assert_equal(len(bytes.fromhex(k1["pubkey"])), MLDSA44_PK)
        info = node.validateaddress(k1["address"])
        assert info["isvalid"]
        assert_equal(info["witness_version"], 2)
        assert_equal(k1["scriptPubKey"][:4], "5220")  # OP_2 PUSH32
        k2 = node.createquantumkey()
        k3 = node.createquantumkey()
        stranger = node.createquantumkey()
        assert k2["address"] != k1["address"]

        self.log.info("Fund quantum addresses before the fork")
        u1 = self.fund(node, k1["address"], 1)
        u2 = self.fund(node, k2["address"], 1)
        u3 = self.fund(node, k3["address"], 1)
        self.generate(node, 1)

        self.log.info("Before activation a quantum spend is not relayed (upgradable witness version)")
        early = node.signrawtransactionwithquantumkey(self.spend(node, u1, Decimal("0.999")), [k1["seed"]])
        assert early["complete"]  # checked under post-activation rules
        check = node.testmempoolaccept([early["hex"]])[0]
        assert not check["allowed"]
        assert "reserved for soft-fork upgrades" in check["reject-reason"], check

        self.mine_empty_to(node, FORK_HEIGHT - 1)

        self.log.info("Wrong key: nothing is signed, the transaction is incomplete")
        raw1 = self.spend(node, u1, Decimal("0.999"))
        res = node.signrawtransactionwithquantumkey(raw1, [stranger["seed"]])
        assert not res["complete"]

        self.log.info("Right key: ML-DSA-44 witness [signature, public key]")
        res = node.signrawtransactionwithquantumkey(raw1, [stranger["seed"], k1["seed"]])
        assert res["complete"], res
        witness = node.decoderawtransaction(res["hex"])["vin"][0]["txinwitness"]
        assert_equal(len(bytes.fromhex(witness[0])), MLDSA44_SIG)  # DEFAULT: no hash type byte
        assert_equal(witness[1], k1["pubkey"])

        self.log.info("A damaged signature is refused")
        sig = bytearray.fromhex(witness[0])
        sig[200] ^= 1
        damaged = res["hex"].replace(witness[0], sig.hex())
        check = node.testmempoolaccept([damaged])[0]
        assert not check["allowed"]
        assert "ML-DSA-44" in check["reject-reason"], check

        self.log.info("Another key's witness is refused: the output commits to SHA256(pubkey)")
        other = node.signrawtransactionwithquantumkey(self.spend(node, u2, Decimal("0.999")), [k2["seed"]])["hex"]
        other_witness = node.decoderawtransaction(other)["vin"][0]["txinwitness"]
        swapped = res["hex"].replace(witness[0], other_witness[0]).replace(witness[1], other_witness[1])
        check = node.testmempoolaccept([swapped])[0]
        assert not check["allowed"]

        self.log.info("Valid spend goes into the mempool and a block")
        assert node.testmempoolaccept([res["hex"]])[0]["allowed"]
        txid = node.sendrawtransaction(res["hex"])
        block = self.generate(node, 1)[0]
        assert txid in node.getblock(block)["tx"]
        assert_equal(node.getblockcount(), FORK_HEIGHT)

        self.log.info("ALL|ANYONECANPAY writes its hash type byte and is valid")
        raw3 = self.spend(node, u3, Decimal("0.999"))
        res3 = node.signrawtransactionwithquantumkey(raw3, [k3["seed"]], [], "ALL|ANYONECANPAY")
        assert res3["complete"]
        sig3 = bytes.fromhex(node.decoderawtransaction(res3["hex"])["vin"][0]["txinwitness"][0])
        assert_equal(len(sig3), MLDSA44_SIG + 1)
        assert_equal(sig3[-1], 0x81)
        assert node.testmempoolaccept([res3["hex"]])[0]["allowed"]

        self.log.info("Spending a quantum output without a signature is refused")
        raw2 = self.spend(node, u2, Decimal("0.999"))
        check = node.testmempoolaccept([raw2])[0]
        assert not check["allowed"]
        assert_raises_rpc_error(None, "script-verify-flag-failed",
                                self.generateblock, node, output=node.getnewaddress(), transactions=[raw2])

        self.log.info("The k2 output is still spendable with its key")
        res2 = node.signrawtransactionwithquantumkey(raw2, [k2["seed"]])
        assert res2["complete"]
        node.sendrawtransaction(res2["hex"])
        node.sendrawtransaction(res3["hex"])
        self.generate(node, 1)
        assert_equal(node.getmempoolinfo()["size"], 0)


if __name__ == "__main__":
    BTQQuantumTest(__file__).main()
