from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
import subprocess
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

from action_menu import build_menu
from action_runner import parse_actions
from brightness import Backlight, BrightnessPanel
from main import load_config

ROOT = Path(__file__).resolve().parents[1]
ITEM = {"name": "Brightness", "builtin": "brightness"}


class BrightnessTests(unittest.TestCase):
    def test_shipped_action_and_custom_presets(self):
        shipped = load_config(ROOT / "config.yaml").actions[0]
        self.assertEqual(shipped, parse_actions([ITEM], ROOT)[0])
        self.assertEqual(shipped.presets, (15, 40, 100))
        custom = ITEM | {"presets": {"day": 95, "night": 5}}
        self.assertEqual(parse_actions([custom], ROOT)[0].presets, (5, 40, 95))

    def test_invalid_presets(self):
        for presets in (None, [], {"auto": 20}, {"night": 4}, {"day": 101},
                        {"night": True}, {"day": "70"}, {"evening": 50.5}):
            with self.subTest(presets=presets), self.assertRaisesRegex(ValueError, r"actions\[0\].presets"):
                parse_actions([ITEM | {"presets": presets}], ROOT)
        with self.assertRaisesRegex(ValueError, "requires builtin"):
            parse_actions([{"name": "Quit", "builtin": "quit", "presets": {}}], ROOT)

    @patch("brightness.subprocess.run")
    def test_pi_read_and_write_without_sudo(self, run):
        device = Backlight()
        run.return_value.stdout = "10-0045,backlight,255,100%,255\n"
        self.assertEqual(device.change(), 100)
        command = ["brightnessctl", "-m", "-c", "backlight"]
        self.assertEqual(run.call_args.args[0], command + ["info"])
        for level, raw in ((15, 38), (40, 102), (100, 255)):
            run.return_value.stdout = f"10-0045,backlight,{raw},{level}%,255\n"
            self.assertEqual(device.change(level), level)
            self.assertEqual(run.call_args.args[0], command + ["-d", "10-0045", "set", f"{level}%"])
            self.assertEqual(run.call_args.kwargs["stdin"], subprocess.DEVNULL)
            self.assertTrue(run.call_args.kwargs["check"])
            self.assertGreater(run.call_args.kwargs["timeout"], 0)

    @patch("brightness.subprocess.run")
    def test_other_devices_and_bounds(self, run):
        device = Backlight()
        for output in ("", "led,leds,1,50%,2", "panel,backlight,0,0%,0", "x,backlight,6,120%,5"):
            run.return_value.stdout = output
            with self.assertRaises(ValueError):
                device.change()
        run.return_value.stdout = "panel,backlight,1,20%,5"
        self.assertEqual(device.change(), 20)
        device.change(5)
        self.assertEqual(run.call_args.args[0][-4:], ["-d", "panel", "set", "1"])
        run.reset_mock()
        for value in (0, 4, 101, 50.1, True):
            with self.assertRaises(ValueError):
                device.change(value)
        run.assert_not_called()


