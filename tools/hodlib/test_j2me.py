"""Checks for J2ME phone games as a ROM-art source: Castlevania: Order of Shadows's .jar (hodlib/j2me.py), its dump
kind (dumps.py j2me-jar), resources rules (resources.py), the j2me-frames / rom-icon / j2me-midi recipes (romart.py,
item_icons.py, romsound.py), the Level Editor's ROM tiles (romtiles.py), soundtrack packs (rommusic.py), the Mod
Loader's Art & Sounds page (artbrowse.py) and the Enemy Maker's ROM table (rom_enemy_tables.py, scratch/ownrom.py).
docs/research/ROM_ART_RECIPES.md section 22 has the formats.

  python tools/hodlib/test_j2me.py

Synthetic (always): a small .jar made here (a manifest naming the game, metainfo.bin, a sprite sheet of 8-wide frames,
a room's tileset, tile map and ssguile file with one enemy, the enemy names, a MIDI file) and a .zip holding it: read
as a .jar and from the zip, the resources block taking files from both, frames, icons, a sound bank, the room drawn,
a soundtrack track, the Art & Sounds catalog, the Enemy Maker table, and what may not be named.
Golden (the player's own files, read only; each skipped when absent): OOS_JAR (default: the checkout root's
Castlevania-Order-of-Shadows_J2ME_EN_v108-Motorola-A1000.jar) and OOS_ZIP (the root's
Castlevania-Order-of-Shadows_J2ME_EN_v108.zip): both builds told by sha256, their data entries the same, 31 rooms,
the enemies' names, Desmond's frames as a rom-sprite sprite (with the dev game's template), an item icon, a song's start
as a bank, and a room as ROM tiles. Nothing is written but a temporary folder.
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
REPO = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from hodlib import dumps, item_icons, j2me, resources, resrecipes, romart, romsound, romtiles  # noqa: E402

FAILS = []
OOS_JAR = os.environ.get("OOS_JAR", os.path.join(REPO, "Castlevania-Order-of-Shadows_J2ME_EN_v108-Motorola-A1000.jar"))
OOS_ZIP = os.environ.get("OOS_ZIP", os.path.join(REPO, "Castlevania-Order-of-Shadows_J2ME_EN_v108.zip"))
# (the v1.0.8 data entries the golden checks and the examples take, sha256: the same in both builds)
SHA = {"metainfo.bin": "c0f8e1af929fe4e2cc0963bc108ab6b5c99d422fb9fbcb8c4bcf7a1d67b9fe08",
       "35": "ccc6a6ccd2d8c88961521be40f94034a19a9320b916723188bc949a438efb82a",
       "36": "1c638ea0967c6ca24968849e880f5110c34fb15d81dca6324b106cca8828b805",
       "40": "218149bc9ee35f176545ce29ccda4af9c4c0bca4a4f2f2545098116b84e2ba60",
       "186": "bcbb7c12ddb9f4e4c37ebb1774605652a68897f7c7748ada4e0b2e39bdbb93f3"}
TPL = {"opd": "dlc:04/data/enemy/DLL_FCbat/p_FCbat.opd", "csr": "dlc:04/data/enemy/DLL_FCbat/f_FCbat.csr",
       "col": "dlc:04/data/enemy/DLL_FCbat/c_FCbat.col"}


def check(cond, what):
    print(("ok    " if cond else "FAIL  ") + what)
    if not cond:
        FAILS.append(what)


def refused(fn, part, what, errors=(romart.RomArtError, romsound.RomSoundError, resources.ResourceError,
                                     item_icons.IconError, romtiles.RomTilesError, dumps.DumpError)):
    try:
        fn()
    except errors as e:
        check(part in str(e), "%s (%s)" % (what, e))
        return
    check(False, what + " (nothing raised)")


def sha(b):
    return hashlib.sha256(b).hexdigest()


# ------------------------------------------------------------------------------------------------ synthetic
def png(w, h, pixels, palette=((0, 0, 0), (255, 0, 0), (0, 0, 255), (0, 255, 0))):
    """An indexed PNG (as the game's): pixels {(x, y): index}, the rest index 0, which is transparent."""
    from PIL import Image
    im = Image.new("P", (w, h), 0)
    im.putpalette([c for rgb in palette for c in rgb])
    for (x, y), i in pixels.items():
        im.putpixel((x, y), i)
    b = io.BytesIO()
    im.save(b, "PNG", transparency=0)
    return b.getvalue()


def tiles_png():
    """A tileset of three 8x8 tiles, opaque as the game's: tile 0 black, tile 1 red, tile 2 blue."""
    from PIL import Image
    im = Image.new("RGB", (24, 8), (0, 0, 0))
    for y in range(8):
        for x in range(8):
            im.putpixel((8 + x, y), (255, 0, 0))
            im.putpixel((16 + x, y), (0, 0, 255))
    b = io.BytesIO()
    im.convert("P").save(b, "PNG")
    return b.getvalue()


# (a sheet of three 8-wide frames, 8 high: frame 0 a red 2x4 block on its bottom, frame 1 a blue pixel, frame 2 empty)
SHEET = png(24, 8, dict([((3 + x, 4 + y), 1) for x in range(2) for y in range(4)] + [((10, 1), 2)]))
TILES = tiles_png()
W, H = 4, 2
CELLS = [0, 1, 2, 1, 2, 2, 0, 1]
MAP = struct.pack(">3i", 8, W, H) + struct.pack(">%di" % (W * H), *CELLS)
ROOM = (j2me.SSGUILE + struct.pack("<3i", 8, W, H) + struct.pack("<%di" % (W * H), *([8] * 4 + [0] * 4)) +
        struct.pack("<i", 2) + struct.pack("<4i", 2, 5, 1, 1) + struct.pack("<5i", 1, 0, 0, 10, -1) +
        struct.pack("<4i", 3, 2, 2, 0) + struct.pack("<2i", 7, 7) + b"ssguile end     ")
NAMES = b"SKELETON\r\nBONE THING\r\n"


def midi(notes=((60, 0, 240),), division=480, tempo=500000):
    """A format 0 MIDI: notes (key, start tick, length ticks) on channel 0, program 80."""
    ev = [(0, b"\xff\x51\x03" + tempo.to_bytes(3, "big")), (0, b"\xc0\x50")]
    for k, t, n in notes:
        ev += [(t, bytes([0x90, k, 100])), (t + n, bytes([0x80, k, 0]))]
    ev.sort(key=lambda e: e[0])
    body, last = b"", 0
    for t, e in ev:
        d, v = t - last, []
        v.append(d & 0x7F)
        d >>= 7
        while d:
            v.insert(0, 0x80 | (d & 0x7F))
            d >>= 7
        body += bytes(v) + e
        last = t
    body += b"\x00\xff\x2f\x00"
    return b"MThd" + struct.pack(">IHHH", 6, 0, 1, division) + b"MTrk" + struct.pack(">I", len(body)) + body


MIDI = midi(((60, 0, 480), (64, 480, 480)))
# (resources: 10 a sheet [1, 8]; 20 a tileset [0, 8] with 21 its map, 22 its room file; 30 a MIDI; 259 the names)
RES = {"10": SHEET, "20": TILES, "21": MAP, "22": ROOM, "30": MIDI, "259": NAMES}


def metainfo(props, n=260):
    recs = b"".join(struct.pack(">4I", i, 0, 0, 0) for i in range(n))
    body = b""
    for rid, vals in props.items():
        body += struct.pack(">II", rid, len(vals))
        for v in vals:
            body += struct.pack(">Ii", 0, v) if isinstance(v, int) else struct.pack(">I", 1) + v.encode() + b"\0"
    total = 16 + len(recs) + len(body)
    return struct.pack(">4I", total, n, 0, len(body)) + recs + body


META = metainfo({10: [1, 8], 20: [0, 8]})
MANIFEST = ("Manifest-Version: 1.0\r\nMIDlet-Name: %s\r\nMIDlet-Vendor: %s\r\nMIDlet-Version: 1.0.8\r\n" % (
    j2me.MIDLET_NAME, j2me.MIDLET_VENDOR)).encode()


def make_jar(extra=None, manifest=MANIFEST, meta=META):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("META-INF/MANIFEST.MF", manifest)
        z.writestr("MainMidlet.class", b"\xca\xfe\xba\xbe")
        if meta is not None:
            z.writestr("metainfo.bin", meta)
        for k, v in dict(RES, **(extra or {})).items():
            z.writestr(k, v)
    return b.getvalue()


JAR = make_jar()


def synthetic_jar(tmp):
    print("-- synthetic: the .jar and a .zip of it")
    jp = os.path.join(tmp, "game.jar")
    open(jp, "wb").write(JAR)
    zp = os.path.join(tmp, "collection.zip")
    other = make_jar(manifest=MANIFEST.replace(b"Order of Shadows", b"Lords of Shadow"))
    with zipfile.ZipFile(zp, "w") as z:
        z.writestr("readme.txt", b"hi")
        z.writestr("Another Game.jar", other)
        z.writestr("Castlevania Order of Shadows (a).jar", JAR)
    for path, label in ((jp, "the .jar"), (zp, "a .zip holding it (and another game's .jar)")):
        d = dumps.open_dump(path, "j2me-jar")
        check(d.kind == "j2me-jar" and d.game_code == "OOS-J2ME" and d.ident["build"] == "other" and
              d.read_file("10") == SHEET and dumps.dump_sha256(d, path) == sha(JAR),
              "%s: opened, game code OOS-J2ME, build other, sha256 the .jar's: %s" % (label, d.label))
    check(d.member == "Castlevania Order of Shadows (a).jar" and d.builds == ["other"], "the zip's game .jar picked")
    check(set(d.listing()) == set(RES) | {"metainfo.bin"}, "listing: the numbered resources and metainfo.bin only")
    for path, part, what in (("../10", "not a resource", "a path with .."), ("MainMidlet.class", "not a resource",
                                                                               "a class file"),
                             ("99", "no resource", "a resource that is not there"), ("010", "not a resource",
                                                                                     "a number with a leading 0")):
        refused(lambda path=path: d.read_file(path), part, what)
    refused(lambda: d.read_range(0, 4), "resource numbers", "no ranges")
    check(dumps.pick_extensions("j2me-jar") == (".jar", ".zip"), "the player picks a .jar or a .zip")
    bad = os.path.join(tmp, "bad.jar")
    open(bad, "wb").write(make_jar(manifest=MANIFEST.replace(b"Konami Digital Entertainment", b"Someone")))
    refused(lambda: dumps.open_dump(bad, "j2me-jar"), "neither", "a .jar of another vendor")
    open(bad, "wb").write(make_jar(meta=None))
    refused(lambda: dumps.open_dump(bad, "j2me-jar"), "neither", "a .jar without metainfo.bin")
    open(bad, "wb").write(b"PK\x03\x04 not a zip")
    refused(lambda: dumps.open_dump(bad, "j2me-jar"), "can open", "a damaged .jar")
    nz = os.path.join(tmp, "none.zip")
    with zipfile.ZipFile(nz, "w") as z:
        z.writestr("Another Game.jar", other)
    refused(lambda: dumps.open_dump(nz, "j2me-jar"), "no .jar of Castlevania", "a zip of another game's .jar")
    refused(lambda: dumps.open_dump(jp, "nds-rom"), "", "a .jar is not an NDS ROM")
    return jp, zp


def synthetic_formats(jp):
    print("-- synthetic: metainfo.bin, frames, rooms, enemies")
    d = j2me.Jar(jp)
    props = d.meta()
    check(props == {10: [1, 8], 20: [0, 8]}, "metainfo.bin's properties")
    check(j2me.metainfo(metainfo({0: ["ab c"], 5: [1, 20]})) == {0: ["ab c"], 5: [1, 20]}, "a string property")
    refused(lambda: j2me.metainfo(META[:-2]), "do not match", "metainfo.bin cut short")
    refused(lambda: j2me.metainfo(META[:16]), "do not match", "metainfo.bin of its header only")
    refused(lambda: j2me.metainfo(metainfo({300: [1]})), "damaged", "a property of a resource past its list")
    bad = bytearray(metainfo({10: [1, 8]}))
    bad[-8:-4] = struct.pack(">I", 7)
    refused(lambda: j2me.metainfo(bytes(bad)), "unknown property type", "an unknown property type")
    check(j2me.frame_rects(SHEET, props, 10) == [[0, 0, 8, 8], [8, 0, 8, 8], [16, 0, 8, 8]],
          "frames: cells of the frame width, full height")
    check(j2me.frame_rects(SHEET, {}, 10) == [[0, 0, 24, 8]], "no frame width: one frame, the whole picture")
    check(j2me.frame_rects(SHEET, {10: [1, 7]}, 10) == [[0, 0, 7, 8], [7, 0, 7, 8], [14, 0, 7, 8]],
          "a part cell at the right is left out (24 // 7)")
    refused(lambda: j2me.frame_rects(b"GIF89a", props, 10), "not a PNG", "a picture that is not a PNG")
    rs = j2me.rooms(d)
    check(rs == [{"room": 0, "tiles": 20, "map": 21, "file": 22, "w": W, "h": H}], "rooms: tileset, map, room file")
    check(j2me.room_map(MAP) == (W, H, CELLS), "the tile map")
    w, h, flags, objs = j2me.room_objects(ROOM)
    check((w, h) == (W, H) and flags[:4] == [8] * 4 and objs == [(2, 1, 1, [1, 0, 0, 10, -1]), (3, 2, 0, [7, 7])],
          "the ssguile file: cell flags and objects")
    refused(lambda: j2me.room_map(MAP[:-4]), "size does not match", "a tile map cut short")
    refused(lambda: j2me.room_objects(b"ssguile v1.0    " + ROOM[16:]), "not an ssguile", "another ssguile version")
    refused(lambda: j2me.room_objects(ROOM[:60]), "ends early", "a room file cut short")
    pic = j2me.room_picture(d, 0, "layer")
    check(pic.shape == (16, 32, 4) and tuple(pic[0, 0]) == (0, 0, 0, 255) and tuple(pic[0, 8]) == (255, 0, 0, 255)
          and tuple(pic[8, 31]) == (255, 0, 0, 255) and tuple(pic[15, 16]) == (0, 0, 0, 255),
          "the room drawn: each cell's tile")
    t = j2me.room_picture(d, 0, "tiles")
    check(t.shape == (8, 128, 4) and tuple(t[0, 8]) == (255, 0, 0, 255) and tuple(t[0, 16]) == (0, 0, 255, 255)
          and not t[0, 24:].any(), "its tiles: the three the map uses, in rows of 16")
    refused(lambda: j2me.room_picture(d, 1, "layer"), "no room 1", "a room past the last")
    d2 = j2me.Jar(data=make_jar({"21": struct.pack(">3i", 8, 1, 1) + struct.pack(">i", 3),
                                 "22": j2me.SSGUILE + struct.pack("<3i", 8, 1, 1) + struct.pack("<2i", 0, 0)}))
    refused(lambda: j2me.room_picture(d2, 0, "layer"), "does not have", "a tile number past the tileset")
    check(j2me.enemy_sheets(d) == {10: (1, "BONE THING")}, "enemies: the sheet a type 2 object places, its kind's name")
    st, rate = j2me.midi_pcm(MIDI, "the MIDI", 0.5)
    check(rate == 44100 and len(st) == 2 * 22050 and max(abs(v) for v in st) > 1000, "a MIDI's first 0.5 s rendered "
          "(stereo 44.1 kHz)")
    refused(lambda: j2me.midi_pcm(midi(((60, 4800, 10),)), "the MIDI", 1), "no note", "a MIDI silent at its start")
    refused(lambda: j2me.midi_pcm(b"RIFF", "the MIDI", 1), "not a MIDI", "not a MIDI file")


def _block(files, accept=None):
    return {"sources": [{"id": "oos", "kind": "j2me-jar", "label": "Order of Shadows (.jar)", "accept": accept or [
        {"id": "any", "label": "v1.0.8", "game_code": "OOS-J2ME", "files": {"metainfo.bin": sha(META)}}]}],
        "files": [{"name": "raw/oos/" + p, "from": "oos", "get": {"path": p}, "sha256": h} for p, h in files.items()]}


def synthetic_resources(tmp, jp, zp):
    print("-- synthetic: the resources block")
    taken = {"metainfo.bin": sha(META), "10": sha(SHEET), "30": sha(MIDI)}
    for path, name in ((jp, "the .jar"), (zp, "the zip")):
        res = resources.Resources(os.path.join(tmp, "res-" + name[4:7]), "oos-test-" + name[4:7], _block(taken))
        st = res.extract("oos", path)
        check(st["ready"], "taken from %s: told by game code and metainfo.bin's sha256" % name)
    files = resrecipes.ResourceFiles(res.reader(), "oos")
    check(files.read_file("10") == SHEET, "a resource as a recipe reads it")
    whole = _block(taken, [{"id": "jar", "label": "this .jar", "game_code": "OOS-J2ME", "sha256": sha(JAR)}])
    res = resources.Resources(os.path.join(tmp, "res-whole"), "oos-whole", whole)
    check(res.extract("oos", zp)["ready"], "a whole-file sha256 is the .jar's, also out of a zip")
    other = _block(taken, [{"id": "x", "label": "x", "game_code": "OOS-J2ME", "files": {"metainfo.bin": "0" * 64}}])
    res = resources.Resources(os.path.join(tmp, "res-other"), "oos-other", other)
    refused(lambda: res.extract("oos", jp), "", "another release's files: refused")
    return files


def _sprite(src, frames, pal=None):
    return {"rom": "OOS-J2ME", "sources": {"s": src}, "template": TPL,
            "sprites": [{"opd": "p_t.opd", "pages": "f_t", "col": "c_t.col", "to": "package:data/x/", "pack": "rows",
                         "frames": [dict({"src": "s", "frame": n}, **({"palette": n} if pal else {})) for n in frames],
                         "palettes": [{"src": "s", "index": k} for k in (range(max(frames) + 1) if pal else [0])]}]}


def _bank(sound):
    return {"rom": "OOS-J2ME", "sounds": {"s": sound}, "banks": [{"name": "SE_OOSTEST", "to": "package:data/sound/",
                                                                   "cues": [{"name": "SE_OOSTEST_0", "sound": "s"}]}]}


def synthetic_params(files):
    print("-- synthetic: params")
    p = romart.parse(_sprite({"format": "j2me-frames", "file": "10"}, [0, 1]))
    spec = romart.rom_spec(p)
    check(spec["kind"] == "j2me-jar" and spec["inputs"] == ("10", "metainfo.bin") and spec["capability"] ==
          "oos-convert", "rom_spec: the picture and metainfo.bin, oos-convert")
    srcs = romart._open_sources(p["sources"], files, {})
    check(srcs["s"].image(0)[:4] == (-1, -4, 2, 4) and srcs["s"].image(1)[:4] == (-2, -7, 1, 1) and
          srcs["s"].image(2) == (0, 0, 0, 0, []), "frames as the game cuts them: trimmed, origin at the bottom centre")
    p = romart.parse(_sprite({"format": "j2me-frames", "file": "10", "rects": [[8, 0, 8, 8]], "origin": "top-left"},
                             [0]))
    check(romart.rom_spec(p)["inputs"] == ("10",), "own rects: metainfo.bin not needed")
    check(romart._open_sources(p["sources"], files, {})["s"].image(0)[:4] == (2, 1, 1, 1), "a rect, origin top-left")
    for bad, part, what in (({"file": "data/10"}, "resource number", "a path"),
                            ({"file": 10}, "resource number", "a number not as text"),
                            ({"rects": []}, "rects is", "no rects"),
                            ({"origin": "middle"}, "origin is", "an unknown origin"),
                            ({"palette": "frame"}, "palette is", "an unknown palette mode"),
                            ({"colours": 16}, "colours", "16 colours"),
                            ({"cell": [8, 8]}, "unknown key", "a png-sheet key")):
        refused(lambda bad=bad: romart.parse(_sprite(dict({"format": "j2me-frames", "file": "10"}, **bad), [0])),
                part, what)
    refused(lambda: romart.parse(dict(_sprite({"format": "j2me-frames", "file": "10"}, [0]), rom="CSPLUS-STEAM")),
            "format is", "j2me-frames on another game")
    refused(lambda: romart.parse(_sprite({"format": "png-sheet", "file": "data/a.png", "cell": [8, 8]}, [0])),
            "format is", "png-sheet on Order of Shadows")
    ic = item_icons.parse({"rom": "OOS-J2ME", "sheet": "sub", "icons": [{"cell": 90, "file": "10", "frame": 0},
                                                                        {"cell": 91, "file": "10",
                                                                         "rect": [0, 0, 24, 8], "size": [12, 4]}]})
    check(item_icons.rom_spec(ic)["inputs"] == ("10", "metainfo.bin") and item_icons.rom_spec(ic)["capability"] ==
          "oos-convert", "rom-icon rom_spec: the picture and metainfo.bin (a frame)")
    rows = item_icons.j2me_icon(files.read_file, ic["icons"][0])
    check(rows[8][4] == (0, 0, 0, 0) and rows[8][7] == (255, 0, 0, 255) and rows[4][7] == (0, 0, 0, 0),
          "an icon: frame 0, centred, palette transparency kept")
    rows = item_icons.j2me_icon(files.read_file, ic["icons"][1])
    check(sum(1 for r in rows for px in r if px[3]) > 0, "an icon from a rect, shrunk")
    for bad, part, what in (({"frame": 0, "rect": [0, 0, 8, 8]}, "one of frame or rect", "both a frame and a rect"),
                            ({"rect": [0, 0, 24, 8]}, "give a size", "a rect over 16 wide without a size"),
                            ({"file": "x.png", "frame": 0}, "resource number", "a file name")):
        b = dict({"cell": 90, "file": "10"}, **bad)
        refused(lambda b=b: item_icons.parse({"rom": "OOS-J2ME", "sheet": "sub", "icons": [b]}), part, what)
    refused(lambda: item_icons.parse({"rom": "OOS-J2ME", "sheet": "sub", "icons": [{"cell": 90, "file": "10"}]}),
            "one of frame or rect", "neither a frame nor a rect")
    far = item_icons.parse({"rom": "OOS-J2ME", "sheet": "sub", "icons": [{"cell": 90, "file": "10", "frame": 3}]})
    refused(lambda: item_icons.j2me_icon(files.read_file, far["icons"][0]), "3 frames", "a frame past the last")
    ps = romsound.parse(_bank({"format": "j2me-midi", "file": "30", "seconds": 1}))
    check(romsound.rom_spec(ps)["inputs"] == ("30",) and romsound.rom_spec(ps)["capability"] == "oos-convert",
          "rom-sound rom_spec: the MIDI, oos-convert")
    out = romsound.run(ps, files)
    check(out["SE_OOSTEST.xwb"][:4] == b"DNBW", "rom-sound: a bank from the MIDI (built-in synth)")
    snd = romsound.sounds(ps, files)["s"]
    check(abs(len(snd) - 22050) < 2000 and max(abs(v) for v in snd) > 1000, "its first second at 22,050 Hz mono "
          "(%d samples)" % len(snd))
    for bad, part, what in (({"file": "30.mid"}, "number in the .jar", "a file name"),
                            ({"format": "png-game-wav"}, "format", "png-game-wav on Order of Shadows")):
        refused(lambda bad=bad: romsound.parse(_bank(dict({"format": "j2me-midi", "file": "30"}, **bad))), part, what)
    nm = romsound.parse(_bank({"format": "j2me-midi", "file": "10"}))
    refused(lambda: romsound.run(nm, files), "not a MIDI", "a picture named as a MIDI")


def synthetic_romtiles(tmp, jp, zp):
    print("-- synthetic: ROM tiles (the Level Editor)")
    keep = romtiles.SOURCES
    romtiles.SOURCES = os.path.join(tmp, "rom_sources.json")
    try:
        for path in (jp, zp):
            check(romtiles.add_source(path) == "OOS-J2ME", "ROM tiles: %s picked" % os.path.basename(path))
        st = [g for g in romtiles.status() if g["game"] == "OOS-J2ME"][0]
        check(st["have"] and st["kind"] == "j2me-jar", "listed as the player's")
        rs = romtiles.rooms("OOS-J2ME")
        check(rs == [{"sector": 0, "room": 0, "layers": [{"layer": 0, "w": 32, "h": 16, "z": 0, "scroll": 1}]}],
              "one room, one layer, its size in pixels")
        r = {"game": "OOS-J2ME", "sector": 0, "room": 0, "layer": 0, "part": "layer", "scale": 2}
        pic = romtiles.render(r, check=False)
        check(pic.shape == (32, 64, 4), "scale 2: an 8x8 tile is a 16 px cell")
        r["sha256"] = romtiles.picture_sha(pic)
        check(romtiles.render(r).shape == pic.shape, "the recipe's sha256 holds")
        refused(lambda: romtiles.render(dict(r, room=1)), "no room 0-1", "a room past the last")
        refused(lambda: romtiles.render(dict(r, layer=1)), "layer 1", "a second layer")
        bad = os.path.join(tmp, "x.txt")
        open(bad, "w").write("x")
        refused(lambda: romtiles.add_source(bad), ".jar", "a file that is no ROM nor .jar")
    finally:
        for c, g in list(romtiles._OPEN.items()):
            if c == "OOS-J2ME":
                g[3].dump.close()
                romtiles._OPEN.pop(c, None)
        romtiles.SOURCES = keep


def synthetic_tools(tmp, jp, zp):
    print("-- synthetic: soundtrack packs, the Art & Sounds page, the Enemy Maker table")
    from hodlib import artbrowse, rommusic
    from hodlib.scratch import ownrom
    for path in (jp, zp):
        with rommusic.open_rom(path) as rom:
            items = rommusic.music_list(rom)
            check(rom.code == "OOS-J2ME" and rom.kind == "j2me-jar" and
                  [i["source"] for i in items] == [{"format": "j2me-midi", "file": "30"}],
                  "rom-music: %s opened, its MIDI listed" % os.path.basename(path))
            p = rommusic.parse({"rom": "OOS-J2ME", "rate": 22050, "channels": 2, "tracks": [
                {"cue": "BGM_OOS_TEST", "source": items[0]["source"], "loop": "auto", "seconds": 10}]})
            out = rommusic.render(p, rom)["BGM_OOS_TEST"]
            check(out["info"]["loop"] and out["info"]["loop_start"] == 0 and 1 < out["info"]["seconds"] < 2.5,
                  "rom-music: the MIDI looped whole (%s s)" % out["info"]["seconds"])
    for bad, part in (({"file": "a.mid"}, "MIDI resource's number"), ({"file": "30", "seconds": 2}, "unknown")):
        refused(lambda bad=bad: rommusic.parse({"rom": "OOS-J2ME", "tracks": [
            {"cue": "BGM_X", "source": dict({"format": "j2me-midi"}, **bad)}]}), part,
            "rom-music source %s" % bad, errors=(rommusic.RomMusicError,))
    refused(lambda: rommusic.parse({"rom": "AAME", "tracks": [{"cue": "BGM_X", "source": {
        "format": "j2me-midi", "file": "30"}}]}), "not in", "a j2me-midi track for a GBA game",
        errors=(rommusic.RomMusicError,))
    artbrowse.configure(os.path.join(tmp, "browse"))
    try:
        src = artbrowse.add_source("j2me-jar", jp)
        check([g["code"] for g in artbrowse.games_of(src["id"])] == ["OOS-J2ME"], "Art & Sounds: the .jar is the game")
        c = artbrowse.catalog(src["id"], -1, "OOS-J2ME")
        c = {k: [i for i in c[k] if i["from"] == "found"] if k in ("sprites", "sounds", "icons") else c[k] for k in c}
        sp = {i["spec"]["file"]: i for i in c["sprites"]}
        check(set(sp) == {"10", "20"} and sp["10"]["group"] == "enemies" and sp["10"]["label"].startswith("Bone Thing (resource 10), 3 frames")
              and [i["spec"] for i in c["sounds"]] == [{"format": "j2me-midi", "file": "30"}] and not c["notes"],
              "Art & Sounds: the pictures (the enemy's sheet named), the MIDI listed")
        o = artbrowse.open_sprite(src["id"], -1, "OOS-J2ME", sp["10"]["spec"])
        check(len(o["frames"]) == 2 and artbrowse.frame_png(o["key"], 1)[:4] == b"\x89PNG", "Art & Sounds: the sheet's "
              "frames with pixels (the third is empty), drawn")
        wav = artbrowse.sound_wav(src["id"], -1, "OOS-J2ME", dict(c["sounds"][0]["spec"], seconds=1))
        check(wav[:4] == b"RIFF" and len(wav) > 40000, "Art & Sounds: the MIDI played")
        rows = artbrowse.icon_png(src["id"], -1, "OOS-J2ME", {"file": "10", "frame": 0})
        check(rows[:4] == b"\x89PNG", "Art & Sounds: a frame as an icon")
        snip = artbrowse.snippet({"source": src["id"], "member": -1, "code": "OOS-J2ME", "what": "sprite",
                                  "spec": sp["10"]["spec"], "frames": [0, 1], "name": "zomb"})
        acc = snip["fragment"]["resources"]["sources"][0]["accept"][0]
        check(acc["game_code"] == "OOS-J2ME" and set(acc["files"]) == {"10", "metainfo.bin"},
              "Art & Sounds: a sprite snippet pins the sheet and metainfo.bin")
    finally:
        for k in list(artbrowse._OPEN):
            artbrowse._close(k)
    sys.path.insert(0, TOOLS)
    import rom_enemy_tables as ret
    t = ret.oos_table(zp)
    e = t["enemies"]
    check(t["kind"] == "j2me-jar" and t["accept"][0]["files"] == {"metainfo.bin": sha(META)} and len(e) == 1 and
          e[0]["id"] == "bone_thing" and e[0]["name"] == "Bone Thing" and len(e[0]["frames"]) == 3 and e[0]["anims"] == [] and
          t["sounds"]["midi"] == ["30"], "Enemy Maker table: the room's enemy, its frames, no animations, the MIDI")
    check(ret.oos_table(jp) == t, "Enemy Maker table: the same from the .jar and from the zip")
    t = dict(t, id="oos")
    check(ownrom.sound_spec(t, "30") == {"format": "j2me-midi", "file": "30"}, "Enemy Maker: a MIDI picked")
    refused(lambda: ownrom.sound_spec(t, 30), "no MIDI", "a MIDI picked by a number, not its resource name",
            errors=(ownrom.RomError,))
    # (the editor's Use: a table enemy without animations gets one, every frame, so a patrol or a projectile still
    # names one: review round 2, 2026-12-05)
    import json
    from hodlib.scratch import ownedit
    from hodlib.scratch.selftest_m4 import _enemymaker
    keep = ownrom.DATA_DIR, ownrom.TABLES_DIR
    ownrom.DATA_DIR, ownrom.TABLES_DIR = os.path.join(tmp, "loader"), os.path.join(tmp, "tables")
    try:
        os.makedirs(ownrom.TABLES_DIR)
        with open(os.path.join(ownrom.TABLES_DIR, "oos.json"), "w", encoding="utf-8") as f:
            json.dump(ret.oos_table(jp), f)
        em = _enemymaker()
        check(em.own_rom_take({"table": "oos", "path": zp})["ready"], "Enemy Maker: the zip taken for the table")
        first = em.own_rom_use({"enemy": {"name": "t", "own": ownedit.new_own("zqoos", 0x87C00000)}, "table": "oos",
                                "id": "bone_thing"})["own"]
        own = dict(first, anims=[{"name": "a", "keys": [[0, 5]]}, {"name": "b", "keys": [[1, 5]]}],
                   move=dict(first["move"], think="patrol", gravity=True, box=[-4, -8, 4, 0],
                             patrol={"idle": 0, "walk": 1}),
                   shots=[{"name": "bolt", "anim": 1}])
        use = em.own_rom_use({"enemy": {"name": "t", "own": own}, "table": "oos", "id": "bone_thing"})
        u = use["own"]
        check(u["anims"] == [{"name": "frames", "keys": [[0, 8], [1, 8]], "loop": True}] and len(u["frames"]) == 2 and
              u["move"]["patrol"]["walk"] == 0 and u["shots"][0]["anim"] == 0 and "animates it in code" in use["note"],
              "Enemy Maker Use: one stand-in animation (every frame but the third, which shows nothing), the patrol's and the projectile's clamped to it")
        snd = em.own_rom_sound({"enemy": {"name": "t", "own": u, "sounds": use["sounds"]}, "table": "oos",
                                "name": "Tune", "pick": "30"})
        check(snd["sounds"][-1] == {"name": "Tune", "rom": {"format": "j2me-midi", "file": "30"}} and
              ownrom.status(snd["own"])["ready"], "Enemy Maker: a MIDI added as the enemy's sound, its file taken")
    finally:
        ownrom.DATA_DIR, ownrom.TABLES_DIR = keep


# ------------------------------------------------------------------------------------------------ golden
def _frames_match(png_bytes, rects, frames, files_out):
    """The sprite's frames read back as the picture's frames: every opaque pixel drawn, nothing else, at the frame's
    bottom-centre origin."""
    from PIL import Image
    from hodlib import sotn_sprites as ss
    im = Image.open(io.BytesIO(png_bytes)).convert("RGBA")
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
    print("-- the player's own files")
    have = [p for p in (OOS_JAR, OOS_ZIP) if os.path.isfile(p)]
    if not have:
        print("skip: neither %s nor %s is here" % (OOS_JAR, OOS_ZIP))
        return
    jars = {}
    for p in have:
        d = j2me.Jar(p)
        jars[p] = d
        check(d.build in ("generic", "a1000") and d.read_file("metainfo.bin") and sha(d.read_file("metainfo.bin")) ==
              SHA["metainfo.bin"], "%s: %s" % (os.path.basename(p), d.label))
    if OOS_ZIP in jars:
        z = jars[OOS_ZIP]
        check(z.build == "generic" and z.builds == ["generic", "a1000"], "the zip holds both builds; the generic one "
              "is read (the first known)")
        with zipfile.ZipFile(OOS_ZIP) as zz:
            names = [n for n in zz.namelist() if n.lower().endswith(".jar")]
            a = j2me.Jar(data=zz.read([n for n in names if "(a)" in n][0]))
        check(a.build == "a1000", "the zip's (a).jar is the Motorola A1000 build")
        g = z.zip
        same = all(g.read(n) == a.zip.read(n) for n in g.namelist() if j2me.good_path(n))
        check(same and len([n for n in g.namelist() if j2me.good_path(n)]) == 261,
              "the 261 data entries are the same in both builds")
    d = jars[have[0]]
    rs = j2me.rooms(d)
    check(len(rs) == 31 and rs[0] == {"room": 0, "tiles": 93, "map": 94, "file": 95, "w": 75, "h": 26} and
          rs[-1]["tiles"] == 183, "31 rooms from resource 93, three resources each")
    en = j2me.enemy_sheets(d)
    check(en.get(5) == (0, "SKELETON") and en.get(7) == (8, "WATCHER") and en.get(16) == (27, "MINOTAUR") and
          len(en) == 13, "13 enemy sheets placed in the rooms, named by resource 259 (Skeleton, Watcher, Minotaur ...)")
    props = d.meta()
    check(len(j2me.frame_rects(d.read_file("36"), props, 36)) == 27 and
          len(j2me.frame_rects(d.read_file("35"), props, 35)) == 12,
          "Desmond: 27 upper-body frames (36) and 12 leg frames (35), 16x16 each")
    for p in have:
        files = {k: jars[p].read_file(k) for k in SHA}
        check(all(sha(v) == SHA[k] for k, v in files.items()), "%s: the examples' files' sha256" % os.path.basename(p))
    taken = {k: SHA[k] for k in ("metainfo.bin", "36", "40", "186")}
    res = resources.Resources(os.path.join(tmp, "golden"), "oos-golden", _block(taken, [
        {"id": "v108", "label": "v1.0.8", "game_code": "OOS-J2ME", "files": {"metainfo.bin": SHA["metainfo.bin"]}}]))
    check(res.extract("oos", have[-1])["ready"], "taken through a resources block from %s" % os.path.basename(have[-1]))
    files = resrecipes.ResourceFiles(res.reader(), "oos")
    ic = item_icons.parse({"rom": "OOS-J2ME", "sheet": "sub", "icons": [{"cell": 90, "file": "40", "frame": 0}]})
    rows = item_icons.j2me_icon(files.read_file, ic["icons"][0])
    from PIL import Image
    im = Image.open(io.BytesIO(files.read_file("40"))).convert("RGBA")
    ok = all(rows[4 + y][4 + x] == ((0, 0, 0, 0) if im.getpixel((x, y))[3] < 128 else im.getpixel((x, y))[:3] + (255,))
             for y in range(8) for x in range(8))
    check(ok and any(px[3] for r in rows for px in r), "the Hamburger (resource 40 frame 0, 8x8) as an icon, centred")
    ps = romsound.parse(_bank({"format": "j2me-midi", "file": "186", "seconds": 2}))
    snd = romsound.sounds(ps, files)["s"]
    check(len(snd) > 40000 and max(abs(v) for v in snd) > 1000, "resource 186's first 2 s rendered (%d samples)" %
          len(snd))
    from hodlib import test_romart
    read = test_romart.game_reader()
    if read is None:
        print("skip: the older PC build is not here: the rom-sprite run needs its template")
    else:
        png36 = files.read_file("36")
        rects = j2me.frame_rects(png36, props, 36)
        for mode in ("sheet", "cell"):
            p = romart.parse(_sprite({"format": "j2me-frames", "file": "36", "palette": mode}, [0, 1, 9, 26],
                                     pal=(mode == "cell")))
            out = romart.run(p, files, read)
            check(_frames_match(png36, rects, [0, 1, 9, 26], out), "Desmond's frames 0, 1, 9, 26 read back as the "
                  "picture's (palette %s)" % mode)
        check(list(item_icons.run(ic, files, read)) == ["icon00_sub.dds"], "rom-icon writes the sub sheet")
    keep = romtiles.SOURCES
    romtiles.SOURCES = os.path.join(tmp, "rom_sources.json")
    try:
        romtiles.add_source(have[-1])
        pics = [romtiles.render({"game": "OOS-J2ME", "sector": 0, "room": r, "layer": 0, "part": "layer", "scale": 1},
                                check=False) for r in range(31)]
        check(pics[0].shape == (208, 600, 4) and all(p.shape[2] == 4 and p[..., 3].all() for p in pics),
              "ROM tiles: all 31 rooms drawn (room 0 600x208, every pixel opaque as on the phone)")
    finally:
        for c in [c for c in romtiles._OPEN if c == "OOS-J2ME"]:
            romtiles._OPEN.pop(c)[3].dump.close()
        romtiles.SOURCES = keep


def main():
    tmp = tempfile.mkdtemp(prefix="test-j2me-")
    try:
        jp, zp = synthetic_jar(tmp)
        synthetic_formats(jp)
        files = synthetic_resources(tmp, jp, zp)
        synthetic_params(files)
        synthetic_romtiles(tmp, jp, zp)
        synthetic_tools(tmp, jp, zp)
        golden(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("\n%d failed" % len(FAILS) if FAILS else "\nall passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
