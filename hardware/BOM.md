# Bill of materials: V2 prototype

The camera as built on 8 December 2026 (tray v0.7.20). Prices are listed prices at the time of the build, shipping not included. US$ items converted at about 1.53. A dash means the price wasn't recorded.

V1 (HQ camera, 6 mm lens) is in [BOM-v1.md](BOM-v1.md).

## Camera

| Part | Role | Bought from | Qty | Listed price | A$ |
|---|---|---|---|---|---|
| Raspberry Pi 3 Model A+ | Computer | Core Electronics | 1 | A$44.99 | 44.99 |
| Raspberry Pi Camera Module 3 (standard, autofocus) | Sensor, IMX708, 11.9 MP, autofocus lens | Core Electronics | 1 | — | — |
| Camera ribbon, 15 to 15 pin | Camera to Pi | Comes with the Camera Module 3 | 1 | included | 0.00 |
| PiSugar 3 Plus | Battery, 5000 mAh, USB-C charging, power button | Tindie (PiSugar) | 1 | US$49.99 | 76.48 |
| PiSugar Whisplay HAT | Speaker (shutter sound, remote-connected chime), screen, button. The screen is cracked and not needed to shoot | Tindie (PiSugar) | 1 | US$35.99 | 55.06 |
| AB Shutter3 Bluetooth remote | The shutter. Pairs with the Pi; either button fires | Any (sold as a phone selfie remote) | 1 | — | — |
| microSD card, 64 GB | System and photos | Any (estimate) | 1 | A$15.00 | 15.00 |
| Printed tray v0.7.20 | Body: holds the stack, the camera, two light shoes, two strap holes | Printed at home, PLA ([case/](../case/)) | 1 | — | — |
| M2 x 4 mm screws | Camera Module 3 to the tray floor (self-tap into the printed holes) | Kit | 4 | — | — |
| M2.5 screws | Pi top corners, through the tray's two ears | Kit | 2 | — | — |

## Lights (optional)

| Part | Role | Bought from | Qty | Listed price | A$ |
|---|---|---|---|---|---|
| GoPro Light Mod | Small LED light, slides into the tray's shoes on top | — | 2 | — | — |

The tray has two cold shoes (ISO 518 size), one on each grip. The lights run off their own batteries; nothing connects them to the Pi.

## Not fitted

- The 16 mm (or 6 x 6 mm) wired shutter button. The software is ready for one on GPIO26 (see [WIRING.md](WIRING.md)), but the camera as built uses the Bluetooth remote instead.
