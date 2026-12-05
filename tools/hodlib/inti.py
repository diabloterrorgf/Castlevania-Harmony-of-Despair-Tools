"""Inti Creates games on the PC: the player's own install of Bloodstained: Curse of the Moon or Curse of the Moon 2,
Grim Guardians: Demon Purge or Gal Guardians: Servants of the Dark (Steam), read as a ROM-art source
(docs/research/ROM_ART_RECIPES.md 17).

Only reads: nothing in the game's folder is changed or run, and every size and offset read from a file is checked
before it is used (the files are untrusted input).

The folder: the player picks the game's program and its install is the dump (dumps.open_dump kind "inti-game"):
Curse of the Moon keeps exe/COTM.exe and its files in Data/ beside exe/; Curse of the Moon 2 keeps game.exe and its
files in DataHash/ beside it. Every data file is named by the MD5 (lower-case hex) of the name the game asks for, so a
path here is that name: "PlZangetsu.osb" (Curse of the Moon), "Win/PlDominique.osb" (Curse of the Moon 2 asks for its
sprites under Win/), "Patch/Title00.osb" (a file an update replaced). The program itself is read by its file name.

A data file is XORed with a stream from a 64-bit state: the state starts at the game's seed and takes each byte of a
key string (signed) as s = (s + byte) * multiplier; then byte i of the file is c XOR (s >> (i mod 32)) & 0xFF and the
state takes the encrypted byte c the same way. The key depends on what the file is; a sprite bank (.osb) holds a u32
size and then a zlib stream of that many bytes after decrypting. None of the game's values are in the tools: the seed,
the multiplier and the key strings are found in the player's own program (find_keys), which Steam ships wrapped in
SteamStub, so the player unpacks a copy of it with Steamless first (hodlib/steamless.py, an optional download the
player agrees to; the copy is made in the tools' folder and deleted afterwards). The keys found are kept in the tools'
folder (projects/game_keys/inti-<the program's sha256>.json) and never leave the player's machine.

Gal Guardians (both games, 64-bit programs; ROM_ART_RECIPES.md 17.6): game.exe with Data/ (platform folders of
folders named by 8 hex digits) and DataAddon/<n>/ beside it. A path is the game's logical name
("CgAssets/OBJ/Pl/Pl1_01/Pl1_01.osb"). The file index is compiled into the program's data (a block table of a hash
table, the records and a pool of physical paths); a record's hash is the name hash of the logical name with '/' and '.'
turned into '_', and it gives the data file, offset, size and whether it is packed. Each file has its own key:
"%08x/" % its hash + the game's word. find_keys on a 64-bit program finds the index, the name hash, the cipher and the
word (_find_keys_x64); the keys kept hold the index's place, size and sha256, and Game re-reads it from the wrapped
install program (SteamStub encrypts only the code).

Gal Guardians' sounds (.bigrp: effects, voices and music alike): a bank of the layout below with one entry of type 3,
read by its logical name ("SoundAssets/GGAC_VOICE_EN/stream/GGAC_VE_DM_NPC18_013.bigrp") or, as most of Servants'
names are built at run time, by its index record's hash ("0a1b2c3d.bigrp"). A type-3 part (the engine's "DCT" codec,
ROM_ART_RECIPES.md 17.6a): u32 header size (0x114), u8 at 4 the scale q, u8 at 5 the bands B (1-16), u8 at 6 the
channels, u32 samples at 8, then u32 offsets (from the part) and u32 sizes of 32 band streams (channel * 16 + band)
at 0xC and 0x8C, and the offset and size of one bit stream at 0x10C. A band stream is a u32 size and a zlib stream of
4-bit widths, one a frame (low nibble first); a frame is 16 samples. Per frame, channel and band: w = the band's
width; w = 0 reads one bit, r = -bit; else w bits v (least significant first) and r = v - 2^w when v < 2^(w-1),
else v; the band's coefficient is 2 * its last + r - the one before (16-bit). The frame's samples are the
coefficients through a 16-point inverse DCT in float32, each term coefficient * T[k][n] added in band order and the
sum rounded half away from zero (16-bit): T[k][n] = step[k] * (q * basis[m]) with the sign and m of
(2n + 1) * k folded into a quarter wave (quarter 0: basis[m], 1: -basis[16 - m], 2: -basis[m], 3: basis[16 - m];
m = the product mod 16). Two channels are mid and side: left = a + b, right = a - b (16-bit). The 16-value basis and
the 16 per-band steps are the codec's own tables, found in the player's program with the keys (_find_dct) and kept
with them; checked sample for sample against the game's own decoder.

A sprite bank (.osb, every game): a header, the texture (32-bit BGRA, alpha 0 or 255) and the frame table:
  Curse of the Moon (header 0x38 bytes): u32 0x38, u32 texture size, u32 0, u32 width, u32 height, u32 texture
  offset, u32 frame table size, u32 frame table offset, u32 animations, u32 frames, ... (a second texture of the same
  size follows the first: the frames' one-colour silhouette, not read).
  Curse of the Moon 2 (header 0x6C bytes): u32 0x6C at 0, u32 frame table size at 0x18, u32 offset at 0x1C, u32
  texture record offset at 0x4C; the record: u32 offset, u32 size, u32 hash, u32 width, u32 height.
  The frame table: u32 count, then 24 bytes a frame: u32 24, u32 0, u32 vertex offset and u32 index offset (both from
  the start of this frame's 24 bytes), u32 vertices, u32 indices. A vertex is five floats: x, y (pixels from the
  frame's origin, y up), z, u, v (0-1 over the texture); every four vertices are one rectangle of the texture drawn
  unscaled (indices 0 1 2 0 2 3 each). Frame n is drawn by laying its rectangles down in order.

A sound bank (both games' sound engine): its logical name is not known, so a path here is its data file's name and
".snd" ("8a7537d72f7d7bb4daf959ee3ea154c4.snd"). Curse of the Moon 2's banks are plain; Curse of the Moon's are
encrypted with a key of their own (found with the others). A bank: u32 header size (0x0C or 0x10), u32 entry size
(0x34 or 0x40), u32 entries, then the entries. An entry: u32 type at 8 (0 a waveform; 1 and 2 are music: an instrument
table and a MIDI file, not read), u32 rate at 0xC, u8 channels at 0x10, u32 flags at 0x14 (bit 0: loops), u32 samples
a block at 0x18, then two segments (an intro, then the main part), each u32 samples, u32 packed size, u32 offset from
the entry's start (at 0x1C and 0x28); a segment is a u32 size and a zlib stream. The stream ("Range" codec): blocks of
the block's samples, each starting on a byte with a 3-byte header a channel, v: bits = (v & 7) + 1,
lo = int16((v >> 3) << 5), hi = int16((v >> 14) << 6); then each sample's codes, channel by channel, `bits` bits each,
least significant bit first: sample = lo + (hi - lo) * code / (2^bits - 1), the division truncated.
"""
import hashlib
import itertools
import json
import math
import os
import re
import struct
import time
import zlib

from array import array

from .dumps import DumpError

