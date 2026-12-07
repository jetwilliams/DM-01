# Handoff notes

## 7 Dec 2026, later: Bluetooth remote shutter (v2.7)

The PiSugar button is slow by design (reports on release, polled every
100 ms), so the shutter is now a Bluetooth remote: AB Shutter3,
FF:FF:50:02:B8:6F, paired, bonded and trusted.

- Both buttons send KEY_VOLUMEUP (115) on press. capture.py `remote_loop()`
  reads it from /dev/input/event* (device name contains "Shutter") and fires
  the shutter on key down. Enter (28) also works, for remotes that send it.
- Measured: key down -> frame started 0-1 ms, 8 of 8 presses.
- Bluetooth was off at boot; /etc/bluetooth/main.conf now has
  AutoEnable=true (backup main.conf.v2.6). After a reboot the remote
  reconnected by itself.
- The remote sleeps when idle; the first press after that wakes and
  reconnects it (~1-2 s), so that press may be slow or lost.
- Pairing a new remote: put it in pairing mode, then on the camera
  `bluetoothctl` -> scan on -> pair <MAC> -> trust <MAC> -> connect <MAC>.

Rollback to v2.6: `sudo cp -a /opt/dm01-v2.6/. /opt/dm01/ && sudo systemctl restart dm01`.

## 7 Dec 2026: shutter delay, screen direction, photo orientation (v2.6)

Body assembled: tray v0.7.12, ribbon under the battery, held upright.

### 1. Shutter delay (PiSugar button)

Measured on the camera, 5+ presses each, from the moment pisugar-server
reports the tap to the moment the camera app starts the frame:

| | tap reported -> frame started |
|---|---|
| Before (pisugar-server runs `systemctl kill ... SIGUSR1 dm01` per tap) | 37 ms avg (30-49 ms, 8 presses) |
| After (camera app listens on /tmp/pisugar-server.sock) | 1.4 ms avg (0-4 ms, 5 presses) |

Most of the delay you feel is before the tap is reported, inside the PiSugar:
its chip reports a tap only after release, and pisugar-server checks every
100 ms (tap times land on 100 ms steps). pisugar-server has no setting for
that interval. Software can't remove it.

- capture.py: `pisugar_loop()` listens for "single" on pisugar-server's socket
  and fires the shutter. No process starts per shot.
- /etc/pisugar-server/config.json: `single_tap_shell` emptied, so a tap
  doesn't also arrive as SIGUSR1 (that would take two frames).
- SIGUSR1 still takes a frame, for the bench.
- Ready for the 6x6 button: GPIO26 (pin 37) + GND (pin 39), internal pull-up,
  pressed = low, 20 ms debounce, read directly by the camera app. Checked
  free: nothing on the board drives GPIO26, and the Whisplay joystick code
  that would use it is off. With nothing wired it never fires.

### 2. Screen direction

dmwhisplay.py `PANEL` is the setting: 0, 90, 180 or 270. Was 90; now 0
(owner picked A from the on-camera test of 0 and 180). Status line and
developing screen checked in the same test.

### 3. Photo orientation

Held upright, frames were wide (3:2) but upside down. Fixed in the sensor
(`SENSOR_TURN = Transform(hflip=1, vflip=1)`), no re-encoding, full frame
kept. dmwhisplay `ROTATE = 180` turns the preview to match. Checked: 5 test
frames upright and wide.

### Also in this version (from 5 Dec, not installed until now)

ISO 800-1600: 1600 always; the shutter can go to 1/38000 s (was stopped at
1/4762 s, which blew out sun); only at the fastest shutter does ISO drop to 800.

### Rollback

Before installing, /opt/dm01 is copied to /opt/dm01-v2.5 and the PiSugar
config to config.json.v2.5. To go back:

    sudo cp -a /opt/dm01-v2.5/. /opt/dm01/
    sudo cp /etc/pisugar-server/config.json.v2.5 /etc/pisugar-server/config.json
    sudo systemctl restart pisugar-server dm01
