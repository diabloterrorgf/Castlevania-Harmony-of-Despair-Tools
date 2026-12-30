"""Offline test of a start with format 2 mods and format 1 mods together: the sync, then modloader.start_setup. Every number
of the start (openhod_ids.json, the package's tables, text and .def files, hodmods\\items.json, the base martial arts table and
the script data) must be the same by UUID, the select voices must be in the script data, and a start whose package is not the
one of the mods that are on must stop. On the player's own game files (read only), with a made-up game exe, content folder and
loader data in %TEMP%; no game is started.

  py -3 -I tools/modloader/test_mods2_start.py      (skips when the game's files are not in this checkout)
"""
import json
import os
import re
import shutil
import struct
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_mods2_package as pk  # noqa: E402
from charhost import charbuild  # noqa: E402
from hodlib import behaviourmod, charmodules, hodmod, itemslots, mod2check, sharedpack, testmods2, txrc  # noqa: E402

base, check = pk.base, pk.check
FEATURES = sorted(base.FORK | {"fields", "motions", "ids", "kinds", "heap-grow", "menu-icons"})
CARDS = ("rusty-01", "nathan-01", "rusty-02", "nathan-02")


def old_mod(mid, **block):
    return dict({"format": "hodmod", "format_version": 1, "id": mid, "uuid": testmods2.uid(mid), "title": mid.title(), "version": 1},
                **block)


def old_mods():
    """Format 1 mods: a glyph, two martial arts, and a script with a sound bank of its own."""
    arts = [{"id": n, "uuid": testmods2.uid("kicks", "item", n), "kind": "martial", "tested_index": 12 + k, "blank": True,
             "text": {"en": [n.title(), ""]}} for k, n in enumerate(("kick", "chop"))]
    horn = old_mod("horn", needs=["behaviour"], behaviour={
        "api": 1, "families": ["harmonyrecomp"], "scripts": [{"id": "main", "lua": "files/behaviour/main.lua"}],
        "assets": {"sounds": [{"id": "horn", "bank": "data/sound/SE_HORN.xsb"}]}})
    return [base.glyph_mod("alpha"), (old_mod("kicks", needs=["item-slots"], item_slots=arts), {}),
            (horn, {"files/behaviour/main.lua": b"-- horn\n"})]


class Start(pk.Site):
    def __init__(self, tmp, read, more=()):
        super().__init__(tmp, read)
        features = sorted(set(FEATURES) | set(more))
        self.exe = os.path.join(tmp, "game", "harmonyrecomp.exe")
        os.makedirs(os.path.dirname(self.exe))
        try:   # (the check of a format 1 mod reads the program; nothing writes it)
            os.link(pk.EXE, self.exe)
        except OSError:
            shutil.copy(pk.EXE, self.exe)
        with open(os.path.join(os.path.dirname(self.exe), "openhod.json"), "w") as f:
            json.dump({"openhod": 1, "hodfork": 1, "version": "test", "mod_host_api": 2, "marks": [], "features": features}, f)
        type(self.loader.m).stamp = set(features)
        self.loader.exe = self.cfg["exe"] = self.exe
        self.ml.DATA = os.path.join(tmp, "loader_data")
        os.makedirs(self.ml.DATA, exist_ok=True)

    def start(self):
        return self.ml.start_setup(self.cfg, check_needs=False)

    def refused(self):
        try:
            self.start()
        except (hodmod.PatchError, self.ml.chapterpack.PackError) as e:
            return str(e)
        return ""

    def script_path(self, mid, name):
        return os.path.join(self.ml.HODMODS.feature_root(), "behaviour", mid, name)

    def script(self, mid, name):
        with open(self.script_path(mid, name), encoding="utf-8") as f:
            return f.read()

    def served(self, target):
        """The file this start hands the game at a game path (HOD_REDIRECTS)."""
        with open(self.ml.HODMODS.start_redirects, encoding="utf-8") as f:
            for line in f:
                cells = line.rstrip("\r\n").split("\t")
                if cells[0].replace("\\", "/").lower() == target.lower():
                    p = cells[1] if os.path.isabs(cells[1]) else os.path.join(os.path.dirname(f.name), cells[1])
                    with open(p, "rb") as g:
                        return g.read()
        return None


