"""Full-screen, touch-only search of the bundled city list."""

from itertools import islice
import sys
from threading import Thread

from sunlight import city_index, search
from touch_keyboard import keyboard, touch_key


def choose_city(window, selected, dev):
    from gi.repository import GLib, Gtk, GtkLayerShell, Pango

    window.set_name("city-picker")
    window.set_border_width(10)
    for edge in (GtkLayerShell.Edge.TOP, GtkLayerShell.Edge.BOTTOM,
                 GtkLayerShell.Edge.LEFT, GtkLayerShell.Edge.RIGHT):
        GtkLayerShell.set_anchor(window, edge, True)

    panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    window.add(panel)
    header = Gtk.Box(spacing=6)
    panel.pack_start(header, False, False, 0)
    cancel = Gtk.Button(label="Cancel")
    cancel.connect("clicked", lambda _: window.destroy())
    header.add(cancel)
    entry = Gtk.Entry()
    entry.set_width_chars(8)
    entry.set_max_length(80)
    entry.set_placeholder_text("Preview · Search city" if dev else "Search city")
    header.pack_start(entry, True, True, 0)
    for key in ("Clear", "⌫"):
        button = Gtk.Button(label=key)
        button.set_can_focus(False)
        button.connect("clicked", lambda _, key=key: touch_key(entry, key))
        header.add(button)

    scroll = Gtk.ScrolledWindow()
    scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    scroll.set_kinetic_scrolling(True)
    scroll.set_capture_button_press(True)
    results = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    scroll.add(results)
    panel.pack_start(scroll, True, True, 0)
    panel.pack_end(keyboard(Gtk, entry, False), False, False, 0)
    results.add(Gtk.Label(label="Loading cities…"))
    index = None
    closed = False

    def pick(_, city):
        window.destroy()
        selected(city)

    def refresh(_):
        if index is None:
            return
        for widget in results.get_children():
            widget.destroy()
        query = entry.get_text().strip()
        matches = list(islice(search(index, query), 41))
        for city in matches[:40]:
            button = Gtk.Button()
            label = Gtk.Label(label=city.name, xalign=0)
            label.set_ellipsize(Pango.EllipsizeMode.END)
            button.add(label)
            button.connect("clicked", pick, city)
            results.add(button)
        if not index:
            results.add(Gtk.Label(label="City list unavailable. Check assets/cities.tsv.gz."))
        elif not query:
            results.add(Gtk.Label(label="Type a city name, then tap a match."))
        elif not matches:
            results.add(Gtk.Label(label="No match. Try a nearby city."))
        elif len(matches) > 40:
            results.add(Gtk.Label(label="Keep typing to narrow the list."))
        results.show_all()
        scroll.get_vadjustment().set_value(0)

    def dismiss(_):
        nonlocal closed
        closed = True

    def ready(cities):
        nonlocal index
        if not closed:
            index = cities
            refresh(entry)
        return False

    def load():
        try:
            cities = list(city_index())
        except (OSError, EOFError, ValueError) as error:
            print(f"Brightness: cannot load cities: {error}", file=sys.stderr)
            cities = []
        GLib.idle_add(ready, cities)

    entry.connect("changed", refresh)
    window.connect("destroy", dismiss)
    window.show_all()
    entry.grab_focus()
    Thread(target=load, daemon=True).start()
