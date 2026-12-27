from contextlib import redirect_stdout
from io import StringIO
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

from action_menu import HEADER_HEIGHT, ROW_HEIGHT, build_menu, menu_size


class MenuTests(unittest.TestCase):
    def test_long_list_scrolls_on_pi_display(self):
        width, height = menu_size(800, 480, 8)
        self.assertEqual((width, height), (340, 360))
        self.assertLess(height, HEADER_HEIGHT + 8 * ROW_HEIGHT)

    def test_small_screen_and_short_list(self):
        self.assertEqual(menu_size(320, 240, 8), (288, 180))
        self.assertLess(menu_size(800, 480, 2)[1], 360)
        self.assertEqual(menu_size(800, 480, 0), menu_size(800, 480, 1))

    def test_fixed_header_and_preview_callbacks(self):
        # Exercise the event connections without requiring a Wayland display.
        gtk = MagicMock()
        panel, header, rows = MagicMock(), MagicMock(), MagicMock()
        gtk.Box.side_effect = [panel, header, rows]
        close, first, last = MagicMock(), MagicMock(), MagicMock()
        gtk.Button.side_effect = [close, first, last]
        window = MagicMock()
        repository = SimpleNamespace(Gtk=gtk, Pango=MagicMock())
        with patch.dict("sys.modules", {"gi": MagicMock(), "gi.repository": repository}):
            build_menu(window, ("Open Terminal", "Shut Down"))

        scroll = gtk.ScrolledWindow.return_value
        header.pack_end.assert_called_once_with(close, False, False, 0)
        panel.pack_start.assert_any_call(header, False, False, 0)
        scroll.add.assert_called_once_with(rows)
        scroll.set_kinetic_scrolling.assert_called_once_with(True)
        scroll.set_capture_button_press.assert_called_once_with(True)

        for button, output in [(close, ""), (first, "Selected: Open Terminal\n"),
                               (last, "Selected: Shut Down\n")]:
            window.hide.reset_mock()
            signal, callback, *args = button.connect.call_args.args
            self.assertEqual(signal, "clicked")
            with redirect_stdout(StringIO()) as log:
                callback(button, *args)
            self.assertEqual(log.getvalue(), output)
            window.hide.assert_called_once_with()
