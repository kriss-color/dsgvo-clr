#!/bin/sh
export PATH=$HOME/local/usr/bin:$PATH
export LD_LIBRARY_PATH=$HOME/local/usr/lib:$HOME/local/lib:$LD_LIBRARY_PATH
export NODE_ICU_DATA=$HOME/local/usr/share/icu/78.1
export SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt

cd $DSGVO_HOME
while true; do
    echo "[$(date)] Running Atomic Mail poller..."
    python3 poller.py
    sleep 900
done
