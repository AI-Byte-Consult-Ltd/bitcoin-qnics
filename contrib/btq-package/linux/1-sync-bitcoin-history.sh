#!/usr/bin/env bash
# Step 1: download Bitcoin's block history up to block 979 499 (the fork parent)
# from the ordinary Bitcoin network. 10-30 hours. Ctrl+C pauses; run again to continue.
set -euo pipefail
source "$(dirname "$0")/settings.sh"
exec "$BITCOIND" -btcsync -listen=0 -datadir="$DATA" "${PRUNEARG[@]}" -dbcache="$DBCACHE" -printtoconsole
