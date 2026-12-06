"""A host character's equipment (docs/research/CHARACTER_HOST_DESIGN.md §12g): the templates' "equipment" blocks,
recipes' table-row from a host (the package's weapon row) and its re-seat, modpackage.reseat moving it, the packages
exception for a host character's overlays, tools/charhost/equipment.py and both test characters.

  .venv/Scripts/python.exe -I tools/charhost/test_equipment.py
Always: the schema and its refusals, the recipe's refusals, the manifests. With the development checkout's game
(recomps/wrexxial/game; skipped cleanly without it): every row the recipe makes for both templates and seats 12-15,
the bits overlays (pins, DLC conditions, the rows they open), both test mods built and read back, their overlays and
package resolved for another seat.
"""
import copy
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
REPO = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
sys.path.insert(0, HERE)
from charhost import equipment as E, template as T  # noqa: E402
from hodlib import charseats, hodmod, itemslots, modpackage, recipes  # noqa: E402

FAILS = []
EXE = os.path.join(REPO, "recomps", "wrexxial", "game", "harmonyrecomp.exe")


def check(cond, what):
    print(("  ok   " if cond else "  FAIL ") + what)
    if not cond:
        FAILS.append(what)


def raises(fn, what, part="", errors=(recipes.RecipeError, modpackage.ModPackageError, E.EquipmentError,
                                      hodmod.PatchError)):
    try:
        fn()
    except errors as e:
        check(part in str(e), "%s (%s)" % (what, e))
        return
    check(False, what + ": not refused")


def reader():
    if not os.path.exists(EXE):
        return None
    import make_hodmods
    return make_hodmods.glyph_reader(EXE)[0]


def u32(b, o):
    return struct.unpack_from(">I", b, o)[0]


# ------------------------------------------------------------------------------------------------ the schema
def test_schema():
    print("-- the templates' equipment blocks")
    for name, item, slot, n in (("simon", 0xC2, 10, 8), ("soma", 0x38, 1, 14)):
        t = T.load(name)
        e = T.equipment(t)
        check(e["weapon"]["item"] == item and e["weapon"]["slot"] == slot and len(e["bits"]) == n,
              "%s: weapon item 0x%X, its sprite slot %d, %d bits tables" % (name, item, slot, n))
    t = T.load("simon")
    check(T.seat_bit(13) == 0x1000 and T.sprite_offset(13) == 0x84 and T.sprite_offset(10) == 0x78,
          "seat 13's bit 0x1000 and sprite slot +0x84; Simon's +0x78")

    def bad(edit, part):
        x = copy.deepcopy(t)
        edit(x["equipment"])
        errs = T.validate(x)
        check(any(part in e for e in errs), "refused: %s (%s)" % (part, "; ".join(errs)[:160]))
    bad(lambda e: e["weapon"].update(item="0xC3"), "is 0x33 + its index")
    bad(lambda e: e["weapon"].update(def_fields=["hp"]), "no u32 def field")
    bad(lambda e: e["weapon"].update(def_fields=["equip_1"]), "stock value isn't the weapon's item")
    bad(lambda e: e["weapon"].update(**{"from": "data/player/guardset.dat"}), "weaponset")
    bad(lambda e: e["weapon"].update(text=[[1, 0], [0, 0]]), "[[0, index], [1, index]]")
    bad(lambda e: e["bits"].append(dict(e["bits"][0])), "once")
    bad(lambda e: e["bits"][0].update(table="dlc:02/data/item/guardset_dlc03.dat"), "official DLC's")
    bad(lambda e: e.update(extra=1), "unknown keys")
    bad(lambda e: e["bits"][0].update(sprites=True), "on a weapon table only")   # (Simon's guardset)
    t = T.load("soma")
    wb = lambda e: next(b for b in e["bits"] if b["table"] == "data/player/weaponset.dat")  # noqa: E731
    bad(lambda e: wb(e).update(sprites=False), "on a weapon table only")
    bad(lambda e: wb(e).update(offset="0x34"), "on a weapon table only")
    x = copy.deepcopy(t)
    del x["equipment"]
    check(T.validate(x) == [] and T.equipment(x) is None, "a template without equipment stays valid (none)")


