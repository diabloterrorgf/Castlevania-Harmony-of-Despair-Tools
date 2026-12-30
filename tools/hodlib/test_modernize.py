"""Offline tests of `hodtools modernize` (hodlib/modernize.py and its parts): a made-up format 1 mod for each construct, what the
converted manifest says, what is left for the author, and that nothing is lost without a word.

  py -3 -I tools/hodlib/test_modernize.py            (the checks on the game's own rows and stages skip without its files)
"""
import base64
import contextlib
import copy
import hashlib
import io
import json
import os
import shutil
import struct
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import (gamenames, hodmod, hodmod2, identity, itemslots, mod2check, modernize, modernize_chars, modernize_items,  # noqa: E402
                    modpack, nathan_menu_art, recipes, shareditems, sharedpack, testmods2)

FAILS = []
uid = testmods2.uid
MOD, SHA = uid("mz"), "0" * 64
BUILDS = [{"name": "harmonyrecomp-v0.6.0", "family": "harmonyrecomp", "tested": False}]
FIXTURE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "charhost", "builder_format1.json")


def check(ok, what):
    print("%s  %s" % ("ok  " if ok else "FAIL", what))
    if not ok:
        FAILS.append(what)


# ------------------------------------------------------------------ made-up mods
def mod(needs, **kw):
    return dict({"format": "hodmod", "format_version": 1, "uuid": MOD, "id": "mz", "version": 3, "title": "Made up", "author": "Test",
                 "online": "safe", "needs": needs}, **kw)


def item(n, kind, index, text=None, **kw):
    return dict({"id": n, "uuid": uid("mz", n), "kind": kind, "tested_index": index,
                 "text": text or {"en": [n.capitalize(), "About " + n]}}, **kw)


def copied(n, kind, index, row, **kw):
    table = "data/player/%s.dat" % itemslots.KINDS[kind].set
    return item(n, kind, index, **dict({"from": table, "from_sha256": SHA, "row": row}, **kw))


def overlay(oid, target, kind, params, **kw):
    return dict({"id": oid, "target": target, "build": {"kind": kind, "params": params}, "expect_sha256": SHA, "sha256": SHA}, **kw)


def convert(m, files=None, game=None):
    return modernize.convert(copy.deepcopy(m), dict(files or {}), game)


def reads(job):
    """The hodmod2.Mod of a conversion, its open points taken out and the head in the HUD marked, as its author would."""
    m = {k: v for k, v in job.out.items() if k != "_todo"}
    if any("hud_icon" in " ".join(o["choices"]) for o in job.open):
        m["characters"] = [dict({"hud_icon": {"portrait": [0.3, 0.1, 0.7, 0.4]}}, **c) for c in m["characters"]]
    return hodmod2.parse(m, tuple(job.files) + tuple(job.new_files))


def asks(job, *words):
    """Whether one open point has all these words."""
    return any(all(w in o["why"] + " " + " ".join(o["choices"]) for w in words) for o in job.open)


def lua(text, **kw):
    m = mod(["behaviour"], builds=BUILDS, behaviour=dict({"api": 1, "families": ["harmonyrecomp"], "scripts": [
        {"id": "main", "lua": "files/behaviour/main.lua"}]}, **kw))
    return m, {"files/behaviour/main.lua": text.encode()}


# ------------------------------------------------------------------ items
def test_items(game):
    sets = [[0x0A, "u16", 8 | 0x10], [0x0E, "u16", 12], [0x10, "u16", 40], [0x14, "u16", 7], [0x1A, "u16", 90], [0x22, "u32", 1 | 1 << 9], [0x44, "u16", 3]]
    m = mod(["item-slots", "file-overlay", "sprite-edit", "behaviour"], builds=BUILDS, item_slots=[
        copied("bomb", "subweapon", 20, 0, set=sets, shop={"price": 300, "unlock": "unlock"}, slot="skill",
               text={"en": ["Bomb", "Boom"], "de": ["Bombe", "Boom"], "ja": ["Bomb", "Boom"]}),
        item("card", "soul", 90, blank=True, set=[[0x16, "u16", 14], [0x0C, "u32", 0], [0x26, "u16", 65476], [0x28, "u16", 5], [0x30, "u16", 1]]),
        item("boots", "armor", 250, blank=True, set=[[0x14, "u32", 1 << 11]])],
        overlays=[overlay("icon", "data/gimmick/icon/icon00_sub.dds", "item-icon-art", {"files": {"item_icon.png": "files/bomb.png"}, "sheet": "sub", "cell": 90})],
        behaviour={"api": 1, "families": ["harmonyrecomp"], "scripts": [{"id": "main", "lua": "files/behaviour/main.lua"}],
                   "items": {"the-card": {"item": uid("mz", "card")}, "ring": {"official": 4, "kind": "weapon"}}})
    m["overlays"][0]["build"]["output"] = "icon00_sub.dds"
    j = convert(m, {"files/bomb.png": testmods2.png((200, 10, 10)), "files/behaviour/main.lua": b"local x = 1\n"})
    mm = reads(j)
    b, c = mm.item("bomb"), mm.item("the-card")
    got = {i["id"]: i for i in j.out["items"]}
    check(got["bomb"]["copy_of"].startswith("game:subweapon/") and got["bomb"]["set"] == {
        "element": ["fire", "ice"], "power": 12, "power_max": 40, "mp": 7, "rarity": 3}, "items: row values by name: %s" % got["bomb"].get("set"))
    check(got["bomb"]["name"] == {"en": "Bomb", "de": "Bombe"} and got["bomb"]["description"] == "Boom", "items: a language that repeats English is left out")
    check(got["bomb"]["shop"] == {"price": 300, "unlock": "unlock"} and b.slot == "skill" and got["bomb"]["icon"] == "files/bomb.png",
          "items: shop, slot and the mod's own icon picture")
    check(c is not None and c.uuid == uid("mz", "card") and got["the-card"]["blank"] is True, "items: the name scripts use is the id; the UUID stays")
    check(got["the-card"]["set"] == {"element": ["strike", "pierce", "fire"], "power": -60, "power_max": 5, "+0x30": ["u16", 1]},
          "items: a blank row's zeros are left out, a value with no name goes by its offset: %s" % got["the-card"]["set"])
    users = {str(c.character): [str(r) for r in c.equips.items] for c in mm.character_changes}
    check(users == {"game:character/soma": ["bomb"], "game:character/simon": ["bomb"]}, "items: the row's character bits as equips: %s" % users)
    check(asks(j, "Character number 12", "boots"), "items: a bit of no known character is asked about")
    check(j.names == {"the-card": "the-card", "ring": next(g.ref for g in gamenames.names()["weapon"].values() if g.number == 0x33 + 4)},
          "items: the report has what to write for each name: %s" % j.names)

    def one(**kw):
        return convert(mod(["item-slots"], item_slots=[copied("x", "subweapon", 20, 0, **kw)]))
    check(asks(one(set=[[0x0E, "u16", 12]]), "power_max", "stays that of"), "never guess: power alone, and the other value isn't known")
    j = one(set=[[0x0E, "u16", 12]], check=[[0x10, "u16", 55]])
    check(j.out["items"][0]["set"] == {"power": 12, "power_max": 55}, "items: what the mod checked in the copied row is known without the game")
    check(asks(one(set=[[0x44, "u16", 9]]), "rarity 9"), "never guess: a rarity format 2 doesn't take")
    check(asks(one(set=[[0x0A, "u16", 0x8008]]), "0x8000"), "never guess: element bits without a name")
    check(asks(one(set=[[0x1A, "u16", 33]]), "picture number 33"), "never guess: an icon number without the game's files")
    check(asks(one(), "Who may use x"), "never guess: who may use a copied row, without the game's files")
    j = one(text={"en": [{"game": [13, 2]}, {"game": [14, 2]}]})
    check(asks(j, "name and the description of x are the game's own text") and reads(j), "never guess: the game's own text")
    j = one(shot={"type": 1, "module": uid("other")})
    check(asks(j, "fires", "no shot this tool could move") and any(o["cant"] for o in j.open), "can't yet: an item's shot of another mod")
    j = one(characters=[{"character": uid("other", "hero"), "tested": 14, "name": "Hero"}])
    check(asks(j, "character of another mod"), "never guess: a character of another mod")
    full = convert(mod(["item-slots"], item_slots=[copied("x", "soul", 90, 3, fill=[[4, 60, 0]], set=[[0x16, "u16", 8]])]))
    check(full.out["items"][0].get("blank") is True and full.out["items"][0]["set"] == {"element": "fire"}, "items: a copy with every byte written over is a blank row")
    w = convert(mod(["item-slots"], item_slots=[copied("w", "weapon", 160, 65, set=[[4, "u16", 10], [0x57, "u8", 27], [0x38, "u32", 2]])]))
    check(asks(w, "chest group", "\"loot\"") and asks(w, "sprites number 27"), "never guess: a chest group and a sprite number")
    if game:
        rows_equal(convert(m, {"files/bomb.png": testmods2.png((200, 10, 10)), "files/behaviour/main.lua": b""}, game), game, "items")
        j = convert(mod(["item-slots"], item_slots=[copied("x", "subweapon", 20, 0, set=[[0x0E, "u16", 12]])]), {}, game)
        check(set(j.out["items"][0]["set"]) == {"power", "power_max"} and reads(j).character_changes, "game: the copied row's other value and users are read")
        k = struct.unpack_from(">H", game.row("subweapon", 2), hodmod2.ICON_AT["subweapon"])[0]
        j = convert(mod(["item-slots"], item_slots=[copied("x", "subweapon", 20, 0, set=[[0x1A, "u16", k]])]), {}, game)
        check(j.out["items"][0].get("icon", "").startswith("game:"), "game: the icon of one of the game's items by its name: %s" % j.out["items"][0].get("icon"))
        j = convert(mod(["item-slots"], item_slots=[copied("x", "subweapon", 20, 0, check=[[0x0E, "u16", 9999]])]), {}, game)
        check(asks(j, "can't be made from your game's files"), "game: a row of another version of the table is asked about")


