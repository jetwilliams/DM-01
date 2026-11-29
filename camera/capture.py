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
import queue
import signal
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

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
FOCUS_LORES = (320, 240)

# sharpness() and score() come from dmfocus rather than being written again
# here, for exactly the reason dmlook is shared with dmstream: two copies of
# a number drift, and then the figure on the camera's screen stops meaning what
# the same figure means in the browser.
focus = {"score": 0.0, "peak": 0.0, "bright": 0.0, "found": False}

# A message that briefly takes over the top line — the shutter confirmation,
# and errors. Set from the capture path, rendered by the focus thread, so the
# panel has exactly one writer and the shutter never blocks on a slow bus.
notice = {"text": "", "until": 0.0}

# Set by the developer while a print is being made. Develop is ~7 s of numpy
# and PIL on a 512 MB board, and the preview's PIL work shares the GIL with
# it, so the preview drops to 1 Hz rather than competing.
developing = threading.Event()


def say(text, seconds=1.5):
    notice.update(text=text[:16], until=time.monotonic() + seconds)


VERSION = "V1.0"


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
        screen.message("DM-01", VERSION)
        return screen
    except Exception as e:
        print(f"  no display ({e}) — running headless")
        return None


def focus_loop(cam, screen):
    """Runs for the life of the rig. Deliberately not gated on a mode or a
    button — a focus reading you have to switch on is one you won't have at the
    moment you need it, and there is no way to switch anything on in the street.

    This is also the display thread. Same loop, because the only thing the
    panel shows continuously is what this loop computes."""
    h, w = FOCUS_LORES[1], FOCUS_LORES[0]
    cur = peak = prev = 0.0
    last = time.monotonic()
    drawn = 0.0
    wants_frame = getattr(screen, "wants_frame", False)
    while True:
        try:
            arr = cam.capture_array("lores")
            raw, bright = dmfocus.sharpness(arr, h, w)
            now = time.monotonic()
            dt, last = now - last, now

            cur = raw if cur == 0 else cur + dmfocus.SMOOTH * (raw - cur)
            peak = max(peak * (1 - dmfocus.PEAK_DECAY * dt), cur)
            found = focus["found"]
            if not found and peak > dmfocus.FLOOR and cur < dmfocus.FOUND_DROP * peak:
                found = True

            focus.update(score=dmfocus.score(cur), peak=dmfocus.score(peak),
                         bright=bright, found=found)

            if screen is not None and developing.is_set() and now - drawn < 1.0:
                pass                # 1 Hz while a print is being made
            elif screen is not None:
                drawn = now
                if wants_frame:
                    q = develop_q.qsize() + (1 if developing.is_set() else 0)
                    bat = screen.battery_text() if hasattr(screen, "battery_text") else ""
                    screen.status_line = (
                        f"[{frames_left()}]" + (f"  {bat}" if bat else "")
                        + (f"  DEV {q}" if q else ""))
                if now < notice["until"]:
                    # SHOT, and the panics. A notice owns the whole panel for
                    # its two seconds rather than sharing a line with the
                    # reading — the shutter confirmation is the one thing here
                    # you look up to check, and it has to survive being
                    # glanced at. The LED's 20ms blip cannot.
                    screen.message(notice["text"])
                else:
                    # Raw cur and peak, not scored — Screen.draw scales them
                    # itself, and passing scored values would square the /26.
                    kw = {"y": arr} if wants_frame else {}
                    screen.draw(cur=cur, peak=peak, bright=bright,
                                rising=cur > prev, found=found, **kw)
            prev = cur
        except Exception:
            # A dropped preview frame, or a panel that has come unplugged, must
            # never touch the shutter. This thread is an instrument; the camera
            # keeps working without it.
            pass
        time.sleep(0.2)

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

# The card holds finished black-and-white prints and nothing else — pull it into
# any machine and it reads as a folder of photographs. Negatives are not kept:
# the look is the camera, the way a loaded film stock is, and a frame carries
# whatever recipe was in the camera when it was taken. Changing the recipe later
# does not re-grade old work, because the original is gone. That is the deal.
#
# The raw frame still touches disk before development, on the journalled ext4
# root where Mac and Windows can't see it, and is deleted as soon as the print
# is written. Developing straight from memory would be simpler and would open a
# ~7s window per shot in which the photograph exists nowhere — which is the one
# failure this whole rig is built to avoid.
SCRATCH = Path("/var/tmp/dm01")

# Panic below this. ~40 frames of headroom at §6's 4–8MB per frame, which is
# enough to notice the LED and still finish what you're pointing at.
LOW_SPACE_MB = 250


# --- the sensor ------------------------------------------------------------

