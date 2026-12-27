#!/bin/bash
# Launch from labwc or manually, using the Pi checkout's current upstream.
set -eu
cd "$(dirname "${BASH_SOURCE[0]}")"

mkdir -p logs
# Keep the lock across exec so a second launch cannot update a running copy.
exec 9>>logs/startup.log
if ! flock -n 9; then
    echo "Floating button already running or startup log locked." >&2
    exit 1
fi
if [[ ${1:-} == --autostart ]]; then
    shift
    exec >logs/startup.log 2>&1
fi

update_and_start() {
    if [[ ! -e .git ]]; then
        echo "No Git checkout here. Starting the local copy."
    elif ! GIT_TERMINAL_PROMPT=0 GIT_ASKPASS=/bin/false SSH_ASKPASS=/bin/false \
        GIT_SSH_COMMAND="${GIT_SSH_COMMAND:-ssh -o BatchMode=yes -o ConnectTimeout=5}" \
        timeout -k 2s 10s git pull --ff-only --no-rebase --no-autostash </dev/null; then
        echo "Git update failed or timed out. Starting the local copy." >&2
    fi

    exec /usr/bin/python3 main.py "$@"
}

# Parse this function before pulling in case Git replaces this script.
update_and_start "$@"
