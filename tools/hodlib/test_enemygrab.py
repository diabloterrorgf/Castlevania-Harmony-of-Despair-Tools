"""Enemy grab switches outside the game (hodlib/enemygrab.py, OPENHOD_ENEMY_GRAB.md section 3): placements' "grab" become
rows (both difficulties), rows are cleaned, the kind file's text, the Enemy Maker's "can_grab" is kept and checked by the
library and a level's custom enemies. The Mod Loader's file is tested in modloader/test_kinds.py.
  .venv/Scripts/python.exe -I tools/hodlib/test_enemygrab.py"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from hodlib import customenemies, enemygrab, enemylib, hodmod, kinds  # noqa: E402

fails = []


def ok(what, cond, detail=""):
    print("%s  %s" % ("ok  " if cond else "FAIL", what), "" if cond else "-- %r" % (detail,))
    if not cond:
        fails.append(what)


def refused(fn, needle):
    try:
        fn()
    except Exception as e:  # noqa: BLE001
        return needle in str(e)
    return False


G = {"x": 600, "y": 200, "name": "zombie"}
proj = {"normal": {"enemies": [dict(G, grab="no"), {"x": 5, "y": 6, "name": "@abc", "grab": "yes"}, dict(G, x=7)]},
        "hard": {"enemies": [dict(G, grab="no"), {"x": 5, "y": 6, "name": "@abc", "grab": "no"}, dict(G, x=7, grab="yes")]}}
ok("rows: the same in both difficulties is one row, the others carry their layer; a scratch enemy is *",
   enemygrab.project_rows(proj) == [
       {"x": 600, "y": 200, "name": "zombie", "grab": "no"},
       {"x": 5, "y": 6, "name": "*", "grab": "yes", "layer": "normal"},
       {"x": 5, "y": 6, "name": "*", "grab": "no", "layer": "hard"},
       {"x": 7, "y": 200, "name": "zombie", "grab": "yes", "layer": "hard"}], enemygrab.project_rows(proj))
ok("Hard with no placements plays Normal's", enemygrab.project_rows({"normal": {"enemies": [dict(G, grab="yes")]}}) ==
   [dict(G, grab="yes")])
ok("default (no key, or a value that is not yes / no) is no row", enemygrab.project_rows(
    {"normal": {"enemies": [G, dict(G, x=1, grab=""), dict(G, x=2, grab="default"), dict(G, x=3, grab=True)]}}) == [])
ok("junk is no rows", enemygrab.project_rows(None) == [] and enemygrab.project_rows({"normal": 5}) == [] and enemygrab.clean_rows("x") == [])
ok("clean_rows: first of a placement wins, bad name / spot / layer / value left out", enemygrab.clean_rows([
    dict(G, grab="no"), dict(G, grab="yes"), dict(G, name="a b", grab="yes"), dict(G, x=-1, grab="yes"), dict(G, y=1 << 20, grab="yes"),
    dict(G, x=1, grab="yes", layer="x"), dict(G, x=2, grab="yes", layer="hard"), dict(G, x=3, grab="maybe"), 5]) ==
   [dict(G, grab="no"), dict(G, x=2, grab="yes", layer="hard")])
U1, U2 = "12345678-1234-4234-8234-123456789abc", "87654321-1234-4234-8234-123456789abc"
ok("text: kinds 1, type rows (first of a type counts), then placement rows by stage with :n / :h", enemygrab.text(
    [(U1, "no"), (U1, "yes"), (U2, "yes")], {"stage02_00": [dict(G, grab="yes", layer="hard"), dict(G, x=1, grab="no")],
                                              "bad stage": [dict(G, grab="no")]}) ==
   "kinds 1\ntype %s no\ntype %s yes\nplace:h stage02_00 600 200 zombie yes\nplace stage02_00 1 200 zombie no\n" % (U1, U2))
ok("text: no row, no file", enemygrab.text([], {}) == "" and enemygrab.text([], {"s": []}) == "")
ok("the file name and the hub feature", kinds.ENGINE_FILES.count(enemygrab.FILE) == 1 and enemygrab.HUB_ID in hodmod.ENGINE_FEATURES and
   hodmod.FEATURES.get(enemygrab.HUB_ID) == hodmod.HUB_VAR)

# the Enemy Maker's switch: kept by the library and the level's check, junk refused, default is no key
base = {"id": "eabcd", "base": "DLL_FCzombi", "kind": "variant", "name": "Grabber", "desc": "", "bestiary": True}
for v, want in (("yes", "yes"), ("no", "no"), (None, None), ("default", None), ("", None)):
    got, _a = customenemies.check_project({"custom_enemies": [dict(base, can_grab=v)]})
    ok("custom enemy can_grab %r -> %r" % (v, want), got[0].get("can_grab") == want, got[0])
ok("custom enemy can_grab junk refused", refused(lambda: customenemies.check_project({"custom_enemies": [dict(base, can_grab="maybe")]}),
                                                 "Can be grabbed must be"))
lib = enemylib.validate(dict(base, can_grab="no"))
ok("the library keeps can_grab", lib.get("can_grab") == "no" and "can_grab" not in enemylib.validate(dict(base)), lib)
ok("... and a level gets it (to_level)", enemylib.to_level(dict(lib, version=1, uuid=U1))[0].get("can_grab") == "no")
print("%d failed" % len(fails) if fails else "all passed")
sys.exit(1 if fails else 0)
