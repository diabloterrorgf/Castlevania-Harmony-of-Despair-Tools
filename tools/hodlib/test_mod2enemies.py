"""Offline tests of enemies and shots in mod format 2 (hodlib/mod2enemies.py; docs/research/OPENHOD_FORMAT2_ENEMIES.md).

  .venv/Scripts/python.exe -I tools/hodlib/test_mod2enemies.py

No game is needed.
"""
import copy
import os
import re
import sys
import uuid

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import behaviourmod, cotmkit, gamenames, hodmod2, itemslots, mod2check, mod2enemies, moduleclone  # noqa: E402

FAILS = []
FILES = {"files/worm/p_worm.opd", "files/worm/p_small.opd", "files/worm/f_worm.csr", "files/worm/portrait.png",
         "files/voice/VX_ENEMY_WORM.xsb", "files/voice/VX_ENEMY_WORM.xwb", "files/main.lua"}


def check(ok, what):
    print("%s  %s" % ("ok  " if ok else "FAIL", what))
    if not ok:
        FAILS.append(what)


def uid(name):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "test-mod2enemies/" + name))


def manifest(mod="worms"):
    return {
        "format": "hodmod", "format_version": 2, "uuid": uid(mod), "id": mod, "version": 1,
        "items": [{"id": "worm-soul-item", "uuid": uid(mod + "/soul"), "kind": "soul", "name": "Poison Worm", "blank": True,
                   "shot": "worm-soul"}],
        "enemies": [{
            "id": "poison-worm", "uuid": uid(mod + "/worm"), "copy_of": "game:enemy/r-vampire-bat", "name": "Poison Worm",
            "description": "A writhing mass of worms.", "stats": {"hp": 22, "attack": 4, "resist_poison": 100, "resist_stone": -50},
            "art": "files/worm/p_worm.opd", "portrait": "files/worm/portrait.png", "voice": "files/voice/",
            "shots": ["small-worm"],
            "script": {"think": "instead", "touch": ["poison"], "fields": ["death_start collision_on set 0"]}},
            {"id": "plain-bat", "uuid": uid(mod + "/bat"), "copy_of": "game:enemy/r-vampire-bat", "name": "Plain Bat",
             "stats": {"hp": 5}, "portrait": "files/worm/portrait.png"}],
        "shots": [
            {"id": "small-worm", "base": "legion-body", "art": "files/worm/p_small.opd", "attributes": 0x404A,
             "script": {"think": "beside"}},
            {"id": "worm-soul", "base": "zombie-soul", "art": "files/worm/p_small.opd", "attributes": 0x2042}],
        "loot": {"drops": [{"enemy": "poison-worm", "item": "worm-soul-item", "chance": 4},
                           {"enemy": uid("other mod's enemy"), "item": "worm-soul-item", "chance": 1}]},
        "scripts": [{"id": "main", "lua": "files/main.lua"}]}


def put(m, path, value):
    """A copy of m with the value at "a[0].b" (KeyError: deleted)."""
    m = copy.deepcopy(m)
    at, keys = m, path.replace("[", ".").replace("]", "").split(".")
    for k in keys[:-1]:
        at = at[int(k)] if isinstance(at, list) else at[k]
    if value is KeyError:
        del at[keys[-1]]
    else:
        at[keys[-1]] = value
    return m


def refused(m, path, part):
    try:
        hodmod2.parse(m, FILES)
    except hodmod2.Mod2Error as e:
        check(e.path == path and part in str(e), "refused: %s (%s)" % (path, str(e)[:130]))
        return
    check(False, "refused: %s (it was read)" % path)


def test_read():
    mod = hodmod2.parse(manifest(), FILES)
    e, bat = mod.enemies
    check(e.uuid == uid("worms/worm") and e.copy_of.name == "r-vampire-bat" and e.bank == "ENEMY_WORM" and e.shots == ("small-worm",),
          "an enemy is read")
    check(e.art.path == "files/worm/" and e.art.file == "p_worm.opd" and bat.art is None and bat.script == {}, "its art: one file of a folder")
    check([s.id for s in mod.shots] == ["small-worm", "worm-soul"] and mod.items[0].shot == "worm-soul", "its shots, and an item's")
    a, b = mod.drops
    check((a.enemy.source, a.enemy.uuid) == ("local", e.uuid) and b.enemy.source == "mod", "drops: the mod's enemy, and another mod's")
    check({gamenames.find("enemy", n).key for n in mod2enemies.TEMPLATES} == {t["module"] for t in mod2enemies.TEMPLATES.values()},
          "each enemy that can be copied is the game's of that module")