def test_rom_icons():
    """Icons made from another game's files (Nathan's and Rusty's way) become art recipes without a sheet or cell."""
    res = {"sources": [{"id": "sotn", "label": "SotN", "kind": "ps1-disc", "required": True, "accept": [
        {"id": "usa", "label": "USA", "volume_id": "SLUS_00067", "files": {"DRA.BIN": SHA}}]}],
        "files": [{"name": "raw/sotn/DRA.BIN", "from": "sotn", "get": {"path": "DRA.BIN"}, "sha256": SHA}]}
    sets = [[0x0A, "u16", 8 | 0x10]]
    m = mod(["item-slots", "file-overlay", "sotn-convert", "resources"], builds=BUILDS, resources=res, item_slots=[
        copied(n, "subweapon", 20 + k, 0, set=sets + [[hodmod2.ICON_AT["subweapon"], "u16", c]]) for k, (n, c) in enumerate(
            (("bat", 81), ("wolf", 90), ("twin", 90)))],
        overlays=[overlay("card", "data/gimmick/icon/icon00_sub.dds", "sotn-card-icon", {}),
                  overlay("more", "data/gimmick/icon/icon00_sub.dds", "rom-icon", {"rom": "SLUS_00067", "sheet": "sub", "icons": [
                      {"cell": 90, "relic": 19, "id": "wolf"}]})])
    for o in m["overlays"]:
        o["build"]["output"] = "icon00_sub.dds"
    j = convert(m)
    got = {i["id"]: i.get("icon") for i in j.out["items"]}
    art = {a["id"]: a for a in j.out.get("art", [])}
    check(got == {"bat": {"art": "icon-bat"}, "wolf": {"art": "icon-wolf"}, "twin": {"art": "icon-wolf"}} and
          art["icon-bat"]["params"] == {"rom": "SLUS_00067", "icons": [{"relic": 18}]} and
          art["icon-wolf"]["params"] == {"rom": "SLUS_00067", "icons": [{"relic": 19}]}, "rom icons: an art recipe for each icon: %s" % got)
    check(not asks(j, "another game") and reads(j).items[0].icon.art == "icon-bat", "rom icons: nothing to decide, and format 2 reads it")


def rows_equal(job, game, what):
    """Format 1's own row and format 2's own row of every item, outside what only the Mod Loader writes."""
    m, bad = reads(job), []
    for made in job.items:
        old, new = made.row(), shareditems.item_row(m.item(made.uuid), game.rows)
        skip = {o for a, b, _w in hodmod2._reserved(made.kind) for o in range(a, b)}
        bad += ["%s +0x%X" % (made.id, o) for o in range(4, len(new) + 4) if o not in skip and old[o - 4] != new[o - 4]]
    check(not bad and job.items, "game: %s: the rows of %d items are format 1's %s" % (what, len(job.items), bad[:6]))


# ------------------------------------------------------------------ tables, loot
def append(uuid, index, name="Kick"):
    strings = lambda a, b: {"lang": "en", "strings": [[13, 166, a], [14, 166, b]]}  # noqa: E731
    return dict(mod(["file-overlay", "table-edit"], overlays=[
        overlay("row", "data/player/martialartsset.dat", "table-row", {"mode": "append", "magic": "MART", "version": 1, "size": 60, "first": index, "row": 1, "set": [
            [4, "u32", 166], [8, "u32", 166], [0x2C, "u32", 1 << 9], [0x26, "u16", 15]], "text_ids": [4, 8]}),
        overlay("text", "data/text/textres_en.txrc", "text-add", strings(name, "A kick."))]), uuid=uuid)


def test_tables(game):
    j = convert(append(MOD, 11))
    i = j.out["items"][0]
    check(i["kind"] == "martial" and i["id"] == "kick" and i["copy_of"].startswith("game:martial/") and i["set"]["mp"] == 15 and i["description"] == "A kick.",
          "tables: a row added to the game's table is an item with its text")
    check(any("had no UUID" in n for n in j.notes) and convert(append(MOD, 11)).out == j.out, "tables: a row saves never knew by UUID is said, and its new UUID is always the same")
    nathan = itemslots._NATHAN
    j = convert(append(nathan, 11))
    check(j.out["items"][0]["uuid"] == itemslots.pin_uuid(nathan, "martial", 11) and not any("had no UUID" in n for n in j.notes), "tables: a pinned row keeps the UUID of saves")
    check(str(reads(j).character_changes[0].character) == "game:character/simon", "tables: its character bit as equips")
    m = mod(["file-overlay", "table-edit"], overlays=[overlay("rows", "data/player/player_default.def", "def-field", {
        "record": 0, "size": 48, "header": 340, "offset": 44, "type": "u16", "expect": 0x4FFF, "value": 0x6FFF})])
    j = convert(m)
    check(j.out["characters"] == [{"id": "game:character/alucard", "equips": {"rows": ["enchanted"]}}] and not j.open, "tables: an equipment row made visible: %s" % j.out.get(
        "characters"))
    m["overlays"][0]["build"]["params"].update(offset=32, expect=300, value=400)
    check(asks(convert(m), "character record"), "never guess: another field of a game character")
    if game:
        rows_equal(convert(append(nathan, 11), {}, game), game, "a martial art")


