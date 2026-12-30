"""A host weapon table's "utility" rows (recipes._host_table_row, equipment.package_make utility=): the host Nathan's
Card Swap (nathan v9, Dana's request 2026-12-01). Always: the params, refusals, reseat, the package's text banks and
def, the built nathan.hodmod's declared tables. With the development checkout's game (recomps/gamefiles; skipped
cleanly without it): the rows made for seats 12-15 match the compiled Nathan's utility row but for the mask, and the
host def starts with Card Swap in word 1.

  .venv/Scripts/python.exe -I tools/charhost/test_utility_rows.py
"""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
sys.path.insert(0, HERE)
from charhost import equipment as E, template as T  # noqa: E402
from charhost import test_equipment as TE  # noqa: E402
from hodlib import hodmod, itemslots, modpackage, recipes  # noqa: E402
import make_hodmods as MH  # noqa: E402

FAILS = TE.FAILS
check, raises, u32 = TE.check, TE.raises, TE.u32
HOST = {"from": {"host": "simon"}}


def test_params():
    print("-- utility rows: params")
    p = recipes.parse("table-row", dict(HOST, seat=13, first=0x95, utility=1))
    check(len(p["rows"]) == 2 and p["utility"] == 1 and p["first"] == 0x95, "two rows, utility kept in the params")
    r1 = p["rows"][1]
    check(r1["fill"] == recipes.HOST_UTILITY_FILL and [0x38, "u32", 0x1000] in r1["set"] and
          [0x3C, "u32", 1] in r1["set"] and [0x40, "u32", 1] in r1["set"], "row 1: the fill, seat 13's bit, text 1")
    q = recipes.parse("table-row", dict(HOST, seat=13, first=0x95))
    check("utility" not in q and len(q["rows"]) == 1, "no utility: one row, the params as before")
    check(recipes.parse("table-row", dict(HOST, seat=13, first=0x95, utility=0)) == q, "utility 0 is none")
    m = recipes.reseat("table-row", p, 15)
    check(m["seat"] == 15 and m["utility"] == 1 and [0x38, "u32", 0x4000] in m["rows"][1]["set"],
          "reseat keeps the utility rows, with the new seat's bit")
    for bad, part in (({"utility": -1}, "utility"), ({"utility": 32}, "utility"), ({"utility": True}, "utility"),
                      ({"first": 499, "utility": 1}, "past weapon"), ({"first": 144 - 1, "utility": 1}, "145 to 499")):
        raises(lambda: recipes.parse("table-row", dict(dict(HOST, seat=13, first=0x95), **bad)), "refused %s" % bad,
               part)


def test_package():
    print("-- the host Nathan's package")
    t = T.load("simon")
    mk = E.package_make(t, 13, 0x95, 18, MH.NATHAN_HOST_WHIP_TEXT, [MH.NATHAN_HOST_CARD_SWAP_TEXT])
    check(mk["data/item/weaponset_dlc18.dat"]["params"]["utility"] == 1, "the table asks for one utility row")
    en = mk["data/text/textres18_en.txrc"]["params"]["strings"]
    check(en == [[0, {"text": "Hunter Whip"}], [0, {"text": "Card Swap"}],
                 [1, {"text": MH.NATHAN_HOST_WHIP_TEXT["en"][1]}], [1, {"text": MH.CARD_SWAP_TEXT[1]}]],
          "the banks: whip at index 0, Card Swap at index 1 of groups 0 and 1")
    plain = E.package_make(t, 13, 0x95, 18, MH.NATHAN_HOST_WHIP_TEXT)
    check("utility" not in plain["data/item/weaponset_dlc18.dat"]["params"] and
          len(plain["data/text/textres18_en.txrc"]["params"]["strings"]) == 2, "without utility: as before")
    raises(lambda: E.package_make(t, 13, 0x95, 18, MH.NATHAN_HOST_WHIP_TEXT, [{"de": ["a", "b"]}]),
           "a utility text without en refused", "en required")
    pk = MH.nathan_host_package()
    f = pk["make"][MH.NATHAN_HOST_DEF]["params"]["fields"]
    check(f["equip_1"] == 0xC9 == 0x33 + MH.NATHAN_HOST_CARD_SWAP and f["weapon"] == 0xC8,
          "his def: whip 0xC8 in the weapon field, Card Swap 0xC9 in equip_1 (word 1)")
    check(MH.NATHAN_HOST_CARD_SWAP not in itemslots.LEGACY["weapon"], "0x96 is pinned to no other mod")
    path = os.path.join(TOOLS, "dana_mods", "nathan.hodmod")
    with open(path, "rb") as fh:
        m = hodmod.Patch(fh.read()).m
    check(m["version"] >= 9 and ("weapon", 0x95, 2, "package nathan-host: data/item/weaponset_dlc18.dat") in
          itemslots.declared_tables(m, m["id"]), "the built nathan.hodmod (v%s) takes weapons 0x95-0x96" % m["version"])
    sp = modpackage.reseat(m["packages"][0], 14)
    check(sp["make"]["data/item/weaponset_dlc18.dat"]["params"].get("utility") == 1,
          "the built package re-seated keeps its utility row")

    mk = E.package_make(T.load("simon"), 13, 0x95, 18, {"en": ["W", "D"]}, sprites=0xFFF2F1F0)
    plain = E.package_make(T.load("simon"), 13, 0x95, 18, {"en": ["W", "D"]})
    check(mk["data/item/weaponset_dlc18.dat"]["params"].get("sprites") == 0xFFF2F1F0 and
          "data/opd/weapon/wp/" not in mk and "data/opd/weapon/wp/" in plain and
          "sprites" not in plain["data/item/weaponset_dlc18.dat"]["params"],
          "package_make sprites=: the row names them and the template's weapon art is not copied")