MAX_FILE = 64 << 20            # (a file read out of the data folder, packed or not: as dumps.MAX_FILE)
MAX_TEXTURE = 2048             # (a texture's side)
MAX_FRAMES = 4096
MAX_VERTICES = 1024            # (one frame's)
MAX_SIDE = 1024                # (a frame's drawing, pixels from its origin)
FIND_SECONDS = 60
SOUND_SECONDS = 20             # (the sound banks' key: its own time, after the others were found)
MAX_SOUNDS = 4096              # (a bank's entries)
MAX_SAMPLES = 48000 * 120      # (one sound's, a channel)
MAX_PIXELS = 1 << 21           # (one frame's drawing plus its rectangles' pixels)
PATH_RE = re.compile(r"[A-Za-z0-9_.\-]{1,64}(/[A-Za-z0-9_.\-]{1,64}){0,7}\Z")
HASH_RE = re.compile(r"[0-9a-f]{32}\Z")
HASH64_RE = re.compile(r"[0-9a-f]{64}\Z")
KEY_RE = re.compile(r"[A-Za-z0-9_]{4,32}\Z")
MASK = (1 << 64) - 1
KINDS = {".osb": ("obj", True), ".snd": ("snd", False)}   # (extension -> (its key's kind in the keys found, a u32 size and zlib after decrypting))
KEYS_DIR = None   # (where found keys are kept: projects/game_keys under the tools' folder; tests point it elsewhere)
# (the Steam releases' programs, sha256 -> the game: only for the folder's label; the resources block tells them apart)
GAMES = {"6f73a7fbaaa0838441b2b54dccdbcffbbd74989d367facfd71ebb5c757684997": "Bloodstained: Curse of the Moon (Steam)",
         "e276ac35a3e092204db1d56f743ec9898f6546ba8a87f126a8b0c43836b76881": "Bloodstained: Curse of the Moon 2 (Steam)",
         "6ec943c90763a4b53da0fd5c353de6cb2f2c10a21a9a67c966226b055251d078": "Grim Guardians: Demon Purge (Steam)",
         "49194bdb4990408bdbf8ae0eee70521c6f52b8a80a1aa7b426418f6869df422e":
             "Gal Guardians: Servants of the Dark (Steam)"}
DATA_FOLDERS = (("DataHash",), ("Data",), ("..", "Data"), ("..", "DataHash"))   # (from the program's folder)


class IntiError(DumpError):
    """A file or layout this reader refuses (a DumpError, so the Mod Loader shows it as a dump's problem)."""


class NeedsKeys(IntiError):
    """The game's keys have not been found yet for this program (the Mod Loader offers Steamless, then find_keys)."""


def _need(cond, what):
    if not cond:
        raise IntiError(what)


def hashed_name(path):
    """The data file's name for the game's name of a file: its MD5 in lower-case hex."""
    return hashlib.md5(path.encode("ascii")).hexdigest()


def _start(seed, mul, key):
    s = seed
    for c in key:
        s = (s + (c - 256 if c >= 128 else c)) * mul & MASK
    return s


def decrypt(data, seed, mul, key):
    """The game's stream cipher undone (the state takes each encrypted byte); seed, mul, key: the keys found."""
    s = _start(seed, mul, key)
    out = bytearray(data)
    for i, c in enumerate(data):
        out[i] = c ^ (s >> (i & 31)) & 0xFF
        s = (s + c) * mul & MASK
    return bytes(out)


# ------------------------------------------------------------------------------------------------ the keys
def program_sha256(exe):
    h = hashlib.sha256()
    with open(exe, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _keys_dir():
    if KEYS_DIR:
        return KEYS_DIR
    from . import library
    return os.path.join(library.ROOT, "projects", "game_keys")


def keys_file(exe_sha):
    _need(HASH64_RE.match(exe_sha or ""), "not a program's sha256")
    return os.path.join(_keys_dir(), "inti-%s.json" % exe_sha)


def cached_keys(exe_sha):
    """The keys found earlier for the program with that sha256, or None."""
    try:
        with open(keys_file(exe_sha), encoding="utf-8") as f:
            k = json.load(f)
    except (OSError, ValueError, RecursionError):
        return None
    ok = (isinstance(k, dict) and isinstance(k.get("seed"), int) and 0 <= k["seed"] <= MASK and
          isinstance(k.get("mul"), int) and 1 < k["mul"] < 1 << 32 and isinstance(k.get("keys"), dict) and
          all(isinstance(v, str) and KEY_RE.match(v) for v in k["keys"].values()) and
          ("gg" not in k or _gg_keys_ok(k["gg"]) and (k["gg"].get("dct") is None or _dct_ok(k["gg"]["dct"]))))
    return k if ok else None


def sound_tables(shas):
    """Gal Guardians' sound codec tables kept with the keys of one of these programs (their sha256s), or None."""
    for s in shas or ():
        k = cached_keys(s) if isinstance(s, str) and HASH64_RE.match(s) else None
        d = k["gg"].get("dct") if k and isinstance(k.get("gg"), dict) else None
        if d:
            return d
    return None


def save_keys(exe_sha, keys):
    p = keys_file(exe_sha)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p + ".tmp", "w", encoding="utf-8") as f:
        json.dump(keys, f)
    os.replace(p + ".tmp", p)


def wrapped(exe):
    """Whether the program is still wrapped in SteamStub (its .bind section is there)."""
    return any(name == b".bind" for name, _rva, _vs, _raw, _rs in _sections(_read_head(exe)))


def _read_head(exe):
    with open(exe, "rb") as f:
        return f.read(0x1000)


def _sections(head):
    """(name, rva, virtual size, raw offset, raw size) of a PE's sections, from its first 4 KB; [] when not a PE."""
    if len(head) < 0x40 or head[:2] != b"MZ":
        return []
    pe = struct.unpack_from("<I", head, 0x3C)[0]
    if pe + 24 > len(head) or head[pe:pe + 4] != b"PE\0\0":
        return []
    n, opt = struct.unpack_from("<H", head, pe + 6)[0], struct.unpack_from("<H", head, pe + 20)[0]
    if opt < 60:   # (too short to hold the image base and size)
        return []
    out = []
    for k in range(min(n, 96)):
        at = pe + 24 + opt + 40 * k
        if at + 40 > len(head):
            break
        vs, rva, rs, raw = struct.unpack_from("<4I", head, at + 8)
        out.append((head[at:at + 8].rstrip(b"\0"), rva, vs, raw, rs))
    return out


def _sample_bank(data_folder, program):
    """(name, first 64 bytes) of a sprite bank the program names that is in the data folder."""
    for m in re.finditer(rb"[A-Za-z0-9_]{2,40}\.osb\0", program):
        name = m.group()[:-1].decode()
        for p in (name, "Win/" + name):
            f = os.path.join(data_folder, hashed_name(p))
            if os.path.isfile(f) and os.path.getsize(f) > 64:
                with open(f, "rb") as fh:
                    return p, fh.read(64)
    raise IntiError("none of the sprite banks the program names is in its data folder")


def find_keys(unpacked, data_folder):
    try:
        return _find_keys(unpacked, data_folder)
    except (struct.error, IndexError, ValueError, MemoryError) as e:
        if isinstance(e, IntiError):
            raise
        raise IntiError("that program could not be read as the game's (%s)" % e) from None


