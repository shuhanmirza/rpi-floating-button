# rpi-floating-button

<img src="assets/zuko.png" alt="Zuko, a white cat with a black patch over one ear" width="96">

## Step 6 — Run scripts from Quick Actions

The circular button sits above fullscreen OpenDash. Drag it anywhere on screen.
Tap Zuko to open Quick Actions. Choose an action or tap × to dismiss the menu.
Zuko returns to the same spot while the script runs in the background.
**Start with `--dev` to preview actions without executing any scripts.**
All three actions ask for confirmation in normal mode.

### Run on Raspberry Pi OS Bookworm with labwc

Leave OpenDash fullscreen. Stop any earlier test with Ctrl+C. From the repository
on your Mac, copy the scripts, configuration and logo to the Pi. Replace the hostname
with your usual SSH address if needed.

```sh
ssh shuhan@raspberrypi.local 'mkdir -p ~/overlay-test'
scp -r main.py action_menu.py action_runner.py config.yaml assets scripts shuhan@raspberrypi.local:~/overlay-test/
ssh shuhan@raspberrypi.local
```

On the Pi, install the dependencies once and run as the desktop user.

```sh
sudo apt install python3-gi python3-gi-cairo gir1.2-gtk-3.0 gir1.2-gtklayershell-0.1 python3-yaml librsvg2-common
/usr/bin/python3 ~/overlay-test/main.py --dev
```

If you already have the project on the Pi, run `/usr/bin/python3 main.py --dev` from
its directory instead. The program detects a single Wayland socket over SSH.
If several are present, select the desktop socket explicitly, for example
`WAYLAND_DISPLAY=wayland-0 /usr/bin/python3 ~/overlay-test/main.py --dev`.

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

The top-level `actions` list in `config.yaml` sets the row order. Add each
trusted Bash script under `scripts/`, then restart the overlay after editing YAML.

```yaml
actions:
  - name: Close Dash
    script: scripts/close-opendash.sh
    confirm: true
  - name: Restart Dash
    script: scripts/restart-opendash.sh
    confirm: true
  - name: Restart Pi
    script: scripts/reboot.sh
    confirm: true
```

The runner passes the file path directly to `/bin/bash` with the project root
as the working directory. Scripts run as the desktop user and inherit the
terminal for output and errors. They must not require terminal input.
The overlay checks that each path resolves to a regular `.sh` file inside
`scripts/` at startup and again on selection. A name without a script only logs
the selection. Set `confirm: true` to require a second tap.

| Menu action | Command or requirement |
| --- | --- |
| Close Dash | Sends TERM only to the user's matching `~/dash/bin/dash` process and waits up to five seconds. |
| Restart Dash | Runs the close script, then launches `~/dash/bin/dash` from `~/dash`. It also works when OpenDash is closed. |
| Restart Pi | Uses `systemctl reboot` with existing session permissions. SSH sessions may lack permission. |

If a service automatically relaunches OpenDash, adjust the close and restart
scripts to use that service before testing them. The included scripts assume
a directly launched application. Run the overlay without sudo.

### Verify while parked

1. With `--dev`, tap Zuko. Check that the header reads **Preview**.
2. Choose Restart Pi and tap Cancel. The list should return without logging a launch.
3. Preview each of the three actions. Check the script paths in the SSH terminal.
   OpenDash and the Pi should keep running.
4. Stop with Ctrl+C. Run `/usr/bin/python3 ~/overlay-test/main.py` for live actions.
5. Confirm Close Dash and verify that Zuko remains visible. Confirm Restart Dash
   to relaunch OpenDash. Only confirm Restart Pi when you intend to reboot.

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
