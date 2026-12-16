#!/bin/sh
set -eu
launcher=$0
if [ -L "$launcher" ]; then launcher=$(/usr/bin/readlink "$launcher"); fi
here=$(CDPATH= cd -P "$(/usr/bin/dirname "$launcher")" && pwd -P)
export SSL_CERT_FILE="$here/../lib/python3.12/site-packages/certifi/cacert.pem"
exec "$here/python3.12" -I -B -m external_brain.mcp_server "$@"
