#!/usr/bin/env bash
# Balance of your mining address (from quantum-key.json). About 2 minutes.
set -euo pipefail
source "$(dirname "$0")/settings.sh"
KEY="$HERE/quantum-key.json"
[ -f "$KEY" ] || { echo "No key yet: run 3-mine.sh first, or check any address on https://explorer.aibyteconsult.com/"; exit 1; }
ADDR=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["address"])' "$KEY")
echo "Address: $ADDR"
echo "Height:  $("${CLI[@]}" getblockcount) (fork at 979 500)"
echo "Balance: $("${CLI[@]}" scantxoutset start "[\"addr($ADDR)\"]" | python3 -c 'import json,sys; print(json.load(sys.stdin)["total_amount"])') BTQ (mining rewards spendable after 100 blocks)"
