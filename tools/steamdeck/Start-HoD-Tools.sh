#!/bin/bash
# Starts the Mod Loader of this folder, set to the game of this folder at its first start (again when the folder has moved).
here=$(dirname "$(readlink -f "$0")")
paths="$here/HoD Tools/HoD Editor Files/paths.json"
j=$(printf '%s' "$here" | sed 's/[\\"]/\\&/g')
exe=$(sed -n 's/.*"exe": *"\([^"]*\)".*/\1/p' "$paths" 2>/dev/null)
if [ ! -e "$exe" ]; then
  printf '{"exe": "%s/OpenHoD/OpenHoD", "game_data": "%s/OpenHoD/assets", "content_root": "%s/OpenHoD/user"}\n' "$j" "$j" "$j" > "$paths"
fi
exec "$here/HoD Tools/start-modloader.sh" "$@"
