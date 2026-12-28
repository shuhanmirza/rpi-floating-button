#!/bin/bash
set -eu

exec 9<"$0"
if ! flock -n 9; then
    echo "Could not lock reconnect-dongle.sh. A reconnect may be running." >&2
    exit 1
fi

if [[ ! -t 0 ]]; then
    log_dir=$(cd "$(dirname "$0")/.." && pwd)/logs
    mkdir -p "$log_dir"
    echo "Reconnect Dongle output: $log_dir/reconnect-dongle.log"
    exec >"$log_dir/reconnect-dongle.log" 2>&1
fi

# The dongle can disappear and return with a new USB address. Always resolve
# the physical port again, including when recovering from an interruption.
port=/sys/bus/usb/devices/1-1.1
read_dongle() {
    local vendor product
    IFS= read -r vendor < "$port/idVendor" || return 1
    IFS= read -r mode < "$port/idProduct" || return 1
    IFS= read -r product < "$port/product" || return 1
    IFS= read -r serial < "$port/serial" || return 1
    IFS= read -r authorized < "$port/authorized" || return 1
    [[ $vendor == 18d1 && ( $mode == 2d00 || $mode == 4ee1 ) &&
       $product == WirelessDongle && -n $serial && ( $authorized == 0 || $authorized == 1 ) ]]
}

if ! read_dongle 2>/dev/null; then
    echo "Expected WirelessDongle missing on USB port 1-1.1. No changes made." >&2
    exit 1
fi
original_serial=$serial

set_authorized() {
    printf '%s\n' "$1" | sudo -n tee "$port/authorized" >/dev/null
}

restore_if_needed() {
    if read_dongle 2>/dev/null && [[ $serial == "$original_serial" && $authorized == 0 ]]; then
        echo "Restoring USB authorization."
        set_authorized 1
        restored=1
    fi
}

if [[ $authorized == 1 ]]; then
    echo "Disconnecting WirelessDongle on USB port 1-1.1."
    trap restore_if_needed EXIT
    trap 'exit 1' HUP INT TERM
    set_authorized 0
    sleep 5
fi

# Some dongles return authorized in mode 4ee1 before switching to accessory
# mode 2d00. Avoid starting a second reset during that transition.
restored=0
for attempt in {1..16}; do
    if read_dongle 2>/dev/null; then
        if [[ $serial != "$original_serial" ]]; then
            echo "A different dongle is on this port. Stopping." >&2
            exit 1
        fi
        if [[ $authorized == 0 && $restored == 0 ]]; then
            restore_if_needed
        elif [[ $authorized == 1 && $mode == 2d00 ]]; then
            trap - EXIT
            echo "WirelessDongle is authorized in Android accessory mode."
            exit 0
        fi
    fi
    if [[ $attempt != 16 ]]; then sleep 1; fi
done

echo "Timed out waiting for Android accessory mode. Check the dongle and OpenDash." >&2
exit 1
