"""Checks for PC-98 support: the pc98-hdi dump (hodlib/dumps.py), its resources rules (resources.py), Rusty's formats
(hodlib/pc98.py) and the pc98-tbl / pc98-voice / pc98-pps sources of rom-sprite and rom-sound (romart.py, romsound.py).
docs/research/PC98_RUSTY_FORMATS.md has the formats.

  python tools/hodlib/test_pc98.py

Synthetic (always): a small HDI made here (header, PC-98 partition table, FAT12 with a folder and a two-cluster
file), an LZ stream, a one-frame sheet, the palette, PCM and table readers, the resources block's pc98-hdi rules, and
what rom-sprite / rom-sound params may not name.
Golden (the player's own files, read only; each skipped when absent): Rusty's Japanese disk (work/pc98_rusty/jp_rar/
Rusty/Rusty (C-Lab).hdi, unpacked from the rar in the checkout's root) and the English-patched one (the 46 OkuMen
zip in Downloads, read inside the zip, or its unpacked .hdi under work/pc98_rusty/en_zip/): each release is told
apart by its files' sha256 and its files taken out under its own folder; PAGE0's 88 frames (39-72 mirror 0-33),
the 72 voices ending at VOICES.PPL's end, a rom-sound bank, and (with the older PC build for the template) a
rom-sprite sprite whose frames read back as the sheet's pixels. Nothing is written but a temporary folder.
"""
import hashlib
import os
import shutil
import struct
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
REPO = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from hodlib import dumps, pc98, resources, resrecipes, romart, rompicture, romsound  # noqa: E402

FAILS = []
JP_HDI = os.path.join(REPO, "work", "pc98_rusty", "jp_rar", "Rusty", "Rusty (C-Lab).hdi")
EN_ZIP = os.path.join(os.path.expanduser("~"), "Downloads",
                      "Rusty (Japan) (T-En by 46 OkuMen v1.0.3) (Harddisk).zip")
EN_HDI = os.path.join(REPO, "work", "pc98_rusty", "en_zip", "Rusty (Japan) [T-En by 46 OkuMen v1.0.3].hdi")
# (sha256 of the player's files: the releases' JO.EXE differ, the art and sound files are the same in both)
SHA = {"JO.EXE/jpn": "25c21c494bb8b7eb1f6664ba13d34ea4042a6ee3a9596169b72e6df3d9b6b111",
       "JO.EXE/en": "94a543108e0770ad92ead333334672bdfe851569d5fcac4119db123ac8596804",
       "PAGE0.TBL": "17e630cafe100037264659d5ec8dd3c1d0c2eaf4d74cf0afe8f495678c862f93",
       "PAGE0.DAT": "62f422a691d8ab6f4ff2be031e62e5114dee2baf3e46ef97b81394baf27c1109",
       "BG1.RGB": "9c6933fb2b5a72e30445b8367f579bb8b9915f10681edc020faca829ba0e522f",
       "VOICES.PPL": "e80428b52c5c488007d3b19566a57e9365cd267d34f4f9c2eb75f41708d8cb06",
       "VOICES.PPT": "c41ccf6113a0ecffda02c28bbb20696655f02b1c5ffa8e28408b9fc0d66a8007",
       "GAMES.PPS": "72ed52b8406170190d18d7aed1fa1c611b1b9512016548ad9ccbb6372fdacf8f",
       "PAGE1.TBL": "21a23b261fa31084995750a2813828495f8102f26408c96e0630ed75a8032798",
       "PAGE1.DAT": "1c9e8a4472806611bb89cd640a580ca48d06e1e90758a4c42dfd2fdff20e9777",
       "PAGE3_1R.TBL": "5d704d4de54d442eca378b69d265f8755f911f208236f4ab1b3abd2fe1ba714b",
       "PAGE3_1R.DAT": "d8a4fa198a3e4d089e18e8ad3071b496bc0f75a838a8e3be2e76e9f7d80a19c7",
       "ENEMY1.COM": "3c416206f2c4f7d5b93eacee883a213dc6bdc53116fb9bd2479b7eb2be48aa18"}


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def refused(fn, part, what, errors=(romart.RomArtError, romsound.RomSoundError, resources.ResourceError,
                                    dumps.DumpError, pc98.Pc98Error, resrecipes.RecipeError)):
    try:
        fn()
    except errors as e:
        check(part in str(e), "%s (%s)" % (what, e))
        return
    check(False, what + ": not refused")


# ------------------------------------------------------------------------------------------------ a synthetic disk

def _dirent(name, ext, attr, cluster, size):
    return name.ljust(8).encode() + ext.ljust(3).encode() + bytes([attr]) + bytes(14) + struct.pack("<HI", cluster,
                                                                                                    size)


