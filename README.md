# DM-01

A black-and-white street camera. Named after Daido Moriyama.

Point, press, done. Every frame is saved as it's shot. Developing happens at home.

Built in the open. Read the [log](LOG.md).

## V2

_Current Build_

<img src="build/2026-12-07-tray-v0720-front.jpg" width="600">

### On camera

- No screen
- Two buttons: power and shutter
- No sound (discreet), vibration only
- USB-C charging
- Durable. Can be thrown in a bag
- Pocketable
- Repairable
- Customisable (open firmware)

### Off camera

- Images develop at home, on your computer
- Train the autofocus to focus on what you like
- Create developing formulas for your images

### Hardware

Raspberry Pi 3 Model A+, Camera Module 3 (autofocus), PiSugar 3 Plus battery, one 16 mm shutter button, closed case.

## Folders

| Folder | Contents |
|---|---|
| `camera/` | The software on the camera: capture, the look, focus, screen, status light, services |
| `flash/` | Sets up a new SD card |
| `scripts/` | Deploy, restart, power off; `tone/` measures photo histograms |
| `hardware/` | Bill of materials |
| `case/` | The printed tray: STL, print file, generator script |
| `docs/` | Drawing sheets, tone studies (`tone-study/`) |
