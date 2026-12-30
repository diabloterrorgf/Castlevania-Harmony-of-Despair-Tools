"""Offline tests of hodlib/shareditems.py (MODS_100_INSTALL_PLAN.md T2): rows, numbers, tables, text banks, martial arts.

Uses the player's real game tables and text when they are found (library.GAME_DATA / CONTENT, as other tests do), else small
made-up tables of the same shape.

  .venv/Scripts/python.exe -I tools/hodlib/test_shareditems.py
"""
import dataclasses
import os
import random
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import gamenames, hodmod, hodmod2, itemslots, library, shareditems as si, testmods2, txrc  # noqa: E402

KINDS = itemslots.KINDS
LANGS = itemslots.LANGS
FAILS = []


def check(ok, what):
    print("%s  %s" % ("ok  " if ok else "FAIL", what))
    if not ok:
        FAILS.append(what)


# ------------------------------------------------------------------ the game's files
def fake_files():
    """Tables and text of the same shape as the game's: every official index has a row of its own bytes."""
    rng = random.Random(7)
    files = {}
    for name, k in KINDS.items():
        n = 11 if name == "martial" else k.official
        body = b"".join(bytes(rng.randrange(256) for _ in range(k.size)) for _ in range(n))
        files["data/player/%s.dat" % k.set] = k.magic.encode() + struct.pack(">IIII", k.version, n, 0, 0) + body
    sizes = [141, 141, 257, 257, 71, 71, 10, 10, 10, 56, 56, 30, 197, 166, 166, 7, 646]
    for lang in LANGS:
        groups = [["%s %d/%d" % (lang, g, i) for i in range(n)] for g, n in enumerate(sizes)]
        files["data/text/textres_%s.txrc" % lang] = txrc.write([groups])
    return files


def game():
    """(read, real): read(target) -> the game's own bytes for a base or dlc: target."""
    gd = library.GAME_DATA
    if os.path.isfile(os.path.join(gd, "data", "player", "weaponset.dat")) and os.path.isdir(library.CONTENT):
        return hodmod.Stack(gd, dlc_root=library.CONTENT).original, True
    files = fake_files()
    return files.get, False


# ------------------------------------------------------------------ made-up mods
KIND_PLAN = ["weapon"] * 4 + ["armor"] * 3 + ["subweapon"] * 2 + ["soul"] * 4 + ["spell"] * 2 + ["glyph"] * 2 + [
    "darkmagic", "spirit", "beast"] + ["consumable"] * 3 + ["special", "martial", "glyph"]   # (26)


def manifest(n, rows, martial=True, kinds=KIND_PLAN):
    mid = "bulk-%03d" % n
    pool = {k: [g for g in gamenames.names()[k].values() if itemslots.index_of_id(g.number)[1] in rows[k]]
            for k in KINDS}
    items = []
    for j, kind in enumerate(kinds):
        if kind == "martial" and not martial:
            kind = "soul"
        src = pool[kind][(n * 7 + j) % len(pool[kind])]
        it = {"id": "i%02d" % j, "uuid": testmods2.uid(mid, "i%02d" % j), "kind": kind, "copy_of": "game:%s/%s" % (kind, src.name),
              "name": {"en": "%s %d" % (kind, n * 100 + j), "ja": "%s %d J" % (kind, n * 100 + j)} if j % 3 == 0 else
              "%s %d" % (kind, n * 100 + j), "description": "Item %d of %s." % (j, mid)}
        names = hodmod2.VALUES[kind]
        if "attack" in names:
            it["set"] = {"attack": 1 + (n * 3 + j) % 200, "rarity": 1 + j % 5}
        elif "power" in names:
            it["set"] = {"power": 1 + (n + j) % 90, "mp": j % 40, "rarity": 1 + j % 5}
            if "element" in names:
                it["set"]["element"] = "fire"
        elif "defense" in names:
            it["set"] = {"defense": (n + j) % 60, "rarity": 1 + j % 5}
        else:
            it["set"] = {"rarity": 1 + j % 5}
        if kind == "weapon":
            if j == 0:
                it["art"] = "files/art/w/"
                it["shop"] = {"price": 100 + n}
            elif j == 1:
                it["art"] = "game:weapon/%s" % pool["weapon"][3].name
            elif j == 2:
                del it["copy_of"]
                it["blank"] = True
        if kind == "armor" and j == 5:
            it["shop"] = {"price": 50 + n, "unlock": "unlock"}
        if kind == "consumable" and j == 21:
            it["shop"] = {"price": 9}
        items.append(it)
    return {"format": "hodmod", "format_version": 2, "uuid": testmods2.uid(mid), "id": mid, "version": 1, "title": mid,
            "items": items}


