"""Selftest of the Mod Loader's recipes (hodlib/recipes.py).

  .venv/Scripts/python.exe -I tools/hodlib/test_recipes.py

Synthetic files throughout; when the game's own data is found (hodlib.library.GAME_DATA), a few recipes run on it too
(read only). Writes nothing.
"""
import os
import struct
import sys

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOOLS)
from hodlib import recipes, stage, txrc  # noqa: E402
from hodlib import gamefiles  # noqa: E402

FAILS = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def raises(fn, exc, what, contains=""):
    try:
        fn()
    except exc as e:
        check(contains.lower() in str(e).lower(), "%s (%s)" % (what, e))
        return
    except Exception as e:  # noqa: BLE001
        check(False, "%s: raised %s: %s" % (what, type(e).__name__, e))
        return
    check(False, what + ": did not raise")


def chest(style, w2, w3, items):
    return struct.pack(">IIII", style, 0, w2 & 0xFFFFFFFF, w3 & 0xFFFFFFFF) + b"".join(struct.pack(">HHI", *i) for i in items)


def set_file(gimmicks):
    sf = stage.SetFile()
    sf.players = [(10, 20)]
    sf.gimmicks = gimmicks
    return sf.serialize()


def sha(b):
    return __import__("hashlib").sha256(b).hexdigest()


# ------------------------------------------------------------------ the Nathan port's kinds (docs/research/NATHAN_PORT.md)
# Dana's values, transcribed from CVHDmods-main/mods/nathan/tools (never run): nathan_cards.py and nathan_card_drops.py
SOUL_BASE, CARD_FIRST = 0x673, 90
MERCURY, SALAMANDER, VENUS, CARD_SWAP = SOUL_BASE + CARD_FIRST, SOUL_BASE + CARD_FIRST + 1, 0x6D9, 0xC5
CARD_ITEMS = (MERCURY, *range(SALAMANDER, SALAMANDER + 10), *range(VENUS, VENUS + 9))
NATHAN_MASK, HUNTERS, CLASSIC = 0x800, 0x21C, 0x18
TACKLE_TEXT, TACKLE_MP = 166, 15   # (base skill text index 166; config tackle.mp)


def nathan_def_params(sha256="0" * 64):
    """def-clone with Dana's values for player_test12.def (make_nathan_package.py:64-72, nathan_cards.py:320-332)."""
    return {"from": "dlc:15/data/player/player_simon.def", "from_sha256": sha256, "size": 164,
            "check": [[0x00, "u32", 1], [0x04, "u32", 10], [0x2C, "u16", 0x4FFC], [0x6C, "ascii:16", "Simon"],
                      [0x7C, "ascii:16", "simon/p_simon"], [0x8B, "u8", 0], [0x8C, "u8", 2]],
            "set": [[0x04, "u32", 12], [0x6C, "ascii:16", "Test12"], [0x7C, "ascii:16", "nathan/p_nathan"],
                    [0x60, "u32", MERCURY], [0x64, "u32", SALAMANDER], [0x34, "u32", CARD_SWAP]],
            "bits": [[0x2C, "u16", 0x3300, 0x3]], "text_ids": [0x08, 0x0C, 0x10],
            "cut": 0x8C, "append": [["u8", 1], ["u8", len(CARD_ITEMS)], ["u16", 0]] + [["u32", i] for i in CARD_ITEMS]}


def dana_def(simon, new_pkg=17):
    """Dana's player_test12.def from Simon's (make_testchar clone, unshadow_testchar's sprite path, then
    nathan_cards.build's def edits)."""
    data = bytearray(simon)
    assert struct.unpack_from(">I", data, 4)[0] == 10
    struct.pack_into(">I", data, 4, 12)
    for off in (0x08, 0x0C, 0x10):
        tid = struct.unpack_from(">H", data, off)[0]
        assert tid >> 8 == 15 * 4
        struct.pack_into(">H", data, off, (new_pkg * 4) << 8 | (tid & 0xFF))
    assert data[0x6C:0x7C].rstrip(b"\0") == b"Simon"
    data[0x6C:0x7C] = b"Test12".ljust(16, b"\0")
    assert data[0x7C:0x8C].rstrip(b"\0") == b"simon/p_simon"   # (legacy/unshadow_testchar.py: the sprite path)
    data[0x7C:0x8C] = b"nathan/p_nathan".ljust(16, b"\0")
    flags = struct.unpack_from(">H", data, 0x2C)[0]
    assert flags in (0x4FFC, 0x7FFC, 0x7DFC, 0x7EFC)
    struct.pack_into(">H", data, 0x2C, (flags | 0x3300) & ~3)
    struct.pack_into(">II", data, 0x60, MERCURY, SALAMANDER)
    for slot, default in zip(range(8, 12), (0x614, 0x610, 0x612, 0x611)):
        if struct.unpack_from(">I", data, 0x30 + slot * 4)[0] == 0x6D8:
            struct.pack_into(">I", data, 0x30 + slot * 4, default)
    struct.pack_into(">I", data, 0x30 + 1 * 4, CARD_SWAP)
    assert data[0x8C] in (1, 2) and data[0x8B] == 0
    return bytes(data[:0x8C] + struct.pack(">BBH", 1, len(CARD_ITEMS), 0) + b"".join(struct.pack(">I", i) for i in CARD_ITEMS))


def fake_simon_def():
    d = bytearray(164)
    struct.pack_into(">IIIII", d, 0, 1, 10, 0x3C060000, 0x3C070000, 0x3C080000)
    struct.pack_into(">H", d, 0x2C, 0x4FFC)
    struct.pack_into(">I", d, 0x34, 0xC2)
    struct.pack_into(">IIII", d, 0x50, 0x614, 0x610, 0x612, 0x611)
    d[0x6C:0x71] = b"Simon"
    d[0x7C:0x89] = b"simon/p_simon"
    d[0x8C:0x90] = b"\x02\x05\x00\x00"
    struct.pack_into(">IIIII", d, 0x90, 0x60F, 0x610, 0x611, 0x612, 0x614)
    return bytes(d)


# (Dana's 21 soul rows, nathan_cards.py:241, 285-307, with the game's two soul icons; all chest ranks 0 in his config)
CARD_RECORDS = tuple((i, 23 if i == 0 else 22, 14 if i == 0 else 3, NATHAN_MASK) for i in range(11)) + ((0, 0, 0, 0),) + \
    tuple((11 + i, 23, 14, NATHAN_MASK) for i in range(9))


def dana_souls(pkg=17):
    entries = []
    for index, icon, soul_type, permission in CARD_RECORDS:
        e = bytearray(60)
        struct.pack_into(">I", e, 0, 1)
        struct.pack_into(">I", e, 4, (pkg * 4) << 24 | 0x0D0000 | index)
        struct.pack_into(">I", e, 8, (pkg * 4) << 24 | 0x0E0000 | index)
        struct.pack_into(">I", e, 12, permission)
        struct.pack_into(">H", e, 0x10, soul_type)
        struct.pack_into(">H", e, 0x30, 1)
        struct.pack_into(">H", e, 0x34, icon)
        struct.pack_into(">H", e, 0x38, 1)
        entries.append(e)
    return b"SOUL" + struct.pack(">III", 1, len(CARD_RECORDS), CARD_FIRST) + b"".join(entries) + bytes(4)


def souls_params():
    return {"magic": "SOUL", "version": 1, "size": 60, "first": CARD_FIRST,
            "rows": [{"blank": True, "text_ids": [4, 8],
                      "set": [[0, "u32", 1], [4, "u32", 0x0D0000 | i], [8, "u32", 0x0E0000 | i], [12, "u32", perm],
                              [0x10, "u16", st], [0x30, "u16", 1], [0x34, "u16", icon], [0x38, "u16", 1]]}
                     for i, icon, st, perm in CARD_RECORDS]}


def table(magic, version, size, rows, first=0, last=None):
    """A table file: header, the rows (bytes, padded to size), and its last word (default: the last row's number)."""
    body = b"".join(r.ljust(size, b"\0") for r in rows)
    return magic + struct.pack(">III", version, len(rows), first) + body + \
        struct.pack(">I", len(rows) - 1 if last is None else last)


def mart_row(k, name, mask):
    r = bytearray(60)
    struct.pack_into(">III", r, 0, max(k - 1, 0), name, name)
    struct.pack_into(">H", r, 0x26, 10)
    struct.pack_into(">I", r, 0x2C, mask)
    return bytes(r)


def tackle_params(text=TACKLE_TEXT):
    return {"mode": "append", "magic": "MART", "version": 1, "size": 60, "first": 11, "row": 1,
            "check": [[0x04, "u32", 0x9A], [0x08, "u32", 0x9A], [0x2C, "u32", 0x10]],
            "set": [[0x04, "u32", text], [0x08, "u32", text], [0x2C, "u32", NATHAN_MASK], [0x26, "u16", TACKLE_MP]],
            "text_ids": [0x04, 0x08]}


