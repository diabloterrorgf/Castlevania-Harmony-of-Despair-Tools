"""The Mod Loader and a mod you add with its own enemies (an enemy_kit block; examples/mod_enemies): Add takes the example
mod and lists it under the added mods (no kit refusal: it waits only for the game to be chosen); the same mod with a kit
shot that no module-clone recipe makes is listed as incompatible with the reason, and a kit with no enemies is refused.
Nothing is installed and the game is never started.

  .venv/Scripts/python.exe -I tools/modloader/test_added_enemy_kit.py
"""
import copy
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


manifest, files = make_example.collect()
r, row, paths = listed(make_example.make_zip(manifest, files))
check(r["id"] == "example-mod-enemies" and not r["update"], "Add takes the example mod")
check(any(not builtin and p.endswith("example-mod-enemies.hodmod") for p, builtin in paths), "as an added mod")
check(row is not None and "enemy kit" not in (row.get("reason") or "") and "shot" not in (row.get("reason") or ""),
      "no enemy-kit refusal (%s)" % (row or {}).get("reason"))

bad = copy.deepcopy(manifest)
bad["uuid"] = identity.mint()
bad["enemy_kit"]["shots"] = {"dllshotExMist": "0x87500000"}   # (no module-clone make entry in its package for it)
r, row, _ = listed(make_example.make_zip(bad, files))
check(row is not None and row.get("status") == "incompatible" and "shot" in (row.get("reason") or ""),
      "a kit shot no module-clone makes: incompatible (%s)" % (row or {}).get("reason"))

try:
    hodmod.parse_manifest(dict(manifest, enemy_kit={"package": "kit", "enemies": {}}), set(files))
    check(False, "an enemy_kit with no enemies is refused (it passed)")
except hodmod.PatchError as e:
    check("1 to 16" in str(e), "an enemy_kit with no enemies is refused (%s)" % e)

print("%d failed" % len(fails))
sys.exit(1 if fails else 0)