def parse(n, rows, **kw):
    return hodmod2.parse(manifest(n, rows, **kw), {"files/art/w/p.opd"})


def zero_text(rec, kind):
    r = bytearray(rec)
    for off in KINDS[kind].text:
        r[off - 4:off] = b"\0\0\0\0"
    return bytes(r)


_READ = {}


def bank(built, lang, g):
    """Group g of a shared bank (each bank is decoded once)."""
    if (id(built), lang) not in _READ:
        _READ[(id(built), lang)] = (built, txrc.read(built.banks[lang])[1][0])
    return _READ[(id(built), lang)][1][g]


def item_text(built, lang, it, rec):
    k = KINDS[it.kind]
    t = struct.unpack_from(">I", rec, k.text[0] - 4)[0]
    return bank(built, lang, k.groups[0])[t], bank(built, lang, k.groups[1])[t]


def u(rec, off, fmt=">H"):
    return struct.unpack_from(fmt, rec, off - 4)[0]


def check_row(it, rec, src, kind_ok):
    """The record equals its source row except where the item's values and the Loader's own words are."""
    k = KINDS[it.kind]
    src = src[4:] if src is not None else bytes(k.size)
    allowed = set()
    for v in it.values:
        allowed |= set(range(v.offset - 4, v.offset - 4 + 2))
    for off in k.text:
        allowed |= set(range(off - 4, off))
    if k.mask is not None:
        allowed |= set(range(k.mask - 4, k.mask))
    if it.kind in hodmod2.POOL_AT:
        allowed |= set(range(hodmod2.POOL_AT[it.kind] - 4, hodmod2.POOL_AT[it.kind]))
    if it.kind in itemslots.SHOP:
        cls, price = itemslots.SHOP[it.kind]
        allowed |= set(range(cls - 4, cls - 2))
        if it.shop:
            allowed |= set(range(price - 4, price))
    if it.kind == "weapon":
        allowed |= set(range(0x54 - 4, 0x94 - 4))
    diff = {i for i in range(k.size) if rec[i] != src[i]}
    ok = diff <= allowed
    for v in it.values:   # (each value reads back)
        old = struct.unpack_from(">H", src, v.offset - 4)[0]
        want = v.value if v.mask is None else (old & ~v.mask & 0xFFFF) | v.value
        ok = ok and u(rec, v.offset) == want
    ok = ok and (k.mask is None or u(rec, k.mask, ">I") == 0)
    if it.kind in hodmod2.POOL_AT:
        ok = ok and u(rec, hodmod2.POOL_AT[it.kind], ">I") == 0
    if it.kind in itemslots.SHOP:
        cls, price = itemslots.SHOP[it.kind]
        ok = ok and u(rec, cls) == (it.shop["class"] if it.shop else 0) and (not it.shop or u(rec, price, ">I") == it.shop["price"])
    if it.kind == "weapon":
        own = it.copy_of is None or (it.art is not None and it.art.source != "game")
        ok = ok and (rec[0x54 - 4:0x94 - 4] == b"\xff" * 64 if own else rec[0x54 - 4:0x94 - 4] == src[0x54 - 4:0x94 - 4])
    return ok and kind_ok


