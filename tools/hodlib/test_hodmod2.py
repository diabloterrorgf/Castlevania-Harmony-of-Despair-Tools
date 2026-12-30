"""Offline tests of mod format 2's reader (hodlib/hodmod2.py), the game: names (gamenames.py) and the made-up mods
(testmods2.py).

  .venv/Scripts/python.exe -I tools/hodlib/test_hodmod2.py
"""
import copy
import hashlib
import io
import json
import os
import re
import sys
import tempfile
from contextlib import redirect_stdout

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import behaviourmod, gamenames, hodmod, hodmod2, identity, itemslots, recipes, testmods2  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DESIGN = os.path.join(ROOT, "docs", "research", "OPENHOD_100_CHAR_MODS.md")
FAILS = []
# The frozen names: {kind: (how many, the sha256 of those rows)}. NEVER change a row here to make the test pass: mods name
# things by them. After gen_game_names.py ADDED names, print_frozen() gives the new rows.
FROZEN = {
    "weapon": (145, "39646f2530d094da36fee6c7e2bdff9e3d64b925e535e7562705783c22b339fd"),
    "armor": (250, "5a5da2bccbd3a0799ffbc6f8f8e672bd7101ac335a3b567bf191b41143f1e0dd"),
    "subweapon": (20, "a42312e59fca8a0bd69f87a2fa6ea3dc4fa9e6adc2c0d69a647e66050dcf6a44"),
    "soul": (90, "9c0600ae91a1923d1bf3a5ad54094875b7cd75e690a7395428349cfeb03a04fe"),
    "darkmagic": (5, "87ea2153d128dcdc91937c320f4c475d0b71616d8045c3d249e145605f78cb8a"),
    "spell": (26, "687dc47ab2c6158f5956a8dfb8ac4f1ab7381c96393acec32b955e0ed6b456a8"),
    "glyph": (8, "3d91ebe69de81fc89fefcf4acc97b9ac4bdc3c04ed0ea154f7d020e0b1855cff"),
    "spirit": (3, "1393defd59dd31c88bffc1988dfc41ae6badb6bb274ea88b78b16065dd8e7997"),
    "beast": (5, "f1d5d3a3219de28fcc5edd9eee57b1cf9627b14f59ba84fe4a6f2f8ec90e244e"),
    "martial": (11, "6b5563f32ca77b3c02a745c9a68165f18715dea00e2a3b2986b858fba81c3a2e"),
    "consumable": (64, "59ef3dcefd2e143bb0b6400b98c7db2e203486ce17104ea9c5da82e055589949"),
    "special": (12, "1a2c37ad11f733417086d03446b73153ef43cca4be31a8e2c721b9b36986a700"),
    "character": (12, "bab1338501f17702e894d0d750a0ac34c25ad45ea118b536bbebec058007ff6f"),
    "enemy": (97, "1c67683c8f4ff152cfa587c4b183b181697f81f9b56547ab19bc8e51479d0031"),
    "stage": (11, "850cb58ac99c2f748edb29f5911e60a9be5c40a176b771391785c8e1766383a5"),
    "difficulty": (2, "34b7a3e103ad96c514b586bd56720b3539ea0b40b940ca32d2a51b3db4e3743b"),
}


def check(ok, what):
    print("%s  %s" % ("ok  " if ok else "FAIL", what))
    if not ok:
        FAILS.append(what)


def error(m, files=None):
    """(path, message) of the refusal, or (None, None) when it parses."""
    try:
        hodmod2.parse(m, files)
    except hodmod2.Mod2Error as e:
        return e.path, str(e)
    return None, None


def refused(m, path, *words, files=None):
    p, why = error(m, files)
    check(p == path and all(w in why for w in words), "refused: %s" % (why or "NOTHING, expected %s" % path))


def put(m, path, value):
    """A copy of m with the value at a JSON path ("items[0].seat")."""
    m = copy.deepcopy(m)
    at = m
    steps = [int(i) if i else k for k, i in re.findall(r"([^.\[\]]+)|\[(\d+)\]", path)]
    for s in steps[:-1]:
        at = at[s]
    at[steps[-1]] = value
    return m


def frozen_digest(kind, n):
    rows = list(gamenames.names()[kind].values())[:n]
    return hashlib.sha256("\n".join("%s %d %s" % (g.name, g.number, g.uuid) for g in rows).encode()).hexdigest()


def print_frozen():
    for k in gamenames.KINDS:
        n = len(gamenames.names()[k])
        print('    "%s": (%d, "%s"),' % (k, n, frozen_digest(k, n)))


def example():
    """The design's section 2 example with its "..." and its files made real."""
    with open(DESIGN, encoding="utf-8") as f:
        text = f.read()
    raw = re.search(r"## 2\..*?```json\n(.*?)```", text, re.S).group(1)
    m = json.loads(raw)
    m["uuid"] = testmods2.uid("example")
    for e in m["items"] + m["characters"]:
        e["uuid"] = testmods2.uid("example", e["id"])
    files = {f.rstrip("/") + ("/x.bin" if f.endswith("/") else "") for f in re.findall(r'"(files/[^"]+)"', raw)}
    return m, files


