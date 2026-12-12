#!/usr/bin/env python3
"""BQN block relay, server side.

Lets the mining node (behind a NAT, e.g. a phone hotspot) hand its new blocks to
the public server's node without opening the P2P port to everyone. Plain Python
stdlib. Listens on 127.0.0.1 only; put it behind the HTTPS reverse proxy.

  GET  /relay/height        -> {"height": n, "hash": "..."}   (token required)
  POST /relay/block         body = raw block hex -> submitblock result
  POST /relay/tx            body = raw transaction hex -> sendrawtransaction
                            (so the server's mempool shows the miner's
                            unconfirmed transactions)

Every request needs "Authorization: Bearer <token>". The server holds either
the token itself (--token-file, keep it out of git) or only its SHA-256
(--token-sha256, not secret), so the token never has to be typed on the server. Only getblockcount, getblockhash,
submitblock and sendrawtransaction are called on the node.
"""
import argparse
import base64
import hashlib
import hmac
import json
import os
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MAX_BODY = 9_000_000   # hex of a 4 MB block plus slack
MAX_TX_BODY = 2_000_000  # hex of a 1 MB transaction


def rpc(args, method, *params):
    if args.rpcuser:
        raw = f"{args.rpcuser}:{args.rpcpassword or ''}"
    else:
        with open(os.path.join(args.datadir, ".cookie"), encoding="ascii") as f:
            raw = f.read().strip()
    req = urllib.request.Request(args.rpcurl, data=json.dumps(
        {"jsonrpc": "1.0", "id": 1, "method": method, "params": list(params)}).encode(), headers={
        "Content-Type": "application/json", "Authorization": "Basic " + base64.b64encode(raw.encode()).decode()})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            data = json.loads(r.read())
    except urllib.error.HTTPError as e:
        data = json.loads(e.read())
    if data.get("error"):
        raise RuntimeError(data["error"].get("message"))
    return data["result"]


def make_handler(args, token_hash):
    class H(BaseHTTPRequestHandler):
        server_version = "BQNRelay/1"

        def log_message(self, f, *a):
            pass

        def reply(self, code, obj):
            body = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def authorized(self):
            got = self.headers.get("Authorization", "")
            if not got.startswith("Bearer "):
                return False
            return hmac.compare_digest(hashlib.sha256(got[7:].strip().encode()).hexdigest(), token_hash)

        def do_GET(self):
            if not self.authorized():
                return self.reply(401, {"error": "unauthorized"})
            if self.path != "/relay/height":
                return self.reply(404, {"error": "not found"})
            h = rpc(args, "getblockcount")
            self.reply(200, {"height": h, "hash": rpc(args, "getblockhash", h)})

        def do_POST(self):
            if not self.authorized():
                return self.reply(401, {"error": "unauthorized"})
            if self.path not in ("/relay/block", "/relay/tx"):
                return self.reply(404, {"error": "not found"})
            n = int(self.headers.get("Content-Length") or 0)
            if n <= 0 or n > MAX_BODY:
                return self.reply(413, {"error": "bad size"})
            hexblock = self.rfile.read(n).decode("ascii", "replace").strip()
            if any(c not in "0123456789abcdefABCDEF" for c in hexblock):
                return self.reply(400, {"error": "not hex"})
            if self.path == "/relay/tx":
                if n > MAX_TX_BODY:
                    return self.reply(413, {"error": "bad size"})
                try:
                    return self.reply(200, {"txid": rpc(args, "sendrawtransaction", hexblock)})
                except Exception as e:
                    # already known / already mined / conflicts: not the pusher's problem
                    return self.reply(200, {"error": str(e)})
            try:
                res = rpc(args, "submitblock", hexblock)
            except Exception as e:
                return self.reply(500, {"error": str(e)})
            self.reply(200, {"result": res, "height": rpc(args, "getblockcount")})
    return H


def main():
    ap = argparse.ArgumentParser(description="BQN block relay (server side)")
    ap.add_argument("--datadir", required=True)
    ap.add_argument("--rpcurl", default="http://127.0.0.1:8432/")
    ap.add_argument("--rpcuser")
    ap.add_argument("--rpcpassword")
    ap.add_argument("--token-file", help="file with the token")
    ap.add_argument("--token-sha256", help="hex SHA-256 of the token (instead of --token-file)")
    ap.add_argument("--bind", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8481)
    args = ap.parse_args()
    if args.token_file:
        with open(args.token_file, encoding="ascii") as f:
            token = f.read().strip()
        if len(token) < 32:
            raise SystemExit("token too short (need 32+ characters)")
        token_hash = hashlib.sha256(token.encode()).hexdigest()
    elif args.token_sha256 and len(args.token_sha256) == 64:
        token_hash = args.token_sha256.lower()
    else:
        raise SystemExit("give --token-file or --token-sha256 (64 hex)")
    ThreadingHTTPServer((args.bind, args.port), make_handler(args, token_hash)).serve_forever()


if __name__ == "__main__":
    main()
