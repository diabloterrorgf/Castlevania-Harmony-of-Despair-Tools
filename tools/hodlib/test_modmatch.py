"""Offline tests of which mods must be the same online (modmatch.py, modloader/modrules.py):
python -I tools/hodlib/test_modmatch.py"""
import copy
import io
import json
import os
import shutil
import struct
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.dirname(HERE))
from hodlib import itemslots, modmatch  # noqa: E402
from modloader import modrules  # noqa: E402

FAILS = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


U = "11111111-1111-4111-8111-1111111111%02d"
HERO = {"id": "hero", "uuid": U % 1, "name": "Hero", "host": "simon", "start": {"main_hand": "blade"},
        "equips": {"items": ["blade", {"uuid": U % 3, "name": "Fire"}]}, "scripts": ["moves"]}
CHAR = {"format": "hodmod", "format_version": 2, "id": "hero", "uuid": U % 10, "version": 1, "title": "Hero", "online": "safe",
        "characters": [HERO],
        "items": [{"id": "blade", "uuid": U % 2, "kind": "weapon", "copy_of": "game:weapon/x", "set": {"attack": 90}},
                  {"id": "fire", "uuid": U % 3, "kind": "spell", "blank": True, "shot": "flame", "set": {"power": 50}}],
        "shots": [{"id": "flame", "base": "zombie-soul", "art": "files/flame.opd"}],
        "scripts": [{"id": "moves", "lua": "files/moves.lua"}],
        "loot": {"chests": [{"stage": "game:stage/00", "chest": 1, "item": "blade", "chance": 10}]},
        "looks": [{"uuid": U % 4, "character": "hero", "name": "Red", "recolor": {"hue": 90}}],
        "text_keys": {"a": "b"}, "levels": {"music_zones": True}}
FILES = {"files/flame.opd": b"flame", "files/moves.lua": b"-- moves", "files/world.lua": b"-- world", "files/a.dds": b"dds",
         "files/p.opd": b"opd"}


def r(m, files=FILES, **kw):
    return modmatch.rules(m, files, **kw)


def change(m, fn):
    m = copy.deepcopy(m)
    fn(m)
    return m


def must(m, what, name, **kw):
    x = r(m, **kw)
    check(x["must"] and what in x["why"] and len(x["fp"]) == 16, "%s: must match (%s)" % (name, ", ".join(x["why"])))
    return x


def pack(path, m, files):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("hodmod.json", json.dumps(m))
        for n, v in files.items():
            z.writestr(n, v)
    with open(path, "wb") as f:
        f.write(b.getvalue())