# ------------------------------------------------------------------------------------------------ the recipe
def test_recipe(read):
    print("-- recipes: a table-row from a host")
    p = recipes.parse("table-row", {"from": {"host": "simon"}, "seat": 13, "first": 0x93})
    check(p["host"] == "simon" and p["seat"] == 13 and p["first"] == 0x93 and p["from"].startswith("dlc:15/")
          and recipes.sources("table-row", p) == [(p["from"], T.equipment(T.load("simon"))["weapon"]["sha256"])],
          "parsed: host, seat, first, the template's source and its pin")
    check(recipes.makes_new("table-row", p), "it makes a new table (a package may carry it)")
    for bad, part in (({"seat": 13, "first": 0x91}, "pinned"),   # (0xA0 is free since 23305ce: Shield Rod's item_slots)
                      ({"seat": 13, "first": 144}, "145 to 499"), ({"seat": 13, "first": 500}, "145 to 499"),
                      ({"first": 0x93}, "seat"), ({"seat": 16, "first": 0x93}, "12 to 15"),
                      ({"seat": 13, "first": 0x93, "rows": []}, "no rows"),
                      ({"seat": 13, "first": 0x93, "from_sha256": "0" * 64}, "no from_sha256")):
        raises(lambda: recipes.parse("table-row", dict({"from": {"host": "simon"}}, **bad)), "refused %s" % bad, part)
    raises(lambda: recipes.parse("table-row", {"from": {"host": "nobody"}, "seat": 13, "first": 0x93}),
           "an unknown template refused")
    raises(lambda: recipes.parse("table-row", {"from": {"host": "simon", "x": 1}, "seat": 13, "first": 0x93}),
           "from with another key refused", "game path")
    check(recipes.reseat("table-row", recipes.parse("table-row", {"from": "data/player/weaponset.dat", "magic": "WEPN",
                                                                   "version": 3, "size": 150, "first": 200, "row": 0}),
                         14).get("seat") is None, "a plain table-row is left as it is by reseat")
    raises(lambda: recipes.run("table-row", p, lambda path: None),
           "without Simon's DLC: the template's reason", "needs Simon's DLC")
    if read is None:
        print("  (no game: the rows themselves skipped)")
        return
    for host, sprites, slot in (("simon", 0xFFACABAA, 10), ("soma", 0xFFFFFF08, 1)):
        w = T.equipment(T.load(host))["weapon"]
        src = read(w["from"])
        stock = src[16 + w["row"] * 150:16 + (w["row"] + 1) * 150]
        for seat in (12, 13, 14, 15):
            q = recipes.parse("table-row", {"from": {"host": host}, "seat": 12 if seat == 15 else seat, "first": 0x95})
            if seat == 15:
                q = recipes.reseat("table-row", q, 15)
            b = recipes.run("table-row", q, read, pkg=17)
            row = b[16:166]
            hdr = b[:16] == b"WEPN" + struct.pack(">III", 3, 1, 0x95) and len(b) == 16 + 150 + 4 and b[-4:] == b"\0" * 4
            others = all(u32(row, T.sprite_offset(i)) == u32(stock, T.sprite_offset(i)) for i in range(1, 17)
                         if i != seat)
            same = all(row[o] == stock[o] for o in range(150)
                       if not (0x38 <= o < 0x44 or T.sprite_offset(seat) <= o < T.sprite_offset(seat) + 4))
            check(hdr and u32(row, 0x38) == 1 << (seat - 1) and u32(row, T.sprite_offset(seat)) == sprites and
                  u32(row, T.sprite_offset(slot)) == sprites and u32(row, 0x3C) == 0 and u32(row, 0x40) == 0 and
                  others and same, "%s seat %d%s: one row at 0x95, mask 0x%X, the sprite ids in its slot, text 0, the "
                  "rest the stock row's" % (host, seat, " (re-seated from 12)" if seat == 15 else "", 1 << (seat - 1)))


