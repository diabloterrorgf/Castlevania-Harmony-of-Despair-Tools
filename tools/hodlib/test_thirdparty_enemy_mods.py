"""Enemies of game mods made by other people (T-editor-thirdparty-enemy-mods): the Level Editor lists them, and says
what to do, from the moment the mod is added in the Mod Loader.

  * A Dana-style copy of a mod the tools no longer ship (an added cotm-enemies .hodmod with its id and uuid, a higher
    version, CotM art recipes, the reserved CotM slots, Lua behaviour on its enemies): within shippedmods.FORMER it is
    one of the tools' own mods (kit_mods "builtin"/"former", levelrefs without "added", needs_hodmods by id). With a
    power its last shipped version lacked it is an ordinary added mod (needs_mods by UUID), as the Mod Loader has it.
  * Before the mod's enemy kit is made on this PC (added, never turned on), the editor's list already has its enemies by
    their manifest titles, not usable, with what to do (turn the mod on in the Mod Loader's Game mods).
  * A plain third-party mod (its own id and uuid, module-clone recipes): the same.

The fixture is written here (our own text and numbers in the shape of Dana's CotM update), never Dana's files.

  .venv/Scripts/python.exe -I tools/hodlib/test_thirdparty_enemy_mods.py

Offline; writes only to a temp folder.
"""
import os
import shutil
import sys
import tempfile

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOOLS)
from hodlib import customenemies as ce, hodmod, levelrefs, shippedmods  # noqa: E402

FAILS = []
COTM = "cotm-enemies"
COTM_UUID = shippedmods.FORMER[COTM]["uuid"]
OTHER_UUID = "22222222-3333-5444-8555-666666666666"
ROM = 8388608   # (the CotM art recipes read the whole 8 MB ROM)


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def enemy(title, template, slot, boss=False, hp=10):
    return {"title": title, "boss": boss, "template": template, "voice": None, "desc": "A test enemy.",
            "stats": {"hp": hp, "attack": 1, "defense": 0, "points": 1}, "kit_shots": [], "slot": slot}


def clone(template, name, slot, sprite):
    return {"kind": "module-clone", "params": {"template": template, "name": name, "slot": slot, "what": name,
                                               "strings": {"sprite": "data/enemy/{name}/" + sprite,
                                                           "module_name": "{name}"}}}


def dana_style(version=5, more=False):
    """A manifest in the shape of Dana's CotM update (hodmods/cotm-enemies in her repository): the tools' last shipped
    id and uuid, CotM ROM art recipes in the kit, the reserved slots, behaviour scripts on the enemies. more: a power
    the last shipped version lacked (the compiled CotM modules' kit recipe)."""
    m = {"format": "hodmod", "format_version": 1, "id": COTM, "uuid": COTM_UUID, "version": version,
         "title": "Test CotM-style enemies", "author": "test", "online": "safe",
         "needs": ["packages", "resources", "cotm-convert", "behaviour"], "touches": [], "groups": [],
         "builds": [{"name": "harmonyrecomp-v0.6.0", "family": "harmonyrecomp", "tested": False}],
         "resources": {"sources": [{"id": "cotm", "label": "A GBA ROM", "kind": "gba-rom", "required": True,
                                    "accept": [{"id": "usa", "label": "USA", "game_code": "AAME",
                                                "sha256": "00" * 32}]}],
                       "files": [{"name": "raw/cotm/rom.gba", "from": "cotm", "get": {"offset": 0, "size": ROM},
                                  "sha256": "00" * 32, "size": ROM}]},
         "packages": [{"id": "cotm-kit", "title": "Test kit", "built_package": 10, "max_package": 63,
                       "uuid": "33333333-4444-5555-8666-777777777777",
                       "make": {"data/enemy/DLL_PWorm/": {"kind": "cotm-worm-art", "params": {}},
                                "data/enemy/DLL_Cerbs/": {"kind": "cotm-cerberus-art", "params": {}}}}],
         "enemy_kit": {"package": "cotm-kit",
                       "recipes": [{"kind": "cotm-worm-art", "params": {}}, {"kind": "cotm-cerberus-art", "params": {}},
                                   clone("DLL_FCbat", "DLL_PWorm", "0x87600000", "p_PWorm.opd"),
                                   clone("DLL_Region", "DLL_Cerbs", "0x87900000", "p_Cerbs.opd")],
                       "enemies": {"DLL_PWorm": enemy("Test Worm", "DLL_FCbat", "0x87600000"),
                                   "DLL_Cerbs": enemy("Test Hound", "DLL_Region", "0x87900000", boss=True, hp=900)},
                       "shots": {}, "items": [], "templates": [2, 4]},
         "behaviour": {"api": 1, "families": ["harmonyrecomp"],
                       "scripts": [{"id": "main", "lua": "files/behaviour/main.lua"}],
                       "enemies": [{"id": "worm", "slot": "0x87600000", "think": "instead", "base": "bat"}]}}
    if more:
        m["enemy_kit"]["recipes"].append({"kind": "cotm-enemy-modules", "params": {}})
    return m


