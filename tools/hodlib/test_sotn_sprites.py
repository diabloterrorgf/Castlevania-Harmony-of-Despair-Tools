"""Selftest of the SotN sprite converters (hodlib/sotn_sprites.py) and the spell tracer (hodlib/sotn_trace.py).

  .venv/Scripts/python.exe -I tools/hodlib/test_sotn_sprites.py

Synthetic tests of the decode / pack / write logic always run. If the player's own
"Castlevania - Symphony of the Night (USA).chd" is in the repository root and the dev game's data folder exists
(recomps/gamefiles/assets/data, or HOD_GAME_DATA), the disc tests also build every Shield Rod and Familiars sprite
output and compare it with Dana's sha256s (when the game's input files are the TU2 ones Dana's were made from), rebuild
HoD's native club sprites from SotN, and read every output back with hodlib's readers. HOD_SOTN_TRACES (Dana's
traces.zip or its folder) additionally compares our traces with theirs, file for file. Nothing is written anywhere.
"""
import hashlib
import os
import struct
import sys

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from hodlib import opd as hopd  # noqa: E402
from hodlib import gamefiles  # noqa: E402
from hodlib import sotn_sprites as ss  # noqa: E402
from hodlib import sotn_trace as st  # noqa: E402

DISC = os.path.join(REPO, "Castlevania - Symphony of the Night (USA).chd")
GAME_DATA = os.environ.get("HOD_GAME_DATA") or gamefiles.DATA
FAILS = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def raises(fn, exc, what):
    try:
        fn()
    except exc as e:
        check(True, "%s (%s)" % (what, e))
        return
    check(False, what + " (no error)")


# ------------------------------------------------------------------------------------------------ synthetic opd

def make_opd(textures, frames, anims, palette="C_TEST.COL"):
    """A minimal sprite definition in the layout the game's files use (header 0x50, five sections)."""
    head = bytearray(0x50)
    head[0:9] = b"\x03\x74950508\x0f"
    struct.pack_into(">H", head, 0x18, 5)
    sec0 = bytes(196)
    sec1 = bytearray(232)
    sec1[0:5] = b"\x00\x08\x00\x08\x04"
    sec1[5] = len(palette)
    sec1[6:6 + len(palette)] = palette.encode()
    tex = bytearray(16)
    struct.pack_into(">H", tex, 0, len(textures))
    tex[2:4] = b"\x00\x26"
    tex += b"".join(ss.texture_entry(t) for t in textures)
    fr = bytearray(16)
    struct.pack_into(">H", fr, 0, len(frames))
    fr[2:5] = b"\x2d\x08\x16"
    fr += b"".join(frames)
    an = bytearray(16)
    struct.pack_into(">H", an, 0, len(anims))
    an[2:4] = b"\x27\x15"
    an += b"".join(anims)
    out = bytearray(head)
    table = []
    for s in (sec0, bytes(sec1), bytes(tex), bytes(fr), bytes(an)):
        table.append((len(out), len(s)))
        out += s
    struct.pack_into(">I", out, 0x20, len(out))
    for i, (o, n) in enumerate(table):
        struct.pack_into(">II", out, 0x24 + 8 * i, o, n)
    return bytes(out)


def frame_head(name="f", ox=32, oy=31):
    h = bytearray(45)
    h[0] = len(name)
    h[1:1 + len(name)] = name.encode()
    struct.pack_into(">hh", h, 33, ox, oy)
    return bytes(h)


def anim_head(name="a"):
    h = bytearray(39)
    h[0] = len(name)
    h[1:1 + len(name)] = name.encode()
    return bytes(h)


KEY_TAIL = bytes.fromhex("0000000001000000010000000000000000")[:17]


