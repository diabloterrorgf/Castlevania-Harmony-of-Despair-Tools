"""Checks for GameMaker and Unity game support: the pc-game dump (hodlib/dumps.py, pcgames.py), its resources rules
(resources.py) and the pc-frames / rom-icon sources (romart.py, item_icons.py). docs/research/ROM_ART_RECIPES.md
section 16 has the formats.

  python tools/hodlib/test_pcgames.py

Synthetic (always): a small GameMaker data.win and a small Unity 2021.3 .assets file (with a .resS) made here, in
game folders with a program, read as frames; the FRAMES container's checks; the converter; the resources block's
pc-game rules; what the params may not name; damaged and unsupported files refused.
Synthetic Unity 2017.2 (La-Mulana 2's format): a version 17 file, its textures (a .resS stream holding more than the
top mip), sprites, names with spaces, a Sprite Atlas (a tight-packed set masked by its mesh, a set packed as
rectangles, two sets of the same names told apart by their set, a rotated sprite refused) and an AudioClip.
Golden (the player's own installs, read only; each skipped when absent): Steam's Touhou Luna Nights, Gestalt:
Steam & Cinder and La-Mulana 2 in X:/STEAM/steamapps/common (or LUNA_DIR / GESTALT_DIR / LAMULANA2_DIR): each told
by its files' sha256, the examples' frames taken out through the resources block (their sha256 the examples' own),
Sakuya's, Aletheia's and Lumisa's frames as rom-sprite sprites whose pixels read back as the game's, three rom-icon
icons, a sound of each. Nothing is written but a temporary folder.
"""
import hashlib
import io
import json
import os
import shutil
import struct
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
from hodlib import dumps, ffmpegtools, fsb5vorbis, item_icons, pcgames, resources, resrecipes, romart, romsound  # noqa: E402

FAILS = []
STEAM = "X:/STEAM/steamapps/common"
LUNA = os.path.join(os.environ.get("LUNA_DIR", STEAM + "/Touhou Luna Nights"), "touhou_luna_nights.exe")
GESTALT = os.path.join(os.environ.get("GESTALT_DIR", STEAM + "/Gestalt"), "Gestalt.exe")
LAMULANA2 = os.path.join(os.environ.get("LAMULANA2_DIR", STEAM + "/La-Mulana 2"), "LaMulana2.exe")
LM2_DLL = "LaMulana2_Data/Managed/Assembly-CSharp.dll"
# (the Steam releases' files and the examples' frames, sha256)
SHA = {"touhou_luna_nights.exe": "866d17df7f00819d99fe1954fcf6e47c223483c50aa116a17683bc49e2a291f0",
       "GameAssembly.dll": "aa494310e168cdd075d0d605c4d9523d63cf4f34a76f41828fa2679af6e164c9",
       "data.win/sprites/player_stop": "cfd8a67ca179dad5d6912201fb137420849ce0b2c8529cfe4566a07a944d5ab5",
       "data.win/sprites/item_time_up": "e2971f0725af02b41c0837fbb94a3b74a8f8dc7944b54249ca7e4264cfd0846c",
       "Gestalt_Data/sharedassets2.assets/sprites/aletheia_revamp_idle_":
           "31beb51dde8b78c589341d779d43a989ee6b69b0cfaec875f6cc9f0dc28e1324",
       "Gestalt_Data/sharedassets0.assets/textures/iconset_16x16_gear_weapons":
           "d57616836eef41dbc35b8f3d1306b9cee12a074ab80a9fca29e7a0643a9bcff5",
       LM2_DLL: "1c8bff6aeb07f067e71bd85d8234529d9d63e50b9ebd8153e0affc9d1620e3c5",
       "LaMulana2_Data/resources.assets/sprites/p/a2495e0f":
           "581e763d1ee3219e80dd8c6591d14e724ee52fb6e32edabbc08b61b773ca4fc7",
       "LaMulana2_Data/resources.assets/textures/icons_itemmenu":
           "f589c1011aee9841746236a541ff156fa70bd10a348a0f6c21437c1eca753492"}
TPL = {"opd": "dlc:04/data/enemy/DLL_FCbat/p_FCbat.opd", "csr": "dlc:04/data/enemy/DLL_FCbat/f_FCbat.csr",
       "col": "dlc:04/data/enemy/DLL_FCbat/c_FCbat.col"}


def check(cond, what):
    print(("ok    " if cond else "FAIL  ") + what)
    if not cond:
        FAILS.append(what)


def refused(fn, part, what, errors=(romart.RomArtError, resources.ResourceError, item_icons.IconError,
                                     pcgames.PcGameError, dumps.DumpError, resrecipes.RecipeError,
                                     romsound.RomSoundError)):
    try:
        fn()
    except errors as e:
        check(part in str(e), "%s (%s)" % (what, e))
        return
    check(False, what + " (nothing raised)")


def sha(b):
    return hashlib.sha256(b).hexdigest()


def png(w, h, fill):
    """A PNG of w x h; fill(x, y) -> (r, g, b, a)."""
    from PIL import Image
    im = Image.new("RGBA", (w, h))
    im.putdata([fill(x, y) for y in range(h) for x in range(w)])
    b = io.BytesIO()
    im.save(b, "PNG")
    return b.getvalue()


def page_px(x, y):
    """The synthetic texture page: red left half, blue right half, transparent row 0."""
    if y == 0:
        return (0, 0, 0, 0)
    return (255, 0, 0, 255) if x < 16 else (0, 0, 255, 255)


# ------------------------------------------------------------------------------------------------ GameMaker
TONE = [((i * 2000) % 30000) - 15000 for i in range(400)]
WAVE = (b"RIFF" + struct.pack("<I", 36 + 800) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 1, 22050, 44100, 2, 16) +
        b"data" + struct.pack("<I", 800) + struct.pack("<400h", *TONE))


