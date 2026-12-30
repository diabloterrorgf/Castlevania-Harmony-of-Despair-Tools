"""Build the PRIVATE Steam Deck package: OpenHoD for Linux with the player's own game files, HoD Tools, start scripts and a guide.

  python3 -I tools/make_deck_package.py [--game recomps/hodfork/game_linux] [--tools "dist/linux/HoD Tools"] [--out dist/private]
      -> OUT/OpenHoD-PRIVATE/ and OUT/PRIVATE-OpenHoD-with-my-own-game-files.tar.gz

For the player's own Deck only: it holds game files, so it is never published or shared (its names say so). Runs on Linux after
`linux_build.sh game package`. It reads the game folder and changes nothing in it. The save starts empty: only the installed DLC of
its user folder comes along. (C-fork-linux-first-run, docs/research/STEAM_DECK_FIRST_RUN.md)
"""
import argparse
import os
import shutil
import sys
import tarfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(ROOT, "tools")
sys.path.insert(0, TOOLS)
from hodlib import modulelib  # noqa: E402
from modloader import gamesettings  # noqa: E402

FOLDER = "OpenHoD-PRIVATE"
ARCHIVE = "PRIVATE-OpenHoD-with-my-own-game-files.tar.gz"
DLC = "0000000000000000"   # (in user/: the installed DLC; every other folder there is a profile with its saves)
NEEDS = ("OpenHoD", "openhod.json", "assets/data/stage", "user/" + DLC)
SKIP = ("user", "logs", "cache", "screenshots", "openhod_mods", "content")   # (what running the game leaves behind)
SETTINGS = {"ui.fullscreen": True, "harmony.save_location": "install"}


def make(game, tools, out):
    for n in NEEDS:
        if not os.path.exists(os.path.join(game, n)):
            raise SystemExit("%s has no %s: not a complete game folder" % (game, n))
    if not os.path.isfile(os.path.join(tools, "start-modloader.sh")):
        raise SystemExit("%s is not the HoD Tools package (linux_build.sh package)" % tools)
    top = os.path.join(out, FOLDER)
    shutil.rmtree(top, ignore_errors=True)
    dst = os.path.join(top, "OpenHoD")
    shutil.copytree(game, dst, ignore=lambda d, names: [n for n in names if n.endswith((".dmp", ".bak")) or
                                                       (os.path.samefile(d, game) and n.lower() in SKIP)])   # (links: their files)
    shutil.copytree(os.path.join(game, "user", DLC), os.path.join(dst, "user", DLC))
    gamesettings.write(os.path.join(dst, "OpenHoD"), SETTINGS)
    shutil.copytree(tools, os.path.join(top, "HoD Tools"))
    src = os.path.join(TOOLS, "steamdeck")
    for n in os.listdir(src):
        if n == "GUIDE.txt":
            continue
        p = os.path.join(src, n)
        (shutil.copytree if os.path.isdir(p) else shutil.copyfile)(p, os.path.join(top, n))
    for d, _, fs in os.walk(top):
        os.chmod(d, 0o755)
        for f in fs:
            p = os.path.join(d, f)
            os.chmod(p, 0o755 if f.endswith(".sh") or modulelib.is_elf(p) else 0o644)
    size = sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(top) for f in fs)
    with open(os.path.join(src, "GUIDE.txt"), encoding="utf-8") as f:   # (the stick holds the archive, smaller than the folder)
        guide = f.read().replace("{folder}", FOLDER).replace("{archive}", ARCHIVE).replace("{need}", str(int(size / 1e9) + 1))
    for p in (os.path.join(top, "READ ME FIRST.txt"), os.path.join(out, "READ ME FIRST.txt")):
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(guide)
    return top, size


def pack(top, out):
    path = os.path.join(out, ARCHIVE)

    def plain(i):
        i.uid = i.gid = 0
        i.uname = i.gname = ""
        return i
    with tarfile.open(path, "w:gz", compresslevel=5) as t:
        t.add(top, os.path.basename(top), filter=plain)
    return path


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--game", default=os.path.join(ROOT, "recomps", "hodfork", "game_linux"))
    ap.add_argument("--tools", default=os.path.join(ROOT, "dist", "linux", "HoD Tools"))
    ap.add_argument("--out", default=os.path.join(ROOT, "dist", "private"))
    a = ap.parse_args()
    top, size = make(os.path.abspath(a.game), os.path.abspath(a.tools), os.path.abspath(a.out))
    path = pack(top, os.path.abspath(a.out))
    print("PRIVATE package (game files inside, never share it): %s (%.0f MB), %s (%.0f MB)"
          % (top, size / 1e6, path, os.path.getsize(path) / 1e6))


if __name__ == "__main__":
    main()
