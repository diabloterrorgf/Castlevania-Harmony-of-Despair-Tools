"""Put Steam's files beside an installed fork (OpenHoD) exe: steam_api64.dll and steam_appid.txt (F7.3).

    py -3 -I tools/recompfork/ship_steam.py INSTALL_DIR [--platform linux-x64] [--dll PATH]

--platform linux-x64: Valve's libsteam_api.so instead (the SDK's redistributable_bin/linux64).

The fork's Steam online modes (F7_ONLINE.md section 8) load steam_api64.dll from beside the exe, only when a Steam
mode starts; offline never needs it. The DLL is Valve's Steamworks redistributable and is never committed: it is
copied from the Mod Loader's copy (tools/modloader/loader_data/steam/steam_api64.dll, the same download its Steam
tunnel uses) unless --dll names another. App id 480 (Spacewar) per the user's decision (RECOMP_FORK_PLAN.md 6).

A missing DLL is a warning, not an error: the build is still good, and the game says "steam_api64.dll is missing"
when someone picks a Steam mode.
"""
import argparse
import os
import shutil
import sys

APP_ID = "480"
HERE = os.path.dirname(os.path.abspath(__file__))
STEAM = os.path.normpath(os.path.join(HERE, "..", "modloader", "loader_data", "steam"))
NAMES = {"windows-x64": "steam_api64.dll", "linux-x64": "libsteam_api.so"}   # (the systems with a Steam build of the fork)
DEFAULT_DLL = os.path.join(STEAM, NAMES["windows-x64"])


def ship(install_dir, dll=None, platform="windows-x64"):
    """Returns a list of what was written (paths); raises on a bad INSTALL_DIR."""
    name = NAMES[platform]
    dll = dll or os.path.join(STEAM, name)
    if not os.path.isdir(install_dir):
        raise SystemExit("ship_steam: no such install folder: %s" % install_dir)
    done = []
    appid = os.path.join(install_dir, "steam_appid.txt")
    with open(appid, "w", encoding="ascii", newline="\n") as f:
        f.write(APP_ID + "\n")
    done.append(appid)
    if os.path.isfile(dll):
        dst = os.path.join(install_dir, name)
        try:
            shutil.copy2(dll, dst)
            done.append(dst)
        except OSError as e:  # e.g. locked by a running game: the build is still good
            print("ship_steam: WARNING: cannot copy %s: %s" % (dll, e))
    else:
        print("ship_steam: WARNING: %s not found; Steam online modes will say it is missing" % dll)
    return done


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("install_dir")
    ap.add_argument("--platform", choices=sorted(NAMES), default="windows-x64")
    ap.add_argument("--dll", help="the library to copy (default: the Mod Loader's)")
    a = ap.parse_args(argv)
    for p in ship(a.install_dir, a.dll, a.platform):
        print("ship_steam: wrote", p)
    return 0


if __name__ == "__main__":
    sys.exit(main())
