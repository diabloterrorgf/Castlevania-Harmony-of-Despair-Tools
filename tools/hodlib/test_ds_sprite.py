"""Checks for rom-sprite's ds-sprite source (Dawn of Sorrow, Portrait of Ruin, Order of Ecclesia: hodlib/romart.py
_DsSprite, docs/research/ROM_ART_RECIPES.md section 12), the NDS dump's ftc/ code files (hodlib/dumps.NdsRom) and
the two new ROMs' capabilities (rom-sprite, rom-sound).

  python tools/hodlib/test_ds_sprite.py

Synthetic: a tiny NDS ROM with an arm9, two overlays, an so/ sprite file and 128 / 256 pages; the same sprite in a
file and in RAM (and behind a pointer) gives the same frames; what a recipe can't name is refused.
Golden (the player's own files, read only; skipped when absent): on the Order of Ecclesia (USA) zip in the checkout's
root, ds-sprite reads Refectio's and Arma Custos' so/ files exactly as ooe-sprite does (with the dev game: the whole
arma_custos.json run gives the same files byte for byte), the common sprite kept in the arm9 (RAM) draws its candle
and money bag, and tools/ds_sprite_info.py finds Shanoa's sprite, 29 pages and palette list.
Releases (always): ds_sprite_info's table picks Portrait of Ruin Japan's addresses by revision and refuses an unknown
one; every release it reads is in both ROM tables. With the dumps in the root (each skipped when absent): Dawn of
Sorrow Japan Rev 1, Portrait of Ruin Japan Rev 0 and Rev 1, Order of Ecclesia Japan and Korea read a player exactly as
the USA release does (2026-12-04: every player of every release was compared, ROM_ART_RECIPES.md section 12).
"""
import copy
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
REPO = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
sys.path.insert(0, HERE)
from hodlib import dumps, resrecipes, romart, romsound  # noqa: E402
import test_resources  # noqa: E402

FAILS = []
OOE_ZIP = os.path.join(REPO, "Castlevania - Order of Ecclesia (USA) (En,Fr).zip")
ARM9_RAM, OVL3_RAM = 0x02000000, 0x02200000


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def refused(fn, part, what):
    try:
        fn()
    except (romart.RomArtError, resrecipes.RecipeError, dumps.DumpError) as e:
        check(part in str(e), "%s (%s)" % (what, e))
        return
    check(False, what + ": not refused")


# ------------------------------------------------------------------------------------------------ a synthetic ROM
# Two frames: frame 0 one 8x4 part on page 0 (128 wide), frame 1 two parts on page 1 (the 256-wide file), the
# second x-flipped; one animation [1, 0].
PARTS = [[(-4, -4, 8, 0, 8, 4, 0, 0, 2, 0)], [(0, 0, 200, 250, 4, 2, 1, 0, 0, 0), (4, 0, 0, 0, 4, 2, 1, 2, 0, 0)]]


def sprite_file():
    parts = b"".join(struct.pack("<hhHHHHBBBB", *p) for fr in PARTS for p in fr)
    frames = struct.pack("<HBBII", 0, 0, 1, 0, 0) + struct.pack("<HBBII", 0, 0, 2, 0, 16)
    delays = struct.pack("<HHI", 1, 5, 0) + struct.pack("<HHI", 0, 7, 0)
    anims = struct.pack("<II", 2, 0)
    at = 0x2C
    p_at, f_at = at, at + len(parts)
    d_at = f_at + len(frames)
    a_at = d_at + len(delays)
    end = a_at + len(anims)
    head = struct.pack("<11I", romart.DS_MAGIC, p_at, f_at, f_at, d_at, a_at, 0, 0, end, 2, 1)
    return head + parts + frames + delays + anims


