"""J2ME (Java phone) games as a ROM-art source: the player's own Castlevania: Order of Shadows (Konami, 2007-2008)
.jar, or a .zip holding it (docs/research/ROM_ART_RECIPES.md 22).

Only reads: the .jar is opened as a zip, never changed, extracted to disk or run, and every count, size and offset read
from it is checked before it is used (the file is untrusted input).

The two kinds of release (v1.0.8, English), told apart by the .jar's sha256 (BUILDS):
  generic   "Castlevania Order of Shadows (2008)(Konami Digital Entertainment)(v1.0.8).jar": 324 entries, 62 classes,
            plain MIDP 2.0 calls.
  a1000     the Motorola A1000 build: "...(v1.0.8)(a).jar" in the same collection and the separate
            "Castlevania-Order-of-Shadows_J2ME_EN_v108-Motorola-A1000.jar" are the same file byte for byte (332
            entries): 70 classes, the generic build's plus stand-ins for Motorola's com/hellomoto/fullscreen and
            Nokia's com/nokia/mid/ui and sound classes; four game classes (am, ba, d, e) and the manifest differ.
  Every one of the 261 data entries (the 260 numbered resources and metainfo.bin) is byte for byte the same in both,
  so a recipe reads either. Another .jar whose manifest names this game (MIDlet-Name "Castlevania Order of Shadows",
  vendor Konami) and that holds metainfo.bin is read too (build "other"); a mod pins the files it takes by sha256.
  The manifest names an icon.png that neither .jar holds.

What the .jar holds (worked out from the files and the game's classes, disassembled with javap; ROM_ART_RECIPES 22):
  metainfo.bin (big-endian): u32 its own size, u32 n (260), u32, u32 m (bytes of properties); n records of four u32
      (resource number, offset, size, 0: the offsets of a packed layout the .jar does not use: each resource is its
      own entry, named by its number, "0" ... "259"); then until the end, per resource that has any: u32 number, u32
      count, then count values, each u32 type 0 (an int, u32) or 1 (a string, bytes to a 0). Class ai reads it; the
      properties of a picture are [kind, frame width] (class p: frame width w > 0 makes the picture's frames cells w
      wide and the picture's full height, left to right; no width: the whole picture is one frame). Kind 1 marks
      sprites and pictures, 0 the room tilesets (frame width 8: 8x8 tiles in one row).
  0-29, 35-93, 228-236  indexed PNG pictures (sprite sheets: 35 and 36 Desmond, 5-29 enemies and bosses; 40 the
      items, 8x8 each; fonts 0 and 1; logos and title art).
  30-34  "DAC v1.0" files (behaviour scripts, not read).
  93-185 31 rooms, three resources each from 93: k the tileset (a PNG one tile high, 8x8 tiles), k+1 the tile map
      (big-endian u32 8, w, h, then w*h u32 tile numbers, row by row), k+2 the room's "ssguile v1.1" file
      (little-endian: 16 bytes of magic, u32 8, w, h, w*h u32 cell flags (collision; bits 1, 2, 8, 16, 32, 64 seen),
      u32 object count, then each object u32 type, count c, x, y (cells) and c u32 values; "ssguile end" closes it).
      Type 2 objects are enemies: value 0 the enemy's kind (its line in resource 259, the enemy names), value 3 its
      sprite sheet (class aw builds class g from them).
  186-227 Standard MIDI files (music and effects).
  237-259 text (CR LF lines): 258 the item names, 259 the enemy names.
"""
import hashlib
import io
import re
import struct
import zipfile
import zlib

from . import ziputil
from .dumps import DumpError

