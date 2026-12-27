#!/bin/bash
set -eu
binary="$HOME/dash/bin/dash"
if [[ ! -x "$binary" ]]; then
    echo "OpenDash executable not found at $binary" >&2
    exit 1
fi

# Debian's /bin/dash shell has the same process name. Match the actual binary.
pids=$(pgrep -u "$UID" -x dash) || {
    status=$?
    # pgrep returns 1 if nothing matched. Other errors must stop a restart.
    if [[ $status == 1 ]]; then exit 0; fi
    exit "$status"
}
for pid in $pids; do
    [[ /proc/$pid/exe -ef "$binary" ]] || continue
    kill -TERM "$pid"
    for attempt in {1..50}; do
        [[ /proc/$pid/exe -ef "$binary" ]] || break
        sleep 0.1
    done
    if [[ /proc/$pid/exe -ef "$binary" ]]; then
        echo "OpenDash is still running after 5 seconds." >&2
        exit 1
    fi
done
