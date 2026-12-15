# George: _An Open Source Street Photography Camera_

Formerly DM-01.

George is an open black-and-white street camera. Named after George St, Sydney, where its maker was trained to take photos.

Point, press, done. Every frame is saved as it's shot. Developing happens at home.

No viewfinder, two buttons, vibration only, USB-C charging, pocketable, repairable, open firmware, 3D-printed case.

Built in the open. Read the [log](LOG.md).

<a href="https://certification.oshwa.org/au000025.html">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/oshwa/certification-mark-AU000025-wide-white.svg">
    <img alt="OSHWA certified open source hardware AU000025" src="docs/oshwa/certification-mark-AU000025-wide.svg" width="180">
  </picture>
</a>

## V2 prototype

<img src="build/2026-12-07-tray-v0720-front.jpg" width="400">

### On camera

| Goal | Now |
|---|---|
| No screen | Screen still fitted (cracked), not used for shooting |
| Two buttons: power and shutter | Power button on the battery; shutter on a Bluetooth remote |
| No sound (discreet), vibration only | Speaker still fitted; vibration not yet |
| USB-C charging | Yes |
| Durable. Can be thrown in a bag | Not yet: electronics still exposed |
| Pocketable | Not yet: the tray is wide for grip |
| Repairable | Yes: off-the-shelf parts, screws, printed tray |
| Customisable (open firmware) | Yes |

### Off camera

| Goal | Now |
|---|---|
| Images develop at home, on your computer | Yes |
| Train the autofocus to focus on what you like | In progress |
| Create developing formulas for your images | Yes: presets in camera/presets |

### Hardware

Raspberry Pi 3 Model A+, Camera Module 3 (autofocus), PiSugar 3 Plus battery, PiSugar Whisplay HAT (speaker), Bluetooth shutter remote, printed tray v0.7.20, two GoPro Light Mods on top (optional).

### Build it

1. Buy the parts: [hardware/BOM.md](hardware/BOM.md)
2. Print the tray: [case/](case/)
3. Put it together: [hardware/WIRING.md](hardware/WIRING.md)
4. Set up the card and the software: [docs/SETUP.md](docs/SETUP.md) (card writer in [flash/](flash/))

Inside the code the camera is still called dm01 (hostname, folders, services). That is on purpose: renaming them would break cameras already built.

## Folders

| Folder | Contents |
|---|---|
| `camera/` | The software on the camera: capture, the look, focus, screen, status light, services |
| `flash/` | Sets up a new SD card |
| `scripts/` | Deploy, restart, power off; `tone/` measures photo histograms |
| `hardware/` | Bill of materials, wiring |
| `case/` | The printed tray: STL and generator script |
| `docs/` | Software setup, drawing sheets (V1), tone studies (`tone-study/`) |

## Certification

George is certified open source hardware by the Open Source Hardware Association, UID AU000025 (11 December 2026). See the [listing](https://certification.oshwa.org/au000025.html).

The certification marks are in [docs/oshwa/](docs/oshwa/). OSHWA's KiCad symbol and footprints, for a future PCB, are in [hardware/oshwa-kicad/](hardware/oshwa-kicad/).

## Licence

George is open hardware. Build it, change it, share it.

- Code (camera/, scripts/, flash/): GNU GPL v3.0, see LICENSE
- Hardware (case/, hardware/): CERN-OHL-S v2, see LICENSE-HARDWARE
- Docs and photos (LOG.md, build/, docs/): CC BY-SA 4.0, see LICENSE-DOCS
