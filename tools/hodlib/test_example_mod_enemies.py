"""The example mod with its own enemy (examples/mod_enemies, docs/HODMOD_REFERENCE_FOR_AI.md 9.0a), end to end offline:
it packs and passes the Mod Loader's checks for a mod you add, its committed .hodmod is what the folder packs to, the
Level Editor's palette lists its enemy as an added game mod's, a level names it by UUID and a chapter that places it
needs the mod by UUID; with the mod off or missing the level still opens but its build and Start refuse it.

  .venv/Scripts/python.exe -I tools/hodlib/test_example_mod_enemies.py

Offline; writes only to a temp folder. test_added_mod_enemies.py has the general rules (clashes, slots).
"""
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(TOOLS)
EX = os.path.join(ROOT, "examples", "mod_enemies")
sys.path.insert(0, TOOLS)
sys.path.insert(0, EX)
from hodlib import customenemies as ce, enemylib, hodmod, levelrefs  # noqa: E402
import make_example  # noqa: E402

FAILS = []
NAME = "DLL_ExBat"


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def main():
    tmp = tempfile.mkdtemp(prefix="exmodenemy_")
    saved = (ce.ADDED_MODS_DIR, ce.BUILTIN_MODS_DIR, ce.MOD_ENEMY_STORE, ce.MOD_STATE_FILE)
    try:
        run(tmp)
    finally:
        ce.ADDED_MODS_DIR, ce.BUILTIN_MODS_DIR, ce.MOD_ENEMY_STORE, ce.MOD_STATE_FILE = saved
        ce._KIT_CACHE.clear()
        shutil.rmtree(tmp, ignore_errors=True)
    print("\nall passed" if not FAILS else "\n%d FAILED" % len(FAILS))
    return 1 if FAILS else 0


def fake_kit(store, mod_id, mod_uuid, slot):
    """What the Mod Loader's kit build leaves in work/mod_enemies for the enemy (before its module and host library are
    built: the editor's list reads it with need_module=False)."""
    d = os.path.join(store, mod_id, NAME)
    os.makedirs(os.path.join(d, "sprites", NAME))
    with open(os.path.join(d, "sprites", NAME, "p_FCbat.opd"), "wb") as f:
        f.write(b"opd")
    shutil.copy(os.path.join(EX, "files", "kit", "portrait.png"), os.path.join(d, "portrait.png"))
    with open(os.path.join(d, ce.KIT_FILE), "w", encoding="utf-8") as f:
        json.dump({"format": ce.KIT_FORMAT, "mod": mod_id, "name": NAME, "title": "Mist Bat", "desc": "x",
                   "boss": False, "template": "DLL_FCbat", "image_base": "0x%08X" % slot,
                   "stats": {"hp": 24, "attack": 6, "defense": 0, "points": 12}, "sprites": [NAME],
                   "portrait": "portrait.png", "mod_uuid": mod_uuid}, f)