def test_copy(read):
    print("-- recipes: table-bits copy (a weapon row's sprite ids into a seat's slot)")
    base = {"magic": "WEPN", "version": 3, "size": 150, "offset": 0x38, "type": "u32", "test": 1, "set": 0x1000}
    p = recipes.parse("table-bits", dict(base, copy={"from": 0x54, "base": 0x54, "index": 12}))
    check(p["copy"] == {"from": 0x54, "base": 0x54, "index": 12} and recipes.parse("table-bits", p) == p,
          "parsed as given, and again from its own result")
    for c, part in (({"from": 0x54, "base": 0x54}, "{from, base, index}"),
                    ({"from": 0x54, "base": 0x54, "index": 16}, "copy index"),
                    ({"from": 0x54, "base": 0x54, "index": 0}, "overlaps its source"),
                    ({"from": 0x54, "base": 0x30, "index": 2}, "overlaps the mask field"),
                    ({"from": 0x54, "base": 0x54, "index": 12, "x": 1}, "{from, base, index}")):
        raises(lambda: recipes.parse("table-bits", dict(base, copy=c)), "copy %s refused" % c, part)
    row = bytearray(150)
    struct.pack_into(">I", row, 0x38, 1)
    struct.pack_into(">I", row, 0x54, 0xFFFFFF08)
    other = bytearray(150)
    struct.pack_into(">I", other, 0x38, 2)
    data = b"WEPN" + struct.pack(">III", 3, 2, 0) + bytes(row) + bytes(other) + b"\0" * 4
    out = recipes.run("table-bits", p, read, data)
    check(u32(out, 16 + 0x38) == 0x1001 and u32(out, 16 + T.sprite_offset(13)) == 0xFFFFFF08 and
          out[166:316] == bytes(other) and recipes.run("table-bits", p, read, out) == out,
          "the matching row gets the bit and its sprite ids in seat 13's slot; the other row as it was; run again: "
          "the same file")
    held = bytearray(data)
    struct.pack_into(">I", held, 16 + T.sprite_offset(13), 0xFFFFFF77)
    raises(lambda: recipes.run("table-bits", p, read, bytes(held)), "a slot holding another mod's sprites refused",
           "already holds 0xFFFFFF77")


# ------------------------------------------------------------------------------------------------ packages
def test_package():
    print("-- modpackage: a host character's package and its re-seat")
    t = T.load("simon")
    make = {"data/player/player_test13.def": {"kind": "def-clone", "params": {
        "from": {"host": "simon"}, "seat": 13, "fields": E.def_fields(t, 0x93)}}}
    make.update(E.package_make(t, 13, 0x93, 17, {"en": ["Whip", "A whip."]}))
    sp = modpackage.parse([{"id": "hero", "built_package": 17, "make": make}])[0]
    check(sp["seat"] == 13 and [0x30, "u32", 0xC6] in sp["make"]["data/player/player_test13.def"]["params"]["set"],
          "parsed: seat 13, the def's weapon +0x30 = item 0xC6 (0x33 + 0x93)")
    r = modpackage.reseat(sp, 14)
    row = r["make"]["data/item/weaponset_dlc17.dat"]["params"]
    check(r["seat"] == 14 and row["seat"] == 14 and [0x38, "u32", 0x2000] in row["rows"][0]["set"] and
          [0x88, "u32", 0xFFACABAA] in row["rows"][0]["set"] and
          not any(s[0] == 0x84 for s in row["rows"][0]["set"]),
          "re-seated to 14: the weapon row's mask 0x2000 and its sprite ids at +0x88, none left at +0x84")
    check("data/player/player_test14.def" in r["make"], "and its record renamed for 14")
    bad = copy.deepcopy(make)
    bad["data/item/weaponset_dlc17.dat"]["params"]["seat"] = 14
    raises(lambda: modpackage.parse([{"id": "hero", "built_package": 17, "make": bad}]),
           "a weapon row for another seat than the def's refused", "different character seats")
    raises(lambda: E.package_make(T.load("simon"), 13, 0x93, 17), "Simon's weapon: the mod names its text",
           "name and description")
    soma = E.package_make(T.load("soma"), 13, 0x94, 17)
    check(soma["data/text/textres17_de.txrc"]["params"]["strings"] == [[0, {"game": [0, 5]}], [1, {"game": [1, 5]}]],
          "Soma's weapon: its name in the base game's text (weapon 5's)")
    check(E.def_fields(T.load("soma"), 0x94) == {"weapon": 0xC7, "equip_1": 0xC7}, "Soma's def: both hands")
    raises(lambda: E.package_make(t, 13, 0x93, 17, {"de": ["a", "b"]}), "text without en refused", "en required")


