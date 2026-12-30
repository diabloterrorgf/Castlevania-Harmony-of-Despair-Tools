"""Offline test of the save remap (hodlib/saveremap.py, docs/research/UUID_IDENTITY_DESIGN.md §6, D2; piece C2) on
synthetic saves: the plan (moves, swaps, chains, newcomers, vacated and pinned numbers), every number-keyed field of
SAVE_NUMBER_KEYED_FIELDS.md, numbers.json at a start (no record, same, remapped, interrupted, damaged), the hooks and
"Import a save" with numbers.json.

  .venv/Scripts/python.exe -I tools/hodlib/test_saveremap.py
"""
import json
import os
import shutil
import struct
import sys
import tempfile
import uuid

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import identity, itemslots, saveremap as sr  # noqa: E402
from hodlib import gamefiles  # noqa: E402

FAILS = []
XUID = "B13EBABEBABEBABE"
GLYPH = itemslots.KINDS["glyph"].base       # 0x80D
SPIRIT = itemslots.KINDS["spirit"].base     # 0x871
WEAPON = itemslots.KINDS["weapon"].base     # 0x33


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def raises(fn, what, needle=None):
    try:
        fn()
    except sr.RemapError as e:
        check(needle is None or needle in str(e), what + " (%s)" % e)
        return
    check(False, what + " (no error)")


def U(n):
    return str(uuid.UUID(int=0x10000000000040008000000000000000 + n))


def blank():
    """A save as the game's reset leaves it, for the fields the remap reads."""
    d = bytearray(sr.SAVE_SIZE)
    for i in range(64):
        struct.pack_into(">i", d, sr.HIGH_SCORE + 4 * i, -1)
        struct.pack_into(">i", d, sr.BEST_TIME + 4 * i, 600000)
    d[sr.LAST_CHAPTER] = 1
    return d


def u32(d, off):
    return struct.unpack_from(">I", d, off)[0]


def s32(d, off):
    return struct.unpack_from(">i", d, off)[0]


def equip(d, cid, slot, item_id):
    struct.pack_into(">I", d, sr.EQUIP + 60 * (cid - 1) + 4 * slot, item_id)


def equipped(d, cid, slot):
    return u32(d, sr.EQUIP + 60 * (cid - 1) + 4 * slot)


def mastery(d, cid, i):
    return u32(d, sr.MASTERY + 200 * (cid - 1) + 4 * i)


def set_mastery(d, cid, i, v):
    struct.pack_into(">I", d, sr.MASTERY + 200 * (cid - 1) + 4 * i, v)


def chapter_rows(d, n):
    return (s32(d, sr.HIGH_SCORE + 8 * (n - 1)), s32(d, sr.HIGH_SCORE + 8 * (n - 1) + 4),
            s32(d, sr.BEST_TIME + 8 * (n - 1)), s32(d, sr.BEST_TIME + 8 * (n - 1) + 4),
            bytes(d[sr.MUSIC + 12 * (n - 1):sr.MUSIC + 12 * n]), bytes(d[sr.MUSIC_SET + 3 * (n - 1):sr.MUSIC_SET + 3 * n]),
            bytes(d[sr.CLEARED + 2 * (n - 1):sr.CLEARED + 2 * n]))


