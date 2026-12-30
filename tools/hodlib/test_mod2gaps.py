"""Offline tests of what format 2 got for Dana's mods (T-format2-gaps): list headers, typed commands, sprites of the scripts, one
sprite out of a recipe with several, a portrait laid out like another character's, a named line for Character Select, the game's
own texts, icons and chest groups for an item, a price without a sale. Made-up mods and files; no game is started.

  .venv/Scripts/python.exe -I tools/hodlib/test_mod2gaps.py
"""
import copy
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import (behaviourmod, gamenames, hodmod, hodmod2, hostparts, identity, itemslots, kinds, mod2check, modernize,  # noqa: E402
                    modernize_chars, modmatch, opd, resrecipes, sharedchars, shareditems, sharedpack, testmods2, txrc)
import test_shareditems as rows_of  # noqa: E402  (its made-up game tables)
import test_mod2check as loader  # noqa: E402  (its Loader and stamp)

FAILS = []
SIMON, JONATHAN = "game:character/simon", "game:character/jonathan"


def check(ok, what):
    print("%s  %s" % ("ok  " if ok else "FAIL", what))
    if not ok:
        FAILS.append(what)


def nathan(**keys):
    m, files = testmods2.nathan(1)
    m["characters"][0].update(keys)
    return m, files


def parse(m, files):
    return hodmod2.parse(m, tuple(files))


def refused(m, files, path, words):
    try:
        parse(m, files)
        why = "NOTHING, expected %s" % path
        ok = False
    except hodmod2.Mod2Error as e:
        why, ok = str(e), e.path == path and words in str(e)
    check(ok, "refused: %s" % why)


# ------------------------------------------------------------------ list headers
def test_headers():
    m, files = nathan(slot_names={"special": "Action Card", "enchanted": {"en": "Attribute Card", "ja": "属性カード"}, "head": "Hats"})
    m["characters"].append({"id": "game:character/alucard", "slot_names": {"enchanted": "Familiar"}})
    mod = parse(m, files)
    hero = mod.characters[0]
    check({s: t.langs["en"] for s, t in hero.slot_names.items()} == {"special": "Action Card", "enchanted": "Attribute Card", "head": "Hats"},
          "slot_names: read")
    check(sorted(mod.text_keys) == ["slot-name.hero.enchanted", "slot-name.hero.head"], "a header older builds can't show is a text by name: %s" % sorted(
        mod.text_keys))
    rows = kinds.header_rows(mod)
    alucard = identity.official("character", 2)
    check([(r["slot"], r["at"], r["characters"], r["text"], "key" in r) for r in rows] == [
        ("rb", 12, [hero.uuid], "Action Card", False), ("enchanted", 13, [hero.uuid], "Attribute Card", True), ("head", 2, [hero.uuid], "Hats", True),
        ("enchanted", 13, [alucard], "Familiar", False)], "the engine's rows: %s" % rows)
    old, lost = kinds.old_headers(rows)
    check([r["text"] for r in old] == ["Action Card", "Attribute Card", "Familiar"] and lost == ["Hats"] and not any("key" in r for r in old),
          "an older build: the English one where it can, and what is lost is told")
    text = kinds.files_text(kinds.merge([(mod.id, mod.uuid, mod.title, {"menu_labels": old})]), {})["menu_labels.txt"]
    check(text.splitlines() == ["kinds 1", "label rb %s nathan-01 Action Card" % hero.uuid, "label enchanted %s nathan-01 Attribute Card" % hero.uuid,
                                "label enchanted %s nathan-01 Familiar" % alucard], "its file: %r" % text)
    ids = [dict(r, id=0xFFFE0010 + n) if "key" in r else r for n, r in enumerate(rows)]
    text = kinds.files_text(kinds.merge([(mod.id, mod.uuid, mod.title, {"menu_labels": ids})]), {})["menu_labels.txt"]
    check(text.splitlines()[0] == "kinds 2" and "header 2 %s nathan-01 fffe0012" % hero.uuid in text and "label rb %s" % hero.uuid in text,
          "a new build's file: %r" % text)
    b = [{"slot": "enchanted", "at": 13, "characters": [alucard], "text": "Demon"}]
    mods = [("old", "u0", "Old", {"menu_labels": [{"slot": "enchanted", "characters": [2, 12], "text": "Soul"}]}),
            ("a", "u1", "A", {"menu_labels": [rows[3]]}), ("b", "u2", "B", {"menu_labels": b})]
    gone = kinds.drop_numbered_icons(mods, "menu_labels")
    check(gone == [("Old", 2, "enchanted")] and mods[0][3]["menu_labels"][0]["characters"] == [12], "a format 1 mod's header for the same character: %s" % gone)
    check(kinds.last_headers(mods) == [("A", "Familiar")] and kinds.merge(mods)["menu_labels"][-1]["text"] == "Demon", "of two mods' the lower one is shown")
    for v, path, words in (({"hat": "x"}, ".hat", "equipment slot's name"), ({"head": ""}, ".head", "1 to 1023"), ({"head": "a\nb"}, ".head", "one line"),
                           ({"head": " a"}, ".head", "no space"), ({"head": {"en": "a", "ja": "x" * 81}}, ".head.ja", "1 to 80"), ({"head": 5}, ".head", "a string")):
        refused(*nathan(slot_names=v), "characters[0].slot_names" + path, words)
    refused(*nathan(slot_names=["a"]), "characters[0].slot_names", "an object")
    m2 = dict(m, text_keys={"slot-name.hero.head": "mine"})
    refused(m2, files, "text_keys.slot-name.hero.head", "slot_names")


