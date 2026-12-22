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
import re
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
    "getrawtransaction", "getmempoolinfo", "getsecurityinfo", "getchaintips",
}
PAUSE_GAP = 2 * 3600          # a gap between blocks longer than this is a pause in mining
STALE_BRANCH_LAG = 6          # a side branch this many blocks behind the tip...
STALE_BRANCH_AGE = 24 * 3600  # ...with no new block for this long is dead: no warning
HASHRATE_SPIKE = 3.0          # alert when the last 12 blocks ran this many times faster than the last 144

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
            d = {"vin": vin, "vout": vout}
            if coinbase:
                d["cb"] = tx["vin"][0].get("coinbase", "")
            data = json.dumps(d, separators=(",", ":"))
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

# --- icons (generated from contrib/btq-explorer/logo/bqn-logo.svg) ---
LOGO_SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">\n<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#ffd24a"/><stop offset="1" stop-color="#f29a00"/></linearGradient></defs>\n<rect width="512" height="512" rx="112" fill="#0b1530"/>\n<path d="M256 52 L432 154 L432 358 L256 460 L80 358 L80 154 Z" fill="none" stroke="url(#g)" stroke-width="44" stroke-linejoin="round"/>\n<g stroke="#38e1ff" stroke-width="16" stroke-linecap="round">\n<line x1="256" y1="256" x2="256" y2="146"/><line x1="256" y1="256" x2="351" y2="311"/><line x1="256" y1="256" x2="161" y2="311"/>\n</g>\n<g fill="#38e1ff"><circle cx="256" cy="146" r="26"/><circle cx="351" cy="311" r="26"/><circle cx="161" cy="311" r="26"/></g>\n<circle cx="256" cy="256" r="38" fill="url(#g)"/>\n</svg>'
FAVICON_ICO_B64 = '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'
ICON_32_B64 = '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'
ICON_180_B64 = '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'
ICON_192_B64 = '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'
# --- end icons ---

# Served at fixed paths; browsers ask for /favicon.ico on their own.
ICONS = {
    "/favicon.ico": (lambda: base64.b64decode(FAVICON_ICO_B64), "image/x-icon"),
    "/favicon.svg": (lambda: LOGO_SVG.encode("utf-8"), "image/svg+xml"),
    "/favicon-32.png": (lambda: base64.b64decode(ICON_32_B64), "image/png"),
    "/apple-touch-icon.png": (lambda: base64.b64decode(ICON_180_B64), "image/png"),
    "/icon-192.png": (lambda: base64.b64decode(ICON_192_B64), "image/png"),
}
ICON_BYTES = {path: (make(), ctype) for path, (make, ctype) in ICONS.items()}
HEAD_ICONS = ('<link rel="icon" href="/favicon.ico" sizes="16x16 32x32 48x48">'
              '<link rel="icon" type="image/svg+xml" href="/favicon.svg">'
              '<link rel="icon" type="image/png" sizes="32x32" href="/favicon-32.png">'
              '<link rel="apple-touch-icon" href="/apple-touch-icon.png">'
              '<meta name="theme-color" content="#14213d">')

