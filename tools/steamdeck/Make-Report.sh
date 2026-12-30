#!/bin/bash
# Writes SEND-THIS-BACK.tar.gz again (logs and settings only): for a game that froze or a Deck that had to be restarted.
here=$(dirname "$(readlink -f "$0")")
. "$here/parts/report.sh"
unset LD_LIBRARY_PATH
mkdir -p "$here/logs"
system_facts "$here/OpenHoD" > "$here/logs/check.txt" 2>&1
make_report "$here"
t="Ready: SEND-THIS-BACK.tar.gz is in the OpenHoD folder."
echo "$t"
command -v kdialog >/dev/null && kdialog --title OpenHoD --msgbox "$t" >/dev/null 2>&1
exit 0
