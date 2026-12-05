"""Checks for the NES Castlevania games as ROM-art sources (hodlib/nes_gfx.py, dumps.NesRom, rom-sprite's nes-sprite,
rom-icon's NES icons, tools/nes_sprite_info.py; docs/research/ROM_ART_RECIPES.md section 14).

  python tools/hodlib/test_nes_gfx.py

Synthetic: iNES headers (a trainer, NES 2.0 sizes, refusals); the three metasprite layouts give the parts written;
8x16 and 8x8 tiles, flips, palette slots, draw order; what a source can't name is refused.
Golden (the player's own ROMs, read only; skipped when absent): the three USA dumps in the checkout's root get their
game codes; every preset of the helper draws, its fragment parses as a hodmod, its resources block takes every input
the recipe reads and accepts the ROM by its body's sha256, and (with the dev game) the recipe runs.
"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
REPO = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
sys.path.insert(0, HERE)
from hodlib import dumps, hodmod, item_icons, nes_gfx, resources, resrecipes, romart  # noqa: E402

FAILS = []
ROMS = {"NES-CV1-USA": "Castlevania (USA) (Rev A)/Castlevania (USA) (Rev A).nes",
        "NES-CV2-USA": "Castlevania II - Simon's Quest (USA)/Castlevania II - Simon's Quest (USA).nes",
        "NES-CV3-USA": "Castlevania III - Dracula's Curse (USA)/Castlevania III - Dracula's Curse (USA).nes"}


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def refused(f, what, exc=(nes_gfx.NesGfxError, romart.RomArtError, item_icons.IconError, dumps.DumpError)):
    try:
        f()
    except exc:
        check(True, "refused: " + what)
        return
    check(False, "refused: " + what)


def ines(prg, chr_=b"", trainer=False, nes2=False):
    h = bytearray(b"NES\x1a" + bytes(12))
    h[4], h[5] = len(prg) // 0x4000 & 0xFF, len(chr_) // 0x2000 & 0xFF
    h[6] = 4 if trainer else 0
    if nes2:
        h[7] = 0x08
        h[9] = (len(prg) // 0x4000 >> 8) | (len(chr_) // 0x2000 >> 8) << 4
    return bytes(h) + (bytes(512) if trainer else b"") + prg + chr_


def synthetic():
    # ---- the dump: header, trainer, NES 2.0, refusals
    prg = bytearray(0x4000)
    prg[0:4] = b"PRG0"
    chr_ = bytearray(0x2000)
    for trainer in (False, True):
        d = dumps.NesRom(data=ines(bytes(prg), bytes(chr_), trainer))
        check(d.body_size == 0x6000 and d.read_range(0, 4) == b"PRG0" and d.game_code == "" and
              "not a release" in d.label, "NesRom: the body after the header%s, offsets from it, an unknown "
              "release has no game code" % (" and a trainer" if trainer else ""))
    d = dumps.NesRom(data=ines(bytes(prg), bytes(chr_), nes2=True))
    check(d.body_size == 0x6000, "NesRom: an NES 2.0 header's sizes")
    import hashlib
    check(dumps.dump_sha256(d, "x") == hashlib.sha256(bytes(prg) + bytes(chr_)).hexdigest(),
          "dump_sha256 of an NES ROM is its body's (no header)")
    refused(lambda: d.read_range(0x5FFF, 2), "read past the body")
    refused(lambda: d.read_file("x"), "read_file on an NES ROM")
    refused(lambda: dumps.NesRom(data=b"NOT" + bytes(40)), "no iNES header")
    refused(lambda: dumps.NesRom(data=ines(bytes(prg))[:0x100]), "a header naming more data than the file")
    check(".nes" in dumps.EXTENSIONS["nes-rom"] and "nes-rom" in dumps.KINDS, "nes-rom is a dump kind (.nes)")

    # ---- metasprites: a body with patterns at 0x8000 (CHR) and code at 0x0000 (PRG, mapped at $8000)
    body = bytearray(0xA000)
    # tile pair 2/3 (8x16, table 0): top half colour 1, bottom half colour 3; tile 5 (table 1): a diagonal of 2
    for y in range(8):
        body[0x8000 + 2 * 16 + y] = 0xFF                      # tile 2 plane 0
        body[0x8000 + 3 * 16 + y] = body[0x8000 + 3 * 16 + y + 8] = 0xFF   # tile 3: colour 3
        body[0x8000 + 0x1000 + 4 * 16 + y + 8] = 0x80 >> y     # tile 4 of table 1 (5 & 0xFE) plane 1: colour 2
    tab = 0x100

    def put(at, data):
        body[at:at + len(data)] = bytes(data)

    # frame 0 (plain): two parts, the second reusing the attribute
    put(0x200, [2, 0x00, 2, 0x01, 0xF8, (4 << 1) | 1, 5, 0x00])
    # frame 1 (include): count 3; one part, then 0x80 -> $8300 (two parts, 0x81)
    put(0x210, [3, 0x00, 2, 0x40, 0x00, 0x80, 0x00, 0x83])
    put(0x300, [0x10, 2, 0x02, 0x08, 0x21, 5, 0x10, 0x81])
    # frame 2 (template): count 0x82 -> template $8200 (frame 0's layout), its own tiles 5, 2
    put(0x220, [0x82, 0x00, 0x82, 5, 2])
    for n, a in enumerate((0x8200, 0x8210, 0x8220)):
        put(tab + 2 * n, [a & 0xFF, a >> 8])
    src = {"chr": [{"at": "0x8000", "size": "0x2000", "to": 0}], "palettes": [[15, 0x16, 0x27, 0x30],
                                                                            [15, 0x01, 0x11, 0x21]],
           "table": tab, "cpu": [{"cpu": "0x8000", "at": 0, "size": "0x4000"}]}

    def sprites(**kw):
        s = dict(src, **kw)
        if "frames" in kw:   # (inline frames: no table, no cpu)
            s = {k: v for k, v in s.items() if k not in ("table", "cpu")}
        return nes_gfx.Sprites(nes_gfx.parse_source(s, "src", len(body)), bytes(body))
    sp = sprites()
    check(sp.parts(0) == [(0, 2, 1, -8), (4, 5, 1, 0)], "konami: y >> 1, bit 0 reuses the attribute, x signed")
    si = sprites(layout="konami-include")
    check(si.parts(1) == [(0, 2, 0x40, 0), (8, 2, 2, 8), (16, 5, 2, 16)],
          "konami-include: 0x80 continues at the address, 0x81 returns, the count covers both")
    st = sprites(layout="konami-template")
    check(st.parts(2) == [(0, 5, 1, -8), (4, 2, 1, 0)], "konami-template: the other frame's y/attr/x, its own tiles")
    x, y, w, h, px = sp.image(0)
    check((x, y, w, h) == (-8, 0, 16, 20), "image: the parts' box (8x16 sprites)")
    # part 0 (tile 2, palette 1, at -8,0) is on top of part 1 (tile 5 -> pair 4/5 of table 1, at 0,4)
    check(px[0] == 1 + 3 * 1 + 0 and px[8 * w] == 1 + 3 * 1 + 2 and px[19 * w + 8] == 0,
          "image: palette 1 colour 1 -> slot 4, colour 3 -> slot 6; clear stays 0")
    check(px[(4 + 1) * w + 8 + 1] == 1 + 3 * 1 + 1, "image: table 1's tile (t & 1) draws its colour 2")
    xf = sprites(frames=[[[0, 2, 0x41, 0]]])
    check(xf.image(0)[4][7] == 4 and xf.image(0, flips=False)[4][0] == 4, "inline frames; x flip (attr 0x40)")
    yf = sprites(frames=[[[0, 2, 0x80, 0]]])
    check(yf.image(0)[4][0] == 3 and yf.image(0)[4][15 * 8] == 1, "y flip (attr 0x80) over the 16 rows")
    s8 = sprites(frames=[[[0, 3, 0, 0]]], sprites="8x8")
    check(s8.image(0)[3] == 8 and s8.image(0)[4][0] == 3, "8x8 sprites: one tile from base 0")
    rgb = sp.rgb()
    check(rgb[4] == (0, 0, 0xFC) and rgb[0] == (0, 0, 0) and len(rgb) == 16 and
          sp.palette5()[4] == (0, 0, 0xFC >> 3), "palettes: slot 1 + 3p + c - 1 through the master table")
    pal_rom = dict(src, palettes={"at": "0x9000", "count": 1})
    body[0x9000:0x9004] = bytes([15, 0x16, 0x27, 0x30])
    check(nes_gfx.Sprites(nes_gfx.parse_source(pal_rom, "s", len(body)), bytes(body)).pals == [[15, 0x16, 0x27, 0x30]],
          "palettes {at, count}: the ROM's own bytes")
    body[0x9001] = 0x80
    refused(lambda: nes_gfx.Sprites(nes_gfx.parse_source(pal_rom, "s", len(body)), bytes(body)),
            "palette bytes that are not NES colours")
    for bad, what in ((dict(src, chr=[{"at": 0, "size": 8, "to": 0}]), "a CHR load of part of a tile"),
                      (dict(src, chr=[{"at": 0x9F00, "size": 0x200, "to": 0}]), "a CHR load past the ROM"),
                      (dict(src, chr=[{"at": 0, "size": 0x20, "to": 0x1FF0}]), "a CHR load past the 8 KB"),
                      (dict(src, cpu=[{"cpu": 0x7000, "at": 0, "size": 0x2000}]), "a cpu window below $8000"),
                      (dict(src, cpu=[{"cpu": 0x8000, "at": 0, "size": 0x4000}, {"cpu": 0xA000, "at": 0, "size": 0x2000}]),
                       "overlapping cpu windows"),
                      (dict(src, layout="sega"), "an unknown layout"),
                      (dict(src, frames=[[[0, 2, 0, 0]]]), "a table and inline frames"),
                      ({k: v for k, v in src.items() if k != "cpu"}, "a table without cpu"),
                      (dict(src, palettes=[[0, 1, 2, 64]]), "a colour number over 63"),
                      (dict(src, base=0x1000), "base with 8x16 sprites"),
                      (dict({k: v for k, v in src.items() if k not in ("table", "cpu")}, frames=[[[0, 2, 0, 0]]],
                            sprites="8x8", base=0.0), "a base that is not a whole number"),
                      (dict(src, master=["000000"] * 63), "a master table of 63"),
                      (dict(src, extra=1), "an unknown key")):
        refused(lambda b=bad: nes_gfx.parse_source(b, "src", len(body)), what)
    put(tab + 6, [0x00, 0x60])   # (frame 3 -> $6000: no window)
    refused(lambda: sp.parts(3), "an address in no cpu window")
    put(0x230, [0x80, 0x00, 0x83])
    put(tab + 6, [0x30, 0x82])
    refused(lambda: sp.parts(3), "a count over 64 parts")
    put(0x230, [2, 0x81, 0, 0, 0])
    refused(lambda: si.parts(3), "konami-include: a 0x81 with nothing to return to")
    put(0x230, [1, 0, 2, 1, 0])   # (one part on palette 1)
    refused(lambda: sprites(palettes=[[15, 1, 2, 3]]).image(3), "a part naming a palette the source lacks")

    # ---- rom-sprite and rom-icon params (parse only: the codes exist, offsets checked against the body size)
    p = {"rom": "NES-CV1-USA", "sources": {"s": dict(src, format="nes-sprite")},
         "template": {"opd": "opd/skill/rbc/p_rbc08.opd", "csr": "opd/skill/rbc/f_rbc08.csr",
                      "col": "opd/skill/rbc/c_rbc08.col"},
         "sprites": [{"opd": "p_t.opd", "pages": "f_t", "col": "c_t.col", "to": "package:data/t/",
                      "palettes": [{"src": "s"}], "frames": [{"src": "s", "frame": 0}]}]}
    pp = romart.parse(p)
    spec = romart.rom_spec(pp)
    check(spec["kind"] == "nes-rom" and spec["inputs"] == ("@0x0:131072",) and spec["capability"] == "cv1-convert",
          "rom-sprite NES-CV1-USA: the whole body (one range), nes-rom, cv1-convert")
    refused(lambda: romart.parse(dict(p, rom="AAME")), "nes-sprite on a GBA ROM")
    bad = json.loads(json.dumps(p))
    bad["sources"]["s"]["table"] = "0x1FFFF"
    refused(lambda: romart.parse(bad), "rom-sprite: a table past CV1's body")
    ip = {"rom": "NES-CV3-USA", "sheet": "sub", "icons": [dict(src, cell=100, frame=0)]}
    ispec = item_icons.rom_spec(item_icons.parse(ip))
    check(ispec["inputs"] == ("@0x0:393216",) and ispec["capability"] == "cv3-convert", "rom-icon NES-CV3-USA: "
          "the whole body, cv3-convert")
    refused(lambda: item_icons.parse({"rom": "NES-CV2-USA", "sheet": "sub", "icons": [dict(src, cell=100)]}),
            "rom-icon: an NES icon without frame")
    big = item_icons.parse({"rom": "NES-CV2-USA", "sheet": "sub", "icons": [
        dict({k: v for k, v in src.items() if k not in ("table", "cpu")}, cell=100, frame=0,
             frames=[[[0, 2, 0, 0], [0, 2, 0, 16]]])]})["icons"][0]
    refused(lambda: item_icons.nes_icon(bytes(body) + bytes(0x40000 - len(body)), big), "rom-icon: a frame over 16 "
            "pixels wide")
    check("nes_gfx.py" in resrecipes.CODE_FILES, "nes_gfx.py is in the converters' cache key (CODE_FILES)")
    for cap in ("cv1-convert", "cv2-convert", "cv3-convert"):
        check(cap in hodmod.CAPABILITIES, "capability %s" % cap)


def golden():
    import test_romart
    sys.path.insert(0, TOOLS)
    import nes_sprite_info as info
    read = test_romart.game_reader()
    for code, rel in ROMS.items():
        path = os.path.join(REPO, rel)
        if not os.path.isfile(path):
            print("skip: %s is not here (%s)" % (code, rel))
            continue
        d = dumps.open_dump(path, "nes-rom")
        check(d.game_code == code, "%s: told by its body's SHA-1" % code)
        body_sha = dumps.dump_sha256(d, path)
        d.close()
        for preset, (src, frames, _) in info.PRESETS[code].items():
            r = info.Rom(path)
            sp = nes_gfx.Sprites(nes_gfx.parse_source(src, preset, len(r.body)), r.body)
            ims = [sp.image(n) for n in frames]
            check(all(im[2] and any(im[4]) for im in ims), "%s %s: frames %d-%d draw" % (code, preset, frames[0],
                                                                                         frames[-1]))
            with tempfile.TemporaryDirectory() as tmp:
                out = os.path.join(tmp, "frag.json")
                if preset == "items":
                    small = [f for f, im in zip(frames, ims) if im[2] <= 16 and im[3] <= 16][:8]
                    info.main([path, "--preset", preset, "--recipe", out,
                               "--icons", ",".join("%d:%d" % (f, 100 + k) for k, f in enumerate(small))])
                else:
                    info.main([path, "--preset", preset, "--name", preset[:5], "--recipe", out])
                with open(out, encoding="utf-8") as f:
                    frag = json.load(f)
            spec = resources.parse(frag["resources"])
            if "overlay" in frag:
                kind, params = frag["overlay"]["build"]["kind"], frag["overlay"]["build"]["params"]
            else:
                (_t, mk), = frag["make"].items()
                kind, params = mk["kind"], mk["params"]
            rp = resrecipes.parse(kind, params)
            check(resrecipes.source_of(spec, kind, rp) == "rom" and spec["sources"][0]["accept"][0]["sha256"] ==
                  body_sha, "%s %s: the fragment's resources take every input; accepted by the body's sha256" % (
                      code, preset))
            cap = romart.ROMS[code]["capability"]
            m = {"format": "hodmod", "format_version": 1, "id": "test-nes-art", "version": 1, "title": "Test",
                 "uuid": "6e0f5d52-3a4c-4d2f-8b6a-1d9a0c7b4e41", "summary": "Test.", "author": "test",
                 "online": "safe", "needs": ["resources", cap], "resources": frag["resources"]}
            if "overlay" in frag:
                m["needs"].append("file-overlay")
                sheet = item_icons.sheet_path(params["sheet"])
                m["overlays"] = [{"id": "icons", "target": sheet, "expect_sha256": "0" * 64, "sha256": "0" * 64,
                                  "build": frag["overlay"]["build"]}]
            else:
                m["needs"].append("packages")
                m["packages"] = [{"id": "ex-nes-art", "uuid": "6e0f5d52-3a4c-4d2f-8b6a-1d9a0c7b4e42",
                                  "title": "Test art", "built_package": 17, "make": frag["make"]}]
            try:
                hodmod.parse_manifest(m)
                check(True, "%s %s: the fragment in a hodmod parses" % (code, preset))
            except Exception as e:   # noqa: BLE001 (a test: say what was refused)
                check(False, "%s %s: the fragment in a hodmod parses (%s)" % (code, preset, e))
            if read is None:
                continue
            d = dumps.open_dump(path, "nes-rom")
            try:
                outs = resrecipes.run(kind, rp, resrecipes.RomFiles(d), read)
            finally:
                d.close()
            want = "icon00_sub.dds" if kind == "rom-icon" else "p_%s.opd" % preset[:5]
            check(want in outs, "%s %s: the recipe runs (%s)" % (code, preset, ", ".join(sorted(outs))))
    if read is None:
        print("skip: the dev Wrexxial game is not here: the recipe runs need its rbc08 files and icon sheet")


def main():
    synthetic()
    golden()
    print("\n%d failed" % len(FAILS) if FAILS else "\nall passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