def test_start_files():
    """The Mod Loader's start: the headers of the mods that are on, as the game's file."""
    from hodlib import textkeys
    from modloader import modloader as ml
    m, files = nathan(slot_names={"special": "Action Card", "head": {"en": "Hats", "ja": "帽子"}})

    class Patch:
        def __init__(self, m, files):
            self.m = mod2check.shim(parse(m, files))
            self.uuid = m["uuid"]
    act = [{"id": m["id"], "title": m["title"], "patch": Patch(m, files), "check": {"plan": {"features": ["behaviour"], "fork_text_keys": True}}}]
    plan = ml._kinds_plan(act, {}, lambda f: True)
    check(not plan["notes"] and plan["feats"].get("kinds") and len(plan["mods"]) == 1, "a mod with headers alone is one of the start's kinds: %s" % plan["notes"])
    got = ml._kinds_tables({"exe": None}, plan, [], lambda f: True)
    rows = textkeys.assign([(u, k) for u, k in plan["text_keys"] if k], textkeys.load_pins(ml.DATA))[0]
    n = next(n for n, (_u, key, _t) in rows.items() if key == "slot-name.hero.head")
    hero = m["characters"][0]["uuid"]
    want = ["kinds 2", "label rb %s nathan-01 Action Card" % hero, "header 2 %s nathan-01 %08x" % (hero, textkeys.text_id(n))]
    check(got["texts"]["menu_labels.txt"].splitlines() == want and "menu-icons" in got["feats"], "menu_labels.txt: %r" % got["texts"]["menu_labels.txt"])
    old = ml._kinds_plan(act, {}, lambda f: f != kinds.HEADERS_FEATURE)
    got = ml._kinds_tables({"exe": None}, old, [], lambda f: f != kinds.HEADERS_FEATURE)
    check(got["texts"]["menu_labels.txt"].splitlines() == ["kinds 1", want[1]] and any('"Hats"' in x for x in old["notes"]), "a build without them: %s" % old["notes"])


