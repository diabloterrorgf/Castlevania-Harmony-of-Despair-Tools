"""Enemies of game mods players added (an enemy_kit in a mod that does not come with the tools): the level editor lists
them, levels name them by UUID, chapters carry the need by UUID ("added"), the Mod Loader matches it at Start, and two
kits can't share a module name or a clone slot.

  .venv/Scripts/python.exe -I tools/hodlib/test_added_mod_enemies.py

Offline; writes only to a temp folder. test_mod_enemies.py has the kit reading (read_mod_enemy, mod_enemies).
"""
import json
import os
import shutil
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
from hodlib import build_package, chapterpack, cotmkit, customenemies as ce, enemylib, identity, levelrefs  # noqa: E402

FAILS = []
UUID = "11111111-2222-5333-8444-555555555555"


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def main():
    tmp = tempfile.mkdtemp(prefix="addedkit_")
    saved = (ce.ADDED_MODS_DIR, ce.BUILTIN_MODS_DIR, ce.MOD_ENEMY_STORE)
    try:
        run(tmp)
    finally:
        ce.ADDED_MODS_DIR, ce.BUILTIN_MODS_DIR, ce.MOD_ENEMY_STORE = saved
        shutil.rmtree(tmp, ignore_errors=True)
    print("\nall passed" if not FAILS else "\n%d FAILED" % len(FAILS))
    return 1 if FAILS else 0


