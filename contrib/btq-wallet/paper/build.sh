#!/usr/bin/env bash
# Build the single-file offline paper wallet: btq-paper-wallet.html
set -euo pipefail
cd "$(dirname "$0")"
node origami/gen.js >/dev/null
OUT=${1:-btq-paper-wallet.html}
echo "2f5eed53a4727b4bf8880d8f3f199efc90e58503646d9ff8eff3a2ed3b24dbda  english.txt" | sha256sum -c --quiet
WASM=../web/btq_mldsa.wasm
{
  echo '<script>'
  printf 'window.BTQ_WASM_B64="%s";\n' "$(base64 -w0 "$WASM")"
  printf 'window.BTQ_WORDS="%s".split(" ");\n' "$(tr '\n' ' ' < english.txt | sed 's/ $//')"
  printf 'window.BTQ_ORIGAMI=%s;\n' "$(cat origami.json)"
  cat qr.js
  cat paper.js
  echo '</script>'
} > scripts.tmp
python3 - "$OUT" <<'PY'
import sys
html=open('paper.html',encoding='utf-8').read()
s=open('scripts.tmp',encoding='utf-8').read()
open(sys.argv[1],'w',encoding='utf-8').write(html.replace('<!--SCRIPTS-->',s))
PY
rm scripts.tmp
echo "built $OUT ($(wc -c < "$OUT") bytes)"
