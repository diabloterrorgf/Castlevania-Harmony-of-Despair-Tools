"""PC games read as a ROM-art source: the player's own install of a GameMaker game (Touhou Luna Nights, Steam) or a
Unity game (Gestalt: Steam & Cinder, La-Mulana 2, Steam), docs/research/ROM_ART_RECIPES.md section 16.

Only reads: nothing in the game's folder is changed or run, and every count, size and offset read from a file is
checked before it is used (the files are untrusted input).

The folder: the player picks the game's program (.exe) and its folder is the dump (dumps.open_dump kind "pc-game").
The engine is told by what is next to it: GameMaker's data.win, or Unity's <program name>_Data folder. A path names a
file under the folder with "/" ("touhou_luna_nights.exe", "Gestalt_Data/globalgamemanagers"), or goes on into the
game's data, where it gives the art as frames (FRAMES below, the same for both engines):

  data.win/sprites/<name>                 a GameMaker sprite's frames (its SPRT entry: the frames' texture page
                                          items, TPAG, cut out of the PNG pages of TXTR); each frame's origin is
                                          the sprite's origin
  <file>.assets/sprites/<prefix>          a Unity file's Sprite objects named <prefix><n> (n 0, 1, 2 ...: the
                                          frames in that order), each cut out of its own texture at its rect (or
                                          its Sprite Atlas's texture), the origin at its pivot; spaces in names
                                          are written "_"
  <file>.assets/sprites/<prefix>/<set>    the same, of one set: when sprites of the same names were cut from
                                          several pictures (La-Mulana 2's costumes), the first 8 hex digits of
                                          their render data key (the message refusing <prefix> lists them)
  <file>.assets/textures/<name>           a Unity Texture2D whole, one frame (icons are cut out of it by rect)
  data.win/sounds/<name>                  a GameMaker sound's RIFF WAVE as data.win holds it (SOND, AUDO; a sound
                                          played from an .ogg next to data.win is not read)
  <file>.assets/sounds/<name>             a Unity AudioClip (its name, spaces as "_"): its FSB5 bank in the
                                          .resource file holds one sample, 16-bit PCM (a WAVE, over 48 kHz averaged
                                          down to 48 kHz or less) or Vorbis (an Ogg file: hodlib/fsb5vorbis.py
                                          rebuilds its headers; to_wav has ffmpeg decode it)

GameMaker data.win (the GameMaker Studio 2 form of Luna Nights): "FORM" and chunks (4-byte name, u32 size). SPRT: a
pointer list of sprites (u32 name pointer into STRG, u32 width, height, four margins, transparent, smooth, preload,
bbox mode, separate masks, origin x, origin y; then GameMaker Studio 2's u32 -1, a version 1-3, the sprite type (0
bitmaps only), a playback speed and its type, from version 2 a sequence pointer, from 3 a nine-slice pointer; then a
pointer list of TPAG items). TPAG: 22-byte items (u16 source x, y, w, h on the page, target x, y, w, h in the sprite,
bounding w, h, page). TXTR: a pointer list of pages, each pointing to its PNG (pages packed with QOI or bzip2 by
GameMaker 2022 and later are not read).

Unity (Gestalt: 2021.3.29f1, serialized file version 22; La-Mulana 2: 2017.2.2f1, version 17), without type trees,
so the class layouts here are those two versions' (another Unity version is refused). Version 17's header is u32
metadata size, file size, version, data offset and the endianness, the metadata from byte 20, its objects' offsets
u32; version 22's has u64 sizes and the metadata from byte 48. Texture2D (class 28): name, (2021.3: fallback format,
two flags), width, height, size, (2021.3: mips stripped), format, mip count, flags (2021.3: four, then mip priority;
2017.2: one), image count, dimension, the sampler, lightmap format, colour space, (2021.3: platform blob), image
data, then the stream data (offset, u64 in 2021.3 and u32 in 2017.2, u32 size, the .resS file's name next to the
.assets; only the top mip is read). Formats read: Alpha8 (1), RGB24 (3), RGBA32 (4), ARGB32 (5), DXT1 (10), DXT5
(12); rows are stored bottom up. Sprite (class 213): name, rect, offset, border, pixels to units, pivot, extrude,
is polygon, the render data key, atlas tags, the sprite atlas, then the render data (texture, alpha texture,
(2021.3: secondary textures), sub-meshes (48 bytes; 2017.2: 44), the u16 index buffer, the vertex data ((2017.2:
current channels), vertex count, channels, bytes), (2021.3: bind poses)), texture rect, its offset, atlas rect
offset, settings. A sprite in a SpriteAtlas (class 687078895: name, packed sprites, their names, then the render data
map: the sprite's key -> texture, alpha texture, texture rect, its offset in the sprite's rect, atlas rect offset, uv
transform, downscale, settings, (2021.3: secondary textures)) is cut from the atlas's texture at that rect and put at
that offset in a frame of its rect's size; packed tight, only the pixels whose centres its mesh's triangles cover are
kept (another sprite may lie in its rect). Rotated sprites, and sprites packed without an atlas, are not read.

FRAMES (what read_file gives for a path into the game's data; the same bytes every time for the same game files):
b"HODFRM1\\0", u32 header size, the header (JSON: {"frames": [{"name", "w", "h", "ox", "oy"}]}: each frame's size
and its origin in it, from its top-left corner), then each frame's pixels, top down, 4 bytes (r, g, b, a).
"""
import io
import json
import os
import re
import struct

from .dumps import DumpError

MAX_FILE = 64 << 20          # (a file read whole: as dumps.MAX_FILE)
MAX_DATA = 512 << 20         # (data.win: read whole into memory once)
MAX_FRAMES = 256
MAX_SIDE = 4096              # (a texture page's, a texture's or a frame's side)
MAX_PIXELS = 16 << 20        # (a decoded texture's pixels)
MAX_OUT = 32 << 20           # (the frames of one path)
MAX_OBJECTS = 200000
MAX_TYPES = 4096
MAX_LIST = 100000
MAX_NAME = 256
PATH_RE = re.compile(r"[A-Za-z0-9_.\-]{1,64}(/[A-Za-z0-9_.\-]{1,64}){0,15}\Z")
MAGIC = b"HODFRM1\0"
SET_RE = re.compile(r"[0-9a-f]{8}\Z")   # (a set of Unity sprites: their render data key's first 8 hex digits)
# (the Unity versions read: serialized file version -> the Unity version's start; the class layouts below are these
# versions'. 2017.2: La-Mulana 2; 2021.3: Gestalt)
UNITY_VERSIONS = {17: "2017.2.", 22: "2021.3."}
MAX_ASSETS = 128 << 20       # (a Unity .assets file, read whole: La-Mulana 2's resources.assets is 88 MB)
ATLAS_CLASS = 687078895      # (SpriteAtlas)
TEXTURE_FORMATS = {1: "Alpha8", 3: "RGB24", 4: "RGBA32", 5: "ARGB32", 10: "DXT1", 12: "DXT5"}
# (the programs this reader knows by name, for the loader's message; any other GameMaker game's, or Unity 2017.2 or
# 2021.3 game's, folder reads the same way)
GAMES = {"touhou_luna_nights.exe": "Touhou Luna Nights (Steam)", "gestalt.exe": "Gestalt: Steam & Cinder (Steam)",
         "lamulana2.exe": "La-Mulana 2 (Steam)"}
ORIGINS = ("game", "bottom-center", "center", "top-left")


