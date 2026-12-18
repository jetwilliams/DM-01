# Changelog

Each entry is written to be pasted as the commit message: the first line is the subject.

---

## Photos named GEORGE — 18 Dec 2026

```
Photos are now named GEORGE_NNNN

- New frames are GEORGE_NNNN_FLAT.jpg and their prints GEORGE_NNNN.jpg.
  The running count carries on (first GEORGE frame: 1039).
- Old DM_NNNN files on the card are still counted, developed and
  editable, so nothing needs renaming and no number is reused.
```

---

## HQ camera — 15 Dec 2026

```
HQ camera back in, lens written to EXIF

- The camera checks which sensor is fitted at start. With the HQ camera
  (imx477) it uses the full 4056 x 3040 mode cropped to 3:2, its own
  tuning file, ISO up to 1600, 110 us fastest shutter, and no autofocus.
  Refitting the Camera Module 3 needs no code change.
- Every frame's EXIF now carries make, model, shutter, ISO, software
  ("George prototype V2") and, on the HQ, the lens: 6 mm, 34 mm
  equivalent on the 3:2 crop.
- Screen stays the Whisplay, with the Bluetooth remote as shutter, until
  the custom board.
```

---

## Rename — 15 Dec 2026

```
Renamed: DM-01 is now George

Versions restart at George v1 (the custom-board camera); V1 and V2 are
the DM-01 prototypes. Display names only; internal names unchanged.
```

---

## V2.8 — 8 Dec 2026

```
DM-01 v2.8: connect chime for the remote, sun shots no longer blown out

- Chime: a short two-note sound each time the Bluetooth remote connects
  (switched on, or waking up), so you know it's ready. Checked on the
  camera: plays at start with the remote on, and again ~4 s after a
  forced disconnect when the remote came back by itself.
- Sun: at full resolution the sensor's fastest shutter is 1/4762 s
  (asked for 100 us, it gives 210 us; measured 8 Dec). The exposure table
  said 1/38000 s, so in sun the camera asked for a shutter it couldn't
  get, never lowered the ISO, and frames came out 2-3 stops too bright.
  Of 220 city frames (7 Dec), every one above 10,000 lux sat at 1/4762 s,
  ISO 1600, and 80 of 83 had over 10% of the frame pure white.
  Now: at 1/4762 s the ISO comes down from 1600 as far as the sun needs
  (to the sensor minimum, ~110). Anything slower than 1/4762 s is
  exactly as before: ISO 1600, same exposure. Shadow and night shots
  don't change (owner, 8 Dec: "darker shots stay the same").
  Not yet tested in real sun.
- V3 preset added to camera/presets/.

Rollback: /opt/dm01-v2.7 on the camera.
```

---

## Repo, V2 build docs — 8 Dec 2026

```
DM-01: V2 build docs, tray v0.7.20, licence section

So someone else can build the camera as it is now, from the repo alone.

- case/: tray v0.7.20 (the printed body) replaces v0.6. make_tray.py
  regenerates tray-v0.7.20.stl byte for byte (checked). v0.6 and its
  print file stay in git history. case/README.md: print, regenerate,
  assemble.
- hardware/BOM.md is now V2. V1's list moved to hardware/BOM-v1.md.
- hardware/WIRING.md: the stack, the pins in use, the free GPIO26 for a
  wired button, pairing the Bluetooth remote.
- docs/SETUP.md: blank card to working camera.
- README: hardware line matches the build, a Build it list, the Licence
  section. Drawing sheets marked V1.
```

---

## V2.7 — 7 Dec 2026

```
DM-01 v2.7: Bluetooth remote shutter

- AB Shutter3 Bluetooth remote paired to the camera. Both its buttons send
  Volume Up the moment they're pressed (not on release). The camera app reads
  it straight from /dev/input and fires the shutter: key down -> frame
  started under 1 ms (8 presses). No extra packages.
- The remote sleeps and reconnects; the app picks its input device up again
  by itself.
- Bluetooth set to come on at boot (AutoEnable=true in
  /etc/bluetooth/main.conf). Checked: after a reboot the remote reconnects
  on its own.
```

---

## V2.6 — 7 Dec 2026

```
DM-01 v2.6: faster PiSugar shutter, upright screen and photos, ISO 800-1600

- PiSugar button: the camera app listens on pisugar-server's socket instead
  of pisugar-server running systemctl per tap. Tap reported -> frame
  started: 37 ms -> 1.4 ms. The rest of the delay is inside the PiSugar
  (reports on release, checked every 100 ms) and can't be changed.
- Ready for a 6x6 shutter button on GPIO26 (pin 37) + GND (pin 39).
- Screen: PANEL setting 0 for the upright body (was 90).
- Photos: turned 180 degrees in the sensor for the new mount. Wide and
  upright, no re-encoding.
- ISO 800-1600: 1600 always, shutter down to 1/38000 s, ISO drops to 800
  only once the shutter is at its fastest. Fixes blown-out sun shots.

Details and before/after numbers: docs/HANDOFF-NOTES.md
```

