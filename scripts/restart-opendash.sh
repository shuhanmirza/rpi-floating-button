#!/bin/bash
set -eu
scripts=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
mkdir -p "$scripts/../logs"
# Check that we can open the log before closing a running Dash.
exec 3>"$scripts/../logs/opendash.log"
/bin/bash "$scripts/close-opendash.sh"
cd "$HOME/dash"
exec "$HOME/dash/bin/dash" </dev/null >&3 2>&1 3>&-
