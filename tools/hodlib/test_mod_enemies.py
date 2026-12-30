"""Selftest of mod enemies and kit shot modules (docs/research/CATACOMBS_PORT.md §3.3, §9 steps L2, L4, L6):

  * L2: a custom enemy whose base is "mod:<mod id>/<module name>" (check_project, MAX_ENEMIES / MAX_PER_BASE, the
    recipe and .hodchapter format numbers, the editor's list mod_enemies());
  * L4: customenemies.finalize for a mod enemy, from a fake mod's enemy kit (row, case-flipped name, module, host
    library, sprites, portrait, voice bank, groups 9/10), and generated() keeping the host library out of a pack;
  * L6: modpackage's dll/shot/ make entries and enemyproxy.package_modules reading dll/shot module descriptions,
    writing the modules.txt lines hodlib/moduleclone.modules_line names;
  * enemylib.free_slot never picks moduleclone.RESERVED_SLOTS.

  .venv/Scripts/python.exe -I tools/hodlib/test_mod_enemies.py

No game, DLC or compiler is needed: everything is made in a temp folder (fake DLC row, fake XEX, fake host library).
"""
import json
import os
import shutil
import struct
import sys
import tempfile

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOOLS)
from hodlib import customenemies as ce  # noqa: E402
from hodlib import enemyclone, enemylib, enemyproxy, modpackage, moduleclone, resrecipes, txrc  # noqa: E402
from hodlib import chapterpack, gamefiles  # noqa: E402
OLD = gamefiles.use_test_game()   # (OpenHoD's rules; the stock build's with run_all_tests.py --old-build)

FAILS = []
MOD = "cotm-enemies"
WORM = "mod:%s/DLL_PWorm" % MOD
CERB = "mod:%s/DLL_Cerbs" % MOD


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def raises(fn, exc, what, contains=""):
    try:
        fn()
    except exc as e:
        check(contains.lower() in str(e).lower(), "%s (%s)" % (what, e))
        return
    except Exception as e:  # noqa: BLE001
        check(False, "%s: raised %s: %s" % (what, type(e).__name__, e))
        return
    check(False, what + ": did not raise")


def fake_xex(base):
    """A clone-layout XEX at `base` as far as layout_ok / image_base read it."""
    pe = 0x100
    b = bytearray(pe + enemyclone.AI_OFFSET + enemyclone.AI_SIZE)
    b[0:4] = b"XEX2"
    struct.pack_into(">IIII", b, 8, pe, 0, 0x40, 1)       # pe offset, -, security info, 1 optional header
    struct.pack_into(">II", b, 0x18, 0x10201, base)       # its image base
    return bytes(b)


def record(name, hp=10):
    r = bytearray(ce.RECORD)
    struct.pack_into(">I", r, 0x04, hp)
    r[0x50:0x60] = name.encode().ljust(16, b"\0")
    return r


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb" if isinstance(data, bytes) else "w") as f:
        f.write(data)


def make_kit(store, name, image_base, title, template="DLL_FCbat", voice=None, host=True, stats=None, mod=MOD,
             mod_uuid=None):
    d = ce.mod_kit_dir(mod, name, store)
    k = {"format": 1, "mod": mod, "name": name, "title": title, "desc": title + " from Circle of the Moon",
         "boss": template == "DLL_Region", "template": template, "image_base": "0x%08X" % image_base,
         "stats": stats if stats is not None else {"hp": 22, "attack": 4, "soul": 0x60074, "soul_chance": 40},
         "sprites": [name], "portrait": "portrait.png", "kit_shots": ["dllshotPWorm"]}
    if mod_uuid:
        k["mod_uuid"] = mod_uuid
    if voice:
        k["voice"] = voice
        for pre in ("VX_", "VXJ_"):
            for ext in (".xsb", ".xwb"):
                write(os.path.join(d, "sound", pre + voice + ext), b"bank " + pre.encode())
    write(os.path.join(d, ce.KIT_FILE), json.dumps(k))
    write(os.path.join(d, "module", name + ".dll"), fake_xex(image_base))
    write(os.path.join(d, "sprites", name, "p_%s.opd" % name[4:]), b"opd")
    from PIL import Image
    Image.new("RGBA", (96, 68), (200, 40, 40, 255)).save(os.path.join(d, "portrait.png"))
    if host:
        pd = os.path.join(d, "hodmods", "harmonyrecomp")
        write(os.path.join(pd, "harmonyrecomp_%s.dll" % name), b"MZ host library")
        write(os.path.join(pd, "%s.harmonyrecomp.json" % name), json.dumps({
            "name": name, "profile": "harmonyrecomp", "guest_path": "dll/enemy/%s.dll" % name.lower(),
            "pe_name": name.lower() + ".dll", "library": "harmonyrecomp_%s.dll" % name, "image_base": "0x%08X" % image_base,
            "layout": enemyclone.LAYOUT, "runtime_imports": {"rexruntime.dll": ["a"]}, "engine": "x"}))
    return d


def main():
    tmp = tempfile.mkdtemp(prefix="hodmodenemy_")
    saved = (ce.MOD_ENEMY_STORE, ce.BUILTIN_MODS_DIR, ce.MOD_STATE_FILE)
    ce.ADDED_MODS_DIR = os.path.join(tmp, 'no-added')
    try:
        run(tmp)
    finally:
        ce.MOD_ENEMY_STORE, ce.BUILTIN_MODS_DIR, ce.MOD_STATE_FILE = saved
        ce.ADDED_MODS_DIR = None
        shutil.rmtree(tmp, ignore_errors=True)
    print()
    print("%d failed" % len(FAILS) if FAILS else "all passed")
    return 1 if FAILS else 0


def run(tmp):
    store, builtin = os.path.join(tmp, "kits"), os.path.join(tmp, "mods")
    ce.MOD_ENEMY_STORE, ce.BUILTIN_MODS_DIR = store, builtin
    ce.MOD_STATE_FILE = os.path.join(tmp, "hodmods.json")   # (the Mod Loader's Game mods: the mod on)
    write(ce.MOD_STATE_FILE, json.dumps({MOD: {"enabled": True, "order": 0}}))
    write(os.path.join(builtin, MOD + ".hodmod"), b"zip")
    l2(tmp)
    l4(tmp, store)
    l6(tmp)
    slots()
    added_mod(tmp, store)


# ------------------------------------------------------------------------------------------------ added mods
ADDED_UUID = "11111111-2222-5333-8444-555555555555"
OTHER_UUID = "99999999-2222-5333-8444-555555555555"


