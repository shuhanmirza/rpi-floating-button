from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from main import brightness_settings, load_position, save_position, update_app_data
from sunlight import City, city_index, phase, saved_settings, search


FAIRFAX = City("Fairfax, VA, US", 38.846, -77.306)


class SunlightTests(unittest.TestCase):
    def test_search_and_disambiguation(self):
        index = list(city_index())
        self.assertGreater(len(index), 23000)
        self.assertEqual(list(search(index, " FAIRFAX va ")), [FAIRFAX])
        springfields = {city.name for city in search(index, "springfield")}
        self.assertIn("Springfield, VA, US", springfields)
        self.assertIn("Springfield, IL, US", springfields)
        self.assertEqual(next(search(index, "Dhaka")).name, "Dhaka, BD")
        self.assertEqual(next(search(index, "São Paulo")).name, "Sao Paulo, BR")
        for query in (" ", "no such city xyz"):
            self.assertEqual(list(search(index, query)), [])

    def test_fairfax_summer_and_winter(self):
        # Local EST in December, EDT in June. The summer sunset is the next UTC day.
        cases = {
            "2026-12-27T06:30-05:00": "night",
            "2026-12-27T07:10-05:00": "dawn",
            "2026-12-27T07:45-05:00": "day",
            "2026-12-27T16:40-05:00": "evening",
            "2026-12-27T17:05-05:00": "night",
            "2026-06-20T05:30-04:00": "dawn",
            "2026-06-20T19:50-04:00": "day",
            "2026-06-20T20:20-04:00": "evening",
            "2026-06-20T21:00-04:00": "night",
        }
        for stamp, expected in cases.items():
            instant = datetime.fromisoformat(stamp)
            with self.subTest(stamp=stamp):
                self.assertEqual(phase(FAIRFAX, instant), expected)
                self.assertEqual(phase(FAIRFAX, instant.astimezone(timezone.utc)), expected)

    def test_global_locations_and_polar_day(self):
        noon = datetime(2028, 6, 21, 12, tzinfo=timezone.utc)
        self.assertEqual(phase(City("Sydney", -33.86, 151.20), noon), "night")
        self.assertEqual(phase(City("London", 51.5, -0.12), noon), "day")
        tromso = City("Tromso", 69.65, 18.95)
        for hour in range(24):
            self.assertEqual(phase(tromso, noon.replace(hour=hour)), "day")
            self.assertEqual(phase(tromso, noon.replace(month=12, hour=hour)), "night")

    def test_each_transition_window_is_thirty_minutes(self):
        start = datetime(2028, 2, 29, 6, tzinfo=timezone.utc)
        phases = [phase(FAIRFAX, start + timedelta(minutes=i)) for i in range(1440)]
        self.assertEqual(phases.count("dawn"), 30)
        self.assertEqual(phases.count("evening"), 30)

    def test_invalid_saved_coordinates_cannot_enable_auto(self):
        for record in (None, [], {}, {"name": "empty"}, asdict(FAIRFAX) | {"latitude": 91},
                       asdict(FAIRFAX) | {"longitude": float("nan")}, asdict(FAIRFAX) | {"name": ""}):
            self.assertEqual(saved_settings({"city": record, "auto": True}), (None, False))
        self.assertEqual(saved_settings({"city": asdict(FAIRFAX), "auto": "false"}), (FAIRFAX, False))

    def test_state_survives_position_updates_and_restart(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "app-data.json"
            self.assertEqual(brightness_settings(path), {})
            save_position(path, (20, 30))
            self.assertTrue(update_app_data(path, brightness={"city": asdict(FAIRFAX), "auto": True}))
            self.assertEqual(load_position(path), (20, 30))
            save_position(path, (10, 10))
            self.assertEqual(saved_settings(brightness_settings(path)), (FAIRFAX, True))


class CityPickerTests(unittest.TestCase):
    def test_on_screen_search_and_select(self):
        from types import SimpleNamespace
        from unittest.mock import MagicMock, patch
        from city_picker import choose_city

        gtk, glib, window, selected = [MagicMock() for _ in range(4)]
        repository = SimpleNamespace(Gtk=gtk, GLib=glib, GtkLayerShell=MagicMock(), Pango=MagicMock())
        glib.idle_add.side_effect = lambda callback, *args: callback(*args)
        buttons = {}

        def make_button(label=None):
            widget = MagicMock()
            widget.get_label.return_value = label
            buttons[label] = widget
            return widget

        def tap(label):
            button = buttons[label]
            event, callback, *args = button.connect.call_args.args
            self.assertEqual(event, "clicked")
            callback(button, *args)

        gtk.Button.side_effect = make_button
        entry = gtk.Entry.return_value
        entry.get_selection_bounds.return_value = ()
        entry.get_text.return_value = "fairfa"
        entry.get_position.return_value = 6
        with patch.dict("sys.modules", {"gi": MagicMock(), "gi.repository": repository}), \
                patch("city_picker.Thread") as thread, patch("city_picker.city_index",
                    return_value=[("fairfaxvaus", FAIRFAX)]):
            choose_city(window, selected, dev=True)
            tap("x")
            entry.set_text.assert_called_with("fairfax")
            entry.get_text.return_value = "fairfax"
            thread.call_args.kwargs["target"]()
            selected.assert_not_called()
            gtk.Label.assert_called_with(label="Fairfax, VA, US", xalign=0)
            tap(None)
            window.destroy.assert_called_once()
            selected.assert_called_once_with(FAIRFAX)