def fsb5(samples, ch, rate_code, mode=2, extra_rate=None, vorbis_crc=None, data=None):
    """An FSB5 bank of one sample (as Unity's .resource holds an AudioClip); data in place of the PCM of samples
    (Vorbis packets), vorbis_crc a chunk 11 naming its setup header."""
    pcm = data if data is not None else struct.pack("<%dh" % len(samples), *samples)
    chunks = [(2, struct.pack("<I", extra_rate))] if extra_rate else []
    chunks += [(11, struct.pack("<II", vorbis_crc, 0))] if vorbis_crc is not None else []
    raw = (1 if chunks else 0) | (rate_code << 1) | ((ch - 1) << 5) | ((len(samples) // ch) << 34)
    sh = struct.pack("<Q", raw) + b"".join(struct.pack("<I", (i + 1 < len(chunks)) | (len(c) << 1) | (t << 25)) + c
                                           for i, (t, c) in enumerate(chunks))
    return (b"FSB5" + struct.pack("<IIIIII", 1, 1, len(sh), 0, len(pcm), mode) + bytes(32) + sh + pcm)


def _audio_obj(name, src, off, size):
    b = _ustr(name) + struct.pack("<iiii", 0, 1, 44100, 16) + struct.pack("<f", 0.1) + b"\0\0" + bytes(2)
    b += struct.pack("<i", 0) + b"\x01\0\0" + bytes(1)
    return b + _ustr(src) + struct.pack("<QQ", off, size) + struct.pack("<i", 0)


def make_data_win(sprite_type=0, scaled=False, page_png=True, version=1):
    """FORM with STRG, TPAG, SPRT (sprite "hero": 2 frames; "gem": 1), TXTR (one 32x16 PNG page)."""
    page = png(32, 16, page_px) if page_png else b"\x00QOI" + bytes(60)
    out = bytearray(b"FORM\0\0\0\0")

    def chunk(name, body_fn):
        at = len(out) + 8
        body = body_fn(at)
        out.extend(name + struct.pack("<I", len(body)) + body)
        return at

    strings = {}

    def strg(at):
        names = ("hero", "gem", "beep", "music")
        b = bytearray(struct.pack("<I", len(names)) + bytes(4 * len(names)))
        for k, s in enumerate(names):
            struct.pack_into("<I", b, 4 + 4 * k, at + len(b))
            strings[s] = at + len(b) + 4
            b += struct.pack("<I", len(s)) + s.encode() + b"\0"
        return bytes(b)
    chunk(b"STRG", strg)
    tp = {}

    def tpag(at):
        items = [(0, 1, 8, 4, 2, 3, 8, 4, 12, 10, 0), (16, 1, 4, 4, 0, 0, 4 if not scaled else 8, 4, 12, 10, 0),
                 (8, 8, 16, 8, 0, 0, 16, 8, 16, 8, 0)]
        b = bytearray(struct.pack("<I", len(items)) + bytes(4 * len(items)))
        for k, it in enumerate(items):
            struct.pack_into("<I", b, 4 + 4 * k, at + len(b))
            tp[k] = at + len(b)
            b += struct.pack("<11H", *it)
        return bytes(b)
    chunk(b"TPAG", tpag)

    def sprt(at):
        b = bytearray(struct.pack("<I", 2) + bytes(8))
        for k, (name, w, h, ox, oy, frames) in enumerate((("hero", 12, 10, 6, 10, (0, 1)), ("gem", 16, 8, 0, 0, (2,)))):
            struct.pack_into("<I", b, 4 + 4 * k, at + len(b))
            b += struct.pack("<I II IIII III II ii", strings[name], w, h, 0, 0, 0, 0, 1, 0, 0, 0, 0, ox, oy)
            b += struct.pack("<iII fI", -1, version, sprite_type, 1.0, 0)
            b += bytes(4 * (version - 1))
            b += struct.pack("<I", len(frames)) + b"".join(struct.pack("<I", tp[f]) for f in frames)
        return bytes(b)
    chunk(b"SPRT", sprt)

    def txtr(at):
        b = bytearray(struct.pack("<II", 1, at + 8) + struct.pack("<III", 0, 0, at + 20))
        return bytes(b + page)
    chunk(b"TXTR", txtr)

    def sond(at):   # ("beep": audio 0, a WAVE; "music": -1, an .ogg next to data.win)
        b = bytearray(struct.pack("<III", 2, at + 12, at + 48))
        for name, aid in (("beep", 0), ("music", -1)):
            b += struct.pack("<IIIIIffii", strings[name], 101, 0, strings[name], 0, 1.0, 0.0, 0, aid)
        return bytes(b)
    chunk(b"SOND", sond)

    def audo(at):
        return struct.pack("<II", 1, at + 8) + struct.pack("<I", len(WAVE)) + WAVE
    chunk(b"AUDO", audo)
    struct.pack_into("<I", out, 4, len(out) - 8)
    return bytes(out)


# ------------------------------------------------------------------------------------------------ Unity
def _ustr(s):
    b = s.encode()
    return struct.pack("<i", len(b)) + b + bytes(-len(b) % 4)


def _texture_obj(name, w, h, fmt, inline=b"", res=None):
    b = _ustr(name) + struct.pack("<iBB", -1, 0, 0) + bytes(2)
    b += struct.pack("<iiiiii", w, h, len(inline) or (res[1] if res else 0), 0, fmt, 1)
    b += struct.pack("<BBBB", 0, 0, 0, 0)
    b += struct.pack("<iiiiifiiiii", 0, 1, 2, 1, 1, 0.0, 1, 1, 0, 1, 1)
    b += struct.pack("<i", 0)                                   # (platform blob)
    b += struct.pack("<i", len(inline)) + inline + bytes(-len(inline) % 4)
    off, size, path = (res if res else (0, 0, ""))
    return b + struct.pack("<QI", off, size) + _ustr(path)


def _sprite_obj(name, rect, pivot, tex_id, atlas=0, settings=0x40, tex_file=0):
    b = _ustr(name) + struct.pack("<4f", *rect) + struct.pack("<2f", 0, 0) + struct.pack("<4f", 0, 0, 0, 0)
    b += struct.pack("<f", 100.0) + struct.pack("<2f", *pivot) + struct.pack("<I", 1) + b"\0" + bytes(3)
    b += bytes(24) + struct.pack("<i", 0)                       # (render data key, atlas tags)
    b += struct.pack("<iq", 0, atlas)                           # (the sprite atlas)
    b += struct.pack("<iq", tex_file, tex_id) + struct.pack("<iq", 0, 0)
    b += struct.pack("<i", 0)                                   # (secondary textures)
    b += struct.pack("<i", 1) + bytes(48)                       # (a sub-mesh)
    b += struct.pack("<i", 12) + bytes(12)                      # (index buffer)
    b += struct.pack("<I", 4) + struct.pack("<i", 2) + bytes(8)  # (vertex count, channels)
    b += struct.pack("<i", 8) + bytes(8)                        # (vertex data)
    b += struct.pack("<i", 0)                                   # (bind poses)
    b += struct.pack("<4f", *rect) + struct.pack("<2f", 0, 0) + struct.pack("<2f", 0, 0)
    return b + struct.pack("<I", settings) + struct.pack("<4f", 0, 0, 0, 0) + struct.pack("<f", 1.0)


def make_assets(objs, unity="2021.3.29f1", version=22, typetree=0):
    """A serialized file: objs [(path id, class, bytes)]."""
    types = sorted({c for _p, c, _b in objs})
    meta = bytearray(unity.encode() + b"\0" + struct.pack("<IB", 5, typetree) + struct.pack("<i", len(types)))
    for c in types:
        meta += struct.pack("<iBh", c, 0, -1) + bytes(16)
    meta += struct.pack("<i", len(objs))
    data, table = bytearray(), []
    for pid, c, b in objs:
        table.append((pid, len(data), len(b), types.index(c)))
        data += b + bytes(-len(b) % 8)
    for pid, at, n, ti in table:
        while (48 + len(meta)) % 4:
            meta += b"\0"
        meta += struct.pack("<qQIi", pid, at, n, ti)
    meta += struct.pack("<ii", 0, 0)                            # (scripts, externals)
    start = 48 + len(meta)
    start += -start % 16
    total = start + len(data)
    head = struct.pack(">IIII", 0, 0, version, 0) + bytes([0, 0, 0, 0]) + struct.pack(">IQQQ", len(meta), total,
                                                                                         start, 0)
    return head + bytes(meta) + bytes(start - 48 - len(meta)) + bytes(data)


def tex_rows(w, h, fn):
    """RGBA32 rows as Unity stores them (bottom up) of fn(x, y top down)."""
    return b"".join(bytes(fn(x, y)) for y in reversed(range(h)) for x in range(w))


def sheet_px(x, y):
    """The synthetic Unity sheet 16x8: frame k is the 8x8 at x 8k; a green 4x4 at its bottom-left, one alpha-64 pixel."""
    if (x, y) == (7, 0):
        return (9, 9, 9, 64)
    return (0, 255, 0, 255) if 4 <= y and x % 8 < 4 else (0, 0, 0, 0)


def make_unity_game(root, stem="test", **kw):
    os.makedirs(os.path.join(root, stem + "_Data"))
    exe = os.path.join(root, stem + ".exe")
    open(exe, "wb").write(b"MZ unity program")
    open(os.path.join(root, stem + "_Data", "globalgamemanagers"), "wb").write(b"x")
    sheet = tex_rows(16, 8, sheet_px)
    icon = tex_rows(4, 2, lambda x, y: (x * 60, y * 100, 7, 255))
    res = bytes(10) + sheet
    objs = [(1, 28, _texture_obj("sheet", 16, 8, 4, res=(10, len(sheet), "s.assets.resS"))),
            (2, 28, _texture_obj("icons", 4, 2, 4, inline=icon)),
            (3, 213, _sprite_obj("walk_1", (8, 0, 8, 8), (0.5, 0.0), 1)),
            (4, 213, _sprite_obj("walk_0", (0, 0, 8, 8), (0.5, 0.0), 1, **kw)),
            (5, 213, _sprite_obj("walk_10", (0, 0, 8, 8), (0.25, 0.5), 1))]
    crc = min(fsb5vorbis.table())
    packets = struct.pack("<H", 3) + b"\x00ab" + struct.pack("<H", 2) + b"\x02c"
    snd = [fsb5(TONE[:200], 1, 8), fsb5(TONE[:400], 2, 10), fsb5(TONE[:100], 1, 8, mode=15),
           fsb5(TONE[:300], 1, 0, extra_rate=30000), fsb5(TONE[:100], 2, 9, 15, vorbis_crc=crc, data=packets),
           fsb5(TONE[:100], 1, 9, 15, vorbis_crc=0xDEAD, data=packets)]
    sres, at = b"", []
    for s in snd:
        at.append(len(sres))
        sres += s + bytes(-len(s) % 32)
    objs += [(6, 83, _audio_obj("Hero Jump", "s.resource", at[0], len(snd[0]))),
             (7, 83, _audio_obj("Fast", "s.resource", at[1], len(snd[1]))),
             (8, 83, _audio_obj("Vorb", "s.resource", at[2], len(snd[2]))),
             (9, 83, _audio_obj("Odd", "s.resource", at[3], len(snd[3]))),
             (11, 83, _audio_obj("Vorbis_Ok", "s.resource", at[4], len(snd[4]))),
             (12, 83, _audio_obj("Vorbis_Unknown", "s.resource", at[5], len(snd[5]))),
             (10, 83, _audio_obj("Away", "../x.resource", 0, 64))]
    open(os.path.join(root, stem + "_Data", "s.resource"), "wb").write(sres)
    open(os.path.join(root, stem + "_Data", "s.assets"), "wb").write(make_assets(objs))
    open(os.path.join(root, stem + "_Data", "s.assets.resS"), "wb").write(res)
    return exe


def synthetic_gamemaker(tmp):
    print("-- synthetic: a GameMaker game's folder")
    root = os.path.join(tmp, "gm")
    os.makedirs(root)
    exe = os.path.join(root, "test.exe")
    open(exe, "wb").write(b"MZ gm program")
    open(os.path.join(root, "data.win"), "wb").write(make_data_win())
    g = dumps.open_dump(exe, "pc-game")
    try:
        check(g.engine == "gamemaker" and g.ident == {"exe": "test.exe", "engine": "gamemaker"}, "data.win: GameMaker")
        check(g.read_file("test.exe") == b"MZ gm program", "the program is read by its path")
        fr = pcgames.unpack_frames(g.read_file("data.win/sprites/hero"))
        check([f[:5] for f in fr] == [("hero_0", 8, 4, 4, 7), ("hero_1", 4, 4, 6, 10)],
              "a sprite's frames: their page items' sizes, the origin less the item's place in the sprite")
        check(fr[0][5] == bytes((255, 0, 0, 255)) * 32 and fr[1][5] == bytes((0, 0, 255, 255)) * 16,
              "each frame's pixels cut from the PNG page")
        check(g.read_file("data.win/sprites/hero") == g.read_file("data.win/sprites/hero"), "the same bytes each time")
        gem = pcgames.unpack_frames(g.read_file("data.win/sprites/gem"))
        check(gem[0][1:5] == (16, 8, 0, 0), "a second sprite on the same page")
        refused(lambda: g.read_file("data.win/sprites/none"), "no sprite", "a sprite the game lacks")
        refused(lambda: g.read_file("../x.exe"), "not a path", "a path out of the folder")
        refused(lambda: g.read_file("data.win/../test.exe"), "not a path", "a .. inside a path")
        refused(lambda: g.read_range(0, 4), "file paths", "ranges are refused")
        refused(lambda: g.read_file("none.bin"), "is not in", "a file the folder lacks")
    finally:
        g.close()
    for bad, part, what in (({"sprite_type": 1}, "not a bitmap", "a vector sprite"),
                            ({"scaled": True}, "scaled", "a frame scaled on its page"),
                            ({"page_png": False}, "not a PNG", "a QOI page"),
                            ({"version": 4}, "version 4", "an unknown sprite version")):
        refused(lambda bad=bad: pcgames.GmData(make_data_win(**bad)).frames("hero"), part, what)
    check(len(pcgames.GmData(make_data_win(version=3)).frames("hero")) == 2, "sprite version 3 (two more pointers)")
    d = bytearray(make_data_win())
    refused(lambda: pcgames.GmData(bytes(d[:200])), "runs past", "a cut data.win")
    refused(lambda: pcgames.GmData(b"RIFF" + bytes(20)), "not a GameMaker", "not a data.win")
    refused(lambda: dumps.open_dump(os.path.join(tmp, "nothing.exe"), "pc-game"), "no file", "a missing program")
    other = os.path.join(tmp, "nodata")
    os.makedirs(other)
    open(os.path.join(other, "x.exe"), "wb").write(b"MZ")
    refused(lambda: dumps.open_dump(os.path.join(other, "x.exe"), "pc-game"), "neither a data.win",
            "a program with neither engine's data next to it")
    check(".zip" not in dumps.pick_extensions("pc-game") and ".exe" in dumps.pick_extensions("pc-game"),
          "the program is picked; no zip is offered for a game's folder")
    z = os.path.join(tmp, "g.zip")
    open(z, "wb").write(b"PK\x03\x04" + bytes(30))
    refused(lambda: dumps.open_dump(z, "pc-game"), "program", "a zip is refused")
    return exe


def synthetic_unity(tmp):
    print("-- synthetic: a Unity game's folder")
    exe = make_unity_game(os.path.join(tmp, "un"))
    g = dumps.open_dump(exe, "pc-game")
    try:
        check(g.engine == "unity", "<name>_Data/globalgamemanagers: Unity")
        fr = pcgames.unpack_frames(g.read_file("test_Data/s.assets/sprites/walk_"))
        check([f[0] for f in fr] == ["walk_0", "walk_1", "walk_10"], "sprites <prefix><n> in the order of n")
        check([f[1:5] for f in fr] == [(8, 8, 4, 8), (8, 8, 4, 8), (8, 8, 2, 4)],
              "the origin at the pivot (y up, from the rect's bottom)")
        want = b"".join(bytes(sheet_px(x, y)) for y in range(8) for x in range(8))
        check(fr[0][5] == want, "the rect cut from the texture, its rows top down (the .resS's pixels)")
        check(fr[1][5] == b"".join(bytes(sheet_px(x, y)) for y in range(8) for x in range(8, 16)), "the second rect")
        t = pcgames.unpack_frames(g.read_file("test_Data/s.assets/textures/icons"))
        check(t[0][1:5] == (4, 2, 0, 0) and t[0][5][:4] == bytes((0, 0, 7, 255)) and t[0][5][16:20] ==
              bytes((0, 100, 7, 255)), "a texture whole, its pixels in the file, top down")
        refused(lambda: g.read_file("test_Data/s.assets/sprites/run_"), "no sprites", "a prefix with no sprites")
        refused(lambda: g.read_file("test_Data/s.assets/textures/none"), "no texture", "a texture the file lacks")
    finally:
        g.close()
    for kw, part, what in (({"atlas": 7}, "Sprite Atlas", "a sprite in an atlas"),
                           ({"settings": 0x41}, "packed tight", "a tight-packed sprite"),
                           ({"settings": 0x48}, "rotated", "a rotated sprite"),
                           ({"tex_id": 99}, "another file", "a texture that is not here")):
        root = os.path.join(tmp, "un_" + what.replace(" ", "_"))
        if "tex_id" in kw:
            make_unity_game(root)
            p = os.path.join(root, "test_Data", "s.assets")
            objs = [(1, 28, _texture_obj("t", 4, 4, 4, inline=bytes(64))),
                    (4, 213, _sprite_obj("walk_0", (0, 0, 4, 4), (0.5, 0), kw["tex_id"]))]
            open(p, "wb").write(make_assets(objs))
        else:
            make_unity_game(root, **kw)
        gg = dumps.open_dump(os.path.join(root, "test.exe"), "pc-game")
        refused(lambda gg=gg: gg.read_file("test_Data/s.assets/sprites/walk_"), part, what)
    objs = [(1, 28, _texture_obj("t", 4, 4, 4, inline=bytes(64)))]
    for kw, part, what in (({"version": 16}, "version 16", "an older serialized file"),
                           ({"version": 23}, "version 23", "a newer serialized file"),
                           ({"unity": "2019.4.1f1"}, "Unity 2019.4.1f1", "another Unity version"),
                           ({"typetree": 1}, "type trees", "a file with type trees")):
        refused(lambda kw=kw: pcgames.UnityFile(make_assets(objs, **kw), "x", None), part, what)
    u = pcgames.UnityFile(make_assets([(1, 28, _texture_obj("t", 4, 4, 7, inline=bytes(64)))]), "x", None)
    refused(lambda: u.texture_frame("t"), "format 7", "an unread texture format")
    u = pcgames.UnityFile(make_assets([(1, 28, _texture_obj("t", 4, 4, 4, res=(0, 64, "../x.resS")))]), "x", None)
    refused(lambda: u.texture_frame("t"), "does not open", "pixels in a file outside the folder")
    big = bytearray(make_assets(objs))
    refused(lambda: pcgames.UnityFile(bytes(big[:-8]), "x", None), "damaged", "a cut file")
    # DXT1: one 4x4 block, colour 0 white, 1 black, every pixel colour 0 but the first (colour 1)
    blk = struct.pack("<HHI", 0xFFFF, 0x0000, 0x00000001)
    px = pcgames._texture_rgba(10, 4, 4, blk, "dxt")
    check(px[4 * 12:4 * 13] == bytes((0, 0, 0, 255)) and px[:4] == bytes((255, 255, 255, 255)),
          "DXT1: a block, flipped to top down")


# ------------------------------------------------------------------------------------------------ Unity 2017.2
KEY_A = bytes.fromhex("a2495e0f") + bytes(12) + struct.pack("<q", 1)
KEY_B = bytes.fromhex("03f2d253") + bytes(12) + struct.pack("<q", 1)
KEY_C = bytes.fromhex("1111aaaa") + bytes(12) + struct.pack("<q", 2)


def _texture_obj17(name, w, h, fmt, inline=b"", res=None):
    """A 2017.2 Texture2D: no fallback format, no mips stripped, one flag, no platform blob, a u32 stream offset."""
    b = _ustr(name) + struct.pack("<iiiii", w, h, len(inline) or (res[1] if res else 0), fmt, 1)
    b += b"\0" + bytes(3)                                       # (readable)
    b += struct.pack("<iiiifiiiii", 1, 2, 1, 1, 0.0, 1, 1, 1, 0, 1)
    b += struct.pack("<i", len(inline)) + inline + bytes(-len(inline) % 4)
    off, size, path = (res if res else (0, 0, ""))
    return b + struct.pack("<II", off, size) + _ustr(path)


def _sprite_obj17(name, rect, pivot, tex_id, key=bytes(24), atlas=0, quad=(0, 0, 1, 1), ppu=1.0, settings=0x40):
    """A 2017.2 Sprite: 44-byte sub-meshes, the current channels before the vertex count, no secondary textures or
    bind poses. Its mesh: the quad (x0, y0, x1, y1, in units from the pivot) as two triangles."""
    b = _ustr(name) + struct.pack("<4f", *rect) + struct.pack("<2f", 0, 0) + struct.pack("<4f", 0, 0, 0, 0)
    b += struct.pack("<f", ppu) + struct.pack("<2f", *pivot) + struct.pack("<I", 1) + b"\0" + bytes(3)
    b += key + struct.pack("<i", 1) + _ustr("tag")                 # (render data key, atlas tags)
    b += struct.pack("<iq", 0, atlas)
    b += struct.pack("<iq", 0, tex_id) + struct.pack("<iq", 0, 0)
    b += struct.pack("<i", 1) + bytes(44)                           # (a sub-mesh)
    idx = struct.pack("<6H", 0, 1, 2, 0, 2, 3)
    b += struct.pack("<i", len(idx)) + idx                          # (index buffer)
    x0, y0, x1, y1 = quad
    verts = b"".join(struct.pack("<3f2f", x, y, 0, 0, 0) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)))
    b += struct.pack("<II", 9, 4)                                   # (current channels, vertex count)
    b += struct.pack("<i", 4) + bytes((0, 0, 0, 3)) + bytes(4) + bytes(4) + bytes((0, 12, 0, 2))
    b += struct.pack("<i", len(verts)) + verts
    b += struct.pack("<4f", *rect) + struct.pack("<2f", 0, 0) + struct.pack("<2f", 0, 0)
    return b + struct.pack("<I", settings) + struct.pack("<4f", 0, 0, 0, 0) + struct.pack("<f", 1.0)


