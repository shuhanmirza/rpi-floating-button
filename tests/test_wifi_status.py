import subprocess
import unittest
from unittest.mock import MagicMock, patch

from wifi_status import read_wifi, watch_menu


class WifiTests(unittest.TestCase):
    @patch("wifi_status.subprocess.run")
    def test_active_wifi_address_and_literal_ssid(self, run):
        run.side_effect = [
            MagicMock(stdout=":wlan0:Neighbor\n*:wlan1:Zuko's Wi-Fi: 5G\\Home\n"),
            MagicMock(stdout="192.168.7.34/24\n192.168.7.36/24\n"),
        ]
        self.assertEqual(read_wifi(), ("Zuko's Wi-Fi: 5G\\Home", "192.168.7.34"))
        scan, address = run.call_args_list
        self.assertEqual(scan.args[0][-2:], ["--rescan", "no"])
        self.assertEqual(address.args[0][-4:], ["IP4.ADDRESS", "device", "show", "wlan1"])

    @patch("wifi_status._nmcli")
    def test_disconnected_does_not_report_another_interfaces_ip(self, nmcli):
        nmcli.return_value = [":wlan0:Neighbor"]
        self.assertEqual(read_wifi(), ("Not connected", "—"))
        self.assertEqual(nmcli.call_count, 1)

    @patch("wifi_status._nmcli")
    def test_missing_utility_or_timeout(self, nmcli):
        for error in (FileNotFoundError(), subprocess.TimeoutExpired("nmcli", 2),
                      subprocess.CalledProcessError(10, "nmcli")):
            nmcli.side_effect = error
            self.assertEqual(read_wifi(), ("Unavailable", "—"))

    @patch("wifi_status._nmcli")
    def test_connected_without_an_address(self, nmcli):
        nmcli.side_effect = [["*:wlan0:Car"], []]
        self.assertEqual(read_wifi(), ("Car", "No IPv4 address"))
        nmcli.side_effect = [["*:wlan0:Car"], subprocess.TimeoutExpired("nmcli", 2)]
        self.assertEqual(read_wifi(), ("Car", "Unavailable"))

    @patch("wifi_status.Thread")
    @patch("wifi_status.read_wifi", return_value=("Phone", "172.20.10.2"))
    def test_refresh_rejects_outdated_results(self, read, thread):
        window, network, ip, idle = [MagicMock() for _ in range(4)]
        watch_menu(window, network, ip, idle)
        event, show = window.connect.call_args.args
        self.assertEqual(event, "show")
        show(window)
        first = thread.call_args.kwargs["target"]
        show(window)
        second = thread.call_args.kwargs["target"]
        read.assert_not_called()
        second()
        callback, *args = idle.call_args.args
        self.assertFalse(callback(*args))
        network.set_text.assert_called_with("Phone")
        ip.set_text.assert_called_with("172.20.10.2")
        network.set_text.reset_mock()
        ip.set_text.reset_mock()
        first()
        idle.call_args.args[0]("Old Wi-Fi", "192.168.0.2")
        window.get_visible.return_value = False
        callback(*args)
        network.set_text.assert_not_called()
        ip.set_text.assert_not_called()
