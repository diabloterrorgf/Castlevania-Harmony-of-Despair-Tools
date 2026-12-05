"""Checks for Inti Creates game support: the inti-game dump (hodlib/dumps.py, inti.py), its resources rules
(resources.py) and the inti-osb / rom-icon sources (romart.py, item_icons.py). docs/research/ROM_ART_RECIPES.md
section 17 has the formats.

  python tools/hodlib/test_inti.py

Synthetic (always): two small game folders made here (Curse of the Moon's exe/ and Data/ layout with a 0x38-header
bank, Curse of the Moon 2's game.exe and DataHash/ with a 0x6C-header bank), each bank packed and encrypted as the
games do, read back, drawn (a mirrored rectangle too), the resources block's inti-game rules and what the params may
not name.
Keys: the synthetic games use made-up test keys, and a tiny synthetic program checks the key finder; none of the
games' keys is in this file. Golden: the keys are found in the player's own Steamless-unpacked copies of the programs
(COTM_UNPACKED / COTM2_UNPACKED: paths of the .unpacked.exe files) or read from the tools' kept keys; without either a
game is skipped.
Golden (the player's own installs, read only; each skipped when absent): Steam's Curse of the Moon and Curse of the
Moon 2 in X:/STEAM/steamapps/common (or COTM_DIR / COTM2_DIR): each told by its program's sha256, every sprite bank
the program names read and drawn, Zangetsu's and Dominique's frames as rom-sprite sprites whose frames read back as
the banks draw them, and the examples' icons. Nothing is written but a temporary folder.
Gal Guardians: synthetic, a tiny 64-bit program with made-up keys and a file index (both record sizes), made-up
encrypted files, the finder, reading through the index and the refusals; golden, Grim Guardians: Demon Purge and Gal
Guardians: Servants of the Dark (GGDP_DIR / GGSD_DIR), keys from GGDP_UNPACKED / GGSD_UNPACKED (the Steamless copies)
or the tools' kept keys, the player banks Pl1_01 and Pl1_02 drawn, an icon and a rom-sprite sprite.
Gal Guardians' sounds (.bigrp, the DCT codec): synthetic parts (made-up tables) encoded here and decoded against a
plain float32 transcription of the codec, the tables' finder on the tiny program, a .bigrp by its name and by its
record's hash, rom-sound; golden, three sounds decoded equal (sha256) to the game's own decoder run on the same files,
a sample of every game's sounds decoded, and a rom-sound bank through the files taken.
"""
import hashlib
import json
import math
import os
import random
import shutil
import struct
import sys
import tempfile
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
from hodlib import dumps, inti, item_icons, resources, resrecipes, romart, romsound  # noqa: E402

FAILS = []
STEAM = "X:/STEAM/steamapps/common"
COTM = os.path.join(os.environ.get("COTM_DIR", STEAM + "/Bloodstained Curse of the Moon"), "exe", "COTM.exe")
COTM2 = os.path.join(os.environ.get("COTM2_DIR", STEAM + "/Bloodstained Curse of the Moon 2"), "game.exe")
SHA = {"COTM.exe": "6f73a7fbaaa0838441b2b54dccdbcffbbd74989d367facfd71ebb5c757684997",
       "game.exe": "e276ac35a3e092204db1d56f743ec9898f6546ba8a87f126a8b0c43836b76881",
       "PlZangetsu.osb": "023c574a889bae503bc5a9d6e94adff7a889034ec71d74fcdd81d5c2ea90955c",
       "IconWeapon00.osb": "40f5c04bf8b3054970ab904fc4f2de472258810ba557d97b8c3da52e0f2a2424",
       "Win/PlDominique.osb": "74ad57eda017ba974eabb6f58a5532c6953f5f64a4784155692c97b9e5ebbbe8",
       "Win/IconFace00.osb": "5f8e4e5eedc915c97c7aa0c1efb860ace817de6ebce017af976a4a3784b5e6ca"}
TPL = {"opd": "dlc:04/data/enemy/DLL_FCbat/p_FCbat.opd", "csr": "dlc:04/data/enemy/DLL_FCbat/f_FCbat.csr",
       "col": "dlc:04/data/enemy/DLL_FCbat/c_FCbat.col"}


def check(cond, what):
    print(("ok    " if cond else "FAIL  ") + what)
    if not cond:
        FAILS.append(what)


def refused(fn, part, what, errors=(romart.RomArtError, resources.ResourceError, item_icons.IconError,
                                     dumps.DumpError, romsound.RomSoundError)):
    try:
        fn()
    except errors as e:
        check(part in str(e), "%s (%s)" % (what, e))
        return
    check(False, what + " (nothing raised)")


def sha(b):
    return hashlib.sha256(b).hexdigest()


# ------------------------------------------------------------------------------------------------ synthetic
TSEED, TMUL, TKEY = 0x0123456789ABCDEF, 0x95, b"testkey1"   # (made-up test keys)
TKEYS = {"seed": TSEED, "mul": TMUL, "keys": {"obj": TKEY.decode()}}


def encrypt(data, key, seed=TSEED, mul=TMUL):
    """The cipher forwards (the state takes each encrypted byte), the inverse of inti.decrypt."""
    s = seed
    for c in key:
        s = (s + (c - 256 if c >= 128 else c)) * mul & inti.MASK
    out = bytearray(data)
    for i, p in enumerate(data):
        out[i] = p ^ (s >> (i & 31)) & 0xFF
        s = (s + out[i]) * mul & inti.MASK
    return bytes(out)


def texture(w, h):
    """BGRA: a red 4x4 block at (0, 0), a green 4x2 at (4, 0) whose left column is blue, the rest transparent."""
    px = bytearray(w * h * 4)
    for y in range(4):
        for x in range(4):
            px[4 * (y * w + x):4 * (y * w + x) + 4] = bytes((0, 0, 248, 255))
    for y in range(2):
        for x in range(4, 8):
            px[4 * (y * w + x):4 * (y * w + x) + 4] = bytes((248, 0, 0, 255) if x == 4 else (0, 248, 0, 255))
    return bytes(px)


def quad(x, y, w, h, u, v, tw, th, mirror=False):
    """Four vertices (x, y up) drawing texture rect (u, v, w, h) at (x, y) .. (x + w, y + h) from the origin."""
    u0, u1 = (u + w, u) if mirror else (u, u + w)
    return [(x, y, 0.0, u0 / tw, (v + h) / th), (x, y + h, 0.0, u0 / tw, v / th), (x + w, y + h, 0.0, u1 / tw, v / th),
            (x + w, y, 0.0, u1 / tw, (v + h) / th)]