def _atlas_obj17(name, entries):
    """A SpriteAtlas: entries [(key, texture id, rect (x, y, w, h), offset (x, y), settings)]."""
    b = _ustr(name) + struct.pack("<i", 0) + struct.pack("<i", 0)      # (packed sprites, their names)
    b += struct.pack("<i", len(entries))
    for key, tid, rect, off, settings in entries:
        b += key + struct.pack("<iq", 0, tid) + struct.pack("<iq", 0, 0) + struct.pack("<4f", *rect)
        b += struct.pack("<2f", *off) + struct.pack("<2f", -1, -1) + struct.pack("<4f", 1, 1, 0, 0)
        b += struct.pack("<f", 1.0) + struct.pack("<I", settings)
    return b + _ustr("") + b"\0" + bytes(3)


def make_assets17(objs, unity="2017.2.2f1", version=17):
    """A version 17 serialized file: the header's four u32 and the endianness, the metadata from byte 20, u32 object
    offsets."""
    types = sorted({c for _p, c, _b in objs})
    meta = bytearray(unity.encode() + b"\0" + struct.pack("<IB", 19, 0) + struct.pack("<i", len(types)))
    for c in types:
        meta += struct.pack("<iBh", c, 0, -1) + bytes(16)
    meta += struct.pack("<i", len(objs))
    data, table = bytearray(), []
    for pid, c, b in objs:
        table.append((pid, len(data), len(b), types.index(c)))
        data += b + bytes(-len(b) % 8)
    for pid, at, n, ti in table:
        while (20 + len(meta)) % 4:
            meta += b"\0"
        meta += struct.pack("<qIIi", pid, at, n, ti)
    meta += struct.pack("<ii", 0, 0)
    start = 20 + len(meta)
    start += -start % 16
    head = struct.pack(">IIII", len(meta), start + len(data), version, start) + bytes(4)
    return head + bytes(meta) + bytes(start - 20 - len(meta)) + bytes(data)


