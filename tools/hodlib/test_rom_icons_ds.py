"""rom-icon's DS readers (Dawn of Sorrow, Portrait of Ruin, Order of Ecclesia: nds-rom, ROM_ART_RECIPES.md section
9.4). Synthetic item pages and code first; then, when the player's ROMs are here (the repository root's No-Intro
zips), each release's Potion from its item table's icon word, the Japanese and Korean releases against the USA ones,
and the Art & Sounds page's finder.

  python tools/hodlib/test_rom_icons_ds.py
"""
import hashlib
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.dirname(HERE))
from hodlib import item_icons as ii, resrecipes, romart  # noqa: E402
from hodlib.test_rom_icons import FAILS, check, raises, sheet  # noqa: E402

SUB = "gimmick/icon/icon00_sub.dds"
ARM9_RAM, OV_RAM = 0x02000000, 0x022B9900
PAL_ARM9, PAL_OV = 0x02000100, 0x022B9940


def page(fill):
    """A 0x2000-byte item page: fill(icon, x, y) -> colour 0-15 of each pixel (x, y in the icon), in the DS layout
    (8x8 tiles, 16 a row, low nibble first)."""
    out = bytearray(ii.DS_PAGE_BYTES)
    for k in range(64):
        for y in range(16):
            for x in range(16):
                X, Y = k % 8 * 16 + x, k // 8 * 16 + y
                at = ((Y >> 3) * 16 + (X >> 3)) * 32 + (Y & 7) * 4 + ((X & 7) >> 1)
                out[at] |= (fill(k, x, y) & 15) << (4 if X & 1 else 0)
    return bytes(out)


def pal_list(rows):
    """u8 0, u8 1, u8 rows, u8 0, then rows of 16 BGR555 colours: row r colour v is (v, r, 31 - v)."""
    b = bytearray(bytes([0, 1, rows, 0]))
    for r in range(rows):
        b += struct.pack("<16H", *[v | r << 5 | (31 - v) << 10 for v in range(16)])
    return bytes(b)


class Files:
    """A DS ROM's files by romart's keys: two item pages, the header, the arm9 and overlay 4 (a palette list in
    each)."""

    def __init__(self, compressed=False):
        arm9 = bytearray(0x400)
        arm9[0x100:0x100 + 4 + 32 * 3] = pal_list(3)
        ov = bytearray(0x200)
        ov[0x40:0x40 + 4 + 32 * 2] = pal_list(2)
        ov[0x180:0x184] = b"\x00\x01\x00\x00"       # (rows 0: not a list)
        hdr = bytearray(0x200)
        struct.pack_into("<I", hdr, 0x28, ARM9_RAM)
        y9 = struct.pack("<8I", 4, OV_RAM, len(ov), 0, 0, 0, 0, (1 << 24) if compressed else 0)
        self.files = {"sc/f_item00.dat": page(lambda k, x, y: (k + x + y) % 16),
                      "sc/f_item01.dat": page(lambda k, x, y: 0 if x < 8 else (k + 2 * y) % 16),
                      romart.NDS_HEADER: bytes(hdr), romart.FTC_ARM9: bytes(arm9), romart.FTC_Y9: y9,
                      romart.FTC_OVERLAY % 4: bytes(ov), "sc/short.dat": bytes(0x1000)}
        self.read = []

    def read_file(self, key):
        self.read.append(key)
        if key not in self.files:
            raise romart.RomArtError("%s is not in the ROM" % key)
        return self.files[key]


PAGES = ["sc/f_item00.dat", "sc/f_item01.dat"]


def icon(**kw):
    return dict({"cell": 90, "pages": PAGES, "palettes": "0x%08X" % PAL_ARM9, "code": "arm9", "icon": 65,
                 "palette": 2}, **kw)


def colour(v, r):
    """The sheet's A1R5G5B5 of pal_list's row r colour v (rgb8, then back to 5 bits as the sheet stores it)."""
    return 0x8000 | v << 10 | r << 5 | (31 - v)