# ------------------------------------------------------------------ typed commands
def test_commands():
    m, files = nathan(commands={"weapon-skill": "tackle"})
    mod = parse(m, files)
    p = mod2check.shim(mod)
    check(p["mod2_problem"] is None and p["behaviour"]["characters"]["hero"]["commands"] == "commands-1", "commands: the engine's host entry names a data file")
    tackle = mod.item("tackle").uuid
    data = mod2check.commands_data(mod, {tackle: 37}.__getitem__)
    check(data == {"commands-1": {"martial_query": [{"command": 0, "type": 10, "art": 37}]}}, "with this start's number: %s" % data)
    behaviourmod.check_commands(data["commands-1"])
    b = dict(p["behaviour"], commands_data=data, characters_data={"hero": {}}, items_data=None)
    check(behaviourmod.data_names(b)[-1] == "commands-1" and behaviourmod.loader_data(b)["commands-1"] == data["commands-1"], "the start writes it")
    arts = hodmod2.command_names(behaviourmod.host_template("jonathan"))
    check(len(arts) == 4 and all(a.startswith("game:martial/") for a in arts), "Jonathan's commands by the game's arts: %s" % (arts,))
    m, files = nathan(host=JONATHAN, commands={arts[2]: "weapon-skill", arts[1]: None, arts[0]: "game:martial/tackle"})
    c = parse(m, files).characters[0]
    rows = mod2check.commands_data(parse(m, files), None)["commands-1"]["martial_query"]
    at = itemslots.index_of_id(gamenames.find("martial", "tackle").number)[1]
    check([x.place for x in c.commands] == [0, 1, 2] and rows == [{"command": 0, "type": 10, "art": at}, {"command": 1, "art": -1, "type": 10},
                                                                  {"command": 2, "art": -1, "type": 9}], "a game art, nothing and the weapon's skill: %s" % rows)
    other = testmods2.uid("other", "art")
    m, files = nathan(commands={"weapon-skill": {"uuid": other, "name": "Kick"}})
    mod = parse(m, files)

    class Slots:
        at, items = {}, {}
    why = mod2check._other_mods(mod, Slots)
    check(why is not None and "Kick" in why and "not on" in why, "another mod's art that is not on: %s" % why)
    Slots.at = {other: ("soul", 5)}
    check("no martial art" in mod2check._other_mods(mod, Slots), "another mod's item that is none")
    for v, path, words in (({"command-0": "tackle"}, ".command-0", "weapon-skill"), ({"weapon-skill": "card-01"}, ".weapon-skill", "is a soul"),
                           ({"weapon-skill": 11}, ".weapon-skill", "no slot numbers"), ({"weapon-skill": "game:weapon/mace"}, ".weapon-skill", "martial")):
        refused(*nathan(commands=v), "characters[0].commands" + path, words)
    refused(*nathan(host="game:character/fuma", commands={"weapon-skill": "tackle"}), "characters[0].commands", "no typed commands")
    refused(*nathan(commands=[]), "characters[0].commands", "an object")
    m, files = nathan(commands={"weapon-skill": "tackle"}, scripts=[])
    refused(m, files, "characters[0].commands", "scripts")


# ------------------------------------------------------------------ sprites and recipes
def sprite(names, palette, count=0):
    """The least of an .opd that has these page names and this palette, with one animation of 300 steps."""
    def text(s, size=16):
        b = s.encode()
        return bytes([len(b)]) + b + bytes(size - 1 - len(b))
    head1 = bytes(5) + text(palette) + bytes(0xA2 - 21) + bytes(16)
    pages = struct.pack(">H", len(names)) + bytes(14) + b"".join(text(n) + bytes(22) for n in names)
    frames = struct.pack(">H", count) + bytes(14) + (bytes(40) + b"\1\0\0\0\0" + bytes(8)) * count   # (one box each, no part)
    anims = struct.pack(">H", 1) + bytes(14) + bytes(33) + struct.pack(">H", 300) + bytes(4) + bytes(21 * 300)
    parts, at, table = [bytes(8), head1, pages, frames, anims], 36 + 40, b""
    for p in parts:
        table += struct.pack(">II", at, len(p))
        at += len(p)
    return b"\x03\x74" + bytes(22) + struct.pack(">H", 5) + bytes(6) + struct.pack(">I", at) + table + b"".join(parts)


