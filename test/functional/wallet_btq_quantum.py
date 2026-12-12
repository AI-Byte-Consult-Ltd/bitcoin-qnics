#!/usr/bin/env python3
# Copyright (c) 2026 AI Byte Consult Ltd
# Distributed under the MIT software license, see the accompanying
# file COPYING or http://www.opensource.org/licenses/mit-license.php.
"""Test quantum (ML-DSA-44, witness v2) keys in the node wallet and PSBT signing.

Checks:
- qr(SEED) imports a quantum key into a wallet with private keys; the address is
  ismine and solvable, coins sent to it show in the balance and the wallet spends
  them with sendtoaddress (witness [signature, public key]);
- qr(PUBKEY) imports the same address watch-only; a PSBT made there is signed by
  the wallet holding the seed (walletprocesspsbt), finalised and accepted;
- one transaction with a secp256k1 input and a quantum input is signed by one wallet;
- two quantum keys held by two wallets sign one transaction, raw or PSBT;
- with an encrypted wallet the seed is stored encrypted: locked wallet cannot sign,
  unlocked wallet can, and the seed survives a node restart;
- getnewquantumaddress makes a new quantum key inside the wallet;
- listdescriptors(true) gives back qr(SEED); qr(PUBKEY) into a wallet with private
  keys is refused, qr(SEED) into a watch-only wallet is refused.
"""

from decimal import Decimal

from test_framework.descriptors import descsum_create
from test_framework.test_framework import BitcoinTestFramework
from test_framework.util import (
    assert_equal,
    assert_raises_rpc_error,
)

FORK_HEIGHT = 210
MLDSA44_SIG = 2420
MLDSA44_PK = 1312


