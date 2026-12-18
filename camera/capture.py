#!/usr/bin/env python3
"""Phase 0 rig — press thing, file on card.

§11: "One weekend. Pi, HQ camera, power bank, button on a jumper wire, all
taped to a board." This is that and no more. No half-press, no armed state,
no haptic — Phase 4 owns those. The one thing it carries early is the loud
full-card and write-fail behaviour, because §6 says to build that in Phase 0
rather than at the end, and the failure it prevents is exactly this one:
shoot all afternoon, come home to nothing.

Every frame's exposure metadata is printed. Phase 0's real output isn't the
photographs — it's knowing what the sensor actually did.

    python3 capture.py
"""

import os
import re
import shutil
import signal
import struct
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

from libcamera import Transform, controls
from picamera2 import Picamera2

import dmfocus
import dmlook
import dmwhisplay
import led

# --- focus -----------------------------------------------------------------

# §11's answer to "how do I focus in the street". Stopping the rig to run a
# focus tool is a bench move: it needs SSH, which is the one thing this camera
# exists to do without. So the meter lives here, in the process that already
# owns the sensor, and the shutter stays live the whole time it's running.
#
# The still configuration gains a second, tiny stream. The sensor is already
# running continuously for the shutter, so the frames are being produced either
# way — this only asks the ISP to hand back a downscaled copy of each one.
FOCUS_LORES = (360, 240)    # 3:2, the shape of the frame, or the preview stretches

# sharpness() and score() come from dmfocus rather than being written again
# here, for exactly the reason dmlook is shared with dmstream: two copies of
# a number drift, and then the figure on the camera's screen stops meaning what
# the same figure means in the browser.
focus = {"score": 0.0, "peak": 0.0, "bright": 0.0, "found": False}

# A message that briefly takes over the top line — the shutter confirmation,
# and errors. Set from the capture path, rendered by the focus thread, so the
# panel has exactly one writer and the shutter never blocks on a slow bus.
notice = {"text": "", "until": 0.0}

# Prints are made on charge, not after each shot (see the darkroom section).
# Each one runs as its own niced process: python3 dmlook.py NEGATIVE PRINT.
DEVELOP_CMD = ["nice", "-n", "10", sys.executable,
               str(Path(__file__).with_name("dmlook.py"))]


def say(text, seconds=1.5):
    notice.update(text=text[:16], until=time.monotonic() + seconds)


VERSION = "V2.4"


def open_display():
    """LEGACY — the ADA938 OLED path, from before the Whisplay (23 Nov). Not
    called any more: GPIO17/27 now belong to the Whisplay, see dmwhisplay.py.
    Kept so the old rig can be rebuilt; delete once the Whisplay has proved
    itself.

    The panel, if one is wired. Absent, the rig runs exactly as before — the
    camera must not depend on its own screen being present, or one loose jumper
    turns a working camera into a brick.

    Opened first thing, before the sensor. Picamera2 takes several seconds to
    come up at 4056x3040, and through all of it the only evidence the camera is
    alive would otherwise be an unlit LED. The boot screen is that evidence,
    and it is also how you know the card mounted and the rig started at all.

    The ADA938 OLED, since 13 Aug — dmfocus.Screen rather than dmlcd, which
    was written for a panel that was never wired and never proved. Screen is
    shared with the standalone meter for the same reason sharpness() is: two
    renderings of one reading drift, and then the camera and the bench tool
    disagree about what the number looks like.

    Returns None rather than a stdout-printing Screen when no panel answers.
    Screen falls back to printing so a meter run over SSH still reads out, and
    that is right there and wrong here — under systemd it would put five lines
    a second into the journal forever."""
    try:
        screen = dmfocus.Screen()          # probes 0x3C then 0x3D
        if screen.device is None:
            print("  no display on I2C — running headless")
            return None
        screen.message("George", "prototype " + VERSION)
        return screen
    except Exception as e:
        print(f"  no display ({e}) — running headless")
        return None


# Preview pacing. At full 12MP the sensor delivers a frame every ~100 ms, so
# capture_array() itself sets the rate (~10 fps); the budget only stops the
# loop spinning if frames ever arrive faster.
FRAME_BUDGET = 0.05

# Sharpness every Nth preview frame (~5 Hz). The bar doesn't need more, and
# it leaves the CPU to the shutter and the developer.
FOCUS_EVERY = 2


