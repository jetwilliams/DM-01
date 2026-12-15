# Wiring: V2 prototype

No soldering. Everything plugs in.

## The stack

From the back of the camera to the front:

```
  Whisplay HAT       (on the Pi's 40-pin header, top of the stack)
  Raspberry Pi 3 A+
  PiSugar 3 Plus     (battery, under the Pi, held by its pogo pins and screws)
  tray floor
  Camera Module 3    (screwed to the outside of the tray floor, lens out)
```

| From | To | How |
|---|---|---|
| Camera Module 3 | Pi camera port (CSI) | 15-pin ribbon. It goes through the slot in the tray floor beside the camera, then up inside to the Pi. |
| PiSugar 3 Plus | Pi | Pogo pins on the underside of the Pi's 5V, GND and I2C (pins 2, 4, 6, 3, 5). Power and the battery button come through these |
| Whisplay HAT | Pi | Plugs onto all 40 header pins |
| Bluetooth remote | Pi | Wireless, Bluetooth LE. Pairing below |

## Pins in use

From the code in [camera/](../camera/). The Whisplay takes the header; nothing else is wired to it.

| Pin | GPIO | Used by |
|---|---|---|
| 3, 5 | 2, 3 | I2C: PiSugar battery (0x57), Whisplay audio codec |
| 11 | 17 | Whisplay button |
| 13 | 27 | Whisplay screen DC line |
| 16, 18, 22 | 23, 24, 25 | Whisplay RGB light |
| 19, 23, 24 | 10, 11, 8 | SPI: Whisplay screen |
| 12, 35, 38, 40 | 18, 19, 20, 21 | I2S: Whisplay speaker |
| 37 | 26 | Free. The software reads a wired shutter button here if one is fitted (not fitted on the camera as built) |

## A wired shutter button (optional, not fitted)

The software already listens for one. One leg to GPIO26 (pin 37), the other to GND (pin 39). Internal pull-up, pressed = low, 20 ms debounce. With the Whisplay on, the pins are only reachable from under the Pi.

## Pairing the Bluetooth remote

The remote is an AB Shutter3. It sends Volume Up when either button is pressed, and the camera fires on that.

Once, with the camera on and SSH open:

```
bluetoothctl
  scan on              # turn the remote on; wait for "AB Shutter3" and note its address
  pair  XX:XX:XX:XX:XX:XX
  trust XX:XX:XX:XX:XX:XX
  connect XX:XX:XX:XX:XX:XX
  quit
```

Bluetooth must come on at boot: `AutoEnable=true` in `/etc/bluetooth/main.conf`.

After that the remote reconnects by itself whenever both are on, and the camera plays a short two-note chime each time it does.
