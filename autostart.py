"""Enable or disable the current user's labwc startup entry."""

import argparse
import os
from pathlib import Path
import shlex


MARKER = " # rpi-floating-button (managed)"


def configure(path, launcher, enable):
    """Replace only the line owned by this installer, preserving other apps."""
    original = path.read_bytes().decode() if path.exists() else ""
    lines = original.splitlines(keepends=True)
    content = "".join(line for line in lines if not line.rstrip().endswith(MARKER))
    if enable:
        if content and not content.endswith("\n"):
            content += "\n"
        command = shlex.join(["/bin/bash", str(launcher.resolve()), "--autostart"])
        content += f"{command} &{MARKER}\n"
    if content != original:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content.encode())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["enable", "disable"])
    args = parser.parse_args()
    config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    path = config / "labwc" / "autostart"
    launcher = Path(__file__).resolve().with_name("start.sh")
    enable = args.mode == "enable"
    if enable and not (launcher.parent / ".git").exists():
        print("This is a file copy. Automatic git pull requires a Git checkout.")
    configure(path, launcher, enable)
    state = "enabled" if enable else "disabled"
    print(f"Floating button autostart {state} for the next desktop session ({path}).")


if __name__ == "__main__":
    main()