def same_numbers(s, what):
    """Every place a number is written, against openhod_ids.json."""
    ids = pk.agree(s, what)
    wrong = []
    with open(os.path.join(os.path.dirname(s.exe), "hodmods", "items.json"), encoding="utf-8") as f:
        listed = {i["uuid"]: i["id"] for i in json.load(f)["items"]}
    wrong += [("items.json", u) for u, n in ids.items() if listed.get(u) != n]
    k = itemslots.KINDS["martial"]
    table, text = s.served("data/player/%s.dat" % k.set), s.served("data/text/textres_en.txrc")
    names, count = txrc.read(text)[1][0][k.groups[0]], struct.unpack_from(">I", table, 8)[0]
    arts = {u: itemslots.index_of_id(n)[1] for u, n in listed.items() if itemslots.index_of_id(n)[0] == "martial"}
    name = {e["uuid"]: e["name"] for e in s.doc(mod2check.IDS_FILE)["items"]}
    for u, n in arts.items():
        word = struct.unpack_from(">I", table, 20 + n * k.size + k.text[0] - 4)[0] if n < count else None
        got = names[word] if word is not None else None
        if got != name.get(u, got) or got in (None, "", itemslots.PLACEHOLDER[0]):
            wrong.append(("martial", u, got))
    check(count == max(arts.values()) + 1 and len(table) == 20 + count * k.size, "%s: the base martial table ends with the last "
          "art (%d rows)" % (what, count))
    seen = 0
    for mid in CARDS:
        if not s.loader.store["hodmods.json"][mid]["enabled"]:
            continue
        for local, e in json.loads(s.script(mid, "items.json")).items():
            seen += 1
            if e["uuid"] != testmods2.uid(mid, "item", local) or e["id"] != ids[e["uuid"]] or \
                    (e["kind"], e["index"]) != itemslots.index_of_id(e["id"]):
                wrong.append((mid, local))
        rows = {tuple(map(int, x.split()[1:3])) for x in s.script(mid, "behaviour.txt").splitlines() if x.startswith("row ")}
        for local, e in json.loads(s.script(mid, "items.json")).items():
            if e.get("cast") and (e["cast"], e["index"]) not in rows:
                wrong.append((mid, "row of " + local))
    check(not wrong, "%s: items.json, the martial table and text, and the scripts' items and rows say the same (%d in scripts) %s" % (
        what, seen, wrong[:4]))
    return ids, arts


