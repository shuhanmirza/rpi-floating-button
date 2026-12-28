# ZukoPi

<img align="right" src="assets/zuko.png" width="96" alt="Zuko, a white cat with a black patch over one ear">

ZukoPi puts a draggable button above fullscreen [OpenDash](https://github.com/openDsh/dash) on a Raspberry Pi touchscreen. Tap Zuko to dim the screen, restart Dash, reconnect a wireless Android Auto dongle, edit Dash settings or find the Pi’s IP address. The desktop sidebar can stay hidden and the keyboard can stay at home.

[Demo](#demo) · [Quick start](#quick-start) · [Use cases](#use-cases) · [Architecture](#architecture) · [Configuration](#configuration) · [Troubleshooting](#troubleshooting) · [Development](#development)

## Demo

[![Zuko moves across Android Auto, then opens the scrollable Quick Actions menu](assets/zukopi-preview.gif)](assets/zukopi-demo.mp4)

[Watch the full demo (31 seconds, MP4)](assets/zukopi-demo.mp4) to see how to reposition Zuko and close OpenDash while keeping the floating button on the Pi desktop.

## Quick start

The target setup is a Raspberry Pi 4 running Raspberry Pi OS Bookworm with a **labwc Wayland desktop**. ZukoPi uses GTK 3 and requires a compositor with layer-shell support. You can preview the button without OpenDash installed.

Run the setup commands **on the Pi as the desktop user**, locally or over SSH. Start the graphical desktop before launching ZukoPi. Run the overlay and installers without `sudo`. Test on the touchscreen while parked.

### 1. Install the dependencies

```sh
sudo apt update
sudo apt install git util-linux coreutils procps python3-gi python3-gi-cairo \
  gir1.2-gtk-3.0 gir1.2-gtklayershell-0.1 python3-yaml librsvg2-common brightnessctl
```

Only live [brightness control](#adjust-screen-brightness) requires `brightnessctl` and a Linux backlight device. [Automatic brightness](#automatic-brightness) uses the Pi’s clock and the city list in `assets/`. It works offline with no extra packages or sensors. The Wi-Fi footer uses NetworkManager’s `nmcli`. The rest of the menu works without either utility.

### 2. Get the project

For a fresh install, use a Git account with SSH access to the repository.

```sh
git clone --branch develop git@github.com:shuhanmirza/rpi-floating-button.git
cd rpi-floating-button
```

Already have a checkout? Open its directory and run `git pull --ff-only`. To try local changes from a Mac before pushing them, use the [SCP guide](#test-a-local-copy-over-ssh) instead.

### 3. Preview on the touchscreen

Close any running ZukoPi instance first. Start the preview from the project directory.

```sh
/usr/bin/python3 main.py --dev
```

1. Look for Zuko near the top-right corner or at the last saved position. Drag the button and check that touches elsewhere still reach Dash.
2. Tap Zuko. The centered menu should say **Preview**. Scroll the list and check the Wi-Fi footer.
3. Open **Brightness**, tap **Choose city** and search for a city. Enable **Auto** and check the displayed phase and percentage. Tap **Night**, then drag the slider. The physical backlight and saved brightness preferences should stay unchanged. Tap **Back**.
4. Select **Restart Dash** and tap **Preview**. The terminal should print the script path while Dash keeps running.
5. Tap **×** to dismiss the menu. Press **Ctrl+C** in the launching terminal to stop preview mode.

Preview skips action scripts, simulates **Brightness** and **Close ZukoPi** and opens **Configure Dash** without saving or restarting Dash. Dragging can still update the saved button position.

### 4. Enable live actions and startup

The Dash actions expect a directly launched OpenDash executable at `~/dash/bin/dash`. If a service manages your instance, adapt the [close](scripts/close-opendash.sh) and [restart](scripts/restart-opendash.sh) scripts before using them. Check the [dongle](#reconnect-android-auto) and [package update](#update-the-pi) requirements before confirming those actions.

Run either or both installers once from the directory you plan to keep.

```sh
/usr/bin/python3 autostart.py enable
/usr/bin/python3 shortcut.py enable
```

Open **ZukoPi** on the desktop to start now, or run `bash start.sh` from the project directory. The autostart entry takes effect at the next labwc login. For hands-free startup after boot, the Pi must log into the desktop automatically.

| To do this | Run from the project directory |
| --- | --- |
| Start live actions without pulling updates | `/usr/bin/python3 main.py` |
| Check for updates, then preview | `bash start.sh --dev` |
| Check for updates, then start live actions | `bash start.sh` |
| Remove the login entry | `/usr/bin/python3 autostart.py disable` |
| Remove the desktop shortcut | `/usr/bin/python3 shortcut.py disable` |

The installers manage separate entries. Disabling either leaves the running overlay alone. If you move the project, rerun the relevant enable commands from its new directory.

## Use cases

Tap Zuko to open **Quick Actions**. Dragging moves the button without opening the menu. The **×** in the menu header dismisses the list and returns Zuko to the same spot.

| Quick Action | When to use it | What happens |
| --- | --- | --- |
| **Brightness** | The screen is too bright or too dim. | Drag the slider, tap a preset or enable city-based automatic brightness. Dash stays open. |
| **Close Dash** | You need the desktop. | Sends TERM to the current user’s matching Dash executable and waits up to five seconds. Zuko stays available. |
| **Restart Dash** | Dash is stuck or closed. | Stops any matching instance and launches Dash from `~/dash`. |
| **Reconnect Dongle** | Android Auto has lost its connection. | Cycles USB access for the expected dongle. Dash stays open. |
| **Configure Dash** | You want to change a setting without a keyboard. | Opens immediately. Only a confirmed save writes changes and restarts Dash. |
| **Refresh Pi** | You have time, power and a network connection for system updates. | Updates packages and removes unused dependencies. |
| **Close ZukoPi** | You want the whole screen for Dash. | Exits the overlay for this session. Reopen it from the desktop shortcut or with `bash start.sh`. |

### Adjust screen brightness

Tap **Zuko → Brightness**. Choose **Night (15%)**, **Evening (40%)** or **Day (100%)**, or drag the slider from **5% to 100%**. Changes apply as you adjust the level. **Back** returns to Quick Actions and **×** closes the menu. Neither stops automatic adjustments.

ZukoPi reads the first device in the `backlight` class when you open the panel or start with Auto enabled. It uses that device for changes, even if OpenDash’s brightness button does nothing. It leaves `dash.conf` alone. With Auto off, startup leaves the level alone.

**Read-only check** — run as the desktop user. On a Pi with the original Touch Display, the device might be named `10-0045`.

```sh
brightnessctl -c backlight info
```

**Live check** — while parked, note the original percentage, then try the following without `sudo`. Restore your preferred level afterward.

```sh
brightnessctl -c backlight set 40%
```

If this only works with `sudo`, check `id -nG` and `ls -l /sys/class/backlight/*/brightness`. On Bookworm, the `brightness-udev` rules normally grant write access to the `video` group when the device appears. If your desktop user is missing from that group, run `sudo usermod -aG video "$USER"` as that user. Reboot after installing the rules or changing membership, then retry without `sudo`. Always launch ZukoPi as the desktop user.

### Automatic brightness

Auto starts off. While parked, open **Brightness → Choose city**, type a name on the touchscreen and tap a result. For example, search for `Fairfax VA` and choose **Fairfax, VA, US**. Check the state or country before selecting. If a town is missing, use a nearby city. Tap **Auto off** to turn it on. If you tap Auto before choosing a city, selecting a result enables it and **Cancel** leaves it off.

ZukoPi applies the current preset when enabled, when the city changes with Auto on and at startup with Auto on. It checks the sun’s position every minute while running, even with the menu closed. Scheduled transitions fade over about ten seconds. The times are approximate and assume an accurate Pi clock.

| Time at the selected city | Displayed phase | Default level |
| --- | --- | --- |
| 30 minutes before sunrise until sunrise | Dawn | Evening preset, 40% |
| Sunrise until 30 minutes before sunset | Day | 100% |
| Last 30 minutes before sunset | Evening | 40% |
| Sunset until 30 minutes before sunrise | Night | 15% |

- **Auto hold** appears when you use a preset or the slider with Auto on. Your adjustment lasts until the next phase or ZukoPi restart. Switch Auto off and back on to resume immediately.
- **Auto off** stops scheduled changes and keeps the current level. The city stays selected. To change it, tap the city name.
- Live mode saves the selected city, coordinates and toggle locally under `brightness` in `app-data.json`. It never sends the search or location to a service. Preview reads these preferences but keeps changes in memory. The selected city remains fixed when you travel.

### Change Dash settings

Open **Configure Dash** to see the entries currently stored in `~/.config/openDsh/dash.conf`. If `XDG_CONFIG_HOME` is set, the editor uses `$XDG_CONFIG_HOME/openDsh/dash.conf`. Dash can use defaults that have never been written to this file.

1. Tap the italic **_i_** for the full key, value and explanation. For example, `Layout/scale` controls the size of Dash text and controls.
2. Tap a row to choose a value or type with the on-screen keyboard and tap **Apply**. Changes stay in memory. Tap a highlighted row and choose **Undo** to restore its original value.
3. Tap **Close ×**. With no pending edits you return to Quick Actions. Otherwise review the old and new values and choose **Keep editing**, **Discard** or **Save & Restart**.

On save, the editor rereads the file and preserves unrelated edits. If Dash changed the same key to a different value, discard and reopen the editor to review the current settings. A successful write keeps the previous file as `dash.conf.bak` beside the original and replaces `dash.conf` atomically.

To try just the editor, run `/usr/bin/python3 configure_dash.py --dev`. The last step becomes **Finish preview**.

### Reconnect Android Auto

The [reconnect script](scripts/reconnect-dongle.sh) is specific to the **WirelessDongle** on USB port `1-1.1`. It accepts the observed USB IDs `18d1:4ee1` and `18d1:2d00`. It needs permission to run `sudo -n tee` on that port’s `authorized` file without a password prompt.

The script temporarily disables USB access, leaves the hub powered and checks the port again after five seconds. It uses the serial read at the start of the action to recognize the same dongle after its device number changes. If it remains disabled, the script restores access. It waits up to 15 more seconds for Android accessory mode (`18d1:2d00`).

To test from a terminal, run `bash scripts/reconnect-dongle.sh`. A successful result confirms USB accessory mode. Check the phone connection in OpenDash separately.

### Find the Pi on Wi-Fi

The fixed menu footer shows the connected network and the Pi’s local IPv4 address on that interface. Use that address for SSH when the Pi is reachable from your computer. Close and reopen the menu to refresh it. ZukoPi reads NetworkManager’s cache without starting a scan.

### Update the Pi

**Refresh Pi can install and remove packages.** Keep the Pi powered until it finishes. The script runs `apt-get update`, `upgrade`, `dist-upgrade`, `autoremove` and `autoclean` in order. It stops on the first failure and leaves rebooting to you.

The menu runs these commands with `sudo -n`. If a password is required, run `bash scripts/refresh.sh` in an interactive SSH session when ready to update. The script can then prompt for a password and print progress in the terminal.

## Architecture

ZukoPi runs alongside OpenDash. It uses Wayland overlays for the controls, local processes for actions and Dash’s own configuration file for settings.

```mermaid
flowchart TD
    Login["labwc login"] --> Start["start.sh"]
    Desktop["Desktop shortcut"] --> Start
    Start --> App["main.py · floating button"]
    Config["config.yaml"] --> App
    App <--> State["app-data.json"]
    App --> Menu["Quick Actions"]
    Menu --> Wifi["Wi-Fi and IPv4"]
    Menu --> Brightness["Brightness"]
    Brightness <--> State
    Cities["Offline city list"] --> Brightness
    Brightness --> Auto["Auto · 60-second clock check"]
    Auto -->|Phase changes| Brightness
    Brightness -->|Live only| Backlight["brightnessctl · display backlight"]
    Menu --> Runner["Action runner"]
    Runner --> Scripts["Bash scripts"]
    Runner --> Editor["Configure Dash"]
    Editor <--> File["dash.conf"]
    Editor -->|Confirmed changes| Restart["restart-opendash.sh"]
    Scripts -->|Restart Dash| Restart
```

### Startup and updates

[autostart.py](autostart.py) maintains one marked line in `~/.config/labwc/autostart` or the equivalent under `XDG_CONFIG_HOME`. [shortcut.py](shortcut.py) creates `rpi-floating-button.desktop` with the display name **ZukoPi** in the user’s desktop directory. Both invoke [start.sh](start.sh) with `--autostart`.

The launcher takes a lock for this checkout before attempting a noninteractive fast-forward pull from the current branch’s upstream. The pull has a 10-second timeout. If the Pi is offline, credentials require a prompt, or the pull fails, the local copy still starts. The launcher leaves local edits in place. A plain file copy skips Git entirely.

Running [main.py](main.py) directly bypasses both the Git update and the launcher lock. Stop direct test instances before using the shortcut or launcher.

### Touch input and action execution

| Component | Responsibility |
| --- | --- |
| [main.py](main.py) | Loads YAML, finds the Wayland display and draws a cached button with Cairo. Only the button’s circular region accepts touches on the transparent overlay. |
| [action_menu.py](action_menu.py) | Switches between the action list, brightness controls and confirmation page. The Wi-Fi footer hides on the brightness page to make room for Auto and city selection. |
| [brightness.py](brightness.py) | Manages the Auto timer, manual override and fades. It runs one backlight command at a time off the GTK thread and keeps only the latest pending slider level. |
| [sunlight.py](sunlight.py) | Searches the local city list and calculates daylight now and 30 minutes ahead using UTC, latitude and longitude. This also works across midnight and daylight saving changes. |
| [city_picker.py](city_picker.py) and [touch_keyboard.py](touch_keyboard.py) | Load the city list on a worker thread and offer fullscreen search using the same keyboard as Configure Dash. |
| [wifi_status.py](wifi_status.py) | Queries `nmcli` on a worker thread and sends results to GTK. It ignores stale results from earlier menu openings. |
| [action_runner.py](action_runner.py) | Validates actions, starts scripts in separate processes and checks their exit status through the GTK event loop. The menu stays disabled underneath the editor until it exits. |
| [configure_dash.py](configure_dash.py) | Runs the fullscreen editor in its own process, handles touch input and launches the restart script after a confirmed write. |
| [dash_settings.py](dash_settings.py) | Defines per-setting help, choices and validation rules. |
| [dash_config.py](dash_config.py) | Reads Qt settings, checks for conflicting edits, locks and backs up the file, and replaces only the edited values. |

The editor follows [OpenDsh/dash at 2d56f99](https://github.com/openDsh/dash/tree/2d56f99cff5990e420297ca02e7cf45fe2aebb81). For other builds, check `src/dash.cpp` for window settings, `src/app/session.cpp` for page and shortcut IDs, and `src/app/config.cpp` and `include/app/config.hpp` for page settings. The arbiter, server, page widgets and tuner define additional writes and ranges. Unrecognized entries remain available as raw Qt values. Separate plugin and OpenAuto files stay untouched.

## Configuration

Edit [config.yaml](config.yaml) in the project directory and restart **ZukoPi** to reload it. Use **Configure Dash** for OpenDash settings.

### Button appearance and position

The shipped configuration uses these values.

```yaml
button:
  size: 48
  logo: assets/zuko.png
  background: "#F8FAFC"
  opacity: 0.80
  drag_threshold: 8
  position:
    x: null
    y: 16
    remember: true
```

| Setting | Meaning |
| --- | --- |
| `size` | Diameter in logical pixels, from 16 to 512. |
| `logo` | PNG or SVG path relative to the YAML file, or an absolute path. Use `null` for three dots. |
| `background` | Quoted six-digit hex color. |
| `opacity` | Opacity of the entire button, greater than 0 and at most 1. |
| `drag_threshold` | Minimum movement in pixels before a tap becomes a drag. Must be a positive integer. |
| `position.x`, `position.y` | Top-left corner in pixels. An `x` of `null` starts the button 16 pixels from the right edge. |
| `position.remember` | When true, saved coordinates take priority. Set to false to start at the YAML position and leave saved coordinates untouched. |

ZukoPi saves the last drag in the Git-ignored `app-data.json` beside `main.py`. The directory must be writable. For example, a saved position might look like this.

```json
{
  "position": { "x": 120, "y": 200 }
}
```

To reset the position, stop ZukoPi and remove just the `position` field, leaving `{}` if it was the only field. Older installations can still load `position.json` when `app-data.json` is absent. The next saved drag writes the new file.

### Brightness presets

Edit the existing entry under `actions` to change the preset percentages. If you maintain a custom action list, add this item where you want the control to appear.

```yaml
  - name: Brightness
    builtin: brightness
    presets: {night: 15, evening: 40, day: 100}
```

Each percentage must be a whole number from 5 to 100. Omitted presets use the defaults above. The lower limit helps prevent accidentally turning the backlight off. Auto uses the same three presets, including `evening` at dawn. If you define multiple Brightness actions, Auto starts with the first action’s presets and uses the most recently opened set for subsequent transitions.

### Add a Quick Action

The `actions` list controls menu order. For a simple example, create `scripts/log-uptime.sh` with the following contents.

```bash
#!/bin/bash
set -eu
mkdir -p logs
uptime >> logs/uptime.log
```

Append this item under the existing `actions` key, aligned with the other items.

```yaml
  - name: Log Uptime
    script: scripts/log-uptime.sh
    confirm: true
```

Restart in preview mode and check the printed path. In live mode, confirming the action appends a line to `logs/uptime.log`.

- Use trusted scripts that finish without terminal input. The runner invokes `/bin/bash` as the desktop user with the project root as its working directory.
- Script paths must be relative `.sh` paths inside `scripts/`. The runner checks them at startup and again before launch.
- Each row needs a nonempty `name`. Choose `script` or a built-in action (`builtin: brightness`, `builtin: configure_dash` or `builtin: quit`). A name alone logs the selection.
- Set `confirm: true` to require a second tap. Without it the action runs immediately.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| No Wayland socket over SSH | Log into the graphical desktop as the same user. ZukoPi selects a single Wayland socket automatically. If it lists several, choose the correct one, for example `WAYLAND_DISPLAY=wayland-0 /usr/bin/python3 main.py --dev`. |
| The shortcut appears to do nothing | Check `logs/startup.log` and whether ZukoPi is already running. Rerun the installer after moving the project. |
| Red button with no actions | Check that `config.yaml` exists beside `main.py`. A missing or unreadable logo alone displays three dots. Run a preview in a terminal to see configuration errors. |
| Brightness controls are disabled | Check the [backlight and permissions](#adjust-screen-brightness). If `/sys/class/backlight/` is empty, this control cannot dim that display. After fixing access, close and reopen Brightness to retry. |
| Auto changes too early or late | Check `date -u` after a cold boot and verify the selected city. **Auto hold** means a manual adjustment is active. Toggle Auto off and on to reset it. |
| City list unavailable or **Unsaved** appears | Copy [cities.tsv.gz](assets/cities.tsv.gz) into `assets/` if missing. For **Unsaved**, check write access to the project directory and valid JSON in `app-data.json`. See the terminal or `logs/startup.log` for details. |
| The percentage changes but the screen stays bright | Check whether the title says **Brightness preview**. In live mode, compare the device listed by `brightnessctl -c backlight info` with your panel. |
| Wi-Fi says **Unavailable** | Check `nmcli device wifi list --rescan no`. **Not connected** means no active Wi-Fi network. **No IPv4 address** means the connected interface has no IPv4 address yet. |
| Dash does not restart | Check `test -x ~/dash/bin/dash` and `logs/opendash.log`. The previous configuration from the last editor save is in `dash.conf.bak`. |
| Android Auto stays offline | Check `logs/reconnect-dongle.log`, then `lsusb -t` and the physical port. If needed, unplug the dongle and reconnect it to the same port. |
| Refresh Pi stops | Read `logs/refresh.log` for the failed command. Use the interactive update procedure if sudo requires a password. |

Logs live under the project directory. Desktop and login launches append to `logs/startup.log`. Brightness failures appear there or in the launching terminal with the prefix `Brightness:`. Restart Dash, Reconnect Dongle and Refresh Pi replace their respective logs on each menu run.

## Development

### Test a local copy over SSH

This workflow lets you test changes on the Pi before pushing a commit. Run these commands from the repository on your development machine. Replace the SSH destination with your desktop account and Pi address.

```sh
ssh shuhan@raspberrypi.local 'mkdir -p ~/overlay-test'
scp -r *.py config.yaml assets scripts start.sh shuhan@raspberrypi.local:~/overlay-test/
ssh shuhan@raspberrypi.local
```

On the Pi, install the [dependencies](#1-install-the-dependencies) if needed, close any existing ZukoPi instance and start the preview.

```sh
cd ~/overlay-test
/usr/bin/python3 main.py --dev
```

This directory has its own saved position and logs. A live run still controls the same display backlight, OpenDash installation, USB device and operating system.

### Run the tests

Run the suite from the repository root with Python 3.10+, PyYAML, Git and Bash.

```sh
python3 -m unittest discover -s tests
```

The tests use temporary directories, mock USB devices and stand-in commands. Brightness tests cover preset validation, device selection, rapid slider movement, preview isolation, permission failures, city search, seasonal daylight, saved preferences, fades and manual overrides. They do not require GTK, a Pi, `brightnessctl` or a running OpenDash instance.

For changes that affect the touchscreen, also check a preview on the Pi. Test dragging, tap-through outside the button, scrolling, confirmation cancellation and editor discard. Then verify the changed action in live mode while parked. For brightness, try all three presets, drag the slider and reopen the panel. Enable Auto, restart ZukoPi and compare the restored phase and percentage with `brightnessctl -c backlight info`. Check that a manual adjustment holds across a minute check within the same phase. Restore your preferred mode and level. Keep this README in sync with the behavior you ship.

## Acknowledgments

I used ChatGPT to help design ZukoPi, write and debug the code, develop tests, and prepare this documentation.

The [offline city list](assets/cities.tsv.gz) contains 23,527 places from [GeoNames](https://www.geonames.org/) via [cities15000](https://github.com/river-jade/cities15000), © GeoNames, [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/). This compressed extract sorts places by population and keeps ASCII names, country codes, US state codes and coordinates rounded to three decimals. Duplicate labels include coordinates. The daylight calculation follows [NOAA’s solar position equations](https://www.gml.noaa.gov/grad/solcalc/solareqns.PDF).

## License

[MIT](LICENSE) © 2026 Shuhan Mirza
