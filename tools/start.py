"""Start the level editor or the mod loader: what the launchers next to the game run.

  python tools/start.py editor [--port 8765] [--no-browser]
  python tools/start.py loader [--no-browser]
  --ask-terms   ask for the Terms of Service first, once (hodlib/termsgate.py; the launchers a player clicks pass it)

Finds the game (hodlib.gamepaths), builds the editor's asset library from the game's own files the first time
(and again when the installed DLC changes), starts the tool and opens it in the browser.
"""
import json
import os
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser

TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)
sys.stdout.reconfigure(line_buffering=True)   # (each line shows at once, also when not in a console)
from hodlib import apprun, gamepaths  # noqa: E402

ROOT = gamepaths.ROOT
LIB = os.path.join(ROOT, "library")
STAMP = os.path.join(LIB, "built_from.json")
MARKER = os.path.join(LIB, "build_incomplete")   # there while a build runs: one that was cut off is redone
LIBRARY_FORMAT = 3   # raise when the extractors change what they produce (2: DLC sprites found under any folder name;
#                      3: true sprite colours and mirroring, gimmick pictures)
GIMMICK_FORMAT = 3   # raise when only the gimmick pictures change (redoes just that step; 2: candles by mount and style with glows,
#                      switch handle, every gear0/gearobj picture, cell blocks, needle blades; 3: the DLC picture packs of
#                      eraseWall and attackBreakWall)
SPRITE_FORMAT = 2    # raise when only the enemy sprites change (redoes just that step; 2: the Ectoplasm, Man-eating Plant,
#                      Spittle Bone, Fleaman, Gurkha Master, Death and the three demons drawn as the game draws them)
QUICK_STEPS = {"gimmicks": "extract-gimmick-sprites", "sprites": "extract-sprites"}   # (stamp key -> the step it redoes)


def fail(msg):
    print("\n" + msg)
    sys.exit(1)


def sources(paths):
    """What the library is made from: the game data folder and the official DLC packages installed."""
    mk = os.path.join(paths["content_root"] or "", "0000000000000000", gamepaths.TITLE_ID, "00000002")
    pkgs = sorted(d for d in os.listdir(mk) if os.path.isdir(os.path.join(mk, d)) and gamepaths.is_official(d)) \
        if os.path.isdir(mk) else []
    return {"game_data": os.path.normcase(paths["game_data"]), "packages": pkgs, "format": LIBRARY_FORMAT, "gimmicks": GIMMICK_FORMAT,
            "sprites": SPRITE_FORMAT}


def _lock_library():
    """One library build at a time (two launcher windows at the first start): an OS lock that ends with the process."""
    os.makedirs(LIB, exist_ok=True)
    f = open(os.path.join(LIB, ".build.lock"), "a+")
    f.seek(0)
    try:
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        fail("Another editor window is building the library right now: wait until it opens the editor.")
    return f   # (kept open: the lock lasts as long as this process)


