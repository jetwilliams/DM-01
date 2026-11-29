# camera/

What runs on DM-01, installed to `/opt/dm01`. Deploy with `scripts/deploy.sh`.

| File | What it does |
|---|---|
| `capture.py` | The camera: shutter, capture, development queue, live preview on the screen. Runs as `dm01.service` at boot |
| `dmlook.py` | The development pipeline: turns each frame into the finished black-and-white photo |
| `look.json` | The locked look (the V1 recipe) |
| `dmfocus.py` | Sharpness measurement, written into every frame's log |
| `dmwhisplay.py` | Screen, button and status light |
| `whisplay.py` | The Whisplay HAT's own driver, vendored |
| `led.py` | Status light patterns |
| `shutter.wav` | Shutter sound |
| `dm01.service` | Starts the camera at boot |
| `dm01-audio.service` | Brings up the audio codec for the shutter sound |

## Where photographs go

`/photos`, the FAT32 partition on the card: finished black-and-white photos only. Pull the card and it reads on any computer. The camera won't start if `/photos` isn't mounted.
