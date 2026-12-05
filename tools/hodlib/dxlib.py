"""DxLib games on the PC: the player's own install of a game made with DxLib (Rosenkreuzstilette and Rosenkreuzstilette
Freudenstachel, Steam), read as a ROM-art source (docs/research/ROM_ART_RECIPES.md 15).

Only reads: nothing in the game's folder is changed or run, and every size and offset read from a file is checked
before it is used (the files are untrusted input).

The folder: the player picks the game's program (rks.exe, rksf.exe) and its folder is the dump (dumps.open_dump kind
"dxlib-game"). A path names a file under it with "/" ("rks.exe", "data/scenario.dat"), and goes on into a DxLib
archive the way the game sees it: "data/graphic/player.dat/player00.bmp" is player00.bmp inside data/graphic/player.dat
(names inside an archive match without case, as DxLib's do).

The archive (DxLib's .dxa, versions 1 to 5; the games name theirs .dat): every byte XORed with a 12-byte key at its
file offset mod 12 (the key comes from the game's password; here it is worked out from each archive's own header,
whose layout is known: 'DX', the version, the header block's size and place, which ends the file). The header:
  0 'DX', 2 u16 version, 4 u32 header block size, 8 u32 data start, 12 u32 header block offset (the block is at the
  end of the file), 16 u32 file table offset, 20 u32 directory table offset (both inside the block); versions 4 and 5 add a
  u32 code page at 24 (932: Shift-JIS), so their data starts at 28.
The block: the name table (u16 length in 4-byte units, u16 check, the name in capitals, then as written, NUL-padded,
cp932), the file table (44 bytes a file: u32 name offset, u32 attributes (0x10 a folder), three u64 times, u32 data
offset (a folder: its directory entry), u32 size, u32 packed size or 0xFFFFFFFF when stored) and the directory table
(16 bytes: u32 own file entry, u32 parent's directory entry, u32 file count, u32 first file entry). A packed file is
DxLib's LZ (decode below: u32 size, u32 packed size, a key byte; the key byte starts a copy of 4 or more bytes from up
to 16 MB back). Version 6 and later (64-bit tables, another key schedule) is not read.

The art: 24-bit .bmp sheets of equal cells on black (DxLib's default transparent colour). Sheet below cuts a cell
and turns it into HoD's 4-bit form: black is transparent, every other colour is reduced to 5 bits a channel and then to
15 colours with Pillow's median cut (no dithering), either one palette for the whole sheet or one per cell.
"""
import io
import os
import re
import struct

from .dumps import DumpError

MAX_FILE = 64 << 20          # (a file read out of an archive or the folder: as dumps.MAX_FILE)
MAX_ENTRIES = 20000          # (files and folders in one archive)
MAX_HEAD = 16 << 20          # (an archive's header block)
MAX_DEPTH = 16
MAX_SHEET = 4096             # (a sheet's side in pixels)
MAX_CELL = 512
MAX_PIXELS = 4 << 20       # (a sheet's pixels: Sheet and picture_rgba keep them as Python lists)
KEY_LEN = 12
PATH_RE = re.compile(r"[A-Za-z0-9_.\-]{1,64}(/[A-Za-z0-9_.\-]{1,64}){0,15}\Z")
# (the programs this reader knows by name, for the loader's message; any other DxLib game's folder reads the same way)
GAMES = {"rks.exe": "Rosenkreuzstilette (Steam)", "rksf.exe": "Rosenkreuzstilette Freudenstachel (Steam)"}


class DxlibError(DumpError):
    """A DumpError: the loader's resources step treats a missing or damaged file in a game's folder as it does on
    a disc (the next accept entry is tried; the message names the dump)."""


def _need(cond, what):
    if not cond:
        raise DxlibError(what)