def test_sprites():
    a, b = sprite(["f_a0.csr", "f_a1.csr"], "c_a.col"), sprite(["f_b0.csr"], "c_a.col")
    check(hostparts.opd_names(a) == (["f_a0.csr", "f_a1.csr"], ["c_a.col"]) and len(opd.records(a, "anim")) == 1, "an animation of more than 255 steps is read")
    long = opd.anim_like(opd.records(a, "anim")[0], [(0, 5)])
    check(opd._keys(long) == 1 and len(long) == 60, "and a short one can be made like it")
    made = {"data/x/p_a.opd": a, "data/x/p_b.opd": b, "data/x/f_a0.csr": b"0", "data/x/f_a1.csr": b"1", "data/x/f_b0.csr": b"2", "data/x/c_a.col": b"c",
            "n.dat": b"n"}

    def taken(*names):
        return sorted(n.rpartition("/")[2] for n in sharedpack._taken(hodmod2.ArtRecipe("r", "k", {}, names), made))
    check(taken("P_A.OPD") == ["c_a.col", "f_a0.csr", "f_a1.csr", "p_a.opd"], "output: a sprite brings its pages and palette: %s" % taken("p_a.opd"))
    check(taken("p_a.opd", "p_b.opd") == ["c_a.col", "f_a0.csr", "f_a1.csr", "f_b0.csr", "p_a.opd", "p_b.opd"] and taken("n.dat") == ["n.dat"], "output: a list; one file")
    try:
        taken("p_c.opd")
        check(False, "output: a file the recipe doesn't make")
    except sharedpack.PackError as e:
        check("no file named p_c.opd" in str(e), "output: %s" % e)
    m, files = nathan()
    m["art"] = [{"id": "all", "kind": "rom-sprite", "params": {}, "output": ["p_a.opd", "p_b.opd"]}, {"id": "one", "kind": "rom-sprite", "params": {}, "output": "p_a.opd"}]
    m["sprites"] = [{"id": "fx", "art": {"art": "one"}}, {"id": "ring", "art": "files/art/whip/"}]
    mod = parse(m, files)
    check([a.output for a in mod.art] == [("p_a.opd", "p_b.opd"), ("p_a.opd",)] and [s.id for s in mod.sprites] == ["fx", "ring"], "sprites and outputs: read")
    check(mod.sprites[0].uuid == parse(m, files).sprites[0].uuid != mod.sprites[1].uuid and identity.is_uuid(mod.sprites[0].uuid), "a sprite's own uuid is always the same")
    tags = sharedpack.tags_of([mod])
    got = {s["id"]: s["path"] for s in mod2check._sprites(mod, tags)}
    check(got["fx"] == "data/opd/skill/oh/p_%s.opd" % tags[mod.sprites[0].uuid] and mod2check.shim(mod)["behaviour"]["assets"]["sprites"][-2]["id"] == "fx",
          "scripts find it by its id: %s" % got)
    data = {s["id"]: s for s in mod2check.sprite_data(mod, tags)}
    whip = tags[mod.item("hunter-whip").uuid]
    check(data["hunter-whip"] == {"id": "hunter-whip", "path": "data/opd/weapon/wp/p_%s.opd" % whip, "names": None, "name": "p_" + whip} and
          behaviourmod.assets_data({"sprites": list(data.values()), "sounds": []})["sprites"]["fx"]["name"] == "p_" + tags[mod.sprites[0].uuid],
          "a weapon's first sprite too, with the name the game knows it by")
    notes = []
    out, opds = sharedpack._item_art(mod.sprites[0], "0badcafe", files, {"one": {"p_a.opd": a, "f_a0.csr": b"0", "f_a1.csr": b"1", "c_a.col": b"c"}}, notes, "sprites: fx")
    check(opds == ["data/opd/skill/oh/p_0badcafe.opd"] and len(out) == 4 and all("0badcafe" in n for n in out) and not notes, "its files, named by its tag: %s" % sorted(out))
    try:
        sharedpack._item_art(mod.sprites[0], "0badcafe", files, {"one": {"p_a.opd": a, "p_b.opd": b}}, notes, "sprites: fx")
        check(False, "two sprites in one")
    except sharedpack.PackError as e:
        check('"output"' in str(e), "two sprites in one: %s" % e)
    boxes = {"files/box.json": b'{"0": [[-4, -8, 10, 8], [1, 2, 3, 4]], "2": []}'}
    m3 = dict(m, items=[dict(m["items"][0], art={"art": "all"}, hit_boxes="files/box.json")] + m["items"][1:])
    item = parse(m3, dict(files, **boxes)).items[0]
    a3 = sprite([], "c_a.col", 3)
    out, opds = sharedpack._item_art(item, "0badcafe", boxes, {"all": {"p_a.opd": a3, "p_b.opd": a3, "c_a.col": b"c"}}, notes)
    recs = [opd.records(out[p], "frame") for p in opds]
    check(len(opds) == 2 and recs[0] == recs[1] and [r[40] for r in recs[0]] == [2, 1, 0] and struct.unpack_from(">hhhh", recs[0][0], 45) == (-4, -8, 10, 8) and
          opd.records(out[opds[0]], "anim") == opd.records(a3, "anim"), "hit_boxes: in every sprite of the weapon, the other frames as they were")
    check(opd.with_boxes(a3, {1: [[0, 0, 0, 0]]}) == a3, "hit_boxes: the same boxes give the same file")
    for raw, words in ((b'{"3": []}', "no frame 3"), (b'{"a": []}', "no frame number"), (b'{"0": [[1, 2, 3]]}', "boxes [x, y"), (b"[", "hit_boxes"), (b"{}", "an object")):
        try:
            sharedpack._item_art(item, "0badcafe", {"files/box.json": raw}, {"all": {"p_a.opd": a3, "c_a.col": b"c"}}, notes)
            check(False, "hit_boxes: %r" % raw)
        except sharedpack.PackError as e:
            check(words in str(e), "hit_boxes: %s" % e)
    env = mod2check.Env("x.exe", True, lambda f: True, True, lambda n: True)
    raw = dict(m3, art=[], items=[dict(m["items"][0], hit_boxes="files/box.json")] + m["items"][1:], sprites=[])
    why = mod2check.readiness(parse(raw, dict(files, **boxes)), env, None, dict(files, **{"files/box.json": b"{}"}))[0]
    check(why and "hunter-whip: hit_boxes" in why and mod2check.readiness(parse(raw, dict(files, **boxes)), env, None, dict(files, **boxes))[0] is None,
          "hit_boxes: a bad file is told in the mod list: %s" % why)
    refused(dict(m, items=[dict(m["items"][1], hit_boxes="files/box.json")] + m["items"][2:]), dict(files, **boxes), "items[0].hit_boxes", "art of its own")
    # a data file by the recipe an "art" entry runs too: the run's other files are the shared package's
    params = {"files": {n: "files/icons/whip.png" for n in ("graves_down_spike.png", "graves_diagonal_spike.png")}}
    m3 = dict(m, art=m["art"] + [{"id": "body", "kind": "cotm-nathan-art", "params": params, "output": "p_nathan.opd"}])

    class Patch:
        m = {"mod2": parse(m3, files)}
    key = json.dumps(["cotm-nathan-art", resrecipes.parse("cotm-nathan-art", params)], sort_keys=True)
    check(hodmod._art_run(Patch, key) and not hodmod._art_run(Patch, key.replace("whip.png", "x.png")), "a data file and art of one run")
    check(sharedpack.needs_package(parse({k: v for k, v in m.items() if k not in ("items", "characters", "loot")}, files)), "a mod with sprites alone has files in the package")
    for v, path, words in (([{"id": "tackle", "art": {"art": "one"}}], "sprites[0].id", "an item's id"), ([{"id": "a", "art": {"art": "two"}}], "sprites[0].art.art", "no art recipe"),
                           ([{"id": "a"}], "sprites[0]", 'needs "art"'), ([{"id": "a", "art": {"art": "one"}}] * 2, "sprites[1].id", "twice")):
        refused(dict(m, sprites=v), files, path, words)
    refused(dict(m, scripts=[], characters=[]), files, "sprites", "only scripts use it")
    for v, words in (([], "the name of a file"), (["a", "A"], "twice"), (5, "a list")):
        refused(dict(m, art=[dict(m["art"][0], output=v), m["art"][1]]), files, "art[0].output", words)
    # online: only the character's own script has them, so they are free; a script that hears everyone counts with them
    free = modmatch.rules(m, files)
    m2 = dict(m, scripts=m["scripts"] + [{"id": "all", "lua": "files/hero.lua"}])
    a, b = modmatch.rules(m2, files), modmatch.rules(dict(m2, sprites=m["sprites"][:1]), files)
    check("other changes" not in free["why"] and a["fp"] != b["fp"], "online: sprites count only with scripts that must match: %s" % free["why"])


