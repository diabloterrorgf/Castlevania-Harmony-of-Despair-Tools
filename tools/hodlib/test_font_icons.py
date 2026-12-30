"""The font-glyphs recipe (hodlib/font_glyphs.py) and the item icon sheet edit (hodlib/item_icons.py, resource recipe
sotn-card-icon).

  .venv/Scripts/python.exe -I tools/hodlib/test_font_icons.py
Always (synthetic files): a small font.arc with the three Latin fonts gets the eight arrows in code order, the glyphs
after them move one cell on per arrow with their pixels, the space stays last, the header counts and offsets follow,
the other entries keep their bytes, a second run changes nothing, a font with no room or no capital B is refused; the
recipe's params and target; an icon sheet gets an icon in a free cell, the same icon again changes nothing, a taken
cell is refused; SotN's card icon is read from a DRA.BIN laid out as the USA disc's. With the dev game (and the SotN
disc image): the same on the game's own font.arc and sub sheet.
"""
import os
import struct
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
REPO = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from hodlib import font_glyphs as fg, hodmod, item_icons as ii, recipes  # noqa: E402
from hodlib import gamefiles  # noqa: E402

FAILS = []


def check(ok, what):
    print("%s  %s" % ("ok  " if ok else "FAIL", what))
    if not ok:
        FAILS.append(what)


def raises(fn, exc, text, what):
    try:
        fn()
    except exc as e:
        check(text in str(e), "%s (%s)" % (what, e))
        return
    check(False, "%s (no error)" % what)