def xor(data, key, pos):
    """data XORed with the key from file offset pos."""
    k = key[pos % KEY_LEN:] + key[:pos % KEY_LEN]
    n = len(data)
    full = (k * (n // KEY_LEN + 1))[:n]
    return (int.from_bytes(data, "little") ^ int.from_bytes(full, "little")).to_bytes(n, "little")


def find_key(head, size, read=None):
    """The 12-byte key of an archive whose first 28 bytes are head and whose length is size: from the known header
    (version 1-5, data start 24 or 28, the header block ending the file) and, with read(offset, n), its root folder's
    directory entry (own entry 0, no parent: 0xFFFFFFFF), which tells the version byte apart; None when none fits."""
    if len(head) < 28:
        return None
    for key in _keys(head, size):
        if read is None:
            return key
        h = xor(head[:24], key, 0)
        _v, hs, _ds, nt, ft, dt = struct.unpack_from("<HIIIII", h, 2)
        if dt + 16 > hs or ft + 44 > hs or hs > MAX_HEAD:
            continue
        block = xor(read(nt, hs), key, nt)
        own, parent, count, first = struct.unpack_from("<IIII", block, dt)
        if own != 0 or parent != 0xFFFFFFFF or not count or ft + first + 44 > hs:
            continue
        name_at = struct.unpack_from("<I", block, ft + first)[0]   # (the first file's name: kept in capitals, then as
        if name_at + 4 > hs:                                         # written; the two agree only under the right key)
            continue
        n = struct.unpack_from("<H", block, name_at)[0]
        caps, raw = block[name_at + 4:name_at + 4 + 4 * n], block[name_at + 4 + 4 * n:name_at + 4 + 8 * n]
        if n and len(raw) == 4 * n and raw.split(b"\0")[0] and caps.split(b"\0")[0] == raw.split(b"\0")[0].upper():
            return key
    return None


def _keys(head, size):
    """Keys the header allows, one per version guess (find_key picks the one whose tables read)."""
    for ver in (3, 4, 5, 2, 1):
        start = 28 if ver >= 4 else 24   # (version 4 on adds a u32 code page at 24)
        plain = b"DX" + struct.pack("<H", ver)
        k = [None] * KEY_LEN
        for i, b in enumerate(plain + b"\0\0\0\0" + struct.pack("<I", start)):
            if i >= 4 and i < 8:
                continue
            k[i] = head[i] ^ b
        name_tab = struct.unpack_from("<I", bytes(head[12 + i] ^ k[i] for i in range(4)))[0]
        if not start <= name_tab < size:
            continue
        hsize = struct.pack("<I", size - name_tab)
        for i in range(4):
            k[4 + i] = head[4 + i] ^ hsize[i]
        key = bytes(k)
        h = xor(head[:24], key, 0)
        _v, hs, ds, nt, ft, dt = struct.unpack_from("<HIIIII", h, 2)
        if h[:2] == b"DX" and ds == start and nt + hs == size and ft < hs and dt < hs:
            yield key


def decode(src, limit=MAX_FILE):
    """DxLib's LZ (DXA_Decode) of src (its 9-byte head included)."""
    _need(len(src) >= 9, "a packed file shorter than its head")
    size, psize = struct.unpack_from("<II", src, 0)
    _need(size <= limit, "a packed file unpacks to more than %d MB" % (limit >> 20))
    _need(9 <= psize <= len(src), "a packed file's size is outside it")
    code = src[8]
    out = bytearray()
    i = 9
    while i < psize:
        b = src[i]
        if b != code:
            out.append(b)
            i += 1
            continue
        _need(i + 1 < psize, "a packed file ends inside a copy")
        c = src[i + 1]
        if c == code:
            out.append(code)
            i += 2
            continue
        if c > code:
            c -= 1
        i += 2
        length = c >> 3
        if c & 4:
            _need(i < psize, "a packed file ends inside a copy")
            length |= src[i] << 5
            i += 1
        length += 4
        n = (c & 3) + 1
        _need(i + n <= psize, "a packed file ends inside a copy")
        back = int.from_bytes(src[i:i + n], "little") + 1
        i += n
        _need(back <= len(out), "a packed file copies from before its start")
        _need(len(out) + length <= size, "a packed file unpacks past its size")
        if back >= length:
            out += out[-back:len(out) - back + length]
        else:
            for _ in range(length):
                out.append(out[-back])
    _need(len(out) == size, "a packed file unpacks to %d bytes, not %d" % (len(out), size))
    return bytes(out)


class Archive:
    """A DxLib archive read through read(offset, size) of a file of `size` bytes; .files {UPPER PATH: entry}."""

    def __init__(self, read, size, name="the archive"):
        self.read_at, self.size, self.name = read, size, name
        _need(size >= 28, "%s is too small for a DxLib archive" % name)
        head = read(0, 28)
        self.key = find_key(head, size, read)
        if self.key is None:
            plain = head[:2]
            raise DxlibError("%s is not a DxLib archive this reader knows (version 1 to 5)%s" % (
                name, " (a version 6 or later one?)" if plain == b"DX" else ""))
        h = xor(head, self.key, 0)
        self.version, hs, self.data_start, nt, ft, dt = struct.unpack_from("<HIIIII", h, 2)
        _need(hs <= MAX_HEAD, "%s: its header block is over %d MB" % (name, MAX_HEAD >> 20))
        self.head = xor(read(nt, hs), self.key, nt)
        self.file_tab, self.dir_tab = ft, dt
        self.files = {}
        self._count = 0
        self._walk(0, "", 0)

    def _u32s(self, at, n):
        _need(0 <= at and at + 4 * n <= len(self.head), "%s: a table entry outside its header" % self.name)
        return struct.unpack_from("<%dI" % n, self.head, at)

    def _name(self, at):
        _need(0 <= at and at + 4 <= len(self.head), "%s: a name outside its header" % self.name)
        n = struct.unpack_from("<H", self.head, at)[0]
        raw = self.head[at + 4 + 4 * n:at + 4 + 8 * n]
        _need(len(raw) == 4 * n, "%s: a name outside its header" % self.name)
        try:
            return raw.split(b"\0")[0].decode("cp932")
        except UnicodeDecodeError:
            raise DxlibError("%s: a name that is not cp932" % self.name) from None

    def _walk(self, dir_at, prefix, depth):
        _need(depth <= MAX_DEPTH, "%s: folders nested too deep" % self.name)
        _own, _parent, count, first = self._u32s(self.dir_tab + dir_at, 4)
        _need(count <= MAX_ENTRIES, "%s: a folder with too many files" % self.name)
        for k in range(count):
            self._count += 1
            _need(self._count <= MAX_ENTRIES, "%s: too many files" % self.name)
            at = self.file_tab + first + 44 * k
            name_at, attr = self._u32s(at, 2)
            data_at, size, psize = self._u32s(at + 32, 3)
            nm = self._name(name_at)
            _need(nm and "/" not in nm and "\\" not in nm and nm not in (".", ".."), "%s: a bad name" % self.name)
            if attr & 0x10:
                _need(data_at != dir_at, "%s: a folder that holds itself" % self.name)
                self._walk(data_at, prefix + nm + "/", depth + 1)
            else:
                self.files[(prefix + nm).upper()] = (prefix + nm, data_at, size, psize)

    def read(self, path):
        e = self.files.get(path.upper())
        if e is None:
            raise DxlibError("%s is not in %s" % (path, self.name))
        _name, at, size, psize = e
        _need(size <= MAX_FILE, "%s in %s is larger than %d MB" % (path, self.name, MAX_FILE >> 20))
        pos = self.data_start + at
        n = size if psize == 0xFFFFFFFF else psize
        _need(n <= MAX_FILE + 16, "%s in %s is larger than %d MB packed" % (path, self.name, MAX_FILE >> 20))
        _need(pos + n <= self.size, "%s in %s runs past the archive" % (path, self.name))
        raw = xor(self.read_at(pos, n), self.key, pos)
        return raw if psize == 0xFFFFFFFF else decode(raw)


class Game:
    """The install folder of a DxLib game, from its program's path (dumps.open_dump kind "dxlib-game")."""
    kind = "dxlib-game"
    codeless = True    # (no game code: a release is told by its files' sha256, resources.py)

    def __init__(self, exe):
        _need(os.path.isfile(exe), "there is no file there")
        _need(exe.lower().endswith(".exe"), "choose the game's program (its .exe) in the game's folder")
        self.folder = os.path.dirname(os.path.abspath(exe))
        self.exe = os.path.basename(exe)
        _need(os.path.isdir(os.path.join(self.folder, "data")), "%s's folder has no data folder: not a DxLib game's "
              "install (choose the .exe next to its data folder)" % self.exe)
        game = GAMES.get(self.exe.lower())
        self.ident = {"exe": self.exe.lower()}
        self.label = "%s (%s)" % (game, self.exe) if game else "a DxLib game's folder (%s)" % self.exe
        self.size = 0
        self._archives = {}

    def close(self):
        for f, _a in self._archives.values():
            f.close()
        self._archives = {}

    def _disk(self, parts):
        p = os.path.join(self.folder, *parts)
        real, base = os.path.realpath(p), os.path.realpath(self.folder)
        try:
            inside = os.path.commonpath([real, base]) == base
        except ValueError:   # (a link to another drive)
            inside = False
        _need(inside, "a path leaves the game's folder")
        return p

    def _archive(self, rel, path):
        if rel not in self._archives:
            try:
                f = open(path, "rb")
            except OSError as e:
                raise DxlibError("%s cannot be read (%s)" % (rel, e.strerror or e)) from None
            size = os.fstat(f.fileno()).st_size

            def read(off, n, f=f, size=size):
                _need(0 <= off and off + n <= size, "a read past the end of %s" % rel)
                f.seek(off)
                return f.read(n)
            try:
                self._archives[rel] = (f, Archive(read, size, rel))
            except BaseException:
                f.close()
                raise
        return self._archives[rel][1]

    def read_file(self, path):
        _need(isinstance(path, str) and PATH_RE.match(path) and not any(x in (".", "..") for x in path.split("/")),
              "%r is not a path in the game's folder" % (path,))
        parts = path.split("/")
        for k in range(1, len(parts) + 1):
            p = self._disk(parts[:k])
            if os.path.isdir(p):
                continue
            if not os.path.isfile(p):
                break
            if k == len(parts):
                _need(os.path.getsize(p) <= MAX_FILE, "%s is larger than %d MB" % (path, MAX_FILE >> 20))
                try:
                    with open(p, "rb") as f:
                        return f.read()
                except OSError as e:
                    raise DxlibError("%s cannot be read (%s)" % (path, e.strerror or e)) from None
            return self._archive("/".join(parts[:k]), p).read("/".join(parts[k:]))
        raise DxlibError("%s is not in the game's folder" % path)

    def read_range(self, offset, size):
        raise DxlibError("a game's folder is read by file paths, not ranges")

    def listing(self, folder=""):
        """{name: {dir, size}} of a folder (or an archive's files, by their paths inside it)."""
        parts = [x for x in folder.split("/") if x]
        p = self._disk(parts) if parts else self.folder
        _need(os.path.exists(p), "%s is not in the game's folder" % folder)
        if os.path.isdir(p):
            return {n: {"dir": os.path.isdir(os.path.join(p, n)),
                        "size": 0 if os.path.isdir(os.path.join(p, n)) else os.path.getsize(os.path.join(p, n))}
                    for n in sorted(os.listdir(p))}
        a = self._archive("/".join(parts), p)
        return {n: {"dir": False, "size": s} for n, _at, s, _ps in a.files.values()}


# ------------------------------------------------------------------------------------------------ the sheets

ORIGINS = ("bottom-center", "center", "top-left")


def _image(data, what):
    from PIL import Image
    try:
        im = Image.open(io.BytesIO(data))
        _need(im.format == "BMP", "%s is not a .bmp" % what)
        w, h = im.size
        _need(1 <= w <= MAX_SHEET and 1 <= h <= MAX_SHEET and w * h <= MAX_PIXELS, "%s is %dx%d: over %d a side or %d "
              "pixels" % (what, w, h, MAX_SHEET, MAX_PIXELS))
        return im.convert("RGB")
    except DxlibError:
        raise
    except Exception as e:  # noqa: BLE001  (Pillow raises many kinds for a damaged file: DecompressionBombError too)
        raise DxlibError("%s: not a picture this reader can open (%s)" % (what, e)) from None


def picture_rgba(data, rect, what="the picture", key=(0, 0, 0)):
    """The pixels of rect [x, y, w, h] of a .bmp as (r, g, b, a) of 8 bits, the colour key transparent (an icon)."""
    im = _image(data, what)
    x, y, w, h = rect
    _need(0 <= x and 0 <= y and w > 0 and h > 0 and x + w <= im.size[0] and y + h <= im.size[1],
          "%s is %dx%d: [%d, %d, %d, %d] is outside it" % (what, im.size[0], im.size[1], x, y, w, h))
    rgb = im.crop((x, y, x + w, y + h)).tobytes()
    key = tuple(key)
    return [(0, 0, 0, 0) if tuple(rgb[i:i + 3]) == key else tuple(rgb[i:i + 3]) + (255,) for i in range(0, len(rgb), 3)]


def _five(rgb):
    return tuple(c >> 3 for c in rgb)


def quantize5(pixels, colours=15):
    """`colours` (or fewer) 5-bit colours for these pixels (5-bit (r, g, b) or None: transparent), by median cut
    without dithering (also inti.py's)."""
    from PIL import Image
    opaque = [p for p in pixels if p is not None]
    if not opaque:
        return [(0, 0, 0)]
    distinct = sorted(set(opaque))
    if len(distinct) <= colours:
        return distinct
    strip = Image.new("RGB", (len(opaque), 1))
    strip.putdata([tuple(c << 3 for c in p) for p in opaque])
    q = strip.quantize(colors=colours, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    pal = q.getpalette()[:3 * colours]
    cols = sorted({_five(pal[i:i + 3]) for i in range(0, len(pal), 3)})
    return cols[:colours]


def nearest_index(cols):
    """index(c) -> 1 + the nearest of cols to the 5-bit colour c (ties: the first), remembered."""
    near = {}

    def index(c):
        if c not in near:
            near[c] = 1 + min(range(len(cols)), key=lambda k: (sum((a - b) ** 2 for a, b in zip(c, cols[k])), k))
        return near[c]
    return index


class Sheet:
    """A .bmp sheet of equal cells (cell w x h, counted left to right, top to bottom) on the transparent colour key.
    frame(n) -> (x, y, w, h, px): the cell's pixels as 0 (transparent) or 1-15, the origin at `origin` of the cell
    (bottom-center: its bottom middle; [x, y]: that pixel), trimmed to what is drawn; palette(i) -> 16 (r, g, b) of
    5 bits (index 0 unused: transparent): "sheet" one palette (i 0) from every cell, "cell" palette i from cell i."""

    def __init__(self, data, cell, what="the sheet", key=(0, 0, 0), origin="bottom-center", palette="sheet",
                 colours=15):
        self.what = what
        im = _image(data, what)
        self.w, self.h = im.size
        cw, ch = cell
        _need(1 <= cw <= MAX_CELL and 1 <= ch <= MAX_CELL, "%s: a cell is 1 to %d a side" % (what, MAX_CELL))
        _need(self.w % cw == 0 and self.h % ch == 0, "%s is %dx%d: not whole %dx%d cells" % (what, self.w, self.h, cw, ch))
        self.cw, self.ch, self.cols = cw, ch, self.w // cw
        self.count = self.cols * (self.h // ch)
        self.key, self.origin, self.mode, self.colours = tuple(key), origin, palette, colours
        self.rgb = im.tobytes()
        self._pal = {}

    def _cell_rgb(self, n):
        _need(0 <= n < self.count, "%s has cells 0 to %d, not %d" % (self.what, self.count - 1, n))
        x0, y0 = (n % self.cols) * self.cw, (n // self.cols) * self.ch
        out = []
        for y in range(y0, y0 + self.ch):
            row = self.rgb[3 * (y * self.w + x0):3 * (y * self.w + x0 + self.cw)]
            out += [None if tuple(row[i:i + 3]) == self.key else _five(row[i:i + 3]) for i in range(0, len(row), 3)]
        return out

    def _quantize(self, pixels):
        return quantize5(pixels, self.colours)

    def palette5(self, i):
        """The palette's colours (up to 15, 5 bits a channel): index i of the mode."""
        if self.mode == "sheet":
            _need(i == 0, "%s: one palette for the sheet (index 0)" % self.what)
        if i not in self._pal:
            if self.mode == "sheet":
                px = []
                for n in range(self.count):
                    px += self._cell_rgb(n)
            else:
                px = self._cell_rgb(i)
            self._pal[i] = self._quantize(px)
        return self._pal[i]

    def palette(self, i):
        cols = self.palette5(i)
        return [(0, 0, 0)] + list(cols) + [(0, 0, 0)] * (15 - len(cols))

    def frame(self, n):
        px = self._cell_rgb(n)
        index = nearest_index(self.palette5(0 if self.mode == "sheet" else n))
        idx = [0 if c is None else index(c) for c in px]
        cw, ch = self.cw, self.ch
        if isinstance(self.origin, (list, tuple)):
            ax, ay = self.origin
        else:
            ax, ay = {"bottom-center": (cw // 2, ch), "center": (cw // 2, ch // 2), "top-left": (0, 0)}[self.origin]
        rows = [y for y in range(ch) if any(idx[y * cw:(y + 1) * cw])]
        if not rows:
            return (0, 0, 0, 0, [])
        xs = [x for x in range(cw) if any(idx[y * cw + x] for y in rows)]
        x0, x1, y0, y1 = xs[0], xs[-1] + 1, rows[0], rows[-1] + 1
        w, h = x1 - x0, y1 - y0
        return (x0 - ax, y0 - ay, w, h, [idx[y * cw + x] for y in range(y0, y1) for x in range(x0, x1)])