def added_mod(tmp, store):
    """A mod a player added (loader_data/hodmods) with an enemy_kit block: its enemies are listed, read and named like a
    built-in mod's, once its kit carries the mod's uuid."""
    import zipfile
    added = os.path.join(tmp, "added")
    os.makedirs(added)
    ce.ADDED_MODS_DIR = added
    with zipfile.ZipFile(os.path.join(added, "my-mod.hodmod"), "w") as z:
        z.writestr("hodmod.json", json.dumps({"id": "my-mod", "uuid": ADDED_UUID, "title": "My mod", "enemy_kit": {
            "enemies": {"DLL_Abcde": {"slot": "0x86000000"}}, "shots": {}}}))
    content = os.path.join(tmp, "content")
    km = ce.kit_mods()
    check(km["my-mod"]["uuid"] == ADDED_UUID and km["my-mod"]["names"] == {"DLL_Abcde": 0x86000000} and
          km["my-mod"]["builtin"] is False and MOD in ce.builtin_mod_ids(), "kit_mods lists an added mod's kit")
    check("dll_abcde" in ce.mod_module_names() and 0x86000000 in ce.kit_slots(),
          "an added kit's module name and slot are taken (names for levels' own clones, slots for free_slot)")
    base = "mod:my-mod/DLL_Abcde"
    raises(lambda: ce.read_mod_enemy(base), ce.CustomEnemyError, "no kit yet: told to build the mod", "turn it on")
    make_kit(store, "DLL_Abcde", 0x86000000, "Abcde", mod="my-mod")
    raises(lambda: ce.read_mod_enemy(base), ce.CustomEnemyError, "a kit without the mod's uuid is left from another mod",
           "another game mod of this id")
    make_kit(store, "DLL_Abcde", 0x86000000, "Abcde", mod="my-mod", mod_uuid=OTHER_UUID)
    raises(lambda: ce.read_mod_enemy(base), ce.CustomEnemyError, "a kit with another mod's uuid is refused",
           "another game mod of this id")
    make_kit(store, "DLL_Abcde", 0x86000000, "Abcde", mod="my-mod", mod_uuid=ADDED_UUID)
    k = ce.read_mod_enemy(base, mod_uuid=ADDED_UUID)
    check(k["name"] == "DLL_Abcde" and k["added"] is True and k["mod_uuid"] == ADDED_UUID,
          "read_mod_enemy reads an added mod's kit")
    raises(lambda: ce.read_mod_enemy(base, mod_uuid=OTHER_UUID), ce.CustomEnemyError,
           "a ref to another uuid than the kit's is refused", "another game mod of this id")
    make_kit(store, "DLL_Zzzzz", 0x86100000, "Zzzzz", mod="my-mod", mod_uuid=ADDED_UUID)
    raises(lambda: ce.read_mod_enemy("mod:my-mod/DLL_Zzzzz"), ce.CustomEnemyError,
           "a name its manifest doesn't list is refused", "not an enemy module")
    lst = {(m["mod"], m["name"]): m for m in ce.mod_enemies(content)}
    check(lst.get(("my-mod", "DLL_Abcde"), {}).get("added") is True and
          lst[("my-mod", "DLL_Abcde")].get("mod_uuid") == ADDED_UUID and ("my-mod", "DLL_Zzzzz") not in lst,
          "mod_enemies lists the added mod's enemies only (with added, mod_uuid)")
    check(all(m["added"] is False for m in lst.values() if m["mod"] == MOD), "built-in mods' enemies are not added")
    ce.ADDED_MODS_DIR = None


# ------------------------------------------------------------------------------------------------ L2
def l2(tmp):
    check(ce.mod_base_parts(WORM) == (MOD, "DLL_PWorm") and ce.mod_base_parts("mod:Bad/DLL_PWorm") is None
          and ce.mod_base_parts("mod:x/DLL_Long1") == ("x", "DLL_Long1") and ce.mod_base_parts("DLL_FCbat") is None,
          "mod bases have the shape mod:<mod id>/DLL_ and 5 letters or digits")
    enemies, _ = ce.check_project({"custom_enemies": [{"id": "w1", "base": WORM, "hp": 30}]})
    check(enemies[0]["base"] == WORM and enemies[0]["name"] == "DLL_PWorm" and enemies[0]["hp"] == 30,
          "a mod enemy checks, with its own stats; without a name it is named by its module")
    many = [{"id": "w%d" % i, "base": WORM} for i in range(ce.MAX_PER_BASE + 1)]
    if OLD:
        raises(lambda: ce.check_project({"custom_enemies": many}), ce.CustomEnemyError,
               "more than MAX_PER_BASE copies of one mod enemy are refused", "at most %d" % ce.MAX_PER_BASE)
    else:
        check(len(ce.check_project({"custom_enemies": many})[0]) == len(many), "more than MAX_PER_BASE copies of one mod enemy go in")
    mixed = [{"id": "w%d" % i, "base": WORM} for i in range(5)] + \
            [{"id": "c%d" % i, "base": CERB} for i in range(5)] + [{"id": "z", "base": "DLL_FCzombi"}]
    if OLD:
        raises(lambda: ce.check_project({"custom_enemies": mixed}), ce.CustomEnemyError,
               "mod enemies count in MAX_ENEMIES", "at most %d" % ce.MAX_ENEMIES)
    else:
        check(len(ce.check_project({"custom_enemies": mixed})[0]) == len(mixed) > ce.MAX_ENEMIES, "more than MAX_ENEMIES mod enemies go in")
    check(len(ce.check_project({"custom_enemies": mixed[:10]})[0]) == 10, "ten mod enemies fit")
    for key, val in (("clone", {"name": "DLL_PWorm", "image_base": "0x86000000"}), ("ai", "walk"), ("art", {"hue": 20}),
                     ("gravity", 2), ("own", {"x": 1})):
        raises(lambda k=key, v=val: ce.check_project({"custom_enemies": [{"id": "w", "base": WORM, k: v}]}),
               ce.CustomEnemyError, "a mod enemy can't have %s of its own" % key, "can't have")
    raises(lambda: ce.check_project({"custom_enemies": [{"id": "w", "base": "mod:%s/DLL PW" % MOD}]}),
           ce.CustomEnemyError, "a damaged mod base is refused", "cannot be used as a base")
    raises(lambda: ce.check_project({"custom_enemies": [{"id": "c", "base": "DLL_FCbat",
                                                         "clone": {"name": "DLL_pWorm", "image_base": "0x86000000"}}]}),
           ce.CustomEnemyError, "a level's own clone can't take a mod enemy's module name", "game mod")
    proj = {"custom_enemies": [{"id": "w1", "base": WORM}, {"id": "z", "base": "DLL_FCzombi"}],
            "normal": {"enemies": [{"name": "@w1"}, {"name": "@z"}]}}
    p, recipe = ce.placeholders(proj)
    check(recipe["format"] == ce.RECIPE_FORMAT_MOD and [e["base"] for e in recipe["enemies"]] == [WORM, "DLL_FCzombi"]
          and p["normal"]["enemies"][0]["name"] == "~CE0", "a recipe with a mod enemy gets recipe format 2")
    check(ce.placeholders({"custom_enemies": [{"id": "z", "base": "DLL_FCzombi"}],
                           "normal": {"enemies": [{"name": "@z"}]}})[1]["format"] == 1, "others keep recipe format 1")
    dst = os.path.join(tmp, "built")
    ce.write_recipe(dst, recipe)
    check(ce.chapter_needs(dst) == {"format": ce.FORMAT_MOD_ENEMIES, "needs_hodmods": [MOD], "needs_mods_added": []} and
          ce.mod_ids(recipe["enemies"]) == [MOD], "chapter_needs: format 9 and the mod in needs_hodmods")
    shutil.rmtree(dst)
    os.makedirs(dst)
    check(ce.chapter_needs(dst) == {"format": None, "needs_hodmods": [], "needs_mods_added": []}, "a package without mod enemies needs nothing")