def focus_loop(cam, screen):
    """Runs for the life of the rig. Deliberately not gated on a mode or a
    button — a focus reading you have to switch on is one you won't have at the
    moment you need it, and there is no way to switch anything on in the street.

    This is also the display thread. Same loop, because the only thing the
    panel shows continuously is what this loop computes."""
    h, w = FOCUS_LORES[1], FOCUS_LORES[0]
    cur = peak = prev = 0.0
    last = time.monotonic()
    n = 0
    status_at, status = 0.0, ""
    wants_frame = getattr(screen, "wants_frame", False)
    while True:
        start = time.monotonic()
        try:
            if screen is not None and darkroom_showing():
                # On charge with frames to develop: the darkroom screen, ~4 Hz,
                # and no preview frames, so the developer gets the CPU.
                if dark["active"]:
                    screen.darkroom(*darkroom_progress())
                else:
                    screen.darkroom(dark["done"], dark["done"], 0, 0, finished=True)
                time.sleep(0.25)
                continue
            arr = cam.capture_array("lores")
            now = time.monotonic()
            if n % FOCUS_EVERY == 0:
                raw, bright = dmfocus.sharpness(arr, h, w)
                dt, last = now - last, now
                cur = raw if cur == 0 else cur + dmfocus.SMOOTH * (raw - cur)
                peak = max(peak * (1 - dmfocus.PEAK_DECAY * dt), cur)
                found = focus["found"]
                if not found and peak > dmfocus.FLOOR and cur < dmfocus.FOUND_DROP * peak:
                    found = True
                focus.update(score=dmfocus.score(cur), peak=dmfocus.score(peak),
                             bright=bright, found=found)
            n += 1

            if screen is not None:
                if wants_frame and now - status_at > 1.0:
                    status_at = now
                    q = dark["pending"]
                    bat = screen.battery_text() if hasattr(screen, "battery_text") else ""
                    status = (f"[{frames_left()}]" + (f"  {bat}" if bat else "")
                              + (f"  DEV {q}" if q else ""))
                    screen.status_line = status
                if now < notice["until"]:
                    # The shutter blackout, and the panics. A notice owns the
                    # whole panel for its moment rather than sharing a line
                    # with the picture.
                    screen.message(notice["text"])
                else:
                    kw = {"y": arr[:h, :w]} if wants_frame else {}
                    # No focus bar (peak 0): it was V1's manual-lens aid, and
                    # with autofocus there's nothing to turn.
                    screen.draw(cur=cur, peak=0, bright=focus["bright"],
                                rising=cur > prev, found=focus["found"], **kw)
            prev = cur
        except Exception as e:
            # A dropped preview frame, or a panel that has come unplugged, must
            # never touch the shutter. This thread is an instrument; the camera
            # keeps working without it. Logged at most every 10 s.
            if time.monotonic() - focus.get("err_at", 0) > 10:
                focus["err_at"] = time.monotonic()
                print(f"  preview error: {type(e).__name__}: {e}")
            time.sleep(0.1)
        left = FRAME_BUDGET - (time.monotonic() - start)
        if left > 0:
            time.sleep(left)

# --- wiring ----------------------------------------------------------------

# Since 23 Nov the shutter is the Whisplay button (GPIO17, active high) and the
# status light is its RGB LED — both owned by dmwhisplay.Board. Nothing here
# touches GPIO17 or GPIO27 directly any more: GPIO27 is the LCD's DC line now,
# and the old pull-up on GPIO17 would fight the HAT's pull-down.

# A FAT32 partition of its own, mounted by /etc/fstab. Not a folder in $HOME —
# home is on ext4, which Mac and Windows cannot read, so photos written there
# are invisible the moment you pull the card. This partition is the whole point:
# the card reads as an ordinary camera card on any machine.
PHOTOS = Path("/photos")

# V2's own folder on the card (owner, 5 Dec): V2/ for prints, V2/FLAT/ for
# negatives. V1's frames sit in V1/ beside it.
ROLL = PHOTOS / "V2"

# Since V2 the shutter writes the ungraded negative straight to the card as
# FLAT/GEORGE_NNNN_FLAT.jpg, and the black-and-white print GEORGE_NNNN.jpg is made
# later, on charge (owner, 29 Nov: shoot now, develop at home). The negative is
# also the dataset copy, so framing matches the print pixel for pixel. The look
# is still the camera's: prints are made by the same dmlook and look-imx708.json.
FLAT = ROLL / "FLAT"

# V2.0's scratch folder. Only read at start, to move any leftover negatives
# into FLAT/ so they get developed like any other.
SCRATCH = Path("/var/tmp/dm01")

# Panic below this. ~40 frames of headroom at §6's 4–8MB per frame, which is
# enough to notice the LED and still finish what you're pointing at.
LOW_SPACE_MB = 250


