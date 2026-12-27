"""Standalone touchscreen editor for the current user's OpenDash settings."""

import argparse
import os
from pathlib import Path
import subprocess
import time

from action_runner import desktop_environment, script_path
from dash_config import DashConfig, config_path
from dash_settings import describe
from main import overlay_window, select_display


ROOT = Path(__file__).resolve().parent
CSS = b"""
#dash-editor { background: #191d24; color: #f7f9fc; font-size: 18px; }
#dash-editor viewport, #dash-editor scrolledwindow { background: transparent; border: none; }
#dash-editor .title { font-size: 23px; font-weight: bold; }
#dash-editor .group { color: #a9bdd3; font-weight: bold; margin-top: 6px; }
#dash-editor button, #dash-editor entry {
    min-height: 46px; min-width: 0; padding: 0 9px; border: none;
    border-radius: 10px; background: #293240; color: #f7f9fc;
    text-shadow: none; box-shadow: none; font-size: 18px;
}
#dash-editor button:hover { background: #374557; }
#dash-editor .value { color: #a1d6ff; font-weight: bold; }
#dash-editor .changed { color: #ffcf82; font-weight: bold; }
#dash-editor .primary { background: #216397; }
#dash-editor .info { min-width: 46px; padding: 0; border-radius: 23px; color: #a1d6ff;
                     font-family: "Liberation Serif", serif; font-style: italic;
                     font-size: 22px; font-weight: bold; }
#dash-editor .key { padding: 0; font-size: 20px; }
#dash-editor entry { background: #10141b; font-size: 21px; }
#dash-editor button:active { background: #4576a2; }
#dash-editor scrollbar.vertical slider { min-width: 8px; min-height: 32px; background: #8996a8; }
#dash-editor scrollbar.vertical button { min-width: 36px; min-height: 36px; padding: 0; }
"""


def save_and_restart(config, dev):
    if dev or not config.changes:
        return None
    script = script_path(ROOT, "scripts/restart-opendash.sh")
    binary = Path.home() / "dash/bin/dash"
    if not binary.is_file() or not os.access(binary, os.X_OK):
        raise OSError(f"Cannot run {binary}. No changes saved.")
    if not config.save():
        return None
    return subprocess.Popen(
        ["/bin/bash", str(script)], cwd=ROOT, env=desktop_environment(),
        stdin=subprocess.DEVNULL, start_new_session=True,
    )


def touch_key(entry, key):
    text = entry.get_text()
    cursor = entry.get_position()
    a, b = entry.get_selection_bounds() or (cursor, cursor)
    if key in ("←", "→"):
        entry.set_position(max(0, a - 1) if key == "←" else min(len(text), b + 1))
        return
    if key == "Clear":
        entry.set_text("")
        return
    if key == "⌫":
        if a == b:
            a = max(0, a - 1)
        key = ""
    if key == "Space":
        key = " "
    entry.set_text(text[:a] + key + text[b:])
    entry.set_position(a + len(key))


def keyboard(entry, numeric):
    rows = (
        ("123", "456", "789", ("←", "0", "→")) if numeric else
        ("1234567890", "qwertyuiop", "asdfghjkl/", "zxcvbnm.-_", ("⇧", "#+=", "←", "Space", "→"))
    )
    symbols = ("!@#$%^&*()", "[]{}<>:;=?", "+~|\\'\",/.-", "_`01234567")
    pad = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, homogeneous=True)
    keys = []
    upper = special = False

    def press(button):
        nonlocal upper, special
        key = button.get_label()
        if key == "⇧":
            upper, special = not upper, False
        elif key in ("#+=", "ABC"):
            special = not special
            button.set_label("ABC" if special else "#+=")
        else:
            touch_key(entry, key)
            return
        chars = "".join(symbols if special else rows[:-1])
        for widget, char in zip(keys, chars.upper() if upper else chars):
            widget.set_label(char)

    for index, chars in enumerate(rows):
        row = Gtk.Box(spacing=4, homogeneous=True)
        for char in chars:
            widget = Gtk.Button(label=char)
            widget.set_can_focus(False)
            widget.get_style_context().add_class("key")
            widget.connect("clicked", press)
            if index < len(rows) - 1:
                keys.append(widget)
            row.add(widget)
        pad.add(row)
    return pad


