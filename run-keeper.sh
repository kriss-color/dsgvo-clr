#!/bin/sh
export PATH=$HOME/local/usr/bin:$PATH
export LD_LIBRARY_PATH=$HOME/local/usr/lib:$HOME/local/lib:$LD_LIBRARY_PATH
export SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt
export ATOMIC_MAIL_CREDENTIALS_DIR=$HOME/.atomicmail-dsgvo

cd $DSGVO_HOME
exec python3 session_keeper.py
