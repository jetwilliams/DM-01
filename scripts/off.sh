#!/bin/bash
# Shut the camera down cleanly.
#
#   ~/Desktop/dm01/off.sh
#
# Lets dm01 drain its develop queue on the way out — KillSignal=SIGINT in the
# unit — so a print that was mid-development finishes instead of waiting for the
# next boot's backlog pass. Then halts. Wait for the green ACT LED to stop
# flickering before pulling the power.

ssh -t dm01@dm01.local '
  sudo systemctl stop dm01
  sync
  sudo shutdown -h now
' 2>/dev/null

echo
echo "  halting — wait for the green LED on the Pi to go dark, then pull the power."