def main_test(tmp, read):
    s = Start(tmp, read)
    ld = s.loader
    ld.put(*old_mods())
    new = [testmods2.with_art(x, read) for x in (testmods2.rusty(1), testmods2.nathan(1), testmods2.rusty(2), testmods2.nathan(2))]
    ld.put(*new)
    listed, _st = ld.scan()
    check(all(m["status"] == "compatible" for m in listed.values()), "both forms fit: %s" % {
        i: m["reason"] for i, m in listed.items() if m["status"] != "compatible"})
    check("not up to date" in s.refused(), "no package yet: the start stops")
    bad = s.sync()
    check(not bad, "synced in %.1f s %s" % (s.took, bad))

    print("-- the start")
    st = s.start()
    check([m["id"] for m in st["act"]] == ["alpha", "kicks", "horn"] + list(CARDS), "every mod goes in")
    ids, arts = same_numbers(s, "start")
    kick, chop = (testmods2.uid("kicks", "item", n) for n in ("kick", "chop"))
    check([arts[u] for u in (kick, chop)] == [12, 13] and sorted(arts.values()) == [12, 13, 14, 15],
          "the format 1 arts keep 12 and 13, the others follow")
    tags = mod2check.item_tags(list(ids), [testmods2.uid(m, "character", "hero") for m in CARDS])
    files = s.doc("mod.json")["files"]
    lost = []
    for mid in CARDS:
        assets, hero = json.loads(s.script(mid, "assets.json")), json.loads(s.script(mid, "characters.json"))["hero"]
        for local, a in assets["sprites"].items():
            if a["path"] not in files or tags[testmods2.uid(mid, "item", local)] not in a["path"]:
                lost.append((mid, local))
        v = hero.get("select_voice") or {}
        bank = assets["sounds"].get(v.get("bank")) or {}
        want = s.doc("mod.json")["select_voice"][testmods2.uid(mid, "character", "hero")]
        if bank.get("xsb") != want["bank"] or bank.get("xwb") not in files or want["bank"] not in files or \
                (v.get("cue"), v.get("cue_ja")) != (want["cue"], want["cue_ja"]):
            lost.append((mid, "select voice", v, bank))
    check(not lost, "the scripts' sprites and select voices are files of the package %s" % lost[:3])
    check(json.loads(s.script("horn", "assets.json"))["sounds"]["horn"]["xsb"] == "data/sound/SE_HORN.xsb",
          "a format 1 script's sound bank is as it was")
    before = s.served("data/player/martialartsset.dat")
    s.start()
    check(s.served("data/player/martialartsset.dat") == before and same_numbers(s, "again")[0] == ids, "a second start: the same")
    old, type(ld.m).stamp = type(ld.m).stamp, set(FEATURES) | {mod2check.SELECT_VOICE}
    s.start()
    left = [mid for mid in CARDS if "select_voice" in json.loads(s.script(mid, "characters.json"))["hero"] or
            (os.path.exists(s.script_path(mid, "assets.json")) and json.loads(s.script(mid, "assets.json")).get("sounds"))]
    check(not left and json.loads(s.script("horn", "assets.json"))["sounds"]["horn"]["xsb"] == "data/sound/SE_HORN.xsb" and
          len(s.doc("mod.json")["select_voice"]) == len(CARDS),
          "a build that plays the select voices itself: none in the scripts, all in the package %s" % left)
    type(ld.m).stamp = old

    print("-- another build's art names")
    s.start()

    def art():
        return sorted(f for f in s.doc("mod.json")["files"] if f.startswith("data/menu/chara/"))
    was = art()
    type(ld.m).stamp = set(FEATURES) | {charmodules.ART_NAMES}
    check("not up to date" in s.refused(), "a build with the short names: it stops")
    check(not s.sync() and not s.refused(), "after a sync it starts")
    now = art()
    check(was and len(now) == len(was) and all(len(f.split("/")) == 5 for f in was) and
          all(re.match(r"data/menu/chara/c[0-9A-F]{8}_\w+\.dds$", f) for f in now), "only the short names now %s" % now[:2])
    type(ld.m).stamp = old
    check("not up to date" in s.refused(), "back to an older build: it stops")
    check(not s.sync() and not s.refused() and art() == was, "after a sync it starts, with the older names")

    print("-- a package that isn't this start's")
    s.switch("rusty-01", False)
    check("not up to date" in s.refused(), "a mod off since: it stops")
    check(not s.sync() and not s.refused(), "after a sync it starts")
    same_numbers(s, "one off")
    s.switch("rusty-01", True)
    check(not s.sync() and not s.refused(), "on again and synced: it starts")
    ld.store["hodmods.json"]["nathan-01"]["order"] = 99
    why = s.refused()
    check("not up to date" in why, "another order: it stops (%s)" % why)
    check(not s.sync() and not s.refused(), "after a sync it starts")
    same_numbers(s, "another order")
    art = {"id": "jab", "uuid": testmods2.uid("jabs", "item", "jab"), "kind": "martial", "tested_index": 14, "blank": True,
           "text": {"en": ["Jab", ""]}}
    ld.put((old_mod("jabs", needs=["item-slots"], item_slots=[art]), {}))
    check("not up to date" in s.refused(), "a format 1 mod's new item takes one of its numbers: it stops")
    check(not s.sync() and not s.refused(), "after a sync it starts")
    _ids, arts = same_numbers(s, "one more art")
    check(sorted(arts.values()) == [12, 13, 14, 15, 16] and arts[art["uuid"]] == 14, "the new one at 14, the others after it")
    os.remove(os.path.join(s.folder(), mod2check.IDS_FILE))
    check("not up to date" in s.refused(), "no openhod_ids.json: it stops")
    check(not s.sync() and not s.refused(), "after a sync it starts")
    info = s.doc("mod.json")
    with open(os.path.join(s.folder(), "mod.json"), "w", encoding="utf-8") as f:
        json.dump(dict(info, mods=info["mods"][1:]), f)
    check("not up to date" in s.refused(), "a mod that could not be made and was left out: it stops")
    with open(os.path.join(s.folder(), "mod.json"), "w", encoding="utf-8") as f:
        json.dump(info, f)

    print("-- a format 1 character whose files would begin as an item's (B-tools-tag-format1-character-item)")
    bomb = testmods2.uid("rusty-01", "item", "bomb")
    def_path = "data/player/player_test13.def"   # (its package is never built: no game file has that hash)
    ld.put((old_mod("namesake", needs=["packages"], characters=[{"uuid": bomb[:8] + "-2222-4222-8222-222222222222", "name": "Namesake",
                                                                 "seat": 13, "package": "c", "def": def_path}],
                    packages=[{"id": "c", "title": "C", "built_package": 17, "uuid": testmods2.uid("namesake", "package"), "make": {
                        def_path: {"kind": "def-clone", "params": {"from": "dlc:15/data/player/player_simon.def", "from_sha256": "0" * 64,
                                                                   "size": 164, "check": [], "set": [[4, "u32", 13]]}}}}]), {}))
    check("not up to date" in s.refused(), "it comes: the package has to be made again")
    check(not s.sync() and not s.refused(), "after a sync it starts")
    path = json.loads(s.script("rusty-01", "assets.json"))["sprites"]["bomb"]["path"]
    check(bomb[:8] not in path and path in s.doc("mod.json")["files"], "the item's art has another name, the same in the script "
          "and in the package: %s" % path)
    s.switch("namesake", False)
    check(not s.sync() and not s.refused() and bomb[:8] in json.loads(s.script("rusty-01", "assets.json"))["sprites"]["bomb"]["path"],
          "it goes: the name is as it was")

    print("-- only format 1")
    for mid in CARDS:
        s.switch(mid, False)
    check(not s.sync() and not s.folder() and not s.refused(), "no format 2 mod on: no package asked for")
    n = struct.unpack_from(">I", s.served("data/player/martialartsset.dat"), 8)[0]
    check(n == 15, "the martial table has the format 1 arts only (%d rows)" % n)