def set_chapter(d, n, score):
    struct.pack_into(">i", d, sr.HIGH_SCORE + 8 * (n - 1), score)
    struct.pack_into(">i", d, sr.BEST_TIME + 8 * (n - 1) + 4, score // 10)
    struct.pack_into(">I", d, sr.MUSIC + 12 * (n - 1) + 4, 0xABC00000 + score)
    d[sr.MUSIC_SET + 3 * (n - 1) + 1] = 1
    d[sr.CLEARED + 2 * (n - 1)] = 1


def test_offsets():
    # (the module's offsets against SAVE_NUMBER_KEYED_FIELDS.md §2 and modloader's own constants)
    check((sr.HIGH_SCORE, sr.BEST_TIME, sr.CLEARED, sr.KILLS) == (13020, 13276, 14012, 14080), "chapter/kill offsets")
    check(sr.MUSIC + 12 * (5 - 1) == 13520 + 12 * 5 and sr.MUSIC_SET + 3 * (5 - 1) == 13913 + 3 * 5,
          "music rows match modloader.clear_chapters' 13520 + 12N / 13913 + 3N")
    check(sr.KILLS + 4 * sr.RECORDS == sr.SAVE_SIZE, "kill counts end at the last byte")
    check(sr.INVENTORY + sr.INVENTORY_SIZE == 0x2473, "inventory ends at 0x2473")
    check(max(k.base + k.count for k in itemslots.KINDS.values()) == sr.INVENTORY_SIZE, "every item id fits the inventory")


def test_plan():
    old = {"glyph": {U(1): 8, U(2): 9, U(3): 10, U(4): 11}, "chapter": {U(10): 12}}
    new = {"glyph": {U(1): 9, U(2): 8, U(3): 12, U(5): 11, U(6): 13}, "chapter": {U(10): 12}}
    p = sr.plan(old, new)
    check(p.moves["glyph"] == {8: 9, 9: 8, 10: 12}, "a swap and a move")
    check(p.clear["glyph"] == {10, 11, 13}, "cleared: vacated 10, newcomer 11 (U4's old number), newcomer 13")
    check("chapter" not in p.moves and "chapter" not in p.clear, "an unmoved chapter: nothing")
    chain = sr.plan({"glyph": {U(1): 8, U(2): 9, U(3): 10}}, {"glyph": {U(1): 9, U(2): 10, U(3): 11}})
    check(chain.moves["glyph"] == {8: 9, 9: 10, 10: 11} and chain.clear["glyph"] == {8}, "a chain: only its head cleared")
    off = sr.plan({"glyph": {U(1): 8, U(2): 9}}, {"glyph": {U(1): 8}})
    check(not off, "a thing that is off (gone from N, number free): nothing")
    pin = next(iter(itemslots.pins()["soul"].items()))
    pp = sr.plan({"soul": {}}, {"soul": {pin[0]: pin[1]}})
    check(not pp, "a pinned number is never cleared (an older record without the pins)")
    pp = sr.plan({"weapon": {U(7): 3}}, {"weapon": {U(7): 4}})
    check(not pp, "an official number in a record is ignored")
    check(not sr.plan({}, {}), "empty: nothing")
    check(not sr.plan({"package": {U(1): 20}}, {"package": {U(1): 21}}), "packages aren't in the save")


def test_merge():
    old = {"glyph": {U(1): 8, U(2): 9, U(3): 10}, "character": {U(9): 12}}
    new = {"glyph": {U(1): 8, U(4): 10}}
    m = sr.merge(old, new)
    check(m["glyph"] == {U(1): 8, U(2): 9, U(4): 10}, "off thing kept, the reused number's old owner dropped")
    check(m["character"] == {U(9): 12}, "other kinds kept")
    pin, n = next(iter(itemslots.pins()["soul"].items()))
    m = sr.merge({"soul": {U(5): n}}, {"soul": {pin: n, U(6): 40}})
    check(m["soul"] == {U(5): n, U(6): 40}, "a pinned number stays the item's that the save's record has there (a new tools folder)")
    check(sr.merge({"soul": {pin: n}}, {"soul": {U(5): n}})["soul"] == {U(5): n}, "an old record's pin goes to the item that took it over")
    check(sr.merge({"soul": {}}, {"soul": {pin: n}})["soul"] == {pin: n}, "without one the pin stays")


def test_known_rows():
    nathan, rusty = list(itemslots.HOST_ROWS)
    whip, swap, own = identity.host_item(nathan, 0), identity.host_item(nathan, 1), identity.host_item(rusty, 0)
    card, chappy = itemslots._NATHAN_CARDS[0][1], "bfa3fa36-9965-4edf-a5b6-6829c666a0b4"
    check((whip, swap, own) == ("7d47b930-42c2-5981-aafe-91fef5f2b8f6", "92462241-4868-5fb0-ad2e-bd2053477ea6",
                                "36e442ee-6aea-5806-924e-4c8e3de17329"), "the host rows' UUIDs are the ones in saves")
    old = {"soul": {card: 90}, "weapon": {U(1): 145}}
    got = sr.known_rows(old)
    check(got == {"soul": {card: 90}, "weapon": {U(1): 145, whip: 149, swap: 150}} and old["weapon"] == {U(1): 145},
          "a record with Nathan's cards: his two weapons; the record itself unchanged")
    check(sr.known_rows({"subweapon": {chappy: 20}})["weapon"] == {own: 164} and
          sr.known_rows({"character": {rusty: 14}})["weapon"] == {own: 164}, "Rusty by a sub-weapon or by the seat: the whip")
    same = {"soul": {U(1): 111}, "weapon": {U(2): 164}}
    check(sr.known_rows(same) is same and sr.known_rows(None) is None and sr.known_rows({}) == {}, "neither there: nothing")
    check(sr.known_rows({"soul": {card: 90}, "weapon": {U(2): 149, swap: 200}})["weapon"] == {U(2): 149, swap: 200},
          "a number that is another item's, and an item the record has elsewhere, stay")
    pins = {k: dict(v) for k, v in itemslots.pins().items()}
    got = sr.known_rows(pins)
    check(sorted(got["soul"].values()) == [116, 117, 118] and all(got[k].get(u) == n for (k, n), (_m, u) in itemslots.PIN_ITEMS.items() if k != "weapon") and
          got["martial"] == pins["martial"] and got["weapon"] == pins["weapon"], "the CotM enemies' pins: their items; the other pins stay")
    check(sr.known_rows(got) is got, "again: nothing more")
    with tempfile.TemporaryDirectory() as tmp:
        save = os.path.join(tmp, "savedata.dat")
        data = bytes(sr.SAVE_SIZE)
        with open(save, "wb") as f:
            f.write(data)
        p = sr.snapshot_path(tmp, XUID, save)
        os.makedirs(os.path.dirname(p))
        sr.write_snapshot(p, old, sr.sha256(data))
        sr.remap_profile(save, XUID, sr.current_numbers({}, {}), tmp)
        kept = sr.load_snapshot(p)["numbers"]
        check(kept["weapon"].get(whip) == 149, "a remap writes the completed record")
    check(sr.merge(got, sr.current_numbers({}, {}))["soul"] == got["soul"], "and a new tools folder's pins don't take them back")


def test_numbers():
    raises(lambda: sr.clean_numbers({"glyph": {U(1): 8, U(2): 8}}), "two uuids at one number", "twice")
    raises(lambda: sr.clean_numbers({"glyph": {"refectio": 8}}), "a name, not a uuid")
    raises(lambda: sr.clean_numbers({"glyph": {U(1): True}}), "a bool number")
    up = sr.clean_numbers({"glyph": {U(1).upper(): 8}})
    check(up == {"glyph": {U(1): 8}}, "upper case read, canonical kept")
    cur = sr.current_numbers({"glyph": {U(1): 8}}, {"chapter": {U(2): 12}})
    check(cur["glyph"] == {U(1): 8} and cur["chapter"] == {U(2): 12}, "this start's numbers")
    check(cur["soul"] == itemslots.pins()["soul"], "pins are in this start's numbers")
    # a mod that took its pinned indexes over (the scripted CotM build: its own items at 116-118 and 26): the registry
    # owns those numbers, the legacy pin uuid is not a second owner at them
    own = {"soul": {U(10): 116, U(11): 117, U(12): 118}, "spell": {U(13): 26}}
    cur2 = sr.current_numbers(own)
    check(cur2["soul"][U(10)] == 116 and cur2["spell"] == {U(13): 26} and
          len(set(cur2["soul"].values())) == len(cur2["soul"]) == 3,
          "a registry item at a pinned number: no second owner (no 'given twice')")
    mix = sr.current_numbers({"soul": {U(10): 116}})
    check(mix["soul"][U(10)] == 116 and 117 in mix["soul"].values() and 118 in mix["soul"].values(),
          "the pins at numbers the registry doesn't hold stay (117, 118)")


def test_items():
    d = blank()
    d[sr.INVENTORY + GLYPH + 8] = 0x13   # (Refectio: 1 copy)
    d[sr.INVENTORY + GLYPH + 9] = 0x23
    d[sr.INVENTORY + GLYPH + 11] = 0x53  # (U4 at 11, dropped: a newcomer takes 11)
    d[sr.INVENTORY + 0xAC] = 0x20        # (the official item the game sets every time)
    equip(d, 6, 8, GLYPH + 8)            # (Shanoa)
    equip(d, 6, 9, GLYPH + 9)
    equip(d, 6, 10, GLYPH + 11)
    equip(d, 6, 12, GLYPH + 0)           # (an official glyph)
    equip(d, 1, 3, GLYPH + 8)            # (an odd save: someone else holds the id too)
    set_mastery(d, 6, 8, 100)
    set_mastery(d, 6, 9, 200)
    set_mastery(d, 6, 10, 300)
    set_mastery(d, 6, 11, 400)
    set_mastery(d, 2, 8, 777)            # (Jonathan's row: subweapon 8, not a glyph)
    old = {"glyph": {U(1): 8, U(2): 9, U(3): 10, U(4): 11}}
    new = {"glyph": {U(1): 9, U(2): 8, U(3): 60, U(5): 11}}
    out = sr.apply(d, sr.plan(old, new))
    inv = lambda i: out[sr.INVENTORY + i]  # noqa: E731
    check(inv(GLYPH + 9) == 0x13 and inv(GLYPH + 8) == 0x23, "inventory swapped as whole bytes")
    check(inv(GLYPH + 11) == 0 and inv(GLYPH + 60) == 0 and inv(GLYPH + 10) == 0, "newcomer and vacated cleared")
    check(inv(0xAC) == 0x20, "official byte untouched")
    check(equipped(out, 6, 8) == GLYPH + 9 and equipped(out, 6, 9) == GLYPH + 8, "equipped ids swapped")
    check(equipped(out, 6, 10) == 0, "an equipped id whose number a newcomer took: emptied")
    check(equipped(out, 6, 12) == GLYPH and equipped(out, 1, 3) == GLYPH + 9, "official kept; every row's words mapped")
    check(mastery(out, 6, 9) == 100 and mastery(out, 6, 8) == 200, "Shanoa's glyph mastery swapped")
    check(mastery(out, 6, 10) == 0, "moved to index 60 (>= 50): its points are lost, the old slot cleared")
    check(mastery(out, 6, 11) == 0, "a newcomer's mastery slot cleared")
    check(mastery(out, 2, 8) == 777, "Jonathan's row (another kind in the same slots) untouched")
    check(d[sr.INVENTORY + GLYPH + 8] == 0x13, "the input is not changed")


def test_worn_unknown():
    d = blank()
    equip(d, 2, 3, GLYPH + 20)   # (an item of a mod that isn't here, at the number U(1) gets now)
    equip(d, 2, 4, GLYPH + 12)
    out = sr.apply(d, sr.plan({"glyph": {U(1): 12, U(9): 20}}, {"glyph": {U(1): 20}}))
    check(equipped(out, 2, 3) == 0 and equipped(out, 2, 4) == GLYPH + 20, "a worn item nobody knows doesn't turn into the one that gets its number")


def test_parked(tmp):
    """An item this PC doesn't know, at a number something else has here (B-tools-old-route-unknown-item-copies)."""
    first = itemslots.KINDS["glyph"].official
    save = os.path.join(tmp, "parked", XUID, "58410A7A", "00000001", "dchd_savedata", "savedata.dat")
    data_dir = os.path.join(tmp, "parked_loader")
    d = blank()
    base = itemslots.KINDS["glyph"].base
    d[sr.INVENTORY + base + first] = 0x53
    equip(d, 6, 13, base + first)
    set_mastery(d, 6, first, 700)
    d[sr.INVENTORY + base + 49] = 0x23   # (something no record names: no free place)
    set_mastery(d, 6, 48, 33)   # (a word that may be another kind's)
    write(save, bytes(d))
    path = sr.snapshot_path(data_dir, XUID, save)
    sr.write_snapshot(path, {"glyph": {U(1): first, U(3): first + 1}}, sr.sha256(d))
    here = sr.current_numbers({"glyph": {U(2): first}}, {})
    r = sr.remap_profile(save, XUID, here, data_dir)
    o, nums = read(save), sr.load_snapshot(path)["numbers"]["glyph"]
    at = nums.get(U(1))
    check(at == 47 and mastery(o, 6, 48) == 33 and nums[U(2)] == first and nums[U(3)] == first + 1, "an unknown item whose number is taken gets a free one in the record: %s" % nums)
    check(at and o[sr.INVENTORY + base + at] == 0x53 and equipped(o, 6, 13) == base + at and mastery(o, 6, at) == 700, "with its copies, worn, with its mastery")
    check(o[sr.INVENTORY + base + first] == 0 and mastery(o, 6, first) == 0 and o[sr.INVENTORY + base + 49] == 0x23 and r["state"] == "remapped",
          "the new item starts with nothing, and what no record names stays")
    sr.remap_profile(save, XUID, here, data_dir)
    check(read(save) == o and sr.load_snapshot(path)["numbers"]["glyph"] == nums, "the next start moves nothing")
    sr.remap_profile(save, XUID, sr.current_numbers({"glyph": {U(1): first + 5, U(2): first}}, {}), data_dir)
    o = read(save)
    check(o[sr.INVENTORY + base + first + 5] == 0x53 and mastery(o, 6, first + 5) == 700, "a PC that knows it has it at its own number again")
    beast = itemslots.KINDS["beast"]
    full = {U(20 + i): i for i in range(beast.official, beast.count)}
    d[sr.INVENTORY + beast.base + beast.official] = 0x13
    p = sr.parked({"beast": {U(1): beast.official}}, {"beast": full}, d)
    check(p == {"beast": full}, "with no number free: as before")
    n = {"glyph": {U(2): first + 1}}
    check(sr.parked({"glyph": {U(1): first + 1}}, n, blank()) is n, "one the save has nothing of takes no number")


def test_mastery_users():
    d = blank()
    equip(d, 8, 8, SPIRIT + 3)           # (Maria: a mod spirit)
    set_mastery(d, 8, 3, 50)
    set_mastery(d, 7, 3, 60)             # (someone with no spirit equipped)
    us = sr.mastery_users(d)
    check(us["spirit"] == {8} and us["glyph"] == {6}, "users: equipped spirits + Shanoa for glyphs")
    out = sr.apply(d, sr.plan({"spirit": {U(1): 3}}, {"spirit": {U(1): 4}}))
    check(mastery(out, 8, 4) == 50 and mastery(out, 8, 3) == 0, "Maria's spirit mastery moved")
    check(mastery(out, 7, 3) == 60, "a character not using spirits: row untouched")
    check(equipped(out, 8, 8) == SPIRIT + 4, "and her equipped spirit")
    w = blank()
    equip(w, 2, 0, WEAPON + 150)
    out = sr.apply(w, sr.plan({"weapon": {U(1): 150}}, {"weapon": {U(1): 151}}))
    check(equipped(out, 2, 0) == WEAPON + 151, "a weapon (no mastery) moves in the equipped slots")


def test_chapters_and_kills():
    d = blank()
    set_chapter(d, 12, 1000)
    set_chapter(d, 13, 2000)
    set_chapter(d, 14, 3000)
    set_chapter(d, 6, 99)                # (official: never in a numbering)
    d[sr.LAST_CHAPTER] = 12
    struct.pack_into(">I", d, sr.KILLS + 4 * 66, 5)
    struct.pack_into(">I", d, sr.KILLS + 4 * 76, 7)
    struct.pack_into(">I", d, sr.KILLS + 4 * 2, 9)
    r12, r13, r6 = chapter_rows(d, 12), chapter_rows(d, 13), chapter_rows(d, 6)
    old = {"chapter": {U(1): 12, U(2): 13, U(3): 14}, "enemy_record": {U(4): 66, U(5): 76}}
    new = {"chapter": {U(1): 13, U(2): 12, U(6): 14}, "enemy_record": {U(4): 86, U(5): 300}}
    out = sr.apply(d, sr.plan(old, new))
    check(chapter_rows(out, 13) == r12 and chapter_rows(out, 12) == r13, "chapter records, music rows, cleared swapped")
    check(chapter_rows(out, 14) == (-1, -1, 600000, 600000, bytes(12), bytes(3), bytes(2)),
          "a newcomer's chapter: reset values")
    check(chapter_rows(out, 6) == r6, "official chapter untouched")
    check(out[sr.LAST_CHAPTER] == 13, "the last-chapter byte follows its chapter")
    check(u32(out, sr.KILLS + 4 * 86) == 5 and u32(out, sr.KILLS + 4 * 66) == 0, "kill counts moved")
    check(u32(out, sr.KILLS + 4 * 76) == 0, "a record moved past 255: dropped (the game can't count it)")
    check(u32(out, sr.KILLS + 4 * 2) == 9, "an official record untouched")
    raises(lambda: sr.apply(bytearray(10), sr.Plan()), "a short save refused")


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def read(path):
    with open(path, "rb") as f:
        return f.read()


def test_start(tmp):
    data_dir = os.path.join(tmp, "loader_data")
    save = os.path.join(tmp, "user", XUID, "58410A7A", "00000001", "dchd_savedata", "savedata.dat")
    d = blank()
    d[sr.INVENTORY + GLYPH + 8] = 0x13
    equip(d, 6, 8, GLYPH + 8)
    write(save, d)
    snap = sr.snapshot_path(data_dir, XUID, save)
    n1 = sr.current_numbers({"glyph": {U(1): 8}}, {"chapter": {U(2): 12}})
    r = sr.remap_profile(save, XUID, n1, data_dir)
    check(r["state"] == "new" and any("no number record" in n for n in r["notes"]), "first start: no record, a note")
    check(sr.load_snapshot(snap)["numbers"] == n1 and read(save) == bytes(d), "snapshot = N, save untouched")
    r = sr.remap_profile(save, XUID, n1, data_dir)
    check(r["state"] == "same" and not r["notes"], "same numbers: nothing, no note")
    # (Refectio moves from 8 to 12; a game save in between changed the sha: normal)
    d2 = bytearray(d)
    d2[0x2474] = 1   # (gold)
    write(save, d2)
    n2 = sr.current_numbers({"glyph": {U(1): 12}}, {"chapter": {U(2): 12}})
    names = {U(1): "Refectio"}
    r = sr.remap_profile(save, XUID, n2, data_dir, name=lambda u: names.get(u, u[:8]))
    out = read(save)
    check(r["state"] == "remapped" and "Refectio moved from glyph 8 to 12" in r["notes"][0], "remapped, with the note")
    check(out[sr.INVENTORY + GLYPH + 12] == 0x13 and equipped(out, 6, 8) == GLYPH + 12, "the save was rewritten")
    check(r["backup"] and read(r["backup"]) == bytes(d2) and os.path.basename(r["backup"]).startswith(XUID)
          and r["backup"].endswith("-remap.dat"), "backup of the old save in save_backups")
    s = sr.load_snapshot(snap)
    check(s["pending"] is None and s["numbers"]["glyph"] == {U(1): 12} and s["save_sha256"] == sr.sha256(out),
          "snapshot = N, no pending")
    check(not [f for f in os.listdir(os.path.dirname(save)) if f.endswith(".tmp")], "no temp file left")
    r = sr.remap_profile(save, XUID, n2, data_dir)
    check(r["state"] == "same", "a second start: nothing more")
    # (turned off: the item leaves this start's numbers; its bytes stay, the record keeps it)
    n3 = sr.current_numbers({}, {"chapter": {U(2): 12}})
    r = sr.remap_profile(save, XUID, n3, data_dir)
    check(r["state"] == "same" and read(save) == out, "an off item keeps its bytes")
    check(sr.load_snapshot(snap)["numbers"]["glyph"] == {U(1): 12}, "and its number in the record")

    # Hooks (CHARACTER_SLOTS S6): run in the same write; raising stops it.
    seen = []

    def hook(data, old, new, xuid, path):
        seen.append((dict(old.get("glyph", {})), dict(new.get("glyph", {}))))
        data[0x32C8] = 2
        return ["hook note"]
    r = sr.remap_profile(save, XUID, n2, data_dir, hooks=[hook])
    check(seen and seen[0] == ({U(1): 12}, {U(1): 12}) and read(save)[0x32C8] == 2 and "hook note" in r["notes"],
          "a hook's change is written (with a backup)")

    def bad(data, old, new, *_):
        raise sr.RemapError("hook refused")
    before = read(save)
    raises(lambda: sr.remap_profile(save, XUID, n2, data_dir, hooks=[bad]), "a hook that raises stops it", "hook refused")
    check(read(save) == before and sr.load_snapshot(snap)["pending"] is None, "nothing written")

    # A write that fails: RemapError, the record says B with a pending change resolved by the sha.
    real = sr._write_atomic
    calls = []

    def failing(path, data):
        calls.append(path)
        if path == save:
            raise OSError("disk full")
        return real(path, data)
    sr._write_atomic = failing
    try:
        n4 = sr.current_numbers({"glyph": {U(1): 14}}, {"chapter": {U(2): 12}})
        raises(lambda: sr.remap_profile(save, XUID, n4, data_dir), "a failed save write raises", "disk full")
    finally:
        sr._write_atomic = real
    s = sr.load_snapshot(snap)
    check(not s["pending"] and read(save) == before, "refused before the replace: nothing pending (the player may go on without the tools), save unchanged")
    r = sr.remap_profile(save, XUID, n4, data_dir)
    out = read(save)
    check(r["state"] == "remapped" and out[sr.INVENTORY + GLYPH + 14] == 0x13 and out[sr.INVENTORY + GLYPH + 12] == 0,
          "next start: remapped from the numbers before")
    # (interrupted after the replace: the save holds N already; the pending entry says so)
    n5 = sr.current_numbers({"glyph": {U(1): 15}}, {"chapter": {U(2): 12}})
    p = sr.plan(sr.load_snapshot(snap)["numbers"], n5)
    moved = sr.apply(out, p)
    sr.write_snapshot(snap, sr.load_snapshot(snap)["numbers"], sr.sha256(out),
                      pending={"to": sr.merge(sr.load_snapshot(snap)["numbers"], n5), "save_sha256_before": sr.sha256(out)})
    write(save, moved)
    r = sr.remap_profile(save, XUID, n5, data_dir)
    check(r["state"] == "same" and read(save) == bytes(moved), "after the replace: N already, never moved twice")
    check(sr.load_snapshot(snap)["pending"] is None, "pending resolved")

    # Damaged record: put aside, treated as no record.
    with open(snap, "w") as f:
        f.write("{not json")
    r = sr.remap_profile(save, XUID, n5, data_dir)
    check(r["state"] == "new" and any("could not be read" in n for n in r["notes"]), "damaged record: a note")
    check(any(f.startswith("numbers.json.damaged-") for f in os.listdir(os.path.dirname(snap))), "kept aside")
    # Wrong size: skipped, nothing written.
    write(save, b"x" * 100)
    r = sr.remap_profile(save, XUID, n5, data_dir)
    check(r["state"] == "skipped" and read(save) == b"x" * 100, "a save of another size: skipped")
    raises(lambda: sr.snapshot_path(data_dir, "../x", save), "a profile id that isn't one")
    # A copied folder that isn't a profile's: skipped with a note, never a refused start.
    copy = os.path.join(tmp, "user", XUID + " - Copy", "58410A7A", "00000001", "dchd_savedata", "savedata.dat")
    write(copy, blank())
    notes = sr.remap_all([{"xuid": XUID + " - Copy", "path": copy}], n5, data_dir)
    check(notes and "not in a profile's folder" in notes[0], "a non-profile folder: skipped with a note")
    # Two game installs with a save of one profile: each its own record and numbering.
    a = os.path.join(tmp, "installA", XUID, "58410A7A", "00000001", "dchd_savedata", "savedata.dat")
    b = os.path.join(tmp, "installB", XUID, "58410A7A", "00000001", "dchd_savedata", "savedata.dat")
    da = blank()
    da[sr.INVENTORY + GLYPH + 8] = 0x13
    write(a, da)
    write(b, blank())
    check(sr.snapshot_path(data_dir, XUID, a) != sr.snapshot_path(data_dir, XUID, b), "one record per save folder")
    m1 = sr.current_numbers({"glyph": {U(1): 8}}, {})
    m2 = sr.current_numbers({"glyph": {U(1): 9}}, {})
    sr.remap_profile(a, XUID, m1, data_dir)
    sr.remap_profile(a, XUID, m2, data_dir)
    check(read(a)[sr.INVENTORY + GLYPH + 9] == 0x13, "install A remapped")
    r = sr.remap_profile(b, XUID, m2, data_dir)
    check(r["state"] == "new" and read(b) == bytes(blank()), "install B: its own first record, A's never applied")


def test_import(tmp):
    # PC A: Refectio at glyph 8; PC B: Refectio at 12, and something else at 8.
    a_dir, b_dir = os.path.join(tmp, "a"), os.path.join(tmp, "b")
    a_save, b_save = os.path.join(tmp, "a_save", "savedata.dat"), os.path.join(tmp, "b_save", "savedata.dat")
    da = blank()
    da[sr.INVENTORY + GLYPH + 8] = 0x13
    equip(da, 6, 8, GLYPH + 8)
    write(a_save, da)
    na = sr.current_numbers({"glyph": {U(1): 8}}, {})
    sr.remap_profile(a_save, XUID, na, a_dir)
    bundle = os.path.join(tmp, "my" + sr.BUNDLE_EXT)
    e = sr.export_save(a_save, XUID, a_dir, bundle)
    check(e["numbers"] and os.path.isfile(bundle), "exported with numbers.json")
    db = blank()
    db[sr.INVENTORY + GLYPH + 8] = 0x43
    write(b_save, db)
    nb = sr.current_numbers({"glyph": {U(1): 12, U(2): 8}}, {})
    sr.remap_profile(b_save, XUID, nb, b_dir)
    i = sr.import_save(bundle, b_save, XUID, b_dir)
    check(i["numbers"] and read(b_save) == bytes(da) and read(i["backup"]) == bytes(db), "imported, B's save kept")
    check(sr.load_snapshot(sr.snapshot_path(b_dir, XUID, b_save))["numbers"]["glyph"] == {U(1): 8}, "A's numbering came along")
    r = sr.remap_profile(b_save, XUID, nb, b_dir)
    out = read(b_save)
    check(r["state"] == "remapped" and out[sr.INVENTORY + GLYPH + 12] == 0x13 and equipped(out, 6, 8) == GLYPH + 12,
          "next start: Refectio at 12 on this PC")
    check(out[sr.INVENTORY + GLYPH + 8] == 0, "PC B's other item at 8 starts from nothing")
    # A bare savedata.dat: no record.
    i = sr.import_save(a_save, b_save, XUID, b_dir)
    check(not i["numbers"] and not os.path.exists(sr.snapshot_path(b_dir, XUID, b_save)), "bare save: no record")
    r = sr.remap_profile(b_save, XUID, nb, b_dir)
    check(r["state"] == "new" and any("no number record" in n for n in r["notes"]), "then the no-record note")
    # Interrupted import over a save that had no record: never read as an empty numbering (that would clear all).
    os.remove(sr.snapshot_path(b_dir, XUID, b_save))
    real = sr._write_atomic

    def failing(path, data):
        if path == b_save:
            raise OSError("cut")
        return real(path, data)
    sr._write_atomic = failing
    try:
        raises(lambda: sr.import_save(bundle, b_save, XUID, b_dir), "import write failure raises", "cut")
    finally:
        sr._write_atomic = real
    before = read(b_save)
    r = sr.remap_profile(b_save, XUID, nb, b_dir)
    check(r["state"] == "new" and read(b_save) == before, "interrupted import, save unchanged: still no record")
    raises(lambda: sr.read_bundle(os.path.join(tmp, "my" + sr.BUNDLE_EXT + ".nope")), "a missing file")
    short = os.path.join(tmp, "short.dat")
    write(short, b"1234")
    raises(lambda: sr.read_bundle(short), "a file of another size", "bytes")


def test_import_openhod(tmp):
    """T-modloader-fork-import-save: import is OpenHoD-aware (OPENHOD_UUID_CONTENT §4.6)."""
    from hodlib import saveconvert as sc
    data_dir = os.path.join(tmp, "loader")
    root = os.path.join(tmp, "content")

    def save_at(folder):
        return os.path.join(root, XUID, sr.TITLE_ID, "00000001", folder, "savedata.dat")
    # PC A: a stock save with a mod glyph at 8, its numbers.json
    a_save = save_at("a")
    da = blank()
    da[sr.INVENTORY + GLYPH + 8] = 0x13
    write(a_save, da)
    na = sr.current_numbers({"glyph": {U(1): 8}}, {})
    sr.remap_profile(a_save, XUID, na, data_dir)
    stock_bundle = os.path.join(tmp, "stock" + sr.BUNDLE_EXT)
    sr.export_save(a_save, XUID, data_dir, stock_bundle)
    # this profile holds an OpenHoD save (the stock block plus an area)
    b_save = save_at("b")
    ohsave = bytes(blank()) + sc.build_area([(b"NEWR", 1, 0, b"\1\2")])
    write(b_save, ohsave)
    ident = os.path.join(tmp, "identity.txt")
    write(ident, b"# none\n")
    snap_b = sr.snapshot_path(data_dir, XUID, b_save)
    ext = sc.paths(sr.content_root_of(b_save, XUID), XUID)[0]
    os.makedirs(os.path.dirname(ext), exist_ok=True)
    write(ext, sc.chunks_bytes([(b"NEWR", 1, 0, b"other")]))
    i = sr.import_save(stock_bundle, b_save, XUID, data_dir, ident, True)
    check(not os.path.exists(ext) and any(".replaced-" in n for n in os.listdir(os.path.dirname(ext))),
          "what the replaced save had kept aside is not the imported one's")
    # a stock save with something kept aside: exported, replaced, and taken back from the backup, it is there again
    d_save = save_at("d")
    d_ext, mine = sc.paths(sr.content_root_of(d_save, XUID), XUID)[0], sc.chunks_bytes([(b"NEWR", 1, 0, b"mine")])
    write(d_save, bytes(blank()))
    os.makedirs(os.path.dirname(d_ext), exist_ok=True)
    write(d_ext, mine)
    own = os.path.join(tmp, "own" + sr.BUNDLE_EXT)
    sr.export_save(d_save, XUID, data_dir, own)
    j = sr.import_save(stock_bundle, d_save, XUID, data_dir, ident, True)
    check(not os.path.exists(d_ext) and read(j["backup"] + sr.CHUNKS_EXT) == mine, "another save in its place: kept beside the backup")
    k = sr.import_save(j["backup"], d_save, XUID, data_dir, ident, True)
    check(read(d_ext) == mine and any("came along" in t for t in k["notes"]), "taken back from the backup: with what was kept aside")
    os.remove(d_ext)
    sr.import_save(own, d_save, XUID, data_dir, ident, True)
    check(read(d_ext) == mine, "and from a .hodsave of it")
    # the same with mod items found since, taken back onto a profile whose save is OpenHoD's by then
    glyph = sr.INVENTORY + itemslots.KINDS["glyph"].base + 20
    late = bytearray(blank())
    late[glyph] = 0x51
    write(d_save, bytes(late))
    write(d_ext, sc.chunks_bytes([(sc.OHMT, 1, 1, sc.encode_ohmt({"numbers": sc.numbers_to_ohmt({"glyph": {U(1): 20}})})), (sc.OHIT, 1, 1, sc.encode_ohit_entry(U(1), 0x21, []))]))
    kept_at = os.path.getmtime(d_ext) - 5000
    os.utime(d_ext, (kept_at, kept_at))
    sr.write_snapshot(sr.snapshot_path(data_dir, XUID, d_save), {"glyph": {U(1): 20}}, sr.sha256(bytes(late)))
    copies = {}
    folder = os.path.join(tmp, "save_backups", "20261224-120000_start_ab12")   # (a start's backup of this state)
    for a, b in ((d_save, os.path.relpath(d_save, sr.content_root_of(d_save, XUID))), (d_ext, os.path.join("_mod_save_data", "_save_ext", XUID, "chunks.bin")),
                 (sr.snapshot_path(data_dir, XUID, d_save), os.path.join("_mod_save_data", "_profiles", XUID, "numbers.json"))):
        copies[b] = os.path.join(folder, b)
        os.makedirs(os.path.dirname(copies[b]), exist_ok=True)
        shutil.copy2(a, copies[b])
    whole, out = os.path.join(tmp, "whole.dat"), read(b_save)
    write(whole, out)
    n = sr.import_save(whole, d_save, XUID, data_dir, ident, True)
    check(n["openhod"] and not os.path.exists(d_ext), "an OpenHoD save in its place")
    for what, src in (("the import's backup", n["backup"]), ("a start's backup", copies[os.path.relpath(d_save, sr.content_root_of(d_save, XUID))])):
        write(d_save, out)
        m = sr.import_save(src, d_save, XUID, data_dir, ident, True)
        got = {t: d for t, _v, _f, d in sc.split_save(read(d_save))[1] or []}
        check(m["openhod"] and {e["uuid"]: e["byte"] for e in sc.decode_ohit(got[sc.OHIT])} == {U(1): 0x51}, "%s, onto an OpenHoD save: what was found since is there" % what)
    write(d_save, bytes(blank()))
    m = sr.import_save(n["backup"], d_save, XUID, data_dir, ident, True)
    check(not m["openhod"] and m["numbers"] and abs(os.path.getmtime(d_ext) - kept_at) < 3, "onto a stock one: with its record, and the time it was kept at")
    os.remove(n["backup"] + sr.NUMBERS_EXT)
    write(d_save, out)
    m = sr.import_save(n["backup"], d_save, XUID, data_dir, ident, True)
    check(not m["openhod"] and read(d_save) == bytes(late) and os.path.exists(d_ext), "without its record: left for the next start, nothing dropped")
    # characters: seats swapped in the last session, one on the bench, one off (its rows in its mod's folder)
    from hodlib import charsave, identity, saveparts
    mod, (a, b, c, d) = U(0xE1), (U(n) for n in (0xA1, 0xA2, 0xA3, 0xA4))

    def rows(seconds):
        return bytes(60) + struct.pack(">I", seconds) + bytes(charsave.ROW_SIZE - 64)
    e_save = save_at("e")
    e_root = sr.content_root_of(e_save, XUID)
    last = bytearray(blank())
    charsave.write_rows(last, 13, rows(2000))   # (b's: it sits there since the swap; the record says a)
    charsave.write_rows(last, 14, rows(4000))
    write(e_save, bytes(last))
    sr.write_snapshot(sr.snapshot_path(data_dir, XUID, e_save), {"character": {a: 13, d: 14}, "chapter": {U(0xB4): 40}}, "0" * 64)
    levels = sc.paths(e_root, XUID)[1]
    os.makedirs(os.path.dirname(levels), exist_ok=True)
    write(levels, json.dumps({"format": 1, "xuid": XUID, "chapters": {"40": {"normal": {"cleared": True, "high_score": 7000, "best_time": 3000}, "hard": {}}}}).encode())
    with open(charsave.characters_path(e_save, XUID), "w", encoding="utf-8") as f:
        json.dump({"format": 1, "save_sha256": sr.sha256(bytes(last)), "seats": {"13": {"character": b, "mod": mod}, "14": {"character": d, "mod": mod}},
                   "bench": {a: {"mod": mod, "rows": rows(1000).hex()}}}, f)
    p = charsave.rows_path(e_root, mod, XUID)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    charsave.write_file(p, {c: {"rows": rows(3000), "items": {}, "seat": 13, "name": "C", "written": "2026-12-01 10:00:00"}})
    whole_backup = os.path.join(tmp, "save_backups", "20261224-130000_start_cd34")
    shutil.copytree(os.path.join(e_root, XUID), os.path.join(whole_backup, XUID))
    shutil.copytree(os.path.join(e_root, "hodmods"), os.path.join(whole_backup, "_mod_save_data"))
    away = os.path.join(tmp, "away" + sr.BUNDLE_EXT)
    sr.export_save(e_save, XUID, data_dir, away)
    older = os.path.join(os.path.dirname(os.path.join(whole_backup, os.path.relpath(e_save, e_root))), "savedata.dat.bak-20261201-000000")
    write(older, bytes(blank()))
    n = sr.import_save(whole, e_save, XUID, data_dir, ident, True)
    for f in (p, charsave.characters_path(e_save, XUID)):   # (nothing of them is taken from the profile)
        os.remove(f)
    # (another level is at 40 on this PC, and has records there)
    write(ident, ("chapter 40 %s\nchapter 41 %s\n" % (U(0xB5), U(0xB4))).encode())
    others = json.dumps({"format": 1, "xuid": XUID, "chapters": {"40": {"normal": {"cleared": True, "high_score": 5, "best_time": 6}, "hard": {}}}}).encode()
    for what, src in (("the import's backup", n["backup"]), ("a start's backup", os.path.join(whole_backup, os.path.relpath(e_save, e_root))), ("a .hodsave", away)):
        for onto, now in (("an OpenHoD", out), ("a stock", bytes(blank()))):
            write(e_save, now)
            write(levels, others)
            m = sr.import_save(src, e_save, XUID, data_dir, ident, True)
            got = {t: x for t, _v, _f, x in sc.split_save(read(e_save))[1] or []}
            who = {x["char"]: struct.unpack_from(">I", x["rows"], 60)[0] for x in saveparts._dec_ohcr(got[saveparts.OHCR], 1)} if saveparts.OHCR in got else {}
            check(m["openhod"] and who == {a: 1000, b: 2000, c: 3000, d: 4000}, "%s onto %s save: every character has its own records (%s)" % (
                what, onto, sorted(who.values())))
            scores = {x["uuid"]: x["high_score"][0] for x in sc.decode_chuu(got[sc.CHUU])} if sc.CHUU in got else {}
            check(scores == {U(0xB4): 7000}, "  the records of levels 33 to 99 beside it come along under their own level's UUID, the replaced save's don't (%s)" % scores)
    rows_file, real_open = n["backup"] + sr.ROWS_EXT, charsave._readable

    def busy(path, tries=10):
        if path == rows_file:
            raise PermissionError(13, "held")
        return real_open(path, tries)
    write(e_save, out)
    charsave._readable = busy
    try:
        raises(lambda: sr.import_save(n["backup"], e_save, XUID, data_dir, ident, True), "the characters' file is held by another program: nothing is imported without it", "try again")
    finally:
        charsave._readable = real_open
    check(read(e_save) == out, "and the save is untouched")
    write(ident, b"# none\n")
    write(e_save, bytes(blank()))
    check(not sr.import_save(older, e_save, XUID, data_dir, ident, True)["numbers"], "an older save beside it in the backup doesn't get its record")
    real, held = os.replace, []

    def refused(x, y):
        if ".replaced-" in str(y):
            held.append(x)
            raise PermissionError(13, "held")
        return real(x, y)
    write(d_save, bytes(late))
    write(d_ext, mine)
    os.replace = refused
    try:
        raises(lambda: sr.import_save(whole, d_save, XUID, data_dir, ident, True), "what is kept aside can't be moved: the import fails", "held")
    finally:
        os.replace = real
    check(held and read(d_save) == bytes(late) and read(d_ext) == mine, "and the save is the one before")
    write(d_save, bytes(blank()))
    write(j["backup"] + sr.CHUNKS_EXT, b"damaged")
    k = sr.import_save(j["backup"], d_save, XUID, data_dir, ident, True)
    check(not os.path.exists(d_ext) and any("damaged" in t for t in k["notes"]), "a damaged one is left out, with a note")
    out = read(b_save)
    ch = {t: d for t, _v, _f, d in sc.split_save(out)[1]}
    check(i["openhod"] and out[:sr.SAVE_SIZE] == bytes(da) and sc.OHMT in ch and sc.OHIT in ch,
          "stock save onto an OpenHoD profile: converted (OHMT + OHIT from its numbers.json)")
    check(sc.decode_ohit(ch[sc.OHIT])[0]["uuid"] == U(1), "the glyph by UUID")
    check(not os.path.exists(snap_b) and not i["numbers"], "no numbers.json for the OpenHoD save")
    # an import cut off right after the save, both in the old format: what is beside it is the replaced save's
    d_snap = sr.snapshot_path(data_dir, XUID, d_save)
    write(d_save, bytes(late))
    write(d_ext, mine)
    before = sr.sha256(bytes(late))
    write(d_save, bytes(blank()))
    sr.write_snapshot(d_snap, {}, before, pending={"to": {"glyph": {U(1): 12}}, "save_sha256_before": before, "import": True, "beside": {d_ext: sr.sha256(mine)}})
    sr.settle_levels(d_snap, sc.paths(sr.content_root_of(d_save, XUID), XUID)[1], sr.sha256(bytes(blank())))
    check(not os.path.exists(d_ext) and sr.load_snapshot(d_snap)["pending"] is None and sr.load_snapshot(d_snap)["numbers"] == {"glyph": {U(1): 12}},
          "an import cut off after the save: the replaced save's kept chunks don't go into it")
    # the same through a conversion for OpenHoD: they aren't merged in memory either
    write(d_ext, sc.chunks_bytes([(b"NEWR", 1, 0, b"\7\7")]))
    sr.write_snapshot(d_snap, {}, before, pending={"to": {"glyph": {U(1): 12}}, "save_sha256_before": before, "import": True, "beside": {d_ext: sr.sha256(read(d_ext))}})
    stock = bytearray(blank())
    stock[sr.INVENTORY + sr._item_id("glyph", 12)] = 0x13
    write(d_save, bytes(stock))
    sc.to_openhod(d_save, sr.content_root_of(d_save, XUID), XUID, ident)
    tags = {t for t, _v, _f, _d in sc.split_save(read(d_save))[1]}
    check(sc.OHIT in tags and b"NEWR" not in tags and not os.path.exists(d_ext), "nor at the next start of OpenHoD, which converts it")
    # an import refused because its backup can't be made leaves no word of a change
    write(d_save, bytes(late))
    write(d_ext, mine)
    sr.write_snapshot(d_snap, {"glyph": {U(1): 12}}, before)
    real_backup = sr._backup

    def full(*_a):
        raise OSError("disk full")
    sr._backup = full
    try:
        raises(lambda: sr.import_save(whole, d_save, XUID, data_dir, ident, True), "an import whose backup can't be made is refused", "disk full")
    finally:
        sr._backup = real_backup
    check(sr.load_snapshot(d_snap)["pending"] is None and read(d_save) == bytes(late) and read(d_ext) == mine, "and nothing is changed or pending")
    os.remove(d_snap)
    kept, folder = sc.split_save(read(i["backup"])), os.path.dirname(i["backup"])
    check(kept[0] == ohsave[:sr.SAVE_SIZE] and (b"NEWR", 1, 0, b"\1\2") in kept[1] and any(
        read(os.path.join(folder, n)) == ohsave for n in os.listdir(folder) if "as-it-was" in n), "the OpenHoD save replaced is kept whole, and as it was")
    check(sr.remap_profile(b_save, XUID, na, data_dir)["state"] == "openhod", "the start leaves it to the game")
    # export of an OpenHoD save: whole, no numbers.json
    oh_bundle = os.path.join(tmp, "openhod" + sr.BUNDLE_EXT)
    e = sr.export_save(b_save, XUID, data_dir, oh_bundle)
    check(e["openhod"] and not e["numbers"], "an OpenHoD save exports whole, without numbers.json")
    data, nums = sr.read_bundle(oh_bundle)
    check(data == out and nums is None, "and reads back whole")
    # an OpenHoD save onto a stock profile of an OpenHoD copy: whole, no numbers.json (even with an old one there)
    c_save = save_at("c")
    write(c_save, bytes(blank()))
    sr.remap_profile(c_save, XUID, na, data_dir)
    i = sr.import_save(oh_bundle, c_save, XUID, data_dir, ident, True)
    check(i["openhod"] and read(c_save) == out and not os.path.exists(sr.snapshot_path(data_dir, XUID, c_save)),
          "OpenHoD save onto a stock profile: whole, the stock numbers.json not kept")
    # the same onto a copy that is not OpenHoD: converted to stock, numbers.json from its OHMT, the area kept aside
    write(c_save, bytes(blank()))
    i = sr.import_save(oh_bundle, c_save, XUID, data_dir, ident, False)
    snap = sr.load_snapshot(sr.snapshot_path(data_dir, XUID, c_save))
    check(not i["openhod"] and read(c_save) == bytes(da) and snap and snap["numbers"]["glyph"] == {U(1): 8},
          "OpenHoD save onto a stock copy: converted to stock, numbers.json from OHMT")
    check(os.path.isfile(os.path.join(root, "hodmods", "_save_ext", XUID, "chunks.bin")), "its area kept aside")
    # a damaged chapters.json of the profile: it goes aside with the replaced save, and stops nothing
    cj = os.path.join(root, "hodmods", "_chapters", XUID, "chapters.json")
    write(cj, b"{damaged")
    sr.import_save(oh_bundle, c_save, XUID, data_dir, ident, False)
    check(read(c_save) == bytes(da) and [n for n in os.listdir(os.path.dirname(cj)) if ".replaced-" in n] and
          (not os.path.exists(cj) or sc.read_chapters_json(cj) is not None), "a damaged chapters.json beside the replaced save is set aside")
    # a damaged characters' file of a mod: left alone and told; the imported characters are filed all the same
    root2 = os.path.join(tmp, "dam", "content")
    save2 = os.path.join(root2, os.path.relpath(c_save, root))
    write(save2, bytes(blank()))
    broken = charsave.rows_path(root2, mod, XUID)
    write(broken, b"{damaged")
    m = sr.import_save(away, save2, XUID, data_dir, None, False)
    there = charsave.load_file(charsave.rows_path(root2, None, XUID))
    check({a, c} <= set(there) and read(broken) == b"{damaged" and any("left as it is" in t for t in m["notes"]),
          "a damaged characters' file of a mod: the imported characters without a seat are kept, the file is named")
    # a bare stock save with no numbering onto an OpenHoD profile: nothing to convert, imported as it is
    write(b_save, ohsave)
    i = sr.import_save(a_save, b_save, XUID, data_dir, None, True)
    check(not i["openhod"] and read(b_save) == bytes(da), "bare stock save, nothing to add: imported as it is")
    # a damaged OpenHoD bundle is refused, nothing written
    bad = os.path.join(tmp, "bad.dat")
    write(bad, bytes(blank()) + b"OHSV" + bytes(20))
    before = read(b_save)
    raises(lambda: sr.import_save(bad, b_save, XUID, data_dir, ident, True), "a damaged extension area refused")
    check(read(b_save) == before, "nothing written")


def test_record_place(tmp):
    """The record sits next to the save (<root>/hodmods/_profiles/<XUID>/numbers.json, MOD_SAVE_DATA §6.1); a loader
    data copy moves there once; two installs' copies: the first moved wins, the other is set aside."""
    root = os.path.join(tmp, "content")
    save = os.path.join(root, XUID.lower(), "58410A7A", "00000001", "dchd_savedata", "savedata.dat")
    da, db = os.path.join(tmp, "loaderA"), os.path.join(tmp, "loaderB")
    check(sr.content_root_of(save, XUID) == root and sr.snapshot_path(da, XUID, save) ==
          os.path.join(root, "hodmods", "_profiles", XUID, "numbers.json"), "the record's place next to the save")
    check(sr.snapshot_path(da, XUID, os.path.join(tmp, "x", "savedata.dat")) ==
          sr.legacy_snapshot_path(da, XUID, os.path.join(tmp, "x", "savedata.dat")), "another shape: the old place")
    write(save, blank())
    la, lb = sr.legacy_snapshot_path(da, XUID, save), sr.legacy_snapshot_path(db, XUID, save)
    sr.write_snapshot(la, {"glyph": {U(1): 9}}, sr.sha256(blank()))
    sr.write_snapshot(lb, {"glyph": {U(1): 30}}, sr.sha256(blank()))
    new = sr.migrate_snapshot(da, XUID, save)
    check(sr.load_snapshot(new)["numbers"] == {"glyph": {U(1): 9}} and os.path.isfile(la + ".moved")
          and not os.path.exists(la), "install A's copy moved")
    sr.remap_profile(save, XUID, sr.current_numbers({"glyph": {U(1): 9}}, {}), db)
    check(sr.load_snapshot(new)["numbers"]["glyph"][U(1)] == 9 and os.path.isfile(lb + ".unused"),
          "install B reads the save's record; its own copy is set aside")


def test_real_save(tmp):
    """A real save (gamefiles.SAVE, a copy): an empty plan leaves it byte for byte; a glyph move
    touches only the bytes it should."""
    src = gamefiles.SAVE
    if not os.path.isfile(src):
        print("skip real save (not here)")
        return
    d = bytearray(read(src))
    check(len(d) == sr.SAVE_SIZE, "real save size")
    check(sr.apply(d, sr.Plan()) == d, "real save: an empty plan changes nothing")
    out = sr.apply(d, sr.plan({"glyph": {U(1): 20}}, {"glyph": {U(1): 21}}))
    diff = [i for i in range(len(d)) if d[i] != out[i]]
    allowed = {sr.INVENTORY + GLYPH + 20, sr.INVENTORY + GLYPH + 21} | set(
        range(sr.MASTERY + 200 * 5 + 80, sr.MASTERY + 200 * 5 + 88))
    check(set(diff) <= allowed, "real save: a glyph move touches only its bytes")


SOUL = itemslots.KINDS["soul"].base         # 0x673
CARDS = sorted(sr.FORMER_NUMBERS["soul"].items(), key=lambda kv: kv[1])   # (uuid, former index) Bat..Sword


def test_former_numbers(tmp):
    """The familiar cards of CVHDmods (souls 111-115 before the Mod Loader) move to the loader's numbers (Dana's report
    2026-12-03): old cards only, old + new copies added, idempotent, another item on a former index, a fresh save, the
    mod never numbered, the mod off with its numbers in the record, numbers equal to the former ones."""
    check(SOUL + 111 == 0x6E2 and [i for _u, i in CARDS] == [111, 112, 113, 114, 115], "the cards: items 0x6E2-0x6E6")
    data_dir = os.path.join(tmp, "loader_data")
    save = os.path.join(tmp, "user", XUID, "58410A7A", "00000001", "dchd_savedata", "savedata.dat")
    now = {u: 119 + n for n, (u, _i) in enumerate(CARDS)}
    nums = sr.current_numbers({"soul": now}, {})
    hook = [sr.former_numbers_hook()]
    check(set(nums["soul"].values()) >= {116, 117, 118}, "this start's numbers hold the CotM pins 116-118")
    # Old cards only, no record yet: Bat 2 copies equipped by Alucard (character 2, word 13), Sword 1, Ghost equipped
    # with no copies left.
    d = blank()
    d[sr.INVENTORY + SOUL + 111] = 0x23
    d[sr.INVENTORY + SOUL + 115] = 0x13
    equip(d, 2, 13, SOUL + 111)
    equip(d, 5, 13, SOUL + 112)
    write(save, d)
    r = sr.remap_profile(save, XUID, nums, data_dir, hooks=hook)
    out = read(save)
    check(r["state"] == "remapped" and r["backup"] and os.path.isfile(r["backup"]), "old cards: moved, backup kept")
    check(read(r["backup"]) == bytes(d), "the backup is the save before")
    check(out[sr.INVENTORY + SOUL + 119] == 0x23 and out[sr.INVENTORY + SOUL + 123] == 0x13, "Bat -> 119, Sword -> 123")
    check(all(out[sr.INVENTORY + SOUL + i] == 0 for i in range(111, 116)), "souls 111-115 emptied")
    check(equipped(out, 2, 13) == SOUL + 119 and equipped(out, 5, 13) == SOUL + 120, "equipped words follow (Ghost too)")
    check(sum(1 for n in r["notes"] if "before the Mod Loader" in n) == 3, "one note per card moved (%s)" % r["notes"])
    check(sr.load_snapshot(sr.snapshot_path(data_dir, XUID, save))["numbers"] == nums, "the record: this start's numbers")
    # Idempotent: the next start changes nothing.
    r = sr.remap_profile(save, XUID, nums, data_dir, hooks=hook)
    check(r["state"] == "same" and not r["notes"] and read(save) == out, "a second start: nothing")
    # Old + new copies: added, at most 9, flags of both.
    d = bytearray(out)
    d[sr.INVENTORY + SOUL + 111] = 0x51
    d[sr.INVENTORY + SOUL + 119] = 0x72
    d[sr.INVENTORY + SOUL + 112] = 0x21
    d[sr.INVENTORY + SOUL + 120] = 0x33
    write(save, d)
    r = sr.remap_profile(save, XUID, nums, data_dir, hooks=hook)
    out = read(save)
    check(out[sr.INVENTORY + SOUL + 119] == 0x93 and out[sr.INVENTORY + SOUL + 120] == 0x53, "copies added (5+7 -> 9, "
          "2+3 -> 5), flags of both")
    check(out[sr.INVENTORY + SOUL + 111] == 0 and out[sr.INVENTORY + SOUL + 112] == 0, "old ones emptied")
    # Another item has a former index now: that card stays, the others move.
    other = dict(now, **{U(9): 111})
    n2 = sr.current_numbers({"soul": other}, {})
    d = bytearray(out)
    d[sr.INVENTORY + SOUL + 111] = 0x13
    d[sr.INVENTORY + SOUL + 113] = 0x13
    write(save, d)
    r = sr.remap_profile(save, XUID, n2, data_dir, hooks=hook)
    out = read(save)
    check(out[sr.INVENTORY + SOUL + 111] == 0 and out[sr.INVENTORY + SOUL + 119] == 0x93, "a newcomer at 111: the "
          "remap clears its bytes, the hook moves nothing onto Bat")
    d = bytearray(out)
    d[sr.INVENTORY + SOUL + 111] = 0x13   # (that item's own copy, after a game session)
    write(save, d)
    r = sr.remap_profile(save, XUID, n2, data_dir, hooks=hook)
    out = read(save)
    check(r["state"] == "same" and out[sr.INVENTORY + SOUL + 111] == 0x13 and out[sr.INVENTORY + SOUL + 119] == 0x93,
          "soul 111 is another item's: left alone")
    check(out[sr.INVENTORY + SOUL + 113] == 0 and out[sr.INVENTORY + SOUL + 121] == 0x13, "Faerie still moved")
    # A fresh save: nothing.
    fresh = os.path.join(tmp, "user2", XUID, "58410A7A", "00000001", "dchd_savedata", "savedata.dat")
    write(fresh, blank())
    r = sr.remap_profile(fresh, XUID, nums, data_dir, hooks=hook)
    check(r["state"] == "new" and read(fresh) == bytes(blank()), "a fresh save: untouched")
    # The mod never numbered on this install: the old cards stay (they move once it is).
    never = os.path.join(tmp, "user3", XUID, "58410A7A", "00000001", "dchd_savedata", "savedata.dat")
    d = blank()
    d[sr.INVENTORY + SOUL + 111] = 0x13
    equip(d, 2, 13, SOUL + 111)
    write(never, d)
    n0 = sr.current_numbers({"glyph": {U(1): 8}}, {})
    r = sr.remap_profile(never, XUID, n0, data_dir, hooks=hook)
    check(r["state"] == "new" and read(never) == bytes(d), "mod never numbered: the save untouched")
    r = sr.remap_profile(never, XUID, nums, data_dir, hooks=hook)
    out = read(never)
    check(out[sr.INVENTORY + SOUL + 119] == 0x13 and equipped(out, 2, 13) == SOUL + 119, "numbered later: moved then")
    # The mod off with its numbers only in the record (merge keeps them): the cards still go to those numbers.
    d = bytearray(out)
    d[sr.INVENTORY + SOUL + 114] = 0x13
    write(never, d)
    r = sr.remap_profile(never, XUID, n0, data_dir, hooks=hook)
    out = read(never)
    check(out[sr.INVENTORY + SOUL + 114] == 0 and out[sr.INVENTORY + SOUL + 122] == 0x13, "mod off, numbers in the "
          "record: Demon -> 122")
    check(out[sr.INVENTORY + SOUL + 119] == 0x13, "mod off: the moved Bat stays at 119")
    # The loader gives the former numbers (an install from before the CotM pins): nothing moves.
    same = os.path.join(tmp, "user4", XUID, "58410A7A", "00000001", "dchd_savedata", "savedata.dat")
    d = blank()
    d[sr.INVENTORY + SOUL + 111] = 0x13
    write(same, d)
    r = sr.remap_profile(same, XUID, sr.current_numbers({"soul": dict(CARDS)}, {}), data_dir, hooks=hook)
    check(read(same) == bytes(d), "numbers = the former ones: untouched")
    # Only item kinds without mastery.
    try:
        sr.former_numbers_hook({"glyph": {U(1): 3}})
        check(False, "a mastery kind refused")
    except ValueError:
        check(True, "a mastery kind refused")
    src = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "modloader", "modloader.py"),
               encoding="utf-8").read()
    check("saveremap.former_numbers_hook(name=name)]" in src, "the Mod Loader's start runs the hook last")


def main():
    tmp = tempfile.mkdtemp(prefix="saveremap_")
    try:
        test_offsets()
        test_plan()
        test_merge()
        test_known_rows()
        test_numbers()
        test_items()
        test_worn_unknown()
        test_mastery_users()
        test_chapters_and_kills()
        test_start(os.path.join(tmp, "s"))
        test_parked(os.path.join(tmp, "s"))
        test_import(os.path.join(tmp, "i"))
        test_import_openhod(os.path.join(tmp, "o"))
        test_record_place(os.path.join(tmp, "p"))
        test_real_save(tmp)
        test_former_numbers(os.path.join(tmp, "f"))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("\n%d failed" % len(FAILS) if FAILS else "\nall passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
