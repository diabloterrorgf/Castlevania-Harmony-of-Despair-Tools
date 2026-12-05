"""Checks for PC games whose art is .png pages: the png-game dump (hodlib/dumps.py, cavestory_lamulana.py), its
resources rules (resources.py) and the png-sheet / rom-icon sources (romart.py, item_icons.py).
docs/research/ROM_ART_RECIPES.md section 18 has the formats.

  python tools/hodlib/test_cavestory_lamulana.py

Synthetic (always): a small game folder made here (a program, an RGBA .png page with soft shadows, a La-Mulana style
.mdd), the page cut by cells, by rects and by the .mdd's rects, the resources block's png-game rules, a Unity game's
folder and a zip refused, and what the params may not name.
Golden (the player's own installs, read only; each skipped when absent): Steam's Cave Story+ and La-Mulana in the folder
STEAM_COMMON names (default: Steam's own C:/Program Files (x86)/Steam/steamapps/common; or CSPLUS_DIR / LAMULANA_DIR):
each told by its sheet's sha256, its files taken out through the resources block, Quote's and Lemeza's frames as
rom-sprite sprites whose frames read back as the page's cells or rects, and two rom-icon icons (as Pillow draws them).
La-Mulana 2 (LAMULANA2_DIR), when installed: refused as a Unity game. Nothing is written but a temporary folder.
"""
import hashlib
import io
import os
import shutil
import struct
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
from hodlib import cavestory_lamulana as cslm  # noqa: E402
from hodlib import dumps, ffmpegtools, item_icons, resources, resrecipes, romart, romsound  # noqa: E402

FAILS = []
STEAM = os.environ.get("STEAM_COMMON", "C:/Program Files (x86)/Steam/steamapps/common")
CSPLUS = os.path.join(os.environ.get("CSPLUS_DIR", STEAM + "/Cave Story+"), "CaveStory+.exe")
LAMULANA = os.path.join(os.environ.get("LAMULANA_DIR", STEAM + "/La-Mulana"), "LaMulanaWin.exe")
LAMULANA2 = os.path.join(os.environ.get("LAMULANA2_DIR", STEAM + "/La-Mulana 2"), "LaMulana2.exe")
# (the Steam releases' files, sha256: the examples' pages and the .mdd; they also tell the games apart)
SHA = {"MyChar01.1.png": "57abeb4eeb2c8c79a41948cd45cea1cb27191760a0a57e9fdcfbd768c41f2972",
       "ArmsImage.0.png": "5e8c23eda6b742f775dc08e0ea60d51e021199f0e37cce271deb6cc0feddab4f",
       "00prof.png": "c9bf06bcf11d7aeec6c0b60688c04bc7a74e7ce4207f2c0a6d2bd4bd4b4567b1",
       "player_body.mdd": "cc82e0a653f5f8f43cc4ee70b90b6089a6e1a675c57b67b8bc3a01e0737eab28",
       "00item.png": "f9f6c7a8649ed65494e3d490767da40d440292f8ee8b4f1a6d4842b0db246dfd"}
TPL = {"opd": "dlc:04/data/enemy/DLL_FCbat/p_FCbat.opd", "csr": "dlc:04/data/enemy/DLL_FCbat/f_FCbat.csr",
       "col": "dlc:04/data/enemy/DLL_FCbat/c_FCbat.col"}


def check(cond, what):
    print(("ok    " if cond else "FAIL  ") + what)
    if not cond:
        FAILS.append(what)


def refused(fn, part, what, errors=(romart.RomArtError, romsound.RomSoundError, resources.ResourceError,
                                     item_icons.IconError,
                                     cslm.PngGameError, dumps.DumpError)):
    try:
        fn()
    except errors as e:
        check(part in str(e), "%s (%s)" % (what, e))
        return
    check(False, what + " (nothing raised)")


def sha(b):
    return hashlib.sha256(b).hexdigest()