---

## V2.5 — 5 Dec 2026

```
DM-01 v2.5: V2 photos in their own folder on the card

V2 saves prints to /photos/V2/ and negatives to /photos/V2/FLAT/ (owner,
5 Dec). Numbering carries on from V1: the first V2 frame is DM_0549.
The recipe editor reads frames from V2/FLAT/.

On the camera's card, every V1 file (DM_0339-0548 with their negatives,
and the older IMG_ and TEST_ files) moved into /photos/V1/. 942 files
before and after, nothing deleted except the V2TEST bench frames.
```

---

## V2.4 — 5 Dec 2026

```
DM-01 v2.4: Camera Module 3 with autofocus

V2 runs on the Camera Module 3 only. V1 (HQ camera + 6 mm lens) is the
v1-hq release.

- 3:2, 3888 x 2592, like the Ricoh GR (owner, 5 Dec): the sensor's full
  4608 x 2592 mode with the sides trimmed, no scaling.
- Continuous autofocus, fast. The button only shoots and never waits for
  focus (owner, 4 Dec).
- Shoots exactly as V1 did (owner, 5 Dec): gain fixed at 16x (~ISO 1600),
  EV -0.67, white balance locked to V1's gains, denoise off, same shutter cap.
- V2 look in its own file, look-imx708.json, started as a copy of the V1
  look. The recipe editor and the darkroom use it.
- Boot screen shows "DM-01 V2" while the sensor starts.
- No focus bar on the screen (it was V1's manual-lens aid).
- Journal line per frame includes autofocus state and lens position.
- deploy.sh carries look-imx708.json.

Measured on the camera, 20 shots 0.7 s apart, indoors:
- V2: 20 of 20 saved, 20 of 20 focused at capture, shot-to-ready
  491-625 ms (median ~550 ms), preview 10 fps.
- V2 with V1's exposure, 10 shots: 10 of 10 focused at capture, shot-to-ready
  479-633 ms, shutter 1/38-1/156 s indoors, ~1.9 MB per negative.
- V1 (last 200 frames in the journal): shot-to-ready median 795 ms.
```

---

## V2.2 — 30 Nov 2026

```
DM-01 v2.2: fix on-charge develop ignoring the recipe; new recipe editor

Fix: prints made on charge ignored look.json. The darkroom develops each
frame with `python3 dmlook.py NEG PRINT`, and that entry point never called
load(), so every print since v2.0's develop-on-charge (DM_0345 to DM_0356)
used dmlook's built-in defaults: neither the V1 recipe nor v2.1's. It now
loads look.json first. Checked on the camera: DM_0339 through the develop
path now gives p25/50/95 = 17/96/231 (v2.1 recipe, target 48/96/231).

New: recipe editor (camera/dmedit.py, scripts/edit.sh). Replaces the old
orange bench tool for editing the look.
- Pick any frame the camera has shot and edit from its flat copy.
- Views: RAW (flat copy), DEVELOPED, 100% (centre at full resolution, the
  only view where grain and sharpening look as they print), RAW | DEVELOPED.
- SAVE TO CAMERA writes look.json; SAVE AS PRESET keeps named recipes in
  /opt/dm01/presets/ to load later.
- LIVE: optional live view, developed. Borrows the sensor from dm01 while
  on and hands it back when switched off, the page closes, or after 60 s idle.
- Black and white, DM-01 branding. The camera keeps shooting while editing.
- Measured on the camera: preview develop ~0.5 s, 100% view ~1.4 s,
  live ~0.5 s per frame.
```

---

## V2.1 — 30 Nov 2026

```
DM-01 v2.1: softer recipe, toward tone study 01

The V1 recipe was too harsh (LOG, 30 Nov). New look.json, the owner's
edit, aiming at the median photo from tone study 01.

  contrast 140 -> 115, black 43 -> 50, white 194 -> 204,
  gamma 0.92 -> 0.66, scurve 45 -> 0, grain 12 -> 10, vignette 98 -> 81.
  Unchanged: grainsize, vigsize, bloom, diffuse, sharpen.

Before/after on DM_0339 (dusk street, developed both ways on the camera),
tone at 1/5/25/50/75/95/99% of pixels, against the target median photo:
  V2.0:   0  0  6 60 172 246 255   pure black 19.0%, pure white 2.68%
  V2.1:   0  0 12 96 170 232 253   pure black 15.7%, pure white 1.03%
  Target: 9 17 48 96 160 231 249
Midtone and highlights now sit on the target; the bottom quarter is
still darker than it (blacks crushed rather than lifted). Night frames
(DM_0345, DM_0347) brighten slightly but stay mostly black.

Applies to frames developed from now on; prints already on the card
keep the recipe they were made with.
```