class PcGameError(DumpError):
    """A DumpError: the loader's resources step treats a missing or damaged file in a game's folder as it does on a
    disc (the next accept entry is tried; the message names the dump)."""


def _need(cond, what):
    if not cond:
        raise PcGameError(what)


class _R:
    """Little-endian reads from bytes, every read checked against the end."""

    def __init__(self, d, at, what, end=None):
        self.d, self.i, self.what = d, at, what
        self.end = len(d) if end is None else end

    def take(self, n):
        _need(0 <= n and self.i + n <= self.end, "%s: damaged (a read past its end)" % self.what)
        b = self.d[self.i:self.i + n]
        self.i += n
        return b

    def u(self, f):
        v = struct.unpack("<" + f, self.take(struct.calcsize("<" + f)))
        return v if len(v) > 1 else v[0]

    def align(self):
        self.i = (self.i + 3) & ~3

    def count(self, limit, size=1):
        n = self.u("i")
        _need(0 <= n <= limit and self.i + n * size <= self.end, "%s: damaged (a list of %d)" % (self.what, n))
        return n

    def string(self):
        n = self.count(1 << 16)
        s = self.take(n).decode("utf-8", "replace")
        self.align()
        return s


def _png_rgba(data, what):
    from PIL import Image
    try:
        im = Image.open(io.BytesIO(data))
        _need(im.format == "PNG", "%s is not a PNG" % what)
        w, h = im.size
        _need(1 <= w <= MAX_SIDE and 1 <= h <= MAX_SIDE, "%s is %dx%d: over %d a side" % (what, w, h, MAX_SIDE))
        return w, h, im.convert("RGBA").tobytes()
    except PcGameError:
        raise
    except Exception as e:  # noqa: BLE001  (Pillow raises many kinds for a damaged file)
        raise PcGameError("%s: not a picture this reader can open (%s)" % (what, e)) from None


def _crop(w, h, rgba, x, y, cw, ch, what):
    _need(0 <= x and 0 <= y and cw > 0 and ch > 0 and x + cw <= w and y + ch <= h,
          "%s: [%d, %d, %d, %d] is outside its %dx%d page" % (what, x, y, cw, ch, w, h))
    return b"".join(rgba[4 * ((y + r) * w + x):4 * ((y + r) * w + x + cw)] for r in range(ch))


def pack_frames(frames):
    """FRAMES bytes of [(name, w, h, ox, oy, rgba bytes)]."""
    _need(1 <= len(frames) <= MAX_FRAMES, "%d frames: 1 to %d" % (len(frames), MAX_FRAMES))
    head = json.dumps({"frames": [{"name": n, "w": w, "h": h, "ox": ox, "oy": oy} for n, w, h, ox, oy, _p in frames]},
                      sort_keys=True, separators=(",", ":")).encode()
    out = MAGIC + struct.pack("<I", len(head)) + head + b"".join(f[5] for f in frames)
    _need(len(out) <= MAX_OUT, "the frames are over %d MB" % (MAX_OUT >> 20))
    return out


def unpack_frames(data, what="the frames"):
    """[(name, w, h, ox, oy, rgba bytes)] of FRAMES bytes (checked: they are a resources file, untrusted)."""
    _need(isinstance(data, (bytes, bytearray)) and data[:8] == MAGIC and len(data) >= 12, "%s: not frames" % what)
    n = struct.unpack_from("<I", data, 8)[0]
    _need(12 + n <= len(data), "%s: damaged" % what)
    try:
        head = json.loads(data[12:12 + n].decode())
        fl = head["frames"]
        _need(isinstance(fl, list) and 1 <= len(fl) <= MAX_FRAMES, "%s: 1 to %d frames" % (what, MAX_FRAMES))
    except (ValueError, KeyError, TypeError, UnicodeError):
        raise PcGameError("%s: damaged header" % what) from None
    out, at = [], 12 + n
    for f in fl:
        _need(isinstance(f, dict) and all(isinstance(f.get(k), int) and not isinstance(f.get(k), bool)
                                          for k in ("w", "h", "ox", "oy")) and isinstance(f.get("name"), str),
              "%s: damaged frame entry" % what)
        w, h = f["w"], f["h"]
        _need(1 <= w <= MAX_SIDE and 1 <= h <= MAX_SIDE and -MAX_SIDE <= f["ox"] <= 2 * MAX_SIDE and
              -MAX_SIDE <= f["oy"] <= 2 * MAX_SIDE, "%s: a frame's size or origin is out of range" % what)
        _need(at + 4 * w * h <= len(data), "%s: damaged (pixels missing)" % what)
        out.append((f["name"], w, h, f["ox"], f["oy"], bytes(data[at:at + 4 * w * h])))
        at += 4 * w * h
    _need(at == len(data), "%s: damaged (bytes left over)" % what)
    return out


# ------------------------------------------------------------------------------------------------ GameMaker data.win

