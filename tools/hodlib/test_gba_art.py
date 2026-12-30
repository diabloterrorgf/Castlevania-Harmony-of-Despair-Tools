"""Tests: GBA Castlevania art (hodlib/gba_art.py; rom-sprite's gba-sprite and gba-cells, rom-icon and rom-sound for
Harmony of Dissonance and Aria of Sorrow, the European Circle of the Moon and Harmony of Dissonance ROMs running their
USA code's recipes). docs/research/ROM_ART_RECIPES.md section 13.

    python tools/hodlib/test_gba_art.py

Synthetic checks always run; the real checks run on the dumps in the checkout's root (the zips, read in memory) and the
dev game's template and icon sheet when they are there, and say "skip" otherwise.
"""
import glob
import hashlib
import json
import os
import struct
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
REPO = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from hodlib import dumps, gba_art as ga, hodmod, item_icons as ii, resrecipes, romart, romsound  # noqa: E402
from hodlib import gamefiles  # noqa: E402

FAILS = []
EXAMPLES = os.path.join(HERE, "rom_art", "gba_examples.json")
GAME = gamefiles.GAME


def check(cond, what):
    print("%s  %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def refused(fn, words, what, err=Exception):
    try:
        fn()
    except err as e:
        ok = all(w in str(e) for w in words)
        check(ok, "%s: refused (%s)" % (what, e) if ok else "%s: refused, but %r lacks %r" % (what, str(e), words))
        return
    check(False, "%s: not refused" % what)


# ------------------------------------------------------------------------------------------------ synthetic

def fake_rom(code, size=None):
    rom = bytearray(size or ga.ROM_SIZE)
    rom[0xA0:0xAC] = b"TESTROM" + bytes(5)
    rom[0xAC:0xB0] = code.encode()
    rom[0xB2] = 0x96
    return rom


def tile(values):
    """32 bytes of a 4-bit tile from 64 pixel values (row by row)."""
    return bytes(values[2 * i] | values[2 * i + 1] << 4 for i in range(32))


class Files:
    def __init__(self, rom):
        self.rom = bytes(rom)

    def read_file(self, key):
        if key != romart.range_key(0, len(self.rom)):
            raise KeyError(key)
        return self.rom


def build_synthetic(code, game):
    """A fake ROM with one page (tiles 0 and 1: 8x8 of colour 1, 8x8 of colour 2), a graphics list, a palette list, a
    two-frame sprite of the game's layout and two animations."""
    rom = fake_rom(code)
    page, gl, pal, spr, frames, parts, anims, a0, a1 = (0x100000, 0x101000, 0x102000, 0x103000, 0x103100, 0x103200,
                                                        0x103300, 0x103400, 0x103500)
    rom[page:page + 4] = bytes((0, 4, 0, 2))                     # (raw, 4-bit, 2 x 512 bytes: 32 tiles, 2 rows)
    rom[page + 4:page + 36] = tile([1] * 64)
    rom[page + 36:page + 68] = tile([2] * 32 + [3] * 32)         # (tile 1: top half 2, bottom half 3)
    rom[gl:gl + 8] = bytes((2, 1, 0, 0)) + struct.pack("<I", ga.BASE + page)
    rom[pal:pal + 4] = bytes((0, 4, 2, 0))
    rom[pal + 4:pal + 4 + 64] = struct.pack("<32H", *([0, 31, 31 << 5, 31 << 10] + [0] * 12 + [0, 1, 2, 3] + [0] * 12))
    # frame 0: tile 0 at (-8, -8) and tile 1 at (0, -8) flipped vertically; frame 1: tile 1 at (0, 0)
    struct.pack_into("<bbHBBBBBBBB", rom, parts, -8, -8, 0, 0, 0, 8, 8, 0, 0, 0, 0)
    struct.pack_into("<bbHBBBBBBBB", rom, parts + 12, 0, -8, 0, 8, 0, 8, 8, 0, 0, 1, 0)
    struct.pack_into("<bbHBBBBBBBB", rom, parts + 24, 0, 0, 0, 13, 7, 8, 8, 0, 0, 2, 0)   # (u, v rounded down to 8)
    if game == "aos":
        struct.pack_into("<IBBHII", rom, frames, 0, 0, 2, 0, 0, ga.BASE + parts)
        struct.pack_into("<IBBHII", rom, frames + 16, 0, 0, 1, 0, 0, ga.BASE + parts + 24)
        struct.pack_into("<HHIII", rom, spr, 2, 2, ga.BASE + frames, ga.BASE + a0, ga.BASE + anims)
    else:
        struct.pack_into("<bbHHHI", rom, frames, 0, 0, 0, 2, 0, ga.BASE + parts)
        struct.pack_into("<bbHHHI", rom, frames + 12, 0, 0, 0, 1, 0, ga.BASE + parts + 24)
        struct.pack_into("<HHII", rom, spr, 2, 0, ga.BASE + frames, ga.BASE + a0)
    struct.pack_into("<II", rom, anims, ga.BASE + a0, ga.BASE + a1)
    rom[a0:a0 + 12] = struct.pack("<HH", 2, 1) + bytes((1, 5, 0, 0, 0, 7, 0, 0))     # (kind 1: frames 1, 0)
    rom[a1:a1 + 12] = struct.pack("<HHHH", 1, 2, 1, 9) + bytes(4)                     # (kind 2: frame 1)
    return rom, {"page": page, "gfx_list": gl, "palettes": pal, "sprite": spr, "anims": anims}


def synthetic():
    print("-- synthetic")
    saved = {k: dict(v) for k, v in ga.RELEASES.items()}
    try:
        for code, game in (("ACHE", "hodis"), ("A2CE", "aos")):
            rom, at = build_synthetic(code, game)
            ga.RELEASES[code]["sha1"] = hashlib.sha1(rom).hexdigest()
            b, have = ga.release(bytes(rom), code)
            check(have == code, "%s: release() takes the pinned ROM" % code)
            pg = ga.Page(b, at["page"], "x")
            check(pg.rows == 16 and pg.px[0] == 1 and pg.px[8] == 2 and pg.px[4 * 128 + 8] == 3 and pg.px[16] == 0,
                  "%s: a page's tiles sit 16 to a row, low nibble first" % code)
            z, plain = bytearray(b), b[at["page"]:at["page"] + 4 + 1024]           # (packed, its own header comes out with it)
            z[0x110000:0x110008] = bytes((1, 4, 0, 2)) + struct.pack("<I", ga.BASE + 0x110008)
            packed = b"\x10" + len(plain).to_bytes(3, "little") + b"".join(b"\0" + plain[k:k + 8] for k in range(0, len(plain), 8))
            z[0x110008:0x110008 + len(packed)] = packed
            check(ga.Page(bytes(z), 0x110000, "x").px == pg.px, "%s: a packed page is the same as the plain one" % code)
            check(ga.gfx_list(b, at["gfx_list"], "x") == [at["page"]], "%s: a graphics list's pages" % code)
            check(ga.palette(b, at["palettes"], 1, "x")[:4] == [(0, 0, 0), (1, 0, 0), (2, 0, 0), (3, 0, 0)],
                  "%s: palette 1 of the list" % code)
            sp = ga.Sprite(b, game, at["sprite"], "x")
            check(len(sp.frames) == 2 and sp.frames[0][1][7:] == (False, True) and sp.frames[1][0][2:4] == (8, 0),
                  "%s: the sprite's frames (flips; u, v rounded down to a tile)" % code)
            anims = sp.anims if game == "aos" else ga.anim_list(b, at["anims"], 2, "x")
            check([ga.anim_step(b, anims, 0, k, "x") for k in (0, 1)] == [1, 0] and ga.anim_step(b, anims, 1, 0, "x") == 1,
                  "%s: animation steps of kinds 1 and 2" % code)
            refused(lambda: ga.anim_step(b, anims, 0, 2, "x"), ["no step 2"], "%s: a step past the animation" % code)
            # rom-sprite's sources
            src = {"format": "gba-sprite", "sprite": hex(at["sprite"]), "gfx_list": hex(at["gfx_list"]),
                   "palettes": hex(at["palettes"])}
            if game == "hodis":
                src["anims"] = {"at": hex(at["anims"]), "count": 2}
            p = {"rom": code, "sources": {"s": src, "c": {"format": "gba-cells", "pages": [hex(at["page"])],
                                                          "palettes": hex(at["palettes"]), "cell": [8, 8],
                                                          "origin": [-4, -8]}},
                 "template": {"opd": "x/p.opd", "csr": "x/f.csr", "col": "x/c.col"},
                 "sprites": [{"opd": "p_t.opd", "pages": "f_t", "col": "c_t.col", "to": "package:data/t/",
                              "pack": "rows", "palettes": [{"src": "s", "index": 1}],
                              "frames": [{"src": "s", "anim": 0, "step": 0}, {"src": "c", "frame": 1}]}]}
            pp = romart.parse(p)
            check(romart.rom_spec(pp)["capability"] == ("hodis-convert" if game == "hodis" else "aos-convert") and
                  romart.rom_spec(pp)["inputs"] == (romart.range_key(0, ga.ROM_SIZE),),
                  "%s: rom-sprite's capability and input (the whole ROM)" % code)
            srcs = romart._open_sources(pp["sources"], Files(b), {}, code)
            x, y, w, h, px = srcs["s"].image(1)
            check((x, y, w, h) == (0, 0, 8, 8) and px[:8] == [2] * 8 and px[-8:] == [3] * 8, "%s: frame 1 drawn" % code)
            x, y, w, h, px = srcs["s"].image(0)
            check((x, y, w, h) == (-8, -8, 16, 8) and px[8:16] == [3] * 8 and px[0:8] == [1] * 8,
                  "%s: frame 0, its second part flipped vertically" % code)
            x, y, w, h, px = srcs["s"].image(0, flips=False)
            check(px[8:16] == [2] * 8, "%s: flips false keeps the tile as stored" % code)
            x, y, w, h, px = srcs["c"].image(1)
            check((x, y, w, h) == (-4, -8, 8, 8) and px[0] == 2, "%s: gba-cells: cell 1 at its origin" % code)
            refused(lambda: srcs["c"].image(32), ["no page 1"], "%s: gba-cells: a cell past the pages" % code)
            check(srcs["s"].palette(1)[1] == (1, 0, 0), "%s: a source's palette" % code)
            if game == "hodis":
                q = json.loads(json.dumps(p))
                del q["sources"]["s"]["anims"]
                s2 = romart._open_sources(romart.parse(q)["sources"], Files(b), {}, code)
                refused(lambda: s2["s"].anim_frame(0, 0), ["no animations"], "HoD: anim/step without an anims list")
            # parse refusals
            for bad, words in ((dict(src, pages=["0x10"]), ["one of them"]),
                               ({k: v for k, v in src.items() if k != "palettes"}, ["needs palettes"]),
                               (dict(src, anims={"at": 0, "count": 0}), ["count 1 to"]),
                               ({"format": "gba-cells", "pages": [1], "palettes": 1, "cell": [12, 8]}, ["multiples of 8"]),
                               ({"format": "gba-cells", "pages": [1], "palettes": 1, "cell": [48, 8]}, ["dividing 128"]),
                               ({"format": "cotm-sheet", "parts": 0, "script": 8, "tiles": 0, "tiles_size": 32,
                                 "palette": 0}, ["format is"])):
                q = json.loads(json.dumps(p))
                q["sources"]["s"] = bad
                q["sprites"][0]["frames"] = [{"src": "s", "frame": 0}]
                refused(lambda: romart.parse(q), words, "%s: source %s" % (code, sorted(bad)), romart.RomArtError)
            # rom-icon
            ic = {"rom": code, "sheet": "sub", "icons": [{"cell": 85, "pages": [hex(at["page"])],
                                                           "palettes": hex(at["palettes"]), "icon": 0, "palette": 0}]}
            ip = ii.parse(ic)
            check(resrecipes.rom_codes(ii.rom_spec(ip)) == heads(code) and ii.rom_spec(ip)["kind"] == "gba-rom",
                  "%s: rom-icon's ROM" % code)
            refused(lambda: ii.parse(dict(ic, icons=[dict(ic["icons"][0], icon=64)])), ["icon 0 to 63"],
                    "%s: rom-icon: an icon past its pages" % code, ii.IconError)
            refused(lambda: ii.parse(dict(ic, icons=[dict(ic["icons"][0], tiles=1)])), ["{cell, pages"],
                    "%s: rom-icon: CotM's keys on a %s recipe" % (code, game), ii.IconError)
            rows = ii.gba_icon(b, ii.parse(ic)["icons"][0], code)
            check(rows[0][0][3] == 255 and rows[0][8][3] == 255 and rows[8][0] == (0, 0, 0, 0),
                  "%s: rom-icon draws icon 0 (16x16 from the page's top left)" % code)
        # releases: refusals and the European ROMs
        rom, at = build_synthetic("ACHE", "hodis")
        ga.RELEASES["ACHE"]["sha1"] = hashlib.sha1(rom).hexdigest()
        refused(lambda: ga.release(bytes(rom[:-1] + b"\x01"), "ACHE"), ["not the unmodified", "Harmony of Dissonance"],
                "a modified ROM")
        refused(lambda: ga.release(bytes(fake_rom("BXKE", ga.DOUBLE_PACK_SIZE)), "ACHE"), [
            "Double Pack (USA), BXKE", "Harmony of Dissonance (USA) (ACHE)", "(ACHP)", "recipes of their own",
            "BXKE-ACH", "BXKE-A2C"], "the Double Pack, for a single release's HoD recipe")
        dp = fake_rom("BXKE", ga.DOUBLE_PACK_SIZE)
        refused(lambda: ga.release(bytes(dp), "BXKE-ACH"), ["not the unmodified", "Double Pack (USA): Harmony"],
                "a Double Pack recipe: the cart's SHA-1")
        ga.RELEASES["BXKE-ACH"]["sha1"] = hashlib.sha1(dp).hexdigest()
        check(ga.release(bytes(dp), "BXKE-ACH")[1] == "BXKE-ACH" and ga.spec_codes("BXKE-ACH") ==
              {"game_codes": ("BXKE",)} and ga.size("BXKE-A2C") == 16 << 20 and ga.codes("BXKE-ACH") == ("BXKE-ACH",),
              "a Double Pack recipe reads the 16 MB cart by its game code BXKE")
        refused(lambda: ga.release(bytes(dp[:ga.ROM_SIZE]), "BXKE-ACH"), ["not the 16 MB"],
                "a Double Pack recipe: an 8 MB file with the cart's code")
        refused(lambda: ga.release(bytes(fake_rom("BXKP", ga.DOUBLE_PACK_SIZE)), "BXKE-ACH"),
                ["Double Pack (Europe), BXKP", "this recipe reads", "(BXKE)"],
                "the European Double Pack for a USA Double Pack recipe")
        refused(lambda: ga.release(bytes(fake_rom("AAMJ")), "AAME"), ["Japan", "(AAME)", "(AAMP)"],
                "the Japanese CotM")
        refused(lambda: ga.release(bytes(fake_rom("A2CE")), "ACHE"), ["Aria of Sorrow (USA), A2CE", "this recipe reads"],
                "another game's ROM")
        refused(lambda: ga.release(bytes(fake_rom("ACHJ")), "ACHE"), ["Byakuya", "(ACHE)"],
                "the Japanese HoD for a USA recipe (another code: its own offsets)")
        eu = fake_rom("ACHP")
        eu[0x100000:0x104000] = rom[0x100000:0x104000]
        ga.RELEASES["ACHP"]["sha1"] = hashlib.sha1(eu).hexdigest()
        check(ga.release(bytes(eu), "ACHE")[1] == "ACHP" and
              ga.codes("ACHE") == ("ACHE", "ACHP", "ACHE-ADV", "ACHP-ADV") and heads("ACHE") == ("ACHE", "ACHP") and
              ga.codes("AAME") == ("AAME", "AAMP", "AAME-ADV", "AAMP-ADV") and heads("AAME") == ("AAME", "AAMP") and
              ga.codes("A2CE") == ("A2CE", "A2CE-ADV") and heads("A2CE") == ("A2CE",),
              "the European HoD and CotM ROMs run the USA code's recipes; Aria's releases each their own")
        ga.RELEASES["ACHP"]["differs"] = ((at["page"], at["page"] + 1),)
        src = {"format": "gba-sprite", "sprite": at["sprite"], "pages": [at["page"]], "palettes": at["palettes"]}
        sp = romart._source("s", src, "ACHE", False)
        refused(lambda: romart._GbaFrames(sp, bytes(eu), "hodis", "ACHP"), ["differs from", "share"],
                "a USA recipe's own offset where the European ROM differs")
        ga.RELEASES["ACHP"]["differs"] = ((0x163984, 0x163BB2),)
        sp = romart._GbaFrames(sp, bytes(eu), "hodis", "ACHP")
        check(sp.palette(0)[1] == (31, 0, 0), "elsewhere the European ROM reads as the USA one")
        cs = romart._source("c", {"format": "cotm-sheet", "parts": "0x10", "script": "0x20", "tiles": "0x454000",
                                  "tiles_size": 64, "palette": "0x453F00"}, "AAME", False)
        refused(lambda: romart._CotmFrames(cs, bytes(fake_rom("AAMP")), "AAMP"), ["the sheet's parts", "differs"],
                "a CotM sheet whose parts are in the European ROM's code")
    finally:
        ga.RELEASES.clear()
        ga.RELEASES.update(saved)
    # the shared plumbing
    for c in ("hodis-convert", "aos-convert"):
        check(c in hodmod.CAPABILITIES, "capability %s" % c)
    spec = {"sources": [{"id": "rom", "kind": "gba-rom", "required": True,
                         "accept": [{"id": "eu", "game_code": "AAMP"}]}],
            "files": [{"from": "rom", "get": {"offset": 0, "size": ga.ROM_SIZE}}]}
    p = resrecipes.parse("rom-sprite", {"rom": "AAME", "sources": {"w": {"format": "cotm-enemy", "enemy": 50}},
                                        "template": {"opd": "x/p.opd", "csr": "x/f.csr", "col": "x/c.col"},
                                        "sprites": [{"opd": "p_w.opd", "pages": "f_w", "col": "c_w.col",
                                                     "to": "package:data/w/", "pack": "rows",
                                                     "palettes": [{"src": "w", "index": 0}],
                                                     "frames": [{"src": "w", "frame": 0}]}]})
    check(resrecipes.source_of(spec, "rom-sprite", p) == "rom", "an AAME recipe takes a source accepting the European ROM")
    spec["sources"][0]["accept"][0]["game_code"] = "ACHE"
    check(resrecipes.source_of(spec, "rom-sprite", p) is None, "... but not one accepting another game")
    v = json.load(open(os.path.join(HERE, "rom_art", "cotm_voices.json"), encoding="utf-8"))
    for code, cap in (("A2CE", "aos-convert"), ("ACHJ", "hodis-convert")):
        sp = romsound.rom_spec(romsound.parse(dict(v, rom=code)))
        check(sp["capability"] == cap and resrecipes.rom_codes(sp) == heads(code), "rom-sound: %s's m4a songs" % code)
    d = dumps.GbaRom(data=bytes(fake_rom("A2CJ")))
    check(d.label == "a GBA ROM (Castlevania: Akatsuki no Minuet (Japan), A2CJ)", "a dump's label names the release")
    d = dumps.GbaRom(data=bytes(fake_rom("BXKP")))
    check("Double Pack (Europe), BXKP" in d.label, "the Double Pack by name")


# ------------------------------------------------------------------------------------------------ real dumps

ZIPS = {"AAME": "Castlevania - Circle of the Moon (USA).zip", "AAMP": "Castlevania (Europe).zip",
        "ACHE": "Castlevania - Harmony of Dissonance (USA).zip", "ACHP": "Castlevania - Harmony of Dissonance (Europe).zip",
        "ACHJ": "Castlevania - Byakuya no Concerto (Japan).zip", "A2CE": "Castlevania - Aria of Sorrow (USA).zip",
        "A2CP": "Castlevania - Aria of Sorrow (Europe) (En,Fr,De).zip",
        "A2CJ": "Castlevania - Akatsuki no Minuet (Japan).zip", "BXKE": "Castlevania Double Pack (USA).zip",
        "BXKP": "Castlevania Double Pack (Europe) (En,Fr,De).zip"}


def heads(code):
    """The header game codes of the releases a recipe for code reads (a rom_spec's game_codes)."""
    return tuple(dict.fromkeys(ga.header(k) for k in ga.codes(code)))


def load_rom(code):
    path = os.path.join(REPO, ZIPS[code])
    if not os.path.isfile(path):
        return None
    with zipfile.ZipFile(path) as z:
        return z.read(next(n for n in z.namelist() if n.lower().endswith(".gba")))


def game_reader():
    exe = os.path.join(GAME, "harmonyrecomp.exe")
    if not os.path.isfile(exe):
        return None
    from hodlib import gamepaths
    content = os.path.join(GAME, "user", "0000000000000000", gamepaths.TITLE_ID, "00000002")
    stack = hodmod.Stack(hodmod.exe_game_data(exe), None, content)

    def read(rel):
        rel = rel.replace("\\", "/").lower()
        return stack.original(rel if rel.startswith("dlc:") else "data/" + rel)
    return read


def real():
    print("-- the real dumps")
    roms = {c: load_rom(c) for c in ZIPS}
    have = sorted(c for c, r in roms.items() if r)
    print("     dumps here: %s" % ", ".join(have))
    for c in ga.RELEASES:
        if roms.get(ga.header(c)) and not ga.RELEASES[c].get("collection"):
            check(hashlib.sha1(roms[ga.header(c)]).hexdigest() == ga.pin(c), "%s: the pinned SHA-1" % c)
    if roms["BXKE"]:
        refused(lambda: ga.release(roms["BXKE"], "ACHE"), ["Double Pack", "BXKE-ACH"],
                "the real Double Pack (USA) for a single release's recipe")
    read = game_reader()
    if read is None:
        print("skip  the recipes' runs (no dev game: the template and the icon sheet)")
        return
    ex = json.load(open(EXAMPLES, encoding="utf-8"))
    sheet = read("gimmick/icon/icon00_sub.dds")
    check(all(ii.cell_is_empty(sheet, c) for c in (85, 86, 87)), "the game's sub sheet: cells 85-87 free")
    made = {}
    for kind, runs in (("rom-sprite", ex["rom-sprite"]), ("rom-icon", ex["rom-icon"])):
        for name, params in sorted(runs.items()):
            code = params["rom"]
            for on in ga.codes(code):
                if not roms.get(ga.header(on)):
                    print("skip  %s on %s (no dump)" % (name, on))
                    continue
                p = resrecipes.parse(kind, params)
                out = resrecipes.run(kind, p, Files(roms[ga.header(on)]), read)
                made[(name[:-len(code) - 1], on)] = out
                check(bool(out) and all(out.values()), "%s on %s: %s" % (name, on, ", ".join(
                    "%s %d bytes" % (n, len(b)) for n, b in sorted(out.items()))))
    # every release draws the same files as the USA one
    hod, aos = ("ACHE", "ACHP", "ACHJ", "BXKE-ACH", "BXKP-ACH"), ("A2CE", "A2CP", "A2CJ", "BXKE-A2C", "BXKP-A2C")
    for base, others in (("juste", hod), ("soma", aos), ("fire-book", hod), ("short-sword", aos)):
        outs = [made[(base, c)] for c in others if (base, c) in made]
        if len(outs) > 1:
            check(all(o == outs[0] for o in outs), "%s: the same bytes from %s" % (base, ", ".join(
                c for c in others if (base, c) in made)))
    for name in ("fire-book", "short-sword"):
        k = next(((n, c) for (n, c) in made if n == name), None)
        if k:
            cell = 85 if name == "fire-book" else 86
            px = ii.cell_pixels(made[k]["icon00_sub.dds"], cell)
            n = sum(1 for v in px if v & 0x8000)
            check(n > 20, "%s: cell %d drawn (%d pixels)" % (name, cell, n))
    # Circle of the Moon: the European ROM runs the USA recipes
    if roms["AAME"] and roms["AAMP"]:
        worm = romart.parse(json.load(open(os.path.join(HERE, "rom_art", "cotm_worm.json"), encoding="utf-8")))
        check(romart.run(worm, Files(roms["AAMP"]), read) == romart.run(worm, Files(roms["AAME"]), read),
              "the Poison Worm (cotm_worm.json: an enemy and a sheet) from the European ROM: the USA ROM's bytes")
        card = {"rom": "AAME", "sheet": "sub", "icons": [{"cell": 80, "parts": "0x454140", "tiles": "0x4548A4",
                                                          "tiles_size": 7104, "tile_base": 768, "palette": "0x453EC0"}]}
        p = resrecipes.parse("rom-icon", card)
        check(resrecipes.run("rom-icon", p, Files(roms["AAMP"]), read) ==
              resrecipes.run("rom-icon", p, Files(roms["AAME"]), read),
              "Nathan's card icon from the European ROM: the USA ROM's bytes")
        same = 0
        for e in range(0, 128):
            try:
                u = romart._CotmFrames({"format": "cotm-enemy", "enemy": e}, roms["AAME"], "AAME")
            except Exception:  # noqa: BLE001  (an index with no enemy)
                continue
            v = romart._CotmFrames({"format": "cotm-enemy", "enemy": e}, roms["AAMP"], "AAMP")
            def img(src, k):
                try:
                    return src.image(k)
                except Exception as e:  # noqa: BLE001  (a frame neither release can draw: the same refusal)
                    return str(e)
            same += all(img(u, k) == img(v, k) for k in range(len(u.frames))) and u.pals == v.pals
        check(same > 100, "cotm-enemy: %d enemies read the same from the European ROM" % same)
        refused(lambda: romart._CotmFrames(romart._source("c", {
            "format": "cotm-sheet", "parts": "0x636600", "script": "0x636700", "tiles": "0x4548A4", "tiles_size": 64,
            "palette": "0x453EC0"}, "AAME", False), roms["AAMP"], "AAMP"), ["differs"],
            "a sheet in the European ROM's moved text")
        v = romsound.parse(json.load(open(os.path.join(HERE, "rom_art", "cotm_voices.json"), encoding="utf-8")))
        first = next(iter(v["sounds"]))
        one = dict(v, sounds={first: v["sounds"][first]})
        check(romsound._m4a_clip(roms["AAMP"], one["sounds"][first], one, __import__("hodlib.gba_m4a").gba_m4a.find_engine(
            roms["AAMP"])) == romsound._m4a_clip(roms["AAME"], one["sounds"][first], one,
                                                  __import__("hodlib.gba_m4a").gba_m4a.find_engine(roms["AAME"])),
              "an m4a song from the European CotM ROM: the USA ROM's samples")


if __name__ == "__main__":
    synthetic()
    real()
    print("\n%s" % ("all passed" if not FAILS else "%d FAILED" % len(FAILS)))
    sys.exit(1 if FAILS else 0)