def dana_martial(clean):
    """nathan_card_drops.patch_martial: Richter's Tackle row (Martial Art 1) as Martial Art 11."""
    assert clean[:4] == b"MART" and struct.unpack_from(">I", clean, 4)[0] == 1
    count = struct.unpack_from(">I", clean, 8)[0]
    assert len(clean) == 16 + 60 * count + 4
    rows = [clean[16 + 60 * i:16 + 60 * i + 60] for i in range(count)]
    assert len(rows) == 11
    row = bytearray(rows[1])
    assert struct.unpack_from(">II", row, 4) == (0x9A, 0x9A) and struct.unpack_from(">I", row, 0x2C)[0] == 0x10
    struct.pack_into(">II", row, 4, TACKLE_TEXT, TACKLE_TEXT)
    struct.pack_into(">I", row, 0x2C, NATHAN_MASK)
    struct.pack_into(">H", row, 0x26, TACKLE_MP)
    rows = rows + [bytes(row)]
    return b"MART" + struct.pack(">III", 1, len(rows), 0) + b"".join(rows) + struct.pack(">I", len(rows) - 1)


def dana_access(old, size, offset, inherit):
    """nathan_equipment_access.build for one table: the bytes, or None when no row is eligible (Dana skips it)."""
    data = bytearray(old)
    count = struct.unpack_from(">I", old, 8)[0]
    assert len(old) == 20 + count * size
    eligible = 0
    for i in range(count):
        p = 16 + i * size + offset
        mask = struct.unpack_from(">I", old, p)[0]
        if mask & inherit:
            struct.pack_into(">I", data, p, mask | NATHAN_MASK)
            eligible += 1
        else:
            assert not mask & NATHAN_MASK
    return bytes(data) if eligible else None


