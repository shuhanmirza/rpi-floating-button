# rpi-floating-button

<img src="assets/zuko.png" alt="Zuko, a white cat with a black patch over one ear" width="96">

## Quick Actions and automatic startup

The circular button sits above fullscreen OpenDash. Drag it anywhere on screen.
Tap Zuko to open Quick Actions. Choose an action or tap × to dismiss the menu.
Zuko returns to the same spot while the script runs in the background.
**Start with `--dev` to preview actions without executing any scripts.**
**Configure Dash** opens immediately and asks before saving changes.
The other actions ask before running. **Close ZukoPi** exits just the
overlay for this session. The × in the header dismisses the menu.

### Reconnect Dongle

While parked, tap **Reconnect Dongle** and confirm. Keep the dongle in the
same USB port (`1-1.1`). ZukoPi checks for `WirelessDongle` with USB ID
`18d1:2d00` or `18d1:4ee1` and remembers its serial only for this run.
It disables USB access for that device, leaves the hub powered and waits
five seconds before checking the port again. If the same dongle remains
disabled, ZukoPi restores access. It waits up to 15 more seconds for
authorized Android accessory mode (`18d1:2d00`). OpenDash stays running.

To test from the project directory with Android Auto connected, run
`bash scripts/reconnect-dongle.sh`. Check that the phone reconnects in
OpenDash. The script verifies USB mode only. The menu writes its result to
`logs/reconnect-dongle.log`. Both entry points use `sudo -n tee` to write
the device's `authorized` setting, so the desktop user needs permission to
do that without a password prompt. If the dongle stays offline, unplug it
and plug it back into the same port.

### Configure Dash

While parked, tap **Configure Dash** above **Refresh Pi**. The editor runs as a
separate Wayland overlay. Quick Actions stays open underneath. You can also
preview the editor on its own with `python3 configure_dash.py --dev`.

1. Tap **i** for the full key, value and explanation. The list shows the entries
   present in `~/.config/openDsh/dash.conf` (or `$XDG_CONFIG_HOME/openDsh/dash.conf`).
   Dash may use built-in defaults for settings it has never written.
2. Tap a row and choose an option, or use the on-screen keyboard and tap
   **Apply**. Highlighted rows have pending edits. Tap a changed row and
   choose **Undo** to restore its original value.
3. Tap **Close ×**. With no edits this returns directly to Quick Actions.
   Otherwise review the old and new values, then choose **Keep editing**,
   **Discard**, or **Save & Restart**. Preview mode never saves or restarts.

Saving checks for concurrent edits, keeps unrelated changes, backs up the
previous file as `dash.conf.bak` beside the original, replaces the file
atomically and runs the existing Restart Dash script. If Dash changed the
same setting, discard and reopen the editor to load the latest values.
If restart fails, check `logs/opendash.log` and retry **Restart Dash**.