def ram_sprite(base):
    """The same sprite as kept in the code at RAM base: header, frames, parts, anims, delays by RAM address."""
    parts_at = base + 12
    parts = b"".join(struct.pack("<hhHHHHBBBB", *p) for fr in PARTS for p in fr)
    frames_at = parts_at + len(parts)
    frames = struct.pack("<HBBII", 0, 0, 1, 0, parts_at) + struct.pack("<HBBII", 0, 0, 2, 0, parts_at + 16)
    delays_at = frames_at + len(frames)
    delays = struct.pack("<HHI", 1, 5, 0) + struct.pack("<HHI", 0, 7, 0)
    anims_at = delays_at + len(delays)
    anims = struct.pack("<II", 2, delays_at)
    return struct.pack("<HHII", 2, 1, frames_at, anims_at) + parts + frames + delays + anims


def pal_list(rows):
    return bytes((0, 1, rows, 0)) + b"".join(struct.pack("<16H", *[(r * 16 + c) & 0x7FFF for c in range(16)])
                                             for r in range(rows))


def page(w, seed):
    return bytes((seed + i * 7) & 0xFF for i in range(w * w // 2))


def make_rom(game_code="ACVE"):
    ovl3 = bytearray(0x400)
    spr = ram_sprite(OVL3_RAM + 0x100)
    ovl3[0x100:0x100 + len(spr)] = spr
    struct.pack_into("<I", ovl3, 0x10, OVL3_RAM + 0x100)    # (a table's field: the sprite's address)
    struct.pack_into("<I", ovl3, 0x14, ARM9_RAM + 0x80)     # (the palette list's)
    struct.pack_into("<I", ovl3, 0x18, 0x0230000)           # (not a RAM address)
    struct.pack_into("<I", ovl3, 0x1C, 0x02300000)          # (RAM, but in no listed code)
    arm9 = bytearray(0x200)
    pl = pal_list(3)
    arm9[0x80:0x80 + len(pl)] = pl
    files = {"so/p_t.dat": sprite_file(), "sc/f_a.dat": page(128, 1), "sc/f_b.dat": page(256, 2),
             "sc/f_c.dat": bytes(0x4000), "sc/f_d.dat": bytes(100), "ovl/o3": bytes(ovl3), "ovl/o4": bytes(64),
             "ovl/o5": bytes(0x100)}
    rom = bytearray(test_resources.nds_rom(files, game_code))
    d = dumps.NdsRom(data=bytes(rom))
    fid = {n: d.files[n] for n in ("ovl/o3", "ovl/o4", "ovl/o5")}
    # arm9 and the overlay table after the files
    a9_off = len(rom)
    rom += arm9
    y9 = struct.pack("<8I", 3, OVL3_RAM, len(ovl3), 0, 0, 0, fid["ovl/o3"], 0) + \
        struct.pack("<8I", 4, 0x02210000, 64, 0, 0, 0, fid["ovl/o4"], 0x01000000 | 64) + \
        struct.pack("<8I", 5, OVL3_RAM + 0x80, 0x100, 0, 0, 0, fid["ovl/o5"], 0)
    y9_off = len(rom)
    rom += y9
    struct.pack_into("<IIII", rom, 0x20, a9_off, ARM9_RAM, ARM9_RAM, len(arm9))
    struct.pack_into("<II", rom, 0x50, y9_off, len(y9))
    return dumps.NdsRom(data=bytes(rom)), files, bytes(ovl3), bytes(arm9), y9


def params(src, code="ACVE", frames=None):
    return {"rom": code, "sources": {"s": src},
            "template": {"opd": "opd/a.opd", "csr": "opd/a.csr", "col": "opd/a.col"},
            "sprites": [{"opd": "p_x.opd", "col": "c_x.col", "pages": "f_x", "to": "package:data/x/",
                         "palettes": [{"src": "s"}],
                         "frames": frames or [{"src": "s", "frame": 0}, {"src": "s", "anim": 0, "step": 0}]}]}


FILE_SRC = {"format": "ds-sprite", "sprite": "so/p_t.dat", "pages": ["sc/f_a.dat", "sc/f_b.dat"],
            "palettes": {"ram": "0x02000080"}, "code": ["arm9"]}
RAM_SRC = {"format": "ds-sprite", "sprite": {"ram": "0x02200100"}, "pages": ["sc/f_a.dat", "sc/f_b.dat"],
           "palettes": {"ptr": "0x02200014"}, "code": ["arm9", 3]}
PTR_SRC = dict(RAM_SRC, sprite={"ptr": "0x02200010"})


def expected(files, n):
    """Frame n's pixels worked out apart from the reader: (x, y, w, h, px)."""
    a = [v for b in files["sc/f_a.dat"] for v in (b & 15, b >> 4)]
    b = [v for b in files["sc/f_b.dat"] for v in (b & 15, b >> 4)]
    if n == 0:
        return (-4, -4, 8, 4, [a[(0 + r) * 128 + 8 + c] for r in range(4) for c in range(8)])
    left = [b[(250 + r) * 256 + 200 + c] for r in range(2) for c in range(4)]
    right = [b[r * 256 + 3 - c] for r in range(2) for c in range(4)]   # (x-flipped)
    return (0, 0, 8, 2, [left[r * 4 + c] if c < 4 else right[r * 4 + c - 4] for r in range(2) for c in range(8)])


def synthetic():
    print("-- synthetic")
    d, files, ovl3, arm9, y9 = make_rom()
    check(d.read_file("ftc/arm9.bin") == arm9 and d.read_file("ftc/arm9_overlay_table.bin") == y9 and
          d.read_file("ftc/overlay9_3") == ovl3 and d.read_file("FTC/Overlay9_3") == ovl3,
          "dumps: ftc/arm9.bin, arm9_overlay_table.bin and overlay9_<id> read (any case)")
    refused(lambda: d.read_file("ftc/overlay9_9"), "not in the ROM", "dumps: an overlay the table lacks")
    check(d.read_file("so/p_t.dat") == files["so/p_t.dat"], "dumps: named files as before")
    rom = resrecipes.RomFiles(d)
    for name, src in (("file", FILE_SRC), ("ram", RAM_SRC), ("ptr", PTR_SRC)):
        p = romart.parse(params(src))
        check(romart.parse(copy.deepcopy(p)) == p, "%s: normalised params parse again" % name)
        r = romart._DsSprite(p["sources"]["s"], rom)
        check(r.nframes == 2 and r.nanims == 1, "%s: 2 frames, 1 animation" % name)
        check(r.image(0) == expected(files, 0) and r.image(1) == expected(files, 1),
              "%s: frames 0 (a 128 page) and 1 (a 256 page, page number 1, x flip) as worked out apart" % name)
        check(r.anim_frame(0, 0) == 1 and r.anim_frame(0, 1) == 0, "%s: animation 0 is frames 1, 0" % name)
        check(r.palette(2)[5] == (5, 1, 0) and len(r.palette(0)) == 16, "%s: palette 2 colour 5 from the list" % name)
        refused(lambda: r.palette(3), "no palette 3 (the list has 3)", "%s: a palette past the list" % name)
        refused(lambda: r.anim_frame(0, 2), "has 2 steps", "%s: a step past the animation" % name)
        refused(lambda: r.anim_frame(1, 0), "no animation 1", "%s: an animation past the sprite" % name)
    p = romart.parse(params(RAM_SRC))
    sp = romart.rom_spec(p)
    check(sp == {"kind": "nds-rom", "game_code": "ACVE", "fallback": False, "capability": "dos-convert",
                 "inputs": ("sc/f_a.dat", "sc/f_b.dat", romart.NDS_HEADER, "ftc/arm9.bin",
                            "ftc/arm9_overlay_table.bin", "ftc/overlay9_3")},
          "rom_spec: pages, the header, arm9, the overlay table and overlay 3; dos-convert")
    check(romart.rom_spec(romart.parse(params(FILE_SRC, "ACBE")))["inputs"] ==
          ("so/p_t.dat", "sc/f_a.dat", "sc/f_b.dat", romart.NDS_HEADER, "ftc/arm9.bin") and
          romart.rom_spec(romart.parse(params(FILE_SRC, "ACBE")))["capability"] == "por-convert",
          "rom_spec: an so/ file and arm9 palettes; Portrait of Ruin is por-convert")
    check(romart.rom_spec(romart.parse(params(FILE_SRC, "YR9E")))["capability"] == "ooe-convert",
          "ds-sprite on Order of Ecclesia: ooe-convert")
    rp = resrecipes.parse("rom-sprite", params(RAM_SRC))
    check(resrecipes.capability("rom-sprite", rp) == "dos-convert" and
          resrecipes.source_kind("rom-sprite", rp) == "nds-rom" and
          "ftc/overlay9_3" in resrecipes.inputs("rom-sprite", rp), "resrecipes: capability, kind, inputs")
    # refusals
    bad = [
        (dict(FILE_SRC, code=[]), "only then", "palettes by ram with no code"),
        ({k: v for k, v in RAM_SRC.items() if k != "code"}, "only then", "a RAM sprite with no code"),
        (dict(FILE_SRC, palettes={"at": 16, "size": 36, "skip": 4}), "only then", "code with nothing in RAM"),
        (dict(RAM_SRC, sprite={"ram": "0x01FFFFFF"}), "a RAM address", "an address below main RAM"),
        (dict(RAM_SRC, sprite={"ram": 0x02400000}), "a RAM address", "an address past main RAM"),
        (dict(RAM_SRC, sprite={"ram": 1, "ptr": 2}), "{ram} or {ptr}", "ram and ptr together"),
        (dict(RAM_SRC, code=["arm9", "arm9"]), "each once", "arm9 twice"),
        (dict(RAM_SRC, code=["arm7"]), "overlay numbers", "an unknown code name"),
        (dict(RAM_SRC, pages=[]), "pages, 1 to 64", "no pages"),
        (dict(RAM_SRC, pages=["sc/f_a.dat", "SC/F_A.DAT"]), "a page twice", "a page twice"),
        (dict(RAM_SRC, pages=["../x.dat"]), "a path", "a page outside the ROM's folders"),
        (dict(FILE_SRC, texture="sc/f_a.dat"), "unknown key", "ooe-sprite's texture key"),
    ]
    for src, part, what in bad:
        refused(lambda src=src: romart.parse(params(src)), part, "refused: " + what)
    refused(lambda: romart.parse(params(dict(FILE_SRC, format="ooe-sprite"), "ACVE")), "format is ds-sprite",
            "ooe-sprite on Dawn of Sorrow")
    refused(lambda: romart.parse(params(FILE_SRC, "ACVZ")), "rom is a game code", "an unknown game code")

    def reader(src):
        return romart._DsSprite(romart.parse(params(src))["sources"]["s"], rom)
    refused(lambda: reader(dict(RAM_SRC, code=["arm9", 4])), "overlay 4 is compressed", "a compressed overlay")
    refused(lambda: reader(dict(RAM_SRC, code=["arm9", 3, 5])), "share RAM", "two overlays on the same RAM")
    refused(lambda: reader(dict(RAM_SRC, code=["arm9", 9])), "no overlay 9", "an overlay the ROM lacks")
    refused(lambda: reader(dict(RAM_SRC, sprite={"ptr": "0x02200018"})), "not a RAM address", "a pointer to no RAM")
    refused(lambda: reader(dict(RAM_SRC, sprite={"ptr": "0x0220001C"})), "in none of the code",
            "a pointer outside the listed code")
    refused(lambda: reader(dict(RAM_SRC, sprite={"ram": "0x02300000"})), "not in the code",
            "a sprite outside the listed code")
    refused(lambda: reader(dict(RAM_SRC, pages=["sc/f_c.dat"])), "8-bit", "an 8-bit page")
    refused(lambda: reader(dict(RAM_SRC, pages=["sc/f_d.dat"])), "not a page", "a file of no page size")
    refused(lambda: reader(dict(FILE_SRC, sprite="sc/f_a.dat")), "not a sprite file", "a page as the sprite")
    refused(lambda: reader(dict(RAM_SRC, pages=["sc/f_a.dat"])).image(1), "page 1, which the source's pages",
            "a part on a page the source lacks")
    refused(lambda: reader(dict(RAM_SRC, pages=["sc/f_b.dat", "sc/f_a.dat"])).image(1), "page 1, which",
            "pages in the wrong order: a 256 page first takes page numbers 0 to 3")
    # rom-sound: the two ROMs take the SDAT formats
    for code, cap in (("ACVE", "dos-convert"), ("ACBE", "por-convert")):
        sp = romsound.parse({"rom": code, "sounds": {"w": {"format": "sdat-wave", "sdat": "sound/sound_data.sdat",
                                                            "swar": "WAVE_X", "wave": 1}},
                             "banks": [{"name": "VX_T", "to": "package:data/sound/",
                                        "cues": [{"name": "VX_T_W", "sound": "w"}]}]})
        check(romsound.rom_spec(sp)["capability"] == cap and romsound.rom_spec(sp)["game_code"] == code,
              "rom-sound %s: sdat-wave, %s" % (code, cap))
    from hodlib import hodmod
    check("dos-convert" in hodmod.CAPABILITIES and "por-convert" in hodmod.CAPABILITIES,
          "hodmod: dos-convert and por-convert are capabilities a mod can need")


# ------------------------------------------------------------------------------------------------ golden (OoE)
def golden():
    print("-- golden: Order of Ecclesia (USA)")
    if not os.path.isfile(OOE_ZIP):
        print("skip: the Order of Ecclesia (USA) zip is not here (%s)" % OOE_ZIP)
        return
    d = dumps.open_dump(OOE_ZIP, "nds-rom")
    rom = resrecipes.RomFiles(d)
    check(len(rom.read_file("ftc/arm9_overlay_table.bin")) % 32 == 0 and
          len(rom.read_file("ftc/overlay9_22")) == 0x93440, "ftc files: the overlay table, overlay 22")
    for n, at in (("05", 0xDA01C), ("09", 0xDA14C)):
        pal = {"at": at, "size": 68, "skip": 4}
        o = romart._OoeSprite({"sprite": "so/p_rbc%s.dat" % n, "texture": "sc2/f_rbc%s.dat" % n, "palettes": pal}, rom)
        s = romart._DsSprite({"sprite": "so/p_rbc%s.dat" % n, "pages": ["sc2/f_rbc%s.dat" % n], "palettes": pal}, rom)
        check(o.nframes == s.nframes and all(o.image(i, f) == s.image(i, f) for i in range(o.nframes)
                                             for f in (True, False)) and
              all(o.anim_frame(a, 0) == s.anim_frame(a, 0) for a in range(s.nanims)) and
              o.palette(1) == s.palette(1), "p_rbc%s: ds-sprite reads the so/ file as ooe-sprite does" % n)
    bad = 0
    for p in [p for p in d.files if p.startswith("so/")]:
        s = romart._DsSprite({"sprite": p, "pages": ["sc/f_com00.dat"]}, rom)
        bad += sum(1 for i in range(s.nframes) if len(s.parts(i)) > romart.MAX_PARTS)
    check(bad == 0, "every so/ file of the ROM: header and every frame's parts read")
    common = {"format": "ds-sprite", "sprite": {"ram": "0x020C4E24"}, "palettes": {"ram": "0x020C8E50"},
              "code": ["arm9"], "pages": ["sc/f_com0%d.dat" % k for k in range(5)] + ["sc/f_com05_u.dat",
                                                                                     "sc/f_com06.dat", "sc/f_com07.dat"]}
    c = romart._DsSprite(romart.parse(params(common, "YR9E"))["sources"]["s"], rom)
    candle, bag = c.image(0xDB), c.image(0xEF)
    check(c.nframes == 407 and c.nanims == 56 and len(c.parts(0xDB)) == 3 and candle[2:4] == (17, 23) and
          bag[2:4] == (16, 16), "the common sprite in the arm9 (RAM): 407 frames, the candle 17x23, the bag 16x16")
    check(c.palette(13)[1] != c.palette(0)[1], "the common palette list: 13 is not 0")
    import ds_sprite_info as info
    r = info.Rom(OOE_ZIP)
    e = r.game["players"]["shanoa"]
    src = info.source(r, r.u32(e + 4), r.u32(e + 8), r.pages(r.u32(e)))
    check(src["sprite"] == "so/p_rplay.dat" and len(src["pages"]) == 29 and src["pages"][0] == "sc2/f_rplay00.dat"
          and src["palettes"] == {"ram": "0x020D6C70"} and src["code"] == ["arm9"],
          "ds_sprite_info: Shanoa's so/ file, 29 pages, the palette list in the arm9")
    sh = romart._DsSprite(romart._ds_source(src, "shanoa", 0x7FFFFFFF), rom)
    check(sh.nframes == 316 and sh.image(305)[2] > 16, "Shanoa: 316 frames, frame 305 drawn")
    # the helper's --recipe fragment: a resources block that takes every input, in a hodmod that parses
    import json
    import tempfile
    from hodlib import hodmod, resources
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "frag.json")
        info.main([OOE_ZIP, "--player", "shanoa", "--anim", "3", "--recipe", out, "--name", "shnx"])
        with open(out, encoding="utf-8") as f:
            frag = json.load(f)
    spec = resources.parse(frag["resources"])
    (target, mk), = frag["make"].items()
    rp = resrecipes.parse("rom-sprite", mk["params"])
    check(resrecipes.source_of(spec, "rom-sprite", rp) == "rom" and
          len(spec["files"]) == len(resrecipes.inputs("rom-sprite", rp)),
          "--recipe: the resources block takes every input the recipe reads (%d files)" % len(spec["files"]))
    m = {"format": "hodmod", "format_version": 1, "id": "test-ds-art", "uuid": "6e0f5d52-3a4c-4d2f-8b6a-1d9a0c7b4e31",
         "version": 1, "title": "Test", "summary": "Test.", "author": "test", "online": "safe",
         "needs": ["resources", "packages", "ooe-convert"], "resources": frag["resources"],
         "packages": [{"id": "ex-ds-art", "uuid": "6e0f5d52-3a4c-4d2f-8b6a-1d9a0c7b4e32", "title": "Test art",
                       "built_package": 17, "make": frag["make"]}]}
    try:
        hodmod.parse_manifest(m)
        check(True, "--recipe: the fragment in a hodmod (resources, packages, ooe-convert) parses")
    except Exception as e:   # noqa: BLE001 (a test: say what was refused)
        check(False, "--recipe: the fragment in a hodmod parses (%s)" % e)
    globals()["FRAG"] = (rp, rom)
    # the whole run, with the dev game's container: arma_custos.json as ds-sprite gives the same files
    import test_romart
    read = test_romart.game_reader()
    if read is None:
        print("skip: the dev Wrexxial game is not here: the whole-run check needs its rbc08 files")
        return
    p = test_romart.load("arma_custos.json")
    q = copy.deepcopy(p)
    s = q["sources"]["acx"]
    q["sources"]["acx"] = {"format": "ds-sprite", "sprite": s["sprite"], "pages": [s["texture"]],
                           "palettes": s["palettes"]}
    a, b = romart.run(romart.parse(p), rom, read), romart.run(romart.parse(q), rom, read)
    check(a and a == b, "arma_custos.json with a ds-sprite source: the same %d files byte for byte" % len(a))
    rp, _ = FRAG
    outs = resrecipes.run("rom-sprite", rp, rom, read)
    check(sorted(outs) == ["c_shnx.col", "f_shnx.csr", "p_shnx.opd"] or
          (len(outs) >= 3 and "p_shnx.opd" in outs), "--recipe: the run makes Shanoa's sprite (%s)" % ", ".join(
              sorted(outs)))


RELEASE_ZIPS = [   # (the USA zip, another release's zip, a player: the player's own dumps in the checkout's root)
    ("Castlevania - Dawn of Sorrow (USA).zip", "Akumajou Dracula - Sougetsu no Juujika (Japan) (Rev 1).zip", "soma"),
    ("Castlevania - Portrait of Ruin (USA).zip", "Akumajou Dracula - Gallery of Labyrinth (Japan).zip", "jonathan"),
    ("Castlevania - Portrait of Ruin (USA).zip", "Akumajou Dracula - Gallery of Labyrinth (Japan) (Rev 1).zip",
     "jonathan"),
    ("Castlevania - Order of Ecclesia (USA) (En,Fr).zip", "Akumajou Dracula - Ubawareta Kokuin (Japan).zip", "shanoa"),
    ("Castlevania - Order of Ecclesia (USA) (En,Fr).zip", "Castlevania - Order of Ecclesia (Korea).zip", "shanoa"),
]


def releases():
    """ds_sprite_info's release table: the right revision's addresses or a refusal; the ROM tables know every code;
    with the dumps there, each Japanese / Korean release's player reads as the USA one's (frames, pages, palettes)."""
    import ds_sprite_info as info
    check(info.game("ACBJ", 0)["players"]["jonathan"] == 0x0221E834 and
          info.game("ACBJ", 1)["players"]["jonathan"] == 0x02217F1C and info.game("ACVJ", 0) is None and
          info.game("YR9J", 0)["overlays"] == (21,) and info.game("XXXX", 0) is None,
          "ds_sprite_info.game: Portrait of Ruin Japan by revision, an unknown revision or code is None")
    check(info.game("ACBE", 0)["players"]["richter"] == 0x0221E954 and
          info.game("ACBE", 0)["players"]["old-axe-armor"] == 0x0221EA04, "Portrait of Ruin USA: Richter's entry at "
          "the table's stride (0x0221E954), the others as DSVEdit's")
    check(all(c in romart.ROMS and c in romsound.ROMS and romart.ROMS[c]["capability"] ==
              romart.ROMS[c[:3] + "E"]["capability"] for c in info.RELEASES),
          "every release the helper reads is in romart.ROMS and romsound.ROMS, with its USA game's capability")
    for us_zip, other_zip, player in RELEASE_ZIPS:
        a, b = os.path.join(REPO, us_zip), os.path.join(REPO, other_zip)
        if not (os.path.exists(a) and os.path.exists(b)):
            print("skip: %s or its USA release is not in the checkout's root" % other_zip)
            continue
        ra, rb = info.Rom(a), info.Rom(b)
        sa, sb = [info.source(r, *(lambda e: (
            r.u32(e + 4) if r.u32(e + 4) in r.assets or r.where(r.u32(e + 4)) is not None else
            r.asset_list[struct.unpack("<H", r.mem.read(e + 0x12, 2))[0]], r.u32(e + 8), r.pages(r.u32(e))))(
                r.game["players"][player])) for r in (ra, rb)]
        da, db = [romart._DsSprite(romart._ds_source(s, player, 0x7FFFFFFF), r.files) for s, r in ((sa, ra), (sb, rb))]
        check(sa["pages"] == sb["pages"] and sa["palettes"] != sb["palettes"] and da.nframes == db.nframes and
              da.nanims == db.nanims and all(da.image(n) == db.image(n) for n in range(0, da.nframes, 7)) and
              da.palette(0) == db.palette(0),
              "%s (%s Rev %d): %s reads as the USA one's (%d frames, the same pages and palette, its own palette "
              "address %s)" % (other_zip, rb.code, rb.revision, player, db.nframes, sb["palettes"]["ram"]))


def main():
    synthetic()
    golden()
    releases()
    print("\n%d failed" % len(FAILS) if FAILS else "\nall passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
