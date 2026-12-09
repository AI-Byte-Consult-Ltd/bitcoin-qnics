#!/usr/bin/env bash
# Build btq_mldsa.wasm (ML-DSA-44 for the web wallet) from the vendored,
# unmodified mldsa-native in src/crypto/mldsa. Needs clang with the wasm32 target.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
root="$(cd "$here/../.." && pwd)"
out="${1:-$here/web/btq_mldsa.wasm}"
clang --target=wasm32 -O2 -nostdlib -ffreestanding -fno-builtin \
  -I"$here/wasm/shim" -I"$root/src/crypto/mldsa" \
  -Wl,--no-entry -Wl,--export-dynamic -Wl,-z,stack-size=1048576 \
  -o "$out" "$here/wasm/btq_wasm.c"
echo "built $out"
