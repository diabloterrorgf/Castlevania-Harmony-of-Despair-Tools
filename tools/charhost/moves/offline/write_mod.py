"""Writes a test mod with all seven library moves on the Simon frame (seat 13) as the Mod Loader writes it at Start,
for engine.cmd: movelib.make's pieces + a one-line entry script, through behaviourmod.write_mods, into
<out>\\behaviour\\movetest\\. Moves in this order (so the script states take Simon's slots 37-42 in order):
dash_tackle, slide, dodge_roll, uppercut, ground_pound, counter, backdash_triple.
usage: python -I write_mod.py <out folder>
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from hodlib import behaviourmod   # noqa: E402
from charhost import movelib      # noqa: E402

UUID = "6d6f76657465737400000000000000aa"
ORDER = ["dash_tackle", "slide", "dodge_roll", "uppercut", "ground_pound", "counter", "backdash_triple"]
# (a body table: native motion id -> animation; 45 the jump kick, 20 crouch, 42 backdash, 28 jump, 46 kick down)
BODY = {0: 0, 2: 1, 9: 2, 20: 5, 28: 3, 42: 7, 45: 12, 46: 13}


def main():
    out = sys.argv[1]
    moves = movelib.check([{"id": m} for m in ORDER] + [], "simon")
    moves[-1]["params"]["distance"] = 1.5
    pieces = movelib.make("movetest", moves, "simon", BODY, "movetest")
    files = dict(pieces["files"])
    files["files/behaviour/movetest/main.lua"] = b"-- the builder's entry script (the test's stand-in)\n"
    files["files/behaviour/movetest/motions.json"] = json.dumps(pieces["motions"]).encode()
    block = {"api": 1, "families": ["harmonyrecomp"],
             "scripts": [{"id": "movetest", "lua": "files/behaviour/movetest/main.lua"}] + pieces["scripts"],
             "data": dict(pieces["data"], motions="files/behaviour/movetest/motions.json"),
             "characters": {"movetest": {"character": UUID, "host": "simon",
                                         "scripts": ["movetest"] + [s["id"] for s in pieces["scripts"]],
                                         "motions": "motions"}}}
    parsed = behaviourmod.parse_block(block, set(files), ["harmonyrecomp"])
    behaviourmod.check_files(parsed, files)
    n = parsed["characters"]["movetest"]
    seat = {"uuid": UUID, "name": None, "id": 13, "bit": 1 << 12, "index": 12, "base": 0}
    parsed = dict(parsed, characters_data={"movetest": dict(seat, **{k: n[k] for k in behaviourmod.HOST_KEYS})})
    behaviourmod.write_mods(out, [("movetest", parsed, files, False)])
    print("written: %s" % os.path.join(out, "behaviour", "movetest"))


if __name__ == "__main__":
    main()
