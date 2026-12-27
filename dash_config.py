"""Edit existing Qt 5 INI values without reserializing other Dash settings."""

from contextlib import contextmanager
import os
from pathlib import Path
import re
import socket
import sys
from tempfile import NamedTemporaryFile

from dash_settings import SETTINGS, describe


def config_path():
    base = os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
    return Path(base) / "openDsh" / "dash.conf"


def _key(name):
    # Qt stores group separators as backslashes and escapes special key characters.
    return re.sub(r"%(?:U([0-9a-fA-F]{4})|([0-9a-fA-F]{2}))",
                  lambda m: chr(int(m[1] or m[2], 16)), name.replace("\\", "/"))


# As in Qt's readIniLine, a quoted or escaped newline continues the value.
_TOKEN = re.compile(r'\\(?:\r\n|.)|[";\r\n]', re.DOTALL)


def _end(text, start):
    quoted = False
    for token in _TOKEN.finditer(text, start):
        char = token[0]
        if char == '"':
            quoted = not quoted
        elif not quoted and char in (";", "\r", "\n"):
            return token.start()
    if quoted:
        raise ValueError("Unclosed quote in dash.conf.")
    return len(text)


def _entries(text):
    """Map each full Qt key to the exact span of its value, excluding comments."""
    spans = {}
    section = ""
    start = int(text.startswith("\ufeff"))
    while start < len(text):
        if text.startswith("#", start):
            newline = text.find("\n", start)
            if newline == -1:
                break
            start = newline + 1
            continue
        end = _end(text, start)
        line = text[start:end].strip()
        if line.startswith("[") and line.endswith("]"):
            name = line[1:-1].strip()
            if name.lower() == "general":
                section = ""
            elif name.lower() == "%general":
                section = "General/"
            else:
                section = _key(name) + "/"
        elif line and not line.startswith("#") and "=" in line:
            name, raw = line.split("=", 1)
            key = section + _key(name.strip())
            if key in spans:
                raise ValueError(f"Duplicate setting {key}. Check dash.conf before editing.")
            stop = start + len(text[start:end].rstrip())
            spans[key] = (stop - len(raw.lstrip()), stop)
        if text[end:end + 1] == ";":
            newline = text.find("\n", end)
            if newline == -1:
                break
            end = newline
        start = end + 1
    return spans


def _atomic_write(path, data, mode=0o600):
    with NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        staging = Path(temp.name)
        try:
            temp.write(data)
            temp.flush()
            os.fchmod(temp.fileno(), mode)
            os.fsync(temp.fileno())
            os.replace(staging, path)
        finally:
            staging.unlink(missing_ok=True)


@contextmanager
def _lock(path):
    # QSettings writers also claim dash.conf.lock by exclusive creation.
    lock = path.with_name(path.name + ".lock")
    try:
        handle = lock.open("x")
    except FileExistsError:
        raise ValueError("Dash is writing its settings. Try saving again.") from None
    try:
        with handle:
            handle.write(f"{os.getpid()}\n{Path(sys.executable).resolve().name}\n{socket.gethostname()}\n")
        yield
    finally:
        lock.unlink(missing_ok=True)


class DashConfig:
    def __init__(self, path):
        self.path = path.resolve(strict=True)
        text = self.path.read_bytes().decode("utf-8")
        self.original = {key: text[a:b] for key, (a, b) in _entries(text).items()}
        self.changes = {}

    def value(self, key):
        return self.changes.get(key, self.original[key])

    def stage(self, key, value):
        setting = describe(key)
        original = self.original[key]
        if value == original or (setting.choices and setting.choice(original) == value):
            self.changes.pop(key, None)
            return
        if any(c in value for c in "\0\r\n"):
            raise ValueError("Enter a single line.")
        setting.validate(value)
        # Preserve Qt syntax in raw fields. Quote ordinary paths and URLs when needed.
        if key in SETTINGS and '"' not in value and ("," in value or ";" in value or value != value.strip()):
            value = f'"{value}"'
        if _end(value + "\n", 0) != len(value):
            raise ValueError("Check the quotes and escapes in this value.")
        if value == original:
            self.changes.pop(key, None)
        else:
            self.changes[key] = value

    def save(self):
        """Merge unrelated live changes. A conflict or failed backup aborts the save."""
        if not self.changes:
            return False
        with _lock(self.path):
            data = self.path.read_bytes()
            text = data.decode("utf-8")
            spans = _entries(text)
            edits = []
            for key, value in self.changes.items():
                if key not in spans:
                    raise ValueError(f"{key} was removed. Reopen Configure Dash.")
                a, b = spans[key]
                if text[a:b] == value:
                    continue
                if text[a:b] != self.original[key]:
                    raise ValueError(f"{key} changed in Dash. Reopen Configure Dash to reload.")
                edits.append((a, b, value))
            for a, b, value in sorted(edits, reverse=True):
                text = text[:a] + value + text[b:]
            if edits:
                _atomic_write(self.path.with_name(self.path.name + ".bak"), data)
                _atomic_write(self.path, text.encode("utf-8"), self.path.stat().st_mode & 0o777)
        self.original.update(self.changes)
        self.changes.clear()
        return bool(edits)