def twin_test(tmp, read):
    print("-- a format 1 mod replaced by its format 2 form")
    s = Start(tmp, read)
    new = testmods2.with_art(testmods2.nathan(1), read)
    was = [{"id": i["id"], "uuid": i["uuid"], "kind": i["kind"], "tested_index": n, "blank": True, "text": {"en": [i["id"], ""]}}
           for i, n in ((next(x for x in new[0]["items"] if x["id"] == k), n) for k, n in (("tackle", 12), ("card-01", 130)))]

    def lines():
        with open(os.path.join(os.path.dirname(s.exe), "hodmods", "identity.txt"), encoding="utf-8") as f:
            rows = [x.split(" ", 3) for x in f.read().splitlines() if x.startswith("item ")]
        return {c[2]: int(c[1]) for c in rows}
    s.loader.put((old_mod("nathan-01", needs=["item-slots"], item_slots=was), {}), old_mods()[1])
    check(not s.sync() and not s.refused(), "the old form starts")
    old = lines()
    check(all(w["uuid"] in old for w in was), "identity.txt has its items")
    s.loader.put(new, testmods2.with_art(testmods2.rusty(1), read))
    check(not s.sync() and not s.refused(), "the new form starts")
    ids = {e["uuid"]: e["id"] for e in s.doc(mod2check.IDS_FILE)["items"]}
    moved = [w["id"] for w in was if ids[w["uuid"]] != old[w["uuid"]]]
    by = {n: u for u, n in ids.items()}
    now = lines()
    wrong = [u for u, n in now.items() if ids.get(u, n) != n or by.get(n, u) != u]
    check(moved and not wrong, "%s moved, and identity.txt says nothing against the package %s" % (", ".join(moved), wrong))
    check({u: n for u, n in now.items() if u not in ids} == {u: n for u, n in old.items() if u not in ids and n not in by},
          "the other mod's lines are as they were")