# ------------------------------------------------------------------------------------------------ L4
def l4(tmp, store):
    content = os.path.join(tmp, "content")
    dlc4 = os.path.join(content, "DLC04")
    write(os.path.join(dlc4, "000info", "package04.dat"), b"PackageInfo\r\n")
    ce.write_records(os.path.join(dlc4, "data", "enemy", "EnemyParam04.dat"), [record("DLL_FCzombi"), record("DLL_FCbat", 7)])
    game = os.path.join(tmp, "game")
    os.makedirs(game)

    # the editor's list: before any kit, then with a ready one and one still without its host library
    check(ce.mod_enemies(content) == [], "no kit: no mod enemies")
    make_kit(store, "DLL_PWorm", 0x87600000, "Poison Worm")
    make_kit(store, "DLL_Cerbs", 0x87900000, "Cerberus", template="DLL_Region", voice="ENEMY_CERBERUS", host=False)
    lst = {m["name"]: m for m in ce.mod_enemies(content)}
    w = lst.get("DLL_PWorm") or {}
    check(w.get("base") == WORM and w.get("title") == "Poison Worm" and w.get("ready") is True and
          w.get("values", {}).get("hp") == 22 and w.get("values", {}).get("bestiary") is not None and
          os.path.isfile(w.get("picture") or "") and w.get("dlc") is not None,
          "mod_enemies lists a ready kit with its title, picture and its row's values (template + kit stats)")
    c = lst.get("DLL_Cerbs") or {}
    check(c.get("ready") is False and "host library" in (c.get("why") or "") and c.get("boss") is True and
          c.get("values", {}).get("hp") == 22, "a kit without its host library is listed, not ready, with why")
    write(ce.MOD_STATE_FILE, json.dumps({MOD: {"enabled": False, "order": 0}}))
    w = {m["name"]: m for m in ce.mod_enemies(content)}.get("DLL_PWorm") or {}
    check(w.get("ready") is False and "turned off" in (w.get("why") or "") and w.get("title") == "Poison Worm",
          "the mod turned off (its kit left behind): listed, not ready, why says so (%s)" % w.get("why"))
    check(ce.read_mod_enemy(WORM)["name"] == "DLL_PWorm", "read_mod_enemy without need_on: the kit still reads")
    write(ce.MOD_STATE_FILE, "{}")
    check(ce.mod_turned_on(MOD) is False, "never turned on: off")
    ce.MOD_STATE_FILE = os.path.join(tmp, "absent.json")
    check(ce.mod_turned_on(MOD) is None and ({m["name"]: m for m in ce.mod_enemies(content)}.get("DLL_PWorm") or {}).get(
        "ready") is True, "the Mod Loader's state unreadable: no claim, the kit's own readiness")
    ce.MOD_STATE_FILE = os.path.join(tmp, "hodmods.json")
    write(ce.MOD_STATE_FILE, json.dumps({MOD: {"enabled": True, "order": 0}}))
    os.makedirs(os.path.join(store, "other-mod", "DLL_PWorm"))
    check(all(m["mod"] == MOD for m in ce.mod_enemies(content)), "a mod that doesn't come with the tools has no enemies")

    # finalize: two worms (two case flips), placed in the package's own folder in the content folder
    dst = os.path.join(content, "HoDMod_20")
    write(os.path.join(dst, "000info", "package20.dat"), b"PackageInfo\r\n")
    write(os.path.join(dst, "data", "text", "textres20_en.txrc"), txrc.write([[[] for _ in range(17)]]))
    recipe = {"format": 2, "enemies": [{"id": "w1", "base": WORM, "name": "", "desc": "", "bestiary": True},
                                       {"id": "w2", "base": WORM, "name": "Big Worm", "desc": "", "hp": 99,
                                        "bestiary": True}], "art": {}}
    write(os.path.join(dst, *ce.RECIPE.split("/")), json.dumps(recipe))
    out = ce.finalize(dst, 20, content, game)
    f0, f1 = ce.variant_name("DLL_PWorm", 20, 0), ce.variant_name("DLL_PWorm", 20, 1)
    r0, r1 = [o["game_name"] for o in out]   # (the records' names; g0, g1: the names of the module's files)
    check(f0 != f1 and f0.lower() == f1.lower() == "dll_pworm" and f0 != "DLL_PWorm", "a case flip of the module's name for each copy")
    if OLD:
        g0, g1 = f0, f1
        check([r0, r1] == [f0, f1], "each copy gets its own case flip of the module's name")
    else:
        g0 = g1 = "DLL_PWorm"
        check(r0 != r1 and [(o["runs"], o["flip"]) for o in out] == [("DLL_PWorm", f0), ("DLL_PWorm", f1)],
              "each copy has a name of its own and runs the one module; its case flip is kept for other PCs")
    check(all(o.get("mod") == MOD and o.get("clone") is True and o.get("module") == "DLL_PWorm" for o in out),
          "the install says which mod and module each came from (the proxy's plan needs its module)")
    # (a file exported before the mod gave its enemies other names: hodlib/modernize_enemies.py)
    from hodlib import levelrefs
    old_name, moved = "mod:%s/DLL_OldWorm" % MOD, levelrefs.moved_enemy
    levelrefs.moved_enemy = lambda b, kits=None: WORM if b == old_name else None
    try:
        write(os.path.join(dst, *ce.RECIPE.split("/")), json.dumps(dict(recipe, enemies=[dict(e, base=old_name) for e in recipe["enemies"]])))
        check([(o["game_name"], o.get("module")) for o in ce.finalize(dst, 20, content, game)] == [(o["game_name"], o.get("module")) for o in out],
              "a level file with the enemy's old name installs like one with today's")
        check(chapterpack._bases_now([{"base": old_name}, {"base": CERB}, "x"]) == sorted([WORM, CERB]), "its manifest names today's too")
    finally:
        levelrefs.moved_enemy = moved
    write(os.path.join(dst, *ce.RECIPE.split("/")), json.dumps(recipe))
    ce.finalize(dst, 20, content, game)
    recs = ce.read_records(os.path.join(dst, "data", "enemy", "EnemyParam20.dat"))
    v0, v1 = ce.record_values(recs[0]), ce.record_values(recs[1])
    check(ce.record_name(recs[0]) == r0 and v0["hp"] == 22 and v0["attack"] == 4 and v0["soul"] == 0x60074 and
          v0["soul_chance"] == 40 and v1["hp"] == 99 and v1["attack"] == 4,
          "its row: the template's with the kit's stats, the level's own on top")
    check(struct.unpack_from(">H", recs[1], 0x2A)[0] == 1 and struct.unpack_from(">H", recs[0], 0x4E)[0] ==
          ce.compendium_number(20, 0) and v0["bestiary"], "text entry, Compendium number and picture flag set")
    kit = ce.mod_kit_dir(MOD, "DLL_PWorm", store)
    mod_bytes = open(os.path.join(kit, "module", "DLL_PWorm.dll"), "rb").read()
    check(all(open(os.path.join(dst, "dll", "enemy", g + ".dll"), "rb").read() == mod_bytes for g in (g0, g1)),
          "its module is the kit's XEX under each case-flipped name")
    check(os.path.isfile(os.path.join(dst, "hodmods", "harmonyrecomp", "harmonyrecomp_DLL_PWorm.dll")) and
          os.path.isfile(os.path.join(dst, "hodmods", "harmonyrecomp", "DLL_PWorm.harmonyrecomp.json")),
          "its host library and description are linked into the package's hodmods/harmonyrecomp")
    check(os.path.isfile(os.path.join(dst, "data", "enemy", "DLL_PWorm", "p_PWorm.opd")), "its sprites are copied")
    from hodlib import dds
    pic = os.path.join(dst, "data", "enemy", "dictionary", "enemy_%03d.dds" % ce.global_index(20, 0))
    check(os.path.isfile(pic) and dds.decode(open(pic, "rb").read()).shape[:2] == (272, 384),
          "its Compendium picture is the kit's portrait, 384x272")
    files = txrc.read(open(os.path.join(dst, "data", "text", "textres20_en.txrc"), "rb").read())[1]
    check(files[0][9] == ["Poison Worm", "Big Worm"] and files[0][10][0] == "Poison Worm from Circle of the Moon",
          "groups 9/10: the kit's title and text unless the level names it")
    mods = enemyproxy.package_modules(content, "harmonyrecomp")
    check([(os.path.basename(f), i["name"], i["guest_path"]) for f, i, _ in mods] ==
          [("HoDMod_20", "DLL_PWorm", "dll/enemy/dll_pworm.dll")], "the proxy side finds the linked host library")
    check(ce.generated("hodmods/harmonyrecomp/harmonyrecomp_DLL_PWorm.dll") and ce.generated("hodmods/harmonyrecomp/DLL_PWorm.harmonyrecomp.json")
          and not ce.generated("hodmods/harmonyrecomp/harmonyrecomp_DLL_Abcde.dll") and ce.generated("dll/enemy/%s.dll" % g0)
          and ce.generated("data/enemy/DLL_PWorm/p_PWorm.opd"),
          "generated(): the mod enemy's files and host library never go into a .hodchapter (clones' libraries still do)")
    refresh(content, dst, kit, (g0, g1))

    # Cerberus: a voice bank, but no host library yet -> refused with why; once built, its banks come along
    rc = dict(recipe, enemies=[{"id": "c", "base": CERB, "name": "", "desc": "", "bestiary": True}])
    write(os.path.join(dst, *ce.RECIPE.split("/")), json.dumps(rc))
    raises(lambda: ce.finalize(dst, 20, content, game), ce.CustomEnemyError,
           "a mod enemy without its host library is refused at install", "host library")
    write(os.path.join(dlc4, "..", "DLC02", "000info", "package02.dat"), b"PackageInfo\r\n")
    ce.write_records(os.path.join(content, "DLC02", "data", "enemy", "EnemyParam02.dat"), [record("DLL_Region", 500)])
    make_kit(store, "DLL_Cerbs", 0x87900000, "Cerberus", template="DLL_Region", voice="ENEMY_CERBERUS")
    out = ce.finalize(dst, 20, content, game)
    check((out[0].get("runs") or out[0]["game_name"]).lower() == "dll_cerbs" and
          sorted(f for f in os.listdir(os.path.join(dst, "data", "sound"))) ==
          ["VXJ_ENEMY_CERBERUS.xsb", "VXJ_ENEMY_CERBERUS.xwb", "VX_ENEMY_CERBERUS.xsb", "VX_ENEMY_CERBERUS.xwb"],
          "Cerberus installs with its voice bank (and its Japanese twin)")
    check(not os.path.exists(os.path.join(dst, "hodmods", "harmonyrecomp", "harmonyrecomp_DLL_PWorm.dll")) and
          not os.path.exists(os.path.join(dst, "dll", "enemy", g0 + ".dll")),
          "a reinstall without the worm takes its module and host library away")
    check(ce.read_records(os.path.join(dst, "data", "enemy", "EnemyParam20.dat"))[0][0x04:0x08] == struct.pack(">I", 22),
          "Cerberus's row starts from Legion's (the template's) with the kit's stats")

    # refusals
    # two authors' enemies with files of one name (the game goes by the name only): told, and the first one keeps its voice
    d = make_kit(store, "DLL_PWorm", 0x87600000, "Poison Worm", voice="ENEMY_CERBERUS")
    both = json.loads(json.dumps(recipe))
    both["enemies"] = [dict(recipe["enemies"][0], id="a1", base="mod:%s/DLL_Cerbs" % MOD), dict(recipe["enemies"][0], id="a2", base=WORM)]
    write(os.path.join(dst, *ce.RECIPE.split("/")), json.dumps(both))
    check(not any(o.get("note") for o in ce.finalize(dst, 20, content, game)), "the same bank with the same bytes: nothing to say")
    write(os.path.join(d, "sound", "VX_ENEMY_CERBERUS.xsb"), b"another bank")
    write(os.path.join(d, "sprites", "DLL_PWorm", "P_cerbs.opd"), b"another sprite")
    write(os.path.join(dst, *ce.RECIPE.split("/")), json.dumps(both))
    notes = [o.get("note") for o in ce.finalize(dst, 20, content, game)]
    check(notes[0] is None and "VX_ENEMY_CERBERUS.xsb" in notes[1] and "P_cerbs.opd" in notes[1] and "Poison Worm" in notes[1],
          "a voice bank and a sprite of the same name as another enemy's: told at the install (%s)" % notes[1])
    with open(os.path.join(dst, "data", "sound", "VX_ENEMY_CERBERUS.xsb"), "rb") as f:
        check(f.read() == b"bank VX_", "... the first one's bank is kept")
    check(ce.refresh_mod_hosts(content) == [] and open(os.path.join(dst, "data", "sound", "VX_ENEMY_CERBERUS.xsb"), "rb").read() == b"bank VX_",
          "... also when a start brings the level up to date, and nothing is written again")
    # banks of other names with a cue of one name, and a bank named like one of the game's own (B-tools-enemy-voice-bank-same-name)
    from hodlib import cotm_enemy_audio as cea
    shutil.rmtree(d)
    d = make_kit(store, "DLL_PWorm", 0x87600000, "Poison Worm", voice="ENEMY_WORM")
    c = ce.mod_kit_dir(MOD, "DLL_Cerbs", store)

    def bank(folder, name, *cues):
        for pre in ("VX_", "VXJ_"):
            write(os.path.join(folder, pre + name + ".xsb"), cea.soundbank(pre + name, list(cues)))

    def notes_now():
        write(os.path.join(dst, *ce.RECIPE.split("/")), json.dumps(both))
        return [o.get("note") for o in ce.finalize(dst, 20, content, game)]
    bank(os.path.join(c, "sound"), "ENEMY_CERBERUS", "VX_CERB_ATK", "VX_CERB_DIE")
    bank(os.path.join(d, "sound"), "ENEMY_WORM", "VX_WORM_ATK", "VX_WORM_DIE")
    n = notes_now()
    check(n == [None, None], "two voice banks with sounds of other names (each with its Japanese twin): nothing to say (%s)" % n)
    bank(os.path.join(d, "sound"), "ENEMY_WORM", "VX_WORM_ATK", "vx_cerb_die")
    n = notes_now()
    check(n[0] is None and n[1] and "VX_ENEMY_WORM and VX_ENEMY_CERBERUS" in n[1] and "VX_CERB_DIE" in n[1] and "VXJ_" not in n[1],
          "two voice banks with a sound of one name: told at the install (%s)" % n[1])
    official = os.path.join(content, "DLC02", "data", "sound")
    bank(official, "ENEMY_WORM", "VX_GAME_WORM")
    bank(os.path.join(d, "sound"), "ENEMY_WORM", "VX_WORM_ATK")
    n = notes_now()
    check(n[0] is None and n[1] and "VX_ENEMY_WORM has the name of one of the game's own" in n[1], "a voice bank named like one of the game's DLC: told (%s)" % n[1])
    shutil.copyfile(os.path.join(official, "VX_ENEMY_WORM.xsb"), os.path.join(d, "sound", "VX_ENEMY_WORM.xsb"))
    shutil.copyfile(os.path.join(official, "VXJ_ENEMY_WORM.xsb"), os.path.join(d, "sound", "VXJ_ENEMY_WORM.xsb"))
    check(notes_now() == [None, None], "the game's own bank, byte for byte: nothing to say")
    shutil.rmtree(official)
    shutil.rmtree(d)
    make_kit(store, "DLL_PWorm", 0x87600000, "Poison Worm")
    write(os.path.join(dst, *ce.RECIPE.split("/")), json.dumps(rc))

    shutil.rmtree(ce.mod_kit_dir(MOD, "DLL_Cerbs", store))
    raises(lambda: ce.finalize(dst, 20, content, game), ce.CustomEnemyError,
           "no kit on this PC: told to turn the mod on", "turn it on in the Mod Loader")
    raises(lambda: ce.read_mod_enemy("mod:other-mod/DLL_PWorm"), ce.CustomEnemyError,
           "a mod that doesn't come with the tools is refused", "game mod with enemies here")
    raises(lambda: ce.read_mod_enemy("mod:%s/DLL_Abcde" % MOD), ce.CustomEnemyError,
           "a module name no built-in mod makes is refused", "not an enemy module")
    k = json.load(open(os.path.join(kit, ce.KIT_FILE)))
    for bad, what, said in ((dict(k, image_base="0x85000000"), "a guest address outside the clone slots", "guest address"),
                            (dict(k, template="DLL_Nope"), "a template that is no DLC enemy", "template"),
                            (dict(k, stats={"hp": 0}), "stats out of range", "hp"),
                            (dict(k, sprites=[]), "no sprite folder of its own", "sprite folder"),
                            (dict(k, name="DLL_SBomb"), "a kit for another enemy", "another enemy")):
        write(os.path.join(kit, ce.KIT_FILE), json.dumps(bad))
        raises(lambda: ce.read_mod_enemy(WORM), ce.CustomEnemyError, "a kit with %s is refused" % what, said)
    write(os.path.join(kit, ce.KIT_FILE), json.dumps(k))
    write(os.path.join(kit, "module", "DLL_PWorm.dll"), fake_xex(0x87700000))
    raises(lambda: ce.read_mod_enemy(WORM), ce.CustomEnemyError, "a module at another address is refused", "module")
    write(os.path.join(kit, "module", "DLL_PWorm.dll"), mod_bytes)
    check(ce.read_mod_enemy(WORM)["image_base"] == 0x87600000, "the kit reads again once repaired")
    check(ce.missing_dlc([WORM], content) == [] and ce.missing_dlc([WORM], os.path.join(tmp, "nothing")) != [],
          "missing_dlc names the template's DLC for a mod enemy")