def run(tmp):
    added, builtin = os.path.join(tmp, "added"), os.path.join(tmp, "builtin")
    os.makedirs(added)
    os.makedirs(builtin)
    ce.ADDED_MODS_DIR, ce.BUILTIN_MODS_DIR, ce.MOD_ENEMY_STORE = added, builtin, os.path.join(tmp, "kits")
    with open(os.path.join(builtin, "cotm-enemies.hodmod"), "wb") as f:   # (the tools' own mod: a file with its name)
        f.write(b"zip")
    with zipfile.ZipFile(os.path.join(added, "my-mod.hodmod"), "w") as z:
        z.writestr("hodmod.json", json.dumps({"id": "my-mod", "uuid": UUID, "title": "My mod", "enemy_kit": {
            "enemies": {"DLL_Abcde": {"slot": "0x86000000"}}, "shots": {}}}))
    base = "mod:my-mod/DLL_Abcde"
    enemies = [{"id": "a", "base": base}, {"id": "z", "base": "DLL_FCzombi"}]
    check(ce.mod_ids(enemies) == [] and ce.added_mod_refs(enemies) == [{"uuid": UUID, "name": "My mod"}],
          "an added mod is not a needs_hodmods id: it is a needs_mods ref")
    # a recipe with its enemy: what chapter_needs says
    pkg = os.path.join(tmp, "pkg")
    os.makedirs(os.path.join(pkg, "data", "enemy"))
    ce.write_recipe(pkg, {"format": ce.RECIPE_FORMAT_MOD, "enemies": enemies})
    cn = ce.chapter_needs(pkg)
    check(cn["needs_hodmods"] == [] and cn["needs_mods_added"] == [{"uuid": UUID, "name": "My mod"}] and
          cn["format"] == ce.FORMAT_MOD_ENEMIES, "chapter_needs: the added mod by UUID, no id")
    # the level names it by UUID
    mods = levelrefs.kit_mods()
    check(mods[UUID]["id"] == "my-mod" and mods[UUID]["added"] is True, "levelrefs.kit_mods adds the added mod")
    check(UUID not in levelrefs.builtin_mods(), "builtin_mods stays the tools' own")
    proj = {"custom_enemies": [{"id": "a", "base": "mod:old-id/DLL_Abcde",
                                "mod": {"uuid": UUID, "name": "My mod"},
                                "enemy": {"uuid": levelrefs.enemy_uuid(UUID, "DLL_Abcde"), "name": "DLL_Abcde"}}]}
    ch = levelrefs.resolve_mod_enemies(proj)
    check(ch == [("a", "mod:old-id/DLL_Abcde", base)] and proj["custom_enemies"][0]["base"] == base,
          "a level's {mod, enemy} UUIDs give the base on this PC")
    gone = {"custom_enemies": [dict(proj["custom_enemies"][0], mod={"uuid": "99999999-2222-5333-8444-555555555555",
                                                                    "name": "Lost mod"})]}
    try:
        levelrefs.resolve_mod_enemies(gone)
        check(False, "a mod this PC lacks is refused (it passed)")
    except ValueError as e:
        check("Lost mod" in str(e) and "Game mods" in str(e), "a mod this PC lacks: refused, told to add it (%s)" % str(e)[:80])
    nothing = {"custom_enemies": [dict(proj["custom_enemies"][0], enemy={"uuid": levelrefs.enemy_uuid(UUID, "DLL_Nope1"),
                                                                          "name": "DLL_Nope1"})]}
    try:
        levelrefs.resolve_mod_enemies(nothing)
        check(False, "an enemy the added mod does not have is refused (it passed)")
    except ValueError as e:
        check("has no enemy" in str(e), "an enemy the added mod does not have is refused")
    # new clones of levels avoid the kit's slot
    used = enemylib.used_slots   # (this PC's own enemy library left out: a full one has no free slot to pick)
    enemylib.used_slots = lambda market=None: set()
    try:
        free = {enemylib.free_slot(tmp) for _ in range(60)}
    finally:
        enemylib.used_slots = used
    check(0x86000000 not in free and free, "free_slot never picks an added kit's slot")
    # the packed chapter: format 11 and the need by UUID
    hdr = os.path.join(tmp, "x.header")
    with open(hdr, "wb") as f:
        f.write(bytes(chapterpack.HEADER_SIZE))
    out = os.path.join(tmp, "c" + chapterpack.EXT)
    os.makedirs(os.path.join(pkg, "data", "stage"), exist_ok=True)
    for f in ("stage31_def.dat",):
        with open(os.path.join(pkg, "data", "stage", f), "wb") as fh:
            fh.write(b"def")
    os.makedirs(os.path.join(pkg, "000info"), exist_ok=True)
    with open(os.path.join(pkg, "000info", "package31.dat"), "wb") as fh:
        fh.write(b"PackageInfo")
    man = {"title": "zz", "titles": {}, "author": "", "package": 31, "stage": "stage31_99", "map": "map31_99", "music": [],
           "editor_id": "zzadded", "music_packs": [], "needs_hodmods": [], "needs_mods": []}
    chapterpack.export_package(pkg, hdr, out, man)
    with zipfile.ZipFile(out) as z:   # (the written manifest: read_manifest also wants a real stage definition)
        info = json.loads(z.read("manifest.json").decode("utf-8"))
    check(info["format"] == chapterpack.FORMAT_ADDED_MOD_ENEMIES == 11 and
          [(e["uuid"], e.get("added")) for e in info["needs_mods"]] == [(UUID, True)] and info["needs_hodmods"] == [],
          "the packed chapter: format 11, the added mod in needs_mods with added, none in needs_hodmods (%s)" %
          {k: info.get(k) for k in ("format", "needs_mods", "needs_hodmods")})
    lvl = {"custom_enemies": [{"id": "a", "base": base}, {"id": "w", "base": "mod:cotm-enemies/DLL_PWorm"}],
           "normal": {"enemies": [{"name": "@a"}, {"name": "@w"}]}}
    check(build_package.needed_game_mods(lvl) == ["cotm-enemies"] and chapterpack.recipe_mods(pkg) == [],
          "a level's needs_hodmods name the tools' own mods only (the added mod is in needs_mods)")
    # a PC without the mod (removed, or the chapter came from a friend): needs_mods says "added", Start says to add it
    ce.ADDED_MODS_DIR = os.path.join(tmp, "none")
    here = [{"base": base}]
    check(ce.mod_ids(here) == ["my-mod"] and chapterpack.lacking_mod_ids(here, [], info["needs_mods"]) == [],
          "without the mod here: a chapter that names it in needs_mods (added) is not 'leaving out' a game mod")
    check(chapterpack.lacking_mod_ids(here, [], []) == ["my-mod"] and
          chapterpack.lacking_mod_ids(here, [], [{"uuid": UUID, "name": "x"}]) == ["my-mod"],
          "... a manifest without such a need is still refused (hand-edited)")
    check(chapterpack.lacking_mod_ids([{"base": "mod:cotm-enemies/DLL_PWorm"}], [], info["needs_mods"]) == ["cotm-enemies"],
          "... and a built-in mod's enemy still needs its id")
    ce.ADDED_MODS_DIR = added
    # the Mod Loader's Start
    from modloader import modloader as ml
    pk = {"kind": "chapter", "name": "HoDEditor_31", "title": "My level",
          "mod": {"needs_mods": [{"uuid": UUID, "name": "My mod", "added": True, "whole": True}]}}
    need, _ = ml.chapter_needs([pk], {}, set(), {}, (), set())
    check(list(need) == ["added:%s|My mod" % UUID] and need[list(need)[0]] == ["My level"], "Start: an added mod that is off is unmet")
    need, _ = ml.chapter_needs([pk], {}, set(), {}, (), {UUID})
    check(need == {}, "Start: met when the mod is on")
    need, _ = ml.chapter_needs([pk], {}, set(), {}, ())
    check(need == {}, "without a uuid set (the editor's older callers) nothing is asked of added mods")
    txt = ml.needs_text({"added:%s|My mod" % UUID: ["My level"]}, {})
    check("My mod" in txt and "players add" in txt and "Game mods" in txt, "the message says to add the mod: %s" % txt)
    # two kits can't share a module name or a slot
    mine = cotmkit.KitSpec("my-mod", "p", {"DLL_Abcde": {"slot": 0x86000000}}, {}, [], [], [], uuid=UUID, added=True)
    other = cotmkit.KitSpec("other-mod", "p", {"DLL_Abcde": {"slot": 0x86100000}}, {}, [], [], [], added=True)
    third = cotmkit.KitSpec("third-mod", "p", {"DLL_Qwert": {"slot": 0x86000000}}, {}, [], [], [], added=True)
    full = {"title": "T", "desc": "d", "boss": False, "template": "DLL_FCbat", "slot": 0x86000000, "voice": None,
            "stats": {"hp": 1}, "kit_shots": []}
    ej = cotmkit.enemy_json("DLL_Abcde", 1, cotmkit.KitSpec("my-mod", "p", {"DLL_Abcde": full}, {}, [], [], [], uuid=UUID,
                                                           added=True))
    check(ej["mod_uuid"] == UUID and ej["mod"] == "my-mod", "an added mod's enemy.json names the mod's uuid")
    check("mod_uuid" not in cotmkit.enemy_json("DLL_PWorm", 1), "the CotM kit's enemy.json is as before (no uuid)")
    claims = {}
    check(cotmkit.kit_claim_problem(mine, False, claims, "My mod", True) is None and claims,
          "the first kit takes its names and slots")
    why = cotmkit.kit_claim_problem(other, False, claims, "Other mod", True)
    check(why and "DLL_Abcde" in why and "My mod" in why, "a second kit with the same module name is refused: %s" % why)
    why = cotmkit.kit_claim_problem(third, False, claims, "Third mod", True)
    check(why and "0x86000000" in why, "a second kit at the same slot is refused: %s" % why)
    cotm = cotmkit.KitSpec("my-mod", "p", {"DLL_PWorm": {"slot": 0x86200000}}, {}, [], [], [], added=True)
    check("CotM" in (cotmkit.kit_claim_problem(cotm, False, {}, "X", True) or ""), "an added kit can't take a CotM module's name")
    cotm2 = cotmkit.KitSpec("my-mod", "p", {"DLL_Zzzzz": {"slot": 0x87600000}}, {}, [], [], [], added=True)
    check("CotM" in (cotmkit.kit_claim_problem(cotm2, False, {}, "X", True) or ""), "or a CotM module's slot")
    check(cotmkit.kit_claim_problem(cotmkit.cotm_spec(), True, {}, "CotM", True) is None, "the built-in CotM kit is fine")
    check(identity.is_uuid(UUID), "(fixture uuid is valid)")


if __name__ == "__main__":
    sys.exit(main())