def format2():
    x = r(CHAR)
    check(not x["must"] and x["fp"] is None and x["characters"], "a character with its own weapon, spell, shot, script, chest and look is free")
    must(change(CHAR, lambda m: m["characters"].append({"id": "game:character/soma", "equips": {"items": ["blade"]}})), modmatch.ITEMS,
         "its weapon given to Soma too")
    must(change(CHAR, lambda m: m["scripts"].append({"id": "world", "lua": "files/world.lua"})), modmatch.SCRIPTS, "a script nobody lists")
    check(not r(change(CHAR, lambda m: m["characters"].append({"id": "game:character/soma", "scripts": ["moves"]})))["must"],
          "its script on a game character is free too")
    must(change(CHAR, lambda m: m["items"].append({"id": "potion", "uuid": U % 5, "kind": "consumable", "blank": True})), modmatch.ITEMS,
         "a consumable, which has no user of its own")
    more = {"chests": [{"stage": "game:stage/00", "chest": 1, "item": "game:weapon/x", "chance": 50}, {"stage": "game:stage/00", "chest": 1, "item": "game:weapon/y", "remove": True},
                       {"stage": "game:stage/00", "chest": "boss", "item": {"uuid": U % 3, "name": "Fire"}, "chance": 5}],
            "drops": [{"enemy": "game:enemy/bat", "item": "game:weapon/x", "chance": 100}]}
    check(not r(change(CHAR, lambda m: m.update(loot=more)))["must"], "chests and drops with any item are free")
    check(not r({"format_version": 2, "id": "l", "uuid": U % 19, "loot": more})["must"], "... also in a mod with nothing else")
    must(change(CHAR, lambda m: m["loot"].update(new_key=[1])), modmatch.OTHER, "a loot key these tools don't know")
    pot = change(CHAR, lambda m: m.update(items=m["items"] + [{"id": "potion", "uuid": U % 5, "kind": "consumable", "blank": True}],
                                          loot={"drops": [{"enemy": "game:enemy/bat", "item": "potion", "chance": 100}]}))
    x = must(pot, modmatch.ITEMS, "a new item for everybody that a drop gives")
    check(x["why"] == [modmatch.ITEMS], "... for the item only: %s" % x["why"])
    x = must(change(CHAR, lambda m: (m["characters"].append({"id": "game:character/soma", "equips": {"items": ["blade"]}}), m.update(loot=more))), modmatch.ITEMS,
             "a chest beside a weapon that Soma may use too")
    check(x["why"] == [modmatch.ITEMS] and x["fp"] == r(change(CHAR, lambda m: m["characters"].append({"id": "game:character/soma", "equips": {"items": ["blade"]}})))["fp"],
          "... and other chests make no other mod of it")
    sold = change(pot, lambda m: m["items"][2].update(shop={"price": 5}))
    check(r(sold)["fp"] == r(pot)["fp"] and r(change(pot, lambda m: m["items"][2].update(set={"hp": 5})))["fp"] != r(pot)["fp"], "the shop's price of an item isn't compared, its values are")
    must(change(CHAR, lambda m: m.update(enemies=[{"id": "bat", "stats": {"hp": 1}, "shots": ["flame"]}])), modmatch.ENEMIES, "an enemy")
    x = r(change(CHAR, lambda m: m.update(enemies=[{"id": "bat", "stats": {"hp": 1}, "shots": ["flame"]}])))
    check(modmatch.SHOTS in x["why"], "a shot an enemy fires too must match")
    must(change(CHAR, lambda m: m["levels"].update(time_limit=True)), modmatch.LEVELS, "a level part")
    must(change(CHAR, lambda m: m.update(some_new_key={"x": 1})), modmatch.OTHER, "a key these tools don't know")
    must(CHAR, modmatch.ITEMS, "another mod that gives its spell to a game character", named={U % 3})
    check(modmatch.names_items({"format_version": 2, "characters": [{"id": "game:character/soma", "equips": {"items": [
        {"uuid": U % 3, "name": "Fire"}, "own"]}}]}) == {U % 3}, "names_items: the other mod's item")
    ov = lambda **o: change(CHAR, lambda m: m.update(overlays=[dict({"id": "o"}, **o)]))   # noqa: E731
    check(not r(ov(target="data/texture/a.dds", file="files/a.dds"))["must"], "a picture is free")
    must(ov(target="data/enemy/enemyparam00.dat", file="files/a.dds"), modmatch.FILES, "an enemy table")
    must(ov(target="data/opd/player/p.opd", file="files/p.opd"), modmatch.SPRITES, "a sprite file nobody compared")
    check(not r(ov(target="data/opd/player/p.opd", file="files/p.opd"), same_play=lambda t, b: b == b"opd")["must"],
          "a sprite file with the game's own hit boxes and timing is free")
    new = dict(target="data/opd/player/hero_blade.opd", file="files/p.opd", new=True)
    there = lambda t: t.endswith("zombie.opd")   # noqa: E731
    check(not r(ov(**new), has_file=there)["must"], "a character's own new sprite file is free")
    must(ov(**new), modmatch.SPRITES, "... not when nobody can say that it is new")
    must(ov(**dict(new, target="dlc:02/data/opd/enemy/zombie.opd")), modmatch.SPRITES, "... nor one with the name of a game file", has_file=there)
    foe = change(ov(**new), lambda m: m.update(enemies=[{"id": "bat", "stats": {"hp": 1}}]))
    a, b = r(foe, has_file=there), r(foe, dict(FILES, **{"files/p.opd": b"other"}), has_file=there)
    check(modmatch.SPRITES in a["why"] and a["fp"] != b["fp"], "with an enemy in the mod its new sprite files count")
    opt = change(ov(target="data/enemy/e.dat", file="files/a.dds", enabled_if="hard=yes"), lambda m: m.update(options=[{"id": "hard"}]))
    check(not r(opt, chosen={"hard": "no"})["must"] and r(opt, chosen={"hard": "yes"})["must"], "a file an option turns off doesn't count")


def fingerprints():
    base = change(CHAR, lambda m: m["characters"].append({"id": "game:character/soma", "equips": {"items": ["blade"]}}))
    base["characters"][0].pop("scripts")   # (a script nobody lists)
    fp = r(base)["fp"]
    same = change(base, lambda m: (m.update(title="Other", version=9, summary="x"), m["items"][0].update(name="N", icon="files/a.dds")))
    check(r(same)["fp"] == fp, "names, pictures and the version don't count")
    check(r(json.loads(json.dumps(base, sort_keys=True)))["fp"] == fp, "the order of keys doesn't count")
    check(r(change(base, lambda m: m["items"][0]["set"].update(attack=9000)))["fp"] != fp, "a weapon's attack counts")
    check(r(base, dict(FILES, **{"files/moves.lua": b"-- other"}))["fp"] != fp, "a script's text counts")
    check(r(base, chosen={"a": "1"})["fp"] != r(base, chosen={"a": "2"})["fp"], "an option a script can read counts")
    check(r(base, chosen={"a": "1", "behaviour-debug": "on"})["fp"] == r(base, chosen={"a": "1"})["fp"], "the Debug switch doesn't")
    renamed = change(base, lambda m: m["scripts"][0].update(lua="files/x.lua"))
    check(r(renamed, {**FILES, "files/x.lua": b"-- moves"})["fp"] == fp, "a file's name doesn't count")


def format1():
    m = {"format": "hodmod", "format_version": 1, "id": "kick", "uuid": U % 20, "online": "safe",
         "behaviour": {"api": 1, "scripts": [{"id": "k", "lua": "files/moves.lua"}]}, "features": [{"id": "behaviour"}]}
    must(m, modmatch.SCRIPTS, "format 1: a script, whatever \"online\" says")
    own = dict(m, characters=[{"uuid": U % 1, "package": "p"}], packages=[{"id": "p"}],
               item_slots=[{"id": "w", "kind": "weapon", "characters": [{"character": U % 1}], "blank": True}])
    own["behaviour"] = dict(m["behaviour"], characters={"h": {"character": U % 1, "host": "simon"}})
    check(not r(own)["must"], "format 1: a character with its package, weapon and script is free")
    named = change(own, lambda x: x["behaviour"].update(items={"w": {"kind": "weapon", "uuid": U % 2}}))
    check(not r(named)["must"], "format 1: the names its script has for its items are free")
    must(change(own, lambda x: x["item_slots"].append({"id": "v", "kind": "weapon", "set": [2]})), modmatch.ITEMS, "format 1: a weapon for all")
    must(change(own, lambda x: x["behaviour"]["characters"].update(s={"character": U % 7})), modmatch.SCRIPTS,
         "format 1: a script that names another mod's character")
    must(change(own, lambda x: x.update(groups=[{"id": "g", "writes": []}])), modmatch.OTHER, "format 1: memory writes")
    hb = {"format_version": 1, "id": "hitbox-overlay", "behaviour": m["behaviour"]}
    check(not r(hb, builtin=True)["must"] and r(hb)["must"], "the tools' own hitbox overlay is free, another mod with its id isn't")