def atlas_px(x, y):
    """The synthetic 8x8 atlas texture (top down): x 0-3 red, x 4-7 blue, all opaque."""
    return (255, 0, 0, 255) if x < 4 else (0, 0, 255, 255)


def make_unity2017_game(root, rotated=False):
    os.makedirs(os.path.join(root, "old_Data"))
    exe = os.path.join(root, "old.exe")
    open(exe, "wb").write(b"MZ unity 2017 program")
    open(os.path.join(root, "old_Data", "globalgamemanagers"), "wb").write(b"x")
    sheet = tex_rows(16, 8, sheet_px)
    atl = tex_rows(8, 8, atlas_px)
    res = bytes(6) + sheet + bytes(32)   # (the stream's size takes in a mip after the top one: not read)
    snd = fsb5(TONE[:120], 1, 8)
    objs = [(1, 28, _texture_obj17("sheet", 16, 8, 4, res=(6, len(sheet) + 32, "o.assets.resS"))),
            (2, 28, _texture_obj17("my icons", 4, 2, 4, inline=tex_rows(4, 2, lambda x, y: (x * 60, y * 100, 7, 255)))),
            (3, 28, _texture_obj17("atlas tex", 8, 8, 4, inline=atl)),
            (4, 28, _texture_obj17("big", 16, 8, 4, res=(6, pcgames.MAX_FILE + 64, "o.assets.resS"))),
            (10, 213, _sprite_obj17("run 0", (0, 0, 8, 8), (0.5, 0.0), 1)),
            (11, 213, _sprite_obj17("run 1", (8, 0, 8, 8), (0.5, 0.0), 1)),
            # (hero0/hero1, set a2495e0f: tight-packed in the atlas, the red 4x4 at (1, 1) in a 6x6 rect, the mesh
            # the rect's bottom 3 rows; set 03f2d253: packed as rectangles, the blue 4x4 the whole rect)
            (20, 213, _sprite_obj17("hero0", (0, 0, 6, 6), (0.0, 0.0), 3, KEY_A, 30, (0, 0, 6, 3))),
            (21, 213, _sprite_obj17("hero1", (0, 0, 6, 6), (0.0, 0.0), 3, KEY_A[:-8] + struct.pack("<q", 2), 30,
                                    (0, 0, 6, 3))),
            (22, 213, _sprite_obj17("hero0", (0, 0, 4, 4), (0.5, 0.0), 3, KEY_B, 30)),
            (23, 213, _sprite_obj17("hero1", (0, 0, 4, 4), (0.5, 0.0), 3, KEY_B[:-8] + struct.pack("<q", 2), 30)),
            (24, 213, _sprite_obj17("lone0", (0, 0, 4, 4), (0.5, 0.0), 3, KEY_C, 30)),
            (30, pcgames.ATLAS_CLASS, _atlas_obj17("atl", [
                (KEY_A, 3, (0, 4, 4, 4), (1, 1), 1), (KEY_A[:-8] + struct.pack("<q", 2), 3, (0, 0, 4, 4), (1, 1), 1),
                (KEY_B, 3, (4, 4, 4, 4), (0, 0), 3), (KEY_B[:-8] + struct.pack("<q", 2), 3, (4, 0, 4, 4), (0, 0), 3),
                (KEY_C, 3, (4, 4, 4, 4), (0, 0), 3 | (1 << 2) if rotated else 3)])),
            (40, 83, _audio_obj("Jump Low", "o.resource", 0, len(snd)))]
    open(os.path.join(root, "old_Data", "o.assets"), "wb").write(make_assets17(objs))
    open(os.path.join(root, "old_Data", "o.assets.resS"), "wb").write(res)
    open(os.path.join(root, "old_Data", "o.resource"), "wb").write(snd)
    return exe


