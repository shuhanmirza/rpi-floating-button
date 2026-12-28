"""Touch-friendly action list. GTK is imported only when building the UI."""

from brightness import BrightnessPanel
from wifi_status import watch_menu

HEADER_HEIGHT = 64
ROW_HEIGHT = 60
FOOTER_HEIGHT = 60
MENU_WIDTH = 340


def menu_size(width, height, count):
    """Fit short lists to their contents and leave room around long lists."""
    content_height = HEADER_HEIGHT + ROW_HEIGHT * max(1, count) + FOOTER_HEIGHT + 12
    return min(MENU_WIDTH, max(1, width - 32)), min(content_height, max(1, height * 4 // 5))


MENU_CSS = b"""
#quick-actions {
    background: #191d24;
    border: 1px solid #424a56;
    border-radius: 18px;
    color: #f7f9fc;
}
#quick-actions .heading { font-size: 21px; font-weight: bold; }
#quick-actions #wifi-status {
    border-top: 1px solid #424a56;
    padding: 8px 6px 0;
    font-size: 15px;
}
#quick-actions #wifi-status .key { color: #aebccc; }
#quick-actions #wifi-status .value { color: #f7f9fc; font-weight: bold; }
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
#quick-actions #confirm { background: #a93243; }
#quick-actions #confirm:active { background: #812536; }
#quick-actions .question { font-size: 18px; }
#quick-actions #dismiss { padding: 0; font-size: 28px; border-radius: 24px; }
#quick-actions .level { font-size: 21px; font-weight: bold; }
#quick-actions button.preset { padding: 0; font-size: 16px; }
#quick-actions button.preset.selected { background: #305273; color: #ffffff; }
#quick-actions button.auto, #quick-actions button.city { padding: 0 8px; font-size: 16px; }
#quick-actions button.auto:checked { background: #236457; color: #ffffff; }
#quick-actions button.city { color: #afd8ff; }
#city-picker, #city-picker viewport { background: #191d24; color: #f7f9fc; font-size: 18px; }
#city-picker button, #city-picker entry {
    background: #293240;
    color: #f7f9fc;
    border: none;
    border-radius: 9px;
    box-shadow: none;
    text-shadow: none;
    min-height: 46px;
    min-width: 0;
    padding: 0 10px;
}
#city-picker entry { background: #10141b; }
#city-picker button.key { padding: 0; font-size: 20px; }
#city-picker button:active { background: #4576a2; }
#quick-actions scale trough, #quick-actions scale highlight {
    min-height: 8px;
    border: none;
    border-radius: 4px;
    background: #424a56;
}
#quick-actions scale highlight { background: #80bdfa; }
#quick-actions scale slider {
    min-width: 30px;
    min-height: 30px;
    margin: -11px;
    background: #f7f9fc;
    border: none;
    border-radius: 50%;
}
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


def build_menu(window, actions, launch, *, dev=False, pick_city=None, settings=None, save=None):
    from gi.repository import GLib, Gtk, Pango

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
    title = Gtk.Label(label="Preview" if dev else "Quick Actions", xalign=0)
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

    pages = Gtk.Stack()
    pages.set_homogeneous(False)
    panel.pack_start(pages, True, True, 0)
    scroll = Gtk.ScrolledWindow()
    scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    scroll.set_kinetic_scrolling(True)
    scroll.set_capture_button_press(True)
    scroll.set_overlay_scrolling(False)
    pages.add_named(scroll, "list")
    rows = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    scroll.add(rows)

    # Keep connection details visible while the list scrolls.
    footer = Gtk.Grid(column_spacing=12, row_spacing=3)
    footer.set_name("wifi-status")
    footer.set_size_request(-1, FOOTER_HEIGHT)
    panel.pack_end(footer, False, False, 0)

    def status_line(index, caption):
        key = Gtk.Label(label=caption, xalign=0)
        key.get_style_context().add_class("key")
        value = Gtk.Label(xalign=1)
        value.get_style_context().add_class("value")
        value.set_hexpand(True)
        value.set_single_line_mode(True)
        value.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        footer.attach(key, 0, index, 1, 1)
        footer.attach(value, 1, index, 1, 1)
        return value

    network = status_line(0, "Wi-Fi")
    ip = status_line(1, "IP address")
    watch_menu(window, network, ip, GLib.idle_add)

    # Keep confirmation on the same layer so fullscreen OpenDash cannot cover it.
    prompt = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
    prompt.set_valign(Gtk.Align.CENTER)
    question = Gtk.Label()
    question.set_ellipsize(Pango.EllipsizeMode.END)
    question.get_style_context().add_class("question")
    prompt.pack_start(question, False, False, 0)
    choices = Gtk.Box(spacing=8, homogeneous=True)
    cancel = Gtk.Button(label="Cancel")
    confirm = Gtk.Button(label="Preview" if dev else "Confirm")
    confirm.set_name("confirm")
    for choice in (cancel, confirm):
        choice.set_size_request(-1, 48)
        choices.pack_start(choice, True, True, 0)
    prompt.pack_start(choices, False, False, 0)
    pages.add_named(prompt, "confirm")
    pending = None

    def reset(widget):
        nonlocal pending
        pending = None
        footer.show()
        title.set_text("Preview" if dev else "Quick Actions")
        pages.set_visible_child_name("list")

    first = next((action for action in actions if action.builtin == "brightness"), None)
    if first:
        brightness = BrightnessPanel(reset, dev=dev, pick_city=pick_city, save=save)
        pages.add_named(brightness.page, "brightness")
        brightness.restore(settings, first.presets)

    def activate(action):
        nonlocal pending
        if action.builtin == "brightness":
            pending = None
            footer.hide()
            title.set_text("Brightness preview" if dev else "Brightness")
            pages.set_visible_child_name("brightness")
            brightness.open(action.presets)
            return
        if action.builtin == "configure_dash":
            reset(window)
        else:
            window.hide()
        launch(action)

    def accept(button):
        if pending is not None:
            activate(pending)

    cancel.connect("clicked", reset)
    confirm.connect("clicked", accept)
    window.connect("hide", reset)

    def select(button, action):
        nonlocal pending
        if action.confirm:
            pending = action
            question.set_text(f"{action.name}?")
            pages.set_visible_child_name("confirm")
            return
        activate(action)

    for action in actions:
        row = Gtk.Button()
        row.set_size_request(-1, ROW_HEIGHT - 6)
        label = Gtk.Label(label=action.name, xalign=0)
        label.set_ellipsize(Pango.EllipsizeMode.END)
        row.add(label)
        row.connect("clicked", select, action)
        rows.pack_start(row, False, False, 0)

    if not actions:
        rows.add(Gtk.Label(label="No actions configured"))
