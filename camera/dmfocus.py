#!/usr/bin/env python3
"""dmfocus — the focus meter, on the camera's own screen.

The last reason the bench tool exists. A 12MP frame can't be judged by eye at
preview size, so focus has meant a laptop, a browser and dmstream's SHARPNESS
figure. This puts that figure on the OLED, so the ring gets peaked with nothing
attached to the camera.

The number alone is not enough to focus by. Sharpness is scene-dependent —
1043 means nothing on its own, and by the time you've read it you've already
turned past the peak. So the screen shows three things:

    the number      what the lens is doing right now
    the peak        the best seen recently, decaying, so it re-learns a scene
    the bar         now as a fraction of peak — full bar is in focus

Peaking a bar is a different job from remembering a number. That's the whole
design.

    python3 dmfocus.py             the meter
    python3 dmfocus.py --test      screen only, no camera
    python3 dmfocus.py --driver sh1106

One owner of the sensor: stop the button rig first.

    sudo systemctl stop dm01
"""

import argparse
import sys
import time
from datetime import datetime
from pathlib import Path

# Every session's verdict, appended. The meter is read with both hands on the
# ring and the terminal scrolling at 10Hz, so the one number that matters is
# gone the moment you look away from it. On disk it survives the session, and
# a run of these is also the record of which ring positions this lens can
# actually reach — which is open question §11 and still unmeasured.
LOG = Path.home() / "dmfocus.log"

# --- wiring ----------------------------------------------------------------
#
# 4-pin I2C module, which is what the 0.96" boards in starter kits are:
#
#     VCC -> pin 1   (3V3)      SDA -> pin 3   (GPIO2)
#     GND -> pin 6   (GND)      SCL -> pin 5   (GPIO3)
#
# 3V3 and not 5V. These modules are marked 3.3-5V and the Pi's I2C lines are
# 3.3V with no level shifting on the header — running the module off 5V puts
# 5V pull-ups on SDA and SCL, straight onto the SoC.
#
# I2C has to be on: `sudo raspi-config` -> Interface -> I2C, or dtparam=i2c_arm=on
# in /boot/firmware/config.txt. Confirm with `i2cdetect -y 1` — the display
# answers at 0x3C, or 0x3D on a board with the address jumper moved.
#
# Also worth setting, in the same file:
#
#     dtparam=i2c_arm_baudrate=400000
#
# The default 100kHz takes ~100ms to push a full 128x64 frame, which caps the
# meter near 8fps before any work is done. At 400kHz it's ~25ms.

I2C_ADDRESSES = (0x3C, 0x3D)

# Matches dmstream so both read the same scene the same way. Small because
# only the Y plane is used and this board has 512MB.
LORES = (320, 240)
MAIN = (640, 480)

TICK = 0.1                # meter refresh, 10Hz
SMOOTH = 0.4              # EMA on the live figure — jitter would make the
                          # last quarter-turn unreadable

# Peak-hold. The peak rises the instant the reading does, and falls only
# slowly, so it survives you turning past it — which is the entire point.
#
# The slow half is deliberately very slow. An earlier 3%/s decay meant that
# standing still at bad focus, the peak walked down to meet the reading in
# about ten seconds and the bar climbed back to full on its own. The meter
# would have said SHARP at whatever the lens happened to be doing. Re-learning
# a scene is triggered by the scene actually changing, below — not by a clock.
PEAK_DECAY = 0.005        # per second, ~2min half-life

# A peak is only a reference once you've been off it. Until the reading has
# fallen well below the best seen, "best so far" is just "the highest number
# yet", which on the way up is every single frame — and a SHARP light that is
# on from the first tick tells you nothing. So: turn until it drops, and only
# then does the bar mean anything.
FOUND_DROP = 0.70         # fall this far below peak and the peak is real
IN_FOCUS = 0.95           # fraction of peak that counts as peaked

# Point it somewhere else and the old peak is meaningless. Brightness is
# already computed and a real scene change nearly always moves it, so it costs
# nothing to watch. This also catches the aperture ring, correctly — opening up
# changes what the peak sharpness even is.
SCENE_CHANGE = 12.0       # levels of mean Y

FLOOR = 8.0               # below this the scene has no detail to focus on and
                          # the bar is noise dressed up as a reading

# The raw figure is a Laplacian standard deviation, which has no units and no
# ceiling — 1043 tells you nothing on its own, and you can't read it off a
# terminal while both hands are on the ring. dmstream already solved this by
# scaling its bar as sharp/26*100, so the same 26 is used here: a reading means
# the same thing on the camera's screen as it does in the browser, which it
# wouldn't if each tool invented its own scale.
#
# 26 is inherited, not measured. If a genuinely sharp frame reads well over 100
# on a real subject, this is the number to correct.
SCALE = 26.0


def score(raw):
    """Raw Laplacian -> 0-100. Clamped, because past focus there is nothing
    useful left to say and an unbounded number just moves about."""
    return min(100.0, 100.0 * raw / SCALE)

FONT_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


# --- the screen ------------------------------------------------------------