def _find_keys(unpacked, data_folder):
    """The cipher's seed, multiplier and the sprite banks' key, found in the player's unpacked 32-bit program (the
    routine that ANDs the byte index with 31 loads the seed's two halves and pushes the multiplier; the key is one of
    the short words the code loads by address) and proven by decrypting one of the game's own sprite banks to a packed
    one. -> {"seed", "mul", "keys": {"obj": key}}"""
    _need(os.path.getsize(unpacked) <= MAX_FILE, "the program is larger than %d MB" % (MAX_FILE >> 20))
    with open(unpacked, "rb") as f:
        prog = f.read()
    secs = _sections(prog[:0x1000])
    _need(secs, "that is not a Windows program the finder can read")
    _need(not any(s[0] == b".bind" for s in secs), "that program is still wrapped (SteamStub): unpack a copy "
          "with Steamless first")
    magic = struct.unpack_from("<H", prog, struct.unpack_from("<I", prog, 0x3C)[0] + 24)[0]
    if magic == 0x20B:   # (a 64-bit program: Gal Guardians' file index and keys)
        return _find_keys_x64(prog, secs, data_folder)
    _need(magic == 0x10B, "not a program this finder reads (Curse of the Moon's are 32-bit, Gal Guardians' 64-bit)")
    peo = struct.unpack_from("<I", prog, 0x3C)[0]
    base, image = struct.unpack_from("<I", prog, peo + 52)[0], struct.unpack_from("<I", prog, peo + 80)[0]
    _name, trva, _tvs, traw, trs = secs[0]
    code = prog[traw:traw + trs]

    def word_at(va):
        for _n, rva, vs, raw, rs in secs:
            if rva <= va - base < rva + max(vs, rs):
                off = raw + va - base - rva
                m = re.match(rb"[A-Za-z0-9_]{4,32}\0", prog[off:off + 33]) if raw <= off < raw + rs else None
                return m.group()[:-1] if m else None
        return None

    sample_name, sample = _sample_bank(data_folder, prog)
    words = set()
    for m in re.finditer(rb"[\x68\xb8-\xbf]", code):
        i = m.start()
        if i + 5 <= len(code):
            va = struct.unpack_from("<I", code, i + 1)[0]
            if base <= va < base + image:
                w = word_at(va)
                if w:
                    words.add(w)
    tried = set()
    until = time.monotonic() + FIND_SECONDS   # (another program's code: given up on, never searched for hours)
    for m in re.finditer(rb"\x83\xe1\x1f", code):   # (and ecx, 31)
        win = code[max(0, m.start() - 0x60):m.start() + 0x40]
        halves = [struct.unpack_from("<I", win, k + 1)[0] for k in range(len(win) - 5) if 0xB8 <= win[k] <= 0xBF]
        muls = {struct.unpack_from("<I", win, k + 1)[0] for k in range(len(win) - 5) if win[k] == 0x68}
        for hi in halves:
            for lo in halves:
                for mul in sorted(x for x in muls if 1 < x < 0x10000):
                    if hi == lo:
                        continue
                    seed = hi << 32 | lo
                    if (seed, mul) in tried:
                        continue
                    tried.add((seed, mul))
                    if time.monotonic() > until:
                        raise IntiError("the game's keys were not found in that program in %d seconds (another "
                                        "game's program?)" % FIND_SECONDS)
                    for w in sorted(words):
                        if decrypt(sample[:6], seed, mul, w)[4] != 0x78:   # (most tries end on the zlib header)
                            continue
                        p = decrypt(sample, seed, mul, w)
                        if p[4] == 0x78 and (p[4] << 8 | p[5]) % 31 == 0 and struct.unpack_from("<I", p)[0] <= MAX_FILE:
                            try:
                                zlib.decompressobj().decompress(p[4:])
                            except zlib.error:
                                continue
                            keys = {"obj": w.decode()}
                            snd, _done = _sound_key(data_folder, seed, mul, words,
                                                    time.monotonic() + SOUND_SECONDS)
                            if snd:
                                keys["snd"] = snd
                            return {"seed": seed, "mul": mul, "keys": keys, "proof": sample_name,
                                    "sound_checked": True}   # (looked for once: never asked again, found or not)
    raise IntiError("the game's keys were not found in that program (another release or another game?)")


def _bank_head(d):
    if len(d) < 12:
        return False
    hs, es, n = struct.unpack_from("<3I", d)
    return (hs, es) in ((0x0C, 0x34), (0x10, 0x40)) and 0 < n <= MAX_SOUNDS


def _sound_key(data_folder, seed, mul, words, until):
    """(the sound banks' key or None, whether the search ended): None when the banks are plain (Curse of the Moon 2)
    or no word opens one (Curse of the Moon's): each word tried on the first bytes of the data files."""
    heads = []
    for n in sorted(os.listdir(data_folder))[:4096]:
        p = os.path.join(data_folder, n)
        if HASH_RE.match(n) and os.path.isfile(p) and os.path.getsize(p) >= 64:
            with open(p, "rb") as f:
                heads.append(f.read(12))
    if any(_bank_head(h) for h in heads):
        return None, True
    for w in sorted(words):
        if time.monotonic() > until:
            return None, False
        first = _start(seed, mul, w) & 0xFF
        for h in heads:
            if h[0] ^ first == 0x0C and _bank_head(decrypt(h, seed, mul, w)):
                return w.decode(), True
    return None, True


def keys_complete(keys):
    """Kept keys from a search that looked for everything this reader uses (older ones lack the sound banks' key, or
    Gal Guardians' sound codec tables)."""
    return (bool(keys) and keys.get("sound_checked") is True and
            (not isinstance(keys.get("gg"), dict) or "dct" in keys["gg"]))


def unpack(data, what):
    """A u32 size and a zlib stream of that many bytes -> the bytes."""
    _need(len(data) >= 6, "%s is too short to be packed" % what)
    size = struct.unpack_from("<I", data)[0]
    _need(size <= MAX_FILE, "%s says %d bytes: over %d MB" % (what, size, MAX_FILE >> 20))
    d = zlib.decompressobj()
    try:
        out = d.decompress(data[4:], size + 1)
    except zlib.error as e:
        raise IntiError("%s: not this game's packing, or damaged (%s)" % (what, e)) from None
    _need(len(out) == size and d.eof, "%s unpacks to another size than it says (damaged?)" % what)
    return out


# ------------------------------------------------------------------------------------------------ Gal Guardians
# (Grim Guardians: Demon Purge and Gal Guardians: Servants of the Dark, 64-bit: ROM_ART_RECIPES.md 17.6)
IDX_HEAD = struct.pack("<3I", 0x0C, 8, 3)   # (an index's block table: a 12-byte array header of three 8-byte entries)
RECORD = {0x2C: struct.Struct("<QIIIIIIIII"), 0x38: struct.Struct("<QIIIIIIIIIIQ")}   # (stride -> a record's fields)
PHYS_RE = re.compile(r"[A-Za-z0-9]{1,16}(/[0-9a-f]{8}){1,8}\Z")
SECRET_RE = re.compile(r"[A-Za-z0-9_.\-]{1,32}\Z")
MAX_INDEX = 16 << 20
MAX_RECORDS = 1 << 18
MAX_TRIES = 4096           # (index headers, code places tried by the finder)
LEA_RE = re.compile(rb"[\x48\x4c]\x8d[\x05\x0d\x15\x1d\x25\x2d\x35\x3d]")   # (lea r64, [rip + disp32])
AND31_RE = re.compile(rb"\x83[\xe0-\xe7]\x1f")                                # (and r32, 31)
MOVABS_RE = re.compile(rb"[\x48\x49][\xb8-\xbf]")                             # (mov r64, imm64)
IMUL_RE = re.compile(rb"\x69[\xc0-\xff]")                                     # (imul r, r, imm32)


def ih(s, h0, mul):
    """The games' 32-bit string hash: h = (h + signed byte) * mul from h0 (both found in the program)."""
    if isinstance(s, str):
        s = s.encode("latin1")
    h = h0
    for c in s:
        h = (h + (c - 256 if c >= 128 else c)) * mul & 0xFFFFFFFF
    return h


def gg_name_hash(path, h0, mul):
    """A record's hash: the hash of the game's name of the file with '/' and '.' turned into '_'."""
    return ih(path.replace("/", "_").replace(".", "_"), h0, mul)


def parse_index(blob, what="the file index"):
    """The file index compiled into the program: a block table (u32 0x0C, 8, 3, then three u32 offset, size from its
    start: a hash table, the records, the paths' pool) -> (its size, [records]). A record: hash, path (in the pool:
    "<platform>/<8 hex>/..." or None), type (the hash of its extension), offset, size (in the data file), usize (the
    unpacked size, 56-byte records only), flags (bit 0: packed), addon (0, or n + 1: DataAddon/n)."""
    _need(len(blob) >= 0x24 and blob[:12] == IDX_HEAD, "%s: no block table" % what)
    blocks = struct.unpack_from("<6I", blob, 12)
    end = 0
    for k in range(3):
        off, size = blocks[2 * k], blocks[2 * k + 1]
        _need(0x24 <= off and off + size <= min(len(blob), MAX_INDEX), "%s: block %d outside it" % (what, k))
        end = max(end, off + size)
    roff, rsize, poff, psize = blocks[2:6]
    _need(rsize >= 12, "%s: no records" % what)
    head, stride, n = struct.unpack_from("<3I", blob, roff)
    _need(head == 0x0C and stride in RECORD and 0 < n <= MAX_RECORDS and 12 + stride * n <= rsize,
          "%s: not a table of records" % what)
    pool = blob[poff:poff + psize]
    st = RECORD[stride]
    recs = []
    for i in range(n):
        f = st.unpack_from(blob, roff + 12 + stride * i)
        if stride == 0x2C:
            _stamp, h, _z, _parent, path, typ, off, size, flags, flags2 = f
            usize = None
        else:
            _stamp, h, _z, _parent, path, typ, off, size, usize, flags, flags2, _check = f
        p = None
        if path < psize:
            e = pool.find(b"\0", path, path + 256)
            if e > path:
                p = pool[path:e].decode("latin1")
                p = p if PHYS_RE.match(p) else None
        recs.append({"hash": h, "path": p, "type": typ, "offset": off, "size": size, "usize": usize,
                     "flags": flags, "addon": flags2 >> 16})
    return end, recs


