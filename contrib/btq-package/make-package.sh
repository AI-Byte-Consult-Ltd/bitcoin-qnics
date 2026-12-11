#!/usr/bin/env bash
# Builds the English install packages from built binaries:
#   make-package.sh <out dir> <dir with bitcoind.exe+bitcoin-cli.exe> <dir with bitcoind+bitcoin-cli>
# Either binary dir may be "-" to skip that platform.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
root="$(cd "$here/../.." && pwd)"
out="$1"; win="$2"; lin="$3"
ver="$(git -C "$root" rev-parse --short HEAD)"
mkdir -p "$out"
common() {  # $1 = staging dir
  mkdir -p "$1/wallet"
  cp "$root/contrib/btq-wallet/web/"{index.html,app.js,btq_mldsa.wasm,manifest.json,icon.svg} "$1/wallet/"
  cp "$root/COPYING" "$1/COPYING.txt"
  sed 's/$/\r/' "$here/README-EN.txt" > "$1/README.txt"
}
if [ "$win" != "-" ]; then
  s="$(mktemp -d)/BitcoinQuantum"; mkdir -p "$s"
  common "$s"
  cp "$here/windows/"* "$s/"
  for b in bitcoind bitcoin-cli; do
    x86_64-w64-mingw32-strip -o "$s/$b.exe" "$win/$b.exe"
  done
  (cd "$(dirname "$s")" && rm -f "$out/BitcoinQuantum-win64-en.zip" && zip -qr -X "$out/BitcoinQuantum-win64-en.zip" BitcoinQuantum)
  echo "built $out/BitcoinQuantum-win64-en.zip ($ver)"
fi
if [ "$lin" != "-" ]; then
  s="$(mktemp -d)/bitcoin-quantum"; mkdir -p "$s"
  common "$s"
  sed -i 's/\r$//' "$s/README.txt"
  cp "$here/linux/"* "$s/"
  for b in bitcoind bitcoin-cli; do strip -o "$s/$b" "$lin/$b"; done
  tar -C "$(dirname "$s")" -czf "$out/bitcoin-quantum-linux-x86_64-en.tar.gz" bitcoin-quantum
  echo "built $out/bitcoin-quantum-linux-x86_64-en.tar.gz ($ver)"
fi
