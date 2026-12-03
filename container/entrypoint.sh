#!/bin/sh
# dsgvo.clr container entrypoint: API + daily autopilot + optional session keeper.
# PID 1 inside the container, forwards TERM/INT to both children.
set -u

: "${FDB_HOME:=/data}"
: "${AUTO_LIMIT:=25}"
: "${AUTO_INTERVAL:=86400}"
: "${PORT:=8000}"
export FDB_HOME AUTO_LIMIT

mkdir -p "$FDB_HOME/outbox" "$FDB_HOME/logs"

log() { echo "[dsgvo-clr] $*"; }

log "start FDB_HOME=$FDB_HOME auto_limit=$AUTO_LIMIT interval=${AUTO_INTERVAL}s tz=${TZ:-UTC}"

python3 -m uvicorn app:app --host 0.0.0.0 --port "$PORT" &
API_PID=$!

(
    while :; do
        sleep "$AUTO_INTERVAL"
        log "daily run: auto --limit $AUTO_LIMIT --send --inbox"
        python3 /app/fuck_data_brokers.py auto --limit "$AUTO_LIMIT" --send --inbox || log "auto run failed"
    done
) &
AUTO_PID=$!

if [ -n "${ATOMIC_MAIL_CREDENTIALS_DIR:-}" ]; then
    log "session keeper: $ATOMIC_MAIL_CREDENTIALS_DIR"
    python3 /app/session_keeper.py &
    KEEPER_PID=$!
else
    KEEPER_PID=""
fi

term() {
    log "shutting down"
    kill -TERM "$API_PID" "$AUTO_PID" ${KEEPER_PID:-} 2>/dev/null
    wait 2>/dev/null
    exit 0
}
trap term TERM INT

# If the API dies, the container is useless: exit and let the restart policy act.
wait "$API_PID"
log "API exited"
kill -TERM "$AUTO_PID" ${KEEPER_PID:-} 2>/dev/null
exit 1