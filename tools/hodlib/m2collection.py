"""Konami's Steam Castlevania collections as ROM sources (docs/research/ROM_ART_RECIPES.md section 19).

The Castlevania Advance Collection, Anniversary Collection and Dominus Collection (M2's emulator front end) keep
their games in windata/alldata.bin, listed by windata/alldata.psb.m. A player who owns a collection picks its game.exe
for a gba-rom, nes-rom or nds-rom source (dumps.open_dump), and the Mod Loader reads the games it holds in memory, as
it reads a ROM out of a zip: nothing is written into the install, and nothing of it is kept but the files a mod takes
(resources.py). What each collection holds, as the existing kinds read it:
  Advance      system/roms/0N_<game>_<US|EU|JP>.<patch>.bin.m: Circle of the Moon, Harmony of Dissonance and Aria
               of Sorrow, each region's 8 MB GBA ROM as M2 patched it (byte for byte the cartridge's but for 10-20 KB:
               gba_art.RELEASES holds each as a release of its own, sharing the cartridge's offsets outside its
               `differs` ranges); the Super Famicom Dracula X ROMs are not read (no source kind reads SNES ROMs)
  Anniversary  system/roms/*.nes.m: iNES ROMs; the USA Castlevania, Simon's Quest and Dracula's Curse bodies are
               dumps.NES_GAMES releases (the USA dumps' offsets outside their `differs` ranges); the Famicom, Game
               Boy, Mega Drive and Super Famicom games are not read
  Dominus      draNN/data/files.bin + files_info.psb: Dawn of Sorrow (dra01), Portrait of Ruin (dra02) and Order of
               Ecclesia (dra03)'s NitroFS files by path, byte for byte the USA cartridges' but for a few dozen (title
               screens, a few models and menus): an nds-rom source reads them by path, each checked by the sha256 the
               mod gives; the games' program code (DSVEdit's ftc/ files) is not there (the collection runs native
               code). Its sound archives are beside files.bin: draNN/data/sound_data_draNN_replace_<date>.sdat is the
               cartridge's sound_data.sdat with the opening movie's stream emptied (DoS, PoR) or 336 of 1102 streams
               re-encoded (OoE), every wave archive, sequence and bank the same; PoR's ds_data_hed.sdat and
               ds_data_vow.sdat are the cartridge's. ds_files serves them at the cartridge's paths (DS_SDAT_FOLDER), so
               a rom-sound recipe reads them there; a mod accepts the collection's by its sha256. The palette lists
               the code held are in draNN/data/bindata.psb's drgraph_palette stream (u32 count, u32 0, count x (u32 1, u32 offset), the lists as the
               cartridge has them; their names, c_<name>_pal, in name_list.drgraph_palette_list): a recipe's palette
               range is found there by its sha256 (dumps.CollectionNds.read_range)
Formats (M2's, as the public MArchive tools describe them; this code is our own):
  .m file      u32 magic ("mdf\\0": zlib), i32 unpacked size, then the zlib stream XORed with a key repeated from
               byte 8 on: the key is MT19937 seeded by init_by_array with the four little-endian u32 words of
               MD5(seed + the file's own name in lower case), its first outputs as little-endian bytes, cut to the
               collection's key length (64 bytes in the Advance and Anniversary Collections, 92 in the Dominus one).
               The seed is Konami's and is not in our code: it is one of the strings of the collection's own
               game.exe, and find_seed looks for it in the player's copy, read only, by trying them on the index
  PSB          M2's binary JSON (version 2-4 read): header offsets of the key-name trie, strings, streams and the
               root; the index's root is {id: "archive", file_info: {name: [offset, size]}} into alldata.bin
"""
import bisect
import hashlib
import os
import re
import struct
import threading
import zlib

