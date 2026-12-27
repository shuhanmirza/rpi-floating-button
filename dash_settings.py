"""OpenDsh/dash setting descriptions and touch controls. See README for upstream sources."""

from dataclasses import dataclass
import re


@dataclass(frozen=True)
class Setting:
    help: str
    choices: tuple = ()
    limits: tuple = ()
    pattern: str = ""
    hint: str = ""
    name: str = ""

    def choice(self, value):
        """Recognize different spellings of the same boolean or scale."""
        if self.choices == SWITCH:
            return {"0": "false", "1": "true"}.get(value.lower(), value.lower())
        if self.choices == SCALE and re.fullmatch(r"[0-9]+\.[0-9]+", value):
            return value.rstrip("0").rstrip(".")
        return value

    def validate(self, value):
        if self.choices and value not in dict(self.choices):
            raise ValueError("Choose a listed value.")
        if self.limits:
            low, high = self.limits
            if not re.fullmatch(r"[0-9]{1,10}", value) or not low <= int(value) <= high:
                raise ValueError(f"Enter a whole number from {low} to {high}.")
        if self.pattern and not re.fullmatch(self.pattern, value):
            raise ValueError(self.hint)


SWITCH = (("false", "Off"), ("true", "On"))
SCALE = (("0.5", "50%"), ("0.75", "75%"), ("1", "100%"), ("1.25", "125%"), ("1.5", "150%"))
PAGES = ("Android Auto", "Media", "Vehicle", "Camera", "Launcher", "Settings")
ACTIONS = (
    *("Android Auto " + name for name in (
        "Left", "Enter", "Right", "Up", "Down", "Back", "Home", "Phone", "Call End",
        "Play", "Pause", "Prev Track", "Next Track", "Toggle Play", "Voice", "Scroll Up",
        "Scroll Down")),
    "Toggle Dark Mode", "Decrease Brightness", "Increase Brightness", "Decrease Volume",
    "Increase Volume", "Toggle Fullscreen", *(f"Show {page} Page" for page in PAGES), "Cycle Page",
)


def options(*names):
    return tuple((str(index), name) for index, name in enumerate(names))


SETTINGS = {
    "Core/cursor": Setting("Show the mouse pointer in Dash. Turn off for touch-only use.", SWITCH),
    "Theme/mode": Setting("Choose the light or dark theme.", options("Light", "Dark")),
    "Layout/scale": Setting("Adjust Dash text and control sizes. Larger values fit less on screen.", SCALE),
    "Layout/status_bar": Setting("Show the Dash status bar.", SWITCH),
    "Layout/ControlBar/enabled": Setting("Show Dash’s control bar and quick controls.", SWITCH),
    "Layout/ControlBar/quick_view": Setting("Pick the controls shown in the control bar.",
                                           options("None", "Volume", "Brightness", "Both")),
    "Layout/Fullscreen/on_start": Setting(
        "Start with the active page filling Dash. This hides Dash navigation.", SWITCH),
    "Layout/Fullscreen/toggler": Setting(
        "Choose how to leave a fullscreen page. None hides the touch control.",
        options("None", "Bar", "Button")),
    "System/volume": Setting("Set the sound volume as a percentage.", limits=(0, 100)),
    "System/Brightness/value": Setting("Set the screen brightness level. 255 is brightest.",
                                       limits=(76, 255)),
    "System/Brightness/plugin": Setting("Brightness driver name. Use auto to let Dash choose."),
    "System/Server/enabled": Setting(
        "Allow remote Dash control over an unencrypted WebSocket on all interfaces, port 54545. "
        "Leave off on untrusted networks.", SWITCH),
    "Pages/Media/Radio/station": Setting("FM frequency in tenths of MHz. Enter 981 for 98.1 MHz.",
                                         limits=(880, 1080)),
    "Pages/Media/Radio/muted": Setting("Mute the radio without changing system volume.", SWITCH),
    "Pages/Media/Radio/plugin": Setting("Name of the installed radio tuner plugin to load."),
    "Pages/Media/Local/home": Setting("Folder where the local media browser starts."),
    "Pages/Vehicle/si_units": Setting("Show vehicle readings in metric units.", SWITCH),
    "Pages/Vehicle/can_bus": Setting("Choose the adapter used for vehicle data.",
                                     options("SocketCAN", "ELM327 USB", "ELM327 Bluetooth")),
    "Pages/Vehicle/interface": Setting("CAN interface, serial device or Bluetooth adapter for the selected bus."),
    "Pages/Vehicle/plugin": Setting("Name of the installed vehicle data plugin to load."),
    "Pages/Camera/is_network": Setting("Use the network stream instead of a local camera.", SWITCH),
    "Pages/Camera/stream_url": Setting("RTSP stream URL for the network camera. Dash may log this URL."),
    "Pages/Camera/local_device": Setting("Local video device path, for example /dev/video0."),
    "Pages/Camera/local_format_override": Setting(
        "Qt 5 QVideoFrame pixel format number for the local camera. 0 disables the override.",
        limits=(0, 2147483647)),
    "Pages/Camera/automatically_reconnect": Setting("Retry after a camera disconnection.", SWITCH),
    "Pages/Camera/auto_reconnect_time_secs": Setting("Seconds to wait before reconnecting the camera.",
                                                     limits=(1, 2147483647)),
    "Pages/Camera/Overlay/enabled": Setting("Draw the backup camera guides over the video.", SWITCH),
    "Pages/Camera/Overlay/width": Setting("Guide width as a percentage of video width.", limits=(0, 150)),
    "Pages/Camera/Overlay/height": Setting("Guide height as a percentage of video height.", limits=(0, 150)),
    "Pages/OpenAuto/show_aa_connected": Setting("Change the Android Auto icon when connected.", SWITCH),
    "Window/size": Setting("Run Dash in a window of this size in pixels. Launch arguments take priority.",
                           pattern=r"@Size\([1-9][0-9]* [1-9][0-9]*\)", hint="Use @Size(800 480)."),
    "Window/pos": Setting("Top-left position in pixels when Window/size is set.",
                          pattern=r"@Point\(-?[0-9]+ -?[0-9]+\)", hint="Use @Point(0 0)."),
}
for mode in ("light", "dark"):
    SETTINGS[f"Theme/Color/{mode}"] = Setting(
        f"Foreground color for the {mode} theme. Use six hexadecimal digits after #.",
        pattern=r"#[a-fA-F0-9]{6}", hint="Use a color such as #FFFFFF.")
for index, page in enumerate(PAGES[:-1]):  # Dash always keeps Settings enabled.
    SETTINGS[f"Layout/Page/{index}"] = Setting(f"Show the {page} page in Dash navigation.", SWITCH, name=page)
for index, action in enumerate(ACTIONS):
    SETTINGS[f"Core/Action/{index}"] = Setting(
        f"Shortcut for {action}. Use a Qt key sequence like Ctrl+M or a GPIO name like gpio17.", name=action)


def describe(key):
    if re.fullmatch(r"Pages/Launcher/[0-9]+", key):
        return Setting("Plugin name for this slot in the Dash launcher.")
    return SETTINGS.get(key, Setting(
        "This entry is not documented in the reviewed Dash source. Edit its raw Qt value only "
        "if you know what your build expects."))
