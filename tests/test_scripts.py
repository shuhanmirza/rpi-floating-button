"""Exercise the shipped scripts with an isolated HOME and command search path."""

from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest


class ScriptTestCase(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.home = Path(directory.name)
        self.root = self.home / "overlay test"
        self.bin = self.home / "commands"
        self.bin.mkdir()
        self.env = {"HOME": str(self.home), "PATH": str(self.bin)}
        self.scripts = self.root / "scripts"
        shutil.copytree(Path(__file__).resolve().parents[1] / "scripts", self.scripts)
        for name in ("mkdir", "dirname"):
            (self.bin / name).symlink_to(shutil.which(name))
        self.stub(self.bin / "flock", 'exit "${LOCKED:-0}"')
        self.stub(self.bin / "sudo", """
echo "$*" >> "$HOME/calls"
echo "output $3"
if [[ $3 == "${FAIL_STEP:-}" ]]; then echo "error $3" >&2; exit 42; fi
""")

    def stub(self, path, body):
        path.write_text("#!/bin/bash\n" + body + "\n")
        path.chmod(0o755)

    def invoke(self, script):
        return subprocess.run(
            ["/bin/bash", str(self.scripts / script)], env=self.env, cwd=self.home,
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=5,
        )


class ScriptTests(ScriptTestCase):
    def test_restart_separates_both_streams(self):
        self.stub(self.bin / "pgrep", "exit 1")
        dash = self.home / "dash/bin/dash"
        dash.parent.mkdir(parents=True)
        self.stub(dash, 'echo "Dash output"; echo "Dash error" >&2')
        result = self.invoke("restart-opendash.sh")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout + result.stderr, "")
        log = self.root / "logs/opendash.log"
        self.assertEqual(log.read_text(), "Dash output\nDash error\n")

    def test_refresh_order_and_logs(self):
        result = self.invoke("refresh.sh")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.home / "calls").read_text().splitlines(), [
            "-n apt-get update -y", "-n apt-get upgrade -y",
            "-n apt-get dist-upgrade -y", "-n apt-get autoremove -y",
            "-n apt-get autoclean",
        ])
        self.assertIn("output autoclean", (self.root / "logs/refresh.log").read_text())
        self.assertNotIn("output autoclean", result.stdout)
        self.assertIn("Refresh Pi complete", result.stdout)

    def test_refresh_stops_after_error(self):
        self.env["FAIL_STEP"] = "upgrade"
        result = self.invoke("refresh.sh")
        self.assertEqual(result.returncode, 42)
        self.assertEqual(len((self.home / "calls").read_text().splitlines()), 2)
        self.assertIn("error upgrade", (self.root / "logs/refresh.log").read_text())
        self.assertNotIn("Refresh Pi complete", result.stdout)

    def test_second_refresh_does_not_run(self):
        self.env["LOCKED"] = "1"
        self.assertNotEqual(self.invoke("refresh.sh").returncode, 0)
        self.assertFalse((self.home / "calls").exists())


class DongleTests(ScriptTestCase):
    def setUp(self):
        super().setUp()
        (self.bin / "mv").symlink_to(shutil.which("mv"))
        self.port = self.home / "port"
        self.port.mkdir()
        for name, value in {"product": "WirelessDongle", "serial": "test123",
                            "idVendor": "18d1", "idProduct": "2d00", "authorized": "1"}.items():
            (self.port / name).write_text(value + "\n")
        # Redirect only the test copy. Production always uses the Pi's fixed USB port.
        script = self.scripts / "reconnect-dongle.sh"
        script.write_text(script.read_text().replace(
            "port=/sys/bus/usb/devices/1-1.1", 'port="$HOME/port"'))
        self.stub(self.bin / "sleep", "exit 0")
        self.stub(self.bin / "sudo", """
[[ "$*" == "-n tee $HOME/port/authorized" ]] || exit 42
read -r value
echo "$value" >> "$HOME/writes"
echo "$value" > "$3"
""")

    def run_dongle(self, **extra):
        self.env.update(extra)
        result = self.invoke("reconnect-dongle.sh")
        writes = self.home / "writes"
        self.writes = writes.read_text().splitlines() if writes.exists() else []
        return result.returncode

    def test_automatic_reconnect_across_usb_modes(self):
        self.stub(self.bin / "sleep", """
set -eu
if [[ $1 == 5 ]]; then
    mv "$HOME/port" "$HOME/removed"
elif [[ ! -d "$HOME/port" ]]; then
    mv "$HOME/removed" "$HOME/port"
    echo 4ee1 > "$HOME/port/idProduct"
    echo 1 > "$HOME/port/authorized"
else
    echo 2d00 > "$HOME/port/idProduct"
fi
""")
        self.assertEqual(self.run_dongle(), 0)
        self.assertEqual(self.writes, ["0"])
        self.assertEqual((self.port / "idProduct").read_text().strip(), "2d00")
        self.assertIn("authorized in Android accessory mode",
                      (self.root / "logs/reconnect-dongle.log").read_text())

    def test_restore_if_still_disabled(self):
        self.assertEqual(self.run_dongle(), 0)
        self.assertEqual(self.writes, ["0", "1"])

    def test_recover_initially_disabled_dongle(self):
        (self.port / "authorized").write_text("0\n")
        self.assertEqual(self.run_dongle(), 0)
        self.assertEqual(self.writes, ["1"])

    def test_interruption_restores_authorization(self):
        self.stub(self.bin / "sleep", "exit 2")
        self.assertNotEqual(self.run_dongle(), 0)
        self.assertEqual(self.writes, ["0", "1"])

    def test_wrong_device_or_overlapping_request(self):
        self.assertNotEqual(self.run_dongle(LOCKED="1"), 0)
        self.env.pop("LOCKED")
        (self.port / "product").write_text("Other device\n")
        self.assertNotEqual(self.run_dongle(), 0)
        self.assertEqual(self.writes, [])

    def test_replacement_device_is_left_alone(self):
        self.stub(self.bin / "sleep", 'echo other > "$HOME/port/serial"')
        self.assertNotEqual(self.run_dongle(), 0)
        self.assertEqual(self.writes, ["0"])

    def test_timeout_without_accessory_mode(self):
        self.stub(self.bin / "sleep", 'echo 4ee1 > "$HOME/port/idProduct"; echo 1 > "$HOME/port/authorized"')
        self.assertNotEqual(self.run_dongle(), 0)
        self.assertEqual(self.writes, ["0"])