# ------------------------------------------------------------------ tests
def test_offsets(read, rows):
    """hodmod2's VALUES / POOL_AT use the same base (row + 4) as the writer: read one official row of each kind back."""
    en = txrc.read(read("data/text/textres_en.txrc"))[1][0]
    known = {   # {kind: (index, name, {value: number}, chest pool number or None)}: the official rows' own numbers
        "weapon": (0, "Death Scythe", {"attack": 80, "attack_max": 80, "rarity": 5}, 405),
        "subweapon": (3, "Cross", {"power": 10, "power_max": 60, "mp": 15, "rarity": 3}, 305),
        "armor": (1, "Winged Boots", {"defense": 0, "rarity": 5}, 406),
        "soul": (3, "Dracula", {"power": 12, "power_max": 72, "mp": 15, "rarity": 4}, 306),
        "darkmagic": (4, "Soul Steal", {"power": 9, "power_max": 54, "mp": 30, "rarity": 3}, 305),
        "spell": (0, "Nightmare", {"power": 12, "power_max": 72, "mp": 20, "rarity": 3}, None),
        "glyph": (0, "Ignis", {"power": 6, "power_max": 48, "mp": 15, "rarity": 1}, None),
        "spirit": (0, "Holy Flames", {"power": 10, "power_max": 80, "mp": 8, "rarity": 1}, None),
        "beast": (0, "Qing Long", {"power": 10, "power_max": 80, "mp": 10, "rarity": 1}, None),
        "martial": (0, "Uppercut", {"power": 200, "mp": 5, "rarity": 2}, 104),
        "consumable": (0, "High Potion", {"rarity": 3}, 40), "special": (0, "Medusa Head", {"rarity": 5}, None)}
    ok = True
    for kind, (index, name, vals, pool) in known.items():
        k = KINDS[kind]
        rec = si.source_row(rows, kind, index)[4:]
        t = struct.unpack_from(">I", rec, k.text[0] - 4)[0]
        good = en[k.groups[0]][t] == name
        for vn, want in vals.items():
            good = good and u(rec, hodmod2.VALUES[kind][vn][0]) == want
        if pool is not None:
            good = good and (u(rec, hodmod2.POOL_AT[kind]), u(rec, hodmod2.POOL_AT[kind] + 2)) == (pool, 1)
        if not good:
            print("   offsets wrong for", kind, index, name, en[k.groups[0]][t])
        ok = ok and good
    check(ok, "one official row of each kind reads back through VALUES, POOL_AT and the text words (base row + 4)")


