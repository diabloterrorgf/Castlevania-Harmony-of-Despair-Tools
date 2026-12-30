"""Offline test of the character save move (hodlib/charsave.py, docs/research/CHARACTER_SLOTS_DESIGN.md §5; piece S6)
on synthetic saves: the 290 bytes per id, the holders (record and migration), the rows files, rows A/F remapped by
their stored item map, and whole starts through saveremap.remap_profile (Nathan off and on again byte for byte, two
characters swapping seat 13, a seat change, 0x32C8, damaged files, failed and interrupted writes, an unknown owner;
seat 12 pooled after 0.7.1: the compiled Nathan's rows kept, the host Nathan moving seat, four characters, a fresh
install).

  .venv/Scripts/python.exe -I tools/hodlib/test_charsave.py
"""
import contextlib
import os
import shutil
import struct
import sys
import tempfile
import uuid

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import charsave as cs, charseats, identity, itemslots, saveremap as sr  # noqa: E402

FAILS = []
XUID = "B13EBABEBABEBABE"
GLYPH = itemslots.KINDS["glyph"].base
NATHAN = charseats.NATHAN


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
    return str(uuid.UUID(int=0x20000000000040008000000000000000 + n))


MX, MY = U(100), U(101)          # two character mods
X, Y, Z = U(1), U(2), U(3)       # characters: X and Z are MX's, Y is MY's
G1, G2 = U(50), U(51)            # mod glyphs
OWNERS = {X: MX, Z: MX, Y: MY}


def blank():
    d = bytearray(sr.SAVE_SIZE)
    for i in range(64):
        struct.pack_into(">i", d, sr.HIGH_SCORE + 4 * i, -1)
        struct.pack_into(">i", d, sr.BEST_TIME + 4 * i, 600000)
    d[sr.LAST_CHAPTER] = 1
    return d


def fill(d, cid, seed):
    """Distinct non-zero rows for id cid (row A left empty: no item ids)."""
    rows = bytearray((seed + i) % 251 + 1 for i in range(cs.ROW_SIZE))
    rows[0:60] = bytes(60)
    cs.write_rows(d, cid, bytes(rows))
    return bytes(rows)


def u32(d, off):
    return struct.unpack_from(">I", d, off)[0]


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(bytes(data))


def read(path):
    with open(path, "rb") as f:
        return f.read()


# ------------------------------------------------------------------ pieces
def test_layout():
    check(cs.ROW_SIZE == 290, "290 bytes per id")
    seen = set()
    for cid in range(1, 17):
        for o, n in cs.spans(cid):
            r = set(range(o, o + n))
            check(not (r & seen) and o + n <= sr.SAVE_SIZE, "id %d field 0x%04X: no overlap, in the save" % (cid, o)) \
                if cid in (1, 12, 15, 16) else None
            seen |= r
    check(cs.spans(12)[0] == (0x0028 + 60 * 11, 60) and cs.spans(12)[5] == (0x2628 + 11, 1)
          and cs.spans(12)[6] == (0x2638 + 200 * 11, 200) and cs.spans(12)[8] == (0x32C9 + 11, 1), "id 12's offsets")
    check(cs.SELECTED not in seen, "0x32C8 is not in any id's rows")
    d = blank()
    rows = fill(d, 13, 7)
    check(cs.read_rows(d, 13) == rows and cs.read_rows(d, 12) == bytes(290), "write/read rows")
    try:
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        import make_hodmods
        check(make_hodmods.BUILTIN_UUIDS["nathan"][""] == cs.NATHAN_MOD, "Nathan's mod uuid matches make_hodmods")
    except Exception as e:  # noqa: BLE001
        print("skip make_hodmods check (%s)" % e)


def test_holders():
    d = blank()
    check(cs.holders(None, d) == {}, "migration: seat 12 empty -> nobody")
    fill(d, 12, 3)
    fill(d, 13, 4)
    check(cs.holders({"glyph": {}}, d) == {12: NATHAN},
          "a record from before S6: seat 12 non-zero -> the compiled Nathan, 13-15 nobody")
    check(cs.holders(None, d) == {}, "no record at all: nobody known on 12 either (pooled after 0.7.1)")
    check(cs.holders({"character": {X: 14}}, d) == {14: X}, "a record's character kind is the truth")
    check(cs.holders({"character": {}}, d) == {}, "an empty character kind: nobody (not migration)")


