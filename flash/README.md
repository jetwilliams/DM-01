# George SD card programmer

Writes a Raspberry Pi OS card for `dm01` and provisions it headlessly, on the
ThinkPad, in the panel's palette. Replaces Raspberry Pi Imager — same result,
but it runs in a terminal and looks like the rest of the machine.

Two files: `dmflash.py` and `dmflash.conf`. Stdlib only, no install.

---

## Before filming

1. **Fill in `dmflash.conf`.** Wi-Fi network and both passwords can be left
   blank — it prompts for them, hidden, at run time. Nothing secret is ever
   passed as an argument, so nothing shows up in `ps`.

2. **Stage the image.** The download works, but a 500 MB fetch is dead air on
   camera. Put a `raspios-*-arm64-lite.img.xz` next to `dmflash.py`, or in
   `~/Downloads`, and it's found automatically.

3. **Rehearse.** `--dry-run` walks the whole thing — every screen, a live
   progress bar — and touches no hardware. It doesn't need root either.

   ```
   python3 dmflash.py --dry-run
   ```

4. **Run it.**

   ```
   python3 dmflash.py
   ```

   Re-execs itself under `sudo` (passwordless on this box, so no prompt on
   camera). Six steps: SELF TEST · TARGET · SOURCE · CREDENTIALS · WRITE ·
   PROVISION · READY.

---

## Camera safety

Same convention as the panel. Passwords and the Wi-Fi network render as `••••`,
and the hostname reads `NODE 01`. `--details`, or the panel's existing
`~/.config/homelab/.details` file, reveals the real values — don't film that.

The mark comes from `~/.config/homelab/logo.art` when it's on the box, so the
programmer wears the same JW as the panel. Falls back to a block wordmark
otherwise.

---

## What it actually does

| Step | |
|---|---|
| TARGET | Lists removable disks only. The boot disk is filtered out before you ever see the menu, and a device passed with `--device` is rejected unless it's in that list. |
| SOURCE | Finds a staged image or downloads the current Pi OS Lite 64-bit. |
| CREDENTIALS | Hashes the password SHA-512 locally. The plaintext never reaches the card. |
| WRITE | Decompresses `.xz` in-stream and writes 4 MiB at a time, then `fsync` + `sync`. The bar tracks compressed bytes read. |
| PROVISION | Mounts partition 1 and writes `custom.toml` — hostname, user, SSH, Wi-Fi, locale. The Pi applies it on first boot and deletes it. Also stages `../camera/*.py` at `/boot/firmware/dm01/`. |

**The only irreversible moment is typing `WRITE`.** Check the size on screen
against the card in your hand first — a wrong pick here isn't recoverable.

---

## After the card is written

Card into the Pi, **ribbon connected before power**, then ~90 seconds:

```
ssh dm01@dm01.local
```

Your Mac's key is already installed, so no password. Then:

```
sudo apt update && sudo apt full-upgrade -y
sudo apt install -y python3-picamera2 python3-gpiozero python3-lgpio
rpicam-hello --list-cameras          # want imx477 in the output
cp /boot/firmware/dm01/*.py ~/     # capture.py and led.py, already on the card
```

If `dm01.local` doesn't resolve, it's mDNS rather than the Pi — find it by IP
on the Deco's client list instead.

---

## Notes

- **`custom.toml` needs Bookworm or newer.** A Bullseye image ignores it
  silently and you get a card with no user and no Wi-Fi. Use the current image.
- **Wi-Fi country is `AU`.** It sets the legal channel set; wrong code and the
  radio can refuse the band the Deco is on. The `PT`/`Europe/Lisbon` values in
  the earlier plan were wrong.
- **The Pi 3A+ has no ethernet.** Wi-Fi details wrong = a card you reflash.
  There is no second way in.
