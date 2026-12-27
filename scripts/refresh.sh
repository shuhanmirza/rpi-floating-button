#!/bin/bash
set -eu

# Hold the lock across all five steps, including the gaps between apt invocations.
exec 9<"$0"
if ! flock -n 9; then
    echo "Could not lock refresh.sh. Another refresh may already be running." >&2
    exit 1
fi

refresh() {
    sudo "$@" apt-get update -y
    sudo "$@" apt-get upgrade -y
    sudo "$@" apt-get dist-upgrade -y
    sudo "$@" apt-get autoremove -y
    sudo "$@" apt-get autoclean
}

if [[ -t 0 ]]; then
    # A manual run from a terminal can prompt for the sudo password.
    refresh
else
    log_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/logs
    mkdir -p "$log_dir"
    echo "Refresh Pi output: $log_dir/refresh.log"
    refresh -n >"$log_dir/refresh.log" 2>&1
    echo "Refresh Pi complete."
fi