def nathan_kinds():
    R = recipes.RecipeError
    check(recipes.MAX_TABLE_ROWS == 32 and {"def-clone", "table-bits"} <= set(recipes.KINDS),
          "table-row takes up to 32 rows; def-clone and table-bits are kinds")

    # def-clone
    simon = fake_simon_def()
    dp = recipes.parse("def-clone", nathan_def_params(sha(simon).upper()))
    read = lambda rel: simon if rel == "dlc:15/data/player/player_simon.def" else None  # noqa: E731
    d15 = recipes.run("def-clone", dp, read, pkg=15)
    d17 = recipes.run("def-clone", dp, read, pkg=17)
    check(d17 == dana_def(simon), "def-clone with Dana's values and package 17: Dana's player_test12.def, byte for byte")
    check([k for k in range(len(d15)) if d15[k] != d17[k]] == [0x08, 0x0C, 0x10] and d15[8] == d15[12] == d15[16] == 0x3C,
          "def-clone with host package 15: only the three text ids' top bytes differ (0x3C, Simon's package)")
    check(len(d15) == 0x8C + 4 + 80 and d15[0x8C:0x90] == b"\x01\x14\x00\x00" and d15[0x6C:0x7C] == b"Test12".ljust(16, b"\0")
          and struct.unpack_from(">H", d15, 0x2C)[0] == 0x7FFC and struct.unpack_from(">I", d15, 0x34)[0] == CARD_SWAP,
          "def-clone: cut at 0x8C and the collection list appended, name, slot flags and Card Swap set")
    check(recipes.run("def-clone", dp, read, pkg=15) == d15 and dp["from_sha256"] == sha(simon),
          "def-clone makes the same bytes again (sha lower-cased)")
    check(recipes.sources("def-clone", dp) == [("dlc:15/data/player/player_simon.def", sha(simon))] and
          recipes.makes_new("def-clone", dp) and "def-clone" in recipes.MAKES_NEW, "def-clone reads its pinned source, makes a new file")
    raises(lambda: recipes.run("def-clone", dp, read), R, "def-clone with text ids needs the host package", "package")
    raises(lambda: recipes.run("def-clone", dp, read, pkg=256), R, "a package past 255 is refused", "0 to 255")
    check([recipes._package_byte(n, "x") for n in (0, 17, 63, 64, 77, 99, 100, 255)] == [0, 0x44, 0xFC, 0x01, 0x35, 0x8D, 0x91, 0xFF],
          "a text id's top byte: the number x 4, above 63 the wide bank")
    raises(lambda: recipes.run("def-clone", dp, lambda rel: simon + b"\0", pkg=15), R, "a source of another length", "164")
    raises(lambda: recipes.run("def-clone", dp, lambda rel: None, pkg=15), R, "a missing source", "missing")
    other = bytearray(simon)
    other[0x6C:0x71] = b"Simen"
    raises(lambda: recipes.run("def-clone", dp, lambda rel: bytes(other), pkg=15), R, "an ascii check that fails", "+0x6C")
    other = bytearray(simon)
    other[0x0C] = 0x40
    raises(lambda: recipes.run("def-clone", dp, lambda rel: bytes(other), pkg=15), R,
           "a text id that is not the source package's own", "own package")
    base_def = recipes.parse("def-clone", {"from": "data/player/player_default.def", "size": 164, "text_ids": [8]})
    raises(lambda: recipes.run("def-clone", base_def, lambda rel: simon, pkg=15), R,
           "a base def's text ids must have top byte 0", "top byte 0x00")
    good = nathan_def_params()
    for what, change, part in (
            ("an unknown key", {"x": 1}, "def-clone: {"),
            ("a set past cut", {"set": [[0x90, "u32", 1]]}, "past cut"),
            ("a text id past cut", {"text_ids": [0x8C]}, "past cut"),
            ("set and bits on one field", {"set": [[0x2C, "u16", 1]]}, "overlaps"),
            ("a u16 set under a text id", {"set": [[0x0A, "u16", 1]]}, "overlaps"),
            ("two sets overlapping", {"set": [[0x60, "u32", 1], [0x62, "u16", 1]]}, "overlaps"),
            ("an ascii value longer than its field", {"set": [[0x6C, "ascii:4", "Simon"]]}, "up to 4"),
            ("a non-printable ascii value", {"set": [[0x6C, "ascii:16", "a\tb"]]}, "printable"),
            ("ascii:0", {"check": [[0x6C, "ascii:0", ""]]}, "ascii:N"),
            ("ascii:65", {"check": [[0x00, "ascii:65", ""]]}, "ascii:N"),
            ("a field past the source's size", {"check": [[162, "u32", 0]]}, "offset"),
            ("bits whose or and clear share a bit", {"bits": [[0x2C, "u16", 3, 1]]}, "different bits"),
            ("bits that change nothing", {"bits": [[0x2C, "u16", 0, 0]]}, "different bits"),
            ("bits with an ascii type", {"bits": [[0x2C, "ascii:2", 1, 0]]}, "u8, u16, u32"),
            ("overlapping text ids", {"text_ids": [0x08, 0x0A]}, "overlap"),
            ("a cut past the size", {"cut": 200}, "cut"),
            ("an append value too big for its type", {"append": [["u8", 256]]}, "append value"),
            ("a short from_sha256", {"from_sha256": "12"}, "64 hex"),
            ("a source that is not a .def", {"from": "dlc:15/data/item/weaponset_dlc15.dat"}, ".def"),
            ("a source outside data/", {"from": "../x.def"}, "game path")):
        raises(lambda: recipes.parse("def-clone", dict(good, **change)), R, "def-clone refuses %s" % what, part)
    raises(lambda: recipes.parse("def-clone", {k: v for k, v in good.items() if k != "cut"}), R,
           "def-clone refuses append without cut", "append goes with cut")
    raises(lambda: recipes.parse("def-clone", {"from": good["from"], "size": 164, "check": [[0, "u32", 1]]}), R,
           "def-clone refuses a recipe that changes nothing", "changes nothing")
    check(recipes.parse("def-clone", dict(good, set=good["set"] + [[0x08, "u32", 0x060000]]))["text_ids"] == [8, 12, 16],
          "def-clone: a text id may sit on the u32 a set gives its index")
    tid = recipes.run("def-clone", recipes.parse("def-clone", dict(good, set=good["set"] + [[0x08, "u32", 0x3C123456]])),
                      read, pkg=2)
    check(struct.unpack_from(">I", tid, 8)[0] == 0x08123456, "def-clone: set gives the low 24 bits, the loader the top byte")

    # table-row: blank rows (souls from scratch), text ids with the host package
    sp = recipes.parse("table-row", souls_params())
    check("from" not in sp and recipes.sources("table-row", sp) == [] and recipes.makes_new("table-row", sp),
          "table-row of blank rows: no source table, a new file")
    s17 = recipes.run("table-row", sp, lambda rel: None, pkg=17)
    s15 = recipes.run("table-row", sp, lambda rel: None, pkg=15)
    check(s17 == dana_souls(17), "21 blank soul rows with Dana's values and package 17: Dana's soulset_dlc17.dat, byte for byte")
    check(s15 == dana_souls(15) and struct.unpack_from(">I", s15, 16 + 4)[0] == 0x3C0D0000,
          "the same rows hosted in package 15: text ids 0x3C0D....")
    raises(lambda: recipes.run("table-row", sp, lambda rel: None), R, "blank rows with text ids need the host package", "package")
    many = dict(souls_params(), rows=souls_params()["rows"] * 2)
    raises(lambda: recipes.parse("table-row", many), R, "42 rows are refused (32 at most)", "1 to 32")
    check(len(recipes.run("table-row", recipes.parse("table-row", dict(many, rows=many["rows"][:32])), None, pkg=0)) ==
          16 + 32 * 60 + 4, "32 rows are taken")
    blank1 = {"magic": "SOUL", "version": 1, "size": 60, "first": 90, "blank": True, "set": [[0, "u32", 1]]}
    check(recipes.run("table-row", recipes.parse("table-row", blank1), None) ==
          b"SOUL" + struct.pack(">IIII", 1, 1, 90, 1) + bytes(56) + bytes(4), "a single blank row (no text ids: no package needed)")
    check(recipes.run("table-row", recipes.parse("table-row", dict(blank1, last=3)), None) ==
          b"SOUL" + struct.pack(">IIII", 1, 1, 90, 1) + bytes(56) + struct.pack(">I", 3),
          "last: the table's last word (the last row's rarity in a soul or spell table)")
    raises(lambda: recipes.parse("table-row", dict(blank1, last=-1)), R, "a negative last word is refused", "last")
    raises(lambda: recipes.parse("table-row", dict(tackle_params(), last=3)), R,
           "an append recipe keeps its target's last word (last refused)", "append recipe")
    raises(lambda: recipes.parse("table-row", dict(blank1, row=0)), R, "a blank row with a row number is refused", "blank row")
    raises(lambda: recipes.parse("table-row", dict(blank1, check=[[0, "u32", 1]])), R, "a blank row with checks is refused",
           "blank row")
    raises(lambda: recipes.parse("table-row", dict(blank1, blank="yes")), R, "blank is true or false", "true or false")
    raises(lambda: recipes.parse("table-row", dict(blank1, from_sha256="0" * 64)), R,
           "from_sha256 without from is refused", "pins the table")
    mixed = {"magic": "SOUL", "version": 1, "size": 60, "first": 90, "rows": [{"blank": True}, {"row": 0}]}
    raises(lambda: recipes.parse("table-row", mixed), R, "a cloned row needs from", "game path")
    src = table(b"SOUL", 1, 60, [b"\x00\x00\x00\x07" + bytes(56)])
    mp = recipes.parse("table-row", dict(mixed, **{"from": "data/player/soulset.dat"}))
    check(recipes.run("table-row", mp, lambda rel: src)[16:16 + 120] == bytes(60) + src[16:76],
          "blank and cloned rows in one table")
    raises(lambda: recipes.parse("table-row", dict(blank1, text_ids=[4, 6])), R, "overlapping text ids are refused", "overlap")
    raises(lambda: recipes.parse("table-row", dict(blank1, text_ids=[58])), R, "a text id past the row is refused", "offset")
    raises(lambda: recipes.parse("table-row", dict(blank1, mode="replace")), R, "an unknown mode is refused", "mode")

    # table-row "append": Martial Art 11 (the Tackle) added to the base martialartsset.dat
    mart = table(b"MART", 1, 60, [mart_row(k, 0x99 + k, 0x10 if k == 1 else 0x4) for k in range(11)])
    ap = recipes.parse("table-row", tackle_params())
    check(ap["mode"] == "append" and recipes.sources("table-row", ap) == [] and not recipes.makes_new("table-row", ap),
          "append mode: rows from the target itself, changes the target")
    a1 = recipes.run("table-row", ap, None, mart, pkg=0)
    check(a1 == dana_martial(mart), "append with Dana's values: Dana's martialartsset.dat, byte for byte")
    check(struct.unpack_from(">III", a1, 4) == (1, 12, 0) and struct.unpack_from(">I", a1, len(a1) - 4)[0] == 11 and
          a1[:16 + 11 * 60][16:] == mart[16:16 + 11 * 60], "append: count 12, the old rows kept, the last word 11")
    check(recipes.run("table-row", ap, None, a1, pkg=0) == a1, "append on its own result changes nothing")
    raises(lambda: recipes.run("table-row", ap, None, mart), R, "append with text ids needs the package (0 for a base file)",
           "package")
    check(struct.unpack_from(">I", recipes.run("table-row", ap, None, mart, pkg=15), 16 + 11 * 60 + 4)[0] == 0x3C0000A6,
          "append in a package's table: the text ids take that package's byte")
    other = recipes.run("table-row", recipes.parse("table-row", dict(tackle_params(), set=[[0x04, "u32", 7]])), None, mart, pkg=0)
    raises(lambda: recipes.run("table-row", ap, None, other, pkg=0), R, "another mod's row at index 11 is refused", "holds 12")
    later = recipes.run("table-row", recipes.parse("table-row", dict(tackle_params(), first=12, set=[[0x04, "u32", 7]])),
                        None, a1, pkg=0)
    check(recipes.run("table-row", ap, None, later, pkg=0) == later, "append: its rows already there before another mod's: no change")
    raises(lambda: recipes.run("table-row", dict(ap, first=13), None, mart, pkg=0), R, "an index past the next free one", "holds 11")
    raises(lambda: recipes.run("table-row", recipes.parse("table-row", dict(tackle_params(), row=11)), None, a1, pkg=0), R,
           "a row cloned from an appended row is refused", "row 11 or later")
    raises(lambda: recipes.run("table-row", ap, None, mart + b"\0", pkg=0), R, "a table of another length", "16 + 11 rows")
    raises(lambda: recipes.run("table-row", ap, None, b"MARS" + mart[4:], pkg=0), R, "another magic", "not a mart")
    raises(lambda: recipes.run("table-row", ap, None, mart[:4] + struct.pack(">I", 2) + mart[8:], pkg=0), R,
           "another version", "version 2")
    zero = table(b"MART", 1, 60, [mart_row(k, 0x99 + k, 0x10 if k == 1 else 0x4) for k in range(11)], last=0)
    z = recipes.run("table-row", ap, None, zero, pkg=0)
    check(z.endswith(bytes(4)) and struct.unpack_from(">I", z, 8)[0] == 12, "append: a last word of 0 stays 0")
    raises(lambda: recipes.run("table-row", ap, None, table(b"MART", 1, 60, [mart_row(k, 0x99 + k, 0x10) for k in range(11)],
                                                           last=3), pkg=0), R, "an unknown last word is refused", "last word")
    unnumbered = table(b"MART", 1, 60, [bytes(0x14) + struct.pack(">I", 0x21C)] * 11)   # (guardset-like: +0x00 all 0,
    plain = recipes.parse("table-row", {"mode": "append", "magic": "MART", "version": 1, "size": 60, "first": 11, "row": 1})
    raises(lambda: recipes.run("table-row", plain, None, unnumbered), R,   # last word 10 by chance)
           "a last word of count - 1 whose rows' +0x00 words are not numbered k - 1 is refused", "not numbered")
    oddrows = table(b"MART", 1, 60, [mart_row(k, 0x99 + k, 0x10) for k in range(5)] + [mart_row(1, 0x99, 0x10)] * 6)
    raises(lambda: recipes.run("table-row", plain, None, oddrows), R,
           "numbered k - 1 over less than half the rows is refused", "not numbered")
    dlcfirst = table(b"MART", 1, 60, [mart_row(k, 0x99 + k, 0x10) for k in range(2)], first=40, last=0)
    d2 = recipes.run("table-row", recipes.parse("table-row", dict(tackle_params(), first=42, text_ids=None)), None, dlcfirst)
    check(struct.unpack_from(">III", d2, 4) == (1, 3, 40), "append to a table starting at index 40: first 42, header first kept")
    raises(lambda: recipes.parse("table-row", dict(tackle_params(), **{"from": "data/player/martialartsset.dat"})), R,
           "append with from is refused", "no from")
    two = recipes.parse("table-row", {"mode": "append", "magic": "MART", "version": 1, "size": 60, "first": 11,
                                      "rows": [{"row": 1}, {"blank": True, "set": [[0x2C, "u32", 1]]}]})
    t2 = recipes.run("table-row", two, None, mart)
    check(struct.unpack_from(">I", t2, 8)[0] == 13 and t2[16 + 11 * 60:16 + 12 * 60] == mart[76:136] and
          struct.unpack_from(">I", t2, len(t2) - 4)[0] == 12 and recipes.run("table-row", two, None, t2) == t2,
          "append two rows (a clone and a blank one), then again: no change")

    # table-bits: the hunters' permission bit (D12)
    def guard(masks, last=0):
        return table(b"GURD", 1, 78, [bytes(0x14) + struct.pack(">I", m) for m in masks], first=231, last=last)
    g = guard([0x21C, 0x4, 0x10, 0x1, 0x20])
    bp = recipes.parse("table-bits", {"magic": "GURD", "version": 1, "size": 78, "offset": "0x14", "type": "u32",
                                      "test": HUNTERS, "set": NATHAN_MASK})
    g1 = recipes.run("table-bits", bp, None, g)
    masks = [struct.unpack_from(">I", g1, 16 + k * 78 + 0x14)[0] for k in range(5)]
    check(masks == [0xA1C, 0x804, 0x810, 0x1, 0x20] and len(g1) == len(g) and
          all(g1[k] == g[k] for k in range(len(g)) if not any(16 + r * 78 + 0x14 <= k < 16 + r * 78 + 0x18 for r in range(5))),
          "table-bits: the bit in every row matching the test (and only in their mask fields)")
    check(g1 == dana_access(g, 78, 0x14, HUNTERS), "table-bits: Dana's equipment-access bytes")
    check(recipes.run("table-bits", bp, None, g1) == g1, "table-bits on its own result changes nothing")
    check(recipes.run("table-bits", dict(bp, expect_rows=3), None, g) == g1, "table-bits: expect_rows 3 matches")
    raises(lambda: recipes.run("table-bits", dict(bp, expect_rows=2), None, g), R, "another match count is refused", "expects 2")
    raises(lambda: recipes.run("table-bits", dict(bp, test=0x40000), None, g), R, "no matching row is refused", "no row")
    raises(lambda: recipes.run("table-bits", bp, None, g[:-1]), R, "a table of another length", "16 + 5 rows")
    raises(lambda: recipes.run("table-bits", bp, None, b"SWPN" + g[4:]), R, "another magic", "not a gurd")
    raises(lambda: recipes.run("table-bits", bp, None, None), R, "no table", "not a gurd")
    u16 = recipes.parse("table-bits", {"magic": "GURD", "version": 1, "size": 78, "offset": 0x16, "type": "u16",
                                       "test": 0x21C, "set": 0x800})
    check(recipes.run("table-bits", u16, None, g) == g1, "table-bits on the mask's low u16: the same file")
    check(recipes.sources("table-bits", bp) == [] and not recipes.makes_new("table-bits", bp),
          "table-bits reads nothing else and changes its target")
    for what, change, part in (("test 0", {"test": 0}, "test"), ("set 0", {"set": 0}, "set"),
                               ("a set too big for a u16", {"type": "u16", "set": 0x10000}, "set"),
                               ("an offset past the row", {"offset": 75}, "offset"), ("type ascii", {"type": "ascii:4"}, "type"),
                               ("an unknown key", {"rows": 3}, "table-bits: {"), ("a bad magic", {"magic": "GUR"}, "magic"),
                               ("expect_rows 0", {"expect_rows": 0}, "expect_rows")):
        raises(lambda: recipes.parse("table-bits", dict(bp, **change)), R, "table-bits refuses %s" % what, part)
    # skip (CHARACTER_HOST_DESIGN.md §12l): rows left closed although they match, not counted in expect_rows
    sk = recipes.parse("table-bits", dict(bp, skip=[2], expect_rows=2))
    gs = recipes.run("table-bits", sk, None, g)
    masks = [struct.unpack_from(">I", gs, 16 + k * 78 + 0x14)[0] for k in range(5)]
    check(masks == [0xA1C, 0x804, 0x10, 0x1, 0x20] and recipes.run("table-bits", sk, None, gs) == gs,
          "table-bits skip [2]: row 2 matches but stays closed; expect_rows counts the other 2; again: no change")
    raises(lambda: recipes.run("table-bits", recipes.parse("table-bits", dict(bp, skip=[3])), None, g), R,
           "a skipped row that doesn't match is refused (another table)", "row 3 has none of the bits")
    raises(lambda: recipes.run("table-bits", recipes.parse("table-bits", dict(bp, skip=[5])), None, g), R,
           "a skipped row past the table is refused", "past the table's 5 rows")
    raises(lambda: recipes.run("table-bits", recipes.parse("table-bits", dict(bp, skip=[0, 1, 2])), None, g), R,
           "skipping every matching row: no row", "no row")
    for what, s, part in (("an empty list", [], "1-64"), ("a row twice", [2, 2], "once"), ("not a list", 2, "1-64"),
                          ("a negative row", [-1], "skip row")):
        raises(lambda: recipes.parse("table-bits", dict(bp, skip=s)), R, "table-bits refuses skip %s" % what, part)