def make_hdi(top=b"hello", a_bin=None, game="GAME"):
    """An Anex86 HDI: 256-byte sectors, 33 sectors x 4 heads x 4 cylinders; partition 1 at cylinder 1: FAT12 with
    1024-byte logical sectors, a cluster each; root: <game>/ (cluster 2) and TOP.TXT (cluster 3); <game>/A.BIN
    (clusters 4, 5)."""
    a_bin = a_bin if a_bin is not None else bytes(range(256)) * 6   # (1536 bytes: two clusters)
    ss, secs, heads, cyl, hsize = 256, 33, 4, 4, 4096
    disk = bytearray(ss * secs * heads * cyl)
    tbl = bytearray(32)
    tbl[0], tbl[1] = 0xA1, 0x81
    struct.pack_into("<BBH", tbl, 4, 0, 0, 1)     # (IPL sector, head, cylinder)
    struct.pack_into("<BBH", tbl, 8, 0, 0, 1)     # (start sector, head, cylinder)
    struct.pack_into("<BBH", tbl, 12, 0, 0, 3)    # (end)
    tbl[16:32] = b"TEST".ljust(16)
    disk[ss:ss + 32] = tbl
    part = 1 * heads * secs * ss
    bps, total = 1024, 64
    boot = bytearray(1024)
    boot[0:3] = b"\xEB\x45\x90"
    boot[3:11] = b"NEC 5.0 "
    struct.pack_into("<HBHBHHBHHHII", boot, 11, bps, 1, 1, 2, 64, total, 0xF8, 1, secs, heads, 132, 0)
    disk[part:part + 1024] = boot
    fat = bytearray(1024)
    ents = {0: 0xFF8, 1: 0xFFF, 2: 0xFFF, 3: 0xFFF, 4: 5, 5: 0xFFF}
    for c, v in ents.items():
        at = c + c // 2
        cur = struct.unpack_from("<H", fat, at)[0]
        cur = (cur & 0x000F) | (v << 4) if c & 1 else (cur & 0xF000) | v
        struct.pack_into("<H", fat, at, cur)
    for k in range(2):
        disk[part + bps * (1 + k):part + bps * (2 + k)] = fat
    root = part + bps * 3
    disk[root:root + 64] = _dirent("VOLUME", "", 0x08, 0, 0) + _dirent(game, "", 0x10, 2, 0)
    disk[root + 64:root + 128] = _dirent("TOP", "TXT", 0x20, 3, len(top)) + b"\xE5" + _dirent("GONE", "TXT", 0x20, 3, 1)[1:]
    data = root + 64 * 32

    def cl(n):
        return data + (n - 2) * bps
    disk[cl(2):cl(2) + 96] = _dirent(".", "", 0x10, 2, 0) + _dirent("..", "", 0x10, 0, 0) + \
        _dirent("A", "BIN", 0x20, 4, len(a_bin))
    disk[cl(3):cl(3) + len(top)] = top
    disk[cl(4):cl(4) + len(a_bin)] = a_bin
    head = struct.pack("<8I", 0, 0, hsize, len(disk), ss, secs, heads, cyl).ljust(hsize, b"\0")
    return head + bytes(disk)


def synthetic_disk(tmp):
    print("-- pc98-hdi: a synthetic disk")
    path = os.path.join(tmp, "t.hdi")
    with open(path, "wb") as f:
        f.write(make_hdi())
    d = dumps.open_dump(path, "pc98-hdi")
    try:
        check(d.partition == "TEST" and d.bps == 1024 and not d.fat16, "the partition table and the FAT12 boot sector")
        check(d.read_file("TOP.TXT") == b"hello" and d.read_file("top.txt") == b"hello", "a root file, any case")
        check(d.read_file("GAME/A.BIN") == bytes(range(256)) * 6 and d.read_file("game\\a.bin") == bytes(range(256)) * 6,
              "a two-cluster file in a folder (either slash)")
        check(set(d.listing("")) == {"GAME", "TOP.TXT"} and set(d.listing("GAME")) == {"A.BIN"},
              "listings skip the volume label, deleted entries, . and ..")
        refused(lambda: d.read_file("GAME/NONE.BIN"), "not on the disk", "a missing file")
        check(d.search("A.BIN") == ["GAME/A.BIN"] and d.search("a.bin") == ["GAME/A.BIN"] and
              d.search("TOP.TXT") == ["TOP.TXT"] and d.search("GAME/A.BIN") == ["GAME/A.BIN"] and
              d.search("NONE.BIN") == [] and d.search("GAME") == [], "search: a file by name in any folder, any case")
        refused(lambda: d.read_file("GAME"), "not on the disk", "a folder is not a file")
        check(getattr(d, "codeless", False) and "game_code" not in d.ident, "no game code (codeless)")
    finally:
        d.close()
    hdi = make_hdi()
    nhd = (b"T98HDDIMAGE.R0\0".ljust(0x110, b"\0") + struct.pack("<IIHHH", 512, 4, 4, 33, 256)).ljust(512, b"\0")
    path_n = os.path.join(tmp, "t.nhd")
    with open(path_n, "wb") as f:
        f.write(nhd + hdi[4096:])
    d = dumps.open_dump(path_n, "pc98-hdi")
    try:
        check(d.geom == (4, 4, 33) and d.read_file("GAME/A.BIN") == bytes(range(256)) * 6, "a T98-Next .nhd header")
    finally:
        d.close()
    bad = bytearray(hdi)
    struct.pack_into("<I", bad, 12, 12345)   # (the data size no longer matches the geometry)
    with open(path, "wb") as f:
        f.write(bad)
    refused(lambda: dumps.open_dump(path, "pc98-hdi"), "not a PC-98", "a header whose sizes disagree")
    loop = bytearray(make_hdi())
    fat_at = 4096 + 132 * 256 + 1024
    struct.pack_into("<H", loop, fat_at + 6, (struct.unpack_from("<H", loop, fat_at + 6)[0] & 0xF000) | 4)  # 4 -> 4
    with open(path, "wb") as f:
        f.write(loop)
    d = dumps.open_dump(path, "pc98-hdi")
    try:
        refused(lambda: d.read_file("GAME/A.BIN"), "loops", "a cluster chain that loops")
    finally:
        d.close()
    nofat = bytearray(make_hdi())
    nofat[4096 + 256 + 1] = 0x00   # (the partition's system id: not FAT)
    with open(path, "wb") as f:
        f.write(nofat)
    refused(lambda: dumps.open_dump(path, "pc98-hdi"), "no MS-DOS", "a disk with no FAT partition")
    check(".hdi" in dumps.pick_extensions("pc98-hdi") and ".zip" in dumps.pick_extensions("pc98-hdi"),
          "the picker takes .hdi, .nhd and a .zip of one")
    check("pc98.py" in resrecipes.CODE_FILES, "pc98.py is part of the converters' cache key (resrecipes.CODE_FILES)")


