"""A draggable Wayland button and touch action menu for the Pi."""

import argparse
from contextlib import suppress
from dataclasses import dataclass
import json
import math
import os
from pathlib import Path
import re
import signal
import sys
from tempfile import NamedTemporaryFile

from action_menu import build_menu, menu_size
from action_runner import Action, launch_editor, parse_actions, run_action
from city_picker import choose_city


SIZE = 56
MARGIN = 16
DRAG_THRESHOLD = 8


@dataclass(frozen=True)
class ButtonConfig:
    size: int = SIZE
    logo: Path | None = None
    background: str = "#C21047"
    opacity: float = 1.0
    drag_threshold: int = DRAG_THRESHOLD
    x: int | None = None
    y: int = MARGIN
    remember: bool = True


@dataclass(frozen=True)
class AppConfig:
    button: ButtonConfig = ButtonConfig()
    actions: tuple[Action, ...] = ()


def load_config(path):
    """Read button and menu settings once at startup."""
    if not path.exists():
        print(f"No {path}. Using built-in button defaults.", file=sys.stderr)
        return AppConfig()

    try:
        import yaml
    except ImportError:
        raise SystemExit("Install PyYAML with sudo apt install python3-yaml") from None

    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as error:
        raise ValueError(f"invalid YAML: {error}") from error
    if data is None:
        return AppConfig()
    if not isinstance(data, dict) or not isinstance(data.get("button"), dict):
        raise ValueError("expected a button mapping")
    return AppConfig(parse_button(path, data["button"]), parse_actions(data.get("actions", []), path.parent))