GAME_CODE = "OOS-J2ME"
GAME_NAME = "Castlevania: Order of Shadows (J2ME)"
MIDLET_NAME = "Castlevania Order of Shadows"
MIDLET_VENDOR = "Konami Digital Entertainment"
# (the .jar's sha256 -> (build id, words); ROM_ART_RECIPES.md 22.1)
BUILDS = {
    "a111a4225cbd71b977df92afaf88aa0ebc154e23cecbad060cd036b123c60521":
        ("generic", "v1.0.8, the generic MIDP 2.0 build"),
    "204914102c42e0974cef681e62987d31f3f53b8f3923879ce27edcc857089fdd":
        ("a1000", "v1.0.8, the Motorola A1000 build"),
}
META = "metainfo.bin"
MAX_JAR = 16 << 20          # (a phone game's .jar: this one is 350 KB)
MAX_ENTRY = 4 << 20         # (one entry, unpacked)
MAX_ENTRIES = 4096
MAX_JARS = 16               # (.jar files looked at inside a .zip)
MAX_RESOURCES = 4096
MAX_SIDE = 4096             # (a picture's side)
MAX_ROOM_CELLS = 1 << 16    # (a room's cells: the largest here is 127 x 21)
TILE = 8
PATH_RE = re.compile(r"(?:0|[1-9][0-9]{0,3}|metainfo\.bin)\Z")
MIDI_RE = re.compile(r"(?:0|[1-9][0-9]{0,3})\Z")
SSGUILE = b"ssguile v1.1    "
OBJECT_ENEMY = 2
ENEMY_NAMES = 259


class J2meError(DumpError):
    """A .jar, a .zip or a resource in it that cannot be read as asked."""


def _need(cond, what):
    if not cond:
        raise J2meError(what)


def good_path(path):
    """A resource of the .jar as recipes name it: its number ("35") or metainfo.bin."""
    return isinstance(path, str) and bool(PATH_RE.match(path))


def _manifest(z):
    try:
        info = z.getinfo("META-INF/MANIFEST.MF")
    except KeyError:
        return {}
    if info.file_size > 64 << 10:
        return {}
    try:
        raw = z.read(info)
    except (zipfile.BadZipFile, NotImplementedError, RuntimeError, EOFError, zlib.error):
        return {}   # (an encrypted or damaged manifest: not this game)
    out = {}
    for line in raw.decode("latin-1").splitlines():
        k, _, v = line.partition(":")
        if v:
            out[k.strip()] = v.strip()
    return out


def _is_game(z):
    m = _manifest(z)
    return m.get("MIDlet-Name") == MIDLET_NAME and m.get("MIDlet-Vendor") == MIDLET_VENDOR and META in z.namelist()