class PanelTests(unittest.TestCase):
    def setUp(self):
        self.gtk = MagicMock()
        self.glib = MagicMock()
        repository = SimpleNamespace(Gtk=self.gtk, GLib=self.glib, Pango=MagicMock())
        modules = patch.dict("sys.modules", {"gi": MagicMock(), "gi.repository": repository})
        modules.start()
        self.addCleanup(modules.stop)
        self.glib.idle_add.side_effect = lambda callback, *args: callback(*args)
        self.presets = (15, 40, 100)

    @patch("action_menu.BrightnessPanel")
    def test_menu_confirmation_and_back_stay_in_stack(self, panel):
        window, launch = MagicMock(), MagicMock()
        actions = parse_actions([ITEM | {"confirm": True}], ROOT)
        close, cancel, confirm, row = [MagicMock() for _ in range(4)]
        self.gtk.Button.side_effect = [close, cancel, confirm, row]
        build_menu(window, actions, launch, dev=True)
        page = self.gtk.Stack.return_value.set_visible_child_name
        row.connect.call_args.args[1](row, actions[0])
        page.assert_called_with("confirm")
        panel.return_value.open.assert_not_called()
        confirm.connect.call_args.args[1](confirm)
        page.assert_called_with("brightness")
        panel.return_value.open.assert_called_once_with(self.presets)
        self.assertTrue(panel.call_args.kwargs["dev"])
        back = panel.call_args.args[0]
        back(None)
        page.assert_called_with("list")
        launch.assert_not_called()
        window.hide.assert_not_called()

    @patch("brightness.subprocess.run")
    def test_preview_slider_and_preset_never_touch_hardware(self, run):
        panel = BrightnessPanel(MagicMock(), dev=True)
        panel.open(self.presets)
        panel.select(None, 0)
        panel.slider.set_value.assert_called_with(15)
        panel.slider.get_value.return_value = 62.2
        panel.slider_changed(panel.slider)
        panel.status.set_text.assert_called_with("62%")
        self.glib.timeout_add.assert_not_called()
        run.assert_not_called()

    @patch("brightness.Thread")
    def test_latest_drag_wins_even_when_reopened_during_write(self, thread):
        panel = BrightnessPanel(MagicMock(), dev=False)
        panel.hardware.change = MagicMock(side_effect=[100, 20, 40])
        panel.open(self.presets)
        panel.hardware.change.assert_not_called()
        thread.call_args.kwargs["target"]()
        panel.slider.set_value.assert_called_with(100)
        self.glib.timeout_add.assert_not_called()
        panel.request(10)
        panel.request(20)
        self.glib.timeout_add.assert_called_once()
        flush = self.glib.timeout_add.call_args.args[1]
        self.assertFalse(flush())
        first = thread.call_args.kwargs["target"]
        panel.select(None, 1)
        panel.open(self.presets)
        self.assertTrue(flush())
        first()
        panel.status.set_text.assert_called_with("40%")
        self.assertFalse(flush())
        thread.call_args.kwargs["target"]()
        self.assertEqual([call.args[0] for call in panel.hardware.change.call_args_list],
                         [None, 20, 40])
        panel.slider.set_value.assert_called_with(40)

    @patch("brightness.Thread")
    def test_failed_write_restores_reading_and_reopening_retries(self, thread):
        panel = BrightnessPanel(MagicMock(), dev=False)
        denied = subprocess.CalledProcessError(1, "brightnessctl", stderr="Permission denied")
        panel.hardware.change = MagicMock(side_effect=[40, denied, 100])
        panel.open(self.presets)
        thread.call_args.kwargs["target"]()
        panel.request(15)
        panel.flush()
        with redirect_stderr(StringIO()) as log:
            thread.call_args.kwargs["target"]()
        self.assertIn("Permission denied", log.getvalue())
        panel.slider.set_value.assert_called_with(40)
        panel.row.set_sensitive.assert_called_with(False)
        panel.open(self.presets)
        thread.call_args.kwargs["target"]()
        panel.row.set_sensitive.assert_called_with(True)
        panel.status.set_text.assert_called_with("100%")

    @patch("brightness.Thread")
    def test_missing_tool_or_failed_read(self, thread):
        panel = BrightnessPanel(MagicMock(), dev=False)
        for error, message in ((FileNotFoundError(), "Install brightnessctl"),
                               (subprocess.TimeoutExpired("brightnessctl", 2), "Cannot read backlight")):
            panel.hardware.change = MagicMock(side_effect=error)
            panel.open(self.presets)
            with redirect_stderr(StringIO()):
                thread.call_args.kwargs["target"]()
            panel.status.set_text.assert_called_with(message)
            panel.slider.set_sensitive.assert_called_with(False)
            panel.row.set_sensitive.assert_called_with(False)

    @patch("brightness.phase", return_value="dawn")
    @patch("brightness.subprocess.run")
    def test_auto_without_city_waits_for_selection_and_preview_is_isolated(self, run, phase):
        from sunlight import City
        save, picker = MagicMock(), MagicMock()
        panel = BrightnessPanel(MagicMock(), dev=True, pick_city=picker, save=save)
        panel.restore({}, (10, 35, 90))
        panel.toggle(panel.auto)
        self.assertFalse(panel.enabled)
        self.glib.timeout_add_seconds.assert_not_called()
        picker.call_args.args[0](City("Fairfax", 38.85, -77.31))
        self.assertTrue(panel.enabled)
        panel.status.set_text.assert_called_with("Dawn · 35%")
        self.glib.timeout_add_seconds.assert_called_once_with(60, panel.tick)
        panel.request(52)
        panel.tick()
        self.assertEqual(panel.current, 52)
        phase.return_value = "day"
        panel.tick()
        self.assertEqual(panel.current, 90)
        panel.set_city(City("London", 51.5, 0))
        self.assertEqual(phase.call_args.args[0].name, "London")
        run.assert_not_called()
        save.assert_not_called()

    @patch("brightness.phase", return_value="night")
    @patch("brightness.Thread")
    def test_startup_reads_first_then_sets_and_skips_repeated_writes(self, thread, phase):
        save = MagicMock()
        panel = BrightnessPanel(MagicMock(), dev=False, save=save)
        city = {"name": "Fairfax", "latitude": 38.85, "longitude": -77.31}
        panel.hardware.change = MagicMock(side_effect=[100, 15])
        panel.restore({"city": city, "auto": True}, self.presets)
        thread.call_args.kwargs["target"]()
        panel.hardware.change.assert_called_once_with(None)
        thread.call_args.kwargs["target"]()
        for _ in range(10):
            self.assertTrue(panel.tick())
        self.assertEqual(thread.call_count, 2)
        panel.hardware.change.assert_called_with(15)
        save.assert_not_called()
        panel.auto.get_active.return_value = False
        panel.toggle(panel.auto)
        save.assert_called_once_with({"city": city, "auto": False})
        self.glib.source_remove.assert_called_once_with(self.glib.timeout_add_seconds.return_value)
        self.assertFalse(panel.tick())
        self.assertEqual(panel.current, 15)

    @patch("brightness.phase", return_value="day")
    def test_manual_hold_and_fade_cancellation(self, phase):
        from sunlight import City
        panel = BrightnessPanel(MagicMock(), dev=False)
        panel.current = 100
        panel.restore({}, self.presets)
        panel.start = MagicMock(side_effect=panel.finish)
        city = City("Fairfax", 38.85, -77.31)
        panel.configure(city, True)
        panel.start.assert_not_called()
        phase.return_value = "evening"
        panel.tick()
        interval, step = self.glib.timeout_add.call_args.args
        self.assertEqual(interval, 500)
        for i in range(20):
            self.assertEqual(step(), i < 19)
        self.assertEqual(panel.current, 40)
        phase.return_value = "night"
        panel.tick()
        self.glib.timeout_add.call_args.args[1]()
        self.assertLess(panel.current, 40)
        timer = panel.fade
        panel.request(27)
        self.glib.source_remove.assert_called_with(timer)
        panel.flush()
        panel.tick()
        self.assertEqual(panel.current, 27)
        panel.auto.set_label.assert_called_with("Auto hold")
        panel.configure(city, False)
        panel.configure(city, True)
        self.assertEqual(panel.current, 15)

    @patch("brightness.Thread")
    def test_switching_off_during_discovery_prevents_write(self, thread):
        panel = BrightnessPanel(MagicMock(), dev=False)
        panel.hardware.change = MagicMock(return_value=80)
        panel.restore({"city": {"name": "Paris", "latitude": 48.9, "longitude": 2.3},
                       "auto": True}, self.presets)
        panel.configure(panel.city, False)
        thread.call_args.kwargs["target"]()
        self.assertEqual(thread.call_count, 1)
        self.assertEqual(panel.current, 80)