def test_file():
    e = {X: {"rows": bytes(range(256)) + bytes(34), "items": {"glyph": {G1: 20}}, "seat": 13, "name": "X"}}
    raw = cs.encode_file({u: dict(v, rows=v["rows"].hex()) for u, v in e.items()})
    back = cs.decode_file(raw)
    check(back[X]["rows"] == e[X]["rows"] and back[X]["items"] == {"glyph": {G1: 20}}, "rows file round trip")
    bad = bytearray(raw)
    bad[-3] ^= 1
    raises(lambda: cs.decode_file(bytes(bad)), "a changed byte is caught", "check")
    raises(lambda: cs.decode_file(b"NOTROWS!" + raw[8:]), "wrong magic", "not a character rows file")
    raises(lambda: cs.decode_file(raw[:10]), "too short", "too short")
    short = cs.encode_file({X: {"rows": "00" * 10}})
    raises(lambda: cs.decode_file(short), "rows of the wrong size", "entries")


def test_remap_rows():
    d = blank()
    struct.pack_into(">I", d, cs.spans(13)[0][0], GLYPH + 20)        # G1 equipped
    struct.pack_into(">I", d, cs.spans(13)[0][0] + 4, GLYPH + 22)    # G2 equipped
    struct.pack_into(">I", d, cs.spans(13)[0][0] + 8, 0x33)          # an official weapon
    struct.pack_into(">I", d, cs.spans(13)[6][0] + 4 * 20, 777)      # G1's mastery
    struct.pack_into(">I", d, cs.spans(13)[6][0] + 4 * 22, 555)      # G2's mastery
    struct.pack_into(">I", d, cs.spans(13)[6][0] + 4 * 3, 99)        # an official glyph's mastery
    d[cs.spans(13)[8][0]] = 4                                         # colour
    rows = cs.read_rows(d, 13)
    out, notes = cs.remap_rows(rows, {"glyph": {G1: 20, G2: 22}}, {"glyph": {G1: 21}}, 14)
    t = bytearray(sr.SAVE_SIZE)
    cs.write_rows(t, 14, out)
    a, f = cs.spans(14)[0][0], cs.spans(14)[6][0]
    check(u32(t, a) == GLYPH + 21 and u32(t, f + 84) == 777 and u32(t, f + 80) == 0, "a moved glyph and its mastery")
    check(u32(t, a + 4) == 0 and u32(t, f + 88) == 0, "a gone glyph: empty slot, mastery 0")
    check(u32(t, a + 8) == 0x33 and u32(t, f + 12) == 99 and t[cs.spans(14)[8][0]] == 4,
          "official items, their mastery and the other rows kept")
    same, _ = cs.remap_rows(rows, {"glyph": {G1: 20, G2: 22}}, {"glyph": {G1: 20, G2: 22}}, 13)
    check(same == rows, "same numbers: unchanged")
    who = "a7d99a26-f2e1-4c2b-b4da-0ab2b0cb0676"
    other = "c3c3c3c3-0000-4000-8000-000000000001"
    for char, first in ((who, 149), (other, 340)):   # (a host character's own weapons: in no older numbering)
        mine = {identity.host_item(char, k): first + k for k in range(2)}
        hands = struct.pack(">II", 0x33 + first, 0x33 + first + 1) + bytes(cs.ROW_SIZE - 8)
        kept, _ = cs.remap_rows(hands, {"weapon": {}}, {"weapon": mine}, 13, char)
        check(kept == hands, "a host character's own weapons stay in its hands (%d)" % first)
        gone, _ = cs.remap_rows(hands, {"weapon": {}}, {"weapon": {G1: first, G2: first + 1}}, 13, char)
        check(gone[:8] == bytes(8), "another item's number in the hands is emptied")
    none, notes = cs.remap_rows(rows, None, {"glyph": {G1: 21}}, 13)
    check(none[0:60] == bytes(60) and none[88:288] == bytes(200) and none[60:88] == rows[60:88]
          and none[288:] == rows[288:] and notes, "no item map: rows A and F zeros, the rest kept, a note")