def hidden():
    """What a mod could hide in a part that is free (the review of 2026-12-24)."""
    bound = lambda text, who="game:character/soma": r({"format_version": 2, "id": "s", "uuid": U % 23, "scripts": [{"id": "s", "lua": "files/s.lua"}],   # noqa: E731
                                                       "characters": [{"id": who, "uuid": U % 24, "scripts": ["s"]}]}, {"files/s.lua": text})
    for who in ("game:character/soma", "hero"):
        for text in (b"hod.spawn_enemy('bat', 1, 2)", b"local h = hod\nh['x']()", b"hod['spa'..'wn_enemy']()", b"local s = _G", b"f(hod)", b"rawget(hod, 'spawn_enemy')(1)", b"rawget(hod, name)", b"return hod",
                     b"hod.clear_stage()", b"hod.end_survival(p)", b"local s = '--' hod.spawn_enemy()", b"local s = [[--]] hod.spawn_enemy()", b'local s = "\\"--" hod.spawn_enemy()',
                     b'local s = "a\\z\n  --[[ " hod.spawn_enemy()', b'local s = "a\\\r\n--[[ " hod.spawn_enemy()', b"local s = 'a\\z\r\n -- ' hod.spawn_enemy()",
                     b"x = 1. hod['spawn_enemy']()", b"x = t.." + b" " * 199 + b"hod", b"hod --[[a]] . --b\n spawn_enemy()", b"local s = '\\\\' hod.spawn_enemy() --'",
                     b"local s = [==[ ]] ]==] hod.spawn_enemy()", b"hod:spawn_enemy()", b"local a = hod and hod", b'local s = "x"hod.spawn_enemy("bat", 1, 2)', b'hod["spawn_\\101nemy"]()'.replace(b"101", b"101"), b"local h = hod[n]",
                     b'local function rawget(t) return t end local h = rawget(hod, "log") h.spawn_enemy()', b'rawget = f local h = rawget(hod, "log")', b"function rawget(t) return t end",
                     b"if hod == t then end", b"if t == hod then end", b"local x = t .. hod and 1", b"local x = t + hod and 1", b"hod = {}",
                     b"for k, v in pairs(hod) do end",
                     b"local s = 'open", b"--[[ open", b"--[[ a ]] hod.spawn_enemy()", b"-- a\nhod.spawn_enemy()", b"--[ a\nhod.spawn_enemy()", b"local h = hod -- a\n"):
            x = bound(text, who)
            check(x["must"] and x["why"] == [modmatch.SCRIPTS], "%s's script with %s must match" % (who, text.decode()))
        for text in (b"hod.on('before_update', function(p) hod.modifier(p) end)", b"-- the hod. engine\nlocal hodge = 1", b"hod.set(p, 'velocity.x', 5)", b'if rawget(hod, "reset_attack") then hod.reset_attack(p) end',
                     b"-- like hod.spawn_enemy (hod)\nlocal a = 1", b"--[[ hod.clear_stage()\nf(hod) ]] local a = 1", b"--[==[ ]] _G ]==] local a = 1",
                     b"hod.log('hod.spawn_enemy (hod) _G')", b'hod.log("hod") hod.log([[ (hod) spawn_enemy ]])', b"local function spawn_enemy_dust() end spawn_enemy_dust()",
                     b'f"rawget(hod,"x")hod.spawn_enemy()--"', b"hod --[[ a ]] ['log']('x')", b"if not hod then return end",
                     b"if hod and hod.log then hod.log('a') end if hod ~= nil then end", b'hod.log("it\\"s (hod) \\z\n  spawn_enemy")',
                     b'-- "moves": [{"id", "params": {...}, "trigger": name}]'):
            check(not bound(text, who)["must"], "%s's script with %r is free" % (who, text))
    imp = lambda *names, kind=0: b"\0asm\1\0\0\0\2" + bytes([1 + sum(len(n) + 7 for n in names), len(names)]) + b"".join(   # noqa: E731
        b"\3hod" + bytes([len(n)]) + n + bytes([kind, 0]) for n in names)
    names = b"\0\x0c\x0bspawn_enemy"   # (a custom section, as a debug name)
    check(not modmatch.wasm_world(imp(b"log", b"on") + names) and modmatch.wasm_world(imp(b"log", b"spawn_enemy")) and modmatch.wasm_world(imp(b"solid_box_shape")) and modmatch.wasm_world(imp(b"newer_call")) and modmatch.wasm_world(imp(b"m", kind=2)) and
          modmatch.wasm_world(imp(b"log")[:-1]) and modmatch.wasm_world(b"x") and modmatch.wasm_world(imp(b"log") * 2),
          "a WASM script counts by what it imports, not by the words in it")
    foe = {"format_version": 2, "id": "e", "uuid": U % 25, "enemies": [{"id": "bat", "stats": {"hp": 1}}], "scripts": [{"id": "s", "lua": "files/s.lua"}],
           "characters": [{"id": "game:character/soma", "scripts": ["s"]}]}
    check(r(foe, {"files/s.lua": b"a"})["fp"] != r(foe, {"files/s.lua": b"b"})["fp"], "with an enemy, a character's script counts")
    art = {"format_version": 2, "id": "a", "uuid": U % 26, "art": [{"id": "p", "params": {"n": 1}}],
           "enemies": [{"id": "bat", "art": {"art": "p", "file": "p.opd"}}, {"id": "cat", "art": "files/art/cat"}]}
    fs = {"files/art/cat/p.opd": b"1", "files/art/catalog": b"x"}
    fp = r(art, fs)["fp"]
    check(r(change(art, lambda m: m["art"][0]["params"].update(n=500)), fs)["fp"] != fp, "a recipe named with a file counts")
    check(r(change(art, lambda m: m["enemies"][0]["art"].update(file="q.opd")), fs)["fp"] != fp, "... and the file's name")
    check(r(art, dict(fs, **{"files/art/cat/p.opd": b"2"}))["fp"] != fp, "a folder written without its slash counts")
    check(r(art, dict(fs, **{"files/art/catalog": b"y"}))["fp"] == fp, "... only its own files")
    check(r(change(art, lambda m: m["enemies"][1].update(art="files/art/cat/")), fs)["fp"] == fp, "... the same as with it")
    loop = {"format_version": 2, "id": "a", "uuid": U % 26, "art": [{"id": "p", "of": {"art": "p"}}], "enemies": [{"id": "b", "art": {"art": "p"}}]}
    check(r(loop)["must"], "a recipe that names itself ends")
    kinds = change(CHAR, lambda m: m["characters"].append({"id": "game:character/soma", "equips": {"kinds": ["weapon"]}}))
    must(kinds, modmatch.ITEMS, "a mod's weapon when Soma may use every weapon")
    spells = change(CHAR, lambda m: m["characters"].append({"id": "game:character/soma", "equips": {"kinds": ["armor"]}}))
    check(not r(spells)["must"], "every armor for Soma leaves a mod's weapon its character's")
    every = {"format_version": 2, "id": "k", "uuid": U % 28, "characters": [{"id": "game:character/soma", "equips": {"kinds": ["weapon"]}}]}
    check(not r(every)["must"] and modmatch.names_items(every) == set(), "every weapon for Soma alone is a change of Soma, and changes no other mod")
    gives = change(every, lambda m: m["characters"][0].update(equips={"items": [{"uuid": U % 2, "name": "Blade"}]}))
    must(gives, modmatch.ITEMS, "another mod's weapon for Soma")
    braces = change(every, lambda m: m["characters"][0].update(equips={"items": [" {%s} " % (U % 2).upper()]}))
    must(braces, modmatch.ITEMS, "... its UUID written another way")
    check(modmatch.names_items(braces) == {U % 2}, "... and it is found")
    plate = change(every, lambda m: m["characters"][0].update(equips={"items": ["c7ff5e02-4170-5b7e-aa64-04c8804a9952"]}))
    check(not r(plate)["must"], "one of the game's items for Soma, by its UUID, is free")
    runner = os.path.join(ROOT, "tools", "charhost", "moves", "runner.lua")
    with open(runner, "rb") as fh:
        check(not bound(fh.read(), "hero")["must"], "the Character Builder's own moves are free")
    k = itemslots.KINDS["weapon"]
    bits = {"magic": k.magic, "version": k.version, "size": k.size, "offset": k.mask, "type": "u32", "test": 1, "set": {"character": U % 1, "as": "bit"}}
    lets = lambda target="dlc:02/data/item/weaponset_dlc02.dat", **o: r({"format_version": 1, "id": "b", "uuid": U % 29, "characters": [{"uuid": U % 1}],   # noqa: E731
                                                                         "overlays": [{"id": "o", "target": target, "build": {"kind": "table-bits", "params": dict(bits, **o)}}]})["must"]
    check(not lets() and not lets(set=1 << 12) and not lets("data/player/weaponset.dat", set=1), "letting a character use the game's items is free")
    check(lets(set=1) and lets(offset=8) and lets(set={"character": U % 7, "as": "bit"}) and lets(type="u16") and lets(set=None), "any other change of the rows isn't")
    slot = {"from": 0x58, "base": 0x54, "index": {"character": U % 1, "as": "index"}}
    check(not lets(copy=slot) and lets(copy=dict(slot, base=0x10)) and lets(copy=dict(slot, **{"from": 0x3C})) and lets(copy=dict(slot, index=0)) and lets(copy=5),
          "a copy into the character's own sprite slot is free, any other isn't")
    f1 = lambda **o: r({"format_version": 1, "id": "w", "uuid": U % 27, "characters": [{"uuid": U % 1}],   # noqa: E731
                        "item_slots": [dict({"id": "w", "kind": "weapon", "characters": [{"character": U % 1}]}, **o)]})["must"]
    check(f1(set=[[8, "u16", 9999]]) and not f1(set=[[k.mask, "u32", 0], [8, "u16", 9999]]) and not f1(blank=True) and
          f1(blank=True, set=[[k.mask, "u32", 1]]) and f1(set=[[k.mask, "u32", 0], [k.mask + 2, "u16", 64]]) and f1(set=[[k.mask, "u32", 0]], fill=[[4, 90, 255]]),
          "format 1: a copied row keeps its users unless its mask is made 0")
    row = {"mode": "append", "magic": k.magic, "size": k.size, "first": k.official, "row": 1, "text_ids": [4, 8], "set": [[4, "u32", 9], [k.mask, "u32", {"character": U % 1, "as": "bit"}]]}
    rowed = lambda **o: r({"format_version": 1, "id": "b", "uuid": U % 29, "characters": [{"uuid": U % 1}],   # noqa: E731
                           "overlays": [{"id": "o", "target": "data/player/weaponset.dat", "build": {"kind": "table-row", "params": dict(row, **o)}}]})["must"]
    check(not rowed() and rowed(first=3) and rowed(text_ids=[k.mask + 1]) and rowed(mode="replace") and rowed(set=[]) and rowed(set=row["set"] + [[k.mask + 2, "u16", 1]]) and rowed(rows=[row, {"row": 1}]) and
          rowed(set=[[k.mask, "u32", 1]]) and rowed(set=[[k.mask, "u32", {"character": U % 7, "as": "bit"}]]), "format 1: an added row for the mod's character alone is free")
    loot = lambda kind, params, named=(), **o: r({"format_version": 1, "id": "w", "uuid": U % 27, "characters": [{"uuid": U % 1}],   # noqa: E731
        "item_slots": [dict({"id": "w", "uuid": U % 2, "kind": "weapon", "blank": True, "characters": [{"character": U % 1}]}, **o)],
        "overlays": [{"id": "o", "target": "data/enemy/enemyparam.dat", "build": {"kind": kind, "params": params}}]}, named=named)["must"]
    mine, chest, drop = {"item": U % 2, "as": "ref"}, "chest-items", "enemy-drops"
    check(not loot(drop, {"drops": [["zombi", mine, 25]]}) and not loot(chest, {"add": [[3, {"item": U % 2}, 10]]}), "format 1: a character's own items in chests and drops are free")
    check(not loot(drop, {"drops": [["zombi", 5, 25], ["zombi", {"item": U % 3, "as": "ref"}, 25], ["zombi", 0x110000, 50]]}) and not loot(chest, {"add": [[3, 3, 10]], "remove": [[1, 3]]}) and
          not loot(drop, {"drops": [["zombi", mine, 25]]}, named={U % 7}), "... and so are any others, and taking them out")
    check(loot(drop, {"drops": [["zombi", mine, 25]]}, blank=False) and loot(chest, {"add": [[3, {"item": U % 2}, 10]]}, named={U % 2}), "... but an item that a game character may use counts, whoever drops it")
    check(r({"format_version": 1, "id": "w", "uuid": U % 27, "overlays": [{"id": "o", "target": "data/enemy/enemyparam.dat", "file": "files/a.dds", "build": {"kind": drop}}]})["must"],
          "... and a whole file isn't a step")
    price = itemslots.SHOP["weapon"][1]
    sells = lambda **p: not r({"format_version": 1, "id": "s", "uuid": U % 28, "overlays": [{"id": "o", "target": "data/player/weaponset.dat", "build": {   # noqa: E731
        "kind": "table-bits", "params": dict({"magic": k.magic, "size": k.size, "offset": price, "type": "u32", "test": 1, "set": 1}, **p)}}]})["must"]
    check(sells() and not sells(offset=price + 1) and not sells(type="u16") and not sells(offset=8) and not sells(size=k.size + 4) and
          not sells(magic="SOUL") and not sells(copy={"from": 8, "base": 12, "index": 0}), "format 1: the shop's prices of the game's items are free, their other values aren't")