def test_rows(read):
    print("-- the rows themselves")
    if read is None:
        print("  (no game: skipped)")
        return
    sha = T.equipment(T.load("simon"))["weapon"]["sha256"]
    compiled = recipes.run("table-row", recipes.parse("table-row", MH.nathan_weapon_params(sha)), read, pkg=17)
    util = bytearray(compiled[16 + 150:16 + 300])
    for seat in (12, 13, 14, 15):
        q = recipes.parse("table-row", dict(HOST, seat=13, first=0x95, utility=1))
        if seat != 13:
            q = recipes.reseat("table-row", q, seat)
        b = recipes.run("table-row", q, read, pkg=18)
        row = b[16 + 150:16 + 300]
        want = bytearray(util)
        struct.pack_into(">I", want, 0x38, T.seat_bit(seat))
        check(b[:16] == b"WEPN" + struct.pack(">III", 3, 2, 0x95) and len(b) == 16 + 300 + 4 and row == bytes(want),
              "seat %d: header (2 rows from 0x95), row 1 = the compiled utility row with the seat's bit" % seat)
    # (a host weapon row's own sprite ids, "sprites": in the seat's slot, re-seated too; Simon's slot keeps his;
    # without it the template's)
    wq = recipes.parse("table-row", dict(HOST, seat=13, first=0x95, utility=1, sprites=0xFFF2F1F0))
    simon = T.equipment(T.load("simon"))["weapon"]
    for seat in (13, 14):
        q = wq if seat == 13 else recipes.reseat("table-row", wq, seat)
        b = recipes.run("table-row", q, read, pkg=18)
        check(q.get("sprites") == 0xFFF2F1F0 and u32(b, 16 + T.sprite_offset(seat)) == 0xFFF2F1F0 and
              u32(b, 16 + T.sprite_offset(simon["slot"])) == 0xFFF2F1F0,
              "seat %d: sprites 0xFFF2F1F0 in the seat's slot and in Simon's slot of this own row (OpenHoD "
              "weapon_sprites.like = Simon reads it)" % seat)
    b = recipes.run("table-row", recipes.parse("table-row", dict(HOST, seat=13, first=0x95)), read, pkg=18)
    check(u32(b, 16 + T.sprite_offset(13)) == simon["seat_sprites"] and
          u32(b, 16 + T.sprite_offset(simon["slot"])) == simon["seat_sprites"],
          "no sprites param: the template's seat sprite ids, in the seat's slot and in Simon's slot of this own row")
    for host in sorted(f[:-5] for f in os.listdir(os.path.join(os.path.dirname(T.__file__), "templates"))
                       if f.endswith(".json")):   # (OpenHoD weapon_sprites.like = the template: its own slot of the
        # package's row carries the seat's art, e.g. Alucard's p_wp0c where his own 0 would name p_wp00)
        hw = (T.equipment(T.load(host)) or {}).get("weapon")
        if not hw:
            continue
        r = recipes.parse("table-row", {"from": {"host": host}, "seat": 13, "first": 0x95})
        sets = r["rows"][0]["set"]
        check([T.sprite_offset(hw["slot"]), "u32", hw["seat_sprites"]] in sets or hw["slot"] == 13,
              "%s: the template's own slot of the package row gets its seat sprite ids" % host)
    d = recipes.run("def-clone", recipes.parse("def-clone", MH.nathan_host_package()["make"][MH.NATHAN_HOST_DEF][
        "params"]), read, pkg=18)
    check(u32(d, 0x34) == 0xC9 and u32(d, 0x30) == 0xC8 and struct.unpack_from(">H", d, 0x2C)[0] == 0x7FFC,
          "his def: Card Swap at +0x34, the whip at +0x30, mask 0x7FFC (word 1's bit off, as the compiled def)")


def main():
    test_params()
    test_package()
    test_rows(TE.reader())
    print("\n%s" % ("ALL PASS" if not FAILS else "%d FAILED:\n  %s" % (len(FAILS), "\n  ".join(FAILS))))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