# ------------------------------------------------------------------------------------------------ the mods
def test_mods(read):
    print("-- the test characters and their overlays")
    import make_test_character as MTC
    for template in ("simon", "soma"):
        m, _files = MTC.manifest(True, template)
        check("overlays" not in m and "file-overlay" in m["needs"], "%s: the structure-only manifest" % template)
    m, files = MTC.manifest(True, "simon")
    del m["packages"][0]["seat_names"]   # (no stand-ins here)
    m["overlays"] = [{"id": "x", "target": "data/player/guardset.dat", "build": {"kind": "table-bits", "params": {
        "magic": "GURD", "version": 1, "size": 78, "offset": 0x14, "type": "u32", "test": 0x200, "set": 0x1000}},
        "expect_sha256": "0" * 64, "sha256": "1" * 64}]
    pm = hodmod.Patch(hodmod.build_patch(m, files)).m
    check(pm["character"] is False, "a host character's mod may carry overlays (the packages exception), and it is "
                                    "no player-module character (an added mod may be one: hodmods)")
    m2 = copy.deepcopy(m)
    del m2["behaviour"]["characters"]
    m2["packages"][0]["make"] = {k: v for k, v in m2["packages"][0]["make"].items() if v["kind"] != "def-clone"}
    m2["characters"] = []
    m2.pop("characters")
    raises(lambda: hodmod.build_patch(m2, files), "a package without a character: overlays still refused",
           "packages are only for content")
    m3 = copy.deepcopy(m)
    m3["groups"] = [{"id": "g", "title": "g", "writes": []}]
    raises(lambda: hodmod.build_patch(m3, files), "a host character's mod: never groups", "never game code")
    if read is None:
        print("  (no game: the overlays and built mods skipped)")
        return
    for template, n, sets in (("simon", 8, ("guardset", "subweaponset")),
                              ("soma", 14, ("guardset", "soulset", "weaponset"))):
        t = T.load(template)
        cu = MTC.MODS[template]["uuids"][1]
        ov = E.bits_overlays(t, cu, 13, read)
        check(len(ov) == n and all(o["build"]["params"]["set"] == {"character": cu, "as": "bit"} for o in ov) and
              all(("enabled_if" in o) == o["target"].startswith("dlc:") for o in ov) and
              {o["target"].rsplit("/", 1)[1].split("_dlc")[0].split(".")[0] for o in ov} == set(sets),
              "%s: %d overlays on %s, by reference, a DLC's only while installed" % (template, n, " and ".join(sets)))
        for o in ov:   # (the pins: the game's own file, and the file with seat 13's bit in every opened row)
            data = read(o["target"])
            prm = dict(o["build"]["params"], set=0x1000)
            cp = prm.get("copy")
            if cp is not None:   # (a weapon table: the sprite ids copied to the seat's slot, by reference too)
                if cp["index"] != {"character": cu, "as": "index"} or "/weaponset" not in o["target"]:
                    check(False, "%s overlay %s: its copy names the character's index" % (template, o["id"]))
                    break
                prm["copy"] = dict(cp, index=12)
            elif "/weaponset" in o["target"]:
                check(False, "%s overlay %s: a weapon table without the sprite copy" % (template, o["id"]))
                break
            p = recipes.parse("table-bits", prm)
            made = recipes.run("table-bits", p, read, data)
            import hashlib
            k, size, off, test = struct.unpack_from(">I", data, 8)[0], p["size"], p["offset"], p["test"]
            opened = [i for i in range(k) if u32(data, 16 + i * size + off) & test]

            def want(i):   # (the row as the overlay must leave it: the bit, and on a weapon table seat 13's sprites)
                r = bytearray(data[16 + i * size:16 + (i + 1) * size])
                struct.pack_into(">I", r, off, u32(r, off) | 0x1000)
                if cp is not None:
                    struct.pack_into(">I", r, T.sprite_offset(13), u32(r, T.sprite_offset(1)))
                return bytes(r)
            ok = all(made[16 + i * size:16 + (i + 1) * size] == want(i) for i in opened) and \
                all(made[16 + i * size:16 + (i + 1) * size] == data[16 + i * size:16 + (i + 1) * size]
                    for i in range(k) if i not in opened) and \
                (cp is None or all(u32(made, 16 + i * size + T.sprite_offset(13)) not in (0, 0xFFFFFFFF)
                                   for i in opened))
            if not (ok and hashlib.sha256(data).hexdigest() == o["expect_sha256"] and
                    hashlib.sha256(made).hexdigest() == o["sha256"] and len(opened) == p["expect_rows"]):
                check(False, "%s overlay %s" % (template, o["id"]))
                break
        else:
            check(True, "%s: every overlay pinned to the game's table and opens exactly the template's %s rows" % (
                template, "+".join(str(o["build"]["params"]["expect_rows"]) for o in ov)))
        data = MTC.build(EXE, True, template)
        patch = hodmod.Patch(data)
        pm = patch.m
        check(len(pm["overlays"]) == n and all(o.get("raw_params") for o in pm["overlays"]),
              "%s: the built mod reads back; its overlays keep their references" % template)
        seats = charseats.assign([(patch.uuid, pm["id"], [dict(c, seat=14) for c in pm["characters"]])])
        check(seats.at.get(cu) == 14, "%s: seated at 14 this start" % template)
        check(("weapon", MTC.MODS[template]["weapon"], 1, "package test13: data/item/weaponset_dlc17.dat") in
              itemslots.declared_tables(pm, pm["id"]), "%s: its package's weapon index is taken for items (before "
              "the package is installed)" % template)
        res = seats.resolve(pm["overlays"][0]["raw_params"], patch.uuid, pm["characters"], "test")
        check(res["set"] == 0x2000, "%s: its overlays resolve to seat 14's bit 0x2000" % template)
        sp = modpackage.reseat(pm["packages"][0], 14)
        b = recipes.run("table-row", sp["make"]["data/item/weaponset_dlc17.dat"]["params"], read, pkg=20)
        check(u32(b, 16 + 0x38) == 0x2000 and u32(b, 16 + T.sprite_offset(14)) ==
              T.equipment(t)["weapon"]["sprites"] and u32(b, 12) == MTC.MODS[template]["weapon"],
              "%s: its package's weapon row made for seat 14 (mask, sprite slot, index 0x%X)" % (
                  template, MTC.MODS[template]["weapon"]))
        dfp = sp["make"]["data/player/player_test14.def"]["params"]
        d = recipes.run("def-clone", dfp, read, pkg=20)
        check(all(u32(d, 0x30 if f == "weapon" else 0x34) == 0x33 + MTC.MODS[template]["weapon"]
                  for f in T.equipment(t)["weapon"]["def_fields"]) and u32(d, 4) == 14,
              "%s: its record (id 14) starts with that weapon" % template)
    check(MTC.MODS["simon"]["weapon"] != MTC.MODS["soma"]["weapon"] and
          not {MTC.MODS[k]["weapon"] for k in MTC.MODS} & itemslots.LEGACY["weapon"],
          "the two test characters' weapon indexes differ and are pinned to no other mod")


