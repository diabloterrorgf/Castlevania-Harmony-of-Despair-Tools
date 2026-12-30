#!/bin/sh
# HoD Mod Loader on Linux: the same program as start-modloader.cmd (opens http://localhost:8780/).
cd "$(dirname "$0")" || exit 1
if [ -x .venv/bin/python3 ]; then
  exec .venv/bin/python3 -I tools/modloader/modloader.py "$@"
fi
exec python3 -I tools/modloader/modloader.py "$@"
