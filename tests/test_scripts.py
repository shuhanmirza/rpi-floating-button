"""Exercise the shipped scripts with an isolated HOME and command search path."""

from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest


class ScriptTests(unittest.TestCase):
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
