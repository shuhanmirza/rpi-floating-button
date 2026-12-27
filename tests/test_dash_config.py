from pathlib import Path
import os
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from dash_config import DashConfig, config_path
from dash_settings import describe


class DashConfigTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "dash.conf"
        self.backup = self.path.with_suffix(".conf.bak")
        self.data = (
            b"\xef\xbb\xbf[General]\r\nTest%20Key=\"a=b;c\"\r\n"
            b"[Layout]\r\n; leave this alone\r\nControlBar\\enabled = true  ; comment\r\n"
            b"[Pages]\r\nCamera\\Overlay\\width=125\r\nCamera\\stream_url=\r\n"
            b"[System]\r\nvolume=25\r\n"
            b"[Plugin]\r\nraw=@Variant(\\0\\x7f)\r\ncontinued=a\\\r\nb=c\r\n"
            b'quoted="abc\r\nembedded=1"\r\nempty=')
        self.path.write_bytes(self.data)
        self.path.chmod(0o640)
        self.config = DashConfig(self.path)

    def test_config_location(self):
        with patch.dict(os.environ, {"XDG_CONFIG_HOME": "/test"}):
            self.assertEqual(config_path(), Path("/test/openDsh/dash.conf"))
        with patch.dict(os.environ, {"XDG_CONFIG_HOME": ""}):
            self.assertEqual(config_path(), Path.home() / ".config/openDsh/dash.conf")

    def test_lossless_round_trip_and_backup(self):
        self.assertEqual(self.config.value("Test Key"), '"a=b;c"')
        self.assertEqual(self.config.value("Pages/Camera/Overlay/width"), "125")
        self.assertEqual(self.config.value("Plugin/continued"), "a\\\r\nb=c")
        self.assertNotIn("Plugin/embedded", self.config.original)
        self.config.stage("Layout/ControlBar/enabled", "false")
        self.config.stage("Pages/Camera/stream_url", "rtsp://camera/?a=1;b=2")
        self.config.stage("Plugin/empty", "xyz")
        self.assertTrue(self.config.save())
        expected = (self.data.replace(b"true", b"false")
                    .replace(b"stream_url=", b'stream_url="rtsp://camera/?a=1;b=2"')
                    .replace(b"empty=", b"empty=xyz"))
        self.assertEqual(self.path.read_bytes(), expected)
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o640)
        self.assertEqual(self.backup.read_bytes(), self.data)
        self.assertEqual(self.backup.stat().st_mode & 0o777, 0o600)
        self.assertFalse(self.config.save())
        self.assertEqual(DashConfig(self.path).original, self.config.original)

    def test_unmodified_and_reverted_values_do_not_write(self):
        self.config.stage("System/volume", "50")
        self.config.stage("System/volume", "25")
        self.assertFalse(self.config.changes)
        self.assertFalse(self.config.save())
        self.assertFalse(self.backup.exists())

    def test_equivalent_choices_keep_the_original_format(self):
        self.path.write_text("[Layout]\nscale=1.00\nstatus_bar=1\n")
        config = DashConfig(self.path)
        config.stage("Layout/scale", "1")
        config.stage("Layout/status_bar", "true")
        self.assertFalse(config.save())

    def test_preserve_live_changes_when_other_keys_edited(self):
        changed = self.data.replace(b"volume=25", b"volume=30")
        self.path.write_bytes(changed)
        self.config.stage("Pages/Camera/Overlay/width", "100")
        self.config.save()
        self.assertEqual(self.path.read_bytes(), changed.replace(b"125", b"100"))
        self.assertEqual(self.backup.read_bytes(), changed)

    def test_skip_restart_if_dash_already_applied_the_same_change(self):
        self.config.stage("System/volume", "50")
        self.path.write_bytes(self.data.replace(b"volume=25", b"volume=50"))
        self.assertFalse(self.config.save())
        self.assertFalse(self.backup.exists())

    def test_conflicts_and_missing_keys_abort_entire_save(self):
        self.config.stage("System/volume", "50")
        self.config.stage("Pages/Camera/Overlay/width", "100")
        for replacement in (b"volume=49", b""):
            live = self.data.replace(b"volume=25", replacement)
            self.path.write_bytes(live)
            with self.assertRaisesRegex(ValueError, "System/volume"):
                self.config.save()
            self.assertEqual(self.path.read_bytes(), live)
            self.assertFalse(self.backup.exists())
            self.assertFalse(self.path.with_suffix(".conf.lock").exists())

    def test_respect_qt_lock_and_abort_on_backup_error(self):
        self.config.stage("System/volume", "50")
        lock = self.path.with_suffix(".conf.lock")
        lock.touch()
        with self.assertRaisesRegex(ValueError, "Try saving again"):
            self.config.save()
        lock.unlink()
        with patch("dash_config.os.replace", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                self.config.save()
        self.assertEqual(self.path.read_bytes(), self.data)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_invalid_raw_input_cannot_swallow_following_settings(self):
        for value in ("a\nbad=2", "bad\r", 'a"oops', "a\\", "\0", '"one"; hidden'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.config.stage("Plugin/empty", value)
        self.assertFalse(self.config.changes)

    def test_source_backed_fields(self):
        self.assertIn("Camera", describe("Layout/Page/3").help)
        self.assertIn("Toggle Fullscreen", describe("Core/Action/22").help)
        self.assertIn("Cycle Page", describe("Core/Action/29").help)
        self.assertIn("plugin", describe("Pages/Launcher/1").help.lower())
        self.assertIn("not documented", describe("Something/New").help)
        for key, valid, invalid in (
            ("Layout/scale", "1.25", "0"), ("Layout/status_bar", "false", "no"),
            ("Pages/Camera/Overlay/height", "150", "151"),
            ("System/Brightness/value", "76", "75"), ("System/volume", "100", "-1"),
            ("Theme/Color/dark", "#ffAB00", "#XYZ"), ("Theme/mode", "1", "2"),
            ("Pages/Media/Radio/station", "981", "98.1"),
            ("Pages/Vehicle/can_bus", "2", "3"),
            ("Window/size", "@Size(800 480)", "800x480"),
            ("Window/pos", "@Point(-10 0)", "@Size(0 0)"),
        ):
            with self.subTest(key=key):
                describe(key).validate(valid)
                with self.assertRaises(ValueError):
                    describe(key).validate(invalid)