# ------------------------------------------------------------------ whole starts
class World:
    def __init__(self, tmp):
        self.root = os.path.join(tmp, "content")
        self.data_dir = os.path.join(tmp, "loader")
        self.save = os.path.join(self.root, XUID, "58410A7A", "00000001", "dchd_savedata", "savedata.dat")
        self.locks = 0

    def lock(self):
        self.locks += 1
        return contextlib.nullcontext()

    def start(self, seats, items=None, owners=OWNERS):
        nums = sr.current_numbers(items or {}, {})
        hook = cs.mover(self.root, seats, owners.get, lock=self.lock, now=lambda: "now")
        return sr.remap_profile(self.save, XUID, nums, self.data_dir, hooks=[hook])

    def snap(self):
        return sr.load_snapshot(sr.snapshot_path(self.data_dir, XUID, self.save))

    def rows_file(self, mod):
        return cs.rows_path(self.root, mod, XUID)


def test_nathan(tmp):
    w = World(tmp)
    d = blank()
    nathan = fill(d, 12, 11)
    d[cs.SELECTED] = 12
    write(w.save, d)
    sr.write_snapshot(sr.snapshot_path(w.data_dir, XUID, w.save), {"glyph": {}}, sr.sha256(d))
    r = w.start({})   # (a C2 record from before S6; Nathan off)
    s = read(w.save)
    check(cs.read_rows(s, 12) == bytes(290) and s[cs.SELECTED] == 1, "Nathan off, first S6 start: seat 12 emptied, "
                                                                        "selected id -> Soma")
    f = cs.load_file(w.rows_file(cs.NATHAN_MOD))
    check(f.get(NATHAN, {}).get("rows") == nathan, "his rows are in his mod's save folder")
    check(w.snap()["numbers"].get("character") == {} and r["backup"], "record: nobody on 12; a backup kept")
    r = w.start({})
    check(r["state"] == "same", "off again: nothing moves")
    r = w.start({NATHAN: 12})
    s = read(w.save)
    check(cs.read_rows(s, 12) == nathan, "Nathan on again: his progress back byte for byte")
    check(w.snap()["numbers"]["character"] == {NATHAN: 12}, "record: Nathan on 12")
    check(read(w.save) == s and w.start({NATHAN: 12})["state"] == "same", "on again: nothing moves")
    # A save with a C2 record from before S6 (no character kind) and Nathan on: migration finds him, nothing moves.
    w2 = World(os.path.join(tmp, "b"))
    write(w2.save, d)
    sr.write_snapshot(sr.snapshot_path(w2.data_dir, XUID, w2.save), {"glyph": {}}, sr.sha256(d))
    r = w2.start({NATHAN: 12})
    check(read(w2.save) == bytes(d) and w2.snap()["numbers"]["character"] == {NATHAN: 12},
          "pre-S6 record, Nathan on: unchanged, the record gains the character kind")
    check(w2.locks == 0, "no move: the store lock is not taken")


