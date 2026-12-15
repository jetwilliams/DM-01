# Software setup: V2 prototype

From a blank microSD card to a camera that shoots. You need the parts in [hardware/BOM.md](../hardware/BOM.md), assembled as in [hardware/WIRING.md](../hardware/WIRING.md), and a computer on the same Wi-Fi.

## 1. The card

Write **Raspberry Pi OS Lite (64-bit, Bookworm)** with Raspberry Pi Imager, or with [flash/](../flash/). Set:

- hostname `dm01`
- user `dm01`
- Wi-Fi and SSH on

Leave free space on the card. The photos go in their own FAT32 partition so any computer can read them.

## 2. The photos partition

Make a FAT32 partition in the free space and mount it at `/photos` with `nofail`, owned by `dm01`. A line in `/etc/fstab` like:

```
LABEL=PHOTOS  /photos  vfat  defaults,nofail,uid=dm01,gid=dm01,umask=022  0  0
```

The camera refuses to start if `/photos` isn't the real partition, so it can never write photos onto the system disk.

## 3. Boot config

In `/boot/firmware/config.txt`:

```
camera_auto_detect=1
dtparam=i2c_arm=on
dtparam=spi=on
dtparam=i2s=on
dtoverlay=wm8960-soundcard
```

The first line finds the Camera Module 3. The rest are for the PiSugar (I2C) and the Whisplay (screen on SPI, speaker on I2S). Reboot.

## 4. Packages

```
sudo apt update
sudo apt install -y python3-picamera2 python3-numpy python3-pil python3-gpiozero python3-lgpio python3-libgpiod python3-spidev alsa-utils bluez
```

PiSugar's power manager (battery level, buttons, safe shutdown):

```
curl -O https://cdn.pisugar.com/release/pisugar-power-manager.sh
sudo bash pisugar-power-manager.sh -c release
```

Pick PiSugar 3 when it asks.

## 5. The camera software

On your computer, in this repo:

```
ssh dm01@dm01.local 'sudo mkdir -p /opt/dm01/presets'
scripts/deploy.sh
scp camera/dm01.service camera/dm01-audio.service dm01@dm01.local:
ssh dm01@dm01.local 'sudo cp dm01.service dm01-audio.service /etc/systemd/system/ && sudo systemctl daemon-reload && sudo systemctl enable --now dm01-audio dm01'
```

`deploy.sh` copies the program into `/opt/dm01` and restarts the camera. Run it again after any change to `camera/`.

## 6. The remote

Pair the Bluetooth remote: [hardware/WIRING.md](../hardware/WIRING.md#pairing-the-bluetooth-remote).

## 7. Shoot

Turn the remote on and press. Each press saves an ungraded frame to `/photos/V2/FLAT/`. Plug the camera in to charge and it develops them into the finished black-and-white prints in `/photos/V2/`.
