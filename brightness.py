"""Hardware backlight control for the Quick Actions menu."""

from dataclasses import asdict
import subprocess
import sys
from threading import Thread

from sunlight import phase, saved_settings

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

    def __init__(self, back, *, dev, pick_city=None, save=None):
        from gi.repository import GLib, Gtk, Pango

        self.glib = GLib
        self.dev = dev
        self.hardware = Backlight()
        self.busy = False
        self.pending = None
        self.current = None
        self.pick_city = pick_city
        self.save = save
        self.city = None
        self.enabled = False
        self.period = None
        self.hold = False
        self.timer = self.fade = None
        self.page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.page.set_valign(Gtk.Align.CENTER)
        controls = Gtk.Box(spacing=6)
        self.auto = Gtk.ToggleButton(label="Auto off")
        self.auto.get_style_context().add_class("auto")
        self.auto.set_size_request(108, 48)
        self.toggle_handler = self.auto.connect("toggled", self.toggle)
        controls.pack_start(self.auto, False, False, 0)
        city_button = Gtk.Button(label="Choose city")
        city_button.get_style_context().add_class("city")
        self.city_label = city_button.get_child()
        self.city_label.set_ellipsize(Pango.EllipsizeMode.END)
        city_button.connect("clicked", lambda _: self.pick_city(self.set_city))
        controls.pack_start(city_button, True, True, 0)
        self.page.pack_start(controls, False, False, 0)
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

    def restore(self, settings, presets):
        self.presets = presets
        city, enabled = saved_settings(settings)
        if city:
            self.configure(city, enabled, persist=False)

    def toggle(self, button):
        if self.city is None:
            # Only enable after an explicit selection. Cancel leaves Auto off.
            with button.handler_block(self.toggle_handler):
                button.set_active(False)
            self.pick_city(lambda city: self.configure(city, True))
        else:
            self.configure(self.city, button.get_active())

    def set_city(self, city):
        self.configure(city, self.enabled)

    def configure(self, city, enabled, *, persist=True):
        self.stop_fade()
        if self.timer is not None:
            self.glib.source_remove(self.timer)
            self.timer = None
        self.city, self.enabled = city, enabled
        self.period = None
        self.hold = False
        self.city_label.set_text(city.name)
        with self.auto.handler_block(self.toggle_handler):
            self.auto.set_active(enabled)
        self.auto.set_label("Auto on" if enabled else "Auto off")
        if persist and not self.dev and self.save:
            if not self.save({"city": asdict(city), "auto": enabled}):
                self.city_label.set_text("Unsaved · " + city.name)
        if enabled:
            self.timer = self.glib.timeout_add_seconds(60, self.tick)
            self.tick()
        elif self.current is not None and self.pending is None:
            self.show_level(self.current)

    def tick(self):
        """Check even with the menu closed. A manual level lasts for this phase."""
        if not self.enabled:
            return False
        if self.busy or self.pending is not None:
            return True
        if self.current is None and not self.dev:
            self.start(None)  # Discover the display before the first automatic write.
            return True
        now = phase(self.city)
        if now == self.period:
            return True
        initial = self.period is None
        self.period = now
        self.hold = False
        self.auto.set_label("Auto on")
        night, evening, day = self.presets
        target = {"night": night, "dawn": evening, "day": day, "evening": evening}[now]
        self.stop_fade()
        if target == self.current:
            self.show_level(target)
        elif self.dev:
            self.finish(target)
        elif initial:
            self.start(target)
        else:
            self.transition(target)
        return True

    def transition(self, target):
        """Fade over ten seconds. A busy driver can delay, but never queue, steps."""
        origin = self.current
        step = 0

        def advance():
            nonlocal step
            if self.busy:
                return True
            step += 1
            level = max(MINIMUM, round(origin + (target - origin) * step / 20))
            if level != self.current:
                self.start(level)
            if step == 20:
                self.fade = None
                return False
            return True

        self.fade = self.glib.timeout_add(500, advance)

    def stop_fade(self):
        if self.fade is not None:
            self.glib.source_remove(self.fade)
            self.fade = None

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
            self.start(None)

    def show_level(self, value):
        prefix = f"{self.period.title()} · " if self.period and not self.hold else ""
        self.status.set_text(f"{prefix}{value}%")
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
        if self.enabled:
            self.stop_fade()
            self.period = phase(self.city)
            self.hold = True
            self.auto.set_label("Auto hold")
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
        if value is None:
            self.status.set_text("Reading…")
            self.slider.set_sensitive(False)
            self.row.set_sensitive(False)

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
            self.stop_fade()
            self.current = None
            self.period = None
            self.status.set_text(error)
        enabled = level is not None
        self.slider.set_sensitive(enabled)
        self.row.set_sensitive(enabled)
        if enabled and self.enabled and self.period is None:
            self.tick()
        return False