def test_bulk(read, rows, text, base):
    mods = [parse(n, rows, martial=n < 50) for n in range(100)]
    total = sum(len(m.items) for m in mods)
    taken = {"weapon": set(range(0, 341)), "soul": set(range(0, 111)) | {116, 117, 118}, "martial": {11}}
    t0 = time.time()
    b = si.build(mods, taken, rows, text, base)
    took = time.time() - t0
    print("     build of %d items: %.2f s" % (total, took))
    check(total == 2600 and len(b.numbers) == 2600 and not b.problems, "2,600 items numbered, no problem (%d, %s)" % (
        len(b.numbers), b.problems[:1]))
    by_uuid = {i.uuid: i for m in mods for i in m.items}
    bad = 0
    for uid, it in by_uuid.items():
        kind, index, _id = b.numbers[uid]
        rec = si.row_of(b, uid)
        at = itemslots.index_of_id(it.copy_of.number)[1] if it.copy_of else None
        src = si.source_row(rows, kind, at) if it.copy_of else None
        if not check_row(it, rec, src, kind == it.kind):
            bad += 1
    check(bad == 0, "each row equals its source plus its values; pool, mask, shop class 0 unless given (%d wrong)" % bad)
    # shop, art
    shop = [i for i in by_uuid.values() if i.shop]
    check(shop and all(u(si.row_of(b, i.uuid), itemslots.SHOP[i.kind][0]) in (1, 2) for i in shop) and
          not any(u(si.row_of(b, i.uuid), itemslots.SHOP[i.kind][0]) for i in by_uuid.values()
                  if i.kind in itemslots.SHOP and not i.shop), "shop class set only for items with shop (%d sold)" % len(shop))
    # tables
    ok = True
    for kind, tb in b.tables.items():
        k = KINDS[kind]
        count, first = struct.unpack_from(">II", tb, 8)
        mine = sorted(i for kd, i, _x in b.numbers.values() if kd == kind)
        ok = ok and tb[:4] == k.magic.encode() and first == b.first[kind] and mine == list(range(first, first + count)) and \
            len(tb) == 20 + count * k.size and struct.unpack_from(">I", tb, 4)[0] == k.version
    check(ok and "martial" not in b.tables, "one table per kind, header magic/version/count/first, no gaps, no martial table")
    check(b.first["weapon"] == 341 and b.first["soul"] == 119 and b.first["armor"] == 250 and b.first["subweapon"] == 20,
          "first = max(taken, official - 1) + 1 (%s)" % {k: b.first[k] for k in ("weapon", "soul", "armor", "subweapon")})
    # text: names in six languages with en fallback
    ok, langs = True, set()
    for uid, it in by_uuid.items():
        if it.kind == "martial":
            continue
        rec = si.row_of(b, uid)
        for lang in LANGS:
            want = (it.name.get(lang), it.description.get(lang))
            ok = ok and item_text(b, lang, it, rec) == want
            langs.add(lang)
    ja = [i for i in by_uuid.values() if "ja" in i.name.langs and i.kind != "martial"][0]
    check(ok and langs == set(LANGS) and len(b.banks) == 6, "names and descriptions right in 6 languages")
    check(item_text(b, "ja", ja, si.row_of(b, ja.uuid))[0].endswith(" J") and item_text(b, "de", ja, si.row_of(b, ja.uuid))[0] == ja.name.langs["en"],
          "a language the text lacks takes en")
    ok = True
    for lang in LANGS:
        groups = txrc.read(b.banks[lang])[1]
        ok = ok and len(groups) == 1 and len(groups[0]) == si.GROUPS and all(g[0] == "" for g in groups[0])
    check(ok, "17 groups, index 0 of each an empty string")
    # martial
    mart = [i for i in by_uuid.values() if i.kind == "martial"]
    mi = sorted(b.numbers[i.uuid][1] for i in mart)
    check(len(mart) == 50 and mi == list(range(12, 62)) and b.martial["placeholders"] == 1,
          "50 martial arts at 12..61 with a placeholder at 11 (%s..%s)" % (mi[:1], mi[-1:]))
    tb = b.martial["table"]
    k = KINDS["martial"]
    check(struct.unpack_from(">I", tb, 8)[0] == 62 and len(tb) == 20 + 62 * k.size and tb[:20 + 11 * k.size] == base[:20 + 11 * k.size][:8] + struct.pack(">I", 62) + base[12:20 + 11 * k.size],
          "base table: the game's 11 rows kept, count 62")
    ph = tb[20 + 11 * k.size:20 + 12 * k.size]
    pt = struct.unpack_from(">I", ph, k.text[0] - 4)[0]
    en = txrc.read(b.martial["banks"]["en"])[1][0]
    check(u(ph, k.mask, ">I") == 0 and en[13][pt] == itemslots.PLACEHOLDER[0], "the placeholder row has mask 0 and the placeholder text")
    ok = True
    for i in mart:
        rec = si.row_of(b, i.uuid)
        t = struct.unpack_from(">I", rec, k.text[0] - 4)[0]
        ok = ok and en[13][t] == i.name.get("en") and en[14][t] == i.description.get("en") and check_row(
            i, rec, si.source_row(rows, "martial", itemslots.index_of_id(i.copy_of.number)[1]), True)
    check(ok, "martial rows and their base-bank text read back")
    # another load order
    order = list(range(100))
    random.Random(3).shuffle(order)
    b2 = si.build([mods[n] for n in order], taken, rows, text, base)
    ok = len(b2.numbers) == 2600 and b2.numbers != b.numbers
    for uid, it in by_uuid.items():
        r1, r2 = si.row_of(b, uid), si.row_of(b2, uid)
        ok = ok and zero_text(r1, it.kind) == zero_text(r2, it.kind)
        if it.kind != "martial":
            ok = ok and all(item_text(b, lang, it, r1) == item_text(b2, lang, it, r2) for lang in ("en", "ja"))
    check(ok, "another load order: other numbers, the same rows and text by UUID")
    return mods, b, took