def off_test(tmp, read):
    """The numbers the game gets for the items of mods that are off: none (B-fork-off-mod-card-slot-emptied: it would put such
    an item where it was worn, find no row in any table and empty the slot at the stage's entry)."""
    print("-- mods that are off: the game gets no number for their items")
    s = Start(tmp, read)
    kinds = [("soul", 111), ("soul", 112), ("subweapon", 40), ("glyph", 12), ("spell", 27), ("consumable", 64), ("martial", 12)]
    things = [{"id": "%s-%d" % k, "uuid": testmods2.uid("things", "item", "%s-%d" % k), "kind": k[0], "tested_index": k[1], "blank": True,
               "text": {"en": [k[0].title(), ""]}} for k in kinds]
    s.loader.put((old_mod("things", needs=["item-slots"], item_slots=things), {}), base.glyph_mod("alpha"),
                 *[testmods2.with_art(x, read) for x in (testmods2.rusty(1), testmods2.nathan(1))])
    of = {"things": {t["uuid"] for t in things}, "alpha": {i["uuid"] for i in base.glyph_mod("alpha")[0]["item_slots"]},
          **{x[0]["id"]: {i["uuid"] for i in x[0]["items"]} for x in (testmods2.rusty(1), testmods2.nathan(1))}}

    def given():
        """{uuid: number} of the items the game can place: identity.txt's and the packages' declarations."""
        with open(os.path.join(os.path.dirname(s.exe), "hodmods", "identity.txt"), encoding="utf-8") as f:
            out = {c[2]: int(c[1]) for c in (x.split(" ", 3) for x in f.read().splitlines() if x.startswith("item "))}
        if s.folder():
            out.update({e["uuid"]: e["id"] for e in s.doc(mod2check.IDS_FILE)["items"]})
        listed = os.path.join(os.path.dirname(s.exe), "hodmods", "items.json")   # (none without an item)
        if os.path.exists(listed):
            with open(listed, encoding="utf-8") as f:
                assert {i["uuid"] for i in json.load(f)["items"]} <= set(out)
        return out
    bad = s.sync()
    check(not bad and not s.refused(), "all four start %s" % bad)
    first = given()
    check(set().union(*of.values()) == set(first), "each of their %d items has a number" % len(first))
    for off in (["things"], ["rusty-01"], ["things", "nathan-01"], ["things", "alpha", "rusty-01"], ["things", "alpha", "rusty-01", "nathan-01"]):
        for mid in of:
            s.switch(mid, mid not in off)
        want = set().union(*(of[m] for m in of if m not in off))
        got = []
        for _n in range(3):   # (several starts with them off)
            why = s.sync() or s.refused()
            got.append(why or set(given()))
        check(s.ml.HODMODS.start_on == {p.uuid for p in s.loader.m.patches() if p.id not in off}, "  (the start knows the mods that are on)")
        check(got == [want] * 3, "off: %s: only the other mods' items, three starts long %s" % (", ".join(off), [len(g) for g in got]))
    for mid in of:
        s.switch(mid, True)
    check(not s.sync() and not s.refused() and given() == first, "all on again: every item with the number it had")