def synthetic_resources(tmp):
    print("-- resources: pc98-hdi sources")
    top_sha = hashlib.sha256(b"hello").hexdigest()
    a_sha = hashlib.sha256(bytes(range(256)) * 6).hexdigest()
    block = {"sources": [{"id": "rusty", "kind": "pc98-hdi", "label": "Rusty", "accept": [
        {"id": "other", "label": "another release", "game_code": "PC98-RUSTY", "folder": "GAME",
         "files": {"A.BIN": "0" * 64}},
        {"id": "this", "label": "this release", "game_code": "PC98-RUSTY", "folder": "GAME",
         "files": {"A.BIN": a_sha}}]}],
        "files": [{"name": "raw/rusty/A.BIN", "from": "rusty", "get": {"path": "A.BIN"}, "sha256": a_sha}],
        "make": []}
    spec = resources.parse(block)
    check(spec["sources"][0]["accept"][1]["folder"] == "GAME", "accept: folder kept")
    path = os.path.join(tmp, "t.hdi")
    with open(path, "wb") as f:
        f.write(make_hdi())
    root = os.path.join(tmp, "hodmods")
    os.makedirs(root)
    res = resources.Resources(root, "rusty-test", block)
    d, variant = res.identify("rusty", path)
    d.close()
    check(variant == "this", "identify: the variant whose files match (no game code to compare)")
    st = res.extract("rusty", path)
    check(st["ready"], "extract: the files taken from under the variant's folder")
    rf = resrecipes.ResourceFiles(res.reader(), "rusty")
    check(rf.read_file("A.BIN") == bytes(range(256)) * 6, "ResourceFiles: by the path the recipes name")
    other = make_hdi(a_bin=b"x" * 1536)
    with open(path, "wb") as f:
        f.write(other)
    refused(lambda: res.identify("rusty", path), "its files are not those of", "a disk none of whose variants match")
    import copy
    for change, part, what in (
            (lambda b: b["sources"][0]["accept"][0].__setitem__("sha256", "0" * 64), "checked by its files",
             "a whole-image sha256 (images differ)"),
            (lambda b: b["files"][0].__setitem__("get", {"offset": 0, "size": 4}), "ROMs only",
             "a byte range of a disk"),
            (lambda b: b["sources"][0]["accept"][0].__setitem__("drive", "A"), "unknown keys",
             "an unknown accept key"),
            (lambda b: b["sources"][0]["accept"][0].__setitem__("folder", "../X"), "folder",
             "a folder that climbs out")):
        b = copy.deepcopy(block)
        change(b)
        refused(lambda: resources.parse(b), part, what)
    root2 = make_hdi(game="RUSTY")
    with open(path, "wb") as f:
        f.write(root2)
    b = copy.deepcopy(block)
    b["sources"][0]["accept"][1]["folder"] = ""
    b["sources"][0]["accept"][1]["files"] = {"TOP.TXT": top_sha}
    b["files"].append({"name": "raw/rusty/TOP.TXT", "from": "rusty", "get": {"path": "TOP.TXT"}, "sha256": top_sha})
    b["files"][0]["sha256"] = {"other": a_sha}
    res2 = resources.Resources(root, "rusty-test2", b)
    d, variant = res2.identify("rusty", path)
    d.close()
    check(variant == "this", "a variant with the game at the root (folder \"\")")
    b = copy.deepcopy(block)
    for a in b["sources"][0]["accept"]:
        a["folder"] = "*"
    b["files"].append({"name": "raw/rusty/TOP.TXT", "from": "rusty", "get": {"path": "TOP.TXT"}, "sha256": top_sha})
    res3 = resources.Resources(root, "rusty-test3", b)
    d, variant = res3.identify("rusty", path)
    d.close()
    check(variant == "this", "folder \"*\": A.BIN found under RUSTY/ without naming the folder")
    st = res3.extract("rusty", path)
    rf = resrecipes.ResourceFiles(res3.reader(), "rusty")
    check(st["ready"] and rf.read_file("A.BIN") == bytes(range(256)) * 6 and rf.read_file("TOP.TXT") == b"hello",
          "folder \"*\": every file taken from wherever it is on the disk, by its name")