def test_loot(game):
    chest = lambda **p: overlay("c", "data/stage/stage00_01_set_hard.dat", "chest-items", p)  # noqa: E731
    drops = overlay("d", "data/enemy/enemyparam.dat", "enemy-drops", {"drops": [["ya_skl", 17 << 16, 50], ["ya_skl", {"item": uid("mz", "x"), "as": "ref"}, 25],
                                                                                 ["nobody", {"item": uid("mz", "x"), "as": "ref"}, 25], ["armc02", 13 << 16 | 2, 5]]})
    items = [item("x", "soul", 90, blank=True, set=[[0x0C, "u32", 1]])]
    base = mod(["item-slots", "file-overlay", "table-edit"], item_slots=items)
    j = convert(dict(base, overlays=[chest(style=4, expect_chests=1, add=[[6, {"item": uid("mz", "x")}, 30], [13, 0, 25], [6, 190, 10]], remove=[[13, 1]]), drops]))
    c = j.out["loot"]["chests"]
    check(c[0] == {"stage": "game:stage/00-01", "difficulty": "hard", "chest": "boss", "item": "x", "chance": 3} and c[1]["chance"] == 2.5 and
          c[1]["item"].startswith("game:consumable/") and c[2].get("remove") is True, "loot: chests by place, weights as percent: %s" % c)
    check(asks(j, "chest item 190", "another mod's"), "never guess: an item number that is nobody's")
    d = j.out["loot"]["drops"]
    check(d[0] == {"enemy": "game:enemy/skeleton", "item": "x", "chance": 2.5} and d[1]["chance"] == 0.5 and len(d) == 2, "loot: enemy drops by name: %s" % d)
    check(asks(j, "no name for the enemy nobody") and any("first slot with nothing" in t for t in j.left), "loot: an unknown enemy is asked about, a filler is left out and said")
    check(len(reads(j).chests) == 3 and len(reads(j).drops) == 2, "loot: it reads")
    pools = dict(base, overlays=[chest(style=4, pools=[4, 5], expect_chests=1, add=[[6, {"item": uid("mz", "x")}, 30]])])
    check(asks(convert(pools), "can only be seen in the stages' files"), "never guess: a chest found by its pools, without the stage's file")
    if game and game.read("data/stage/stage00_01_set_hard.dat"):
        from hodlib import stage
        boxes = [g for g in stage.SetFile.parse(game.read("data/stage/stage00_01_set_hard.dat")).gimmicks if g.name == "treasureBox"]
        style, w2, w3 = next((s, a, b) for s, _f, a, b in (struct.unpack_from(">IIII", g.params, 0) for g in boxes) if s not in (4, 6))
        n = sum(struct.unpack_from(">IIII", g.params, 0)[0::1][0] == style and list(struct.unpack_from(">II", g.params, 8)) == [w2, w3] for g in boxes)
        pools["overlays"][0]["build"]["params"].update(style=style, pools=[w2, w3], expect_chests=n)
        j = convert(pools, {}, game)
        check(len(j.out["loot"]["chests"]) == n and all(isinstance(x["chest"], int) for x in j.out["loot"]["chests"]), "game: %d chests by their pools" % n)
        pools["overlays"][0]["build"]["params"]["expect_chests"] = n + 1
        check(asks(convert(pools, {}, game), "another version of the stage"), "game: another number of chests is asked about")


# ------------------------------------------------------------------ characters
def builder(name):
    with open(FIXTURE, encoding="utf-8") as f:
        x = next(x for x in json.load(f)["mods"] if x["project"]["name"] == name)
    return x["manifest"], {n: base64.b64decode(b) for n, b in x["files"].items()}


def records_equal(job, game):
    """The character's .def as format 1 makes it and as the shared package holds it: the same but for its number, its file names and its
    texts' numbers."""
    from hodlib import sharedchars
    c, old = reads(job).characters[0], job.parsed["characters"][0]
    p = next(s for s in job.parsed["packages"] if s["id"] == old["package"])
    numbers = {i.uuid: (i.kind, i.index, itemslots.value(i.kind, i.index, "id")) for i in job.items}
    numbers.update({r.uuid: ("martial", 12, itemslots.value("martial", 12, "id")) for r in c.start.values() if r.source == "mod"})   # (its "tested")
    a = recipes.run("def-clone", p["make"][old["def"]]["params"], game.read, pkg=p["built_package"])
    b = sharedchars.def_file(c, game.read, 17, 0, numbers, {})[1]
    own = set(range(4, 0x14)) | set(range(0x6C, 0x8C))
    bad = ["+0x%X" % o for o in range(len(a)) if o not in own and a[o] != b[o]] if len(a) == len(b) else ["another size"]
    check(not bad, "game: the character's record is format 1's: stats, start items, skills, rows %s" % bad[:8])