def voices_test(tmp):
    print("-- select voices beside format 1 banks")
    horns = []
    for n in range(4):
        m, files = old_mods()[2]
        m = dict(m, id="horn-%d" % n, uuid=testmods2.uid("horn", str(n)), behaviour=dict(m["behaviour"], assets={"sounds": [
            {"id": "a%d" % k, "bank": "data/sound/SE_H%d_%d.xsb" % (n, k)} for k in range(3)]}))
        horns.append((m, files))
    ld = base.Loader(tmp).put(*horns, *[testmods2.rusty(n) for n in range(1, 6)], base.bare(6))
    mods, st = ld.scan()
    check(st.mod2.voices == {testmods2.uid("rusty-%02d" % n, "character", "hero") for n in (1, 2, 3)} and
          "room for 3" in mods["rusty-04"]["reason"] and "only a character with a script" in mods["rusty-06"]["reason"],
          "12 banks of format 1 mods leave 3 places: %s" % mods["rusty-04"]["reason"])
    old, type(ld.m).stamp = type(ld.m).stamp, set(FEATURES) | {mod2check.SELECT_VOICE}
    mods, st = ld.scan()
    check(st.mod2.voices == {testmods2.uid("rusty-%02d" % n, "character", "hero") for n in range(1, 6)} | {
        next(c["uuid"] for c in base.bare(6)[0]["characters"])} and
          not [m for m in mods.values() if "no voice" in m["reason"]],
          "a build that plays them itself: all six, the one without a script too")
    type(ld.m).stamp = old


