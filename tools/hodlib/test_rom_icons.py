"""rom-icon's Circle of the Moon (AAME) and Rusty PC-98 (PC98-RUSTY) readers, item-icon-art's eight drawings, and one
mod's icon recipes chained on one sheet (hodmod.CHAINING_KINDS). Synthetic ROM and disk files; then, when they are
here, the real CotM USA ROM and Rusty disk image against Dana's method (her scripts' Pillow steps, redone here).

  python tools/hodlib/test_rom_icons.py
"""
import glob
import hashlib
import io
import os
import struct
import sys
import zipfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.dirname(HERE))
from hodlib import cotm_gfx as cg, hodmod, item_icons as ii, pc98, resrecipes  # noqa: E402
from hodlib import gamefiles  # noqa: E402

FAILS = []
SUB = "gimmick/icon/icon00_sub.dds"


def check(ok, what):
    print(("ok    " if ok else "FAIL  ") + what)
    if not ok:
        FAILS.append(what)


def raises(fn, exc, text, what):
    try:
        fn()
    except exc as e:
        check(text in str(e), "%s (%s)" % (what, e))
        return
    check(False, what + " (nothing raised)")


def sheet(taken=()):
    """A 256x128 A1R5G5B5 sheet: cells 0-36 drawn (the game's), the rest empty; `taken` cells drawn too."""
    h = bytearray(128)
    h[:4] = b"DDS "
    struct.pack_into("<II", h, 12, 128, 256)
    struct.pack_into("<I", h, 88, 16)
    struct.pack_into("<4I", h, 92, 0x7C00, 0x3E0, 0x1F, 0x8000)
    out = bytearray(h) + bytearray(256 * 128 * 2)
    for c in list(range(37)) + list(taken):
        x0, y0 = c % 16 * 16, c // 16 * 16
        struct.pack_into(">H", out, 128 + ((y0 + 5) * 256 + x0 + 5) * 2, 0xFFFF)
    return bytes(out)


# ------------------------------------------------------------------------------------------------ CotM (synthetic)
PARTS, TILES, PAL, BASE = 0x454140, 0x4548A4, 0x453EC0, 768


def fake_rom():
    """8 MB with game code AAME: one frame of two 8x16 halves (tile 851, the right one mirrored), tiles at TILES
    loaded at VRAM tile BASE, palette at PAL (colour 1 red, 2 blue)."""
    r = bytearray(cg.ROM_SIZE)
    r[0xAC:0xB0] = b"AAME"
    struct.pack_into("<hhHH", r, PARTS, -8, -15, 0x1000 | 851, 0x8000)          # (8x16, palette bank 1)
    struct.pack_into("<hhHH", r, PARTS + 8, 0, -15, 0x1000 | 851, 0x8011)       # (mirrored, ends the frame)
    struct.pack_into("<hhHH", r, PARTS + 16, 0, 0, 0, 0x8001)                   # (the next frame: not read)
    t = TILES + (851 - BASE) * 32
    for row in range(8):
        r[t + row * 4] = 0x21     # (top tile: pixel 0 colour 1, pixel 1 colour 2)
        r[t + 32 + row * 4 + 3] = 0x10   # (bottom tile: pixel 7 colour 1)
    struct.pack_into("<3H", r, PAL, 0, 0x001F, 0x7C00)
    return bytes(r)


CARD = {"cell": 80, "parts": "0x454140", "tiles": "0x4548A4", "tiles_size": 0x1BC0, "tile_base": 768,
        "palette": "0x453EC0"}


class RomFiles:
    def __init__(self, rom):
        self.rom = rom

    def read_file(self, key):
        assert key == "@0x0:%d" % cg.ROM_SIZE, key
        return self.rom