def synthetic_tests():
    s = sheet()
    p = resrecipes.parse("rom-icon", {"rom": "ACBE", "sheet": "sub", "icons": [icon()]})
    check(p["icons"][0] == {"cell": 90, "pages": PAGES, "palettes": PAL_ARM9, "code": "arm9", "icon": 65,
                            "palette": 2}, "ACBE icon: palettes as a hex string, normalised")
    check(resrecipes.rom_of("rom-icon", p) == {"kind": "nds-rom", "game_code": "ACBE", "fallback": False,
                                               "capability": "por-convert",
                                               "inputs": tuple(PAGES + [romart.NDS_HEADER, romart.FTC_ARM9])},
          "ACBE: the pages, the header and the arm9; por-convert")
    two = {"rom": "ACVE", "sheet": "sub", "icons": [
        icon(), icon(cell=91, palettes=PAL_OV, code=4, icon=3, palette=1, pages=PAGES[:1])]}
    p2 = resrecipes.parse("rom-icon", two)
    check(resrecipes.rom_of("rom-icon", p2)["inputs"] == tuple(PAGES + [romart.NDS_HEADER, romart.FTC_ARM9,
                                                                        romart.FTC_Y9, romart.FTC_OVERLAY % 4]),
          "ACVE, two icons: each file once, overlay 4 by the overlay table")
    f = Files()
    out = resrecipes.run("rom-icon", p2, f, lambda rel: s if rel == SUB else None)["icon00_sub.dds"]
    got = ii.cell_pixels(out, 90)
    want = [0 if x < 8 or not (1 + 2 * y) % 16 else colour((1 + 2 * y) % 16, 2) for y in range(16) for x in range(16)]
    check(got == want, "icon 65 is page 1's icon 1 in palette 2: the left half clear (colour 0), tile layout right")
    got = ii.cell_pixels(out, 91)
    want = [colour((3 + x + y) % 16, 1) if (3 + x + y) % 16 else 0 for y in range(16) for x in range(16)]
    check(got == want, "icon 3 of page 0 in palette 1 of overlay 4's list: every pixel")
    check(f.read.count(romart.FTC_ARM9) == 1 and f.read.count("sc/f_item00.dat") == 1,
          "each page and code block read once a run")
    check(ii.cell_pixels(out, 5) == ii.cell_pixels(s, 5), "the game's cells untouched")

    def bad(params, text, what):
        raises(lambda: resrecipes.parse("rom-icon", {"rom": "YR9E", "sheet": "sub", "icons": [params]}),
               resrecipes.RecipeError, text, what)
    bad(icon(icon=128), "icon 0 to 127", "an icon past the pages refused")
    bad(icon(palettes="0x02000101"), "multiple of 4", "a palette list off a word refused")
    bad(icon(palettes="0x01FFFFF0"), "RAM address", "a palette list outside RAM refused")
    bad(icon(code="arm7"), "code", "code other than arm9 or an overlay refused")
    bad(icon(pages=["sc/f_item00.dat", "SC/F_ITEM00.DAT"]), "a page twice", "a page twice refused")
    bad(icon(pages=["sc/../x.dat"]), "pages", "a path with .. refused")
    bad(icon(pages=[]), "pages", "no pages refused")
    bad(icon(palette=256), "palette 0 to 255", "palette 256 refused")
    bad(dict(icon(), extra=1), "{cell, pages, palettes, code, icon, palette}", "an unknown key refused")

    def runs(params, text, what, files=None):
        p = resrecipes.parse("rom-icon", {"rom": "YR9E", "sheet": "sub", "icons": [params]})
        raises(lambda: resrecipes.run("rom-icon", p, files or Files(), lambda rel: s), resrecipes.RecipeError, text,
               what)
    runs(icon(palette=3), "palette 3, the list at RAM 0x02000100 has 3", "a palette past the list's rows refused")
    runs(icon(palettes=PAL_OV + 0x140, code=4, palette=0), "not a palette list",
         "an address that holds no list refused")
    runs(icon(palettes=0x02100000), "none of the code", "a list outside the code block refused")
    runs(icon(code=5), "no overlay 5", "an overlay the ROM lacks refused")
    runs(icon(palettes=PAL_OV, code=4, palette=0), "compressed", "a compressed overlay refused",
         Files(compressed=True))
    runs(icon(pages=["sc/short.dat"], icon=0), "not an item page", "a page that is not 0x2000 bytes refused")
    runs(icon(pages=["sc/none.dat"], icon=0), "not in the ROM", "a missing page refused")
    check(ii.ds_item_icons("ACBJ", 1)["palettes"] == "0x022B58D0" and ii.ds_item_icons("ACBJ", 0)["palettes"] ==
          "0x022C23B4" and ii.ds_item_icons("ACVJ", 0) is None and ii.ds_item_icons("ACVE", 7)["code"] == 4,
          "ds_item_icons: Portrait of Ruin Japan by revision; Dawn of Sorrow Japan Rev 0 has none")
    for code in ii.DS_ITEM_ICONS:
        check(ii.ROM_ICON_ROMS[code]["capability"] == romart.ROMS[code]["capability"] and
              ii.ROM_ICON_ROMS[code]["name"] == romart.ROMS[code]["name"], "%s: romart's name and capability" % code)


