#!/usr/bin/env python3
"""BQN Explorer - a small, self-contained block explorer for Bitcoin Qnics.

Plain Python 3 standard library. Talks to a local bitcoind only over JSON-RPC
(cookie file or rpcuser/rpcpassword). Read-only: it calls only the RPC methods
listed in READ_ONLY_METHODS. It never touches wallets or keys.

  * Indexer thread: stores every BQN block from the fork height onward in SQLite
    (blocks, transactions with resolved inputs, per-address balance changes).
  * Address balances: the node's scantxoutset over the full UTXO set (this
    includes coins inherited 1:1 at the fork), cached; later BQN blocks are
    applied on top from the index, so a cached scan stays exact.
  * Web pages: home, block, transaction, address, search.

Usage:  python btq_explorer.py --datadir C:\\path\\to\\datadir [--bind 127.0.0.1] [--port 8480]
"""

import argparse
import base64
import hashlib
import html
import json
import os
import queue
import sqlite3
import sys
import threading
import time
import traceback
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, urlparse

FORK_HEIGHT = 979500          # first Bitcoin Qnics block (--fork-height for test chains)
RANDOMX_HEIGHT = 979650       # first RandomX block (--randomx-height for test chains)
# RandomX blocks: difficulty is shown against our own minimum target
# (consensus.powLimitRandomX), as Bitcoin shows it against its own: 1 = the
# easiest the network allows, at the switch. The node's "difficulty" field
# uses Bitcoin's SHA-256 scale, which gives tiny numbers for RandomX.
POW_LIMIT_RANDOMX = int("000fffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff", 16)


def bits_target(bits):
    n = int(bits, 16)
    exp, mant = n >> 24, n & 0x007fffff
    return mant >> (8 * (3 - exp)) if exp <= 3 else mant << (8 * (exp - 3))


def show_difficulty(height, bits, node_difficulty):
    """Difficulty as shown on the site: RandomX scale from RANDOMX_HEIGHT."""
    try:
        if height is not None and bits and int(height) >= RANDOMX_HEIGHT:
            target = bits_target(bits)
            if target > 0:
                return POW_LIMIT_RANDOMX / target
    except (ValueError, TypeError):
        pass
    return node_difficulty


def fmt_hashrate(hps):
    if hps is None:
        return "-"
    for unit, scale in (("TH/s", 1e12), ("GH/s", 1e9), ("MH/s", 1e6), ("kH/s", 1e3)):
        if hps >= scale:
            return f"{hps / scale:.2f} {unit}"
    return f"{hps:.0f} H/s"
HRP = "bc"                    # bech32 prefix (--hrp for test chains)
QHRP = "bqn"                  # prefix of quantum (witness v2) addresses (--qhrp for test chains)
QHRP_FOR = {"bc": "bqn", "tb": "tbqn", "tq": "tqn", "bcrt": "bqnrt"}
NAME = "BQN Explorer"
FULL_NAME = "Bitcoin Qnics (BQN) · Quantum-Proof Bitcoin"
FOOTER = "NICS AI ECOSYSTEM powered by AI Byte Consult Ltd · independent fork, not affiliated with Bitcoin Core"
READ_ONLY_METHODS = {
    "getblockchaininfo", "getblockcount", "getblockhash", "getblock",
    "getmininginfo", "getnetworkhashps", "getnetworkinfo", "scantxoutset", "getrawmempool",
    "getrawtransaction", "getmempoolinfo",
}
SCAN_MAX_AGE = 6 * 3600       # re-scan an address after this many seconds


# ---------------------------------------------------------------- JSON-RPC

class RPCError(Exception):
    pass


class RPC:
    def __init__(self, url, datadir=None, user=None, password=None):
        self.url = url
        self.datadir = datadir
        self.user = user
        self.password = password
        self._id = 0
        self._lock = threading.Lock()

    def _auth(self):
        if self.user is not None:
            raw = f"{self.user}:{self.password or ''}"
        else:
            with open(os.path.join(self.datadir, ".cookie"), "r", encoding="ascii") as f:
                raw = f.read().strip()
        return "Basic " + base64.b64encode(raw.encode()).decode()

    def call(self, method, *params, timeout=60):
        if method not in READ_ONLY_METHODS:
            raise RPCError(f"method not allowed: {method}")
        with self._lock:
            self._id += 1
            rid = self._id
        body = json.dumps({"jsonrpc": "1.0", "id": rid, "method": method,
                           "params": list(params)}).encode()
        req = urllib.request.Request(self.url, data=body, headers={
            "Content-Type": "application/json", "Authorization": self._auth()})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = json.loads(r.read())
        except urllib.error.HTTPError as e:
            try:
                data = json.loads(e.read())
            except Exception:
                raise RPCError(f"HTTP {e.code}")
        if data.get("error"):
            raise RPCError(data["error"].get("message", str(data["error"])))
        return data["result"]


# ---------------------------------------------------------------- addresses

B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
BECH32_CHARSET = "qpzry9x8gf2tvdw0s3jn54khce6mua7l"


