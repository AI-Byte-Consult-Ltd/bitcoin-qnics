# Settings shared by all scripts (sourced). Edit if needed.
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# DATA: where the blockchain is stored.
DATA="${BTQ_DATA:-$HERE/data}"
# PRUNE: 10000 keeps only the newest ~10 GB of blocks (about 20 GB in total).
# PRUNE=0 = full archive node (about 750 GB).
PRUNE="${BTQ_PRUNE:-10000}"
# DBCACHE: memory for the coin database in MB (more = faster step 1).
DBCACHE="${BTQ_DBCACHE:-4000}"
PRUNEARG=()
[ "$PRUNE" != "0" ] && PRUNEARG=("-prune=$PRUNE")
BITCOIND="$HERE/bitcoind"
CLI=("$HERE/bitcoin-cli" "-datadir=$DATA")
mkdir -p "$DATA"