# §7: native sensor is 4056×3040 (4:3), house ratio is 3:2. Phase 0 shoots
# full native anyway — open question #2 is measuring the real FOV, and you
# can't derive what a 3:2 crop gives you from frames already cropped to it.
# The crop lands once that number is known.
CAPTURE_SIZE = (4056, 3040)

# §4 and §5 as ISP controls. Every number here is a starting point to verify
# against real output — §12 is explicit that this is where guesses go
# confidently and wrongly, so treat the whole block as suspect until you've
# looked at frames.
CONTROLS = {
    # §4: an ISO ~1600 floor, so grain is present in every frame regardless
    # of light. On IMX477 a gain of 1.0 is roughly ISO 100, making 16.0 the
    # nominal 1600. See the note in README — this leaves less room to rise
    # than §4 assumes.
    "AnalogueGain": 16.0,

    # §4: white balance locked to daylight. Even at Saturation 0 the channel
    # gains shape the mix, and auto WB means tonal separation drifts frame to
    # frame. These two numbers are a guess until you shoot a grey card.
    "AwbEnable": False,
    "ColourGains": (2.4, 1.6),      # (red, blue)

    # §4: permanent negative bias — protects highlights, crushes blacks.
    "ExposureValue": -0.67,

    # §5 called for hardware mono here, at zero cost. Deliberately not doing
    # that: the negative is kept in colour and dmlook does the conversion in
    # development, so the button produces the same print as the darkroom
    # sliders — and a frame stays re-gradeable instead of being mono forever.
    # The cost is one channel mix per print, which is nothing next to the blurs.
    "Saturation": 1.0,

    # §5: "the ISP's denoise is the enemy of everything here."
    "NoiseReductionMode": 0,        # draft.NoiseReductionModeEnum.Off
}

# Contrast and Sharpness are deliberately left at ISP defaults. §5 puts them
# in the tuning file and Phase 3 owns them; dialling them in here would mean
# tuning the look by accident, on the bench, before there's a corpus.

# §4 wants max exposure capped near 1/125. FrameDurationLimits is the lever,
# but at full sensor resolution the IMX477 reads out in ~100ms, so libcamera
# will clamp this up to the mode minimum and the cap won't bind. Applied
# anyway, separately, so a rejection doesn't take the rig down — and the real
# exposure is printed per frame so you can see how far off it lands.
SHUTTER_CAP = {"FrameDurationLimits": (8000, 8000)}


# --- capture ---------------------------------------------------------------

def free_mb(path):
    st = os.statvfs(path)
    return st.f_bavail * st.f_frsize / 1e6


# Average finished print on the card, 23 Nov: 229 MB over 87 files. A guess at
# frames remaining, not a promise — busy scenes grain bigger.
PRINT_MB = 3.0


def frames_left():
    return max(0, int((free_mb(PHOTOS) - LOW_SPACE_MB) / PRINT_MB))


def filename():
    """§6: timestamp-based, because with no roll boundaries nothing else
    organises the files. Milliseconds included — two frames inside one second
    is easy to do, and a name collision silently eats one of them."""
    return datetime.now().strftime("IMG_%Y%m%d_%H%M%S_%f")[:-3] + ".jpg"


# Development takes ~7s at 4056x3040 and the shutter must not wait for it, so
# prints are made on a worker. The negative is on the card before this queue is
# ever touched — if the battery dies mid-development the frame still exists, and
# the backlog pass at startup finishes the job on the next boot.
develop_q = queue.Queue()


def developer(status):
    while True:
        raw = develop_q.get()
        if raw is None:
            return
        developing.set()
        try:
            t = time.monotonic()
            out = PHOTOS / raw.name
            dmlook.develop_file(str(raw), str(out))
            raw.unlink(missing_ok=True)      # print is on the card; scratch goes
            print(f"  developed {out.name}  {(time.monotonic()-t)*1000:.0f}ms  "
                  f"[{develop_q.qsize()} queued]")
        except Exception as e:
            # Leave the scratch file. It is the only copy of this frame, and the
            # backlog pass will try again on the next start.
            status.set(led.WRITE_FAIL)
            print(f"  develop failed for {raw.name}: {e}")
        finally:
            developing.clear()
            develop_q.task_done()


def backlog():
    """Frames caught by a power cut between capture and development. Their
    scratch files survived on the journalled root, so the next boot finishes
    them rather than losing the shot."""
    pending = sorted(SCRATCH.glob("IMG_*.jpg"))
    for raw in pending:
        develop_q.put(raw)
    if pending:
        print(f"  {len(pending)} frame(s) recovered from the last session")


# Two shutters now (the Whisplay button and a PiSugar tap), on two different
# threads. The sensor takes one request at a time, so a second press while a
# frame is being read is dropped rather than queued: it is the same moment.
_shutter = threading.Lock()