def synthetic_formats():
    print("-- Rusty's formats (synthetic)")
    packed = b"LZ\x1a" + struct.pack("<I", 9) + bytes([0x07]) + b"ABC" + bytes([0xEE, 0xF3])
    check(pc98.unpack(packed) == b"ABCABCABC", "LZ: literals, then a reference into the ring (overlapping)")
    check(pc98.unpack(b"plain") == b"plain", "a file without the LZ header is as it is")
    refused(lambda: pc98.unpack(b"LZ\x1a" + struct.pack("<I", 9) + b"\x07AB"), "ends early", "a truncated stream")
    refused(lambda: pc98.unpack(b"LZ\x1a" + struct.pack("<I", 1 << 30)), "unpacks to", "a stream claiming 1 GB")
    tbl = struct.pack("<H", 1) + bytes(6) + struct.pack("<6H", 0, 0, 8, 2, 0, 0)
    dat = bytes([0xFF, 0x0F]) + bytes([0x80, 0x01]) + bytes([0x80, 0]) + bytes([0, 0]) + bytes([0x80, 0x01])
    sh = pc98.Sheet(tbl, dat, "T")
    w, h, px = sh.frame(0)
    check((w, h) == (8, 2) and px[0] == 0b1011 and px[1:8] == [0] * 7 and px[8:12] == [None] * 4 and
          px[15] == 0b1001, "a sheet frame: mask plane, then planes 0-3, bit 7 the leftmost pixel")
    check(sh.used() == {0, 0b1011, 0b1001}, "the colours a sheet draws")
    refused(lambda: sh.frame(1), "no frame 1", "a frame past the table")
    refused(lambda: pc98.Sheet(tbl, dat[:9], "T"), "past the .DAT", "a frame whose pixels run past the .DAT")
    refused(lambda: pc98.Sheet(tbl[:-12] + struct.pack("<6H", 0, 0, 12, 2, 0, 0), dat, "T"), "multiple of 8",
            "a width that is not a multiple of 8")
    pal = pc98.palette(bytes([0, 0, 0, 15, 8, 1] + [0] * 42))
    check(pal[1] == (15, 8, 1) and [pc98.rgb5(v) for v in (0, 8, 15)] == [0, 17, 31], ".RGB: R, G, B; 4 to 5 bits")
    refused(lambda: pc98.palette(bytes(47)), "not a .RGB", "a palette of the wrong size")
    check(list(pc98.pcm4(b"\xF0\x78")) == [32760, -32760, -2184, 2184], "PCM: high nibble first, levels linear")
    check(pc98.voice_table(struct.pack("<4H", 0, 10, 1, 4), 20) == [(0, 10), (16, 4)], "the voice table")
    refused(lambda: pc98.voice_table(struct.pack("<2H", 1, 8), 20), "past the voice data", "a voice past the data")
    pps = struct.pack("<HHBB", 84, 2, 0, 0) + bytes(6 * 13) + b"\x12\x34"
    d, t = pc98.pps_table(pps)
    check(t[0] == (84, 2, 0, 0) and t[1] == (0, 0, 0, 0) and d[84:86] == b"\x12\x34", "a .PPS table")
    # (EXEPACK: a 16-byte image "HELLO" + 9 x "Z" + "XY": the prefix as it is, then from the end a copy of "XY" and
    # a fill of 9 "Z"s (the last command), 0xFF padding to the paragraph, the "RB" header at CS:0)
    packed = b"HELLO" + b"Z\x09\x00\xB1" + b"XY\x02\x00\xB2" + b"\xFF\xFF"
    ephdr = struct.pack("<8H", 0, 0, 0, 0, 0, 0, 1, 1) + b"RB"
    mz = bytearray(32)
    mz[:2] = b"MZ"
    struct.pack_into("<H", mz, 8, 2)        # (header paragraphs)
    struct.pack_into("<H", mz, 0x16, 1)     # (CS: the EXEPACK header's paragraph)
    exe = bytes(mz) + packed + ephdr
    check(pc98.unexepack(exe) == b"HELLO" + b"Z" * 9 + b"XY", "EXEPACK: copy and fill commands undone from the end")
    refused(lambda: pc98.unexepack(exe[:32] + packed + ephdr[:16] + b"XX"), "not an EXEPACK", "an unpacked program")
    refused(lambda: pc98.unexepack(bytes(mz) + b"HELLO\x00\x00\xB7" + b"\x00" * 8 + ephdr), "damaged",
            "an unknown EXEPACK command")
    refused(lambda: pc98.rusty_offsets(exe), "draw code is not there", "a program without Rusty's draw code")
    # (resize: nearest neighbour, rows from the bottom, columns from the centre)
    px = [None, 1, 2, None,
          3, 4, 5, 6]
    check(pc98.resize(4, 2, px, 1, 1) == (4, 2, px), "resize 1x1 changes nothing")
    check(pc98.resize(4, 2, px, 0.5, 1) == (2, 2, [1, 2, 4, 5]), "resize: half as wide keeps the centre columns")
    check(pc98.resize(4, 2, px, 1, 1.5) == (4, 3, px[:4] + px[4:] + px[4:]),
          "resize: 1.5 times as tall repeats the bottom row (counted from the feet)")
    check(pc98.resize(4, 2, px, 2, 0.5) == (8, 1, [3, 3, 4, 4, 5, 5, 6, 6]),
          "resize: half as tall keeps the bottom row, twice as wide doubles each column")
    check(pc98.opaque_rows(4, 3, [None] * 4 + px) == 2, "opaque_rows skips the empty rows")