def test_hod_formats():
    # pages: HIGH nibble = left pixel; SotN data: LOW nibble = left pixel
    hdr = bytearray(0x230)
    page = ss.csr_bytes(hdr, 4, 2, [1, 2, 3, 4, 5, 6, 7, 8])
    check(page[0x230:] == bytes([0x12, 0x34, 0x56, 0x78]) and struct.unpack_from(">HH", page, 0x20) == (4, 2),
          "csr: high nibble is the left pixel, w/h written at 0x20")
    check(ss.csr_pixels(page) == (4, 2, [1, 2, 3, 4, 5, 6, 7, 8]), "csr: reads back")
    check(ss._nibbles_low_first(b"\x21\x43") == [1, 2, 3, 4], "SotN 4bpp: low nibble first")
    bad = bytearray(0x230)
    bad[0x24] = 1
    raises(lambda: ss.csr_bytes(bad, 2, 1, [0, 0]), ss.SotnSpriteError, "csr: 8-bit page headers refused")
    # palettes: B, G, R, pad; PS1 15-bit -> 5-bit channels
    col = bytearray(0x20 + 4096 * 4)
    col[0x1F] = 2
    col[0x20 + 4 * 17:0x24 + 4 * 17] = bytes([1, 2, 3, 9])
    h, e = ss.col_entries(bytes(col))
    check(e[17] == [1, 2, 3, 9] and ss.col_bytes(h, e) == bytes(col), "col: entries read and written back unchanged")
    check(ss._bgr15(0x7C00 | (5 << 5) | 3) == [31, 5, 3, 0] and ss._bgr15(0x8000) == [0, 0, 0, 0],
          "col: PS1 colour -> [b, g, r, 0], STP bit dropped")
    check(ss._bgr15(31, 63) == [0, 0, 63, 0], "col: scaled to a 6-bit file")
    e[3][0] = 40
    raises(lambda: ss.col_bytes(h, e), ss.SotnSpriteError, "col: channel above the file's depth refused")
    big = bytes(col) + b"tail"
    check(ss.col_bytes(*ss.col_entries(big)) == bytes(col), "col: written as exactly 4096 entries (as Dana's writer)")
    # page entries and records
    t = ss.texture_entry("T_SF080.CSR", flag=3)
    check(len(t) == 38 and t[0] == 11 and t[1:12] == b"T_SF080.CSR" and t[12:33] == bytes(21)
          and struct.unpack_from(">HHB", t, 33) == (128, 128, 3), "page entry: length, 32-byte name, w, h, flag")
    raises(lambda: ss.texture_entry("X" * 33), ss.SotnSpriteError, "page entry: names over 32 bytes refused")
    rec = ss.frame_record(frame_head(), [(1, -2, 3, 4)], [(5, 6, 1, 7, 8, 9, 10, 0x1F02)])
    check(len(rec) == 45 + 8 + 22 and struct.unpack_from(">HH", rec, 39) == (1, 1)
          and struct.unpack_from(">hhhh", rec, 45) == (1, -2, 3, 4)
          and struct.unpack_from(">hhHHHHHH", rec, 53) == (5, 6, 1, 7, 8, 9, 10, 0x1F02) and rec[69:] == bytes(6),
          "frame record: counts at +39, hitboxes, parts with a zero tail")
    a = ss.anim_record(anim_head(), [(2, 5, KEY_TAIL), (3, 6, KEY_TAIL)])
    check(len(a) == 39 + 42 and struct.unpack_from(">H", a, 33)[0] == 2 and ss.anim_steps(a) == [(2, 5, KEY_TAIL), (3, 6, KEY_TAIL)],
          "animation record: step count at +33, steps read back")


def test_opd_doc():
    frames = [ss.frame_record(frame_head("a"), [], [(0, 0, 0, 0, 0, 8, 8, 0x100)]),
              ss.frame_record(frame_head("b"), [(0, 0, 4, 4)], [])]
    anims = [ss.anim_record(anim_head(), [(0, 4, KEY_TAIL), (1, 4, KEY_TAIL)])]
    d = make_opd(["T_A.CSR", "T_B.CSR"], frames, anims, "C_X2BASE.COL")
    doc = ss.OpdDoc(d)
    check(doc.to_bytes() == d, "OpdDoc: unchanged file writes back byte for byte")
    check(doc.texture_names() == ["T_A.CSR", "T_B.CSR"] and doc.palette == "C_X2BASE.COL"
          and doc.frame_parts(0) == [(0, 0, 0, 0, 0, 8, 8, 0x100)], "OpdDoc: pages, palette, parts")
    check(hopd.records(d, "frame") == frames and hopd.records(d, "anim") == anims, "hodlib.opd reads the same records")
    doc.palette = "C_ARFM.COL"
    pb = doc.palette_block
    check(pb[5] == 10 and pb[6:16] == b"C_ARFM.COL" and pb[16:18] == b"\0\0", "palette rename: zeros over the old tail")
    raises(lambda: setattr(doc, "palette", "C_TOO_LONG_NAME.COL"), ss.SotnSpriteError, "palette rename: too long refused")
    doc.textures.append(ss.texture_entry("T_NEW.CSR"))
    doc.frames.append(ss.frame_record(frame_head("c"), [], [(1, 1, 2, 0, 0, 4, 4, 0)]))
    out = doc.to_bytes()
    back = ss.OpdDoc(out)
    check(len(back.frames) == 3 and back.texture_names()[-1] == "T_NEW.CSR" and back.to_bytes() == out
          and struct.unpack_from(">I", out, 0x20)[0] == len(out), "OpdDoc: appended page and frame, sizes and table updated")
    raises(lambda: ss.OpdDoc(b"\x00" * 0x60), ss.SotnSpriteError, "OpdDoc: not an opd refused")