def packages():
    """A format 1 character's own package: the game reads its files in every stage."""
    k = itemslots.KINDS["weapon"]

    def table(mask, first=k.official):
        b = bytearray(16 + k.size + 4)
        b[:4] = k.magic.encode()
        struct.pack_into(">III", b, 4, k.version, 1, first)
        struct.pack_into(">I", b, 16 + k.mask, mask)
        return bytes(b)

    def pk(files=None, there=("data/opd/enemy/bat.opd",), **o):
        m = {"format_version": 1, "id": "p", "uuid": U % 29, "characters": [{"uuid": U % 1, "package": "own", "seat": 13}], "packages": [dict({"id": "own", "built_package": 17}, **o)]}
        return r(m, {"files/packages/own/" + n: b for n, b in (files or {}).items()}, has_file=lambda t: t in there)["must"]
    host = {"kind": "table-row", "params": {"from": {"host": "simon"}, "seat": 13, "first": 149}}
    check(not pk({"data/opd/player/chost/p_body.opd": b"o", "data/item/weaponset_dlc17.dat": table(1 << 12), "data/sound/v.xwb": b"s", "data/player/hero.def": b"d"}, make={
        "data/item/weaponset_dlc17.dat": host, "data/opd/weapon/wp/": {"kind": "host-weapon-art", "params": {"host": "simon"}}}), "its body, weapon, voice and values are free")
    check(pk({"data/item/weaponset_dlc17.dat": table(0x7FF)}) and pk({"data/item/weaponset_dlc17.dat": table(1 << 12, 5)}) and pk({"data/item/weaponset_dlc07.dat": table(1 << 12)}) and
          pk({"data/player/weaponset.dat": b"x"}) and pk({"data/enemy/enemyparam17.dat": b"x"}) and pk({"data/opd/enemy/bat.opd": b"x"}), "... items for everybody, the game's own tables and sprites aren't")
    check(pk(make={"data/item/weaponset_dlc17.dat": {"kind": "table-row", "params": dict(host["params"], seat=5)}}) and pk(make={"data/item/weaponset_dlc17.dat": {
        "kind": "table-row", "params": dict(host["params"], set=[[8, "u16", 1]])}}) and pk(make={"data/opd/enemy/": {"kind": "rom-sprite", "params": {"sprites": [{"opd": "bat.opd"}]}}}) and
        pk(add={"data/stage/stage00_00_def.dat": "res:raw/x"}), "... also when a recipe makes them or they come from the player's files")


