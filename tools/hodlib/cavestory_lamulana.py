"""PC games whose art is plain picture files: the player's own install of Cave Story+ or La-Mulana (Steam), read as a
ROM-art source (docs/research/ROM_ART_RECIPES.md 18).

Only reads: nothing in the game's folder is changed or run, and every size and offset read from a file is checked
before it is used (the files are untrusted input).

The folder: the player picks the game's program (CaveStory+.exe, LaMulanaWin.exe) and its folder is the dump
(dumps.open_dump kind "png-game"). A path names a plain file under it with "/" ("data/MyChar/MyChar01.1.png"); there
are no archives. There is no game code: a release is told by its files' sha256 (resources.py), as a PC-98 disk's.
La-Mulana 2 (LaMulana2.exe) is a Unity game: its art is inside Unity asset files, which this reader does not open; the
folder is refused with a message naming the source that reads it (pc-game, hodlib/pcgames.py, LAMULANA2-STEAM).

The art:
  Cave Story+: 32-bit RGBA .png sheets. A name's ".0" before ".png" marks the 1x art (16-pixel cells, the original's
  size, e.g. Graphic/Classic/data/ArmsImage.0.png and MyChar17.0.png to MyChar32.0.png), ".1" the 2x art (32-pixel
  cells: data/MyChar/MyChar01.1.png, Quote, 13 columns by 4 rows of 32x32 at the top of a 432x256 sheet). Pixels whose
  alpha is below 128 are transparent (the sheets hold soft half-transparent shadows under the cells).
  La-Mulana: 1024x1024 RGBA .png pages (data/graphics/00/00prof.png: Lemeza) and data/anime/*.mdd files, which list a
  page's rects (MDD below; player_body.mdd lists Lemeza's 160 body rects on 00prof.png, most 40x48).

MDD (La-Mulana's sprite list, big-endian): u8 rect count n, then n rects of 9 bytes: u16 x, u16 y, u16 w, u16 h, u8
(0 in every file seen); then the animations, which place rects by number with offsets (u8 count first; their layout
is not worked out or read here). A rect's page is not in the file: the recipe names the .png.

Sounds (romsound.py formats png-game-wav, png-game-ogg): the effects are plain RIFF WAVE files (Cave Story+
data/Sound/<n>.wav, 8-bit mono 22,050 Hz mostly; La-Mulana data/sound/se<nn>.wav, 16-bit mono 24,000 Hz), read by
romsound.wav_pcm; the music is Ogg Vorbis (Cave Story+ data/Music/Soundtrack/<set>/<song>.ogg, La-Mulana
data/music/<nn>/<nn>.ogg), decoded by ffmpeg in ogg_wav below. Cave Story+'s Organya .org songs are not read (the
wave table they play needs is not a file of the install).

Sheet below cuts rects out of a page and turns them into HoD's 4-bit form: transparent pixels (alpha below 128, or the
colour key) are 0, every other colour is reduced to 5 bits a channel and then to 15 colours with Pillow's median cut
(no dithering), one palette for the sheet or one per rect, as hodlib/dxlib.Sheet does for .bmp sheets.
"""
import io
import os
import re
import struct

from .dumps import DumpError

MAX_FILE = 64 << 20          # (a file read out of the folder: as dumps.MAX_FILE)
MAX_SHEET = 4096             # (a page's side in pixels)
MAX_CELL = 512               # (a cell's or rect's side)
MAX_PIXELS = 4 << 20         # (a page's pixels: Sheet and picture_rgba keep them as Python lists)
MAX_RECTS = 256              # (a recipe's own rects; an .mdd's count is one byte)
MAX_GRID = 4096              # (a grid's cells)
ALPHA = 128                  # (alpha below this: transparent)
PATH_RE = re.compile(r"[A-Za-z0-9_.\-]{1,64}(/[A-Za-z0-9_.\-]{1,64}){0,15}\Z")
ORIGINS = ("bottom-center", "center", "top-left")

# (program, lower case -> the game and the name recipes use for it; La-Mulana 2 is named so its folder gets a clear
# message: a Unity game, read by a pc-game source)
GAMES = {"cavestory+.exe": ("Cave Story+ (Steam)", "CSPLUS-STEAM"),
         "lamulanawin.exe": ("La-Mulana (Steam)", "LAMULANA-STEAM")}