# ------------------------------------------------------------------------------------------------ synthetic weapon

def make_weapon_slot():
    """A one-slot WEAPON0 with two used frames and an unused third, one WeaponAnimation (palette 3) and 7 pose lists."""
    V = ss.WEAPON_BASE
    slot = bytearray(ss.SLOT_SIZE)
    gfx = slot
    for y in range(128):                    # left half: pixel value = column % 16, right half: 5
        for x in range(0, 256, 2):
            lo, hi = (x % 16, (x + 1) % 16) if x < 128 else (5, 5)
            gfx[y * 128 + x // 2] = lo | (hi << 4)
    code = 0x4000

    def put(addr, fmt, *v):
        struct.pack_into(fmt, slot, code + addr - V, *v)
    put(V + 0x40, "<III", 0, V + 0x4C, V + 0x7A)    # sprite bank: entry 0 empty, frames 1 and 2 (3 below)
    # frame 1: two parts (flags, x, y, w, h, clut, tileset, left, top, right, bottom)
    put(V + 0x4C, "<h", 2)
    put(V + 0x4E, "<11h", 2, -10, -20, 16, 8, 1, 0, 136, 4, 152, 12)    # page 1 (left 136), flipped
    put(V + 0x64, "<11h", 0, 3, 4, 8, 8, 0, 0, 0, 0, 8, 8)
    put(V + 0x7A, "<h", 1)
    put(V + 0x7C, "<11h", 0, 0, 0, 4, 4, 2, 0, 16, 16, 20, 20)
    put(V + 0x100, "<4b", 0, 0, 0, 0)               # hitbox table, entry 1 used
    put(V + 0x104, "<4b", 5, -3, 4, 6)
    lists = [[1], [1 | (1 << 9), 2], [2], [1], [1], [2], [1]]
    at = 0x240
    for i, seq in enumerate(lists):
        put(V + 0x200 + 4 * i, "<I", V + at)
        for k, v in enumerate(seq):
            put(V + at + 2 * k, "<H", v)
        put(V + at + 2 * len(seq), "<H", 0xFFFF)
        at += 2 * len(seq) + 2
    put(V + 0x400, "<IIH", V + 0x200, V + 0x100, 3)
    return bytes(slot), {"animations": V + 0x400, "count": 1}


def test_weapon_convert():
    weapon0, spec = make_weapon_slot()
    slot = ss.WeaponSlot(weapon0, 0)
    check(len(slot.frames()) == 2 and slot.frames()[0][0][1] == -10, "weapon slot: sprite bank read up to its data")
    anims = slot.animations(spec["animations"], 1)
    check(anims[0][0] == 3 and len(anims[0][1]) == 7 and anims[0][1][1] == [(1, 1), (2, 0)],
          "weapon slot: palette offset, seven pose lists, (frame, hitbox) pairs")
    page0 = slot.page(0)
    check(page0[:16] == list(range(16)) and slot.page(1)[:4] == [5, 5, 5, 5] and len(page0) == 128 * 128,
          "weapon slot: 128x128 halves of the 256x128 sheet")
    tanims = [ss.anim_record(anim_head("a%d" % i), [(0, 3 + i, KEY_TAIL)] * n) for i, n in enumerate((1, 2, 1, 1, 1, 1))]
    template = ss.OpdDoc(make_opd(["T_X.CSR"], [ss.frame_record(frame_head("tpl"), [], [])], tanims, "C_ARSW03.COL"))
    sp, pages = ss.convert_weapon(slot, spec, template, ["T_R.CSR", "T_RB.CSR"])
    check(pages == [0, 1] and sp.texture_names() == ["T_R.CSR", "T_RB.CSR"], "convert: pages used, fresh page entries")
    p = sp.frame_parts(0)
    check(p[0] == (3 + 32, 4 + 31, 0, 0, 0, 8, 8, 3 << 8) and p[1] == (-10 + 32, -20 + 31, 1, 8, 4, 16, 8, (4 << 8) | 2),
          "convert: parts reversed, moved (32, 31), page split, palette offset, flip bit 0x02")
    rec = sp.frames[0]
    check(struct.unpack_from(">HH", rec, 39)[0] == 1 and struct.unpack_from(">hhhh", rec, 45) == (5 + 32 - 4, -3 + 31 - 6, 8, 12),
          "convert: hitbox (cx, cy, w, h) -> (cx + 32 - w, cy + 31 - h, 2w, 2h)")
    steps = [[s[0] for s in ss.anim_steps(a)] for a in sp.anims]
    check(steps == [[0, 1], [1], [0], [0], [1], [0]], "convert: pose lists 1-6 -> animations, SotN frame n -> n - 1")
    check([s[1] for s in ss.anim_steps(sp.anims[0])] == [4, 4], "convert: delays from the template animation of that length")
    check(len(sp.frames) == 2 and sp.to_bytes() == ss.OpdDoc(sp.to_bytes()).to_bytes(), "convert: writes and reads back")


# ------------------------------------------------------------------------------------------------ spell logic

def prim(u, v, clut=0x110, tpage=1, mode=0, xy=((0, 0), (8, 0), (0, 8), (8, 8))):
    raw = bytearray(52)
    struct.pack_into("<H", raw, 14, clut)
    struct.pack_into("<H", raw, 26, tpage)
    struct.pack_into("<H", raw, 50, mode)
    for k, at in enumerate((8, 20, 32, 44)):
        struct.pack_into("<hh", raw, at, *xy[k])
    for k, (uu, vv) in enumerate(zip(u, v)):
        raw[12 + 12 * k], raw[13 + 12 * k] = uu, vv
    return bytes(raw)


def test_spell_logic():
    check(ss.prim_patch(prim([10, 20, 10, 20], [5, 5, 9, 9], 0x113), 7) == (0, 10), "patch: cell 0, palette base + clut - 0x110")
    check(ss.prim_patch(prim([130, 140, 130, 140], [130, 130, 140, 140], 0x19F), 7) == (3, 230), "patch: clut 0x19F -> row 230")
    check(ss.prim_patch(prim([0, 1, 0, 1], [0, 0, 1, 1], 0x15F), 7) == (0, 231), "patch: clut 0x15F -> row 231")
    check(ss.prim_patch(prim([0, 1, 0, 1], [0, 0, 1, 1], 0x190), 7) == (3, 232), "patch: clut 0x190 -> the VRAM patch, row 232")
    check(ss.prim_patch(prim([0, 1, 0, 1], [0, 0, 1, 1], 0x110, tpage=0), 7) == (3, 231), "patch: untextured -> pixel (255, 255)")
    raises(lambda: ss.prim_patch(prim([120, 130, 120, 130], [0, 0, 4, 4]), 7), ss.SotnSpriteError, "patch: crossing a cell refused")
    trace = {"frames": [{"prims": [prim([0] * 4, [0] * 4).hex(), prim([0] * 4, [0] * 4, mode=8).hex(),
                                   prim([0] * 4, [0] * 4, xy=((1, 1), (1, 1), (2, 2), (2, 2))).hex()]}]}
    check(len(list(ss.drawn_prims(trace))) == 1, "drawn primitives: mode bit 8 and degenerate quads skipped")
    msgs = [[[1] * 140 for _ in range(8)], [[2] * 20 for _ in range(8)]]
    page = ss.notice_page(msgs)
    check(page[0] == 1 and page[127] == 1 and page[8 * 128] == 1 and page[8 * 128 + 11] == 1 and page[8 * 128 + 12] == 0
          and page[16 * 128] == 2 and page[16 * 128 + 20] == 0, "notice page: rows 16n, past 128 px at rows 16n + 8")
    f_game = bytearray(9 * 8192)
    f_game[8 * 8192 + 102 * 64 + 45] = 0x31          # font page pixel (90, 102) = 1, (91, 102) = 3
    m = ss.notice_messages(bytes(f_game))
    check(len(m) == 6 and m[0][0][:2] == [3, 3] and len(m[0][0]) == 2 * (29 + 4 + 9), "notices: font slices doubled in width")
    vram = [[0] * 1024 for _ in range(512)]
    vram[264][926] = 0x4321
    weapon0 = bytes(8 * ss.SLOT_SIZE)
    sheet = ss.spell_sheet(weapon0, 1, vram)
    check(sheet[128][240:244] == [1, 2, 3, 4] and sheet[128][244:248] == [0, 0, 0, 0] and sheet[129][240] == 0
          and sheet[255][255] == 1, "spell sheet: patch from VRAM words 926-927 of row 264, opaque corner pixel")
    vram[264][926], vram[264][927] = 0, 0x4321
    check(ss.spell_sheet(weapon0, 1, vram)[128][244:248] == [1, 2, 3, 4], "spell sheet: VRAM word -> 4 pixels, low nibble first")
    tr = ss.Traces.from_dicts({(23, 0): {"a": 1}}, {23: [("23_0_1_10", {"n": 2}), ("23_0_0", {"n": 0}),
                                                          ("23_0_10_10", {"n": 1})]})
    check([c["n"] for c in tr.children(23)] == [0, 1, 2] and tr.parent(23, 0) == {"a": 1},
          "traces: children in Dana's order (sorted file names)")
    raises(lambda: tr.parent(8, 0), ss.SotnSpriteError, "traces: a missing spell trace is an error")
    jobs = [j for s in st.SPELL_SLOTS for j in st.child_jobs(s)]
    check(len(jobs) == 158 and len({j[0] for j in jobs}) == 158, "tracer: 158 child routines, as Dana's set")


def test_familiar_logic():
    ft = bytearray(24576)
    ft[0] = 0x21                   # bank 0 (x, y) = (0, 0) -> 1, (1, 0) -> 2
    ft[64] = 0x03                  # bank 1 starts at byte 64 of each 128-byte row
    ft[16384 + 64] = 0x50          # bank 2: 64-byte rows from 0x4000; (1, 1) -> 5
    check(ss.texture_rect(bytes(ft), 0, 0, 0, 2, 1) == bytes([1, 2]) and ss.texture_rect(bytes(ft), 1, 0, 0, 1, 1) == b"\x03"
          and ss.texture_rect(bytes(ft), 2, 1, 1, 1, 1) == b"\x05", "servant banks: 0/1 side by side, 2 a 128 page")
    raises(lambda: ss.texture_rect(bytes(ft), 0, 120, 0, 9, 1), ss.SotnSpriteError, "servant banks: outside refused")
    piece = (10, 20, 5, 4, 3, bytes([0, 0, 0, 0, 0, 7, 8, 0, 0, 0, 9, 0]))
    check(ss.crop_tile(piece) == (11, 21, 5, 2, 2, bytes([7, 8, 0, 9])), "crop: trimmed to opaque pixels, moved")
    a = (0, 0, 1, 2, 2, bytes([1, 1, 1, 1]))
    b = (0, 0, 1, 3, 4, bytes([2] * 12))
    c = (0, 0, 1, 120, 2, bytes([3] * 240))
    pages, loc = ss.pack_tiles({"X": [[a, b], [a]], "Y": [[c]]})
    check(len(pages) == 1 and len(loc) == 3 and loc[3, 4, bytes([2] * 12)] == (0, 0, 0)
          and loc[120, 2, bytes([3] * 240)] == (0, 3, 0) and loc[2, 2, bytes([1] * 4)] == (0, 123, 0),
          "pack: tallest then widest first, one shelf while it fits, duplicates once")
    check(pages[0][0] == 2 and pages[0][3] == 3 and pages[0][123] == 1 and pages[0][2 * 128 + 3] == 0,
          "pack: pixels placed")
    d = (0, 0, 1, 10, 2, bytes([4] * 20))
    pages, loc = ss.pack_tiles({"X": [[b, c, d]]})
    check(loc[10, 2, bytes([4] * 20)] == (0, 0, 4), "pack: a piece that does not fit opens a shelf below")


# ------------------------------------------------------------------------------------------------ disc tests

def disc_tests():
    if not os.path.isfile(DISC) or not os.path.isdir(GAME_DATA):
        print("skip disc tests: %s or %s not found" % (os.path.basename(DISC), GAME_DATA))
        return
    from hodlib import dumps
    from hodlib.scratch import opdfile
    disc = dumps.Ps1Disc(DISC)
    try:
        read = ss.folder_reader(GAME_DATA)
        files = ss.check_disc(disc)
        check(len(files) == len(ss.DISC_SHA1), "disc: every file read is the USA release's")
        inputs = ss.check_inputs(read)
        as_dana = all(inputs.values())
        check(all(v is not None for v in inputs.values()), "game: every input file present")
        print("     game inputs %s Dana's" % ("are" if as_dana else "differ from"))

        clubs = ss.validate_clubs(disc, read)
        for name, r in clubs.items():
            check(not r["wrong"] and r["anims_match"] and r["page_match"],
                  "native club %s rebuilt from SotN: %d frames, geometry and animations match, page identical "
                  "(%d hitboxes retouched by HoD)" % (name, r["frames"], r["hitbox_retouches"]))
        check("P_ARSW04.OPD" in clubs and "P_ARSW03.OPD" in clubs, "native clubs: the Mace and Holy Rod were checked")

        out, maps = ss.build_all(disc, read)
        rows = ss.report(out)
        print(ss.format_report(rows))
        expected = set(ss.DANA_SHA256) | {"P_ARSW1B.OPD", "T_ARSW1B.CSR"}
        check(set(out) == expected, "outputs: exactly Dana's file set (+ the rod sprite and its page)")
        if as_dana:
            bad = [r["name"] for r in rows if r["match"] is False]
            check(not bad, "outputs: every hashed output byte for byte as Dana's (%d files)%s"
                  % (sum(r["match"] is True for r in rows), (" - differ: %s" % bad) if bad else ""))
        for name, data in sorted(out.items()):
            if name.upper().endswith(".OPD"):
                doc = opdfile.read(data)
                check(doc.write(check=False) == data and len(doc.frames) == len(ss.OpdDoc(data).frames),
                      "%s reads back with the enemy maker's opd reader" % name)
        rod = ss.OpdDoc(out["P_ARSW1B.OPD"])
        check(len(rod.frames) == 60 and len(rod.anims) == 6 and rod.texture_names() == ["T_ARSW1B.CSR"]
              and rod.palette == "C_ARSW03.COL", "rod sprite: 60 frames, 6 animations, one page, club palette")
        fm = maps["familiars"]
        if as_dana:                 # (frame numbers of the TU2 P_ARU_00: another game version gives others)
            check((fm["GhostFirstFrame"], fm["GhostOrbFrame"], fm["Frames"]) == (284, 304, [284, 385])
                  and fm["Pages"] == 4, "familiars: Ghost 284-303, orb 304, last frame 385, 4 pages (Dana's mod.json)")
            check(sum(1 for f in fm["FaeriePartFrame"] if f) == 385 - 335 + 1, "familiars: Faerie part frames 335-385")
        sm = maps["shield_spells"]
        check(len(sm) == 13 and all(len(v["notice_frames"]) == 6 for v in sm.values()),
              "shield spells: 13 shields, six notice frames each")

        parents, children = st.all_traces(disc)
        check(st.trace_set_sha256(parents, children) == st.TRACE_SET_SHA256,
              "tracer: the whole trace set is the one recorded for SotN USA (TRACE_SET_SHA256)")
        sh = {k: hashlib.sha256(v).hexdigest() for k, v in out.items()}
        out2, _ = ss.build_all(disc, read, ss.Traces.from_dicts(parents, children))
        check({k: hashlib.sha256(v).hexdigest() for k, v in out2.items()} == sh,
              "outputs: a second build, with the traces passed in, is identical")

        dana_traces = os.environ.get("HOD_SOTN_TRACES")
        if dana_traces:
            theirs = ss.Traces.open(dana_traces)
            diff = [k for k in parents if parents[k] != theirs.parent(*k)]
            for slot, items in children.items():
                mine = [d for _s, d in sorted(items)]
                if mine != theirs.children(slot):
                    diff.append(slot)
            check(not diff, "tracer: every trace equals Dana's (%s)" % (diff or "184 files"))
        else:
            print("skip trace comparison: HOD_SOTN_TRACES not set")
    finally:
        disc.close()


class _StubDisc:
    def __init__(self, files):
        self.files = files

    def read_file(self, name):
        return self.files[name]


def raises_with(fn, exc, text, what):
    try:
        fn()
    except exc as e:
        check(text in str(e), "%s (%s)" % (what, e))
        return
    check(False, what + " (no error)")


def test_converted_inputs():
    """Files a mod's installer already converted in place are refused, by name (item: use the game's own file)."""
    fr = [ss.frame_record(frame_head("a"), [], [(0, 0, 0, 0, 0, 8, 8, 0x100)])]
    an = [ss.anim_record(anim_head(), [(0, 4, KEY_TAIL)])]
    files = {"opd/player/aru/P_ARU_00.OPD": make_opd(["T_ARU_00.CSR", "T_ARFM01.CSR"], fr, an, "C_X2BASE.COL")}
    empty = _StubDisc({})
    raises_with(lambda: ss.familiars(empty, files.__getitem__), ss.SotnSpriteError,
                "P_ARU_00.OPD " + ss.CONVERTED, "familiars: a P_ARU_00 listing T_ARFM pages is refused")
    files["opd/player/aru/P_ARU_00.OPD"] = make_opd(["T_ARU_00.CSR"], fr, an, "C_ARFM.COL")
    raises_with(lambda: ss.familiars(empty, files.__getitem__), ss.SotnSpriteError,
                "P_ARU_00.OPD " + ss.CONVERTED, "familiars: a P_ARU_00 naming C_ARFM.COL is refused")
    rel = "opd/weapon/ar/P_ARSH00.OPD"
    done = ss.OpdDoc(make_opd(["T_ARSH00.CSR", "T_SF080.CSR"], fr, an, "C_ARSH00.COL"))
    raises_with(lambda: ss.refuse_converted(done, rel, ("T_SF",)), ss.SotnSpriteError, rel + " " + ss.CONVERTED,
                "shield spells: a P_ARSH listing T_SF pages is refused")
    ss.refuse_converted(ss.OpdDoc(make_opd(["T_ARSH00.CSR"], fr, an, "C_ARSH00.COL")), rel, ("T_SF",))
    check(True, "shield spells: the game's own P_ARSH passes")


def _zip_bytes(names):
    import io
    import json
    import zipfile
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for n, d in names.items():
            z.writestr(n, d if isinstance(d, str) else json.dumps(d))
    buf.seek(0)
    return buf


def test_traces_passed_in():
    code = "c0de"
    stems = [j[0] for j in st.child_jobs(10)]
    parents = {(10, f): {"slot": 10, "facing": f, "code_sha256": code, "frames": []} for f in (0, 1)}

    def kids(names, sha=code):
        return {10: [(s, {"code_sha256": sha, "frames": []}) for s in names]}
    p, k = ss.Traces.from_dicts(parents, kids(stems)).checked(10, code)
    check(len(p) == 2 and len(k) == len(stems) == 4, "traces: a whole slot set passes (2 spell, 4 child traces)")
    raises(lambda: ss.Traces.from_dicts(parents, kids(stems[:-1])).checked(10, code), ss.SotnSpriteError,
           "traces: a missing child trace is refused")
    raises(lambda: ss.Traces.from_dicts(parents, kids(stems + ["10_0_7"])).checked(10, code), ss.SotnSpriteError,
           "traces: a child trace this tool doesn't make is refused")
    raises(lambda: ss.Traces.from_dicts(parents, kids(stems, "other")).checked(10, code), ss.SotnSpriteError,
           "traces: child traces of other code are refused")
    raises(lambda: ss.Traces.from_dicts(parents, kids(stems)).checked(10, "other"), ss.SotnSpriteError,
           "traces: spell traces of other code are refused")
    z = {"a/sotn_spell_traces/10_0.json": parents[10, 0], "a/sotn_spell_traces/10_1.json": parents[10, 1]}
    z.update({"a/sotn_child_traces/%s.json" % s: {"code_sha256": code} for s in stems})
    tr = ss.Traces.open(_zip_bytes(z))
    check(len(tr.checked(10, code)[1]) == 4, "traces: a zip is read whole (usable after it is closed)")
    z["b/sotn_spell_traces/10_0.json"] = parents[10, 0]
    raises(lambda: ss.Traces.open(_zip_bytes(z)), ss.SotnSpriteError, "traces: one name in two folders is refused")
    del z["b/sotn_spell_traces/10_0.json"]
    swapped = dict(parents)
    swapped[10, 0] = dict(parents[10, 1])
    raises(lambda: ss.Traces.from_dicts(swapped, kids(stems)).checked(10, code), ss.SotnSpriteError,
           "traces: a spell trace holding the other facing's trace is refused")
    wrong = {10: [(s, {"code_sha256": code, "frames": [], "slot": 11}) for s in stems]}
    raises(lambda: ss.Traces.from_dicts(parents, wrong).checked(10, code), ss.SotnSpriteError,
           "traces: a child trace of another slot is refused")
    check(ss._plain_name("C_ARSH00.COL", ".COL", "C_") and not ss._plain_name("../x.COL", ".COL", "C_")
          and not ss._plain_name("T_SFNOTICE.CSR", ".COL", "C_") and not ss._plain_name("NUL.COL", ".COL", "C_")
          and not ss._plain_name("C:x.COL", ".COL", "C_") and ss._plain_name("T_ARSH00.CSR", ".CSR"),
          "names from the game's sprites: plain C_*.COL palettes and .CSR pages only")
    z["a/sotn_child_traces/10_0_0.json"] = "{damaged"
    raises(lambda: ss.Traces.open(_zip_bytes(z)).checked(10, code), ss.SotnSpriteError,
           "traces: a damaged trace file is a SotnSpriteError")


def test_damaged_inputs():
    """Other-version or damaged HoD files and discs give SotnSpriteError (TraceError from the tracer), never raw errors."""
    raises(lambda: ss.OpdDoc(b"\x03t" + bytes(8)), ss.SotnSpriteError, "OpdDoc: a cut-short file")
    fr = ss.frame_record(frame_head("a"), [], [(0, 0, 0, 0, 0, 8, 8, 0x100)])
    bad = bytearray(make_opd(["T_A.CSR"], [fr], []))
    at = bad.find(fr) + 41                                   # part count 1 -> 9 (the record is too short for it)
    struct.pack_into(">H", bad, at, 9)
    raises(lambda: ss.OpdDoc(bytes(bad)), ss.SotnSpriteError, "OpdDoc: a frame with more parts than it holds")
    good = make_opd(["T_A.CSR"], [fr], [])
    raises_with(lambda: ss.read_opd({"x/P.OPD": good[:-3]}.__getitem__, "x/P.OPD"), ss.SotnSpriteError, "x/P.OPD",
                "read_opd: errors name the file")
    hdr = bytearray(0x20)
    hdr[0x1F] = 7
    raises(lambda: ss.col_bytes(bytes(hdr), []), ss.SotnSpriteError, "col: an unknown colour depth")
    tables = {"player/weaponset.dat": b"WEPN" + bytes(4) + struct.pack(">I", 3) + bytes(4),
              "text/textres_en.txrc": b"junk"}
    raises(lambda: ss.shield_items(tables.__getitem__), ss.SotnSpriteError, "shield table: rows past the file")
    tables["player/weaponset.dat"] = b"WEPN" + bytes(12)
    raises(lambda: ss.shield_items(tables.__getitem__), ss.SotnSpriteError, "shield table: a damaged text file")
    raises(lambda: ss.check_disc({}, ["DRA.BIN"]), ss.SotnSpriteError, "disc: get() giving None")
    raises(lambda: st.all_traces({}), st.TraceError, "tracer: get() giving None")
    weapon0, spec = make_weapon_slot()
    noanims = ss.OpdDoc(make_opd(["T_X.CSR"], [ss.frame_record(frame_head("tpl"), [], [])], []))
    raises(lambda: ss.convert_weapon(ss.WeaponSlot(weapon0, 0), spec, noanims, ["T_R.CSR", "T_RB.CSR"]),
           ss.SotnSpriteError, "convert: a template without animations")
    files = {"opd/player/aru/P_ARU_00.OPD": make_opd(["T_ARU_00.CSR"], [], [], "C_X2BASE.COL")}
    raises(lambda: ss.familiars(_StubDisc({}), files.__getitem__), ss.SotnSpriteError, "familiars: a body without frames")


def test_other_disc():
    """A disc with SotN USA's file names but other contents (a patched or other-version disc) is refused by name
    before any of its code is traced."""
    stub = _StubDisc({n: b"patched" for n in ("SLUS_000.67", "DRA.BIN", "BIN/WEAPON0.BIN", "BIN/F_GAME.BIN")})
    raises(lambda: ss.shield_spells(stub, lambda rel: b""), ss.SotnSpriteError,
           "shield_spells refuses another disc's files before tracing")
    raises(lambda: st.all_traces(stub), st.TraceError, "all_traces refuses code that isn't SotN USA's")


def main():
    test_other_disc()
    test_converted_inputs()
    test_traces_passed_in()
    test_damaged_inputs()
    test_hod_formats()
    test_opd_doc()
    test_weapon_convert()
    test_spell_logic()
    test_familiar_logic()
    disc_tests()
    print("%d failed" % len(FAILS) if FAILS else "all passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