# --- the sensor ------------------------------------------------------------

# Camera Module 3 (imx708).

# 3:2, like the Ricoh GR and 35 mm film (owner, 5 Dec). The sensor's full
# 4608 x 2592 mode with the sides trimmed by the ISP (ScalerCrop below), so
# 3888 x 2592 comes out with no scaling.
SENSOR_MODE = (4608, 2592)
CAPTURE_SIZE = (3888, 2592)

# The module sits upside down in the mount (5 Dec), so the frame is turned
# 180 degrees in the sensor itself (no cost). dmwhisplay.ROTATE turns the
# preview back by the same amount.
SENSOR_TURN = Transform(hflip=1, vflip=1)

# ISO 1600 (16x gain) everywhere, like V1, so the grain is in every frame.
# Only in sun, once the shutter is at its fastest, does the gain come down,
# as far as the scene needs (owner, 8 Dec: "darker shots stay the same ...
# bring the brightness down on the SUN SHOTS").
# At this full-resolution mode the sensor's fastest shutter is 1/4762 s
# (210 us; asked for 100 us it gives 210, measured 8 Dec). The table used to
# say 26 us, so in sun the exposure asked for a shutter the sensor couldn't
# give, never lowered the gain, and frames came out 2-3 stops too bright.
# From the brightest scene up: gain rises to 16x at 1/4762 s, then the
# shutter slows at 16x. Anything slower than 1/4762 s is exactly as before.
ISO_RANGE = (1.12, 16.0)            # analogue gain: sensor minimum to ~ISO 1600
SHUTTER_FASTEST = 210               # microseconds, the sensor's limit in this mode
SHUTTER_SLOWEST = 66666             # 1/15 s, as libcamera's own table
TUNING = "imx708.json"


def tuning():
    """The CM3's tuning file with the exposure table above in every mode."""
    t = Picamera2.load_tuning_file(TUNING)
    agc = Picamera2.find_tuning_algo(t, "rpi.agc")
    for ch in agc.get("channels", [agc]):
        for mode in ch["exposure_modes"].values():
            mode["shutter"] = [SHUTTER_FASTEST, SHUTTER_FASTEST, SHUTTER_SLOWEST]
            mode["gain"] = [ISO_RANGE[0], ISO_RANGE[1], ISO_RANGE[1]]
    return t

CONTROLS = {
    # Always focusing; the button only shoots and never waits for focus
    # (owner, 4 Dec).
    "AfMode": controls.AfModeEnum.Continuous,
    "AfSpeed": controls.AfSpeedEnum.Fast,
    "AfRange": controls.AfRangeEnum.Normal,

    # The 3:2 crop: centred, full height.
    "ScalerCrop": (360, 0, 3888, 2592),

    # Exposure as V1 shot (owner, 5 Dec), with gain set by the ISO range
    # above rather than fixed at 16x.
    "ExposureValue": -0.67,

    # White balance locked to V1's numbers, so the B&W mix matches V1.
    "AwbEnable": False,
    "ColourGains": (2.4, 1.6),      # (red, blue)

    # Kept in colour; dmlook makes the B&W in development, so a frame stays
    # re-gradeable.
    "Saturation": 1.0,

    # "The ISP's denoise is the enemy of everything here."
    "NoiseReductionMode": 0,
}

# A cap near 1/125. The 4608 x 2592 mode reads out at ~14 fps, so libcamera
# clamps this up to the mode minimum; applied anyway, separately, so a
# rejection doesn't take the rig down.
SHUTTER_CAP = {"FrameDurationLimits": (8000, 8000)}

# libcamera's AfState numbers. LensPosition is in dioptres: 1 / distance in
# metres, so 0.5 = 2 m and 0 = infinity.
AF_STATE = {0: "idle", 1: "scanning", 2: "focused", 3: "failed"}


# HQ camera (imx477), back in "for now" (owner, 11 Dec). Picked up at start
# from what the Pi reports, so refitting the CM3 needs no code change. Full
# 4056 x 3040 mode, 3:2 by trimming top and bottom: 4056 x 2704, no scaling.
# No autofocus, the HQ lens is focused by hand. Fastest shutter in this mode
# measured 110 us on 11 Dec; gain 1.0 to 22x, kept to 16x for ISO 1600 as V2.
# The lens, written into every frame's EXIF. HQ lenses are manual, with no
# contacts, so the camera can't tell: change this when the lens changes.
# SETTING. 11 Dec: V1's 6 mm. 35 mm equivalent on the 3:2 crop
# (6.29 x 4.19 mm, 7.56 mm diagonal): 6 x 43.27 / 7.56 = 34 mm.
HQ_LENS = {"make": "Raspberry Pi", "model": "6mm f/1.2 CS-mount",
           "focal": 6.0, "focal_35": 34}
