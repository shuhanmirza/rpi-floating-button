# rpi-floating-button

<img src="assets/zuko.png" alt="Zuko, a white cat with a black patch over one ear" width="96">

## Step 5 — Test the Quick Actions menu

The circular button sits above fullscreen OpenDash. Drag it anywhere on screen.
Tap Zuko to open a centered, scrollable list. Tap × to dismiss it, or select
a row to print its name in the terminal and close the menu. The button returns
to its previous position. **This preview runs no commands**, including restart
and shutdown.

### Run on Raspberry Pi OS Bookworm with labwc

Leave OpenDash fullscreen. Stop any earlier test with Ctrl+C. From the repository
on your Mac, copy the scripts, configuration and logo to the Pi. Replace the hostname
with your usual SSH address if needed.

```sh
ssh shuhan@raspberrypi.local 'mkdir -p ~/overlay-test'
scp -r main.py action_menu.py config.yaml assets shuhan@raspberrypi.local:~/overlay-test/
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
| `size` | Diameter in logical pixels, from 16 to 512. The included YAML sets 48. |
| `logo` | PNG or SVG path, absolute or relative to the YAML file. Defaults to `assets/zuko.png`. Use `null` for three dots. |
| `background` | Quoted hex color, e.g. `"#F8FAFC"`. |
| `opacity` | Opacity of the entire button, greater than 0 and up to 1. |
| `drag_threshold` | Minimum movement in logical pixels to start a drag. Default 8. |
| `position.x`, `position.y` | Coordinates of the upper-left corner. Set `x: null` to start 16 pixels from the right. |
| `position.remember` | When true, the last saved position takes priority. When false, the overlay starts at the configured coordinates and leaves saved state untouched. |

If the logo cannot load, the overlay prints a warning and displays three dots.
Without a YAML file, the red test button opens an empty menu. Invalid settings
produce a startup error with the configuration path.

### Menu items

The top-level `actions` list in `config.yaml` controls the order of the rows.
Each entry needs a nonempty name. Edit the list and restart the overlay to
change the menu. An empty list shows “No actions configured” and the close button.

```yaml
actions:
  - name: Open Terminal
  - name: Close OpenDash
  - name: Open File Manager
```

### Verify while parked

1. Drag Zuko to the middle of the screen. Releasing should leave the menu closed.
2. Tap Zuko. The button should disappear and Quick Actions should open in the center.
3. Swipe from the first row to the last. The header and × should stay fixed.
   Scrolling should never log a selection.
4. Tap ×. The button should reappear where you left it, with no selection logged.
5. Reopen the menu and tap Open Terminal. Expect exactly one `Selected: Open Terminal`
   in the SSH terminal. The menu should close without launching anything.
6. Check that OpenDash responds outside the button. Restart the overlay and
   verify Zuko returns to the saved position.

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
