"""Offline test of OpenHoD's character declarations (hodlib/forkchars.py, charseats equips/hidden; T-recomp-fork-uuid-
char-tools).

  py -3 -I tools/hodlib/test_forkchars.py
"""
import collections
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import charseats as cs, forkchars, hodmod, identity, itemslots  # noqa: E402

FAILS = []
A = "11111111-1111-4111-8111-111111111111"
B = "22222222-2222-4222-8222-222222222222"
ITEM = "33333333-3333-4333-8333-333333333333"
PKG = "44444444-4444-4444-8444-444444444444"
SOMA = str(identity.official("character", 7))


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def raises(fn, what, text=""):
    try:
        fn()
    except (cs.SeatError, hodmod.PatchError) as e:
        check(text in str(e), "%s (%s)" % (what, e))
        return
    check(False, what + ": no error")


# ---- parse_block: equips and hidden
e = cs.parse_block([{"uuid": A, "name": "Vlad", "equips": {"like": SOMA.upper(), "items": [ITEM, ITEM],
                                                          "kinds": ["weapon", "soul", "weapon"]}, "hidden": True}])[0]
check(e["equips"] == {"like": SOMA, "items": [ITEM], "kinds": ["soul", "weapon"]} and e["hidden"] is True,
      "equips: canonical like, items sorted and unique, kinds sorted and unique; hidden kept")
check(cs.parse_block([{"uuid": A, "name": "x"}])[0] == {"uuid": A, "name": "x", "seat": None, "pin": None},
      "an entry without them parses as before (no hidden or equips key)")
check(cs.parse_block([{"uuid": A, "equips": {}}])[0]["equips"] == {}, "equips {} is kept (nothing allowed)")
raises(lambda: cs.parse_block([{"uuid": A, "equips": []}]), "equips is an object", "equips is an object")
raises(lambda: cs.parse_block([{"uuid": A, "equips": {"seat": 3}}]), "an unknown equips key", "no 'seat'")
raises(lambda: cs.parse_block([{"uuid": A, "equips": {"like": "soma"}}]), "like is a uuid", "UUID")
raises(lambda: cs.parse_block([{"uuid": A, "equips": {"items": ["x"]}}]), "items are uuids", "UUID")
raises(lambda: cs.parse_block([{"uuid": A, "equips": {"items": "x"}}]), "items is a list", "list")
raises(lambda: cs.parse_block([{"uuid": A, "equips": {"kinds": ["hat"]}}]), "kinds are item kinds", "item kinds")
raises(lambda: cs.parse_block([{"uuid": A, "hidden": 1}]), "hidden is a bool", "hidden")
check(all(k in itemslots.KINDS for k in ("weapon", "soul")), "weapon and soul are item kinds")

# ---- weapon_sprites (OPENHOD_CHAR_MODULES.md §6): explicit, like an official character only
SIMON = str(identity.official("character", 4))
w = cs.parse_block([{"uuid": A, "weapon_sprites": {"like": SIMON.upper()}}])[0]
check(w["weapon_sprites"] == {"like": SIMON} and "equips" not in w,
      "weapon_sprites: canonical like, no equips default from it")
check("weapon_sprites" not in cs.parse_block([{"uuid": A, "equips": {"like": SOMA}}])[0],
      "no weapon_sprites from equips.like (explicit only)")
raises(lambda: cs.parse_block([{"uuid": A, "weapon_sprites": {"like": B}}]), "like is an official character",
       "official character")
raises(lambda: cs.parse_block([{"uuid": A, "weapon_sprites": {"like": str(identity.official("character", 12))}}]),
       "a run id 12 is not an official character", "official character")
raises(lambda: cs.parse_block([{"uuid": A, "weapon_sprites": {"like": SIMON, "x": 1}}]), "only like", "weapon_sprites is")
raises(lambda: cs.parse_block([{"uuid": A, "weapon_sprites": SIMON}]), "an object", "weapon_sprites is")
check(cs.parse_block([{"uuid": A, "weapon_sprites": {"like": str(identity.official("character", 16))}}])[0][
    "weapon_sprites"]["like"] == str(identity.official("character", 16)), "Axe Armor (16) is official")
check("weapon_sprites" in hodmod.CHARACTER_KEYS, "hodmod: a characters entry may carry weapon_sprites")

# ---- the manifest's characters block takes the keys
check({"hidden", "equips"} <= hodmod.CHARACTER_KEYS, "hodmod: a characters entry may carry hidden and equips")


# ---- the package's declarations
def spec(seat_def, uuid=PKG):
    return {"id": "vlad", "title": "Vlad", "uuid": uuid,
            "make": collections.OrderedDict([(seat_def, {"kind": "def-clone", "params": {}}),
                                             ("data/menu/x.dds", {"kind": "file", "params": {}})])}


c1 = {"uuid": A, "name": "Vlad", "hidden": False, "equips": {"like": SOMA}, "package": "vlad",
      "def": "data/player/player_test13.def"}