def test_example():
    m, files = example()
    p, why = error(m, files)
    check(p == "items[2].copy_of" and "game:soul/bat" in why, "the example's soul isn't a real name: %s" % why)
    m["items"][2]["copy_of"] = "game:soul/bat"
    mod = hodmod2.parse(m, files)
    check([i.id for i in mod.items] == ["boomerang", "red-bag", "grapple"] and mod.missing_art == ("grapple-icon",),
          "the section 2 example parses; the art recipe it doesn't show is noted")
    it = mod.item("boomerang")
    check([(v.name, v.offset, v.value) for v in it.values] == [("attack", 0x20, 40), ("attack_max", 0x22, 40)] and
          it.shop == {"price": 500, "class": 1} and it.art == hodmod2.Asset("folder", path="files/art/boomerang/"),
          "its weapon: attack, price, art folder")
    c = mod.character("hero")
    check(c.host == hodmod2.Ref("game", "character", "simon", identity.official("character", 10), 10) and
          c.start["special"].uuid == mod.item("grapple").uuid and c.stats == {"hp": 400}, "its character: host, start, stats")
    check(mod.chests[0].stage.name == "00-03" and mod.chests[0].difficulty == "hard" and
          mod.drops[0].enemy.uuid == identity.official("enemy", 2), "its loot: stage, difficulty, enemy")
    refused(dict(m, art=[]), "items[2].icon.art", "no art recipe 'grapple-icon'")
    refused(m, "items[0].icon", "no file files/icons/boomerang.png", files=files - {"files/icons/boomerang.png"})


def test_number_fields():
    m, _files = testmods2.rusty(1)
    everywhere = dict(hodmod2.NUMBER_FIELDS)
    for key, advice in everywhere.items():
        for at in ("items[1]", "characters[0]"):
            refused(put(m, "%s.%s" % (at, key), 7), "%s.%s" % (at, key), "no slot numbers (7 here)", advice)
    for key, why in hodmod2.OLD_BLOCKS.items():
        refused(put(m, key, []), key, why)
    refused(put(m, "loot", {"chests": [{"pools": [1, 2], "package": 3}]}), "loot.chests[0].package", "no slot numbers")
    for path, value, words in (
            ("items[0].icon", 120, "icon"), ("items[0].art", 251, "files/<folder>/"), ("items[0].name", 0x3C, "text itself"),
            ("items[0].characters", [{"character": "x"}], "equips"), ("characters[0].name", 5, "text itself"),
            ("characters[0].title", 0x70000, "text itself"), ("items[0].package", 17, "one package"),
            ("items[0].icon", {"sheet": "weapon", "cell": 120}, "16x16"),
            ("characters[0].start.main_hand", {"item": "whip", "as": "id"}, "item's id itself")):
        p, why = error(put(m, path, value))
        check(p is not None and p.startswith(path) and words in why, "refused: %s" % why)
    for path, value in (("characters[0].start.main_hand", 0x33), ("characters[0].start.main_hand", "0x60f"),
                        ("characters[0].skill_list[0]", 1571), ("characters[0].equips.items[0]", "1571")):
        refused(put(m, path, value), path, "no slot numbers", "by its name")
    refused(put(m, "loot", {"drops": [{"enemy": 88, "item": "whip", "chance": 1}]}), "loot.drops[0].enemy", "no slot numbers")
    refused(put(m, "loot", {"chests": [{"stage": 8, "chest": "boss", "item": "whip", "chance": 1}]}), "loot.chests[0].stage",
            "no slot numbers")
    refused(put(m, "art", [{"id": "a", "kind": "rom-icon", "params": {"rom": "X", "icons": [{"cell": 81, "icon": 4}]}}]),
            "art[0].params.icons[0].cell", "no slot numbers")
    check(error(put(m, "art", [{"id": "a", "kind": "rom-icon", "params": {"rom": "X", "icons": [{"icon": 4, "index": 1}]}}]))
          == (None, None), "an art recipe's places in its own source stay numbers")
    bad = put(put(m, "items[0].seat", 12), "characters[0].package", 18)
    check([p for p, _w in hodmod2.number_fields(bad)] == ["items[0].seat", "characters[0].package"] and
          "1 more: characters[0].package" in error(bad)[1], "every number field is found, and the message counts them")