def b58decode_check(s):
    n = 0
    for c in s:
        i = B58.find(c)
        if i < 0:
            return None
        n = n * 58 + i
    full = n.to_bytes((n.bit_length() + 7) // 8, "big")
    full = b"\x00" * (len(s) - len(s.lstrip("1"))) + full
    if len(full) < 5:
        return None
    payload, chk = full[:-4], full[-4:]
    if hashlib.sha256(hashlib.sha256(payload).digest()).digest()[:4] != chk:
        return None
    return payload


def _polymod(values):
    gen = [0x3b6a57b2, 0x26508e6d, 0x1ea119fa, 0x3d4233dd, 0x2a1462b3]
    chk = 1
    for v in values:
        top = chk >> 25
        chk = (chk & 0x1ffffff) << 5 ^ v
        for i in range(5):
            chk ^= gen[i] if ((top >> i) & 1) else 0
    return chk


def _hrp_expand(hrp):
    return [ord(x) >> 5 for x in hrp] + [0] + [ord(x) & 31 for x in hrp]


def _convertbits(data, frombits, tobits, pad):
    acc = bits = 0
    ret = []
    maxv = (1 << tobits) - 1
    for v in data:
        acc = (acc << frombits) | v
        bits += frombits
        while bits >= tobits:
            bits -= tobits
            ret.append((acc >> bits) & maxv)
    if pad and bits:
        ret.append((acc << (tobits - bits)) & maxv)
    elif not pad and (bits >= frombits or ((acc << (tobits - bits)) & maxv)):
        return None
    return ret


def segwit_decode(addr, hrp=None):
    hrp = hrp or HRP
    if addr.lower() != addr and addr.upper() != addr:
        return None
    addr = addr.lower()
    pos = addr.rfind("1")
    if pos < 1 or pos + 7 > len(addr) or len(addr) > 90 or addr[:pos] != hrp:
        return None
    data = []
    for c in addr[pos + 1:]:
        i = BECH32_CHARSET.find(c)
        if i < 0:
            return None
        data.append(i)
    const = _polymod(_hrp_expand(hrp) + data)
    if const not in (1, 0x2bc830a3):
        return None
    ver = data[0]
    prog = _convertbits(data[1:-6], 5, 8, False)
    if prog is None or not (2 <= len(prog) <= 40) or ver > 16:
        return None
    if (ver == 0) != (const == 1):          # v0 = bech32, v1+ = bech32m
        return None
    if ver == 0 and len(prog) not in (20, 32):
        return None
    return ver, bytes(prog)


def segwit_encode(hrp, ver, prog):
    data = [ver] + _convertbits(prog, 8, 5, True)
    const = 1 if ver == 0 else 0x2bc830a3
    pm = _polymod(_hrp_expand(hrp) + data + [0] * 6) ^ const
    return hrp + "1" + "".join(BECH32_CHARSET[d] for d in data) + "".join(BECH32_CHARSET[(pm >> 5 * (5 - i)) & 31] for i in range(6))


def to_canon(addr):
    """Quantum addresses are stored in their older Bitcoin spelling (bc1z…), as the address index has them."""
    if not addr:
        return addr
    dec = segwit_decode(addr, QHRP)
    if dec and dec[0] == 2 and len(dec[1]) == 32:
        return segwit_encode(HRP, 2, dec[1])
    return addr


def to_show(addr):
    """Quantum addresses are shown with their own prefix (bqn1z…)."""
    if not addr:
        return addr
    dec = segwit_decode(addr, HRP)
    if dec and dec[0] == 2 and len(dec[1]) == 32:
        return segwit_encode(QHRP, 2, dec[1])
    return addr


def address_info(addr):
    """Return (kind, description) for a mainnet address, or None if invalid."""
    addr = addr.strip()
    if addr[:1] in ("1", "3"):
        p = b58decode_check(addr)
        if p is None or len(p) != 21:
            return None
        if p[0] == 0:
            return ("p2pkh", "Legacy (P2PKH)")
        if p[0] == 5:
            return ("p2sh", "Script hash (P2SH)")
        return None
    dec = segwit_decode(addr)
    if dec is None:
        dec = segwit_decode(addr, QHRP)
        if dec is None or dec[0] != 2 or len(dec[1]) != 32:
            return None
    ver, prog = dec
    if ver == 0:
        return ("p2wpkh", "SegWit v0 (P2WPKH)") if len(prog) == 20 else ("p2wsh", "SegWit v0 script (P2WSH)")
    if ver == 1 and len(prog) == 32:
        return ("p2tr", "Taproot (P2TR)")
    if ver == 2 and len(prog) == 32:
        return ("quantum", "Quantum ML-DSA-44 (witness v2, SHA256 of public key)")
    return ("witness", f"Witness v{ver}")


# ---------------------------------------------------------------- database

SCHEMA = """
CREATE TABLE IF NOT EXISTS blocks(height INTEGER PRIMARY KEY, hash TEXT UNIQUE, prev TEXT,
    time INTEGER, ntx INTEGER, size INTEGER, weight INTEGER, reward INTEGER, bits TEXT, difficulty REAL);
CREATE TABLE IF NOT EXISTS txs(txid TEXT PRIMARY KEY, height INTEGER, idx INTEGER,
    size INTEGER, vsize INTEGER, fee INTEGER, coinbase INTEGER, data TEXT);
CREATE INDEX IF NOT EXISTS txs_height ON txs(height);
CREATE TABLE IF NOT EXISTS addr_tx(address TEXT, txid TEXT, height INTEGER, delta INTEGER,
    PRIMARY KEY(address, txid));
CREATE INDEX IF NOT EXISTS addr_tx_h ON addr_tx(address, height);
CREATE TABLE IF NOT EXISTS addr_scan(address TEXT PRIMARY KEY, total INTEGER, utxos INTEGER,
    height INTEGER, scanned_at INTEGER);
CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
"""


def db_connect(path):
    con = sqlite3.connect(path, timeout=30)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    return con


def sats(btc):
    return int(round(float(btc) * 100_000_000))


def fmt(s):
    if s is None:
        return "-"
    neg = s < 0
    s = abs(int(s))
    txt = f"{s // 100_000_000:,}.{s % 100_000_000:08d}".replace(",", " ")
    return ("-" if neg else "") + txt + " BQN"


# ---------------------------------------------------------------- indexer

class Indexer(threading.Thread):
    daemon = True

    def __init__(self, rpc, dbpath, log):
        super().__init__(name="indexer")
        self.rpc, self.dbpath, self.log = rpc, dbpath, log
        self.status = "starting"
        self.tip = None

    def run(self):
        con = db_connect(self.dbpath)
        while True:
            try:
                self.step(con)
            except Exception as e:
                self.status = f"error: {e}"
                self.log("indexer: " + traceback.format_exc().strip().splitlines()[-1])
            time.sleep(10)

    def step(self, con):
        tip = self.rpc.call("getblockcount")
        self.tip = tip
        row = con.execute("SELECT height, hash FROM blocks ORDER BY height DESC LIMIT 1").fetchone()
        # reorg check: walk back while our stored hash differs from the node's
        while row and row["height"] >= FORK_HEIGHT:
            if row["height"] <= tip and self.rpc.call("getblockhash", row["height"]) == row["hash"]:
                break
            self.log(f"indexer: reorg, dropping block {row['height']}")
            self.drop_block(con, row["height"])
            row = con.execute("SELECT height, hash FROM blocks ORDER BY height DESC LIMIT 1").fetchone()
        h = row["height"] + 1 if row else FORK_HEIGHT
        if h > tip:
            self.status = "synced"
            return
        while h <= tip:
            self.status = f"indexing {h} / {tip}"
            self.index_block(con, h)
            h += 1
        self.status = "synced"

    def drop_block(self, con, height):
        with con:
            con.execute("DELETE FROM addr_tx WHERE height=?", (height,))
            con.execute("DELETE FROM txs WHERE height=?", (height,))
            con.execute("DELETE FROM blocks WHERE height=?", (height,))
            # cached scans taken at or after this height may include the dropped block
            con.execute("DELETE FROM addr_scan WHERE height>=?", (height,))

    def index_block(self, con, height):
        bh = self.rpc.call("getblockhash", height)
        b = self.rpc.call("getblock", bh, 3, timeout=300)
        reward = 0
        tx_rows, addr_rows = [], []
        for i, tx in enumerate(b["tx"]):
            coinbase = "coinbase" in tx["vin"][0]
            vin, delta = [], {}
            if not coinbase:
                for x in tx["vin"]:
                    p = x.get("prevout") or {}
                    spk = p.get("scriptPubKey", {})
                    a = to_canon(spk.get("address"))
                    v = sats(p.get("value", 0))
                    vin.append({"txid": x.get("txid"), "vout": x.get("vout"), "address": a,
                                "type": spk.get("type"), "value": v})
                    if a:
                        delta[a] = delta.get(a, 0) - v
            vout = []
            for o in tx["vout"]:
                spk = o["scriptPubKey"]
                a = to_canon(spk.get("address"))
                v = sats(o["value"])
                vout.append({"n": o["n"], "address": a, "type": spk.get("type"), "value": v})
                if a:
                    delta[a] = delta.get(a, 0) + v
                if coinbase:
                    reward += v
            fee = sats(tx["fee"]) if "fee" in tx else None
            data = json.dumps({"vin": vin, "vout": vout}, separators=(",", ":"))
            tx_rows.append((tx["txid"], height, i, tx.get("size"), tx.get("vsize"), fee,
                            1 if coinbase else 0, data))
            for a, d in delta.items():
                addr_rows.append((a, tx["txid"], height, d))
        with con:
            con.execute("INSERT OR REPLACE INTO blocks VALUES(?,?,?,?,?,?,?,?,?,?)",
                        (height, bh, b.get("previousblockhash"), b["time"], len(b["tx"]),
                         b.get("size"), b.get("weight"), reward, b.get("bits"), b.get("difficulty")))
            con.executemany("INSERT OR REPLACE INTO txs VALUES(?,?,?,?,?,?,?,?)", tx_rows)
            con.executemany("INSERT OR REPLACE INTO addr_tx VALUES(?,?,?,?)", addr_rows)


# ---------------------------------------------------------------- address scans

class Scanner(threading.Thread):
    """One scantxoutset at a time (the node allows only one)."""
    daemon = True

    def __init__(self, rpc, dbpath, log):
        super().__init__(name="scanner")
        self.rpc, self.dbpath, self.log = rpc, dbpath, log
        self.q = queue.Queue()
        self.pending = set()
        self.current = None
        self.lock = threading.Lock()

    def request(self, addr):
        with self.lock:
            # each scan takes ~2 min of node time; cap the queue so it can't be flooded
            if addr in self.pending or len(self.pending) >= 20:
                return
            self.pending.add(addr)
        self.q.put(addr)

    def position(self, addr):
        with self.lock:
            if self.current == addr:
                return 0
            return len(self.pending) if addr in self.pending else None

    def run(self):
        con = db_connect(self.dbpath)
        while True:
            addr = self.q.get()
            with self.lock:
                self.current = addr
            try:
                t = time.time()
                r = self.rpc.call("scantxoutset", "start", [f"addr({addr})"], timeout=1800)
                if r and r.get("success"):
                    with con:
                        con.execute("INSERT OR REPLACE INTO addr_scan VALUES(?,?,?,?,?)",
                                    (addr, sats(r["total_amount"]), len(r.get("unspents", [])),
                                     r["height"], int(time.time())))
                    self.log(f"scan {addr[:12]}… {time.time() - t:.0f}s height {r['height']}")
            except Exception as e:
                self.log(f"scan error {addr[:12]}…: {e}")
            finally:
                with self.lock:
                    self.pending.discard(addr)
                    self.current = None


# ---------------------------------------------------------------- web

CSS = """
*{box-sizing:border-box}body{margin:0;font-family:system-ui,Segoe UI,Roboto,sans-serif;background:#f6f7f9;color:#1d232b}
a{color:#1b5fbf;text-decoration:none}a:hover{text-decoration:underline}
header{background:#14213d;color:#fff;padding:14px 24px;display:flex;gap:24px;align-items:center;flex-wrap:wrap}
header a{color:#fff;font-weight:600;font-size:18px}header small{color:#b8c4dc}
form{margin-left:auto;display:flex;gap:6px}input{width:min(560px,70vw);padding:8px 10px;border:0;border-radius:6px;font-size:14px}
button{padding:8px 14px;border:0;border-radius:6px;background:#fca311;font-weight:600;cursor:pointer}
main{max-width:1100px;margin:24px auto;padding:0 16px}
.card{background:#fff;border-radius:10px;padding:18px 20px;margin-bottom:18px;box-shadow:0 1px 3px rgba(0,0,0,.08)}
h1{font-size:20px;margin:0 0 12px}h2{font-size:16px;margin:0 0 10px}
table{width:100%;border-collapse:collapse;font-size:14px}td,th{padding:7px 8px;border-bottom:1px solid #eef0f3;text-align:left;vertical-align:top}
th{color:#5b6573;font-weight:600}.mono{font-family:Consolas,Menlo,monospace;word-break:break-all}
.num{text-align:right;white-space:nowrap}.kv td:first-child{color:#5b6573;width:200px}
.tag{display:inline-block;padding:2px 8px;border-radius:10px;background:#e8eefb;font-size:12px}
.q{background:#e6f6ec;color:#166534}.pos{color:#166534}.neg{color:#b42318}.muted{color:#6b7480;font-size:13px}
footer{text-align:center;color:#7a8391;font-size:12px;padding:24px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px}
.stat b{display:block;font-size:20px;margin-top:4px}
"""


def esc(x):
    return html.escape(str(x), quote=True)


def ts(t):
    return time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime(t)) if t else "-"


