# Used by Play-OpenHoD.sh and Make-Report.sh.
missing_libraries() {   # what the program and its modules need and this system doesn't have, one line each
  local f
  for f in "$1/OpenHoD" "$1"/*.so*; do
    [ -f "$f" ] && LC_ALL=C ldd "$f" 2>&1 | grep -E "not found|not a dynamic|cannot execute" | sed "s|^|$(basename "$f"): |"
  done | sort -u | head -40
}

system_facts() {
  echo "== system $(date '+%Y-%m-%d %H:%M:%S')"
  grep -E '^(PRETTY_NAME|VERSION_ID|BUILD_ID)=' /etc/os-release
  uname -srm
  getconf GNU_LIBC_VERSION
  grep -m1 'model name' /proc/cpuinfo
  free -h | head -2
  df -h "$1" | tail -1 | awk '{print "free space here: " $4}'
  echo "desktop: ${XDG_CURRENT_DESKTOP:-none}, session: ${XDG_SESSION_TYPE:-none}, screen: DISPLAY=$DISPLAY WAYLAND_DISPLAY=$WAYLAND_DISPLAY GAMESCOPE=${GAMESCOPE_WAYLAND_DISPLAY:-no}"
  echo "started by Steam: ${SteamGameId:-no}, Steam Deck: ${SteamDeck:-no}, controllers hidden by Steam: ${SDL_GAMECONTROLLER_IGNORE_DEVICES:-none}"
  echo "== missing libraries"
  missing_libraries "$1"
  echo "== graphics"
  if command -v vulkaninfo >/dev/null; then timeout 15 vulkaninfo --summary 2>&1 | grep -E 'apiVersion|deviceName|driverName|driverInfo|ERROR' ; else echo "no vulkaninfo"; fi
}

make_report() {   # SEND-THIS-BACK.tar.gz: logs and settings. No game files, no saves.
  local top="$1" list f
  list=$(cd "$top" && for f in logs OpenHoD/logs OpenHoD/OpenHoD.toml OpenHoD/openhod.json "HoD Tools/HoD Editor Files/logs"; do [ -e "$f" ] && printf '%s\n' "$f"; done)
  printf '%s\n' "$list" | tar -C "$top" --exclude='*.dmp' -czf "$top/SEND-THIS-BACK.tar.gz.new" -T - 2>/dev/null
  if gzip -t "$top/SEND-THIS-BACK.tar.gz.new" 2>/dev/null; then mv -f "$top/SEND-THIS-BACK.tar.gz.new" "$top/SEND-THIS-BACK.tar.gz"
  else rm -f "$top/SEND-THIS-BACK.tar.gz.new"; fi   # (a full disk: the report before stays)
}