# ------------------------------------------------------------------ menu pictures, select voice
def test_character():
    m, files = nathan(menu_like="game:character/julius", select_voice={"art": "se", "cue": "HERO_HI", "cue_ja": "HERO_HAI"})
    m["art"] = [{"id": "se", "kind": "rom-sound", "params": {}}]
    c = parse(m, files).characters[0]
    check(sharedchars.menu_layout(c.menu_like) == {"reference": "dlc:11", "slot": 3} and c.select_cue == {"cue": "HERO_HI", "cue_ja": "HERO_HAI"}, "menu_like, select_voice: read")
    simon = hodmod2.Ref("game", "character", "simon", identity.official("character", 10), 10)
    check(sharedchars.menu_layout(simon) == sharedchars.MENU_LAYOUT, "Simon's is the layout without it")
    check(sharedchars.menu_layout(hodmod2.Ref("game", "character", "soma", identity.official("character", 1), 1)) == {"reference": "base", "slot": 0}, "a base game character's")
    refused(*nathan(menu_like="game:character/axe-armor"), "characters[0].menu_like", "no menu pictures")
    m2, files2 = nathan(menu_like="simon")
    for k in ("menu_art", "hud_icon", "menu_boxes"):
        m2["characters"][0].pop(k, None)
    m2["characters"][0]["hud_icon"] = "files/icons/whip.png"
    refused(m2, files2, "characters[0].menu_like", "menu_art")
    for v, path, words in (({"art": "se", "cue_ja": "X"}, "", '"cue"'), ({"art": "se", "cue": ""}, ".cue", "name of a cue"), ({"art": "se", "line": "x"}, ".line", "no such key")):
        m2 = copy.deepcopy(m)
        m2["characters"][0]["select_voice"] = v
        refused(m2, files, "characters[0].select_voice" + path, words)


