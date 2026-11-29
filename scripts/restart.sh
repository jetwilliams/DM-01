#!/bin/bash
# Restart the camera and watch it come up.
#
#   ~/Desktop/dm01/restart.sh
#
# Needs sudo on the Pi, which is why it can't run unattended.

ssh -t dm01@dm01.local '
  sudo systemctl restart dm01
  sleep 8
  systemctl is-active dm01
  journalctl -u dm01 -n 20 --no-pager | tail -12
'