def test_shanoa_skip(read):
    """Shanoa's base weaponset bits skip row 15 (design §12l): a seat would ask the base game for wp/p_wp0b.opd, which
    doesn't exist; the seat keeps Confodere through its package's own row."""
    print("-- Shanoa's base Confodere stays closed for a seat (skip [15])")
    t = T.load("shanoa")
    b = next(x for x in T.equipment(t)["bits"] if x["table"] == "data/player/weaponset.dat")
    check(b.get("skip") == [15] and b["rows"] == 3, "the template: skip [15], 3 rows counted")
    bad = copy.deepcopy(t)
    e = next(x for x in bad["equipment"]["bits"] if x["table"] == "data/player/weaponset.dat")
    check(not T.validate(t), "the template with skip validates")
    for s in ([], [15, 15], ["15"], [True], 15, [70000]):
        e["skip"] = s
        errs = T.validate(bad)
        check(any("skip" in x for x in errs), "the template check refuses skip %r %s" % (s, errs[:1]))
    if read is None or read("data/player/weaponset.dat") is None:
        print("skip  the overlay on the game's table (no game files)")
        return
    cu = "5" * 32
    ov = [o for o in E.bits_overlays(t, cu, 13, read) if o["target"] == "data/player/weaponset.dat"]
    check(len(ov) == 1 and ov[0]["build"]["params"].get("skip") == [15], "the overlay carries skip [15]")
    params = dict(ov[0]["build"]["params"], set=T.seat_bit(13),
                  copy=dict(ov[0]["build"]["params"]["copy"], index=12))
    made = recipes.run("table-bits", recipes.parse("table-bits", params), read, read("data/player/weaponset.dat"))
    opened = [k for k in range(u32(made, 8)) if u32(made, 16 + k * 150 + 0x38) & T.seat_bit(13)]
    row15 = 16 + 15 * 150
    check(opened == [121, 133, 134] and u32(made, row15 + 0x54 + 4 * 12) == u32(read("data/player/weaponset.dat"),
                                                                                 row15 + 0x54 + 4 * 12),
          "seat 13: rows 121, 133, 134 opened; base 15 closed, its sprite slot untouched %r" % opened)


def main():
    read = reader()
    test_schema()
    test_recipe(read)
    test_copy(read)
    test_package()
    test_mods(read)
    test_shanoa_skip(read)
    print("\n%s" % ("ALL PASS" if not FAILS else "%d FAILED:\n  %s" % (len(FAILS), "\n  ".join(FAILS))))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