def addr_link(a, typ=None):
    if a:
        a = to_show(a)
        return f'<a class="mono" href="/address/{quote(a)}">{esc(a)}</a>'
    return f'<span class="muted">{esc(typ or "no address")}</span>'


class AddrIndex:
    """Full address -> balance table built from a UTXO snapshot by btq_utxo_index.py."""

    def __init__(self, path):
        self.path = path
        con = self.connect()
        meta = dict(con.execute("SELECT k, v FROM meta").fetchall())
        con.close()
        if meta.get("complete") != "1":
            raise ValueError(f"address index {path} is not complete")
        self.height = int(meta["base_height"])
        self.addresses = int(meta["addresses"])
        self.built_at = int(meta["built_at"])
        self.total_sat = int(meta["total_sat"])

    def connect(self):
        return sqlite3.connect(f"file:{quote(self.path)}?mode=ro", uri=True, timeout=30)

    def range_sum(self, lo, hi):
        """{address: total} for lo <= address < hi (used for bc1z… quantum addresses)."""
        con = self.connect()
        try:
            return dict(con.execute("SELECT address, total FROM addr WHERE address>=? AND address<?", (lo, hi)).fetchall())
        finally:
            con.close()

    def get(self, addr):
        con = self.connect()
        try:
            r = con.execute("SELECT total, utxos FROM addr WHERE address=?", (addr,)).fetchone()
        finally:
            con.close()
        return {"total": r[0] if r else 0, "utxos": r[1] if r else 0,
                "height": self.height, "scanned_at": self.built_at}