# ------------------------------------------------------------------------------------------------ synthetic
def page():
    """A 64x32 RGBA page of 16x16 cells: cell 0 a red 4x8 block standing on the cell's bottom, cell 1 a blue 6x6 square
    at its top left with a half-transparent shadow (alpha 64) next to it, cell 4 (second row) a green pixel; the rest
    clear (alpha 0, colour noise)."""
    from PIL import Image
    im = Image.new("RGBA", (64, 32), (9, 9, 9, 0))
    for y in range(8, 16):
        for x in range(6, 10):
            im.putpixel((x, y), (255, 0, 0, 255))
    for y in range(6):
        for x in range(16, 22):
            im.putpixel((x, y), (0, 0, 255, 255))
        im.putpixel((22, y), (0, 0, 0, 64))
    im.putpixel((3, 20), (0, 255, 0, 200))
    im.putpixel((40, 0), (255, 0, 255, 255))   # (cell 2: magenta, the key colour in the key check)
    b = io.BytesIO()
    im.save(b, "PNG")
    return b.getvalue()


PAGE = page()
# (a La-Mulana style .mdd: 2 rects, then one empty animation list)
MDD = bytes([2]) + struct.pack(">4HB", 16, 0, 16, 16, 0) + struct.pack(">4HB", 0, 0, 16, 16, 0) + b"\0"