# ------------------------------------------------------------------ an item's texts, icon, price and chests
def test_items():
    m, files = nathan()
    m["items"] += [{"id": "rod", "uuid": testmods2.uid("rod"), "kind": "weapon", "copy_of": "game:weapon/mace", "name": "game:text/shield-rod",
                    "description": "game:text/extra-effective-when-paired-with-a-shield", "icon": "game:icon/shield-rod",
                    "shop": {"price": 25000, "unlock": "never"}, "chests_like": "game:weapon/confodere"},
                   {"id": "gift", "uuid": testmods2.uid("gift"), "kind": "armor", "blank": True, "name": "Gift", "shop": {"price": 0, "unlock": "never"}}]
    mod = parse(m, files)
    rod, gift = mod.item("rod"), mod.item("gift")
    check(rod.name.game == (0, 68) and rod.name.get("ja") == "Shield Rod" and rod.shop == {"price": 25000, "class": 0} and rod.icon.cell == 66 and
          gift.shop == {"price": 0, "class": 0}, "read")
    fake = rows_of.fake_files()
    fake = dict(fake)
    t = "data/player/weaponset.dat"
    at = 20 + itemslots.index_of_id(gamenames.find("weapon", "confodere").number)[1] * itemslots.KINDS["weapon"].size
    fake[t] = fake[t][:at] + struct.pack(">HH", 110, 1) + fake[t][at + 4:]
    rows = shareditems.rowsource(fake.get)
    text = {lang: fake[itemslots.bank_target(itemslots.BASE, lang)] for lang in itemslots.LANGS}
    only = parse(dict(m, items=m["items"][-2:], characters=[], loot={}, scripts=[]), files)
    b = shareditems.build([only], {}, rows, text, fake[itemslots.table_target("martial", itemslots.BASE)])
    check(not b.problems, "built: %s" % b.problems)
    row = bytes(4) + shareditems.row_of(b, rod.uuid)
    cls, price = itemslots.SHOP["weapon"]
    got = struct.unpack_from(">HH", row, hodmod2.POOL_AT["weapon"]) + struct.unpack_from(">H", row, hodmod2.ICON_AT["weapon"]) + \
        struct.unpack_from(">H", row, cls) + struct.unpack_from(">I", row, price)
    check(got == (110, 1, 66, 0, 25000), "its row: chest group, icon, not on sale, price: %s" % (got,))
    bank = {lang: txrc.read(b.banks[lang])[1][0] for lang in ("en", "ja")}
    g1, g2 = itemslots.KINDS["weapon"].groups
    own = {lang: (bank[lang][g1][-1], bank[lang][g2][-1]) for lang in bank}
    check(own["ja"] == ("ja 0/68", "ja 1/68") and own["en"] == ("en 0/68", "en 1/68"), "the player's own text in each language: %s" % own)
    b = shareditems.build([only], {}, rows)
    check(txrc.read(b.banks["ja"])[1][0][g1][-1] == "Shield Rod", "the English one without the game's text")
    fake[t] = fake[t][:at] + struct.pack(">HH", 110, 0) + fake[t][at + 4:]
    b = shareditems.build([only], {}, shareditems.rowsource(fake.get), text)
    check(b.refused and "none of the game's chests" in b.problems[0], "a game item in no chest by chance: %s" % b.problems)
    x = {"id": "x", "uuid": testmods2.uid("x"), "kind": "weapon", "blank": True, "name": "X"}
    n = len(m["items"])
    for v, path, words in (({"name": "game:text/shield-rods"}, ".name", "did you mean game:text/shield-rod"), ({"icon": "game:icon/rod"}, ".icon", "no icon named"),
                           ({"kind": "armor", "icon": "game:icon/shield-rod"}, ".icon", "weapon icons"), ({"chests_like": "x"}, ".chests_like", "item of the game"),
                           ({"chests_like": "game:spell/heal"}, ".chests_like", ""), ({"kind": "spell", "chests_like": "game:weapon/mace"}, ".chests_like", "by chance"),
                           ({"shop": {"price": 0}}, "", "1 to"), ({"shop": {"price": -1, "unlock": "never"}}, "", "1 to"),
                           ({"shop": {"price": 0.0, "unlock": "never"}}, "", "1 to"), ({"shop": {"price": False, "unlock": "never"}}, "", "1 to")):
        refused(dict(m, items=m["items"] + [dict(x, **v)]), files, "items[%d]%s" % (n, path), words)
    parts = {only.uuid: sharedpack.Part("", {}, {}, {}, {}, {}, ())}
    _pages, doc = sharedpack.items_doc([only], parts)
    check("icon" not in next(e for e in doc["items"] if e["uuid"] == rod.uuid), "the icon is the row's own: nothing to tell the game")


