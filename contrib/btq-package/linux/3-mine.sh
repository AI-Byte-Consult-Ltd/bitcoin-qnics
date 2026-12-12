#!/usr/bin/env bash
# CPU mining on several threads to your quantum (bqn1z...) address. Ctrl+C stops.
set -uo pipefail
source "$(dirname "$0")/settings.sh"
# Default: all CPU cores but one (RandomX is CPU-heavy).
THREADS="${1:-$(( $(nproc) > 1 ? $(nproc) - 1 : 1 ))}"
height=$("${CLI[@]}" getblockcount) || { echo "The node does not answer. Start 2-start-node.sh and wait a minute."; exit 1; }
[ "$height" -ge 979499 ] || { echo "Bitcoin history is not complete yet: block $height of 979 499. Finish step 1 first."; exit 1; }
if [ "$("${CLI[@]}" getconnectioncount)" = "0" ]; then
  echo "WARNING: the node has no peers. Blocks you mine now stay on your own copy of the chain"
  echo "and are lost when you join the network later. Mine alone only if you know you run the only node."
  read -r -p "Type SOLO to mine anyway: " ans; [ "$ans" = "SOLO" ] || exit 1
fi
KEY="$HERE/quantum-key.json"
if [ ! -f "$KEY" ]; then
  (umask 077; "${CLI[@]}" createquantumkey > "$KEY")
  echo "Created your quantum key: quantum-key.json. It holds real money: back it up offline and never share it."
fi
ADDR=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["address"])' "$KEY")
echo "Rewards go to: $ADDR   threads: $THREADS"
pids=()
for _ in $(seq "$THREADS"); do
  ( while true; do "${CLI[@]}" -rpcclienttimeout=0 generatetoaddress 1 "$ADDR" 20000000 >/dev/null; done ) & pids+=($!)
done
trap 'kill "${pids[@]}" 2>/dev/null; exit 0' INT TERM
last=$height
while sleep 5; do
  h=$("${CLI[@]}" getblockcount)
  if [ "$h" -gt "$last" ]; then echo; echo "$(date +%T)  New block $h"; last=$h; else printf .; fi
done
