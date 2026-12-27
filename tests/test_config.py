from contextlib import redirect_stderr
import io
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from main import ButtonConfig, ButtonMotion, load_config


class ConfigTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "config.yaml"

    def read(self, text):
        self.path.write_text(text, encoding="utf-8")
        return load_config(self.path).button

    def test_absolute_logo_color_and_opacity(self):
        config = self.read('button: {logo: /tmp/test.png, background: "#F8FAFC", opacity: 0.6}')
        self.assertEqual(config.logo, Path("/tmp/test.png"))
        self.assertEqual(config.background, "#F8FAFC")
        self.assertEqual(config.opacity, 0.6)

    def test_missing_and_partial_config(self):
        with redirect_stderr(io.StringIO()):
            self.assertEqual(load_config(self.path).button, ButtonConfig())
        self.assertEqual(self.read("button: {logo: null, size: 72}"), ButtonConfig(size=72))

    def test_relative_logo_is_resolved_beside_yaml(self):
        config = self.read("button:\n  logo: assets/my logo.svg")
        self.assertEqual(config.logo, self.path.parent / "assets/my logo.svg")

    def test_custom_size_threshold_and_position(self):
        config = self.read("""
button:
  size: 72
  drag_threshold: 12
  position: {x: 10, y: 30, remember: false}
""")
        motion = ButtonMotion((250, 160), config)
        motion.resize(800, 480)
        self.assertEqual(motion.position, (10, 30))
        motion.begin()
        self.assertTrue(motion.end(11, 0))
        motion.begin()
        self.assertFalse(motion.end(12, 0))
        self.assertEqual(motion.position, (22, 30))
        motion.begin()
        motion.end(900, 900)
        self.assertEqual(motion.position, (728, 408))

    def test_saved_position_has_priority(self):
        config = self.read("button: {position: {x: 0, y: 0}}")
        motion = ButtonMotion((50, 60), config)
        motion.resize(800, 480)
        self.assertEqual(motion.position, (50, 60))

    def test_invalid_settings_report_field(self):
        for field in ("size: true", "size: 0", "opacity: .nan", "opacity: 1.2",
                      "logo: []", "background: #fff", "drag_threshold: -1",
                      "position: {remember: 1}", "position: {x: hi}", "typo: true"):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, field.split(":")[0]):
                self.read(f"button:\n  {field}")

    def test_malformed_or_unsafe_yaml(self):
        for text in ("button: [", "button: []", "!!python/tuple [1, 2]"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                self.read(text)

    def test_actions_are_optional_and_ordered(self):
        self.path.write_text("button: {}")
        self.assertEqual(load_config(self.path).actions, ())
        self.path.write_text("button: {}\nactions:\n  - name: Terminal\n  - name: '  Wi-Fi  '")
        self.assertEqual([a.name for a in load_config(self.path).actions], ["Terminal", "Wi-Fi"])

    def test_invalid_actions_point_to_yaml_entry(self):
        for value in ("null", "{}", "false"):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "actions must be a list"):
                self.read(f"button: {{}}\nactions: {value}")
        for value in ("{}", "name: ''", "name: 123", "name: '  '", "Terminal"):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, r"actions\[1\].name"):
                self.read(f"button: {{}}\nactions:\n  - name: First\n  - {value}")