class Screen:
    """The OLED, and a stdout fallback.

    Falls back rather than exits: over SSH with no screen wired this still
    reads out, which is how you tell a dead display from a dead meter.
    """

    def __init__(self, driver="ssd1306", address=None):
        self.device = None
        self.big = self.small = None
        try:
            from luma.core.interface.serial import i2c
            from luma.core.render import canvas
            from luma.oled.device import sh1106, ssd1306
            from PIL import ImageFont
        except ImportError as e:
            print(f"  no luma/PIL ({e}) — printing to stdout instead")
            print("  sudo apt install -y python3-luma.oled")
            print("  # or: pip install luma.oled --break-system-packages")
            return

        cls = {"ssd1306": ssd1306, "sh1106": sh1106}[driver]
        self.canvas = canvas

        for addr in ([address] if address else I2C_ADDRESSES):
            try:
                self.device = cls(i2c(port=1, address=addr))
                print(f"  {driver} at 0x{addr:02X}")
                break
            except Exception as e:
                last = e
        if self.device is None:
            print(f"  no display on I2C ({last}) — printing to stdout instead")
            print("  check `i2cdetect -y 1`, and that I2C is enabled")
            return

        try:
            # 34/11 overflowed a 64px panel: the bottom row was drawn at h-6
            # with 8px glyphs and lost its lower half, and the bar ran into it.
            # Measured on the ADA938 13 Aug — 30pt digits are 22px, 10pt text
            # is 7px, and the four rows fit with two pixels to spare.
            self.big = ImageFont.truetype(FONT_PATH, 30)
            self.small = ImageFont.truetype(FONT_PATH, 10)
        except OSError:
            # Bitmap default is tiny and ugly but legible, and a missing font
            # is not a reason to have no meter.
            self.big = self.small = ImageFont.load_default()

    def draw(self, cur, peak, bright, rising, found):
        frac = min(1.0, cur / peak) if peak > FLOOR else 0.0
        peaked = found and peak > FLOOR and frac >= IN_FOCUS

        if self.device is None:
            bar = int(24 * frac)
            print(f"\r  {score(cur):5.1f}/100  [{'#' * bar:<24}]  "
                  f"peak {score(peak):5.1f}  raw {cur:6.1f}  bri {bright:3.0f}  "
                  f"{'SHARP' if peaked else 'turn ' if found else 'seek ':5}",
                  end="", flush=True)
            return

        w, h = self.device.width, self.device.height

        with self.canvas(self.device) as d:
            d.text((0, 0), "FOCUS", font=self.small, fill=255)
            d.text((w - 52, 0), f"PK {score(peak):.0f}", font=self.small, fill=255)

            # The number, right-aligned so the digits don't jump sideways as it
            # crosses 10 and 100 — a moving number is hard to read while your
            # hand is on the ring.
            label = f"{score(cur):.0f}"
            tw = d.textlength(label, font=self.big)
            d.text((w - 14 - tw, 12), label, font=self.big, fill=255)

            # Direction. Turning the ring, the arrow tells you which way you're
            # going before the bar has moved enough to see.
            d.text((w - 11, 22), "^" if rising else "v", font=self.small, fill=255)

            # The bar. Outline always drawn, so an empty bar reads as "no
            # detail" rather than as a screen that has stopped updating.
            y = h - 20
            d.rectangle((0, y, w - 1, y + 7), outline=255, fill=0)
            if frac > 0:
                d.rectangle((1, y + 1, 1 + int((w - 3) * frac), y + 6), fill=255)

            d.text((0, h - 9), f"BRI {bright:.0f}", font=self.small, fill=255)

            # Three states, and the difference matters while you're turning.
            # KEEP GOING — still climbing, the peak isn't behind you yet, and a
            # full bar here only means "best so far". TURN BACK — you've been
            # over the top, so the bar is now a real reading. SHARP — you're on
            # it. Without the first state the meter congratulates you at every
            # position on the way up.
            if peaked:
                d.text((w - 34, h - 9), "SHARP", font=self.small, fill=255)
            elif found:
                d.text((w - 30, h - 9), "TURN", font=self.small, fill=255)
            else:
                d.text((w - 30, h - 9), "SEEK", font=self.small, fill=255)

    def message(self, *lines):
        if self.device is None:
            print("  " + " / ".join(lines))
            return
        with self.canvas(self.device) as d:
            for i, line in enumerate(lines):
                d.text((0, 2 + i * 13), line, font=self.small, fill=255)

    def close(self):
        if self.device is not None:
            # §  the display is off unless required. Leaving a static frame on
            # an OLED is also how you burn it in.
            self.device.clear()
            self.device.hide()


# --- the meter -------------------------------------------------------------

def sharpness(arr, h, w):
    """Variance of the Laplacian on a centre crop of the lores Y plane. Same
    figure as dmstream's, deliberately — the bench tool and the camera's own
    screen have to agree or one of them is lying. Centre crop because focus is
    set on the subject and a busy background would swamp it."""
    y = arr[:h, :w].astype("int16")
    ch, cw = h // 4, w // 4
    c = y[ch:h - ch, cw:w - cw]
    lap = (c[:-2, 1:-1] + c[2:, 1:-1] + c[1:-1, :-2] + c[1:-1, 2:]
           - 4 * c[1:-1, 1:-1])
    return float(lap.std()), float(c.mean())