def _rva(secs, off):
    for _n, rva, vs, raw, rs in secs:
        if raw <= off < raw + rs:
            return rva + off - raw
    return None


def _file_off(secs, rva):
    for _n, srva, vs, raw, rs in secs:
        if srva <= rva < srva + min(max(vs, 1), rs):
            return raw + rva - srva
    return None


def _late(until):
    if time.monotonic() > until:
        raise IntiError("the game's keys were not found in that program in %d seconds" % FIND_SECONDS)


def _find_index(prog, secs, code_range, until):
    """(file offset, size, records) of the one block table in the program's data that reads as a file index (never
    in the code, which SteamStub encrypts: the wrapped program keeps the same bytes there)."""
    found = []
    tries = 0
    for m in re.finditer(re.escape(IDX_HEAD), prog):
        at = m.start()
        if code_range[0] <= at < code_range[1]:
            continue
        tries += 1
        _need(tries <= MAX_TRIES, "too many block tables in that program: not the game's")
        _late(until)
        if at + 0x24 > len(prog):
            continue
        blocks = struct.unpack_from("<6I", prog, at + 12)
        end = max(blocks[2 * k] + blocks[2 * k + 1] for k in range(3))
        if end > MAX_INDEX or at + end > len(prog):
            continue
        try:
            size, recs = parse_index(prog[at:at + end])
        except IntiError:
            continue
        if sum(1 for r in recs if r["path"]) >= 4:
            found.append((at, size, recs))
            _need(len(found) == 1, "more than one file index in that program: not the game's")
    _need(len(found) == 1, "the game's file index was not found in that program (%d candidates)" % len(found))
    return found[0]


def _imuls(win):
    return {struct.unpack_from("<I", win, m.start() + 2)[0] for m in IMUL_RE.finditer(win)
            if m.start() + 6 <= len(win)} - {0, 1}


def _find_name_hash(code, data, recs, until):
    """(h0, mul) of the string hash: h0 is the type of folders (the hash of ""), loaded as an immediate by the code,
    with a multiplier the code applies near it; proven by the hash of "osb" being a type and the program's own
    "..._osb" names hashing to records."""
    types = {r["type"] for r in recs}
    _need(len(types) <= 256, "the file index has %d kinds of files: not the game's" % len(types))
    hashes = {r["hash"] for r in recs}
    names = [m.group(1) for m in itertools.islice(re.finditer(rb"([A-Za-z0-9_]{3,80}_osb)\0", data), 4096)]
    for h0 in sorted(types):
        _late(until)
        at, n = code.find(struct.pack("<I", h0)), 0
        while at >= 0 and n < 64:
            n += 1
            for mul in sorted(_imuls(code[max(0, at - 0x20):at + 0x80])):
                if time.monotonic() > until:
                    raise IntiError("the game's keys were not found in that program in %d seconds" % FIND_SECONDS)
                if ih("osb", h0, mul) in types and sum(ih(s, h0, mul) in hashes for s in names) >= 4:
                    return h0, mul
            at = code.find(struct.pack("<I", h0), at + 1)
    raise IntiError("the game's name hash was not found in that program (another release or another game?)")


def _cipher_pairs(code, until):
    """(seed, multiplier) candidates: a 64-bit immediate and an imul immediate near code that ANDs an index with 31."""
    pairs, seen = [], set()
    for k, m in enumerate(AND31_RE.finditer(code)):
        if k >= 1 << 16 or len(pairs) >= 20000:
            break
        if k & 255 == 0:
            _late(until)
        win = code[max(0, m.start() - 0x200):m.start() + 0x80]
        seeds = {struct.unpack_from("<Q", win, s.start() + 2)[0] for s in MOVABS_RE.finditer(win)
                 if s.start() + 10 <= len(win)}
        muls = _imuls(win)
        for seed in sorted(x for x in seeds if x >> 32):
            for mul in sorted(x for x in muls if x < 0x10000):
                if (seed, mul) not in seen and len(pairs) < 20000:
                    seen.add((seed, mul))
                    pairs.append((seed, mul))
    return pairs


def _secrets(code, code_rva, prog, secs, index_rva, until):
    """Short words the code loads by address near where it hands the file index over: the per-file key's suffix."""
    out = []
    refs = []
    for k, m in enumerate(LEA_RE.finditer(code)):
        if k & 4095 == 0:
            _late(until)
        at = m.start()
        if at + 7 <= len(code) and code_rva + at + 7 + struct.unpack_from("<i", code, at + 3)[0] == index_rva:
            refs.append(m.start())
            if len(refs) >= 64:
                break
    for r in refs:
        win0 = max(0, r - 0x100)
        for m in LEA_RE.finditer(code[win0:r + 0x40]):
            at = win0 + m.start()
            if at + 7 > len(code):
                continue
            off = _file_off(secs, code_rva + at + 7 + struct.unpack_from("<i", code, at + 3)[0])
            w = re.match(rb"[A-Za-z0-9_.\-]{1,32}\0", prog[off:off + 33]) if off is not None else None
            if w and w.group()[:-1] not in out:
                out.append(w.group()[:-1])
    return out


def _gg_file(root, rec):
    parts = rec["path"].split("/")
    if rec["addon"]:
        return os.path.join(root, "DataAddon", str(rec["addon"] - 1), *parts)
    return os.path.join(root, "Data", *parts)


def _gg_slice(root, rec, what):
    p = _gg_file(root, rec)
    _need(os.path.isfile(p), "%s is not in the game's files" % what)
    _need(rec["size"] <= MAX_FILE, "%s is larger than %d MB" % (what, MAX_FILE >> 20))
    _need(rec["offset"] + rec["size"] <= os.path.getsize(p), "%s: the index points past its data file's end" % what)
    try:
        with open(p, "rb") as f:
            f.seek(rec["offset"])
            return f.read(rec["size"])
    except OSError as e:
        raise IntiError("%s cannot be read (%s)" % (what, e.strerror or e)) from None


def _gg_key(rec, secret):
    return b"%08x/" % rec["hash"] + secret