def nathan_manifest():
    """The loader's side (hodlib/hodmod.py): targets, new files, pins and the host package number."""
    import tempfile
    from hodlib import hodmod
    simon = fake_simon_def()
    mart = table(b"MART", 1, 60, [mart_row(k, 0x99 + k, 0x10 if k == 1 else 0x4) for k in range(11)])
    guard = table(b"GURD", 1, 78, [bytes(0x14) + struct.pack(">I", m) for m in (0x21C, 0x1, 0x1C)], last=2)
    dp = nathan_def_params(sha(simon))
    def_out = recipes.run("def-clone", recipes.parse("def-clone", dp), lambda rel: simon, pkg=15)
    mart_out = recipes.run("table-row", recipes.parse("table-row", tackle_params()), None, mart, pkg=0)
    bits = {"magic": "GURD", "version": 1, "size": 78, "offset": 0x14, "type": "u32", "test": HUNTERS, "set": NATHAN_MASK,
            "expect_rows": 2}
    guard_out = recipes.run("table-bits", recipes.parse("table-bits", bits), None, guard)
    souls_out = recipes.run("table-row", recipes.parse("table-row", souls_params()), None, pkg=15)

    def ovs(**over):
        o = [{"id": "def", "target": "dlc:15/data/player/player_nathan.def", "new": True, "sha256": sha(def_out),
              "build": {"kind": "def-clone", "params": dp}},
             {"id": "souls", "target": "dlc:15/data/item/soulset_dlc15.dat", "new": True, "sha256": sha(souls_out),
              "build": {"kind": "table-row", "params": souls_params()}},
             {"id": "tackle", "target": "data/player/martialartsset.dat", "expect_sha256": sha(mart),
              "sha256": sha(mart_out), "build": {"kind": "table-row", "params": tackle_params()}},
             {"id": "guard", "target": "data/player/guardset.dat", "expect_sha256": sha(guard), "sha256": sha(guard_out),
              "build": {"kind": "table-bits", "params": bits}}]
        for k, v in over.items():
            i = [x["id"] for x in o].index(k)
            if v is None:
                o.pop(i)
            else:
                o[i] = dict(o[i], **v)
        return o

    def manifest(o):
        return {"format": "hodmod", "format_version": 1, "id": "nathan-recipes", "uuid": "00000008-0000-4000-8000-000000000008", "version": 1, "title": "t",
                "needs": ["file-overlay", "table-edit"], "overlays": o}

    p = hodmod.parse_manifest(manifest(ovs()))
    check([o["build"]["kind"] for o in p["overlays"]] == ["def-clone", "table-row", "table-row", "table-bits"] and
          [o["new"] for o in p["overlays"]] == [True, True, False, False],
          "a manifest with def-clone, blank table-row, table-row append and table-bits overlays reads")
    E = hodmod.PatchError
    for what, over, part in (
            ("a def-clone without new", {"def": {"new": False, "expect_sha256": "0" * 64}}, "give it new"),
            ("a def-clone without from_sha256", {"def": {"build": {"kind": "def-clone", "params": {
                k: v for k, v in dp.items() if k != "from_sha256"}}}}, "from_sha256"),
            ("a def-clone into the base game", {"def": {"target": "data/player/player_nathan.def"}}, "dlc:NN/data/player"),
            ("a def-clone onto a table", {"def": {"target": "dlc:15/data/item/soulset_dlc15.dat"}}, "dlc:NN/data/player"),
            ("an append marked new", {"tackle": {"new": True, "expect_sha256": ""}}, "table-row not in append mode"),
            ("an append onto a stage file", {"tackle": {"target": "data/stage/stage00_01_set.dat"}}, "append mode"),
            ("a new table outside a package", {"souls": {"target": "data/player/soulset.dat"}}, "dlc:NN/data/item"),
            ("table-bits marked new", {"guard": {"new": True, "expect_sha256": ""}}, "table-row not in append mode"),
            ("table-bits on a stage file", {"guard": {"target": "data/stage/stage00_01_set.dat"}}, "data/player/<set>.dat"),
            ("table-bits on another package's table", {"guard": {"target": "dlc:02/data/item/guardset_dlc03.dat"}},
             "data/player/<set>.dat")):
        raises(lambda: hodmod.parse_manifest(manifest(ovs(**over))), E, "the manifest refuses %s" % what, part)
    check(hodmod.parse_manifest(manifest(ovs(guard={"target": "dlc:02/data/item/guardset_dlc02.dat"}))) is not None and
          hodmod.parse_manifest(manifest(ovs(tackle={"target": "dlc:04/data/item/subweaponset_dlc04.dat"}))) is not None,
          "table-bits and append also take an official DLC's own table (dlc:NN/data/item/<set>_dlcNN.dat)")
    raises(lambda: hodmod.parse_manifest(dict(manifest(ovs()), needs=["file-overlay"])), E,
           "the new kinds need table-edit", "table-edit")

    # run by the loader on a small game: package 15 holds Simon's def; the def and the souls get its number (0x3C)
    with tempfile.TemporaryDirectory() as tmp:
        gd = os.path.join(tmp, "assets")
        os.makedirs(os.path.join(gd, "data", "player"))
        open(os.path.join(gd, "data", "player", "martialartsset.dat"), "wb").write(mart)
        open(os.path.join(gd, "data", "player", "guardset.dat"), "wb").write(guard)
        root = os.path.join(tmp, "content")
        folder = os.path.join(root, "2DFBA400SIMON")
        os.makedirs(os.path.join(folder, "000info"))
        os.makedirs(os.path.join(folder, "data", "player"))
        os.makedirs(os.path.join(folder, "data", "item"))
        open(os.path.join(folder, "000info", "package15.dat"), "wb").write(b"PackageInfo\r\n")
        open(os.path.join(folder, "data", "player", "player_simon.def"), "wb").write(simon)
        patch = hodmod.Patch(hodmod.build_patch(manifest(ovs()), {}))
        notes = []
        out, _ = hodmod._overlays(patch, patch.option_values(None), gd, hodmod.Stack(gd, None, root), None, notes)
        check(out.get("dlc:15/data/player/player_nathan.def") == def_out and out.get("dlc:15/data/item/soulset_dlc15.dat") ==
              souls_out and out.get("data/player/martialartsset.dat") == mart_out and
              out.get("data/player/guardset.dat") == guard_out and not notes,
              "the loader makes all four files as tested, text ids with package 15's byte (%s)" % "; ".join(notes))
        check(out["dlc:15/data/player/player_nathan.def"][8] == 0x3C and
              struct.unpack_from(">I", out["data/player/martialartsset.dat"], 16 + 11 * 60 + 4)[0] == TACKLE_TEXT,
              "the def's text ids say package 15, the base table's Tackle text id package 0")
        open(os.path.join(folder, "data", "player", "player_simon.def"), "wb").write(simon[:-4] + b"\0\0\0\1")
        notes = []
        out, _ = hodmod._overlays(patch, patch.option_values(None), gd, hodmod.Stack(gd, None, root), None, notes)
        check(any("another version of dlc:15/data/player/player_simon.def" in n for n in notes),
              "another Simon def (its checks still pass): made, with a note that it is not the tested one")


