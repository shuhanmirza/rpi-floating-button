import fcntl
import os
from pathlib import Path
import shlex
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest

from autostart import configure
import shortcut


class StartupTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.home = Path(directory.name).resolve()
        self.checkout = self.home / "Pi's checkout"
        self.env = dict(os.environ, HOME=str(self.home), GIT_CONFIG_NOSYSTEM="1",
                        GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0")
        if not shutil.which("flock"):
            # macOS lacks the Linux flock utility. Exercise the same inherited fd.
            stub = self.home / "flock"
            stub.write_text("#!/usr/bin/python3\nimport fcntl\nfcntl.flock(9, fcntl.LOCK_EX | fcntl.LOCK_NB)\n")
            stub.chmod(0o755)
            self.env["PATH"] = str(self.home) + os.pathsep + self.env["PATH"]

    def test_install_idempotent_and_reversible(self):
        path = self.home / "labwc/autostart"
        launcher = self.checkout / "start.sh"
        configure(path, launcher, False)
        self.assertFalse(path.exists())
        path.parent.mkdir()
        other = "#!/bin/sh\n# My Quick Actions\n/home/shuhan/dash/bin/dash &\n"
        path.write_text(other)
        configure(path, launcher, True)
        configure(path, launcher, True)
        line, = path.read_text().removeprefix(other).splitlines()
        self.assertEqual(shlex.split(line, comments=True),
                         ["/bin/bash", str(launcher), "--autostart", "&"])
        configure(path, launcher, False)
        self.assertEqual(path.read_text(), other)

    def test_desktop_shortcut_launch_and_removal(self):
        self.checkout.mkdir()
        project = Path(__file__).resolve().parents[1]
        for name in ("start.sh", "shortcut.py"):
            shutil.copy(project / name, self.checkout)
        (self.checkout / "main.py").write_text("print('overlay launched')\n")
        desktop = self.home / "Custom Desktop"
        helper = self.home / "xdg-user-dir"
        helper.write_text('#!/bin/sh\necho "$HOME/Custom Desktop"\n')
        helper.chmod(0o755)
        self.env["PATH"] = str(self.home) + os.pathsep + self.env["PATH"]

        def install(mode):
            subprocess.run(["python3", str(self.checkout / "shortcut.py"), mode],
                           cwd=self.home, env=self.env, check=True, capture_output=True)

        install("enable")
        install("enable")
        path = desktop / shortcut.FILENAME
        self.assertEqual(list(desktop.iterdir()), [path])
        self.assertTrue(os.access(path, os.X_OK))
        fields = dict(line.split("=", 1) for line in path.read_text().splitlines() if "=" in line)
        self.assertEqual(fields["Name"], "ZukoPi")
        self.assertEqual(fields["Terminal"], "false")
        self.assertEqual(fields["Icon"], str(self.checkout / "assets/zuko.png"))
        subprocess.run(shlex.split(fields["Exec"]), cwd=desktop, env=self.env,
                       check=True, capture_output=True, timeout=10)
        self.assertIn("overlay launched", (self.checkout / "logs/startup.log").read_text())
        install("disable")
        install("disable")
        self.assertFalse(path.exists())

    def test_shortcut_preserves_unrelated_files(self):
        path = self.home / shortcut.FILENAME
        path.write_text("[Desktop Entry]\nName=Something else\n")
        for enable in (True, False):
            with self.assertRaisesRegex(ValueError, "Unmanaged shortcut"):
                shortcut.configure(self.home, self.checkout, enable)
        self.assertIn("Something else", path.read_text())

    def git(self, *args):
        subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.org",
                        *args], cwd=self.home, env=self.env, check=True, capture_output=True)

    def launch(self, *args):
        return subprocess.run(["/bin/bash", str(self.checkout / "start.sh"), *args],
                              cwd=self.home, env=self.env, text=True, capture_output=True, timeout=16)

    def test_startup_pulls_before_launch_and_survives_offline(self):
        upstream = self.home / "upstream"
        self.git("init", "-b", "develop", str(upstream))
        shutil.copy(Path(__file__).resolve().parents[1] / "start.sh", upstream)
        app = upstream / "main.py"
        app.write_text("print('old version')\n")
        self.git("-C", str(upstream), "add", "main.py", "start.sh")
        self.git("-C", str(upstream), "commit", "-m", "initial")
        self.git("clone", str(upstream), str(self.checkout))
        app.write_text("import sys\nprint('updated version', *sys.argv[1:])\n")
        self.git("-C", str(upstream), "commit", "-am", "update")

        live = self.launch("--autostart")
        self.assertEqual(live.returncode, 0, live.stderr)
        log = (self.checkout / "logs/startup.log").read_text()
        self.assertIn("updated version", log)
        upstream.rename(self.home / "offline")
        offline = self.launch("--dev")
        self.assertEqual(offline.returncode, 0, offline.stderr)
        self.assertIn("updated version --dev", offline.stdout)
        self.assertIn("Starting the local copy", offline.stderr)

    def test_unversioned_copy_starts_without_git_pull(self):
        self.checkout.mkdir()
        shutil.copy(Path(__file__).resolve().parents[1] / "start.sh", self.checkout)
        (self.checkout / "main.py").write_text("print('local version')\n")
        result = self.launch()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("No Git checkout", result.stdout)
        self.assertIn("local version", result.stdout)

    def test_duplicate_launch_leaves_current_log_alone(self):
        (self.checkout / "logs").mkdir(parents=True)
        shutil.copy(Path(__file__).resolve().parents[1] / "start.sh", self.checkout)
        log = self.checkout / "logs/startup.log"
        with log.open("w") as current:
            current.write("running")
            current.flush()
            fcntl.flock(current, fcntl.LOCK_EX)
            result = self.launch("--autostart")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("already running", result.stderr)
            self.assertEqual(log.read_text(), "running")