def label(text, style=None, *, wrap=False):
    widget = Gtk.Label(label=text, xalign=0)
    if style:
        widget.get_style_context().add_class(style)
    if wrap:
        widget.set_line_wrap(True)
        widget.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        widget.set_max_width_chars(48)
    else:
        widget.set_single_line_mode(True)
        widget.set_ellipsize(Pango.EllipsizeMode.END)
    return widget


def button(text, callback, style=None):
    widget = Gtk.Button(label=text)
    widget.set_can_focus(False)
    widget.connect("clicked", lambda _: callback())
    if style:
        widget.get_style_context().add_class(style)
    return widget


def scrollable(child):
    scroll = Gtk.ScrolledWindow()
    scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    scroll.set_kinetic_scrolling(True)
    scroll.set_capture_button_press(True)
    scroll.set_overlay_scrolling(False)
    scroll.add(child)
    return scroll


class Editor:
    def __init__(self, window, path, dev):
        self.window = window
        self.dev = dev
        self.busy = False
        self.config = None
        self.stack = Gtk.Stack()
        self.stack.set_homogeneous(False)
        window.add(self.stack)
        window.connect("delete-event", self.close)
        self.listing = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.stack.add(self.listing)
        try:
            self.config = DashConfig(path)
        except (ValueError, OSError) as error:
            self.message("Cannot open dash.conf", f"{path}\n{error}", window.destroy)
            return
        header = Gtk.Box(spacing=12)
        title = "Configure Dash" + (" · Preview" if dev else "")
        header.pack_start(label(title, "title"), True, True, 0)
        self.count = label("", "changed")
        header.add(self.count)
        header.add(button("Close  ×", self.close))
        self.listing.pack_start(header, False, False, 0)
        rows = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.listing.pack_start(scrollable(rows), True, True, 0)
        self.labels = {}
        group = None
        for key in self.config.original:
            section, _, name = key.rpartition("/")
            if section != group:
                group = section
                rows.add(label(group.replace("/", "  /  ") or "General", "group"))
            row = Gtk.Box(spacing=8)
            item = Gtk.Button()
            item.connect("clicked", lambda _, k=key: self.edit(k))
            pair = Gtk.Box(spacing=10, homogeneous=True)
            description = describe(key).name
            pair.add(label(f"{name}  ·  {description}" if description else name))
            value = label("")
            value.set_xalign(1)
            pair.add(value)
            self.labels[key] = value
            self.refresh(key)
            item.add(pair)
            row.pack_start(item, True, True, 0)
            info = button("i", lambda k=key: self.info(k), "info")
            info.get_accessible().set_name(f"Information about {key}")
            row.pack_end(info, False, False, 0)
            rows.add(row)
        if not self.labels:
            rows.add(label(f"No entries found in {path}.", wrap=True))

    def refresh(self, key):
        value = self.config.value(key)
        setting = describe(key)
        option = dict(setting.choices).get(setting.choice(value))
        caption = f"{option}  ({value})" if option else value or "(empty)"
        changed = key in self.config.changes
        widget = self.labels[key]
        widget.set_text(("•  " if changed else "") + caption)
        style = widget.get_style_context()
        style.remove_class("value" if changed else "changed")
        style.add_class("changed" if changed else "value")
        n = len(self.config.changes)
        self.count.set_text(f"{n} changed" if n else "")

    def show(self, page):
        # Preserve the original list and scroll position across detail pages.
        old = self.stack.get_visible_child()
        if page != self.listing:
            self.stack.add(page)
        page.show_all()
        self.stack.set_visible_child(page)
        if old and old != self.listing:
            old.destroy()

    def back(self):
        self.show(self.listing)

    def message(self, title, text, done, caption="Close"):
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        page.add(label(title, "title"))
        page.pack_start(scrollable(label(text, wrap=True)), True, True, 0)
        page.add(button(caption, done))
        self.show(page)

    def info(self, key):
        self.message("Setting information", f"{key}\n\n{describe(key).help}\n\n"
                     f"Value\n{self.config.value(key) or '(empty)'}", self.back, "Back")

    def edit(self, key):
        setting = describe(key)
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        header = Gtk.Box(spacing=8)
        header.pack_start(label(key, "title"), True, True, 0)
        header.add(button("Cancel", self.back))
        page.add(header)
        help_text = setting.help
        if setting.limits:
            help_text = f"{setting.limits[0]}–{setting.limits[1]}  ·  {help_text}"
        hint = label(help_text, "group")
        page.add(hint)

        def apply(value):
            try:
                self.config.stage(key, value)
            except ValueError as error:
                hint.set_text(str(error))
                hint.get_style_context().add_class("changed")
                return
            self.refresh(key)
            self.back()

        current = self.config.value(key)
        if setting.choices:
            choices = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            for value, name in setting.choices:
                choices.add(button(f"{name}  ({value})", lambda v=value: apply(v),
                                   "primary" if setting.choice(current) == value else None))
            page.pack_start(scrollable(choices), True, True, 0)
        else:
            entry = Gtk.Entry()
            entry.set_text(current)
            entry.set_width_chars(6)
            line = Gtk.Box(spacing=6)
            line.pack_start(entry, True, True, 0)
            line.add(button("Clear", lambda: touch_key(entry, "Clear")))
            line.add(button("⌫", lambda: touch_key(entry, "⌫")))
            page.add(line)
            header.add(button("Apply", lambda: apply(entry.get_text()), "primary"))
            page.pack_start(scrollable(keyboard(entry, bool(setting.limits))), True, True, 0)
        if key in self.config.changes:
            header.add(button("Undo", lambda: apply(self.config.original[key])))
        self.show(page)
        if not setting.choices:
            entry.grab_focus()
            entry.set_position(-1)

    def close(self, *_):
        if self.busy:
            return True
        if not self.config or not self.config.changes:
            self.window.destroy()
            return True
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        title = "Preview only · No files will change" if self.dev else "Save changes and restart Dash?"
        page.add(label(title, "title"))
        changes = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        for key, value in self.config.changes.items():
            changes.add(label(f"{key}\n{self.config.original[key] or '(empty)'}  →  {value or '(empty)'}",
                              wrap=True))
        page.pack_start(scrollable(changes), True, True, 0)
        choices = Gtk.Box(spacing=8, homogeneous=True)
        choices.add(button("Keep editing", self.back))
        choices.add(button("Discard", self.window.destroy))
        choices.add(button("Finish preview" if self.dev else "Save & Restart", self.save, "primary"))
        page.add(choices)
        self.show(page)
        return True

    def save(self):
        try:
            process = save_and_restart(self.config, self.dev)
        except (ValueError, OSError) as error:
            if self.config.changes:
                self.message("Changes not saved", str(error), self.back, "Back")
            else:
                self.restart_failed(str(error))
            return
        if process is None:
            self.window.destroy()
            return
        self.busy = True
        self.show(label("Restarting Dash…", "title"))
        # The restart script becomes Dash via exec. Don't wait for Dash to exit.
        deadline = time.monotonic() + 7

        def check():
            if process.poll() is not None:
                self.restart_failed("The restart command exited early.")
            elif Path(f"/proc/{process.pid}/exe").resolve() == (Path.home() / "dash/bin/dash").resolve():
                self.window.destroy()
            elif time.monotonic() < deadline:
                return True
            else:
                self.restart_failed("Could not verify that Dash started.")
            return False

        GLib.timeout_add(200, check)

    def restart_failed(self, detail):
        self.busy = False
        self.message("Settings saved", f"{detail}\nCheck logs/opendash.log and try Restart Dash. "
                     "The previous settings are in dash.conf.bak.", self.window.destroy)


def main():
    global Gtk, GLib, Pango
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dev", action="store_true", help="Preview without saving or restarting")
    args = parser.parse_args()
    select_display()
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("GtkLayerShell", "0.1")
    from gi.repository import GLib, Gtk, GtkLayerShell, Pango

    window = overlay_window("Configure Dash")
    window.set_name("dash-editor")
    window.set_border_width(12)
    for edge in (GtkLayerShell.Edge.TOP, GtkLayerShell.Edge.BOTTOM,
                 GtkLayerShell.Edge.LEFT, GtkLayerShell.Edge.RIGHT):
        GtkLayerShell.set_anchor(window, edge, True)
    provider = Gtk.CssProvider()
    provider.load_from_data(CSS)
    Gtk.StyleContext.add_provider_for_screen(
        window.get_screen(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    window.connect("destroy", Gtk.main_quit)
    Editor(window, config_path(), args.dev)
    window.show_all()
    Gtk.main()


if __name__ == "__main__":
    main()
