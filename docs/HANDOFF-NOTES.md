# Handoff notes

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