def test_characters(game):
    m, files = builder("Vlad")
    j = convert(m, files, game)
    mm, u = reads(j), m["characters"][0]["uuid"]
    c = mm.characters[0]
    check(c.uuid == u and c.id == "vlad" and c.host.name == "soma" and c.stats == {"hp": 321, "mp": 0, "str": 9, "lck": 7}, "characters: UUID, host and stats")
    check(c.start["main_hand"].uuid == identity.host_item(u, 0) and c.start["special"].source == "mod" and str(c.start["item"]) == "game:consumable/fried-crab-claw",
          "characters: start items: its weapon, another mod's item, the game's")
    check(c.fixed_slots == ("main_hand", "off_hand", "item") and c.growth == "owned" and [str(r) for r in c.skill_list] == ["game:subweapon/knife", "game:spirit/holy-flames"],
          "characters: fixed slots and growth: %s %s" % (c.fixed_slots, c.growth))
    check(c.bio.get("en") == "Son of nobody.\nHe has two lines." and c.name.get("ja") == "Vlad" and mm.item(identity.host_item(u, 0)).name.get("en") == "Night Whip",
          "characters: texts of the package")
    check(c.body and c.voice and c.select_voice and c.menu_art and c.motions and c.layout["sets"] == 2 and len(c.borrow) == 2 and len(c.mechanics) == 1 and c.move["walk_speed"] == 1.2,
          "characters: body, voice, menu art, motions, layout, moves")
    check(c.equips.like and c.equips.like.name == "soma" and c.equips.kinds == ("glyph",), "characters: equips")
    check(len(j.out["art"]) == 3 and not any("seat" in a["params"] for a in j.out["art"]), "characters: each recipe once, without its seat")
    check(not c.menu_boxes and "hud_icon" not in j.out["characters"][0] and asks(j, "where Nathan's head is", "hud_icon", "vlad"),
          "never guess: where the head in a portrait is")
    m3, f3 = builder("Vlad")
    made = next(x["make"] for x in m3["packages"] if "data/menu/" in x.get("make", {}))
    png = made["data/menu/"]["params"]["files"]["nathan_menu_art.png"]
    box = [0.2, 0.1, 0.6, 0.4]
    made["data/menu/"] = {"kind": "character-menu-art", "params": {"files": {"portrait.png": png}, "reference": "dlc:15", "slot": 9, "seat": 13,
                                                                     "crops": {"select": [0, 0, 1, 1], "panel": box, "face": box}}}
    j3 = convert(m3, f3, game)
    c3 = j3.out["characters"][0]
    check(c3["menu_boxes"] == {"select": [0, 0, 1, 1], "panel": box} and c3["hud_icon"] == {"portrait": box} and not asks(j3, "hud_icon") and
          reads(j3).characters[0].hud_icon == tuple(box), "characters: a portrait's crops are kept")
    crops = made["data/menu/"]["params"]["crops"]
    crops.pop("face")
    made["data/menu/"]["params"]["files"]["hud.png"] = "files/hud/own.png"
    c4 = convert(m3, dict(f3, **{"files/hud/own.png": f3[png]}), game)
    check(c4.out["characters"][0]["hud_icon"] == "files/hud/own.png" and reads(c4).characters[0].hud_icon == "files/hud/own.png" and not asks(c4, "hud_icon"),
          "characters: the HUD's own picture is kept")
    real, nathan_menu_art.PORTRAIT_SHA256 = nathan_menu_art.PORTRAIT_SHA256, hashlib.sha256(f3[png]).hexdigest()
    try:
        n = convert(m, files, game)
    finally:
        nathan_menu_art.PORTRAIT_SHA256 = real
    check(n.out["characters"][0]["hud_icon"] == {"portrait": list(nathan_menu_art.CROPS["face"])} and not asks(n, "hud_icon"), "characters: Nathan's own portrait has his head")
    for name in ("Any", "Golem"):
        m2, f2 = builder(name)
        j2 = convert(m2, f2, game)
        heads = [o for o in j2.open if "hud_icon" in " ".join(o["choices"])]
        rest = [o for o in j2.open if (game or "chest group" not in o["why"]) and o not in heads]   # (a game weapon's copied row: only its table tells)
        check(reads(j2).characters[0].uuid == m2["characters"][0]["uuid"] and not rest and len(heads) == 1, "characters: %s converts fully but for its head" % name)
    if game:
        rows_equal(j, game, "a host character")
        records_equal(j, game)
        whole = dict(j.files, **j.new_files)
        try:
            got = sharedpack.make_part(sharedpack.Want(mm, whole, SHA), sharedpack.tags_of([mm]), game.read)
            check(len(got[0]) > 20 and c.uuid in got[3], "game: the Mod Loader's own step makes its files (%d)" % len(got[0]))
        except sharedpack.PackError as e:
            check(False, "game: the Mod Loader's own step makes its files: %s" % e)

    def change(fn):
        m3, f3 = builder("Any")
        params = m3["packages"][0]["make"][m3["characters"][0]["def"]]["params"]
        fn(m3, params)
        return convert(m3, f3)
    table = "data/item/weaponset_dlc17.dat"
    j = change(lambda m, p: (m["packages"][0]["make"][table]["params"].update(utility=1), p["fields"].update(equip_1=0x33 + 291), p.update(bits=[[0x2C, "u16", 0x3000, 0]]),
                             [r["params"]["strings"].insert(1, [0, {"text": "Swap"}]) for r in m["packages"][0]["make"].values() if r["kind"] == "text-bank"]))
    c, cu = reads(j).characters[0], builder("Any")[0]["characters"][0]["uuid"]
    check(str(c.start["off_hand"]) == "swap" and c.start["off_hand"].uuid == identity.host_item(cu, 1) and c.equips.rows == ("special", "enchanted"),
          "characters: the row beside the weapon is an item, shown rows: %s %s" % (c.start, c.equips.rows))
    check(asks(j, "draws nothing in the character's hand"), "never guess: an item without art, without the game's files")
    check(asks(change(lambda m, p: p.update(set=[[0x40, "u32", 9999]])), "can't be named", "9999"), "never guess: a start item number that is nobody's")
    check(asks(change(lambda m, p: p.update(set=[[0x1C, "u32", 5]])), "+0x1C", "no name for"), "never guess: a field of the record without a name")
    check(asks(change(lambda m, p: p.update(set=[[0x38, "u32", 0x60F]])), "takes only armor"), "never guess: an item in a slot that doesn't take it")
    gone = change(lambda m, p: [m["packages"][0]["make"].pop(k) for k in list(m["packages"][0]["make"]) if "sound" in k])
    check(reads(gone).characters[0].no_voice and any("no voice bank" in n for n in gone.notes), "characters: no voice bank stays silent, and is said")
    own = change(lambda m, p: m["behaviour"]["characters"]["any"].update(states=["spin"], hurt=[{"kind": "any", "state": "spin"}]))
    check(reads(own).characters[0].states == ("spin",) and reads(own).characters[0].hurt == ({"kind": "any", "state": "spin"},),
          "characters: its own states and what it does when hurt")
    pal = change(lambda m, p: m["behaviour"]["characters"]["any"].update(menu_column={"as_character": 1}))
    check(asks(pal, "\"menu_column\" of any") and any(o["cant"] for o in pal.open if "\"menu_column\"" in o["why"]), "can't yet: another menu column")


def test_recipes():
    p = {"rom": "X", "sources": {"a": {"file": "a"}, "b": {"file": "b"}}, "pictures": [1], "sprites": [
        {"opd": "p_a.opd", "frames": [{"src": "a"}]}, {"opd": "p_b.opd", "frames": [{"src": "b"}]}]}
    got = modernize_chars.only_sprites(p, ["p_b.opd"])
    check([s["opd"] for s in got["sprites"]] == ["p_b.opd"] and list(got["sources"]) == ["b"] and "pictures" not in got, "recipes: cut down to one sprite and what it needs")
    s = {"rom": "X", "sounds": {"x": 1, "y": 2}, "banks": [{"name": "SE_HERO", "cues": [{"name": "A", "sound": "x"}]}, {"name": "VX_B", "cues": [{"name": "B", "sound": "y"}]}]}
    got, name = modernize_chars.one_bank(s, "se_hero")
    check(name == "VX_HERO" and list(got["sounds"]) == ["x"] and len(got["banks"]) == 1 and s["banks"][0]["name"] == "SE_HERO", "recipes: one sound bank, by a name format 2 reads")


# ------------------------------------------------------------------ what can't be said, and nothing lost
def odd_mod():
    m, files = lua("hod.log(\"info\", \"x\")\n", data={"a": "files/behaviour/a.json"}, reload="now")
    m.update(needs=["behaviour", "file-overlay", "table-edit", "item-slots"], requires=["old-mod"], touches=["x"], backup=["saves"], warning="Backed up each time.",
             _note="a note", mystery={"deep": [1, 2]}, options=[{"id": "hard", "choices": [{"value": "on"}, {"value": "off"}], "default": "on"}],
             item_slots=[item("x", "soul", 90, blank=True)],
             overlays=[overlay("c", "data/stage/stage00_01_set_hard.dat", "chest-items", {"style": 4, "expect_chests": 1, "add": [[13, 0, 25]]}, enabled_if="hard=on"),
                       overlay("f", "data/arc/font.arc", "font-glyphs", {"set": "arrows"}),
                       {"id": "own", "target": "data/menu/x.dds", "file": "files/x.dds", "expect_sha256": SHA, "sha256": hashlib.sha256(b"DDS").hexdigest()}])
    files.update({"files/behaviour/a.json": b"{}", "files/x.dds": b"DDS", "files/lost.txt": b"nobody"})
    return m, files