def synthetic_unity2017(tmp):
    print("-- synthetic: a Unity 2017.2 game's folder (La-Mulana 2's format)")
    exe = make_unity2017_game(os.path.join(tmp, "u17"))
    g = dumps.open_dump(exe, "pc-game")
    try:
        u = g._unity_file(["old_Data", "o.assets"])
        check(u.v == 17 and u.unity == "2017.2.2f1" and len(u.objects) == 13, "a version 17 file: its header, "
              "metadata from byte 20, u32 object offsets")
        fr = pcgames.unpack_frames(g.read_file("old_Data/o.assets/sprites/run_"))
        check([f[:5] for f in fr] == [("run_0", 8, 8, 4, 8), ("run_1", 8, 8, 4, 8)] and
              fr[0][5] == b"".join(bytes(sheet_px(x, y)) for y in range(8) for x in range(8)),
              "2017.2 sprites and their texture in the .resS (its top mip only); spaces in names written _")
        t = pcgames.unpack_frames(g.read_file("old_Data/o.assets/textures/my_icons"))
        check(t[0][1:5] == (4, 2, 0, 0) and t[0][5][:4] == bytes((0, 0, 7, 255)), "a 2017.2 texture in the file")
        big = pcgames.unpack_frames(g.read_file("old_Data/o.assets/textures/big"))
        check(big[0][5] == b"".join(bytes(sheet_px(x, y)) for y in range(8) for x in range(16)), "a stream over "
              "%d MB (its mips): only the top mip read" % (pcgames.MAX_FILE >> 20))
        refused(lambda: g.read_file("old_Data/o.assets/sprites/hero"), "sets 03f2d253, a2495e0f",
                "sprites of the same names from two pictures: the sets named")
        a = pcgames.unpack_frames(g.read_file("old_Data/o.assets/sprites/hero/a2495e0f"))
        red, clear = bytes((255, 0, 0, 255)), bytes(4)
        want = b"".join((red if 1 <= x <= 4 and yb in (1, 2) else clear) for yb in reversed(range(6)) for x in range(6))
        check([f[:5] for f in a] == [("hero0", 6, 6, 0, 6), ("hero1", 6, 6, 0, 6)] and a[0][5] == want and
              a[1][5] == want, "a set packed tight in a Sprite Atlas: its rect in the atlas texture at its offset, "
              "only what its mesh covers kept")
        b = pcgames.unpack_frames(g.read_file("old_Data/o.assets/sprites/hero/03f2d253"))
        check([f[:5] for f in b] == [("hero0", 4, 4, 2, 4), ("hero1", 4, 4, 2, 4)] and
              b[0][5] == bytes((0, 0, 255, 255)) * 16, "a set packed as rectangles: its rect whole")
        refused(lambda: g.read_file("old_Data/o.assets/sprites/hero/deadbeef"), "of the set deadbeef",
                "a set the file lacks")
        check(pcgames.frames_path("old_Data/o.assets/sprites/hero/a2495e0f") and
              not pcgames.frames_path("old_Data/o.assets/sprites/hero/A2495E0F") and
              not pcgames.frames_path("old_Data/o.assets/textures/hero/a2495e0f"), "frames_path: a set path")
        refused(lambda: g.read_file("old_Data/o.assets/sprites/hero/a2495e0"), "is not in", "a set not 8 hex digits")
        smp, ch, rate = romsound.wav_pcm(g.read_file("old_Data/o.assets/sounds/Jump_Low"), "w")
        check((ch, rate) == (1, 44100) and list(smp) == TONE[:120], "a 2017.2 AudioClip: its FSB5 bank")
    finally:
        g.close()
    gr = dumps.open_dump(make_unity2017_game(os.path.join(tmp, "u17r"), rotated=True), "pc-game")
    refused(lambda: gr.read_file("old_Data/o.assets/sprites/lone"), "rotated", "a sprite rotated in its atlas")
    gr.close()
    # (damaged values refused with a message: a NaN rect, a NaN vertex, a mesh covering its rect many times over)
    tex = (1, 28, _texture_obj17("t", 8, 8, 4, inline=bytes(256)))
    atl = (30, pcgames.ATLAS_CLASS, _atlas_obj17("a", [(KEY_A, 1, (0, 0, 4, 4), (0, 0), 1)]))
    for spr, part, what in (
            (_sprite_obj17("s0", (0, 0, float("nan"), 4), (0.5, 0), 1), "rect is damaged", "a NaN rect"),
            (_sprite_obj17("s0", (0, 0, 4, 4), (0, 0), 1, KEY_A, 30, (0, 0, float("inf"), 4)), "vertices are damaged",
             "an infinite vertex"),
            (_sprite_obj17("s0", (0, 0, 4, 4), (0, 0), 1, KEY_A, 30, (0, 0, 4, 4), ppu=float("nan")), "mesh is damaged",
             "a NaN pixels-to-units")):
        refused(lambda spr=spr: pcgames.UnityFile(make_assets17([tex, atl, (2, 213, spr)]), "x", None).sprite_frames(
            "s"), part, what)
    many = [(0, 0, 4, 0, 0, 4)] * 20000
    refused(lambda: pcgames._mesh_mask(bytes(64), 4, 4, many), "times over",
            "a mesh whose triangles cover its rect many times over")
    objs = [(1, 28, _texture_obj17("t", 4, 4, 4, inline=bytes(64)))]
    refused(lambda: pcgames.UnityFile(make_assets17(objs, unity="2017.4.1f1"), "x", None), "Unity 2017.4.1f1",
            "another 2017 version")
    refused(lambda: pcgames.UnityFile(make_assets17(objs, unity="2021.3.29f1"), "x", None), "Unity 2021.3.29f1",
            "a version 17 file that says 2021.3")
    refused(lambda: pcgames.UnityFile(make_assets17(objs)[:-4], "x", None), "damaged", "a cut 2017.2 file")


