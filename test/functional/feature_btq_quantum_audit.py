#!/usr/bin/env python3
# Copyright (c) 2026 AI Byte Consult Ltd
# Distributed under the MIT software license, see the accompanying
# file COPYING or http://www.opensource.org/licenses/mit-license.php.
"""Adversarial checks of Bitcoin Quantum ML-DSA-44 (witness v2) spending.

Tries to steal a quantum output in many ways. Every attempt must be refused
by the mempool AND by block validation (a miner cannot include it either):
random bit flips in the signature and in the public key, a changed
transaction under an unchanged signature, a signature moved to another
transaction, witnesses of the wrong shape, an ECDSA key instead of ML-DSA.
"""
import random
from decimal import Decimal

from test_framework.messages import CTransaction, CTxInWitness, from_hex
from test_framework.test_framework import BitcoinTestFramework
from test_framework.util import assert_equal, assert_raises_rpc_error

FORK_HEIGHT = 210
FLIPS = 300


class BTQQuantumAuditTest(BitcoinTestFramework):
    def set_test_params(self):
        self.num_nodes = 1
        self.extra_args = [[f"-btqforkheight={FORK_HEIGHT}"]]

    def skip_test_if_missing_module(self):
        self.skip_if_no_wallet()

    def refused(self, tx, in_block=False):
        raw = tx if isinstance(tx, str) else tx.serialize().hex()
        node = self.nodes[0]
        check = node.testmempoolaccept([raw])[0]
        assert not check["allowed"], check
        reason = check.get("reject-reason", "")
        # Refused by the script check itself, not for an unrelated reason (fee, missing input, ...).
        assert "script-verify-flag-failed" in reason, check
        self.reasons.add(reason)
        if in_block:
            assert_raises_rpc_error(-25, "script-verify-flag-failed", self.generateblock, node, output=self.payout, transactions=[raw])
        return reason

    def with_witness(self, tx_hex, stack):
        tx = from_hex(CTransaction(), tx_hex)
        tx.wit.vtxinwit = [CTxInWitness()]
        tx.wit.vtxinwit[0].scriptWitness.stack = stack
        return tx

    def run_test(self):
        node = self.nodes[0]
        rng = random.Random(20261211)
        self.reasons = set()
        self.payout = node.getnewaddress()
        victim = node.createquantumkey()
        thief = node.createquantumkey()
        utxos = []
        for _ in range(2):
            txid = node.sendtoaddress(victim["address"], 1)
            tx = node.getrawtransaction(txid, True)
            utxos.append({"txid": txid, "vout": next(o["n"] for o in tx["vout"] if o["scriptPubKey"].get("address") == victim["address"])})
        while node.getblockcount() < FORK_HEIGHT:
            self.generate(node, 1)
        tip = node.getblockcount()

        raw = node.createrawtransaction([utxos[0]], [{self.payout: Decimal("0.999")}])
        good = node.signrawtransactionwithquantumkey(raw, [victim["seed"]])
        assert good["complete"]
        sig, pk = [bytes.fromhex(x) for x in node.decoderawtransaction(good["hex"])["vin"][0]["txinwitness"]]
        assert node.testmempoolaccept([good["hex"]])[0]["allowed"]

        self.log.info(f"{FLIPS} random one-bit changes of the signature: all refused")
        for _ in range(FLIPS):
            s = bytearray(sig)
            s[rng.randrange(len(s))] ^= 1 << rng.randrange(8)
            self.refused(self.with_witness(good["hex"], [bytes(s), pk]))

        self.log.info(f"{FLIPS} random one-bit changes of the public key: all refused (output commits to its hash)")
        for _ in range(FLIPS):
            p = bytearray(pk)
            p[rng.randrange(len(p))] ^= 1 << rng.randrange(8)
            self.refused(self.with_witness(good["hex"], [sig, bytes(p)]))

        self.log.info("Thief's own valid key and signature on the victim's coin: refused, also in a block")
        stolen = node.signrawtransactionwithquantumkey(raw, [thief["seed"]])
        assert not stolen["complete"]
        other = node.createrawtransaction([utxos[1]], [{self.payout: Decimal("0.999")}])
        tpk = bytes.fromhex(thief["pubkey"])
        self.refused(self.with_witness(good["hex"], [sig, tpk]), in_block=True)

        self.log.info("Same signature, changed payout (amount or receiver): refused, also in a block")
        for outs in ({self.payout: Decimal("0.9991")}, {node.getnewaddress(): Decimal("0.999")}):
            changed = node.createrawtransaction([utxos[0]], [outs])
            self.refused(self.with_witness(changed, [sig, pk]), in_block=True)

        self.log.info("Signature replayed on the victim's other coin: refused")
        self.refused(self.with_witness(other, [sig, pk]), in_block=True)

        self.log.info("Wrong witness shapes: refused, also in a block")
        for stack in ([], [pk], [sig], [b"", pk], [sig, pk, b""], [pk, sig], [sig[:-1], pk], [sig + b"\x00", pk],
                      [sig + b"\x41", pk], [sig + b"\x01\x01", pk], [bytes(len(sig)), pk], [sig, pk[:-1]], [sig, pk + b"\x00"]):
            self.refused(self.with_witness(good["hex"], stack), in_block=True)

        self.log.info("An elliptic-curve (pre-quantum) key cannot open a quantum output")
        ec = self.with_witness(good["hex"], [bytes(64), bytes.fromhex("02" + "11" * 32)])
        self.refused(ec, in_block=True)

        self.log.info("Refusal reasons seen: " + "; ".join(sorted(self.reasons)))
        self.log.info("Nothing above changed the chain; the honest spend still confirms")
        assert_equal(node.getblockcount(), tip)
        txid = node.sendrawtransaction(good["hex"])
        block = self.generate(node, 1)[0]
        assert txid in node.getblock(block)["tx"]


if __name__ == "__main__":
    BTQQuantumAuditTest(__file__).main()