LUA = {"files/behaviour/main.lua": b"-- test behaviour\nfunction on_think(e) end\n"}


def write(folder, name, m, files=None):
    data = hodmod.build_patch(m, LUA if files is None else files)
    with open(os.path.join(folder, name), "wb") as f:
        f.write(data)
    return data


def main():
    tmp = tempfile.mkdtemp(prefix="thirdkit_")
    saved = (ce.ADDED_MODS_DIR, ce.BUILTIN_MODS_DIR, ce.MOD_ENEMY_STORE, ce.MOD_STATE_FILE)
    try:
        run(tmp)
    finally:
        ce.ADDED_MODS_DIR, ce.BUILTIN_MODS_DIR, ce.MOD_ENEMY_STORE, ce.MOD_STATE_FILE = saved
        levelrefs.BUILTIN_DIR = None
        shutil.rmtree(tmp, ignore_errors=True)
    print("\nall passed" if not FAILS else "\n%d FAILED" % len(FAILS))
    return 1 if FAILS else 0


def run(tmp):
    added, builtin, store = (os.path.join(tmp, n) for n in ("added", "builtin", "kits"))
    os.makedirs(added)
    os.makedirs(builtin)   # (tools without Dana's mods: shippedmods.FORMER counts there only)
    ce.ADDED_MODS_DIR, ce.BUILTIN_MODS_DIR, ce.MOD_ENEMY_STORE = added, builtin, store
    ce.MOD_STATE_FILE = os.path.join(tmp, "none.json")
    levelrefs.BUILTIN_DIR = builtin

    # 1. the Dana-style update: one of the tools' own mods (FORMER)
    m = hodmod.Patch(write(added, COTM + ".hodmod", dana_style())).m
    check(shippedmods.is_former(m["id"], m["uuid"]) and shippedmods.former_problem(m) is None,
          "the Dana-style update (version 5) is within FORMER: the Mod Loader gives it the tools' own rules")
    k = ce.kit_mods().get(COTM) or {}
    check(k.get("builtin") is True and k.get("former") is True and set(k.get("names") or {}) == {"DLL_PWorm", "DLL_Cerbs"},
          "kit_mods: the added copy counts as the tools' own (builtin, former), with both enemies")
    check((k.get("info") or {}).get("DLL_Cerbs") == {"title": "Test Hound", "boss": True},
          "kit_mods keeps each enemy's manifest title and boss setting")
    lst = {e["name"]: e for e in ce.mod_enemies()}
    check(set(lst) == {"DLL_PWorm", "DLL_Cerbs"}, "the editor's list has both enemies before the kit is made (%s)" % sorted(lst))
    h = lst.get("DLL_Cerbs") or {}
    check(h.get("title") == "Test Hound" and h.get("boss") is True and h.get("ready") is False and
          h.get("base") == "mod:%s/DLL_Cerbs" % COTM and h.get("added") is False,
          "... by its manifest title and boss setting, not ready, not an 'added' mod (%s)" % h)
    check("turn it on in the Mod Loader" in (h.get("why") or ""), "... saying to turn the mod on: %s" % h.get("why"))
    check("values" not in h and "picture" not in h, "... with no values or picture (the editor shows it not usable)")
    lr = levelrefs.kit_mods()
    check((lr.get(COTM_UUID) or {}).get("id") == COTM and "added" not in (lr.get(COTM_UUID) or {}),
          "levelrefs: named by its uuid as one of the tools' own mods")
    ens = [{"id": "w", "base": "mod:%s/DLL_PWorm" % COTM}]
    check(ce.mod_ids(ens) == [COTM] and ce.added_mod_refs(ens) == [],
          "a level placing it needs the mod by id (needs_hodmods), as for the tools' own")

    # 2. the same id and uuid with a power its last shipped version lacked: an ordinary added mod
    m = hodmod.Patch(write(added, COTM + ".hodmod", dana_style(version=6, more=True))).m
    check(shippedmods.former_problem(m) is not None, "the fixture with more powers is refused FORMER's rules")
    k = ce.kit_mods().get(COTM) or {}
    check(k.get("builtin") is False and k.get("former") is False,
          "a copy with more powers than FORMER is an ordinary added mod (as the Mod Loader has it)")
    check((levelrefs.kit_mods().get(COTM_UUID) or {}).get("added") is True, "levelrefs: it is an added mod then")
    check(ce.mod_ids(ens) == [] and ce.added_mod_refs(ens) == [{"uuid": COTM_UUID, "name": "Test CotM-style enemies"}],
          "a level placing it needs it by UUID (needs_mods, added)")
    os.remove(os.path.join(added, COTM + ".hodmod"))

    # 3. a plain third-party mod with its own id, uuid and module-clone kit, added and never turned on
    other = dana_style()
    other.update(id="hounds-mod", uuid=OTHER_UUID, version=1, title="Hounds", needs=["packages"])
    for key in ("resources", "behaviour"):
        other.pop(key)
    other["packages"][0].update(make={}, uuid="44444444-5555-5666-8777-888888888888")
    other["enemy_kit"].update(recipes=[clone("DLL_Region", "DLL_Hound", "0x86100000", "p_Hound.opd")],
                              enemies={"DLL_Hound": enemy("Big Hound", "DLL_Region", "0x86100000", boss=True)},
                              templates=[2], files={"DLL_Hound/portrait.png": "files/kit/portrait.png"})
    try:
        write(added, "hounds-mod.hodmod", other, {"files/kit/portrait.png": b"\x89PNG\r\n\x1a\n",
                                                  "files/packages/cotm-kit/data/hounds.txt": b"kit\n"})
    except hodmod.PatchError as e:
        check(False, "the third-party fixture parses (%s)" % e)
        return
    k = ce.kit_mods().get("hounds-mod") or {}
    check(k.get("builtin") is False and k.get("former") is False and k.get("uuid") == OTHER_UUID,
          "kit_mods: a third-party mod is an added mod")
    h = {e["name"]: e for e in ce.mod_enemies()}.get("DLL_Hound") or {}
    check(h.get("title") == "Big Hound" and h.get("ready") is False and h.get("added") is True and
          "turn it on in the Mod Loader" in (h.get("why") or ""),
          "the editor lists its enemy before its kit is made, not ready, saying to turn the mod on (%s)" % h)
    # its kit folder made but damaged: listed from the folder (the kit's own message), once
    os.makedirs(os.path.join(store, "hounds-mod", "DLL_Hound"))
    lst = [e for e in ce.mod_enemies() if e["name"] == "DLL_Hound"]
    check(len(lst) == 1 and lst[0]["ready"] is False and lst[0]["why"], "a kit folder there: listed once, from it (%s)"
          % [e.get("why") for e in lst])
    # an enemy folder the manifest does not name is still left out
    os.makedirs(os.path.join(store, "hounds-mod", "DLL_Zzzzz"))
    check(not [e for e in ce.mod_enemies() if e["name"] == "DLL_Zzzzz"], "a folder the manifest does not name: left out")


if __name__ == "__main__":
    sys.exit(main())