def synthetic_frames():
    print("-- synthetic: the FRAMES container and the converter")
    red, blue = (255, 0, 0, 255), (0, 0, 255, 255)
    data = pcgames.pack_frames([("a", 3, 2, 1, 2, bytes(red) * 3 + bytes((0, 0, 0, 0)) + bytes(blue) * 2),
                                ("b", 2, 2, 0, 0, bytes(blue) * 4)])
    check(pcgames.unpack_frames(data)[1][:5] == ("b", 2, 2, 0, 0), "packed and read back")
    for cut, part, what in ((data[:-1], "damaged", "pixels missing"), (data + b"x", "left over", "bytes left over"),
                            (b"HODFRM1\0" + struct.pack("<I", 4) + b"null", "header", "a header that is not frames"),
                            (b"PNG", "not frames", "not FRAMES")):
        refused(lambda cut=cut: pcgames.unpack_frames(cut), part, what)
    neg = json.dumps({"frames": [{"name": "a", "w": 0, "h": 1, "ox": 0, "oy": 0}]}).encode()
    refused(lambda: pcgames.unpack_frames(b"HODFRM1\0" + struct.pack("<I", len(neg)) + neg), "out of range",
            "a frame of width 0")
    f = pcgames.Frames(data)
    check(f.frame(0) == (-1, -2, 3, 2, [2, 2, 2, 0, 1, 1]) and f.palette(0)[:3] == [(0, 0, 0), (0, 0, 31), (31, 0, 0)],
          "the game's origin; one palette, 5-bit colours sorted after slot 0; alpha under 128 transparent")
    check(pcgames.Frames(data, origin="bottom-center").frame(0)[:2] == (-1, -2) and
          pcgames.Frames(data, origin="top-left").frame(1)[:2] == (0, 0) and
          pcgames.Frames(data, origin=[1, 1]).frame(1)[:2] == (-1, -1), "the other origins")
    c = pcgames.Frames(data, palette="cell")
    check(c.palette(1)[1] == (0, 0, 31) and c.frame(1)[4] == [1] * 4, "palette cell: frame 1's own palette")
    refused(lambda: f.frame(2), "frames 0 to 1", "a frame past the end")
    refused(lambda: f.palette(1), "index 0", "a second palette when the frames share one")
    many = pcgames.pack_frames([("m", 16, 16, 0, 0, b"".join(bytes((8 * (x % 32), 4 * (x % 64), 255 - x, 255))
                                                             for x in range(256)))])
    q = pcgames.Frames(many, colours=15)
    check(len(q.palette5(0)) == 15 and set(q.frame(0)[4]) <= set(range(1, 16)), "256 colours cut to 15")
    check(pcgames.Frames(pcgames.pack_frames([("e", 2, 1, 0, 0, bytes(8))])).frame(0) == (0, 0, 0, 0, []),
          "an empty frame")
    w, h, px = pcgames.picture_rgba(data, 0, [1, 0, 2, 2])
    check((w, h) == (2, 2) and px == [red, red, blue, blue], "an icon rect, alpha under 128 transparent")
    refused(lambda: pcgames.picture_rgba(data, 0, [2, 0, 2, 2]), "outside", "an icon rect outside the frame")
    check(pcgames.frames_path("data.win/sprites/x") and pcgames.frames_path("A_Data/s.assets/textures/t") and
          not pcgames.frames_path("data.win/x") and not pcgames.frames_path("a/b.png"), "frames_path")


def _block(exe_name, exe_sha, files, code="LUNANIGHTS-STEAM"):
    return {"sources": [{"id": "g", "kind": "pc-game", "label": "A game", "accept": [
        {"id": "steam", "label": "Steam", "game_code": code, "files": {exe_name: exe_sha}}]}],
        "files": [{"name": "raw/g/" + p.replace(".", "_"), "from": "g", "get": {"path": p}, "sha256": h}
                  for p, h in files.items()]}


def _sprite(rom, src, frames, pal=None):
    return {"rom": rom, "sources": {"s": src}, "template": TPL,
            "sprites": [{"opd": "p_t.opd", "pages": "f_t", "col": "c_t.col", "to": "package:data/x/", "pack": "rows",
                         "frames": [dict({"src": "s", "frame": n}, **({"palette": n} if pal else {})) for n in frames],
                         "palettes": [{"src": "s", "index": k} for k in (range(max(frames) + 1) if pal else [0])]}]}