SHIPPED = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "modloader", "mods")


def test_files_and_options(game):
    """Options, replaced game files, files for scripts and motions of game characters go over as they are."""
    for name, who in (("charlotte-jump-kick", "game:character/charlotte"), ("yoko-dive-kick", "game:character/yoko")):
        m, files = modernize.load(os.path.join(SHIPPED, name + ".hodmod"))
        j = convert(m, files, game)
        e = next((c for c in j.out.get("characters", []) if c["id"] == who), {})
        check(e.get("motions") == [{k: x[k] for k in ("action", "anim")} for x in m["behaviour"]["motions"]], "files: %s: the motions are %s's" % (name, who))
        check(j.out["overlays"] == m["overlays"] and j.out.get("options") == m.get("options"), "files: %s: the added frames and the choice" % name)
        check(not j.open, "files: %s: nothing to decide %s" % (name, [o["why"] for o in j.open]))
        mod2 = reads(j)
        check(len(mod2.extra.motions) == 2 and mod2.extra.overlays[0]["if"] == hodmod.Patch(modernize._zip(m, files)).m["overlays"][0]["if"],
              "files: %s: format 2 reads the same condition" % name)
    m, files = modernize.load(os.path.join(SHIPPED, "hitbox-overlay.hodmod"))
    j = convert(m, files, game)
    check(j.out["overlays"] == m["overlays"] and j.out["options"] == m["options"] and not j.open and not any("format 1 put" in f.advice for f in j.lines),
          "files: the hitbox overlay: debug font art stays, its paths in scripts too %s" % [o["why"] for o in j.open])
    check("options" not in j.out["data"] and not any("another name" in f.advice for f in j.lines) and reads(j), "files: the choices are there by themselves")

    choice = [{"id": "hard", "label": "Hard", "choices": [{"value": "off", "label": "Off"}, {"value": "on", "label": "On"}], "default": "off"}]
    m, files = lua('local a = hod.data("mine")\nlocal b = hod.data("options")\nlocal c = hod.bytes("raw")\n', bins={"raw": "files/behaviour/raw.bin"},
                   data={"mine": {"computed": "options"}, "options": "files/behaviour/a.json"})
    m["options"] = choice
    files.update({"files/behaviour/raw.bin": b"abcd", "files/behaviour/a.json": b"{}"})
    j = convert(m, files)
    check(j.out["data"] == {"options-file": "files/behaviour/a.json"} and j.out["bins"] == {"raw": "files/behaviour/raw.bin"} and not j.open, "files: data and bins")
    said = {f.places[0][1]: f.advice for f in j.lines if "another name" in f.advice}
    check('write hod.data("options")' in said.get(1, "") and 'write hod.data("options-file")' in said.get(2, "") and len(said) == 2, "files: new names of data files %s" % said)
    check(len(reads(j).extra.options) == 1 and "files/behaviour/raw.bin" in j.kept_files(), "files: they read, and are copied")
    made = {"build": {"kind": "rom-data", "params": {}, "output": "x.json"}, "sha256": SHA}
    class Raw:   # (a recipe's file needs a game's "resources": only the copying is looked at here)
        files, out, said, notes, data_names = {}, {}, {}, [], {}
        mark, converted = modernize.Job.mark, modernize.Job.converted
        done = []
    from hodlib import modernize_chars
    modernize_chars._data(Raw(), {"data": {"made": made}}, ("behaviour",))
    check(Raw.out["data"] == {"made": made}, "files: a data file a recipe makes is copied")

    table = "data/player/martialartsset.dat"
    m = mod(["file-overlay"], overlays=[{"id": "t", "target": table, "file": "files/t.dat", "expect_sha256": SHA, "sha256": hashlib.sha256(b"MART").hexdigest()}])
    j = convert(m, {"files/t.dat": b"MART"})
    check(j.out["overlays"] == m["overlays"] and any("whole item table" in n for n in j.notes), "files: a carried item table, the game not here: copied, with a word")
    if game:
        j = convert(m, {"files/t.dat": b"MART"}, game)
        check("overlays" not in j.out and asks(j, "whole item table", "number of rows"), "files: a carried item table with other rows is asked about")
        now = game.read(table)
        m["overlays"][0]["sha256"] = hashlib.sha256(now).hexdigest()
        j = convert(m, {"files/t.dat": now}, game)
        check(j.out["overlays"] == m["overlays"] and not j.open, "files: one with the game's rows is copied")


def leaves(v, path=()):
    """The places of a manifest that hold something."""
    if isinstance(v, (dict, list)) and v:
        for k, x in v.items() if isinstance(v, dict) else enumerate(v):
            yield from leaves(x, path + (k,))
    else:
        yield path


def test_nothing_lost(game):
    mods = [odd_mod(), builder("Vlad"), builder("Any"), builder("Golem"), (append(MOD, 11), {})]
    quiet = []
    for m, files in mods:
        j = convert(m, files, game)
        opened = [p for o in j.open for p in o["paths"]]
        for p in leaves(m):
            how = next((j.said[p[:n]] for n in range(len(p), 0, -1) if p[:n] in j.said), None)
            if how is None or how == "todo" and not any(p[:len(q)] == q for q in opened):
                quiet.append(modernize.show(p))
        check(len(j.out.get("_todo", [])) == len(j.open) + bool(j.lines), "nothing lost: every open point is in _todo (%d)" % len(j.open))
    check(not quiet, "nothing lost: every piece of %d manifests is converted, left out or asked about %s" % (len(mods), quiet[:5]))
    m, files = odd_mod()
    j = convert(m, files)
    check(asks(j, "doesn't know \"mystery\""), "nothing lost: a key this tool doesn't know is a question")
    check(asks(j, "old ids", "old-mod", "\"depends\""), "nothing lost: old names")
    check(j.out["options"] == m["options"] and j.out["overlays"] == m["overlays"][1:], "nothing lost: choices, fonts and replaced files are copied as they are")
    check(asks(j, "only on with hard=on"), "never guess: what depends on a choice is asked about")
    text = modernize.report(j, "odd", j.kept_files())
    check("files/lost.txt" in text and "files/x.dds" in j.kept_files() and "files/lost.txt" not in j.kept_files(), "nothing lost: a file nothing uses is named, a replaced game file is copied")
    check(any("promises a backup" in n for n in j.notes) and "notes (keys that begin" in text, "report: the old backup promise, and notes in the manifest")
    check(reads(j).version == 3 and type(j.out["version"]) is int and not set(j.out) & {"online", "backup", "touches", "needs", "builds"}, "head: the version as a plain number, no old keys")
    cut = modernize.shorten({"a": list(range(5000))})
    check(len(json.dumps(cut)) < 1500 and modernize.shorten([1]) == [1], "report: a huge piece is shortened")


