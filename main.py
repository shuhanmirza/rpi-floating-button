"""Step 1: check overlay placement and touch delivery on the Pi."""

import math
import os
from pathlib import Path
import signal


SIZE = 56
MARGIN = 16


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
    window.set_resizable(False)
    window.set_size_request(SIZE, SIZE)
    window.set_app_paintable(True)
    window.set_visual(window.get_screen().get_rgba_visual())

    GtkLayerShell.init_for_window(window)
    GtkLayerShell.set_layer(window, GtkLayerShell.Layer.OVERLAY)
    GtkLayerShell.set_keyboard_mode(window, GtkLayerShell.KeyboardMode.NONE)
    GtkLayerShell.set_exclusive_zone(window, -1)
    for edge in (GtkLayerShell.Edge.TOP, GtkLayerShell.Edge.RIGHT):
        GtkLayerShell.set_anchor(window, edge, True)
        GtkLayerShell.set_margin(window, edge, MARGIN)

    # Use the same circle for painting and hit testing, leaving corners free.
    radius = SIZE / 2
    mask = cairo.ImageSurface(cairo.FORMAT_A8, SIZE, SIZE)
    brush = cairo.Context(mask)
    brush.arc(radius, radius, radius, 0, math.tau)
    brush.fill()
    window.input_shape_combine_region(Gdk.cairo_region_create_from_surface(mask))

    taps = 0

    def draw(widget, cr):
        cr.set_operator(cairo.OPERATOR_CLEAR)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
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

    def tapped(gesture, count, x, y):
        nonlocal taps
        taps += 1
        window.queue_draw()
        print(f"Tap {taps}", flush=True)

    touch = Gtk.GestureMultiPress.new(window)
    touch.connect("released", tapped)
    window.connect("draw", draw)
    window.connect("destroy", Gtk.main_quit)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGINT, Gtk.main_quit)
    window.show_all()
    print(f"Testing on {os.environ['WAYLAND_DISPLAY']}. Press Ctrl+C to stop.", flush=True)
    Gtk.main()


if __name__ == "__main__":
    main()
