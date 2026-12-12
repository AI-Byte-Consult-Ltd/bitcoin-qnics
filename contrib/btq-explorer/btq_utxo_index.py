#!/usr/bin/env python3
"""Build a full address -> balance index from a bitcoind UTXO snapshot.

Input:  the file written by `bitcoin-cli dumptxoutset <path> latest`
Output: SQLite with table addr(address, total, utxos) and meta(k, v)
        (base_height, base_hash, coins, total_sat, complete=1).

BQN Explorer uses it to show any address balance instantly:
    balance = addr.total (at base_height) + BQN changes indexed after base_height

Plain Python 3 standard library. Coins without an address (bare P2PK,
multisig, non-standard scripts) are counted but not indexed, the same as
bitcoind's scantxoutset addr(...) which also ignores them.

Usage: python3 btq_utxo_index.py --dump utxo.dat --out addrindex.sqlite --base-height N [--base-hash H]
"""
import argparse
import hashlib
import mmap
import os
import sqlite3
import struct
import sys
import time

B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
CHARSET = "qpzry9x8gf2tvdw0s3jn54khce6mua7l"


def b58check(payload):
    data = payload + hashlib.sha256(hashlib.sha256(payload).digest()).digest()[:4]
    n = int.from_bytes(data, "big")
    out = []
    while n:
        n, r = divmod(n, 58)
        out.append(B58[r])
    pad = len(data) - len(data.lstrip(b"\x00"))
    return "1" * pad + "".join(reversed(out))


def _polymod(values):
    gen = (0x3b6a57b2, 0x26508e6d, 0x1ea119fa, 0x3d4233dd, 0x2a1462b3)
    chk = 1
    for v in values:
        top = chk >> 25
        chk = (chk & 0x1ffffff) << 5 ^ v
        for i in range(5):
            if (top >> i) & 1:
                chk ^= gen[i]
    return chk


def segwit_addr(hrp, ver, prog):
    acc = bits = 0
    data = [ver]
    for b in prog:
        acc = (acc << 8) | b
        bits += 8
        while bits >= 5:
            bits -= 5
            data.append((acc >> bits) & 31)
    if bits:
        data.append((acc << (5 - bits)) & 31)
    const = 1 if ver == 0 else 0x2bc830a3
    hrpx = [ord(x) >> 5 for x in hrp] + [0] + [ord(x) & 31 for x in hrp]
    pm = _polymod(hrpx + data + [0] * 6) ^ const
    return hrp + "1" + "".join(CHARSET[d] for d in data + [(pm >> 5 * (5 - i)) & 31 for i in range(6)])


def key_to_address(key, hrp):
    """key: b'\\x00'+h160 (P2PKH), b'\\x01'+h160 (P2SH) or b'r'+raw script."""
    t = key[0]
    if t == 0:
        return b58check(b"\x00" + key[1:])
    if t == 1:
        return b58check(b"\x05" + key[1:])
    s = key[1:]
    n = len(s)
    if n == 25 and s[0] == 0x76 and s[1] == 0xa9 and s[2] == 0x14 and s[23] == 0x88 and s[24] == 0xac:
        return b58check(b"\x00" + s[3:23])
    if n == 23 and s[0] == 0xa9 and s[1] == 0x14 and s[22] == 0x87:
        return b58check(b"\x05" + s[2:22])
    if 4 <= n <= 42 and (s[0] == 0 or 0x51 <= s[0] <= 0x60) and s[1] == n - 2:
        ver = 0 if s[0] == 0 else s[0] - 0x50
        if ver == 0 and n - 2 not in (20, 32):
            return None
        return segwit_addr(hrp, ver, s[2:])
    return None