---

## V2.0 boot mark — 29 Nov 2026

```
DM-01 v2.0: boot mark

Boot screen is now the white JW mark centred on black, shown from the
moment the panel comes up until the preview is live. Made from the
owner's jw-logo-black.png: inverted, cropped to the mark, sized to 20%
of the panel. boot-280x240.png is used (camera held landscape);
boot-240x280.png is there for portrait.
```

---

## V2.0 — 29 Nov 2026

```
DM-01 v2.0: fast preview, develop on charge, no missed presses, DM_ numbering, rename to dm01

Same V1 hardware. Owner's rule: speed over everything. The locked look is
unchanged (look.json identical; dmlook only renamed and loads look.json
from beside itself).

Preview
- Removed the 0.2 s sleep that capped the panel, replaced with frame pacing.
- Preview drawn in numpy (grey->RGB565 lookup, one-off index map, np.rot90)
  instead of PIL resize/convert/paste on every frame. OSD text is cached
  and only redrawn when it changes.
- SPI was already at max speed with a single write; left as is.
  Before: ~3 fps, and 1 fps for ~10 s after every frame (the develop).
  After: 7.6 fps (dim indoor light), and no slowdown after a frame.
  Building the frame: 14.6 ms -> ~7 ms. SPI push 12 ms. Sharpness 1.8 ms,
  now every 2nd frame. The ceiling is the sensor: at 12 MP it gives a frame
  every ~100 ms, so ~10 fps max without adding shutter lag.

Shutter
- V1 ran the whole capture (~450 ms of JPEG save + fsync) on the button's
  poll thread, so presses during that window were never seen. A press now
  only counts itself; a shutter thread takes every frame. LED is yellow
  while presses are waiting, green when ready.
  Before: presses during a capture lost. After: 5 fast presses -> 5 frames,
  0.5-0.7 s apart.
- New shutter sound: a real CC0 recording (E-real-shutter.wav), trimmed to
  the first click: 112 ms of silent lead-in and the second, later sound
  removed. 231 ms, 48 kHz stereo, not sped up.

Develop on charge
- The camera no longer develops after each shot. Developing took ~10 s and
  most of the free RAM per frame, and slowed the preview to 1 fps after
  every shot, which felt like heavy lag. Out shooting, the camera now only
  captures.
- Plug it in to charge and the screen becomes the darkroom: DEVELOPING,
  the count (5 / 12), one progress bar and the time left, then DEVELOPED.
  Each print is made by the same dmlook and look.json, in a niced child
  process, written under a temp name and renamed, so a print on the card
  is always complete. Unplugging stops it; the rest wait for next charge.
  A press while it's developing brings the preview back for 30 s.
  Measured on the camera: 4 frames developed on charge, 10-11.5 s each.
- The status line shows DEV n: frames still waiting for their print.

Files
- Prints are DM_NNNN.jpg, continuing from V1's 338 frames (first is
  DM_0339). Counter kept on the card in DM01_COUNTER.txt; at start the
  count also picks up past the highest DM_ file on the card, so a lost
  counter can never cause an overwrite. Dates were wrong in the street
  (no RTC), so a counter replaces the date; capture time goes in EXIF.
- The shutter writes the ungraded negative straight to the card as
  FLAT/DM_NNNN_FLAT.jpg (fsynced). It is the dataset copy and the source
  of the print, so the framing matches pixel for pixel.

Screen
- Boot: black with the white JW mark centred, from the moment the panel
  comes up until the preview is live. Replaces the old name text.
- Focus aid: thin white bar in the top border, full width = at peak
  sharpness (62 of 297 V1 rejects were focus).
- Black and white only. The name on screen is DM-01.

24 Nov freeze
- Not confirmed: the journal had already rotated those days out (50 MB cap).
  The card shows 3 frames at 07:06-07:07, one print damaged mid-write
  (power pulled), then a 47-minute gap. Suspects: memory (one develop
  pushes ~80 MB into swap and free RAM falls to ~50 MB) and V1's blocked
  button thread. The journal now keeps 200 MB so the next one leaves a trace.

Rename
- Old name -> dm01 everywhere: dm01.service, dm01-audio.service,
  dmstream.service, /opt/dm01, hostname dm01.local, user dm01, modules
  dmlook / dmfocus / dmwhisplay / dmstream / dmlcd / dmview, scratch
  /var/tmp/dm01, scripts. Camera migrated one step at a time with a
  boot check after each.
- scripts/deploy.sh now runs from anywhere (it cd'd into scripts/ and
  couldn't find camera/) and copies the boot mark.
```
