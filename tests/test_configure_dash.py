from pathlib import Path
import os
import shutil
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import MagicMock, patch

from action_runner import launch_editor
import configure_dash as editor
from dash_config import DashConfig
from main import load_config


class ConfigureDashTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.home = Path(directory.name)
        self.path = self.home / "dash.conf"
        self.path.write_text("[System]\nvolume=25\n[Layout]\nstatus_bar=true\n")
        self.config = DashConfig(self.path)

    def test_shipped_menu_and_preview_process(self):
        actions = load_config(editor.ROOT / "config.yaml").actions
        names = [action.name for action in actions]
        action = actions[names.index("Refresh Pi") - 1]
        self.assertEqual((action.name, action.builtin), ("Configure Dash", "configure_dash"))
        menu, schedule = MagicMock(), MagicMock()
        with patch("action_runner.subprocess.Popen") as launch:
            launch_editor(menu, self.home, dev=True, schedule=schedule)
        self.assertEqual(launch.call_args.args[0],
                         [sys.executable, str(self.home / "configure_dash.py"), "--dev"])
        menu.set_sensitive.assert_called_once_with(False)
        launch.return_value.poll.side_effect = [None, 0]
        poll = schedule.call_args.args[1]
        self.assertTrue(poll())
        self.assertFalse(poll())
        menu.set_sensitive.assert_called_with(True)

    def test_no_write_or_restart_on_preview_unchanged_or_missing_binary(self):
        with patch("configure_dash.subprocess.Popen") as launch, patch.dict(os.environ, HOME=str(self.home)):
            self.assertIsNone(editor.save_and_restart(self.config, False))
            self.config.stage("System/volume", "26")
            self.assertIsNone(editor.save_and_restart(self.config, True))
            with self.assertRaises(OSError):
                editor.save_and_restart(self.config, False)
        launch.assert_not_called()
        self.assertEqual(DashConfig(self.path).value("System/volume"), "25")
        self.assertFalse(self.path.with_suffix(".conf.bak").exists())

    def test_restart_sees_saved_file_once_and_logs_separately(self):
        root = self.home / "app"
        shutil.copytree(editor.ROOT / "scripts", root / "scripts")
        binary = self.home / "dash/bin/dash"
        binary.parent.mkdir(parents=True)
        binary.write_text('#!/bin/bash\ncat "$HOME/dash.conf"\necho launched >> "$HOME/calls"\n')
        binary.chmod(0o755)
        pgrep = binary.with_name("pgrep")
        pgrep.write_text("#!/bin/bash\nexit 1\n")
        pgrep.chmod(0o755)
        self.config.stage("System/volume", "26")
        with patch.object(editor, "ROOT", root), patch.dict(
                os.environ, HOME=str(self.home), PATH=f"{binary.parent}:/usr/bin:/bin"):
            child = editor.save_and_restart(self.config, False)
            self.assertEqual(child.wait(timeout=5), 0)
            self.assertIsNone(editor.save_and_restart(self.config, False))
        self.assertIn("volume=26", (root / "logs/opendash.log").read_text())
        self.assertEqual((self.home / "calls").read_text(), "launched\n")

    def test_touch_typing_and_selection(self):
        entry = MagicMock()
        entry.get_text.return_value = "abcd"
        entry.get_position.return_value = 2
        entry.get_selection_bounds.return_value = ()
        editor.touch_key(entry, "⌫")
        entry.set_text.assert_called_with("acd")
        entry.set_position.assert_called_with(1)
        entry.get_selection_bounds.return_value = (1, 3)
        editor.touch_key(entry, "Space")
        entry.set_text.assert_called_with("a d")
        entry.set_position.assert_called_with(2)

    def test_touch_dialog_flow(self):
        gtk, window = MagicMock(), MagicMock()
        buttons = {}

        def make_button(label=""):
            widget = MagicMock()
            buttons[label] = widget
            return widget

        def tap(name):
            widget = buttons[name]
            signal, callback, *args = widget.connect.call_args.args
            self.assertEqual(signal, "clicked")
            callback(widget, *args)

        gtk.Button.side_effect = make_button
        gtk.Box.side_effect = lambda **kwargs: MagicMock()
        with patch.multiple(editor, Gtk=gtk, Pango=MagicMock(), create=True), \
                patch.object(editor, "save_and_restart") as save:
            ui = editor.Editor(window, self.path, False)
            tap("i")
            tap("Back")
            tap("")  # Last setting row, Layout/status_bar
            tap("Off  (false)")
            self.assertEqual(ui.config.changes, {"Layout/status_bar": "false"})
            tap("Close  ×")
            tap("Keep editing")
            tap("")
            tap("Undo")
            self.assertFalse(ui.config.changes)
            ui.edit("System/volume")
            gtk.Entry.return_value.get_text.return_value = "105"
            tap("Apply")
            self.assertFalse(ui.config.changes)
            gtk.Entry.return_value.get_text.return_value = "30"
            tap("Apply")
            tap("Close  ×")
            window.destroy.assert_not_called()
            tap("Discard")
            window.destroy.assert_called_once()
            save.assert_not_called()

    def test_close_clean_vs_confirm(self):
        gtk, window = MagicMock(), MagicMock()
        with patch.multiple(editor, Gtk=gtk, Pango=MagicMock(), create=True), \
                patch.object(editor, "save_and_restart", return_value=None) as save:
            ui = editor.Editor(window, self.path, False)
            ui.close()
            window.destroy.assert_called_once()
            save.assert_not_called()
            ui = editor.Editor(MagicMock(), self.path, False)
            ui.config.stage("System/volume", "28")
            ui.close()
            save.assert_not_called()
            gtk.Button.assert_called_with(label="Save & Restart")
            gtk.Button.return_value.connect.call_args.args[1](None)
            save.assert_called_once_with(ui.config, False)