def refresh(content, dst, kit, game_names):
    """refresh_mod_hosts: an installed level's copies follow the kit's rebuilt host library (and module)."""
    kd, pd = os.path.join(kit, "hodmods", "harmonyrecomp"), os.path.join(dst, "hodmods", "harmonyrecomp")
    kjp, klib, kmod = (os.path.join(kd, "DLL_PWorm.harmonyrecomp.json"), os.path.join(kd, "harmonyrecomp_DLL_PWorm.dll"),
                       os.path.join(kit, "module", "DLL_PWorm.dll"))
    jp, lib = os.path.join(pd, "DLL_PWorm.harmonyrecomp.json"), os.path.join(pd, "harmonyrecomp_DLL_PWorm.dll")
    mods = [os.path.join(dst, "dll", "enemy", g + ".dll") for g in game_names]
    keep = {p: open(p, "rb").read() for p in (kjp, klib, kmod)}
    read = lambda p: open(p, "rb").read()  # noqa: E731
    saved = enemyproxy._approved_path
    enemyproxy._approved_path = lambda: os.path.join(os.path.dirname(content), "approved.json")
    try:
        check(ce.refresh_mod_hosts(content) == [], "refresh_mod_hosts: the level's copies are the kit's: nothing to do")
        enemyproxy.approve_files([lib])
        info = json.loads(keep[kjp])
        write(klib, b"MZ host library, built again")
        write(kjp, json.dumps(dict(info, engine="y")))
        write(kmod, fake_xex(0x87600000)[:-1] + b"\x01")   # (the same layout, another byte: a rebuilt module)
        check(ce.refresh_mod_hosts(content) == [(dst, "DLL_PWorm")], "the kit rebuilt: the level's copies refreshed")
        check(read(lib) == read(klib) and read(jp) == read(kjp) and all(read(m) == read(kmod) for m in mods),
              "the level's host library, description and module (each game name) are the kit's new ones")
        check(ce._file_sha(lib) in enemyproxy.approved(), "the new library is let in (the old one was)")
        check(ce.refresh_mod_hosts(content) == [], "again: nothing to do")
        os.remove(jp)   # (an interrupted refresh: the library is the kit's, its description lost)
        check(ce.refresh_mod_hosts(content) == [(dst, "DLL_PWorm")] and read(jp) == read(kjp),
              "a level's description lost with the kit's library: written again, not skipped")
        write(mods[0], b"an old module copy")
        check(ce.refresh_mod_hosts(content) == [(dst, "DLL_PWorm")] and all(read(m) == read(kmod) for m in mods),
              "a module copy that differs is copied again although the library is already the kit's")
        check(not [f for f in os.listdir(pd) + os.listdir(os.path.dirname(mods[0])) if f.endswith(".tmp")],
              "no temp copies left behind")
        write(klib, b"MZ host library, a failed copy")
        real = shutil.copyfile
        def fail(src, dstp, *a, **k):
            if os.path.normcase(src) == os.path.normcase(kmod):
                raise OSError("busy")
            return real(src, dstp, *a, **k)
        write(mods[0], b"an old module copy")
        shutil.copyfile = fail
        try:
            before = (read(lib), read(jp))
            check(ce.refresh_mod_hosts(content) == [] and (read(lib), read(jp)) == before and os.path.isfile(jp),
                  "a copy that fails (the module busy): the library and description stay as they were")
        finally:
            shutil.copyfile = real
        write(klib, b"MZ host library, built again")
        shutil.copyfile(kmod, mods[0])
        check(ce.refresh_mod_hosts(content) == [], "after the failed try: the level's copies are the kit's again")
        # a swap held for a moment (a virus scanner, the indexer, OneDrive): retried, not given up
        real_replace, busy = os.replace, {"n": 0, "until": 3, "what": lib}
        def held(src, dstp, *a, **k):
            if os.path.normcase(dstp) == os.path.normcase(busy["what"]) and busy["n"] < busy["until"]:
                busy["n"] += 1
                raise PermissionError("held by another program")
            return real_replace(src, dstp, *a, **k)
        write(klib, b"MZ host library, swapped while held")
        os.replace = held
        try:
            bad = []
            check(ce.refresh_mod_hosts(content, failed=bad) == [(dst, "DLL_PWorm")] and read(lib) == read(klib) and
                  busy["n"] == 3 and bad == [], "a library held for the first tries: swapped in once it is let go")
            check(ce._file_sha(lib) in enemyproxy.approved(), "and let in (the old one was)")
            write(klib, b"MZ host library, the module held for good")
            write(kmod, fake_xex(0x87600000)[:-1] + b"\x02")
            busy.update(n=0, until=10 ** 6, what=mods[0])
            bad = []
            check(ce.refresh_mod_hosts(content, failed=bad) == [] and len(bad) == 1 and bad[0][:2] == (dst, "DLL_PWorm")
                  and os.path.basename(mods[0]) in bad[0][2] and busy["n"] == 20,
                  "a module that stays held after the library was swapped: the level is told as half updated")
        finally:
            os.replace = real_replace
        check(not [f for f in os.listdir(pd) + os.listdir(os.path.dirname(mods[0])) if f.endswith(".tmp")],
              "no temp copies left behind by a swap that failed")
        bad = []
        check(ce.refresh_mod_hosts(content, failed=bad) == [(dst, "DLL_PWorm")] and bad == [] and
              all(read(m) == read(kmod) for m in mods), "the next refresh ends it")
        # the approval fails (approved.json busy or damaged): nothing replaced, so the next refresh still asks for it
        write(klib, b"MZ host library, approval failed once")
        real_approve = enemyproxy.approve_files
        def no_approve(*a, **k):
            raise OSError("projects/enemymods/approved.json is damaged")
        enemyproxy.approve_files = no_approve
        try:
            before = read(lib)
            check(ce.refresh_mod_hosts(content) == [] and read(lib) == before,
                  "an approval that fails: the level's approved library is not replaced")
        finally:
            enemyproxy.approve_files = real_approve
        check(ce.refresh_mod_hosts(content) == [(dst, "DLL_PWorm")] and read(lib) == read(klib) and
              ce._file_sha(lib) in enemyproxy.approved(), "the next refresh lets the kit's library in, then swaps it")
        check(enemyproxy.approved()[ce._file_sha(lib)] == os.path.basename(lib),
              "recorded under the library's own name (not its temp copy's)")
        write(klib, b"MZ host library, a third build")
        enemyproxy._atomic_text(enemyproxy._approved_path(), "{}")
        check(ce.refresh_mod_hosts(content) == [(dst, "DLL_PWorm")] and read(lib) == read(klib) and
              ce._file_sha(lib) not in enemyproxy.approved(), "a library that was not let in: refreshed, still not let in")
        write(klib, b"MZ host library, a fourth build")
        write(jp, json.dumps(dict(info, image_base="0x87700000")))
        check(ce.refresh_mod_hosts(content) == [] and read(lib) != read(klib),
              "a level's copy made for another guest address is left as it is (only a reinstall moves it)")
        shutil.copyfile(kjp, jp)   # (back to the kit's address for the art checks)
        shutil.copyfile(klib, lib)
        # art: a level installed before the mod's art changed (the Skeleton Bomber drawn into the floor, 2026-11-25)
        ksp = os.path.join(kit, "sprites", "DLL_PWorm", "p_PWorm.opd")
        lsp = os.path.join(dst, "data", "enemy", "DLL_PWorm", "p_PWorm.opd")
        kpic = os.path.join(kit, "portrait.png")
        keep_art = {ksp: read(ksp), kpic: read(kpic)}
        try:
            check(os.path.isfile(lsp) and read(lsp) == read(ksp), "the level holds a copy of the kit's sprite")
            write(ksp, b"opd drawn on the floor now")
            stale = os.path.join(os.path.dirname(lsp), "f_old_page.csr")
            write(stale, b"a page the kit no longer has")
            check(ce.refresh_mod_hosts(content) == [(dst, "DLL_PWorm")] and read(lsp) == read(ksp)
                  and not os.path.exists(stale), "changed art: the level's sprite is the kit's new one, dropped art goes")
            check(ce.refresh_mod_hosts(content) == [], "art again: nothing to do")
            # (a new module that names another sprite file, B-tools-mod2-sprite-stem: old and new are never mixed)
            knew = os.path.join(os.path.dirname(ksp), "new1234.opd")
            lnew = os.path.join(os.path.dirname(lsp), "new1234.opd")
            os.replace(ksp, knew)
            was, old_mod = read(kmod), [read(m) for m in mods]
            write(kmod, was[:-1] + b"\x07")
            write(klib, b"MZ host library for the new sprite name")
            real = shutil.copyfile
            for part, there in (("new1234.opd", (True, False)), ("harmonyrecomp_DLL_PWorm.dll", (True, True))):
                def broken(src, to, part=part, **k):
                    if os.path.basename(src) == part:
                        raise OSError("disk full")
                    return real(src, to, **k)
                shutil.copyfile = broken
                try:
                    ce.refresh_mod_hosts(content)
                finally:
                    shutil.copyfile = real
                check([read(m) for m in mods] == old_mod and (os.path.isfile(lsp), os.path.isfile(lnew)) == there,
                      "%s can't be copied: the level keeps its old module and that one's sprite" % part)
            check(ce.refresh_mod_hosts(content) == [(dst, "DLL_PWorm")] and all(read(m) == read(kmod) for m in mods) and
                  not os.path.exists(lsp) and os.path.isfile(lnew), "the next try: the new module and its sprite, the old one gone")
            os.replace(knew, ksp)
            write(kmod, was)
            ce.refresh_mod_hosts(content)
            dic = os.path.join(dst, "data", "enemy", "dictionary")
            pics = [os.path.join(dic, f) for f in os.listdir(dic)] if os.path.isdir(dic) else []
            if pics:
                from PIL import Image
                Image.new("RGBA", (96, 68), (40, 200, 40, 255)).save(kpic)
                before = [read(x) for x in pics]
                check(ce.refresh_mod_hosts(content) == [(dst, "DLL_PWorm")] and [read(x) for x in pics] != before,
                      "a changed kit picture: the level's Compendium picture follows it")
            check(not [f for f in os.listdir(os.path.dirname(lsp)) if f.endswith(".tmp")], "no temp art left behind")
        finally:
            for x, data in keep_art.items():
                write(x, data)
            ce.refresh_mod_hosts(content)
    finally:
        enemyproxy._approved_path = saved
        for p, b in keep.items():
            write(p, b)
        shutil.copyfile(kjp, jp)
        shutil.copyfile(klib, lib)
        for m in mods:
            shutil.copyfile(kmod, m)


