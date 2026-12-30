"""The game's files are found whatever the letters of their names, on a disk that tells big and small ones apart as Android's does.
  py -3 -I tools/hodlib/test_spelled.py
On Windows it switches that on for a temporary folder of its own (fsutil, needs no rights)."""
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import gamepaths, hodmod   # noqa: E402

FAILS = []


def check(ok, what):
    print(("ok    " if ok else "FAIL  ") + what)
    if not ok:
        FAILS.append(what)


def write(root, rel, data):
    path = os.path.join(root, *rel.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


with tempfile.TemporaryDirectory(prefix="spelled_") as tmp:
    if os.name == "nt":
        subprocess.run(["fsutil.exe", "file", "setCaseSensitiveInfo", tmp, "enable"], capture_output=True)
    write(tmp, "probe/Aa", b"")
    if os.path.exists(os.path.join(tmp, "probe", "aa")):
        print("SKIPPED: this disk can't tell big and small letters apart")
        sys.exit(0)
    game, dlc = os.path.join(tmp, "game"), os.path.join(tmp, "dlc")
    name = next(n for n in ("2DFBA40020122B64483033DAAF9ABDCA3D88E1CB58",) if gamepaths.is_official(n))
    write(game, "data/sound/SE_Presets.xsb", b"base")
    write(dlc, name + "/000info/package15.dat", b"")
    write(dlc, name + "/data/sound/VX_CIMON.xsb", b"voice")
    write(dlc, name + "/data/Menu/chara_SEL09.dds", b"art")
    stack = hodmod.Stack(game, None, dlc)
    check(stack.original("dlc:15/data/sound/VX_CIMON.xsb") == b"voice", "a DLC's file with capitals")
    check(stack.original("dlc:15/data/menu/chara_sel09.dds") == b"art", "and one in a folder with capitals")
    check(stack.original("data/sound/se_presets.xsb") == b"base", "a file of the game itself")
    check(stack.original("dlc:15/data/menu/none.dds") is None and stack.original("data/none/none.dds") is None, "what isn't there stays missing")
    check(stack.has_folder("dlc:15/data/menu/new.dds") and not stack.has_folder("dlc:15/data/none/new.dds"), "a new file's folder")
    check(hodmod.shadowing_packages(dlc, {"target": "data/menu/chara_sel09.dds"}) == [name], "a package with a file of that name")
    check(gamepaths.spelled(game, "data/sound/New.dds") == os.path.join(game, "data", "sound", "New.dds"), "a new file keeps its own letters")
    write(game, "data/sound/se_presets.xsb", b"other")
    check(open(gamepaths.spelled(game, "data/sound/se_presets.xsb"), "rb").read() == b"other", "the very name goes first")
print("%d FAILED" % len(FAILS) if FAILS else "all passed")
sys.exit(bool(FAILS))
