"""Install or remove the current user's Floating Button desktop shortcut."""

import argparse
from pathlib import Path
import subprocess


FILENAME = "rpi-floating-button.desktop"
MARKER = "X-RPI-Floating-Button-Managed=true"


def desktop_directory():
    try:
        result = subprocess.run(
            ["xdg-user-dir", "DESKTOP"], capture_output=True, text=True, check=True
        )
        desktop = Path(result.stdout.rstrip("\n"))
        if desktop.is_absolute():
            return desktop
    except (OSError, subprocess.CalledProcessError):
        pass
    return Path.home() / "Desktop"


def desktop_entry(root):
    root = root.resolve()
    if "\n" in str(root) or "\r" in str(root):
        raise ValueError("The project path cannot contain line breaks.")
    # Exec is parsed twice, first as a desktop entry and then as quoted arguments.
    launcher = str(root / "start.sh").replace("%", "%%")
    for char in ('\\', '"', '$', '`'):
        launcher = launcher.replace(char, '\\' + char)
    launcher = launcher.replace("\\", "\\\\")
    icon = str(root / "assets" / "zuko.png").replace("\\", "\\\\")
    return f"""[Desktop Entry]
Type=Application
Name=Floating Button
Comment=Open Zuko's Quick Actions overlay
Exec=/bin/bash "{launcher}" --autostart
Icon={icon}
Terminal=false
StartupNotify=false
{MARKER}
"""


def configure(desktop, root, enable):
    path = desktop / FILENAME
    if path.is_symlink() or (path.exists() and MARKER not in path.read_text().splitlines()):
        raise ValueError(f"Unmanaged shortcut left unchanged: {path}")
    if enable:
        if not (root / "start.sh").is_file():
            raise FileNotFoundError(f"Missing launcher: {root / 'start.sh'}")
        desktop.mkdir(parents=True, exist_ok=True)
        path.write_text(desktop_entry(root), encoding="utf-8")
        path.chmod(0o755)
    else:
        path.unlink(missing_ok=True)
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["enable", "disable"])
    enable = parser.parse_args().mode == "enable"
    try:
        path = configure(desktop_directory(), Path(__file__).resolve().parent, enable)
    except (OSError, ValueError) as error:
        raise SystemExit(str(error)) from None
    print(f"Desktop shortcut {'enabled' if enable else 'disabled'} at {path}")


if __name__ == "__main__":
    main()