def test_refused():
    m = manifest()
    refused(put(m, "enemies[0].copy_of", "game:enemy/bat"), "enemies[0].copy_of", "r-vampire-bat")
    refused(put(m, "enemies[0].copy_of", "game:enemy/skeleton"), "enemies[0].copy_of", "only DLC enemies can be copied")
    from hodlib import customenemies
    named = {t["module"] for t in (mod2enemies.template(n) for n in gamenames.search("", "enemy")) if t}
    check(named == set(customenemies.BASES), "every DLC enemy has a name to copy it by (missing: %s)" % sorted(set(customenemies.BASES) - named))
    refused(put(m, "enemies[1].copy_of", "game:enemy/legion"), "enemies[1]", 'needs "art"')
    refused(put(m, "enemies[0].uuid", KeyError), "enemies[0]", 'needs "uuid"')
    refused(put(m, "enemies[1].uuid", uid("worms/worm")), "enemies[1].uuid", "has this uuid already")
    refused(put(m, "enemies[0].portrait", KeyError), "enemies[0]", 'needs "portrait"')
    refused(put(m, "enemies[0].stats", {"attack": 1}), "enemies[0].stats", 'needs "hp"')
    refused(put(m, "enemies[0].stats.soul", 0x60074), "enemies[0].stats.soul", "no such key")
    refused(put(m, "enemies[0].stats.resist_fire", 101), "enemies[0].stats.resist_fire", "-100 to 100")
    refused(put(m, "enemies[0].slot", "0x87600000"), "enemies[0].slot", "no such key")
    refused(put(m, "enemies[0].name", "x" * 41), "enemies[0].name", "at most 40")
    refused(put(m, "enemies[0].shots", ["small-wrm"]), "enemies[0].shots[0]", "did you mean small-worm")
    refused(put(m, "enemies[0].script.think", "never"), "enemies[0].script.think", "instead")
    refused(put(m, "enemies[0].script.touch", ["fire"]), "enemies[0].script.touch", "poison")
    refused(put(m, "enemies[0].script.options", {"bank": "X"}), "enemies[0].script.options.bank", "voice")
    refused(put(m, "enemies[0].voice", "files/worm/"), "enemies[0].voice", "VX_ENEMY_")
    refused(put(m, "shots[0].id", "poison-worm"), "shots[0].id", "an enemy of the mod")
    refused(put(m, "shots[1].id", "small-worm"), "shots[1].id", "used twice")
    refused(put(m, "shots[0].base", "dllshotRegionHuman"), "shots[0].base", "legion-body")
    refused(put(m, "shots[0].shot_id", 0x4050), "shots[0].shot_id", "no slot numbers")
    refused(put(m, "shots[0].art", KeyError), "shots[0]", 'needs "art"')
    refused(put(m, "shots[1].attributes", 0x8000), "shots[1].attributes", "32767")
    refused(put(m, "items[0].shot", 26), "items[0].shot", "no slot numbers")
    refused(put(m, "items[0].shot", "26"), "items[0].shot", "no slot numbers")
    refused(put(m, "items[0].shot", "small-worm"), "items[0].shot", "zombie-soul")
    refused(put(m, "enemies[0].shot", "small-worm"), "enemies[0].shot", "no slot numbers")
    refused(put(m, "enemy_kit", {}), "enemy_kit", '"enemies"')
    refused(put(m, "loot.drops[0].enemy", "poison-wrm"), "loot.drops[0].enemy", "poison-worm")
    two = dict(m["items"][0], id="spell", uuid=uid("spell"), kind="spell")
    refused(put(m, "items", m["items"] + [two]), "items[1].shot", "one kind of item")
    refused(put(put(m, "items[0].kind", "weapon"), "items[0].name", "x"), "items[0].shot", "fires no shot")
    refused(put(m, "scripts", KeyError), "shots[0].script", '"scripts"')
    check(hodmod2.parse(put(m, "enemies[0].script.options", {"own_shots_only": True, "index": 1}), FILES) is not None,
          "words of the script lines are not taken for slot numbers")