def cotm_tests():
    rom = fake_rom()
    keep = cg.COTM_SHA1
    cg.COTM_SHA1 = hashlib.sha1(rom).hexdigest()   # (check_rom pins the real ROM's SHA-1: this one is synthetic)
    try:
        s = sheet()
        p = resrecipes.parse("rom-icon", {"rom": "AAME", "sheet": "sub", "icons": [CARD]})
        check(p["icons"][0] == {"cell": 80, "parts": PARTS, "tiles": TILES, "tiles_size": 0x1BC0, "tile_base": 768,
                                "palette": PAL, "lz77": False}, "AAME icon: offsets as hex strings, defaults filled")
        check(resrecipes.rom_of("rom-icon", p) == {"kind": "gba-rom", "game_code": "AAME", "inputs": ("@0x0:8388608",),
                                                   "fallback": False, "capability": "cotm-convert",
                                                   "game_codes": ("AAME", "AAMP")},
              "AAME: the whole ROM (as rom-sprite's), cotm-convert")
        out = resrecipes.run("rom-icon", p, RomFiles(rom), lambda rel: s if rel == SUB else None)["icon00_sub.dds"]
        px = ii.cell_pixels(out, 80)
        red, blue = 0x8000 | 31 << 10, 0x8000 | 31
        check(px[0 * 16 + 0] == red and px[0 * 16 + 1] == blue and px[15 * 16 + 7] == red and px[15 * 16 + 8] == red and
              px[0 * 16 + 15] == red and px[0 * 16 + 14] == blue and px[8 * 16 + 7] == red and px[8 * 16 + 8] == red,
              "AAME: both halves drawn 16x16 (the right one mirrored), the palette's colours, bottom tiles below")
        check(sum(1 for v in px if v & 0x8000) == 2 * (8 * 2 + 8), "AAME: only the frame's pixels are opaque")
        check(ii.cell_pixels(out, 22) == ii.cell_pixels(s, 22), "AAME: the game's cells keep their pixels")
        lone = resrecipes.parse("rom-icon", {"rom": "AAME", "sheet": "sub", "icons": [dict(CARD, parts=PARTS + 8)]})
        one = resrecipes.run("rom-icon", lone, RomFiles(rom), lambda rel: s if rel == SUB else None)["icon00_sub.dds"]
        px1 = ii.cell_pixels(one, 80)
        check(px1[0 * 16 + 4 + 7] == red and px1[0 * 16 + 4 + 6] == blue and not px1[0 * 16 + 3] & 0x8000 and
              not px1[0 * 16 + 12] & 0x8000, "AAME: an 8x16 frame is centred in the cell (4 px each side)")
        after = bytearray(rom)
        struct.pack_into("<H", after, PARTS + 16 + 6, 0xC000)   # (shape 3 right after the frame: not a part, not read)
        cg.COTM_SHA1 = hashlib.sha1(bytes(after)).hexdigest()
        check(resrecipes.run("rom-icon", p, RomFiles(bytes(after)), lambda rel: s)["icon00_sub.dds"] == out,
              "AAME: the records after the frame's end are not read (a shape-3 word there is fine)")
        bad = bytearray(rom)
        struct.pack_into("<H", bad, PARTS + 8 + 6, 0x8010)   # (no part ends the frame for 16 parts: all 0 after)
        for k in range(2, 16):
            struct.pack_into("<hhHH", bad, PARTS + 8 * k, 0, 0, 0x1000 | 851, 0x8000)
        cg.COTM_SHA1 = hashlib.sha1(bytes(bad)).hexdigest()
        raises(lambda: resrecipes.run("rom-icon", p, RomFiles(bytes(bad)), lambda rel: s), resrecipes.RecipeError,
               "no part ends a frame", "AAME: a frame that never ends is refused")
        big = bytearray(rom)
        struct.pack_into("<hhHH", big, PARTS + 8, 16, -15, 0x1000 | 851, 0x8011)   # (24 px wide)
        cg.COTM_SHA1 = hashlib.sha1(bytes(big)).hexdigest()
        raises(lambda: resrecipes.run("rom-icon", p, RomFiles(bytes(big)), lambda rel: s), resrecipes.RecipeError,
               "at most 16x16", "AAME: a frame over 16x16 is refused")
        cg.COTM_SHA1 = keep
        raises(lambda: resrecipes.run("rom-icon", p, RomFiles(rom), lambda rel: s), resrecipes.RecipeError, "SHA-1",
               "AAME: a ROM that is not the USA release is refused")
    finally:
        cg.COTM_SHA1 = keep

    def bad(icon, part, what):
        raises(lambda: resrecipes.parse("rom-icon", {"rom": "AAME", "sheet": "sub", "icons": [icon]}),
               resrecipes.RecipeError, part, what)
    bad({k: v for k, v in CARD.items() if k != "palette"}, "{cell, parts", "AAME: palette missing")
    bad(dict(CARD, relic=18), "{cell, parts", "AAME: a SotN key")
    bad(dict(CARD, parts="0x800000"), "an offset in the ROM", "AAME: an offset past the ROM")
    bad(dict(CARD, parts="454140"), "an offset in the ROM", "AAME: a hex offset without 0x")
    bad(dict(CARD, tiles_size=16), "tiles_size", "AAME: tiles_size under one tile")
    bad(dict(CARD, tile_base=1024), "tile_base", "AAME: tile_base past VRAM")
    bad(dict(CARD, lz77=1), "lz77", "AAME: lz77 not a boolean")
    raises(lambda: resrecipes.parse("rom-icon", {"rom": "SLUS_00067", "sheet": "sub", "icons": [CARD]}),
           resrecipes.RecipeError, "{cell, relic}", "SotN: CotM keys refused")