class App:
    def __init__(self, rpc, dbpath, indexer, scanner, addr_index=None):
        self.rpc, self.dbpath, self.indexer, self.scanner = rpc, dbpath, indexer, scanner
        self.addr_index = addr_index

    def quantum_stats(self, con):
        """BQN held on quantum (witness v2, bc1z…) addresses and the share of all coins.

        Cached for 60 s. With the full address index: index at its base height plus
        BQN changes after it; without it, only outputs created since the fork."""
        now = time.time()
        c = getattr(self, "_qcache", None)
        if c and now - c[0] < 60:
            return c[1]
        lo, hi = HRP + "1z", HRP + "1{"
        base_h = self.addr_index.height if self.addr_index else -1
        bal = dict(self.addr_index.range_sum(lo, hi)) if self.addr_index else {}
        for r in con.execute("SELECT address, SUM(delta) FROM addr_tx WHERE address>=? AND address<? AND height>? "
                             "GROUP BY address", (lo, hi, base_h)):
            bal[r[0]] = bal.get(r[0], 0) + r[1]
        q_sat = sum(v for v in bal.values() if v > 0)
        q_addrs = sum(1 for v in bal.values() if v > 0)
        supply = None
        if self.addr_index:
            # new coins after the index = coinbase outputs minus the fees they collected
            minted = con.execute("SELECT COALESCE(SUM(reward),0) FROM blocks WHERE height>?", (base_h,)).fetchone()[0]
            fees = con.execute("SELECT COALESCE(SUM(fee),0) FROM txs WHERE height>? AND coinbase=0", (base_h,)).fetchone()[0]
            supply = self.addr_index.total_sat + minted - fees
        res = {"sat": q_sat, "addresses": q_addrs, "supply_sat": supply,
               "share": (q_sat / supply) if supply else None}
        self._qcache = (now, res)
        return res

    def mempool(self):
        try:
            mp = self.rpc.call("getrawmempool", True)
        except Exception:
            return None
        rows = []
        for txid, e in mp.items():
            fee = e.get("fees", {}).get("base", e.get("fee"))
            rows.append({"txid": txid, "vsize": e.get("vsize"), "fee": sats(fee) if fee is not None else None,
                         "time": e.get("time")})
        rows.sort(key=lambda r: r["time"] or 0, reverse=True)
        return rows

    def balance_base(self, con, addr):
        """(source, row): the full address index if loaded, else a cached scantxoutset."""
        if self.addr_index is not None:
            return "index", self.addr_index.get(addr)
        scan = con.execute("SELECT * FROM addr_scan WHERE address=?", (addr,)).fetchone()
        if scan is None or time.time() - scan["scanned_at"] > SCAN_MAX_AGE:
            self.scanner.request(addr)
        return "scan", scan

    def page(self, title, body, refresh=None):
        meta = f'<meta http-equiv="refresh" content="{refresh}">' if refresh else ""
        return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">{meta}