def test_weapon_rows():
    """In a mod with scripts a plain weapon strikes by itself; a glyph and a skill wait for a script's claim."""
    env = mod2check.Env("x.exe", True, lambda f: True, True, lambda n: True)
    m, files = nathan()
    base = {"kind": "weapon", "name": "W"}
    m["items"] += [dict(base, id="mace", uuid=testmods2.uid("a"), copy_of="game:weapon/mace"),
                   dict(base, id="cast", uuid=testmods2.uid("b"), blank=True, glyph=True),
                   dict(base, id="hand", uuid=testmods2.uid("c"), blank=True, set={"+0x8": ["u32", 19]}),
                   dict(base, id="hand-2", uuid=testmods2.uid("d"), blank=True, set={"+0x8": ["u32", 4]})]
    mod = parse(m, files)

    shim = mod2check.shim(mod)

    class Patch:
        uuid = mod.uuid
        m = shim

    class Slots:
        at = {i.uuid: (i.kind, n) for n, i in enumerate(mod.items)}

        @classmethod
        def info(cls, u):
            kind, n = cls.at[u]
            return {"kind": kind, "type": itemslots.KINDS[kind].type, "index": n, "id": n, "uuid": u}

    class Start:
        sounds, select, voices, tags = {}, {}, set(), sharedpack.tags_of([mod])
    Start.env = env
    rows = {i: native for _k, i, native in mod2check._behaviour_plan(Patch, Start, Slots, None)["rows"]}
    got = {i.id: rows.get(n) for n, i in enumerate(mod.items)}
    check([got[x] for x in ("hunter-whip", "mace", "hand-2", "cast", "hand", "card-01")] == [True, True, True, False, False, False],
          "native: %s" % {k: v for k, v in got.items() if v})