class Jar:
    """The player's Order of Shadows .jar (dumps.open_dump kind "j2me-jar"): the .jar itself, or a .zip holding one or
    more .jar files (the first whose sha256 is a known build, else the first that is this game). read_file(name) ->
    a resource's bytes ("35", "metainfo.bin")."""
    kind = "j2me-jar"

    def __init__(self, path=None, *, data=None):
        if data is None:
            with open(path, "rb") as f:
                data = f.read(MAX_JAR + 1)
            _need(len(data) <= MAX_JAR, "larger than %d MB: not a phone game's .jar (or a .zip of one)" % (
                MAX_JAR >> 20))
        self.member = None   # (the .jar's name inside a .zip)
        self.builds = []     # (every build found in a .zip, in its order)
        jar = self._find(data)
        self.jar_sha256 = hashlib.sha256(jar).hexdigest()
        self.build, words = BUILDS.get(self.jar_sha256, ("other", "a release whose .jar the tools do not know"))
        self.zip = self._open(jar)
        self.game_code = GAME_CODE
        self.ident = {"game_code": GAME_CODE, "build": self.build}
        self.label = "%s, %s%s" % (GAME_NAME, words, " (%s in the zip)" % self.member if self.member else "")
        self.size = len(jar)
        self._meta = None
        self._rooms = None

    # -------------------------------------------------------------------- opening
    @staticmethod
    def _open(blob):
        try:
            z = ziputil.SafeZip(io.BytesIO(blob))
        except (zipfile.BadZipFile, ValueError, NotImplementedError) as e:
            raise J2meError("not a .jar or .zip this reader can open (%s)" % e) from None
        _need(len(z.infolist()) <= MAX_ENTRIES, "holds more than %d files: not a phone game" % MAX_ENTRIES)
        return z

    def _find(self, data):
        z = self._open(data)
        if _is_game(z):
            return data
        jars = [i for i in z.infolist() if i.filename.lower().endswith(".jar") and not i.is_dir()][:MAX_JARS]
        _need(jars, "neither Castlevania: Order of Shadows's .jar nor a .zip holding it (no .jar in it, and its "
              "manifest does not name the game)")
        found = []
        for i in jars:
            if i.file_size > MAX_JAR:
                continue
            try:
                blob = z.read(i)
                inner = self._open(blob)
            except (J2meError, zipfile.BadZipFile, NotImplementedError, RuntimeError, zlib.error):
                continue
            if _is_game(inner):
                sha = hashlib.sha256(blob).hexdigest()
                found.append((i.filename, sha, blob))
        _need(found, "the zip holds no .jar of Castlevania: Order of Shadows")
        self.builds = [BUILDS.get(sha, ("other",))[0] for _, sha, _ in found]
        name, _sha, blob = next((f for f in found if f[1] in BUILDS), found[0])
        self.member = name
        return blob

    def close(self):
        self.zip.close()

    def content_sha256(self):
        """The .jar's sha256 (also when it came out of a .zip): resources' whole-dump check (dumps.dump_sha256)."""
        return self.jar_sha256

    # -------------------------------------------------------------------- reading
    def read_file(self, path):
        _need(good_path(path), "%r is not a resource of the .jar (a number such as 35, or metainfo.bin)" % (path,))
        try:
            info = self.zip.getinfo(path)
        except KeyError:
            raise J2meError("the .jar has no resource %s" % path) from None
        _need(info.file_size <= MAX_ENTRY, "resource %s is larger than %d MB" % (path, MAX_ENTRY >> 20))
        try:
            return self.zip.read(info)
        except (zipfile.BadZipFile, NotImplementedError, RuntimeError, EOFError, zlib.error) as e:
            raise J2meError("resource %s cannot be read (%s)" % (path, e)) from None

    def read_range(self, offset, size):
        raise J2meError("a .jar is read by resource numbers, not ranges")

    def listing(self, folder=""):
        """{name: {dir, size}} of the .jar's resources (only the numbered ones and metainfo.bin)."""
        _need(folder in ("", "/"), "a .jar's resources are not in folders")
        return {i.filename: {"dir": False, "size": i.file_size} for i in self.zip.infolist()
                if good_path(i.filename)}

    def meta(self):
        if self._meta is None:
            self._meta = metainfo(self.read_file(META))
        return self._meta


# ------------------------------------------------------------------------------------------------ metainfo.bin

def metainfo(data):
    """metainfo.bin -> {resource number: [property, ...]} (ints and strings; resources with none are left out)."""
    _need(len(data) >= 16, "metainfo.bin is too short")
    size, n, _x, m = struct.unpack_from(">IIII", data, 0)
    _need(n <= MAX_RESOURCES, "metainfo.bin lists %d resources (at most %d)" % (n, MAX_RESOURCES))
    p = 16 + 16 * n
    _need(p + m == len(data) and size == len(data), "metainfo.bin's sizes do not match the file")
    props = {}
    while p < len(data):
        _need(p + 8 <= len(data), "metainfo.bin ends inside a resource's properties")
        rid, k = struct.unpack_from(">II", data, p)
        p += 8
        _need(rid < n and k <= 64, "metainfo.bin: damaged properties at byte %d" % (p - 8))
        vals = []
        for _ in range(k):
            _need(p + 4 <= len(data), "metainfo.bin ends inside a property")
            t = struct.unpack_from(">I", data, p)[0]
            p += 4
            if t == 0:
                _need(p + 4 <= len(data), "metainfo.bin ends inside a property")
                vals.append(struct.unpack_from(">i", data, p)[0])
                p += 4
            elif t == 1:
                e = data.find(b"\0", p)
                _need(e >= 0, "metainfo.bin ends inside a string")
                vals.append(data[p:e].decode("latin-1"))
                p = e + 1
            else:
                raise J2meError("metainfo.bin: unknown property type %d at byte %d" % (t, p - 4))
        props[rid] = vals
    return props


