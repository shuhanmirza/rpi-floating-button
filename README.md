# rpi-floating-button

## Step 2 — Drag the button over OpenDash

The 56 px circle starts in the upper-right corner. Drag it anywhere on screen.
It stays at the release point until you restart the test. A movement of 8 logical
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
6. Press Ctrl+C in the SSH terminal. The button should disappear and OpenDash
   should continue running.

This test makes no changes to desktop startup or OpenDash settings.

Run the gesture tests on any development machine with
`python3 -m unittest discover -s tests`. They do not require GTK.