<title>{esc(title)} · {NAME}</title><style>{CSS}</style></head><body>
<header><a href="/">{NAME}</a><small>{FULL_NAME}</small><a href="/mempool" style="font-size:14px;font-weight:500">Unconfirmed</a>
<form action="/search"><input name="q" placeholder="Block height, block hash, transaction id or address"><button>Search</button></form></header>
<main>{body}</main><footer>{FOOTER}</footer></body></html>"""

    # -- pages
    def home(self, con):
        tip = self.indexer.tip
        rows = con.execute("SELECT * FROM blocks ORDER BY height DESC LIMIT 25").fetchall()
        first = con.execute("SELECT * FROM blocks WHERE height=?", (FORK_HEIGHT,)).fetchone()
        nblocks = con.execute("SELECT COUNT(*) FROM blocks").fetchone()[0]
        ntx = con.execute("SELECT COUNT(*) FROM txs").fetchone()[0]
        diff = None
        hashps = None
        if rows:
            diff = show_difficulty(rows[0]["height"], rows[0]["bits"], rows[0]["difficulty"])
        try:
            # Average over the last blocks, RandomX blocks only: SHA-256 work
            # before the switch is not comparable.
            window = min(30, (tip or 0) - RANDOMX_HEIGHT)
            if window > 0:
                hashps = float(self.rpc.call("getnetworkhashps", window))
        except Exception:
            hashps = None
        q = self.quantum_stats(con)
        mp = self.mempool()
        stats = f"""<div class="card"><div class="grid">
<div class="stat">Height<b>{esc(tip if tip is not None else '-')}</b></div>
<div class="stat">BQN blocks<b>{nblocks}</b></div>
<div class="stat">BQN transactions<b>{ntx}</b></div>
<div class="stat">Difficulty<b>{esc(f'{diff:.4g}' if diff is not None else '-')}</b></div>
<div class="stat">Network hashrate<b>{esc(fmt_hashrate(hashps))}</b></div>
<div class="stat">Unconfirmed<b><a href="/mempool">{len(mp) if mp is not None else '-'}</a></b></div>
</div>
<div class="grid" style="margin-top:12px">
<div class="stat">Quantum-protected<b>{fmt(q['sat'])}</b></div>
<div class="stat">Quantum addresses<b>{q['addresses']}</b></div>
<div class="stat">Share of all coins<b>{(f"{q['share'] * 100:.6f} %") if q['share'] is not None else '-'}</b></div>
</div><p class="muted">Quantum-protected = coins on bqn1z… addresses (ML-DSA-44, witness v2). All other coins, including every
balance carried over from Bitcoin, stay spendable with their old keys; their owners can move them to a bqn1z… address at any time.</p><p class="muted">Indexer: {esc(self.indexer.status)}.{(' Address index: ' + format(self.addr_index.addresses, ',') + ' addresses at block ' + str(self.addr_index.height) + '.') if self.addr_index else ''} Bitcoin Qnics forked from Bitcoin at block {FORK_HEIGHT - 1:,}; every
Bitcoin balance at that block exists 1:1 on BQN. The first BQN block is {FORK_HEIGHT:,}{(' (parent ' + esc(first['prev']) + ')') if first else ''}.</p></div>"""
        trs = "".join(
            f"<tr><td><a href='/block/{r['height']}'>{r['height']}</a></td><td>{ts(r['time'])}</td>"
            f"<td class='num'>{r['ntx']}</td><td class='num'>{fmt(r['reward'])}</td>"
            f"<td class='mono'><a href='/block/{r['hash']}'>{esc(r['hash'][:24])}…</a></td></tr>" for r in rows)
        blocks = f"""<div class="card"><h2>Latest blocks</h2><table><tr><th>Height</th><th>Time</th>
<th class="num">Txs</th><th class="num">Coinbase output</th><th>Hash</th></tr>{trs}</table></div>"""
        return self.page("Home", stats + blocks, refresh=60)

    def block(self, con, key):
        if key.isdigit():
            r = con.execute("SELECT * FROM blocks WHERE height=?", (int(key),)).fetchone()
        else:
            r = con.execute("SELECT * FROM blocks WHERE hash=?", (key.lower(),)).fetchone()
        if not r:
            if key.isdigit() and int(key) < FORK_HEIGHT:
                return self.page("Block", f"<div class='card'><h1>Block {esc(key)}</h1><p>This is a Bitcoin block from before the fork. "
                                 f"BQN Explorer v1 indexes Bitcoin Qnics blocks from {FORK_HEIGHT} onward; balances from earlier blocks "
                                 f"are included on address pages.</p></div>")
            return None
        txs = con.execute("SELECT txid, coinbase, fee, data FROM txs WHERE height=? ORDER BY idx", (r["height"],)).fetchall()
        trs = []
        for t in txs:
            d = json.loads(t["data"])
            out = sum(o["value"] for o in d["vout"])
            trs.append(f"<tr><td class='mono'><a href='/tx/{t['txid']}'>{esc(t['txid'])}</a>"
                       f"{' <span class=tag>coinbase</span>' if t['coinbase'] else ''}</td>"
                       f"<td class='num'>{fmt(out)}</td><td class='num'>{fmt(t['fee']) if t['fee'] is not None else '-'}</td></tr>")
        nav = []
        if r["height"] > FORK_HEIGHT:
            nav.append(f"<a href='/block/{r['height'] - 1}'>← {r['height'] - 1}</a>")
        nxt = con.execute("SELECT height FROM blocks WHERE height=?", (r["height"] + 1,)).fetchone()
        if nxt:
            nav.append(f"<a href='/block/{nxt[0]}'>{nxt[0]} →</a>")
        prev = (f"<a class='mono' href='/block/{r['prev']}'>{esc(r['prev'])}</a>" if r["height"] > FORK_HEIGHT
                else f"<span class='mono'>{esc(r['prev'])}</span> <span class='tag'>last Bitcoin block {FORK_HEIGHT - 1}</span>")
        body = f"""<div class="card"><h1>Block {r['height']}</h1><table class="kv">