def png_size(data, what="the picture"):
    _need(data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR" and len(data) >= 24, "%s is not a PNG" % what)
    w, h = struct.unpack_from(">II", data, 16)
    _need(1 <= w <= MAX_SIDE and 1 <= h <= MAX_SIDE, "%s is %dx%d (1 to %d a side)" % (what, w, h, MAX_SIDE))
    return w, h


def frame_width(props, rid):
    """The frame width the game cuts picture rid by (class p: its second property), or 0 (one frame: the whole)."""
    v = props.get(rid) or []
    w = v[1] if len(v) > 1 and isinstance(v[1], int) else 0
    return w if w > 0 else 0


def frame_rects(png, props, rid):
    """[[x, y, w, h], ...] of picture rid's frames as the game cuts them: cells of its frame width, the picture's full
    height, left to right (a part cell at the right is left out, as the game's width / frame width does)."""
    w, h = png_size(png, "resource %d" % rid)
    fw = frame_width(props, rid)
    if not fw or fw >= w:
        return [[0, 0, w, h]]
    n = w // fw
    _need(n <= MAX_RESOURCES, "resource %d: %d frames (at most %d)" % (rid, n, MAX_RESOURCES))
    return [[i * fw, 0, fw, h] for i in range(n)]


# ------------------------------------------------------------------------------------------------ rooms

def _ints(data, at, n, order, what):
    _need(at + 4 * n <= len(data), "%s ends early" % what)
    return struct.unpack_from("%s%di" % (order, n), data, at)


def room_map(data, what="the tile map"):
    """A tile map resource -> (w, h, [tile number per cell, row by row])."""
    t, w, h = _ints(data, 0, 3, ">", what)
    _need(t == TILE and 1 <= w and 1 <= h and w * h <= MAX_ROOM_CELLS, "%s is not a room's tile map" % what)
    _need(len(data) == 12 + 4 * w * h, "%s's size does not match its %dx%d cells" % (what, w, h))
    return w, h, list(_ints(data, 12, w * h, ">", what))


def room_objects(data, what="the room file"):
    """An "ssguile v1.1" room file -> (w, h, [cell flags], [(type, x, y, [values])])."""
    _need(data[:16] == SSGUILE, "%s is not an ssguile v1.1 room file" % what)
    t, w, h = _ints(data, 16, 3, "<", what)
    _need(t == TILE and 1 <= w and 1 <= h and w * h <= MAX_ROOM_CELLS, "%s: damaged header" % what)
    flags = list(_ints(data, 28, w * h, "<", what))
    p = 28 + 4 * w * h
    (n,) = _ints(data, p, 1, "<", what)
    _need(0 <= n <= 4096, "%s: %d objects" % (what, n))
    p += 4
    objs = []
    for _ in range(n):
        typ, c, x, y = _ints(data, p, 4, "<", what)
        _need(0 <= c <= 30, "%s: an object with %d values" % (what, c))   # (the game's own array holds 30)
        p += 16
        objs.append((typ, x, y, list(_ints(data, p, c, "<", what))))
        p += 4 * c
    return w, h, flags, objs


def rooms(jar):
    """[{"room": i, "tiles": k, "map": k + 1, "file": k + 2, "w", "h" (cells)}] of the .jar's rooms, in resource order:
    every tileset (metainfo kind 0, frame width 8) followed by a tile map and an ssguile file of the same size."""
    cached = getattr(jar, "_rooms", None)
    if cached is not None:
        return cached
    props, out = jar.meta(), []
    for rid in sorted(props):
        v = props[rid]
        if len(v) < 2 or v[0] != 0 or v[1] != TILE:
            continue
        try:
            w, h, _cells = room_map(jar.read_file(str(rid + 1)), "resource %d" % (rid + 1))
            ow, oh, _f, _o = room_objects(jar.read_file(str(rid + 2)), "resource %d" % (rid + 2))
        except J2meError:
            continue
        if (ow, oh) == (w, h):
            out.append({"room": len(out), "tiles": rid, "map": rid + 1, "file": rid + 2, "w": w, "h": h})
    if isinstance(jar, Jar):
        jar._rooms = out
    return out


def tileset_rgba(png, what="the tileset"):
    """A tileset picture -> (h, w, 4) uint8 RGBA (palette transparency kept)."""
    import numpy as np
    from PIL import Image
    png_size(png, what)
    try:
        im = Image.open(io.BytesIO(png))
        im.load()
    except (OSError, ValueError, SyntaxError) as e:
        raise J2meError("%s cannot be read as a PNG (%s)" % (what, e)) from None
    return np.asarray(im.convert("RGBA"), np.uint8)


def room_picture(jar, room, part):
    """A room as the game draws it ("layer": every cell's 8x8 tile) or its tileset's tiles the map uses ("tiles", in
    rows of 16, in tile order) -> (h, w, 4) uint8."""
    import numpy as np
    r = next((x for x in rooms(jar) if x["room"] == room), None)
    _need(r is not None, "Order of Shadows has no room %d" % room)
    tiles = tileset_rgba(jar.read_file(str(r["tiles"])), "resource %d" % r["tiles"])
    _need(tiles.shape[0] >= TILE, "resource %d is shorter than a tile" % r["tiles"])
    count = tiles.shape[1] // TILE
    w, h, cells = room_map(jar.read_file(str(r["map"])), "resource %d" % r["map"])
    _need(all(0 <= c < count for c in cells), "resource %d names a tile its tileset does not have" % r["map"])
    blocks = tiles[:TILE, :count * TILE].reshape(TILE, count, TILE, 4).transpose(1, 0, 2, 3)
    if part == "tiles":
        used = sorted(set(cells))
        cols = 16
        rows = -(-len(used) // cols)
        out = np.zeros((rows * TILE, cols * TILE, 4), np.uint8)
        for i, t in enumerate(used):
            y, x = divmod(i, cols)
            out[y * TILE:(y + 1) * TILE, x * TILE:(x + 1) * TILE] = blocks[t]
        return out
    grid = np.asarray(cells, np.int64).reshape(h, w)
    return blocks[grid].transpose(0, 2, 1, 3, 4).reshape(h * TILE, w * TILE, 4)


# ------------------------------------------------------------------------------------------------ enemies

def text_lines(data):
    return data.decode("latin-1").replace("\r\n", "\n").split("\n")


def enemy_sheets(jar):
    """{sheet resource: (kind, name)} of the enemies the rooms place (type 2 objects: value 0 the kind, its line in
    resource 259; value 3 the sheet). A sheet placed with two kinds keeps the lowest (Skeleton's two kinds share one
    name)."""
    names = text_lines(jar.read_file(str(ENEMY_NAMES)))
    out = {}
    for r in rooms(jar):
        _w, _h, _f, objs = room_objects(jar.read_file(str(r["file"])), "resource %d" % r["file"])
        for typ, _x, _y, v in objs:
            if typ != OBJECT_ENEMY or len(v) < 4:
                continue
            kind, sheet = v[0], v[3]
            if 0 <= kind < len(names) and names[kind] and (sheet not in out or kind < out[sheet][0]):
                out[sheet] = (kind, names[kind].strip())
    return dict(sorted(out.items()))


# ------------------------------------------------------------------------------------------------ sounds

def is_midi(data):
    return data[:4] == b"MThd"


def midi_pcm(data, what, seconds, rate=44100):
    """A MIDI resource rendered by the tools' built-in synthesizer (import_music.synth_midi: square, triangle and sine
    voices by program, noise drums; the same on every PC, no SoundFont) -> (interleaved stereo PCM16 array, rate), at
    most `seconds`."""
    from array import array
    _need(is_midi(data), "%s is not a MIDI file" % what)
    from . import music
    im = music._importer()
    try:
        notes = im.checked_notes(data)
    except ValueError as e:
        raise J2meError("%s: %s" % (what, e)) from None
    # (only what sounds in the first `seconds`: a long song is not rendered whole to keep its start)
    notes = [n[:1] + (min(n[1], seconds),) + n[2:] for n in notes if n[0] < seconds]
    _need(notes, "%s plays no note in its first %g seconds" % (what, seconds))
    st = im.synth_midi(data, rate, notes)
    st = st[:int(seconds * rate)]
    out = array("h")
    out.frombytes(st.astype("<i2").tobytes())
    if array("h", [1]).tobytes()[0] != 1:
        out.byteswap()
    return out, rate
