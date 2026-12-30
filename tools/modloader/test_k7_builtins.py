"""The built-in Glyphs, Shield Rod and Familiars mods in their behaviour form (plan K7: the HoD proxy retires the compiled
features glyphs.h, shieldrod.h, familiars.h), outside the game:

  * saves keep working: each mod's uuid, item_slots entries (kind, tested index, rows, text) and overlay hashes are exactly
    what the compiled versions shipped (tools/modloader/k7_golden.json, taken from the shipped .hodmod files before the
    switch), so the item numbers and pins stay as they were;
  * no compiled feature is named any more (features row, needs, settings): the mods need "behaviour" and run their Lua
    scripts, and every item the scripts read is named in the behaviour block.

  .venv/Scripts/python.exe -I tools/modloader/test_k7_builtins.py
"""
import hashlib
import json
import os
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
from hodlib import hodmod  # noqa: E402

FAILS = []
COMPILED = {"refectio", "arma-custos", "shield-rod", "familiars", "card-icon"}


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def main():
    with open(os.path.join(HERE, "k7_golden.json"), encoding="utf-8") as f:
        golden = json.load(f)
    for mid, g in sorted(golden.items()):
        path = os.path.join(os.path.dirname(HERE), "dana_mods", mid + ".hodmod")
        with zipfile.ZipFile(path) as z:
            m = json.loads(z.read("hodmod.json").decode("utf-8"))
            names = set(z.namelist())
        items = hashlib.sha256(json.dumps(m.get("item_slots"), sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        check(items == g["item_slots_sha256"], "%s: item_slots as shipped before the switch (numbers, rows, text)" % mid)
        check({o["id"]: o.get("sha256") for o in m["overlays"]} == g["overlays"],
              "%s: every overlay file hash as shipped before (chests, drops, art, tables)" % mid)
        check(m.get("uuid") == g["uuid"] and m.get("backup") == g["backup"], "%s: the same uuid and save backup" % mid)
        check(m["version"] > g["version"], "%s: version raised (%d -> %d)" % (mid, g["version"], m["version"]))
        used = {f["id"] for f in m.get("features") or []} | (set(m["needs"]) & COMPILED)
        check(not used and "behaviour" in m["needs"], "%s: no compiled feature named (%s), behaviour needed" % (
            mid, ", ".join(sorted(used)) or "none"))
        p = hodmod.Patch(path)
        b = p.m["behaviour"]
        check(b and b["scripts"] and all(s["file"] in names for s in b["scripts"]), "%s: its scripts are carried: %s" % (
            mid, ", ".join(s["id"] for s in b["scripts"])))
        check(set(it["id"] for it in p.m["item_slots"]) <= set(b["items"] if isinstance(b["items"], dict) else
                                                                  {x["name"] for x in b["items"]}),
              "%s: every item is in the script's items file" % mid)
        check("behaviour" in [f["id"] for f in p.m["features"]], "%s: the loader runs it as the behaviour engine's mod" % mid)
    rod = hodmod.Patch(os.path.join(os.path.dirname(HERE), "dana_mods", "shield-rod.hodmod")).m["behaviour"]
    check([x["name"] for x in rod["bins"]] == ["spells"] and rod["rows"] == [(1, 160, True)],
          "shield-rod: the spell data is a bin made at each start, the rod's cast row (weapon 0xA0) stays native")
    fam = hodmod.Patch(os.path.join(os.path.dirname(HERE), "dana_mods", "familiars.hodmod")).m["behaviour"]
    check(fam["kinds"]["menu_icons"][0]["frame"] == "card-icon/card_frame",
          "familiars: its card icon is a menu_icons row naming the card-icon-art frames")
    # phase 2: the loader no longer knows the four retired compiled features
    gone = COMPILED - {"card-icon"}
    check(not gone & set(hodmod.FEATURES) and "card-icon" in hodmod.FEATURES and not gone & set(hodmod.HUB_SETTINGS) and
          not gone & set(hodmod.FEATURE_DATA) and not gone & set(hodmod.CAPABILITIES),
          "refectio, arma-custos, shield-rod and familiars are gone from FEATURES, HUB_SETTINGS, FEATURE_DATA and the "
          "capabilities (card-icon stays: Nathan)")
    for fid in sorted(gone):
        try:
            hodmod.parse_manifest({"format": "hodmod", "format_version": 1, "id": "x", "version": 1, "needs": [fid],
                                   "features": [{"id": fid, "families": ["harmonyrecomp"]}], "groups": []}, set())
            check(False, "a manifest naming %s is refused (it parsed)" % fid)
        except hodmod.PatchError as e:
            check("does not have" in str(e), "a manifest naming %s is refused (%s)" % (fid, str(e)[:60]))
    print("\nall passed" if not FAILS else "\n%d FAILED" % len(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
