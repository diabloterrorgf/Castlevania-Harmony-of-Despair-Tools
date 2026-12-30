"""The Mod Loader and a mod you add with its own enemies (examples/mod_enemies, format 2 since
T-recomp-fork-mod2-own-mods): Add takes the example mod and lists it under the added mods (no kit refusal: it waits only
for the game to be chosen). The format 1 rules are checked on the example as it was in format 1 (FORMAT1, its version 2):
a kit shot that no module-clone recipe makes is listed as incompatible with the reason (in the form without slots and in
the older form with a slot), and a kit with no enemies is refused.
Nothing is installed and the game is never started.

  .venv/Scripts/python.exe -I tools/modloader/test_added_enemy_kit.py
"""
import copy
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
EX = os.path.join(os.path.dirname(TOOLS), "examples", "mod_enemies")
sys.path.insert(0, TOOLS)
sys.path.insert(0, EX)
from hodlib import hodmod, identity  # noqa: E402
from modloader import hodmods  # noqa: E402
import make_example  # noqa: E402

fails = []


def check(c, w):
    print(("ok  " if c else "FAIL"), w)
    c or fails.append(w)


def listed(data):
    """The Mod Loader's list entry of `data` added to an empty loader (no game chosen)."""
    tmp = tempfile.mkdtemp(prefix="addedkit_")
    try:
        b, d = os.path.join(tmp, "b"), os.path.join(tmp, "d")
        os.makedirs(b)
        store = {}
        M = hodmods.Mods(b, d, lambda n, x: store.get(n, x), lambda n, v: store.__setitem__(n, v), lambda c: None,
                         None, lambda c: [])
        M.restore_files = lambda cfg: []
        r = M.add(data)
        M.__dict__.pop("_patches", None)
        rows = [e for e in M.list({}) if e.get("id") == r["id"]]
        return r, (rows[0] if rows else None), M.paths()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# (the example as format 1 had it, version 2: an enemy_kit block in its own package; examples/mod_enemies is format 2 now)
FORMAT1 = json.loads(r"""{
 "format": "hodmod",
 "format_version": 1,
 "id": "example-mod-enemies",
 "uuid": "7c1e4f2a-9b3d-4e5f-8a6b-2c4d6e8f0a1b",
 "version": 2,
 "title": "Example: a mod's own enemy (Mist Bat)",
 "summary": "Example for mod makers: one new enemy, the Mist Bat, that the Level Editor lists under the mod's enemies and levels can place. It is a clone of the Bat made on your PC from your own DLC, with its own name, stats and Compendium picture, and a small Lua script beside the Bat's own code. It has no fixed address slot, so it runs in OpenHoD only. Not a finished mod.",
 "author": "HoD Map Editor",
 "online": "safe",
 "needs": [
  "packages",
  "behaviour"
 ],
 "needs_features": [
  "enemy-by-module"
 ],
 "touches": [],
 "groups": [],
 "builds": [
  {
   "name": "harmonyrecomp-v0.6.0-2d977c2",
   "family": "harmonyrecomp",
   "tested": false
  },
  {
   "name": "harmonyrecomp-v0.6.0",
   "family": "harmonyrecomp",
   "tested": false
  }
 ],
 "packages": [
  {
   "id": "kit",
   "title": "Example mod enemies",
   "built_package": 10,
   "max_package": 63,
   "uuid": "c673eda4-58ab-5f84-8863-af6f5a558f08",
   "make": {}
  }
 ],
 "enemy_kit": {
  "package": "kit",
  "recipes": [
   {
    "kind": "module-clone",
    "params": {
     "template": "DLL_FCbat",
     "name": "DLL_ExBat",
     "what": "Mist Bat",
     "art": "template",
     "strings": {
      "sprite": "data/enemy/{name}/p_FCbat.opd",
      "common_sprite": "data/enemy/{name}/p_none.opd",
      "module_name": "{name}"
     }
    }
   }
  ],
  "enemies": {
   "DLL_ExBat": {
    "title": "Mist Bat",
    "desc": "A bat that lives in the castle's\nlower mists.",
    "boss": false,
    "template": "DLL_FCbat",
    "voice": null,
    "stats": {
     "hp": 24,
     "attack": 6,
     "defense": 0,
     "points": 12
    },
    "kit_shots": []
   }
  },
  "shots": [],
  "items": [],
  "templates": [
   4
  ],
  "files": {
   "DLL_ExBat/portrait.png": "files/kit/portrait.png"
  }
 },
 "behaviour": {
  "api": 1,
  "families": [
   "harmonyrecomp"
  ],
  "scripts": [
   {
    "id": "main",
    "lua": "files/behaviour/main.lua"
   }
  ],
  "enemies": [
   {
    "id": "mistbat",
    "module": "DLL_ExBat",
    "think": "beside",
    "base": "bat"
   }
  ]
 }
}""")
FORMAT1_FILES = {"files/packages/kit/data/example_mod_enemies.txt": b"Example mod enemies: the package the Mist Bat's kit is made in."}