def layering():
    """The loader's "made on another mod's version" note (hodmod._overlays, Stack.layered, COMPOSING_KINDS): none for
    a recipe that composes by design on what composing recipes of the mods above left, on the game's own file it was
    tested with; still one for any other recipe, for a file a mod above carried whole, for another game file under
    them, and for a mod carrying a whole file over a mod's version (refused: put it above)."""
    import tempfile
    from hodlib import hodmod
    base = set_file([stage.Gimmick(1, 2, "treasureBox", chest(5, 0, 208, [(5, 12, 30)])),
                     stage.Gimmick(3, 4, "treasureBox", chest(4, 0, 208, [(3, 17, 10)]))])
    guard = table(b"GURD", 1, 78, [bytes(0x14) + struct.pack(">I", m) for m in (0x21C, 0x1, 0x1C)], last=2)
    SET, GUARD = "data/stage/stage00_01_set.dat", "data/player/guardset.dat"
    bits = {"magic": "GURD", "version": 1, "size": 78, "offset": 0x14, "type": "u32", "test": HUNTERS, "set": NATHAN_MASK}

    def run(kind, params, src, orig=None):
        return recipes.run(kind, recipes.parse(kind, params), None, src, orig)

    def mod(mid, ovs, files=None):
        m = {"format": "hodmod", "format_version": 1, "id": mid, "uuid": "00000009-0000-4000-8000-000000000009", "version": 1, "title": mid.capitalize(),
             "needs": ["file-overlay", "table-edit"], "overlays": ovs}
        return hodmod.Patch(hodmod.build_patch(m, files or {}))

    def chest_ov(oid, add, src, style=5, orig=None):
        out = run("chest-items", {"style": style, "add": add}, src, orig if orig is not None else base)
        return {"id": oid, "target": SET, "expect_sha256": sha(src), "sha256": sha(out),
                "build": {"kind": "chest-items", "params": {"style": style, "add": add}}}

    a = mod("first", [chest_ov("chest", [[6, 115, 300]], base),
                      {"id": "bits", "target": GUARD, "expect_sha256": sha(guard), "sha256": sha(run("table-bits", bits, guard)),
                       "build": {"kind": "table-bits", "params": bits}}])
    b_first = chest_ov("chest", [[9, 9, 500]], base)
    b = mod("second", [b_first, chest_ov("boss", [[3, 0xA0, 50]], run("chest-items", {"style": 5, "add": [[9, 9, 500]]}, base, base), style=4),
                       {"id": "bits", "target": GUARD, "expect_sha256": sha(guard), "sha256": sha(run("table-bits", bits, guard)),
                        "build": {"kind": "table-bits", "params": bits}}])
    check(hodmod.COMPOSING_KINDS >= {"chest-items", "card-icon-art", "text-add", "enemy-drops", "table-bits"} and
          "table-row" not in hodmod.COMPOSING_KINDS and "def-field" not in hodmod.COMPOSING_KINDS,
          "COMPOSING_KINDS: chest-items, card-icon-art, text-add, enemy-drops, table-bits (not table-row, def-field)")
    with tempfile.TemporaryDirectory() as tmp:
        gd = os.path.join(tmp, "assets")
        os.makedirs(os.path.join(gd, "data", "stage"))
        os.makedirs(os.path.join(gd, "data", "player"))
        open(os.path.join(gd, *SET.split("/")), "wb").write(base)
        open(os.path.join(gd, *GUARD.split("/")), "wb").write(guard)

        def over(p, st):
            notes = []
            out, _ = hodmod._overlays(p, p.option_values(None), gd, st, None, notes)
            return out, notes

        def stacked(*mods):   # (each mod on what the ones above left, committed as the loader does)
            st, notes = hodmod.Stack(gd), {}
            for p in mods:
                out, notes[p.id] = over(p, st)
                st.commit(p.id, {"plan": {"files": out, "overlays": p.m["overlays"]}}, p.m["title"])
            return st, notes
        st, notes = stacked(a, b)
        check(not notes["first"] and not notes["second"] and st.layered(SET) and st.layered(GUARD),
              "two mods' chest-items and table-bits on one file: no note for the second (%s)" % notes["second"])
        st2, _ = stacked(b, a)
        check(st.data[SET] == st2.data[SET] and st.data[GUARD] == st2.data[GUARD], "... and the same files in either order")
        # a mod above carried the whole file: the recipe on it is noted
        carried = run("chest-items", {"style": 5, "add": [[5, 1, 1]]}, base, base)
        c = mod("carrier", [{"id": "whole", "target": SET, "expect_sha256": sha(base), "sha256": sha(carried),
                             "file": "files/set.dat"}], {"files/set.dat": carried})
        _st, notes = stacked(c, b)
        check(not _st.layered(SET) and any("Carrier's version" in n for n in notes["second"]),
              "on a file a mod above carried whole: noted (%s)" % notes["second"])
        # a recipe that does not compose (here: chest-items taken out of COMPOSING_KINDS) is noted
        keep = hodmod.COMPOSING_KINDS
        hodmod.COMPOSING_KINDS = frozenset(keep - {"chest-items"})
        try:
            _st, notes = stacked(a, b)
            check(any("First's version" in n and SET in n for n in notes["second"]) and
                  not any(GUARD in n for n in notes["second"]), "a recipe kind that doesn't compose: noted (that file only)")
        finally:
            hodmod.COMPOSING_KINDS = keep
        # the game's own file is not the one tested: noted, also when layered
        other = set_file([stage.Gimmick(1, 2, "treasureBox", chest(5, 0, 208, [(5, 12, 30), (9, 1, 1)])),
                          stage.Gimmick(3, 4, "treasureBox", chest(4, 0, 208, [(3, 17, 10)]))])
        open(os.path.join(gd, *SET.split("/")), "wb").write(other)
        _st, notes = stacked(a, b)
        check(any("another version" in n for n in notes["first"]) and any("First's version" in n for n in notes["second"]),
              "another game file under them: both noted (%s)" % notes["second"])
        open(os.path.join(gd, *SET.split("/")), "wb").write(base)
        # a file changed other than through commit (no record of how): not layered, noted
        st3 = hodmod.Stack(gd)
        st3.data[SET], st3.by[SET] = st.data[SET], ["above"]
        _out, n3 = over(b, st3)
        check(not st3.layered(SET) and any("above's version" in n for n in n3), "a file changed with no record: noted")
        # a mod carrying a whole file over another mod's version is refused (put it above)
        st4, _ = stacked(a)
        try:
            over(c, st4)
            check(False, "a carried file over a mod's version: refused")
        except hodmod.PatchError as e:
            check("put it above" in str(e), "a carried file over a mod's version: refused (%s)" % e)