class GmData:
    """A GameMaker data.win (bytes): sprites by name, their frames as FRAMES."""

    def __init__(self, data, what="data.win"):
        self.d, self.what = data, what
        _need(data[:4] == b"FORM" and len(data) >= 8, "%s is not a GameMaker data file" % what)
        r = _R(data, 4, what)
        end = min(len(data), 8 + r.u("I"))
        self.chunks, at = {}, 8
        while at + 8 <= end:
            name, size = data[at:at + 4], struct.unpack_from("<I", data, at + 4)[0]
            _need(at + 8 + size <= end, "%s: the chunk %r runs past the end" % (what, name))
            self.chunks[name.decode("latin-1")] = (at + 8, size)
            at += 8 + size
        for c in ("SPRT", "TPAG", "TXTR", "STRG"):
            _need(c in self.chunks, "%s has no %s chunk" % (what, c))
        self._sprites = None
        self._pages = {}

    def _ptrs(self, chunk):
        at, size = self.chunks[chunk]
        r = _R(self.d, at, "%s %s" % (self.what, chunk), at + size)
        n = r.count(MAX_LIST, 4)
        return [r.u("I") for _ in range(n)]

    def _str(self, p):
        _need(4 <= p < len(self.d), "%s: a name points outside the file" % self.what)
        n = struct.unpack_from("<I", self.d, p - 4)[0]
        _need(n <= MAX_NAME and p + n <= len(self.d), "%s: a damaged name" % self.what)
        return self.d[p:p + n].decode("utf-8", "replace")

    def sprites(self):
        """{name: pointer to its SPRT entry}."""
        if self._sprites is None:
            self._sprites = {}
            for p in self._ptrs("SPRT"):
                if p:
                    _need(p + 4 <= len(self.d), "%s: a sprite points outside the file" % self.what)
                    self._sprites.setdefault(self._str(struct.unpack_from("<I", self.d, p)[0]), p)
        return self._sprites

    def _page(self, i):
        if i not in self._pages:
            ptrs = self._ptrs("TXTR")
            _need(0 <= i < len(ptrs), "%s: a frame names texture page %d of %d" % (self.what, i, len(ptrs)))
            p = ptrs[i]
            size = (ptrs[i + 1] - p) if i + 1 < len(ptrs) else 12
            _need(12 <= size <= 64 and p + size <= len(self.d), "%s: a damaged texture page entry" % self.what)
            data_at = None
            for k in range(0, size - 3, 4):   # (the entry's fields differ by GameMaker version: its PNG's pointer)
                v = struct.unpack_from("<I", self.d, p + k)[0]
                if 8 <= v < len(self.d) - 8 and self.d[v:v + 8] == b"\x89PNG\r\n\x1a\n":
                    data_at = v
                    break
            _need(data_at is not None, "%s: texture page %d is not a PNG (GameMaker 2022's packed pages are not "
                  "read)" % (self.what, i))
            # (the PNG's end: its IEND chunk)
            e = self.d.find(b"IEND\xaeB`\x82", data_at, data_at + MAX_FILE)
            _need(e > 0, "%s: texture page %d is damaged" % (self.what, i))
            self._pages = {i: _png_rgba(self.d[data_at:e + 8], "%s page %d" % (self.what, i))}
        return self._pages[i]

    def frames(self, name):
        sp = self.sprites()
        _need(name in sp, "%s has no sprite %s" % (self.what, name))
        r = _R(self.d, sp[name] + 4, "%s sprite %s" % (self.what, name))
        w, h = r.u("II")
        r.u("IIII")         # (margins)
        r.u("III")          # (transparent, smooth, preload)
        r.u("II")           # (bbox mode, separate masks)
        ox, oy = r.u("ii")
        if r.u("i") == -1:  # (GameMaker Studio 2: version, type, speed ...)
            ver, typ = r.u("II")
            _need(1 <= ver <= 3, "%s sprite %s: version %d is not read" % (self.what, name, ver))
            _need(typ == 0, "%s sprite %s is not a bitmap sprite (type %d)" % (self.what, name, typ))
            r.u("fI")
            if ver >= 2:
                r.u("I")
            if ver >= 3:
                r.u("I")
            n = r.count(MAX_FRAMES, 4)
        else:
            r.i -= 4
            n = r.count(MAX_FRAMES, 4)
        _need(n >= 1, "%s sprite %s has no frames" % (self.what, name))
        tpag = [r.u("I") for _ in range(n)]
        out, total = [], 0
        for k, p in enumerate(tpag):
            t = _R(self.d, p, "%s sprite %s frame %d" % (self.what, name, k))
            sx, sy, sw, sh, tx, ty, tw, th, _bw, _bh, page = t.u("11H")
            _need((sw, sh) == (tw, th) and sw and sh, "%s sprite %s frame %d is scaled on its page: not read" % (
                self.what, name, k))
            total += 4 * sw * sh   # (checked before the pixels are cut: a damaged file cannot ask for gigabytes)
            _need(total <= MAX_OUT, "%s sprite %s: its frames are over %d MB" % (self.what, name, MAX_OUT >> 20))
            pw, ph, rgba = self._page(page)
            out.append(("%s_%d" % (name, k), sw, sh, ox - tx, oy - ty,
                        _crop(pw, ph, rgba, sx, sy, sw, sh, "%s sprite %s frame %d" % (self.what, name, k))))
        return out


    def sound(self, name):
        """A sound's RIFF WAVE as data.win holds it (SOND: u32 name, flags, type, file pointers, effects, f32 volume,
        pitch, i32 group, audio id: its AUDO entry, u32 size then the file)."""
        _need("SOND" in self.chunks and "AUDO" in self.chunks, "%s has no sounds" % self.what)
        found = None
        for p in self._ptrs("SOND"):
            _need(p + 36 <= len(self.d), "%s: a sound points outside the file" % self.what)
            if self._str(struct.unpack_from("<I", self.d, p)[0]) == name:
                found = p
                break
        _need(found is not None, "%s has no sound %s" % (self.what, name))
        group, aid = struct.unpack_from("<ii", self.d, found + 28)
        _need(group == 0, "%s sound %s is in audio group %d (audiogroup%d.dat): not read" % (self.what, name, group,
                                                                                               group))
        _need(aid >= 0, "%s sound %s plays a file next to data.win (an .ogg): not read" % (self.what, name))
        audo = self._ptrs("AUDO")
        _need(aid < len(audo), "%s sound %s: audio %d of %d" % (self.what, name, aid, len(audo)))
        r = _R(self.d, audo[aid], "%s sound %s" % (self.what, name))
        data = r.take(r.count(MAX_FILE))
        _need(data[:4] == b"RIFF" and data[8:12] == b"WAVE", "%s sound %s is not a WAVE (an Ogg in data.win is not "
              "read)" % (self.what, name))
        return data


# ------------------------------------------------------------------------------------------------ Unity

