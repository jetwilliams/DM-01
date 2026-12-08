#!/bin/bash
# Push camera/ to /opt/dm01 and restart the rig.
#
#   ~/Desktop/DM-01/scripts/deploy.sh
#
# dmfocus.py and dmlook.py are root-owned on the Pi, so this
# stages into /home/dm01 and copies with sudo (passwordless since 23 Nov).

cd "$(dirname "$0")/.." || exit 1

# The recipe editor saves straight to the camera, so the camera's look file
# and presets are the newest. Bring them into the repo first, never the other
# way round, so a deploy can't overwrite an edit. Commit them afterwards.
# First V2 deploy: the camera has no look-imx708.json yet, so keep the repo copy.
scp -q dm01@dm01.local:/opt/dm01/look-imx708.json camera/look-imx708.json 2>/dev/null
mkdir -p camera/presets
scp -q 'dm01@dm01.local:/opt/dm01/presets/*.json' camera/presets/ 2>/dev/null
git diff --quiet -- camera/look-imx708.json camera/presets 2>/dev/null || \
  echo "  note: the recipe on the camera differs from the last commit — commit camera/look-imx708.json"

scp -q camera/capture.py camera/dmfocus.py camera/dmlook.py \
       camera/led.py camera/look-imx708.json camera/dmedit.py \
       camera/dmwhisplay.py camera/whisplay.py camera/shutter.wav camera/connect.wav \
       dm01@dm01.local:/home/dm01/ || exit 1
ls camera/boot-*.png >/dev/null 2>&1 && \
  { scp -q camera/boot-*.png dm01@dm01.local:/home/dm01/ || exit 1; }

ssh -t dm01@dm01.local '
  sudo cp /home/dm01/capture.py /home/dm01/dmfocus.py /home/dm01/dmlook.py \
          /home/dm01/led.py /home/dm01/look-imx708.json /home/dm01/dmedit.py \
          /home/dm01/dmwhisplay.py /home/dm01/whisplay.py /home/dm01/shutter.wav /home/dm01/connect.wav /opt/dm01/
  ls /home/dm01/boot-*.png >/dev/null 2>&1 && sudo cp /home/dm01/boot-*.png /opt/dm01/
  sudo systemctl restart dm01
  sleep 8
  systemctl is-active dm01
  journalctl -u dm01 -n 20 --no-pager | tail -10
'