def test_swap(tmp):
    """G5's shape offline: off -> on -> off with two characters swapping seat 13."""
    w = World(tmp)
    d = blank()
    write(w.save, d)
    w.start({X: 13}, {"glyph": {G1: 20}})   # (new record: X takes 13 from nobody: zeros)
    s = bytearray(read(w.save))
    x_rows = fill(s, 13, 21)    # (X plays)
    struct.pack_into(">I", s, cs.spans(13)[0][0], GLYPH + 20)
    x_rows = cs.read_rows(s, 13)
    s[cs.SELECTED] = 13
    write(w.save, s)
    w.start({Y: 13}, {"glyph": {G1: 20}})
    s = bytearray(read(w.save))
    check(cs.read_rows(s, 13) == bytes(290) and s[cs.SELECTED] == 1, "Y on 13: new (zeros); selected -> Soma")
    check(cs.load_file(w.rows_file(MX))[X]["rows"] == x_rows
          and cs.load_file(w.rows_file(MX))[X]["items"]["glyph"] == {G1: 20}, "X's rows kept with its item map")
    y_rows = fill(s, 13, 33)    # (Y plays)
    write(w.save, s)
    w.start({X: 13}, {"glyph": {G1: 20}})
    s = read(w.save)
    check(cs.read_rows(s, 13) == x_rows, "X back on 13: its progress back")
    check(cs.load_file(w.rows_file(MY))[Y]["rows"] == y_rows, "Y's rows kept in its own mod's folder")
    w.start({}, {"glyph": {G1: 20}})
    s = read(w.save)
    check(all(cs.read_rows(s, c) == bytes(290) for c in cs.SEATS), "all off: a stock start has none of their rows")
    w.start({Y: 13, X: 14}, {"glyph": {G1: 26}})   # (both on; X on another seat; its glyph moved meanwhile)
    s = read(w.save)
    a = cs.spans(14)[0][0]
    check(cs.read_rows(s, 13) == y_rows and u32(s, a) == GLYPH + 26 and cs.read_rows(s, 14)[60:88] == x_rows[60:88]
          and cs.read_rows(s, 14)[88 + 104:88 + 108] == x_rows[88 + 80:88 + 84],
          "both back: Y on 13, X on 14 with its glyph's new number")
    w.start({X: 13, Y: 14}, {"glyph": {G1: 26}})   # (a seat change between two on characters, both ways at once)
    s = read(w.save)
    check(cs.read_rows(s, 14) == y_rows and u32(s, cs.spans(13)[0][0]) == GLYPH + 26, "swap of two seated characters")


def test_two_in_one_file(tmp):
    w = World(tmp)
    d = blank()
    write(w.save, d)
    w.start({X: 13, Z: 14})
    s = bytearray(read(w.save))
    xr, zr = fill(s, 13, 1), fill(s, 14, 2)
    write(w.save, s)
    w.start({X: 13})
    w.start({})
    f = cs.load_file(w.rows_file(MX))
    check(f[X]["rows"] == xr and f[Z]["rows"] == zr, "one mod, two characters: both entries in its file")


def test_failures(tmp):
    w = World(tmp)
    d = blank()
    write(w.save, d)
    w.start({X: 13})
    s = bytearray(read(w.save))
    xr = fill(s, 13, 5)
    write(w.save, s)
    # A damaged rows file refuses the start; nothing changes.
    write(w.rows_file(MY), b"HODCROWS garbage")
    before, snap = read(w.save), w.snap()
    raises(lambda: w.start({Y: 13}), "a damaged rows file refuses the start", "character_rows.bin")
    check(read(w.save) == before and w.snap()["numbers"] == snap["numbers"], "save and record unchanged")
    check(not os.path.exists(w.rows_file(MX)), "nothing written before the check")
    os.remove(w.rows_file(MY))
    # The lock can't be had: refused.

    def busy():
        raise OSError("lock held")
    hook = cs.mover(w.root, {Y: 13}, OWNERS.get, lock=busy)
    raises(lambda: sr.remap_profile(w.save, XUID, sr.current_numbers({}, {}), w.data_dir, hooks=[hook]),
           "the store lock held: refused", "lock held")
    check(read(w.save) == before, "unchanged")
    # The save write fails after the rows were written: the record still says X, so the next start moves again.
    real = sr._write_atomic

    def failing(path, data):
        if path == w.save:
            raise OSError("disk full")
        return real(path, data)
    sr._write_atomic = failing
    try:
        raises(lambda: w.start({Y: 13}), "a failed save write refuses the start", "disk full")
    finally:
        sr._write_atomic = real
    check(read(w.save) == before and cs.read_rows(read(w.save), 13) == xr, "the save still has X's rows")
    w.start({Y: 13})
    check(cs.load_file(w.rows_file(MX))[X]["rows"] == xr and cs.read_rows(read(w.save), 13) == bytes(290),
          "the next start does the move")
    # Cut off after the save's replace, before the record: the pending record holds the move's result.
    s = bytearray(read(w.save))
    yr = fill(s, 13, 9)
    write(w.save, s)
    snap_path = sr.snapshot_path(w.data_dir, XUID, w.save)
    calls = []

    def cut(path, data):
        if path == snap_path:
            calls.append(path)
            if len(calls) == 2:
                raise OSError("power cut")
        return real(path, data)
    sr._write_atomic = cut
    try:
        raises(lambda: w.start({X: 13}), "cut off before the record", "power cut")
    finally:
        sr._write_atomic = real
    check(cs.read_rows(read(w.save), 13) == xr, "the save has X's rows")
    r = w.start({X: 13})
    check(r["state"] == "same" and cs.read_rows(read(w.save), 13) == xr
          and cs.load_file(w.rows_file(MY))[Y]["rows"] == yr, "the next start sees X as the holder: nothing moves")


