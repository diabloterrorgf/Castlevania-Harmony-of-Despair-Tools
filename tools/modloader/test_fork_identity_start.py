"""Offline test of the Mod Loader's OpenHoD identity file at start (modloader.write_fork_identity, hodlib/forkidentity.py:
<exe folder>\\hodmods\\identity.txt in the save remap's numbers), on a temporary loader data folder and game folder
(never the real ones).

  py -3 -I tools/modloader/test_fork_identity_start.py
"""
import inspect
import json
import os
import shutil
import sys
import tempfile
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import forkchars, forkidentity, identity, itemslots, saveconvert  # noqa: E402
from modloader import modloader as ml  # noqa: E402

FAILS = []
GLYPH = itemslots.KINDS["glyph"].base
REFECTIO = "11111111-1111-4111-8111-111111111111"
LEVEL = "44444444-4444-4444-8444-444444444444"
GONE = "55555555-5555-4555-8555-555555555555"


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def main():
    tmp = tempfile.mkdtemp(prefix="forkident_start_")
    real = {k: getattr(ml, k) for k in ("DATA", "HODMODS")}
    try:
        data = os.path.join(tmp, "loader_data")
        os.makedirs(data)
        exe = os.path.join(tmp, "game", "harmonyrecomp.exe")
        os.makedirs(os.path.dirname(exe))
        slots = os.path.join(data, itemslots.REGISTRY_FILE)
        ml.DATA = data
        other = "77777777-7777-4777-8777-777777777777"
        ml.HODMODS = types.SimpleNamespace(slots_path=slots, start_on={itemslots._NATHAN}, start_item_decls={
            "version": 1, "items": [{"uuid": REFECTIO, "id": GLYPH + 8, "kind": "glyph"}], "layouts": []})
        itemslots.save_registry(slots, {"glyph": {REFECTIO: 8, other: 12}})   # (other: an item of a mod that is off)

        def fn(c):
            c.other["numbers"] = {"chapter": {GONE: 40}, "package": {GONE: 70}}
        identity.Catalog.update(os.path.join(data, "identity.json"), fn)
        # (installed now: a level at chapter 41, package 64; the kept chapter 40 / package 70 stay, nothing has them)
        pk = [{"kind": "mod", "package": 64, "folder": os.path.join(tmp, "nope"), "stages": [],
               "mod": {"uuid": LEVEL, "installed_chapter": 41}}]
        ml.write_fork_identity(exe, pk)
        p = forkidentity.path_for(exe)
        check(os.path.isfile(p), "identity.txt in the exe folder's hodmods")
        lines = [l.split()[:3] for l in open(p, encoding="utf-8") if l.strip() and not l.startswith("#")]
        check(["package", "64", LEVEL] in lines and ["package", "70", GONE] in lines, "package lines (installed + kept)")
        check(["chapter", "41", LEVEL] in lines and ["chapter", "40", GONE] in lines, "chapter lines (installed + kept)")
        check(["item", str(GLYPH + 8), REFECTIO] in lines, "the item slots' glyph as its item id")
        items = {l[2] for l in lines if l[0] == "item"}
        tackle = itemslots.pin_uuid(itemslots._NATHAN, "martial", 11)
        check(other not in items, "an item whose mod is off has no number (the game would empty the slot it is worn in)")
        check(tackle in items and itemslots.pin_uuid(itemslots._COTM, "soul", 116) not in items, "a pin only while its mod is on")
        ml.HODMODS.start_on, ml.HODMODS.start_item_decls = set(), None
        ml.write_fork_identity(exe, pk)
        check(not [l for l in open(p, encoding="utf-8") if l.startswith("item ")], "no mod on: no item")
        ml.HODMODS.start_on, ml.HODMODS.start_item_decls = {itemslots._NATHAN}, {
            "version": 1, "items": [{"uuid": REFECTIO, "id": GLYPH + 8, "kind": "glyph"}], "layouts": []}
        ml.write_fork_identity(exe, pk)
        check(saveconvert.read_identity(p) == {40: GONE, 41: LEVEL}, "saveconvert reads its chapters")
        # a package with no UUID at the kept number 70: that number is not named for the gone package
        pk2 = pk + [{"kind": "mod", "package": 70, "folder": os.path.join(tmp, "nope2"), "stages": [], "mod": {}}]
        ml.write_fork_identity(exe, pk2)
        lines2 = [l.split()[:3] for l in open(p, encoding="utf-8") if l.strip() and not l.startswith("#")]
        check(["package", "70", GONE] not in lines2 and ["package", "64", LEVEL] in lines2,
              "a kept package number held now by a package with no UUID: left out")
        ml.write_fork_identity(exe, pk)
        # unchanged numbers: the file is not written again
        t0 = os.stat(p).st_mtime_ns
        os.utime(p, ns=(t0 - 10**9, t0 - 10**9))
        ml.write_fork_identity(exe, pk)
        check(os.stat(p).st_mtime_ns == t0 - 10**9, "unchanged numbers: not rewritten")
        # the character select order (hodmods\\characters.json: forkchars.write_order, the Mod Loader's setting)
        op = forkchars.order_path_for(exe)
        check(not os.path.exists(op), "no order set: no characters.json")
        check(ml.char_order_set([LEVEL, "junk", LEVEL.upper(), GONE, 5]) == [LEVEL, GONE], "the setting keeps valid uuids, first of a repeat")
        check(ml.char_order() == [LEVEL, GONE], "the setting is stored")
        ml.write_fork_identity(exe, pk)
        check(json.load(open(op, encoding="utf-8")) == {"version": 1, "order": [LEVEL, GONE]}, "characters.json written at start")
        ml.char_order_set([])
        ml.write_fork_identity(exe, pk)
        check(not os.path.exists(op), "an empty order removes characters.json")
        # start_setup writes it on an OpenHoD build only
        src = inspect.getsource(ml.start_setup)
        i, j = src.find("fork = [], forkstamp.is_fork(fork_exe)"), src.find("write_fork_identity(fork_exe, pkgs)")
        check(0 <= i < j and "    if fork:" in src[i:j + 1], "start_setup: fork only")
    finally:
        for k, v in real.items():
            setattr(ml, k, v)
        shutil.rmtree(tmp, ignore_errors=True)
    print("\n%d failure(s)" % len(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