def builder_test(tmp, read):
    """Two characters of the Character Builder beside a format 2 mod with items, on a build without script-values."""
    print("-- two Character Builder characters and a format 2 mod's items")
    from hodlib import identity
    s = Start(tmp, read, ("char-mechanics", behaviourmod.CHAR_FEATURE))   # (Vlad has 135 motions)
    new, files = base.bare(1)
    s.loader.put(*old_mods(), testmods2.with_art((new, files), read))
    picks = {i["name"]: i for i in charbuild.mod_item_list([x["patch"] for x in s.loader.m.scan(s.cfg)[0]])}
    bomb = picks["Bomb 01"]
    bomb = {"item": bomb["uuid"], "kind": bomb["kind"], "name": bomb["name"], "mod": bomb["mod"]}
    ids = {n: [testmods2.uid("built", n, k) for k in ("mod", "character", "spare")] for n in ("Vlad", "Mina")}
    parts = {"Vlad": {"frame": "soma", "body": {"from": "alucard"}, "voice": {"from": "alucard", "select": {"from": "alucard", "line": "SELECT"}},
                      "stats": {"hp": 321}, "slots": {"sets": 2}, "mechanics": [{"from": "shanoa", "group": "magnes"}],
                      "record": {"start": {"8": bomb}, "growth": {"by": "owned", "items": [bomb]}}, "equips": {"items": [bomb["item"]]}},
             "Mina": {"frame": "jonathan", "body": {"from": "jonathan"}, "voice": {
                 "from": "jonathan", "extra": {"ROAR": {"from": "soma", "line": "ATK1"}}, "select": {"from": "soma", "line": "SELECT"}},
                 "moves": [{"id": "slide", "trigger": "down-jump"}], "abilities": {"kick": False}}}

    def build(name, **more):
        p = dict({"schema": charbuild.SCHEMA, "name": name, "uuids": ids[name]}, **dict(parts[name], **more))
        _data, m, _notes = charbuild.make(p, read)
        return m, {k: v for k, v in hodmod.Patch(_data).files.items() if k.startswith("files/") and k in charbuild.build(p, read)[1]}
    s.loader.put(build("Vlad"), build("Mina"))
    listed, _st = s.loader.scan()
    check(all(m["status"] == "compatible" for m in listed.values()), "all fit, without %s: %s" % (mod2check.SCRIPTS, {
        i: m["reason"] for i, m in listed.items() if m["status"] != "compatible"}))
    bad = s.sync()
    check(not bad and not s.refused(), "synced and started %s" % bad)

    def numbers(what):
        n, by = pk.agree(s, what), {}
        chars = {c["uuid"]: c for c in s.doc(mod2check.IDS_FILE)["characters"]}
        for name in parts:
            c = chars[ids[name][1]]
            d, weapon = s.file(c["def"]), identity.host_item(c["uuid"], 0)
            by[name] = (n[weapon], struct.unpack_from(">I", d, 0x30)[0], struct.unpack_from(">I", d, 0x50)[0], struct.unpack_from(">H", d, 0x20)[0])
            check(by[name][0] == by[name][1] and weapon in c["equips"]["items"], "%s: %s starts with its own weapon" % (what, name))
        check(by["Vlad"][2] == n[bomb["item"]] and bomb["item"] in chars[ids["Vlad"][1]]["equips"]["items"],
              "%s: Vlad starts with the other mod's item, %d" % (what, n[bomb["item"]]))
        return n, by
    n, by = numbers("first")
    check(by["Vlad"][3] == 321, "his HP")
    vlad, mina = (json.loads(s.script("charparts-" + x, "characters.json"))[x] for x in ("vlad", "mina"))
    check(vlad["host"] == "soma" and [g["group"] for g in vlad["mechanics"]] == ["magnes"] and len(vlad["borrow"]) == 2 and
          mina["host"] == "jonathan", "the script engine gets each one's entry")
    voices, listing = s.doc("mod.json")["select_voice"], s.doc("mod.json")["files"]
    banks = {voices[ids[x][1]]["bank"] for x in parts}
    check(len(banks) == 2 and banks <= set(listing), "a select voice each: %s" % sorted(banks))
    sounds = json.loads(s.script("charparts-mina", "assets.json"))["sounds"]
    check(sounds["voice"]["xsb"] in banks, "Mina's scripts have her bank")
    with open(os.path.join(os.path.dirname(s.exe), "hodmods", "items.json"), encoding="utf-8") as f:
        layouts = json.load(f)["layouts"]
    check([(x["character"], x["sets"]) for x in layouts] == [(ids["Vlad"][1], 2)], "Vlad's two skill sets %s" % layouts)

    print("-- built again, other numbers")
    jab = {"id": "jab", "uuid": testmods2.uid("jabs", "item", "jab"), "kind": "weapon", "tested_index": itemslots.index_of_id(by["Vlad"][0])[1],
           "blank": True, "text": {"en": ["Jab", ""]}}
    s.loader.put((old_mod("jabs", needs=["item-slots"], item_slots=[jab]), {}), build("Vlad", stats={"hp": 222}, weapon={"name": "New Name"}))
    check("not up to date" in s.refused(), "a character built again: the start asks for a sync")
    check(not s.sync() and not s.refused(), "after it, it starts")
    n2, by2 = numbers("again")
    check(by2["Vlad"][3] == 222 and n2[identity.host_item(ids["Vlad"][1], 0)] != by["Vlad"][0] and set(n) <= set(n2),
          "his new HP; his weapon has another number and the same UUID, by which saves know it")
    s.switch("rusty-01", False)
    listed, _st = s.loader.scan()
    check("Bomb 01" in listed["charparts-vlad"]["reason"] or "needs" in listed["charparts-vlad"]["reason"],
          "without the items' mod Vlad stays off: %s" % listed["charparts-vlad"]["reason"])


def main():
    if not os.path.exists(pk.EXE):
        print("skip: the game's files are not in this checkout")
        return 0
    read = charbuild.game_reader(pk.EXE)
    base.fake_images()
    ready, dev = mod2check.TOOLS_READY, os.environ.get(mod2check.DEV)
    mod2check.TOOLS_READY, os.environ[mod2check.DEV] = True, "1"
    try:
        for fn, args in ((voices_test, ()), (twin_test, (read,)), (off_test, (read,)), (main_test, (read,))):
            with tempfile.TemporaryDirectory(prefix="mods2_start_") as tmp:
                fn(tmp, *args)
        os.environ.pop(mod2check.DEV)   # (as on a player's PC)
        with tempfile.TemporaryDirectory(prefix="mods2_start_") as tmp:
            builder_test(tmp, read)
    finally:
        mod2check.TOOLS_READY = ready
        os.environ.pop(mod2check.DEV, None) if dev is None else os.environ.__setitem__(mod2check.DEV, dev)
    print("\n%s" % ("%d FAILED: %s" % (len(pk.FAILS), pk.FAILS) if pk.FAILS else "all passed"))
    return 1 if pk.FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
