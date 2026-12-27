from contextlib import redirect_stderr
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from main import ButtonMotion, MARGIN, SIZE, app_data_file, load_position, save_position


class PositionTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name).resolve() / "app-data.json"

    def test_position_is_beside_script(self):
        script = self.path.with_name("overlay-test.py")
        with patch("main.__file__", str(script)):
            self.assertEqual(app_data_file(), self.path)

    def test_save_preserves_other_state(self):
        data = {"menu": {"scroll_offset": 12}, "enabled": False}
        self.path.write_text(json.dumps(data))
        self.assertIsNone(load_position(self.path))
        save_position(self.path, (10, 20))
        data["position"] = {"x": 10, "y": 20}
        self.assertEqual(json.loads(self.path.read_text()), data)

    def test_upgrade_uses_legacy_position_only_until_new_file_exists(self):
        legacy = self.path.with_name("position.json")
        legacy.write_text('{"x": 25, "y": 60}')
        self.assertEqual(load_position(self.path), (25, 60))
        save_position(self.path, (200, 100))
        self.assertEqual(load_position(self.path), (200, 100))
        self.assertEqual(legacy.read_text(), '{"x": 25, "y": 60}')
        self.path.write_text("{}")
        self.assertIsNone(load_position(self.path))

    def test_first_run_does_not_create_state(self):
        motion = ButtonMotion(load_position(self.path))
        motion.resize(800, 480)
        self.assertEqual(motion.position, (800 - SIZE - MARGIN, MARGIN))
        self.assertFalse(self.path.exists())

    def test_latest_position_survives_startup_allocations(self):
        save_position(self.path, (150, 200))
        save_position(self.path, (0, 0))
        self.assertEqual(load_position(self.path), (0, 0))
        save_position(self.path, (700, 400))
        motion = ButtonMotion(load_position(self.path))
        motion.resize(1, 1)
        motion.resize(480, 320)
        self.assertEqual(motion.position, (480 - SIZE, 320 - SIZE))
        motion.resize(800, 480)
        self.assertEqual(motion.position, (700, 400))

    def test_invalid_state_falls_back_to_default(self):
        for text in ('{', '[]', '{"position": {"x": 2}}',
                     '{"position": {"x": true, "y": 0}}', '{"position": {"x": 1, "y": "2"}}'):
            with self.subTest(text=text), redirect_stderr(io.StringIO()) as errors:
                self.path.write_text(text)
                self.assertIsNone(load_position(self.path))
                self.assertIn("Ignoring saved position", errors.getvalue())

    def test_malformed_json_is_not_overwritten(self):
        self.path.write_text('{"other":')
        with redirect_stderr(io.StringIO()) as errors:
            save_position(self.path, (12, 34))
        self.assertIn("Could not save", errors.getvalue())
        self.assertEqual(self.path.read_text(), '{"other":')

    def test_write_failure_preserves_previous_position(self):
        save_position(self.path, (50, 60))
        with patch("os.replace", side_effect=OSError("read-only")), redirect_stderr(io.StringIO()) as errors:
            save_position(self.path, (10, 20))
        self.assertIn("Could not save", errors.getvalue())
        self.assertEqual(load_position(self.path), (50, 60))
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])