def test_crossing(rows, text, base):
    mods = [parse(n, rows, martial=False) for n in range(100)]
    b = si.build(mods, {"weapon": set(range(341))}, rows, text, base)
    ws = sorted((i, x) for k, i, x in b.numbers.values() if k == "weapon")
    idx = [i for i, _x in ws]
    ids = dict(ws)
    ok = idx == list(range(341, 341 + 400)) and ids[499] == KINDS["weapon"].base + 499 and \
        ids[500] == itemslots.EXT_BASE + (3 << itemslots.EXT_SHIFT) and ids[640] == ids[500] + 140
    check(ok, "weapons go from stock index 499 to extension ids 500.. in one run (ids %#x, %#x)" % (ids[499], ids[500]))
    ok = all(itemslots.index_of_id(x) == ("weapon", i) for i, x in ws)
    tb = b.tables["weapon"]
    check(ok and struct.unpack_from(">II", tb, 8) == (400, 341) and len(tb) == 20 + 400 * 150,
          "ids map back to the indexes; one table of 400 rows from 341 that crosses the edge")
    # a run at the end of the room
    m = [parse(0, rows, martial=False)]
    b = si.build(m, {"weapon": {498}}, rows, text, base, ext=False)
    check(b.refused == [m[0].uuid] and "weapon" in b.problems[0] and "499" in b.problems[0] or "500" in b.problems[0],
          "without extension ids a mod that does not fit is left out whole, with the limit (%s)" % b.problems[:1])
    b = si.build(m, {"weapon": {498}}, rows, text, base)
    check(not b.problems and b.numbers, "with extension ids the same mod fits")
    b = si.build(m, {"weapon": {itemslots.index_cap("weapon", True) - 2}}, rows, text, base)
    check(b.refused and not b.numbers, "past the extension room it is refused too")


def test_martial_limit(rows, text, base):
    mods = [parse(n, rows, kinds=["martial"]) for n in range(90)]
    b = si.build(mods, {"martial": {11}}, rows, text, base)
    idx = sorted(i for k, i, _x in b.numbers.values() if k == "martial")
    check(idx == list(range(12, 100)) and len(b.refused) == 2 and b.refused == [mods[88].uuid, mods[89].uuid],
          "martial arts stop at index 99: the last two mods are refused (%s..%s, refused %d)" % (idx[:1], idx[-1:], len(b.refused)))
    check("100" in b.problems[0] or "99" in b.problems[0], "its message names the limit: %s" % b.problems[0])
    # the base table already longer (old-form mods appended): the first follows its count
    k = KINDS["martial"]
    n = 14
    big = base[:8] + struct.pack(">I", n) + base[12:] + bytes(k.size * (n - 11))
    b = si.build(mods[:2], {}, rows, text, big)
    check(sorted(i for _k, i, _x in b.numbers.values()) == [14, 15] and b.martial["placeholders"] == 0,
          "with 14 rows in the base table the first is 14, no placeholder")
    b = si.build(mods[:2], {}, rows, None, None)
    check(len(b.refused) == 2 and "text" in b.problems[0] or "martial" in b.problems[0],
          "no base table or text given: martial mods are refused with a message (%s)" % b.problems[:1])
    b = si.build([parse(0, rows, martial=False)], {}, rows, None, None)
    check(not b.problems and not b.martial, "mods without martial arts need neither")