def test_unknown_owner(tmp):
    w = World(tmp)
    write(w.save, blank())
    w.start({X: 13})
    s = bytearray(read(w.save))
    xr = fill(s, 13, 8)
    write(w.save, s)
    w.start({}, owners={})   # (X's mod not known: the fallback folder)
    fb = cs.rows_path(w.root, None, XUID)
    check(cs.load_file(fb)[X]["rows"] == xr, "an unknown owner: rows in hodmods\\_characters")
    w.start({X: 13})
    check(cs.read_rows(read(w.save), 13) == xr, "found again in the fallback once its mod is known")
    w.start({})
    check(X not in cs.load_file(fb) and cs.load_file(w.rows_file(MX))[X]["rows"] == xr,
          "the next move-out goes to its mod's folder; the fallback entry goes")


def test_lost_record(tmp):
    """A record lost after S6 (damaged numbers.json, another loader data folder): live rows on 13-15 have no known
    holder, so they are parked as unclaimed, never overwritten or filed under a character."""
    w = World(tmp)
    write(w.save, blank())
    w.start({X: 13})
    s = bytearray(read(w.save))
    xr = fill(s, 13, 17)
    write(w.save, s)
    snap_path = sr.snapshot_path(w.data_dir, XUID, w.save)
    write(snap_path, b"{damaged")
    w.start({Y: 13})
    fb = cs.load_file(cs.rows_path(w.root, None, XUID))
    parked = [e for e in fb.values() if e["rows"] == xr]
    check(parked and parked[0]["seat"] == 13, "live rows with no record: parked as unclaimed")
    check(X not in cs.load_file(w.rows_file(MX)) and Y not in cs.load_file(w.rows_file(MY)),
          "not filed under any character")
    check(w.snap()["numbers"]["character"] == {Y: 13}, "the record is whole again")


HN = charseats.NATHAN and "a7d99a26-f2e1-4c2b-b4da-0ab2b0cb0676"   # (the host Nathan, nathan.hodmod's character)
OWNERS_N = dict(OWNERS, **{HN: cs.NATHAN_MOD})