c2 = {"uuid": B, "name": "Other", "package": "other", "def": "data/player/player_test14.def"}
before, after = spec("data/player/player_test13.def"), spec("data/player/player_test15.def")
doc = json.loads(forkchars.package_ids(after, [c1, c2], before))
check(doc["version"] == 1 and doc["package"] == {"uuid": PKG, "name": "Vlad"}, "the package block")
check(doc["characters"] == [{"def": "data/player/player_test15.def", "uuid": A, "name": "Vlad", "hidden": False,
                             "equips": {"like": SOMA}}],
      "the character's def is the re-seated path, another package's character is left out")
check(forkchars.package_ids(after, [c2], before) is None, "no character in the package: no file")
cw = dict(c1, weapon_sprites={"like": SIMON})
check(json.loads(forkchars.package_ids(after, [cw], before))["characters"][0].get("weapon_sprites") == {"like": SIMON},
      "weapon_sprites is passed into the declaration")
c3 = {"uuid": B, "name": "Plain", "package": "vlad", "def": "data/player/player_test13.def"}
check("equips" not in json.loads(forkchars.package_ids(before, [c3]))["characters"][0],
      "no equips key when the character declares none")
files = {"data/a": b"x"}
check(forkchars.add_ids(files, before, [c1]) is files and files[forkchars.FILE], "add_ids puts the file in the files")
check(forkchars.add_ids({}, before, [c2]) == {}, "add_ids adds nothing for a package without a character")
two = spec("data/player/player_test13.def")
two["make"]["data/player/player_test14.def"] = {"kind": "def-clone", "params": {}}
c4 = dict(c3, def_="", **{"def": "data/player/player_test14.def"})
check(forkchars.package_ids(two, [c1, c4]) == forkchars.package_ids(two, [c4, c1]), "the same bytes whatever the order of the characters")

# ---- T-9: the host weapon table's items get uuids and the character lists them
from hodlib import recipes  # noqa: E402
RAW_ROW = {"from": {"host": "simon"}, "seat": 13, "first": 201, "utility": 1}
hs = spec("data/player/player_test13.def")   # (parsed, as the Mod Loader hands packages to package_ids)
hs["make"]["data/item/weaponset_dlc40.dat"] = {"kind": "table-row", "params": recipes.parse("table-row", RAW_ROW)}
hi = forkchars.host_items(hs, A)
raw = spec("data/player/player_test13.def")
raw["make"]["data/item/weaponset_dlc40.dat"] = {"kind": "table-row", "params": dict(RAW_ROW)}
check(forkchars.host_items(raw, A) == hi, "host items: the manifest's own form too")
one = spec("data/player/player_test13.def")
one["make"]["data/item/weaponset_dlc40.dat"] = {"kind": "table-row", "params": recipes.parse("table-row", dict(
    RAW_ROW, utility=0))}
check([i["id"] for i in forkchars.host_items(one, A)] == [0x33 + 201], "host items: no utility rows, the weapon alone")
plain = spec("data/player/player_test13.def")
plain["make"]["data/item/weaponset_dlc40.dat"] = {"kind": "table-row", "params": {"from": "dlc:15/x.dat", "first": 201}}
check(forkchars.host_items(plain, A) == [], "a plain table-row (no host) gives none")
check([i["id"] for i in hi] == [0x33 + 201, 0x33 + 202], "host items: the weapon's id and its utility row's")
check([i["uuid"] for i in hi] == [identity.host_item(A, 0), identity.host_item(A, 1)] and
      identity.host_item(A, 0) == identity.host_item(A.upper(), 0) != identity.host_item(B, 0),
      "host items: v5 of the character's uuid, stable, per character")
hd = json.loads(forkchars.package_ids(hs, [c1]))
check(hd["items"] == hi, "openhod_ids.json lists the host items")
check(hd["characters"][0]["equips"] == {"like": SOMA, "items": sorted(i["uuid"] for i in hi)},
      "the character's equips list them beside like")
c1i = dict(c1, equips={"like": SOMA, "items": [ITEM]})
check(json.loads(forkchars.package_ids(hs, [c1i]))["characters"][0]["equips"]["items"] ==
      sorted([ITEM] + [i["uuid"] for i in hi]), "its own items are kept")
hp = json.loads(forkchars.package_ids(hs, [dict(c3, uuid=A)]))
check("equips" not in hp["characters"][0] and hp["items"] == hi,
      "no equips: none added (a list alone would narrow the game's own test), the items still declared")
check("items" not in json.loads(forkchars.package_ids(before, [c1])), "no host table: no items")
two_h = dict(hs, make=dict(hs["make"], **{"data/player/player_test14.def": {"kind": "def-clone", "params": {}}}))
check("items" not in json.loads(forkchars.package_ids(two_h, [c1, c4])), "two characters in the package: no owner, no items")
sx = json.loads(forkchars.package_ids(hs, [c1], extra={A: {"def": "data/player/c/x.def", "equips": {"like": SOMA}}}))
check(sx["characters"][0]["equips"]["items"] == sorted(i["uuid"] for i in hi), "a seatless extra's equips get them too")

print("\n%d failure(s)" % len(FAILS))
sys.exit(1 if FAILS else 0)