def test_text_limits(rows, text, base):
    """The limits are checked at their real values for one string, and with smaller ones for the totals (a full bank
    of 4 MiB takes txrc's Python writer a minute)."""
    check((si.MAX_STRING, si.MAX_STRINGS, si.MAX_DATA) == (1023, 65535, 0x400000), "limits: 1023 bytes, 65,535 strings, 4 MiB")
    one = parse(0, rows, kinds=["weapon"])
    it0 = one.items[0]
    long = dataclasses.replace(it0, name=hodmod2.Text({"en": "x" * 1024}))
    b = si.build([dataclasses.replace(one, items=(long,))], {}, rows, text, base)
    check(b.refused and "1024" in b.problems[0] and not b.numbers, "a string over 1023 bytes: the mod is refused (%s)" % b.problems[:1])
    ok = dataclasses.replace(it0, name=hodmod2.Text({"en": "x" * 1023}))
    b = si.build([dataclasses.replace(one, items=(ok,))], {}, rows, text, base)
    check(not b.problems and txrc.read(b.banks["en"])[1][0][0][1] == "x" * 1023, "1023 bytes fit and read back")

    def mods(n_mods, per, desc):
        wide = dataclasses.replace(it0, description=hodmod2.Text({"en": desc}))
        return [dataclasses.replace(one, uuid=testmods2.uid("lim", str(n)), id="lim-%d" % n, items=tuple(
            dataclasses.replace(wide, uuid=testmods2.uid("lim", str(n), str(j))) for j in range(per))) for n in range(n_mods)]
    old = si.MAX_DATA, si.MAX_STRINGS
    try:
        si.MAX_DATA = 25000   # (6 mods of 10 items of 1000 bytes: 2 fit)
        b = si.build(mods(6, 10, "d" * 1000), {}, rows, text, base)
        check(b.refused == [m.uuid for m in mods(6, 10, "d" * 1000)][2:] and "bytes" in b.problems[0],
              "the bytes of a language: the mods that do not fit are refused, the earlier ones stay (%s)" % b.problems[:1])
        # (a language only some texts have is counted by what the bank holds: en fallback)
        si.MAX_DATA, si.MAX_STRINGS = old[0], 17 + 2 * 25   # (17 empty strings + 25 items)
        b = si.build(mods(4, 10, "d"), {}, rows, text, base)
        check(len(b.refused) == 2 and "strings" in b.problems[0] and len(b.numbers) == 20,
              "the strings of a bank: 25 items fit, so 2 of 4 mods of 10 do (%s)" % b.problems[:1])
    finally:
        si.MAX_DATA, si.MAX_STRINGS = old


def test_characters(rows, text, base):
    m, files = testmods2.rusty(1)
    mod = hodmod2.parse(m, set(files))
    b = si.build([mod], {}, rows, text, base)
    c = mod.characters[0]
    t = b.char_text[c.uuid]
    check(t == 1 and bank(b, "en", 6)[t] == "Test" and bank(b, "en", 7)[t].startswith("Character of") and bank(b, "en", 8)[t] == "Rusty 01",
          "a character's text: group 6 title (else name), 7 bio, 8 name")
    rows_ok = len(b.tables) == 2 and b.first["weapon"] == 145 and b.first["subweapon"] == 20
    check(rows_ok and not b.problems, "Rusty-shaped mod: weapon at 145, sub-weapons from 20 on a fresh table")


def main():
    read, real = game()
    print("game files: %s" % ("the player's" if real else "made up"))
    rows = si.rowsource(read)
    text = {lang: read("data/text/textres_%s.txrc" % lang) for lang in LANGS}
    base = read("data/player/martialartsset.dat")
    check(all(len(rows[k]) >= KINDS[k].official for k in KINDS if k != "martial") and len(rows["martial"]) == 11,
          "the row source holds every official index (%s)" % {k: len(v) for k, v in rows.items()})
    if real:
        test_offsets(read, rows)
    else:
        print("skip  offset check against official rows: no game files")
    test_bulk(read, rows, text, base)
    test_crossing(rows, text, base)
    test_martial_limit(rows, text, base)
    test_text_limits(rows, text, base)
    test_characters(rows, text, base)
    print("FAILED %d: %s" % (len(FAILS), FAILS) if FAILS else "all passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