def parse_button(path, button):
    defaults = ButtonConfig()
    position = button.get("position", {})
    if not isinstance(position, dict):
        raise ValueError("button.position must be a mapping")
    for section, fields, prefix in (
        (button, {"size", "logo", "background", "opacity", "drag_threshold", "position"}, "button"),
        (position, {"x", "y", "remember"}, "button.position"),
    ):
        for key in section:
            if key not in fields:
                raise ValueError(f"unknown setting {prefix}.{key}")

    size = button.get("size", defaults.size)
    threshold = button.get("drag_threshold", defaults.drag_threshold)
    opacity = button.get("opacity", defaults.opacity)
    color = button.get("background", defaults.background)
    logo = button.get("logo")
    x, y = position.get("x"), position.get("y", defaults.y)
    remember = position.get("remember", defaults.remember)
    if type(size) is not int or not 16 <= size <= 512:
        raise ValueError("button.size must be an integer from 16 to 512")
    if type(threshold) is not int or threshold < 1:
        raise ValueError("button.drag_threshold must be a positive integer")
    if type(opacity) not in (int, float) or not 0 < opacity <= 1:
        raise ValueError("button.opacity must be greater than 0 and at most 1")
    if not isinstance(color, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
        raise ValueError('button.background must be a quoted color like "#F8FAFC"')
    if logo is not None:
        if not isinstance(logo, str) or not logo.strip():
            raise ValueError("button.logo must be a path or null")
        logo = path.parent / Path(logo).expanduser()
    if (x is not None and type(x) is not int) or type(y) is not int:
        raise ValueError("button.position needs integer coordinates or null for x")
    if type(remember) is not bool:
        raise ValueError("button.position.remember must be true or false")
    return ButtonConfig(
        size=size, logo=logo, background=color, opacity=opacity,
        drag_threshold=threshold, x=x, y=y, remember=remember,
    )


def app_data_file():
    return Path(__file__).resolve().with_name("app-data.json")


def read_app_data(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("expected a JSON object")
    return data


def brightness_settings(path):
    try:
        return read_app_data(path).get("brightness", {})
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as error:
        print(f"Ignoring brightness settings at {path}: {error}", file=sys.stderr)
        return {}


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
        return True
    except (OSError, ValueError, TypeError) as error:
        if temp is not None:
            with suppress(OSError):
                os.unlink(temp.name)
        print(f"Could not save app data at {path}: {error}", file=sys.stderr)
        return False


def save_position(path, position):
    x, y = position
    update_app_data(path, position={"x": x, "y": y})


class ButtonMotion:
    """Track the button's top-left corner in logical screen pixels."""

    def __init__(self, saved_position=None, config=ButtonConfig()):
        self.config = config
        self.position = (0, 0)
        self.origin = None
        self.dragging = False
        self.preferred = saved_position if config.remember else None

    def resize(self, width, height):
        self.max_x = max(0, width - self.config.size)
        self.max_y = max(0, height - self.config.size)
        # Wayland may send several sizes before the first full allocation.
        x = self.max_x - MARGIN if self.config.x is None else self.config.x
        target = self.preferred or (x, self.config.y)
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
        if not self.dragging and math.hypot(dx, dy) < self.config.drag_threshold:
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


def render_button(config):
    """Cache the button so dragging never reloads or rescales the logo."""
    import cairo
    from gi.repository import Gdk, GdkPixbuf, GLib

    size = config.size
    radius = size / 2
    inset = 2  # Keep a thin rim around the logo for tap feedback.
    logo = None
    if config.logo is not None:
        side = size - 2 * inset
        try:
            logo = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(config.logo), side, side, True)
        except GLib.Error as error:
            print(f"Using dots instead of {config.logo}: {error}", file=sys.stderr)

    rgb = tuple(int(config.background[i:i + 2], 16) / 255 for i in (1, 3, 5))
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
    cr = cairo.Context(surface)
    cr.arc(radius, radius, radius, 0, math.tau)
    cr.set_source_rgb(*rgb)
    cr.fill()
    ink = 0.1 if sum(rgb) > 1.5 else 1.0
    cr.set_source_rgba(ink, ink, ink, 0.32)
    cr.arc(radius, radius, radius - 0.5, 0, math.tau)
    cr.set_line_width(1)
    cr.stroke()
    if logo is not None:
        # Keep opaque image corners inside the circular touch target.
        cr.arc(radius, radius, radius - inset, 0, math.tau)
        cr.clip()
        x = (size - logo.get_width()) // 2
        y = (size - logo.get_height()) // 2
        Gdk.cairo_set_source_pixbuf(cr, logo, x, y)
        cr.paint()
    else:
        cr.set_source_rgb(ink, ink, ink)
        for offset in (-0.18, 0, 0.18):
            cr.arc(radius + size * offset, radius, size * 0.055, 0, math.tau)
            cr.fill()
    return surface


def overlay_window(title):
    from gi.repository import Gtk, GtkLayerShell

    window = Gtk.Window()
    window.set_title(title)
    window.set_decorated(False)
    window.set_visual(window.get_screen().get_rgba_visual())
    GtkLayerShell.init_for_window(window)
    GtkLayerShell.set_layer(window, GtkLayerShell.Layer.OVERLAY)
    GtkLayerShell.set_keyboard_mode(window, GtkLayerShell.KeyboardMode.NONE)
    GtkLayerShell.set_exclusive_zone(window, -1)
    return window


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dev", action="store_true", help="Simulate actions, including brightness changes")
    args = parser.parse_args()
    config_path = Path(__file__).resolve().with_name("config.yaml")
    try:
        app = load_config(config_path)
    except (OSError, ValueError) as error:
        raise SystemExit(f"{config_path}: {error}") from None
    config = app.button
    size = config.size

    # GTK chooses its display at import time.
    select_display()
    import cairo
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    gi.require_version("GdkPixbuf", "2.0")
    gi.require_version("GtkLayerShell", "0.1")
    from gi.repository import Gdk, GLib, Gtk, GtkLayerShell

    if Gdk.Display.get_default() is None:
        raise SystemExit(f"Cannot open Wayland display {os.environ['WAYLAND_DISPLAY']}.")
    if not GtkLayerShell.is_supported():
        raise SystemExit("This display does not support Wayland layer shell.")

    window = overlay_window("Floating button")
    window.set_app_paintable(True)
    # Keep a fixed coordinate system during a drag. Only the button accepts input.
    for edge in (GtkLayerShell.Edge.TOP, GtkLayerShell.Edge.BOTTOM,
                 GtkLayerShell.Edge.LEFT, GtkLayerShell.Edge.RIGHT):
        GtkLayerShell.set_anchor(window, edge, True)

    # Derive hit testing before applying opacity, even for faint buttons.
    button = render_button(config)
    circle = Gdk.cairo_region_create_from_surface(button)
    state_path = app_data_file()
    saved = load_position(state_path) if config.remember else None
    motion = ButtonMotion(saved, config)
    window.input_shape_combine_region(cairo.Region())

    # With no anchors, labwc centers this separate, touch-only layer surface.
    menu = overlay_window("Quick Actions")

    def launch(action):
        if action.builtin == "configure_dash":
            launch_editor(menu, config_path.parent, dev=args.dev, schedule=GLib.timeout_add)
            return
        if action.builtin == "quit":
            if args.dev:
                print(f"[dev] {action.name} -> quit", flush=True)
            else:
                Gtk.main_quit()
            return
        run_action(action, config_path.parent, dev=args.dev, schedule=GLib.timeout_add)

    def pick_city(selected):
        picker = overlay_window("Choose a city")
        monitor = menu.get_display().get_monitor_at_window(menu.get_window())
        GtkLayerShell.set_monitor(picker, monitor)
        choose_city(picker, selected, args.dev)

    build_menu(menu, app.actions, launch, dev=args.dev, pick_city=pick_city,
               settings=brightness_settings(state_path),
               save=lambda data: update_app_data(state_path, brightness=data))

    def place_button(previous):
        if menu.get_visible():
            return
        region = circle.copy()
        region.translate(*motion.position)
        window.input_shape_combine_region(region)
        # Repaint only the old and new locations on the transparent surface.
        window.queue_draw_area(*previous, size, size)
        window.queue_draw_area(*motion.position, size, size)

    def resized(widget, allocation):
        previous = motion.position
        motion.resize(allocation.width, allocation.height)
        menu.set_size_request(*menu_size(allocation.width, allocation.height, len(app.actions)))
        place_button(previous)

    def open_menu():
        monitor = window.get_display().get_monitor_at_window(window.get_window())
        GtkLayerShell.set_monitor(menu, monitor)
        menu.show_all()
        window.input_shape_combine_region(cairo.Region())
        window.queue_draw_area(*motion.position, size, size)

    def draw(widget, cr):
        cr.set_operator(cairo.OPERATOR_CLEAR)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        if not menu.get_visible():
            cr.set_source_surface(button, *motion.position)
            cr.paint_with_alpha(config.opacity)
        return True

    def drag_update(gesture, dx, dy):
        previous = motion.position
        motion.update(dx, dy)
        if previous != motion.position:
            place_button(previous)

    def drag_end(gesture, dx, dy):
        previous = motion.position
        origin = motion.origin
        if motion.end(dx, dy):
            open_menu()
        elif origin is not None:
            if previous != motion.position:
                place_button(previous)
            if config.remember and origin != motion.position:
                save_position(state_path, motion.position)

    touch = Gtk.GestureDrag.new(window)
    touch.connect("drag-begin", lambda gesture, x, y: motion.begin())
    touch.connect("drag-update", drag_update)
    touch.connect("drag-end", drag_end)
    touch.connect("cancel", lambda gesture, sequence: motion.cancel())
    menu.connect("hide", lambda widget: place_button(motion.position))
    window.connect_after("size-allocate", resized)
    window.connect("draw", draw)
    window.connect("destroy", Gtk.main_quit)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGINT, Gtk.main_quit)
    window.show_all()
    mode = "Preview only" if args.dev else "Scripts enabled"
    print(f"{mode} on {os.environ['WAYLAND_DISPLAY']}. Press Ctrl+C to stop.", flush=True)
    Gtk.main()


if __name__ == "__main__":
    main()