The setting descriptions and controls follow
[OpenDsh/dash at 2d56f99](https://github.com/openDsh/dash/tree/2d56f99cff5990e420297ca02e7cf45fe2aebb81).
The startup window settings come from `src/dash.cpp`. Page and shortcut
IDs come from `src/app/session.cpp`. See `src/app/config.cpp` and
`include/app/config.hpp` for page settings, `src/app/arbiter.cpp` for writes,
`src/app/services/server.cpp` for remote control, and the page widgets and
tuner for slider ranges. Other builds may differ. Unrecognized keys remain
available as raw Qt values. The editor leaves separate plugin and OpenAuto
configuration files alone.

### Wi-Fi information

The footer below the actions shows the connected Wi-Fi network name and
the Pi's local IPv4 address on that wireless interface. It stays in place
while you scroll. Reopen the menu to refresh both values, including in
`--dev` mode.

The overlay reads NetworkManager's cached Wi-Fi information with `nmcli`.
It does not start a scan. **Not connected** means there is no active Wi-Fi
network. **Unavailable** means the lookup failed or `nmcli` is missing.
**No IPv4 address** means Wi-Fi is connected but has no IPv4 address yet.

### Start on boot with labwc

Use the Pi's desktop account without sudo. For automatic updates, run these
commands in the Git checkout on the Pi after the changes are available on its
upstream branch. If you already have a clone, use its current location.

```sh
git pull --ff-only
python3 autostart.py enable
```

For a fresh checkout, first run the following with a Git account that can read
the repository and install the dependencies listed below.

```sh
git clone --branch develop git@github.com:shuhanmirza/rpi-floating-button.git
cd rpi-floating-button
```

The installer adds one background command to the user's
`~/.config/labwc/autostart` (or the configured XDG equivalent). It preserves
other startup commands. It takes effect at the next desktop login. Starting on
boot requires desktop auto-login, as the overlay needs a Wayland session.

At each launch, `start.sh` tries a noninteractive fast-forward pull of the
current branch's upstream before running `main.py`. It starts the local copy
if Git is unavailable, the update conflicts, or the network times out after
10 seconds. It never resets the checkout or stashes edits. Check
`logs/startup.log` for the latest autostart output. The Pi needs Git credentials
that work without a prompt. A directory copied with SCP can start locally but
has no Git history to pull.

To reopen the overlay after closing it, run `bash start.sh` from the checkout.
Use `bash start.sh --dev` to test the update and preview the menu. Directly
running `python3 main.py --dev` skips Git. Stop any direct test instance before
starting the launcher. To remove the login entry, run `python3 autostart.py disable`.

### Desktop shortcut

From the project directory on the Pi, run this once as the desktop user
without sudo. You can do this over SSH.

```sh
python3 shortcut.py enable
```

After choosing **Close ZukoPi**, open **ZukoPi** on the
desktop to bring Zuko back. The shortcut uses Zuko's icon and runs `start.sh`
without a terminal, with the same Git update, offline fallback and duplicate
check as autostart. Check `logs/startup.log` if the button does not appear.

Run `python3 shortcut.py disable` to remove just the shortcut. This leaves
login startup unchanged. If you move the project, run the enable command
again from its new directory.

### Run on Raspberry Pi OS Bookworm with labwc

Leave OpenDash fullscreen. Stop any earlier test with Ctrl+C. From the repository
on your Mac, copy the scripts, configuration and logo to the Pi. Replace the hostname
with your usual SSH address if needed.

```sh
ssh shuhan@raspberrypi.local 'mkdir -p ~/overlay-test'
scp -r *.py config.yaml assets scripts start.sh shuhan@raspberrypi.local:~/overlay-test/
ssh shuhan@raspberrypi.local
```

On the Pi, install the dependencies once and run as the desktop user.

```sh
sudo apt install git util-linux coreutils python3-gi python3-gi-cairo gir1.2-gtk-3.0 gir1.2-gtklayershell-0.1 python3-yaml librsvg2-common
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
  - name: Reconnect Dongle
    script: scripts/reconnect-dongle.sh
    confirm: true
  - name: Configure Dash
    builtin: configure_dash
  - name: Refresh Pi
    script: scripts/refresh.sh
    confirm: true
  - name: Close ZukoPi
    builtin: quit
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
| Reconnect Dongle | Cycles USB access for the wireless Android Auto dongle on port `1-1.1`. |
| Configure Dash | Opens `configure_dash.py` over Quick Actions. Confirmed saves restart Dash. |
| Refresh Pi | Runs `apt-get update -y`, `upgrade -y`, `dist-upgrade -y`, `autoremove -y` and `autoclean` in order. Stops on the first failed command. |
| Close ZukoPi | Calls GTK's quit function in this instance. Leaves Dash running and keeps automatic startup enabled. |

If a service automatically relaunches OpenDash, adjust the close and restart
scripts to use that service before testing them. The included scripts assume
a directly launched application. Run the overlay without sudo.

### Logs and updates

Restart Dash sends OpenDash's standard output and errors to `logs/opendash.log`.
Refresh Pi writes package output to `logs/refresh.log`. Each action replaces
its log on the next run. To follow a log from the project directory, use
`tail -f logs/opendash.log` or `tail -f logs/refresh.log`.

**Refresh Pi can install and remove packages.** Keep the Pi powered until
the update finishes. The script uses `flock` to prevent overlapping runs and
does not request a reboot. The overlay uses `sudo -n` because it has no input
terminal. If the log says a password is required, run `bash scripts/refresh.sh`
directly in an interactive SSH session to enter it. The manual run prints
package output to that terminal.

### Verify while parked

1. With `--dev`, tap Zuko. Check that the header reads **Preview**. Compare
   the Wi-Fi name and IP with `nmcli device wifi list --rescan no` and
   `nmcli -g IP4.ADDRESS device show wlan0` (use your Wi-Fi interface name).
2. Choose Refresh Pi and tap Cancel. The list should return without logging a launch.
3. Preview Configure Dash. Check **i**, edit a value, close and finish the
   preview. The file and running Dash should be unchanged. Preview the other
   actions and check the script paths and the `quit` preview in the SSH terminal.
4. Stop with Ctrl+C. Run `/usr/bin/python3 ~/overlay-test/main.py` for live actions.
5. Confirm Close Dash and verify that Zuko remains visible. Confirm Restart Dash
   to relaunch OpenDash. Check that Dash output goes to its log and the overlay
   terminal stays clear. Confirm Refresh Pi only when ready to update packages.
6. In Configure Dash, try discarding a change. Then change one setting,
   confirm **Save & Restart** and check that Dash restarts with the new value.
   Reopen the editor to verify it persisted.
7. Confirm Close ZukoPi. Zuko should disappear while Dash keeps running.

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
