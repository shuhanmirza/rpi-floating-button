"""Hardware backlight control for the Quick Actions menu."""

import subprocess
import sys
from threading import Thread

MINIMUM = 5
PRESETS = {"night": 15, "evening": 40, "day": 100}


def parse_presets(values, key):
    if not isinstance(values, dict) or values.keys() - PRESETS.keys():
        raise ValueError(f"{key} must be a mapping with night, evening or day")
    for name, value in values.items():
        if type(value) is not int or not MINIMUM <= value <= 100:
            raise ValueError(f"{key}.{name} must be an integer from {MINIMUM} to 100")
    return tuple(values.get(name, default) for name, default in PRESETS.items())


class Backlight:
    """Use the first backlight reported by brightnessctl and stick to it until reopened."""

    def change(self, percent=None):
        command = ["brightnessctl", "-m", "-c", "backlight"]
        if percent is None:
            command.append("info")
        else:
            if type(percent) is not int or not MINIMUM <= percent <= 100:
                raise ValueError("Invalid brightness percentage")
            # On coarse backlights a small percentage can round down to zero.
            target = f"{percent}%" if percent * self.maximum >= 50 else "1"
            command.extend(["-d", self.device, "set", target])

        result = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True,
                                text=True, errors="replace", check=True, timeout=2)
        # Example: 10-0045,backlight,38,15%,255
        device, kind, raw, _, maximum = result.stdout.strip().rsplit(",", 4)
        current, limit = int(raw), int(maximum)
        if not device or kind != "backlight" or limit <= 0 or not 0 <= current <= limit:
            raise ValueError("Invalid backlight reading")
        self.device, self.maximum = device, limit
        return round(100 * current / limit)


class BrightnessPanel:
    """One reusable stack page. Keep at most one worker and one queued level."""

    def __init__(self, back, *, dev):
        from gi.repository import GLib, Gtk

        self.glib = GLib
        self.dev = dev
        self.hardware = Backlight()
        self.busy = False
        self.pending = None
        self.current = None
        self.page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.page.set_valign(Gtk.Align.CENTER)
        self.status = Gtk.Label()
        self.status.set_justify(Gtk.Justification.CENTER)
        self.status.set_line_wrap(True)
        self.status.set_max_width_chars(26)
        self.status.get_style_context().add_class("level")
        self.page.pack_start(self.status, False, False, 0)

        self.slider = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, MINIMUM, 100, 1)
        self.slider.set_draw_value(False)
        self.slider.set_size_request(-1, 52)
        self.slider.get_accessible().set_name("Screen brightness in percent")
        self.handler = self.slider.connect("value-changed", self.slider_changed)
        self.page.pack_start(self.slider, False, False, 0)

        self.row = Gtk.Box(spacing=6, homogeneous=True)
        self.buttons = []
        for index, name in enumerate(PRESETS):
            button = Gtk.Button()
            button.set_size_request(-1, 62)
            button.get_style_context().add_class("preset")
            button.connect("clicked", self.select, index)
            self.row.pack_start(button, True, True, 0)
            self.buttons.append(button)
        self.page.pack_start(self.row, False, False, 0)
        cancel = Gtk.Button(label="Back")
        cancel.set_size_request(-1, 48)
        cancel.connect("clicked", back)
        self.page.pack_start(cancel, False, False, 0)

    def open(self, presets):
        self.presets = presets
        for button, name, value in zip(self.buttons, PRESETS, presets):
            button.set_label(f"{name.title()}\n{value}%")
        # A quick close and reopen must not race the last requested change.
        if self.busy or self.pending is not None:
            return
        if self.dev:
            self.finish(self.current if self.current is not None else 100)
        else:
            self.status.set_text("Reading…")
            self.slider.set_sensitive(False)
            self.row.set_sensitive(False)
            self.start(None)

    def show_level(self, value):
        self.status.set_text(f"{value}%")
        with self.slider.handler_block(self.handler):
            self.slider.set_value(value)
        for button, preset in zip(self.buttons, self.presets):
            style = button.get_style_context()
            if value == preset:
                style.add_class("selected")
            else:
                style.remove_class("selected")

    def select(self, button, index):
        self.request(self.presets[index])

    def slider_changed(self, slider):
        self.request(round(slider.get_value()))

    def request(self, value):
        if self.dev:
            self.finish(value)
            return
        self.show_level(value)
        if self.pending is None:
            self.glib.timeout_add(90, self.flush)
        self.pending = value

    def flush(self):
        if self.busy:
            return True
        value, self.pending = self.pending, None
        self.start(value)
        return False

    def start(self, value):
        self.busy = True

        def worker():
            try:
                level = self.hardware.change(value)
            except (OSError, ValueError, subprocess.SubprocessError) as error:
                print(f"Brightness: {error} {getattr(error, 'stderr', '') or ''}", file=sys.stderr)
                if isinstance(error, FileNotFoundError):
                    message = "Install brightnessctl"
                elif value is None:
                    message = "Cannot read backlight"
                else:
                    message = "Cannot set brightness.\nCheck permissions."
                self.glib.idle_add(self.finish, None, message)
            else:
                self.glib.idle_add(self.finish, level)

        Thread(target=worker, daemon=True).start()

    def finish(self, level, error=None):
        self.busy = False
        if level is not None:
            self.current = level
        if self.pending is not None:
            return False  # The slider already shows a newer target.
        if self.current is not None:
            self.show_level(self.current)
        if error:
            self.status.set_text(error)
        enabled = level is not None
        self.slider.set_sensitive(enabled)
        self.row.set_sensitive(enabled)
        return False