<tr><td>Hash</td><td class="mono">{esc(r['hash'])}</td></tr>
<tr><td>Previous block</td><td>{prev}</td></tr>
<tr><td>Time</td><td>{ts(r['time'])}</td></tr>
<tr><td>Transactions</td><td>{r['ntx']}</td></tr>
<tr><td>Coinbase output</td><td>{fmt(r['reward'])}</td></tr>
<tr><td>Size / weight</td><td>{esc(r['size'])} B / {esc(r['weight'])} WU</td></tr>
<tr><td>Difficulty (bits)</td><td>{esc(f"{show_difficulty(r['height'], r['bits'], r['difficulty']):.6g}" if r['difficulty'] is not None else '-')} ({esc(r['bits'])}){' <span class="tag">RandomX</span>' if r['height'] >= RANDOMX_HEIGHT else ''}</td></tr>
</table><p>{' · '.join(nav)}</p></div>
<div class="card"><h2>Transactions</h2><table><tr><th>Transaction</th><th class="num">Outputs</th><th class="num">Fee</th></tr>{''.join(trs)}</table></div>"""
        return self.page(f"Block {r['height']}", body)

    def tx(self, con, txid):
        t = con.execute("SELECT * FROM txs WHERE txid=?", (txid.lower(),)).fetchone()
        if not t:
            return self.mempool_tx(txid.lower())
        d = json.loads(t["data"])
        if t["coinbase"]:
            ins = "<tr><td colspan=2><span class='tag'>coinbase</span> new coins (block reward + fees)</td></tr>"
        else:
            ins = "".join(f"<tr><td>{addr_link(i['address'], i['type'])}<div class='muted mono'>"
                          f"<a href='/tx/{esc(i['txid'])}'>{esc(i['txid'][:16])}…</a>:{esc(i['vout'])}</div></td>"
                          f"<td class='num'>{fmt(i['value'])}</td></tr>" for i in d["vin"])
        qspan = " <span class='tag q'>quantum</span>"

        def is_q(a):
            i = address_info(a) if a else None
            return bool(i and i[0] == "quantum")
        outs = "".join(f"<tr><td>{addr_link(o['address'], o['type'])}{qspan if is_q(o['address']) else ''}</td>"
                       f"<td class='num'>{fmt(o['value'])}</td></tr>" for o in d["vout"])
        total = sum(o["value"] for o in d["vout"])
        body = f"""<div class="card"><h1>Transaction</h1><table class="kv">
<tr><td>Transaction id</td><td class="mono">{esc(t['txid'])}</td></tr>
<tr><td>Block</td><td><a href="/block/{t['height']}">{t['height']}</a></td></tr>
<tr><td>Size / vsize</td><td>{esc(t['size'])} B / {esc(t['vsize'])} vB</td></tr>
<tr><td>Total output</td><td>{fmt(total)}</td></tr>
<tr><td>Fee</td><td>{fmt(t['fee']) if t['fee'] is not None else '-'}</td></tr></table></div>
<div class="card grid" style="grid-template-columns:1fr 1fr">
<div><h2>Inputs</h2><table>{ins}</table></div><div><h2>Outputs</h2><table>{outs}</table></div></div>"""
        return self.page("Transaction", body)

    def address(self, con, addr):
        info = address_info(addr)
        if not info:
            return self.page("Address", f"<div class='card'><h1>Invalid address</h1><p class='mono'>{esc(addr)}</p>"
                             "<p>Supported: 1…, 3…, bc1q…, bc1p… and quantum bqn1z… mainnet addresses.</p></div>")
        kind, desc = info
        if kind != "p2pkh" and kind != "p2sh":
            addr = addr.lower()
        typed = addr
        addr = to_canon(addr)
        shown = to_show(addr)
        old_note = ""
        if kind == "quantum":
            old_note = (f"<tr><td>Older spelling</td><td><span class='mono'>{esc(addr)}</span><div class='muted'>"
                        + ("You entered the older Bitcoin-style spelling of this address. " if typed != shown else "")
                        + "Same address and same coins: only the prefix and the last 6 characters (checksum) differ. "
                        "Wallets accept both; new wallets show bqn1z….</div></td></tr>")
        source, scan = self.balance_base(con, addr)
        pos = self.scanner.position(addr) if source == "scan" else None
        rows = con.execute("SELECT a.txid, a.height, a.delta, b.time FROM addr_tx a LEFT JOIN blocks b ON b.height=a.height "
                           "WHERE a.address=? ORDER BY a.height DESC LIMIT 500", (addr,)).fetchall()
        refresh = None
        if scan is not None:
            later = con.execute("SELECT COALESCE(SUM(delta),0) FROM addr_tx WHERE address=? AND height>?",
                                (addr, scan["height"])).fetchone()[0]
            bal = f"<b style='font-size:22px'>{fmt(scan['total'] + later)}</b>"
            if source == "index":
                note = (f"Full address index at block {scan['height']} plus BQN blocks since. "
                        f"Includes coins held at the fork (1:1 with Bitcoin at block {FORK_HEIGHT - 1}).")
            else:
                note = (f"Unspent outputs scanned at block {scan['height']} ({ts(scan['scanned_at'])}), "
                        f"plus BQN blocks indexed since. Includes coins held at the fork (1:1 with Bitcoin at block {FORK_HEIGHT - 1}).")
            if pos is not None:
                note += " A fresh scan is running."
        else:
            refresh = 10
            bal = "<b>scanning…</b>"
            wait = "now" if pos == 0 else (f"queue position {pos}" if pos else "queued")
            note = (f"The node is scanning all unspent coins for this address ({wait}). This takes about 2 minutes "
                    "the first time; the page refreshes by itself.")
        trs = "".join(f"<tr><td class='mono'><a href='/tx/{r['txid']}'>{esc(r['txid'])}</a></td>"
                      f"<td><a href='/block/{r['height']}'>{r['height']}</a></td><td>{ts(r['time'])}</td>"
                      f"<td class='num {'pos' if r['delta'] >= 0 else 'neg'}'>{('+' if r['delta'] >= 0 else '') + fmt(r['delta'])}</td></tr>"
                      for r in rows) or f"<tr><td colspan=4 class='muted'>No transactions since block {FORK_HEIGHT}.</td></tr>"
        qtag = " <span class='tag q'>quantum-safe</span>" if kind == "quantum" else ""
        body = f"""<div class="card"><h1>Address{qtag}</h1><table class="kv">