def synthetic_params():
    print("-- rom-sprite / rom-sound params")
    src = {"format": "pc98-tbl", "tbl": "PAGE0.TBL", "rgb": "BG1.RGB"}
    base = {"rom": "PC98-RUSTY", "sources": {"r": src},
            "template": {"opd": "opd/x/p_x.opd", "csr": "opd/x/f_x.csr", "col": "opd/x/c_x.col"},
            "sprites": [{"opd": "p_rusty.opd", "pages": "f_rusty", "col": "c_rusty.col", "to": "package:data/x/",
                         "pack": "rows", "frames": [{"src": "r", "frame": 0}], "palettes": [{"src": "r"}]}]}
    p = romart.parse(base)
    check(p["sources"]["r"] == dict(src, dat="PAGE0.DAT", black=0, origin="bottom-center", scale={
        "mode": "aspect", "pixel_aspect": 1.2, "slim": 1, "keep": "height"}),
          "pc98-tbl: dat from the tbl's name, black, origin and scale defaults (aspect corrected, height kept)")
    for scale, want, what in (
            ("none", {"mode": "none"}, "a mode name"),
            ("shanoa", {"mode": "match", "match": 46, "frame": 0, "pixel_aspect": 1.2, "slim": 1},
             "a character's name: match her height"),
            ({"mode": "match", "match": 60, "frame": 12, "slim": 0.85},
             {"mode": "match", "match": 60, "frame": 12, "pixel_aspect": 1.2, "slim": 0.85}, "match a pixel height"),
            ({"mode": "aspect", "keep": "width", "pixel_aspect": 1.25},
             {"mode": "aspect", "keep": "width", "pixel_aspect": 1.25, "slim": 1}, "aspect, width kept"),
            ({"mode": "factor", "x": 2, "y": 1.5}, {"mode": "factor", "x": 2, "y": 1.5}, "free factors")):
        b = dict(base, sources={"r": dict(src, scale=scale)})
        check(romart.parse(b)["sources"]["r"]["scale"] == want, "pc98-tbl scale: " + what)
    spec = romart.rom_spec(p)
    pg = romart.parse(dict(base, sources={"r": dict(src, origin="game", exe="JO.EXE")}))
    check(pg["sources"]["r"]["exe"] == "JO.EXE" and romart.rom_spec(pg)["inputs"] == (
        "PAGE0.TBL", "PAGE0.DAT", "BG1.RGB", "JO.EXE"), "origin game: JO.EXE is one of the run's inputs")
    p2 = romart.parse(dict(base, sources={"r": dict(src, origin="game", tbl="PAGE3_1R.TBL")}))
    check("exe" not in p2["sources"]["r"] and romart.rom_spec(p2)["inputs"] == (
        "PAGE3_1R.TBL", "PAGE3_1R.DAT", "BG1.RGB"), "origin game on an enemy sheet: no JO.EXE (the draw rule)")
    check(pc98.draw_anchor(48, 45) == (24, 45) and pc98.draw_anchor(40, 10) == (16, 10),
          "draw_anchor: the game's bottom-centre draw counts whole 8-pixel bytes (a 40-wide frame sits 16 in)")
    check(spec["kind"] == "pc98-hdi" and spec["inputs"] == ("PAGE0.TBL", "PAGE0.DAT", "BG1.RGB") and
          spec["capability"] == "pc98-convert", "rom_spec: the disk's files, capability pc98-convert")
    import copy
    for change, part, what in (
            (lambda b: b["sources"]["r"].__setitem__("tbl", "../PAGE0.TBL"), "a path", "a path that climbs out"),
            (lambda b: b["sources"]["r"].__setitem__("tbl", "PAGE0.DAT"), ".TBL", "a tbl that is not a .TBL"),
            (lambda b: b["sources"]["r"].__setitem__("black", 16), "black", "a black slot past 15"),
            (lambda b: b["sources"]["r"].__setitem__("origin", "feet"), "origin", "an unknown origin"),
            (lambda b: b["sources"]["r"].__setitem__("scale", "huge"), "mode is", "an unknown scale mode"),
            (lambda b: b["sources"]["r"].__setitem__("origin", "game"), "name it in exe", "origin game without exe"),
            (lambda b: b["sources"]["r"].__setitem__("exe", "JO.EXE"), "name it in exe", "exe without origin game"),
            (lambda b: b["sources"]["r"].update(origin="game", exe="JO.EXE", tbl="PAGE2.TBL"), "name it in exe",
             "exe with origin game on a sheet the game's tables don't place"),
            (lambda b: b["sources"]["r"].update(origin="game", tbl="PAGE1.TBL"), "name it in exe",
             "origin game on PAGE1 (the whip) without exe"),
            (lambda b: b["sources"]["r"].__setitem__("scale", {"mode": "match", "match": "dracula"}), "match is",
             "match naming no known character"),
            (lambda b: b["sources"]["r"].__setitem__("scale", {"mode": "match"}), "match names", "match with no height"),
            (lambda b: b["sources"]["r"].__setitem__("scale", {"mode": "factor", "x": 5}), "0.25 to 4",
             "a factor past 4"),
            (lambda b: b["sources"]["r"].__setitem__("scale", {"mode": "aspect", "x": 2}), "unknown keys",
             "a factor key in aspect mode"),
            (lambda b: b["sources"]["r"].__setitem__("scale", {"pixel_aspect": 3}), "pixel_aspect", "pixel aspect 3"),
            (lambda b: b["sources"]["r"].__setitem__("format", "ooe-sprite"), "format is", "another ROM's format"),
            (lambda b: b["sprites"][0].__setitem__("pack", {"pages": [{"src": "r"}]}), "ooe-sprite",
             "pack pages (ooe-sprite only)")):
        b = copy.deepcopy(base)
        change(b)
        refused(lambda: romart.parse(b), part, what)
    snd = {"rom": "PC98-RUSTY", "sounds": {
        "v": {"format": "pc98-voice", "ppl": "VOICES.PPL", "ppt": "VOICES.PPT", "index": 3},
        "e": {"format": "pc98-pps", "pps": "GAMES.PPS", "index": 1}},
        "banks": [{"name": "VX_R", "to": "package:data/sound/", "cues": [{"name": "VX_R_V", "sound": "v"},
                                                                         {"name": "SE_R_E", "sound": "e"}]}]}
    ps = romsound.parse(snd)
    check(romsound.rom_spec(ps)["inputs"] == ("VOICES.PPL", "VOICES.PPT", "GAMES.PPS"), "rom-sound: the disk's files")
    for change, part, what in (
            (lambda b: b["sounds"]["e"].__setitem__("index", 14), "index", "a PPS slot past 13"),
            (lambda b: b["sounds"]["v"].__setitem__("ppl", "VOICES.PPT"), ".PPL", "a ppl that is not a .PPL"),
            (lambda b: b["sounds"]["v"].__setitem__("sdat", "x.sdat"), "unknown", "another format's key")):
        b = copy.deepcopy(snd)
        change(b)
        refused(lambda: romsound.parse(b), part, what)


# ------------------------------------------------------------------------------------------------ golden

def _block(files, anywhere=False):
    """The resources block for Rusty's files; anywhere: each release's folder "*" (searched for by name)."""
    sha = dict(SHA, **{"JO.EXE": {"jpn": SHA["JO.EXE/jpn"], "en": SHA["JO.EXE/en"]}})
    return {"sources": [{"id": "rusty", "kind": "pc98-hdi", "label": "Rusty (PC-98)", "accept": [
        {"id": "jpn", "label": "Japanese (C-Lab)", "game_code": "PC98-RUSTY", "folder": "*" if anywhere else "RUSTY",
         "files": {"JO.EXE": SHA["JO.EXE/jpn"]}},
        {"id": "en", "label": "English patch (46 OkuMen v1.0.3)", "game_code": "PC98-RUSTY",
         "folder": "*" if anywhere else "", "files": {"JO.EXE": SHA["JO.EXE/en"]}}]}],
        "files": [{"name": "raw/rusty/" + n, "from": "rusty", "get": {"path": n}, "sha256": sha[n]} for n in files],
        "make": []}