def address_to_key(addr, hrp):
    """Inverse of key_to_address, for --check."""
    if addr[:1] in "13":
        n = 0
        for c in addr:
            n = n * 58 + B58.index(c)
        raw = n.to_bytes(25, "big")
        assert hashlib.sha256(hashlib.sha256(raw[:21]).digest()).digest()[:4] == raw[21:], addr
        return bytes((0 if raw[0] == 0 else 1,)) + raw[1:21]
    a = addr.lower()
    h = a[:a.rfind("1")]
    # Bitcoin Qnics quantum prefix (bqn1z…): the index keeps the older spelling (bc1z…)
    qhrp = {"bc": "bqn", "tb": "tbqn", "tq": "tqn", "bcrt": "bqnrt"}.get(hrp, hrp + "qn")
    assert h in (hrp, qhrp), addr
    data = [CHARSET.index(c) for c in a[len(h) + 1:-6]]
    acc = bits = 0
    prog = []
    for v in data[1:]:
        acc = (acc << 5) | v
        bits += 5
        if bits >= 8:
            bits -= 8
            prog.append((acc >> bits) & 255)
    ver = data[0]
    assert h == hrp or (ver == 2 and len(prog) == 32), addr
    assert key_to_address(b"r" + bytes((0 if ver == 0 else 0x50 + ver, len(prog))) + bytes(prog), h) == a, addr
    return b"r" + bytes((0 if ver == 0 else 0x50 + ver, len(prog))) + bytes(prog)


def decompress_amount(x):
    if x == 0:
        return 0
    x -= 1
    e = x % 10
    x //= 10
    if e < 9:
        d = x % 9 + 1
        x //= 9
        n = x * 10 + d
    else:
        n = x + 1
    return n * 10 ** e