def test_pin_dropped(tmp):
    """Seat 12 pooled (after 0.7.1): a save that had the compiled Nathan on 12 keeps his rows when another character takes
    12; the host Nathan's rows follow him when he moves seat; four characters at once; a fresh install."""
    w = World(tmp)
    d = blank()
    nathan = fill(d, 12, 41)
    d[cs.SELECTED] = 12
    write(w.save, d)
    sr.write_snapshot(sr.snapshot_path(w.data_dir, XUID, w.save), {"glyph": {}}, sr.sha256(d))   # (pre-S6 record)
    w.start({NATHAN: 12}, owners=OWNERS_N)   # (a 0.7.1 start: the compiled Nathan pinned on 12, recorded)
    check(w.snap()["numbers"]["character"] == {NATHAN: 12}, "0.7.1: the record holds the compiled Nathan on 12")
    w.start({NATHAN: 12, HN: 13}, owners=OWNERS_N)   # (both on: the host Nathan on 13 plays)
    s = bytearray(read(w.save))
    hn = fill(s, 13, 42)
    write(w.save, s)
    w.start({X: 12, HN: 13, Y: 14, Z: 15}, owners=OWNERS_N)   # (after 0.7.1: four new characters, X takes 12)
    s = read(w.save)
    f = cs.load_file(w.rows_file(cs.NATHAN_MOD))
    check(f.get(NATHAN, {}).get("rows") == nathan and f[NATHAN]["seat"] == 12,
          "the compiled Nathan's rows kept under his uuid in his mod's folder")
    check(cs.read_rows(s, 12) == bytes(290) and s[cs.SELECTED] == 1, "X on 12 starts fresh (not Nathan's rows); "
          "selected id 12 -> Soma")
    check(cs.read_rows(s, 13) == hn and all(cs.read_rows(s, c) == bytes(290) for c in (14, 15)),
          "the host Nathan keeps 13 and his rows; Y and Z new")
    check(w.snap()["numbers"]["character"] == {X: 12, HN: 13, Y: 14, Z: 15}, "the record: four characters")
    s = bytearray(s)
    xr = fill(s, 12, 43)
    write(w.save, s)
    w.start({X: 12, Y: 13, Z: 14, HN: 15}, owners=OWNERS_N)   # (the host Nathan moves 13 -> 15)
    s = read(w.save)
    check(cs.read_rows(s, 15) == hn and cs.read_rows(s, 12) == xr, "the host Nathan's rows follow him to 15; X stays")
    check(cs.load_file(w.rows_file(cs.NATHAN_MOD))[NATHAN]["rows"] == nathan, "the compiled Nathan's entry untouched")
    w.start({NATHAN: 12, X: 13}, owners=OWNERS_N)   # (his old build back on 12, should one ever be: his rows back)
    s = read(w.save)
    check(cs.read_rows(s, 12) == nathan and cs.read_rows(s, 13) == xr, "the compiled Nathan's rows come back to him only")
    # a fresh install: a new save, no record, four characters: nothing to move, no rows files
    w2 = World(os.path.join(tmp, "fresh"))
    write(w2.save, blank())
    r = w2.start({X: 12, Y: 13, Z: 14, HN: 15}, owners=OWNERS_N)
    check(read(w2.save) == bytes(blank()) and w2.snap()["numbers"]["character"] == {X: 12, Y: 13, Z: 14, HN: 15}
          and not any(cs.ROWS_FILE in fs for _d, _s, fs in os.walk(w2.root)),
          "fresh install: the save unchanged, the record names the four, no rows files (%s)" % r.get("state"))
    # no record at all with live rows on 12 (an old save, or a record lost later): parked, not filed under anyone
    w3 = World(os.path.join(tmp, "lost"))
    d3 = blank()
    r12 = fill(d3, 12, 44)
    write(w3.save, d3)
    w3.start({Y: 12}, owners=OWNERS_N)
    fb = cs.load_file(cs.rows_path(w3.root, None, XUID))
    check([e["seat"] for e in fb.values() if e["rows"] == r12] == [12] and cs.read_rows(read(w3.save), 12) == bytes(290),
          "no record: seat 12's live rows parked as unclaimed, Y starts fresh")
    check(NATHAN not in cs.load_file(w3.rows_file(cs.NATHAN_MOD)) and Y not in cs.load_file(w3.rows_file(MY)),
          "not filed under the compiled Nathan or Y")


def test_bad_seats():
    raises(lambda: cs.mover("r", {X: 16}), "seat 16 refused", "damaged")
    raises(lambda: cs.mover("r", {X: 13, Y: 13}), "two characters on one seat refused", "damaged")


def main():
    tmp = tempfile.mkdtemp(prefix="charsave_")
    try:
        test_layout()
        test_holders()
        test_file()
        test_remap_rows()
        test_bad_seats()
        test_nathan(os.path.join(tmp, "n"))
        test_swap(os.path.join(tmp, "s"))
        test_two_in_one_file(os.path.join(tmp, "t"))
        test_failures(os.path.join(tmp, "f"))
        test_unknown_owner(os.path.join(tmp, "u"))
        test_lost_record(os.path.join(tmp, "l"))
        test_pin_dropped(os.path.join(tmp, "p"))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("\n%d failed" % len(FAILS) if FAILS else "\nall passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