# ------------------------------------------------------------------------------------------------ L6
def l6(tmp):
    # proxy side: dll/shot module descriptions in a built-in mod's kit package
    content = os.path.join(tmp, "content6")
    pkg = os.path.join(content, "HoDGameMod_11")
    write(os.path.join(pkg, "mod.json"), json.dumps({"kind": "hodmod", "hodmod": MOD, "package_id": "kit"}))
    for name in moduleclone.KIT:
        slot = moduleclone.MODULES[name]["slot"]
        write(os.path.join(pkg, "dll", "shot", name + ".dll"), fake_xex(slot))
        pd = os.path.join(pkg, "hodmods", "harmonyrecomp")
        write(os.path.join(pd, "harmonyrecomp_%s.dll" % name), b"MZ")
        write(os.path.join(pd, "%s.harmonyrecomp.json" % name), json.dumps({
            "name": name, "profile": "harmonyrecomp", "guest_path": moduleclone.guest_path(name), "pe_name": name.lower() + ".dll",
            "library": "harmonyrecomp_%s.dll" % name, "image_base": "0x%08X" % slot, "layout": enemyclone.LAYOUT,
            "runtime_imports": {}}))
    mods = enemyproxy.package_modules(content, "harmonyrecomp")
    got = {i["name"]: i for _, i, _ in mods}
    check(sorted(got) == sorted(moduleclone.KIT) and all(i["shot"] for i in got.values()),
          "package_modules picks up the kit package's 7 dll/shot modules")
    check(all(enemyproxy.modules_line(got[n]) == moduleclone.modules_line(n) for n in moduleclone.KIT),
          "their modules.txt lines are exactly moduleclone.modules_line's (dll/shot/...)")
    check(enemyproxy.modules_line(dict(name="DLL_PWorm", **dict(zip(("guest_path", "pe_name", "library"),
                                                                    enemyproxy.module_paths("DLL_PWorm"))))) ==
          moduleclone.modules_line("DLL_PWorm"), "an enemy module's line is unchanged (and matches moduleclone's)")
    os.remove(os.path.join(pkg, "dll", "shot", "dllshotPWorm.dll"))
    check("dllshotPWorm" not in {i["name"] for _, i, _ in enemyproxy.package_modules(content, "harmonyrecomp")},
          "a shot module without its XEX in dll/shot/ is left out")
    write(os.path.join(pkg, "mod.json"), json.dumps({"kind": "hodmod", "hodmod": "someones-mod", "package_id": "kit"}))
    check(enemyproxy.package_modules(content, "harmonyrecomp") == [], "a mod that doesn't come with the tools: no shot modules")
    other = os.path.join(content, "HoDMod_19", "hodmods", "harmonyrecomp")
    write(os.path.join(other, "harmonyrecomp_dllshotSBomb.dll"), b"MZ")
    write(os.path.join(other, "dllshotSBomb.harmonyrecomp.json"), "{}")
    write(os.path.join(content, "HoDMod_19", "dll", "shot", "dllshotSBomb.dll"), b"x")
    check(enemyproxy.package_modules(content, "harmonyrecomp") == [], "a chapter's package can't bring shot modules")
    check(enemyproxy._clean_info({"name": "dllshotRegionHuman", "image_base": "0x87700000", "layout": enemyclone.LAYOUT,
                                  "guest_path": "dll/shot/dllshotregionhuman.dll"}, "dllshotRegionHuman", "harmonyrecomp") is None
          and not enemyproxy.is_shot_name("dllshotSoulFCzombi") and enemyproxy.is_shot_name("dllshotLearnCerbs"),
          "an official shot module's name is never registered")
    check(not enemyproxy.is_shot_name("dllshotEighth") and all(enemyproxy.is_shot_name(n) for n in moduleclone.KIT) and
          len(moduleclone.KIT) == 7, "only the seven kit names the HoD proxy registers (an eighth would be refused at boot)")
    check(enemyproxy._clean_info({"name": "dllshotPWorm", "image_base": "0x87700000", "layout": enemyclone.LAYOUT,
                                  "guest_path": "dll/enemy/dllshotpworm.dll"}, "dllshotPWorm", "harmonyrecomp") is None,
          "a shot description naming another guest path is refused")

    # modpackage: a package kind (the mod's build) may make dll/shot/ modules
    saved = (resrecipes.KINDS, resrecipes.PACKAGE_KINDS, resrecipes.parse, resrecipes.output)
    fake = "test-kit-modules"
    resrecipes.KINDS = dict(resrecipes.KINDS, **{fake: {"game": True, "package": ("dll/shot/", "data/enemy/DLL_PWorm/")}})
    resrecipes.PACKAGE_KINDS = resrecipes.PACKAGE_KINDS + (fake,)
    real_parse, real_output = saved[2], saved[3]
    resrecipes.parse = lambda k, p: {} if k == fake else real_parse(k, p)
    resrecipes.output = lambda k, p, n: ("package", ("dll/shot/" if n.endswith(".dll") else "data/enemy/DLL_PWorm/") + n) \
        if k == fake else real_output(k, p, n)
    try:
        files = {}
        mk = {"dll/shot/": {"kind": fake, "params": {}}, "data/enemy/DLL_PWorm/": {"kind": fake, "params": {}}}
        specs = modpackage.parse([{"id": "kit", "built_package": 11, "make": mk}], files)
        check(specs[0]["shot_modules"] == ["dll/shot/"] and modpackage.carries_modules(specs),
              "a package kind may make the dll/shot/ folder (shot_modules lists it)")
        one = modpackage.parse([{"id": "kit", "built_package": 11, "make": {
            "dll/shot/dllshotPWorm.dll": {"kind": fake, "params": {}}, "data/enemy/DLL_PWorm/": {"kind": fake, "params": {}}}}], files)
        check(one[0]["shot_modules"] == ["dll/shot/dllshotPWorm.dll"], "or one module by its path")
        check(not modpackage.carries_modules(modpackage.parse([{"id": "k", "built_package": 11,
                                                               "make": {"data/enemy/DLL_PWorm/": {"kind": fake, "params": {}}}}], files)),
              "a package without modules carries none")
        for rel, r, what, said in (
                ("dll/shot/dllshotRegionHuman.dll", {"kind": fake, "params": {}}, "an official module's name", "official"),
                ("dll/shot/dllshot.dll", {"kind": fake, "params": {}}, "a name without letters after dllshot", "own"),
                ("dll/enemy/DLL_PWorm.dll", {"kind": fake, "params": {}}, "an enemy module (they come with chapters)", "own"),
                ("dll/shot/dllshotPWorm.dll", {"kind": "table-row", "params": {}}, "a table recipe", "build kinds")):
            raises(lambda rel=rel, r=r: modpackage.parse([{"id": "kit", "built_package": 11, "make": {
                rel: r, "data/enemy/DLL_PWorm/": {"kind": fake, "params": {}}}}], files), modpackage.ModPackageError,
                "refused: a shot module from " + what, said)
        raises(lambda: modpackage.parse([{"id": "kit", "built_package": 11}],
                                        {"files/packages/kit/dll/shot/dllshotPWorm.dll": b"x"}),
               modpackage.ModPackageError, "refused: a shot module as one of the mod's own files", "data/")

        # assembling: the run's dll/shot outputs go in the package, each checked
        import hodlib.modpackage as mp
        real_run = mp._resource_run
        mp._resource_run = lambda spec, r, pf, res, read: {"dllshotPWorm.dll": b"XEX2 worm", "p_PWormw.opd": b"opd"}
        try:
            out = modpackage.assemble(specs[0], files, None, 12, read=lambda rel: None)
            check(out.get("dll/shot/dllshotPWorm.dll") == b"XEX2 worm" and "data/enemy/DLL_PWorm/p_PWormw.opd" in out,
                  "assemble puts the made shot module in dll/shot/")
            mp._resource_run = lambda spec, r, pf, res, read: {"dllshotSoulFCzombi.dll": b"x", "p_PWormw.opd": b"o"}
            raises(lambda: modpackage.assemble(specs[0], files, None, 12, read=lambda rel: None),
                   modpackage.ModPackageError, "a run that makes an official module's name is refused", "official")
        finally:
            mp._resource_run = real_run
    finally:
        resrecipes.KINDS, resrecipes.PACKAGE_KINDS, resrecipes.parse, resrecipes.output = saved

    # the Mod Loader: only the tools' own mods may carry them
    import inspect
    sys.path.insert(0, os.path.join(TOOLS, "modloader"))
    import hodmods
    check("added_shots_problem" in inspect.getsource(hodmods.Mods), "the Mod Loader checks shot modules of other mods (module-clone clones only)")