def test_forms():
    mod = hodmod2.parse(manifest(), FILES)
    p = mod2check.shim(mod)
    kit = p["enemy_kit"]
    e = kit["enemies"]["poison-worm"]
    check(kit["any_address"] and e["template"] == "DLL_FCbat" and e["slot"] is None and e["uuid"] == uid("worms/worm") and
          e["voice"] == "ENEMY_WORM" and kit["templates"] == [4] and not kit["shots"],
          "the kit of a mod without slots: only its enemies are copies")
    check(e["stats"]["resist"] == [0] * 9 + [-50, 100] and all(e["stats"][k] == 0 for k in mod2enemies.NO_DROPS),
          "its stats: resistances in an enemy row's order, no drops")
    n = {"poison-worm": "DLL_Abcde", "plain-bat": "DLL_Abcdf"}
    for params in [r["params"] for r in kit["recipes"]]:
        s = moduleclone.clone_spec(moduleclone.local_params(params, n[params["name"]]))
        check(s["slot"] is None, "%s can be cloned" % params["name"])
    check(kit["recipes"][1]["params"]["art"] == "template" and "art" not in kit["recipes"][0]["params"], "a bat without art has the game's")
    other = hodmod2.parse(manifest("other"), FILES)
    check(not {mod2enemies.shot_folder(s) for s in mod.shots} & {mod2enemies.shot_folder(s) for s in other.shots} and
          mod2check.shim(other)["enemy_kit"] is not None, "two mods with the same ids: other folders")
    doc = mod2enemies.shots_doc([mod, other])
    worm, soul = doc["shots"][:2]
    check(doc["v"] == 1 and [(s["id"], s["base"], s["type"], s.get("attack")) for s in (worm, soul)] == [
        ("small-worm", "legion-body", 11, mod.shots[0].attributes), ("worm-soul", "zombie-soul", 0, 0x2042)], "its shots as data: %s" % doc["shots"][:2])
    spell = hodmod2.parse(put(manifest(), "items[0].kind", "spell"), FILES)
    check(mod2enemies.shots_doc([spell])["shots"][1]["type"] == 8, "a skill's shot knows the kind of its item")
    bare = hodmod2.parse(put(put(manifest(), "shots[0].attributes", KeyError), "items[0].shot", KeyError), FILES)
    check("attack" not in mod2enemies.shots_doc([bare])["shots"][0] and mod2enemies.shots_doc([bare])["shots"][1]["type"] == 0, "no flags, no item: the official shot's")
    files = [s["file"] for s in doc["shots"]]
    check(len(set(files)) == 4 and all(re.fullmatch(r"dllshot[0-9a-z]{13}\.dll", x) for x in files) and
          files[:2] == ["%s.dll" % mod2enemies.shot_names(mod)[k] for k in ("small-worm", "worm-soul")], "each has a name of its own, the same everywhere: %s" % files)
    none = {k: v for k, v in manifest().items() if k not in ("shots", "items", "enemies", "loot", "scripts")}
    check(mod2enemies.shots_doc([hodmod2.parse(none, FILES)]) is None, "no shots: no file")
    sprites = [m["recipes"][0]["params"]["strings"]["sprite"] for m in (kit, mod2check.shim(other)["enemy_kit"])] + [s["sprite"] for s in doc["shots"]]
    names = [x.rpartition("/")[2] for x in sprites]
    check(len(set(names)) == len(names) == 6 and all(re.fullmatch(r"[0-9a-z]{7}\.opd", x) for x in names),
          "every enemy and shot has a sprite file name of its own (the game keeps sprites by it, not by the folder): %s" % names)
    near = [mod2enemies.tag("00000001-0000-4000-8000-00000000000%d" % k) for k in range(10)]
    check(len(set(near)) == 10, "UUIDs that begin alike give other names")
    b = p["behaviour"]
    check(p["mod2_problem"] is None and b["api"] == behaviourmod.VALUES_API, "the script block is taken (%s)" % p["mod2_problem"])
    paths = cotmkit.module_paths(p, names=n)
    lines = behaviourmod._enemy_lines(b["enemies"], True, paths)
    check("enemy poison-worm module dll/enemy/dll_abcde.dll instead" in lines and "shot worm-soul module dll/shot/%s beside" % files[1] in lines
          and "preload poison-worm shot small-worm" in lines and "option poison-worm bank VX_ENEMY_WORM" in lines and
          "enemy plain-bat module dll/enemy/dll_abcdf.dll beside" in lines, "its lines: %s" % lines)
    check(("enemy", uid("worms/worm")) in {(x["kind"], x["uuid"]) for x in mod2check.identities(p)} and
          mod2check.claimed(p)[uid("worms/worm")] == "enemy poison-worm", "its enemies have identities")
    quiet = put(put(put(manifest(), "scripts", KeyError), "shots[0].script", KeyError), "enemies[0].script", KeyError)
    p = mod2check.shim(hodmod2.parse(quiet, FILES))
    check(p["enemy_kit"] and p["behaviour"] is None, "a mod without scripts: a kit and no script block")
    spec = cotmkit.KitSpec(mod.id, kit["package"], kit["enemies"], kit["shots"], [], [(r["kind"], r["params"]) for r in kit["recipes"]],
                           kit["templates"], uuid=mod.uuid, added=True, names=n)
    check(spec.any_address and spec.local("poison-worm") == "DLL_Abcde" and set(spec.modules) == {"poison-worm", "plain-bat"}, "cotmkit takes the kit")
    alone = {k: v for k, v in manifest().items() if k not in ("enemies", "loot")}
    p = mod2check.shim(hodmod2.parse(alone, FILES))
    check(p["enemy_kit"] is None and p["behaviour"] and cotmkit.module_paths(p) == mod2enemies.shot_paths(p["mod2"]) and not mod2enemies.dlc_needs(p["mod2"]),
          "a mod with shots and no enemies: nothing to build, no DLC needed, its lines name its shots")