# ------------------------------------------------------------------------------------------------ PC-98 (synthetic)
def tbl_dat(frames):
    """A .TBL/.DAT pair of frames [(w, h, pixels: rows of a colour or None)] (pc98.Sheet's layout, unpacked)."""
    t = bytearray(8 + 12 * len(frames))
    struct.pack_into("<H", t, 0, len(frames))
    dat = bytearray()
    for k, (w, h, px) in enumerate(frames):
        at = len(dat)
        struct.pack_into("<6H", t, 8 + 12 * k, at // 16, at % 16, w, h, 0, 0)
        bw = w // 8
        planes = [bytearray(bw * h) for _ in range(5)]
        for y in range(h):
            for x in range(w):
                v = px[y * w + x]
                if v is None:
                    continue
                bit = 0x80 >> (x % 8)
                planes[0][y * bw + x // 8] |= bit
                for b in range(4):
                    if v >> b & 1:
                        planes[1 + b][y * bw + x // 8] |= bit
        for pl in planes:
            dat += pl
    return bytes(t), bytes(dat)


def pc98_tests():
    w, h = 32, 16   # (a pickup crest: column x drawn in colour 1 + x % 15, row 0 colour 15, x < 2 clear)
    px = [None if x < 2 else 15 if y == 0 else 1 + x % 15 for y in range(h) for x in range(w)]
    tbl, dat = tbl_dat([(8, 1, [1] * 8), (w, h, px)])
    rgb = bytes(c for i in range(16) for c in (i, 15 - i, i // 2))
    files = {"PAGE2.TBL": tbl, "PAGE2.DAT": dat, "BG1.RGB": rgb}

    class Disk:
        def read_file(self, path):
            return files[path]
    icon = {"cell": 48, "tbl": "PAGE2.TBL", "rgb": "BG1.RGB", "frame": 1, "crop": [6, 26], "size": [16, 15]}
    p = resrecipes.parse("rom-icon", {"rom": "PC98-RUSTY", "sheet": "sub", "icons": [icon, dict(icon, cell=49, frame=0,
                                                                                               crop=[0, 8], size=[8, 1])]})
    check(p["icons"][0]["dat"] == "PAGE2.DAT" and resrecipes.rom_of("rom-icon", p) == {
        "kind": "pc98-hdi", "game_code": "PC98-RUSTY", "inputs": ("PAGE2.TBL", "PAGE2.DAT", "BG1.RGB"),
        "fallback": False, "capability": "pc98-convert"}, "PC98-RUSTY: dat from tbl, the files read once each")
    s = sheet()
    out = resrecipes.run("rom-icon", p, Disk(), lambda rel: s if rel == SUB else None)["icon00_sub.dds"]
    c48 = ii.cell_pixels(out, 48)
    taps = ii._taps(20, 16)
    col = lambda v: 0x8000 | (pc98.rgb5(rgb[3 * v]) << 10) | (pc98.rgb5(rgb[3 * v + 1]) << 5) | pc98.rgb5(rgb[3 * v + 2])
    want_row1 = [col(1 + (6 + taps[x]) % 15) for x in range(16)]
    check(c48[0:16] == [col(15)] * 16 and c48[16:32] == want_row1 and not any(v & 0x8000 for v in c48[15 * 16:]),
          "PC98: columns 6-25 kept, 20 to 16 wide and 16 to 15 tall (nearest), the .RGB's colours, top-aligned")
    check(taps == [0, 1, 3, 4, 5, 6, 8, 9, 10, 11, 13, 14, 15, 16, 18, 19] and ii._taps(16, 15)[7] == 7,
          "nearest: Pillow's columns for 20 to 16, and row 7 (not 8) at 16 to 15, as Image.NEAREST")
    c49 = ii.cell_pixels(out, 49)
    check(c49[7 * 16 + 4:7 * 16 + 12] == [col(1)] * 8 and sum(1 for v in c49 if v & 0x8000) == 8,
          "PC98: an 8x1 frame centred in its cell")
    raw = resrecipes.parse("rom-icon", {"rom": "PC98-RUSTY", "sheet": "sub",
                                        "icons": [{"cell": 50, "tbl": "PAGE2.TBL", "rgb": "BG1.RGB", "frame": 1}]})
    raises(lambda: resrecipes.run("rom-icon", raw, Disk(), lambda rel: s), resrecipes.RecipeError, "at most 16x16",
           "PC98: a 32x16 frame without crop or size is refused")
    far = resrecipes.parse("rom-icon", {"rom": "PC98-RUSTY", "sheet": "sub",
                                        "icons": [dict(icon, crop=[6, 40])]})
    raises(lambda: resrecipes.run("rom-icon", far, Disk(), lambda rel: s), resrecipes.RecipeError, "outside",
           "PC98: a crop past the frame is refused")
    nof = resrecipes.parse("rom-icon", {"rom": "PC98-RUSTY", "sheet": "sub", "icons": [dict(icon, frame=7)]})
    raises(lambda: resrecipes.run("rom-icon", nof, Disk(), lambda rel: s), resrecipes.RecipeError, "no frame 7",
           "PC98: a frame the sheet doesn't have is refused")

    def bad(ic, part, what):
        raises(lambda: resrecipes.parse("rom-icon", {"rom": "PC98-RUSTY", "sheet": "sub", "icons": [ic]}),
               resrecipes.RecipeError, part, what)
    bad(dict(icon, tbl="PAGE2.DAT"), ".TBL", "PC98: tbl not a .TBL")
    bad(dict(icon, rgb="../BG1.RGB"), "a file on the disk", "PC98: a path out of the disk")
    bad(dict(icon, crop=[26, 6]), "x0 < x1", "PC98: crop backwards")
    bad(dict(icon, size=[17, 15]), "1 to 16", "PC98: size over a cell")
    bad(dict(icon, size=[16]), "[w, h]", "PC98: size not a pair")
    bad(dict(icon, frame=-1), "frame 0 to", "PC98: a negative frame")
    bad(dict(icon, palette=1), "{cell, tbl", "PC98: an unknown key")


# ------------------------------------------------------------------------------------------------ item-icon-art x8
def png(colour):
    from PIL import Image
    im = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
    im.putpixel((3, 3), colour + (255,))
    b = io.BytesIO()
    im.save(b, "PNG")
    return b.getvalue()


def eight_params(n, first=100):
    names = resrecipes.ITEM_DRAWINGS[:n]
    p = {"files": {d: "files/i/%d.png" % k for k, d in enumerate(names)}, "sheet": "sub"}
    p.update({c: first + k for k, c in enumerate(resrecipes.ITEM_CELLS[:n])})
    return p


def drawings_tests():
    p8 = eight_params(8)
    check(resrecipes.parse("item-icon-art", p8) == p8 and len(resrecipes.carried("item-icon-art", p8)) == 8 and
          resrecipes.ITEM_DRAWINGS[-1] == "item_icon8.png" and resrecipes.ITEM_CELLS[-1] == "cell8",
          "item-icon-art: eight drawings item_icon.png ... item_icon8.png with cell ... cell8, all carried")
    one = eight_params(1)
    check(resrecipes.parse("item-icon-art", one) == {"files": {"item_icon.png": "files/i/0.png"}, "sheet": "sub",
                                                     "cell": 100}, "item-icon-art: one drawing as before")
    nine = dict(p8, files=dict(p8["files"], **{"item_icon9.png": "files/i/9.png"}), cell9=120)
    gap = {k: v for k, v in eight_params(3).items() if k != "cell2"}
    gap["files"] = {k: v for k, v in gap["files"].items() if k != "item_icon2.png"}
    for what, bad in (("nine drawings", nine), ("a drawing missing in the order (1 and 3)", gap),
                      ("two cells the same", dict(p8, cell8=100)), ("cell5 without its drawing", dict(one, cell5=3)),
                      ("a drawing without its cell", {k: v for k, v in p8.items() if k != "cell6"}),
                      ("no files", {"sheet": "sub", "cell": 1}), ("files not an object", dict(one, files=["x"]))):
        raises(lambda: resrecipes.parse("item-icon-art", bad), resrecipes.RecipeError, "item-icon-art",
               "item-icon-art refused: " + what)
    s = sheet()
    pngs = {d: png((k * 30, 255 - k * 30, 128)) for k, d in enumerate(resrecipes.ITEM_DRAWINGS)}
    out = resrecipes.run("item-icon-art", p8, None, lambda rel: s if rel == SUB else None, pngs)["icon00_sub.dds"]
    check(all(ii.cell_pixels(out, 100 + k) == ii.icon_pixels(ii.png_icon(pngs[d]))
              for k, d in enumerate(resrecipes.ITEM_DRAWINGS)) and ii.cell_pixels(out, 22) == ii.cell_pixels(s, 22),
          "item-icon-art: each of the eight drawings in its own cell, the game's cells kept")
    raises(lambda: resrecipes.run("item-icon-art", p8, None, lambda rel: s, dict(list(pngs.items())[:7])),
           resrecipes.RecipeError, "the mod's own files", "item-icon-art: a drawing the params name, not given")


# ------------------------------------------------------------------------------------------------ one mod, one sheet,
def chain_tests(tmp):                                                                 # several icon recipes
    game = os.path.join(tmp, "game")
    os.makedirs(os.path.join(game, "data", "gimmick", "icon"))
    s = sheet()
    with open(os.path.join(game, "data", "gimmick", "icon", "icon00_sub.dds"), "wb") as f:
        f.write(s)
    t = "data/gimmick/icon/icon00_sub.dds"
    a, b = png((255, 0, 0)), png((0, 0, 255))
    files = {"files/a.png": a, "files/b.png": b}
    pa = {"files": {"item_icon.png": "files/a.png"}, "sheet": "sub", "cell": 60}
    pb = {"files": {"item_icon.png": "files/b.png"}, "sheet": "sub", "cell": 61}
    one = resrecipes.run("item-icon-art", pa, None, lambda rel: s, {"item_icon.png": a})["icon00_sub.dds"]
    two = resrecipes.run("item-icon-art", pb, None, lambda rel: one, {"item_icon.png": b})["icon00_sub.dds"]
    sha = lambda x: hashlib.sha256(x).hexdigest()

    def ov(i, p, expect, made, kind="item-icon-art"):
        return {"id": i, "target": t, "build": {"kind": kind, "params": p, "output": "icon00_sub.dds"}, "if": [],
                "new": False, "file": None, "expect_sha256": expect, "sha256": made}

    def go(overlays, stack=None):
        patch = types.SimpleNamespace(m={"overlays": overlays, "features": [], "packages": [], "resources": None},
                                      files=files)
        notes, record = [], {}
        got, _ = hodmod._overlays(patch, {}, game, stack or hodmod.Stack(game), None, notes, runs={}, record=record)
        return got, notes, record
    got, notes, record = go([ov("a", pa, sha(s), sha(one)), ov("b", pb, sha(one), sha(two))])
    check(got == {t: two} and notes == [], "two item-icon-art overlays on one sheet: the second runs on the first's "
                                          "sheet, both icons served, as tested (no note)")
    check(record[("overlay", "b")] == {"expect_sha256": sha(one), "sha256": sha(two)},
          "build-hashes: the second overlay starts from the first's sheet")
    got, notes, _ = go([ov("a", pa, sha(s), sha(one)), ov("b", pb, "0" * 64, sha(two))])
    check(got == {t: two} and len(notes) == 1 and "not on the file it was tested with" in notes[0],
          "a chained overlay with a wrong expect_sha256: served, with one note")
    got, notes, _ = go([ov("a", pa, "0" * 64, sha(one)), ov("b", pb, sha(one), sha(two))])
    check(got == {t: two} and len(notes) == 1, "the first one untested: one note, not a second for the chain")
    st = hodmod.Stack(game)
    other = resrecipes.run("item-icon-art", {"files": {"item_icon.png": "files/c.png"}, "sheet": "sub", "cell": 62},
                           None, lambda rel: s, {"item_icon.png": png((0, 255, 0))})["icon00_sub.dds"]
    st.data[t], st.by[t], st.titles["m0"], st._layered[t] = other, ["m0"], "Mod Zero", True
    got, notes, _ = go([ov("a", pa, sha(s), sha(one)), ov("b", pb, sha(one), sha(two))], st)
    check(ii.cell_pixels(got[t], 62) == ii.cell_pixels(other, 62) and ii.cell_pixels(got[t], 61) ==
          ii.cell_pixels(two, 61) and notes == [], "on another mod's icons (composing): all three kept, no note")
    try:
        go([ov("a", pa, sha(s), sha(one)), ov("b", pa, sha(one), sha(one))])
        check(True, "the same item-icon-art twice: its icon is already there, the second changes nothing")
    except hodmod.PatchError as e:
        check(False, "the same params twice (%s)" % e)
    # a kind that doesn't chain is still refused twice
    real = resrecipes.made
    resrecipes.made = lambda kind, p, src, read, out_dir=None, files=None: ({"icon00_sub.dds": read(t)}, {t: sha(read(t))})
    keep_game, keep_out = resrecipes.is_game, resrecipes.output
    resrecipes.is_game = lambda kind: True
    resrecipes.output = lambda kind, p, name: ("file", t, False)
    try:
        raises(lambda: go([ov("a", pa, sha(s), sha(one), kind="card-icon-art"),
                           ov("b", pb, sha(one), sha(two), kind="card-icon-art")]), hodmod.PatchError,
               "made twice", "a resource kind outside CHAINING_KINDS still may not make one file twice")
    finally:
        resrecipes.made, resrecipes.is_game, resrecipes.output = real, keep_game, keep_out
    check(hodmod.CHAINING_KINDS == {"sotn-card-icon", "item-icon-art", "rom-icon"} and
          hodmod.CHAINING_KINDS <= hodmod.COMPOSING_KINDS, "CHAINING_KINDS: the three icon kinds, all composing")


# ------------------------------------------------------------------------------------------------ the real images
def dana_put(data, cell, im):
    """nathan_card_icons.put_icon (Dana): an RGBA picture centred in the cell, its opaque pixels written."""
    data = bytearray(data)
    w, h = im.size
    x0, y0 = cell % 16 * 16 + (16 - w) // 2, cell // 16 * 16 + (16 - h) // 2
    for y in range(h):
        for x in range(w):
            r, g, b, a = im.getpixel((x, y))
            if a >= 128:
                struct.pack_into(">H", data, 128 + ((y0 + y) * 256 + x0 + x) * 2,
                                 0x8000 | (r >> 3) << 10 | (g >> 3) << 5 | (b >> 3))
    return bytes(data)


def visible(data, cell):
    return [v if v & 0x8000 else 0 for v in ii.cell_pixels(data, cell)]


def real_tests():
    from PIL import Image
    from hodlib import dumps
    subp = os.path.join(gamefiles.DATA, "gimmick", "icon", "icon00_sub.dds")
    if not os.path.isfile(subp):
        print("skip  the real images (no dev game sub sheet)")
        return
    s = open(subp, "rb").read()
    check(all(ii.cell_is_empty(s, c) for c in (48, 49, 50, 51, 80)), "the game's sub sheet: cells 48-51 and 80 free")
    roms = glob.glob(os.path.join(REPO, "work", "cotm_rom", "*.gba"))
    packed = os.path.join(REPO, "Castlevania - Circle of the Moon (USA).zip")   # (beside the checkout)
    if not roms and not os.path.isfile(packed):
        print("skip  the real CotM ROM (neither work/cotm_rom/*.gba nor the .zip beside the checkout)")
    else:
        if roms:
            rom = open(roms[0], "rb").read()
        else:
            with zipfile.ZipFile(packed) as z:
                rom = z.read(next(n for n in z.namelist() if n.lower().endswith(".gba")))
        p = resrecipes.parse("rom-icon", {"rom": "AAME", "sheet": "sub", "icons": [CARD]})
        out = resrecipes.run("rom-icon", p, RomFiles(rom), lambda rel: s)["icon00_sub.dds"]
        im = Image.new("RGBA", (16, 16), (0, 0, 0, 0))   # (nathan_card_icons.drop_sprite's steps)
        for k in range(2):
            x, y, tile, flags = struct.unpack_from("<hhHH", rom, PARTS + k * 8)
            first = (tile & 0x3FF) - BASE
            cols = [((v & 31) * 255 // 31, (v >> 5 & 31) * 255 // 31, (v >> 10 & 31) * 255 // 31)
                    for v in struct.unpack_from("<16H", rom, PAL + ((tile >> 12) - 1) * 32)]
            half = Image.new("RGBA", (8, 16), (0, 0, 0, 0))
            for t in range(2):
                for row in range(8):
                    for c in range(8):
                        v = rom[TILES + (first + t) * 32 + row * 4 + c // 2] >> (4 * (c % 2)) & 15
                        if v:
                            half.putpixel((c, t * 8 + row), cols[v] + (255,))
            if flags & 0x10:
                half = half.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
            if flags & 0x20:
                half = half.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
            im.alpha_composite(half, (x + 8, y + 15))
        check(visible(out, 80) == visible(dana_put(s, 80, im), 80) and sum(1 for v in visible(out, 80) if v) > 100,
              "the real CotM USA ROM: Nathan's card in cell 80, the pixels Dana's drop_sprite draws")
    hdis = glob.glob(os.path.join(REPO, "work", "pc98_rusty", "*", "*.hdi"))
    if not hdis:
        print("skip  the real Rusty disk image (work/pc98_rusty/*/*.hdi not here)")
        return
    d = dumps.Pc98Hdi(hdis[0])
    try:
        icons = [{"cell": c, "tbl": "PAGE2.TBL", "rgb": "BG1.RGB", "frame": f, "crop": [6, 26], "size": [16, 15]}
                 for c, f in ((48, 9), (49, 8), (50, 6), (51, 7))]
        p = resrecipes.parse("rom-icon", {"rom": "PC98-RUSTY", "sheet": "sub", "icons": icons})
        out = resrecipes.run("rom-icon", p, d, lambda rel: s)["icon00_sub.dds"]
        sh = pc98.Sheet(d.read_file("PAGE2.TBL"), d.read_file("PAGE2.DAT"))
        rgb = pc98.unpack(d.read_file("BG1.RGB"))
        pal = [tuple(c * 17 for c in rgb[i * 3:i * 3 + 3]) for i in range(16)]   # (rusty_subweapons.icon_images)
        ref = s
        for ic in icons:
            w, h, px = sh.frame(ic["frame"])
            im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            for i, v in enumerate(px):
                if v is not None:
                    im.putpixel((i % w, i // w), pal[v] + (255,))
            ref = dana_put(ref, ic["cell"], im.crop((6, 0, 26, h)).resize((16, 15), Image.NEAREST))
        check(all(visible(out, c) == visible(ref, c) for c in (48, 49, 50, 51)),
              "the real Rusty disk (%s): Chappy, Hourglass, Mind Slasher, Shadow Dance in cells 48-51, the pixels "
              "Dana's icon_images draws" % os.path.basename(os.path.dirname(hdis[0])))
    finally:
        d.close()


if __name__ == "__main__":
    import tempfile
    cotm_tests()
    pc98_tests()
    drawings_tests()
    with tempfile.TemporaryDirectory() as tmp:
        chain_tests(tmp)
    real_tests()
    print("\n%s" % ("all passed" if not FAILS else "%d FAILED" % len(FAILS)))
    sys.exit(1 if FAILS else 0)
