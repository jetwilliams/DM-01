#!/bin/bash
# The recipe editor, in your browser.
#
#   ~/Desktop/DM-01/scripts/edit.sh
#
# Runs dmedit.py on the camera and opens the page. The camera keeps shooting
# while you edit; only LIVE borrows the sensor. ctrl-c stops the editor.

( until curl -s -o /dev/null -m 2 http://dm01.local:8080/; do sleep 1; done
  open "http://dm01.local:8080/" ) &

ssh -t dm01@dm01.local '
  pkill -f "^python3 /opt/dm01/dmedit" 2>/dev/null
  echo
  echo "  recipe editor:  http://dm01.local:8080/   (or http://$(hostname -I | cut -d" " -f1):8080/)"
  echo "  ctrl-c to stop"
  echo
  python3 /opt/dm01/dmedit.py
'