def test_pattern(screen):
    """Prove the screen before involving the camera. If this doesn't draw,
    nothing after it will, and you'd be debugging the wrong half."""
    screen.message("George", "focus meter", "screen ok")
    time.sleep(2)
    for i in range(41):
        v = i / 40
        screen.draw(cur=1000 * v, peak=1000, bright=128 * v,
                    rising=i < 40, found=True)
        time.sleep(0.05)
    screen.message("test done")
    time.sleep(1)


def main():
    ap = argparse.ArgumentParser(description="George focus meter")
    ap.add_argument("--driver", default="ssd1306", choices=("ssd1306", "sh1106"),
                    help="sh1106 if the image is shifted ~2px or wraps at the edge")
    ap.add_argument("--address", type=lambda s: int(s, 0), default=None)
    ap.add_argument("--test", action="store_true", help="screen only, no camera")
    ap.add_argument("--sweep", type=float, metavar="SECONDS",
                    help="run for SECONDS, then report the best reading seen. "
                         "For judging a lens rather than focusing it — a figure "
                         "refreshing ten times a second can't be read off a "
                         "terminal while both hands are on the ring.")
    args = ap.parse_args()

    screen = Screen(driver=args.driver, address=args.address)

    if args.test:
        try:
            test_pattern(screen)
        finally:
            screen.close()
        return

    import numpy as np                                  # noqa: F401
    from picamera2 import Picamera2

    screen.message("George", "starting")

    cam = Picamera2()
    cam.configure(cam.create_video_configuration(
        main={"size": MAIN},
        lores={"size": LORES, "format": "YUV420"}))
    cam.start()
    time.sleep(1.0)                                     # let exposure settle

    h, w = LORES[1], LORES[0]
    cur = peak = prev = 0.0
    bright = scene = 0.0
    found = False

    # The only control there is with no laptop attached. dmfocus owns the
    # sensor, so the shutter is doing nothing anyway — press it to forget the
    # peak and start reading this scene from scratch.
    button = None
    try:
        from gpiozero import Button
        button = Button(17, pull_up=True, bounce_time=0.05)
    except Exception as e:
        print(f"  note: no shutter button ({e}) — peak resets on scene change only")

    print("\n  SEEK  climbing — keep turning, the peak isn't behind you yet")
    print("  TURN  you've been over the top — come back, the bar means something now")
    print("  SHARP on it")
    print("  press the shutter to re-zero the peak, ctrl-c to stop\n")

    # Highest reading of the whole session, never decayed and never reset by a
    # scene change — the peak on screen is a focusing aid, this is the verdict.
    best = 0.0
    best_at = 0.0
    started = time.monotonic()

    try:
        last = time.monotonic()
        while True:
            if args.sweep and time.monotonic() - started > args.sweep:
                break
            try:
                raw, bright = sharpness(cam.capture_array("lores"), h, w)
            except Exception as e:
                screen.message("SENSOR", "read failed", str(e)[:20])
                time.sleep(1.0)
                continue

            now = time.monotonic()
            dt, last = now - last, now

            cur = raw if cur == 0 else cur + SMOOTH * (raw - cur)

            # A new scene, or the shutter pressed: the old peak describes
            # something you are no longer pointing at.
            if scene == 0 or abs(bright - scene) > SCENE_CHANGE or (
                    button is not None and button.is_pressed):
                scene, peak, found = bright, cur, False

            # Decay first, then admit the new reading, so a genuine peak is
            # never shaved by the same tick that recorded it.
            peak = max(peak * (1 - PEAK_DECAY * dt), cur)

            if not found and peak > FLOOR and cur < FOUND_DROP * peak:
                found = True

            if cur > best:
                best, best_at = cur, now - started

            rising = cur >= prev
            prev = cur

            screen.draw(cur, peak, bright, rising, found)
            time.sleep(TICK)
    except KeyboardInterrupt:
        pass
    finally:
        if button is not None:
            button.close()
        cam.stop()
        cam.close()
        screen.close()

        # The verdict on the lens, not on the focus. A sweep that never gets
        # near SCALE means no ring position resolved anything — which is the
        # optics or the subject, and no amount of turning will fix either.
        print(f"\n\n  best {score(best):5.1f}/100   (raw {best:.1f}, "
              f"{best_at:.0f}s in)")
        try:
            with LOG.open("a") as f:
                f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S}  "
                        f"best {score(best):6.1f}/100  raw {best:8.2f}  "
                        f"bri {bright:5.1f}  "
                        f"{time.monotonic() - started:5.0f}s\n")
        except OSError:
            pass                        # a lost log is not worth a crash

        if best < SCALE * 0.25:
            print("  never came close to focus. Either the lens can't reach it")
            print("  — check the C/CS adapter ring is out — or the subject has")
            print("  no edges to find. Point it at text about 2m away and retry.")
        elif best < SCALE:
            print("  soft. Focus is somewhere near but the ring didn't reach it.")
        else:
            print("  sharp. That ring position is the one.")


if __name__ == "__main__":
    main()