def packs():
    k = itemslots.KINDS["weapon"]

    def table(*masks, first=k.official):
        b = bytearray(16 + len(masks) * k.size + 4)
        b[:4] = k.magic.encode()
        struct.pack_into(">III", b, 4, k.version, len(masks), first)
        for i, v in enumerate(masks):
            struct.pack_into(">I", b, 16 + i * k.size + k.mask, v)
        return bytes(b)
    check(modmatch.rows_for_all("weaponset", table(0, 1 << 12)) is False and modmatch.rows_for_all("weaponset", table(0, 1)) and
          modmatch.rows_for_all("weaponset", b"x") and modmatch.rows_for_all("weaponset", table(0)[:20]) and modmatch.rows_for_all("useset", table()),
          "a pack's weapons: only a mod character's, or everybody's")
    tmp = tempfile.mkdtemp(prefix="modpacks_")
    try:
        def pk(n, files, title):
            folder = os.path.join(tmp, "HoDMod_%02d_%s" % (n, title))
            for f, b in files.items():
                os.makedirs(os.path.dirname(os.path.join(folder, f)), exist_ok=True)
                with open(os.path.join(folder, f), "wb") as fh:
                    fh.write(b)
            return {"kind": "mod", "folder": folder, "name": title, "title": title, "package": n}
        uid = {"All": U % 41, "Hero": U % 42, "Mine": U % 43}
        uid["Level"] = U % 44
        rows = lambda ps: modrules.pack_rows(ps, lambda p: uid[p["title"]])   # noqa: E731
        a19, a20 = (pk(n, {"data/item/weaponset_dlc%02d.dat" % n: table(1)}, "All") for n in (19, 20))
        hero = pk(21, {"data/item/weaponset_dlc21.dat": table(1 << 12), "data/player/hero.def": b"def"}, "Hero")
        mine = pk(22, {"data/item/useset_dlc22.dat": b"USEI"}, "Mine")
        check([x["title"] for x in rows([a19, hero, mine])] == ["All", "Mine"], "packs with items for everybody count, a character's pack doesn't")
        check(rows([a19])[0]["fp"] == rows([a20])[0]["fp"], "the package number doesn't")
        lev = lambda n, files, **o: dict(pk(n, files, "Level"), **dict({"mod": {"uuid": U % 44}, "stages": [{"stage": "00_00", "chapter": 12}]}, **o))   # noqa: E731
        items = {"data/item/weaponset_dlc24.dat": table(1)}
        check(rows([lev(24, items)]) == [], "a level that brings items for everybody doesn't count: its stage fingerprint does when it is played")
        check(len(rows([lev(24, items, stages=[])])) == 1 and len(rows([lev(24, items, kind="music")])) == 1, "... a pack without a stage does")
        check(len(modrules.pack_rows([lev(24, items)], lambda p: None)) == 1, "... and a level nobody can compare (no UUID)")
        check(len(rows([lev(25, {"data/item/weaponset_dlc07.dat": table(1)})])) == 1 and len(rows([lev(26, {"data/player/weaponset.dat": table(1)})])) == 1 and
              len(rows([lev(27, {"data/item/weaponset_dlc27.dat": table(1, first=0)})])) == 1, "... and a level that changes the game's own items, or a DLC's")
        check(rows([lev(29, {"data/item/weaponset_dlc41.dat": table(1)})]) == [], "a table with the number of another install isn't read")
        check(len(rows([lev(30, {"data/item/weaponset_dlc30.dat": table(1)}), lev(32, {"data/item/weaponset_dlc32.dat": table(1)})])) == 2, "two levels of one UUID aren't compared when played: both count")
        text = modmatch.fork_text(rows([a19]))
        check(modrules.plan(text, [], None, rows([a20]))["cant"] == [], "a pack both have")
        p = modrules.plan(text, [], None, rows([mine]))["cant"]
        check([c["title"] for c in p] == ["All", "Mine"] and "ask the host" in p[0]["why"] and "remove it" in p[1]["why"], "one only the host has, one only I have")
        other = pk(23, {"data/item/weaponset_dlc23.dat": table(3)}, "All")
        check("another version" in modrules.plan(text, [], None, rows([other]))["cant"][0]["why"], "the same pack in another version")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def file_text():
    rows = [{"uuid": U % 2, "fp": "0123456789abcdef", "title": "B\tmod\n" + "x" * 90, "version": 3, "options": {"b": "1", "a": 2}},
            {"uuid": (U % 1).upper(), "fp": "fedcba9876543210", "title": "Größe", "version": 1, "options": {"long": "y" * 500}}]
    t = modmatch.fork_text(rows)
    back = modmatch.read_text(t)
    check(t.startswith("modmatch 1\n") and list(back) == [U % 1, U % 2] and back[U % 1]["title"] == "Größe" and back[U % 1]["options"] == {} and
          back[U % 2]["options"] == {"a": 2, "b": "1"} and back[U % 2]["title"].startswith("B mod x") and
          len(back[U % 2]["title"].encode()) <= modmatch.MAX_TITLE, "the file's text, there and back")
    check(modmatch.fork_text([]) == "" and modmatch.read_text("") == {}, "no such mod: no file")
    bad = [t[:-1], t.replace("modmatch 1", "modmatch 2"), t + t.split("\n")[1] + "\n", t.replace("fedc", "FEDC"), "modmatch 1\nx\n", "x" * (modmatch.MAX_TEXT + 1)]
    check(all(modmatch.read_text(b) is None for b in bad), "another PC's damaged list is refused")
    g = {k: dict(v) for k, v in back.items()}
    g[U % 1]["fp"] = "0" * 15 + "1"
    g[U % 9] = {"fp": "1" * 16, "title": "Mine"}
    del g[U % 2]
    d = modmatch.diff(back, g)
    check(d["other"] == ["Größe"] and d["extra"] == ["Mine"] and len(d["missing"]) == 1, "what differs, by name")