# ------------------------------------------------------------------------------------------------ the real ROMs
ZIPS = {"ACVE": "Castlevania - Dawn of Sorrow (USA).zip",
        "ACVJ": "Akumajou Dracula - Sougetsu no Juujika (Japan) (Rev 1).zip",
        "ACBE": "Castlevania - Portrait of Ruin (USA).zip",
        "ACBJ": "Akumajou Dracula - Gallery of Labyrinth (Japan).zip",
        "ACBJ1": "Akumajou Dracula - Gallery of Labyrinth (Japan) (Rev 1).zip",
        "YR9E": "Castlevania - Order of Ecclesia (USA) (En,Fr).zip",
        "YR9J": "Akumajou Dracula - Ubawareta Kokuin (Japan).zip",
        "YR9K": "Castlevania - Order of Ecclesia (Korea).zip"}
# The USA releases' first consumable (the Potion): its item table row in the arm9, the icon word's split
# (icon | palette << shift), and the sha256 of the cell's 512 sheet bytes as drawn (checked by eye 2026-12-06: the
# blue Potion flask, the same in Dawn of Sorrow and Portrait of Ruin; and the rest of each table).
POTIONS = {"ACV": (0x0209BA68, 8, 0x50, 0, "4e1851ec2dcd"), "ACB": (0x020E2724, 11, 0x50, 0, "4e1851ec2dcd"),
           "YR9": (0x020F04C8, 11, 0x10, 6, "dcdf0bbe18d2")}


def real_tests():
    from hodlib import artbrowse, dumps
    here = {k: os.path.join(REPO, z) for k, z in ZIPS.items() if os.path.isfile(os.path.join(REPO, z))}
    if not here:
        print("skip  the real DS ROMs (no No-Intro zip in %s)" % REPO)
        return
    s = sheet()
    cells = {}
    for key, path in sorted(here.items()):
        d = dumps.open_dump(path, "nds-rom")
        try:
            files = resrecipes.RomFiles(d)
            code = d.game_code
            rev = files.read_file(romart.range_key(0, 512))[0x1E]
            at = ii.ds_item_icons(code, rev)
            check(at is not None, "%s: %s Rev %d has item icon addresses" % (key, code, rev))
            table, shift, ic, pl, _ = POTIONS[code[:3]]
            if code.endswith("E"):   # (the USA item tables: the Potion's icon word)
                word = struct.unpack_from("<H", files.read_file(romart.FTC_ARM9), table - 0x02000000 + 2)[0]
                check((word & ((1 << shift) - 1), word >> shift) == (ic, pl),
                      "%s: the Potion's icon word 0x%04X is icon 0x%X, palette %d" % (key, word, ic, pl))
            p = resrecipes.parse("rom-icon", {"rom": code, "sheet": "sub", "icons": [
                dict(at, cell=100, icon=ic, palette=pl)]})
            out = resrecipes.run("rom-icon", p, files, lambda rel: s)["icon00_sub.dds"]
            px = ii.cell_pixels(out, 100)
            cells[key] = px
            check(sum(1 for v in px if v) > 60 and len(set(px)) > 6, "%s: the Potion draws (%d pixels, %d colours)" % (
                key, sum(1 for v in px if v), len(set(px))))
            found = artbrowse._find_ds_icons(d, code, files)["icons"]
            byid = {f["spec"]["icon"]: f for f in found}
            check(64 <= len(found) < 64 * len(at["pages"]) and ic in byid,
                  "%s: the Art & Sounds finder lists the %d item icons that draw something" % (key, len(found)))
            rows = artbrowse._icon_rows(files, code, artbrowse._parse_icon(code, dict(byid[ic]["spec"],
                                                                                      palette=pl))["icons"][0], d)
            check(sum(1 for r in rows for *_c, a in r if a) == sum(1 for v in px if v),
                  "%s: the finder's spec draws the same icon" % key)
        finally:
            d.close()
    for usa, others in (("ACVE", ("ACVJ",)), ("ACBE", ("ACBJ", "ACBJ1")), ("YR9E", ("YR9J", "YR9K"))):
        if usa in cells:
            want = POTIONS[usa[:3]][4]
            got = hashlib.sha256(struct.pack(">256H", *cells[usa])).hexdigest()
            check(got.startswith(want), "%s: the Potion's pixels as checked by eye (sha256 %s...)" % (usa, got[:12]))
            for o in others:
                if o in cells:
                    check(cells[o] == cells[usa], "%s: the same Potion as %s (its own palette list address)" % (o, usa))


if __name__ == "__main__":
    synthetic_tests()
    real_tests()
    print("\n%s" % ("all passed" if not FAILS else "%d FAILED" % len(FAILS)))
    sys.exit(1 if FAILS else 0)
