"""menu_icons frames named by a recipe's computed values (audit A9): the manifest check (hodmod._menu_icon_refs).

  .venv/Scripts/python.exe -I tools/hodlib/test_menu_icon_values.py

Takes the built Familiars mod's manifest (its card-icon-art overlays compute the card-icon frames) and gives it a
behaviour block with menu_icons named "card-icon/card_frame". Offline; nothing is written.
"""
import copy
import json
import os
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
from hodlib import hodmod  # noqa: E402

FAILS = []
BUILT = os.path.join(TOOLS, "dana_mods", "familiars.hodmod")


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def main():
    with zipfile.ZipFile(BUILT) as z:
        base = json.loads(z.read("hodmod.json").decode("utf-8"))
        names = set(z.namelist())
    if not any(o.get("build", {}) and o["build"].get("kind") == "card-icon-art" for o in base.get("overlays", [])):
        print("skip: the built Familiars mod has no card-icon-art overlay in this checkout")
        return 0

    def mod(frame, dim, needs=True, feature=False):
        m = copy.deepcopy(base)
        m["features"] = [f for f in m.get("features") or [] if f["id"] != "card-icon"]   # (the built Familiars has none)
        m["needs"] = sorted((set(m["needs"]) - {"card-icon"}) | ({"behaviour"} if needs else set()) |
                            ({"card-icon"} if feature else set()))
        if feature:
            m["features"].append({"id": "card-icon", "families": ["harmonyrecomp"], "settings": {"character": 2}})
        m["behaviour"] = {"api": 1, "families": ["harmonyrecomp"]}
        m["behaviour"]["menu_icons"] = [{"slot": "enchanted", "characters": [2], "frame": frame, "dim_frame": dim}]
        return m
    try:
        p = hodmod.parse_manifest(mod("card-icon/card_frame", "card-icon/card_dim_frame"), names)
        rows = p["behaviour"]["kinds"]["menu_icons"]
        check(rows[0]["frame"] == "card-icon/card_frame" and hodmod.menu_icon_value_ids(p) == {"card-icon"},
              "named frames of the mod's own recipe parse")
    except hodmod.PatchError as e:
        check(False, "named frames of the mod's own recipe parse (%s)" % e)

    def refused(m, part, what):
        try:
            hodmod.parse_manifest(m, names)
            check(False, "refused: %s (it parsed)" % what)
        except hodmod.PatchError as e:
            check(part in str(e), "refused: %s (%s)" % (what, str(e)[:100]))
    refused(mod("card-icon/nope", 1, feature=True), "is not a value this mod's recipes compute", "a key no recipe computes")
    refused(mod("other/card_frame", 1, feature=True), "is not a value this mod's recipes compute", "an id no recipe computes")
    # a mod that does not name the card-icon feature at all: the frames name the recipe's values
    m = mod("card-icon/card_frame", "card-icon/card_dim_frame")
    m["features"] = [f for f in m["features"] if f["id"] != "card-icon"]
    m["needs"] = [n for n in m["needs"] if n != "card-icon"]
    try:
        q = hodmod.parse_manifest(m, names)
        check("card-icon" not in [f["id"] for f in q["features"]] and hodmod.menu_icon_value_ids(q) == {"card-icon"},
              "a mod without the card-icon feature parses when a menu_icons frame names its values")
    except hodmod.PatchError as e:
        check(False, "a mod without the card-icon feature parses when a menu_icons frame names its values (%s)" % e)
    m2 = copy.deepcopy(m)
    del m2["behaviour"]
    m2["needs"] = [n for n in m2["needs"] if n != "behaviour"]
    refused(m2, "name that feature too", "the same mod without the frames still needs the feature")
    # a mod without a recipe that gives the values: the card-icon-art overlays dropped
    m = mod("card-icon/card_frame", "card-icon/card_dim_frame")
    m["overlays"] = [o for o in m["overlays"] if not (o.get("build") or {}).get("kind") == "card-icon-art"]
    refused(m, "is not a value this mod's recipes compute", "no recipe that gives the values")
    print("\nall passed" if not FAILS else "\n%d FAILED" % len(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