def test_chest_groups():
    """An item is in a chest group when its flag isn't 0, group 0 too, and whatever its row was made from."""
    def asked(*rows, blank=True):
        one = item("x", "soul", 90, set=list(rows), blank=True) if blank else copied("x", "soul", 90, 3, set=list(rows))
        return asks(convert(mod(["item-slots"], item_slots=[one])), "chest group")
    check(asked([0x3A, "u16", 5], [0x3C, "u16", 1]), "chest groups: a blank row in one is asked about")
    check(asked([0x3A, "u16", 0], [0x3C, "u16", 1]), "chest groups: group 0 is one")
    check(not asked([0x3A, "u16", 5]) and not asked(), "chest groups: none without the flag")
    check(asked(blank=False), "chest groups: a copied row is asked about without the game's files")


def test_dlc_conditions():
    def job(cond):
        return convert(mod(["item-slots", "file-overlay", "table-edit"], builds=BUILDS, item_slots=[item("x", "soul", 90, blank=True)], overlays=[
            overlay("c", "data/enemy/enemyparam.dat", "enemy-drops", {"drops": [["ya_skl", {"item": uid("mz", "x")}, 25]]}, enabled_if=cond)]))
    check(asks(job("dlc.15=absent"), "only on with dlc.15=absent"), "conditions: an overlay for players without a DLC is asked about")
    check(asks(job("dlc.15=installed"), "only on with dlc.15=installed"), "conditions: one for players with it that changes the game's own file too")
    m, files = builder("Vlad")
    for cond in ("dlc.02=absent", "hard=on"):
        for o in m["overlays"][:2]:
            o["enabled_if"] = cond
        if cond == "hard=on":
            m["options"] = [{"id": "hard", "label": "Hard", "choices": [{"value": "off", "label": "Off"}, {"value": "on", "label": "On"}], "default": "off"}]
        j = convert(m, files)
        check(sum("only on with " + cond in o["why"] for o in j.open) == 2, "conditions: rights that became equips are asked about (%s)" % cond)


def test_bad_files():
    """Names that would leave the new folder, two names for one file, and archives too big to unpack are refused."""
    import io
    import zipfile
    for bad in (["files/E:/x.txt"], ["files/a:b.txt"], ["files/../x"], ["files/con.png"], ["files/A.png", "files/a.png"]):
        try:
            convert({"format": "hodmod", "format_version": 1, "uuid": MOD}, dict.fromkeys(bad, b"x"))
            check(False, "bad files: %s refused" % bad)
        except modernize.ModernizeError as e:
            check("file" in str(e), "bad files: %s refused: %s" % (bad, e))
    folder = tempfile.mkdtemp()
    try:
        for name, entries in (("big", {"files/big.bin": bytes(200 << 20)}), ("many", {"files/%d" % i: b"" for i in range(300)})):
            p, b = os.path.join(folder, name + ".hodmod"), io.BytesIO()
            with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as z:
                for n, data in dict({"hodmod.json": b"{}"}, **entries).items():
                    z.writestr(n, data)
            with open(p, "wb") as f:
                f.write(b.getvalue())
            try:
                modernize.load(p)
                check(False, "bad files: too %s refused" % name)
            except modernize.ModernizeError as e:
                check("holds over" in str(e), "bad files: too %s refused before it is unpacked" % name)
    finally:
        shutil.rmtree(folder)


def test_todo_message():
    m, files = odd_mod()
    j = convert(m, files)
    try:
        hodmod2.parse(j.out, tuple(files))
        check(False, "_todo: refused")
    except hodmod2.Mod2Error as e:
        check(e.path == "_todo" and "isn't finished" in str(e) and "%d open points are left" % (len(j.open) + bool(j.lines)) in str(e), "_todo: the reader says it plainly: %s" % e)
    try:
        hodmod.Patch(modpack.make_zip(j.out, j.kept_files()))
        check(False, "_todo: the Mod Loader refuses the mod")
    except hodmod.PatchError as e:
        check("isn't finished" in str(e), "_todo: the Mod Loader refuses the mod with the same words")


# ------------------------------------------------------------------ scripts
SCRIPT = """local IT = hod.data("items")
local CH = hod.data("characters")
local BOMB = IT.bomb and IT.bomb.id
local function family(item)
  if item >= 0x60F and item <= 0x614 then return item - 0x60F end
  return ({[0x61B] = 6})[item]
end
hod.claim_skill{kind = "subweapon", index = IT.bomb.index, result = "handled"}
hod.on("cast", function(p, kind, index, level) return "handled" end, {filter = {kind = 2, index = 20}})
hod.on("after_update", function(p, dt)
  if p.character == CH.hero.id and hod.get(p, "equip.8") == BOMB then hod.equip(p, 8, BOMB) end
  if p.seat == 13 then family(hod.get(p, "equip." .. 9)) end
  local n = hod.owned(p, BOMB) or 0
end)
local ok = pcall(hod.cast_skill, {player = p, kind = "subweapon", index = 2})
hod.sound("VX_C14_SELECT", 0, 0)
local spr = hod.sprite("data/opd/skill/mz/p_mz.opd")
local stock = hod.sprite("data/opd/skill/rbc/p_rbc08.opd")
hod.menu_text("martial.11", "x")
"""
RIGHT = """local bomb = hod.item("bomb")
hod.claim_skill{item = bomb, result = "handled"}
hod.claim_skill{kind = "union", index = 2}
hod.on("hit", function(a, b) hod.equip(a, "skill", hod.item("bomb")) hod.equip(a, "skill", nil) end)
hod.on("stage_start", function() hod.log("info", "x") end)
local n = 5 - 3
local t = {character = 1, speed = 0x60}
"""


def test_voice_cues():
    m, files = builder("Any")
    files["files/behaviour/any/main.lua"] = b"hod.sound(string.format(\"VX_HERO_S%02d\", 3), 0, 0)\nhod.sound(\"VX_HERO\", 0, 0)\n"
    j = convert(m, files)
    from hodlib import modernize_scripts
    j.voice_cues, j.out["art"][0]["id"] = {"VX_HERO_S03": "body"}, "body"
    found = modernize_scripts.look(j)
    check([p[1] for f in found for p in f.places if "voice bank" in f.advice] == [1] and {"id": "voice", "art": "body"} in j.out["sounds"],
          "scripts: a cue of the character's voice bank, its name put together: the bank is in sounds too")