def test_values():
    m, _files = testmods2.rusty(1)
    for path, value, words in (
            ({"atack": 1}, "items[0].set.atack", "did you mean attack?"), ({"price": 5}, "items[0].set.price", '"shop"'),
            ({"+0x200": ["u16", 1]}, "items[0].set.+0x200", "own bytes"), ({"0x2": ["u16", 1]}, "items[0].set.0x2", "own bytes"),
            ({"+0x9A": ["u8", 1]}, "items[0].set.+0x9A", "own bytes"),
            ({"+0x3C": ["u32", 1]}, "items[0].set.+0x3C", "its text"), ({"+0x30": ["u16", 1]}, "items[0].set.+0x30", "its icon"),
            ({"+0x2F": ["u16", 1]}, "items[0].set.+0x2F", "its icon"), ({"+0x78": ["u32", 1]}, "items[0].set.+0x78", "its art"),
            ({"+0x38": ["u32", 1]}, "items[0].set.+0x38", "equips"), ({"+0x96": ["u16", 1]}, "items[0].set.+0x96", "shop class"),
            ({"+0x34": ["u32", 1]}, "items[0].set.+0x34", "its price"), ({"+0x04": ["u16", 1]}, "items[0].set.+0x04", "chest pool"),
            ({"+0x21": ["u8", 1]}, "items[0].set.+0x21", 'write "attack"'), ({"+0x10": 5}, "items[0].set.+0x10", "[type, number]"),
            ({"+0x2A": ["u16", 70000]}, "items[0].set.+0x2A", "whole number"), ({"attack": 1.5}, "items[0].set.attack", "whole"),
            ({"element": "water"}, "items[0].set.element", "lightning"),
            ({"+0x10": ["u16", 1], "+0x11": ["u8", 1]}, "items[0].set.+0x11", "overlaps"),
            ([[0x20, "u16", 1]], "items[0].set", "an object")):
        refused(put(m, "items[0].set", path), value, words)
    for g in (True, False):
        check(hodmod2.parse(put(m, "items[0].glyph", g)).items[0].glyph is g, "a weapon's glyph: %s" % g)
    check(hodmod2.parse(m).items[0].glyph is None, "no glyph key: none")
    refused(put(m, "items[0].glyph", 1), "items[0]", "true or false")
    v = hodmod2.parse(put(m, "items[0].set", {"attack": -3, "attack_max": 9, "element": ["fire", "slash"],
                                              "+0x10": ["u16", 200]})).items[0].values
    check([(x.name, x.offset, x.value, x.mask) for x in v] == [
        ("attack", 0x20, 0xFFFD, None), ("attack_max", 0x22, 9, None), ("element", 0x0E, 9, hodmod2._ELEMENT_MASK),
        ("", 0x10, 200, None)], "row values: signed, at full mastery, element bits, by offset")
    for kind, named in hodmod2.VALUES.items():   # (no name over another one or over the loader's own fields)
        k, used, clash = itemslots.KINDS[kind], {}, []
        spans = [(n, a, a + 2) for n, (a, _t) in named.items()] + [(w, a, b) for a, b, w in hodmod2._reserved(kind)]
        for n, a, b in spans:
            for at in range(a, b):
                if at in used or not 4 <= at < k.size + 4:
                    clash.append((n, used.get(at)))
                used[at] = n
        check(not clash, "%s: its named values and the loader's fields don't overlap %s" % (kind, clash or ""))
    check(set(hodmod2.VALUES) == set(itemslots.KINDS) == set(hodmod2.ICON_AT) == set(gamenames.ITEM_KINDS),
          "every item kind has its values, icon field and game names")
    check(all(recipes.TYPES[x.type] for x in v), "row value types are the recipes' types")


def test_items():
    m, _files = testmods2.rusty(1)
    soul = {"id": "s", "uuid": testmods2.uid("s"), "kind": "soul", "blank": True, "name": "S"}
    refused(dict(m, items=m["items"] + [dict(soul, shop={"price": 1})]), "items[5]", "the game never sells souls")
    refused(dict(m, items=m["items"] + [dict(soul, copy_of="game:soul/bat")]), "items[5]", "needs one of")
    refused(put(m, "items[0].copy_of", "game:soul/bat"), "items[0].copy_of", "takes a weapon")
    refused(put(m, "items[0].copy_of", "bomb"), "items[0].copy_of", "game:weapon/<name>")
    refused(put(m, "items[1].id", "whip"), "items[1].id", "used twice")
    refused(put(m, "items[1].id", "1571"), "items[1].id", "not only digits")
    refused(put(m, "items[1].uuid", m["items"][0]["uuid"]), "items[1].uuid", "items[0] has this uuid")
    refused(put(m, "items[1].uuid", m["uuid"]), "items[1].uuid", "the mod has this uuid")
    refused(put(m, "items[1].uuid", identity.official("item", 0x33)), "items[1].uuid", "game:weapon/death-scythe")
    refused(put(m, "items[0].descripton", ""), "items[0].descripton", "did you mean description?")
    refused(put(m, "items[0].name", {"ja": "x"}), "items[0].name", "with en")
    refused(put(m, "items[0].name", "x" * 1024), "items[0].name", "1023 bytes")
    refused(put(m, "items[0].icon", "files/icons/whip.dds"), "items[0].icon", ".png")
    refused(put(m, "items[0].icon", "files/../x.png"), "items[0].icon", "a file of the mod")
    refused(put(m, "items[1].art", "game:weapon/axe"), "items[1].art", "only a weapon")
    it = hodmod2.parse(put(put(m, "items[0].art", "game:weapon/axe"), "items[0].icon", "game:soul/bat")).items[0]
    check(it.art.source == it.icon.source == "game" and it.icon.ref.kind == "soul", "a game weapon's art, a game item's icon")
    check(it.name.get("ja") == "Whip 01" and hodmod2.parse(m).items[1].name.get("ja") == "Bomb 01 J", "text per language")
    many = [dict(soul, id="s-%d" % i, uuid=testmods2.uid("many", str(i))) for i in range(1025)]
    bare = {k: m[k] for k in ("format", "format_version", "uuid", "id")}
    check(len(hodmod2.parse(dict(bare, items=many[:1024])).items) == 1024, "1,024 items in one mod")
    refused(dict(bare, items=many), "items", "at most 1024 (1025 here)")
    refused(dict(bare, items=[dict(i, kind="martial") for i in many[:90]]), "items", "89 martial arts")