manifest, files = make_example.collect()
r, row, paths = listed(make_example.make_zip(manifest, files))
check(r["id"] == "example-mod-enemies" and not r["update"], "Add takes the example mod")
check(any(not builtin and p.endswith("example-mod-enemies.hodmod") for p, builtin in paths), "as an added mod")
check(row is not None and "enemy kit" not in (row.get("reason") or "") and "shot" not in (row.get("reason") or ""),
      "no enemy-kit refusal (%s)" % (row or {}).get("reason"))

check(manifest["format_version"] == 2, "the example is format 2")
r, row, _ = listed(make_example.make_zip(FORMAT1, dict(files, **FORMAT1_FILES)))
check(r["id"] == "example-mod-enemies" and row is not None and "enemy kit" not in (row.get("reason") or ""),
      "the format 1 example is still taken (%s)" % (row or {}).get("reason"))
files = dict(files, **FORMAT1_FILES)
bad = copy.deepcopy(FORMAT1)
bad["uuid"] = identity.mint()
bad["enemy_kit"]["shots"] = ["mist-ball"]   # (no module-clone make entry in its package for it)
r, row, _ = listed(make_example.make_zip(bad, files))
check(row is not None and row.get("status") == "incompatible" and "shot" in (row.get("reason") or ""),
      "a kit shot no module-clone makes: incompatible (%s)" % (row or {}).get("reason"))

old = copy.deepcopy(FORMAT1)   # (the older form: every enemy and shot has a slot; kept until T-recomp-fork-drop-hardcoded-mods)
old["uuid"] = identity.mint()
old.pop("needs_features")
old["enemy_kit"]["recipes"][0]["params"]["slot"] = "0x87400000"
old["enemy_kit"]["enemies"]["DLL_ExBat"]["slot"] = "0x87400000"
old["enemy_kit"]["shots"] = {"dllshotExMist": "0x87500000"}
old["behaviour"]["enemies"][0].update(slot="auto")
r, row, _ = listed(make_example.make_zip(old, files))
check(row is not None and row.get("status") == "incompatible" and "shot" in (row.get("reason") or ""),
      "the same in the older form with slots: incompatible (%s)" % (row or {}).get("reason"))
mixed = copy.deepcopy(old)
mixed["enemy_kit"]["shots"] = ["mist-ball"]
try:
    hodmod.parse_manifest(mixed, set(files))
    check(False, "a mod with slots and without in one kit is refused (it passed)")
except hodmod.PatchError as e:
    check("has a slot" in str(e), "a mod with slots and without in one kit is refused (%s)" % str(e)[:70])

try:
    hodmod.parse_manifest(dict(FORMAT1, enemy_kit={"package": "kit", "enemies": {}}), set(files))
    check(False, "an enemy_kit with no enemies is refused (it passed)")
except hodmod.PatchError as e:
    check("one or more" in str(e), "an enemy_kit with no enemies is refused (%s)" % e)

print("%d failed" % len(fails))
sys.exit(1 if fails else 0)
