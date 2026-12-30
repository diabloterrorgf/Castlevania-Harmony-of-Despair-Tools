"""The example mod with its own enemy (examples/mod_enemies, docs/HODMOD_REFERENCE_FOR_AI.md 9.0a), end to end offline:
it packs and passes the Mod Loader's checks for a mod you add, its committed .hodmod is what the folder packs to, the
Level Editor's palette lists its enemy as an added game mod's, a level names it by UUID and a chapter that places it
needs the mod by UUID; with the mod off or missing the level still opens but its build and Start refuse it.

  .venv/Scripts/python.exe -I tools/hodlib/test_example_mod_enemies.py

The example is mod format 2 (T-recomp-fork-mod2-own-mods): no slot, package or index number; its enemy "mistbat" keeps
the UUID levels placed with the format 1 example know it by (levelrefs.enemy_uuid(<mod uuid>, "DLL_ExBat")), and a level
placed with the format 1 example finds it. The game runs it in OpenHoD (T-recomp-fork-enemy-slots step 6). Offline; writes only to a temp folder. Nothing here runs a game: that the script runs
on its enemy in OpenHoD is the owed check C-fork-enemy-by-module. test_added_mod_enemies.py has the general rules
(clashes), test_any_address_mods.py the many-mods ones.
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
from hodlib import cotmkit, customenemies as ce, hodmod, levelrefs, relocmodule  # noqa: E402
import make_example  # noqa: E402

FAILS = []
NAME = "mistbat"       # (the enemy's id in the format 2 manifest: the kit's name for it)
OLD_NAME = "DLL_ExBat"  # (its module name in the format 1 example, versions 1-2: levels made then name it so)


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def main():
    tmp = tempfile.mkdtemp(prefix="exmodenemy_")
    saved = (ce.ADDED_MODS_DIR, ce.BUILTIN_MODS_DIR, ce.MOD_ENEMY_STORE, ce.MOD_STATE_FILE)
    needs = cotmkit.any_address_problem
    cotmkit.any_address_problem = lambda *a, **k: ""   # (an OpenHoD build, whatever game this PC is set to; test_any_address_mods.py has the others)
    try:
        run(tmp)
    finally:
        ce.ADDED_MODS_DIR, ce.BUILTIN_MODS_DIR, ce.MOD_ENEMY_STORE, ce.MOD_STATE_FILE = saved
        cotmkit.any_address_problem = needs
        ce._KIT_CACHE.clear()
        shutil.rmtree(tmp, ignore_errors=True)
    print("\nall passed" if not FAILS else "\n%d FAILED" % len(FAILS))
    return 1 if FAILS else 0


def fake_kit(store, mod_id, mod_uuid, local):
    """What the Mod Loader's kit build leaves in work/mod_enemies for the enemy (before its module and host library are
    built: the editor's list reads it with need_module=False). "module" (local) is the file's name on this PC; no
    address."""
    d = os.path.join(store, mod_id, NAME)
    os.makedirs(os.path.join(d, "sprites", local))
    with open(os.path.join(d, "sprites", local, "p_FCbat.opd"), "wb") as f:
        f.write(b"opd")
    shutil.copy(os.path.join(EX, "files", "kit", "portrait.png"), os.path.join(d, "portrait.png"))
    with open(os.path.join(d, ce.KIT_FILE), "w", encoding="utf-8") as f:
        json.dump({"format": ce.KIT_FORMAT, "mod": mod_id, "name": NAME, "title": "Mist Bat", "desc": "x",
                   "boss": False, "template": "DLL_FCbat", "module": local,
                   "stats": {"hp": 24, "attack": 6, "defense": 0, "points": 12}, "sprites": [local],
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
    check(manifest["format_version"] == 2 and p.m.get("mod2") is not None, "it is a format 2 mod")
    check(list(kit["enemies"]) == [NAME] and kit["enemies"][NAME]["template"] == "DLL_FCbat",
          "its enemy kit has one Bat clone")
    check(kit["enemies"][NAME]["uuid"] == levelrefs.enemy_uuid(manifest["uuid"], OLD_NAME) and
          [e["uuid"] for e in manifest["enemies"]] == [levelrefs.enemy_uuid(manifest["uuid"], OLD_NAME)],
          "the Mist Bat keeps the UUID of the format 1 example's DLL_ExBat")
    text = json.dumps(manifest)
    check(kit["any_address"] and kit["enemies"][NAME]["slot"] is None and
          not [k for k in ('"slot"', '"package"', '"packages"', '"built_package"', '"enemy_kit"', '"behaviour"', '"needs"')
               if k in text] and p.m["needs_features"] == ["enemy-by-module"],
          "no slot, package or format 1 block anywhere, and it needs the OpenHoD feature enemy-by-module")
    check(all(r["kind"] == "module-clone" for r in kit["recipes"]), "made by module-clone only")
    check(not [n for n in files if n.lower().endswith((".dll", ".exe", ".o", ".aot"))], "no native code in it")
    check([(e["id"], e["module"], e["instead"]) for e in p.m["behaviour"]["enemies"]] == [("mistbat", NAME, False)],
          "its script line (think beside) names the enemy, no slot")
    bad = json.loads(json.dumps(manifest))
    bad["enemies"][0]["slot"] = "0x87400000"
    why = make_example.problems(bad, files)
    check(why is not None, "a slot on a format 2 enemy is refused (%s)" % (why or "")[:60])
    bad = json.loads(json.dumps(manifest))
    bad["enemy_kit"] = {"package": "kit", "enemies": {}}
    check(make_example.problems(bad, files) is not None, "a format 1 enemy_kit block in format 2 is refused")
    bad = json.loads(json.dumps(manifest))
    bad["enemies"][0]["copy_of"] = "game:enemy/skeleton"
    check(make_example.problems(bad, files) is not None, "an enemy that can't be copied is refused")
    bad = json.loads(json.dumps(manifest))
    bad["enemies"][0]["portrait"] = "files/kit/other.png"
    check(make_example.problems(bad, files) is not None, "a portrait the mod doesn't carry is refused")
    bad = json.loads(json.dumps(manifest))
    del bad["enemies"][0]["uuid"]
    check(make_example.problems(bad, files) is not None, "an enemy without its uuid is refused")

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
    check(mid in km and km[mid]["builtin"] is False and km[mid]["uuid"] == uuid and km[mid]["names"] == {NAME: None} and
          km[mid]["any_address"] is True, "kit_mods: an added mod with its enemy, no slot")
    check(not ce.kit_slots() and NAME.lower() not in ce.fixed_module_names(),
          "it holds no clone slot and no fixed module name")
    picked = cotmkit.pick_all([p.m], store=store)
    check(list(picked) == [uuid] and list(picked[uuid]) == [NAME] and picked[uuid][NAME].startswith("DLL_"),
          "its module gets a file name of this PC's own (%s)" % picked)
    names_dir = os.path.join(store, mid)
    os.makedirs(names_dir)
    # (the mod updated from its format 1 example, whose kit was made here: B-tools-mod2-upgrade-module-name)
    for was, want, what in (({OLD_NAME: OLD_NAME}, OLD_NAME, "the format 1 kit's file name stays: installed levels follow"),
                            ({OLD_NAME: OLD_NAME, NAME: "DLL_ABCDE"}, "DLL_ABCDE", "a name made for the new id wins"),
                            ({"DLL_Other": "DLL_Other"}, picked[uuid][NAME], "another enemy's name is not taken")):
        with open(os.path.join(names_dir, cotmkit.NAMES_FILE), "w", encoding="utf-8") as f:
            json.dump({"mod_uuid": uuid, "modules": was}, f)
        ce._NAMES_CACHE.clear()
        got = cotmkit.pick_all([p.m], store=store)[uuid]
        check(got == {NAME: want}, "after the update, %s (%s)" % (what, got))
    ce._NAMES_CACHE.clear()
    with open(os.path.join(names_dir, cotmkit.NAMES_FILE), "w", encoding="utf-8") as f:
        json.dump({"mod_uuid": uuid, "modules": picked[uuid]}, f)
    check(picked[uuid][NAME].lower() in ce.mod_module_names(), "once made, that file name is taken (no level's clone gets it)")
    twin = json.loads(json.dumps(manifest))   # (the same names in a second mod: no clash)
    twin["id"], twin["uuid"] = "example-mod-enemies-2", "11111111-2222-4333-8444-555555555555"
    twin["enemies"][0]["uuid"] = "66666666-7777-4888-8999-aaaaaaaaaaaa"
    check(make_example.problems(twin, files) is None, "a second mod with the same enemy name passes its checks too")
    p2 = hodmod.Patch(make_example.make_zip(twin, files))
    other = cotmkit.pick_all([p.m, p2.m], store=store)
    check(other[uuid][NAME] == picked[uuid][NAME] and other[twin["uuid"]][NAME] != picked[uuid][NAME],
          "the two mods get different module file names here (%s)" % (other,))

    # 3. the editor's palette, once the Mod Loader has made its kit
    base = "mod:%s/%s" % (mid, NAME)
    fake_kit(store, mid, uuid, picked[uuid][NAME])
    with open(ce.MOD_STATE_FILE, "w", encoding="utf-8") as f:
        json.dump({mid: {"enabled": True}}, f)
    rows = [r for r in ce.mod_enemies() if r["base"] == base]
    check(len(rows) == 1 and rows[0]["title"] == "Mist Bat" and rows[0]["added"] is True and
          rows[0]["mod_uuid"] == uuid and rows[0]["picture"], "the palette lists the Mist Bat as an added game mod's")
    check(bool(rows) and not rows[0]["ready"] and "module" in (rows[0]["why"] or ""),
          "not ready until its module and host library are built (%s)" % (rows[0]["why"] if rows else None))
    k = ce.read_mod_enemy(base, need_module=False)
    check(k["stats"]["hp"] == 24 and k["template"] == "DLL_FCbat" and k["image_base"] == relocmodule.BASE and
          k["local"] == picked[uuid][NAME] and k["enemy"] == levelrefs.enemy_uuid(uuid, OLD_NAME),
          "its kit reads back (it runs at any address)")

    # 4. a level that places it: named by UUID, the chapter needs the mod by UUID
    proj = {"custom_enemies": [{"id": "m1", "base": base, "mod": {"uuid": uuid, "name": manifest["title"]},
                                "enemy": {"uuid": levelrefs.enemy_uuid(uuid, OLD_NAME), "name": NAME}}]}
    check(levelrefs.resolve_mod_enemies(proj) == [] and proj["custom_enemies"][0]["base"] == base,
          "a level's {mod, enemy} UUIDs give its base")
    old = {"custom_enemies": [{"id": "m1", "base": "mod:%s/%s" % (mid, OLD_NAME), "mod": {"uuid": uuid, "name": manifest["title"]},
                               "enemy": {"uuid": levelrefs.enemy_uuid(uuid, OLD_NAME), "name": OLD_NAME}}]}
    check(levelrefs.resolve_mod_enemies(old) == [("m1", "mod:%s/%s" % (mid, OLD_NAME), base)] and
          old["custom_enemies"][0]["base"] == base,
          "a level placed with the format 1 example (its DLL_ExBat) finds the format 2 Mist Bat (%s)"
          % old["custom_enemies"][0]["base"])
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
