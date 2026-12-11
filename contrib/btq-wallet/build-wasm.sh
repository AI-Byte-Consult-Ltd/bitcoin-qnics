#!/usr/bin/env bash
# Build btq_mldsa.wasm for the web wallet: ML-DSA-44 from the vendored, unmodified
# mldsa-native (src/crypto/mldsa) and secp256k1 from Bitcoin Core's vendored,
# unmodified libsecp256k1 (src/secp256k1, for moving coins off old addresses).
# Needs clang with the wasm32 target.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
root="$(cd "$here/../.." && pwd)"
out="${1:-$here/web/btq_mldsa.wasm}"
clang --target=wasm32 -O2 -nostdlib -ffreestanding -fno-builtin -DUSE_FORCE_WIDEMUL_INT64=1 \
  -I"$here/wasm/shim" -I"$root/src/crypto/mldsa" \
  -I"$root/src/secp256k1/include" -I"$root/src/secp256k1/src" \
  -Wl,--no-entry -Wl,--export-dynamic -Wl,-z,stack-size=1048576 \
  -o "$out" "$here/wasm/btq_wasm.c" "$here/wasm/btq_secp_wasm.c"
echo "built $out"