<tr><td>Address</td><td class="mono">{esc(shown)}</td></tr>{old_note}
<tr><td>Type</td><td>{esc(desc)}</td></tr>
<tr><td>Balance</td><td>{bal}<div class="muted">{esc(note)}</div></td></tr>
<tr><td>Unspent outputs{(' at block ' + str(scan['height'])) if source == 'index' else ''}</td><td>{esc(scan['utxos']) if scan is not None else '-'}</td></tr></table></div>
<div class="card"><h2>BQN transactions (since block {FORK_HEIGHT})</h2>
<table><tr><th>Transaction</th><th>Block</th><th>Time</th><th class="num">Change</th></tr>{trs}</table>
<p class="muted">Transactions from before the fork are Bitcoin history and are not listed in v1.</p></div>"""
        return self.page("Address", body, refresh=refresh)

    def mempool_tx(self, txid):
        if len(txid) != 64 or any(c not in "0123456789abcdef" for c in txid):
            return None
        mp = {r["txid"]: r for r in (self.mempool() or [])}
        if txid not in mp:
            return None
        try:
            d = self.rpc.call("getrawtransaction", txid, True)
        except Exception:
            return None
        e = mp[txid]
        ins = "".join(f"<tr><td class='mono'><a href='/tx/{esc(i.get('txid', ''))}'>{esc(i.get('txid', '')[:16])}…</a>:{esc(i.get('vout'))}</td></tr>"
                      for i in d["vin"])
        outs = ""
        total = 0
        for o in d["vout"]:
            spk = o["scriptPubKey"]
            a = spk.get("address")
            v = sats(o["value"])
            total += v
            i = address_info(a) if a else None
            qtag = " <span class='tag q'>quantum</span>" if i and i[0] == "quantum" else ""
            outs += f"<tr><td>{addr_link(a, spk.get('type'))}{qtag}</td><td class='num'>{fmt(v)}</td></tr>"
        body = f"""<div class="card"><h1>Transaction <span class="tag">unconfirmed</span></h1><table class="kv">