def _dxt_colours(c0, c1, four):
    def rgb(c):
        r, g, b = (c >> 11) & 31, (c >> 5) & 63, c & 31
        return (r << 3 | r >> 2, g << 2 | g >> 4, b << 3 | b >> 2)
    a, b = rgb(c0), rgb(c1)
    if four or c0 > c1:
        return [a + (255,), b + (255,), tuple((2 * x + y) // 3 for x, y in zip(a, b)) + (255,),
                tuple((x + 2 * y) // 3 for x, y in zip(a, b)) + (255,)]
    return [a + (255,), b + (255,), tuple((x + y) // 2 for x, y in zip(a, b)) + (255,), (0, 0, 0, 0)]


def _dxt(data, w, h, alpha):
    """DXT1 (alpha False) or DXT5 blocks -> RGBA bytes, rows in the stored order."""
    bw, bh = (w + 3) // 4, (h + 3) // 4
    bs = 16 if alpha else 8
    _need(len(data) >= bw * bh * bs, "a DXT texture is too short")
    out = bytearray(4 * w * h)
    for by in range(bh):
        for bx in range(bw):
            o = (by * bw + bx) * bs
            if alpha:
                a0, a1 = data[o], data[o + 1]
                bits = int.from_bytes(data[o + 2:o + 8], "little")
                if a0 > a1:
                    al = [a0, a1] + [((6 - i) * a0 + (i + 1) * a1) // 7 for i in range(6)]
                else:
                    al = [a0, a1] + [((4 - i) * a0 + (i + 1) * a1) // 5 for i in range(4)] + [0, 255]
                o += 8
            c0, c1, idx = struct.unpack_from("<HHI", data, o)
            cols = _dxt_colours(c0, c1, alpha)
            for i in range(16):
                x, y = bx * 4 + (i & 3), by * 4 + (i >> 2)
                if x < w and y < h:
                    c = cols[(idx >> (2 * i)) & 3]
                    if alpha:
                        c = c[:3] + (al[(bits >> (3 * i)) & 7],)
                    out[4 * (y * w + x):4 * (y * w + x) + 4] = bytes(c)
    return bytes(out)


# (a vertex channel's format -> bytes of one of its values: 2017.2's and 2021.3's lists)
_VERTEX_SIZES = {17: {0: 4, 1: 2, 2: 1, 3: 1, 4: 4},
                 22: {0: 4, 1: 2, 2: 1, 3: 1, 4: 2, 5: 2, 6: 1, 7: 1, 8: 2, 9: 2, 10: 4, 11: 4}}


def _sprite_mesh(index, nv, channels, vdata, ppu, s, new, what):
    """A Sprite's triangles in its rect, in pixels from its bottom left: [(x0, y0, x1, y1, x2, y2)]. Its positions
    are channel 0 (float x, y, z in units from the pivot); the streams follow each other, each aligned to 16."""
    sizes = _VERTEX_SIZES[22 if new else 17]
    _need(channels and nv >= 3 and len(index) >= 6, "%s: its mesh is empty" % what)
    _need(nv <= 65536 and len(index) // 2 <= 3 * MAX_LIST and 0 < ppu < 1e6, "%s: its mesh is damaged" % what)
    ch = [(c[0], c[1], c[2], c[3] & 15) for c in channels]
    _need(ch[0][2] == 0 and ch[0][3] >= 2 and all(c[2] in sizes for c in ch if c[3]), "%s: its mesh's vertices are "
          "not read" % what)
    strides = {}
    for st, off, fmt, dim in ch:
        if dim:
            strides[st] = strides.get(st, 0) + sizes[fmt] * dim
    start = sum((strides[k] * nv + 15) & ~15 for k in strides if k < ch[0][0])
    stride = strides[ch[0][0]]
    _need(ch[0][1] + 8 <= stride and start + stride * nv <= len(vdata), "%s: its mesh's vertices are damaged" % what)
    w, h = s["rect"][2], s["rect"][3]
    bx, by = s["pivot"][0] * w, s["pivot"][1] * h
    pos = []
    for i in range(nv):
        x, y = struct.unpack_from("<ff", vdata, start + i * stride + ch[0][1])
        pos.append((x * ppu + bx, y * ppu + by))
    _need(all(-1e6 < v < 1e6 for p in pos for v in p), "%s: its mesh's vertices are damaged" % what)
    ids = struct.unpack("<%dH" % (len(index) // 2), index[:len(index) // 2 * 2])
    _need(all(i < nv for i in ids), "%s: its mesh's triangles are damaged" % what)
    return [pos[ids[k]] + pos[ids[k + 1]] + pos[ids[k + 2]] for k in range(0, len(ids) - 2, 3)]


def _mesh_mask(pix, w, h, mesh):
    """pix (RGBA, top down, w x h) with every pixel whose centre is outside the triangles cleared."""
    keep = bytearray(w * h)
    work = sum(max(0, min(w, int(max(t[0::2])) + 1) - max(0, int(min(t[0::2])))) *
               max(0, min(h, int(max(t[1::2])) + 1) - max(0, int(min(t[1::2])))) for t in mesh)
    _need(work <= min(8 * w * h + 65536, 16 << 20), "a sprite's mesh is damaged (its triangles cover its rect %d "
          "times over)" % (work // max(1, w * h)))
    for x0, y0, x1, y1, x2, y2 in mesh:
        d = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
        if abs(d) < 1e-9:
            continue
        for py in range(max(0, int(min(y0, y1, y2))), min(h, int(max(y0, y1, y2)) + 1)):
            cy = py + 0.5
            for px in range(max(0, int(min(x0, x1, x2))), min(w, int(max(x0, x1, x2)) + 1)):
                cx = px + 0.5
                a = ((y1 - y2) * (cx - x2) + (x2 - x1) * (cy - y2)) / d
                b = ((y2 - y0) * (cx - x2) + (x0 - x2) * (cy - y2)) / d
                if a >= -1e-4 and b >= -1e-4 and 1 - a - b >= -1e-4:
                    keep[(h - 1 - py) * w + px] = 1
    out = bytearray(pix)
    for i, k in enumerate(keep):
        if not k:
            out[4 * i:4 * i + 4] = b"\0\0\0\0"
    return bytes(out)


def _top_mip(fmt, w, h):
    """The bytes of a texture's top mip in a format read (None for another format)."""
    bpp = {1: 1, 3: 3, 4: 4, 5: 4}.get(fmt)
    if bpp:
        return w * h * bpp
    if fmt in (10, 12):
        return ((w + 3) // 4) * ((h + 3) // 4) * (8 if fmt == 10 else 16)
    return None


def _texture_rgba(fmt, w, h, data, what):
    """A texture's top mip as RGBA bytes, top down (Unity stores rows bottom up)."""
    _need(fmt in TEXTURE_FORMATS, "%s: texture format %d is not read (%s)" % (
        what, fmt, ", ".join("%d %s" % kv for kv in sorted(TEXTURE_FORMATS.items()))))
    bpp = {1: 1, 3: 3, 4: 4, 5: 4}.get(fmt)
    if bpp:
        _need(len(data) >= w * h * bpp, "%s: its pixels are missing" % what)
        px = data[:w * h * bpp]
        if fmt == 4:
            rgba = bytes(px)
        elif fmt == 5:
            rgba = b"".join(px[i + 1:i + 4] + px[i:i + 1] for i in range(0, len(px), 4))
        elif fmt == 3:
            rgba = b"".join(px[i:i + 3] + b"\xff" for i in range(0, len(px), 3))
        else:
            rgba = b"".join(b"\xff\xff\xff" + px[i:i + 1] for i in range(len(px)))
    else:
        rgba = _dxt(data, w, h, fmt == 12)
    return b"".join(rgba[4 * w * (h - 1 - y):4 * w * (h - y)] for y in range(h))


class UnityFile:
    """A Unity serialized file (.assets, bytes) of 2017.2 (version 17) or 2021.3 (version 22) without type trees:
    its Texture2D, Sprite and AudioClip objects. resource(name, offset, size) -> bytes of a stream file next to it
    (the .resS, the .resource)."""

    def __init__(self, data, what, resource):
        self.d, self.what, self.resource = data, what, resource
        _need(len(data) >= 48, "%s is not a Unity file" % what)
        ver = struct.unpack_from(">I", data, 8)[0]
        _need(ver in UNITY_VERSIONS, "%s: Unity serialized file version %d is not read (%s)" % (
            what, ver, ", ".join("%d: Unity %sx" % kv for kv in sorted(UNITY_VERSIONS.items()))))
        _need(data[16] == 0, "%s: a big-endian Unity file is not read" % what)
        self.v = ver
        if ver >= 22:   # (header: u32 x2, version, u32, endianness, 3 bytes, u32 metadata size, u64 file size, u64
            meta, size, start = struct.unpack_from(">IQQ", data, 20)   # data offset, u64; metadata from 48)
            head = 48
        else:           # (header: u32 metadata size, file size, version, data offset, endianness, 3 bytes; from 20)
            meta, size, _v, start = struct.unpack_from(">IIII", data, 0)
            head = 20
        _need(size == len(data) and start <= len(data) and head + meta <= len(data), "%s: damaged (its size)" % what)
        r = _R(data, head, what, head + meta)
        e = self.d.find(b"\0", r.i, r.i + 64)
        _need(e > 0, "%s: damaged (no Unity version)" % what)
        self.unity = data[r.i:e].decode("ascii", "replace")
        r.i = e + 1
        _need(self.unity.startswith(UNITY_VERSIONS[ver]), "%s: Unity %s; this reader knows Unity %s's layouts" % (
            what, self.unity, ", ".join(v + "x" for _k, v in sorted(UNITY_VERSIONS.items()))))
        r.u("I")
        _need(r.u("B") == 0, "%s: a file with type trees is not read" % what)
        types = []
        for _ in range(r.count(MAX_TYPES)):
            cid = r.u("i")
            r.u("Bh")
            r.take(32 if cid == 114 else 16)
            types.append(cid)
        self.objects = []
        for _ in range(r.count(MAX_OBJECTS)):
            r.align()
            pid, at, n, ti = r.u("qQIi" if ver >= 22 else "qIIi")
            _need(0 <= ti < len(types) and start + at + n <= len(data), "%s: damaged object table" % what)
            self.objects.append((pid, start + at, n, types[ti]))
        self._by_id = {o[0]: o for o in self.objects}
        self._atlases = {}

    def _name(self, o):
        r = _R(self.d, o[1], self.what, o[1] + o[2])
        return r.string()

    def named(self, cls):
        """{name: [objects]} of a class (28 Texture2D, 213 Sprite), spaces in the names written "_" (a path cannot
        hold a space)."""
        out = {}
        for o in self.objects:
            if o[3] == cls:
                out.setdefault(self._name(o).replace(" ", "_"), []).append(o)
        return out

    def _key(self, o):
        """A Sprite's render data key (24 bytes: its source picture's GUID and the sprite's id there)."""
        r = _R(self.d, o[1], self.what, o[1] + o[2])
        r.string()
        r.take(57)    # (rect, offset, border, pixels to units, pivot, extrude, is polygon)
        r.align()
        return r.take(24)

    def _atlas(self, pid):
        """A SpriteAtlas's render data: {sprite's render data key: (texture file, texture id, texture rect (x, y, w, h:
        y from the bottom), texture rect offset (x, y in the sprite's rect, from its bottom left), settings)}."""
        if pid not in self._atlases:
            o = self._by_id[pid]
            r = _R(self.d, o[1], "%s sprite atlas" % self.what, o[1] + o[2])
            r.string()
            r.take(12 * r.count(MAX_LIST, 12))   # (packed sprites)
            for _ in range(r.count(MAX_LIST)):   # (their names)
                r.string()
            m = {}
            for _ in range(r.count(MAX_LIST, 104)):
                key = r.take(24)
                tf, tid = r.u("iq")
                r.u("iq")                        # (alpha texture)
                rect, off = r.u("ffff"), r.u("ff")
                r.u("ff")                        # (atlas rect offset)
                r.u("ffff")                      # (uv transform)
                r.u("f")                         # (downscale)
                settings = r.u("I")
                if self.v >= 22:
                    for _ in range(r.count(64)):     # (secondary textures: 2021.3)
                        r.u("iq")
                        r.string()
                m[key] = (tf, tid, rect, off, settings)
            self._atlases = {pid: m}   # (one atlas held at once)
        return self._atlases[pid]

    def texture(self, o):
        """(w, h, rgba top down) of a Texture2D object."""
        what = "%s texture %s" % (self.what, self._name(o))
        r = _R(self.d, o[1], what, o[1] + o[2])
        r.string()
        if self.v >= 22:   # (2021.3: fallback format, two flags; mips stripped)
            r.u("i")
            r.u("BB")
            r.align()
            w, h, _size, _strip, fmt, _mips = r.u("iiiiii")
        else:              # (2017.2: neither)
            w, h, _size, fmt, _mips = r.u("iiiii")
        _need(1 <= w <= MAX_SIDE and 1 <= h <= MAX_SIDE and w * h <= MAX_PIXELS, "%s is %dx%d: over %d a side" % (
            what, w, h, MAX_SIDE))
        if self.v >= 22:   # (four flags; mip priority, image count, dimension, the sampler, lightmap format, colour
            r.u("BBBB")    # space; the platform blob)
            r.align()
            r.u("iiiiifiiiii")
            r.take(r.count(MAX_FILE))
            r.align()
        else:              # (readable; image count, dimension, the sampler, lightmap format, colour space)
            r.u("B")
            r.align()
            r.u("iiiifiiiii")
        n = r.count(MAX_FILE)
        inline = r.take(n)
        r.align()
        off, size = r.u("QI" if self.v >= 22 else "II")
        path = r.string()
        if size:
            _need(not inline and re.fullmatch(r"[A-Za-z0-9_.\-]{1,64}\.resS?", path or ""), "%s: its pixels are in %r, "
                  "which this reader does not open" % (what, path))
            top = _top_mip(fmt, w, h)   # (only the top mip is read: the mips after it are not used)
            if top:
                size = min(size, top)
            _need(size <= MAX_FILE, "%s: over %d MB" % (what, MAX_FILE >> 20))
            data = self.resource(path, off, size)
        else:
            data = inline
        return w, h, _texture_rgba(fmt, w, h, data, what)

    def sprite(self, o):
        """{name, rect (x, y, w, h: y from the bottom), pivot (x, y: 0-1, y up), texture (an object here)}; a sprite
        packed in a Sprite Atlas also atlas_rect and atlas_offset (atlas_rect in the texture, atlas_offset in the
        rect) and, packed tight, mesh (its triangles in the rect, pixels from its bottom left)."""
        what = "%s sprite" % self.what
        r = _R(self.d, o[1], what, o[1] + o[2])
        s = {"name": r.string()}
        what = "%s sprite %s" % (self.what, s["name"])
        s["rect"] = r.u("ffff")
        r.u("ff")
        r.u("ffff")
        ppu = r.u("f")
        s["pivot"] = r.u("ff")
        r.u("I")
        r.u("B")
        r.align()
        s["key"] = r.take(24)            # (the render data key)
        for _ in range(r.count(1024)):   # (atlas tags)
            r.string()
        atlas_file, atlas = r.u("iq")
        packed = 0
        if atlas:   # (packed in a Sprite Atlas: the atlas holds its texture and where it is in it)
            _need(atlas_file == 0 and atlas in self._by_id and self._by_id[atlas][3] == ATLAS_CLASS, "%s: its "
                  "Sprite Atlas is in another file: not read" % what)
            d = self._atlas(atlas).get(s["key"])
            _need(d, "%s: its Sprite Atlas has no picture of it" % what)
            tf, tid, s["atlas_rect"], s["atlas_offset"], packed = d
            _need(tf == 0 and tid in self._by_id and self._by_id[tid][3] == 28, "%s: its atlas texture is in "
                  "another file: not read" % what)
            _need(not (packed >> 2) & 15, "%s is rotated in its Sprite Atlas: not read" % what)
            s["texture"] = self._by_id[tid]
            r.u("iq")                    # (its own texture: the atlas's)
        else:
            tf, tid = r.u("iq")
            _need(tf == 0 and tid in self._by_id and self._by_id[tid][3] == 28, "%s: its texture is in another "
                  "file: not read" % what)
            s["texture"] = self._by_id[tid]
        r.u("iq")                        # (alpha texture)
        new = self.v >= 22
        if new:
            for _ in range(r.count(64)):     # (secondary textures: 2021.3)
                r.u("iq")
                r.string()
        sub = 48 if new else 44              # (2017.2's sub-meshes have no base vertex)
        r.take(sub * r.count(MAX_LIST, sub))   # (sub-meshes)
        index = r.take(r.count(MAX_FILE))    # (index buffer: u16)
        r.align()
        nv = r.u("I") if new else r.u("II")[1]   # (vertex count; 2017.2: the current channels first)
        channels = [r.take(4) for _ in range(r.count(64, 4))]   # (stream, offset, format, dimension)
        vdata = r.take(r.count(MAX_FILE))    # (vertex data)
        r.align()
        if new:
            r.take(64 * r.count(MAX_LIST, 64))   # (bind poses: 2021.3)
        r.u("ffff")
        r.u("ff")
        r.u("ff")
        settings = r.u("I")
        if atlas:
            if not packed & 2:   # (packed tight: other sprites may lie in its rect, so only its mesh is its own)
                s["mesh"] = _sprite_mesh(index, nv, channels, vdata, ppu, s, new, what)
        else:
            _need(not (settings & 1) and not (settings >> 2) & 15, "%s is packed tight or rotated: not read" % what)
        return s

    def sprite_frames(self, prefix, group=None):
        """The frames of the Sprites named <prefix><n>, in the order of n. group: the first 8 hex digits of their
        render data key (the picture they were cut from), when two sets of sprites have the same names."""
        groups = self.named(213)
        found = []
        for name, objs in groups.items():
            m = re.fullmatch(re.escape(prefix) + r"(\d{1,4})", name)
            if m:
                if group is not None:
                    objs = [o for o in objs if self._key(o)[:4].hex() == group.lower()]
                    if not objs:
                        continue
                if len(objs) != 1:
                    sets = sorted({self._key(o)[:4].hex() for o in objs})
                    _need(group is None and len(sets) == len(objs), "%s: %d sprites are named %s, not told apart by "
                          "their pictures" % (self.what, len(objs), name))
                    raise PcGameError("%s: %d sprites are named %s, cut from %d pictures: name one after the prefix, "
                                      "sprites/%s/<set> (sets %s)" % (self.what, len(objs), name, len(sets), prefix,
                                                                      ", ".join(sets)))
                found.append((int(m.group(1)), name, objs[0]))
        _need(found, "%s has no sprites %s0, %s1 ...%s" % (self.what, prefix, prefix, "" if group is None else
                                                            " of the set %s" % group))
        _need(len(found) <= MAX_FRAMES, "%s: over %d sprites %s<n>" % (self.what, MAX_FRAMES, prefix))
        found.sort()
        tex, out, total = {}, [], 0
        for _n, name, o in found:
            s = self.sprite(o)
            t = s["texture"]
            if t[0] not in tex:
                if len(tex) >= 2:   # (at most two decoded textures held at once)
                    tex.pop(next(iter(tex)))
                tex[t[0]] = self.texture(t)
            tw, th, rgba = tex[t[0]]
            x, y, w, h = s["rect"]
            _need(all(-1e6 < v < 1e6 for v in (x, y, w, h)), "%s sprite %s: its rect is damaged" % (self.what, name))
            ix, iy, iw, ih = (round(v) for v in (x, y, w, h))
            _need(all(abs(a - b) < 0.01 for a, b in zip((x, y, w, h), (ix, iy, iw, ih))), "%s sprite %s: its rect "
                  "is not whole pixels" % (self.what, name))
            total += 4 * max(iw, 0) * max(ih, 0)
            _need(total <= MAX_OUT, "%s sprites %s: their frames are over %d MB" % (self.what, prefix, MAX_OUT >> 20))
            px, py = s["pivot"]
            _need(all(-4 <= v <= 5 for v in (px, py)), "%s sprite %s: its pivot is far outside it" % (self.what, name))
            if "atlas_rect" in s:   # (its picture, trimmed, at atlas_rect in the atlas texture; atlas_offset in it)
                vals = s["atlas_rect"] + s["atlas_offset"]
                _need(all(-1e6 < v < 1e6 for v in vals), "%s sprite %s: its place in its Sprite Atlas is damaged" % (
                    self.what, name))
                ax, ay, aw, ah, ox, oy = (round(v) for v in vals)
                _need(all(abs(a - b) < 0.01 for a, b in zip(vals, (ax, ay, aw, ah, ox, oy))) and 0 <= ox and
                      0 <= oy and ox + aw <= iw and oy + ah <= ih, "%s sprite %s: its place in its Sprite Atlas is "
                      "not whole pixels inside its rect" % (self.what, name))
                part = _crop(tw, th, rgba, ax, th - ay - ah, aw, ah, "%s sprite %s" % (self.what, name))
                pix = bytearray(4 * iw * ih)
                top = ih - oy - ah
                for row in range(ah):
                    at = 4 * ((top + row) * iw + ox)
                    pix[at:at + 4 * aw] = part[4 * aw * row:4 * aw * (row + 1)]
                pix = bytes(pix)
                if "mesh" in s:   # (packed tight: only what its mesh covers is its own)
                    pix = _mesh_mask(pix, iw, ih, s["mesh"])
            else:
                pix = _crop(tw, th, rgba, ix, th - iy - ih, iw, ih, "%s sprite %s" % (self.what, name))
            out.append((name, iw, ih, round(px * iw), round((1 - py) * ih), pix))
        return out

    def audio(self, key):
        """The AudioClip (class 83) whose name, spaces as "_", is key: its FSB5 bank in the .resource file next to the
        .assets (one sample) as fsb5_sound gives it (a WAVE of 16-bit PCM, or an Ogg file of Vorbis)."""
        what = "%s sound %s" % (self.what, key)
        objs = self.named(83).get(key)
        _need(objs, "%s has no sound %s (spaces in names are written _)" % (self.what, key))
        _need(len(objs) == 1, "%s: %d sounds are named %s" % (self.what, len(objs), key))
        r = _R(self.d, objs[0][1], what, objs[0][1] + objs[0][2])
        r.string()
        r.u("iiii")
        r.u("f")
        r.u("BB")
        r.align()
        r.u("i")
        r.u("BBB")
        r.align()
        path = r.string()
        off, size = r.u("QQ")
        _need(re.fullmatch(r"[A-Za-z0-9_.\-]{1,64}\.(resource|resS)", path or ""), "%s: its data is in %r, which this "
              "reader does not open" % (what, path))
        _need(60 <= size <= MAX_FILE, "%s: %d bytes" % (what, size))
        return fsb5_sound(self.resource(path, off, size), what)

    def texture_frame(self, name):
        objs = self.named(28).get(name)
        _need(objs, "%s has no texture %s (spaces in names are written _)" % (self.what, name))
        _need(len(objs) == 1, "%s: %d textures are named %s" % (self.what, len(objs), name))
        w, h, rgba = self.texture(objs[0])
        return [(name, w, h, 0, 0, rgba)]


FSB_RATES = {1: 8000, 2: 11000, 3: 11025, 4: 16000, 5: 22050, 6: 24000, 7: 32000, 8: 44100, 9: 48000, 10: 96000}
MAX_WAV_RATE = 48000


def _wav(pcm, ch, rate):
    """A RIFF WAVE of 16-bit PCM (bytes, little-endian, interleaved)."""
    return (b"RIFF" + struct.pack("<I", 36 + len(pcm)) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, ch, rate,
                                                                                    rate * 2 * ch, 2 * ch, 16)
            + b"data" + struct.pack("<I", len(pcm)) + pcm)


def fsb5_sound(data, what):
    """An FMOD FSB5 bank of one sample (Unity's AudioClip) as a sound file: 16-bit PCM (codec 2) as a WAVE, over 48
    kHz cut to 48 kHz or less by averaging each n frames (n the least that does: 96 kHz -> 48 kHz); Vorbis (codec 15)
    as an Ogg Vorbis file, its headers rebuilt by hodlib/fsb5vorbis.py (to_wav has ffmpeg decode it)."""
    from array import array
    _need(len(data) >= 60 and data[:4] == b"FSB5", "%s is not an FSB5 bank" % what)
    _ver, n, shdr, names, dsize, mode = struct.unpack_from("<IIIIII", data, 4)
    _need(mode in (2, 15), "%s: FSB5 codec %d is not read (2, 16-bit PCM, and 15, Vorbis, are)" % (what, mode))
    _need(n == 1, "%s: a bank of %d sounds (one is read)" % (what, n))
    _need(60 + shdr + names + dsize <= len(data), "%s: damaged (its sizes)" % what)
    raw = struct.unpack_from("<Q", data, 60)[0]
    more, rate, ch = raw & 1, FSB_RATES.get((raw >> 1) & 15), ((raw >> 5) & 1) + 1
    at, end, crc = 68, 60 + shdr, None
    while more:   # (extra chunks: type 1 the channels, 2 the real rate, 11 the Vorbis setup header's CRC-32)
        _need(at + 4 <= end, "%s: damaged (a sample chunk)" % what)
        c = struct.unpack_from("<I", data, at)[0]
        more, csize, ctype = c & 1, (c >> 1) & 0xFFFFFF, (c >> 25) & 0x7F
        _need(at + 4 + csize <= end, "%s: damaged (a sample chunk's size)" % what)
        if ctype == 1 and csize >= 1:
            ch = data[at + 4]
        elif ctype == 2 and csize >= 4:
            rate = struct.unpack_from("<I", data, at + 4)[0]
        elif ctype == 11 and csize >= 4:
            crc = struct.unpack_from("<I", data, at + 4)[0]
        at += 4 + csize
    _need(rate is not None and 1000 <= rate <= 192000, "%s: its rate is not known" % what)
    _need(1 <= ch <= 8, "%s: %d channels" % (what, ch))
    body = data[60 + shdr + names + ((raw >> 6) & 0x0FFFFFF) * 32:60 + shdr + names + dsize]
    if mode == 15:
        _need(crc is not None, "%s: a Vorbis sample without its setup header's CRC-32 (chunk 11)" % what)
        from . import fsb5vorbis
        try:
            return fsb5vorbis.rebuild(ch, rate, crc, body, (raw >> 34) & 0x3FFFFFFF, what)
        except fsb5vorbis.Fsb5VorbisError as e:
            raise PcGameError(str(e)) from None
    _need(ch <= 2, "%s: %d channels (16-bit PCM is read mono or stereo)" % (what, ch))
    body = body[:len(body) - len(body) % (2 * ch)]
    _need(body, "%s is empty" % what)
    k = -(-rate // MAX_WAV_RATE)
    if k > 1:
        s = array("h")
        s.frombytes(body)
        if struct.pack("=H", 1) != b"\x01\x00":
            s.byteswap()
        frames = len(s) // ch // k
        out = array("h", [sum(s[(f * k + j) * ch + c] for j in range(k)) // k for f in range(frames) for c in range(ch)])
        if struct.pack("=H", 1) != b"\x01\x00":
            out.byteswap()
        body, rate = out.tobytes(), rate // k
        _need(body, "%s is empty" % what)
    return _wav(body, ch, rate)


# ------------------------------------------------------------------------------------------------ the folder

class Game:
    """The install folder of a GameMaker or Unity game, from its program's path (dumps.open_dump kind "pc-game")."""
    kind = "pc-game"
    codeless = True    # (no game code: a release is told by its files' sha256, resources.py)

    def __init__(self, exe):
        _need(os.path.isfile(exe), "there is no file there")
        _need(exe.lower().endswith(".exe"), "choose the game's program (its .exe) in the game's folder")
        self.folder = os.path.dirname(os.path.abspath(exe))
        self.exe = os.path.basename(exe)
        stem = self.exe[:-4]
        if os.path.isfile(os.path.join(self.folder, "data.win")):
            self.engine = "gamemaker"
        elif os.path.isfile(os.path.join(self.folder, stem + "_Data", "globalgamemanagers")):
            self.engine = "unity"
        else:
            raise PcGameError("%s's folder has neither a data.win (GameMaker) nor a %s_Data folder (Unity): choose "
                              "the game's own program in the folder where it is installed" % (self.exe, stem))
        game = GAMES.get(self.exe.lower())
        self.ident = {"exe": self.exe.lower(), "engine": self.engine}
        self.label = "%s (%s)" % (game, self.exe) if game else "a %s game's folder (%s)" % (
            "GameMaker" if self.engine == "gamemaker" else "Unity", self.exe)
        self.size = 0
        self._gm = None
        self._unity = {}

    def close(self):
        self._gm, self._unity = None, {}

    def _disk(self, parts):
        p = os.path.join(self.folder, *parts)
        real, base = os.path.realpath(p), os.path.realpath(self.folder)
        try:
            inside = os.path.commonpath([real, base]) == base
        except ValueError:   # (a link to another drive)
            inside = False
        _need(inside, "a path leaves the game's folder")
        return p

    def _whole(self, parts, limit):
        p = self._disk(parts)
        _need(os.path.isfile(p), "%s is not in the game's folder" % "/".join(parts))
        _need(os.path.getsize(p) <= limit, "%s is larger than %d MB" % ("/".join(parts), limit >> 20))
        try:
            with open(p, "rb") as f:
                return f.read()
        except OSError as e:
            raise PcGameError("%s cannot be read (%s)" % ("/".join(parts), e.strerror or e)) from None

    def _range(self, parts, off, size):
        p = self._disk(parts)
        _need(os.path.isfile(p), "%s is not in the game's folder" % "/".join(parts))
        _need(off + size <= os.path.getsize(p), "a read past the end of %s" % "/".join(parts))
        try:
            with open(p, "rb") as f:
                f.seek(off)
                return f.read(size)
        except OSError as e:
            raise PcGameError("%s cannot be read (%s)" % ("/".join(parts), e.strerror or e)) from None

    def _unity_file(self, parts):
        key = "/".join(parts)
        if key not in self._unity:
            folder = parts[:-1]
            self._unity = {key: UnityFile(self._whole(parts, MAX_ASSETS), key,
                                          lambda name, off, size: self._range(folder + [name], off, size))}
        return self._unity[key]

    def read_file(self, path):
        _need(isinstance(path, str) and PATH_RE.match(path) and not any(x in (".", "..") for x in path.split("/")),
              "%r is not a path in the game's folder" % (path,))
        parts = path.split("/")
        for k in range(1, len(parts)):
            if parts[k - 1].lower() == "data.win" and self.engine == "gamemaker" and parts[k] == "sprites" \
                    and len(parts) == k + 2:
                if self._gm is None:
                    self._gm = GmData(self._whole(parts[:k], MAX_DATA), "/".join(parts[:k]))
                return pack_frames(self._gm.frames(parts[k + 1]))
            if parts[k - 1].lower() == "data.win" and self.engine == "gamemaker" and parts[k] == "sounds" \
                    and len(parts) == k + 2:
                if self._gm is None:
                    self._gm = GmData(self._whole(parts[:k], MAX_DATA), "/".join(parts[:k]))
                return self._gm.sound(parts[k + 1])
            if parts[k - 1].lower().endswith(".assets") and self.engine == "unity" and (
                    (len(parts) == k + 2 and parts[k] in ("sprites", "textures", "sounds")) or
                    (len(parts) == k + 3 and parts[k] == "sprites" and SET_RE.match(parts[k + 2]))):
                u = self._unity_file(parts[:k])
                if parts[k] == "sounds":
                    return u.audio(parts[k + 1])
                return pack_frames(u.sprite_frames(parts[k + 1], parts[k + 2] if len(parts) == k + 3 else None)
                                   if parts[k] == "sprites" else u.texture_frame(parts[k + 1]))
        return self._whole(parts, MAX_FILE)

    def read_range(self, offset, size):
        raise PcGameError("a game's folder is read by file paths, not ranges")

    def listing(self, folder=""):
        """{name: {dir, size}} of a folder."""
        parts = [x for x in folder.split("/") if x]
        p = self._disk(parts) if parts else self.folder
        _need(os.path.isdir(p), "%s is not a folder in the game's folder" % folder)
        return {n: {"dir": os.path.isdir(os.path.join(p, n)),
                    "size": 0 if os.path.isdir(os.path.join(p, n)) else os.path.getsize(os.path.join(p, n))}
                for n in sorted(os.listdir(p))}


def frames_path(path):
    """True for a path into a game's data that gives FRAMES (rom-sprite's pc-frames, rom-icon's file)."""
    if not (isinstance(path, str) and PATH_RE.match(path)):
        return False
    parts = path.split("/")
    return len(parts) >= 3 and ((parts[-3].lower() == "data.win" and parts[-2] == "sprites") or
                                (parts[-3].lower().endswith(".assets") and parts[-2] in ("sprites", "textures")) or
                                (len(parts) >= 4 and parts[-4].lower().endswith(".assets") and parts[-3] == "sprites"
                                 and bool(SET_RE.match(parts[-1]))))


def sound_path(path):
    """True for a path that gives a sound (rom-sound's pc-wav): into a game's data (a WAVE), or an .ogg file in the
    game's folder (Ogg Vorbis, decoded by ffmpeg: to_wav)."""
    if not (isinstance(path, str) and PATH_RE.match(path)):
        return False
    parts = path.split("/")
    if parts[-1].lower().endswith(".ogg"):
        return True
    return len(parts) >= 3 and parts[-2] == "sounds" and (parts[-3].lower() == "data.win" or
                                                           parts[-3].lower().endswith(".assets"))


def to_wav(data, what, seconds=20.0):
    """A sound's bytes as a RIFF WAVE: a WAVE as it is; an Ogg Vorbis file (Luna Nights' music, data/*.ogg) decoded
    by ffmpeg (hodlib/ffmpegtools.py: the tools' own copy, the toolchain's, beside the tools or PATH) to 16-bit PCM,
    its first `seconds` (+1) only, at its own rate."""
    if data[:4] == b"RIFF":
        return data
    _need(data[:4] == b"OggS", "%s is neither a WAVE nor an Ogg file" % what)
    import subprocess
    import tempfile
    from . import ffmpegtools
    exe = ffmpegtools.path()
    _need(exe, "%s is Ogg Vorbis, which needs ffmpeg: it is not set up (the Music tab's \"Get ffmpeg\" fetches it, or "
               "put ffmpeg.exe in tools/ffmpeg)" % what)
    with tempfile.TemporaryDirectory(prefix="hodpcg_") as d:
        inp, out = os.path.join(d, "in.ogg"), os.path.join(d, "out.wav")
        with open(inp, "wb") as f:
            f.write(data)
        try:
            r = subprocess.run([exe, "-v", "error", "-nostdin", "-y", *ffmpegtools.input_args(inp, "ogg"), "-t", "%.3f" % (seconds + 1),
                                "-map_metadata", "-1", "-c:a", "pcm_s16le", "-f", "wav", out],
                               capture_output=True, timeout=120,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, subprocess.TimeoutExpired) as e:
            raise PcGameError("%s: ffmpeg could not run (%s)" % (what, e)) from None
        _need(r.returncode == 0 and os.path.isfile(out), "%s: ffmpeg cannot read it (%s)" % (
            what, r.stderr.decode("utf-8", "replace").strip()[:200]))
        _need(os.path.getsize(out) <= MAX_FILE, "%s: over %d MB decoded" % (what, MAX_FILE >> 20))
        with open(out, "rb") as f:
            return f.read()


# ------------------------------------------------------------------------------------------------ the converter

def _five(rgb):
    return tuple(c >> 3 for c in rgb)


class Frames:
    """FRAMES as HoD's 4-bit frames: frame(n) -> (x, y, w, h, px) (0 transparent: alpha under 128; 1-15), trimmed,
    its origin at `origin` (game: the frame's own; bottom-center, center, top-left: of the untrimmed frame; [x, y]);
    palette(i) -> 16 (r, g, b) of 5 bits (index 0 unused): "sheet" one palette (i 0) from every frame, "cell" palette
    i from frame i. Colours are reduced to 5 bits a channel, then to `colours` with Pillow's median cut (no
    dithering), as hodlib/dxlib.Sheet does."""

    def __init__(self, data, what="the frames", origin="game", palette="sheet", colours=15):
        self.what = what
        self.frames = unpack_frames(data, what)
        self.count = len(self.frames)
        self.origin, self.mode, self.colours = origin, palette, colours
        self._pal = {}

    def _rgb(self, n):
        _need(0 <= n < self.count, "%s has frames 0 to %d, not %d" % (self.what, self.count - 1, n))
        p = self.frames[n][5]
        return [None if p[i + 3] < 128 else _five(p[i:i + 3]) for i in range(0, len(p), 4)]

    def _quantize(self, pixels):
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
        return sorted({_five(pal[i:i + 3]) for i in range(0, len(pal), 3)})[:self.colours]

    def palette5(self, i):
        if self.mode == "sheet":
            _need(i == 0, "%s: one palette for every frame (index 0)" % self.what)
        if i not in self._pal:
            if self.mode == "sheet":
                px = []
                for n in range(self.count):
                    px += self._rgb(n)
            else:
                px = self._rgb(i)
            self._pal[i] = self._quantize(px)
        return self._pal[i]

    def palette(self, i):
        cols = self.palette5(i)
        return [(0, 0, 0)] + list(cols) + [(0, 0, 0)] * (15 - len(cols))

    def frame(self, n):
        px = self._rgb(n)
        cols = self.palette5(0 if self.mode == "sheet" else n)
        near = {}

        def index(c):
            if c not in near:
                near[c] = 1 + min(range(len(cols)), key=lambda k: (sum((a - b) ** 2 for a, b in zip(c, cols[k])), k))
            return near[c]
        idx = [0 if c is None else index(c) for c in px]
        _name, cw, ch, gx, gy, _p = self.frames[n]
        if isinstance(self.origin, (list, tuple)):
            ax, ay = self.origin
        else:
            ax, ay = {"game": (gx, gy), "bottom-center": (cw // 2, ch), "center": (cw // 2, ch // 2),
                      "top-left": (0, 0)}[self.origin]
        rows = [y for y in range(ch) if any(idx[y * cw:(y + 1) * cw])]
        if not rows:
            return (0, 0, 0, 0, [])
        xs = [x for x in range(cw) if any(idx[y * cw + x] for y in rows)]
        x0, x1, y0, y1 = xs[0], xs[-1] + 1, rows[0], rows[-1] + 1
        return (x0 - ax, y0 - ay, x1 - x0, y1 - y0, [idx[y * cw + x] for y in range(y0, y1) for x in range(x0, x1)])


def picture_rgba(data, frame, rect, what="the picture"):
    """(w, h, [(r, g, b, a)]) of rect [x, y, w, h] of frame n of FRAMES (rect None: the whole frame), alpha under 128
    transparent, the rest opaque (an icon)."""
    fl = unpack_frames(data, what)
    _need(0 <= frame < len(fl), "%s has frames 0 to %d, not %d" % (what, len(fl) - 1, frame))
    _n, w, h, _ox, _oy, p = fl[frame]
    x, y, cw, ch = rect if rect is not None else (0, 0, w, h)
    sub = _crop(w, h, p, x, y, cw, ch, what)
    return cw, ch, [(0, 0, 0, 0) if sub[i + 3] < 128 else tuple(sub[i:i + 3]) + (255,) for i in range(0, len(sub), 4)]