def test_scripts():
    items = {"item_slots": [item("bomb", "subweapon", 20, blank=True)]}
    m, files = lua(SCRIPT, items={"bomb": {"item": uid("mz", "bomb")}})
    m.update(items, needs=["behaviour", "item-slots"])
    j = convert(m, files)
    by = {}
    for f in j.lines:
        for _file, line, _t in f.places:
            by.setdefault(line, []).append(f.advice)

    def said(line, *words):
        return any(all(w in a for w in words) for a in by.get(line, ()))
    check(said(1, "hod.data(\"items\")", "hod.item(") and said(2, "hod.character(") and said(3, "hod.item(\"<id>\")"), "scripts: the lists of numbers, and each use of them")
    check(said(5, "Counting", "subweapon") and said(6, "0x61B is game:subweapon/javelin"), "scripts: counting with item numbers, a table of them: %s" % by.get(6))
    check(said(8, "hod.claim_skill{item = \"bomb\"") and said(9, "function(p, e)", "e.item") and said(9, "filter"), "scripts: claims, events and filters")
    check(said(11, "p.character") and said(11, "equip.8") and said(11, "hod.equip takes") and said(12, "no seat any more") and said(12, "equip"), "scripts: characters, seats, equipment")
    check(said(13, "hod.owned takes") and said(15, "hod.cast_skill") and said(16, "voice cue with a seat") and said(19, "hod.menu_text takes the martial art"),
          "scripts: a call through pcall, a seat's cue, a martial art by number")
    check(18 not in by and 17 not in by, "scripts: a sprite of the game's own, or one nobody made, stays")
    check(j.out["_todo"][-1]["from"] == "scripts", "scripts: lines left keep the mod off until the author has looked at them")
    check(j.exit_code() == 1 and files["files/behaviour/main.lua"] == j.kept_files()["files/behaviour/main.lua"], "scripts: never changed, and the exit code says there is work")
    m, files = lua(RIGHT)
    j = convert(m, files)
    check(not j.lines and j.exit_code() == 0, "scripts: calls that are right already aren't listed %s" % [(f.advice[:50], f.places) for f in j.lines])
    m, files = builder("Any")
    files["files/behaviour/any/main.lua"] = b"hod.on(\"input\", function(p) end)\nhod.on(\"input\", function(p) end, {filter = {character = \"any\"}})\nlocal x = x or {}\nx = x or x\n"
    j = convert(m, files)
    check([p[1] for f in j.lines for p in f.places] == [1], "scripts: a character's handler that hears only its players now, and a name that names itself")


# ------------------------------------------------------------------ saves
def test_saves():
    """A save holds items by UUID: each that format 1 gave it must be found in the new mod, of the same kind."""
    for name, (m, files) in (("items", (mod(["item-slots"], item_slots=[copied("a", "subweapon", 20, 0), item("b", "soul", 90, blank=True)]), {})),
                             ("Vlad", builder("Vlad")), ("Any", builder("Any")), ("a pinned row", (append(itemslots._NATHAN, 11), {}))):
        old = hodmod.Patch(modpack.make_zip(m, files))
        saved = {x["uuid"]: x["kind"] for x in old.identities() if x["kind"] in itemslots.KINDS or x["kind"] == "character"}
        for c in old.m["characters"] or []:
            make = next(s for s in old.m["packages"] if s["id"] == c["package"])["make"]
            for r in make.values():
                if r["kind"] == "table-row":
                    saved.update({identity.host_item(c["uuid"], k): "weapon" for k in range(r["params"].get("utility", 0) + 1)})
        for o in old.m["overlays"]:
            p = (o["build"] or {}).get("params") or {}
            if p.get("mode") == "append":
                saved[itemslots.pin_uuid(old.uuid, "martial", p["first"])] = "martial"
        new = reads(convert(m, files))
        have = {x["uuid"]: x["kind"] for x in mod2check.identities({"mod2": new})}
        check(saved and new.uuid == old.uuid and all(have.get(u) == k for u, k in saved.items()), "saves: %s: %d things found by their UUIDs" % (name, len(saved)))


# ------------------------------------------------------------------ the command
def tree(folder):
    out = {}
    for d, _s, names in os.walk(folder):
        for n in names:
            p = os.path.join(d, n)
            with open(p, "rb") as f:
                out[os.path.relpath(p, folder)] = hashlib.sha256(f.read()).hexdigest()
    return out


def run(*args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = modernize.main(list(args))
    return code, out.getvalue() + err.getvalue()


def test_command():
    top = tempfile.mkdtemp(prefix="test_modernize_")
    cwd = os.getcwd()
    try:
        m, files = odd_mod()
        src, good = os.path.join(top, "my mod"), os.path.join(top, "good.hodmod")
        for n, b in dict(files, **{"hodmod.json": json.dumps(m).encode()}).items():
            p = os.path.join(src, *n.split("/"))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "wb") as f:
                f.write(b)
        g, gf = lua(RIGHT)
        with open(good, "wb") as f:
            f.write(modpack.make_zip(g, gf))
        before = tree(src), tree(top)["good.hodmod"]
        a, b = os.path.join(top, "a"), os.path.join(top, "b")
        code, text = run(src, "-o", a, "--no-game")
        run(src, "-o", b, "--no-game")
        check(code == 1 and os.path.isfile(os.path.join(a, "MODERNIZE.txt")) and "You decide" in text and "Not finished" in text, "command: a folder, exit code 1 with open points")
        check(tree(a) == tree(b), "command: the same mod gives the same files")
        out = os.path.join(top, "c")
        code, text = run(good, "-o", out, "--no-game")
        check(code == 0 and "Everything is converted" in text and modpack.pack(out)[0] == "mz", "command: a .hodmod, exit code 0, and it packs")
        with open(os.path.join(a, "MODERNIZE.txt"), encoding="utf-8") as f:
            said = f.read()
        check(not any(w in said for w in ("None", "T-recomp", "modernize_", "Traceback")), "report: no inner words")
        refused = [run(src, "-o", a, "--no-game"), run(src, "-o", src, "--no-game"), run(src, "-o", os.path.join(src, "files", "new"), "--no-game"), run(src, "-o", top, "--no-game"),
                   run(os.path.join(top, "nothing"), "-o", b + "2"), run(out, "-o", b + "3", "--no-game"), run(good, "-o", good, "--no-game")]
        check([c for c, _t in refused] == [2] * 7, "command: refused with exit code 2: %s" % [t.strip()[-60:] for c, t in refused if c != 2])
        check("exists already" in refused[0][1] and "inside it" in refused[2][1] and "format 2 already" in refused[5][1], "command: and says why")
        check((tree(src), tree(top)["good.hodmod"]) == before, "command: the mod itself is untouched")
        check(not [n for n in os.listdir(top) if n.startswith(".modernize-")], "command: no half folder is left")
        empty = os.path.join(top, "empty")
        os.makedirs(empty)
        os.chdir(top)
        check(run(good, "-o", empty, "--no-game")[0] == 0 and run(good, "--no-game")[0] == 0 and os.path.isfile(os.path.join(top, "good-format2", "hodmod.json")),
              "command: an empty folder is taken; the default is <mod>-format2 in the current folder")
        bad = os.path.join(top, "bad.hodmod")
        with open(bad, "wb") as f:
            f.write(b"no zip")
        check(run(bad, "-o", b + "4")[0] == 2 and not os.path.exists(b + "4"), "command: a damaged file")
        old = dict(g, uuid=None)
        del old["uuid"]
        j = convert(old, gf)
        check(j.out["uuid"] == identity.migrate_hodmod("mz", "Test") and any("had no UUID" in n for n in j.notes), "command: a mod from before UUIDs gets the one the old rules gave it")
    finally:
        os.chdir(cwd)
        shutil.rmtree(top, ignore_errors=True)


COTM = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dana_mods", "cotm-enemies.hodmod")


