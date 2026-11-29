"""dmwhisplay — the camera's face, on the PiSugar Whisplay HAT.

Replaces three things from the breadboard rig, all of which the Whisplay now
sits on top of:

    the shutter     button between GPIO17 and ground, internal pull-up
                    -> the Whisplay button, GPIO17, ACTIVE HIGH (the HAT has
                       its own pull-down). Pulling it up would fight that.
    the status LED  GPIO27 via 330R
                    -> the Whisplay RGB LED (GPIO25/24/23, active low).
                       GPIO27 is the LCD's DC line now — drive it and the
                       screen fills with garbage.
    the OLED        ADA938 on I2C
                    -> the 240x280 colour LCD on SPI0.

One object owns the board, so exactly one thing claims each pin. Everything
the library offers that would cost CPU on a 3A+ is turned off:

  - the backlight's software PWM (a Python thread toggling a pin at 1 kHz)
    -> plain on/off;
  - the RGB LED's three 100 Hz PWM threads -> plain on/off per channel.

What's left is the library's own 5 ms button poll, plus one SPI frame per
screen update (~20 ms at 240x280).

`whisplay.py` beside this file is PiSugar's runtime/whisplay.py, vendored
unchanged from github.com/PiSugar/Whisplay at 7369751 (Apache-2.0).

Needs: SPI on (dtparam=spi=on), python3-spidev, python3-libgpiod, and dm01 in
the spi + gpio groups — all true on dm01 since 23 Nov. The audio driver is
not needed and isn't installed.
"""

import subprocess
import threading
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import dmfocus
from whisplay import WhisplayBoard

# OSD: small white mono text on a solid black box, sitting in the corner
# over the picture the way a camcorder's overlay does. No colour, no rules, no
# letter-spacing (the owner, 23 Nov: the orange/tracked splash was out).
MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
OSD_SIZE = 14
WHITE = (255, 255, 255)
SHADOW = (0, 0, 0)          # the box behind OSD text
OSD_PAD = 3
OSD_BIG = 36                # first line of boot/fault screens (DM-01)

W, H = 240, 280

# OSD inset from the panel edge. The Whisplay's corners are rounded (~20 px
# radius per the library), so text sits clear of them.
MARGIN = 14

# Preview rotation, degrees counter-clockwise (PIL's convention): 0, 90, 180
# or 270. The sensor sits sideways in the Whisplay stack, so this will
# probably end up 90 or 270 once we know which way up the owner holds it. The 4:3
# frame is scaled to fit whatever's left of the panel and keeps its shape,
# so what's on the screen is what's on the card.
ROTATE = 0

# How the panel itself is held. 0 = portrait (240 wide, 280 tall). 270 = the
# camera turned to the left so the screen reads landscape (280 wide, 240
# tall): everything — preview and OSD — is laid out landscape and turned
# onto the panel at the last step. If it comes out upside down, use 90.
PANEL = 90
CW, CH = (H, W) if PANEL in (90, 270) else (W, H)   # canvas we draw on

# Pattern colour per state, (r, g, b) as on/off. Patterns themselves (the
# timing) stay in led.py, so the vocabulary is unchanged — only the light is
# new, and colour makes the panics readable without counting.
COLOURS = {
    "READY": (0, 1, 0),
    "BUSY": (1, 1, 0),
    "CARD_FULL": (1, 0, 0),
    "WRITE_FAIL": (1, 0, 0),
}
BLIP = (1, 1, 1)

# Ignore a second press inside this window. The button measured clean on
# 23 Nov (23 presses, 23 counts), so this is insurance, not a fix.
LOCKOUT = 0.15


# The shutter sound: a generated two-part mechanical click (no sample
# licensing), 140 ms, 48 kHz stereo. Played by Board.click().
SHUTTER_WAV = Path(__file__).with_name("shutter.wav")


def sound_card():
    """ALSA card id for the Whisplay codec, or None. Needs `dtparam=i2s=on` +
    `dtoverlay=wm8960-soundcard` in config.txt. The Pi kernel already ships
    snd-soc-wm8960, so PiSugar's driver build isn't needed."""
    try:
        for line in Path("/proc/asound/cards").read_text().splitlines():
            if "[" in line and any(k in line.lower() for k in
                                   ("wm8960", "whisplay", "es8389")):
                return line.split("[", 1)[1].split("]", 1)[0].strip()
    except OSError:
        pass
    return None


