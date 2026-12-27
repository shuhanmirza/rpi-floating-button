from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

from action_runner import Action
from action_menu import FOOTER_HEIGHT, HEADER_HEIGHT, ROW_HEIGHT, build_menu, menu_size


class MenuTests(unittest.TestCase):
    def test_long_list_scrolls_on_pi_display(self):
        width, height = menu_size(800, 480, 8)
        self.assertEqual((width, height), (340, 384))
        self.assertLess(height, HEADER_HEIGHT + 8 * ROW_HEIGHT)

    def test_small_screen_and_short_list(self):
        self.assertEqual(menu_size(320, 240, 8), (288, 192))
        self.assertLess(menu_size(800, 480, 2)[1], 360)
        self.assertEqual(menu_size(800, 480, 0), menu_size(800, 480, 1))

    def test_four_actions_and_footer_fit_pi_display(self):
        _, height = menu_size(800, 480, 4)
        self.assertGreaterEqual(height, HEADER_HEIGHT + 4 * ROW_HEIGHT + FOOTER_HEIGHT)
        self.assertLess(height, 480)

    def test_configuration_opens_over_quick_actions(self):
        gtk, window, launch = MagicMock(), MagicMock(), MagicMock()
        action = Action("Configure Dash", builtin="configure_dash")
        repository = SimpleNamespace(Gtk=gtk, Pango=MagicMock(), GLib=MagicMock())
        with patch.dict("sys.modules", {"gi": MagicMock(), "gi.repository": repository}):
            build_menu(window, (action,), launch)
        button = gtk.Button.return_value
        _, click, selected = button.connect.call_args.args
        click(button, selected)
        window.hide.assert_not_called()
        launch.assert_called_once_with(action)

    def test_fixed_header_and_confirmation_callbacks(self):
        # Exercise the event connections without requiring a Wayland display.
        gtk = MagicMock()
        panel, header, rows = MagicMock(), MagicMock(), MagicMock()
        gtk.Box.side_effect = [panel, header, rows, MagicMock(), MagicMock()]
        close, first, last = MagicMock(), MagicMock(), MagicMock()
        cancel, confirm = MagicMock(), MagicMock()
        gtk.Button.side_effect = [close, cancel, confirm, first, last]
        actions = (Action("Preview only"), Action("Refresh Pi", "scripts/refresh.sh", True))
        launch = MagicMock()
        window = MagicMock()
        repository = SimpleNamespace(Gtk=gtk, Pango=MagicMock(), GLib=MagicMock())
        with patch.dict("sys.modules", {"gi": MagicMock(), "gi.repository": repository}):
            build_menu(window, actions, launch)

        scroll = gtk.ScrolledWindow.return_value
        header.pack_end.assert_called_once_with(close, False, False, 0)
        panel.pack_start.assert_any_call(header, False, False, 0)
        panel.pack_end.assert_called_once_with(gtk.Grid.return_value, False, False, 0)
        self.assertEqual(gtk.Grid.return_value.attach.call_count, 4)
        scroll.add.assert_called_once_with(rows)
        scroll.set_kinetic_scrolling.assert_called_once_with(True)
        scroll.set_capture_button_press.assert_called_once_with(True)

        def click(button):
            signal, callback, *args = button.connect.call_args.args
            self.assertEqual(signal, "clicked")
            callback(button, *args)

        window.hide.side_effect = lambda: window.connect.call_args.args[1](window)
        page = gtk.Stack.return_value.set_visible_child_name
        click(last)
        page.assert_called_with("confirm")
        window.hide.assert_not_called()
        click(cancel)
        page.assert_called_with("list")
        click(confirm)
        click(last)
        click(close)
        click(confirm)
        launch.assert_not_called()

        click(last)
        click(confirm)
        click(confirm)
        launch.assert_called_once_with(actions[1])
        launch.reset_mock()
        click(first)
        launch.assert_called_once_with(actions[0])