CSS = """
*{box-sizing:border-box}body{margin:0;font-family:system-ui,Segoe UI,Roboto,sans-serif;background:#f6f7f9;color:#1d232b}
a{color:#1b5fbf;text-decoration:none}a:hover{text-decoration:underline}
header{background:#14213d;color:#fff;padding:14px 24px;display:flex;gap:24px;align-items:center;flex-wrap:wrap}
header a{color:#fff;font-weight:600;font-size:18px}.brand{display:inline-flex;align-items:center;gap:10px}.brand img{display:block;border-radius:7px}header small{color:#b8c4dc}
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


def coinbase_message(cb_hex):
    """Printable text pushed into a coinbase scriptSig (a data push of 8+ printable
    characters, like the headline in Bitcoin's block 0)."""
    try:
        raw = bytes.fromhex(cb_hex or "")
    except ValueError:
        return None
    i, found = 0, []
    while i < len(raw):
        op = raw[i]
        i += 1
        if 1 <= op <= 75:
            n = op
        elif op == 76 and i < len(raw):
            n, i = raw[i], i + 1
        elif op == 77 and i + 1 < len(raw):
            n, i = int.from_bytes(raw[i:i + 2], "little"), i + 2
        else:
            continue
        data, i = raw[i:i + n], i + n
        if len(data) >= 8 and all(0x20 <= c <= 0x7e for c in data):
            found.append(data.decode("ascii"))
    return " ".join(found) or None


class App:
    def __init__(self, rpc, dbpath, indexer, scanner, addr_index=None):
        self.rpc, self.dbpath, self.indexer, self.scanner = rpc, dbpath, indexer, scanner
        self.addr_index = addr_index

    def alerts(self):
        """Network warnings: a branch the node refused (-btqmaxreorg), a competing
        branch next to the active chain, a hashrate spike. Cached for 60 s."""
        now = time.time()
        cached = getattr(self, "_alerts", None)
        if cached and now - cached[0] < 60:
            return cached[1]
        out = []
        tip = self.indexer.tip or 0
        try:
            sec = self.rpc.call("getsecurityinfo")
            f = sec.get("refused_fork")
            if f and now - f["time"] < 86400:
                out.append({"id": f"refused:{f['fork_height']}:{f['depth']}", "kind": "refused_fork",
                            "text": f"The node refused a competing branch that would replace {f['depth']} blocks "
                                    f"(it forks off at block {f['fork_height']}; limit {sec['max_reorg']}).",
                            "time": f["time"]})
        except Exception:
            pass
        try:
            tips = self.rpc.call("getchaintips")
            # When each branch tip was first seen; 0 for those already there at the start.
            known = getattr(self, "_tips_seen", None)
            self._tips_seen = {t["hash"]: 0 if known is None else known.get(t["hash"], now) for t in tips}
            for t in tips:
                # a 1-block side branch is an ordinary stale block (two miners found a block at once)
                if (t["status"] != "active" and t["height"] >= tip - 100 and t["branchlen"] >= 2
                        and not self.branch_is_dead(t, tip, now)):
                    out.append({"id": f"tip:{t['hash']}", "kind": "competing_branch",
                                "text": f"Competing branch seen: {t['branchlen']} block(s) up to height {t['height']} "
                                        f"({t['status']}).", "time": int(now)})
        except Exception:
            pass
        try:
            rx = tip - RANDOMX_HEIGHT
            if rx >= 48:
                # Count the baseline only since the last long pause in mining: a pause stretches
                # the time of the window and makes the average look low (a false spike after it).
                n = self.blocks_since_pause(tip, min(144, rx))
                if n >= 48:
                    recent = float(self.rpc.call("getnetworkhashps", 12))
                    base = float(self.rpc.call("getnetworkhashps", n))
                    if base > 0 and recent > HASHRATE_SPIKE * base:
                        out.append({"id": f"hashrate:{tip // 12}", "kind": "hashrate_spike",
                                    "text": f"Hashrate spike: last 12 blocks {fmt_hashrate(recent)}, "
                                            f"{recent / base:.1f}x the average of the last {n} ({fmt_hashrate(base)}).",
                                    "time": int(now)})
        except Exception:
            pass
        self._alerts = (now, out)
        return out

    def branch_is_dead(self, t, tip, now):
        """A side branch far behind the tip that has stopped growing. The time in a header is
        chosen by its miner, so a tip that appeared while we were running also counts as new."""
        if tip - t["height"] < STALE_BRANCH_LAG or now - self._tips_seen[t["hash"]] < STALE_BRANCH_AGE:
            return False
        try:
            return now - int(self.rpc.call("getblockheader", t["hash"])["time"]) >= STALE_BRANCH_AGE
        except Exception:
            return False  # age unknown: keep the warning

    def blocks_since_pause(self, tip, limit):
        """How many of the last `limit` blocks came after the last gap longer than PAUSE_GAP."""
        cache = getattr(self, "_btimes", None)
        if cache is None:
            cache = self._btimes = {}
        prev_t = None
        for k in range(limit + 1):
            h = tip - k
            bh = self.rpc.call("getblockhash", h)
            t = cache.get(bh)
            if t is None:
                t = cache[bh] = int(self.rpc.call("getblockheader", bh)["time"])
            if prev_t is not None and prev_t - t > PAUSE_GAP:
                return k
            prev_t = t
        if len(cache) > 1000:
            cache.clear()
        return limit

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
<title>{esc(title)} · {NAME}</title>{HEAD_ICONS}<style>{CSS}</style></head><body>
<header><a href="/" class="brand"><img src="/favicon.svg" alt="" width="30" height="30">{NAME}</a><small>{FULL_NAME}</small><a href="/mempool" style="font-size:14px;font-weight:500">Unconfirmed</a>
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
        warn = "".join(f"<div class='card' style='border-left:6px solid #c0392b'><b>Network warning.</b> {esc(a['text'])}</div>"
                       for a in self.alerts())
        return self.page("Home", warn + stats + blocks, refresh=60)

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
        message = None
        for t in txs:
            d = json.loads(t["data"])
            if t["coinbase"]:
                message = coinbase_message(d.get("cb"))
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
<tr><td>Coinbase output</td><td>{fmt(r['reward'])}</td></tr>{f"<tr><td>Message in the coinbase</td><td><b>{esc(message)}</b></td></tr>" if message else ""}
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
        if parts[1:] == ["alerts"]:
            return {"tip": self.indexer.tip, "alerts": self.alerts()}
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
                if path in ICON_BYTES:
                    data, ctype = ICON_BYTES[path]
                    self.send(200, data, ctype, extra={"Cache-Control": "public, max-age=86400"})
                    return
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