def nathan_package():
    """Nathan as a package of his own (NATHAN_PORT.md §8 Q1): his def and weapon row are made inside it from Simon's
    official package 15 files, so their text ids follow the number the loader picks."""
    from hodlib import modpackage
    E = modpackage.ModPackageError
    simon = fake_simon_def()
    wrow = bytearray(150)
    struct.pack_into(">III", wrow, 0, 7, 0x3C000021, 0x3C000022)
    weapons = table(b"WEPN", 3, 150, [bytes(wrow)], first=500)
    game = {"dlc:15/data/player/player_simon.def": simon, "dlc:15/data/item/weaponset_dlc15.dat": weapons}
    wp = {"from": "dlc:15/data/item/weaponset_dlc15.dat", "from_sha256": sha(weapons), "magic": "WEPN", "version": 3,
          "size": 150, "first": 900, "row": 0, "check": [[0, "u32", 7]], "set": [[4, "u32", 0x31], [8, "u32", 0x32]],
          "text_ids": [4, 8]}
    block = [{"id": "nathan", "title": "Nathan Graves", "built_package": 17,
              "make": {"data/player/player_nathan.def": {"kind": "def-clone", "params": nathan_def_params(sha(simon))},
                       "data/item/weaponset_dlc17.dat": {"kind": "table-row", "params": wp}}}]
    spec = modpackage.parse(block)[0]
    for pkg, top in ((17, 0x44), (18, 0x48)):
        out = modpackage.assemble(spec, {}, None, pkg, game.get)
        d = out.get("data/player/player_nathan.def")
        w = out.get("data/item/weaponset_dlc%02d.dat" % pkg)
        check(d is not None and [d[0x08], d[0x0C], d[0x10]] == [top] * 3 and d == dana_def(simon, pkg),
              "Nathan's package at %d: the def's three text ids' top byte is 0x%02X (Dana's def for that number)" % (pkg, top))
        check(w is not None and struct.unpack_from(">II", w, 16 + 4) == (top << 24 | 0x31, top << 24 | 0x32),
              "Nathan's package at %d: the weapon row cloned from Simon's weaponset_dlc15.dat takes 0x%02X" % (pkg, top))
    raises(lambda: modpackage.assemble(spec, {}, None, 17, dict(game, **{"dlc:15/data/player/player_simon.def":
                                                                         simon[:-4] + b"\0\0\0\1"}).get), E,
           "an official DLC source of another version than the pinned one is refused", "another version")
    raises(lambda: modpackage.assemble(spec, {}, None, 17, {}.get), E, "a missing official DLC source is refused", "missing")

    def bad(make, what, contains):
        raises(lambda: modpackage.parse([dict(block[0], make=make)]), E, what, contains)
    bad({"data/player/player_nathan.def": {"kind": "def-clone", "params": dict(
        nathan_def_params(sha(simon)), **{"from": "dlc:17/data/player/player_simon.def"})}},
        "a def cloned from a non-official package (one of ours, dlc:17) is refused", "not a file of an official DLC")
    bad({"data/item/weaponset_dlc17.dat": {"kind": "table-row", "params": dict(
        wp, **{"from": "dlc:42/data/item/weaponset_dlc42.dat"})}},
        "a row cloned from a non-official package's table (dlc:42) is refused", "not a file of an official DLC")
    bad({"data/player/player_nathan.def": {"kind": "def-clone", "params": dict(nathan_def_params(), from_sha256=None)}},
        "an official DLC def source with no from_sha256 is refused", "from_sha256")
    bad({"data/item/weaponset_dlc17.dat": {"kind": "table-row", "params": {k: v for k, v in wp.items() if k != "from_sha256"}}},
        "an official DLC table source with no from_sha256 is refused", "from_sha256")
    check(modpackage.parse([dict(block[0], make={"data/player/player_nathan.def": {"kind": "def-clone", "params": dict(
        nathan_def_params(), **{"from": "data/player/player_simon.def", "from_sha256": None})}})])[0]["make"],
        "a def cloned from a base game file needs no pin")
    bad({"data/item/guardset_dlc17.dat": {"kind": "table-bits", "params": {}}}, "table-bits is not a package make kind",
        "def-clone")


def nathan_real():
    """The Nathan kinds on the older PC build's own files (read only), against Dana's tools' logic."""
    from hodlib import hodmod
    try:
        from hodlib import library
        st = hodmod.Stack(library.GAME_DATA, None, library.CONTENT)
        simon = st.get("dlc:15/data/player/player_simon.def") if st.dlc_folder(15) else None
    except Exception:  # noqa: BLE001
        st, simon = None, None
    if simon is None:
        print("(no game with Simon's package 15 here: the Nathan real-file checks were skipped)")
        return
    dp = recipes.parse("def-clone", nathan_def_params(sha(simon)))
    d17 = recipes.run("def-clone", dp, st.get, pkg=17)
    check(d17 == dana_def(simon), "the game's own player_simon.def: def-clone with package 17 = Dana's player_test12.def")
    d15 = recipes.run("def-clone", dp, st.get, pkg=15)
    check([k for k in range(len(d15)) if d15[k] != d17[k]] == [8, 12, 16] and d15[8] == 0x3C,
          "hosted in Simon's package 15: only the text ids' top bytes differ (%d bytes)" % len(d15))
    mart = st.get("data/player/martialartsset.dat")
    if mart is not None:
        ap = recipes.parse("table-row", tackle_params())
        a = recipes.run("table-row", ap, st.get, mart, pkg=0)
        check(a == dana_martial(mart) and recipes.run("table-row", ap, st.get, a, pkg=0) == a,
              "the game's own martialartsset.dat: the Tackle appended = Dana's patch_martial; again: no change")
    # D12: every table Dana's equipment access edits that this install has (packages listed, not globbed)
    tables = [("data/player/guardset.dat", "GURD", 1, 78, 0x14, HUNTERS),
              ("data/player/subweaponset.dat", "SWPN", 3, 70, 0x22, CLASSIC)] + \
             [("dlc:%02d/data/item/guardset_dlc%02d.dat" % (n, n), "GURD", 1, 78, 0x14, HUNTERS) for n in (2, 3, 4, 7)] + \
             [("dlc:%02d/data/item/subweaponset_dlc%02d.dat" % (n, n), "SWPN", 3, 70, 0x22, CLASSIC) for n in (2, 4, 16)]
    done = []
    for rel, magic, ver, size, off, test in tables:
        old = st.get(rel)
        if old is None:
            continue
        bp = recipes.parse("table-bits", {"magic": magic, "version": ver, "size": size, "offset": off, "type": "u32",
                                          "test": test, "set": NATHAN_MASK})
        dana = dana_access(old, size, off, test)
        if dana is None:
            raises(lambda: recipes.run("table-bits", bp, None, old), recipes.RecipeError,
                   "%s: no eligible row (Dana skips it), table-bits refuses" % rel, "no row")
        else:
            new = recipes.run("table-bits", bp, None, old)
            check(new == dana and recipes.run("table-bits", bp, None, new) == new,
                  "%s: table-bits = Dana's equipment access; again: no change" % rel)
        done.append(rel)
    check(len(done) >= 2, "%d real permission tables checked" % len(done))