# ---------------------------------------------------------------- a synthetic font.arc
def dxt1_texture(w, h, cell_w, cell_h, codes):
    """A DXT1 texture (Xbox word order) where record i's cell (i + 1) is filled with grey level 10 + i."""
    px = [[0] * w for _ in range(h)]
    per = w // cell_w
    for i in range(len(codes)):
        x0, y0 = ((i + 1) % per) * cell_w, ((i + 1) // per) * cell_h
        for y in range(cell_h):
            for x in range(cell_w):
                px[y0 + y][x0 + x] = min(255, 10 + 8 * i)
    blocks = bytearray()
    for by in range(h // 4):
        for bx in range(w // 4):
            blocks += fg._encode_block([px[by * 4 + k // 4][bx * 4 + k % 4] for k in range(16)])
    header = bytearray(128)
    header[:4] = b"DDS "
    struct.pack_into("<II", header, 12, h, w)
    header[84:88] = b"DXT1"
    return bytes(header) + bytes(fg._swap16(blocks))


def kbf(codes, cell_w, cell_h):
    recs = b"".join(struct.pack(">IBBBBbBB5x", c, 0, 0, 8, 10, 0, 2, 9) for c in codes)
    head = bytearray(0x30)
    head[:4] = b"kbf\0"
    head[0x0D], head[0x0F] = cell_w, cell_h
    struct.pack_into(">III", head, 0x14, len(codes), 0x30 + 16 * (len(codes) - 1), 0x30 + 16 * len(codes))
    return bytes(head) + recs + b"TEXLIST\0"


def arc(entries):
    count = len(entries)
    names = b""
    name_at = []
    base = 16 + 16 * count
    for n, _r in entries:
        name_at.append(base + len(names))
        names += n.encode() + b"\0"
    out = bytearray(struct.pack(">III", fg.MAGIC, 1, count) + bytes(4) + bytes(16 * count) + names)
    out += bytes(-len(out) % 0x100)
    for i, (n, raw) in enumerate(entries):
        stored = zlib.compress(raw)
        struct.pack_into(">IIII", out, 16 + 16 * i, name_at[i], len(out), len(raw), len(stored))
        out += stored + bytes(-(len(out) + len(stored)) % 0x100)
    return bytes(out)


CODES = [0x21, 0x42, 0x58, 0x2219, 0x25CA, 0x20]   # (!, B, X, two after the arrows, the space last)


def synthetic(room=True, with_b=True):
    ents = []
    codes = CODES if with_b else [c for c in CODES if c != 0x42]
    for k, f in enumerate(fg.FONTS):
        ents.append(["data/font/%02d%s.kbf" % (k, f), kbf(codes, 12, 12)])
        ents.append(["data/font/%s.0.dds" % f, dxt1_texture(48, 48 if room else 24, 12, 12, codes)])
    ents.append(["data/font/convsym.0.dds", b"untouched"])
    return arc(ents)


def font_tests():
    src = synthetic()
    out = fg.add(src, "arrows")
    check(fg.has(out, "arrows") and not fg.has(src, "arrows"), "the three Latin fonts get the arrows")
    a, b = dict(fg.read_arc(src)), dict(fg.read_arc(out))
    check(a["data/font/convsym.0.dds"] == b["data/font/convsym.0.dds"], "another entry keeps its bytes")
    k = b["data/font/05garricob.kbf".replace("05", "00")]
    n = struct.unpack_from(">I", k, 0x14)[0]
    codes = [struct.unpack_from(">I", k, 0x30 + 16 * i)[0] for i in range(n)]
    want = sorted([0x21, 0x42, 0x58, 0x2219, 0x25CA] + list(fg.SETS["arrows"])) + [0x20]
    check(codes == want, "records in code order, the arrows before U+2219, the space last")
    check(struct.unpack_from(">II", k, 0x18) == (0x30 + 16 * (n - 1), 0x30 + 16 * n) and k.endswith(b"TEXLIST\0"),
          "the header's last-record and texture-list offsets follow, the texture list is kept")
    old = fg._Texture(a["data/font/garricob.0.dds"], "x")
    new = fg._Texture(b["data/font/garricob.0.dds"], "x")
    per = 4

    def cell(t, c):
        x0, y0 = (c % per) * 12, (c // per) * 12
        return [t.px[y0 + y][x0 + 6] for y in range(2, 10)]
    check(cell(old, 1) == cell(new, 1) and cell(old, 3) == cell(new, 3), "the glyphs before the arrows keep their cells")
    check(cell(old, 4) == cell(new, 4 + 8) and cell(old, 5) == cell(new, 5 + 8) and cell(old, 6) == cell(new, 6 + 8),
          "U+2219, U+25CA and the space moved 8 cells on with their pixels")
    check(max(cell(new, 4)) > 100, "an arrow is drawn in the first new cell")
    check(fg.add(out, "arrows") == out, "run again on its own result, it changes nothing")
    raises(lambda: fg.add(synthetic(room=False), "arrows"), fg.FontError, "no room", "a font with no room is refused")
    raises(lambda: fg.add(synthetic(with_b=False), "arrows"), fg.FontError, "capital B", "a font without B is refused")
    raises(lambda: fg.add(b"nope" * 8, "arrows"), fg.FontError, "not a font.arc", "another file is refused")
    raises(lambda: fg.add(src, "stars"), fg.FontError, "glyph set", "an unknown set is refused")
    # the recipe
    check(recipes.parse("font-glyphs", {"set": "arrows"}) == {"set": "arrows"}, "font-glyphs params: {set: arrows}")
    raises(lambda: recipes.parse("font-glyphs", {"set": "arrows", "x": 1}), recipes.RecipeError, "font-glyphs",
           "other params are refused")
    check(recipes.run("font-glyphs", {"set": "arrows"}, None, src) == out, "recipes.run makes the same file")
    raises(lambda: recipes.run("font-glyphs", {"set": "arrows"}, None, synthetic(room=False)), recipes.RecipeError,
           "font-glyphs", "its errors are recipe errors")
    check(hodmod.RECIPE_TARGETS["font-glyphs"].match("data/arc/font.arc") and
          not hodmod.RECIPE_TARGETS["font-glyphs"].match("data/arc/other.arc") and
          hodmod.RECIPES["font-glyphs"] == "table-edit" and "font-glyphs" in hodmod.COMPOSING_KINDS,
          "its target is data/arc/font.arc only; table-edit; it composes")


# ---------------------------------------------------------------- icon sheets
def sheet(cells=8 * 16, taken=(22,)):
    out = bytearray(128 + 256 * (cells // 16) * 16 * 2)
    out[:4] = b"DDS "
    struct.pack_into("<II", out, 12, (cells // 16) * 16, 256)
    struct.pack_into("<5I", out, 88, 16, 0x7C00, 0x3E0, 0x1F, 0x8000)   # (A1R5G5B5, as the game's sheets)
    for c in taken:
        x0, y0 = c % 16 * 16, c // 16 * 16
        struct.pack_into(">H", out, 128 + ((y0 + 5) * 256 + x0 + 5) * 2, 0xFFFF)
    return bytes(out)


def fake_dra():
    d = bytearray(ii.SOTN_PALETTES + 512 * 32)
    for i in range(7):
        struct.pack_into("<HH", d, ii.SOTN_RELICS + (ii.SOTN_BAT_CARD + i) * ii.SOTN_RELIC_SIZE + 8, 265, 272)
    for i in range(128):
        d[ii.SOTN_ICONS + 265 * 128 + i] = 0x21 if i % 3 else 0x00   # (colours 1 and 2; 0 transparent)
    struct.pack_into("<HH", d, ii.SOTN_PALETTES + 272 * 32 + 2, 0x001F, 0x7C00)
    return bytes(d)


def icon_tests():
    s = sheet()
    dra = fake_dra()
    icon = ii.sotn_card_icon(dra)
    check(icon[0][2] == (255, 0, 0, 255) and icon[0][3] == (0, 0, 255, 255) and icon[0][0] == (0, 0, 0, 0) and
          icon[0][6] == (0, 0, 0, 0),
          "SotN's card icon: 4-bit pixels, low nibble first, PS1 colours, colour 0 transparent")
    out = ii.with_card_icon(s, dra)
    check(ii.cell_pixels(out, 81) == ii.icon_pixels(icon) and ii.cell_pixels(out, 22) == ii.cell_pixels(s, 22) and
          sum(x != y for x, y in zip(s, out)) > 0, "the icon goes into cell 81; the game's cells keep their pixels")
    check(ii.with_card_icon(out, dra) == out, "run on a sheet that has it, it changes nothing")
    raises(lambda: ii.with_card_icon(sheet(taken=(81,)), dra), ii.IconError, "taken", "a taken cell is refused")
    raises(lambda: ii.with_card_icon(sheet(cells=64), dra), ii.IconError, "outside", "a sheet too small is refused")
    other = bytearray(s)
    struct.pack_into("<I", other, 92, 0xF800)
    raises(lambda: ii.with_card_icon(bytes(other), dra), ii.IconError, "A1R5G5B5", "another pixel format is refused")
    bad = bytearray(dra)
    struct.pack_into("<HH", bad, ii.SOTN_RELICS + (ii.SOTN_BAT_CARD + 1) * ii.SOTN_RELIC_SIZE + 8, 266, 272)
    raises(lambda: ii.sotn_card_icon(bytes(bad)), ii.IconError, "not the USA disc", "another disc is refused")
    from hodlib import resrecipes
    check(resrecipes.output("sotn-card-icon", {}, "icon00_sub.dds") == ("file", "data/gimmick/icon/icon00_sub.dds", False)
          and resrecipes.inputs("sotn-card-icon") == ("DRA.BIN",) and resrecipes.CAPABILITY["sotn-card-icon"] ==
          "sotn-convert" and "sotn-card-icon" in hodmod.COMPOSING_KINDS, "the resource kind: its output, input, capability")

    class Disc:
        def read_file(self, path):
            assert path == "DRA.BIN"
            return dra
    got = resrecipes.run("sotn-card-icon", {}, Disc(), lambda rel: s if rel == "gimmick/icon/icon00_sub.dds" else None)
    check(got == {"icon00_sub.dds": out}, "resrecipes.run makes the same sheet from the game's own")
    rom_icon_tests(s, dra, out, Disc)
    drawing_tests(s)
    rom_picture_tests(dra, Disc)


def rom_icon_tests(s, dra, out, Disc):
    """rom-icon (A7): icons from the SotN disc into free cells of a sheet, as data; the card icon's canned params."""
    import json
    import os
    from hodlib import resrecipes
    with open(os.path.join(os.path.dirname(os.path.abspath(ii.__file__)), "rom_art", "sotn_card_icon.json")) as f:
        canned = json.load(f)
    p = resrecipes.parse("rom-icon", canned)
    check(p == {"rom": "SLUS_00067", "sheet": "sub", "icons": [{"cell": 81, "relic": 18}]} and
          resrecipes.canned("sotn-card-icon") == p, "rom-icon: the card icon's canned params")
    check(resrecipes.rom_of("rom-icon", p) == {"kind": "ps1-disc", "game_code": "SLUS_00067", "inputs": ("DRA.BIN",),
                                               "fallback": False, "capability": "sotn-convert"} and
          resrecipes.capability("rom-icon", p) == "sotn-convert" and resrecipes.carried("rom-icon", p) == {} and
          resrecipes.package_folders("rom-icon", p) == () and "rom-icon" in hodmod.COMPOSING_KINDS,
          "rom-icon: the disc's DRA.BIN, sotn-convert, nothing carried, it composes")
    check(resrecipes.output("rom-icon", p, "icon00_sub.dds") == ("file", "data/gimmick/icon/icon00_sub.dds", False),
          "rom-icon: its output is the game's own sheet, changed")

    def read(rel):
        return {"gimmick/icon/icon00_sub.dds": s, "gimmick/icon/icon00_item.dds": sheet()}.get(rel)
    check(resrecipes.run("rom-icon", p, Disc(), read) == {"icon00_sub.dds": out},
          "rom-icon with relic 18: the bytes sotn-card-icon made (golden)")
    q = resrecipes.parse("rom-icon", {"rom": "SLUS_00067", "sheet": "item",
                                      "icons": [{"cell": 90, "icon": 265, "palette": 272}, {"cell": 91, "relic": 19}]})
    two = resrecipes.run("rom-icon", q, Disc(), read)["icon00_item.dds"]
    check(ii.cell_pixels(two, 90) == ii.cell_pixels(two, 91) == ii.icon_pixels(ii.sotn_icon(dra, 265, 272)),
          "rom-icon: an icon by number and one by relic, each in its cell of the sheet named")

    def bad(params, part, what):
        raises(lambda: resrecipes.parse("rom-icon", params), resrecipes.RecipeError, part, what)
    good = {"rom": "SLUS_00067", "sheet": "sub", "icons": [{"cell": 81, "relic": 18}]}
    bad(dict(good, rom="ZZZZ"), "game code", "a game code the loader does not read")
    bad(dict(good, sheet="font"), "sheet is", "an unknown sheet")
    bad(dict(good, icons=[]), "icons: 1 to", "no icons")
    bad(dict(good, icons=[{"cell": 128, "relic": 18}]), "cell 0 to", "a cell past the sheet")
    bad(dict(good, icons=[{"cell": 1, "relic": 30}]), "relic 0 to", "a relic past the table")
    bad(dict(good, icons=[{"cell": 1, "icon": 619, "palette": 0}]), "icon 0 to", "an icon past the table")
    bad(dict(good, icons=[{"cell": 1, "relic": 18, "icon": 3}]), "{cell, relic}", "relic and icon together")
    bad(dict(good, icons=[{"cell": 1, "relic": 18}, {"cell": 1, "relic": 19}]), "twice", "one cell twice")
    bad(dict(good, icons=[{"cell": True, "relic": 18}]), "cell 0 to", "a boolean cell")
    # (v0.54: each sheet's own cells; the base armor sheet draws in cells up to 251, the weapon sheet up to 139)
    check(resrecipes.parse("rom-icon", dict(good, sheet="armor", icons=[{"cell": 383, "relic": 18}]))["icons"][0]["cell"]
          == 383 and resrecipes.parse("rom-icon", dict(good, sheet="weapon", icons=[{"cell": 255, "relic": 18}])),
          "rom-icon: armor cells 0-383, weapon cells 0-255")
    bad(dict(good, sheet="armor", icons=[{"cell": 384, "relic": 18}]), "0-383", "an armor cell past the sheet")
    bad(dict(good, sheet="weapon", icons=[{"cell": 256, "relic": 18}]), "cell 0 to 255", "a weapon cell past the sheet")
    bad(dict(good, extra=1), "params are", "an unknown key")
    raises(lambda: resrecipes.run("rom-icon", p, Disc(), lambda rel: sheet(taken=(81,))), resrecipes.RecipeError,
           "taken", "rom-icon: a taken cell is refused")


def rom_picture_tests(dra, Disc):
    """rom-icon without a sheet (a format 2 mod's art recipe): each icon a 16x16 .png, the same pixels as in a cell."""
    from hodlib import resrecipes, sharedicons
    p = resrecipes.parse("rom-icon", {"rom": "SLUS_00067", "icons": [
        {"icon": 265, "palette": 272, "id": "boots"}, {"relic": 19}] + [{"relic": 18 + n % 2} for n in range(9)]})
    check(p["icons"][:2] == [{"icon": 265, "palette": 272, "id": "boots"}, {"relic": 19}] and "sheet" not in p and
          resrecipes.parse("rom-icon", p) == p, "rom-icon pictures: no sheet, no cell, any number of icons, read again the same")
    out = resrecipes.run("rom-icon", p, Disc(), lambda rel: None)
    check(list(out)[:3] == ["boots.png", "icon1.png", "icon2.png"] and len(out) == 11 and
          all(resrecipes.output("rom-icon", p, n) == ("picture", n) for n in out),
          "rom-icon pictures: named by the id, or by their place; the game's files aren't read")
    want = ii.icon_pixels(ii.sotn_icon(dra, 265, 272))
    check(sharedicons.png_to_cell(out["boots.png"]) == sharedicons.pixels_to_cell([w if w & 0x8000 else 0 for w in want]) and
          any(w & 0x8000 for w in want), "rom-icon pictures: the same pixels as the icon in a sheet's cell")
    check(resrecipes.rom_of("rom-icon", p)["inputs"] == ("DRA.BIN",), "rom-icon pictures: the same source files")

    def bad(icons, part, what, **more):
        raises(lambda: resrecipes.parse("rom-icon", dict({"rom": "SLUS_00067", "icons": icons}, **more)), resrecipes.RecipeError, part, what)
    bad([{"cell": 3, "relic": 18}], "no cell", "a cell without a sheet")
    bad([{"relic": 18}], "with a cell", "a sheet without a cell", sheet="sub")
    bad([], "1 or more", "no pictures")
    bad([{"relic": 1, "id": "icon1"}, {"relic": 2}], "both named", "two pictures of one name")
    bad([{"relic": 1, "id": "a"}, {"relic": 2, "id": "a"}], "twice", "one id twice")


def drawing_tests(s):
    """item-icon-art: a mod's own 16x16 PNG in a free cell of a sheet (Jump Boots)."""
    import io
    from PIL import Image
    from hodlib import resrecipes
    img = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
    img.putpixel((3, 4), (255, 0, 0, 255))
    img.putpixel((5, 5), (0, 255, 0, 100))   # (under half opaque: not drawn)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    png = buf.getvalue()
    rows = ii.png_icon(png)
    check(rows[4][3] == (255, 0, 0, 255) and rows[5][5] == (0, 0, 0, 0), "a drawing: opaque pixels kept, faint ones dropped")
    out = ii.with_drawing(s, 120, png)
    check(ii.cell_pixels(out, 120) == ii.icon_pixels(rows) and ii.cell_pixels(out, 22) == ii.cell_pixels(s, 22),
          "the drawing goes into its cell; the game's cells keep their pixels")
    check(ii.with_drawing(out, 120, png) == out, "run on a sheet that has it, it changes nothing")
    raises(lambda: ii.with_drawing(sheet(taken=(120,)), 120, png), ii.IconError, "item sheet is taken",
           "a taken cell is refused, naming the sheet")
    big = io.BytesIO()
    Image.new("RGBA", (32, 16), (0, 0, 0, 255)).save(big, "PNG")
    raises(lambda: ii.png_icon(big.getvalue()), ii.IconError, "not 16x16", "a drawing of another size is refused")
    raises(lambda: ii.png_icon(b"nope"), ii.IconError, "not a PNG", "a damaged drawing is refused")
    p = {"files": {"item_icon.png": "files/x/icon.png"}, "sheet": "item", "cell": 120}
    check(resrecipes.parse("item-icon-art", p) == p and resrecipes.CAPABILITY["item-icon-art"] == "sprite-edit" and
          resrecipes.is_game("item-icon-art") and "item-icon-art" in hodmod.COMPOSING_KINDS and
          resrecipes.output("item-icon-art", p, "icon00_item.dds") == ("file", "data/gimmick/icon/icon00_item.dds", False),
          "the resource kind: params, capability, game-only, composes, output")
    for what, bad in (("another sheet", dict(p, sheet="hat")), ("cell 128", dict(p, cell=128)),
                      ("cell true", dict(p, cell=True)), ("no sheet or cell", {"files": p["files"]}),
                      ("a path out of the mod", dict(p, files={"item_icon.png": "files/../x.png"})),
                      ("an unknown key", dict(p, extra=1))):
        raises(lambda: resrecipes.parse("item-icon-art", bad), resrecipes.RecipeError, "item-icon-art",
               "params refused: " + what)
    raises(lambda: resrecipes.output("item-icon-art", p, "icon00_sub.dds"), resrecipes.RecipeError, "does not make",
           "only its own sheet is an output")
    # (v0.54) the armor sheet's cells 0-383 and the weapon sheet's 0-255; a drawing goes into armor cell 300
    pa = dict(p, sheet="armor", cell=300)
    check(resrecipes.parse("item-icon-art", pa) == pa and resrecipes.parse("item-icon-art", dict(p, sheet="weapon", cell=255)),
          "item-icon-art: armor cell 300 and weapon cell 255 accepted")
    for what, bad in (("armor cell 384", dict(p, sheet="armor", cell=384)), ("weapon cell 256", dict(p, sheet="weapon", cell=256)),
                      ("sub cell 128", dict(p, sheet="sub", cell=128)), ("armor cell -1", dict(p, sheet="armor", cell=-1))):
        raises(lambda: resrecipes.parse("item-icon-art", bad), resrecipes.RecipeError, "armor 0-383",
               "params refused, naming each sheet's cells: " + what)
    armor = sheet(cells=384)
    gota = resrecipes.run("item-icon-art", pa, None, lambda rel: armor if rel == "gimmick/icon/icon00_armor.dds" else None,
                          {"item_icon.png": png})["icon00_armor.dds"]
    check(ii.cell_pixels(gota, 300) == ii.icon_pixels(ii.png_icon(png)) and ii.cell_pixels(gota, 22) == ii.cell_pixels(armor, 22),
          "item-icon-art: the drawing in armor cell 300, the game's cells kept")
    # a second drawing (the Speed Boots beside the Jump Boots): files item_icon2.png and cell2, one overlay
    p2 = {"files": {"item_icon.png": "files/x/icon.png", "item_icon2.png": "files/x/icon2.png"}, "sheet": "item",
          "cell": 120, "cell2": 121}
    check(resrecipes.parse("item-icon-art", p2) == p2 and resrecipes.carried("item-icon-art", p2) == p2["files"],
          "two drawings: params accepted, both carried")
    for what, bad in (("no cell2", {k: v for k, v in p2.items() if k != "cell2"}), ("cell2 = cell", dict(p2, cell2=120)),
                      ("cell2 128", dict(p2, cell2=128)), ("cell2 without a file", dict(p, cell2=121))):
        raises(lambda: resrecipes.parse("item-icon-art", bad), resrecipes.RecipeError, "item-icon-art",
               "params refused: " + what)
    img2 = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
    img2.putpixel((7, 7), (0, 0, 255, 255))
    buf2 = io.BytesIO()
    img2.save(buf2, "PNG")
    got2 = resrecipes.run("item-icon-art", p2, None, lambda rel: s if rel == "gimmick/icon/icon00_item.dds" else None,
                          {"item_icon.png": png, "item_icon2.png": buf2.getvalue()})
    sheet2 = got2["icon00_item.dds"]
    check(ii.cell_pixels(sheet2, 120) == ii.cell_pixels(out, 120) and
          ii.cell_pixels(sheet2, 121) == ii.icon_pixels(ii.png_icon(buf2.getvalue())) and
          ii.cell_pixels(sheet2, 22) == ii.cell_pixels(s, 22), "two drawings: each in its own cell, the game's cells kept")
    got = resrecipes.run("item-icon-art", p, None, lambda rel: s if rel == "gimmick/icon/icon00_item.dds" else None,
                         {"item_icon.png": png})
    check(got == {"icon00_item.dds": out}, "resrecipes.run makes the same sheet from the game's own")


def real_tests():
    game = gamefiles.DATA
    arc_p, sub_p = os.path.join(game, "arc", "font.arc"), os.path.join(game, "gimmick", "icon", "icon00_sub.dds")
    if not (os.path.isfile(arc_p) and os.path.isfile(sub_p)):
        print("skip  the dev game's font.arc and sub sheet (not here)")
        return
    src = open(arc_p, "rb").read()
    out = fg.add(src, "arrows")
    check(fg.has(out, "arrows") and fg.add(out, "arrows") == out, "the game's font.arc: arrows in, a second run changes nothing")
    a, b = dict(fg.read_arc(src)), dict(fg.read_arc(out))
    check(all(a[n] == b[n] for n in a if not any(f in n for f in fg.FONTS)), "its Japanese and symbol fonts keep their bytes")
    chd = os.path.join(REPO, "Castlevania - Symphony of the Night (USA).chd")
    if not os.path.isfile(chd):
        print("skip  the SotN disc's card icon (no CHD)")
        return
    from hodlib import dumps
    d = dumps.open_dump(chd, "ps1-disc")
    try:
        dra = d.read_file("DRA.BIN")
    finally:
        d.close()
    s = open(sub_p, "rb").read()
    check(ii.cell_is_empty(s, ii.CARD_CELL), "the game's sub sheet: cell 81 is free")
    check(ii.cell_pixels(ii.with_card_icon(s, dra), ii.CARD_CELL) == ii.icon_pixels(ii.sotn_card_icon(dra)),
          "the disc's card icon goes into it")
    from hodlib import resrecipes

    class Disc:
        def read_file(self, path):
            assert path == "DRA.BIN"
            return dra
    check(resrecipes.run("rom-icon", resrecipes.canned("sotn-card-icon"), Disc(), lambda rel: s) ==
          {"icon00_sub.dds": ii.with_card_icon(s, dra)}, "rom-icon (sotn_card_icon.json) on the real disc and sheet: "
                                                          "the bytes with_card_icon made (golden)")


if __name__ == "__main__":
    font_tests()
    icon_tests()
    real_tests()
    print("\n%s" % ("all passed" if not FAILS else "%d FAILED" % len(FAILS)))
    sys.exit(1 if FAILS else 0)
