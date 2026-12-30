"""Made-up glyph and spell mods for the tests and the Game-sense kit of "100 glyph and spell mods at once"
(tools/modloader/test_skill_mods_100.py, work/skill_mods_100). No mod's own content is in them.

  skill_mod(kind, n)        a format 2 mod: one glyph for Shanoa or one spell for Charlotte, a copy of one of the game's with
                            its own name, description, icon, power and MP; every fourth has a script that means the same in
                            api 1 and 2. values: an api 2 script, which names its item and answers its own cast
  old_mod(kind, n, read)    the same as a format 1 mod, whose script answers its own cast (the only form whose script can do
                            that until OpenHoD has script-values)
  mods(count, read)         `count` mods, glyphs and spells in turn, every fifth pair of format 1 (script, values: skill_mod's)
  folder(mod, root)         the mod as a modder's folder, for `hodtools pack` (modpack.pack)

Every mod has its own name, text, power, MP and one-colour icon, so a test can tell whose row, text or cell it looks at."""
import hashlib
import json
import os

from . import itemslots
from .testmods2 import png, uid

GAME = {"glyph": ("ignis", "grando", "fulgur", "nitesco"),
        "spell": ("nightmare", "heal", "raging-fire", "acidic-bubbles", "ice-needle", "fireball", "thunderbolt", "hellfire")}
HERO = {"glyph": "shanoa", "spell": "charlotte"}
LOG = "skill100"                # (the first word of every line the scripts log)
OLD_EVERY = 5                   # (pair 1, 6, 11, ... is of format 1)
SCRIPT_EVERY = 4
SHEET_FIRST = 60                # (the cell a format 1 icon asks for: the Mod Loader gives it a free one)


def mod_id(kind, n):
    return "%s-%03d" % (kind, n)


def name(kind, n):
    return "%s %03d" % (kind.capitalize(), n)


def color(kind, n):
    """The colour of the mod's icon: 15 bits (5 a channel, what the game's icons hold), another one for every mod."""
    code = 0x2108 + (kind == "spell") * 4096 + n * 7
    return tuple((code >> s & 31) << 3 | 4 for s in (0, 5, 10))


def numbers(kind, n):
    """(power, power at full mastery, MP) of the mod's item."""
    add = 1000 if kind == "spell" else 0
    return 100 + add + n, 2000 + add + n, 1 + n % 60


def description(kind, n, old):
    return "Made by %s%s." % (mod_id(kind, n), " (format 1)" if old else "")


def item_uuid(kind, n):
    return uid(mod_id(kind, n), "item", "skill")


VALUES_LUA = """-- %(mid)s: answers the cast of its own %(kind)s, by name (api 2)
local skill = hod.item("skill")
hod.claim_skill{item = skill, result = "handled"}
hod.on("stage_start", function() hod.log("info", "%(log)s %(mid)s stage api " .. hod.api) end)
hod.on("cast_fire", function(p, e)
  hod.log("info", "%(log)s %(mid)s cast " .. (e.item == skill and 0 or e.item.uuid))
end, {filter = {item = "skill"}})
"""


def skill_mod(kind, n, script=None, values=False):
    """(manifest, files) of format 2 mod n. script: with one (None: every fourth). values: that script is VALUES_LUA."""
    mid = mod_id(kind, n)
    power, most, mp = numbers(kind, n)
    m = {"format": "hodmod", "format_version": 2, "uuid": uid(mid), "id": mid, "version": 1, "title": name(kind, n),
         "author": "Test", "summary": "A test %s." % kind,
         "items": [{"id": "skill", "uuid": item_uuid(kind, n), "kind": kind,
                    "copy_of": "game:%s/%s" % (kind, GAME[kind][n % len(GAME[kind])]),
                    "name": {"en": name(kind, n), "ja": name(kind, n) + " J"}, "description": description(kind, n, False),
                    "icon": "files/icon.png", "set": {"power": power, "power_max": most, "mp": mp}}],
         "characters": [{"id": "game:character/" + HERO[kind], "equips": {"items": ["skill"]}}]}
    files = {"files/icon.png": png(color(kind, n))}
    if n % SCRIPT_EVERY == 0 if script is None else script:
        m["scripts"] = [{"id": "main", "lua": "files/main.lua"}]
        files["files/main.lua"] = (VALUES_LUA % {"mid": mid, "kind": kind, "log": LOG}).encode() if values else (
            'local starts = 0\nhod.on("stage_start", function()\n  starts = starts + 1\n'
            '  hod.log("info", "%s %s stage " .. starts)\nend)\n' % (LOG, mid)).encode()
    return m, files


