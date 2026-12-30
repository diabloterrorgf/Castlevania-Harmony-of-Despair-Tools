"""Tests: Konami's Steam Castlevania collections as ROM sources (hodlib/m2collection.py, dumps._Collection,
resources.identify on a collection, gba_art's -ADV releases, dumps.NES_COLLECTION). ROM_ART_RECIPES.md section 19.

    python tools/hodlib/test_m2collection.py

Synthetic checks always run (a fake install in a temporary folder: .m files, PSB documents, the three kinds); the real
checks read the collections in X:/STEAM/steamapps/common (or M2_STEAM) in memory, never writing there, and compare
the recipes' output with the cartridge dumps in the checkout's root and the dev game's files when they are there;
each says "skip" otherwise.
"""
import hashlib
import json
import os
import struct
import sys
import tempfile
import time
import zipfile
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
REPO = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
sys.path.insert(0, HERE)
from hodlib import dumps, gba_art as ga, gba_m4a, m2collection as m2, nes_gfx, resources, resrecipes, romart, romsound  # noqa: E402

FAILS = []
STEAM = os.environ.get("M2_STEAM", "X:/STEAM/steamapps/common")
NES_CARTS = {"NES-CV1-USA": "Castlevania (USA) (Rev A)/Castlevania (USA) (Rev A).nes",
             "NES-CV2-USA": "Castlevania II - Simon's Quest (USA)/Castlevania II - Simon's Quest (USA).nes",
             "NES-CV3-USA": "Castlevania III - Dracula's Curse (USA)/Castlevania III - Dracula's Curse (USA).nes"}
ADV, ANN, DOM = ("Castlevania Advance Collection", "Castlevania Anniversary Collection",
                 "Castlevania Dominus Collection")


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


# ------------------------------------------------------------------------------------------------ writers (tests)

def pack_m(data, name, seed, length):
    """An .m file of data (the reverse of m2collection.unpack_m)."""
    return struct.pack("<Ii", m2.MDF, len(data)) + m2._xor(zlib.compress(data), m2.key_for(seed, name, length))


