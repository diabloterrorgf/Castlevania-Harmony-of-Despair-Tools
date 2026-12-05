"""Checks for DxLib game support: the dxlib-game dump (hodlib/dumps.py, dxlib.py), its resources rules (resources.py)
and the dxlib-cells / dxlib-wav / rom-icon sources (romart.py, romsound.py, item_icons.py).
docs/research/ROM_ART_RECIPES.md section 15 has the formats.

  python tools/hodlib/test_dxlib.py

Synthetic (always): a small game folder made here (a program, a version 5 archive with a folder, a stored .bmp sheet
and an LZ-packed .wav, under a key the reader must work out), the sheet cut into cells, the resources block's
dxlib-game rules, and what the params may not name.
Golden (the player's own installs, read only; each skipped when absent): Steam's Rosenkreuzstilette and
Freudenstachel in X:/STEAM/steamapps/common (or RKS_DIR / RKSF_DIR): each told by its program's sha256, its files
taken out through the resources block, every archive read, Spiritia's and Grolla's sheets as rom-sprite sprites
whose frames read back as the sheet's cells, two rom-icon icons (as Pillow draws them) and a rom-sound bank. Nothing
is written but a temporary folder.
"""
import hashlib
import io
import os
import shutil
import struct
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
from hodlib import dumps, dxlib, item_icons, resources, resrecipes, romart, romsound  # noqa: E402

FAILS = []
STEAM = "X:/STEAM/steamapps/common"
RKS = os.path.join(os.environ.get("RKS_DIR", STEAM + "/Rosenkreuzstilette"), "rks.exe")
RKSF = os.path.join(os.environ.get("RKSF_DIR", STEAM + "/Rosenkreuzstilette Freudenstachel"), "rksf.exe")
# (the Steam releases' files, sha256: the programs tell the games apart, the rest are the examples' sheets)
SHA = {"rks.exe": "0d52e5070064f97521a8a5fc7049641fdfa93984fda21cece1f2ab952db691a0",
       "rksf.exe": "85b21c53d58987fd4066cd5dcdb5be57019f4760f7a537ec6b3e04949920c0ef",
       "player00.bmp": "081e799d3619c6f65a210ce72385240e7abc52d18ca46c5b2cee7ca8cea118e2",
       "item_1up.bmp": "d4ffc2c433780d504c2765f9c6838d2270938d3b1d07b5a933352f5738ed3f86",
       "grolla.bmp": "0f3d2f4776b77815ca22e214975b8a94c0f506d00585cb14f7282cfcd7b11f99",
       "schnee_kristal.bmp": "bfd20d04e965f813de24b853df42188854037e5d4e61dc88e77eb4784ba095aa"}
TPL = {"opd": "dlc:04/data/enemy/DLL_FCbat/p_FCbat.opd", "csr": "dlc:04/data/enemy/DLL_FCbat/f_FCbat.csr",
       "col": "dlc:04/data/enemy/DLL_FCbat/c_FCbat.col"}


def check(cond, what):
    print(("ok    " if cond else "FAIL  ") + what)
    if not cond:
        FAILS.append(what)


def refused(fn, part, what, errors=(romart.RomArtError, romsound.RomSoundError, resources.ResourceError,
                                     item_icons.IconError, dxlib.DxlibError, dumps.DumpError)):
    try:
        fn()
    except errors as e:
        check(part in str(e), "%s (%s)" % (what, e))
        return
    check(False, what + " (nothing raised)")


def sha(b):
    return hashlib.sha256(b).hexdigest()


# ------------------------------------------------------------------------------------------------ synthetic
def _name(s):
    """A name table entry: u16 length in 4-byte units, u16 check, the name in capitals, then as written."""
    raw = s.encode("cp932")
    n = (len(raw) + 4) // 4 if raw else 0
    pad = lambda b: b + b"\0" * (4 * n - len(b))
    return struct.pack("<HH", n, sum(raw.upper()) & 0xFFFF) + pad(raw.upper()) + pad(raw)


def _entry(name_at, attr, data, size, psize=0xFFFFFFFF):
    return struct.pack("<II", name_at, attr) + b"\0" * 24 + struct.pack("<III", data, size, psize)