OLD_LUA = """-- %(mid)s: answers the cast of its own %(kind)s and writes it in the log
local skill = hod.data("items").skill
hod.claim_skill{kind = "%(kind)s", index = skill.index, result = "handled"}
hod.on("stage_start", function() hod.log("info", "%(log)s %(mid)s stage") end)
hod.on("cast_fire", function(p, kind, index)
  hod.log("info", "%(log)s %(mid)s cast " .. (index - skill.index))
end, {filter = {kind = "%(kind)s", index = skill.index}})
"""


def old_mod(kind, n, read):
    """(manifest, files) of format 1 mod n: an item_slots row copied from the game's own table. read(path) -> bytes."""
    from . import resrecipes
    mid, k = mod_id(kind, n), itemslots.KINDS[kind]
    power, most, mp = numbers(kind, n)
    table, sheet = "data/player/%s.dat" % k.set, "data/gimmick/icon/icon00_sub.dds"
    files = {"files/icon.png": png(color(kind, n)),
             "files/behaviour/main.lua": (OLD_LUA % {"mid": mid, "kind": kind, "log": LOG}).encode()}
    params = {"sheet": "sub", "files": {"item_icon.png": "files/icon.png"}, "cell": SHEET_FIRST, "id": "skill"}
    made, _ = resrecipes.made("item-icon-art", params, None, read, files=files)
    sha = lambda b: hashlib.sha256(b).hexdigest()   # noqa: E731
    return {"format": "hodmod", "format_version": 1, "uuid": uid(mid), "id": mid, "version": 1, "title": name(kind, n),
            "author": "Test", "summary": "A test %s." % kind, "needs": ["item-slots", "behaviour", "file-overlay", "sprite-edit"],
            "item_slots": [{"id": "skill", "uuid": item_uuid(kind, n), "kind": kind, "tested_index": k.official,
                            "from": table, "from_sha256": sha(read(table)), "row": 0,
                            "set": [[0x20, "u16", power], [0x22, "u16", most], [0x28, "u16", mp],
                                    [0x32, "u16", {"icon": "skill"}]],
                            "text": {"en": [name(kind, n), description(kind, n, True)]}}],
            "overlays": [{"id": "icon", "target": sheet, "build": {"kind": "item-icon-art", "params": params,
                                                                  "output": "icon00_sub.dds"},
                          "expect_sha256": sha(read(sheet)), "sha256": sha(made["icon00_sub.dds"])}],
            "behaviour": {"api": 1, "families": ["harmonyrecomp"], "scripts": [{"id": "main", "lua": "files/behaviour/main.lua"}],
                          "items": {"skill": {"item": item_uuid(kind, n), "kind": kind}}}}, files


def is_old(n):
    return n % OLD_EVERY == 1


def mods(count, read, script=None, values=False):
    """`count` mods: glyph 1, spell 1, glyph 2, ... script, values: skill_mod's."""
    out = []
    for at in range(count):
        kind, n = ("glyph", "spell")[at % 2], at // 2 + 1
        out.append(old_mod(kind, n, read) if is_old(n) else skill_mod(kind, n, script, values))
    return out


def folder(mod, root):
    """The mod written as a modder's folder under root -> its path."""
    m, files = mod
    top = os.path.join(root, m["id"])
    for rel, data in [("hodmod.json", json.dumps(m, indent=1, ensure_ascii=False).encode("utf-8"))] + sorted(files.items()):
        p = os.path.join(top, *rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(data)
    return top