# ------------------------------------------------------------------------------------------------ free_slot
def slots():
    real = enemylib.used_slots
    try:
        enemylib.used_slots = lambda market=None: set()
        picks = {enemylib.free_slot() for _ in range(400)}
        check(picks and not picks & set(moduleclone.RESERVED_SLOTS), "free_slot never picks a reserved CotM slot")
        check(picks <= set(enemyclone.SLOTS[:32]), "free_slot picks slots 0-31 while one is free")
        allslots = set(enemyclone.SLOTS)
        check(len(allslots) == 64 and enemyclone.SLOTS[:32] == tuple(0x86000000 + i * 0x100000 for i in range(32)) and
              enemyclone.SLOTS[32:] == tuple(0x89F00000 + i * 0x100000 for i in range(32)),
              "64 slots: 0-31 where they always were, 32-63 at 0x89F00000-0x8BE00000")
        low = set(enemyclone.SLOTS[:32])
        enemylib.used_slots = lambda market=None: low - set(moduleclone.RESERVED_SLOTS)
        picks = {enemylib.free_slot() for _ in range(200)}
        check(picks and picks <= set(enemyclone.SLOTS[32:]), "slots 0-31 full: free_slot picks among 32-63")
        enemylib.used_slots = lambda market=None: allslots - set(moduleclone.RESERVED_SLOTS)
        raises(lambda: enemylib.free_slot(), enemylib.EnemyLibError, "with only reserved slots left, none is free",
               "in use (64)")
    finally:
        enemylib.used_slots = real


if __name__ == "__main__":
    sys.exit(main())
