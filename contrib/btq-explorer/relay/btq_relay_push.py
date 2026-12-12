#!/usr/bin/env python3
"""BQN block relay, mining-node side (the laptop).

Every few seconds compares the local tip with the server's and sends the
missing blocks (raw hex from getblock verbosity 0) to the server's
/relay/block, then the new unconfirmed transactions of the local mempool to
/relay/tx so the public explorer shows them before they are mined. Outbound HTTPS only: nothing listens on this machine.

Usage: python btq_relay_push.py --datadir <datadir> --server https://host --token-file relay-token.txt
"""
import argparse
import base64
import json
import os
import sys
import time
import urllib.request


def local_rpc(args, method, *params):
    with open(os.path.join(args.datadir, ".cookie"), encoding="ascii") as f:
        raw = f.read().strip()
    req = urllib.request.Request(args.rpcurl, data=json.dumps(
        {"jsonrpc": "1.0", "id": 1, "method": method, "params": list(params)}).encode(), headers={
        "Content-Type": "application/json", "Authorization": "Basic " + base64.b64encode(raw.encode()).decode()})
    with urllib.request.urlopen(req, timeout=120) as r:
        data = json.loads(r.read())
    if data.get("error"):
        raise RuntimeError(data["error"].get("message"))
    return data["result"]


def server(args, token, path, body=None):
    req = urllib.request.Request(args.server.rstrip("/") + path, data=body,
                                 headers={"Authorization": "Bearer " + token, "Content-Type": "text/plain"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read())


def main():
    ap = argparse.ArgumentParser(description="BQN block relay (mining node side)")
    ap.add_argument("--datadir", required=True)
    ap.add_argument("--rpcurl", default="http://127.0.0.1:8432/")
    ap.add_argument("--server", required=True, help="https://explorer-host (the relay is under /relay/)")
    ap.add_argument("--token-file", required=True)
    ap.add_argument("--interval", type=int, default=10)
    args = ap.parse_args()
    with open(args.token_file, encoding="ascii") as f:
        token = f.read().strip()
    sent_tx = set()
    while True:
        try:
            mine = local_rpc(args, "getblockcount")
            theirs = server(args, token, "/relay/height")
            h = theirs["height"]
            if h > mine or local_rpc(args, "getblockhash", h) != theirs["hash"]:
                # server is ahead or on another branch: resend the last blocks;
                # blocks it already has come back as "duplicate"
                h = max(0, min(h, mine) - 10)
            for height in range(h + 1, mine + 1):
                raw = local_rpc(args, "getblock", local_rpc(args, "getblockhash", height), 0)
                r = server(args, token, "/relay/block", raw.encode())
                print(time.strftime("%H:%M:%S"), "block", height, "->", r.get("result") or "accepted",
                      "server height", r.get("height"), flush=True)
            pool = local_rpc(args, "getrawmempool")
            sent_tx &= set(pool)
            for txid in pool:
                if txid in sent_tx:
                    continue
                raw = local_rpc(args, "getrawtransaction", txid)
                r = server(args, token, "/relay/tx", raw.encode())
                sent_tx.add(txid)
                print(time.strftime("%H:%M:%S"), "tx", txid, "->", r.get("error") or "accepted", flush=True)
        except Exception as e:
            print(time.strftime("%H:%M:%S"), "relay:", e, file=sys.stderr, flush=True)
        time.sleep(args.interval)


if __name__ == "__main__":
    main()