def _find_keys_x64(prog, secs, data_folder):
    """Gal Guardians' keys in the player's unpacked 64-bit program: the file index in its data (kept by its place,
    size and sha256: the wrapped program has the same bytes there), the name hash (h0 and multiplier), the cipher
    (seed and multiplier near the code that ANDs the index with 31) and the per-file key's suffix (a word the code
    loads beside the index), proven by decrypting a packed file the index names to a zlib stream that unpacks.
    -> {"seed", "mul", "keys": {}, "gg": {...}, "sound_checked": True, "proof"}"""
    until = time.monotonic() + FIND_SECONDS
    text = next((s for s in secs if s[0] == b".text"), secs[0])
    _n, trva, _tvs, traw, trs = text
    code = prog[traw:traw + trs]
    at, size, recs = _find_index(prog, secs, (traw, traw + trs), until)
    irva = _rva(secs, at)
    _need(irva is not None, "the file index is outside the program's sections")
    data = b"".join(prog[raw:raw + rs] for _n, _rva, _vs, raw, rs in secs if raw != traw)   # (not the code)
    h0, hmul = _find_name_hash(code, data, recs, until)
    root = os.path.dirname(os.path.abspath(data_folder))
    packed = []
    for k, r in enumerate(sorted((r for r in recs if r["path"] and r["flags"] & 1 and not r["addon"] and
                                  16 <= r["size"] <= 1 << 20), key=lambda r: r["size"])):
        if k & 255 == 0:
            _late(until)
        if os.path.isfile(_gg_file(root, r)):
            packed.append(r)
            if len(packed) >= 8:
                break
    _need(packed, "none of the packed files the index names is in the game's data folder")
    secrets = _secrets(code, trva, prog, secs, irva, until)
    _need(secrets, "the file key's word was not found beside the file index in that program")
    samples = []
    for r in packed:
        try:
            samples.append((r, _gg_slice(root, r, r["path"])))
        except IntiError:
            continue
    _need(samples, "none of the packed files the index names could be read")
    for seed, mul in _cipher_pairs(code, until):
        if time.monotonic() > until:
            raise IntiError("the game's keys were not found in that program in %d seconds" % FIND_SECONDS)
        for w in secrets:
            ok = 0
            for r, raw in samples:   # (most of them must open: one damaged file does not hide the keys)
                head = decrypt(raw[:6], seed, mul, _gg_key(r, w))
                if head[4] != 0x78 or (head[4] << 8 | head[5]) % 31:
                    continue
                try:
                    out = unpack(decrypt(raw, seed, mul, _gg_key(r, w)), r["path"])
                except IntiError:
                    continue
                ok += r["usize"] is None or r["usize"] == len(out)
            if ok * 2 > len(samples):
                try:   # (the sound codec's tables: their own time, after the keys; looked for once, found or not)
                    dct = _find_dct(prog, secs, code, trva, time.monotonic() + SOUND_SECONDS)
                except IntiError:
                    dct = None
                return {"seed": seed, "mul": mul, "keys": {}, "sound_checked": True, "proof": samples[0][0]["path"],
                        "gg": {"hash0": h0, "hmul": hmul, "secret": w.decode(), "index": at, "index_size": size,
                               "index_sha256": hashlib.sha256(prog[at:at + size]).hexdigest(), "dct": dct}}
    raise IntiError("the game's file keys were not found in that program (another release or another game?)")


def _gg_keys_ok(g):
    return (isinstance(g, dict) and all(isinstance(g.get(k), int) for k in ("hash0", "hmul", "index", "index_size"))
            and 0 <= g["hash0"] < 1 << 32 and 1 < g["hmul"] < 1 << 32 and 0 <= g["index"] < MAX_FILE and
            0x24 <= g["index_size"] <= MAX_INDEX and isinstance(g.get("secret"), str) and
            SECRET_RE.match(g["secret"]) and isinstance(g.get("index_sha256"), str) and
            HASH64_RE.match(g["index_sha256"]))


# ------------------------------------------------------------------------------------------------ Gal Guardians' sounds
DCT_COUNTS = tuple(1 if k % 8 == 0 else 2 if k % 4 == 0 else 4 if k % 2 == 0 else 8 for k in range(16))
GG_SOUND_RE = re.compile(r"[0-9a-f]{8}\.bigrp\Z")   # (a .bigrp by its index record's hash)
DCT_HEAD = 0x114
_F32 = struct.Struct("<f")


def _f32(x):
    return _F32.unpack(_F32.pack(x))[0]


def _dct_basis():
    """The basis as the codec states it, to about 1e-6: 1/4, then sqrt(1/8) * cos(m * pi / 32)."""
    return [0.25] + [math.sqrt(0.125) * math.cos(m * math.pi / 32) for m in range(1, 16)]


def _dct_ok(d):
    if not (isinstance(d, dict) and all(isinstance(d.get(k), list) and len(d[k]) == 16 and
                                        all(isinstance(x, int) and 0 <= x < 1 << 32 for x in d[k])
                                        for k in ("cos", "step"))):
        return False
    cos = [_F32.unpack(struct.pack("<I", x))[0] for x in d["cos"]]
    step = [_F32.unpack(struct.pack("<I", x))[0] for x in d["step"]]
    return (all(abs(a - b) < 1e-5 for a, b in zip(cos, _dct_basis())) and
            all(1 <= x <= 255 and x == int(x) for x in step))


def _find_dct(prog, secs, code, code_rva, until):
    """The sound codec's two tables in the player's program: its basis (16 floats, found by their values) and its
    per-band steps (16 whole floats), which the routine that builds the transform loads by address beside its table of
    16 band counts (1, 8, 4, 8, 2, ...: found by value) and near a load of the basis -> {"cos": [16 float32 bits],
    "step": [16 float32 bits]}, or None when not found (another release: its sounds are refused)."""
    want = _dct_basis()
    one = struct.pack("<f", 0.25)
    basis = []
    for k, m in enumerate(re.finditer(re.escape(one), prog)):
        if k & 4095 == 0:
            _late(until)
        if m.start() + 64 <= len(prog) and all(
                abs(a - b) < 1e-5 for a, b in zip(struct.unpack_from("<16f", prog, m.start()), want)):
            basis.append(m.start())
            if len(basis) > 1:
                return None
    counts = [m.start() for m in itertools.islice(re.finditer(re.escape(struct.pack("<16I", *DCT_COUNTS)), prog), 2)]
    if len(basis) != 1 or len(counts) != 1:
        return None
    brva, crva = _rva(secs, basis[0]), _rva(secs, counts[0])
    if brva is None or crva is None:
        return None
    leas = []
    for k, m in enumerate(LEA_RE.finditer(code)):
        if k & 4095 == 0:
            _late(until)
        at = m.start()
        if at + 7 <= len(code):
            leas.append((at, code_rva + at + 7 + struct.unpack_from("<i", code, at + 3)[0]))
    found = set()
    for r, t in leas:
        if t != crva:
            continue
        lo, hi = max(0, r - 0x80), min(len(code) - 4, r + 0x80)
        if not any(code_rva + p + 4 + struct.unpack_from("<i", code, p)[0] == brva for p in range(lo, hi)):
            continue   # (the basis is loaded near the counts: the routine that builds the transform)
        for at, t2 in leas:
            if abs(at - r) > 0x40 or t2 in (brva, crva):
                continue
            off = _file_off(secs, t2)
            if off is None or off + 64 > len(prog):
                continue
            v = struct.unpack_from("<16f", prog, off)
            if all(1 <= x <= 255 and x == int(x) for x in v):
                found.add(prog[off:off + 64])
    if len(found) != 1:
        return None
    return {"cos": list(struct.unpack_from("<16I", prog, basis[0])), "step": list(struct.unpack("<16I", found.pop()))}


_DCT_T = {}


def _dct_matrix(q, tables):
    """T[k][n] (float32) of the inverse transform for the scale q (ROM_ART_RECIPES.md 17.6a)."""
    key = (q, tuple(tables["cos"]), tuple(tables["step"]))
    if key not in _DCT_T:
        base = [_f32(q * _F32.unpack(struct.pack("<I", c))[0]) for c in tables["cos"]]
        step = [_F32.unpack(struct.pack("<I", s))[0] for s in tables["step"]]
        t = []
        for k in range(16):
            row = []
            for n in range(16):
                idx = (2 * n + 1) * k
                quarter, m = (idx >> 4) & 3, idx & 15
                v = (base[m], -base[16 - m] if m else 0.0, -base[m], base[16 - m] if m else 0.0)[quarter]
                row.append(_f32(step[k] * v))
            t.append(row)
        if len(_DCT_T) > 64:
            _DCT_T.clear()
        _DCT_T[key] = t
    return _DCT_T[key]