def main():
    # chest-items
    data = set_file([stage.Gimmick(1, 2, "treasureBox", chest(4, 3, -1, [(3, 5, 100), (6, 90, 25)])),
                     stage.Gimmick(3, 4, "treasureBox", chest(1, 3, 3, [(3, 7, 10)])),
                     stage.Gimmick(5, 6, "candle", b"\0" * 8)])
    p = recipes.parse("chest-items", {"style": 4, "add": [[3, 0xA0, 50]], "expect_chests": 1})
    out = recipes.run("chest-items", p, None, data)
    g = stage.SetFile.parse(out).gimmicks
    items = [struct.unpack_from(">HHI", g[0].params, 16 + k) for k in range(0, len(g[0].params) - 16, 8)]
    check(items == [(3, 5, 100), (6, 90, 25), (3, 0xA0, 50)] and g[1].params == chest(1, 3, 3, [(3, 7, 10)]),
          "chest-items adds to the boss chest only")
    again = recipes.run("chest-items", p, None, out)
    check(again == out, "running it twice gives the same file (an equal item is replaced)")
    p2 = recipes.parse("chest-items", {"style": 4, "add": [[3, 5, 7]]})
    items2 = [struct.unpack_from(">HHI", stage.SetFile.parse(recipes.run("chest-items", p2, None, out)).gimmicks[0].params, 16 + k)
              for k in range(0, 24, 8)]
    check(items2 == [(3, 5, 7), (6, 90, 25), (3, 0xA0, 50)], "an existing (official) item gets the new weight, in place")
    # canonical order: the official entries (the game's own file, `base`) stay first, the added ones sorted after them
    # (cards 6, glyphs 9, then the rest by category, index, weight), whatever order the mods run in
    import itertools
    base = set_file([stage.Gimmick(1, 2, "treasureBox", chest(5, 0, 208, [(5, 12, 30), (9, 5, 30)])),
                     stage.Gimmick(3, 4, "treasureBox", chest(4, 0, 208, [(13, 34, 10), (3, 17, 10)])),
                     stage.Gimmick(5, 6, "treasureBox", chest(5, 0, 208, [(5, 12, 30), (9, 5, 30)]))])
    mods = [recipes.parse("chest-items", {"style": 5, "add": [[6, 115, 300]]}),
            recipes.parse("chest-items", {"style": 5, "add": [[9, 9, 500], [9, 8, 300]]}),
            recipes.parse("chest-items", {"style": 4, "add": [[3, 0xA0, 50]]}),
            recipes.parse("chest-items", {"style": 5, "add": [[3, 0xA0, 20], [9, 5, 40]]})]
    results = set()
    for order in itertools.permutations(mods):
        b = base
        for m in order:
            b = recipes.run("chest-items", m, None, b, base)
        results.add(b)
    g = stage.SetFile.parse(next(iter(results))).gimmicks
    lists = [[struct.unpack_from(">HHI", x.params, 16 + k) for k in range(0, len(x.params) - 16, 8)] for x in g]
    check(len(results) == 1 and lists[0] == lists[2] == [(5, 12, 30), (9, 5, 40), (6, 115, 300), (9, 8, 300), (9, 9, 500),
                                                         (3, 0xA0, 20)] and lists[1] == [(13, 34, 10), (3, 17, 10), (3, 0xA0, 50)],
          "four chest recipes in all 24 orders make one file: official entries first (a weight changed in place), "
          "the added ones in canonical order")
    one = next(iter(results))
    check(all(recipes.run("chest-items", m, None, one, base) == one for m in mods), "each recipe again on the result: no change")
    check(recipes.run("chest-items", mods[0], None, one, b"junk") == recipes.run("chest-items", mods[0], None, one),
          "a base that is not a set file: everything already there stays put")
    raises(lambda: recipes.run("chest-items", recipes.parse("chest-items", {"style": 9, "add": [[1, 1, 1]]}), None, data),
           recipes.RecipeError, "no matching chest is refused", "no treasure chest")
    raises(lambda: recipes.run("chest-items", recipes.parse("chest-items", {"style": 4, "add": [[1, 1, 1]], "expect_chests": 2}),
                               None, data), recipes.RecipeError, "a different chest count is refused", "expects 2")
    raises(lambda: recipes.run("chest-items", p, None, b"junk"), recipes.RecipeError, "a file that is not a set file", "not a stage")
    raises(lambda: recipes.parse("chest-items", {"style": 4, "add": [[1, 1]]}), recipes.RecipeError, "a short add entry")
    # chest-items remove (Dana's request 4: Lapiste and Pneuma out of the gold chests)
    rm = recipes.parse("chest-items", {"style": 5, "remove": [[5, 12]]})
    check(rm == {"style": 5, "add": [], "remove": [[5, 12]]}, "remove alone parses (add may be left out)")
    raises(lambda: recipes.parse("chest-items", {"style": 5}), recipes.RecipeError, "neither add nor remove", "required")
    raises(lambda: recipes.parse("chest-items", {"style": 5, "add": [], "remove": []}), recipes.RecipeError,
           "empty add and remove", "remove is a list")
    raises(lambda: recipes.parse("chest-items", {"style": 5, "remove": [[5, 12, 3]]}), recipes.RecipeError,
           "a remove entry with a weight", "[category, index]")
    raises(lambda: recipes.parse("chest-items", {"style": 5, "add": [[5, 12, 3]], "remove": [[5, 12]]}),
           recipes.RecipeError, "one item in add and remove", "both")
    lists_of = lambda b: [[struct.unpack_from(">HHI", x.params, 16 + k) for k in range(0, len(x.params) - 16, 8)]
                          for x in stage.SetFile.parse(b).gimmicks]
    gone = recipes.run("chest-items", rm, None, base, base)
    check(lists_of(gone) == [[(9, 5, 30)], [(13, 34, 10), (3, 17, 10)], [(9, 5, 30)]],
          "remove takes the entry out of every matched chest, the others untouched")
    check(recipes.run("chest-items", rm, None, gone, base) == gone, "remove again on its result: no change")
    rm2 = recipes.parse("chest-items", {"style": 4, "remove": [[13, 34]], "add": [[3, 1, 5]]})
    mods_rm = mods + [rm, rm2]
    results = set()
    for order in itertools.permutations(mods_rm):
        b = base
        for m in order:
            b = recipes.run("chest-items", m, None, b, base)
        results.add(b)
    lists = lists_of(next(iter(results)))
    check(len(results) == 1 and lists[0] == lists[2] == [(9, 5, 40), (6, 115, 300), (9, 8, 300), (9, 9, 500), (3, 0xA0, 20)]
          and lists[1] == [(3, 17, 10), (3, 1, 5), (3, 0xA0, 50)],
          "six chest recipes (two removing official entries) in all 720 orders make one file")
    one = next(iter(results))
    check(all(recipes.run("chest-items", m, None, one, base) == one for m in mods_rm), "each again on the result: no change")
    rm3 = recipes.parse("chest-items", {"style": 5, "remove": [[9, 9]]})
    check(lists_of(recipes.run("chest-items", rm3, None, one, base))[0] == [(9, 5, 40), (6, 115, 300), (9, 8, 300),
                                                                         (3, 0xA0, 20)],
          "remove also takes out another mod's added entry (one already in the file)")
    check(recipes.run("chest-items", recipes.parse("chest-items", {"style": 5, "remove": [[1, 1]]}), None, base, base)
          == base, "removing an item no chest has changes nothing")

    # table-row
    table = b"WEPN" + struct.pack(">III", 3, 2, 0) + bytes(range(150)) + bytes(150) + b"\0\0\0\0"
    tp = recipes.parse("table-row", {"from": "data/player/weaponset.dat", "magic": "WEPN", "version": 3, "size": 150,
                                     "row": 0, "check": [[0x0A, "u16", 0x0A0B]], "set": [[0x20, "u16", 77]],
                                     "fill": [[0x54, 44, 0xFF]], "first": 0xA0})
    row = recipes.run("table-row", tp, lambda path: table if path == "data/player/weaponset.dat" else None)
    check(row[:16] == b"WEPN" + struct.pack(">III", 3, 1, 0xA0) and len(row) == 16 + 150 + 4 and
          struct.unpack_from(">H", row, 16 + 0x20)[0] == 77 and row[16 + 0x54:16 + 0x80] == b"\xff" * 44 and row[16 + 0x80:16 + 0x94] == bytes(range(0x80, 0x94)),
          "table-row clones and edits one row")
    bad = dict(tp, check=[[0x0A, "u16", 1]])
    raises(lambda: recipes.run("table-row", bad, lambda path: table), recipes.RecipeError, "a check that fails", "expects 1")
    raises(lambda: recipes.run("table-row", dict(tp, row=5), lambda path: table), recipes.RecipeError, "a missing row", "no row")
    raises(lambda: recipes.parse("table-row", dict(tp, **{"from": "../x"})), recipes.RecipeError, "a bad source path")

    # table-row: several rows, a source in an official DLC package, its sha256 pinned
    glyp = b"GLYP" + struct.pack(">III", 1, 1, 7) + struct.pack(">IIIIH", 0, 0, 0, 0, 0x40) + bytes(62 - 18) + b"\0\0\0\0"
    gsha = __import__("hashlib").sha256(glyp).hexdigest()
    mp = recipes.parse("table-row", {"from": "DLC:07/data/item/glyphset_dlc07.dat", "from_sha256": gsha.upper(),
                                     "magic": "GLYP", "version": 1, "size": 62, "first": 8,
                                     "rows": [{"row": 0, "check": [[0x10, "u16", 0x40]],
                                               "set": [[0x04, "u32", 0], [0x20, "u16", 0xFFC4], [0x28, "u16", 40]]},
                                              {"row": 0, "set": [[0x04, "u32", 1], [0x08, "u32", 1], [0x28, "u16", 80]]}]})
    check(mp["from"] == "dlc:07/data/item/glyphset_dlc07.dat" and mp["from_sha256"] == gsha and len(mp["rows"]) == 2,
          "table-row reads a dlc: source, its sha256 and two row specs")
    two = recipes.run("table-row", mp, lambda path: glyp if path == "dlc:07/data/item/glyphset_dlc07.dat" else None)
    check(two[:16] == b"GLYP" + struct.pack(">III", 1, 2, 8) and len(two) == 16 + 2 * 62 + 4 and two.endswith(b"\0" * 4)
          and struct.unpack_from(">H", two, 16 + 0x20)[0] == 0xFFC4 and struct.unpack_from(">H", two, 16 + 0x28)[0] == 40
          and struct.unpack_from(">II", two, 16 + 62 + 4) == (1, 1) and struct.unpack_from(">H", two, 16 + 62 + 0x28)[0] == 80,
          "table-row makes a two-row table numbered from first, each row its own edits")
    check(recipes.sources("table-row", mp) == [("dlc:07/data/item/glyphset_dlc07.dat", gsha)] and
          recipes.sources("chest-items", p) == [] and "table-row" in recipes.MAKES_NEW and "text-add" not in recipes.MAKES_NEW,
          "sources() names the pinned table; only table-row makes a file from nothing")
    raises(lambda: recipes.parse("table-row", dict(tp, rows=[{"row": 0}])), recipes.RecipeError,
           "rows and row together are refused", "instead of")
    raises(lambda: recipes.parse("table-row", {k: v for k, v in dict(tp, rows=[]).items() if k not in ("row", "check", "set", "fill")}),
           recipes.RecipeError, "an empty rows list is refused", "rows")
    raises(lambda: recipes.parse("table-row", {k: v for k, v in dict(tp, rows=[{"row": 0, "x": 1}]).items()
                                               if k not in ("row", "check", "set", "fill")}), recipes.RecipeError,
           "an unknown key in a row spec is refused", "rows")
    raises(lambda: recipes.parse("table-row", dict(tp, from_sha256="12")), recipes.RecipeError, "a short from_sha256", "64 hex")
    raises(lambda: recipes.parse("table-row", dict(tp, **{"from": "dlc:7/data/x.dat"})), recipes.RecipeError, "a bad dlc: source")
    raises(lambda: recipes.run("table-row", dict(mp, rows=[dict(mp["rows"][0], check=[[0x10, "u16", 1]])]), lambda path: glyp),
           recipes.RecipeError, "a row spec's check that fails", "expects 1")

    # text-add: the mod's own strings appended to a text bank, at fixed indexes
    bank0 = txrc.write([[[] for _ in range(9)] + [["Ashtarte", "Mummy"], ["d1", "d2"]] + [[] for _ in range(6)]], b"\x12\x34\x56\x78")
    ap = recipes.parse("text-add", {"strings": [[13, 0, "Refectio"], [14, 0, "Heals.\nSlowly."], [13, 1, "Arma Custos"],
                                                [14, 1, "STR up."]]})
    added = recipes.run("text-add", ap, None, bank0)
    key, af = txrc.read(added)
    check(key == b"\x12\x34\x56\x78" and af[0][13] == ["Refectio", "Arma Custos"] and af[0][14] == ["Heals.\nSlowly.", "STR up."]
          and af[0][9] == ["Ashtarte", "Mummy"] and len(af[0]) == 17, "text-add appends, keeping the key and the rest")
    check(recipes.run("text-add", ap, None, added) == added, "text-add on its own result changes nothing")
    raises(lambda: recipes.run("text-add", recipes.parse("text-add", {"strings": [[9, 0, "X"]]}), None, bank0),
           recipes.RecipeError, "an index already taken by another string is refused", "holds 2")
    raises(lambda: recipes.run("text-add", recipes.parse("text-add", {"strings": [[9, 5, "X"]]}), None, bank0),
           recipes.RecipeError, "an index past the next free one is refused", "holds 2")
    raises(lambda: recipes.run("text-add", recipes.parse("text-add", {"strings": [[20, 0, "X"]]}), None, bank0),
           recipes.RecipeError, "a group the bank doesn't have is refused", "no group")
    raises(lambda: recipes.run("text-add", ap, None, b"junk"), recipes.RecipeError, "a file that is not a text bank", "not a text")
    raises(lambda: recipes.parse("text-add", {"strings": [[13, 0, "x" * 1100]]}), recipes.RecipeError, "a long string", "1024")
    raises(lambda: recipes.parse("text-add", {"strings": [[13, 0, "a\tb"]]}), recipes.RecipeError, "a control character", "1024")
    raises(lambda: recipes.parse("text-add", {"strings": [], "lang": "en"}), recipes.RecipeError, "an empty or unknown block")

    # text-bank
    game = txrc.write([[["Sword", "Shield Rod", "Mace"], ["A sword", "A rod of shields", "A mace"]]])
    kp = recipes.parse("text-bank", {"lang": "en", "groups": 17,
                                     "strings": [[0, {"game": [0, 1]}], [1, {"game": [1, 1]}], [2, {"text": "Mod's own"}]]})
    bank = recipes.run("text-bank", kp, lambda path: game if path == "data/text/textres_en.txrc" else None)
    _k, files = txrc.read(bank)
    check(len(files[0]) == 17 and files[0][0] == ["Shield Rod"] and files[0][1] == ["A rod of shields"]
          and files[0][2] == ["Mod's own"], "text-bank takes the game's strings and the mod's own")
    raises(lambda: recipes.run("text-bank", recipes.parse("text-bank", {"lang": "en", "groups": 2, "strings": [[0, {"game": [0, 9]}]]}),
                               lambda path: game), recipes.RecipeError, "a missing game string", "no string")

    # def-field
    dfile = bytes(8) + struct.pack(">H", 0x4FFF) + bytes(30)
    dp = recipes.parse("def-field", {"record": 0, "size": 40, "header": 8, "offset": 0, "type": "u16",
                                     "expect": 0x4FFF, "value": 0x6FFF})
    check(struct.unpack_from(">H", recipes.run("def-field", dp, None, dfile), 8)[0] == 0x6FFF, "def-field changes one field")
    raises(lambda: recipes.run("def-field", dict(dp, expect=1), None, dfile), recipes.RecipeError, "def-field checks first", "expects")

    # the game's own files, when they are here
    try:
        from hodlib import library
        gd = library.GAME_DATA
    except Exception:  # noqa: BLE001
        gd = None
    wset = os.path.join(gd or "", "data", "player", "weaponset.dat")
    if gd and os.path.isfile(wset):
        real = open(wset, "rb").read()
        rp = recipes.parse("table-row", {"from": "data/player/weaponset.dat", "magic": "WEPN", "version": 3, "size": 150,
                                         "row": 65, "check": [[0x0A, "u16", 11], [0x3C, "u32", 69]], "first": 0xA0})
        out = recipes.run("table-row", rp, lambda path: real)
        check(len(out) == 170, "the game's own weaponset: the Mace row clones (as Shield Rod's does)")
        ten = os.path.join(gd, "data", "text", "textres_en.txrc")
        if os.path.isfile(ten):
            t = recipes.run("text-bank", recipes.parse("text-bank", {"lang": "en", "groups": 17, "strings": [[0, {"game": [0, 68]}]]}),
                            lambda path: open(ten, "rb").read())
            check(txrc.read(t)[1][0][0] == ["Shield Rod"], "the game's own text: base weapon name 68 is Shield Rod")
    else:
        print("(no game data here: the game-file checks were skipped)")

    # the older PC build's official DLC (read only), when it is here: the Glyphs mod's recipes on the real files
    from hodlib import hodmod
    game = gamefiles.GAME
    dlc_root = os.path.join(game, "user", "0000000000000000", "58410A7A", "00000002")
    st = hodmod.Stack(os.path.join(game, "assets"), None, dlc_root)
    lum = st.get("dlc:07/data/item/glyphset_dlc07.dat") if os.path.isdir(dlc_root) else None
    if lum is not None and st.dlc_folder(1):
        luminatio = [[0x00, "u32", 0], [0x04, "u32", 0], [0x2E, "u32", 0x20], [0x32, "u16", 26], [0x38, "u16", 111]]
        gp = recipes.parse("table-row", {"from": "dlc:07/data/item/glyphset_dlc07.dat", "magic": "GLYP", "version": 1,
                                         "size": 62, "first": 8, "from_sha256": __import__("hashlib").sha256(lum).hexdigest(),
                                         "rows": [{"row": 0, "check": luminatio, "set": [[0x28, "u16", 40]]},
                                                  {"row": 0, "check": luminatio, "set": [[0x04, "u32", 1], [0x08, "u32", 1]]}]})
        g = recipes.run("table-row", gp, st.get)
        check(struct.unpack_from(">III", g, 4) == (1, 2, 8) and g[16:16 + 62][:0x28] == lum[16:16 + 0x28],
              "the game's own Luminatio row clones into a two-row table from glyph 8")
        check(st.get("dlc:01/data/item/glyphset_dlc01.dat") is None and not st.has_folder("dlc:01/data/item/glyphset_dlc01.dat")
              and st.has_folder("dlc:04/data/item/glyphset_dlc04.dat"),
              "Chapter 7 (package 01) has no glyph table and no data/item folder; package 04 has the folder")
        t01 = st.get("dlc:01/data/text/textres01_en.txrc")
        t = recipes.run("text-add", recipes.parse("text-add", {"strings": [[13, 0, "Refectio"], [14, 0, "Heals."]]}), None, t01)
        check(txrc.read(t)[1][0][13] == ["Refectio"] and txrc.read(t)[1][0][9] == txrc.read(t01)[1][0][9],
              "the game's own Chapter 7 text takes the glyph name at index 0 of group 13, its enemies kept")
        for name in ("stage00_04_set.dat", "stage00_04_set_hard.dat"):
            s = st.get("dlc:01/data/stage/" + name)
            for style, n in ((5, 5), (4, 1)):
                out = recipes.run("chest-items", recipes.parse("chest-items", {"style": style, "expect_chests": n,
                                                                              "add": [[9, 8, 300]]}), None, s)
                check(len(out) > len(s), "Chapter 7 %s: %d chests of style %d take Refectio" % (name, n, style))
        # the built-in Glyphs, Shield Rod and Familiars mods' chest recipes (make_hodmods' own params) on the real files,
        # in all 6 mod orders, as the loader runs them (the game's own file as base): one set of bytes per file
        if st.dlc_folder(2):
            import itertools
            import make_hodmods as mk
            from hodlib import itemslots
            # (the rod's chest names its item: resolved to the tested index, as make_hodmods' shield-rod add() does)
            rod_chest = (mk.ROD_CHEST[0], itemslots.probe(mk.ROD_CHEST[1], "shield-rod",
                                                          itemslots.parse_block([mk.shield_rod_item(st.get)]), "chest"))
            per_mod = [[(t, {"style": s, "expect_chests": n, "add": [[mk.GLYPH_CATEGORY, mk.GLYPH_FIRST + ["refectio", "arma-custos"].index(i), w]
                                                                   for i, w in adds]})
                        for t in mk.CH7_SETS for s, n, adds in mk.GLYPH_CHESTS],
                       [rod_chest],
                       [(t, {"style": s, "expect_chests": n, "add": [[mk.SOUL_CATEGORY, mk.FAM_INDEX[k], w]]})
                        for t, s, n, k, w in mk.FAM_CHESTS]]
            made = []
            for order in itertools.permutations(per_mod):
                files = {}
                for mod in order:
                    for t, prm in mod:
                        files[t] = recipes.run("chest-items", recipes.parse("chest-items", prm), st.get,
                                               files.get(t, st.get(t)), st.get(t))
                made.append(files)
            check(all(m == made[0] for m in made) and len(made[0]) == 3,
                  "the three built-in mods' chest recipes in all 6 orders: byte-identical set files (%s)" % ", ".join(sorted(made[0])))
            purple = [x for x in stage.SetFile.parse(made[0]["dlc:01/data/stage/stage00_04_set_hard.dat"]).gimmicks
                      if x.name == "treasureBox" and struct.unpack_from(">I", x.params, 0)[0] == 5]
            check(all(x.params[16:] == struct.pack(">HHIHHI", 6, mk.FAM_INDEX["faerie"], 30, 9, 8, 30) for x in purple),
                  "Chapter 7 Hard purple chests: the familiar card, then Refectio (Dana's order)")
    else:
        print("(no older PC build with official packages 01 and 07 here: the DLC checks were skipped)")
    nathan_kinds()
    nathan_manifest()
    layering()
    nathan_package()
    nathan_real()
    print()
    print("%d failed" % len(FAILS) if FAILS else "all passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