UNITY = {"lamulana2.exe": "La-Mulana 2"}


class PngGameError(DumpError):
    """A PC game's folder, page or sprite list that cannot be read as asked."""


def _need(cond, what):
    if not cond:
        raise PngGameError(what)


def good_path(path):
    """A path in the game's folder as recipes name it: parts of letters, digits, _ . -, none of them . or .. (a
    resources block's paths have no + either: Cave Story+'s program is not named, its sheets are)"""
    return isinstance(path, str) and bool(PATH_RE.match(path)) and not any(x in (".", "..") for x in path.split("/"))


class Game:
    """The install folder of a PC game, from its program's path (dumps.open_dump kind "png-game")."""
    kind = "png-game"
    codeless = True    # (no game code: a release is told by its files' sha256, resources.py)

    def __init__(self, exe):
        _need(os.path.isfile(exe), "there is no file there")
        _need(exe.lower().endswith(".exe"), "choose the game's program (its .exe) in the game's folder")
        self.folder = os.path.dirname(os.path.abspath(exe))
        self.exe = os.path.basename(exe)
        low = self.exe.lower()
        _need(low not in UNITY, "%s is a Unity game: its pictures are inside Unity asset files, which a pc-game "
              "source reads (game LAMULANA2-STEAM), not this one" % UNITY.get(low, ""))
        _need(os.path.isdir(os.path.join(self.folder, "data")), "%s's folder has no data folder: not the install of a "
              "game this source reads (choose the .exe next to its data folder)" % self.exe)
        game = GAMES.get(low)
        self.ident = {"exe": low}
        self.label = "%s (%s)" % (game[0], self.exe) if game else "a PC game's folder (%s)" % self.exe
        self.size = 0

    def close(self):
        pass

    def _disk(self, parts):
        p = os.path.join(self.folder, *parts)
        real, base = os.path.realpath(p), os.path.realpath(self.folder)
        try:
            inside = os.path.commonpath([real, base]) == base
        except ValueError:   # (a link to another drive)
            inside = False
        _need(inside, "a path leaves the game's folder")
        return p

    def read_file(self, path):
        _need(good_path(path), "%r is not a path in the game's folder" % (path,))
        p = self._disk(path.split("/"))
        _need(os.path.isfile(p), "%s is not in the game's folder" % path)
        _need(os.path.getsize(p) <= MAX_FILE, "%s is larger than %d MB" % (path, MAX_FILE >> 20))
        try:
            with open(p, "rb") as f:
                return f.read()
        except OSError as e:
            raise PngGameError("%s cannot be read (%s)" % (path, e.strerror or e)) from None

    def read_range(self, offset, size):
        raise PngGameError("a game's folder is read by file paths, not ranges")

    def listing(self, folder=""):
        """{name: {dir, size}} of a folder of the game's."""
        parts = [x for x in folder.split("/") if x]
        p = self._disk(parts) if parts else self.folder
        _need(os.path.isdir(p), "%s is not a folder in the game's folder" % folder)
        return {n: {"dir": os.path.isdir(os.path.join(p, n)),
                    "size": 0 if os.path.isdir(os.path.join(p, n)) else os.path.getsize(os.path.join(p, n))}
                for n in sorted(os.listdir(p))}


# ------------------------------------------------------------------------------------------------ the sprite list

def mdd_rects(data, what="the .mdd"):
    """La-Mulana's .mdd: its rects [x, y, w, h], in file order (the animations after them are not read)."""
    _need(isinstance(data, (bytes, bytearray)) and len(data) >= 1, "%s is empty" % what)
    n = data[0]
    _need(1 + 9 * n <= len(data), "%s: %d rects need %d bytes, the file has %d" % (what, n, 1 + 9 * n, len(data)))
    out = []
    for k in range(n):
        x, y, w, h, _z = struct.unpack_from(">4HB", data, 1 + 9 * k)
        out.append([x, y, w, h])
    return out


# ------------------------------------------------------------------------------------------------ the pages