def test_enemies(game):
    """The CotM port's enemies and shots (OPENHOD_FORMAT2_ENEMIES.md section 7): what work/mod2_enemies/make_cotm2.py writes by hand."""
    from hodlib import levelrefs, mod2enemies
    m, files = modernize.load(COTM)
    j = convert(m, files, game)
    out = j.out
    uuids = {e["id"]: e["uuid"] for e in out.get("enemies", [])}
    check(uuids == {n: levelrefs.enemy_uuid(m["uuid"], k) for n, k in (("pworm", "DLL_PWorm"), ("cerbs", "DLL_Cerbs"), ("sbomb", "DLL_SBomb"))},
          "enemies: the three CotM enemies, each with the UUID levels made with the port know it by")
    check([s["id"] for s in out.get("shots", [])] == ["pworm-small", "pworm-soul", "cerbs-shot", "cerbs-soul", "cerbs-orb", "sbomb-bomb", "sbomb-soul"],
          "enemies: the seven shots, by the script lines' names")
    text = json.dumps({k: out.get(k) for k in ("enemies", "shots", "loot")})
    check(not any(w in text for w in ("slot", "shot_id", "soul_id", "0x87", "preload_shots", "\"bank\"")), "enemies: no slot, address, shot id or bank is left")
    check({i["id"]: i.get("shot") for i in out["items"]} == {"poison-worm": "pworm-soul", "cerberus": "cerbs-soul", "skeleton-bomber": "sbomb-soul",
                                                            "lightning-orb": "cerbs-orb"}, "enemies: each soul and the spell fire their own shot, by name")
    check(asks(j, "0x4050 is pworm-small", "pworm.lua:11") and not any(o["cant"] for o in j.open), "enemies: the shot numbers in the scripts are a question, nothing is \"can't\"")
    opened = [p for o in j.open for p in o["paths"]]
    quiet = [modernize.show(p) for p in leaves(m) if next((j.said[p[:n]] for n in range(len(p), 0, -1) if p[:n] in j.said), None) in (None, "todo") and
             not any(p[:len(q)] == q for q in opened)]
    check(not quiet, "enemies: every piece of the port is converted, left out or asked about %s" % quiet[:5])
    try:
        mod = reads(j)
        kit = mod2enemies.enemy_kit(mod)
        ok = sorted(kit["enemies"]) == ["cerbs", "pworm", "sbomb"] and len(mod2enemies.shots_doc([mod])["shots"]) == 7 and all(
            e["stats"]["soul"] == 0 for e in kit["enemies"].values())
    except (hodmod2.Mod2Error, ValueError, KeyError) as e:
        ok = "%s" % e
    check(ok is True, "enemies: the format 2 mod reads and makes its kit, with no drops in the records (%s)" % ok)
    if game:
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "work", "mod2_enemies"))
        try:
            import make_cotm2
            ref, _f = make_cotm2.build(COTM, game)
        except (ImportError, SystemExit, OSError) as e:
            ref = None
            check(False, "enemies: make_cotm2.py runs (%s)" % e)
        if ref:
            arts = {a["id"]: next((r["id"] for r in ref["art"] if (r["kind"], r.get("params") or {}) == (a["kind"], a.get("params") or {})), None)
                    for a in out["art"]}

            def named(v):
                if isinstance(v, dict):
                    return {k: arts.get(x, x) if k == "art" and isinstance(x, str) else named(x) for k, x in v.items()}
                return [named(x) for x in v] if isinstance(v, list) else v
            by_id = {k: lambda v: {e["id"]: e for e in v} for k in ("enemies", "shots")}
            differ = [k for k in ("enemies", "shots", "loot") if by_id.get(k, named)(named(out[k])) != by_id.get(k, named)(ref[k])]
            check(not differ, "enemies: the same as make_cotm2.py's copy, key for key %s" % [(named(out[k]), ref[k]) for k in differ][:1])

    # what format 2 can't say, or this tool can't tell: a question each, never a guess
    m2 = copy.deepcopy(m)
    m2["behaviour"]["enemies"][0]["preload_shots"].append({"category": 11, "id": 0x65})
    m2["behaviour"]["shots"].append({"id": "stray", "slot": "0x89F00000", "think": "beside", "base": "legion_body"})
    m2["enemy_kit"]["enemies"]["DLL_SBomb"]["stats"].update(rare=0x60075, rare_chance=50)
    m2["item_slots"][0]["shot"] = {"type": 0, "module": "dllshotCerbs"}
    j = convert(m2, files, game)
    check(asks(j, "pworm", "preloads", "101"), "enemies: a preloaded game shot is a question")
    check(asks(j, "\"stray\"", "no shot of this mod"), "enemies: a script line no kit shot has is a question")
    check({"enemy": "sbomb", "item": "cerberus", "chance": 5} in j.out["loot"]["drops"], "enemies: a rare drop goes in loot too, in percent")
    check(asks(j, "poison-worm fires", "pworm-soul"), "enemies: an item whose declared shot and soul clone differ is a question")
    m3 = copy.deepcopy(m)
    m3["enemy_kit"]["enemies"]["DLL_PWorm"]["stats"] = {"hp": 10}
    m3["enemy_kit"]["recipes"][5]["params"]["strings"]["pdb_path"] = "VX_OTHER"
    m3["behaviour"]["enemies"][0]["options"] = {"bank": "VX_OTHER"}
    j = convert(m3, files, game)
    check(asks(j, "pworm plays the sound bank VX_OTHER"), "enemies: a script line's bank that isn't the enemy's voice is a question")
    check(asks(j, "pworm leaves out attack", "copied enemy's own"), "enemies: stats left out (the copy's own in format 1, 0 in format 2) are a question")
    check(asks(j, "pdb_path (VX_OTHER"), "enemies: a module's bank name that isn't the enemy's voice is a question")


def test_parts():
    k = recipes.HOST_UTILITY_FILL
    check(k == [[0x0C, 4, 0], [0x12, 0x18, 0], [0x44, 0x10, 0], [0x54, 0x40, 0xFF]], "parts: a utility row is still what host_weapons takes it for")
    check(set(modernize_items.SHEET) | {"special"} == set(itemslots.KINDS), "parts: every item kind has its icon sheet, or is known to have none")
    known = set(modernize.HEAD) | set(modernize.DROPPED) | set(modernize.NOT_YET) | set(modernize.TO_LEVELS) | {"format_version", "uuid", "options", "requires", "conflicts", "item_slots", "characters", "packages",
                                                                                     "overlays", "behaviour", "character_layout", "enemy_kit"}
    src = open(hodmod.__file__, encoding="utf-8").read()
    body = src[src.index("def parse_manifest("):src.index("class Patch:")]
    import re
    keys = set(re.findall(r'\bm\.get\("([a-z_]+)"', body)) | set(re.findall(r'\bm\["([a-z_]+)"\]', body))
    check(keys <= known, "parts: every key format 1 reads is known here %s" % sorted(keys - known))


if __name__ == "__main__":
    the_game = None if "--no-game" in sys.argv else modernize.find_game()
    print("the game's files: %s" % ("found" if the_game else "not here: those checks are skipped"))
    for t in (test_items, test_tables, test_loot, test_characters, test_files_and_options, test_nothing_lost, test_enemies):
        t(the_game)
    for t in (test_recipes, test_rom_icons, test_bad_files, test_chest_groups, test_dlc_conditions, test_todo_message, test_scripts, test_voice_cues, test_saves, test_command, test_parts):
        t()
    print("\n%s" % ("all passed" if not FAILS else "%d FAILED" % len(FAILS)))
    sys.exit(1 if FAILS else 0)