class Battery:
    """PiSugar 3 Plus charge level, read over I2C, smoothed.

    Register map, measured on this board 23 Nov (not from a datasheet):
        0x2A  charge, percent (0x47 = 71% when the LEDs showed 3 of 4)
        0x22  cell voltage, mV, high byte  } 0x0EAE = 3758 mV
        0x23  cell voltage, mV, low byte   }

    The raw percent is computed from voltage under load, so it swings ~20
    points in seconds as the Pi works. It's read every 5 s into a slow
    average, about a minute to settle, so the OSD doesn't jitter.

    Needs I2C at the default 100 kHz. At 400 kHz (the old OLED setting) the
    PiSugar doesn't answer at all.
    """

    ADDR, PERCENT = 0x57, 0x2A
    PERIOD, ALPHA = 5.0, 0.08

    def __init__(self):
        self.percent = None
        self._stop = threading.Event()
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        try:
            from smbus2 import SMBus
            bus = SMBus(1)
        except Exception:
            return                      # no PiSugar, no percent: OSD omits it
        while not self._stop.is_set():
            try:
                raw = bus.read_byte_data(self.ADDR, self.PERCENT)
                if 0 <= raw <= 100:
                    p = self.percent
                    self.percent = raw if p is None else p + self.ALPHA * (raw - p)
            except OSError:
                pass                    # a missed read just keeps the last value
            self._stop.wait(self.PERIOD)

    def text(self):
        return "" if self.percent is None else f"{round(self.percent)}%"

    def close(self):
        self._stop.set()


def rgb565(img):
    a = np.asarray(img, dtype=np.uint16)
    v = ((a[..., 0] >> 3) << 11) | ((a[..., 1] >> 2) << 5) | (a[..., 2] >> 3)
    return v.astype(">u2").tobytes()


def rgb565_grey(y):
    """Fast path for the preview: one channel in, RGB565 grey out."""
    y = y.astype(np.uint16)
    v = ((y >> 3) << 11) | ((y >> 2) << 5) | (y >> 3)
    return v.astype(">u2").tobytes()