LENS = None                         # set by use_hq(); the CM3 writes none


def use_hq():
    global SENSOR_MODE, CAPTURE_SIZE, ISO_RANGE, SHUTTER_FASTEST, TUNING, LENS
    LENS = HQ_LENS
    SENSOR_MODE = (4056, 3040)
    CAPTURE_SIZE = (4056, 2704)
    ISO_RANGE = (1.0, 16.0)
    SHUTTER_FASTEST = 110
    TUNING = "imx477.json"
    for k in ("AfMode", "AfSpeed", "AfRange"):
        CONTROLS.pop(k, None)
    CONTROLS["ScalerCrop"] = (0, 168, 4056, 2704)


def exif(meta, stamp):
    """The whole EXIF block. Picamera2 swaps in whole IFDs rather than
    merging tags, so its own Make/Model/shutter/ISO are rebuilt here too."""
    import piexif
    I, E = piexif.ImageIFD, piexif.ExifIFD
    zeroth = {I.Make: "Raspberry Pi", I.Model: sensor_model(),
              I.Software: "George prototype V2", I.DateTime: stamp}
    ex = {E.DateTimeOriginal: stamp,
          E.ExposureTime: (int(meta.get("ExposureTime", 0)), 1000000),
          E.ISOSpeedRatings: int(meta.get("AnalogueGain", 1)
                                 * meta.get("DigitalGain", 1) * 100)}
    if LENS:
        ex[E.LensMake] = LENS["make"]
        ex[E.LensModel] = LENS["model"]
        ex[E.FocalLength] = (int(LENS["focal"] * 100), 100)
        ex[E.FocalLengthIn35mmFilm] = LENS["focal_35"]
    return {"0th": zeroth, "Exif": ex}


def sensor_model():
    try:
        return Picamera2.global_camera_info()[0]["Model"]
    except Exception:
        return "?"


# --- capture ---------------------------------------------------------------

def free_mb(path):
    st = os.statvfs(path)
    return st.f_bavail * st.f_frsize / 1e6


# Per frame on the card: the negative (~4 MB) plus its print (~3.5 MB), 29 Nov.
# A guess at frames remaining, not a promise — busy scenes grain bigger.
PRINT_MB = 7.5


def frames_left():
    return max(0, int((free_mb(PHOTOS) - LOW_SPACE_MB) / PRINT_MB))


# --- frame numbers ------------------------------------------------------------

# GEORGE_NNNN, a running count rather than the date: the Pi has no RTC, so until
# NTP syncs the clock resumes from the last shutdown and dates in the street
# can be wrong. The capture time still goes into EXIF and the journal.
#
# V1 made 338 frames, so V2 starts at 339. The count is kept on the card
# (COUNTER) so it survives reboots and reflashes, but the files are the truth:
# at start the next number is one past the highest DM_ or GEORGE_ anywhere on
# the card or in scratch, so a lost or stale counter file can never cause an
# overwrite.
#
# Files were DM_NNNN until 18 Dec 2026, then GEORGE_NNNN with the same running
# count. Old DM_ files are still read everywhere: counted, developed, edited.
FIRST_FRAME = 339
COUNTER = PHOTOS / "DM01_COUNTER.txt"
PREFIX = "GEORGE_"
_OLD_PREFIX = "DM_"
_DM = re.compile(r"(?:DM|GEORGE)_(\d{4,})")


