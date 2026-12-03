#!/bin/sh
export PATH=$HOME/local/usr/bin:$PATH
export LD_LIBRARY_PATH=$HOME/local/usr/lib:$HOME/local/lib:$LD_LIBRARY_PATH
export PYTHONPATH=$HOME/python-packages
export NODE_ICU_DATA=$HOME/local/usr/share/icu/78.1
export SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt
export API_KEY=${DSGVO_API_KEY:?set DSGVO_API_KEY}

cd $DSGVO_HOME
exec python3 -m uvicorn app:app --host 127.0.0.1 --port 8000