def test_characters():
    m, _files = testmods2.nathan(1)
    many = [dict(m["characters"][0], id="c-%d" % i, uuid=testmods2.uid("c", str(i))) for i in range(20)]
    check(len(hodmod2.parse(dict(m, characters=many)).characters) == 20, "20 characters in one mod")
    for path, value, words in (
            ("characters[0].start", {"8": "card-01"}, "slot 8 is skill"), ("characters[0].host", "simone", "game:character/simon"),
            ("characters[0].start", {"skill": "card-01"}, "goes in special"), ("characters[0].start", {"item": "tackle"}, "martial"),
            ("characters[0].stats", {"hp": 0}, "from 1 to 9999"), ("characters[0].scripts", ["heroo"], "did you mean hero?"),
            ("characters[0].slot_icons", {"skill": "files/a.png"}, "enchanted"),
            ("characters[0].menu_boxes", {"hat": [0, 0, 1, 1]}, "panel"), ("characters[0].menu_boxes", {"panel": [0, 0, 1]}, "left, top"),
            ("characters[0].menu_boxes", {"panel": [0.5, 0, 0.4, 1]}, "left, top"), ("characters[0].menu_boxes", {"panel": [0, 0, 1, 1.5]}, "left, top"),
            ("characters[0].menu_boxes", {"face": [0, 0, 1, 1]}, "face"), ("characters[0].hud_icon", {"portrait": [0, 0, 1]}, "left, top"),
            ("characters[0].hud_icon", {"portrait": [0, 0, 1, 1], "x": 1}, "x"), ("characters[0].hud_icon", {}, "portrait"),
            ("characters[0].hud_icon", [0, 0, 1, 1], "hud_icon"),
            ("characters[0].hud_icon", "files/icons/whip.dds", ".png"),
            ("characters[0].equips.like", "soma", "a character of the game"), ("characters[0].equips.kinds", ["sword"], "weapon"),
            ("characters[0].motions", "files/a.lua", ".json")):
        p, why = error(put(m, path, value))
        check(p is not None and p.startswith(path) and words in why, "refused: %s" % why)
    al = {"id": "game:character/alucard", "equips": {"items": ["card-11"], "rows": ["enchanted"]}, "scripts": ["hero"]}
    mod = hodmod2.parse(dict(m, characters=m["characters"] + [al]))
    check(len(mod.characters) == 1 and mod.character_changes[0].character.number == 2 and
          mod.character_changes[0].equips.rows == ("enchanted",), "what a mod adds to a game character")
    refused(dict(m, characters=[dict(al, body="files/x/")]), "characters[0].body", "no such key")
    refused(dict(m, characters=[al, al]), "characters[1].id", "used twice")


def test_art_recipes():
    m, files = testmods2.rusty(1)
    c = dict(m["characters"][0])
    c.pop("growth", None)
    c.pop("hud_icon", None)
    c.pop("menu_boxes", None)
    crop = {"files": {"portrait.png": "files/icons/whip.png"}}
    for recipe, ok in (({"kind": "character-menu-art", "params": crop}, True), ({"kind": "nathan-menu-art", "params": {}}, True),
                       ({"kind": "nathan-menu-art", "params": {}, "output": "chara_SEL.dds"}, False), ({"kind": "rom-sprite", "params": {}}, False)):
        x = dict(m, art=[dict(recipe, id="menu")], characters=[dict(c, menu_art={"art": "menu"})])
        if ok:
            hodmod2.parse(x, files)
            check(True, "%s makes the HUD's head: no hud_icon needed" % recipe["kind"])
        else:
            refused(x, "characters[0].hud_icon", "every character defines its head", files=files)
    src = {"s": {"format": "dxlib-cells", "file": "data/a.png", "cell": [96, 96]}}
    check(hodmod2.number_fields({"art": [{"id": "a", "kind": "rom-sprite", "params": {"sources": src}}]}) == [],
          "a source's picture size (cell) is no slot number")
    check(hodmod2.number_fields({"art": [{"id": "a", "kind": "rom-weapon", "params": {"slot": 4}}]}) == [],
          "rom-weapon: the slot of the disc's weapon file")
    for kind, key in (("rom-sprite", "slot"), ("rom-weapon", "sprite_id"), ("rom-weapon", "package")):
        got = hodmod2.number_fields({"art": [{"id": "a", "kind": kind, "params": {key: 4}}]})
        check([p for p, _w in got] == ["art[0].params." + key], "%s: %s is still refused" % (kind, key))
    refused(dict(m, characters=[dict(c, hud_icon="files/icons/whip.png", skill_list=["game:weapon/vampire-killer"])]),
            "characters[0].skill_list[0]", "is a weapon, and a skill list takes", files=files | {"files/icons/whip.png"} if isinstance(files, set)
            else tuple(files) + ("files/icons/whip.png",))
    many = [{"id": "s%d" % i, "lua": "files/s.lua"} for i in range(100)]
    check(len(hodmod2.parse(dict(m, scripts=m["scripts"] + many), set(files) | {"files/s.lua"}).scripts) == len(m["scripts"]) + 100,
          "100 more scripts (an engine without mod-counts-grow: behaviourmod.count_needs)")
    hodmod2.parse(dict({k: v for k, v in m.items()}, _note="mine"), files)
    check(True, "a top-level key with an underscore is the author's note")