def golden(tmp):
    print("-- Rusty: the player's own disks")
    disks = [(p, v) for p, v in ((JP_HDI, "jpn"), (EN_ZIP, "en"), (EN_HDI, "en")) if os.path.isfile(p)]
    if not disks:
        print("skip: neither Rusty disk is here (%s, %s)" % (JP_HDI, EN_ZIP))
        return
    names = ("PAGE0.TBL", "PAGE0.DAT", "BG1.RGB", "VOICES.PPL", "VOICES.PPT", "GAMES.PPS", "JO.EXE", "PAGE1.TBL",
             "PAGE1.DAT", "PAGE3_1R.TBL", "PAGE3_1R.DAT", "ENEMY1.COM")
    reader = None
    for anywhere in (False, True):
        block = _block(names, anywhere)
        for k, (path, want) in enumerate(disks):
            root = os.path.join(tmp, "golden%d%s" % (k, "-any" if anywhere else ""))
            os.makedirs(root)
            res = resources.Resources(root, "rusty-golden", block)
            st = res.extract("rusty", path)
            got = res.record()["sources"]["rusty"]["variant"]
            check(st["ready"] and got == want, "%s: release %s by its JO.EXE, files taken %s" % (
                os.path.basename(path), got, "from anywhere on the disk by name (folder *)" if anywhere else
                "from its folder"))
            reader = reader or resrecipes.ResourceFiles(res.reader(), "rusty")
    rom = reader
    sh = pc98.Sheet(rom.read_file("PAGE0.TBL"), rom.read_file("PAGE0.DAT"), "PAGE0")
    check(len(sh) == 88, "PAGE0: 88 frames")
    mirrored = all(sh.frame(a + 39)[:2] == sh.frame(a)[:2] and
                   all(sh.frame(a + 39)[2][r * sh.frame(a)[0]:(r + 1) * sh.frame(a)[0]] ==
                       sh.frame(a)[2][r * sh.frame(a)[0]:(r + 1) * sh.frame(a)[0]][::-1] for r in range(sh.frame(a)[1]))
                   for a in range(34))
    check(mirrored, "PAGE0: frames 39-72 are 0-33 mirrored (the PC-98 has no flip)")
    used = sh.used()
    check(0 in used and not {1, 13, 14} & used, "PAGE0 draws opaque colour 0 and never 1, 13, 14")
    ppl = pc98.unpack(rom.read_file("VOICES.PPL"))
    vt = pc98.voice_table(rom.read_file("VOICES.PPT"), len(ppl))
    check(len(vt) == 72 and sum(vt[-1]) == len(ppl) == 1043872, "VOICES: 72 voices, the last ending at the data's end")
    ps = romsound.parse({"rom": "PC98-RUSTY", "sounds": {
        "v": {"format": "pc98-voice", "ppl": "VOICES.PPL", "ppt": "VOICES.PPT", "index": 0},
        "e": {"format": "pc98-pps", "pps": "GAMES.PPS", "index": 0}},
        "banks": [{"name": "VX_RUSTYTEST", "to": "package:data/sound/", "cues": [
            {"name": "VX_RUSTYTEST_V0", "sound": "v"}, {"name": "SE_RUSTYTEST_E0", "sound": "e"}]}]})
    clips = romsound.sounds(ps, rom)
    check(abs(len(clips["v"]) - 13793 * 2 * 22050 // 16000) < 22050 // 10, "voice 0: 13793 bytes, 1.72 s at 16 kHz "
          "(trimmed at most 0.1 s)")
    out = romsound.run(ps, rom)
    check(set(out) == {"VX_RUSTYTEST.xsb", "VX_RUSTYTEST.xwb"} and out["VX_RUSTYTEST.xwb"][:4] == b"DNBW",
          "rom-sound: the bank pair")
    from hodlib import test_romart
    read = test_romart.game_reader()
    if read is None:
        print("skip: the older PC build is not here: the rom-sprite run needs its template")
        return
    tpl = {"opd": "dlc:04/data/enemy/DLL_FCbat/p_FCbat.opd", "csr": "dlc:04/data/enemy/DLL_FCbat/f_FCbat.csr",
           "col": "dlc:04/data/enemy/DLL_FCbat/c_FCbat.col"}
    p = romart.parse({"rom": "PC98-RUSTY", "sources": {"r": {"format": "pc98-tbl", "tbl": "PAGE0.TBL",
                                                            "rgb": "BG1.RGB", "scale": "none"}},
                      "template": tpl, "sprites": [{"opd": "p_rusty.opd", "pages": "f_rusty", "col": "c_rusty.col",
                                                    "to": "package:data/x/", "pack": "rows", "frame_count": 3,
                                                    "frames": [{"src": "r", "frame": n} for n in (0, 12, 39)],
                                                    "palettes": [{"src": "r"}]}]})
    files = romart.run(p, rom, read)
    from hodlib import sotn_sprites as ss
    doc = ss.OpdDoc(files["p_rusty.opd"])
    pages = [ss.csr_pixels(files[n if n.endswith(".csr") else n + ".csr"]) for n in doc.texture_names()]
    _h, cols = ss.col_entries(files["c_rusty.col"])
    ok = True
    for i, n in enumerate((0, 12, 39)):
        w, h, px = sh.frame(n)
        (x, y, page, u, v, pw_, ph_, _fl), = doc.frame_parts(i)
        pw, _ph, pp = pages[page]
        want = [0 if c is None else 1 if c == 0 else c for c in px]
        got = [pp[(v + r) * pw + u + c] for r in range(h) for c in range(w)]
        ok = ok and (x, y, pw_, ph_) == (-(w // 2), -h, w, h) and got == want
    check(ok, "rom-sprite: frames read back as the sheet's pixels, bottom-centre origin, opaque black in slot 1")
    # (origin game: Rusty's draw offsets from JO.EXE, both releases alike: frame f's top-left at (x, y) in her
    # 64x48 player box (x in 8-pixel bytes in the game, pixels here), the origin at the box's bottom centre)
    offs = pc98.rusty_offsets(rom.read_file("JO.EXE"))
    check(len(offs) == 88 and offs[0] == (8, 3) and offs[1] == (16, 2) and offs[12] == (0, 5) and
          offs[36] == (24, 0) and offs[38] == (-40, 0) and offs[39] == (8, 3) and offs[75] == (-24, 0) and
          offs[77] == (24, 0) and offs[78] == (16, 3) and offs[81] == (8, -11) and offs[87] == (8, -4),
          "JO.EXE: Rusty's draw offsets (EXEPACK undone, found through the draw code), frames 78-87 from entries 39-48")
    check(all(offs[f][0] + sh.frame(f)[0] // 2 == 32 for f in list(range(36)) + list(range(39, 75)) +
              list(range(78, 88))), "her frames but the rope-swing poses are centred in the 64-wide box (x in bytes x 8)")
    whip = pc98.whip_offsets(rom.read_file("JO.EXE"))
    check(len(whip) == 30 and whip[0] == {"motion": "up", "facing": -1, "phase": 1, "frame": 12, "x": 48, "y": 29}
          and {"motion": "stand", "facing": 1, "phase": 1, "frame": 4, "x": -16, "y": 0} in whip and
          {"motion": "stand", "facing": -1, "phase": 4, "frame": 9, "x": -120, "y": 10} in whip and
          sorted(pc98.whip_anchors(whip)) == list(range(17)),
          "JO.EXE: the whip table (up, stand, crouch x two facings x phases 1-5: PAGE1's frames 0-16)")
    tabs = pc98.rusty_tables(rom.read_file("JO.EXE"))
    check(tabs["hurt"] == [43, 44, 45, 46, 47, 48] and tabs["special"][1][:2] == [(2, 8, 1), (35, 0, 0)] and
          len(tabs["special"][-1]) == 8, "JO.EXE: the hurt frames and the special move's steps")
    anim = pc98.stage_animations(rom.read_file("ENEMY1.COM"))
    check(len(anim) == 81 and anim[0] == {"script": {"steps": [{"ticks": 1, "parts": [(2, 4, 0, 0), (2, 0, 0, -8)]}],
                                                     "end": "hold"}} and
          anim[24]["script"]["end"] == "loop" and [s["ticks"] for s in anim[24]["script"]["steps"]] == [2] * 6 and
          len(anim[14]["actions"]) == 5 and anim[14]["actions"][4]["end"] == "vanish" and
          len(anim[48]["script"]["variants"]) == 4 and anim[70] == {"script": {"steps": [], "end": "hold"}},
          "ENEMY1.COM: the animation scripts (one sprite or parts, -2 holds, loop/hold/vanish, actions, variants)")
    check(sum(1 for f in range(39) if offs[f][1] + sh.frame(f)[1] == 48) == 33,
          "the offsets stand 33 of her 39 frames on the box's bottom row")
    for scale in ("none", "aspect"):
        src = romart._Pc98Sheet(romart.parse({"rom": "PC98-RUSTY", "sources": {"r": {
            "format": "pc98-tbl", "tbl": "PAGE0.TBL", "rgb": "BG1.RGB", "exe": "JO.EXE", "origin": "game",
            "scale": scale}}, "template": tpl,
            "sprites": [{"opd": "p.opd", "pages": "f", "col": "c.col", "to": "package:data/x/", "pack": "rows",
                         "frames": [{"src": "r", "frame": 0}], "palettes": [{"src": "r"}]}]})["sources"]["r"], rom)
        got = [src.image(f)[:4] for f in (0, 1, 33, 36, 87)]
        want = [(-24, -45, 48, 45), (-16, -46, 32, 46), (-32, -14, 64, 14), (-8, -48, 64, 53), (-24, -52, 48, 55)] \
            if scale == "none" else [(-20, -45, 40, 45), (-13, -46, 26, 46), (-27, -14, 54, 14), (-7, -48, 54, 53),
                                     (-20, -52, 40, 55)]
        check(got == want, "origin game, scale %s: frames 0, 1, 33, 36, 87 at %s" % (scale, got))
    for tbl, exe, frames, want, what in (
            ("PAGE1.TBL", "JO.EXE", (4, 9, 20), [(-48, -48, 32, 48), (-152, -38, 128, 6)], "the whip in her box"),
            ("PAGE3_1R.TBL", None, (0,), [], "an enemy at the game's draw point")):
        s = {"format": "pc98-tbl", "tbl": tbl, "rgb": "BG1.RGB", "origin": "game", "scale": "none"}
        if exe:
            s["exe"] = exe
        src = romart._Pc98Sheet(romart.parse({"rom": "PC98-RUSTY", "sources": {"r": s}, "template": tpl,
            "sprites": [{"opd": "p.opd", "pages": "f", "col": "c.col", "to": "package:data/x/", "pack": "rows",
                         "frames": [{"src": "r", "frame": 0}], "palettes": [{"src": "r"}]}]})["sources"]["r"], rom)
        got = [src.image(f)[:4] for f in frames]
        w_, h_ = got[-1][2:]
        want = want + [(-8 * (w_ >> 4), -h_, w_, h_)]
        check(got == want, "origin game, %s: %s" % (what, got))
    # (scale: the default narrows by the 1.2 pixel aspect; "shanoa" stands frame 0 46 pixels tall; mirrored frames
    # stay exact mirrors)
    for scale, n, want in (("aspect", 0, (40, 45)), ("aspect", 12, None), ("shanoa", 0, None)):
        src = romart._Pc98Sheet(romart.parse({"rom": "PC98-RUSTY", "sources": {"r": {
            "format": "pc98-tbl", "tbl": "PAGE0.TBL", "rgb": "BG1.RGB", "scale": scale}}, "template": tpl,
            "sprites": [{"opd": "p.opd", "pages": "f", "col": "c.col", "to": "package:data/x/", "pack": "rows",
                         "frames": [{"src": "r", "frame": 0}], "palettes": [{"src": "r"}]}]})["sources"]["r"], rom)
        x, y, w, h, px = src.image(n)
        mx, my, mw, mh, mpx = src.image(n + 39)
        mirror = (mw, mh) == (w, h) and all(mpx[r * w:(r + 1) * w] == px[r * w:(r + 1) * w][::-1] for r in range(h))
        ok = (x, y) == (-(w // 2), -h) and mirror and w % 2 == 0
        if want:
            ok = ok and (w, h) == want
        if scale == "shanoa":
            ok = ok and pc98.opaque_rows(w, h, [None if v == 0 else v for v in px]) == 46
        check(ok, "scale %s, frame %d: %dx%d, bottom-centre origin, frame %d its exact mirror" % (
            scale, n, w, h, n + 39))
    pal = pc98.palette(rom.read_file("BG1.RGB"))
    check([cols[k][:3] for k in (1, 2, 15)] == [[pc98.rgb5(c) for c in pal[k][::-1]] for k in (0, 2, 15)],
          "rom-sprite: the .col holds BG1.RGB (slot 1 = colour 0's black), 5-bit B, G, R")


def mag_file(w, h, flags_a, flags_b, pixels, mode=0, left=0):
    """A .MAG picture: 16 colours, colour k = (16 k, k, 255 - k)."""
    a, size = 80, len(flags_a)
    head = bytes((0, 0, 0, mode)) + struct.pack("<4H5I", left, 0, left + w - 1, h - 1, a, a + size, len(flags_b), a + size + len(flags_b), len(pixels))
    pal = b"".join(bytes((k, 16 * k, 255 - k)) for k in range(16))
    return b"MAKI02  test\x1a" + head + pal + flags_a + flags_b + pixels


def pictures():
    """pc98.mag and the recipe kind rom-picture (rompicture.py)."""
    # 8x4: line 0 two pixel pairs; line 1 a flag byte that copies (0, 1); line 2 the same flags; line 3 back to pixels
    b = mag_file(8, 4, bytes((0b01010000,)), bytes((0x44, 0x44)), bytes((0x12, 0x34, 0x56, 0x78, 0x9A, 0xBC, 0xDE, 0xF0)))
    w, h, px, pal = pc98.mag(b)
    first = bytes(range(1, 9))
    check((w, h) == (8, 4) and px == first * 3 + bytes((9, 10, 11, 12, 13, 14, 15, 0)) and pal[2] == (32, 2, 253),
          "mag: pixels, a copied line, the flags kept from line to line, the palette's G, R, B")
    refused(lambda: pc98.mag(b[:-1]), "ends too early", "mag: cut short")
    refused(lambda: pc98.mag(mag_file(8, 1, b"\x80", b"\x44", b"")), "outside it", "mag: a copy from above the picture")
    refused(lambda: pc98.mag(mag_file(8, 1, b"\x80", b"\x10", b"")), "outside it", "mag: a copy from left of the picture")
    refused(lambda: pc98.mag(mag_file(8, 1, b"\x00", b"", bytes(4), mode=0x80)), "256 colours", "mag: 256 colours")
    refused(lambda: pc98.mag(mag_file(2048, 1, bytes(32), b"", bytes(1024))), "damaged", "mag: too wide")
    refused(lambda: pc98.mag(b"MAKI02A " + b[8:]), "not a MAKI02", "mag: an .MGX")

    class Disk:
        def read_file(self, name):
            return b
    good = {"rom": "PC98-RUSTY", "file": "A.MAG", "clear": [[0, 0]], "crop": [0, 0, 4, 4], "size": [8, 8]}
    p = resrecipes.parse("rom-picture", good)
    check(p == good and resrecipes.parse("rom-picture", p) == p and resrecipes.capability("rom-picture", p) == "pc98-convert" and
          resrecipes.inputs("rom-picture", p) == ("A.MAG",) and resrecipes.source_kind("rom-picture", p) == "pc98-hdi",
          "rom-picture: its params, its file of the disk, its capability")
    out = resrecipes.run("rom-picture", p, Disk(), lambda rel: None)
    from PIL import Image
    import io
    im = Image.open(io.BytesIO(out["portrait.png"]))
    check(list(out) == ["portrait.png"] and resrecipes.output("rom-picture", p, "portrait.png") == ("picture", "portrait.png") and
          im.size == (8, 8) and im.getpixel((0, 5))[3] == 0 and im.getpixel((2, 0)) == (32, 2, 253, 255) and
          im.getpixel((1, 7)) == (144, 9, 246, 255), "rom-picture: cropped, one colour's area cleared (not beyond it), enlarged")
    for bad, part, what in (({"file": "../A.MAG"}, ".MAG picture", "a path"), ({"file": "A.MGX"}, ".MAG picture", "an .MGX"),
                            ({"rom": "AAME"}, "rom is", "another game"), ({"crop": [4, 0, 4, 4]}, "crop", "an empty crop"),
                            ({"clear": [[0]]}, "clear", "half a point"), ({"size": [0, 8]}, "size", "no width"),
                            ({"scale": 2}, "unknown key", "an unknown key"), ({"rom": ["x"]}, "rom is", "a list as rom")):
        refused(lambda: resrecipes.parse("rom-picture", dict(good, **bad)), part, "rom-picture: " + what)
    for bad, part in (({"clear": [[8, 0]]}, "outside"), ({"crop": [0, 0, 9, 4]}, "8x4")):
        refused(lambda: resrecipes.run("rom-picture", resrecipes.parse("rom-picture", dict(good, **bad)), Disk(), None), part,
                "rom-picture: %s" % list(bad)[0])


def main():
    tmp = tempfile.mkdtemp(prefix="test-pc98-")
    try:
        synthetic_disk(tmp)
        synthetic_resources(tmp)
        synthetic_formats()
        synthetic_params()
        pictures()
        golden(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("\n%d failed" % len(FAILS) if FAILS else "\nall passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
