# rpi-floating-button

## Step 1 — Test the overlay above OpenDash

This first build displays a fixed 56 px circle in the upper-right corner.
Tapping it switches between raspberry red and green and prints a tap count.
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
3. Use OpenDash controls outside the circle. They should respond normally and
   the button should remain visible.
4. Press Ctrl+C in the SSH terminal. The button should disappear and OpenDash
   should continue running.

This test makes no changes to desktop startup or OpenDash settings.