def test_hud_icon(m, files):
    """Every character defines its head in the HUD; a finished g_face.dds does too."""
    def why(drop=(), more=(), **keys):
        c = {k: v for k, v in dict(m["characters"][0], **keys).items() if k not in drop}
        try:
            return hodmod2.parse(dict(m, characters=[c]), tuple(files) + tuple(more)).characters[0].hud_icon
        except hodmod2.Mod2Error as e:
            return str(e)
    for drop in (("hud_icon",), ("hud_icon", "menu_art", "menu_boxes")):
        got = why(drop)
        check(isinstance(got, str) and "hud_icon" in got and "every character defines its head" in got and '"portrait"' in got, "no hud_icon: %s" % got)
    check(why() == (0.3375, 0.1, 0.6625, 0.3167), "hud_icon: a part of the portrait")
    check(why(more=("files/me.png",), hud_icon="files/me.png") == "files/me.png", "hud_icon: a picture")
    check(why(("menu_art", "menu_boxes"), ("files/me.png",), hud_icon="files/me.png") == "files/me.png", "hud_icon: a picture, no menu_art")
    check("no file files/none.png" in str(why(hud_icon="files/none.png")), "hud_icon: a picture that isn't in the mod")
    check("needs a portrait" in str(why(("menu_art", "menu_boxes"))), "hud_icon: a part of no portrait")
    check(why(("hud_icon",), ("files/ready/G_face.dds",), menu_art="files/ready/") is None, "the finished g_face.dds is the head")


def test_builder_keys():
    """What the Character Builder writes: moves, mechanics, the record, voices, data and sounds."""
    m, files = testmods2.moves(1)
    mod = hodmod2.parse(m, files)
    c, = mod.characters
    check(c.move == {"walk_speed": 1.5, "air_jumps_max": 2} and c.native_off == ("whip",) and c.empty == ("head",) and
          "head" not in c.start and c.fixed_slots == ("main_hand",) and c.stats["mp"] == 0, "moves, an empty slot, a fixed slot, MP 0")
    check(c.growth == "owned" and [str(r) for r in c.skill_list] == ["bomb", "game:armor/leather-plate"], "a growth list of any kind")
    check(c.mechanics == ({"from": hodmod2.Ref("game", "character", "shanoa", identity.official("character", 6), 6),
                           "group": "magnes"},) and all(b["from"].name == "shanoa" for b in c.borrow), "who a move comes from, by name")
    check(mod.needs_features == ("char-mechanics",), "mechanics ask for their OpenHoD feature by themselves")
    check(c.layout["sets"] == 2 and c.layout["character"] == c.uuid and c.layout["groups"][0]["title"]["ja"] == "Cards", "its slots")
    check(mod.data == {"moves": "files/moves.json", "motions-1": "files/more.json"} and mod.sounds == (hodmod2.Sound("voice", "lines"),) and
          c.select_voice == hodmod2.Asset("art", art="lines") and not c.no_voice, "data, a sound bank, a select voice")
    check(mod.charparts["weapon"] == {"index": 200}, "the Builder's own parts are kept as they are")
    boxed = hodmod2.parse(put(m, "characters[0].menu_boxes", {"panel": [0.25, 0, 0.75, 0.5]}), files).characters[0]
    check(boxed.menu_boxes == {"panel": [0.25, 0, 0.75, 0.5]}, "menu_boxes: one box alone")
    test_hud_icon(m, files)
    silent = hodmod2.parse(put(m, "characters[0].voice", False), files).characters[0]
    check(silent.no_voice and silent.voice is None, "a character with no voice")
    none = hodmod2.parse(put(m, "characters[0].growth", {"by": "none"}), files).characters[0]
    check(none.growth == "none" and none.skill_list == () and hodmod2.parse(testmods2.rusty(1)[0]).characters[0].growth is None,
          "an empty growth list isn't the same as none given")
    five = [dict(m["characters"][0]["borrow"][0], name="b%d" % i) for i in range(5)]
    plain = put(put(m, "characters[0].mechanics", []), "characters[0].borrow", five[:4])
    check(hodmod2.parse(plain, files).needs_features == () and
          hodmod2.parse(put(plain, "characters[0].borrow", five), files).needs_features == ("char-mechanics",),
          "more than 4 borrowed moves ask for it too")
    first = m["characters"][0]
    lots = {"held": [{"state": i} for i in range(300)], "hurt": [{"kind": i} for i in range(65)], "states": ["s-%d" % i for i in range(65)],
            "borrow": [dict(first["borrow"][0], name="b%d" % i) for i in range(65)], "mechanics": [dict(first["mechanics"][0]) for _ in range(65)]}
    for key, v in lots.items():
        got = getattr(hodmod2.parse(put(m, "characters[0]." + key, v), files).characters[0], key)
        check(len(got) == len(v), "no count of its own for %s (%d)" % (key, len(got)))
    reads, real = [], behaviourmod.host_template
    behaviourmod.host_template = lambda name: reads.append(name) or real(name)
    try:
        same = [{"from": "shanoa", "group": "magnes"}] * 5000
        behaviourmod.casts_used(same)
        behaviourmod.arts_used(same)
        used = len(reads)
        try:
            behaviourmod.check_mechanics(same, real("simon"))
            check(False, "one group 5,000 times")
        except behaviourmod.BehaviourError:
            pass
    finally:
        behaviourmod.host_template = real
    check(used == 2 and reads.count("shanoa") == 3, "a long mechanics list reads each donor once a pass (%r)" % reads[:9])
    for path, value, where, words in (
            ("characters[0].borrow[0].from", 6, "", "such as"), ("characters[0].borrow[0].from", "dracula", "", "no character"),
            ("characters[0].move", [1], "", "an object"), ("characters[0].native_off", [3], "[0]", "group"),
            ("characters[0].growth.by", "both", "", "none, owned, mastery"),
            ("characters[0].growth", {"by": "mastery", "items": ["game:armor/leather-plate"]}, ".items[0]", "have mastery"),
            ("characters[0].skill_list", ["bomb"], None, "one of"), ("characters[0].fixed_slots", ["0"], "[0]", "slot 0 is main_hand"),
            ("characters[0].equips", {"rows": ["main_hand"]}, None, "lets the player change it"),
            ("characters[0].layout", {"sets": 65536}, "", "skill sets"), ("characters[0].layout.character", "x", None, "an object"),
            ("characters[0].select_voice", "files/sound/hero/", "", "art recipe"), ("characters[0].scripts", [], None, 'with "scripts"'),
            ("sounds[0].art", "nobody", "", "no art recipe"), ("data.moves", "files/hero.lua", "", ".json"),
            ("data.items", "files/moves.json", "", "another name"), ("data.Moves", "files/moves.json", "", "a name"),
            ("charparts", 3, "", "an object"), ("characters[0].stats.hp", 0, "", "from 1")):
        p, why = error(put(m, path, value), files)
        check(p is not None and (where is None or p == path + where) and words in why, "refused: %s" % why)
    bare = {k: v for k, v in m.items() if k != "scripts"}
    bare["characters"] = [{k: v for k, v in m["characters"][0].items() if k not in hodmod2.SCRIPT_KEYS + ("scripts",)}]
    refused(bare, "data", "only scripts use it", files=files)