<tr><td>Transaction id</td><td class="mono">{esc(txid)}</td></tr>
<tr><td>Status</td><td>Waiting for the next block (in the node's mempool since {ts(e['time']) if e['time'] else '-'})</td></tr>
<tr><td>Size / vsize</td><td>{esc(d.get('size'))} B / {esc(d.get('vsize'))} vB</td></tr>
<tr><td>Total output</td><td>{fmt(total)}</td></tr>
<tr><td>Fee</td><td>{fmt(e['fee']) if e['fee'] is not None else '-'}</td></tr></table></div>
<div class="card grid" style="grid-template-columns:1fr 1fr">
<div><h2>Inputs</h2><table>{ins}</table></div><div><h2>Outputs</h2><table>{outs}</table></div></div>"""
        return self.page("Transaction", body, refresh=30)

    def mempool_page(self):
        rows = self.mempool()
        if rows is None:
            body = "<div class='card'><h1>Unconfirmed transactions</h1><p>The node did not answer.</p></div>"
            return self.page("Unconfirmed", body, refresh=30)
        trs = "".join(f"<tr><td class='mono'><a href='/tx/{r['txid']}'>{esc(r['txid'])}</a></td>"
                      f"<td>{ts(r['time']) if r['time'] else '-'}</td><td class='num'>{esc(r['vsize'])}</td>"
                      f"<td class='num'>{fmt(r['fee'])}</td></tr>" for r in rows[:500]) \
            or "<tr><td colspan=4 class='muted'>No unconfirmed transactions right now.</td></tr>"
        body = f"""<div class="card"><h1>Unconfirmed transactions ({len(rows)})</h1>
<p class="muted">Transactions the node has accepted and that wait for the next block. The page refreshes every 30 seconds.</p>
<table><tr><th>Transaction</th><th>Seen</th><th class="num">vsize</th><th class="num">Fee</th></tr>{trs}</table></div>"""
        return self.page("Unconfirmed", body, refresh=30)

    def search(self, con, q):
        q = q.strip()
        if not q:
            return ("redirect", "/")
        if q.isdigit():
            return ("redirect", f"/block/{int(q)}")
        if len(q) == 64 and all(c in "0123456789abcdefABCDEF" for c in q):
            if con.execute("SELECT 1 FROM blocks WHERE hash=?", (q.lower(),)).fetchone():
                return ("redirect", f"/block/{q.lower()}")
            if con.execute("SELECT 1 FROM txs WHERE txid=?", (q.lower(),)).fetchone():
                return ("redirect", f"/tx/{q.lower()}")
            if any(r["txid"] == q.lower() for r in (self.mempool() or [])):
                return ("redirect", f"/tx/{q.lower()}")
            return ("page", self.page("Not found", f"<div class='card'><h1>Not found</h1><p class='mono'>{esc(q)}</p>"
                                      f"<p>No BQN block or transaction with this hash (v1 indexes blocks from {FORK_HEIGHT}).</p></div>"))
        if address_info(q):
            info = address_info(q)
            if info[0] not in ("p2pkh", "p2sh"):
                q = to_show(to_canon(q.lower()))
            return ("redirect", f"/address/{quote(q)}")
        return ("page", self.page("Not found", f"<div class='card'><h1>Not understood</h1><p class='mono'>{esc(q)}</p>"
                                  "<p>Enter a block height, block hash, transaction id or address.</p></div>"))

    def api(self, con, path):
        parts = path.strip("/").split("/")
        if parts[1:] == ["status"]:
            return {"tip": self.indexer.tip, "indexer": self.indexer.status,
                    "address_index": ({"height": self.addr_index.height, "addresses": self.addr_index.addresses}
                                      if self.addr_index else None),
                    "blocks": con.execute("SELECT COUNT(*) FROM blocks").fetchone()[0],
                    "quantum": self.quantum_stats(con)}
        if parts[1:] == ["mempool"]:
            return {"transactions": self.mempool()}
        if len(parts) == 3 and parts[1] == "address":
            a = parts[2]
            info = address_info(a)
            if not info:
                return {"error": "invalid address"}
            if info[0] not in ("p2pkh", "p2sh"):
                a = to_canon(a.lower())
            source, scan = self.balance_base(con, a)
            if scan is None:
                return {"address": to_show(a), "status": "scanning"}
            later = con.execute("SELECT COALESCE(SUM(delta),0) FROM addr_tx WHERE address=? AND height>?",
                                (a, scan["height"])).fetchone()[0]
            return {"address": to_show(a), "type": info[0], "balance_sat": scan["total"] + later,
                    "scanned_height": scan["height"], "scanned_at": scan["scanned_at"], "source": source}
        return None


def make_handler(app, log):
    class H(BaseHTTPRequestHandler):
        server_version = "BQNExplorer/1"

        def log_message(self, f, *a):
            pass

        def send(self, code, body, ctype="text/html; charset=utf-8", extra=None):
            data = body.encode("utf-8") if isinstance(body, str) else body
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; img-src 'self'")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            u = urlparse(self.path)
            path = u.path
            con = db_connect(app.dbpath)
            try:
                res = None
                if path == "/":
                    res = app.home(con)
                elif path.startswith("/block/"):
                    res = app.block(con, path[7:])
                elif path == "/mempool":
                    res = app.mempool_page()
                elif path.startswith("/tx/"):
                    res = app.tx(con, path[4:])
                elif path.startswith("/address/"):
                    from urllib.parse import unquote
                    res = app.address(con, unquote(path[9:]))
                elif path == "/search":
                    kind, val = app.search(con, parse_qs(u.query).get("q", [""])[0])
                    if kind == "redirect":
                        self.send(302, "", extra={"Location": val})
                        return
                    res = val
                elif path.startswith("/api/"):
                    j = app.api(con, path)
                    if j is not None:
                        self.send(200, json.dumps(j), "application/json")
                        return
                if res is None:
                    self.send(404, app.page("Not found", "<div class='card'><h1>Not found</h1></div>"))
                else:
                    self.send(200, res)
            except Exception:
                log("http: " + traceback.format_exc().strip().splitlines()[-1])
                self.send(500, app.page("Error", "<div class='card'><h1>Something went wrong</h1>"
                                        "<p>Is the BQN node running?</p></div>"))
            finally:
                con.close()
    return H


def main():
    global FORK_HEIGHT, RANDOMX_HEIGHT, HRP, QHRP
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser(description=FULL_NAME)
    ap.add_argument("--datadir", required=True, help="bitcoind data directory (for the .cookie file)")
    ap.add_argument("--rpcurl", default="http://127.0.0.1:8432/", help="BQN mainnet RPC port is 8432")
    ap.add_argument("--rpcuser")
    ap.add_argument("--rpcpassword")
    ap.add_argument("--bind", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8480)
    ap.add_argument("--db", default=os.path.join(here, "data", "btq-explorer.sqlite"))
    ap.add_argument("--fork-height", type=int, default=FORK_HEIGHT, help="first BQN block (test chains only)")
    ap.add_argument("--randomx-height", type=int, default=RANDOMX_HEIGHT, help="first RandomX block (test chains only)")
    ap.add_argument("--hrp", default=HRP, help="bech32 address prefix (test chains only)")
    ap.add_argument("--qhrp", default=None, help="quantum address prefix (default from --hrp: bc→bqn, bcrt→bqnrt, tq→tqn)")
    ap.add_argument("--addr-index", default=os.path.join(here, "data", "addrindex.sqlite"),
                    help="full address index from btq_utxo_index.py (used if the file exists)")
    args = ap.parse_args()
    FORK_HEIGHT, RANDOMX_HEIGHT, HRP = args.fork_height, args.randomx_height, args.hrp
    QHRP = args.qhrp or QHRP_FOR.get(HRP, HRP + "qn")

    os.makedirs(os.path.dirname(args.db), exist_ok=True)
    logpath = os.path.join(os.path.dirname(args.db), "explorer.log")
    loglock = threading.Lock()

    def log(msg):
        line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}"
        with loglock:
            print(line, flush=True)
            with open(logpath, "a", encoding="utf-8") as f:
                f.write(line + "\n")

    con = db_connect(args.db)
    con.executescript(SCHEMA)
    con.close()

    rpc = RPC(args.rpcurl, args.datadir, args.rpcuser, args.rpcpassword)
    indexer = Indexer(rpc, args.db, log)
    scanner = Scanner(rpc, args.db, log)
    indexer.start()
    scanner.start()
    addr_index = None
    if args.addr_index and os.path.exists(args.addr_index):
        addr_index = AddrIndex(args.addr_index)
        log(f"address index: {addr_index.addresses:,} addresses at block {addr_index.height}")
    app = App(rpc, args.db, indexer, scanner, addr_index)
    srv = ThreadingHTTPServer((args.bind, args.port), make_handler(app, log))
    log(f"{FULL_NAME} on http://{args.bind}:{args.port}/  (node {args.rpcurl}, db {args.db})")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
