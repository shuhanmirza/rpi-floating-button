# rpi-floating-button

## Step 3 — Remember the button position

The 56 px circle starts in the upper-right corner on first launch. Drag it
anywhere on screen and release to save the new position. The next launch
restores it, keeping the button within the screen bounds. A movement of 8 logical
pixels starts a drag. A tap switches between raspberry red and green and prints a count.
The three dots are a temporary test icon. No commands run on tap.

### Run on Raspberry Pi OS Bookworm with labwc

Leave OpenDash fullscreen. From the repository on your Mac, copy just the
test file to the Pi. Replace the hostname with your usual SSH address if needed.

```sh
scp main.py shuhan@raspberrypi.local:~/overlay-test.py
ssh shuhan@raspberrypi.local
```

On the Pi, install the dependencies once and run as the desktop user.

```sh
sudo apt install python3-gi python3-gi-cairo gir1.2-gtk-3.0 gir1.2-gtklayershell-0.1
/usr/bin/python3 ~/overlay-test.py
```

If you already have the project on the Pi, run `/usr/bin/python3 main.py` from
its directory instead. The program detects a single Wayland socket over SSH.
If several are present, select the desktop socket explicitly, for example
`WAYLAND_DISPLAY=wayland-0 /usr/bin/python3 ~/overlay-test.py`.

### Verify while parked

1. Confirm the button appears above fullscreen OpenDash without moving its controls.
2. Tap the button twice. Expect green, then red, and exactly `Tap 1` and `Tap 2`
   in the SSH terminal.
3. Drag the button to the middle and release. It should follow your finger
   without changing color or logging another tap.
4. Tap the moved button. Expect green and `Tap 3`. Check that OpenDash responds
   outside the circle, including at the old button location.
5. Drag to each corner. The whole circle should remain visible. Drag away
   and back in one stroke. Releasing should not count as a tap.
6. Leave the button in a distinctive spot. Press Ctrl+C in the SSH terminal
   and rerun the same Python command. The button should return to that spot.
7. Move it again and repeat the restart to verify the most recent position wins.

### Application state

The overlay saves `app-data.json` beside the script. Running `~/overlay-test.py`
saves `~/app-data.json`. Running the repository's `main.py` saves it in the
project root, where Git ignores it. The script directory must be writable.

```json
{
  "position": { "x": 120, "y": 200 }
}
```

Dragging replaces only the `position` field. To reset the position, stop the
overlay and remove that field, leaving `{}` if there is no other state.
If `app-data.json` is absent, the overlay reads the previous `position.json`
and saves to the new file on the next move. The old file stays untouched.

Run the gesture and position tests on any development machine with
`python3 -m unittest discover -s tests`. They do not require GTK.
