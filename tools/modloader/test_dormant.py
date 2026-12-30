"""The Mod Loader's dormant save content per mod (T-recomp-fork-uuid-tools; hodlib/savedormant.py): an OpenHoD save's
OHIT / OHEN / CHUU entries by UUID, grouped by the mod the identity catalog says owns them, said in the mod list
("this save keeps 2 items and 41 kills of Shield Rod while it is off"). Temp folders only; no game, no server.
  py -3 -I tools/modloader/test_dormant.py"""
import os
import shutil
import struct
import sys
import tempfile
import types
import uuid as uuidlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from hodlib import identity, saveconvert  # noqa: E402
from modloader import modloader as ml  # noqa: E402

FAILS = []
ROD = "aaaaaaaa-0000-4000-8000-000000000001"
SHIELD = "aaaaaaaa-0000-4000-8000-000000000002"
WORM = "aaaaaaaa-0000-4000-8000-000000000003"
LEVEL = "bbbbbbbb-0000-4000-8000-000000000001"
LEVEL_ENEMY = "bbbbbbbb-0000-4000-8000-000000000002"
STRANGER = "cccccccc-0000-4000-8000-000000000001"
OTHER_MOD = "dddddddd-0000-4000-8000-000000000001"


def check(c, what):
    print("%s %s" % ("ok  " if c else "FAIL", what))
    if not c:
        FAILS.append(what)


def b(u):
    return uuidlib.UUID(u).bytes


def main():
    tmp = tempfile.mkdtemp(prefix="dormant_")
    real = {k: getattr(ml, k) for k in ("DATA", "HODMODS")}
    try:
        data = os.path.join(tmp, "data")
        os.makedirs(data)
        ml.DATA = data

        def fn(c):
            c.see(ROD, "mod", "Shield Rod")
            c.see(SHIELD, "item/weapon", "Rod shield", owner=ROD)
            c.see(WORM, "enemy", "Rod worm", owner=ROD)
            c.see(LEVEL, "chapter", "My level")
            c.see(LEVEL_ENEMY, "enemy", "Level bat", owner=LEVEL)
        identity.Catalog.update(os.path.join(data, "identity.json"), fn)
        mods = [{"uuid": ROD, "title": "Shield Rod", "enabled": False, "id": "rod"},
                {"uuid": OTHER_MOD, "title": "Other", "enabled": True, "id": "other"}]
        ml.HODMODS = types.SimpleNamespace(list=lambda cfg: mods)
        ohit = b(SHIELD) + bytes([2, 0, 0, 0, 0]) + b(STRANGER) + bytes([1, 0, 0, 0, 0])
        ohen = b(WORM) + struct.pack(">3I", 41, 1, 5) + b(LEVEL_ENEMY) + struct.pack(">3I", 3, 1, 5)
        save = os.path.join(tmp, "savedata.dat")
        with open(save, "wb") as f:
            f.write(bytes(saveconvert.STOCK_SIZE) + saveconvert.build_area(
                [(b"OHIT", 1, 1, ohit), (b"OHEN", 1, 1, ohen)]))
        r = ml.dormant_content({}, newest=save)
        check([(m["uuid"], m["enabled"]) for m in r["mods"]] == [(ROD, False)], "the mod that is off is listed; the mod with nothing is not")
        check(r["mods"][0]["line"] == "this save keeps 1 item and 41 kills of Shield Rod while it is off", r["mods"][0]["line"])
        check(r["unowned"] == 1, "an item the catalog does not know is counted, not guessed")
        check([o["title"] for o in r["other"]] == ["My level"] and "3 kills" in r["other"][0]["line"],
              "an owner that is not a game mod (a level) is listed apart")
        mods[0]["enabled"] = True
        r = ml.dormant_content({}, newest=save)
        check(r["mods"][0]["line"] == "this save keeps 1 item and 41 kills of Shield Rod", "on: no 'while it is off'")
        stock = os.path.join(tmp, "stock.dat")
        open(stock, "wb").write(bytes(saveconvert.STOCK_SIZE))
        r = ml.dormant_content({}, newest=stock)
        check(r["mods"] == [] and r["other"] == [] and r["unowned"] == 0, "a stock save keeps nothing")
        r = ml.dormant_content({}, newest=os.path.join(tmp, "missing.dat"))
        check(r["mods"] == [] and r["notes"], "a missing save is a note")
    finally:
        for k, v in real.items():
            setattr(ml, k, v)
        shutil.rmtree(tmp, ignore_errors=True)
    print("\n%s" % ("ALL PASS" if not FAILS else "%d FAILED" % len(FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