def test_refs():
    m, _files = testmods2.nathan(1)
    other = testmods2.uid("rusty-01", "item", "whip")

    def main_hand(v):
        return hodmod2.parse(put(m, "characters[0].start.main_hand", v)).characters[0].start["main_hand"]
    refused(put(m, "characters[0].start.main_hand", "hunter-wip"), "characters[0].start.main_hand", "did you mean hunter-whip?")
    refused(put(m, "characters[0].start.main_hand", "confodere"), "characters[0].start.main_hand",
            "did you mean game:weapon/confodere?")
    refused(put(m, "characters[0].start.main_hand", "game:weapon/confoder"), "characters[0].start.main_hand",
            "did you mean game:weapon/confodere")
    refused(put(m, "characters[0].start.main_hand", "game:soul/confodere"), "characters[0].start.main_hand",
            "game:weapon/confodere")
    refused(put(m, "characters[0].start.main_hand", "game:sword/x"), "characters[0].start.main_hand", "no kind 'sword'")
    refused(put(m, "characters[0].start.main_hand", "game:enemy/bat"), "characters[0].start.main_hand", "takes an item")
    check(main_hand("game:weapon/confodere") == hodmod2.Ref("game", "weapon", "confodere", identity.official("item", 0x42),
                                                            0x42), "a game name")
    check(main_hand(other.upper()) == hodmod2.Ref("mod", None, "", other), "another mod's item by uuid")
    check(main_hand({"uuid": other, "name": "Whip"}).name == "Whip", "a uuid with a name for messages")
    check(main_hand(m["items"][0]["uuid"]) == main_hand("hunter-whip"), "this mod's own item by uuid is the local one")
    check(main_hand(identity.official("item", 0x42)) == main_hand("game:weapon/confodere"), "a game item by uuid")
    renamed = json.loads(json.dumps(m).replace('"hunter-whip"', '"old-whip"'))
    check(hodmod2.parse(renamed).characters[0].start["main_hand"].uuid == main_hand("hunter-whip").uuid,
          "a renamed item keeps its identity")