def pack_lz(data, code=0xFF):
    """data as DxLib LZ: literals, and one copy where the data repeats its first 4 bytes (as DXA_Encode's codes)."""
    assert code not in data
    out, i = bytearray(), 0
    while i < len(data):
        if i >= 4 and data[i:i + 4] == data[:4] and i < 0x100:
            n = 4
            while i + n < len(data) and n < 35 and data[i + n] == data[n]:
                n += 1
            c = (n - 4) << 3 | 0   # (one byte of back distance, less one)
            out += bytes([code, c + 1 if c >= code else c, i - 1])
            i += n
        else:
            out.append(data[i])
            i += 1
    return struct.pack("<II", len(data), 9 + len(out)) + bytes([code]) + bytes(out)


def make_archive(files, key=bytes.fromhex("0123456789abcdeffedcba98")):
    """A version 5 archive: files {"name": bytes} at the root and {"folder/name": bytes} in one folder; a name ending
    in .wav is packed."""
    root = {k: v for k, v in files.items() if "/" not in k}
    sub = {k.split("/", 1)[1]: v for k, v in files.items() if "/" in k}
    folder = next((k.split("/", 1)[0] for k in files if "/" in k), None)
    names, name_at = bytearray(_name("")), {}

    def nm(s):
        if s not in name_at:
            name_at[s] = len(names)
            names.extend(_name(s))
        return name_at[s]
    data, ents = bytearray(), []

    def put(name, b):
        packed = pack_lz(b) if name.endswith(".wav") else None
        at = len(data)
        data.extend(packed if packed else b)
        return _entry(nm(name), 0x20, at, len(b), len(packed) if packed else 0xFFFFFFFF)
    root_ents = [put(n, b) for n, b in root.items()]
    sub_ents = [put(n, b) for n, b in sub.items()]
    n_root = len(root_ents) + (1 if folder else 0)
    first_sub = 44 * (1 + n_root)
    ft = [_entry(0, 0x10, 0, 0)] + root_ents + ([_entry(nm(folder), 0x10, 16, 0)] if folder else []) + sub_ents
    dirs = struct.pack("<IIII", 0, 0xFFFFFFFF, n_root, 44)
    if folder:
        dirs += struct.pack("<IIII", 44 * (1 + len(root_ents)), 0, len(sub_ents), first_sub)
    while len(names) % 4:
        names.append(0)
    block = bytes(names) + b"".join(ft) + dirs
    nt = 28 + len(data)
    head = b"DX" + struct.pack("<HIIIIII", 5, len(block), 28, nt, len(names), len(names) + 44 * len(ft), 932)
    plain = head + bytes(data) + block
    return dxlib.xor(plain, key, 0)


def bmp(w, h, cells):
    """A 24-bit .bmp of w x h on black, each (x, y, w, h, (r, g, b)) a filled box."""
    from PIL import Image
    im = Image.new("RGB", (w, h), (0, 0, 0))
    for x, y, bw, bh, c in cells:
        for yy in range(y, y + bh):
            for xx in range(x, x + bw):
                im.putpixel((xx, yy), c)
    b = io.BytesIO()
    im.save(b, "BMP")
    return b.getvalue()