class Board:
    def __init__(self):
        b = WhisplayBoard()
        self.board = b

        # RGB: stop the three PWM threads (stop() leaves each line HIGH = off)
        # and drive the lines directly. Active low.
        for pwm in (b.red_pwm, b.green_pwm, b.blue_pwm):
            pwm.stop()
        self._rgb = [b._gpio_lines[p] for p in (b.RED_PIN, b.GREEN_PIN, b.BLUE_PIN)]

        # Backlight: simple switch. set_backlight_mode(False) stops the 1 kHz
        # PWM thread; set_backlight(100) then drives it LOW, which is on.
        b.set_backlight_mode(False)
        b.set_backlight(100)

        self.status = Status(self)
        self.screen = Screen(self)
        self._card = sound_card()
        self.battery = Battery()

    def rgb(self, r, g, b):
        for line, on in zip(self._rgb, (r, g, b)):
            line.set_value(0 if on else 1)

    def click(self):
        """The shutter sound. Fire-and-forget: aplay runs as its own process,
        so the capture path never waits on audio. Silent if the sound card
        isn't up. The camera must not depend on its speaker any more than on
        its screen."""
        if self._card is None or not SHUTTER_WAV.exists():
            return
        try:
            subprocess.Popen(["aplay", "-q", "-D", f"plughw:CARD={self._card}",
                              str(SHUTTER_WAV)],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            pass

    def on_press(self, callback):
        last = [0.0]

        def pressed():
            now = time.monotonic()
            if now - last[0] < LOCKOUT:
                return
            last[0] = now
            callback()

        self.board.on_button_press(pressed)

    def close(self):
        try:
            self.battery.close()
            self.status.close()
            self.screen.close()
        finally:
            self.board.cleanup()


class Status:
    """led.Status, on the RGB LED. Same set() / blip() / close() and the same
    pattern lists from led.py, so capture.py's calls don't change."""

    def __init__(self, board):
        self._board = board
        self._stop = threading.Event()
        self._thread = None
        self.pattern = None

    def _colour(self, pattern):
        import led
        for name, colour in COLOURS.items():
            if getattr(led, name) is pattern:
                return colour
        return (1, 1, 1)

    def set(self, pattern):
        if pattern is self.pattern:
            return
        self._halt()
        self.pattern = pattern
        self._stop = threading.Event()
        self._thread = threading.Thread(
            target=self._run, args=(pattern, self._colour(pattern), self._stop),
            daemon=True)
        self._thread.start()

    def blip(self, seconds=0.02):
        resume = self.pattern
        self._halt()
        self.pattern = None
        self._board.rgb(*BLIP)
        time.sleep(seconds)
        self._board.rgb(0, 0, 0)
        if resume:
            self.set(resume)

    def _run(self, pattern, colour, stop):
        while not stop.is_set():
            for on, off in pattern:
                self._board.rgb(*colour)
                if stop.wait(on):
                    break
                self._board.rgb(0, 0, 0)
                if stop.wait(off):
                    break
        self._board.rgb(0, 0, 0)

    def _halt(self):
        if self._thread is not None:
            self._stop.set()
            self._thread.join(timeout=1.0)
            self._thread = None

    def close(self):
        self._halt()
        self._board.rgb(0, 0, 0)


class Screen:
    """dmfocus.Screen's job, on the colour LCD. Same message() / draw() /
    close() and a non-None .device, so capture.py treats it the same way.

    Just the picture: the live mono preview from the 320x240 lores stream, as
    large as fits, with frames left and DEV as an OSD overlay in the bottom-left corner.

    The focus meter (number, bar, SEEK/TURN/SHARP) was dropped from the screen
    on 23 Nov at the owner's call. It was built for a 128x64 OLED that couldn't show
    the picture, and now that the screen shows the picture, the picture is the
    focus check. The figure is still computed and still goes into every
    frame's journal line.
    """

    wants_frame = True      # capture.py passes the lores Y plane to draw()

    def __init__(self, board):
        self._board = board
        self._b = board.board
        self.device = self._b
        self.osd = ImageFont.truetype(MONO, OSD_SIZE)
        self.big = ImageFont.truetype(MONO, OSD_BIG)
        self.status_line = ""

    def battery_text(self):
        bat = getattr(self._board, "battery", None)
        return bat.text() if bat else ""

    def _push(self, img):
        if PANEL:
            img = img.rotate(PANEL, expand=True)
        self._b.draw_image(0, 0, W, H, rgb565(img))

    def _osd(self, d, xy, text, anchor="la", font=None):
        """White text on a solid black box: classic camera OSD."""
        font = font or self.osd
        l, t, r, b = d.textbbox(xy, text, font=font, anchor=anchor)
        d.rectangle((l - OSD_PAD, t - OSD_PAD, r + OSD_PAD, b + OSD_PAD), fill=SHADOW)
        d.text(xy, text, font=font, fill=WHITE, anchor=anchor)

    def message(self, *lines):
        """Boot and fault screens: plain OSD lines, top-left, on black.
        message("") is a blank panel, the shutter's viewfinder blackout."""
        img = Image.new("RGB", (CW, CH), (0, 0, 0))
        if lines and lines[0]:
            d = ImageDraw.Draw(img)
            # First line big (DM-01, NO CARD), the rest small underneath.
            self._osd(d, (MARGIN, MARGIN + 6), lines[0].upper(), font=self.big)
            y = MARGIN + 6 + OSD_BIG + 8
            for line in lines[1:]:
                self._osd(d, (MARGIN, y), line.upper())
                y += 18
        self._push(img)

    def draw(self, cur=0, peak=0, bright=0, rising=False, found=False, y=None):
        # The focus arguments are still passed by capture.py and deliberately
        # unused here (see the class docstring).
        img = Image.new("RGB", (CW, CH), (0, 0, 0))
        if y is not None:
            p = Image.fromarray(y[:240, :320])
            if ROTATE:
                p = p.rotate(ROTATE, expand=True)
            # Fit inside the area above the strip, keeping 4:3 / 3:4.
            aw, ah = CW, CH
            s = min(aw / p.width, ah / p.height)
            size = (int(p.width * s), int(p.height * s))
            p = p.resize(size, Image.BILINEAR)
            img.paste(p.convert("RGB"), ((aw - size[0]) // 2, (ah - size[1]) // 2))
        d = ImageDraw.Draw(img)
        if self.status_line:
            self._osd(d, (MARGIN, CH - MARGIN - 6), self.status_line, anchor="ld")
        self._push(img)

    def close(self):
        # Blank and dark. A panel still showing a reading after the rig has
        # stopped is the camera lying about being alive.
        try:
            self._b.fill_screen(0)
            self._b.set_backlight(0)
        except Exception:
            pass
