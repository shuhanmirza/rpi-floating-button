"""Touch-friendly action list. GTK is imported only when building the UI."""

HEADER_HEIGHT = 64
ROW_HEIGHT = 60
MENU_WIDTH = 340


def parse_actions(items):
    if not isinstance(items, list):
        raise ValueError("actions must be a list")
    names = []
    for index, item in enumerate(items):
        name = item.get("name") if isinstance(item, dict) else None
        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"actions[{index}].name must be a nonempty string")
        names.append(name.strip())
    return tuple(names)


def menu_size(width, height, count):
    """Fit short lists to their contents and leave room around long lists."""
    content_height = HEADER_HEIGHT + ROW_HEIGHT * max(1, count) + 12
    return min(MENU_WIDTH, max(1, width - 32)), min(content_height, max(1, height * 3 // 4))


MENU_CSS = b"""
#quick-actions {
    background: #191d24;
    border: 1px solid #424a56;
    border-radius: 18px;
    color: #f7f9fc;
}
#quick-actions .heading { font-size: 21px; font-weight: bold; }
#quick-actions scrolledwindow, #quick-actions viewport {
    background: transparent;
    border: none;
}
#quick-actions button {
    background: #272e39;
    color: #f7f9fc;
    border: none;
    border-radius: 10px;
    box-shadow: none;
    text-shadow: none;
    padding: 0 16px;
    font-size: 18px;
}
#quick-actions button:hover { background: #354050; }
#quick-actions button:active { background: #435d79; }
#quick-actions #dismiss { padding: 0; font-size: 28px; border-radius: 24px; }
#quick-actions scrollbar.vertical { background: transparent; }
/* Keep the arrow buttons square without the action rows' side padding. */
#quick-actions scrollbar.vertical button {
    padding: 0;
    margin: 0;
    min-width: 36px;
    min-height: 36px;
    border-radius: 8px;
}
#quick-actions scrollbar.vertical slider {
    background: #8996a8;
    min-width: 5px;
    min-height: 24px;
    border-radius: 4px;
}
"""


def build_menu(window, actions):
    from gi.repository import Gtk, Pango

    window.set_name("quick-actions")
    window.set_resizable(False)
    provider = Gtk.CssProvider()
    provider.load_from_data(MENU_CSS)
    Gtk.StyleContext.add_provider_for_screen(
        window.get_screen(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
    )

    panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    panel.set_margin_start(12)
    panel.set_margin_end(12)
    panel.set_margin_bottom(10)
    window.add(panel)

    # Keep the entire header outside the scrolling viewport.
    header = Gtk.Box()
    header.set_size_request(-1, HEADER_HEIGHT)
    title = Gtk.Label(label="Quick Actions", xalign=0)
    title.get_style_context().add_class("heading")
    title.set_margin_start(6)
    title.set_ellipsize(Pango.EllipsizeMode.END)
    header.pack_start(title, True, True, 0)
    close = Gtk.Button(label="×")
    close.set_name("dismiss")
    close.set_size_request(48, 48)
    close.set_valign(Gtk.Align.CENTER)
    close.get_accessible().set_name("Close quick actions")
    close.connect("clicked", lambda button: window.hide())
    header.pack_end(close, False, False, 0)
    panel.pack_start(header, False, False, 0)

    scroll = Gtk.ScrolledWindow()
    scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    scroll.set_kinetic_scrolling(True)
    scroll.set_capture_button_press(True)
    scroll.set_overlay_scrolling(False)
    panel.pack_start(scroll, True, True, 0)
    rows = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    scroll.add(rows)

    def select(button, name):
        print(f"Selected: {name}", flush=True)
        window.hide()

    for name in actions:
        row = Gtk.Button()
        row.set_size_request(-1, ROW_HEIGHT - 6)
        label = Gtk.Label(label=name, xalign=0)
        label.set_ellipsize(Pango.EllipsizeMode.END)
        row.add(label)
        row.connect("clicked", select, name)
        rows.pack_start(row, False, False, 0)

    if not actions:
        rows.add(Gtk.Label(label="No actions configured"))