def frame_table(frames):
    """count, 24-byte records, then each frame's vertices and indices (offsets from its record)."""
    n = len(frames)
    head = struct.pack("<I", n)
    body = b""
    base = 4 + 24 * n
    recs = b""
    for k, vs in enumerate(frames):
        rec = 4 + 24 * k
        voff = base + len(body) - rec
        vb = b"".join(struct.pack("<5f", *v) for v in vs)
        ib = b"".join(struct.pack("<6H", 4 * q, 4 * q + 1, 4 * q + 2, 4 * q, 4 * q + 2, 4 * q + 3)
                      for q in range(len(vs) // 4))
        recs += struct.pack("<6I", 24, 0, voff, voff + len(vb), len(vs), len(vs) // 4 * 6)
        body += vb + ib
    return head + recs + body


FRAMES = [quad(-2, 0, 4, 4, 0, 0, 16, 16) + quad(-2, 4, 4, 2, 4, 0, 16, 16),
          quad(0, 0, 4, 2, 4, 0, 16, 16, mirror=True),
          []]


def bank_v1(w=16, h=16):
    tex = texture(w, h)
    table = frame_table(FRAMES)
    toff = 0x38
    foff = toff + 2 * len(tex)
    head = struct.pack("<14I", 0x38, len(tex), 0, w, h, toff, len(table), foff, 1, len(FRAMES), 0, len(tex), 0,
                       toff + len(tex))
    return head + tex + bytes(len(tex)) + table


def bank_v2(w=16, h=16):
    tex = texture(w, h)
    table = frame_table(FRAMES)
    rec = 0x6C
    toff = rec + 0x18
    foff = toff + len(tex)
    head = bytearray(0x6C)
    struct.pack_into("<I", head, 0, 0x6C)
    struct.pack_into("<4I", head, 0x18, len(table), foff, 1, len(FRAMES))
    struct.pack_into("<I", head, 0x4C, rec)
    return bytes(head) + struct.pack("<5I", toff, len(tex), 0, w, h) + bytes(4) + tex + table


def packed(data):
    return encrypt(struct.pack("<I", len(data)) + zlib.compress(data), TKEY)


def make_games(tmp):
    """Curse of the Moon's layout (exe/COTM.exe, Data/) and Curse of the Moon 2's (game.exe, DataHash/)."""
    one = os.path.join(tmp, "cotm")
    os.makedirs(os.path.join(one, "exe"))
    os.makedirs(os.path.join(one, "Data"))
    with open(os.path.join(one, "exe", "COTM.exe"), "wb") as f:
        f.write(b"MZ test one")
    with open(os.path.join(one, "Data", inti.hashed_name("Pl.osb")), "wb") as f:
        f.write(packed(bank_v1()))
    with open(os.path.join(one, "Data", inti.hashed_name("Bad.osb")), "wb") as f:
        f.write(encrypt(struct.pack("<I", 64) + b"\x99" * 64, TKEY))
    with open(os.path.join(one, "Data", inti.hashed_name("Cut.osb")), "wb") as f:
        f.write(packed(bank_v1())[:-9])
    two = os.path.join(tmp, "cotm2")
    os.makedirs(os.path.join(two, "DataHash"))
    with open(os.path.join(two, "game.exe"), "wb") as f:
        f.write(b"MZ test two")
    with open(os.path.join(two, "DataHash", inti.hashed_name("Win/Pl.osb")), "wb") as f:
        f.write(packed(bank_v2()))
    os.makedirs(os.path.join(tmp, "other"))
    with open(os.path.join(tmp, "other", "x.exe"), "wb") as f:
        f.write(b"MZ")
    return os.path.join(one, "exe", "COTM.exe"), os.path.join(two, "game.exe"), os.path.join(tmp, "other", "x.exe")


TSND = b"sndtest1"   # (a made-up sound banks' key)


def range_stream(blocks, ch=1):
    """The Range codec's stream of blocks [(lo, hi, bits, codes)] (one channel) -> (packed segment, samples)."""
    out, want = bytearray(), []
    for lo, hi, bits, codes in blocks:
        v = (bits - 1) | ((lo >> 5) & 0x7FF) << 3 | ((hi >> 6) & 0x3FF) << 14
        out += struct.pack("<I", v)[:3]
        acc = sum(q << (k * bits) for k, q in enumerate(codes))
        out += acc.to_bytes((len(codes) * bits + 7) // 8, "little")
        mask = (1 << bits) - 1
        for q in codes:
            d = (hi - lo) * q
            want.append(lo + (d // mask if d >= 0 else -(-d // mask)))
    return struct.pack("<I", len(out)) + zlib.compress(bytes(out)), want


def sound_bank(v2=True, block=4):
    """A bank: entry 0 a waveform (intro of one block, main of two), entry 1 music (type 2)."""
    hs, es = (0x10, 0x40) if v2 else (0x0C, 0x34)
    intro, w1 = range_stream([(-1024, 2048, 3, [0, 7, 3, 5])])
    main, w2 = range_stream([(0, 4096, 2, [3, 2, 1, 0]), (-4096, 0, 8, [255, 0, 128, 1])])
    d = bytearray(struct.pack("<3I", hs, es, 2) + bytes(hs - 12) + bytes(2 * es))
    at = hs
    struct.pack_into("<2I", d, at + 8, 0, 48000)
    d[at + 0x10] = 1
    struct.pack_into("<I", d, at + 0x18, block)
    off = 2 * es
    struct.pack_into("<3I", d, at + 0x1C, 4, len(intro), off)
    struct.pack_into("<3I", d, at + 0x28, 8, len(main), off + len(intro))
    struct.pack_into("<I", d, at + es + 8, 2)
    return bytes(d) + intro + main, w1 + w2


def tiny_program(key=TKEY, bind=False, snd=None):
    """A minimal 32-bit PE: .text with the routine's shape (the seed's halves loaded, the multiplier pushed, the index
    ANDed with 31) and a push of the key's address; .rdata with the key and the name of a bank the game has."""
    base, text_rva, rdata_rva = 0x400000, 0x1000, 0x2000
    code = ((b"\xb8" + struct.pack("<I", base + rdata_rva + 0x18) if snd else b"")   # (mov eax, the sound key)
            + b"\x68" + struct.pack("<I", base + rdata_rva) + b"\xe8\x00\x00\x00\x00"     # push key; call
            + b"\xbf" + struct.pack("<I", TSEED & 0xFFFFFFFF) + b"\xba" + struct.pack("<I", TSEED >> 32)
            + b"\x83\xe1\x1f\x6a\x00\x68" + struct.pack("<I", TMUL) + b"\xc3")
    rdata = key + b"\0" * (16 - len(key)) + b"Pl.osb\0" + b"\0"
    if snd:
        rdata += snd + b"\0"
    secs = [(b".text", text_rva, code), (b".rdata", rdata_rva, rdata)] + ([(b".bind", 0x3000, b"\0")] if bind else [])
    head = bytearray(0x400)
    head[0:2] = b"MZ"
    struct.pack_into("<I", head, 0x3C, 0x40)
    head[0x40:0x44] = b"PE\0\0"
    struct.pack_into("<HH", head, 0x44, 0x14C, len(secs))
    struct.pack_into("<H", head, 0x54, 0xE0)
    struct.pack_into("<H", head, 0x58, 0x10B)
    struct.pack_into("<I", head, 0x58 + 28, base)
    struct.pack_into("<I", head, 0x58 + 56, 0x4000)
    out = bytes(head)
    for k, (name, rva, body) in enumerate(secs):
        at = 0x58 + 0xE0 + 40 * k
        raw = 0x400 + 0x200 * k
        out = out[:at] + name.ljust(8, b"\0") + struct.pack("<4I", 0x200, rva, 0x200, raw) + out[at + 24:]
    for k, (name, rva, body) in enumerate(secs):
        out += body.ljust(0x200, b"\0")
    return out


def synthetic(tmp):
    print("-- synthetic: folders, cipher, banks")
    exe1, exe2, other = make_games(tmp)
    check(inti.decrypt(encrypt(b"hello world" * 50, b"k"), TSEED, TMUL, b"k") == b"hello world" * 50,
          "the cipher undoes itself")
    inti.KEYS_DIR = os.path.join(tmp, "keys")
    refused(lambda: dumps.open_dump(exe1, "inti-game"), "Steamless", "no keys found yet: the program asks for them")
    check(inti.cached_keys(inti.program_sha256(exe1)) is None, "no keys kept yet")
    prog = os.path.join(tmp, "unpacked.exe")
    with open(prog, "wb") as f:
        f.write(tiny_program())
    found = inti.find_keys(prog, os.path.dirname(os.path.dirname(exe1)) + "/Data")
    check({k: found[k] for k in ("seed", "mul", "keys")} == TKEYS and found["proof"] == "Pl.osb",
          "the key finder: seed, multiplier and key from a program, proven on a bank it names")
    wrapped_prog = os.path.join(tmp, "wrapped.exe")
    with open(wrapped_prog, "wb") as f:
        f.write(tiny_program(bind=True))
    check(inti.wrapped(wrapped_prog) and not inti.wrapped(prog), "a wrapped program is told by its .bind section")
    refused(lambda: inti.find_keys(wrapped_prog, os.path.dirname(os.path.dirname(exe1)) + "/Data"), "Steamless",
            "the finder refuses a wrapped program")
    other_prog = os.path.join(tmp, "other.exe")
    with open(other_prog, "wb") as f:
        f.write(tiny_program(key=b"wrongkey"))
    refused(lambda: inti.find_keys(other_prog, os.path.dirname(os.path.dirname(exe1)) + "/Data"), "not found",
            "keys that do not open the game's banks are refused")
    for exe in (exe1, exe2):
        inti.save_keys(inti.program_sha256(exe), found)
    g1, g2 = dumps.open_dump(exe1, "inti-game"), dumps.open_dump(exe2, "inti-game")
    check(g1.data.endswith("Data") and g2.data.endswith("DataHash"), "the data folder: ../Data beside exe/, DataHash "
          "beside game.exe")
    check(g1.read_file("COTM.exe") == b"MZ test one", "the program by its file name")
    check(g1.read_file("Pl.osb") == bank_v1() and g2.read_file("Win/Pl.osb") == bank_v2(),
          "a bank by the game's name: decrypted and unpacked")
    refused(lambda: dumps.open_dump(other, "inti-game"), "no Data or DataHash", "a program with no data folder")
    refused(lambda: g1.read_file("Pl.ttb"), "reads .osb", "a kind of file this reader does not read")
    refused(lambda: g1.read_file("../exe/COTM.exe"), "not a name", "a path out of the folder")
    refused(lambda: g1.read_file("Gone.osb"), "not in the game's files", "a name with no file")
    refused(lambda: g1.read_file("Bad.osb"), "", "a file that does not unpack")
    refused(lambda: g1.read_file("Cut.osb"), "", "a cut file")
    zp = os.path.join(tmp, "g.zip")
    with open(zp, "wb") as f:
        f.write(b"PK\x03\x04" + bytes(30))
    refused(lambda: dumps.open_dump(zp, "inti-game"), "not an archive", "a zip instead of the program")
    check(dumps.pick_extensions("inti-game") == (".exe",), "the file dialog offers .exe only")
    for b in (bank_v1(), bank_v2()):
        sp = inti.Sprites(b)
        check(sp.count == 3, "header %#x: three frames" % b[0])
        x, y, w, h, px = sp.frame(0)
        red, green, blue = (248, 0, 0, 255), (0, 248, 0, 255), (0, 0, 248, 255)
        check((x, y, w, h) == (-2, -6, 4, 6) and px[2 * 4:] == [red] * 16 and px[:8] == [blue, green, green, green] * 2,
              "header %#x frame 0: two rectangles, y up (the second above the first)" % b[0])
        check(sp.frame(1)[:4] == (0, -2, 4, 2) and sp.frame(1)[4][:4] == [green, green, green, blue],
              "header %#x frame 1: a mirrored rectangle" % b[0])
        check(sp.frame(2) == (0, 0, 0, 0, []), "an empty frame")
        refused(lambda sp=sp: sp.frame(3), "frames 0 to 2", "a frame past the table")
    bad = bytearray(bank_v1())
    struct.pack_into("<I", bad, 12, 4096)
    refused(lambda: inti.Sprites(bytes(bad)), "4096x16", "a texture over 2048 a side")
    bad = bytearray(bank_v1())
    struct.pack_into("<I", bad, 28, len(bad))
    refused(lambda: inti.Sprites(bytes(bad)), "past the file's end", "a frame table past the end")
    tab = frame_table([quad(0, 0, 4, 4, 0, 0, 16, 16)[:3]])
    refused(lambda: _with_table(tab).frame(0), "not rectangles", "three vertices")
    stretched = frame_table([[(0, 0, 0, 0, 0.5), (0, 8, 0, 0, 0), (8, 8, 0, 0.25, 0), (8, 0, 0, 0.25, 0.5)]])
    refused(lambda: _with_table(stretched).frame(0), "unscaled", "a rectangle drawn scaled")
    return g1, g2


def _with_table(table):
    tex = texture(16, 16)
    foff = 0x38 + 2 * len(tex)
    head = struct.pack("<8I", 0x38, len(tex), 0, 16, 16, 0x38, len(table), foff) + bytes(0x38 - 32)
    return inti.Sprites(head + tex + bytes(len(tex)) + table)


def _block(code, exe, exe_sha, files):
    return {"sources": [{"id": "g", "kind": "inti-game", "label": "An Inti Creates game", "accept": [
        {"id": "steam", "label": "Steam", "game_code": code, "files": {exe: exe_sha}}]}],
        "files": [{"name": "raw/g/" + p.rsplit("/", 1)[-1], "from": "g", "get": {"path": p}, "sha256": h}
                  for p, h in files.items()]}


def synthetic_sound(tmp, exe1, exe2):
    print("-- synthetic: sound banks")
    b2, want = sound_bank(True)
    b1, _ = sound_bank(False)
    h1, h2 = "1" * 32, "2" * 32
    d1 = os.path.join(os.path.dirname(os.path.dirname(exe1)), "Data")
    with open(os.path.join(d1, h1), "wb") as f:
        f.write(encrypt(b1, TSND))
    with open(os.path.join(os.path.dirname(exe2), "DataHash", h2), "wb") as f:
        f.write(b2)
    prog = os.path.join(tmp, "unpacked_snd.exe")
    with open(prog, "wb") as f:
        f.write(tiny_program(snd=TSND))
    found = inti.find_keys(prog, d1)
    check(found["keys"] == {"obj": TKEY.decode(), "snd": TSND.decode()}, "the key finder: the sound banks' key, "
          "proven on an encrypted bank's header")
    check(found["sound_checked"] and inti.keys_complete(found) and not inti.keys_complete(TKEYS),
          "keys kept before the sound key was looked for are not complete (the Mod Loader finds them again)")
    found2 = inti.find_keys(prog, os.path.join(os.path.dirname(exe2), "DataHash"))
    check("snd" not in found2["keys"], "plain sound banks: no sound key looked for")
    g1, g2 = dumps.open_dump(exe1, "inti-game"), dumps.open_dump(exe2, "inti-game")
    refused(lambda: g1.read_file(h1 + ".snd"), "no key was found", "an encrypted bank without the sound key")
    check(g2.read_file(h2 + ".snd") == b2, "a plain bank by its data file's name")
    g1 = inti.Game(exe1, found)
    check(g1.read_file(h1 + ".snd") == b1, "an encrypted bank decrypted with the sound key")
    ents = inti.sound_entries(b2)
    check([(e["type"], e["samples"]) for e in ents] == [(0, 12), (2, 0)], "the entries: a waveform, music")
    for b in (b1, b2):
        smp, ch, rate = inti.decode_sound(b, 0)
        check(list(smp) == want and (ch, rate) == (1, 48000), "header %#x: the Range codec decoded (intro, then main; "
              "2, 3 and 8 bits; truncated division)" % b[0])
    check(list(inti.decode_sound(b2, 0, 5 / 48000)[0]) == want[:8], "at most its seconds (whole blocks)")
    refused(lambda: inti.decode_sound(b2, 1), "music is not read", "a music entry")
    refused(lambda: inti.decode_sound(b2, 2), "entries 0 to 1", "an entry past the bank")
    refused(lambda: g2.read_file("3" * 32 + ".snd"), "not in the game's files", "a bank that is not there")
    refused(lambda: g2.read_file("notahash.snd"), "32 hex digits", "a bank not named by its data file")
    refused(lambda: inti.sound_entries(b"\x10\0\0\0" + bytes(60)), "not a sound bank", "not a bank")
    cut = bytearray(b2)
    struct.pack_into("<I", cut, 0x10 + 0x28 + 4, 10 ** 6)
    refused(lambda: inti.decode_sound(bytes(cut), 0), "outside the bank", "a part past the bank's end")

    class Rom:
        def read_file(self, p):
            return {h2 + ".snd": b2}[p]
    bank = {"rom": "COTM2-STEAM", "sounds": {"s": {"format": "inti-sound", "file": h2 + ".snd", "entry": 0}},
            "banks": [{"name": "SE_INTITEST", "to": "package:data/sound/", "cues": [{"name": "SE_INTITEST_0",
                                                                                     "sound": "s"}]}]}
    ps = romsound.parse(bank)
    spec = romsound.rom_spec(ps)
    check(spec["inputs"] == (h2 + ".snd",) and spec["capability"] == "inti-convert" and spec["kind"] == "inti-game",
          "rom-sound rom_spec: the bank, inti-convert")
    check(romsound.run(ps, Rom())["SE_INTITEST.xwb"][:4] == b"DNBW", "rom-sound: a bank from the game's waveform")
    for bad, part, what in (({"file": "x.snd"}, "32 hex", "a bank by another name"),
                            ({"entry": -1}, "entry is", "a negative entry"),
                            ({"format": "png-game-wav"}, "format", "png-game-wav on Curse of the Moon 2")):
        b = json.loads(json.dumps(bank))
        b["sounds"]["s"].update(bad)
        refused(lambda b=b: romsound.parse(b), part, what)
    b = json.loads(json.dumps(bank))
    b["sounds"]["s"]["entry"] = 1
    refused(lambda: romsound.run(romsound.parse(b), Rom()), "music is not read", "rom-sound on a music entry")


def synthetic_resources(tmp):
    print("-- synthetic: the resources block")
    exe1, exe2, _other = make_games(os.path.join(tmp, "r"))
    res = resources.Resources(os.path.join(tmp, "res"), "inti-test", _block(
        "COTM2-STEAM", "game.exe", sha(b"MZ test two"), {"Win/Pl.osb": sha(bank_v2())}))
    st = res.extract("g", exe2)
    check(st["ready"] and res.record()["sources"]["g"]["variant"] == "steam", "taken: told by the program's sha256")
    files = resrecipes.ResourceFiles(res.reader(), "g")
    check(files.read_file("Win/Pl.osb") == bank_v2(), "the bank as a recipe reads it")
    res2 = resources.Resources(os.path.join(tmp, "res2"), "inti-test2", _block(
        "COTM2-STEAM", "game.exe", "0" * 64, {"Win/Pl.osb": sha(bank_v2())}))
    refused(lambda: res2.extract("g", exe2), "not those of", "another program: refused, by its files")
    for bad, part, what in (({"folder": "x"}, "unknown keys", "no folder in a game's folder"),
                            ({"sha256": "0" * 64}, "checked by its files", "no whole-file sha256")):
        b = _block("COTM-STEAM", "COTM.exe", "0" * 64, {"Pl.osb": "0" * 64})
        b["sources"][0]["accept"][0].update(bad)
        refused(lambda b=b: resources.parse(b), part, what)
    b = _block("COTM-STEAM", "COTM.exe", "0" * 64, {})
    b["files"] = [{"name": "raw/g/x", "from": "g", "get": {"offset": 0, "size": 4}, "sha256": "0" * 64}]
    refused(lambda: resources.parse(b), "ROMs only", "no offset gets from a game's folder")
    return files


def _sprite(rom, src, frames):
    return {"rom": rom, "sources": {"s": src}, "template": TPL,
            "sprites": [{"opd": "p_t.opd", "pages": "f_t", "col": "c_t.col", "to": "package:data/x/", "pack": "rows",
                         "frames": [{"src": "s", "frame": n} for n in frames],
                         "palettes": [{"src": "s", "index": 0}]}]}


def synthetic_params(files):
    print("-- synthetic: params")
    src = {"format": "inti-osb", "file": "Win/Pl.osb"}
    p = romart.parse(_sprite("COTM2-STEAM", src, [0, 1]))
    spec = romart.rom_spec(p)
    check(spec["kind"] == "inti-game" and spec["inputs"] == ("Win/Pl.osb",) and spec["capability"] == "inti-convert",
          "rom_spec: the bank's name, inti-convert")
    srcs = romart._open_sources(p["sources"], files, {})
    x, y, w, h, px = srcs["s"].image(0)
    pal = srcs["s"].palette(0)
    check((x, y, w, h) == (-2, -6, 4, 6) and [pal[v] for v in px[8:12]] == [(31, 0, 0)] * 4 and px[0] and
          pal[px[0]] == (0, 0, 31), "the source as rom-sprite opens it: 5-bit colours, the bank's palette")
    q = romart._open_sources(romart.parse(_sprite("COTM2-STEAM", dict(src, palette_from=[1]), [1]))["sources"],
                             files, {})["s"]
    check(q.palette(0)[1:3] == [(0, 0, 31), (0, 31, 0)] and (0, 31, 0) in q.palette(0) and (31, 0, 0) not in
          q.palette(0), "palette_from: only those frames' colours")
    f = romart._open_sources(romart.parse(_sprite("COTM2-STEAM", dict(src, palette="frame"), [0]))["sources"],
                             files, {})["s"]
    check(f.palette(1)[1:3] == [(0, 0, 31), (0, 31, 0)], "palette frame: frame 1's own")
    for bad, part, what in (({"file": "Win/Pl.ttb"}, ".osb", "a file that is not a bank"),
                            ({"file": "../Pl.osb"}, "a path", "a path out of the folder"),
                            ({"palette": "cell"}, "palette is", "an unknown palette mode"),
                            ({"colours": 16}, "colours", "16 colours (slot 0 is transparent)"),
                            ({"palette": "frame", "palette_from": [0]}, "palette sheet only", "palette_from with frame"),
                            ({"palette_from": []}, "palette_from", "an empty palette_from"),
                            ({"cell": [8, 8]}, "unknown key", "a dxlib-cells key")):
        refused(lambda bad=bad: romart.parse(_sprite("COTM2-STEAM", dict(src, **bad), [0])), part, what)
    refused(lambda: romart.parse(_sprite("RKS-STEAM", src, [0])), "format is", "inti-osb on another game")
    refused(lambda: romart._open_sources(romart.parse(_sprite("COTM2-STEAM", src, [7]))["sources"], files,
                                         {})["s"].image(7), "frames 0 to 2", "a frame past the bank")
    ic = item_icons.parse({"rom": "COTM2-STEAM", "sheet": "sub", "icons": [
        {"cell": 92, "file": "Win/Pl.osb", "frame": 0}]})
    check(item_icons.rom_spec(ic)["inputs"] == ("Win/Pl.osb",) and item_icons.rom_spec(ic)["capability"] ==
          "inti-convert", "rom-icon rom_spec")
    rows = item_icons.inti_icon(files.read_file, ic["icons"][0])
    check(rows[5][6] == (0, 0, 248, 255) and rows[7][6] == (248, 0, 0, 255) and rows[0][0] == (0, 0, 0, 0),
          "an icon drawn, centred")
    crop = item_icons.parse({"rom": "COTM2-STEAM", "sheet": "sub", "icons": [
        {"cell": 92, "file": "Win/Pl.osb", "frame": 0, "crop": [0, 2, 4, 4], "size": [2, 2]}]})["icons"][0]
    rows = item_icons.inti_icon(files.read_file, crop)
    check([rows[7][7], rows[8][8]] == [(248, 0, 0, 255)] * 2 and rows[6][7] == (0, 0, 0, 0),
          "an icon cropped and shrunk")
    for bad, part, what in (({"frame": -1}, "frame", "a negative frame"),
                            ({"file": "a.bmp"}, ".osb", "an icon from a .bmp"),
                            ({"crop": [0, 0, 32, 32]}, "give a size", "a crop over 16x16 without a size"),
                            ({"crop": [0, 0, 0, 4]}, "crop is", "an empty crop"),
                            ({"rect": [0, 0, 4, 4]}, "optionally crop", "a dxlib rect")):
        refused(lambda bad=bad: item_icons.parse({"rom": "COTM-STEAM", "sheet": "sub", "icons": [
            dict({"cell": 92, "file": "Pl.osb", "frame": 0}, **bad)]}), part, what)
    big = dict(crop, crop=[0, 0, 4, 8])
    refused(lambda: item_icons.inti_icon(files.read_file, big), "outside", "a crop outside the frame")


# ------------------------------------------------------------------------------------------------ golden
def _golden_block(code, exe, files):
    return {"sources": [{"id": "g", "kind": "inti-game", "label": "Curse of the Moon", "accept": [
        {"id": "steam", "label": "Steam", "game_code": code, "files": {exe: SHA[exe]}}]}],
        "files": [{"name": "raw/g/" + p.rsplit("/", 1)[-1], "from": "g", "get": {"path": p}, "sha256": SHA[p]}
                  for p in files]}


def _frames_match(bank, frames, out):
    """The sprite's frames read back as the bank draws them: every drawn pixel at its place from the origin."""
    from hodlib import sotn_sprites as ss
    sp = inti.Sprites(bank)
    doc = ss.OpdDoc(out["p_t.opd"])
    pages = [ss.csr_pixels(out[n if n.endswith(".csr") else n + ".csr"]) for n in doc.texture_names()]
    ok = True
    for i, n in enumerate(frames):
        x0, y0, w, h, px = sp.frame(n)
        want = {(x0 + k % w, y0 + k // w) for k, p in enumerate(px) if p[3]}
        got = set()
        for (x, y, page, u, v, pw_, ph_, _fl) in doc.frame_parts(i):
            pw, _ph, pp = pages[page]
            got |= {(x + c, y + r) for r in range(ph_) for c in range(pw_) if pp[(v + r) * pw + u + c]}
        ok = ok and got == want and bool(want)
    return ok


def golden(tmp):
    print("-- the player's own installs")
    from hodlib import test_romart
    read = test_romart.game_reader()
    for code, exe, path, bank, icon in (
            ("COTM-STEAM", "COTM.exe", COTM, "PlZangetsu.osb", {"cell": 92, "file": "IconWeapon00.osb", "frame": 30}),
            ("COTM2-STEAM", "game.exe", COTM2, "Win/PlDominique.osb",
             {"cell": 93, "file": "Win/IconFace00.osb", "frame": 4, "crop": [0, 2, 16, 16]})):
        if not os.path.isfile(path):
            print("skip: %s is not here" % path)
            continue
        unpacked = os.environ.get("COTM_UNPACKED" if code == "COTM-STEAM" else "COTM2_UNPACKED", "")
        sha = inti.program_sha256(path)
        keys = None
        if unpacked and os.path.isfile(unpacked):
            keys = inti.find_keys(unpacked, os.path.join(os.path.dirname(path), "..", "Data") if code == "COTM-STEAM"
                                  else os.path.join(os.path.dirname(path), "DataHash"))
            check(keys["proof"].endswith(".osb"), "%s: the keys found in the Steamless copy (proven on %s)" % (
                exe, keys["proof"]))
        else:
            inti.KEYS_DIR = None
            keys = inti.cached_keys(sha)
        if keys is None:
            print("skip: no Steamless-unpacked copy of %s (COTM_UNPACKED / COTM2_UNPACKED) and no kept keys" % exe)
            continue
        inti.KEYS_DIR = os.path.join(tmp, "golden_keys")
        inti.save_keys(sha, keys)
        g = dumps.open_dump(path, "inti-game")
        check(code.split("-")[0].replace("COTM2", "Moon 2").replace("COTM", "Moon") in g.label,
              "%s: the folder's label names the game (%s)" % (exe, g.label))
        with open(path, "rb") as f:
            names = sorted(set(m.decode() for m in __import__("re").findall(rb"[A-Za-z0-9_]{2,40}\.osb", f.read())))
        n = refused_ = 0
        drawn = set()
        for nm in names:
            for p in ((nm, "Patch/" + nm) if code == "COTM-STEAM" else ("Win/" + nm, "Patch/Win/" + nm)):
                if os.path.isfile(os.path.join(g.data, inti.hashed_name(p))):
                    try:
                        sp = inti.Sprites(g.read_file(p), p)
                        for k in range(sp.count):
                            sp.frame(k)
                        n += 1
                        drawn.add(p.rsplit("/", 1)[-1])
                    except dumps.DumpError:
                        refused_ += 1   # (text, cut-scene and stage banks drawn scaled or textured otherwise)
        chars = {nm for nm in names if nm.startswith(("Pl", "Icon"))}
        check(n > 150 and chars and chars <= drawn, "%s: %d banks the program names drawn, every Pl* and Icon* one "
              "among them (%d); %d others refused with a reason, none failed otherwise" % (exe, n, len(chars),
                                                                                         refused_))
        res = resources.Resources(os.path.join(tmp, code), "inti-" + code.lower(),
                                  _golden_block(code, exe, (bank, icon["file"])))
        st = res.extract("g", path)
        check(st["ready"], "%s: told by its sha256, the banks taken" % exe)
        files = resrecipes.ResourceFiles(res.reader(), "g")
        ic = item_icons.parse({"rom": code, "sheet": "sub", "icons": [icon]})
        rows = item_icons.inti_icon(files.read_file, ic["icons"][0])
        x, y, w, h, px = inti.Sprites(files.read_file(icon["file"])).frame(icon["frame"])
        cx, cy, cw, ch = icon.get("crop", [0, 0, w, h])
        ok = all(rows[(16 - ch) // 2 + r][(16 - cw) // 2 + c] == px[(cy + r) * w + cx + c] for r in range(ch)
                 for c in range(cw))
        check(ok, "%s: the icon is the drawn frame %d%s, centred" % (exe, icon["frame"], " cropped" * ("crop" in icon)))
        if read is None:
            print("skip: the dev Wrexxial game is not here: the rom-sprite run needs its template")
            continue
        frames = [1, 2, 3, 4, 20, 40]
        for extra in ({}, {"palette": "frame"}, {"palette_from": [1, 2, 3, 4]}):
            src = dict({"format": "inti-osb", "file": bank}, **extra)
            p = _sprite(code, src, frames)
            if extra.get("palette") == "frame":
                p["sprites"][0]["frames"] = [{"src": "s", "frame": n, "palette": k} for k, n in enumerate(frames)]
                p["sprites"][0]["palettes"] = [{"src": "s", "index": n} for n in frames]
            out = romart.run(romart.parse(p), files, read)
            check(_frames_match(files.read_file(bank), frames, out), "%s: %s frames %s read back as the bank draws "
                  "them (%s)" % (exe, bank, frames, extra or "palette sheet"))
        out = item_icons.run(ic, files, read)
        check(list(out) == ["icon00_sub.dds"], "%s: rom-icon writes the sub sheet" % exe)
        golden_sound(g, code, exe)


def golden_sound(g, code, exe):
    """Every waveform of the game's sound banks decodes (its first 2 s), and one becomes a rom-sound bank."""
    banks = sorted(n for n in os.listdir(g.data) if inti.HASH_RE.match(n))
    n = waves = music = 0
    first = None
    for h in banks:
        try:
            b = g.read_file(h + ".snd")
        except dumps.DumpError:
            continue
        n += 1
        for e in inti.sound_entries(b, h):
            if e["type"] != 0:
                music += 1
                continue
            smp, ch, rate = inti.decode_sound(b, e["index"], 2.0, h)
            waves += 1
            if first is None and max(map(abs, smp)) > 1000:
                first = (h + ".snd", e["index"])
    check(n >= 10 and waves > 600 and first, "%s: %d sound banks, %d waveforms decoded (2 s each), %d music entries "
          "not read" % (exe, n, waves, music))

    class Rom:
        def read_file(self, p):
            return g.read_file(p)
    ps = romsound.parse({"rom": code, "sounds": {"s": {"format": "inti-sound", "file": first[0], "entry": first[1]}},
                         "banks": [{"name": "SE_INTIG", "to": "package:data/sound/", "cues": [{"name": "SE_INTIG_0",
                                                                                               "sound": "s"}]}]})
    check(romsound.run(ps, Rom())["SE_INTIG.xwb"][:4] == b"DNBW", "%s: %s entry %d as a rom-sound bank" % (
        exe, first[0], first[1]))


# ------------------------------------------------------------------------------------------------ Gal Guardians
GH0, GHMUL, GSECRET = 0x12345678, 0x93, b"tst.sec"   # (made-up test keys: the name hash's start and multiplier, the word)
GKEYS = {"seed": TSEED, "mul": TMUL}


def gih(s):
    return inti.ih(s, GH0, GHMUL)


def gg_index(entries, stride):
    """A file index: the block table, an empty hash table, the records, the paths' pool. entries: (logical name or a
    folder's, physical path, type, offset, size, usize, flags, addon)."""
    pool, recs = b"", b""
    for name, phys, typ, off, size, usize, flags, addon in entries:
        at = len(pool)
        pool += phys.encode() + b"\0"
        h = inti.gg_name_hash(name, GH0, GHMUL)
        if stride == 0x2C:
            recs += struct.pack("<QIIIIIIIII", 0, h, 0, 0, at, typ, off, size, flags, addon << 16)
        else:
            recs += struct.pack("<QIIIIIIIIIIQ", 0, h, 0, 0, at, typ, off, size, usize, flags, addon << 16, 0)
    hashes = struct.pack("<3I", 0x0C, 8, 0)
    recs = struct.pack("<3I", 0x0C, stride, len(entries)) + recs
    b0 = 0x30
    b1 = b0 + len(hashes)
    b2 = b1 + len(recs)
    head = struct.pack("<3I6I", 0x0C, 8, 3, b0, len(hashes), b1, len(recs), b2, len(pool)).ljust(0x30, b"\0")
    return head + hashes + recs + pool


def gg_phys(plat, name):
    return "/".join([plat] + ["%08x" % gih(c) for c in name.split("/")])


def f32bits(x):
    return struct.unpack("<I", struct.pack("<f", x))[0]


def f32(x):
    return struct.unpack("<f", struct.pack("<f", x))[0]


TBASIS = [0.25] + [math.sqrt(0.125) * math.cos(m * math.pi / 32) for m in range(1, 16)]
TDCT = {"cos": [f32bits(x) for x in TBASIS], "step": [f32bits(k + 2.0) for k in range(16)]}   # (made-up steps)


def dct_part(res, ch, nb, q, total):
    """A DCT part from residuals res[frame][channel][band] (each coded with the smallest width that holds it)."""
    nibbles = [[bytearray((len(res) + 1) // 2) for _k in range(nb)] for _c in range(ch)]
    acc, nbits = 0, 0
    for f, fr in enumerate(res):
        for c in range(ch):
            for k in range(nb):
                r = fr[c][k]
                if r in (0, -1):
                    w, v = 0, -r
                elif r > 0:
                    w, v = r.bit_length(), r
                else:
                    w = (-r - 1).bit_length()
                    v = r + (1 << w)
                assert w <= 15
                nibbles[c][k][f >> 1] |= w << (4 * (f & 1))
                acc |= v << nbits
                nbits += max(w, 1)
    head = bytearray(0x114)
    struct.pack_into("<I4BI", head, 0, 0x114, q, nb, ch, 0, total)
    body = bytearray()
    for c in range(ch):
        for k in range(nb):
            z = struct.pack("<I", len(nibbles[c][k])) + zlib.compress(bytes(nibbles[c][k]))
            struct.pack_into("<I", head, 0xC + 4 * (c * 16 + k), 0x114 + len(body))
            struct.pack_into("<I", head, 0x8C + 4 * (c * 16 + k), len(z))
            body += z
    raw = acc.to_bytes((nbits + 7) // 8, "little")
    struct.pack_into("<2I", head, 0x10C, 0x114 + len(body), len(raw))
    return bytes(head + body + raw)


def ref_dct(res, ch, nb, q, total, tables):
    """The codec as ROM_ART_RECIPES.md 17.6a states it, one float32 operation at a time (plain, slow)."""
    basis = [struct.unpack("<f", struct.pack("<I", x))[0] for x in tables["cos"]]
    step = [struct.unpack("<f", struct.pack("<I", x))[0] for x in tables["step"]]

    def w16(x):
        x &= 0xFFFF
        return x - 0x10000 if x & 0x8000 else x

    def term(k, n):
        idx = (2 * n + 1) * k
        quarter, m = (idx >> 4) & 3, idx & 15
        b = f32(q * basis[m]) if quarter in (0, 2) else f32(q * basis[16 - m]) if m else 0.0
        return f32(step[k] * (b if quarter in (0, 3) else -b))
    hist = [[[0] * nb, [0] * nb] for _c in range(ch)]
    out = []
    for fr in res:
        blk = []
        for c in range(ch):
            p1, p2 = hist[c]
            cur = [w16(2 * p1[k] - p2[k] + fr[c][k]) for k in range(nb)]
            hist[c] = [cur, p1]
            pcm = []
            for n in range(16):
                a = 0.0
                for k in range(nb):
                    a = f32(a + f32(cur[k] * term(k, n)))
                pcm.append(w16(int(math.floor(abs(a) + 0.5)) * (1 if a >= 0 else -1)))
            blk.append(pcm)
        for n in range(16):
            out += [w16(blk[0][n] + blk[1][n]), w16(blk[0][n] - blk[1][n])] if ch == 2 else [blk[0][n]]
    return out[:total * ch]


def dct_res(frames, ch, nb, seed, big=False):
    rnd = random.Random(seed)
    top = 2000 if big else 40
    return [[[rnd.choice((0, 0, -1, 1, -2, rnd.randint(-top, top))) for _k in range(nb)] for _c in range(ch)]
            for _f in range(frames)]


def gg_sound_bank(parts, ch, rate=48000):
    """A .bigrp: header 0x10, one 0x40-byte entry of type 3, its intro and main parts [(samples, part)]."""
    d = bytearray(struct.pack("<3I", 0x10, 0x40, 1) + bytes(4) + bytes(0x40))
    struct.pack_into("<2I", d, 0x10 + 8, 3, rate)
    d[0x10 + 0x10] = ch
    off = 0x40
    for seg, (count, part) in zip((0x1C, 0x28), parts):
        if part:
            struct.pack_into("<3I", d, 0x10 + seg, count, len(part), off)
            off += len(part)
    return bytes(d) + b"".join(p for _c, p in parts if p)


def synthetic_gg_sound(tmp):
    print("-- synthetic: Gal Guardians' sound codec (DCT)")
    for ch, nb, q, frames, big in ((1, 12, 9, 7, False), (2, 16, 160, 6, True), (1, 1, 20, 3, False),
                                   (2, 10, 16, 5, False)):
        res = dct_res(frames, ch, nb, frames * 31 + nb, big)
        total = frames * 16 - 5
        part = dct_part(res, ch, nb, q, total)
        want = ref_dct(res, ch, nb, q, total, TDCT)
        res2 = dct_res(2, ch, nb, 99)
        intro = dct_part(res2, ch, nb, q, 32)
        bank = gg_sound_bank([(32, intro), (total, part)], ch)
        e = inti.sound_entries(bank)[0]
        check((e["type"], e["channels"], e["samples"]) == (3, ch, 32 + total), "a .bigrp entry: type 3, %d "
              "channel(s), intro and main samples" % ch)
        smp, c2, rate = inti.decode_sound(bank, 0, None, "t.bigrp", TDCT)
        check(list(smp) == ref_dct(res2, ch, nb, q, 32, TDCT) + want and (c2, rate) == (ch, 48000),
              "%d channel(s), %d bands, q %d: decoded equal to the float32 transcription (intro, then main%s)" % (
                  ch, nb, q, "; 16-bit wrap" if big else ""))
        lim = int(40 / 48000 * 48000) + 1
        cut = inti.decode_sound(bank, 0, 40 / 48000, "t.bigrp", TDCT)[0]
        check(list(cut) == (ref_dct(res2, ch, nb, q, 32, TDCT) + want)[:lim * ch], "at most its seconds")
    for ch in (1, 2):   # (coefficients past 16 bits: 16000, then 2 * 16000 + 16000 = 48000 -> -17536; samples too)
        res = [[[16000 if f < 2 and k == 0 else -15000 if f == 2 and k == 1 else 1 for k in range(2)]
                for _c in range(ch)] for f in range(5)]
        part = dct_part(res, ch, 2, 160, 80)
        want = ref_dct(res, ch, 2, 160, 80, TDCT)
        got = list(inti.decode_sound(gg_sound_bank([(0, b""), (80, part)], ch), 0, None, "w", TDCT)[0])
        check(got == want and min(want) < -20000 and max(want) > 20000, "%d channel(s): coefficients and samples "
              "past 16 bits wrap as the codec's do (ref %d..%d)" % (ch, min(want), max(want)))
    res = dct_res(4, 1, 8, 5)
    part = dct_part(res, 1, 8, 9, 64)
    bank = gg_sound_bank([(0, b""), (64, part)], 1)
    refused(lambda: inti.decode_sound(bank, 0), "its tables", "no tables: refused (find the keys again)")
    refused(lambda: inti.decode_sound(bank, 0, None, "t", {"cos": TDCT["cos"], "step": [0] * 16}), "its tables",
            "tables that are not the codec's")
    refused(lambda: inti.decode_sound(gg_sound_bank([(0, b""), (64, part[:-3])], 1), 0, None, "t", TDCT),
            "outside the part", "a cut part")
    two = bytearray(part)
    two[6] = 2
    refused(lambda: inti.decode_sound(gg_sound_bank([(0, b""), (64, bytes(two))], 1), 0, None, "t", TDCT),
            "channels", "a part of other channels than its entry")
    long_ = bytearray(part)
    struct.pack_into("<I", long_, 8, 64 * 50)
    refused(lambda: inti.decode_sound(gg_sound_bank([(0, b""), (64 * 50, bytes(long_))], 1), 0, None, "t", TDCT),
            "shorter than its sound", "bands shorter than the samples it says")
    bad = bytearray(part)
    struct.pack_into("<I", bad, 0xC, 1 << 20)
    refused(lambda: inti.decode_sound(gg_sound_bank([(0, b""), (64, bytes(bad))], 1), 0, None, "t", TDCT),
            "outside the part", "a band outside the part")
    bad = bytearray(part)
    struct.pack_into("<I", bad, 0x110, 0)
    refused(lambda: inti.decode_sound(gg_sound_bank([(0, b""), (64, bytes(bad))], 1), 0, None, "t", TDCT),
            "ends early", "an empty bit stream")
    bad = bytearray(part)
    o = struct.unpack_from("<I", bad, 0xC)[0]
    bad[o + 4] ^= 0xFF
    refused(lambda: inti.decode_sound(gg_sound_bank([(0, b""), (64, bytes(bad))], 1), 0, None, "t", TDCT),
            "damaged", "a damaged band")
    return bank


def gg_files(root, stride=0x2C, plat="Win"):
    """A Gal Guardians-like install: Data/<plat>/<hashes>, DataAddon/1/..., a pack of two slices; -> index bytes."""
    def enc(name, data):
        return encrypt(data, b"%08x/" % inti.gg_name_hash(name, GH0, GHMUL) + GSECRET)

    def zpack(data):
        return struct.pack("<I", len(data)) + zlib.compress(data)
    files = {}   # physical -> bytes
    entries = [("Gg", plat + "/%08x" % gih("Gg"), GH0, 0, 0, 0, 0, 0)]   # (a folder's record: its type hashes "")
    plain = {"Gg/OBJ/Pl/Pl.osb": bank_v2(), "Gg/OBJ/Ic/Ic.osb": bank_v2(32, 16), "Gg/OBJ/Bc/Bc.osb": bc_bank(),
             "Gg/OBJ/Ex/Ex.osb": bank_v2(16, 32)}
    for name, data in plain.items():
        phys = gg_phys(plat, name)
        files[phys] = enc(name, zpack(data)) + b"trailer!"   # (bytes past the record's size are not read)
        entries.append((name, phys, gih("osb"), 0, len(files[phys]) - 8, len(data), 1, 0))
    cut = "Gg/OBJ/Cut/Cut.osb"
    files[gg_phys(plat, cut)] = enc(cut, zpack(bank_v2())[:-20])
    entries.append((cut, gg_phys(plat, cut), gih("osb"), 0, len(files[gg_phys(plat, cut)]), 4096, 1, 0))
    pack = gg_phys("Common", "Gg/SND/pack")
    a, b = enc("Gg/SND/A.bin", b"first sound"), enc("Gg/SND/B.bin", b"second one")
    files[pack] = b"\0" * 16 + a + b
    entries.append(("Gg/SND/A.bin", pack, gih("bin"), 16, len(a), len(a), 0, 0))
    entries.append(("Gg/SND/B.bin", pack, gih("bin"), 16 + len(a), len(b), len(b), 0, 0))
    snd = "Gg/SND/Se.bigrp"
    files[gg_phys("Common", snd)] = enc(snd, gg_sound_bank([(0, b""), (64, dct_part(dct_res(4, 1, 8, 5), 1, 8, 9,
                                                                                         64))], 1))
    entries.append((snd, gg_phys("Common", snd), gih("bigrp"), 0, len(files[gg_phys("Common", snd)]), 0, 0, 0))
    dlc = "Gg/DLC/Dl.osb"
    files["DataAddon/1/" + gg_phys(plat, dlc)] = enc(dlc, zpack(bank_v2()))
    entries.append((dlc, gg_phys(plat, dlc), gih("osb"), 0, len(files["DataAddon/1/" + gg_phys(plat, dlc)]),
                    len(bank_v2()), 1, 2))
    entries.append(("Gg/Gone/Gone.osb", gg_phys(plat, "Gg/Gone/Gone.osb"), gih("osb"), 0, 64, 64, 1, 0))
    for phys, data in files.items():
        p = os.path.join(root, *(phys if phys.startswith("DataAddon/") else "Data/" + phys).split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(data)
    return gg_index(entries, stride)


def bc_bank():
    """A 0x6C-header bank whose texture is compressed (w*h + 0x50 bytes, as Gal Guardians' BC banks)."""
    b = bytearray(bank_v2())
    struct.pack_into("<I", b, 0x6C + 4, 16 * 16 + 0x50)
    return bytes(b)


def tiny_program64(index, secret=GSECRET, bind=False, h0=GH0, dct=None):
    """A minimal 64-bit PE: .text with the name hash's start and multiplier, the cipher's seed and multiplier beside an
    AND with 31, and the word and the index loaded by address side by side; .rdata with them and "..._osb" names;
    with dct, the sound codec's tables and the code that loads them (the basis, the band counts, the steps)."""
    text_rva, rdata_rva = 0x1000, 0x2000
    names = b"".join(n + b"\0" for n in (b"Gg_OBJ_Pl_Pl_osb", b"Gg_OBJ_Ic_Ic_osb", b"Gg_OBJ_Bc_Bc_osb",
                                         b"Gg_OBJ_Ex_Ex_osb", b"Gg_OBJ_Cut_Cut_osb"))
    rdata = secret + b"\0" + names
    rdata = rdata.ljust((len(rdata) + 15) & ~15, b"\0")
    idx_at = len(rdata)
    rdata += index
    rdata = rdata.ljust((len(rdata) + 15) & ~15, b"\0")
    tab_at = len(rdata)
    if dct:
        rdata += struct.pack("<16I", *dct["cos"]) + struct.pack("<16I", *inti.DCT_COUNTS) + struct.pack(
            "<16I", *dct["step"])
    code = bytearray()
    code += b"\xba" + struct.pack("<I", h0) + b"\x0f\xbe\x01\x01\xd0\x69\xd0" + struct.pack("<I", GHMUL)   # name hash
    code += b"\x48\xb9" + struct.pack("<Q", TSEED) + b"\x48\x69\xc8" + struct.pack("<I", TMUL)          # cipher
    code += b"\x83\xe7\x1f\x90"
    code += b"\x41\xb8" + struct.pack("<I", len(secret))
    here = text_rva + len(code) + 7
    code += b"\x48\x8d\x15" + struct.pack("<i", rdata_rva - here)                # lea rdx, [the word]
    here = text_rva + len(code) + 7
    code += b"\x48\x8d\x15" + struct.pack("<i", rdata_rva + idx_at - here)       # lea rdx, [the index]
    if dct:
        for op, at in ((b"\x0f\x59\x05", tab_at), (b"\x48\x8d\x2d", tab_at + 64), (b"\x4c\x8d\x35", tab_at + 128)):
            here = text_rva + len(code) + len(op) + 4   # (mulps xmm0, [basis]; lea rbp, [counts]; lea r14, [steps])
            code += op + struct.pack("<i", rdata_rva + at - here)
    code += b"\xc3"
    secs = [(b".text", text_rva, bytes(code)), (b".rdata", rdata_rva, rdata)] + (
        [(b".bind", 0, b"\0" * 16)] if bind else [])
    raw = 0x400
    table = []
    for name, rva, body in secs:
        size = (len(body) + 0x1FF) & ~0x1FF
        table.append((name, rva or (0x2000 + ((len(rdata) + 0xFFF) & ~0xFFF)), body, raw, size))
        raw += size
    head = bytearray(0x400)
    head[0:2] = b"MZ"
    struct.pack_into("<I", head, 0x3C, 0x40)
    head[0x40:0x44] = b"PE\0\0"
    struct.pack_into("<HH", head, 0x44, 0x8664, len(secs))
    struct.pack_into("<H", head, 0x54, 0xF0)
    struct.pack_into("<H", head, 0x58, 0x20B)
    for k, (name, rva, body, at, size) in enumerate(table):
        struct.pack_into("<8s4I", head, 0x58 + 0xF0 + 40 * k, name, len(body), rva, size, at)
    return bytes(head) + b"".join(body.ljust(size, b"\0") for _n, _r, body, _a, size in table)


def synthetic_gg(tmp):
    print("-- synthetic: Gal Guardians (64-bit program, file index)")
    for stride, plat in ((0x2C, "Win"), (0x38, "WinDX11")):
        root = os.path.join(tmp, "gg%x" % stride)
        index = gg_files(root, stride, plat)
        exe = os.path.join(root, "game.exe")
        with open(exe, "wb") as f:
            f.write(tiny_program64(index, bind=True))
        prog = os.path.join(tmp, "gg%x.unpacked.exe" % stride)
        with open(prog, "wb") as f:
            f.write(tiny_program64(index))
        check(inti.wrapped(exe) and not inti.wrapped(prog), "%d-byte records: a wrapped 64-bit program is told by its "
              ".bind section" % stride)
        inti.KEYS_DIR = os.path.join(tmp, "keys")
        refused(lambda: dumps.open_dump(exe, "inti-game"), "Steamless", "no keys yet: the program asks for them")
        refused(lambda: inti.find_keys(exe, os.path.join(root, "Data")), "Steamless", "the finder refuses it wrapped")
        found = inti.find_keys(prog, os.path.join(root, "Data"))
        g = found.get("gg", {})
        check((found["seed"], found["mul"], g.get("hash0"), g.get("hmul"), g.get("secret")) ==
              (TSEED, TMUL, GH0, GHMUL, GSECRET.decode()) and found["sound_checked"] is True and
              found["proof"].startswith(plat + "/"), "%d-byte records: the finder: index, name hash, cipher and the "
              "word, proven on the game's packed files (%s)" % (stride, found["proof"]))
        check(json.loads(json.dumps(found)) == found, "the keys found are JSON")
        check(g.get("dct", 0) is None and inti.keys_complete(found), "no sound codec tables in that program: "
              "looked for (dct None), the keys complete")
        inti.save_keys(inti.program_sha256(exe), found)
        check(inti.cached_keys(inti.program_sha256(exe)) == found, "kept and read back")
        gm = dumps.open_dump(exe, "inti-game")
        check(gm.gg and gm.data.endswith("Data"), "the folder: Gal Guardians' layout, its index read from the WRAPPED "
              "program at the place found in the unpacked copy")
        check(gm.read_file("Gg/OBJ/Pl/Pl.osb") == bank_v2() and gm.read_file("Gg/OBJ/Ic/Ic.osb") == bank_v2(32, 16),
              "a bank by the game's name: decrypted and unpacked (a trailer past the record not read)")
        check(gm.read_file("Gg/SND/B.bin") == b"second one", "a slice of a pack, plain after decrypting")
        check(gm.read_file("Gg/DLC/Dl.osb") == bank_v2(), "a DLC file in DataAddon/<n>")
        check(gm.read_file("game.exe")[:2] == b"MZ", "the program by its file name")
        check(inti.Sprites(gm.read_file("Gg/OBJ/Pl/Pl.osb")).frame(0)[:4] == (-2, -6, 4, 6), "its bank drawn")
        refused(lambda: inti.Sprites(gm.read_file("Gg/OBJ/Bc/Bc.osb")), "compressed", "a compressed texture refused")
        refused(lambda: gm.read_file("Gg/OBJ/Cut/Cut.osb"), "", "a cut file")
        refused(lambda: gm.read_file("Gg/OBJ/No/No.osb"), "not in the game's files", "a name the index has not")
        refused(lambda: gm.read_file("Gg/Gone/Gone.osb"), "not in the game's files", "a record with no file")
        refused(lambda: gm.read_file("../Gg/OBJ/Pl/Pl.osb"), "not a name", "a path out of the folder")
        se = gm.read_file("Gg/SND/Se.bigrp")
        h = "%08x.bigrp" % inti.gg_name_hash("Gg/SND/Se.bigrp", GH0, GHMUL)
        check(inti.sound_entries(se)[0]["type"] == 3 and gm.read_file(h) == se, "a .bigrp by the game's name and "
              "by its record's hash (%s)" % h)
        refused(lambda: gm.read_file("%08x.bigrp" % inti.gg_name_hash("Gg/OBJ/Pl/Pl.osb", GH0, GHMUL)),
                "not a sound", "a hash name of a record that is not a .bigrp")
        refused(lambda: gm.read_file("0badf00d.bigrp"), "not in the game's files", "a hash the index has not")
        refused(lambda: inti.decode_sound(se, 0, None, "Se", inti.sound_tables(gm.program_shas())), "its tables",
                "keys found without the codec's tables: its sounds refused")
    prog = os.path.join(tmp, "ggdct.unpacked.exe")
    with open(prog, "wb") as f:
        f.write(tiny_program64(index, dct=TDCT))
    with open(exe, "wb") as f:
        f.write(tiny_program64(index, bind=True, dct=TDCT))
    found = inti.find_keys(prog, os.path.join(root, "Data"))
    check(found["gg"].get("dct") == TDCT and inti.keys_complete(found), "the finder: the sound codec's basis (by "
          "value) and steps (loaded beside the band counts, near the basis)")
    inti.save_keys(inti.program_sha256(exe), found)
    gm = dumps.open_dump(exe, "inti-game")
    want = ref_dct(dct_res(4, 1, 8, 5), 1, 8, 9, 64, TDCT)
    check(list(inti.decode_sound(gm.read_file("Gg/SND/Se.bigrp"), 0, None, "Se",
                                 inti.sound_tables(gm.program_shas()))[0]) == want,
          "a .bigrp decoded with the tables kept with the program's keys")
    old = {k: v for k, v in found.items()}
    old["gg"] = {k: v for k, v in found["gg"].items() if k != "dct"}
    check(not inti.keys_complete(old) and inti.keys_complete(found), "keys kept before the codec's tables were "
          "looked for: not complete (the Mod Loader offers to find them again)")
    junkd = dict(found, gg=dict(found["gg"], dct={"cos": [1] * 16, "step": TDCT["step"]}))
    inti.save_keys("0" * 64, junkd)
    check(inti.cached_keys("0" * 64) is None and inti.sound_tables(["0" * 64, "x"]) is None,
          "kept tables that are not the codec's: the keys refused")
    for code in ("GGDP-STEAM", "GGSD-STEAM"):
        bank = {"rom": code, "sounds": {"s": {"format": "inti-sound", "file": "Gg/SND/Se.bigrp"},
                                        "h": {"format": "inti-sound", "file": h, "entry": 0}},
                "banks": [{"name": "SE_GGTEST", "to": "package:data/sound/",
                           "cues": [{"name": "SE_GGTEST_0", "sound": "s"}, {"name": "SE_GGTEST_1", "sound": "h"}]}]}
        ps = romsound.parse(bank)
        spec = romsound.rom_spec(ps)
        check(spec["capability"] == "inti-convert" and spec["kind"] == "inti-game" and
              set(spec["inputs"]) == {"Gg/SND/Se.bigrp", h}, "%s: rom-sound rom_spec: the .bigrp files, inti-convert"
              % code)
        check(romsound.run(ps, resrecipes.DiscFiles(gm))["SE_GGTEST.xwb"][:4] == b"DNBW", "%s: rom-sound: a bank "
              "from the game's sounds (the tables from the program's kept keys)" % code)

        class Bare:
            def read_file(self, p):
                return gm.read_file(p)
        refused(lambda: romsound.run(romsound.parse(bank), Bare()), "its tables", "%s: rom-sound with no program to "
                "find the tables by: refused" % code)
        for bad, part, what in (({"file": "Gg/SND/Se.snd"}, ".bigrp", "a file that is not a .bigrp"),
                                ({"entry": 1}, "entry is 0", "an entry past the one sound"),
                                ({"file": "../Se.bigrp"}, ".bigrp", "a path out of the folder")):
            b = json.loads(json.dumps(bank))
            b["sounds"]["s"].update(bad)
            refused(lambda b=b: romsound.parse(b), part, "%s: %s" % (code, what))
    bad = dict(found, gg=dict(found["gg"], index=found["gg"]["index"] + 4))
    refused(lambda: inti.Game(exe, bad), "find the keys again", "an index not where the keys say")
    other = os.path.join(tmp, "other64.exe")
    with open(other, "wb") as f:
        f.write(tiny_program64(index, secret=b"wrong.word"))
    refused(lambda: inti.find_keys(other, os.path.join(root, "Data")), "not found", "a word that opens no file")
    with open(other, "wb") as f:
        f.write(tiny_program64(index, h0=0x0BADF00D))
    refused(lambda: inti.find_keys(other, os.path.join(root, "Data")), "name hash", "no name hash in the code")
    with open(other, "wb") as f:
        f.write(tiny_program64(index[:0x40]))
    refused(lambda: inti.find_keys(other, os.path.join(root, "Data")), "index", "a program with no whole index")
    cut = bytearray(index)
    struct.pack_into("<I", cut, 0x10, 1 << 30)
    refused(lambda: inti.parse_index(bytes(cut)), "outside", "an index block past its end")
    refused(lambda: inti.parse_index(index[:20]), "no block table", "a cut index")
    junk = os.path.join(tmp, "junk64.exe")
    with open(junk, "wb") as f:
        f.write(tiny_program64(index)[:0x500])
    refused(lambda: inti.find_keys(junk, os.path.join(root, "Data")), "", "a cut program")
    for code in ("GGDP-STEAM", "GGSD-STEAM"):
        p = romart.parse(_sprite(code, {"format": "inti-osb", "file": "Gg/OBJ/Pl/Pl.osb"}, [0]))
        ic = item_icons.parse({"rom": code, "sheet": "sub", "icons": [{"cell": 92, "file": "Gg/OBJ/Pl/Pl.osb",
                                                                        "frame": 0}]})
        check(romart.rom_spec(p)["capability"] == item_icons.rom_spec(ic)["capability"] == "inti-convert" and
              romart.rom_spec(p)["kind"] == "inti-game", "%s: rom-sprite and rom-icon, inti-convert" % code)


GG_GAMES = (("GGDP-STEAM", "GGDP", os.path.join(os.environ.get("GGDP_DIR", STEAM + "/Grim Guardians Demon Purge"),
                                                "game.exe"), "CgAssets/OBJ/Pl/Pl1_0%d/Pl1_0%d.osb",
             "CgAssets/OBJ/Eff/ItemCmm/ItemCmm.osb"),
            ("GGSD-STEAM", "GGSD", os.path.join(os.environ.get("GGSD_DIR",
                                                               STEAM + "/Gal Guardians Servants of the Dark"), "game.exe"), "CGAssets/OBJ/PL/Pl1_0%d/Pl1_0%d.osb",
             "CGAssets/OBJ/Eff/ItemCmm/ItemCmm.osb"))


def golden_gg(tmp):
    print("-- the player's own Gal Guardians installs")
    read = None
    try:
        from hodlib import test_romart
        read = test_romart.game_reader()
    except Exception:   # (the template game is only for the rom-sprite run)
        pass
    for code, short, path, player, icon_bank in GG_GAMES:
        if not os.path.isfile(path):
            print("skip: %s is not here" % path)
            continue
        unpacked = os.environ.get(short + "_UNPACKED", "")
        sha_ = inti.program_sha256(path)
        if unpacked and os.path.isfile(unpacked):
            import time
            t = time.monotonic()
            keys = inti.find_keys(unpacked, os.path.join(os.path.dirname(path), "Data"))
            check(keys.get("gg") and keys["sound_checked"], "%s: the keys and the file index found in the Steamless "
                  "copy in %.1f s (proven on %s)" % (code, time.monotonic() - t, keys["proof"]))
        else:
            inti.KEYS_DIR = None
            keys = inti.cached_keys(sha_)
        if keys is None:
            print("skip: no Steamless-unpacked copy of %s (%s_UNPACKED) and no kept keys" % (path, short))
            continue
        inti.KEYS_DIR = os.path.join(tmp, "golden_keys")
        inti.save_keys(sha_, keys)
        g = dumps.open_dump(path, "inti-game")
        check(romart.ROMS[code]["name"].split(" (")[0] in g.label and g.gg and inti.wrapped(path),
              "%s: the WRAPPED install opened with the keys, its index re-read from it (%s)" % (code, g.label))
        for n in (1, 2):
            bank = player % (n, n)
            sp = inti.Sprites(g.read_file(bank), bank)
            for k in range(sp.count):
                sp.frame(k)
            check(sp.count > 300 and any(sp.frame(k)[2] for k in range(10)), "%s: %s, every one of its %d frames "
                  "drawn" % (code, bank, sp.count))
        if code == "GGSD-STEAM":
            refused(lambda: inti.Sprites(g.read_file("CGAssets/UI/ItemBox/ItemBox.osb")), "compressed",
                    "GGSD: UI/ItemBox's compressed texture refused")
        golden_gg_sound(g, code, sha_, tmp, path)
        bank = player % (1, 1)
        files_sha = {bank: sha(g.read_file(bank)), icon_bank: sha(g.read_file(icon_bank))}
        block = {"sources": [{"id": "g", "kind": "inti-game", "label": "Gal Guardians", "accept": [
            {"id": "steam", "label": "Steam", "game_code": code, "files": {"game.exe": sha_}}]}],
            "files": [{"name": "raw/g/" + p.rsplit("/", 1)[-1], "from": "g", "get": {"path": p}, "sha256": h}
                      for p, h in files_sha.items()]}
        res = resources.Resources(os.path.join(tmp, code), "inti-" + code.lower(), block)
        check(res.extract("g", path)["ready"], "%s: told by its sha256, the banks taken" % code)
        files = resrecipes.ResourceFiles(res.reader(), "g")
        isp = inti.Sprites(files.read_file(icon_bank))
        k = next(k for k in range(isp.count) if 0 < isp.frame(k)[2] <= 16 and 0 < isp.frame(k)[3] <= 16)
        ic = item_icons.parse({"rom": code, "sheet": "sub", "icons": [{"cell": 92, "file": icon_bank, "frame": k}]})
        rows = item_icons.inti_icon(files.read_file, ic["icons"][0])
        x, y, w, h, px = isp.frame(k)
        check(all(rows[(16 - h) // 2 + r][(16 - w) // 2 + c] == px[r * w + c] for r in range(h) for c in range(w)),
              "%s: an icon from %s frame %d, centred" % (code, icon_bank, k))
        if read is None:
            print("skip: the dev Wrexxial game is not here: the rom-sprite run needs its template")
            continue
        frames = [1, 2, 3, 4, 20, 40]
        out = romart.run(romart.parse(_sprite(code, {"format": "inti-osb", "file": bank}, frames)), files, read)
        check(_frames_match(files.read_file(bank), frames, out), "%s: %s frames %s as a rom-sprite sprite, read back "
              "as the bank draws them" % (code, bank, frames))
        check(list(item_icons.run(ic, files, read)) == ["icon00_sub.dds"], "%s: rom-icon writes the sub sheet" % code)


# (sha256 of the whole sound decoded, little-endian int16 interleaved: equal to the game's own DCT decoder run on the
# same files, IceSoundCodecDecoderDCT under emulation, 2026-12-05; 402 sounds of both games compared that way)
GG_SOUNDS = {"GGDP-STEAM": [("SoundAssets/GGAC_VOICE_JP/stream/GGAC_VJ_DM_1ST_OP_000.bigrp",
                             "fd14f83ef64186b24f5dff5e319439985b9476d6a00dc1814f055a2602acaa6e")],
             "GGSD-STEAM": [("SoundAssets/GGAC2/stream/GGAC2_AMB_ADD_COMMON_BONFIRE_LP.bigrp",
                             "7fb259938f3fb85982d969105dc7994a38491230411acd06da1edddcd93b3058"),
                            ("28ef518e.bigrp", "1ad298fe842bf3769d32c8055f6227ca7fa7454896c258f68e64021021ffc742")]}


def golden_gg_sound(g, code, sha_, tmp, path):
    tables = inti.sound_tables(g.program_shas())
    if tables is None:
        print("skip: %s: the keys kept have no sound codec tables (find them again)" % code)
        return
    for name, want in GG_SOUNDS[code]:
        smp, ch, rate = inti.decode_sound(g.read_file(name), 0, None, name, tables)
        check(sha(smp.tobytes()) == want, "%s: %s (%d channel(s), %d samples) decoded equal to the game's own "
              "decoder" % (code, name, ch, len(smp) // ch))
    bigrp = inti.ih("bigrp", g.keys["gg"]["hash0"], g.keys["gg"]["hmul"])
    recs = sorted(h for h, r in g.index.items() if r["type"] == bigrp and r["size"])
    n = 0
    for h in recs[::max(1, len(recs) // 60)]:
        smp, ch, rate = inti.decode_sound(g.read_file("%08x.bigrp" % h), 0, 1.0, "%08x" % h, tables)
        n += len(smp) >= ch and rate in (44100, 48000, 96000)
    check(len(recs) > 5000 and n >= 60, "%s: %d of the game's %d sounds (.bigrp) decoded by their record's hash (1 s "
          "each)" % (code, n, len(recs)))
    name = GG_SOUNDS[code][0][0]
    block = {"sources": [{"id": "g", "kind": "inti-game", "label": "Gal Guardians", "accept": [
        {"id": "steam", "label": "Steam", "game_code": code, "files": {"game.exe": sha_}}]}],
        "files": [{"name": "raw/g/s.bigrp", "from": "g", "get": {"path": name}, "sha256": sha(g.read_file(name))}]}
    res = resources.Resources(os.path.join(tmp, code + "-snd"), "intis-" + code.lower(), block)
    check(res.extract("g", path)["ready"], "%s: a sound taken" % code)
    files = resrecipes.ResourceFiles(res.reader(), "g")
    ps = romsound.parse({"rom": code, "sounds": {"s": {"format": "inti-sound", "file": name}},
                         "banks": [{"name": "SE_GGG", "to": "package:data/sound/", "cues": [{"name": "SE_GGG_0",
                                                                                              "sound": "s"}]}]})
    check(romsound.run(ps, files)["SE_GGG.xwb"][:4] == b"DNBW", "%s: rom-sound from the file taken (the tables from "
          "the keys kept for the program the source accepts)" % code)


def main():
    tmp = tempfile.mkdtemp(prefix="test-inti-")
    try:
        g1, g2 = synthetic(tmp)
        synthetic_sound(tmp, os.path.join(g1.folder, g1.exe), os.path.join(g2.folder, g2.exe))
        files = synthetic_resources(tmp)
        synthetic_params(files)
        synthetic_gg_sound(tmp)
        synthetic_gg(tmp)
        golden(tmp)
        golden_gg(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("\n%d failed" % len(FAILS) if FAILS else "\nall passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