MDF = 0x0066646D                       # "mdf\0": a zlib .m file
KEY_LENGTHS = (64, 92)                 # the collections' own
MAX_INDEX = 4 << 20                    # the largest alldata.psb.m read (the three are 28-75 KB)
MAX_INDEX_OUT = 16 << 20
MAX_MEMBER = 64 << 20                  # the largest file read out of alldata.bin (a GBA ROM is 8 MB, files.bin 24 MB)
MAX_ENTRIES = 20000
MAX_DEPTH = 32
MAX_EXE = 64 << 20                     # the largest game.exe looked through for the seed (the three are 3-6 MB)
MAX_STRINGS = 20000                    # the most of its strings tried (the three hold 2,700-4,100 different ones)
STRING_RE = re.compile(rb"(?<![^\0])[\x20-\x7e]{6,64}(?=\0)")   # a whole C string
BESIDE_RE = re.compile(rb"alldata|\.psb")   # the program's names of its archive: the seed stands near them, so those go first
EXE = "game.exe"

GBA_RE = re.compile(r"system/roms/0([123])_(circle|byakuya|akatsuki)_(us|eu|jp)\.[a-z0-9_.]*\.bin\.m\Z")
NES_RE = re.compile(r"system/roms/[a-z0-9_.-]+\.nes\.m\Z")
DS_GAMES = {"dra01": ("ACVE", "Castlevania: Dawn of Sorrow"), "dra02": ("ACBE", "Castlevania: Portrait of Ruin"),
            "dra03": ("YR9E", "Castlevania: Order of Ecclesia")}
DS_SDAT_FOLDER = {"dra01": "", "dra02": "snddat/", "dra03": "data/"}   # (where the cartridge keeps its .sdat files)
DS_SDAT_RE = re.compile(r"(dra0[123])/data/([a-z0-9_]{1,64})\.sdat\Z")
REGIONS = {"us": "USA", "eu": "Europe", "jp": "Japan"}


class CollectionError(ValueError):
    pass


def _need(cond, what):
    if not cond:
        raise CollectionError(what)


# ------------------------------------------------------------------------------------------------ .m files