def run(tmp):
    # 1. the folder packs, as the Mod Loader reads a mod you add, and the committed .hodmod is that pack
    manifest, files = make_example.collect()
    check(make_example.problems(manifest, files) is None, "the example passes the Mod Loader's checks for an added mod")
    data = make_example.make_zip(manifest, files)
    with open(make_example.OUT, "rb") as f:
        check(f.read() == data, "examples/mod_enemies/example-mod-enemies.hodmod is up to date (make_example.py)")
    p = hodmod.Patch(data)
    kit = p.m["enemy_kit"]
    slot = kit["enemies"][NAME]["slot"]
    check(list(kit["enemies"]) == [NAME] and kit["enemies"][NAME]["template"] == "DLL_FCbat",
          "its enemy_kit has one Bat clone")
    check(all(r["kind"] == "module-clone" for r in kit["recipes"]), "made by module-clone only")
    check(not [n for n in files if n.lower().endswith((".dll", ".exe", ".o", ".aot"))], "no native code in it")
    check([(e["id"], e["slot"], e["instead"]) for e in p.m["behaviour"]["enemies"]] == [("mistbat", slot, False)],
          "its behaviour enemy (think beside) takes the kit module's slot (slot auto)")
    bad = json.loads(json.dumps(manifest))
    bad["enemy_kit"]["enemies"][NAME]["template"] = "DLL_Nope1"
    check(make_example.problems(bad, files) is not None, "a template that is not a clone template is refused")
    bad = json.loads(json.dumps(manifest))
    bad["enemy_kit"]["files"]["DLL_Other/portrait.png"] = "files/kit/portrait.png"
    check(make_example.problems(bad, files) is not None, "a kit file of an enemy the kit lacks is refused")

    # 2. added in the Mod Loader: the editor's kits know it
    added, builtin, store = (os.path.join(tmp, n) for n in ("added", "builtin", "kits"))
    os.makedirs(added)
    os.makedirs(builtin)
    ce.ADDED_MODS_DIR, ce.BUILTIN_MODS_DIR, ce.MOD_ENEMY_STORE = added, builtin, store
    ce.MOD_STATE_FILE = os.path.join(tmp, "hodmods.json")
    mod_path = os.path.join(added, "example-mod-enemies.hodmod")
    with open(mod_path, "wb") as f:
        f.write(data)
    mid, uuid = manifest["id"], manifest["uuid"]
    km = ce.kit_mods()
    check(mid in km and km[mid]["builtin"] is False and km[mid]["uuid"] == uuid and km[mid]["names"] == {NAME: slot},
          "kit_mods: an added mod with its enemy and slot")
    check(slot in ce.kit_slots() and NAME.lower() in ce.mod_module_names(),
          "its slot and module name are taken (no level's clone gets them)")
    used = enemylib.used_slots   # (this PC's own enemy library left out)
    enemylib.used_slots = lambda market=None: set()
    try:
        check(slot not in {enemylib.free_slot(tmp) for _ in range(60)}, "a new clone never gets its slot")
    finally:
        enemylib.used_slots = used

    # 3. the editor's palette, once the Mod Loader has made its kit
    base = "mod:%s/%s" % (mid, NAME)
    fake_kit(store, mid, uuid, slot)
    with open(ce.MOD_STATE_FILE, "w", encoding="utf-8") as f:
        json.dump({mid: {"enabled": True}}, f)
    rows = [r for r in ce.mod_enemies() if r["base"] == base]
    check(len(rows) == 1 and rows[0]["title"] == "Mist Bat" and rows[0]["added"] is True and
          rows[0]["mod_uuid"] == uuid and rows[0]["picture"], "the palette lists the Mist Bat as an added game mod's")
    check(bool(rows) and not rows[0]["ready"] and "module" in (rows[0]["why"] or ""),
          "not ready until its module and host library are built (%s)" % (rows[0]["why"] if rows else None))
    k = ce.read_mod_enemy(base, need_module=False)
    check(k["stats"]["hp"] == 24 and k["template"] == "DLL_FCbat" and k["image_base"] == slot, "its kit reads back")

    # 4. a level that places it: named by UUID, the chapter needs the mod by UUID
    proj = {"custom_enemies": [{"id": "m1", "base": base, "mod": {"uuid": uuid, "name": manifest["title"]},
                                "enemy": {"uuid": levelrefs.enemy_uuid(uuid, NAME), "name": NAME}}]}
    check(levelrefs.resolve_mod_enemies(proj) == [] and proj["custom_enemies"][0]["base"] == base,
          "a level's {mod, enemy} UUIDs give its base")
    need = ce.added_mod_refs(proj["custom_enemies"])
    check(need == [{"uuid": uuid, "name": km[mid]["title"]}] and ce.mod_ids(proj["custom_enemies"]) == [],
          "the chapter needs it by UUID (needs_mods added), not as a built-in id")
    pkg = os.path.join(tmp, "pkg")
    os.makedirs(os.path.join(pkg, "data", "enemy"))
    ce.write_recipe(pkg, {"format": ce.RECIPE_FORMAT_MOD, "enemies": proj["custom_enemies"]})
    cn = ce.chapter_needs(pkg)
    check(cn["format"] == ce.FORMAT_MOD_ENEMIES and cn["needs_mods_added"] == need, "chapter_needs says so")

    # 5. the mod turned off: listed, not ready, and the install path refuses it
    with open(ce.MOD_STATE_FILE, "w", encoding="utf-8") as f:
        json.dump({mid: {"enabled": False}}, f)
    try:
        ce.read_mod_enemy(base, need_module=False, need_on=True)
        check(False, "a turned-off mod's enemy is refused for play (it passed)")
    except ce.CustomEnemyError as e:
        check("turned off" in str(e), "a turned-off mod's enemy is refused for play (%s)" % str(e)[:70])

    # 6. the mod removed: the level still opens (strict=False keeps its base), a build refuses it with what to do
    os.remove(mod_path)
    ce._KIT_CACHE.clear()
    check(mid not in ce.kit_mods() and not [r for r in ce.mod_enemies() if r["base"] == base],
          "a removed mod's enemy leaves the palette")
    gone = json.loads(json.dumps(proj))
    levelrefs.resolve_mod_enemies(gone, strict=False)
    check(gone["custom_enemies"][0]["base"] == base, "a level with it still opens (its enemy kept as it was)")
    try:
        levelrefs.resolve_mod_enemies(gone)
        check(False, "a build of a level placing it is refused (it passed)")
    except ValueError as e:
        check(manifest["title"] in str(e) and "Game mods" in str(e),
              "a build is refused, naming the mod and saying to add it (%s)" % str(e)[:80])
    check(levelrefs.resolve_mod_enemies(gone, only=set()) == [], "one only in the palette (not placed) doesn't block a build")


if __name__ == "__main__":
    sys.exit(main())