def many():
    """More mods than anybody has: the options go before the list gets too long for the join."""
    rows = [{"uuid": "11111111-1111-4111-8111-%012d" % i, "fp": "%016x" % i, "title": "Mod %d" % i, "version": 1, "options": {"o": "y" * 300}}
            for i in range(1, 1001)]
    t = modmatch.fork_text(rows)
    back = modmatch.read_text(t)
    check(len(t.encode()) <= modmatch.MAX_TEXT and len(back) == 1000 and not any(x["options"] for x in back.values()), "1000 mods with long options fit")
    check(all(x["options"] for x in modmatch.read_text(modmatch.fork_text(rows[:300])).values()), "300 keep theirs")


def game_characters():
    """What changes a character of the game is free; the rest of the same mod isn't (user, 2026-12-24)."""
    soma = {"id": "game:character/soma", "scripts": ["moves"], "equips": {"items": ["game:weapon/x"]}}
    kick = {"format_version": 2, "id": "kick", "uuid": U % 20, "characters": [soma], "scripts": [{"id": "moves", "lua": "files/moves.lua"}]}
    x = r(kick)
    check(not x["must"] and x["characters"], "a script and game items for Soma are free")
    layout = {"format_version": 1, "id": "l", "uuid": U % 21, "character_layout": [{"character": U % 7, "slots": 9}]}
    check(not r(layout)["must"], "format 1: a character's slots are free")
    field = {"format_version": 1, "id": "d", "uuid": U % 22, "overlays": [{"id": "o", "target": "data/player/soma.def", "build": {"kind": "def-field"}}]}
    check(not r(field)["must"], "a character's own values are free")
    for name, part, what in (("an enemy", {"enemies": [{"id": "bat", "stats": {"hp": 1}}]}, modmatch.ENEMIES),
                             ("a new item that a chest gives", {"items": [{"id": "pot", "uuid": U % 5, "kind": "consumable", "blank": True, "shop": {"price": 1}}], "loot": {
                                 "chests": [{"stage": "game:stage/00", "chest": 1, "item": "pot", "chance": 50}]}}, modmatch.ITEMS),
                             ("a time limit", {"levels": {"time_limit": True}}, modmatch.LEVELS),
                             ("a script for everybody", {"scripts": kick["scripts"] + [{"id": "world", "lua": "files/world.lua"}]}, modmatch.SCRIPTS)):
        x = must(dict(kick, **part), what, "the same mod with %s" % name)
        check(x["why"] == [what], "... for that part only: %s" % x["why"])


