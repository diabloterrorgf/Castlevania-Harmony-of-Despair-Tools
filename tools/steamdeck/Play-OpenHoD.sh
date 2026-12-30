#!/bin/bash
# Starts OpenHoD from this folder (Steam Deck or another Linux PC) and keeps a log of the start. Changes nothing outside
# this folder. After every run it writes SEND-THIS-BACK.tar.gz: logs and settings only, no game files, no saves.
here=$(dirname "$(readlink -f "$0")")
. "$here/parts/report.sh"
unset LD_LIBRARY_PATH   # (Steam puts its own older libraries first; the game needs the system's)
mkdir -p "$here/logs"
ls -t "$here"/logs/start-*.txt 2>/dev/null | tail -n +16 | while IFS= read -r f; do rm -f -- "$f"; done   # (the last 15 stay)
log="$here/logs/start-$(date +%Y%m%d-%H%M%S).txt"

say() {   # a message on the screen, when there is a desktop to show it
  echo "$1" >> "$log"
  if command -v kdialog >/dev/null; then kdialog --title OpenHoD --msgbox "$1" >/dev/null 2>&1
  elif command -v zenity >/dev/null; then zenity --info --title=OpenHoD --text="$1" >/dev/null 2>&1; fi
}

system_facts "$here/OpenHoD" >> "$log" 2>&1
lack=$(missing_libraries "$here/OpenHoD")
if [ -n "$lack" ]; then
  make_report "$here"
  say "OpenHoD can't start: this system lacks something it needs. Please send back the file SEND-THIS-BACK.tar.gz from the OpenHoD folder."
  exit 1
fi

make_report "$here"   # (now too: "Exit game" in Steam may end this script with the game)
cd "$here/OpenHoD" || exit 1
echo "== game" >> "$log"
./OpenHoD "$@" >> "$log" 2>&1 &
game=$!
trap 'kill -TERM $game 2>/dev/null' TERM INT HUP   # ("Exit game" in Steam)
wait $game; code=$?
while kill -0 $game 2>/dev/null; do wait $game; code=$?; done   # (a signal ends the first wait, not the game)
echo "== ended $(date '+%H:%M:%S') with code $code" >> "$log"
make_report "$here"
# (128 + 15, 2, 1, 9: ended from outside, by the player or by Steam)
case $code in 0|143|130|129|137) ;; *) say "OpenHoD stopped with an error (code $code). Please send back the file SEND-THIS-BACK.tar.gz from the OpenHoD folder.";; esac
exit $code