def wav(samples, rate=22050, bits=16, ch=1):
    body = bytes((v >> 8) + 128 for v in samples) if bits == 8 else struct.pack("<%dh" % len(samples), *samples)
    fmt = struct.pack("<HHIIHH", 1, ch, rate, rate * ch * bits // 8, ch * bits // 8, bits)
    return (b"RIFF" + struct.pack("<I", 4 + 8 + 16 + 8 + len(body)) + b"WAVE" + b"fmt " + struct.pack("<I", 16) + fmt
            + b"data" + struct.pack("<I", len(body)) + body)


SHEET = bmp(64, 32, [(4, 10, 8, 22, (248, 0, 0)), (12, 20, 4, 12, (0, 248, 0)), (40, 0, 16, 16, (0, 0, 248))])
TONE = [int(8000 * ((i // 20) % 2 * 2 - 1)) for i in range(4410)]
WAVE = wav(TONE)


def synthetic_game(tmp):
    print("-- synthetic: a DxLib game's folder")
    root = os.path.join(tmp, "game")
    os.makedirs(os.path.join(root, "data", "graphic"))
    exe = os.path.join(root, "test.exe")
    open(exe, "wb").write(b"MZ test program")
    arc = make_archive({"sheet.bmp": SHEET, "snd/beep.wav": WAVE, "snd/abab.txt": b"ABCDABCDABCDxyz"})
    open(os.path.join(root, "data", "graphic", "test.dat"), "wb").write(arc)
    g = dumps.open_dump(exe, "dxlib-game")
    try:
        check(g.read_file("test.exe") == b"MZ test program" and g.ident == {"exe": "test.exe"},
              "the program is read by its path; ident is its name")
        check(g.read_file("data/graphic/test.dat/sheet.bmp") == SHEET, "a stored file inside an archive, under a "
              "key worked out from its header")
        check(g.read_file("data/graphic/test.dat/SND/Beep.WAV") == WAVE, "a packed file in a folder, names without case")
        check(g.read_file("data/graphic/test.dat/snd/abab.txt") == b"ABCDABCDABCDxyz", "LZ copies longer than "
              "their distance")
        check(sorted(g.listing("data/graphic/test.dat")) == ["sheet.bmp", "snd/abab.txt", "snd/beep.wav"],
              "an archive's listing")
        refused(lambda: g.read_file("data/graphic/test.dat/none.bmp"), "is not in", "a file the archive lacks")
        refused(lambda: g.read_file("../x.exe"), "not a path", "a path out of the folder")
        refused(lambda: g.read_range(0, 4), "file paths", "ranges are refused")
    finally:
        g.close()
    refused(lambda: dumps.open_dump(os.path.join(tmp, "nothing.exe"), "dxlib-game"), "no file", "a missing program")
    other = os.path.join(tmp, "nodata")
    os.makedirs(other)
    open(os.path.join(other, "x.exe"), "wb").write(b"MZ")
    refused(lambda: dumps.open_dump(os.path.join(other, "x.exe"), "dxlib-game"), "no data folder",
            "a program with no data folder next to it")
    check(".zip" not in dumps.pick_extensions("dxlib-game"), "no zip is offered for a game's folder")
    bad = bytearray(arc)
    bad[0] ^= 0x55
    refused(lambda: dxlib.Archive(lambda o, n: bytes(bad[o:o + n]), len(bad), "bad"), "not a DxLib archive",
            "a damaged header")
    big = struct.pack("<II", 1 << 30, 12) + b"\xff" + b"abc"
    refused(lambda: dxlib.decode(big), "unpacks to more", "a packed size over the limit")
    refused(lambda: dxlib.decode(struct.pack("<II", 8, 12) + b"\xff" + b"\xff\x00\x10"), "copies from before",
            "a copy from before the start")
    return exe


def synthetic_formats():
    print("-- synthetic: sheets, icons, sounds")
    s = dxlib.Sheet(SHEET, [32, 32], "sheet")
    x, y, w, h, px = s.frame(0)
    check((x, y, w, h) == (-12, -22, 12, 22) and px.count(0) == 4 * 10 and len(set(px) - {0}) == 2,
          "cell 0: trimmed to what is drawn, bottom-centre origin, black transparent, two colours")
    check(s.palette(0)[:3] == [(0, 0, 0), (0, 0, 31), (0, 31, 0)] and len(s.palette(0)) == 16,
          "one palette for the sheet: 5-bit colours after slot 0")
    x, y, w, h, _px = dxlib.Sheet(SHEET, [32, 32], "sheet", origin=[0, 0]).frame(1)
    check((x, y, w, h) == (8, 0, 16, 16), "origin [x, y]: from that pixel")
    refused(lambda: dxlib.Sheet(SHEET, [24, 32], "sheet"), "not whole", "cells that do not fill the sheet")
    refused(lambda: s.frame(2), "cells 0 to 1", "a cell past the sheet")
    c = dxlib.Sheet(SHEET, [32, 32], "sheet", palette="cell")
    check(c.palette(1)[1] == (0, 0, 31) and c.frame(1)[4][0] == 1, "palette cell: cell 1's own palette")
    many = bmp(16, 16, [(x % 16, x // 16, 1, 1, (8 * (x % 32), 4 * (x % 64), 255 - x)) for x in range(256)])
    q = dxlib.Sheet(many, [16, 16], "many", colours=15)
    check(len(q.palette5(0)) == 15 and set(q.frame(0)[4]) <= set(range(1, 16)), "256 colours cut to 15")
    rgba = dxlib.picture_rgba(SHEET, [40, 0, 2, 1])
    check(rgba == [(0, 0, 248, 255)] * 2 and dxlib.picture_rgba(SHEET, [0, 0, 1, 1]) == [(0, 0, 0, 0)],
          "an icon rect: 8-bit colours, black transparent")
    refused(lambda: dxlib.picture_rgba(SHEET, [60, 0, 8, 8]), "outside", "an icon rect outside the sheet")
    bomb = bytearray(SHEET[:54])
    struct.pack_into("<ii", bomb, 18, 20000, 20000)
    refused(lambda: dxlib.picture_rgba(bytes(bomb), [0, 0, 1, 1]), "", "a .bmp header of 20000x20000: refused, not "
            "a Pillow traceback")
    refused(lambda: dxlib.Sheet(bmp(2048, 2048 + 32, []), [32, 32]), "pixels", "a sheet over 4M pixels")
    smp, ch, rate = romsound.wav_pcm(WAVE, "w")
    check(list(smp) == TONE and (ch, rate) == (1, 22050), "a 16-bit mono .wav")
    smp, ch, rate = romsound.wav_pcm(wav(TONE[:100], 11025, 8), "w")
    check(list(smp) == [(v >> 8) << 8 for v in TONE[:100]] and rate == 11025, "an 8-bit .wav, made signed")
    refused(lambda: romsound.wav_pcm(b"RIFF\0\0\0\0WAVEfmt \x10\0\0\0" + struct.pack("<HHIIHH", 3, 1, 8000, 0, 4, 32)
                                     + b"data" + bytes(4), "f"), "PCM", "a float .wav")


def _block(exe_sha, files):
    return {"sources": [{"id": "g", "kind": "dxlib-game", "label": "A DxLib game", "accept": [
        {"id": "steam", "label": "Steam", "game_code": "RKS-STEAM", "files": {"test.exe": exe_sha}}]}],
        "files": [{"name": "raw/g/" + p.rsplit("/", 1)[-1], "from": "g", "get": {"path": p}, "sha256": h}
                  for p, h in files.items()]}


def synthetic_resources(tmp, exe):
    print("-- synthetic: the resources block")
    block = _block(sha(b"MZ test program"), {"data/graphic/test.dat/sheet.bmp": sha(SHEET),
                                             "data/graphic/test.dat/snd/beep.wav": sha(WAVE)})
    res = resources.Resources(os.path.join(tmp, "res"), "dx-test", block)
    st = res.extract("g", exe)
    check(st["ready"] and res.record()["sources"]["g"]["variant"] == "steam", "taken: told by the program's sha256")
    files = resrecipes.ResourceFiles(res.reader(), "g")
    check(files.read_file("data/graphic/test.dat/sheet.bmp") == SHEET, "the sheet as a recipe reads it")
    res2 = resources.Resources(os.path.join(tmp, "res2"), "dx-test2", _block("0" * 64, {
        "data/graphic/test.dat/sheet.bmp": sha(SHEET)}))
    refused(lambda: res2.extract("g", exe), "not those of", "another program: refused, by its files")
    two = _block(sha(b"MZ test program"), {"data/graphic/test.dat/sheet.bmp": sha(SHEET)})
    other = dict(two["sources"][0]["accept"][0], id="other", files={"rks.exe": "0" * 64})
    two["sources"][0]["accept"].insert(0, other)
    res3 = resources.Resources(os.path.join(tmp, "res3"), "dx-test3", two)
    st = res3.extract("g", exe)
    check(st["ready"] and res3.record()["sources"]["g"]["variant"] == "steam", "an accept entry whose program is not "
          "in the folder is passed over; the next one matches")
    res4 = resources.Resources(os.path.join(tmp, "res4"), "dx-test4", _block("0" * 64, {"data/x.bmp": "0" * 64}))
    res4.spec["sources"][0]["accept"][0]["files"] = {"rks.exe": "0" * 64}
    refused(lambda: res4.extract("g", exe), "not those of", "only another game's program named: the loader's message")
    for bad, part, what in (
            ({"folder": "x"}, "unknown keys", "no folder in a game's folder"),
            ({"sha256": "0" * 64}, "checked by its files", "no whole-file sha256"),
            ({"volume_id": "X"}, "unknown keys", "no volume id")):
        b = _block("0" * 64, {"data/x.bmp": "0" * 64})
        b["sources"][0]["accept"][0].update(bad)
        refused(lambda b=b: resources.parse(b), part, what)
    b = _block("0" * 64, {})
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
    src = {"format": "dxlib-cells", "file": "data/graphic/test.dat/sheet.bmp", "cell": [32, 32]}
    p = romart.parse(_sprite("RKS-STEAM", src, [0, 1]))
    spec = romart.rom_spec(p)
    check(spec["kind"] == "dxlib-game" and spec["inputs"] == ("data/graphic/test.dat/sheet.bmp",) and
          spec["capability"] == "rks-convert", "rom_spec: the sheet's path, rks-convert")
    srcs = romart._open_sources(p["sources"], files, {})
    check(srcs["s"].image(1)[:4] == (-8, -32, 16, 16), "the source as rom-sprite opens it")
    for bad, part, what in (
            ({"file": "data/x.png"}, ".bmp", "a sheet that is not a .bmp"),
            ({"cell": [0, 32]}, "cell is", "a cell of 0"),
            ({"origin": "middle"}, "origin is", "an unknown origin"),
            ({"origin": [40, 0]}, "origin is", "an origin outside the cell"),
            ({"key": [0, 0]}, "key is", "a key of two values"),
            ({"palette": "frame"}, "palette is", "an unknown palette mode"),
            ({"colours": 16}, "colours", "16 colours (slot 0 is transparent)"),
            ({"tbl": "X.TBL"}, "unknown key", "a pc98-tbl key")):
        refused(lambda bad=bad: romart.parse(_sprite("RKS-STEAM", dict(src, **bad), [0])), part, what)
    refused(lambda: romart.parse(_sprite("PC98-RUSTY", src, [0])), "format is", "dxlib-cells on another game")
    ic = item_icons.parse({"rom": "RKSF-STEAM", "sheet": "sub", "icons": [
        {"cell": 90, "file": "data/graphic/test.dat/sheet.bmp", "rect": [40, 0, 16, 16]}]})
    check(item_icons.rom_spec(ic)["inputs"] == ("data/graphic/test.dat/sheet.bmp",), "rom-icon rom_spec")
    for bad, part, what in (({"rect": [0, 0, 32, 32]}, "give a size", "a rect over 16x16 without a size"),
                            ({"rect": [0, 0, 0, 4]}, "rect is", "an empty rect"),
                            ({"size": [17, 8], "rect": [0, 0, 32, 32]}, "size", "a size over 16"),
                            ({"file": "a/b.wav"}, ".bmp", "an icon from a .wav")):
        refused(lambda bad=bad: item_icons.parse({"rom": "RKS-STEAM", "sheet": "sub", "icons": [
            dict({"cell": 90, "file": "data/graphic/test.dat/sheet.bmp", "rect": [40, 0, 16, 16]}, **bad)]}),
            part, what)
    check(item_icons.dxlib_icon(files.read_file, ic["icons"][0])[0][0] == (0, 0, 248, 255), "an icon drawn")
    ps = romsound.parse({"rom": "RKS-STEAM", "sounds": {"b": {"format": "dxlib-wav",
                                                               "file": "data/graphic/test.dat/snd/beep.wav"}},
                         "banks": [{"name": "SE_DXTEST", "to": "package:data/sound/", "cues": [
                             {"name": "SE_DXTEST_0", "sound": "b"}]}]})
    check(romsound.rom_spec(ps)["inputs"] == ("data/graphic/test.dat/snd/beep.wav",), "rom-sound rom_spec")
    out = romsound.run(ps, files)
    check(out["SE_DXTEST.xwb"][:4] == b"DNBW", "rom-sound: a bank from the .wav")
    refused(lambda: romsound.parse({"rom": "RKS-STEAM", "sounds": {"b": {"format": "dxlib-wav", "file": "x/y.bmp"}},
                                    "banks": [{"name": "SE_X", "to": "package:data/sound/", "cues": [
                                        {"name": "SE_X_0", "sound": "b"}]}]}), ".wav", "a sound that is not a .wav")


# ------------------------------------------------------------------------------------------------ golden
def _golden_block(exe, files):
    return {"sources": [{"id": "g", "kind": "dxlib-game", "label": "Rosenkreuzstilette", "accept": [
        {"id": "steam", "label": "Steam", "game_code": "RKSF-STEAM" if exe == "rksf.exe" else "RKS-STEAM",
         "files": {exe: SHA[exe]}}]}],
        "files": [{"name": "raw/g/" + p.rsplit("/", 1)[-1], "from": "g", "get": {"path": p},
                   "sha256": SHA[p.rsplit("/", 1)[-1]]} for p in files]}


def _cells_match(sheet_bytes, cell, frames, files_out):
    """The sprite's frames read back as the sheet's cells: every non-black pixel drawn, nothing else, at the cell's
    bottom-centre origin."""
    from PIL import Image
    from hodlib import sotn_sprites as ss
    im = Image.open(io.BytesIO(sheet_bytes)).convert("RGB")
    cols = im.size[0] // cell[0]
    doc = ss.OpdDoc(files_out["p_t.opd"])
    pages = [ss.csr_pixels(files_out[n if n.endswith(".csr") else n + ".csr"]) for n in doc.texture_names()]
    ok = True
    for i, n in enumerate(frames):
        cx, cy = n % cols * cell[0], n // cols * cell[1]
        mask = {(x, y) for y in range(cell[1]) for x in range(cell[0]) if im.getpixel((cx + x, cy + y)) != (0, 0, 0)}
        parts = doc.frame_parts(i)
        got = set()
        for (x, y, page, u, v, w, h, _fl) in parts:
            pw, _ph, pp = pages[page]
            got |= {(x + cell[0] // 2 + c, y + cell[1] + r) for r in range(h) for c in range(w)
                    if pp[(v + r) * pw + u + c]}
        ok = ok and got == mask and bool(mask)
    return ok


def golden(tmp):
    print("-- the player's own installs")
    from hodlib import test_romart
    read = test_romart.game_reader()
    for exe, path, sheet, cell, frames, icon in (
            ("rks.exe", RKS, "data/graphic/player.dat/player00.bmp", [96, 96], (0, 1, 2, 9, 20),
             ("data/graphic/system.dat/item_1up.bmp", [2, 27, 53, 37], [16, 11])),
            ("rksf.exe", RKSF, "data/graphic/player.dat/grolla.bmp", [96, 96], (0, 1, 3, 12, 29),
             ("data/graphic/weapon.dat/schnee_kristal.bmp", [0, 0, 32, 32], [16, 16]))):
        if not os.path.isfile(path):
            print("skip: %s is not here" % path)
            continue
        g = dxlib.Game(path)
        try:
            n = 0
            for dp, _dirs, fs in os.walk(os.path.join(g.folder, "data")):
                for f in fs:
                    if f.lower().endswith(".dat"):
                        rel = os.path.relpath(os.path.join(dp, f), g.folder).replace("\\", "/")
                        try:
                            a = g._archive(rel, os.path.join(dp, f))
                        except dxlib.DxlibError:
                            continue   # (a .dat that is not an archive)
                        for name in a.files:
                            a.read(name)
                            n += 1
            check(n > 1000, "%s: every file of every archive reads (%d)" % (exe, n))
        finally:
            g.close()
        res = resources.Resources(os.path.join(tmp, exe), "dx-" + exe, _golden_block(exe, (sheet, icon[0])))
        st = res.extract("g", path)
        check(st["ready"], "%s: told by its sha256, the sheet and the icon's sheet taken" % exe)
        files = resrecipes.ResourceFiles(res.reader(), "g")
        code = "RKSF-STEAM" if exe == "rksf.exe" else "RKS-STEAM"
        ic = item_icons.parse({"rom": code, "sheet": "sub", "icons": [
            {"cell": 90, "file": icon[0], "rect": icon[1], "size": icon[2]}]})
        rows = item_icons.dxlib_icon(files.read_file, ic["icons"][0])
        from PIL import Image
        im = Image.open(io.BytesIO(files.read_file(icon[0]))).convert("RGB")
        x, y, w, h = icon[1]
        want = im.crop((x, y, x + w, y + h)).resize(tuple(icon[2]), Image.NEAREST)
        x0, y0 = (16 - icon[2][0]) // 2, (16 - icon[2][1]) // 2
        ok = all(rows[y0 + yy][x0 + xx] == ((0, 0, 0, 0) if want.getpixel((xx, yy)) == (0, 0, 0) else
                                            want.getpixel((xx, yy)) + (255,))
                 for yy in range(icon[2][1]) for xx in range(icon[2][0]))
        check(ok, "%s: the icon is Pillow's nearest-neighbour shrink of %s %s, centred" % (exe, icon[0], icon[1]))
        if read is None:
            print("skip: the dev Wrexxial game is not here: the rom-sprite run needs its template")
            continue
        for mode in ("sheet", "cell"):
            src = {"format": "dxlib-cells", "file": sheet, "cell": cell, "palette": mode}
            p = romart.parse(_sprite(code, src, list(frames), pal=(mode == "cell")))
            out = romart.run(p, files, read)
            check(_cells_match(files.read_file(sheet), cell, frames, out),
                  "%s: %s frames %s read back as the sheet's cells (palette %s)" % (exe, sheet.rsplit("/", 1)[-1],
                                                                                     list(frames), mode))
        out = item_icons.run(ic, files, read)
        check(list(out) == ["icon00_sub.dds"], "%s: rom-icon writes the sub sheet" % exe)


def main():
    tmp = tempfile.mkdtemp(prefix="test-dxlib-")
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