def _mt_bytes(words, n):
    """n bytes of MT19937 (init_by_array(words)) output, each u32 little-endian."""
    N, M = 624, 397
    mt = [0] * N
    mt[0] = 19650218
    for i in range(1, N):
        mt[i] = (1812433253 * (mt[i - 1] ^ (mt[i - 1] >> 30)) + i) & 0xFFFFFFFF
    i, j = 1, 0
    for _ in range(max(N, len(words))):
        mt[i] = ((mt[i] ^ ((mt[i - 1] ^ (mt[i - 1] >> 30)) * 1664525)) + words[j] + j) & 0xFFFFFFFF
        i, j = i + 1, j + 1
        if i >= N:
            mt[0], i = mt[N - 1], 1
        if j >= len(words):
            j = 0
    for _ in range(N - 1):
        mt[i] = ((mt[i] ^ ((mt[i - 1] ^ (mt[i - 1] >> 30)) * 1566083941)) - i) & 0xFFFFFFFF
        i += 1
        if i >= N:
            mt[0], i = mt[N - 1], 1
    mt[0] = 0x80000000
    for k in range(N):   # (one twist gives 624 words: more than any key needs)
        y = (mt[k] & 0x80000000) | (mt[(k + 1) % N] & 0x7FFFFFFF)
        mt[k] = mt[(k + M) % N] ^ (y >> 1) ^ (0x9908B0DF if y & 1 else 0)
    out = bytearray()
    for k in range((n + 3) // 4):
        y = mt[k]
        y ^= y >> 11
        y ^= (y << 7) & 0x9D2C5680
        y ^= (y << 15) & 0xEFC60000
        y ^= y >> 18
        out += struct.pack("<I", y)
    return bytes(out[:n])


def key_for(seed, name, length):
    """The XOR key of the .m file `name` (its own name, any folder dropped, in lower case)."""
    h = hashlib.md5((seed + name.replace("\\", "/").rsplit("/", 1)[-1].lower()).encode("utf-8")).digest()
    return _mt_bytes(list(struct.unpack("<4I", h)), length)


def _xor(body, key):
    n = len(body)
    if not n:
        return b""
    rep = (key * (n // len(key) + 1))[:n]
    return (int.from_bytes(body, "little") ^ int.from_bytes(rep, "little")).to_bytes(n, "little")


def unpack_m(data, name, seed, length, limit=MAX_MEMBER, head=None):
    """The contents of a .m file (bytes): checked magic, size and zlib stream. head: only the first `head` bytes
    (a GBA ROM's header), without unpacking the rest."""
    _need(len(data) >= 10, "%s: too short for an .m file" % name)
    magic, size = struct.unpack_from("<Ii", data, 0)
    _need(magic == MDF, "%s: not a zlib .m file" % name)
    _need(0 <= size <= limit, "%s: %d bytes unpacked: larger than %d MB" % (name, size, limit >> 20))
    key = key_for(seed, name, length)
    z = zlib.decompressobj()
    try:
        if head is not None:
            want = min(head, size)
            part = data[8:8 + max(4096, 64 * want)]
            out = z.decompress(_xor(part, key), want)
            _need(len(out) == want, "%s: damaged" % name)
            return out
        out = z.decompress(_xor(data[8:], key), size + 1)
    except zlib.error:
        raise CollectionError("%s: does not unpack (not this collection's file, or damaged)" % name) from None
    _need(len(out) == size and z.eof, "%s: unpacks to %d bytes, not %d" % (name, len(out), size))
    return out


# ------------------------------------------------------------------------------------------------ PSB

class Psb:
    """A PSB document (versions 2-4): root() as dicts, lists, numbers, strings; streams as ("stream", index)."""

    def __init__(self, data, what="the PSB"):
        self.d, self.what = data, what
        _need(len(data) >= 40 and data[:4] == b"PSB\0", "%s: not a PSB" % what)
        self.version = struct.unpack_from("<H", data, 4)[0]
        _need(2 <= self.version <= 4, "%s: PSB version %d" % (what, self.version))
        (k_off, k_blob, s_off, self.s_blob, st_off, st_size, self.st_blob,
         self.root_off) = struct.unpack_from("<8I", data, 8)
        self.p = k_blob
        self.vals, self.tree, self.tails = self._uarr(), self._uarr(), self._uarr()
        self.p = s_off
        self.soffs = self._uarr()
        self.p = st_off
        self.stoffs = self._uarr()
        self.p = st_size
        self.stsizes = self._uarr()
        self._names = {}

    def _at(self, n):
        _need(0 <= self.p and self.p + n <= len(self.d), "%s: damaged (read past its end)" % self.what)
        v = self.d[self.p:self.p + n]
        self.p += n
        return v

    def _u(self, t):
        _need(13 <= t <= 16, "%s: damaged (a number of type %d)" % (self.what, t))
        return int.from_bytes(self._at(t - 12), "little")

    def _uarr(self):
        count = self._u(self._at(1)[0])
        _need(count <= 4 * MAX_ENTRIES + 4096, "%s: damaged (a list of %d)" % (self.what, count))
        t = self._at(1)[0]
        return [self._u(t) for _ in range(count)]

    def name(self, i):
        if i not in self._names:
            _need(0 <= i < len(self.tails), "%s: damaged (key %d)" % (self.what, i))
            out = bytearray()
            cur = self._node(self.tails[i])
            while cur:
                _need(len(out) < 1024, "%s: damaged (a key name loops)" % self.what)
                parent = self._node(cur)
                _need(parent < len(self.vals), "%s: damaged (key %d)" % (self.what, i))
                c = cur - self.vals[parent]
                _need(0 <= c < 256, "%s: damaged (key %d)" % (self.what, i))
                out.append(c)
                cur = parent
            self._names[i] = bytes(reversed(out)).decode("utf-8", "replace")
        return self._names[i]

    def _node(self, i):
        _need(0 <= i < len(self.tree), "%s: damaged (key tree)" % self.what)
        return self.tree[i]

    def _cstr(self, i):
        _need(0 <= i < len(self.soffs), "%s: damaged (string %d)" % (self.what, i))
        o = self.s_blob + self.soffs[i]
        end = self.d.find(b"\0", o, o + 65536)   # (a string is short: a damaged one is refused)
        _need(0 <= o < len(self.d) and end >= 0, "%s: damaged (string %d)" % (self.what, i))
        return self.d[o:end].decode("utf-8", "replace")

    def root(self):
        self.p, self._count = self.root_off, 0
        return self._val(0)

    def stream(self, i):
        _need(0 <= i < len(self.stoffs) and i < len(self.stsizes), "%s: damaged (stream %d)" % (self.what, i))
        o = self.st_blob + self.stoffs[i]
        _need(o + self.stsizes[i] <= len(self.d), "%s: damaged (stream %d)" % (self.what, i))
        return self.d[o:o + self.stsizes[i]]

    def _val(self, depth):
        _need(depth <= MAX_DEPTH, "%s: damaged (nested too deep)" % self.what)
        self._count += 1
        _need(self._count <= 8 * MAX_ENTRIES, "%s: damaged (too many values)" % self.what)
        t = self._at(1)[0]
        if t == 1:
            return None
        if t in (2, 3):
            return t == 2
        if 4 <= t <= 12:
            n = t - 4   # (4-8: 0-4 bytes, 9-12: 5-8)
            return int.from_bytes(self._at(n), "little", signed=True) if n else 0
        if 13 <= t <= 16:
            return self._u(t)
        if 21 <= t <= 24:
            return self._cstr(self._u(t - 8))
        if 25 <= t <= 28:
            return ("stream", self._u(t - 12))
        if 34 <= t <= 37:
            return ("bstream", self._u(t - 21))
        if t == 29:
            return 0.0
        if t == 30:
            return struct.unpack("<f", self._at(4))[0]
        if t == 31:
            return struct.unpack("<d", self._at(8))[0]
        if t == 32:
            offs = self._uarr()
            base, out = self.p, []
            for o in offs:
                self.p = base + o
                out.append(self._val(depth + 1))
            return out
        if t == 33:
            keys, offs = self._uarr(), self._uarr()
            _need(len(keys) == len(offs), "%s: damaged (an object)" % self.what)
            base, out = self.p, {}
            for k, o in zip(keys, offs):
                self.p = base + o
                out[self.name(k)] = self._val(depth + 1)
            return out
        raise CollectionError("%s: damaged (a value of type %d)" % (self.what, t))


# ------------------------------------------------------------------------------------------------ the seed

def _strings(exe):
    """The different C strings of a program (bytes), those nearest to its archive's names first."""
    marks = [m.start() for m in BESIDE_RE.finditer(exe)]
    first = {}
    for m in STRING_RE.finditer(exe):
        at, i = m.start(), bisect.bisect(marks, m.start())
        far = min((abs(at - k) for k in marks[max(0, i - 1):i + 1]), default=at)
        first[m.group()] = min(far, first.get(m.group(), far))
    return sorted(first, key=lambda t: (first[t], t))[:MAX_STRINGS]


def find_seed(exe, index, name):
    """(seed, key length, the index unpacked): the string of the program `exe` (bytes) that opens `index`, the .m file
    `name` (bytes); None when none does. The seed is never written down or shown."""
    if len(index) < 10:
        return None
    for text in _strings(exe):
        seed = text.decode("ascii")
        a, b = _xor(index[8:10], key_for(seed, name, 2))   # (a key's start is the same at any length)
        if a & 15 != 8 or (a << 8 | b) % 31 or b & 32:   # (not the first two bytes of a zlib stream)
            continue
        for length in KEY_LENGTHS:
            try:
                return seed, length, unpack_m(index, name, seed, length, MAX_INDEX_OUT)
            except CollectionError:
                continue
    return None


# ------------------------------------------------------------------------------------------------ the install

_found = {}   # {(the program's path, size and time, the index): (seed, key length), or None: no string fits}: in memory only
_found_lock = threading.Lock()
NOT_OPENED = ("this collection can't be opened with its own game.exe. The Castlevania Advance, Anniversary and Dominus Collections "
              "from Steam can be read: if it is one of these, let Steam repair it (Properties, Installed Files, Verify "
              "integrity of game files) and try again")


def is_collection(path):
    """True when path is a program with windata/alldata.psb.m and alldata.bin beside it (an M2 collection's game.exe;
    which one, and whether it is one at all, Collection says)."""
    w = os.path.join(os.path.dirname(os.path.abspath(path)), "windata")
    return path.lower().endswith(".exe") and os.path.isfile(os.path.join(w, "alldata.psb.m")) and \
        os.path.isfile(os.path.join(w, "alldata.bin"))


class Member:
    """A game in a collection: kind (gba-rom, nes-rom, nds-rom), name (its file there), label, code (a GBA ROM's
    header game code, a DS game's; "" for an NES ROM: its body tells), read() its bytes (a ROM)."""

    def __init__(self, coll, kind, name, label, code=""):
        self.coll, self.kind, self.name, self.label, self.code = coll, kind, name, label, code

    def read(self):
        return self.coll.read(self.name)


class Collection:
    """An M2 Castlevania collection's install, from its game.exe: name, entries {name: (offset, size)}, members()."""

    def __init__(self, exe):
        _need(is_collection(exe), "not a Castlevania collection's game.exe (no windata\\alldata.psb.m and "
                                  "alldata.bin beside it)")
        self.folder = os.path.join(os.path.dirname(os.path.abspath(exe)), "windata")
        p = os.path.join(self.folder, "alldata.psb.m")
        _need(os.path.getsize(p) <= MAX_INDEX, "alldata.psb.m is too large to be a collection's index")
        with open(p, "rb") as f:
            data = f.read()
        magic, size = struct.unpack_from("<Ii", data, 0) if len(data) >= 10 else (0, 0)
        _need(magic == MDF and 0 <= size <= MAX_INDEX_OUT, "alldata.psb.m is not a collection's index, or is damaged")
        index = self._open(os.path.abspath(exe), p, data)
        root = Psb(index, "alldata.psb.m").root()
        _need(isinstance(root, dict) and root.get("id") == "archive" and isinstance(root.get("file_info"), dict),
              "alldata.psb.m is not an archive index")
        self.bin_size = os.path.getsize(os.path.join(self.folder, "alldata.bin"))
        self.entries = {}
        for k, v in root["file_info"].items():
            _need(len(self.entries) < MAX_ENTRIES, "alldata.psb.m lists more than %d files" % MAX_ENTRIES)
            if isinstance(v, list) and len(v) == 2 and all(isinstance(x, int) and not isinstance(x, bool) for x in v) \
                    and v[0] >= 0 and 0 <= v[1] and v[0] + v[1] <= self.bin_size:
                self.entries[k.replace("\\", "/").lower()] = (v[0], v[1])
        self._members = self._find_members()
        kinds = {m.kind for m in self._members}
        self.name = ("Castlevania Dominus Collection" if "nds-rom" in kinds else
                     "Castlevania Advance Collection" if "gba-rom" in kinds else
                     "Castlevania Anniversary Collection" if "nes-rom" in kinds else "a Castlevania collection")

    def _open(self, exe, p, data):
        """The index `data` (of the file p) unpacked with the seed found in the program exe, or in the game.exe beside
        it (another program of the folder was picked); sets seed and key_len."""
        beside = os.path.join(os.path.dirname(exe), EXE)
        for q in (exe,) if os.path.basename(exe).lower() == EXE else (exe, beside):
            try:
                s = os.stat(q)
                key = (q, s.st_size, s.st_mtime_ns, data)
                with _found_lock:   # (one search at a time: a second reader takes the first one's answer)
                    if key not in _found and s.st_size <= MAX_EXE:
                        with open(q, "rb") as f:
                            got = find_seed(f.read(MAX_EXE), data, os.path.basename(p))
                        if len(_found) >= 8:   # (three collections: more only when files change)
                            _found.clear()
                        _found[key] = got and got[:2]
                    known = _found.get(key)
                if known:
                    self.seed, self.key_len = known
                    return unpack_m(data, os.path.basename(p), self.seed, self.key_len, MAX_INDEX_OUT)
            except OSError:   # (gone, or it can't be read)
                continue
        raise CollectionError(NOT_OPENED)

    def raw(self, name, limit=MAX_MEMBER):
        """An entry's bytes as stored in alldata.bin."""
        off, size = self.entries[name]
        _need(size <= limit, "%s is larger than %d MB" % (name, limit >> 20))
        with open(os.path.join(self.folder, "alldata.bin"), "rb") as f:
            f.seek(off)
            data = f.read(size)
        _need(len(data) == size, "alldata.bin ends inside %s" % name)
        return data

    def read(self, name, head=None):
        """An entry's contents: a .m file unpacked, any other as stored."""
        data = self.raw(name)
        return unpack_m(data, name, self.seed, self.key_len, MAX_MEMBER, head) if name.endswith(".m") else data

    def _find_members(self):
        out = []
        for name in sorted(self.entries):
            m = GBA_RE.match(name)
            if m:
                game = ("Circle of the Moon", "Harmony of Dissonance", "Aria of Sorrow")[int(m.group(1)) - 1]
                out.append(Member(self, "gba-rom", name, "%s (%s)" % (game, REGIONS[m.group(3)])))
            elif NES_RE.match(name):
                out.append(Member(self, "nes-rom", name, name.rsplit("/", 1)[-1][:-2]))
        for dra, (code, title) in sorted(DS_GAMES.items()):
            if "%s/data/files.bin" % dra in self.entries and "%s/data/files_info.psb" % dra in self.entries:
                out.append(Member(self, "nds-rom", dra, title, code))
        return out

    def members(self, kind):
        """The games of one dump kind the collection holds (a GBA ROM's code read from its header)."""
        out = [m for m in self._members if m.kind == kind]
        for m in out:
            if kind == "gba-rom" and not m.code:
                try:   # (a damaged game: no code, so it is tried, and skipped, with the others)
                    h = self.read(m.name, head=0xC0)
                except CollectionError:
                    h = b""
                m.code = h[0xAC:0xB0].decode("ascii", "replace") if len(h) >= 0xB0 else ""
        return out

    error = CollectionError

    def ds_palettes(self, dra):
        """[(name, offset, the stream)] of a Dominus game's palette lists (bindata.psb's drgraph_palette)."""
        p = Psb(self.read("%s/data/bindata.psb" % dra), dra + "/data/bindata.psb")
        root = p.root()
        ref = root.get("drgraph_palette") if isinstance(root, dict) else None
        _need(isinstance(ref, tuple) and ref[0] == "stream", "%s/data/bindata.psb: no palette lists" % dra)
        data = p.stream(ref[1])
        names = (root.get("name_list") or {}).get("drgraph_palette_list") if isinstance(root.get("name_list"), dict) \
            else None
        _need(len(data) >= 8, "%s: damaged palette lists" % dra)
        n = struct.unpack_from("<I", data, 0)[0]
        _need(n <= MAX_ENTRIES and 8 + 8 * n <= len(data), "%s: damaged palette lists" % dra)
        out = []
        for i in range(n):
            at = struct.unpack_from("<I", data, 12 + 8 * i)[0]
            _need(8 + 8 * n <= at < len(data), "%s: damaged palette lists" % dra)
            name = names[i] if isinstance(names, list) and i < len(names) and isinstance(names[i], str) else str(i)
            out.append((name, at, data))
        return out

    def ds_files(self, dra):
        """{path in lower case: (offset in alldata.bin, size)} of a Dominus game's NitroFS files."""
        info = Psb(self.read("%s/data/files_info.psb" % dra), dra + "/data/files_info.psb").root()
        lst = info.get("list") if isinstance(info, dict) else None
        _need(isinstance(lst, list) and len(lst) <= MAX_ENTRIES, "%s/data/files_info.psb: no file list" % dra)
        base, total = self.entries["%s/data/files.bin" % dra]
        out = {}
        for e in lst:
            _need(isinstance(e, dict) and isinstance(e.get("path"), str) and isinstance(e.get("offset"), int) and
                  isinstance(e.get("bytes"), int) and 0 <= e["offset"] and 0 <= e["bytes"] and
                  e["offset"] + e["bytes"] <= total, "%s/data/files_info.psb: damaged entry" % dra)
            out[e["path"].replace("\\", "/").strip("/").lower()] = (base + e["offset"], e["bytes"])
        # the sound archives beside files.bin, at the cartridge's paths (the latest replace_<date> as sound_data.sdat)
        latest = -1
        for name in sorted(self.entries):
            m = DS_SDAT_RE.match(name)
            if not m or m.group(1) != dra:
                continue
            stem = m.group(2)
            r = re.match(r"sound_data_%s_replace_([0-9]{1,8})\Z" % dra, stem)
            path = DS_SDAT_FOLDER[dra] + ("sound_data" if r else stem) + ".sdat"
            if r:   # (the latest date wins)
                if int(r.group(1)) > latest:
                    latest = int(r.group(1))
                    out[path] = self.entries[name]
            elif path not in out:   # (another .sdat in files.bin is kept)
                out[path] = self.entries[name]
        return out