def capture(cam, status, board):
    if not _shutter.acquire(blocking=False):
        return
    try:
        _capture(cam, status, board)
    finally:
        _shutter.release()


def _capture(cam, status, board):
    if free_mb(PHOTOS) < LOW_SPACE_MB:
        status.set(led.CARD_FULL)
        print("card full — nothing captured")
        return

    path = SCRATCH / filename()
    t = time.monotonic()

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

    try:
        request.save("main", str(path))
        meta = request.get_metadata()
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
        fd = os.open(path, os.O_RDONLY)
        os.fsync(fd)
        os.close(fd)
        dfd = os.open(SCRATCH, os.O_RDONLY)
        os.fsync(dfd)
        os.close(dfd)
    except OSError as e:
        status.set(led.WRITE_FAIL)
        print(f"flush failed: {e}")
        return

    # Negative is on the card. Only now hand it to the developer — the shutter
    # is free again immediately, and a queue this frame never reaches is a
    # print that can still be made later, not a photograph that was lost.
    develop_q.put(path)

    ms = (time.monotonic() - t) * 1000
    kb = path.stat().st_size / 1024
    exp = meta.get("ExposureTime", 0)
    shutter = f"1/{1e6 / exp:.0f}s" if exp else "—"
    print(
        f"{path.name}  {ms:5.0f}ms  {kb:6.0f}KB  "
        f"{shutter:>9}  gain {meta.get('AnalogueGain', 0):5.1f}  "
        f"lux {meta.get('Lux', 0):6.0f}  focus {focus['score']:5.1f}"
    )
    status.set(led.READY)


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
    screen.message("DM-01", VERSION)

    if not os.path.ismount(PHOTOS):
        status.set(led.WRITE_FAIL)
        screen.message("NO CARD", "/photos missing")
        time.sleep(3)                # let the panic be seen before exit
        sys.exit(
            f"{PHOTOS} is not mounted — the DM-01 partition is missing.\n"
            "Photos would land on the invisible ext4 root. Check `lsblk` and "
            "`sudo mount -a` before shooting."
        )

    SCRATCH.mkdir(parents=True, exist_ok=True)

    recipe = dmlook.load()
    threading.Thread(target=developer, args=(status,), daemon=True).start()
    backlog()

    cam = Picamera2()
    cam.configure(cam.create_still_configuration(
        main={"size": CAPTURE_SIZE},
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
        controls=CONTROLS,
    ))
    cam.start()

    try:
        cam.set_controls(SHUTTER_CAP)
    except Exception as e:
        print(f"note: shutter cap rejected ({e}) — running uncapped")

    time.sleep(1.0)                  # let exposure settle before frame one

    # Started after the settle so the first reading isn't taken off a frame the
    # ISP is still converging on. Daemon, so it never holds up shutdown — the
    # develop queue is the only thing worth waiting for on the way out.
    threading.Thread(target=focus_loop, args=(cam, screen), daemon=True).start()

    # The one claimant of GPIO17: the board's own 5 ms poll, active high.
    board.on_press(lambda: capture(cam, status, board))

    print(f"\n  prints -> {PHOTOS}   (black and white, finished, nothing else)")
    print(f"  {free_mb(PHOTOS)/1000:.1f}GB free")
    print(f"  look: {'mono' if recipe['mono'] else 'colour'}  "
          f"contrast {recipe['contrast']}  black {recipe['black']}  "
          f"grain {recipe['grain']}  vignette {recipe['vignette']}  "
          f"halation {recipe['bloom']}")
    print("  shutter: Whisplay button   light: Whisplay RGB LED   screen: Whisplay LCD")
    print("  press to shoot, ctrl-c to stop\n")
    status.set(led.READY)

    # The second shutter: a single tap on the PiSugar's button. pisugar-server
    # runs `systemctl kill --kill-whom=main --signal=SIGUSR1 dm01` on that
    # event (its config, set 23 Nov), and this fires the same capture() as the
    # Whisplay button. On a worker thread, so the signal handler returns at
    # once and the main thread goes straight back to waiting.
    signal.signal(signal.SIGUSR1, lambda *_: threading.Thread(
        target=capture, args=(cam, status, board), daemon=True).start())

    try:
        while True:
            signal.pause()           # returns after every handled signal
    except KeyboardInterrupt:
        pass
    finally:
        # Let the developer finish what it has. A queued negative is already
        # safe on the card, but waiting saves a backlog pass on the next boot.
        if not develop_q.empty():
            print(f"\nfinishing {develop_q.qsize()} print(s) — ctrl-c again to skip")
            try:
                develop_q.join()
            except KeyboardInterrupt:
                print("skipped — they'll be developed at next start")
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