def test_loot():
    m, _files = testmods2.nathan(1)
    c = {"stage": "game:stage/00-03", "chest": 2, "item": "card-01", "chance": 3}
    for bad, path, words in (
            (dict(c, chance=0), "chance", "percentage"), (dict(c, chance=float("nan")), "chance", "percentage"),
            (dict(c, chest=0), "chest", "boss"), (dict(c, difficulty="easy"), "difficulty", "normal or hard"),
            (dict(c, stage="game:stage/00-06"), "stage", "no stage"), (dict(c, remove=True), "chance", "no chance"),
            (dict(c, item="card-99"), "item", "no item")):
        refused(dict(m, loot={"chests": [bad]}), "loot.chests[0].%s" % path, words)
    r = dict(c, item="game:weapon/axe", remove=True, difficulty="game:difficulty/normal")
    del r["chance"]
    got = hodmod2.parse(dict(m, loot={"chests": [c, r]})).chests
    check(got[0].difficulty is None and got[0].chance == 3.0 and got[1].remove and got[1].difficulty == "normal",
          "a chest by place, on both difficulties, and an item taken out")


def test_names():
    total = 0
    for k in gamenames.KINDS:
        n, digest = FROZEN.get(k, (0, ""))
        have = gamenames.names()[k]
        total += len(have)
        check(0 < n <= len(have) and frozen_digest(k, n) == digest, "game:%s names are the frozen ones (%d, %d now)" % (
            k, n, len(have)))
        check(all(re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", x) for x in have) and len({g.number for g in have.values()}) ==
              len(have), "game:%s names are well formed, one per thing" % k)
    for k, spec in itemslots.KINDS.items():
        check(sorted(g.number for g in gamenames.names()[k].values()) == list(range(spec.base, spec.base + spec.official)),
              "every official %s has a name" % k)
    check(len(gamenames._uuids()) == total, "no two names share a uuid")
    check(gamenames.find("weapon", "vampire-killer-2").title == "Vampire Killer", "the second of one name gets -2")
    check(gamenames.slug("Witch's Hat") == "witchs-hat" and gamenames.slug("Canel\u00e9") == "canele", "slugs")
    from hodlib import gen_game_names as g
    have = {"weapon": [["kept", 51, "Kept"]]}
    rows = dict({k: [] for k in gamenames.KINDS}, weapon=[(51, "New Name", ""), (52, "Kept", "")])
    check(g.complete(have, rows)["weapon"] == [["kept", 51, "Kept"], ["kept-2", 52, "Kept"]],
          "the generator keeps a name that is there and adds the missing one at the end")
    b = io.StringIO()
    with redirect_stdout(b):
        r, none = gamenames.main(["vampire", "killer"]), gamenames.main(["zzz"])
    check(r == 0 and none == 1 and "game:weapon/vampire-killer-2" in b.getvalue(), "hodtools names finds and says when not")


def test_fork_names():
    """kinds\\game_names.txt (OpenHoD's bh_values.h game_names_parse): its first line, every name once, in byte order."""
    lines = gamenames.fork_text().splitlines()
    rows = [ln.split(" ") for ln in lines[1:]]
    keys = [r[0].encode("ascii") for r in rows]
    check(lines[0] == "gamenames 1" and len(rows) == sum(len(d) for d in gamenames.names().values()), "every game: name")
    check(keys == sorted(set(keys)), "sorted by bytes, each once")
    check(all(len(r) == 2 and identity.parse(r[1]) == r[1] and gamenames.find(*r[0].split("/")).uuid == r[1] for r in rows),
          "each with its UUID, lower case")


def test_slot_names():
    """The engine's slot names (bh_values_api.h kSlotNames) are hodmod2's, in the same order."""
    with open(os.path.join(ROOT, "tools", "hodproxy", "behaviour", "bh_values_api.h"), encoding="utf-8") as f:
        m = re.search(r"kSlotNames\[\] = \{(.*?)\};", f.read(), re.S)
    check(bool(m) and tuple(re.findall(r'"(\w+)"', m.group(1))) == hodmod2.SLOTS, "the engine's slot names are the mod format's")


def test_hundred():
    mods = testmods2.hundred()
    parsed = [hodmod2.parse(m, files) for m, files in mods]
    check(max(len(f) + 1 for _m, f in mods) <= hodmod.MAX_ENTRIES, "each fits in a .hodmod")
    check(len(parsed) == 100 and not any(hodmod2.number_fields(m) for m, _f in mods), "100 mods parse, with no slot number")
    count = {k: sum(i.kind == k for p in parsed for i in p.items) for k in ("weapon", "subweapon", "soul", "martial")}
    check(count == {"weapon": 150, "subweapon": 200, "soul": 1000, "martial": 50}, "their items: %s" % count)
    uuids = [u for p in parsed for u in [p.uuid] + [i.uuid for i in p.items] + [c.uuid for c in p.characters]]
    check(len(set(uuids)) == len(uuids), "every uuid is its own")
    check(parsed == [hodmod2.parse(*x) for x in testmods2.hundred()], "the same manifest gives the same Mod")


def test_hodmod():
    """Format 2 through format 1's door."""
    m, files = testmods2.rusty(1)

    def why(manifest, fs=files):
        try:
            hodmod.Patch(testmods2.pack(manifest, fs))
        except hodmod.PatchError as e:
            return e
        return None
    p = hodmod.Patch(testmods2.pack(m, files))
    check(p.id == "rusty-01" and p.uuid == m["uuid"] and p.m["mod2"] == hodmod2.parse(m, files), "a good one is read")
    e = why(put(m, "items[0].seat", 12))
    check(str(e).startswith("hodmod.json items[0].seat: "), "a bad one: %s" % e)
    e = why(m, {k: v for k, v in files.items() if k != "files/hero.lua"})
    check("scripts[0].lua" in str(e), "a missing file: %s" % e)
    check("made for a newer Mod Loader" in str(why(dict(m, format_version=3))), "format 3 is still a newer tool's")
    check("not a supported" in str(why(dict(m, format_version="2"))), "a format_version that isn't a number")


def test_loader():
    """The Mod Loader meeting a format 2 mod: listed as one that can't be on, never a crash (test_mod2check.py
    has the rest)."""
    from modloader import hodmods
    from hodlib import identity as idn, modview
    good = testmods2.pack(*testmods2.rusty(1))
    with tempfile.TemporaryDirectory(prefix="hodmod2_") as tmp:
        mods_dir, store = os.path.join(tmp, "mods"), {"hodmods.json": {"rusty-01": {"enabled": True, "order": 0}}}
        os.makedirs(mods_dir)
        os.makedirs(os.path.join(tmp, "game"))
        with open(os.path.join(mods_dir, "rusty.hodmod"), "wb") as f:
            f.write(good)
        m = hodmods.Mods(mods_dir, os.path.join(tmp, "data"), lambda n, d: store.get(n, d), store.__setitem__,
                         lambda c: os.path.join(tmp, "game"), lambda c: tmp, lambda c: [])
        m.fork_serves_files, m.fork_has = lambda cfg: True, lambda cfg, name: name == "char-modules"   # (today's OpenHoD)
        mods, stack = m.scan({"exe": "game.exe", "content_root": tmp})
        check(len(mods) == 1 and mods[0]["status"] == "incompatible" and mods[0]["enabled"] and not m.active(mods) and
              "not supported by this build yet" in mods[0]["reason"], "in the list: %s" % [x.get("reason") for x in mods])
        check(not stack.slots.at and not stack.seats.owner and not stack.data, "it takes no number, character or file")
        check([p.id for p in m.patches()] == ["rusty-01"] and m.patch_of("rusty-01") is not None, "the loader's other readers know it")
        os.remove(os.path.join(mods_dir, "rusty.hodmod"))
        check(m.add(good, "rusty.hodmod")["id"] == "rusty-01", "Add takes it")
        check(len(idn.hodmod_uuids(testmods2.rusty(1)[0])) == 1, "identity reads its manifest")
        check(modview.meta_of(testmods2.rusty(1)[0])["format"] == "hodmod 2", "the mod viewer shows its header")


def test_review():
    """Bad input is always a Mod2Error (review round 1)."""
    import copy
    m0, files = testmods2.rusty(1)[0], None
    def no(what, change, files=None):
        m = copy.deepcopy(m0)
        change(m)
        try:
            hodmod2.parse(m, files)
            check(False, "refused: " + what)
        except hodmod2.Mod2Error as e:
            check(True, "refused: %s (%s)" % (what, e))
    for t in (["u16"], {}, {"a": 1}, None, 5):
        no("offset type %r" % (t,), lambda m: m["items"][0].__setitem__("set", {"+0x10": [t, 1]}))
    for s in ("\u00b2", "\u2460", "9" * 5000):
        no("slot %.8r" % s, lambda m: m["characters"][0].__setitem__("equips", {"rows": [s]}))
    for params in ({"slot": "0x40100001"}, {"cell2": 4}, {"set": {"cell": 9}}, {"x": [{"stats": {"sheet": 1}}]}):
        no("recipe params %r" % params, lambda m: m.__setitem__("art", [{"id": "a", "kind": "rom-icon", "params": params}]))
    for f in ("files/icons/whip.png:s.png", "files/con/a.png", "files/nul.png", "files/a /b.png", "files/a./b.png", "files/a?.png"):
        no("file %s" % f, lambda m: m["items"][0].__setitem__("icon", f))
    no("names that differ only in case", lambda m: None, ["files/icons/Whip.png", "files/icons/whip.png"])
    deep = {}
    for _ in range(3000):
        deep = {"x": deep}
    try:
        hodmod2.parse(dict(m0, items=[deep]))
        check(False, "deep nesting")
    except hodmod2.Mod2Error as e:
        check("nested too deep" in str(e), "deep nesting: %s" % e)


if __name__ == "__main__":
    if "--print-frozen" in sys.argv:
        print_frozen()
        sys.exit(0)
    for t in (test_example, test_number_fields, test_values, test_items, test_characters, test_builder_keys, test_art_recipes, test_refs, test_loot, test_names, test_fork_names,
              test_slot_names,
              test_hundred, test_hodmod, test_loader, test_review):
        t()
    print("\n%s" % ("all passed" if not FAILS else "%d FAILED" % len(FAILS)))
    sys.exit(1 if FAILS else 0)