def wav(samples, rate=22050, bits=8):
    """A mono PCM RIFF WAVE whose fmt chunk is 18 bytes and a PAD chunk comes first (La-Mulana's are written so)."""
    body = bytes(samples) if bits == 8 else struct.pack("<%dh" % len(samples), *samples)
    fmt = struct.pack("<HHIIHHH", 1, 1, rate, rate * bits // 8, bits // 8, bits, 0)
    return (b"RIFF" + struct.pack("<I", 4 + 8 + 4 + 8 + len(fmt) + 8 + len(body)) + b"WAVE" + b"PAD " +
            struct.pack("<I", 4) + bytes(4) + b"fmt " + struct.pack("<I", len(fmt)) + fmt + b"data" +
            struct.pack("<I", len(body)) + body)


WAVE = wav([128 + (40 if (i // 20) % 2 else -40) for i in range(2205)])


def synthetic_game(tmp):
    print("-- synthetic: a game's folder")
    root = os.path.join(tmp, "Game")
    os.makedirs(os.path.join(root, "data", "anime"))
    exe = os.path.join(root, "LaMulanaWin.exe")
    open(exe, "wb").write(b"MZ test program")
    open(os.path.join(root, "data", "page.png"), "wb").write(PAGE)
    open(os.path.join(root, "data", "anime", "t.mdd"), "wb").write(MDD)
    open(os.path.join(root, "data", "beep.wav"), "wb").write(WAVE)
    open(os.path.join(root, "data", "song.ogg"), "wb").write(b"OggS" + bytes(60))
    g = dumps.open_dump(exe, "png-game")
    check(g.kind == "png-game" and g.codeless and "La-Mulana (Steam)" in g.label,
          "opened from its program: %s" % g.label)
    check(g.read_file("data/page.png") == PAGE, "a file read by its path")
    check(set(g.listing("data")) == {"anime", "page.png", "beep.wav", "song.ogg"}, "a folder listed")
    for path, part, what in (("data/../LaMulanaWin.exe", "not a path", "a path with .."),
                             ("data/none.png", "not in the game's folder", "a file that is not there"),
                             ("data", "not in the game's folder", "a folder read as a file")):
        refused(lambda path=path: g.read_file(path), part, what)
    refused(lambda: g.read_range(0, 4), "file paths", "no ranges")
    check(dumps.pick_extensions("png-game") == (".exe",), "the player picks the .exe only (no zip)")
    z = os.path.join(tmp, "game.zip")
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("LaMulanaWin.exe", b"MZ")
    refused(lambda: dumps.open_dump(z, "png-game"), "not an archive", "a zip refused")
    bare = os.path.join(tmp, "Bare")
    os.makedirs(bare)
    open(os.path.join(bare, "x.exe"), "wb").write(b"MZ")
    refused(lambda: dumps.open_dump(os.path.join(bare, "x.exe"), "png-game"), "no data folder", "a folder with no data")
    uni = os.path.join(tmp, "LM2")
    os.makedirs(os.path.join(uni, "LaMulana2_Data"))
    open(os.path.join(uni, "LaMulana2.exe"), "wb").write(b"MZ")
    refused(lambda: dumps.open_dump(os.path.join(uni, "LaMulana2.exe"), "png-game"), "Unity game",
            "La-Mulana 2: a Unity game, refused with a message")
    return exe


def synthetic_formats():
    print("-- synthetic: the page, the .mdd")
    check(cslm.mdd_rects(MDD) == [[16, 0, 16, 16], [0, 0, 16, 16]], "the .mdd's rects")
    refused(lambda: cslm.mdd_rects(bytes([3]) + MDD[1:19]), "need", "an .mdd shorter than its count")
    refused(lambda: cslm.mdd_rects(b""), "empty", "an empty .mdd")
    s = cslm.Sheet(PAGE, cell=[16, 16])
    check(s.count == 8, "cells: 4x2")
    check(s.frame(0)[:4] == (-2, -8, 4, 8), "cell 0: trimmed, origin at the bottom centre")
    x, y, w, h, px = s.frame(1)
    check((x, y, w, h) == (-8, -16, 6, 6) and set(px) == {s.palette5(0).index((0, 0, 31)) + 1},
          "cell 1: the half-transparent shadow is not drawn")
    check(s.frame(4)[:4] == (-5, -12, 1, 1), "an alpha of 200 is drawn")
    check(s.frame(3) == (0, 0, 0, 0, []), "a clear cell is empty (colour noise under alpha 0 ignored)")
    k = cslm.Sheet(PAGE, cell=[16, 16], key=[255, 0, 255])
    check(k.frame(2) == (0, 0, 0, 0, []) and s.frame(2)[2:4] == (1, 1), "the key colour is transparent when given")
    r = cslm.Sheet(PAGE, rects=[[6, 8, 4, 8]], origin="top-left")
    check(r.frame(0)[:4] == (0, 0, 4, 8), "a rect, origin top-left")
    o = cslm.Sheet(PAGE, rects=[[0, 0, 16, 16]], origin=[8, 16])
    check(o.frame(0)[:4] == (-2, -8, 4, 8), "an origin [x, y]")
    c = cslm.Sheet(PAGE, cell=[16, 16], palette="cell")
    check(c.palette(1)[1] == (0, 0, 31) and c.palette(0)[1] == (31, 0, 0), "one palette a frame")
    refused(lambda: cslm.Sheet(PAGE, rects=[[60, 0, 8, 8]]), "outside", "a rect past the page")
    refused(lambda: cslm.Sheet(PAGE, cell=[128, 16]), "smaller than one", "a cell bigger than the page")
    refused(lambda: s.frame(8), "frames 0 to 7", "a frame past the last")
    from PIL import Image
    big = io.BytesIO()
    Image.new("RGBA", (2048, 2048)).save(big, "PNG")
    refused(lambda: cslm.Sheet(big.getvalue(), rects=[[0, 0, 512, 512]] * 17), "pixels in all",
            "rects over 4M pixels in all (overlapping)")
    refused(lambda: cslm.Sheet(big.getvalue(), cell=[16, 16]), "over 4096", "a grid of over 4096 cells")
    refused(lambda: cslm.Sheet(big.getvalue(), cell=[1, 1]), "4194304 cells", "a 1x1 grid: refused before the "
            "cells are listed")
    refused(lambda: cslm.Sheet(b"\x89PNG\r\n\x1a\n" + b"\0" * 20, cell=[16, 16]), "not a picture", "a damaged .png")
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", (8, 8)).save(b, "BMP")
    refused(lambda: cslm.Sheet(b.getvalue(), cell=[8, 8]), "not a .png", "a .bmp")
    rgba = cslm.picture_rgba(PAGE, [16, 0, 8, 2])
    check(rgba[0] == (0, 0, 255, 255) and rgba[6] == (0, 0, 0, 0), "an icon's pixels: the shadow transparent")


def _block(files):
    return {"sources": [{"id": "g", "kind": "png-game", "label": "A PC game", "accept": [
        {"id": "steam", "label": "Steam", "game_code": "LAMULANA-STEAM", "files": {"data/page.png": sha(PAGE)}}]}],
        "files": [{"name": "raw/g/" + p.rsplit("/", 1)[-1], "from": "g", "get": {"path": p}, "sha256": h}
                  for p, h in files.items()]}


def synthetic_resources(tmp, exe):
    print("-- synthetic: the resources block")
    res = resources.Resources(os.path.join(tmp, "res"), "pc-test", _block({"data/page.png": sha(PAGE),
                                                                         "data/anime/t.mdd": sha(MDD),
                                                                         "data/beep.wav": sha(WAVE),
                                                                         "data/song.ogg": sha(b"OggS" + bytes(60))}))
    st = res.extract("g", exe)
    check(st["ready"] and res.record()["sources"]["g"]["variant"] == "steam", "taken: told by a file's sha256")
    files = resrecipes.ResourceFiles(res.reader(), "g")
    check(files.read_file("data/anime/t.mdd") == MDD, "the .mdd as a recipe reads it")
    b = _block({"data/page.png": sha(PAGE)})
    b["sources"][0]["accept"][0]["files"] = {"data/page.png": "0" * 64}
    res2 = resources.Resources(os.path.join(tmp, "res2"), "pc-test2", b)
    refused(lambda: res2.extract("g", exe), "not those of", "another game's files: refused")
    for bad, part, what in (
            ({"folder": "x"}, "unknown keys", "no folder in a game's folder"),
            ({"sha256": "0" * 64}, "checked by its files", "no whole-file sha256")):
        b = _block({"data/x.png": "0" * 64})
        b["sources"][0]["accept"][0].update(bad)
        refused(lambda b=b: resources.parse(b), part, what)
    b = _block({})
    b["files"] = [{"name": "raw/g/x", "from": "g", "get": {"offset": 0, "size": 4}, "sha256": "0" * 64}]
    refused(lambda: resources.parse(b), "ROMs only", "no offset gets from a game's folder")
    return files


def _sprite(rom, src, frames, pal=None):
    return {"rom": rom, "sources": {"s": src}, "template": TPL,
            "sprites": [{"opd": "p_t.opd", "pages": "f_t", "col": "c_t.col", "to": "package:data/x/", "pack": "rows",
                         "frames": [dict({"src": "s", "frame": n}, **({"palette": n} if pal else {})) for n in frames],
                         "palettes": [{"src": "s", "index": k} for k in (range(max(frames) + 1) if pal else [0])]}]}


def synthetic_params(files):
    print("-- synthetic: params")
    src = {"format": "png-sheet", "file": "data/page.png", "mdd": "data/anime/t.mdd"}
    p = romart.parse(_sprite("LAMULANA-STEAM", src, [0, 1]))
    spec = romart.rom_spec(p)
    check(spec["kind"] == "png-game" and spec["inputs"] == ("data/page.png", "data/anime/t.mdd") and
          spec["capability"] == "lamulana-convert", "rom_spec: the page and the .mdd, lamulana-convert")
    srcs = romart._open_sources(p["sources"], files, {})
    check(srcs["s"].image(0)[:4] == (-8, -16, 6, 6) and srcs["s"].image(1)[:4] == (-2, -8, 4, 8),
          "frames from the .mdd's rects, in its order")
    p = romart.parse(_sprite("CSPLUS-STEAM", {"format": "png-sheet", "file": "data/page.png", "cell": [16, 16]}, [0]))
    check(romart.rom_spec(p)["capability"] == "csplus-convert", "Cave Story+: csplus-convert")
    for bad, part, what in (
            ({"file": "data/x.bmp"}, ".png", "a page that is not a .png"),
            ({"cell": [16, 16]}, "one of", "both an mdd and a cell"),
            ({"mdd": "data/x.bin"}, ".mdd", "an mdd that is not a .mdd"),
            ({"origin": "middle"}, "origin is", "an unknown origin"),
            ({"key": [0, 0]}, "key is", "a key of two values"),
            ({"palette": "frame"}, "palette is", "an unknown palette mode"),
            ({"colours": 16}, "colours", "16 colours (slot 0 is transparent)"),
            ({"tbl": "X.TBL"}, "unknown key", "a pc98-tbl key")):
        refused(lambda bad=bad: romart.parse(_sprite("LAMULANA-STEAM", dict(src, **bad), [0])), part, what)
    for bad, part, what in (({"rects": []}, "rects is", "no rects"),
                            ({"rects": [[0, 0, 0, 4]]}, "rects is", "an empty rect"),
                            ({"rects": [[0, 0, 4]]}, "rects is", "a rect of three values")):
        refused(lambda bad=bad: romart.parse(_sprite("CSPLUS-STEAM", dict({"format": "png-sheet",
                                                                           "file": "data/page.png"}, **bad), [0])),
                part, what)
    refused(lambda: romart.parse(_sprite("RKS-STEAM", src, [0])), "format is", "png-sheet on another game")
    refused(lambda: romart.parse(_sprite("LAMULANA-STEAM", {"format": "dxlib-cells", "file": "data/a.bmp",
                                                            "cell": [8, 8]}, [0])), "format is",
            "dxlib-cells on La-Mulana")
    ic = item_icons.parse({"rom": "CSPLUS-STEAM", "sheet": "sub", "icons": [
        {"cell": 90, "file": "data/page.png", "rect": [16, 0, 16, 16]}]})
    check(item_icons.rom_spec(ic)["inputs"] == ("data/page.png",), "rom-icon rom_spec")
    for bad, part, what in (({"rect": [0, 0, 32, 32]}, "give a size", "a rect over 16x16 without a size"),
                            ({"rect": [0, 0, 0, 4]}, "rect is", "an empty rect"),
                            ({"size": [17, 8], "rect": [0, 0, 32, 32]}, "size", "a size over 16"),
                            ({"file": "data/a.bmp"}, ".png", "an icon from a .bmp")):
        refused(lambda bad=bad: item_icons.parse({"rom": "LAMULANA-STEAM", "sheet": "sub", "icons": [
            dict({"cell": 90, "file": "data/page.png", "rect": [16, 0, 16, 16]}, **bad)]}), part, what)
    rows = item_icons.png_game_icon(files.read_file, ic["icons"][0])
    check(rows[0][0] == (0, 0, 255, 255) and rows[0][6] == (0, 0, 0, 0), "an icon drawn, the shadow transparent")
    ps = romsound.parse(_bank("CSPLUS-STEAM", {"format": "png-game-wav", "file": "data/beep.wav"}))
    check(romsound.rom_spec(ps)["inputs"] == ("data/beep.wav",) and romsound.rom_spec(ps)["capability"] ==
          "csplus-convert", "rom-sound rom_spec: the .wav, csplus-convert")
    out = romsound.run(ps, files)
    check(out["SE_PGTEST.xwb"][:4] == b"DNBW", "rom-sound: a bank from an 8-bit .wav with an 18-byte fmt and a PAD "
          "chunk")
    for bad, part, what in (({"file": "data/beep.ogg"}, ".wav", "a png-game-wav that is not a .wav"),
                            ({"file": "data/../beep.wav"}, ".wav", "a path with .."),
                            ({"format": "png-game-ogg"}, ".ogg", "a png-game-ogg that is not an .ogg"),
                            ({"format": "dxlib-wav"}, "format", "dxlib-wav on Cave Story+")):
        refused(lambda bad=bad: romsound.parse(_bank("LAMULANA-STEAM", dict(
            {"format": "png-game-wav", "file": "data/beep.wav"}, **bad))), part, what)
    po = romsound.parse(_bank("LAMULANA-STEAM", {"format": "png-game-ogg", "file": "data/song.ogg", "seconds": 2}))
    keep = ffmpegtools.path
    try:
        ffmpegtools.path = lambda: None
        refused(lambda: romsound.run(po, files), "needs ffmpeg", "an .ogg without ffmpeg: the message says so")
    finally:
        ffmpegtools.path = keep
    if ffmpegtools.path():
        refused(lambda: romsound.run(po, files), "could not decode", "a damaged .ogg: ffmpeg's refusal as a message")
    else:
        print("skip: no ffmpeg here: a damaged .ogg is not tried")
    refused(lambda: cslm.ogg_wav(b"RIFF" + bytes(8), "x.ogg", 2), "not an Ogg", "a file that is not Ogg: refused "
            "before ffmpeg")


def _bank(rom, sound):
    return {"rom": rom, "sounds": {"s": sound}, "banks": [{"name": "SE_PGTEST", "to": "package:data/sound/", "cues": [
        {"name": "SE_PGTEST_0", "sound": "s"}]}]}


# ------------------------------------------------------------------------------------------------ golden
def _golden_block(code, files, check_file):
    return {"sources": [{"id": "g", "kind": "png-game", "label": code, "accept": [
        {"id": "steam", "label": "Steam", "game_code": code,
         "files": {check_file: SHA[check_file.rsplit("/", 1)[-1]]}}]}],
        "files": [{"name": "raw/g/" + p.rsplit("/", 1)[-1], "from": "g", "get": {"path": p},
                   "sha256": SHA[p.rsplit("/", 1)[-1]]} for p in files]}


def _frames_match(page_bytes, rects, frames, files_out):
    """The sprite's frames read back as the page's rects: every pixel of alpha 128 or more drawn, nothing else, at the
    rect's bottom-centre origin."""
    from PIL import Image
    from hodlib import sotn_sprites as ss
    im = Image.open(io.BytesIO(page_bytes)).convert("RGBA")
    doc = ss.OpdDoc(files_out["p_t.opd"])
    pages = [ss.csr_pixels(files_out[n if n.endswith(".csr") else n + ".csr"]) for n in doc.texture_names()]
    ok = True
    for i, n in enumerate(frames):
        rx, ry, rw, rh = rects[n]
        mask = {(x, y) for y in range(rh) for x in range(rw) if im.getpixel((rx + x, ry + y))[3] >= 128}
        got = set()
        for (x, y, page, u, v, w, h, _fl) in doc.frame_parts(i):
            pw, _ph, pp = pages[page]
            got |= {(x + rw // 2 + c, y + rh + r) for r in range(h) for c in range(w) if pp[(v + r) * pw + u + c]}
        ok = ok and got == mask and bool(mask)
    return ok


def golden(tmp):
    print("-- the player's own installs")
    from hodlib import test_romart
    from PIL import Image
    read = test_romart.game_reader()
    for code, exe, page_path, src_extra, frames, icon in (
            ("CSPLUS-STEAM", CSPLUS, "data/MyChar/MyChar01.1.png", {"cell": [32, 32]}, (0, 1, 2, 13, 26, 39),
             ("data/Graphic/Classic/data/ArmsImage.0.png", [32, 0, 16, 16], None)),
            ("LAMULANA-STEAM", LAMULANA, "data/graphics/00/00prof.png", {"mdd": "data/anime/player_body.mdd"},
             (0, 1, 2, 6, 20, 40), ("data/graphics/00/00item.png", [362, 86, 28, 28], [16, 16]))):
        if not os.path.isfile(exe):
            print("skip: %s is not here" % exe)
            continue
        taken = (page_path, icon[0]) + ((src_extra["mdd"],) if "mdd" in src_extra else ())
        res = resources.Resources(os.path.join(tmp, code), "pc-" + code.lower(), _golden_block(code, taken, page_path))
        st = res.extract("g", exe)
        check(st["ready"], "%s: told by its page's sha256, the page, the icon's page (and the .mdd) taken" % code)
        if not st["ready"]:
            continue
        files = resrecipes.ResourceFiles(res.reader(), "g")
        page_bytes = files.read_file(page_path)
        if "mdd" in src_extra:
            rects = cslm.mdd_rects(files.read_file(src_extra["mdd"]))
            check(len(rects) == 160 and rects[0] == [0, 0, 40, 48], "La-Mulana: player_body.mdd lists Lemeza's 160 "
                  "rects, the first 40x48 at the page's top left")
        else:
            rects = cslm.grid_rects(Image.open(io.BytesIO(page_bytes)).size, src_extra["cell"])
            check(len(rects) == 13 * 8, "Cave Story+: MyChar01.1.png holds 13x8 whole 32x32 cells")
        ic = {"cell": 90, "file": icon[0], "rect": icon[1]}
        if icon[2]:
            ic["size"] = icon[2]
        ic = item_icons.parse({"rom": code, "sheet": "sub", "icons": [ic]})
        rows = item_icons.png_game_icon(files.read_file, ic["icons"][0])
        im = Image.open(io.BytesIO(files.read_file(icon[0]))).convert("RGBA")
        x, y, w, h = icon[1]
        want = im.crop((x, y, x + w, y + h))
        size = icon[2] or [w, h]
        want = want.resize(tuple(size), Image.NEAREST)
        x0, y0 = (16 - size[0]) // 2, (16 - size[1]) // 2
        ok = all(rows[y0 + yy][x0 + xx] == ((0, 0, 0, 0) if want.getpixel((xx, yy))[3] < 128 else
                                            want.getpixel((xx, yy))[:3] + (255,))
                 for yy in range(size[1]) for xx in range(size[0]))
        check(ok and any(px[3] for row in rows for px in row),
              "%s: the icon is %s %s (Pillow's nearest-neighbour shrink when sized), centred" % (
                  code, icon[0], icon[1]))
        if read is None:
            print("skip: the dev Wrexxial game is not here: the rom-sprite run needs its template")
            continue
        for mode in ("sheet", "cell"):
            src = dict({"format": "png-sheet", "file": page_path, "palette": mode}, **src_extra)
            p = romart.parse(_sprite(code, src, list(frames), pal=(mode == "cell")))
            out = romart.run(p, files, read)
            check(_frames_match(page_bytes, rects, frames, out), "%s: frames %s read back as the page's %s (palette "
                  "%s)" % (code, list(frames), "mdd rects" if "mdd" in src_extra else "cells", mode))
        out = item_icons.run(ic, files, read)
        check(list(out) == ["icon00_sub.dds"], "%s: rom-icon writes the sub sheet" % code)
    golden_sounds(tmp)


def golden_sounds(tmp):
    print("-- the installs' sounds")
    ff = ffmpegtools.path()
    for code, exe, wav_path, ogg_path in (
            ("CSPLUS-STEAM", CSPLUS, "data/Sound/1.wav", "data/Music/Soundtrack/Remastered/access_intro.ogg"),
            ("LAMULANA-STEAM", LAMULANA, "data/sound/se00.wav", "data/music/00/00.ogg")):
        if not os.path.isfile(exe):
            print("skip: %s is not here" % exe)
            continue
        g = dumps.open_dump(exe, "png-game")
        files = {p: g.read_file(p) for p in (wav_path, ogg_path)}

        class Rom:
            def read_file(self, p):
                return files[p]
        ps = romsound.parse(_bank(code, {"format": "png-game-wav", "file": wav_path}))
        smp, ch, rate = romsound.wav_pcm(files[wav_path], wav_path)
        out = romsound.run(ps, Rom())
        check(out["SE_PGTEST.xwb"][:4] == b"DNBW" and len(smp) > 1000, "%s: %s (%d Hz, %d samples) as a bank" % (
            code, wav_path, rate, len(smp)))
        if not ff:
            print("skip: no ffmpeg here: the .ogg music is not checked")
            continue
        po = romsound.parse(_bank(code, {"format": "png-game-ogg", "file": ogg_path, "seconds": 2}))
        snd = romsound.sounds(po, Rom())["s"]
        peak = max(abs(v) for v in snd)
        check(len(snd) > 22050 and peak > 1000, "%s: %s decoded by ffmpeg, its first 2 s (%d samples at 22,050 Hz, "
              "peak %d)" % (code, ogg_path, len(snd), peak))
        check(romsound.run(po, Rom())["SE_PGTEST.xwb"][:4] == b"DNBW", "%s: the song's start as a bank" % code)
    if os.path.isfile(LAMULANA2):
        refused(lambda: dumps.open_dump(LAMULANA2, "png-game"), "Unity game", "La-Mulana 2 (installed): refused, a "
                "Unity game")
    else:
        print("skip: La-Mulana 2 is not here")


def main():
    tmp = tempfile.mkdtemp(prefix="test-cslm-")
    try:
        exe = synthetic_game(tmp)
        synthetic_formats()
        files = synthetic_resources(tmp, exe)
        synthetic_params(files)
        golden(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("\n%d failed" % len(FAILS) if FAILS else "\nall passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