def _dct_decode(part, count, ch, out, limit, tables, what):
    """A DCT part: count samples (at most limit) of ch channels appended to out (interleaved) -> samples decoded."""
    _need(len(part) >= DCT_HEAD and struct.unpack_from("<I", part)[0] == DCT_HEAD, "%s: not a part of Gal Guardians' "
          "sound codec" % what)
    q, nb, pch = part[4], part[5], part[6]
    total = struct.unpack_from("<I", part, 8)[0]
    _need(pch == ch and total == count and 1 <= nb <= 16, "%s: its part says %d channels, %d samples, %d bands" % (
        what, pch, total, nb))
    n = min(count, limit)
    frames = (n + 15) // 16
    need = (frames + 1) // 2
    widths = []
    for c in range(ch):
        row = []
        for k in range(nb):
            o, size = (struct.unpack_from("<I", part, base + 4 * (c * 16 + k))[0] for base in (0xC, 0x8C))
            _need(DCT_HEAD <= o and 4 <= size and o + size <= len(part), "%s: a band outside the part" % what)
            try:
                w = zlib.decompressobj().decompress(part[o + 4:o + size], need)
            except zlib.error as e:
                raise IntiError("%s: a band is damaged (%s)" % (what, e)) from None
            _need(len(w) >= need, "%s: a band is shorter than its sound (damaged?)" % what)
            row.append(w)
        widths.append(row)
    ro, rn = struct.unpack_from("<2I", part, 0x10C)
    _need(DCT_HEAD <= ro and ro + rn <= len(part), "%s: its bit stream is outside the part" % what)
    raw, bp = part[ro:ro + rn] + bytes(4), 0
    t = _dct_matrix(q, tables)
    zero = array("f", bytes(64))
    last = [[[0] * nb, [0] * nb] for _c in range(ch)]   # (per channel: the frame before, the one before it)
    for f in range(frames):
        sh, at = 4 * (f & 1), f >> 1
        blk = []
        for c in range(ch):
            p1, p2 = last[c]
            wc = widths[c]
            cur = []
            acc = None
            for k in range(nb):
                w = (wc[k][at] >> sh) & 15
                v = int.from_bytes(raw[bp >> 3:(bp >> 3) + 4], "little") >> (bp & 7)
                if w == 0:
                    r = -(v & 1)
                    bp += 1
                else:
                    v &= (1 << w) - 1
                    bp += w
                    r = v - (1 << w) if v < 1 << (w - 1) else v
                x = (2 * p1[k] - p2[k] + r) & 0xFFFF
                if x & 0x8000:
                    x -= 0x10000
                cur.append(x)
                if x:   # (x * T is exact in a double, rounded once to float32; a sum of two float32s the same)
                    row = array("f", [x * tv for tv in t[k]])
                    acc = row if acc is None else array("f", map(float.__add__, acc, row))
            last[c] = [cur, p1]
            pcm = []
            for a in (acc or zero):
                v = (int(a + 0.5) if a >= 0 else -int(0.5 - a)) & 0xFFFF
                pcm.append(v - 0x10000 if v & 0x8000 else v)
            blk.append(pcm)
        keep = min(16, n - 16 * f)
        if ch == 2:
            a, b = blk
            for i in range(keep):
                lv, rv = (a[i] + b[i]) & 0xFFFF, (a[i] - b[i]) & 0xFFFF
                out.append(lv - 0x10000 if lv & 0x8000 else lv)
                out.append(rv - 0x10000 if rv & 0x8000 else rv)
        else:
            out.extend(blk[0][:keep])
    _need(bp <= 8 * rn, "%s: its bit stream ends early (damaged?)" % what)
    return n


def _gg_layout(p):
    """Whether a data folder is Gal Guardians' (platform folders of 8-hex-digit folders, no hashed files)."""
    try:
        for n in sorted(os.listdir(p))[:16]:
            q = os.path.join(p, n)
            if os.path.isdir(q) and any(re.match(r"[0-9a-f]{8}\Z", m) for m in os.listdir(q)[:64]):
                return True
    except OSError:
        pass
    return False


class Game:
    """The install folder of Bloodstained: Curse of the Moon, Curse of the Moon 2, Grim Guardians: Demon Purge or Gal
    Guardians: Servants of the Dark, from its program's path (dumps.open_dump kind "inti-game")."""
    kind = "inti-game"
    codeless = True    # (no game code: a release is told by its files' sha256, resources.py)

    def __init__(self, exe, keys=None):
        _need(os.path.isfile(exe), "there is no file there")
        _need(exe.lower().endswith(".exe"), "choose the game's program (its .exe) in the game's folder")
        self.folder = os.path.dirname(os.path.abspath(exe))
        self.exe = os.path.basename(exe)
        self.data, self.gg = None, False
        for parts in DATA_FOLDERS:
            p = os.path.normpath(os.path.join(self.folder, *parts))
            if os.path.isdir(p) and any(HASH_RE.match(n) for n in os.listdir(p)[:64]):
                self.data = p
                break
            if os.path.isdir(p) and _gg_layout(p):   # (Gal Guardians: the files found through the program's index)
                self.data, self.gg = p, True
                break
        _need(self.data is not None, "%s has no Data or DataHash folder of the game's files beside it: not an Inti "
              "Creates game's install (choose COTM.exe in Curse of the Moon's exe folder, or the game.exe of Curse of "
              "the Moon 2 or a Gal Guardians game)" % self.exe)
        _need(os.path.getsize(exe) <= MAX_FILE, "%s is larger than %d MB" % (self.exe, MAX_FILE >> 20))
        self.sha256 = program_sha256(exe)
        game = GAMES.get(self.sha256)
        self.ident = {"exe": self.exe.lower()}
        self.label = "%s (%s)" % (game, self.exe) if game else "an Inti Creates game's folder (%s)" % self.exe
        self.size = 0
        self.keys = keys or cached_keys(self.sha256)
        if self.keys is None:
            raise NeedsKeys("%s: the Mod Loader reads this game's files with keys it finds in your own copy of the "
                            "program, which Steam ships wrapped (SteamStub): let it unpack a copy with Steamless (an "
                            "optional download) to find them once" % self.exe)
        self.index = None
        if self.gg:
            self._load_index()

    def _load_index(self):
        """The file index compiled into the program, at the place the keys say (the same bytes in the wrapped
        program as in the unpacked copy they were found in) -> {record hash: record}."""
        g = self.keys.get("gg")
        _need(g and _gg_keys_ok(g), "%s: the keys kept for this program are not a Gal Guardians game's (find them "
              "again)" % self.exe)
        try:
            with open(os.path.join(self.folder, self.exe), "rb") as f:
                f.seek(g["index"])
                blob = f.read(g["index_size"])
        except OSError as e:
            raise IntiError("%s cannot be read (%s)" % (self.exe, e.strerror or e)) from None
        _need(len(blob) == g["index_size"] and hashlib.sha256(blob).hexdigest() == g["index_sha256"],
              "%s: its file index is not where the keys found it (another release? find the keys again)" % self.exe)
        _size, recs = parse_index(blob, "%s's file index" % self.exe)
        self.index = {}
        for r in recs:
            if r["path"]:
                self.index.setdefault(r["hash"], r)

    def close(self):
        pass

    def _read(self, p, what):
        _need(os.path.getsize(p) <= MAX_FILE, "%s is larger than %d MB" % (what, MAX_FILE >> 20))
        try:
            with open(p, "rb") as f:
                return f.read()
        except OSError as e:
            raise IntiError("%s cannot be read (%s)" % (what, e.strerror or e)) from None

    def read_file(self, path):
        """The program (by its file name) or a data file by the game's name for it, decrypted and unpacked."""
        _need(isinstance(path, str) and PATH_RE.match(path) and not any(x in (".", "..") for x in path.split("/")),
              "%r is not a name of the game's files" % (path,))
        if path.lower() == self.exe.lower():
            return self._read(os.path.join(self.folder, self.exe), path)
        if self.gg:
            return self._gg_read(path)
        ext = os.path.splitext(path)[1].lower()
        _need(ext in KINDS, "%s: this reader reads %s files of the game" % (path, ", ".join(sorted(KINDS))))
        if ext == ".snd":
            return self._sound_bank(path)
        p = os.path.join(self.data, hashed_name(path))
        _need(os.path.isfile(p), "%s is not in the game's files" % path)
        kind, packed = KINDS[ext]
        key = self.keys["keys"].get(kind)
        _need(key, "%s: no key found for %s files" % (path, ext))
        out = decrypt(self._read(p, path), self.keys["seed"], self.keys["mul"], key.encode("ascii"))
        return unpack(out, path) if packed else out

    def program_shas(self):
        """The sha256 of the program (its kept keys hold Gal Guardians' sound codec tables: sound_tables)."""
        return [self.sha256]

    def _gg_read(self, path):
        """A Gal Guardians file by the game's name for it ("CgAssets/OBJ/Pl/Pl1_01/Pl1_01.osb"): its record by the
        name's hash, which must name the same file when it is a whole file (each part of its path the hash of the
        name's part), the slice of its data file decrypted with the record's key and unpacked when packed. A sound
        can be named by its record's hash instead ("0a1b2c3d.bigrp"; the record must be a .bigrp)."""
        g = self.keys["gg"]
        if GG_SOUND_RE.match(path):
            rec = self.index.get(int(path[:8], 16))
            _need(rec is not None, "%s is not in the game's files (its index)" % path)
            _need(rec["type"] == ih("bigrp", g["hash0"], g["hmul"]), "%s: that record is not a sound (.bigrp)" % path)
        else:
            rec = self.index.get(gg_name_hash(path, g["hash0"], g["hmul"]))
            _need(rec is not None, "%s is not in the game's files (its index)" % path)
            want = "/".join("%08x" % ih(c, g["hash0"], g["hmul"]) for c in path.split("/"))
            _need(rec["offset"] or rec["path"].split("/", 1)[1:] == [want], "%s: the index has another file under "
                  "that name's hash" % path)   # (a loose file is named by its name's parts; a pack's slice by the pack)
        raw = _gg_slice(os.path.dirname(self.data), rec, path)
        out = decrypt(raw, self.keys["seed"], self.keys["mul"], _gg_key(rec, g["secret"].encode("ascii")))
        if rec["flags"] & 1:
            out = unpack(out, path)
            _need(rec["usize"] is None or rec["usize"] == len(out), "%s unpacks to another size than the index says"
                  % path)
        return out

    def _sound_bank(self, path):
        """A sound bank by its data file's name and ".snd": plain, or decrypted with the sound banks' key."""
        _need(HASH_RE.match(path[:-4]), "%s: a sound bank is named by its data file (32 hex digits) and .snd" % path)
        p = os.path.join(self.data, path[:-4])
        _need(os.path.isfile(p), "%s is not in the game's files" % path)
        d = self._read(p, path)
        if not _bank_head(d):
            key = self.keys["keys"].get("snd")
            _need(key, "%s: not a plain sound bank, and no key was found in your copy of the program for the sound "
                  "banks (another release?): this game's sounds cannot be read" % path)
            key = key.encode("ascii")
            _need(_bank_head(decrypt(d[:12], self.keys["seed"], self.keys["mul"], key)), "%s is not a sound bank"
                  % path)   # (its head first: never a large file decrypted for nothing)
            d = decrypt(d, self.keys["seed"], self.keys["mul"], key)
        return d

    def read_range(self, offset, size):
        raise IntiError("a game's folder is read by file names, not ranges")