class Counter:
    def __init__(self):
        self._lock = threading.Lock()
        n = FIRST_FRAME - 1
        try:
            n = max(n, int(COUNTER.read_text().strip()))
        except (OSError, ValueError):
            pass
        for folder in (ROLL, FLAT, SCRATCH):
            try:
                for name in os.listdir(folder):
                    m = _DM.match(name)
                    if m:
                        n = max(n, int(m.group(1)))
            except OSError:
                pass
        self._last = n

    def take(self):
        with self._lock:
            n = self._last + 1
            while any((d / f"{p}{n:04d}{s}").exists()
                      for p in (PREFIX, _OLD_PREFIX) for d, s in
                      ((ROLL, ".jpg"), (FLAT, "_FLAT.jpg"), (SCRATCH, ".jpg"))):
                n += 1
            self._last = n
            return n

    def save(self):
        """Written by the developer, off the shutter path. tmp + fsync +
        rename, because FAT has no journal."""
        tmp = COUNTER.with_suffix(".tmp")
        with open(tmp, "w") as fh:
            fh.write(f"{self._last}\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, COUNTER)


counter = None


def fsync_file(path):
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


# --- the darkroom ----------------------------------------------------------

# Prints are made while the camera is on charge. Out shooting it only captures,
# so the preview never slows down after a frame and develop (~10 s and most of
# the RAM per frame) never competes with the shutter. Plug in at home and the
# screen turns into the darkroom: a count and a progress bar until every
# negative has its print. Unplug and it stops; the rest wait for next charge.
#
# A press while it's developing brings the preview back for SHOOT_HOLD seconds,
# so the camera can still be used on the cable.
PISUGAR = ("127.0.0.1", 8423)
SHOOT_HOLD = 30.0
DONE_HOLD = 5.0
_PRINT = re.compile(r"(?:DM|GEORGE)_(\d{4,})\.jpg$")
_NEG = re.compile(r"(?:DM|GEORGE)_(\d{4,})_FLAT\.jpg$")

dark = {"active": False, "pending": 0, "done": 0, "total": 0,
        "started": 0.0, "avg": 10.0, "finished_at": 0.0}
last_press = 0.0


def on_charge():
    """Ask pisugar-server whether the cable is in. False on any doubt — the
    camera must never start a develop it wasn't asked for."""
    import socket
    try:
        with socket.create_connection(PISUGAR, timeout=1.0) as s:
            s.sendall(b"get battery_power_plugged\n")
            return b"true" in s.recv(64)
    except OSError:
        return False


def undeveloped():
    """Negatives in FLAT/ with no print beside them, oldest first."""
    try:
        prints = {m.group(1) for m in map(_PRINT.match, os.listdir(ROLL)) if m}
        negs = sorted((m.group(1), m.group(0))
                      for m in map(_NEG.match, os.listdir(FLAT)) if m)
    except OSError:
        return []
    return [FLAT / name for n, name in negs if n not in prints]


def shooting():
    return time.monotonic() - last_press < SHOOT_HOLD


def darkroom_showing():
    if shooting():
        return False
    return dark["active"] or time.monotonic() - dark["finished_at"] < DONE_HOLD


def darkroom_progress():
    """(done, total, fraction of the frame in hand, seconds left)."""
    frac = min(0.95, (time.monotonic() - dark["started"]) / dark["avg"])
    left = (dark["total"] - dark["done"] - frac) * dark["avg"]
    return dark["done"], dark["total"], frac, max(0.0, left)


def develop_one(neg, status):
    """One print, as a niced child. Written to a temp name and renamed, so a
    print on the card is always a whole one. Stops if the cable comes out.
    True = made, False = unplugged, None = this negative failed."""
    n = _NEG.match(neg.name).group(1)
    out = ROLL / f"{PREFIX}{n}.jpg"
    tmp = ROLL / f"{PREFIX}{n}_tmp.jpg"
    dark["started"] = time.monotonic()
    child = subprocess.Popen(DEVELOP_CMD + [str(neg), str(tmp)],
                             stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    checked = time.monotonic()
    while child.poll() is None:
        time.sleep(0.25)
        if time.monotonic() - checked > 2.0:
            checked = time.monotonic()
            if not on_charge():
                child.kill()
                child.wait()
                tmp.unlink(missing_ok=True)
                return False
    if child.returncode != 0:
        tmp.unlink(missing_ok=True)
        err = child.stderr.read().decode(errors="replace").strip().splitlines()
        status.set(led.WRITE_FAIL)
        print(f"  develop failed for {neg.name}: {err[-1:] or child.returncode}")
        return None
    os.replace(tmp, out)
    took = time.monotonic() - dark["started"]
    dark["avg"] += 0.3 * (took - dark["avg"])
    print(f"  developed {out.name}  {took:.1f}s")
    return True


def darkroom(status):
    for tmp in [*ROLL.glob("DM_*_tmp.jpg"), *ROLL.glob("GEORGE_*_tmp.jpg")]:      # a develop cut off last time
        tmp.unlink(missing_ok=True)
    failed = set()       # a negative that won't develop isn't retried until restart
    while True:
        todo = [n for n in undeveloped() if n not in failed]
        dark["pending"] = len(todo)
        if todo and not shooting() and on_charge():
            dark.update(active=True, done=0, total=len(todo))
            print(f"  on charge: developing {len(todo)} frame(s)")
            for neg in todo:
                if shooting():
                    break
                ok = develop_one(neg, status)
                if ok is None:
                    failed.add(neg)
                    continue
                if not ok:
                    break
                dark["done"] += 1
                dark["pending"] -= 1
            dark["active"] = False
            if dark["done"] == dark["total"]:
                dark["finished_at"] = time.monotonic()
            try:
                counter.save()
            except OSError as e:
                print(f"  counter not saved: {e}")
        time.sleep(3.0)


def recover_scratch():
    """V2.0 kept negatives in scratch until developed. Move any left there into
    FLAT/ so the darkroom picks them up. V1 names (IMG_*) get numbers."""
    try:
        for old in sorted(SCRATCH.glob("IMG_*.jpg")):
            old.rename(SCRATCH / f"{PREFIX}{counter.take():04d}.jpg")
        for raw in sorted([*SCRATCH.glob("DM_*.jpg"), *SCRATCH.glob("GEORGE_*.jpg")]):
            shutil.move(str(raw), str(FLAT / f"{raw.stem}_FLAT.jpg"))
            print(f"  recovered {raw.name} from scratch")
    except OSError as e:
        print(f"  scratch recovery: {e}")


# Two shutters (the Whisplay button and a PiSugar tap). A press only counts
# itself and wakes the shutter thread, so the button's poll loop is never held
# up by a capture: V1 ran the whole capture (~450 ms of JPEG save and fsync) on
# the poll thread, and presses inside that window were never seen. Every press
# now makes a frame, taken as soon as the sensor is free.
_presses = 0
_press_lock = threading.Lock()
_press_event = threading.Event()


def press():
    global _presses, last_press
    last_press = time.monotonic()
    with _press_lock:
        _presses += 1
    _press_event.set()


def shutter_loop(cam, status, board):
    global _presses
    while True:
        _press_event.wait()
        while True:
            with _press_lock:
                if _presses == 0:
                    _press_event.clear()
                    break
                _presses -= 1
                more = _presses
            if more:
                status.set(led.BUSY)
            try:
                _capture(cam, status, board)
            except Exception as e:
                status.set(led.WRITE_FAIL)
                print(f"capture failed: {e}")
        if status.pattern is led.BUSY:
            status.set(led.READY)


def _capture(cam, status, board):
    if free_mb(PHOTOS) < LOW_SPACE_MB:
        status.set(led.CARD_FULL)
        print("card full — nothing captured")
        return

    t = time.monotonic()
    taken = datetime.now()

    try:
        request = cam.capture_request()
    except Exception as e:
        status.set(led.WRITE_FAIL)
        print(f"sensor read failed: {e}")
        return

    # §8: feedback fires on the capture callback, before any processing. The
    # sensor has been read; the file has not been written. Phase 4 swaps this
    # blip for the haptic click, and the promise stays the same one — about
    # the sensor, not the file.
    board.click()                    # shutter sound; silent without a sound card
    status.blip()
    # Viewfinder blackout instead of a word: an empty notice blanks the panel
    # for one blink, the way a mirror or shutter blacks out a real finder.
    say("", 0.15)

    path = FLAT / f"{PREFIX}{counter.take():04d}_FLAT.jpg"
    stamp = taken.strftime("%Y:%m:%d %H:%M:%S")
    try:
        meta = request.get_metadata()
        request.save("main", str(path), exif_data=exif(meta, stamp))
    except Exception as e:
        # The frame existed and the LED already said so. §8: the error pulse
        # arrives late and contradicts it, and the broken rhythm is the point.
        status.set(led.WRITE_FAIL)
        print(f"write failed: {e}")
        return
    finally:
        request.release()

    # §6 assumes power gets cut at will, and FAT32 has no journal. Without this
    # the last few frames sit in the page cache and die with the battery — the
    # exact failure the loud card-full handling exists to prevent, arriving by a
    # different road. Cost is a few ms per frame.
    try:
        fsync_file(path)
        dfd = os.open(FLAT, os.O_RDONLY)
        os.fsync(dfd)
        os.close(dfd)
    except OSError as e:
        status.set(led.WRITE_FAIL)
        print(f"flush failed: {e}")
        return

    # The negative is on the card. Its print is made on the next charge.
    dark["pending"] += 1

    ms = (time.monotonic() - t) * 1000
    kb = path.stat().st_size / 1024
    exp = meta.get("ExposureTime", 0)
    shutter = f"1/{1e6 / exp:.0f}s" if exp else "—"
    print(
        f"{path.name}  {taken:%Y-%m-%d %H:%M:%S}  {ms:5.0f}ms  {kb:6.0f}KB  "
        f"{shutter:>9}  gain {meta.get('AnalogueGain', 0):5.1f}  "
        f"lux {meta.get('Lux', 0):6.0f}  focus {focus['score']:5.1f}  "
        f"af {AF_STATE.get(meta.get('AfState'), '?')} "
        f"lens {meta.get('LensPosition', 0):.2f}"
    )
    with _press_lock:
        waiting = _presses
    status.set(led.BUSY if waiting else led.READY)


# --- other shutters ------------------------------------------------------

# The PiSugar button. pisugar-server reads the tap off its board and tells
# every client on its socket ("single"). Listening here costs nothing per shot;
# the old route had pisugar-server start `systemctl kill` for every press.
# Measured 7 Dec: tap reported -> frame started was 37 ms that way. Most of the
# press-to-photo delay is before that, inside the PiSugar, which only reports a
# tap after you let go and checks every 100 ms. Not fixable in software.
PISUGAR_SOCK = "/tmp/pisugar-server.sock"


def pisugar_loop():
    import socket
    while True:
        try:
            s = socket.socket(socket.AF_UNIX)
            s.connect(PISUGAR_SOCK)
            buf = b""
            while True:
                d = s.recv(256)
                if not d:
                    break
                buf += d
                *lines, buf = buf.split(b"\n")
                if any(l.strip() == b"single" for l in lines):
                    press()
        except OSError:
            pass
        time.sleep(2)                # server restarting, or not up yet


# The 6x6 button, when it's wired: one leg to GPIO26 (pin 37), the other to GND
# (pin 39). Read directly, internal pull-up, pressed = low, 20 ms debounce.
# With nothing wired the pin sits high and this never fires.
SHUTTER_GPIO = 26


def gpio_button():
    try:
        from gpiozero import Button
        b = Button(SHUTTER_GPIO, pull_up=True, bounce_time=0.02)
        b.when_pressed = lambda: press()
        return b
    except Exception as e:
        print(f"  GPIO{SHUTTER_GPIO} button not available ({e})")
        return None


# Bluetooth remote (AB Shutter3, paired 7 Dec). It shows up as a keyboard and
# sends Volume Up the moment it's pressed, not on release. Read straight from
# /dev/input, no extra packages. The remote sleeps and reconnects, so its
# input device comes and goes: look for it again every 2 s. on_connect runs
# each time it (re)appears: the connect chime.
REMOTE_NAME = "Shutter"
REMOTE_KEYS = {115, 28}             # KEY_VOLUMEUP, KEY_ENTER
_EVENT = struct.Struct("llHHi")     # input_event: time, type, code, value


def remote_loop(on_connect=lambda: None):
    import glob
    import select
    open_fds = {}
    while True:
        was_connected = bool(open_fds)
        for ev in glob.glob("/sys/class/input/event*"):
            path = "/dev/input/" + os.path.basename(ev)
            if path in open_fds.values():
                continue
            try:
                with open(ev + "/device/name") as fh:
                    if REMOTE_NAME not in fh.read():
                        continue
                open_fds[os.open(path, os.O_RDONLY | os.O_NONBLOCK)] = path
            except OSError:
                pass
        if open_fds and not was_connected:
            on_connect()
        if not open_fds:
            time.sleep(2)
            continue
        ready, _, _ = select.select(list(open_fds), [], [], 2)
        for fd in ready:
            try:
                data = os.read(fd, _EVENT.size * 64)
            except OSError:
                data = b""
            if not data:                 # remote went to sleep
                os.close(fd)
                del open_fds[fd]
                continue
            for i in range(0, len(data) - _EVENT.size + 1, _EVENT.size):
                _, _, typ, code, val = _EVENT.unpack_from(data, i)
                if typ == 1 and val == 1 and code in REMOTE_KEYS:
                    press()


# --- rig -------------------------------------------------------------------

def main():
    # A PiSugar tap during startup would otherwise arrive before the shutter
    # handler exists, and SIGUSR1's default action kills the process. Ignored
    # until the camera is ready (see the handler near the end of main).
    signal.signal(signal.SIGUSR1, signal.SIG_IGN)

    # fstab carries `nofail`, so a card whose photo partition doesn't mount will
    # still boot — and /photos would then be an empty directory on the ext4 root.
    # Shooting into it would work, print nothing unusual, and put every frame
    # somewhere no Mac or Windows machine can see. Refuse instead.
    # The Whisplay first: it is the shutter, the light and the screen, so
    # without it there is no camera — exit and let systemd show why, rather
    # than run a rig nobody can trigger. Before the sensor, too, so the boot
    # screen is up during the seconds Picamera2 takes at 12MP.
    try:
        board = dmwhisplay.Board()
    except Exception as e:
        sys.exit(f"Whisplay didn't come up ({e}). Check SPI is on "
                 "(ls /dev/spidev0.0) and the HAT is seated.")
    status = board.status
    screen = board.screen
    status.set(led.BUSY)
    screen.boot()

    if not os.path.ismount(PHOTOS):
        status.set(led.WRITE_FAIL)
        screen.message("NO CARD", "/photos missing")
        time.sleep(3)                # let the panic be seen before exit
        sys.exit(
            f"{PHOTOS} is not mounted — the photo partition is missing.\n"
            "Photos would land on the invisible ext4 root. Check `lsblk` and "
            "`sudo mount -a` before shooting."
        )

    FLAT.mkdir(parents=True, exist_ok=True)
    global counter
    counter = Counter()
    recover_scratch()

    recipe = dmlook.load()

    # Which firmware this is, while the sensor starts. The first preview
    # frame replaces it, so it adds no wait.
    screen.message("George", "prototype V2")

    sensor = sensor_model()
    if sensor == "imx477":
        use_hq()
    print(f"  sensor: {sensor}")
    cam = Picamera2(tuning=tuning())
    cam.configure(cam.create_still_configuration(
        main={"size": CAPTURE_SIZE},
        sensor={"output_size": SENSOR_MODE},
        # The focus feed. The sensor is already running full-time for the
        # shutter, so this asks the ISP for a downscaled copy of frames it is
        # producing anyway rather than for any extra work from the sensor.
        lores={"size": FOCUS_LORES, "format": "YUV420"},
        # Two buffers, not the still default of one. With a single buffer the
        # focus thread and the shutter contend for it, and the shutter is the
        # one that must never wait. The second 12MP buffer is the real cost of
        # this feature on a 512MB board — if memory becomes the problem, this
        # is the line to reconsider, not the lores stream.
        buffer_count=2,
        transform=SENSOR_TURN,
        controls=CONTROLS,
    ))
    cam.start()

    try:
        cam.set_controls(SHUTTER_CAP)
    except Exception as e:
        print(f"note: shutter cap rejected ({e}) — running uncapped")

    time.sleep(1.0)                  # let exposure settle before frame one

    # Started after the settle so the first reading isn't taken off a frame the
    # ISP is still converging on. Daemon, so it never holds up shutdown.
    threading.Thread(target=focus_loop, args=(cam, screen), daemon=True).start()

    # The one claimant of GPIO17: the board's own 5 ms poll, active high.
    threading.Thread(target=shutter_loop, args=(cam, status, board),
                     daemon=True).start()
    board.on_press(press)
    button = gpio_button()           # kept referenced, or gpiozero lets it go
    threading.Thread(target=pisugar_loop, daemon=True).start()
    threading.Thread(target=remote_loop, args=(board.chime,),
                     daemon=True).start()
    threading.Thread(target=darkroom, args=(status,), daemon=True).start()

    print(f"\n  negatives -> {FLAT}/  prints -> {ROLL}/ on charge  "
          f"(next {PREFIX}{counter._last + 1:04d}, {len(undeveloped())} undeveloped)")
    print(f"  {free_mb(PHOTOS)/1000:.1f}GB free")
    print(f"  look: {'mono' if recipe['mono'] else 'colour'}  "
          f"contrast {recipe['contrast']}  black {recipe['black']}  "
          f"grain {recipe['grain']}  vignette {recipe['vignette']}  "
          f"halation {recipe['bloom']}")
    print("  shutter: Whisplay button   light: Whisplay RGB LED   screen: Whisplay LCD")
    print("  press to shoot, ctrl-c to stop\n")
    status.set(led.READY)

    # A shutter for the bench: `systemctl kill --kill-whom=main
    # --signal=SIGUSR1 dm01` takes a frame. The PiSugar button no longer comes
    # this way (pisugar_loop above), so its single_tap_shell must stay empty or
    # every tap takes two frames.
    signal.signal(signal.SIGUSR1, lambda *_: press())

    try:
        while True:
            signal.pause()           # returns after every handled signal
    except KeyboardInterrupt:
        pass
    finally:
        # Nothing to wait for: negatives are on the card the moment they're
        # taken, and an unfinished print is just made again next charge.
        print("\nstopping")
        board.on_press(lambda: None)     # no captures against a closing sensor
        cam.stop()
        cam.close()
        # Blanks the panel and turns the light off. A screen still showing a
        # focus reading after the rig has stopped is the camera lying about
        # being alive.
        board.close()


if __name__ == "__main__":
    main()
