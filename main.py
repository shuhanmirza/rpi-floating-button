"""A draggable Wayland overlay with tap feedback for testing on the Pi."""

from contextlib import suppress
import json
import math
import os
from pathlib import Path
import signal
import sys
from tempfile import NamedTemporaryFile


SIZE = 56
MARGIN = 16
DRAG_THRESHOLD = 8


def app_data_file():
    return Path(__file__).resolve().with_name("app-data.json")


def read_app_data(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("expected a JSON object")
    return data


def load_position(path):
    try:
        try:
            data = read_app_data(path)
        except FileNotFoundError:
            # Older builds saved bare coordinates beside the script.
            path = path.with_name("position.json")
            data = {"position": read_app_data(path)}
        if "position" not in data:
            return None
        position = data["position"]
        x, y = position["x"], position["y"]
        if type(x) is not int or type(y) is not int:
            raise ValueError("expected integer coordinates")
        return x, y
    except FileNotFoundError:
        return None
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"Ignoring saved position at {path}: {error}", file=sys.stderr)
        return None


def update_app_data(path, **changes):
    """Merge top-level state fields and atomically replace the file."""
    temp = None
    try:
        try:
            data = read_app_data(path)
        except FileNotFoundError:
            data = {}
        data.update(changes)
        with NamedTemporaryFile(
            dir=path.parent, prefix=".app-data-", suffix=".tmp", mode="w", delete=False
        ) as temp:
            json.dump(data, temp, indent=2)
            temp.write("\n")
            temp.flush()
            os.fsync(temp.fileno())
        os.replace(temp.name, path)
    except (OSError, ValueError, TypeError) as error:
        if temp is not None:
            with suppress(OSError):
                os.unlink(temp.name)
        print(f"Could not save app data at {path}: {error}", file=sys.stderr)


def save_position(path, position):
    x, y = position
    update_app_data(path, position={"x": x, "y": y})


class ButtonMotion:
    """Track the button's top-left corner in logical screen pixels."""

    def __init__(self, saved_position=None):
        self.position = (0, 0)
        self.origin = None
        self.dragging = False
        self.preferred = saved_position

    def resize(self, width, height):
        self.max_x = max(0, width - SIZE)
        self.max_y = max(0, height - SIZE)
        # Wayland may send several sizes before the first full allocation.
        target = self.preferred or (self.max_x - MARGIN, MARGIN)
        self.position = self.clamp(*target)

    def clamp(self, x, y):
        return (max(0, min(round(x), self.max_x)),
                max(0, min(round(y), self.max_y)))

    def begin(self):
        self.origin = self.position
        self.dragging = False

    def update(self, dx, dy):
        if self.origin is None:
            return
        # Once a drag starts, returning to the origin must not count as a tap.
        if not self.dragging and math.hypot(dx, dy) < DRAG_THRESHOLD:
            return
        self.dragging = True
        x, y = self.origin
        self.position = self.clamp(x + dx, y + dy)
        self.preferred = self.position

    def end(self, dx, dy):
        """Apply the final offset and report whether this was a tap."""
        self.update(dx, dy)
        tapped = self.origin is not None and not self.dragging
        self.cancel()
        return tapped

    def cancel(self):
        self.origin = None
        self.dragging = False