def synthetic_sounds(gm_exe, un_root):
    print("-- synthetic: sounds")
    g = dumps.open_dump(gm_exe, "pc-game")
    check(g.read_file("data.win/sounds/beep") == WAVE, "a GameMaker sound: data.win's WAVE as it is")
    refused(lambda: g.read_file("data.win/sounds/music"), "next to data.win", "a sound played from an .ogg")
    refused(lambda: g.read_file("data.win/sounds/none"), "no sound", "a sound the game lacks")
    u = dumps.open_dump(os.path.join(un_root, "test.exe"), "pc-game")
    smp, ch, rate = romsound.wav_pcm(u.read_file("test_Data/s.assets/sounds/Hero_Jump"), "w")
    check((ch, rate) == (1, 44100) and list(smp) == TONE[:200], "a Unity AudioClip: its FSB5 PCM16 as a WAVE, "
          "spaces in its name as _")
    smp, ch, rate = romsound.wav_pcm(u.read_file("test_Data/s.assets/sounds/Fast"), "w")
    check((ch, rate) == (2, 48000) and list(smp[:2]) == [(TONE[0] + TONE[2]) // 2, (TONE[1] + TONE[3]) // 2] and
          len(smp) == 200, "96 kHz averaged down to 48 kHz, per channel")
    smp, ch, rate = romsound.wav_pcm(u.read_file("test_Data/s.assets/sounds/Odd"), "w")
    check(rate == 30000 and list(smp) == TONE[:300], "the rate from the sample's extra chunk")
    refused(lambda: u.read_file("test_Data/s.assets/sounds/Vorb"), "chunk 11", "a Vorbis bank without its setup "
            "header's CRC-32")
    refused(lambda: u.read_file("test_Data/s.assets/sounds/Vorbis_Unknown"), "not in FMOD's table", "a Vorbis bank "
            "whose setup header FMOD's table lacks")
    from hodlib import test_fsb5vorbis
    ogg = u.read_file("test_Data/s.assets/sounds/Vorbis_Ok")
    pk = test_fsb5vorbis.read_packets(ogg)
    check(ogg[:4] == b"OggS" and [p for p, _g in pk[3:]] == [b"\x00ab", b"\x02c"] and pk[0][0][11] == 2 and
          struct.unpack_from("<I", pk[0][0], 12)[0] == 48000 and pk[2][0] == fsb5vorbis.table()[min(fsb5vorbis.table())],
          "a Vorbis bank as an Ogg file: its packets, 2 channels at 48 kHz, the setup header from FMOD's table")
    refused(lambda: u.read_file("test_Data/s.assets/sounds/Away"), "does not open", "data outside the folder")
    refused(lambda: u.read_file("test_Data/s.assets/sounds/Hero Jump"), "not a path", "a name with a space")
    refused(lambda: pcgames.fsb5_sound(fsb5(TONE[:10], 1, 8)[:70], "x"), "damaged", "a cut bank")
    check(pcgames.sound_path("data.win/sounds/x") and pcgames.sound_path("A_Data/s.assets/sounds/x") and
          not pcgames.sound_path("data.win/sprites/x") and pcgames.sound_path("data/bgm00.ogg"), "sound_path")
    check(pcgames.to_wav(WAVE, "w") == WAVE, "to_wav: a WAVE as it is")
    refused(lambda: pcgames.to_wav(b"fLaC" + bytes(40), "f"), "neither", "to_wav: not a WAVE or an Ogg")
    keep = ffmpegtools.path
    try:
        ffmpegtools.path = lambda: None
        refused(lambda: pcgames.to_wav(b"OggS" + bytes(40), "o"), "needs ffmpeg", "an Ogg without ffmpeg: the message")
    finally:
        ffmpegtools.path = keep
    exe = ffmpegtools.path()
    if exe:
        import subprocess
        d = os.path.join(os.path.dirname(gm_exe), "ogg")
        os.makedirs(d)
        open(os.path.join(d, "t.wav"), "wb").write(WAVE)
        subprocess.run([exe, "-v", "error", "-y", "-i", os.path.join(d, "t.wav"), "-c:a", "libvorbis",
                        os.path.join(d, "t.ogg")], check=True, capture_output=True)
        smp, ch, rate = romsound.wav_pcm(pcgames.to_wav(open(os.path.join(d, "t.ogg"), "rb").read(), "t.ogg"), "t")
        check((ch, rate) == (1, 22050) and 400 <= len(smp) <= 1024, "an Ogg decoded by ffmpeg (Vorbis pads the end) (%d samples)" % len(smp))
        refused(lambda: pcgames.to_wav(b"OggS" + bytes(200), "bad.ogg"), "ffmpeg cannot read", "a damaged Ogg")
    else:
        print("skip: no ffmpeg here")
    return g


def synthetic_resources(tmp, gm_exe):
    print("-- synthetic: the resources block and the params")
    hero = dumps.open_dump(gm_exe, "pc-game").read_file("data.win/sprites/hero")
    res = resources.Resources(os.path.join(tmp, "res"), "pc-test", _block("test.exe", sha(b"MZ gm program"), {
        "data.win/sprites/hero": sha(hero)}))
    st = res.extract("g", gm_exe)
    check(st["ready"] and res.record()["sources"]["g"]["variant"] == "steam", "taken: told by the program's sha256")
    files = resrecipes.ResourceFiles(res.reader(), "g")
    check(files.read_file("data.win/sprites/hero") == hero, "the frames as a recipe reads them")
    res2 = resources.Resources(os.path.join(tmp, "res2"), "pc-test2", _block("test.exe", "0" * 64, {
        "data.win/sprites/hero": sha(hero)}))
    refused(lambda: res2.extract("g", gm_exe), "not those of", "another program: refused, by its files")
    for bad, part, what in (({"folder": "x"}, "unknown keys", "no folder in a game's folder"),
                            ({"sha256": "0" * 64}, "checked by its files", "no whole-file sha256")):
        b = _block("test.exe", "0" * 64, {"data.win/sprites/hero": "0" * 64})
        b["sources"][0]["accept"][0].update(bad)
        refused(lambda b=b: resources.parse(b), part, what)
    b = _block("test.exe", "0" * 64, {})
    b["files"] = [{"name": "raw/g/x", "from": "g", "get": {"offset": 0, "size": 4}, "sha256": "0" * 64}]
    refused(lambda: resources.parse(b), "ROMs only", "no offset gets from a game's folder")
    src = {"format": "pc-frames", "file": "data.win/sprites/hero"}
    p = romart.parse(_sprite("LUNANIGHTS-STEAM", src, [0, 1]))
    spec = romart.rom_spec(p)
    check(spec["kind"] == "pc-game" and spec["inputs"] == ("data.win/sprites/hero",) and
          spec["capability"] == "pcgame-convert", "rom_spec: the frames' path, pcgame-convert")
    srcs = romart._open_sources(p["sources"], files, {})
    check(srcs["s"].image(0) == (-4, -7, 8, 4, [2] * 32) and srcs["s"].image(1)[:4] == (-6, -10, 4, 4),
          "the source as rom-sprite opens it")
    for bad, part, what in (({"file": "data.win/hero"}, "data.win/sprites", "a path that gives no frames"),
                            ({"file": "data.win/sprites/../x"}, "file", "a .. in the path"),
                            ({"origin": "middle"}, "origin is", "an unknown origin"),
                            ({"palette": "frame"}, "palette is", "an unknown palette mode"),
                            ({"colours": 16}, "colours", "16 colours (slot 0 is transparent)"),
                            ({"cell": [8, 8]}, "unknown key", "a dxlib-cells key")):
        refused(lambda bad=bad: romart.parse(_sprite("LUNANIGHTS-STEAM", dict(src, **bad), [0])), part, what)
    refused(lambda: romart.parse(_sprite("RKS-STEAM", src, [0])), "format is", "pc-frames on another game")
    refused(lambda: romart._open_sources(romart.parse(_sprite("LUNANIGHTS-STEAM", dict(
        src, file="data.win/sprites/gem"), [0]))["sources"], files, {}), "takes no", "frames that were not taken")
    ic = item_icons.parse({"rom": "GESTALT-STEAM", "sheet": "sub", "icons": [
        {"cell": 90, "file": "data.win/sprites/hero", "frame": 1}]})
    check(item_icons.rom_spec(ic)["inputs"] == ("data.win/sprites/hero",) and
          item_icons.rom_spec(ic)["kind"] == "pc-game", "rom-icon rom_spec")
    rows = item_icons.pc_icon(files.read_file, ic["icons"][0])
    check(rows[6][6] == (0, 0, 255, 255) and rows[0][0] == (0, 0, 0, 0) and rows[9][9] == (0, 0, 255, 255) and
          rows[10][10] == (0, 0, 0, 0), "an icon drawn: frame 1 (4x4) centred")
    big = item_icons.parse({"rom": "GESTALT-STEAM", "sheet": "sub", "icons": [
        {"cell": 90, "file": "data.win/sprites/hero", "rect": [0, 0, 8, 4], "size": [16, 8]}]})
    rows = item_icons.pc_icon(files.read_file, big["icons"][0])
    check(rows[4][0] == (255, 0, 0, 255) and rows[3][0] == (0, 0, 0, 0), "a rect stretched to its size")
    for bad, part, what in (({"rect": [0, 0, 32, 32]}, "give a size", "a rect over 16x16 without a size"),
                            ({"rect": [0, 0, 0, 4]}, "rect is", "an empty rect"),
                            ({"size": [17, 8]}, "size", "a size over 16"),
                            ({"frame": 256}, "frame 0 to", "a frame over the limit"),
                            ({"file": "a/b.bmp"}, "data.win/sprites", "an icon from a path with no frames"),
                            ({"x": 1}, "optionally", "an unknown key")):
        refused(lambda bad=bad: item_icons.parse({"rom": "LUNANIGHTS-STEAM", "sheet": "sub", "icons": [
            dict({"cell": 90, "file": "data.win/sprites/hero"}, **bad)]}), part, what)
    huge = item_icons.parse({"rom": "LUNANIGHTS-STEAM", "sheet": "sub", "icons": [
        {"cell": 90, "file": "data.win/sprites/hero", "frame": 5}]})
    refused(lambda: item_icons.pc_icon(files.read_file, huge["icons"][0]), "frames 0 to 1", "a frame past the end")
    res = resources.Resources(os.path.join(tmp, "res5"), "pc-test5", _block("test.exe", sha(b"MZ gm program"), {
        "data.win/sounds/beep": sha(WAVE)}))
    check(res.extract("g", gm_exe)["ready"], "a sound taken by its path")
    sf = resrecipes.ResourceFiles(res.reader(), "g")
    ps = romsound.parse({"rom": "LUNANIGHTS-STEAM", "sounds": {"b": {"format": "pc-wav",
                                                                      "file": "data.win/sounds/beep"}},
                         "banks": [{"name": "SE_PCTEST", "to": "package:data/sound/", "cues": [
                             {"name": "SE_PCTEST_0", "sound": "b"}]}]})
    check(romsound.rom_spec(ps)["inputs"] == ("data.win/sounds/beep",) and
          romsound.rom_spec(ps)["capability"] == "pcgame-convert", "rom-sound rom_spec")
    check(romsound.run(ps, sf)["SE_PCTEST.xwb"][:4] == b"DNBW", "rom-sound: a bank from the sound")
    for bad, part, what in (({"file": "data.win/sprites/hero"}, "sounds/<name>", "a sound path that is no sound"),
                            ({"file": "data.win/sounds/../x"}, "sounds/<name>", "a .. in a sound path"),
                            ({"seconds": 1, "x": 1}, "unknown key", "an unknown key")):
        refused(lambda bad=bad: romsound.parse({"rom": "GESTALT-STEAM", "sounds": {"b": dict(
            {"format": "pc-wav", "file": "data.win/sounds/beep"}, **bad)}, "banks": [
            {"name": "SE_X", "to": "package:data/sound/", "cues": [{"name": "SE_X_0", "sound": "b"}]}]}), part, what)
    refused(lambda: romsound.parse({"rom": "RKS-STEAM", "sounds": {"b": {"format": "pc-wav", "file":
                                                                         "data.win/sounds/beep"}}, "banks": [
        {"name": "SE_X", "to": "package:data/sound/", "cues": [{"name": "SE_X_0", "sound": "b"}]}]}), "format",
            "pc-wav on another game")


# ------------------------------------------------------------------------------------------------ golden
def _read_back(frames_bytes, frames, files_out, origin):
    """The sprite's frames read back as the game's: every pixel of alpha 128 or more drawn, nothing else, at the
    frames' origin."""
    from hodlib import sotn_sprites as ss
    fl = pcgames.unpack_frames(frames_bytes)
    doc = ss.OpdDoc(files_out["p_t.opd"])
    pages = [ss.csr_pixels(files_out[n if n.endswith(".csr") else n + ".csr"]) for n in doc.texture_names()]
    ok = True
    for i, n in enumerate(frames):
        _nm, w, h, ox, oy, px = fl[n]
        ax, ay = (ox, oy) if origin == "game" else (w // 2, h)
        mask = {(x - ax, y - ay) for y in range(h) for x in range(w) if px[4 * (y * w + x) + 3] >= 128}
        got = set()
        for (x, y, page, u, v, pw_, ph_, _fl) in doc.frame_parts(i):
            pw, _ph, pp = pages[page]
            got |= {(x + c, y + r) for r in range(ph_) for c in range(pw_) if pp[(v + r) * pw + u + c]}
        ok = ok and got == mask and bool(mask)
    return ok


def golden(tmp):
    print("-- the player's own installs")
    from hodlib import test_romart
    read = test_romart.game_reader()
    for exe, path, code, accept, sprite, frames, origin, icon in (
            ("touhou_luna_nights.exe", LUNA, "LUNANIGHTS-STEAM", "touhou_luna_nights.exe",
             "data.win/sprites/player_stop", (0, 1, 5, 20), "game",
             {"file": "data.win/sprites/item_time_up", "frame": 0, "size": [14, 16]}),
            ("Gestalt.exe", GESTALT, "GESTALT-STEAM", "GameAssembly.dll",
             "Gestalt_Data/sharedassets2.assets/sprites/aletheia_revamp_idle_", (0, 1, 2, 7), "bottom-center",
             {"file": "Gestalt_Data/sharedassets0.assets/textures/iconset_16x16_gear_weapons", "frame": 0,
              "rect": [0, 0, 16, 16]}),
            ("LaMulana2.exe", LAMULANA2, "LAMULANA2-STEAM", LM2_DLL,   # (Unity 2017.2; Lumisa, a Sprite Atlas set)
             "LaMulana2_Data/resources.assets/sprites/p/a2495e0f", (0, 1, 3, 40), "bottom-center",
             {"file": "LaMulana2_Data/resources.assets/textures/icons_itemmenu", "frame": 0,
              "rect": [1, 1, 32, 32], "size": [16, 16]})):
        if not os.path.isfile(path):
            print("skip: %s is not here" % path)
            continue
        res = resources.Resources(os.path.join(tmp, exe), "pc-" + exe, _block(
            accept, SHA[accept], {sprite: SHA[sprite], icon["file"]: SHA[icon["file"]]}, code))
        st = res.extract("g", path)
        check(st["ready"], "%s: told by %s's sha256, the frames taken with the examples' sha256" % (exe, accept))
        if not st["ready"]:
            continue
        files = resrecipes.ResourceFiles(res.reader(), "g")
        ic = item_icons.parse({"rom": code, "sheet": "sub", "icons": [dict(icon, cell=90)]})
        rows = item_icons.pc_icon(files.read_file, ic["icons"][0])
        _w, _h, px = pcgames.picture_rgba(files.read_file(icon["file"]), 0, icon.get("rect"))
        if "size" in icon:
            px = item_icons._nearest(_w, _h, px, *icon["size"])
            _w, _h = icon["size"]
        x0, y0 = (16 - _w) // 2, (16 - _h) // 2
        check(all(rows[y0 + y][x0 + x] == px[y * _w + x] for y in range(_h) for x in range(_w)) and
              sum(1 for r in rows for c in r if c[3]) > 40, "%s: the icon, %dx%d centred" % (exe, _w, _h))
        if read is None:
            print("skip: the dev Wrexxial game is not here: the rom-sprite run needs its template")
            continue
        for mode in ("sheet", "cell"):
            src = {"format": "pc-frames", "file": sprite, "origin": origin, "palette": mode}
            p = romart.parse(_sprite(code, src, list(frames), pal=(mode == "cell")))
            out = romart.run(p, files, read)
            check(_read_back(files.read_file(sprite), frames, out, origin),
                  "%s: %s frames %s read back as the game's (palette %s)" % (exe, sprite.rsplit("/", 1)[-1],
                                                                             list(frames), mode))
        out = item_icons.run(ic, files, read)
        check(list(out) == ["icon00_sub.dds"], "%s: rom-icon writes the sub sheet" % exe)


def golden_sounds(tmp):
    for exe, path, code, accept, snd, secs in (
            ("touhou_luna_nights.exe", LUNA, "LUNANIGHTS-STEAM", "touhou_luna_nights.exe",
             "data.win/sounds/s02_shot", None),
            ("Gestalt.exe", GESTALT, "GESTALT-STEAM", "GameAssembly.dll",
             "Gestalt_Data/sharedassets2.assets/sounds/Aletheia_Jump", 0.122),
            ("Gestalt.exe", GESTALT, "GESTALT-STEAM", "GameAssembly.dll",   # (Vorbis: rebuilt as Ogg, ffmpeg decodes)
             "Gestalt_Data/sharedassets2.assets/sounds/sfx_aletheia_double_jump", 0.517),
            ("LaMulana2.exe", LAMULANA2, "LAMULANA2-STEAM", LM2_DLL,   # (Vorbis, as all of La-Mulana 2's)
             "LaMulana2_Data/sharedassets1.assets/sounds/se05_lumissa", 0.596)):
        if (snd.endswith("double_jump") or "LaMulana2" in snd) and not ffmpegtools.path():
            print("skip: no ffmpeg here for %s" % snd)
            continue
        if not os.path.isfile(path):
            print("skip: %s is not here" % path)
            continue
        wav = dumps.open_dump(path, "pc-game").read_file(snd)
        res = resources.Resources(os.path.join(tmp, "s" + exe), "pcs-" + exe, _block(accept, SHA[accept], {
            snd: sha(wav)}, code))
        check(res.extract("g", path)["ready"], "%s: the sound taken" % exe)
        sf = resrecipes.ResourceFiles(res.reader(), "g")
        smp, ch, rate = romsound.wav_pcm(pcgames.to_wav(sf.read_file(snd), snd), snd)
        check(secs is None or abs(len(smp) / ch / rate - secs) < 0.01, "%s: %s, %d ch %d Hz, %.3f s" % (
            exe, snd.rsplit("/", 1)[-1], ch, rate, len(smp) / ch / rate))
        ps = romsound.parse({"rom": code, "sounds": {"b": {"format": "pc-wav", "file": snd}}, "banks": [
            {"name": "SE_PCG", "to": "package:data/sound/", "cues": [{"name": "SE_PCG_0", "sound": "b"}]}]})
        check(romsound.run(ps, sf)["SE_PCG.xwb"][:4] == b"DNBW", "%s: rom-sound makes a bank of it" % exe)
    if os.path.isfile(LUNA) and ffmpegtools.path():
        ogg = "data/bgm00.ogg"
        data = dumps.open_dump(LUNA, "pc-game").read_file(ogg)
        res = resources.Resources(os.path.join(tmp, "sogg"), "pcs-ogg", _block(
            "touhou_luna_nights.exe", SHA["touhou_luna_nights.exe"], {ogg: sha(data)}))
        check(res.extract("g", LUNA)["ready"], "Luna Nights: its music %s taken whole (%d bytes)" % (ogg, len(data)))
        sf = resrecipes.ResourceFiles(res.reader(), "g")
        ps = romsound.parse({"rom": "LUNANIGHTS-STEAM", "sounds": {"m": {"format": "pc-wav", "file": ogg,
                                                                          "seconds": 3}},
                             "banks": [{"name": "SE_PCM", "to": "package:data/sound/", "cues": [
                                 {"name": "SE_PCM_0", "sound": "m"}]}], "trim": False})
        snd = romsound.sounds(ps, sf)["m"]
        check(abs(len(snd) / ps["channels"] / ps["rate"] - 3.0) < 0.05, "Luna Nights: the music's first 3 s, decoded "
              "by ffmpeg (%.2f s)" % (len(snd) / ps["channels"] / ps["rate"]))


def main():
    tmp = tempfile.mkdtemp(prefix="test-pcgames-")
    try:
        gm = synthetic_gamemaker(tmp)
        synthetic_unity(tmp)
        synthetic_unity2017(tmp)
        synthetic_frames()
        synthetic_resources(tmp, gm)
        synthetic_sounds(gm, os.path.join(tmp, "un"))
        golden(tmp)
        golden_sounds(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("\n%d failed" % len(FAILS) if FAILS else "\nall passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