def test_ready():
    def why(*lacks):
        have = {"shared-package", "item-table", "script-values", behaviourmod.MODULE_FEATURE, behaviourmod.SHOTS_FEATURE,
                mod2enemies.SHOTS_FEATURE} - set(lacks)
        env = mod2check.Env("x", True, have.__contains__, True, lambda n: n not in lacks)
        return mod2check.readiness(hodmod2.parse(manifest(), FILES), env, None, {"files/main.lua": b""})[0] or ""
    check(why() == "", "it can be on: %s" % why())
    check(behaviourmod.SHOTS_FEATURE in why(behaviourmod.SHOTS_FEATURE), "a build without shots by name: %s" % why(behaviourmod.SHOTS_FEATURE))
    check("poison-worm" in why(4) and "package 04" in why(4), "without the DLC: %s" % why(4))
    check(why(2) == "", "its shots need no DLC: %s" % why(2))
    check(mod2enemies.SHOTS_FEATURE in why(mod2enemies.SHOTS_FEATURE), "a build that has no mods' shots: %s" % why(mod2enemies.SHOTS_FEATURE))
    item = hodmod2.parse(manifest(), FILES).items[0]
    check(mod2check.shot_of(dataclasses_replace(item, copy_of=gamenames_ref()), True) is None, "an item with its own shot fires no other")
    check(set(itemslots.SHOT_TYPE) == mod2check.SHOT_KINDS, "the kinds that fire a shot are one list")