# ------------------------------------------------------------------------------------------------ sound banks

def sound_entries(bank, what="the bank"):
    """[{index, type, rate, channels, loops, samples}] of a sound bank's entries (type 0: a waveform)."""
    _need(_bank_head(bank), "%s is not a sound bank" % what)
    hs, es, n = struct.unpack_from("<3I", bank)
    _need(hs + es * n <= len(bank), "%s: its entries run past its end" % what)
    out = []
    for i in range(n):
        at = hs + es * i
        typ, rate = struct.unpack_from("<2I", bank, at + 8)
        ch, flags = bank[at + 0x10], struct.unpack_from("<I", bank, at + 0x14)[0]
        intro, main = struct.unpack_from("<I", bank, at + 0x1C)[0], struct.unpack_from("<I", bank, at + 0x28)[0]
        out.append({"index": i, "type": typ, "rate": rate, "channels": ch, "loops": bool(flags & 1),
                    "samples": intro + main if typ in (0, 3) else 0})
    return out


def _range_decode(codec, count, ch, block, out, limit, what):
    """The Range codec's stream: count samples (at most limit) of ch channels appended to out (interleaved)."""
    pos = done = 0
    while done < count and done < limit:
        n = min(block, count - done)
        hdr = []
        for _c in range(ch):
            _need(pos + 3 <= len(codec), "%s ends inside a block (damaged?)" % what)
            v = codec[pos] | codec[pos + 1] << 8 | codec[pos + 2] << 16
            pos += 3
            lo, hi, b = ((v >> 3) << 5) & 0xFFFF, ((v >> 14) << 6) & 0xFFFF, (v & 7) + 1
            hdr.append((lo - 0x10000 if lo & 0x8000 else lo, hi - 0x10000 if hi & 0x8000 else hi, b, (1 << b) - 1))
        nbytes = (n * sum(h[2] for h in hdr) + 7) // 8
        _need(pos + nbytes <= len(codec), "%s ends inside a block (damaged?)" % what)
        bits = int.from_bytes(codec[pos:pos + nbytes], "little")
        pos += nbytes
        for _k in range(n):
            for lo, hi, b, mask in hdr:
                q = bits & mask
                bits >>= b
                d = (hi - lo) * q
                v = lo + (d // mask if d >= 0 else -(-d // mask))
                v &= 0xFFFF
                out.append(v - 0x10000 if v & 0x8000 else v)
        done += n
    return done


def decode_sound(bank, index, seconds=None, what="the bank", tables=None):
    """(array('h') interleaved, channels, rate) of a bank's waveform entry, its intro then its main part, at most
    `seconds` of it (all of it when None). A Gal Guardians sound (type 3) needs the codec's tables kept with the
    program's keys (sound_tables)."""
    ents = sound_entries(bank, what)
    _need(isinstance(index, int) and 0 <= index < len(ents), "%s has entries 0 to %d" % (what, len(ents) - 1))
    e = ents[index]
    _need(e["type"] in (0, 3), "%s entry %d is music (an instrument table or a MIDI file), not a sound: music is not "
          "read" % (what, index))
    _need(1 <= e["channels"] <= 2 and 8000 <= e["rate"] <= 96000, "%s entry %d: %d channels at %d Hz, not a sound "
          "this reader plays" % (what, index, e["channels"], e["rate"]))
    hs, es, _n = struct.unpack_from("<3I", bank)
    at = hs + es * index
    block = struct.unpack_from("<I", bank, at + 0x18)[0]
    if e["type"] == 3:
        _need(_dct_ok(tables), "%s: Gal Guardians' sound codec needs its tables, which the Mod Loader finds with the "
              "keys in your copy of the program: find the keys again (it offers Steamless)" % what)
    else:
        _need(1 <= block <= 4096, "%s entry %d: blocks of %d samples" % (what, index, block))
    out, left = array("h"), MAX_SAMPLES if seconds is None else min(int(seconds * e["rate"]) + 1, MAX_SAMPLES)
    for seg in (0x1C, 0x28):
        count, size, off = struct.unpack_from("<3I", bank, at + seg)
        if count == 0 or left <= 0:
            continue
        _need(count <= MAX_SAMPLES and at + off + size <= len(bank), "%s entry %d: a part outside the bank" % (
            what, index))
        part = "%s entry %d" % (what, index)
        if e["type"] == 3:
            left -= _dct_decode(bank[at + off:at + off + size], count, e["channels"], out, left, tables, part)
        else:
            left -= _range_decode(unpack(bank[at + off:at + off + size], part), count, e["channels"], block, out,
                                  left, part)
    _need(len(out) >= e["channels"], "%s entry %d is empty" % (what, index))
    return out, e["channels"], e["rate"]


# ------------------------------------------------------------------------------------------------ sprite banks

def _u32s(d, at, n, what):
    _need(0 <= at and at + 4 * n <= len(d), "%s: a table runs past the file's end" % what)
    return struct.unpack_from("<%dI" % n, d, at)


class Sprites:
    """A sprite bank (.osb): frame(n) -> (x, y, w, h, rgba): frame n drawn, (x, y) its top left from the frame's
    origin, rgba w*h (r, g, b, a) with a 0 (transparent) or 255."""

    def __init__(self, data, what="the sprite bank"):
        self.what = what
        head = _u32s(data, 0, 1, what)[0]
        if head == 0x38:
            _, _, _, w, h, toff, fsize, foff = _u32s(data, 0, 8, what)
        elif head == 0x6C:
            fsize, foff = _u32s(data, 0x18, 2, what)
            rec = _u32s(data, 0x4C, 1, what)[0]
            toff, tsize, _thash, w, h = _u32s(data, rec, 5, what)
            _need(tsize == w * h * 4, "%s: its %dx%d texture is not 32-bit BGRA (%d bytes: compressed, or another "
                  "pixel format): this reader draws only 32-bit textures" % (what, w, h, tsize))
        else:
            raise IntiError("%s: not a Curse of the Moon sprite bank (header %#x)" % (what, head))
        _need(1 <= w <= MAX_TEXTURE and 1 <= h <= MAX_TEXTURE, "%s: a %dx%d texture" % (what, w, h))
        _need(toff + w * h * 4 <= len(data), "%s: the texture runs past the file's end" % what)
        _need(foff + max(fsize, 4) <= len(data), "%s: the frame table runs past the file's end" % what)
        self.w, self.h = w, h
        self.bgra = data[toff:toff + w * h * 4]
        self.data, self.table = data, foff
        self.count = _u32s(data, foff, 1, what)[0]
        _need(self.count <= MAX_FRAMES and foff + 4 + 24 * self.count <= len(data),
              "%s: %d frames, past the file's end" % (what, self.count))

    def rects(self, n):
        """Frame n's rectangles: (x, y, u, v, w, h) in pixels (x, y from the origin, y down)."""
        _need(isinstance(n, int) and 0 <= n < self.count, "%s has frames 0 to %d, not %s" % (
            self.what, self.count - 1, n))
        rec = self.table + 4 + 24 * n
        _size, _z, voff, ioff, nv, ni = _u32s(self.data, rec, 6, self.what)
        what = "%s frame %d" % (self.what, n)
        _need(nv % 4 == 0 and nv <= MAX_VERTICES and ni == nv // 4 * 6, "%s: %d vertices, %d indices: not "
              "rectangles" % (what, nv, ni))
        _need(rec + voff + 20 * nv <= len(self.data) and rec + ioff + 2 * ni <= len(self.data),
              "%s: its vertices run past the file's end" % what)
        idx = struct.unpack_from("<%dH" % ni, self.data, rec + ioff) if ni else ()
        _need(all(idx[6 * q:6 * q + 6] == (4 * q, 4 * q + 1, 4 * q + 2, 4 * q, 4 * q + 2, 4 * q + 3)
                  for q in range(nv // 4)), "%s: its triangles do not make rectangles" % what)
        out = []
        for q in range(nv // 4):
            vs = [struct.unpack_from("<5f", self.data, rec + voff + 20 * (4 * q + k)) for k in range(4)]
            _need(all(math.isfinite(c) for v in vs for c in v), "%s: a vertex is not a number" % what)
            xs, ys = sorted({round(v[0]) for v in vs}), sorted({round(-v[1]) for v in vs})
            us, vv = sorted({round(v[3] * self.w) for v in vs}), sorted({round(v[4] * self.h) for v in vs})
            _need(len(xs) == len(ys) == len(us) == len(vv) == 2 and xs[1] - xs[0] == us[1] - us[0] and
                  ys[1] - ys[0] == vv[1] - vv[0], "%s: rectangle %d is not the texture drawn unscaled" % (what, q))
            _need(all(-MAX_SIDE <= c <= MAX_SIDE for c in xs + ys) and us[0] >= 0 and vv[0] >= 0 and
                  us[1] <= self.w and vv[1] <= self.h, "%s: rectangle %d is outside the texture or %d pixels from the "
                  "origin" % (what, q, MAX_SIDE))
            # (which corner of the texture is at the drawing's top left: a mirrored rectangle starts at its right)
            tl = min(vs, key=lambda v: (round(-v[1]), round(v[0])))
            fx = round(tl[3] * self.w) != us[0]
            fy = round(tl[4] * self.h) != vv[0]
            out.append((xs[0], ys[0], us[0], vv[0], xs[1] - xs[0], ys[1] - ys[0], fx, fy))
        return out

    def frame(self, n):
        rects = self.rects(n)
        if not rects:
            return (0, 0, 0, 0, [])
        x0, y0 = min(r[0] for r in rects), min(r[1] for r in rects)
        x1, y1 = max(r[0] + r[4] for r in rects), max(r[1] + r[5] for r in rects)
        w, h = x1 - x0, y1 - y0
        _need(w * h + sum(r[4] * r[5] for r in rects) <= MAX_PIXELS, "%s frame %d: over %d pixels to draw" % (
            self.what, n, MAX_PIXELS))
        px = [(0, 0, 0, 0)] * (w * h)
        for x, y, u, v, rw, rh, fx, fy in rects:
            for r in range(rh):
                sv = v + (rh - 1 - r if fy else r)
                for c in range(rw):
                    su = u + (rw - 1 - c if fx else c)
                    b, g, rr, a = self.bgra[4 * (sv * self.w + su):4 * (sv * self.w + su) + 4]
                    if a >= 128:   # (later rectangles on top)
                        px[(y - y0 + r) * w + x - x0 + c] = (rr, g, b, 255)
        return (x0, y0, w, h, px)


PALETTES = ("sheet", "frame")


class Frames:
    """A sprite bank's frames in HoD's 4-bit form: image(n) -> (x, y, w, h, px), px 0 (transparent) or 1-15;
    palette(i) -> 16 (r, g, b) of 5 bits (slot 0 unused). "sheet": one palette (i 0) from the colours of the frames
    `palette_from` (default: every frame); "frame": palette i from frame i's colours. Each palette is cut to
    `colours` by dxlib.quantize5 (the bank's characters draw 4 or 5 colours a frame: nothing is cut for them)."""

    def __init__(self, sprites, palette="sheet", colours=15, palette_from=None):
        _need(palette in PALETTES, "palette is %s" % " | ".join(PALETTES))
        self.sprites, self.mode, self.colours = sprites, palette, colours
        self.palette_from = palette_from
        self._px, self._pal = {}, {}

    def _rgb5(self, n):
        if n not in self._px:
            x, y, w, h, px = self.sprites.frame(n)
            self._px[n] = (x, y, w, h, [None if a == 0 else (r >> 3, g >> 3, b >> 3) for r, g, b, a in px])
        return self._px[n]

    def palette5(self, i):
        from . import dxlib
        if self.mode == "sheet":
            _need(i == 0, "%s: one palette for the bank (index 0)" % self.sprites.what)
        if i not in self._pal:
            frames = ([i] if self.mode == "frame" else
                      self.palette_from if self.palette_from is not None else range(self.sprites.count))
            px = []
            for n in frames:
                px += self._rgb5(n)[4]
            self._pal[i] = dxlib.quantize5(px, self.colours)
        return self._pal[i]

    def palette(self, i):
        cols = self.palette5(i)
        return [(0, 0, 0)] + list(cols) + [(0, 0, 0)] * (15 - len(cols))

    def image(self, n):
        from . import dxlib
        x, y, w, h, px = self._rgb5(n)
        index = dxlib.nearest_index(self.palette5(0 if self.mode == "sheet" else n))
        return (x, y, w, h, [0 if c is None else index(c) for c in px])
