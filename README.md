# rpi-floating-button

<img src="assets/zuko.png" alt="Zuko, a white cat with a black patch over one ear" width="96">

## Step 4 — Configure the floating button

The circular button sits above fullscreen OpenDash. Drag it anywhere on screen.
Tapping switches the background between the configured color and green and
prints a count. No commands run on tap.

### Run on Raspberry Pi OS Bookworm with labwc

Leave OpenDash fullscreen. Stop any earlier test with Ctrl+C. From the repository
on your Mac, copy the script, configuration and logo to the Pi. Replace the hostname
with your usual SSH address if needed.

```sh
ssh shuhan@raspberrypi.local 'mkdir -p ~/overlay-test'
scp -r main.py config.yaml assets shuhan@raspberrypi.local:~/overlay-test/
ssh shuhan@raspberrypi.local
```

On the Pi, install the dependencies once and run as the desktop user.

```sh
sudo apt install python3-gi python3-gi-cairo gir1.2-gtk-3.0 gir1.2-gtklayershell-0.1 python3-yaml librsvg2-common
/usr/bin/python3 ~/overlay-test/main.py
```

If you already have the project on the Pi, run `/usr/bin/python3 main.py` from
its directory instead. The program detects a single Wayland socket over SSH.
If several are present, select the desktop socket explicitly, for example
`WAYLAND_DISPLAY=wayland-0 /usr/bin/python3 ~/overlay-test/main.py`.

### Button settings

Edit `config.yaml` beside the script and restart the overlay to apply changes.
The file contains a `button` section with these settings.

| Setting | Meaning |
| --- | --- |
| `size` | Diameter in logical pixels, from 16 to 512. Default 56. |
| `logo` | PNG or SVG path, absolute or relative to the YAML file. Defaults to `assets/zuko.png`. Use `null` for three dots. |
| `background` | Quoted hex color, e.g. `"#F8FAFC"`. |
| `opacity` | Opacity of the entire button, greater than 0 and up to 1. |
| `drag_threshold` | Minimum movement in logical pixels to start a drag. Default 8. |
| `position.x`, `position.y` | Coordinates of the upper-left corner. Set `x: null` to start 16 pixels from the right. |
| `position.remember` | When true, the last saved position takes priority. When false, the overlay starts at the configured coordinates and leaves saved state untouched. |

If the logo cannot load, the overlay prints a warning and displays three dots.
Without a YAML file, the earlier red test button still works. Invalid settings
produce a startup error with the configuration path.

### Verify while parked

1. Confirm Zuko's face appears in a pale circle above fullscreen OpenDash.
2. Tap the button twice. Expect green, then the original color, and exactly `Tap 1` and `Tap 2`
   in the SSH terminal.
3. Drag the button to the middle and release. It should follow your finger
   without changing color or logging another tap.
4. Tap the moved button. Expect green and `Tap 3`. Check that OpenDash responds
   outside the circle, including at the old button location.
5. Drag to each corner. The whole circle should remain visible. Drag away
   and back in one stroke. Releasing should not count as a tap.
6. Leave the button in a distinctive spot. Press Ctrl+C in the SSH terminal
   and rerun the same Python command. The button should return to that spot.
7. Change `size` to 72 and `opacity` to 0.6. Restart and check the new appearance.
8. Set `remember: false`, `x: 20`, and `y: 100`. Restart, drag, and restart again.
   The button should return to (20, 100). Re-enable `remember` to restore the saved position.

### Application state

The overlay saves `app-data.json` beside the script. The script directory must
be writable. To keep your position when moving to a new directory, copy the
existing `app-data.json` alongside `main.py`. Git ignores this file.

```json
{
  "position": { "x": 120, "y": 200 }
}
```

Dragging replaces only the `position` field. To reset the position, stop the
overlay and remove that field, leaving `{}` if there is no other state.
If `app-data.json` is absent, the overlay reads the previous `position.json`
and saves to the new file on the next move. The old file stays untouched.

Run `python3 -m unittest discover -s tests` with Python 3.10+ and PyYAML
installed. The tests do not require GTK.