# ------------------------------------------------------------------ hodtools modernize
def test_modernize():
    class Job:
        raw = {"data": {"cmd": "files/c.json"}}
        files = {"files/c.json": json.dumps({"martial_query": [{"command": 0, "art": 11, "type": 10}]}).encode()}
        said = {}

        def known(self, at, what):
            return ("tackle", None) if at == ("martial", 11) else (None, what + "?")

        def converted(self, text, *paths):
            self.text = text

        def decide(self, paths, why, choices, **_k):
            self.why = why
    j, out = Job(), {"id": "nathan"}
    modernize_chars._commands(j, {"data": {"cmd": "files/c.json"}}, {"host": "simon", "commands": "cmd"}, out, ("p",))
    check(out["commands"] == {"weapon-skill": "tackle"}, "a command file by names: %s" % out)
    j.files = {"files/c.json": b'{"martial_query": [{"command": 0, "art": 12, "type": 10}]}'}
    modernize_chars._commands(j, {"data": {"cmd": "files/c.json"}}, {"host": "simon", "commands": "cmd"}, {"id": "n"}, ("p",))
    check("martial art 12" in j.why, "an art nobody has: asked: %s" % j.why)
    check(modernize_chars._laid_out_like({"reference": "dlc:11", "slot": 3}) == "game:character/julius" and
          modernize_chars._laid_out_like({"reference": "dlc:15", "slot": 9}) == SIMON and modernize_chars._laid_out_like({"reference": "x"}) is None, "whose layout a portrait has")
    class Texts:
        items, text_order = [], []
        out = {"text_keys": {"new-game": "Mine"}}
        used_ids = {"text_keys": set()}

        @staticmethod
        def note(text):
            pass
    modernize_chars._name_texts(Texts, {"en": {14: ["New Game\nmore", "Other"]}, "ja": {14: ["J", "Other"]}}, [(14, 0, "New Game"), (14, 1, "Other")])
    check(Texts.out["text_keys"] == {"new-game": "Mine", "new-game-2": {"en": "New Game\nmore", "ja": "J"}, "other": "Other"}, "a package's loose texts beside the "
          "author's own: %s" % Texts.out["text_keys"])
    run = modernize_chars.Run(("p",), "cotm-nathan-art", {"files": {n: "files/a.png" for n in ("graves_down_spike.png", "graves_diagonal_spike.png")}}, "c_wpf0.col", "t")

    class Runs:
        runs = [run]
    check(modernize_chars.maker(Runs, ["p_wpf0.opd", "p_wpf2.opd"]) is run and modernize_chars.maker(Runs, ["p_wpf9.opd"]) is None, "which recipe makes a sprite format 1 didn't name")

    class Groups:
        left = []

        def left_out(self, text, *paths):
            self.left.append((text, paths))
    gate = {"writes": [{"target": {"module": "dllShanoa.dll", "guest_func": "0x832513A8"}}]}
    g = Groups()
    check(modernize.Job.built_in(g, [gate]) and g.left and not modernize.Job.built_in(g, [gate, {"writes": [{"target": {"module": "a.dll"}}]}]) and
          not modernize.Job.built_in(g, [{"writes": []}]), "Shanoa's weapon gate is built in; any other change is asked about")


if __name__ == "__main__":
    for test in (test_headers, test_start_files, test_commands, test_sprites, test_character, test_items, test_weapon_rows, test_modernize):
        print("-- " + test.__name__)
        test()
    print("\n%s" % ("all passed" if not FAILS else "%d FAILED" % len(FAILS)))
    sys.exit(1 if FAILS else 0)
