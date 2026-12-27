"""Read the active Wi-Fi network and its local address from NetworkManager."""

from ipaddress import IPv4Interface
import subprocess
from threading import Thread


def _nmcli(*args):
    result = subprocess.run(
        ["nmcli", "--colors", "no", "--escape", "no", *args],
        stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace",
        check=True, timeout=2,
    )
    return result.stdout.splitlines()


def read_wifi():
    try:
        networks = _nmcli("-t", "-f", "IN-USE,DEVICE,SSID", "device", "wifi",
                          "list", "--rescan", "no")
    except (OSError, subprocess.SubprocessError):
        return "Unavailable", "—"

    for line in networks:
        # Keep the SSID last so spaces, colons and backslashes are preserved.
        fields = line.split(":", 2)
        if len(fields) != 3 or fields[0] != "*" or not fields[1]:
            continue
        _, interface, ssid = fields
        name = ssid or "Hidden network"
        try:
            addresses = _nmcli("-g", "IP4.ADDRESS", "device", "show", interface)
            for address in addresses:
                if address:
                    return name, str(IPv4Interface(address).ip)
        except (OSError, subprocess.SubprocessError, ValueError):
            return name, "Unavailable"
        return name, "No IPv4 address"
    return "Not connected", "—"


def watch_menu(window, network_label, ip_label, idle_add):
    """Refresh once per opening. Only the GTK thread touches widgets."""
    generation = 0

    def refresh(widget):
        nonlocal generation
        generation += 1
        request = generation
        network_label.set_text("Checking…")
        ip_label.set_text("—")

        def display(network, ip):
            if request == generation and window.get_visible():
                network_label.set_text(network)
                ip_label.set_text(ip)
            return False

        def query():
            idle_add(display, *read_wifi())

        Thread(target=query, daemon=True).start()

    window.connect("show", refresh)