def ensure_library(paths):
    want = sources(paths)
    try:
        with open(STAMP, encoding="utf-8") as f:
            have = json.load(f)
    except (OSError, ValueError):
        have = None
    if not isinstance(have, dict):   # (a damaged record: built again)
        have = None
    built = os.path.exists(os.path.join(LIB, "index.json")) and not os.path.exists(MARKER)
    if have is None and built:   # a library built before this record existed: older than format 2, so built again
        have = dict(want, format=1)
    if have is not None:
        have.setdefault("sprites", 1)   # (a library from before the sprites had a number of their own)
    if have == want and built:
        return
    rest = lambda d: {k: v for k, v in d.items() if k not in QUICK_STEPS}   # noqa: E731
    if built and have and rest(have) == rest(want):
        lock = _lock_library()   # only the gimmick pictures or enemy sprites changed: redo those steps alone (no full build)
        for key, step in QUICK_STEPS.items():
            if have.get(key) == want[key]:
                continue
            print("Updating the editor's %s..." % ("gimmick pictures" if key == "gimmicks" else "enemy sprites"))
            if apprun.run_child(apprun.command(step), cwd=ROOT) != 0:
                fail("Updating the %s failed. The messages above say why; the next start tries again." % key)
        with open(STAMP, "w", encoding="utf-8") as f:
            json.dump(want, f, indent=1)
        lock.close()
        return
    lock = _lock_library()
    print("Building the editor's library from your game files (first run, or the installed DLC changed).")
    print("This takes a few minutes; it only happens again when you add or remove DLC.\n")
    t0 = time.time()
    open(MARKER, "w").close()   # removed only once every step has finished
    if os.path.exists(STAMP):
        os.remove(STAMP)
    for step in ("extract-library", "extract-portraits", "extract-sprites", "extract-gimmick-sprites"):
        if apprun.run_child(apprun.command(step), cwd=ROOT) != 0:
            fail("Building the library failed (%s). The messages above say why; the next start tries again." % step)
    with open(STAMP, "w", encoding="utf-8") as f:
        json.dump(want, f, indent=1)
    os.remove(MARKER)
    lock.close()
    print("\nLibrary ready (%.0f s)." % (time.time() - t0))


def running(port, path):
    try:
        with urllib.request.urlopen("http://127.0.0.1:%d%s" % (port, path), timeout=2) as r:
            return r.status == 200
    except OSError:
        return False


def open_browser(url):
    if "--no-browser" not in sys.argv:
        apprun.open_url(url)


def editor(port):
    paths = gamepaths.detect()
    from hodlib import openhodplace
    other = bool(paths["exe"]) and not openhodplace.is_openhod(paths["exe"])   # (another build beside the tools or in paths.json)
    if other or not gamepaths.valid_game_data(paths["game_data"]):
        fail("%s Open the Mod Loader tab: it asks for OpenHoD by itself (install it, or say where it is). Then open this tab "
             "again.%s" % ("The game found (%s) is not OpenHoD." % os.path.dirname(paths["exe"]) if other else
                           "OpenHoD is not set up yet.", gamepaths.override_problem()))
    print("Game files:     ", paths["game_data"])
    print("DLC and saves:  ", paths["content_root"])
    print("Game:           ", paths["exe"] or "(OpenHoD.exe not found: Play is unavailable)")
    print()
    url = "http://localhost:%d/" % port
    if running(port, "/api/index"):   # already open (another launcher window)
        print("The editor is already running:", url)
        open_browser(url)
        return
    ensure_library(paths)
    threading.Thread(target=lambda: (_wait(port), open_browser(url)), daemon=True).start()
    print("Level editor:", url, "  (keep this window open while you edit; closing it stops the editor)\n")
    sys.exit(apprun.run_child(apprun.command("editor-server", "--port", str(port)), cwd=ROOT))


def _wait(port):
    for _ in range(100):
        if running(port, "/api/index"):
            return
        time.sleep(0.2)


def loader():
    print("Mod loader: keep this window open while you use it; closing it stops the loader.\n")
    extra = [a for a in sys.argv[2:] if a in ("--no-browser",)]
    sys.exit(apprun.run_child(apprun.command("loader-server", *extra), cwd=ROOT))


def main():
    from hodlib.version import NAME, VERSION
    print("%s %s" % (NAME, VERSION))
    args = sys.argv[1:]
    what = args[0] if args else "editor"
    port = int(args[args.index("--port") + 1]) if "--port" in args else 8765
    if "--ask-terms" in args and what in ("editor", "loader"):   # (before anything is read or written)
        from hodlib import termsgate
        if not termsgate.ask(ROOT, None if "--no-browser" in args else apprun.open_url):
            print("Closed: nothing was changed.")
            sys.exit(termsgate.CLOSED)
    if what == "editor":
        editor(port)
    elif what == "loader":
        loader()
    else:
        fail("usage: start.py editor|loader")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:   # (Ctrl+C in the window: stop quietly; the server it started has stopped too)
        print("\nStopped.")
        sys.exit(0)