def select_display():
    # SSH logins usually lack WAYLAND_DISPLAY. Use only this user's session.
    os.environ["GDK_BACKEND"] = "wayland"
    if os.environ.get("WAYLAND_DISPLAY"):
        return
    runtime = os.environ.setdefault("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
    sockets = [p.name for p in Path(runtime).glob("wayland-*") if p.is_socket()]
    if not sockets:
        raise SystemExit(
            f"No Wayland socket in {runtime}. Start the desktop and run as "
            "the desktop user without sudo."
        )
    if len(sockets) > 1:
        raise SystemExit(f"Set WAYLAND_DISPLAY to one of: {', '.join(sorted(sockets))}")
    os.environ["WAYLAND_DISPLAY"] = sockets[0]


def main():
    # GTK chooses its display at import time.
    select_display()
    import cairo
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    gi.require_version("GtkLayerShell", "0.1")
    from gi.repository import Gdk, GLib, Gtk, GtkLayerShell

    if Gdk.Display.get_default() is None:
        raise SystemExit(f"Cannot open Wayland display {os.environ['WAYLAND_DISPLAY']}.")
    if not GtkLayerShell.is_supported():
        raise SystemExit("This display does not support Wayland layer shell.")

    window = Gtk.Window()
    window.set_title("Floating button")
    window.set_decorated(False)
    window.set_app_paintable(True)
    window.set_visual(window.get_screen().get_rgba_visual())

    GtkLayerShell.init_for_window(window)
    GtkLayerShell.set_layer(window, GtkLayerShell.Layer.OVERLAY)
    GtkLayerShell.set_keyboard_mode(window, GtkLayerShell.KeyboardMode.NONE)
    GtkLayerShell.set_exclusive_zone(window, -1)
    # Keep a fixed coordinate system during a drag. Only the button accepts input.
    for edge in (GtkLayerShell.Edge.TOP, GtkLayerShell.Edge.BOTTOM,
                 GtkLayerShell.Edge.LEFT, GtkLayerShell.Edge.RIGHT):
        GtkLayerShell.set_anchor(window, edge, True)

    # Use the same circle for painting and hit testing, leaving corners free.
    radius = SIZE / 2
    mask = cairo.ImageSurface(cairo.FORMAT_A8, SIZE, SIZE)
    brush = cairo.Context(mask)
    brush.arc(radius, radius, radius, 0, math.tau)
    brush.fill()
    circle = Gdk.cairo_region_create_from_surface(mask)
    state_path = app_data_file()
    motion = ButtonMotion(load_position(state_path))
    window.input_shape_combine_region(cairo.Region())

    def place_button(previous):
        region = circle.copy()
        region.translate(*motion.position)
        window.input_shape_combine_region(region)
        # Repaint only the old and new locations on the transparent surface.
        window.queue_draw_area(*previous, SIZE, SIZE)
        window.queue_draw_area(*motion.position, SIZE, SIZE)

    def resized(widget, allocation):
        previous = motion.position
        motion.resize(allocation.width, allocation.height)
        place_button(previous)

    taps = 0

    def draw(widget, cr):
        cr.set_operator(cairo.OPERATOR_CLEAR)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        cr.translate(*motion.position)
        if taps % 2:
            cr.set_source_rgb(0.0, 0.48, 0.35)
        else:
            cr.set_source_rgb(0.76, 0.06, 0.28)
        cr.mask_surface(mask, 0, 0)
        cr.set_source_rgb(1, 1, 1)
        cr.arc(radius, radius, radius - 1, 0, math.tau)
        cr.set_line_width(2)
        cr.stroke()
        for offset in (-10, 0, 10):
            cr.arc(radius + offset, radius, 3, 0, math.tau)
            cr.fill()
        return True

    def drag_update(gesture, dx, dy):
        previous = motion.position
        motion.update(dx, dy)
        if previous != motion.position:
            place_button(previous)

    def drag_end(gesture, dx, dy):
        nonlocal taps
        previous = motion.position
        origin = motion.origin
        if motion.end(dx, dy):
            taps += 1
            window.queue_draw_area(*motion.position, SIZE, SIZE)
            print(f"Tap {taps}", flush=True)
        elif origin is not None:
            if previous != motion.position:
                place_button(previous)
            if origin != motion.position:
                save_position(state_path, motion.position)

    touch = Gtk.GestureDrag.new(window)
    touch.connect("drag-begin", lambda gesture, x, y: motion.begin())
    touch.connect("drag-update", drag_update)
    touch.connect("drag-end", drag_end)
    touch.connect("cancel", lambda gesture, sequence: motion.cancel())
    window.connect_after("size-allocate", resized)
    window.connect("draw", draw)
    window.connect("destroy", Gtk.main_quit)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGINT, Gtk.main_quit)
    window.show_all()
    print(f"Testing on {os.environ['WAYLAND_DISPLAY']}. Press Ctrl+C to stop.", flush=True)
    Gtk.main()


if __name__ == "__main__":
    main()
