# BTQ Explorer (Bitcoin Quantum Explorer) v1

A small block explorer for Bitcoin Quantum, written from scratch in plain
Python 3 (standard library only). It reads a local `bitcoind` over JSON-RPC
and serves web pages. It is read-only: it calls only a fixed list of RPC methods
(`READ_ONLY_METHODS` in the code) and never touches wallets or keys.

## What it shows

- **Home:** the chain height, BTQ blocks and transactions, difficulty, unconfirmed
  transactions, the latest blocks, and the coins under quantum protection: total
  on bc1z… addresses, how many such addresses hold coins, and their share of all coins
  (share needs `--addr-index`; supply = index total + new coins since, checked
  against `gettxoutsetinfo` in the test).
- **Unconfirmed** (`/mempool`): transactions waiting for the next block; an
  unconfirmed `/tx/<txid>` page shows its outputs and fee.
- **Block** (`/block/<height or hash>`): the block header and its transactions.
- **Transaction** (`/tx/<txid>`): inputs (resolved to address and amount), outputs, and the fee.
- **Address** (`/address/<address>`):
  - type: 1…, 3…, bc1q…, bc1p…, or quantum bc1z… (witness v2);
  - balance, including coins inherited 1:1 at the fork;
  - every BTQ transaction since block 979 500.
- **Search:** by block height, block hash, transaction id or address.
- **JSON:** `/api/status` (incl. `quantum`), `/api/mempool` and `/api/address/<address>`.

## How it works

- An indexer thread stores every block from 979 500 (the first BTQ block) in SQLite. That covers blocks, transactions and per-address balance changes. It handles reorgs.
- Address balances come from `scantxoutset addr(<address>)` over the full UTXO set, which includes everything inherited from Bitcoin at block 979 499.
  - One scan takes about 100 s on a laptop (161 M UTXOs), and only one scan runs at a time. The queue holds at most 20 addresses.
  - The result is cached together with the height it was taken at. Changes from blocks indexed after that height are added on top, so a cached balance stays exact.
  - A scan is redone after 6 hours.
- Transactions from before the fork are Bitcoin history and are not listed in v1.

## Run

The node must be running first (`mainnet\2-start-btq.bat` on Windows). Then:

```
start-explorer.bat
```

or

```
python btq_explorer.py --datadir C:\NICS\BitcoinQuantum\mainnet-data [--bind 127.0.0.1] [--port 8480]
```

| Option | What it does |
|---|---|
| `--rpcurl` | Node RPC address (default `http://127.0.0.1:8432/`, the BTQ mainnet RPC port). |
| `--rpcuser` / `--rpcpassword` | Use these instead of the `.cookie` file in `--datadir`. |
| `--db` | SQLite path (default `data/btq-explorer.sqlite` next to the script). |
| `--fork-height`, `--hrp` | Only for test chains (the regtest test uses `--fork-height 1 --hrp bcrt`). |

The log is written next to the database (`data/explorer.log`). The `data/`
folder can be deleted; the index rebuilds itself.

By default it listens only on 127.0.0.1. To publish it, put it behind a reverse
proxy on the server; never expose the node's RPC port.

## Tests

`test/functional/feature_btq_explorer.py` starts a regtest node, runs the
explorer as a separate process and checks every page, the JSON API, quantum and
P2WPKH balances against `scantxoutset`, and that new blocks are picked up.

`test/functional/feature_btq_addr_index.py` builds the address index from a
regtest `dumptxoutset` file, compares every balance with `scantxoutset` and the
total with `gettxoutsetinfo`, then checks that the explorer answers from the
index (`"source": "index"`) after more blocks are mined.

## Full address index

Without an index, the first lookup of an address runs `scantxoutset` (~2 minutes
on mainnet). For a public server, build the index once from the UTXO set at the
fork parent, before any BTQ block arrives:

    bitcoin-cli dumptxoutset /data/utxo-979499.dat latest
    python3 btq_utxo_index.py --dump /data/utxo-979499.dat --out data/addrindex.sqlite \
        --base-height 979499 --base-hash <hash of block 979499>
    python3 btq_explorer.py --datadir ... --addr-index data/addrindex.sqlite

The explorer then shows balance = index total at block 979 499 + BTQ changes it
indexed since. On mainnet (11.12.2026) the index holds 57 235 182 addresses and
its total equals `gettxoutsetinfo` to the satoshi. Coins without an address
(bare P2PK, bare multisig, non-standard scripts) are not indexed, as with
`scantxoutset addr(...)`. Legacy `1…`/`3…` addresses use mainnet version bytes.

## Limits of v1

- No mempool page.
- Pre-fork transaction history is not indexed.
- Without `--addr-index`, balances come from scans, so the first lookup of an
  address takes ~2 minutes.

NICS AI ECOSYSTEM powered by AI Byte Consult Ltd · Bitcoin Quantum is an independent fork, not affiliated with Bitcoin Core

## Public server and block relay

The mining laptop sits behind a phone hotspot and accepts no connections, so a
public server cannot connect to it. `relay/` moves new blocks the other way,
over outbound HTTPS only, without opening the P2P port to anyone:

- `relay/btq_relay_server.py` runs on the server next to its node (127.0.0.1:8481,
  behind the HTTPS proxy at `/relay/`). `GET /relay/height`, `POST /relay/block`
  (raw block hex → `submitblock`). Every request needs `Authorization: Bearer <token>`.
- `relay/btq_relay_push.py` runs on the laptop: every 10 s it compares tips and
  sends the server any blocks it lacks.

The token lives in a file on the laptop (never in git); the server can hold only its SHA-256 (`--token-sha256`). Test:
`test/functional/feature_btq_relay.py`.
