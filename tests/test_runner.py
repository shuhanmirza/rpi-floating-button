from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import MagicMock, patch

from action_runner import Action, parse_actions, run_action


class RunnerTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.scripts = self.root / "scripts"
        self.scripts.mkdir()
        self.path = self.scripts / "test action.sh"
        self.path.write_text('printf "test" > result.txt\n')
        self.item = {"name": "Test", "script": "scripts/test action.sh", "confirm": True}
        self.action, = parse_actions([self.item], self.root)
        self.schedule = MagicMock()

    def test_action_fields(self):
        self.assertEqual(self.action, Action("Test", "scripts/test action.sh", True))
        for change in ({"confirm": "false"}, {"confrm": True}, {"script": None}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                parse_actions([self.item | change], self.root)

    def test_quit_is_a_builtin_without_a_script(self):
        item = {"name": "Close Floating Button", "builtin": "quit", "confirm": True}
        self.assertEqual(parse_actions([item], self.root),
                         (Action("Close Floating Button", confirm=True, builtin="quit"),))
        for change in ({"script": self.item["script"]}, {"builtin": "invalid"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                parse_actions([item | change], self.root)

    def test_reject_invalid_paths(self):
        outside = self.root / "outside.sh"
        outside.touch()
        (self.scripts / "link.sh").symlink_to(outside)
        (self.scripts / "folder.sh").mkdir()
        (self.scripts / "test.txt").touch()
        for path in (str(self.path), "scripts/../outside.sh", "scripts/link.sh",
                     "scripts/missing.sh", "scripts/test.txt", "scripts/folder.sh", ""):
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, r"actions\[0\].script"):
                parse_actions([self.item | {"script": path}], self.root)

    def test_symlink_rechecked_on_launch(self):
        self.path.unlink()
        self.path.symlink_to(self.root / "elsewhere.sh")
        (self.root / "elsewhere.sh").touch()
        with patch("action_runner.subprocess.Popen") as launch, redirect_stderr(StringIO()) as errors:
            run_action(self.action, self.root, dev=False, schedule=self.schedule)
        launch.assert_not_called()
        self.assertIn("Cannot run", errors.getvalue())

    def test_preview_and_name_only_actions_never_spawn(self):
        with patch("action_runner.subprocess.Popen") as launch, redirect_stdout(StringIO()) as log:
            run_action(self.action, self.root, dev=True, schedule=self.schedule)
            run_action(Action("Old preview"), self.root, dev=False, schedule=self.schedule)
        launch.assert_not_called()
        self.schedule.assert_not_called()
        self.assertIn(str(self.path), log.getvalue())
        self.assertIn("Old preview", log.getvalue())

    def test_real_local_script_with_spaces_runs_from_project_root(self):
        with redirect_stdout(StringIO()):
            run_action(self.action, self.root, dev=False, schedule=self.schedule)
        interval, check = self.schedule.call_args.args
        self.assertGreater(interval, 0)
        deadline = time.monotonic() + 3
        while check():
            self.assertLess(time.monotonic(), deadline)
            time.sleep(0.01)
        self.assertEqual((self.root / "result.txt").read_text(), "test")

    def test_nonblocking_failure_reporting(self):
        with patch("action_runner.subprocess.Popen") as launch, redirect_stdout(StringIO()):
            launch.return_value.poll.side_effect = [None, 7]
            run_action(self.action, self.root, dev=False, schedule=self.schedule)
            launch.return_value.poll.assert_not_called()
            self.assertEqual(launch.call_args.args[0], ["/bin/bash", str(self.path)])
            self.assertEqual(launch.call_args.kwargs["stdin"], subprocess.DEVNULL)
            check = self.schedule.call_args.args[1]
            self.assertTrue(check())
            with redirect_stderr(StringIO()) as errors:
                self.assertFalse(check())
            self.assertIn("exited with status 7", errors.getvalue())
