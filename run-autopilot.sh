#!/bin/sh
# One autopilot profile. Values come from profiles/<name>.env or the caller's
# environment; nothing personal is hardcoded here.
: "${DSGVO_HOME:?set DSGVO_HOME}"
export PATH="$HOME/local/usr/bin:$PATH"
export LD_LIBRARY_PATH="$HOME/local/usr/lib:$HOME/local/lib:$LD_LIBRARY_PATH"
export PYTHONPATH="$HOME/python-packages"
export SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt
export FDB_HOME=${FDB_HOME:-$HOME/.dsgvo}
export FDB_SMTP_FALLBACK=${FDB_SMTP_FALLBACK:-1}
export FDB_IMAP_HOST=${FDB_IMAP_HOST:-imap.gmail.com}
export FDB_DAILY_LIMIT=${FDB_DAILY_LIMIT:-150}
export CLEANUP_DRY_RUN=${CLEANUP_DRY_RUN:-1}

cd "$DSGVO_HOME" || exit 1
exec python3 autopilot.py