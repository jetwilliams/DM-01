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
OSD_BIG = 36                # first line of fault screens (NO CARD)

W, H = 240, 280

# OSD inset from the panel edge. The Whisplay's corners are rounded (~20 px
# radius per the library), so text sits clear of them.
MARGIN = 14

# Preview rotation, degrees counter-clockwise (PIL's convention): 0, 90, 180
# or 270. The sensor sits sideways in the Whisplay stack, so this will
# probably end up 90 or 270 once we know which way up the owner holds it. The 4:3
# frame is scaled to fit whatever's left of the panel and keeps its shape,
# so what's on the screen is what's on the card.
ROTATE = 180    # undoes capture.py's SENSOR_TURN, so the screen is unchanged

# How the panel itself is held. 0 = portrait (240 wide, 280 tall). 270 = the
# camera turned to the left so the screen reads landscape (280 wide, 240
# tall): everything — preview and OSD — is laid out landscape and turned
# onto the panel at the last step. If it comes out upside down, use 90.
#
# SETTING. 7 Dec: the body is held upright now, so the panel reads portrait:
# 0. Was 90 (landscape) before that. 180 is the other way up.
PANEL = 0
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
# Two short rising tones when the Bluetooth remote connects (7 Dec).
CONNECT_WAV = Path(__file__).with_name("connect.wav")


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
        self._play(SHUTTER_WAV)

    def chime(self):
        """Remote connected: the next press will fire."""
        self._play(CONNECT_WAV)

    def _play(self, wav):
        if self._card is None or not wav.exists():
            return
        try:
            subprocess.Popen(["aplay", "-q", "-D", f"plughw:CARD={self._card}",
                              str(wav)],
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


# The preview is drawn in numpy, not PIL: a 256-entry grey->RGB565 table, a
# nearest-neighbour index map built once, and np.rot90 onto the panel. PIL is
# only used for the OSD text, and only when the text changes.
GREY565 = np.array([((v >> 3) << 11) | ((v >> 2) << 5) | (v >> 3)
                    for v in range(256)], dtype=">u2")
WHITE565 = np.array(0xFFFF, dtype=">u2")
TRACK565 = GREY565[60]

# Focus bar: a thin line along the top black border, white fill = live
# sharpness as a fraction of the recent peak. Full width means you're on it.
BAR_Y, BAR_H = 6, 3

BOOT_IMAGE = Path(__file__).with_name(
    "boot-280x240.png" if PANEL in (90, 270) else "boot-240x280.png")


class Screen:
    """dmfocus.Screen's job, on the colour LCD. Same message() / draw() /
    close() and a non-None .device, so capture.py treats it the same way.

    The live mono preview from the 320x240 lores stream, as large as fits,
    a focus bar in the top border, and frames left / battery / DEV as an OSD
    in the bottom-left corner.
    """

    wants_frame = True      # capture.py passes the lores Y plane to draw()

    def __init__(self, board):
        self._board = board
        self._b = board.board
        self.device = self._b
        self.osd = ImageFont.truetype(MONO, OSD_SIZE)
        self.big = ImageFont.truetype(MONO, OSD_BIG)
        self.status_line = ""
        self._osd_key = None
        self._osd_patch = None
        self._map = None
        self._canvas = np.zeros((CH, CW), dtype=">u2")

    def battery_text(self):
        bat = getattr(self._board, "battery", None)
        return bat.text() if bat else ""

    def _push_array(self, canvas):
        """canvas is (CH, CW) big-endian RGB565, laid out the way it's held."""
        if PANEL:
            canvas = np.rot90(canvas, PANEL // 90)
        self._b.draw_image(0, 0, W, H, np.ascontiguousarray(canvas).tobytes())

    def _push(self, img):
        a = np.asarray(img.convert("RGB"), dtype=np.uint16)
        v = (((a[..., 0] >> 3) << 11) | ((a[..., 1] >> 2) << 5)
             | (a[..., 2] >> 3)).astype(">u2")
        self._push_array(v)

    def _osd(self, d, xy, text, anchor="la", font=None):
        """White text on a solid black box: classic camera OSD."""
        font = font or self.osd
        l, t, r, b = d.textbbox(xy, text, font=font, anchor=anchor)
        d.rectangle((l - OSD_PAD, t - OSD_PAD, r + OSD_PAD, b + OSD_PAD), fill=SHADOW)
        d.text(xy, text, font=font, fill=WHITE, anchor=anchor)

    def boot(self):
        """Black, with the white JW mark centred. Up from the moment the panel
        is, until the first preview frame replaces it."""
        img = Image.new("RGB", (CW, CH), (0, 0, 0))
        try:
            mark = Image.open(BOOT_IMAGE).convert("RGB")
            if mark.size != (CW, CH):
                mark.thumbnail((CW, CH))
            img.paste(mark, ((CW - mark.width) // 2, (CH - mark.height) // 2))
        except OSError:
            d = ImageDraw.Draw(img)
            d.text((CW // 2, CH // 2), "George", font=self.osd, fill=WHITE, anchor="mm")
        self._push(img)

    def message(self, *lines):
        """Fault screens: plain OSD lines, top-left, on black.
        message("") is a blank panel, the shutter's viewfinder blackout."""
        if not (lines and lines[0]):
            self._canvas[:] = 0
            self._push_array(self._canvas)
            return
        img = Image.new("RGB", (CW, CH), (0, 0, 0))
        d = ImageDraw.Draw(img)
        self._osd(d, (MARGIN, MARGIN + 6), lines[0].upper(), font=self.big)
        y = MARGIN + 6 + OSD_BIG + 8
        for line in lines[1:]:
            self._osd(d, (MARGIN, y), line.upper())
            y += 18
        self._push(img)

    def darkroom(self, done, total, frac, left, finished=False):
        """On charge: DEVELOPING, the count, one bar for the whole batch and
        the time left. Black and white, centred, nothing else."""
        img = Image.new("RGB", (CW, CH), (0, 0, 0))
        d = ImageDraw.Draw(img)
        cx = CW // 2
        d.text((cx, CH // 2 - 52), "DEVELOPED" if finished else "DEVELOPING",
               font=self.osd, fill=WHITE, anchor="mm")
        count = f"{total}" if finished else f"{min(done + 1, total)} / {total}"
        d.text((cx, CH // 2 - 8), count, font=self.big, fill=WHITE, anchor="mm")
        x0, x1, y = MARGIN + 10, CW - MARGIN - 10, CH // 2 + 30
        d.rectangle((x0, y, x1, y + 5), fill=(60, 60, 60))
        part = (done + frac) / total if total else 1.0
        d.rectangle((x0, y, x0 + int((x1 - x0) * part), y + 5), fill=WHITE)
        mins = int(left // 60)
        eta = ("ALL DONE" if finished else
               f"{mins} MIN LEFT" if mins >= 1 else "UNDER A MINUTE")
        d.text((cx, y + 26), eta, font=self.osd, fill=WHITE, anchor="mm")
        self._push(img)

    def _build_map(self, h, w):
        """Row and column indices that fit an h x w frame into the canvas,
        4:3 kept, centred. Built once."""
        if ROTATE in (90, 270):
            h, w = w, h
        s = min(CW / w, CH / h)
        fw, fh = int(w * s), int(h * s)
        rows = (np.arange(fh) * h // fh).astype(np.intp)
        cols = (np.arange(fw) * w // fw).astype(np.intp)
        y0, x0 = (CH - fh) // 2, (CW - fw) // 2
        self._map = (rows, cols, y0, x0, fh, fw)

    def _osd_strip(self, text):
        """The status line, black box and all, as a cached RGB565 patch,
        rebuilt only when the text changes."""
        if text == self._osd_key:
            return self._osd_patch
        self._osd_key = text
        if not text:
            self._osd_patch = None
            return None
        img = Image.new("RGB", (CW, CH), (0, 0, 0))
        d = ImageDraw.Draw(img)
        xy = (MARGIN, CH - MARGIN - 6)
        l, t, r, b = d.textbbox(xy, text, font=self.osd, anchor="ld")
        box = (l - OSD_PAD, t - OSD_PAD, r + OSD_PAD, b + OSD_PAD)
        d.text(xy, text, font=self.osd, fill=WHITE, anchor="ld")
        x0, y0, x1, y1 = (max(0, int(v)) for v in box)
        a = np.asarray(img, dtype=np.uint16)[y0:y1 + 1, x0:x1 + 1]
        v = (((a[..., 0] >> 3) << 11) | ((a[..., 1] >> 2) << 5)
             | (a[..., 2] >> 3)).astype(">u2")
        self._osd_patch = (y0, x0, v)
        return self._osd_patch

    def draw(self, cur=0, peak=0, bright=0, rising=False, found=False, y=None):
        c = self._canvas
        c[:] = 0
        if y is not None:
            if ROTATE:
                y = np.rot90(y, ROTATE // 90)
            if self._map is None:
                self._build_map(*y.shape)
            rows, cols, y0, x0, fh, fw = self._map
            c[y0:y0 + fh, x0:x0 + fw] = GREY565[y[rows[:, None], cols[None, :]]]
        if peak > 0:
            span = CW - 2 * MARGIN
            fill = int(span * min(1.0, cur / peak))
            c[BAR_Y:BAR_Y + BAR_H, MARGIN:MARGIN + span] = TRACK565
            c[BAR_Y:BAR_Y + BAR_H, MARGIN:MARGIN + fill] = WHITE565
        patch = self._osd_strip(self.status_line)
        if patch is not None:
            py, px, v = patch
            c[py:py + v.shape[0], px:px + v.shape[1]] = v
        self._push_array(c)

    def close(self):
        # Blank and dark. A panel still showing a reading after the rig has
        # stopped is the camera lying about being alive.
        try:
            self._b.fill_screen(0)
            self._b.set_backlight(0)
        except Exception:
            pass
