#!/bin/sh
# Periodic spam-folder cleanup: unsubscribe or queue the broker behind it.
# One pass per day, detached. State: $FDB_HOME/spam_unsub.json
set -u

: "${FDB_HOME:=$HOME/.fuck_data_brokers}"
: "${SPAM_LIMIT:=200}"
: "${SPAM_INTERVAL:=86400}"
export FDB_HOME

BASE=$(cd "$(dirname "$0")" && pwd)
LOG="$FDB_HOME/logs/spam_unsub.log"
mkdir -p "$FDB_HOME/logs"

log() { echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*"; }

while :; do
    log "spam pass (limit $SPAM_LIMIT)"
    python3 "$BASE/spam_unsub.py" --limit "$SPAM_LIMIT" --trash \
        --block-after "${SPAM_BLOCK_AFTER:-2}" || log "spam pass failed"
    python3 "$BASE/gen_gmail_filters.py" || log "filter export failed"
    log "sleeping ${SPAM_INTERVAL}s"
    sleep "$SPAM_INTERVAL"
done