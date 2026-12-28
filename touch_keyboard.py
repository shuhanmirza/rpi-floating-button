"""Shared input controls for touch-only Wayland overlays."""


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


def keyboard(Gtk, entry, numeric):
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