def test_former_copy():
    """A format 2 copy of one of Dana's mods with her id and uuid counts as the tools' own (kit_mods "former"), as a
    format 1 copy does: the Mod Loader builds its kit without a mod_uuid (B-tools-mod2-former-kit)."""
    import json
    import tempfile
    import zipfile
    from hodlib import customenemies, shippedmods
    tmp = tempfile.mkdtemp(prefix="mod2former_")
    for mid, u, want in (("cotm-enemies", shippedmods.FORMER["cotm-enemies"]["uuid"], True),
                         ("cotm-enemies", uid("another"), False), ("worms", uid("worms"), False)):
        m = dict(manifest(mid), uuid=u)
        path = os.path.join(tmp, "%s-%s.hodmod" % (mid, u[:8]))
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("hodmod.json", json.dumps(m))
            for f in FILES:
                z.writestr(f, b"")
        k = customenemies._manifest_kit(path) or {}
        check(k.get("former") is want, "format 2 %s with uuid %s: former %s (%s)" % (mid, u[:8], want, k.get("former")))
    from hodlib import levelrefs   # (a former copy counts as the tools' own, but its enemies are its manifest's, never
    added, old = os.path.join(tmp, "added"), customenemies.ADDED_MODS_DIR   # the format 1 modules' DLL_PWorm & co.)
    none = os.path.join(tmp, "none")   # (tools without Dana's mods)
    os.makedirs(added)
    os.makedirs(none)
    os.replace(os.path.join(tmp, "cotm-enemies-%s.hodmod" % shippedmods.FORMER["cotm-enemies"]["uuid"][:8]),
               os.path.join(added, "cotm-enemies.hodmod"))
    try:
        customenemies.ADDED_MODS_DIR = added
        customenemies.BUILTIN_MODS_DIR = levelrefs.BUILTIN_DIR = none
        k = customenemies.kit_mods().get("cotm-enemies") or {}
        names = levelrefs._enemy_names("cotm-enemies")
        check(k.get("builtin") is True and names == ["plain-bat", "poison-worm"],
              "a former format 2 copy: the tools' own, with its manifest's enemies only (%s)" % names)
        try:
            customenemies.read_mod_enemy("mod:cotm-enemies/DLL_PWorm", store=tmp)
            check(False, "a former format 2 copy has no format 1 enemy module (it was read)")
        except customenemies.CustomEnemyError as e:
            check("not an enemy module" in str(e), "a former format 2 copy has no format 1 enemy module (%s)" % e)
        # a mod moved from format 1: a level that names an enemy by the mod's id and the old module name only finds it
        m = dict(manifest("cotm-enemies"), uuid=shippedmods.FORMER["cotm-enemies"]["uuid"])
        for e in m["enemies"]:
            if e["id"] == "poison-worm":
                e["uuid"] = levelrefs.enemy_uuid(m["uuid"], "DLL_PWorm")
        with zipfile.ZipFile(os.path.join(added, "cotm-enemies.hodmod"), "w") as z:
            z.writestr("hodmod.json", json.dumps(m))
            for f in FILES:
                z.writestr(f, b"")
        customenemies._KIT_CACHE.clear()
        level = {"custom_enemies": [{"id": "a", "base": "mod:cotm-enemies/DLL_PWorm"}, {"id": "b", "base": "mod:cotm-enemies/DLL_Gone"},
                                    {"id": "c", "base": "mod:cotm-enemies/plain-bat"}]}
        got = levelrefs.resolve_mod_enemies(level)
        check(got == [("a", "mod:cotm-enemies/DLL_PWorm", "mod:cotm-enemies/poison-worm")] and
              [c["base"] for c in level["custom_enemies"][1:]] == ["mod:cotm-enemies/DLL_Gone", "mod:cotm-enemies/plain-bat"],
              "a level with the old module's name finds the moved enemy, and only that one (%s)" % got)
        content = os.path.join(tmp, "content")   # (an installed one: told to be installed again, not left silent)
        recipe = os.path.join(content, "HoDMod_20", *customenemies.RECIPE.split("/"))
        os.makedirs(os.path.dirname(recipe))
        with open(recipe, "w", encoding="utf-8") as f:
            json.dump({"enemies": [{"id": "b", "name": "Gone"}, {"id": "c", "name": "Bat"}], "installed": {"enemies": [
                {"id": "b", "base": "mod:cotm-enemies/DLL_Gone", "game_name": "DLL_GOne1"},
                {"id": "c", "base": "mod:cotm-enemies/plain-bat", "game_name": "DLL_Bat11"}]}}, f)
        stale = []
        customenemies.refresh_mod_hosts(content, store=tmp, stale=stale)
        check([t for _d, t in stale] == ["Gone"], "an installed level with an enemy its mod no longer has is told (%s)" % stale)
    finally:
        customenemies.ADDED_MODS_DIR = old
        customenemies.BUILTIN_MODS_DIR = levelrefs.BUILTIN_DIR = None

def dataclasses_replace(o, **kw):
    import dataclasses
    return dataclasses.replace(o, **kw)


def gamenames_ref():
    g = next(iter(gamenames.names()["soul"].values()))
    return hodmod2.Ref("game", "soul", g.name, g.uuid, g.number)


if __name__ == "__main__":
    for t in (test_read, test_refused, test_forms, test_ready, test_former_copy):
        t()
    print("%d failed" % len(FAILS) if FAILS else "all ok")
    sys.exit(bool(FAILS))
