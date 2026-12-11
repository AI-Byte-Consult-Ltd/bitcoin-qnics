#!/usr/bin/env bash
# Step 2 (after step 1 reached block 979 499): run the Bitcoin Quantum node.
# It connects only to the peers in peers.txt. Web wallet: http://127.0.0.1:8432/btqwallet/
set -euo pipefail
source "$(dirname "$0")/settings.sh"
args=(-datadir="$DATA" -dbcache="$DBCACHE" "${PRUNEARG[@]}" -btqwallet="$HERE/wallet" -printtoconsole -listen=0)
mapfile -t peers < <(grep -v '^\s*#' "$HERE/peers.txt" 2>/dev/null | sed 's/\s//g' | grep . || true)
if [ "${#peers[@]}" -gt 0 ]; then
  echo "Connecting to ${#peers[@]} Bitcoin Quantum peer(s) from peers.txt"
  for p in "${peers[@]}"; do args+=("-connect=$p"); done
else
  echo "peers.txt is empty: the node runs alone and sees no other Bitcoin Quantum nodes."
  args+=(-connect=0)
fi
exec "$BITCOIND" "${args[@]}"
