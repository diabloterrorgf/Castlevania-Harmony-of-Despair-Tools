"""A behaviour enemy's or shot's clone slot from the mod's enemy_kit (audit A6): `"slot": "auto"` with a `"module"`.

  .venv/Scripts/python.exe -I tools/hodlib/test_behaviour_slots.py

Offline: parse_enemies with a kit's {module: slot}, and the same through hodmod.parse_manifest (the built CotM mod's
manifest with a behaviour block).
"""
import copy
import json
import os
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
from hodlib import behaviourmod as bm, hodmod  # noqa: E402

FAILS = []
KIT = {"DLL_Abcde": 0x86000000, "dllshotAbcde": 0x86100000}


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def refused(fn, part, what):
    try:
        fn()
    except bm.BehaviourError as e:
        check(part in str(e), "refused: %s (%s)" % (what, str(e)[:90]))
        return
    check(False, "refused: %s (it parsed)" % what)


def en(**ch):
    return dict({"id": "abc", "module": "DLL_Abcde", "slot": "auto", "think": "instead", "base": "bat"}, **ch)


def sh(**ch):
    return dict({"id": "abc-shot", "module": "dllshotAbcde", "slot": "auto", "think": "beside"}, **ch)


def main():
    out = bm.parse_enemies([en()], shots=[sh()], kit_slots=KIT)
    check([(o["id"], o["slot"]) for o in out] == [("abc", 0x86000000), ("abc-shot", 0x86100000)],
          "auto takes the kit module's slot (enemy and shot)")
    out2 = bm.parse_enemies([en(slot="0x86000000")], shots=[sh(slot=0x86100000)], kit_slots=KIT)
    check(out2 == out, "the kit's own slot written out gives the same entries")
    plain = bm.parse_enemies([{"id": "abc", "slot": "0x86000000", "think": "instead", "base": "bat"}],
                             shots=[{"id": "abc-shot", "slot": "0x86100000", "think": "beside"}])
    check([(o["id"], o["slot"], o["instead"]) for o in plain] == [(o["id"], o["slot"], o["instead"]) for o in out],
          "an explicit slot without a module still parses (the same slots)")
    refused(lambda: bm.parse_enemies([en(module=None)], kit_slots=KIT), "auto needs a module", "auto without a module")
    refused(lambda: bm.parse_enemies([{"id": "abc", "slot": "auto", "think": "instead"}]), "auto needs a module",
            "auto without a kit")
    refused(lambda: bm.parse_enemies([en()]), "which it has none", "a module without an enemy_kit")
    refused(lambda: bm.parse_enemies([en(module="DLL_Zzzzz")], kit_slots=KIT), "one of the enemy_kit's", "a module not in the kit")
    refused(lambda: bm.parse_enemies([en(module="dllshotAbcde")], kit_slots=KIT), "enemy modules", "an enemy on a shot module")
    refused(lambda: bm.parse_enemies([], shots=[sh(module="DLL_Abcde")], kit_slots=KIT), "shot modules",
            "a shot on an enemy module")
    refused(lambda: bm.parse_enemies([en(module=["x"])], kit_slots=KIT), "one of the enemy_kit's", "a module that is a list")
    refused(lambda: bm.parse_enemies([en(slot="0x86200000")], kit_slots=KIT), "is at 86000000", "another slot than the module's")
    refused(lambda: bm.parse_enemies([en(), en(id="abd")], kit_slots=KIT), "listed twice", "two entries on one module")
    # through the manifest: the built CotM mod's, a made-up kit and its behaviour block
    built = os.path.join(TOOLS, "dana_mods", "cotm-enemies.hodmod")
    with zipfile.ZipFile(built) as z:
        base = json.loads(z.read("hodmod.json").decode("utf-8"))
        names = set(z.namelist())
    m = copy.deepcopy(base)
    m["needs"] = sorted(set(m["needs"]) | {"behaviour"})
    lua = "files/behaviour/a.lua"
    names |= {lua}
    m["behaviour"] = {"api": 1, "families": ["harmonyrecomp"], "scripts": [{"id": "a", "lua": lua}],
                      "enemies": [{"id": "pw", "module": "DLL_PWorm", "slot": "auto", "think": "instead", "base": "bat"}],
                      "shots": [{"id": "pws", "module": "dllshotPWorm", "slot": "auto", "think": "beside",
                                 "base": "legion_body"}]}
    p = hodmod.parse_manifest(m, names)
    got = [(e["id"], e["slot"]) for e in p["behaviour"]["enemies"]]
    check(got == [("pw", 0x87600000), ("pws", 0x87700000)],
          "through parse_manifest: the CotM kit's slots (%s)" % got)
    m2 = copy.deepcopy(m)
    m2["enemy_kit"] = None
    m2.pop("enemy_kit")
    m2.pop("item_slots", None)   # (the scripted mod's souls: packages and item_slots go together only with a kit)
    m2["needs"] = [n for n in m2["needs"] if n != "item-slots"]
    try:
        hodmod.parse_manifest(m2, names)
        check(False, "a mod without an enemy_kit refuses a module (it parsed)")
    except hodmod.PatchError as e:
        check("enemy_kit" in str(e), "a mod without an enemy_kit refuses a module (%s)" % str(e)[:80])
    # run-time spawn kinds (OpenHoD): the block's "spawn" needs "spawn-enemy" in needs_features
    m3 = copy.deepcopy(m)
    m3["behaviour"]["spawn"] = ["zombi", "DLL_FCzombi"]
    try:
        hodmod.parse_manifest(m3, names)
        check(False, "spawn without needs_features spawn-enemy is refused (it parsed)")
    except hodmod.PatchError as e:
        check("spawn-enemy" in str(e), "spawn without needs_features spawn-enemy is refused (%s)" % str(e)[:80])
    m3["needs_features"] = ["spawn-enemy"]
    p3 = hodmod.parse_manifest(m3, names)
    check(p3["behaviour"]["spawn"] == ["zombi", "DLL_FCzombi"], "with the feature: the spawn kinds parse")
    print("\nall passed" if not FAILS else "\n%d FAILED" % len(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
