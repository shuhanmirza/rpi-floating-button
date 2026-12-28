"""Validate local action scripts and run them without blocking GTK."""

from dataclasses import dataclass
import os
from pathlib import Path
import subprocess
import sys

from brightness import parse_presets


@dataclass(frozen=True)
class Action:
    name: str
    script: str | None = None
    confirm: bool = False
    builtin: str | None = None
    presets: tuple[int, ...] = ()


def script_path(root, script):
    relative = Path(script)
    if (relative.is_absolute() or relative.parts[:1] != ("scripts",)
            or ".." in relative.parts or relative.suffix != ".sh" or "\0" in script):
        raise ValueError("expected a relative .sh path under scripts/")
    directory = root.resolve() / "scripts"
    try:
        path = (root / relative).resolve(strict=True)
    except (OSError, RuntimeError) as error:
        raise ValueError(f"cannot resolve {script}: {error}") from error
    if not path.is_relative_to(directory) or path.suffix != ".sh" or not path.is_file():
        raise ValueError(f"{script} must resolve to a file inside scripts/")
    return path


def parse_actions(items, root):
    if not isinstance(items, list):
        raise ValueError("actions must be a list")
    actions = []
    for index, item in enumerate(items):
        key = f"actions[{index}]"
        name = item.get("name") if isinstance(item, dict) else None
        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"{key}.name must be a nonempty string")
        for field in item:
            if field not in {"name", "script", "confirm", "builtin", "presets"}:
                raise ValueError(f"unknown setting {key}.{field}")
        confirm = item.get("confirm", False)
        if type(confirm) is not bool:
            raise ValueError(f"{key}.confirm must be true or false")
        script = item.get("script")
        builtin = item.get("builtin")
        if "builtin" in item:
            if builtin not in ("quit", "configure_dash", "brightness"):
                raise ValueError(f"{key}.builtin must be quit, configure_dash or brightness")
            if "script" in item:
                raise ValueError(f"{key} cannot specify both script and builtin")
        if "script" in item:
            if not isinstance(script, str):
                raise ValueError(f"{key}.script must be a path")
            try:
                script_path(root, script)
            except ValueError as error:
                raise ValueError(f"{key}.script: {error}") from error
        presets = ()
        if builtin == "brightness":
            presets = parse_presets(item.get("presets", {}), f"{key}.presets")
        elif "presets" in item:
            raise ValueError(f"{key}.presets requires builtin: brightness")
        actions.append(Action(name.strip(), script, confirm, builtin, presets))
    return tuple(actions)


def desktop_environment():
    env = os.environ.copy()
    # The overlay forces GTK to use Wayland. Let child apps choose their backend.
    env.pop("GDK_BACKEND", None)
    if env.get("WAYLAND_DISPLAY"):
        env["XDG_SESSION_TYPE"] = "wayland"
        if Path("/tmp/.X11-unix/X0").is_socket():
            env.setdefault("DISPLAY", ":0")
        if env.get("XDG_RUNTIME_DIR"):
            bus = Path(env["XDG_RUNTIME_DIR"]) / "bus"
            if bus.is_socket():
                env.setdefault("DBUS_SESSION_BUS_ADDRESS", f"unix:path={bus}")
    return env


def launch_editor(menu, root, *, dev, schedule):
    """Keep Quick Actions underneath the editor and restore it on child exit."""
    command = [sys.executable, str(root / "configure_dash.py")]
    if dev:
        command.append("--dev")
    try:
        child = subprocess.Popen(command, cwd=root, stdin=subprocess.DEVNULL)
    except OSError as error:
        print(f"Cannot open Configure Dash: {error}", file=sys.stderr)
        return
    menu.set_sensitive(False)

    def check_exit():
        status = child.poll()
        if status is None:
            return True
        menu.set_sensitive(True)
        if status:
            print(f"Configure Dash exited with status {status}", file=sys.stderr)
        return False

    schedule(150, check_exit)


def run_action(action, root, *, dev, schedule):
    """Start after the menu has handled confirmation. Poll using the GTK loop."""
    if action.script is None:
        print(f"Selected: {action.name} (no script)", flush=True)
        return
    try:
        path = script_path(root, action.script)
        if dev:
            print(f"[dev] {action.name} -> {path}", flush=True)
            return
        process = subprocess.Popen(
            ["/bin/bash", str(path)], cwd=root, env=desktop_environment(),
            stdin=subprocess.DEVNULL, start_new_session=True,
        )
    except (OSError, ValueError) as error:
        print(f"Cannot run {action.name}: {error}", file=sys.stderr)
        return

    print(f"Started: {action.name} (PID {process.pid})", flush=True)

    def check_exit():
        status = process.poll()
        if status is None:
            return True
        if status:
            print(f"{action.name} exited with status {status}", file=sys.stderr)
        return False

    schedule(250, check_exit)