def _image(data, what):
    from PIL import Image
    try:
        im = Image.open(io.BytesIO(data))
        _need(im.format == "PNG", "%s is not a .png" % what)
        w, h = im.size
        _need(1 <= w <= MAX_SHEET and 1 <= h <= MAX_SHEET and w * h <= MAX_PIXELS, "%s is %dx%d: over %d a side or %d "
              "pixels" % (what, w, h, MAX_SHEET, MAX_PIXELS))
        return im.convert("RGBA")
    except PngGameError:
        raise
    except Exception as e:  # noqa: BLE001  (Pillow raises many kinds for a damaged file: DecompressionBombError too)
        raise PngGameError("%s: not a picture this reader can open (%s)" % (what, e)) from None


def _inside(im, rect, what):
    x, y, w, h = rect
    _need(0 <= x and 0 <= y and w > 0 and h > 0 and x + w <= im.size[0] and y + h <= im.size[1],
          "%s is %dx%d: [%d, %d, %d, %d] is outside it" % (what, im.size[0], im.size[1], x, y, w, h))


def _clear(px, key):
    """A pixel (r, g, b, a) is transparent: alpha below ALPHA, or its colour is the key."""
    return px[3] < ALPHA or (key is not None and tuple(px[:3]) == key)


def picture_rgba(data, rect, what="the picture", key=None):
    """The pixels of rect [x, y, w, h] of a .png as (r, g, b, a) of 8 bits, transparent ones (0, 0, 0, 0) (an icon)."""
    im = _image(data, what)
    _inside(im, rect, what)
    x, y, w, h = rect
    raw = im.crop((x, y, x + w, y + h)).tobytes()
    key = tuple(key) if key is not None else None
    out = []
    for i in range(0, len(raw), 4):
        px = raw[i:i + 4]
        out.append((0, 0, 0, 0) if _clear(px, key) else tuple(px[:3]) + (255,))
    return out


