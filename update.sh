#!/bin/sh
# Update dsgvo.clr to the latest version and restart everything.
# Bare metal: git pull + restart detached. Container: rebuild image + recreate.
set -eu

BASE=$(cd "$(dirname "$0")" && pwd)
cd "$BASE"

log() { echo "[dsgvo-clr] $*"; }

log "pulling latest"
git pull --ff-only

if [ -f compose.yaml ] && command -v podman-compose >/dev/null 2>&1; then
    log "rebuilding container image"
    podman-compose -f compose.yaml up -d --build
    log "container updated"
elif [ -f compose.yaml ] && command -v docker >/dev/null 2>&1; then
    log "rebuilding container image"
    docker compose up -d --build
    log "container updated"
elif [ -x ./launch-detached.sh ]; then
    log "restarting bare-metal daemon"
    ./launch-detached.sh
    log "daemon updated"
else
    log "nothing to update: no compose.yaml and no launch-detached.sh"
    exit 1
fi

log "done"