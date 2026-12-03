#!/bin/sh
# Launch the dsgvo.clr agent fully detached: the processes survive the parent
# shell and are reparented to PID 1 via setsid.
# One API + one autopilot per profiles/*.env file.
set -u

BASE=${DSGVO_HOME:-$(cd "$(dirname "$0")" && pwd)}
LOGS=$BASE/logs
PROFILES=${DSGVO_PROFILE_DIR:-$BASE/profiles}
mkdir -p "$LOGS"
if [ -f "$BASE/.env" ]; then set -a; . "$BASE/.env"; set +a; fi

stop_pidfile() {
    [ -f "$1" ] || return 0
    pid=$(cat "$1" 2>/dev/null) || return 0
    [ -n "$pid" ] && kill "$pid" 2>/dev/null
    rm -f "$1"
}

for f in "$LOGS"/*.pid; do stop_pidfile "$f"; done

pkill -f "uvicorn app:app" 2>/dev/null
pkill -f "session_keeper.py" 2>/dev/null
pkill -f "autopilot.py" 2>/dev/null
pkill -f "run-spam.sh" 2>/dev/null
sleep 1

setsid nohup /bin/sh "$BASE/start.sh" > "$LOGS/api.log" 2>&1 < /dev/null &
echo $! > "$LOGS/api.pid"

for env in "$PROFILES"/*.env; do
    [ -f "$env" ] || continue
    name=$(basename "$env" .env)
    (
        set -a
        . "$env"
        set +a
        export DSGVO_HOME
        setsid nohup /bin/sh "$BASE/run-autopilot.sh" \
            > "$LOGS/autopilot-$name.log" 2>&1 < /dev/null &
        echo $! > "$LOGS/autopilot-$name.pid"
    )
done

setsid nohup /bin/sh "$BASE/run-spam.sh" > "$LOGS/spam.log" 2>&1 < /dev/null &
echo $! > "$LOGS/spam.pid"

sleep 2
echo "Launched detached (logs in $LOGS):"
for f in "$LOGS"/*.pid; do
    pid=$(cat "$f")
    ppid=$(ps -o ppid= -p "$pid" 2>/dev/null | tr -d ' ')
    echo "  $(basename "$f" .pid): pid $pid (ppid $ppid)"
done