def grid_rects(size, cell):
    """The whole cells [w, h] of a page of size (w, h), left to right, top to bottom (a part cell is left out)."""
    cw, ch = cell
    return [[x * cw, y * ch, cw, ch] for y in range(size[1] // ch) for x in range(size[0] // cw)]


def _five(rgb):
    return tuple(c >> 3 for c in rgb)


class Sheet:
    """Frames cut from a .png page: rects [x, y, w, h] (the mdd's, a grid's or the recipe's own), frame n from rect n.
    frame(n) -> (x, y, w, h, px): the rect's pixels as 0 (transparent) or 1-15, the origin at `origin` of the rect
    (bottom-center: its bottom middle; [x, y]: that pixel of the rect), trimmed to what is drawn; palette(i) -> 16
    (r, g, b) of 5 bits (index 0 unused: transparent): "sheet" one palette (i 0) from every rect, "cell" palette i
    from rect i."""

    def __init__(self, data, rects=None, cell=None, what="the sheet", key=None, origin="bottom-center",
                 palette="sheet", colours=15):
        self.what = what
        im = _image(data, what)
        self.w, self.h = im.size
        if cell is not None:
            _need(1 <= cell[0] <= MAX_CELL and 1 <= cell[1] <= MAX_CELL, "%s: a cell is 1 to %d a side" % (
                what, MAX_CELL))
            n = (self.w // cell[0]) * (self.h // cell[1])
            _need(n, "%s is %dx%d: smaller than one %dx%d cell" % (what, self.w, self.h, cell[0], cell[1]))
            _need(n <= MAX_GRID, "%s is %dx%d: %d cells of %dx%d, over %d (choose a bigger cell)" % (
                what, self.w, self.h, n, cell[0], cell[1], MAX_GRID))
            rects = grid_rects(im.size, cell)
        _need(rects, "%s: no rects" % what)
        for r in rects:
            _need(r[2] <= MAX_CELL and r[3] <= MAX_CELL, "%s: a rect is at most %d a side" % (what, MAX_CELL))
            _inside(im, r, what)
        _need(sum(r[2] * r[3] for r in rects) <= MAX_PIXELS, "%s: the rects hold over %d pixels in all" % (
            what, MAX_PIXELS))
        self.rects = [list(r) for r in rects]
        self.count = len(self.rects)
        self.key = tuple(key) if key is not None else None
        self.origin, self.mode, self.colours = origin, palette, colours
        self.rgba = im.tobytes()
        self._pal = {}
        self._frames = {}   # (a frame made once: a recipe may name one rect many times)

    def _rect_rgb(self, n):
        _need(0 <= n < self.count, "%s has frames 0 to %d, not %d" % (self.what, self.count - 1, n))
        x0, y0, w, h = self.rects[n]
        out = []
        for y in range(y0, y0 + h):
            row = self.rgba[4 * (y * self.w + x0):4 * (y * self.w + x0 + w)]
            out += [None if _clear(row[i:i + 4], self.key) else _five(row[i:i + 3]) for i in range(0, len(row), 4)]
        return out

    def _quantize(self, pixels):
        """15 (or fewer) 5-bit colours for these pixels (median cut, no dithering)."""
        from PIL import Image
        opaque = [p for p in pixels if p is not None]
        if not opaque:
            return [(0, 0, 0)]
        distinct = sorted(set(opaque))
        if len(distinct) <= self.colours:
            return distinct
        strip = Image.new("RGB", (len(opaque), 1))
        strip.putdata([tuple(c << 3 for c in p) for p in opaque])
        q = strip.quantize(colors=self.colours, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
        pal = q.getpalette()[:3 * self.colours]
        cols = sorted({_five(pal[i:i + 3]) for i in range(0, len(pal), 3)})
        return cols[:self.colours]

    def palette5(self, i):
        """The palette's colours (up to 15, 5 bits a channel): index i of the mode."""
        if self.mode == "sheet":
            _need(i == 0, "%s: one palette for the sheet (index 0)" % self.what)
        if i not in self._pal:
            if self.mode == "sheet":
                px = []
                for n in range(self.count):
                    px += self._rect_rgb(n)
            else:
                px = self._rect_rgb(i)
            self._pal[i] = self._quantize(px)
        return self._pal[i]

    def palette(self, i):
        cols = self.palette5(i)
        return [(0, 0, 0)] + list(cols) + [(0, 0, 0)] * (15 - len(cols))

    def frame(self, n):
        if n not in self._frames:
            self._frames[n] = self._frame(n)
        return self._frames[n]

    def _frame(self, n):
        px = self._rect_rgb(n)
        cols = self.palette5(0 if self.mode == "sheet" else n)
        near = {}

        def index(c):
            if c not in near:
                near[c] = 1 + min(range(len(cols)), key=lambda k: (sum((a - b) ** 2 for a, b in zip(c, cols[k])), k))
            return near[c]
        idx = [0 if c is None else index(c) for c in px]
        _x, _y, cw, ch = self.rects[n]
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


# ------------------------------------------------------------------------------------------------ the music

OGG_MAGIC = b"OggS"
FFMPEG_TIMEOUT = 120   # (seconds for one decode: a song's first 20 s take well under one)


def ogg_wav(data, what, seconds):
    """A RIFF WAVE (PCM16, stereo, 44,100 Hz) of the first `seconds` of an Ogg Vorbis file, decoded by
    ffmpeg (hodlib/ffmpegtools.py: the player's own or the one the Music tab fetches; none ships). The bytes go in
    on a pipe, forced to the Ogg demuxer, and the WAVE comes back on a pipe: no file is written."""
    from . import ffmpegtools
    _need(isinstance(data, (bytes, bytearray)) and data[:4] == OGG_MAGIC, "%s is not an Ogg file" % what)
    exe = ffmpegtools.path()
    _need(exe, "%s is Ogg Vorbis: making a sound of it needs ffmpeg, which is not set up (the Music tab can get it)"
          % what)
    import subprocess
    cmd = [exe, "-v", "error", "-nostdin", "-f", "ogg", "-i", "pipe:0", "-t", "%.3f" % seconds, "-vn",
           "-ac", "2", "-ar", "44100", "-acodec", "pcm_s16le", "-f", "wav", "pipe:1"]   # (stereo 44.1 kHz at most:
    #                                                                               the output stays small)
    try:
        r = subprocess.run(cmd, input=bytes(data), capture_output=True, timeout=FFMPEG_TIMEOUT,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired:
        raise PngGameError("ffmpeg took too long to decode %s" % what) from None
    except OSError as e:
        raise PngGameError("ffmpeg could not be run for %s (%s)" % (what, e.strerror or e)) from None
    _need(r.returncode == 0 and r.stdout[:4] == b"RIFF", "ffmpeg could not decode %s (%s)" % (
        what, " ".join((r.stderr or b"").decode("utf-8", "replace").split())[-200:] or "no output"))
    return r.stdout