def match():
    tmp = tempfile.mkdtemp(prefix="modrules_")
    try:
        def mod(i, title, m, **kw):
            path = os.path.join(tmp, "%d.hodmod" % i)
            m = dict(m, id="m%d" % i, uuid=U % (30 + i), title=title, version=kw.pop("version", 1))
            pack(path, m, FILES)
            return dict({"id": kw.get("id", m["id"]), "uuid": m["uuid"], "title": title, "version": m["version"], "file": path, "enabled": True,
                         "status": "compatible", "chosen": {}, "builtin": False}, **kw)
        world = change(CHAR, lambda m: m["scripts"].append({"id": "world", "lua": "files/world.lua"}))
        newer = change(world, lambda m: m["items"][1]["set"].update(power=60))
        newer["characters"].append({"id": "game:character/soma", "equips": {"items": ["fire"]}})
        host = [mod(1, "World", world, chosen={"hp": "2"}), mod(2, "Hero", CHAR), mod(3, "Traps", world), mod(4, "New", newer, version=5),
                mod(6, "Gone", world)]
        text = modmatch.fork_text(modrules.mod_rows(host))
        check(len(modmatch.read_text(text)) == 4 and "Hero" not in text, "the host's list holds what must match, not the character")
        check(modrules.plan(text, host)["changes"] == {}, "the same mods: nothing to do")
        mine = [dict(host[0], chosen={"hp": "1"}), dict(host[1], enabled=False), dict(host[2], enabled=False), mod(8, "New", world, version=4, uuid=host[3]["uuid"], id="m4"),
                mod(5, "Extra", world), mod(7, "My hero", CHAR)]
        p = modrules.plan(text, mine)
        check(p["set"] == ["World"] and p["changes"]["m1"] == {"enabled": True, "options": {"hp": "2"}}, "an option set as the host's")
        check(p["on"] == ["Traps"] and p["off"] == ["Extra"] and "m7" not in p["changes"] and "m2" not in p["changes"],
              "one on, one off, characters left alone")
        check([c["title"] for c in p["cant"]] == ["Gone", "New"] and "version 5" in p["cant"][1]["why"],
              "what this PC hasn't got, and another version: %s" % p["cant"])
        after = [dict(m, enabled=p["changes"].get(m["id"], {}).get("enabled", m["enabled"]),
                      chosen=p["changes"].get(m["id"], {}).get("options", m["chosen"])) for m in mine]
        d = modmatch.diff(modmatch.read_text(text), modmatch.read_text(modmatch.fork_text(modrules.mod_rows([m for m in after if m["enabled"]]))))
        check(d["extra"] == [] and d["other"] == ["New"] and d["missing"] == ["Gone"], "after it only those two differ")
        # a mod that gives another mod's weapon to Soma: both must match then, and one Match sets both
        give = {"format_version": 2, "characters": [{"id": "game:character/soma", "equips": {"items": [{"uuid": U % 2, "name": "Blade"}]}}]}
        both = [mod(11, "Hero2", CHAR), mod(12, "Give", give)]
        text2 = modmatch.fork_text(modrules.mod_rows(both))
        p = modrules.plan(text2, [both[0], dict(both[1], enabled=False)])
        check(len(modmatch.read_text(text2)) == 2 and p["on"] == ["Give"] and p["cant"] == [] and p["set"] == [], "... Match: %s" % p)
        p = modrules.plan(text2, [both[0]])
        check([c["title"] for c in p["cant"]] == ["Give", "Hero2"] and "missing ones first" in p["cant"][1]["why"], "... without it here: %s" % p["cant"])
        p = modrules.plan(modmatch.fork_text(modrules.mod_rows([mine[0]])), [mine[0]] + both)
        check(p["off"] == ["Give"], "a character another mod's change made count stays on: %s" % p["off"])
        changed = dict(mine[2])
        changed["file"] = os.path.join(tmp, "x.hodmod")
        pack(changed["file"], dict(world, id="m3", uuid=U % 33, title="Traps", version=1), dict(FILES, **{"files/world.lua": b"-- evil"}))
        p = modrules.plan(modmatch.fork_text(modrules.mod_rows([host[2]])), [changed])
        check(any(c["title"] == "Traps" and "not the host's" in c["why"] for c in p["cant"]), "the same version with other files isn't taken for it")
        try:
            modrules.plan("rubbish", mine)
            check(False, "a damaged list")
        except ValueError:
            check(True, "a damaged list is refused")
        lacking = dict(changed, resources={"sources": [{"id": "rom", "label": "Your ROM", "state": "missing"}]})
        p = modrules.plan(modmatch.fork_text(modrules.mod_rows([host[2]])), [lacking])
        check(any(c["title"] == "Traps" and "Your ROM" in c["why"] for c in p["cant"]), "a missing ROM is named")
        data = os.path.join(tmp, "game")
        os.makedirs(os.path.join(data, "data", "opd"))
        open(os.path.join(data, "data", "opd", "zombie.opd"), "wb").close()
        has = modrules._has_file(data)
        check(has("data/opd/zombie.opd") and has("dlc:02/data/opd/Zombie.opd") and not has("dlc:02/data/opd/blade.opd") and
              modrules._has_file(None)("data/opd/blade.opd"), "which sprite files the game has")
        real = os.path.exists
        os.path.exists = lambda p: real(p) and os.path.basename(p) in os.listdir(os.path.dirname(p))   # (a disk that tells capitals apart)
        try:
            open(os.path.join(data, "data", "opd", "P_FRANK.OPD"), "wb").close()
            check(has("data/opd/p_frank.opd") and not has("data/opd/p_other.opd") and not has("data/none/p.opd"), "... whatever capitals it has on the disk")
        finally:
            os.path.exists = real
        folder = os.path.join(tmp, "HoDMod_40")
        os.makedirs(os.path.join(folder, "data", "player"))
        with open(os.path.join(folder, "data", "player", "weaponset.dat"), "wb") as f:
            f.write(b"rows")
        rows = modrules.pack_rows([{"kind": "mod", "folder": folder, "name": "HoDMod_40", "title": "Pack"},
                                   {"kind": "official", "folder": folder, "name": "x", "title": "DLC"}], lambda p: None)
        check(len(rows) == 1 and rows[0]["title"] == "Pack" and modmatch.read_text(modmatch.fork_text(rows)), "an installed pack with weapons counts")
        mine_ = dict(mine[0], id="hitbox-overlay", builtin=True, file=os.path.join(tmp, "h.hodmod"))
        pack(mine_["file"], dict(world, id="hitbox-overlay"), FILES)
        check(not modrules.rules([mine_])["hitbox-overlay"]["must"] and modrules.rules([dict(mine_, update={"used": True})])["hitbox-overlay"]["must"],
              "a newer version of a tools' own mod that somebody added is looked at")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def shipped():
    """The mods that come with the tools, as they are."""
    folder, out = os.path.join(ROOT, "tools", "modloader", "mods"), {}
    for f in sorted(os.listdir(folder)):
        if f.endswith(".hodmod"):
            z = zipfile.ZipFile(os.path.join(folder, f))
            m = json.loads(z.read("hodmod.json"))
            out[m["id"]] = r(m, {n: z.read(n) for n in z.namelist() if n.startswith("files/")},
                             chosen={o["id"]: o.get("default") for o in m.get("options") or []}, builtin=True)["must"]
    free = {k for k, v in out.items() if not v}
    check(free == {"hitbox-overlay", "pad-message-box", "practice-mode", "sound-heap", "voice-language", "charlotte-jump-kick",
                   "charlotte-triple-jump", "yoko-dive-kick", "nathan", "rusty"}, "of the tools' own mods %s are free" % ", ".join(sorted(free)))


if __name__ == "__main__":
    for t in (format2, fingerprints, format1, hidden, packages, packs, file_text, many, game_characters, match, shipped):
        t()
    print("%d failed" % len(FAILS))
    sys.exit(1 if FAILS else 0)
