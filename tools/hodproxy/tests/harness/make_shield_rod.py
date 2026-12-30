"""Writes out/sr_loader/features/shield-rod/shield-rod.dat, the data test_bh_game_srmod.inc runs proof-shield-rod with: made from the
player's own Symphony of the Night disc and the tests' game with the Mod Loader's recipe (hodlib.sotn_shieldrod); never committed.
Without the disc nothing is written, and the suite says that it leaves that part out.

    .venv/Scripts/python.exe -I tools/hodproxy/tests/harness/make_shield_rod.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from hodlib import dumps, gamefiles, sotn_shieldrod, sotn_sprites  # noqa: E402

DISC = os.path.join(ROOT, "Castlevania - Symphony of the Night (USA).chd")
OUT = os.path.join(HERE, "out", "sr_loader", "features", "shield-rod", "shield-rod.dat")


def main():
    lack = [p for p in (DISC, gamefiles.DATA) if not os.path.exists(p)]
    if lack:
        print("SKIP: needs %s (the player's own)" % lack[0])
        return 0
    data = sotn_shieldrod.shield_rod_data(dumps.Ps1Disc(DISC), sotn_sprites.folder_reader(gamefiles.DATA))[0]
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT + ".part", "wb") as f:
        f.write(data)
    os.replace(OUT + ".part", OUT)
    print("shield-rod.dat: %d bytes from the disc" % len(data))
    return 0


if __name__ == "__main__":
    sys.exit(main())