def main():
    ap = argparse.ArgumentParser(description="address index from a dumptxoutset file")
    ap.add_argument("--dump", required=True)
    ap.add_argument("--out")
    ap.add_argument("--base-height", type=int, required=True)
    ap.add_argument("--base-hash", default="")
    ap.add_argument("--hrp", default="bc")
    ap.add_argument("--flush", type=int, default=15_000_000, help="scripts kept in memory before staging to disk")
    ap.add_argument("--check", nargs="*", help="only parse and print the balances of these addresses")
    args = ap.parse_args()

    t0 = time.time()
    f = open(args.dump, "rb")
    mm = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
    size = len(mm)
    p = 0
    if mm[0:5] == b"utxo\xff":
        version = struct.unpack_from("<H", mm, 5)[0]
        p = 5 + 2 + 4
    else:
        version = 0
    base_hash = mm[p:p + 32][::-1].hex()
    p += 32
    coins = struct.unpack_from("<Q", mm, p)[0]
    p += 8
    print(f"snapshot version {version}, base {base_hash}, {coins} coins, {size / 1e9:.1f} GB", flush=True)
    if args.base_hash and args.base_hash != base_hash:
        sys.exit(f"base hash mismatch: file {base_hash}, expected {args.base_hash}")

    def compact(p):
        b = mm[p]
        if b < 253:
            return b, p + 1
        if b == 253:
            return struct.unpack_from("<H", mm, p + 1)[0], p + 3
        if b == 254:
            return struct.unpack_from("<I", mm, p + 1)[0], p + 5
        return struct.unpack_from("<Q", mm, p + 1)[0], p + 9

    def coins_iter():
        nonlocal p
        done = 0
        while done < coins:
            p += 32                               # txid
            n, p = compact(p)
            for _ in range(n):
                _vout, p = compact(p)
                while mm[p] & 0x80:               # VARINT code (height*2+coinbase): skip
                    p += 1
                p += 1
                v = 0                             # VARINT compressed amount
                while True:
                    b = mm[p]
                    p += 1
                    v = (v << 7) | (b & 0x7f)
                    if b & 0x80:
                        v += 1
                    else:
                        break
                s = 0                             # VARINT script size/type
                while True:
                    b = mm[p]
                    p += 1
                    s = (s << 7) | (b & 0x7f)
                    if b & 0x80:
                        s += 1
                    else:
                        break
                if s == 0 or s == 1:              # P2PKH / P2SH hash160
                    key = bytes((s,)) + mm[p:p + 20]
                    p += 20
                elif s <= 5:                      # bare P2PK: no address
                    p += 32
                    key = None
                else:
                    ln = s - 6
                    key = b"r" + mm[p:p + ln]
                    p += ln
                done += 1
                yield key, decompress_amount(v), done

    if not args.check and not args.out:
        sys.exit("--out is required (or --check)")
    tmp = (args.out or "") + ".tmp"
    if not args.check:
        if os.path.exists(tmp):
            os.remove(tmp)
        con = sqlite3.connect(tmp)
        for pragma in ("journal_mode=OFF", "synchronous=OFF", "temp_store=FILE", "cache_size=-1000000"):
            con.execute("PRAGMA " + pragma)
        con.execute("CREATE TABLE stage(k BLOB, total INTEGER, utxos INTEGER)")
    want = {address_to_key(a, args.hrp): a for a in (args.check or [])}
    found = {a: [0, 0] for a in want.values()}
    agg = {}
    total_sat = no_addr = no_addr_sat = 0
    flushed = 0

    def flush():
        nonlocal flushed
        con.executemany("INSERT INTO stage VALUES(?,?,?)",
                        ((k, v >> 24, v & 0xffffff) for k, v in agg.items()))
        con.commit()
        flushed += len(agg)
        agg.clear()

    next_report = 5_000_000
    done = 0
    for key, amount, done in coins_iter():
        total_sat += amount
        if key is None:
            no_addr += 1
            no_addr_sat += amount
        elif want:
            a = want.get(key)
            if a is not None:
                found[a][0] += amount
                found[a][1] += 1
        else:
            agg[key] = agg.get(key, 0) + (amount << 24) + 1
            if len(agg) >= args.flush:
                flush()
        if done >= next_report:
            el = time.time() - t0
            print(f"{done:,} / {coins:,} coins ({100 * done / coins:.1f}%), {el / 60:.1f} min, "
                  f"eta {el / done * (coins - done) / 60:.0f} min", flush=True)
            next_report += 5_000_000
    if p != size:
        sys.exit(f"parse error: ended at byte {p}, file has {size}")
    print(f"parsed {done:,} coins, total {total_sat} sat, "
          f"{no_addr:,} coins without address ({no_addr_sat} sat), {(time.time() - t0) / 60:.1f} min", flush=True)
    if want:
        for a, (t, n) in found.items():
            print(f"check {a} {t} sat {n} utxos", flush=True)
        return
    flush()
    print(f"{flushed:,} staged rows; grouping by script", flush=True)
    con.execute("CREATE TABLE addr0(address TEXT, total INTEGER, utxos INTEGER)")
    batch = []
    written = skipped = 0
    cur = con.execute("SELECT k, SUM(total), SUM(utxos) FROM stage GROUP BY k")
    for k, t, n in cur:
        a = key_to_address(bytes(k), args.hrp)
        if a is None:
            skipped += 1
            continue
        batch.append((a, t, n))
        if len(batch) >= 500_000:
            con.executemany("INSERT INTO addr0 VALUES(?,?,?)", batch)
            written += len(batch)
            batch.clear()
            print(f"written {written:,} addresses", flush=True)
    con.executemany("INSERT INTO addr0 VALUES(?,?,?)", batch)
    written += len(batch)
    con.execute("DROP TABLE stage")
    con.commit()
    print(f"{written:,} script rows ({skipped:,} scripts without address); building lookup table", flush=True)
    con.execute("CREATE TABLE addr AS SELECT address, SUM(total) AS total, SUM(utxos) AS utxos "
                "FROM addr0 GROUP BY address")
    con.execute("DROP TABLE addr0")
    con.execute("CREATE UNIQUE INDEX addr_address ON addr(address)")
    con.execute("CREATE TABLE meta(k TEXT PRIMARY KEY, v TEXT)")
    meta = {"base_height": args.base_height, "base_hash": base_hash, "coins": coins,
            "total_sat": total_sat, "addresses": con.execute("SELECT COUNT(*) FROM addr").fetchone()[0],
            "built_at": int(time.time()), "complete": 1}
    con.executemany("INSERT INTO meta VALUES(?,?)", [(k, str(v)) for k, v in meta.items()])
    con.commit()
    con.execute("VACUUM")
    con.close()
    os.replace(tmp, args.out)
    print(f"done: {meta['addresses']:,} addresses, {(time.time() - t0) / 60:.1f} min total", flush=True)


if __name__ == "__main__":
    main()