class BTQQuantumWalletTest(BitcoinTestFramework):
    def set_test_params(self):
        self.num_nodes = 1
        self.extra_args = [[f"-btqforkheight={FORK_HEIGHT}", "-txindex", "-deprecatedrpc=encryptwallet"]]

    def skip_test_if_missing_module(self):
        self.skip_if_no_wallet()

    def import_qr(self, wallet, key, **extra):
        req = {"desc": descsum_create(f"qr({key})"), "timestamp": "now"}
        req.update(extra)
        return wallet.importdescriptors([req])[0]

    def check_quantum_witness(self, node, txid, address):
        tx = node.getrawtransaction(txid, True)
        found = 0
        for vin in tx["vin"]:
            prev = node.getrawtransaction(vin["txid"], True)["vout"][vin["vout"]]
            if prev["scriptPubKey"].get("address") == address:
                wit = vin["txinwitness"]
                assert_equal(len(wit), 2)
                assert_equal(len(bytes.fromhex(wit[0])), MLDSA44_SIG)  # SIGHASH_DEFAULT: no hash type byte
                assert_equal(len(bytes.fromhex(wit[1])), MLDSA44_PK)
                found += 1
        assert found > 0

    def run_test(self):
        node = self.nodes[0]
        miner = node.get_wallet_rpc(self.default_wallet_name)
        self.generate(node, FORK_HEIGHT - node.getblockcount())

        self.log.info("qr(SEED) into a wallet with private keys")
        node.createwallet("q")
        q = node.get_wallet_rpc("q")
        k = node.createquantumkey()
        res = self.import_qr(q, k["seed"], label="quantum")
        assert res["success"], res
        info = q.getaddressinfo(k["address"])
        assert info["ismine"]
        assert info["solvable"]
        assert_equal(info["labels"], ["quantum"])
        assert info["desc"].startswith("qr(")
        assert k["pubkey"] in info["desc"]  # public form carries the ML-DSA-44 key, never the seed
        assert k["seed"] not in info["desc"]

        self.log.info("Public and private descriptor strings")
        descs = {d["desc"] for d in q.listdescriptors()["descriptors"]}
        assert descsum_create(f"qr({k['pubkey']})") in descs
        priv = {d["desc"] for d in q.listdescriptors(True)["descriptors"]}
        assert descsum_create(f"qr({k['seed']})") in priv

        self.log.info("Refused imports")
        res = self.import_qr(q, node.createquantumkey()["pubkey"])
        assert not res["success"]
        assert "without private keys" in res["error"]["message"]
        node.createwallet("w", disable_private_keys=True)
        w = node.get_wallet_rpc("w")
        res = self.import_qr(w, node.createquantumkey()["seed"])
        assert not res["success"]
        assert "private keys disabled" in res["error"]["message"]
        assert_raises_rpc_error(-5, "qr(): key must be", node.getdescriptorinfo, "qr(00)")

        self.log.info("Receive on the quantum address, spend with sendtoaddress")
        miner.sendtoaddress(k["address"], 2)
        self.generate(node, 1)
        assert_equal(q.getbalance(), Decimal("2"))
        assert_equal(q.listunspent()[0]["solvable"], True)
        dest = miner.getnewaddress()
        txid = q.sendtoaddress(dest, 1)
        self.check_quantum_witness(node, txid, k["address"])
        self.generate(node, 1)
        assert_equal(node.getrawtransaction(txid, True)["confirmations"], 1)
        fee = -q.gettransaction(txid)["fee"]
        assert Decimal("0") < fee < Decimal("0.001")

        self.log.info("Watch-only qr(PUBKEY) makes a PSBT, the seed wallet signs it")
        res = self.import_qr(w, k["pubkey"])
        assert res["success"], res
        winfo = w.getaddressinfo(k["address"])
        assert winfo["ismine"]
        assert winfo["solvable"]
        miner.sendtoaddress(k["address"], 1)
        self.generate(node, 1)
        assert_equal(w.getbalances()["mine"]["trusted"], Decimal("1"))
        psbt = w.walletcreatefundedpsbt([], [{miner.getnewaddress(): Decimal("0.3")}], 0, {"changeAddress": k["address"]})["psbt"]
        unsigned = w.walletprocesspsbt(psbt)
        assert not unsigned["complete"]
        signed = q.walletprocesspsbt(unsigned["psbt"])
        assert signed["complete"]
        final = node.finalizepsbt(signed["psbt"])
        assert final["complete"]
        assert node.testmempoolaccept([final["hex"]])[0]["allowed"]
        txid = node.sendrawtransaction(final["hex"])
        self.check_quantum_witness(node, txid, k["address"])
        self.generate(node, 1)

        self.log.info("One transaction with a secp256k1 input and a quantum input")
        miner.sendtoaddress(q.getnewaddress(address_type="bech32"), 1)
        self.generate(node, 1)
        types = {u["address"][:4] for u in q.listunspent()}
        assert len(q.listunspent()) >= 2, types
        txid = q.sendall([miner.getnewaddress()])["txid"]
        self.check_quantum_witness(node, txid, k["address"])
        tx = node.getrawtransaction(txid, True)
        assert len(tx["vin"]) >= 2
        assert any(len(v["txinwitness"]) == 2 and len(bytes.fromhex(v["txinwitness"][1])) == 33 for v in tx["vin"])
        self.generate(node, 1)
        assert_equal(q.getbalance(), 0)

        self.log.info("Encrypted wallet: seed stored encrypted, locked wallet cannot sign")
        node.createwallet("e", passphrase="pass")
        e = node.get_wallet_rpc("e")
        e.walletpassphrase("pass", 60)
        k2 = node.createquantumkey()
        assert self.import_qr(e, k2["seed"])["success"]
        e.walletlock()
        miner.sendtoaddress(k2["address"], 1)
        self.generate(node, 1)
        assert_equal(e.getbalance(), 1)
        assert_raises_rpc_error(-13, "walletpassphrase", e.sendtoaddress, miner.getnewaddress(), "0.5")
        psbt = e.walletcreatefundedpsbt([], [{miner.getnewaddress(): Decimal("0.5")}])["psbt"]
        assert_raises_rpc_error(-13, "walletpassphrase", e.walletprocesspsbt, psbt)
        assert not node.decodepsbt(psbt)["inputs"][0].get("final_scriptwitness")

        self.log.info("Encrypt a wallet that already holds a plain seed")
        node.createwallet("p")
        p = node.get_wallet_rpc("p")
        k3 = node.createquantumkey()
        assert self.import_qr(p, k3["seed"])["success"]
        p.encryptwallet("pass2")
        miner.sendtoaddress(k3["address"], 1)
        self.generate(node, 1)
        assert_raises_rpc_error(-13, "walletpassphrase", p.sendtoaddress, miner.getnewaddress(), "0.5")

        self.log.info("getnewquantumaddress: new quantum key inside the wallet")
        assert_raises_rpc_error(-13, "walletpassphrase", e.getnewquantumaddress)
        assert_raises_rpc_error(-4, "Private keys are disabled", w.getnewquantumaddress)
        e.walletpassphrase("pass", 60)
        qa = e.getnewquantumaddress("fresh")
        assert qa != k2["address"]
        ainfo = e.getaddressinfo(qa)
        assert_equal(node.validateaddress(qa)["witness_version"], 2)
        assert ainfo["ismine"] and ainfo["solvable"]
        assert_equal(ainfo["labels"], ["fresh"])
        e.walletlock()
        miner.sendtoaddress(qa, 1)
        self.generate(node, 1)

        self.log.info("Two quantum keys in two wallets sign one transaction (raw and PSBT)")
        node.createwallet("a")
        node.createwallet("b")
        a = node.get_wallet_rpc("a")
        b = node.get_wallet_rpc("b")
        for flow in ["raw", "psbt"]:
            ua = {"txid": miner.sendtoaddress(a.getnewquantumaddress(), 1)}
            ub = {"txid": miner.sendtoaddress(b.getnewquantumaddress(), 1)}
            self.generate(node, 1)
            for u, wal in [(ua, a), (ub, b)]:
                u["vout"] = next(x["vout"] for x in wal.listunspent() if x["txid"] == u["txid"])
            raw = node.createrawtransaction([ua, ub], [{miner.getnewaddress(): Decimal("1.999")}])
            if flow == "raw":
                first = a.signrawtransactionwithwallet(raw)
                assert not first["complete"]
                second = b.signrawtransactionwithwallet(first["hex"])
                assert second["complete"], second
                final_hex = second["hex"]
            else:
                psbt = node.utxoupdatepsbt(node.converttopsbt(raw))  # every spent output, as for Taproot
                psbt = a.walletprocesspsbt(psbt)["psbt"]
                psbt = b.walletprocesspsbt(psbt)["psbt"]
                final = node.finalizepsbt(psbt)
                assert final["complete"]
                final_hex = final["hex"]
            txid = node.sendrawtransaction(final_hex)
            tx = node.getrawtransaction(txid, True)
            assert all(len(v["txinwitness"]) == 2 and len(bytes.fromhex(v["txinwitness"][1])) == MLDSA44_PK for v in tx["vin"])
            self.generate(node, 1)

        self.log.info("Restart: seeds load from the wallet database")
        self.stop_node(0)
        wallets = node.chain_path
        for name, key in [("e", k2), ("p", k3), ("q", k)]:
            data = b"".join(f.read_bytes() for f in (wallets / name).iterdir() if f.is_file())
            seed_in_file = bytes.fromhex(key["seed"]) in data
            assert_equal(seed_in_file, name == "q")  # only the unencrypted wallet holds the seed in clear
        self.start_node(0)
        for name in ["q", "w", "e", "p"]:
            node.loadwallet(name)
        e = node.get_wallet_rpc("e")
        p = node.get_wallet_rpc("p")
        q = node.get_wallet_rpc("q")
        miner = node.get_wallet_rpc(self.default_wallet_name)
        assert_raises_rpc_error(-14, "passphrase entered was incorrect", e.walletpassphrase, "wrong", 60)
        e.walletpassphrase("pass", 60)
        txid = e.sendtoaddress(miner.getnewaddress(), "1.4")
        self.check_quantum_witness(node, txid, k2["address"])
        self.check_quantum_witness(node, txid, qa)
        priv = {d["desc"] for d in e.listdescriptors(True)["descriptors"]}
        assert descsum_create(f"qr({k2['seed']})") in priv
        p.walletpassphrase("pass2", 60)
        txid = p.sendtoaddress(miner.getnewaddress(), "0.5")
        self.check_quantum_witness(node, txid, k3["address"])
        assert q.getaddressinfo(k["address"])["solvable"]
        self.generate(node, 1)


if __name__ == '__main__':
    BTQQuantumWalletTest(__file__).main()
