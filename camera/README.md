# camera/

What runs on George, installed to `/opt/dm01`. Deploy with `scripts/deploy.sh`.

| File | What it does |
|---|---|
| `capture.py` | The camera: shutter, capture, live preview with focus bar, and the darkroom that develops on charge. Runs as `dm01.service` at boot |
| `dmlook.py` | The development pipeline: turns each frame into the finished black-and-white photo |
| `look.json` | The locked look (the V1 recipe) |
| `dmfocus.py` | Sharpness measurement, written into every frame's log |
| `dmwhisplay.py` | Screen (preview, boot mark, develop screen), button and status light |
| `whisplay.py` | The Whisplay HAT's own driver, vendored |
| `dmedit.py` | The recipe editor: pick a frame's flat copy, move the sliders, see it developed, save to the camera or as a preset. Optional live view. Run `scripts/edit.sh` |
| `led.py` | Status light patterns |
| `shutter.wav` | Shutter sound (real CC0 recording, trimmed to 231 ms) |
| `boot-280x240.png` | Boot screen: white JW mark on black |
| `dm01.service` | Starts the camera at boot |
| `dm01-audio.service` | Brings up the audio codec for the shutter sound |

## Where photographs go

`/photos`, the FAT32 partition on the card. Pull the card and it reads on any computer. The camera won't start if `/photos` isn't mounted.

- Each press writes the ungraded frame to `FLAT/DM_NNNN_FLAT.jpg` straight away. Nothing is developed while you shoot.
- On charge, the screen becomes the darkroom and each flat frame is developed into the finished black-and-white `DM_NNNN.jpg`. Unplug and it stops; the rest wait for the next charge.
- `NNNN` is a running count kept in `DM01_COUNTER.txt`, continuing from V1's 338 frames. Nothing is ever overwritten. Capture time is in each file's EXIF.
