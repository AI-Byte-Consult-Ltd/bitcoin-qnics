# Bitcoin Quantum web wallet

See [doc/bitcoin-quantum-wallet.md](../../doc/bitcoin-quantum-wallet.md).

- `web/`: the files served by `bitcoind -btqwallet=<path to web>`. Open
  `http://<node>:<rpcport>/btqwallet/`.
- `build-wasm.sh`: rebuilds `web/btq_mldsa.wasm` (clang, wasm32 target).
- `test-wasm.mjs`: checks the WebAssembly build against the node (Node.js).