def _uarr(vals):
    w = max(1, max((v.bit_length() + 7) // 8 for v in vals) if vals else 1)
    c = max(1, (len(vals).bit_length() + 7) // 8)
    return bytes([12 + c]) + len(vals).to_bytes(c, "little") + bytes([12 + w]) + b"".join(
        v.to_bytes(w, "little") for v in vals)


def psb(root, streams=()):
    """A PSB (version 3) of root: dicts with string keys, lists, ints, strings, ("stream", i) of streams."""
    keys, strings = set(), []

    def walk(v):
        if isinstance(v, dict):
            for k, x in v.items():
                keys.add(k)
                walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)
        elif isinstance(v, str) and v not in strings:
            strings.append(v)
    walk(root)
    names = sorted(keys)
    # the key trie: node index = vals[parent] + byte; each node with children gets a block of its own
    tree, vals, nodes, nxt = {0: 0}, {0: 1}, {(): 0}, [257]
    tails = []
    for nm in names:
        path = tuple(nm.encode()) + (0,)
        for i in range(len(path)):
            pre = path[:i + 1]
            if pre in nodes:
                continue
            parent = nodes[path[:i]]
            if parent not in vals:
                vals[parent] = nxt[0]
                nxt[0] += 257
            idx = vals[parent] + path[i]
            nodes[pre], tree[idx] = idx, parent
        tails.append(nodes[path])
    size = nxt[0] + 1
    tree_a = [tree.get(i, 0) for i in range(size)]
    vals_a = [vals.get(i, 0) for i in range(size)]
    kid = {k: i for i, k in enumerate(names)}

    def enc(v):
        if v is None:
            return bytes([1])
        if isinstance(v, bool):
            return bytes([2 if v else 3])
        if isinstance(v, int):
            n = (v.bit_length() + 8) // 8 if v else 0
            return bytes([4 + n]) + (v.to_bytes(n, "little", signed=True) if n else b"")
        if isinstance(v, str):
            return bytes([21 + 1]) + strings.index(v).to_bytes(2, "little")
        if isinstance(v, tuple):
            return bytes([25 + 1]) + v[1].to_bytes(2, "little")
        parts = [enc(x) for x in (v.values() if isinstance(v, dict) else v)]
        offs, o = [], 0
        for p in parts:
            offs.append(o)
            o += len(p)
        head = (bytes([33]) + _uarr([kid[k] for k in v]) if isinstance(v, dict) else bytes([32])) + _uarr(offs)
        return head + b"".join(parts)
    body = bytearray(b"\0" * 40)
    k_blob = len(body)
    body += _uarr(vals_a) + _uarr(tree_a) + _uarr(tails)
    sblob = b"".join(s.encode() + b"\0" for s in strings)
    soffs, o = [], 0
    for s in strings:
        soffs.append(o)
        o += len(s.encode()) + 1
    s_off = len(body)
    body += _uarr(soffs)
    s_blob = len(body)
    body += sblob
    st_offs, o = [], 0
    for s in streams:
        st_offs.append(o)
        o += len(s)
    st_off = len(body)
    body += _uarr(st_offs)
    st_size = len(body)
    body += _uarr([len(s) for s in streams])
    st_blob = len(body)
    body += b"".join(streams)
    root_off = len(body)
    body += enc(root)
    body[0:8] = b"PSB\0" + struct.pack("<HH", 3, 0)
    struct.pack_into("<8I", body, 8, k_blob, k_blob, s_off, s_blob, st_off, st_size, st_blob, root_off)
    return bytes(body)


def fake_gba(code):
    rom = bytearray(0x400)
    rom[0xA0:0xAC] = b"TESTROM" + bytes(5)
    rom[0xAC:0xB0] = code.encode()
    rom[0xB2] = 0x96
    rom[0x200:0x210] = code.encode() * 4
    return bytes(rom)


def fake_nes(seed):
    return b"NES\x1a\x01\x01" + bytes(10) + bytes([seed]) * 0x6000


SEEDS = (("Made-up seed/64+x", 64), ("another made-up one", 92))   # (the tests' own; the real ones stand in the collections)


def program(*strings):
    """A made-up game.exe holding these strings, among others, as a program does."""
    more = [b"string number %d" % i for i in range(300)]
    return b"MZ" + b"\0\0".join([bytes(range(1, 32)), *more[:150], *(s.encode() for s in strings), b"windata/alldata.psb.m",
                                *more[150:], b""])


def install(folder, seed, length, files, exe_holds=True):
    """A fake collection: game.exe (holding the seed, or not), windata/alldata.bin with files ({name: bytes}, .m names
    packed) and its index."""
    w = os.path.join(folder, "windata")
    os.makedirs(w, exist_ok=True)
    info, blob = {}, bytearray()
    for name, data in files.items():
        stored = pack_m(data, name, seed, length) if name.endswith(".m") else data
        info[name] = [len(blob), len(stored)]
        blob += stored + bytes(-len(stored) % 2048)
    with open(os.path.join(w, "alldata.bin"), "wb") as f:
        f.write(blob)
    with open(os.path.join(w, "alldata.psb.m"), "wb") as f:
        f.write(pack_m(psb({"id": "archive", "file_info": info, "expire_suffix_list": []}), "alldata.psb.m", seed,
                       length))
    exe = os.path.join(folder, "game.exe")
    with open(exe, "wb") as f:
        f.write(program(*([seed] if exe_holds else [])))
    return exe


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def spec(kind, accept, files):
    return {"sources": [{"id": "src", "label": "Test", "kind": kind, "accept": accept}], "files": files, "make": []}


# ------------------------------------------------------------------------------------------------ the seed

def seeds(tmp):
    """The seed comes out of the player's own game.exe."""
    for i, (seed, n) in enumerate(SEEDS):
        index = pack_m(psb({"id": "archive"}), "alldata.psb.m", seed, n)
        got = m2.find_seed(program("no seed", seed, seed + " longer"), index, "alldata.psb.m")
        check(got is not None and got[:2] == (seed, n), "a seed is found among the program's strings (%d bytes)" % n)
        check(m2.find_seed(program("x" + seed, seed + "x"), index, "alldata.psb.m") is None,
              "only a whole string is one (%d)" % i)
        check(m2.find_seed(seed.encode() + b"\0", index, "alldata.psb.m")[:2] == (seed, n), "one at the very start, no archive named")
    check(m2.find_seed(b"", index, "alldata.psb.m") is None and m2.find_seed(program(seed), b"", "alldata.psb.m") is None,
          "an empty program or index: none")
    rom = {"system/roms/02_Byakuya_US.x.bin.m": fake_gba("ACHE")}
    bad = install(os.path.join(tmp, "bad"), "another seed", 64, rom, exe_holds=False)
    said = []
    try:
        dumps.open_dump(bad, "gba-rom")
    except dumps.DumpError as e:
        said.append(str(e))
    check(said and "Verify integrity" in said[0] and "seed" not in said[0], "no string fits: a plain sentence (%s)" % said)
    with open(bad, "wb") as f:
        f.write(program("another seed"))
    check(m2.Collection(bad).name == "Castlevania Advance Collection", "the program repaired: read again, the old refusal is not kept")
    other = os.path.join(tmp, "bad", "launcher.exe")
    with open(other, "wb") as f:
        f.write(b"MZ")
    check(m2.Collection(other).name == "Castlevania Advance Collection", "another program of the folder: its game.exe is asked")
    looked, real_find = [], m2.find_seed
    m2.find_seed = lambda *a: looked.append(1) or real_find(*a)
    try:
        m2.Collection(bad), m2.Collection(bad)
        check(not looked, "the program is looked through once in a run")
        with open(bad, "wb") as f:
            f.write(program("no seed at all"))
        for _ in range(2):
            refused(lambda: m2.Collection(bad), ["Verify integrity"], "the program changed: the old answer is not taken")
        check(len(looked) == 1, "a program that doesn't fit is looked through once, too")
    finally:
        m2.find_seed = real_find
    index = os.path.join(tmp, "bad", "windata", "alldata.psb.m")
    with open(index, "wb") as f:
        f.write(b"not an index")
    refused(lambda: m2.Collection(bad), ["damaged"], "a file that is no index")


# ------------------------------------------------------------------------------------------------ synthetic

def synthetic():
    print("-- synthetic")
    check(m2._mt_bytes([0x123, 0x234, 0x345, 0x456], 4) == struct.pack("<I", 1067595299),
          "MT19937 init_by_array: the reference first output (mt19937ar.c)")
    k = m2.key_for("seed", "a/B.psb.m", 64)
    check(len(k) == 64 and k == m2.key_for("seed", "b.psb.m", 92)[:64] and k != m2.key_for("seed2", "b.psb.m", 64),
          "the key: the file's own name in lower case, any folder dropped; cut to the key length")
    data = os.urandom(5000)
    m = pack_m(data, "x.bin.m", "s", 92)
    check(m2.unpack_m(m, "x.bin.m", "s", 92) == data and m2.unpack_m(m, "x.bin.m", "s", 92, head=16) == data[:16],
          "an .m file unpacks (whole, or only its head)")
    refused(lambda: m2.unpack_m(m, "y.bin.m", "s", 92), ["does not unpack"], "an .m file under another name")
    refused(lambda: m2.unpack_m(b"xxxx" + m[4:], "x.bin.m", "s", 92), ["not a zlib .m"], "another magic")
    refused(lambda: m2.unpack_m(m, "x.bin.m", "s", 92, limit=100), ["larger than"], "a size over the cap")
    bad = bytearray(m)
    bad[4:8] = struct.pack("<i", 4999)
    refused(lambda: m2.unpack_m(bytes(bad), "x.bin.m", "s", 92), ["not 4999"], "a size that is not the stream's")
    doc = {"id": "archive", "n": [1, -2, 300000, "s", {"deep": True, "deeper": None}], "file_info": {"a/b": [0, 5]}}
    p = m2.Psb(psb(doc, [b"stream0"]))
    check(p.root() == doc, "a PSB reads back (objects, lists, numbers, strings, the key trie)")
    check(m2.Psb(psb({"s": ("stream", 0)}, [b"abc"])).stream(0) == b"abc", "a PSB stream")
    refused(lambda: m2.Psb(b"PSC\0" + bytes(60)), ["not a PSB"], "not a PSB")
    trunc = psb(doc)[:-6]
    refused(lambda: m2.Psb(trunc).root(), ["damaged"], "a PSB cut short")

    with tempfile.TemporaryDirectory() as tmp:
        gba = {"ACHE": fake_gba("ACHE"), "A2CE": fake_gba("A2CE")}
        exe = install(os.path.join(tmp, "adv"), *SEEDS[0], {
            "system/roms/02_Byakuya_US.patch_test.bin.m": gba["ACHE"],
            "system/roms/03_Akatsuki_US.patch_test.bin.m": gba["A2CE"],
            "system/roms/CastlevaniaDraculaX.SFC.m": b"snes", "system/script/x.nut.m": b"x"})
        check(".exe" in dumps.pick_extensions("gba-rom") and ".exe" in dumps.pick_extensions("nds-rom") and
              ".exe" not in dumps.pick_extensions("ps1-disc"), "a collection's game.exe may be picked for the ROM kinds")
        d = dumps.open_dump(exe, "gba-rom")
        check(d.label == "the Castlevania Advance Collection" and
              d.games == ["Harmony of Dissonance (USA)", "Aria of Sorrow (USA)"], "the Advance Collection: %s" % d.games)
        got = list(d.candidates({"A2CE"}))
        check(len(got) == 1 and got[0].game_code == "A2CE" and got[0].read_range(0x200, 16) == b"A2CE" * 4 and
              "in the Castlevania Advance Collection" in got[0].label, "only the games whose code a mod accepts")
        refused(lambda: dumps.open_dump(exe, "nes-rom"), ["holds no NES ROM", "Anniversary"],
                "the Advance Collection for an NES source")
        r = resources.Resources(os.path.join(tmp, "res"), "m", spec("gba-rom", [
            {"id": "cart", "game_code": "A2CE", "sha256": "0" * 64},
            {"id": "adv", "game_code": "A2CE", "sha256": _sha(gba["A2CE"])}],
            [{"name": "raw/src/rom.bin", "from": "src", "get": {"offset": 0x200, "size": 16},
              "sha256": _sha(b"A2CE" * 4)}]))
        g, v = r.identify("src", exe)
        check(v == "adv" and g.game_code == "A2CE", "a mod accepts the collection's ROM by its own sha256 (%s)" % v)
        g.close()
        st = r.extract("src", exe)
        with open(os.path.join(r.folder, "raw", "src", "rom.bin"), "rb") as f:
            check(f.read() == b"A2CE" * 4 and "collection" in json.dumps(r.record()["sources"]["src"]["found"]).lower(),
                  "its files are taken out (found: %s)" % r.record()["sources"]["src"]["found"])
        r2 = resources.Resources(os.path.join(tmp, "res2"), "m", spec("gba-rom", [
            {"id": "cart", "label": "Castlevania: Aria of Sorrow (USA)", "game_code": "A2CE", "sha256": "0" * 64}],
            [{"name": "raw/src/rom.bin", "from": "src", "get": {"offset": 0, "size": 16}, "sha256": "0" * 64}]))
        refused(lambda: r2.identify("src", exe), ["Advance Collection", "Harmony of Dissonance (USA)",
                                                  "none of them is one this mod accepts"],
                "a mod that accepts only the cartridge's sha256")
        plain = os.path.join(tmp, "other.exe")
        with open(plain, "wb") as f:
            f.write(b"MZ")
        refused(lambda: dumps.open_dump(plain, "gba-rom"), ["not a Castlevania collection"], "any other program")
        refused(lambda: dumps.open_dump(plain, "ps1-disc"), [], "an .exe for a disc")
        seeds(tmp)
        del st

        # NES (the Anniversary Collection's layout)
        nes = fake_nes(7)
        exe = install(os.path.join(tmp, "ann"), *SEEDS[0], {"system/roms/nes_01_Castlevania.nes.m": nes,
                                                              "system/roms/a_damaged.nes.m": b"not an iNES file",
                                                              "system/roms/boy_01_x.gb.m": b"gb"})
        d = dumps.open_dump(exe, "nes-rom")
        g = list(d.candidates())
        check(len(g) == 1 and g[0].content_sha256() == _sha(nes[16:]) and len(d.skipped) == 1 and
              "a_damaged" in d.skipped[0], "an NES ROM in a collection (its body's sha256); a damaged one skipped")
        g[0].close()

        # DS (the Dominus Collection's layout)
        files = {"so/p_t.dat": b"sprite" * 10, "sc/f_a.dat": b"page" * 64}
        blob, lst = b"", []
        for path, b in files.items():
            lst.append({"bytes": len(b), "offset": len(blob), "path": "/" + path})
            blob += b
        pal = b"\0\x01\x01\0" + bytes(range(32))
        table = struct.pack("<II", 2, 0) + struct.pack("<II", 1, 24) + struct.pack("<II", 1, 24 + len(pal))
        pals = table + pal + b"\0\x01\x01\0" + bytes(32)
        bindata = psb({"drgraph_palette": ("stream", 0), "name_list": {"drgraph_palette_list": ["c_a_pal", "c_b_pal"]}},
                      [pals])
        exe = install(os.path.join(tmp, "dom"), *SEEDS[1], {
            "dra01/data/files.bin": blob, "dra01/data/files_info.psb": psb({"list": lst}),
            "dra01/data/bindata.psb": bindata, "023/config/x.psb.m": b"x",
            "dra01/data/sound_data_dra01_replace_99999.sdat": b"SDAT old", "dra01/data/sound_data_dra01_replace_20240101.sdat":
            b"SDAT new", "dra02/data/ds_data_hed.sdat": b"SDAT hed"})
        d = dumps.open_dump(exe, "nds-rom")
        check(d.label == "the Castlevania Dominus Collection" and d.games == ["Castlevania: Dawn of Sorrow"],
              "the Dominus Collection: %s" % d.games)
        g = list(d.candidates({"ACVE"}))[0]
        check(g.game_code == "ACVE" and g.read_file("SO/P_T.DAT") == files["so/p_t.dat"] and
              g.read_file("/sc/f_a.dat") == files["sc/f_a.dat"], "a DS game's files by path")
        refused(lambda: g.read_file("ftc/arm9.bin"), ["program code", "cartridge"], "its code (ftc/)")
        check(g.read_file("sound_data.sdat") == b"SDAT new" and not any(k.endswith("hed.sdat") for k in g.files),
              "its sound archive at the cartridge's path, the latest replace_<date> by number (another game's not)")
        refused(lambda: g.read_file("so/none.dat"), ["not in"], "a file it does not have")
        check(g.read_range(0x1234, len(pal), _sha(pal)) == pal, "a cartridge range found by its sha256 in the palettes")
        check(g.read_range(0x1234, 16, _sha(pal[8:24])) == pal[8:24], "... or inside a palette list")
        refused(lambda: g.read_range(0x1234, 16), ["by its sha256"], "a range with no sha256")
        refused(lambda: g.read_range(0x1234, 16, "0" * 64), ["not among", "palette lists"], "a range it does not hold")
        g.close()
        r = resources.Resources(os.path.join(tmp, "res3"), "m", spec("nds-rom", [
            {"id": "usa", "game_code": "ACVE", "files": {"so/p_t.dat": _sha(files["so/p_t.dat"])}}],
            [{"name": "raw/src/so/p_t.dat", "from": "src", "get": {"path": "so/p_t.dat"}, "sha256": _sha(files["so/p_t.dat"])},
             {"name": "raw/src/pal.bin", "from": "src", "get": {"offset": 0x1E8ACC, "size": len(pal)}, "sha256": _sha(pal)}]))
        r.extract("src", exe)
        with open(os.path.join(r.folder, "raw", "src", "pal.bin"), "rb") as f:
            check(f.read() == pal, "a mod takes a DS game's files and a palette range out of the collection")

    # gba_art: a collection release, told by its SHA-1, runs the cartridge's recipes outside its differs
    rom = bytearray(ga.ROM_SIZE)
    rom[0xAC:0xB0], rom[0xB2] = b"ACHE", 0x96
    saved = dict(ga.RELEASES["ACHE-ADV"])
    try:
        ga.RELEASES["ACHE-ADV"]["sha1"] = hashlib.sha1(rom).hexdigest()
        check(ga.release(bytes(rom), "ACHE")[1] == "ACHE-ADV", "the Advance Collection's HoD (USA) runs ACHE recipes")
        refused(lambda: ga.check_range("ACHE-ADV", 0xBB700, 16, "a page"), ["differs", "Advance Collection"],
                "an offset where the collection's ROM differs")
        ga.check_range("ACHE-ADV", 0x132990, 16, "a sprite")
        check(True, "an offset outside the differs ranges")
    finally:
        ga.RELEASES["ACHE-ADV"] = saved

    # nes_gfx: a collection body's named offsets stay out of its differs
    body = bytes(0x20000)
    sha1 = hashlib.sha1(body).hexdigest()
    dumps.NES_COLLECTION[sha1] = dict(code="NES-CV1-USA", name="t", size=0x20000, capability="cv1-convert",
                                      differs=((0x1000, 0x2000),))
    try:
        src = {"chr": [{"at": "0x1800", "size": 16, "to": 0}], "palettes": [[0, 1, 2, 3]], "frames": [[[0, 0, 0, 0]]]}
        refused(lambda: nes_gfx.Sprites(nes_gfx.parse_source(src, "t", len(body)), body), ["Anniversary", "0x1800"],
                "an NES chr load where the collection's copy differs")
        src["chr"][0]["at"] = "0x3000"
        nes_gfx.Sprites(nes_gfx.parse_source(src, "t", len(body)), body)
        check(True, "... and one outside")
    finally:
        del dumps.NES_COLLECTION[sha1]


# ------------------------------------------------------------------------------------------------ real installs

def _zip_rom(name, ext):
    p = os.path.join(REPO, name)
    if not os.path.isfile(p):
        return None
    with zipfile.ZipFile(p) as z:
        return z.read(next(n for n in z.namelist() if n.lower().endswith(ext)))


class _Bytes:
    def __init__(self, rom):
        self.rom = rom

    def read_file(self, key):
        r = resrecipes._range(key)
        if not r:
            raise KeyError(key)
        return self.rom[r[0]:r[0] + r[1]]


class _ByContent:
    """A Dominus game for the converters: files by path, ranges found by the cartridge's bytes' sha256."""

    def __init__(self, game, cart):
        self.game, self.cart = game, cart

    def read_file(self, key):
        r = resrecipes._range(key)
        if r:
            return self.game.read_range(r[0], r[1], _sha(self.cart.read_range(*r)))
        return self.game.read_file(key)


def ds_range_recipe(zip_path, cart, raw, player, anim):
    """tools/ds_sprite_info.py's recipe for a player, its palette list ({"ram"} in the code) turned into the ROM range
    the code file holds it at ({"at", "size", "skip": 4}): what a recipe for a collection names."""
    import ds_sprite_info
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "frag.json")
        ds_sprite_info.main([zip_path, "--player", player, "--anim", str(anim), "--recipe", out, "--name", player[:5]])
        with open(out, encoding="utf-8") as f:
            params = next(iter(json.load(f)["make"].values()))["params"]
    src = params["sources"]["src"]
    ram = int(src["palettes"]["ram"], 16)
    at = None
    y9 = cart.read_file("ftc/arm9_overlay_table.bin")
    for i in range(0, len(y9), 32):
        base, size = struct.unpack_from("<II", y9, i + 4)
        if base <= ram < base + size:
            s, _e = struct.unpack_from("<II", cart._fat, struct.unpack_from("<I", y9, i + 24)[0] * 8)
            at = s + ram - base
    rows = raw[at + 2]
    src["palettes"] = {"at": hex(at), "size": 4 + 32 * rows, "skip": 4}
    src.pop("code", None)
    return romart.parse(params)


def _sdat_names(data, kind):
    """The names of an SDAT's streams or wave archives (None for an unnamed entry)."""
    sd = romsound.Sdat(data)
    at, n = sd._record(sd.symb, romsound.SDAT_TYPES[kind])
    out = []
    for i in range(n):
        q = struct.unpack_from("<I", data, at + 4 + 4 * i)[0]
        out.append(data[sd.symb + q:data.index(b"\0", sd.symb + q)].decode("ascii") if q else None)
    return out


def real():
    print("-- the real collections (%s)" % STEAM)
    for name in (ADV, ANN, DOM):
        p = os.path.join(STEAM, name, "game.exe")
        if m2.is_collection(p):
            m2._found.clear()
            t = time.perf_counter()
            check(m2.Collection(p).name == name, "%s: its own program opens it (%.2f s)" % (name, time.perf_counter() - t))
    import test_gba_art as tga
    read = tga.game_reader()
    exe = os.path.join(STEAM, ADV, "game.exe")
    if not m2.is_collection(exe):
        print("skip  the Advance Collection is not installed there")
    else:
        d = dumps.open_dump(exe, "gba-rom")
        roms = {}
        for g in d.candidates():
            rom = g.read_range(0, g.size)
            c = g.game_code + "-ADV"
            if c in ga.RELEASES:
                check(hashlib.sha1(rom).hexdigest() == ga.pin(c) and ga.release(rom, ga.RELEASES[c]["base"])[1] == c,
                      "%s: pinned, and runs %s recipes" % (ga.RELEASES[c]["name"], ga.RELEASES[c]["base"]))
                roms[c] = rom
            else:
                refused(lambda rom=rom: ga.release(rom, "AAME"), ["AAMJ", "not read"], "%s: refused" % g.label)
        if read is None:
            print("skip  the recipes' runs (no dev game)")
        else:
            ex = json.load(open(tga.EXAMPLES, encoding="utf-8"))
            for kind in ("rom-sprite", "rom-icon"):
                for name, params in sorted(ex[kind].items()):
                    code = params["rom"]
                    if code + "-ADV" not in roms:
                        continue
                    p = resrecipes.parse(kind, params)
                    out = resrecipes.run(kind, p, _Bytes(roms[code + "-ADV"]), read)
                    cart = tga.load_rom(code)
                    if cart:
                        check(out == resrecipes.run(kind, p, _Bytes(cart), read),
                              "%s %s on the collection's ROM: the cartridge's bytes" % (kind, name))
                    else:
                        check(bool(out) and all(out.values()), "%s %s on the collection's ROM" % (kind, name))
            worm = romart.parse(json.load(open(os.path.join(HERE, "rom_art", "cotm_worm.json"), encoding="utf-8")))
            for c in ("AAME-ADV", "AAMP-ADV"):
                if c in roms and tga.load_rom("AAME"):
                    check(romart.run(worm, _Bytes(roms[c]), read) == romart.run(worm, _Bytes(tga.load_rom("AAME")), read),
                          "the Poison Worm (cotm_worm.json) from %s: the USA cartridge's bytes" % c)
        # rom-sound: the collection replaced m4aSongNumStart (gba_m4a.KNOWN_TABLES); the banks equal the cartridge's
        voices = json.load(open(os.path.join(HERE, "rom_art", "cotm_voices.json"), encoding="utf-8"))
        for c, rom in sorted(roms.items()):
            cart = tga.load_rom(c[:-4])
            if not cart:
                continue
            code = ga.RELEASES[c].get("base") or c[:-4]
            songs = gba_m4a.find_engine(cart).songs
            if code == "AAME":
                p = voices
            else:   # (three songs across the table, one bank of the voices' shape)
                ids = [1, songs // 2, songs - 1]
                b = dict(voices["banks"][0], name="VX_TEST", cues=[{"name": "VX_T%d" % i, "sound": "s%d" % i}
                                                                    for i in ids])
                b.pop("twin", None)
                p = dict(voices, rom=code, banks=[b],
                         sounds={"s%d" % i: {"format": "m4a-song", "song": i, "seconds": 3.0} for i in ids})
            pp = romsound.parse(p)
            got = romsound.run(pp, _Bytes(rom))
            check(got == romsound.run(pp, _Bytes(cart)) and all(got.values()),
                  "rom-sound (%s) from %s: the cartridge's banks byte for byte" % (
                      "cotm_voices.json" if code == "AAME" else "3 songs", ga.RELEASES[c]["name"]))

    exe = os.path.join(STEAM, ANN, "game.exe")
    if not m2.is_collection(exe):
        print("skip  the Anniversary Collection is not installed there")
    else:
        d = dumps.open_dump(exe, "nes-rom")
        codes = {}
        for g in d.candidates():
            codes[g.game_code or g.label] = g
        check({"NES-CV1-USA", "NES-CV2-USA", "NES-CV3-USA"} <= set(codes),
              "the USA NES games are told by their bodies (%s)" % ", ".join(sorted(codes)))
        info = None
        try:
            import nes_sprite_info as info   # noqa: F811 (tools/: the presets)
        except ImportError:
            print("skip  the NES presets (tools/nes_sprite_info.py)")
        for code in ("NES-CV1-USA", "NES-CV2-USA", "NES-CV3-USA"):
            if info is None or code not in codes:
                continue
            g = codes[code]
            body = g.read_range(0, g.body_size)
            ran = 0
            for preset, (src, frames, _) in info.PRESETS[code].items():
                try:
                    sp = nes_gfx.Sprites(nes_gfx.parse_source(src, preset, len(body)), body)
                    ims = [sp.image(n) for n in frames]
                except nes_gfx.NesGfxError as e:
                    check("Anniversary" in str(e), "%s %s: refused where the copy differs (%s)" % (code, preset, e))
                    continue
                ran += 1
                cart = os.path.join(REPO, NES_CARTS[code])
                if os.path.isfile(cart):
                    cb = info.Rom(cart).body
                    want = nes_gfx.Sprites(nes_gfx.parse_source(src, preset, len(cb)), cb)
                    check(ims == [want.image(n) for n in frames] and sp.rgb() == want.rgb(),
                          "%s %s: frames %d-%d from the collection are the cartridge's pixels" % (
                              code, preset, frames[0], frames[-1]))
                else:
                    check(all(im[2] for im in ims), "%s %s: frames %d-%d draw from the collection" % (
                        code, preset, frames[0], frames[-1]))
            print("     %s: %d presets ran on the collection's copy" % (code, ran))

    exe = os.path.join(STEAM, DOM, "game.exe")
    if not m2.is_collection(exe):
        print("skip  the Dominus Collection is not installed there")
        return
    d = dumps.open_dump(exe, "nds-rom")
    games = {g.game_code: g for g in d.candidates()}
    check(sorted(games) == ["ACBE", "ACVE", "YR9E"], "Dominus: Dawn of Sorrow, Portrait of Ruin, Order of Ecclesia")
    carts = {"ACVE": "Castlevania - Dawn of Sorrow (USA).zip", "ACBE": "Castlevania - Portrait of Ruin (USA).zip",
             "YR9E": "Castlevania - Order of Ecclesia (USA) (En,Fr).zip"}
    for code, z in carts.items():
        raw = _zip_rom(z, ".nds")
        if raw is None:
            print("skip  %s: no cartridge dump to compare with" % code)
            continue
        cart = dumps.NdsRom(data=raw)
        same = sum(1 for p in games[code].files if p in cart.files and games[code].read_file(p) == cart.read_file(p))
        check(same > 1000, "%s: %d of the collection's files are the cartridge's byte for byte" % (code, same))
        # rom-sound: the replaced sound_data.sdat at the cartridge's path (m2collection.DS_SDAT_FOLDER)
        sdat = m2.DS_SDAT_FOLDER[{"ACVE": "dra01", "ACBE": "dra02", "YR9E": "dra03"}[code]] + "sound_data.sdat"
        mine, theirs = games[code].read_file(sdat), cart.read_file(sdat)
        check(mine != theirs and mine[:4] == b"SDAT", "%s: %s is the collection's own (%d bytes, the cartridge's %d)"
              % (code, sdat, len(mine), len(theirs)))
        strms = [n for n in _sdat_names(theirs, "strm") if n]
        swar = next(n for n in _sdat_names(theirs, "swar") if n)
        sounds = {"s%d" % i: {"format": "sdat-strm", "sdat": sdat, "strm": n, "seconds": 2.0}
                  for i, n in enumerate(strms[1:len(strms):max(1, len(strms) // 4)])}
        sounds["w"] = {"format": "sdat-wave", "sdat": sdat, "swar": swar, "wave": 0}
        p = romsound.parse({"rom": code, "sounds": sounds, "banks": [{"name": "VX_TEST", "to": "file:data/sound/",
                            "cues": [{"name": "VX_" + n.upper(), "sound": n} for n in sorted(sounds)]}]})
        a, b = romsound.sounds(p, games[code]), romsound.sounds(p, resrecipes.RomFiles(cart))
        if code == "YR9E":   # (336 of OoE's streams are re-encoded at about 43.6 kHz: the same lengths, not the bytes)
            check(a["w"] == b["w"] and all(abs(len(a[k]) - len(b[k])) <= 2205 and max(a[k]) > 1000
                                           for k in a if k != "w"),
                  "YR9E rom-sound from the Dominus Collection: the wave the cartridge's, %d streams decode to the "
                  "cartridge's lengths" % (len(a) - 1))
        else:
            check(a == b, "%s rom-sound (%d streams, a wave) from the Dominus Collection: the cartridge's samples" % (
                code, len(a) - 1))
        if read is None:
            continue
        if code in ("ACVE", "ACBE"):   # (a player's helper recipe, its palette list as a ROM range: found by content)
            player, anim = {"ACVE": ("soma", 10), "ACBE": ("jonathan", 1)}[code]
            p = ds_range_recipe(os.path.join(REPO, z), cart, raw, player, anim)
            check(romart.run(p, _ByContent(games[code], cart), read) == romart.run(p, resrecipes.RomFiles(cart), read),
                  "%s's sprite (ds-sprite, its palette list a ROM range) from the Dominus Collection: the cartridge's "
                  "bytes" % player)
        if code == "YR9E":
            for f in ("refectio.json", "arma_custos.json"):
                p = romart.parse(json.load(open(os.path.join(HERE, "rom_art", f), encoding="utf-8")))
                check(romart.run(p, _ByContent(games[code], cart), read) == romart.run(p, resrecipes.RomFiles(cart), read),
                      "%s from the Dominus Collection: the cartridge's bytes" % f)
    for g in games.values():
        g.close()


if __name__ == "__main__":
    synthetic()
    real()
    print("\n%s" % ("all passed" if not FAILS else "%d FAILED" % len(FAILS)))
    sys.exit(1 if FAILS else 0)
