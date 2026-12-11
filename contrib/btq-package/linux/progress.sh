#!/usr/bin/env bash
# How far the node is: "blocks" (target for step 1: 979499).
source "$(dirname "$0")/settings.sh"
"${CLI[@]}" getblockchaininfo
