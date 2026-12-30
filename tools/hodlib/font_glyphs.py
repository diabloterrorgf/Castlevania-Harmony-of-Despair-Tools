"""Glyphs added to the game's fonts (data/arc/font.arc), for the recipe kind font-glyphs (hodlib/recipes.py).

Ported from Dana's (GitHub: DanaCrysalis) CVHDmods tool mods/familiars/tools/font_arrows.py, used with permission:
the archive and glyph-table layout, the DXT1 cell writer and the arrow drawing are Dana's. Text in the European
languages draws only from the three Latin fonts (garricob, arrab, mlscv), which have no arrows; the Japanese fonts
have thin <- ^ -> v but no diagonals (and a different look), so the arrows are drawn here from geometry, bold and at
the Latin fonts' cap height, as Dana's are (the Sword Card's command: "Sword Brothers: arrows + X/Y").

font.arc: big-endian magic 0x19751120, version 1, entry count, then 16-byte entries from +0x10 (name offset, data
offset, size, stored size); names follow; each entry's data is zlib. A font is a DXT1 texture (data/font/NAME.0.dds,
its 16-bit words byte-swapped: Xbox order) and a glyph table (data/font/NNNAME.kbf): "kbf\\0", +0x0D cell width,
+0x0F cell height, +0x14 glyph count, +0x18 offset of the last record (the space, kept last), +0x1C offset of the
texture list; 16-byte records from +0x30, sorted by code except the final space: u32 code, 2 zero bytes, width,
height, x offset (signed), y offset, advance, 5 zero bytes. Record i's pixels sit in grid cell i + 1 (cell 0 is
empty), at (1, 0) in the cell. New records go in code order, so only the glyphs after them move to later cells (their
pixels with them); every other cell's DXT1 blocks are kept as they are.
"""
import hashlib
import math
import struct
import zlib

MAGIC = 0x19751120
FONTS = ("garricob", "arrab", "mlscv")   # (the Latin fonts: Dana found menu descriptions use another than garricob)
# glyph sets a recipe may ask for: name -> {code: direction in degrees (0 right, counter-clockwise)}
SETS = {"arrows": {0x2190: 180, 0x2191: 90, 0x2192: 0, 0x2193: 270, 0x2196: 135, 0x2197: 45, 0x2198: 315, 0x2199: 225}}


class FontError(ValueError):
    """A font.arc (or a font in it) that is not laid out as expected."""


# ---------------------------------------------------------------- the archive
def read_arc(data):
    """[[name, raw bytes]] of a font.arc."""
    if len(data) < 16:
        raise FontError("font.arc is too short")
    magic, version, count = struct.unpack_from(">III", data, 0)
    if magic != MAGIC or version != 1 or not 1 <= count <= 256 or 16 + 16 * count > len(data):
        raise FontError("not a font.arc (magic, version or entry count)")
    from .arc import MAX_ENTRY, MAX_TOTAL   # (the archive reader's limits: a carried file can't unpack without bound)
    out, total = [], 0
    for i in range(count):
        name_at, at, size, stored = struct.unpack_from(">IIII", data, 16 + 16 * i)
        end = data.find(b"\0", name_at)
        if not 0 < name_at < len(data) or end < 0 or at + stored > len(data):
            raise FontError("font.arc entry %d points outside the file" % i)
        total += size
        if size > MAX_ENTRY or total > MAX_TOTAL:
            raise FontError("font.arc entry %d is too large" % i)
        try:
            raw = zlib.decompressobj().decompress(data[at:at + stored], size + 1)
        except zlib.error:
            raise FontError("font.arc entry %d does not unpack" % i) from None
        if len(raw) != size:
            raise FontError("font.arc entry %d unpacks to another size" % i)
        out.append([data[name_at:end].decode("latin-1"), raw])
    return out


def write_arc(original, entries):
    """The archive again: the original's header and names, the entries' data re-packed in order, 0x100-aligned."""
    first = struct.unpack_from(">I", original, 16 + 4)[0]
    out = bytearray(original[:first])
    for i, (_name, raw) in enumerate(entries):
        stored = zlib.compress(raw, 9)
        at = len(out)
        struct.pack_into(">III", out, 16 + 16 * i + 4, at, len(raw), len(stored))
        out += stored
        out += bytes(-len(out) % 0x100)
    return bytes(out)


# ---------------------------------------------------------------- DXT1 (grey glyphs)
def _rgb565(c):
    return ((c >> 11) & 31) * 255 // 31, ((c >> 5) & 63) * 255 // 63, (c & 31) * 255 // 31


def _decode_block(block):
    c0, c1, bits = struct.unpack("<HHI", block)
    p0, p1 = _rgb565(c0), _rgb565(c1)
    if c0 > c1:
        pal = [p0, p1, tuple((2 * a + b) // 3 for a, b in zip(p0, p1)), tuple((a + 2 * b) // 3 for a, b in zip(p0, p1))]
    else:
        pal = [p0, p1, tuple((a + b) // 2 for a, b in zip(p0, p1)), (0, 0, 0)]
    return [sum(pal[(bits >> 2 * i) & 3]) // 3 for i in range(16)]


def _encode_block(grey):
    """A grey 4x4 block -> DXT1 (four-colour mode, opaque)."""
    hi, lo = max(grey), min(grey)
    c0 = (hi >> 3) << 11 | (hi >> 2) << 5 | (hi >> 3)
    c1 = (lo >> 3) << 11 | (lo >> 2) << 5 | (lo >> 3)
    if c0 == c1:
        return struct.pack("<HHI", c0, c1, 0) if c0 else bytes(8)
    if c0 < c1:
        c0, c1 = c1, c0
    v0, v1 = _rgb565(c0)[0], _rgb565(c1)[0]
    pal = [v0, v1, (2 * v0 + v1) // 3, (v0 + 2 * v1) // 3]
    bits = 0
    for i, g in enumerate(grey):
        bits |= min(range(4), key=lambda k: abs(pal[k] - g)) << 2 * i
    return struct.pack("<HHI", c0, c1, bits)


def _swap16(data):
    """The textures' DXT1 data is in Xbox order: every 16-bit word byte-swapped."""
    out = bytearray(data)
    out[0::2], out[1::2] = data[1::2], data[0::2]
    return out


class _Texture:
    def __init__(self, dds, name):
        if dds[:4] != b"DDS " or dds[84:88] != b"DXT1" or len(dds) < 128:
            raise FontError("%s is not a DXT1 texture" % name)
        self.header = dds[:128]
        self.h, self.w = struct.unpack_from("<II", dds, 12)
        if self.w % 4 or self.h % 4 or len(dds) < 128 + self.w * self.h // 2:
            raise FontError("%s: unexpected size" % name)
        if len(dds) != 128 + self.w * self.h // 2:   # (the game's fonts have one level: a mip chain would keep the
            raise FontError("%s has more than one level" % name)   # old glyphs' places in its smaller levels)
        self.blocks = _swap16(dds[128:128 + self.w * self.h // 2])
        self.px = [[0] * self.w for _ in range(self.h)]
        bw = self.w // 4
        for by in range(self.h // 4):
            for bx in range(bw):
                at = (by * bw + bx) * 8
                for i, g in enumerate(_decode_block(self.blocks[at:at + 8])):
                    self.px[by * 4 + i // 4][bx * 4 + i % 4] = g

    def reencode(self, x0, y0, x1, y1):
        bw = self.w // 4
        for by in range(y0 // 4, (y1 + 3) // 4):
            for bx in range(x0 // 4, (x1 + 3) // 4):
                at = (by * bw + bx) * 8
                self.blocks[at:at + 8] = _encode_block([self.px[by * 4 + i // 4][bx * 4 + i % 4] for i in range(16)])

    def data(self):
        return bytes(self.header) + bytes(_swap16(self.blocks))


# ---------------------------------------------------------------- the arrows (Dana's drawing)
def arrow(size, angle, stroke):
    """size x size grey arrow pointing at `angle` degrees, 4x supersampled (anti-aliased like the fonts' glyphs)."""
    a = math.radians(angle)
    dx, dy = math.cos(a), -math.sin(a)   # (screen y grows downwards)
    c = (size - 1) / 2
    half = size * .46 if angle % 90 == 0 else size * .53   # (along a diagonal the head must stay in the box)
    tip = (c + dx * half, c + dy * half)
    tail = (c - dx * half, c - dy * half)
    head_len, head_w = (size * .56, size * .56) if angle % 90 == 0 else (size * .5, size * .4)
    base = (tip[0] - dx * head_len, tip[1] - dy * head_len)
    nx, ny = -dy, dx
    tri = [tip, (base[0] + nx * head_w, base[1] + ny * head_w), (base[0] - nx * head_w, base[1] - ny * head_w)]

    def inside_tri(x, y):
        s = [((tri[(i + 1) % 3][0] - tri[i][0]) * (y - tri[i][1]) - (tri[(i + 1) % 3][1] - tri[i][1]) * (x - tri[i][0]))
             for i in range(3)]
        return all(v >= 0 for v in s) or all(v <= 0 for v in s)

    ex, ey = base[0] + dx * .5 - tail[0], base[1] + dy * .5 - tail[1]

    def on_shaft(x, y):
        t = max(0.0, min(1.0, ((x - tail[0]) * ex + (y - tail[1]) * ey) / (ex * ex + ey * ey)))
        px, py = tail[0] + ex * t, tail[1] + ey * t
        return (x - px) ** 2 + (y - py) ** 2 <= (stroke / 2) ** 2

    out = []
    for y in range(size):
        row = []
        for x in range(size):
            hits = 0
            for sy in range(4):
                for sx in range(4):
                    fx, fy = x + (sx + .5) / 4 - .5, y + (sy + .5) / 4 - .5
                    hits += inside_tri(fx, fy) or on_shaft(fx, fy)
            row.append(hits * 255 // 16)
        out.append(row)
    return out


# ---------------------------------------------------------------- the edit
def _records(kbf, name):
    if kbf[:4] != b"kbf\0" or len(kbf) < 0x30:
        raise FontError("%s is not a glyph table" % name)
    count = struct.unpack_from(">I", kbf, 0x14)[0]
    if not 1 <= count <= 20000 or 0x30 + 16 * count > len(kbf):
        raise FontError("%s: bad glyph count" % name)
    recs = [bytes(kbf[0x30 + 16 * i:0x30 + 16 * (i + 1)]) for i in range(count)]
    codes = [struct.unpack_from(">I", r)[0] for r in recs]
    if codes[-1] != 0x20 or codes[:-1] != sorted(codes[:-1]) or len(set(codes)) != count:
        raise FontError("%s: glyphs not in the expected order" % name)
    if struct.unpack_from(">I", kbf, 0x18)[0] != 0x30 + 16 * (count - 1):
        raise FontError("%s: the last record is not where the header says" % name)
    return recs, codes


def _add_to_font(entries, font, glyphs):
    """Add `glyphs` ({code: angle}) not yet in `font`; -> the codes added."""
    names = {name: i for i, (name, _) in enumerate(entries)}
    kbf_i = next((i for n, i in names.items() if n.startswith("data/font/") and n.endswith(font + ".kbf")), None)
    dds_i = names.get("data/font/%s.0.dds" % font)
    if kbf_i is None or dds_i is None:
        raise FontError("font.arc has no %s font" % font)
    kbf = bytearray(entries[kbf_i][1])
    recs, codes = _records(kbf, font)
    want = sorted(c for c in glyphs if c not in codes)
    if not want:
        return []   # (already there: from another mod, or this one before)
    tex = _Texture(entries[dds_i][1], font)
    count = len(recs)
    cell_w, cell_h = kbf[0x0D], kbf[0x0F]
    if not cell_w or not cell_h:
        raise FontError("%s: no cell size" % font)
    per = tex.w // cell_w
    if per * (tex.h // cell_h) < count + 1 + len(want):
        raise FontError("%s: no room for %d more glyphs" % (font, len(want)))
    cap = next((r for r in recs if struct.unpack_from(">I", r)[0] == 0x42), None)   # (B: the capitals' metrics)
    if cap is None:
        raise FontError("%s has no capital B to size the glyphs by" % font)
    cap_h, cap_y = cap[7], cap[9]
    size = max(7, min(cap_h, cell_w - 2, cell_h))   # (full cap height and heavy strokes: the menus draw the fonts
    stroke = max(2.0, size / 3.0)                  #  scaled down, which softened thinner arrows, Dana found)
    yoff = max(0, cap_y + (cap_h - size) // 2)

    def cell_xy(k):
        return (k % per) * cell_w, (k // per) * cell_h

    # insert each new code at its sorted place (before the final space), moving the glyphs after it one cell on
    for code in want:
        recs_codes = [struct.unpack_from(">I", r)[0] for r in recs]
        last = len(recs) - 1   # (the final space stays last)
        pos = next((i for i in range(last) if recs_codes[i] > code), last)
        n = len(recs)
        for j in range(n - 1, pos - 1, -1):   # (record j's pixels are in cell j + 1; last first)
            (ox, oy), (qx, qy) = cell_xy(j + 1), cell_xy(j + 2)
            for y in range(cell_h):
                tex.px[qy + y][qx:qx + cell_w] = tex.px[oy + y][ox:ox + cell_w]
        x0, y0 = cell_xy(pos + 1)
        for y in range(cell_h):
            tex.px[y0 + y][x0:x0 + cell_w] = [0] * cell_w
        img = arrow(size, glyphs[code], stroke)
        for y in range(size):
            tex.px[y0 + y][x0 + 1:x0 + 1 + size] = img[y]
        recs.insert(pos, struct.pack(">IBBBBbBB5x", code, 0, 0, size, size, 0, yoff, size + 2))
    first = next(i for i, r in enumerate(recs) if struct.unpack_from(">I", r)[0] in want)
    for k in range(first + 1, len(recs) + 1):
        x0, y0 = cell_xy(k)
        tex.reencode(x0, y0, x0 + cell_w, y0 + cell_h)
    shift = len(want)
    out = bytearray(kbf[:0x30]) + b"".join(recs) + kbf[0x30 + 16 * count:]
    struct.pack_into(">III", out, 0x14, count + shift, struct.unpack_from(">I", kbf, 0x18)[0] + 16 * shift,
                     struct.unpack_from(">I", kbf, 0x1C)[0] + 16 * shift)
    entries[kbf_i][1], entries[dds_i][1] = bytes(out), tex.data()
    return want


def add(data, set_name):
    """font.arc bytes with glyph set `set_name` (SETS) in each Latin font that lacks it; the same bytes when all have
    it (run on its own result, it changes nothing). Raises FontError."""
    if set_name not in SETS:
        raise FontError("glyph set is one of %s" % ", ".join(sorted(SETS)))
    entries = read_arc(data)
    added = [_add_to_font(entries, f, SETS[set_name]) for f in FONTS]
    if not any(added):
        return bytes(data)
    out = write_arc(data, entries)
    back = read_arc(out)
    if [n for n, _ in back] != [n for n, _ in entries] or any(a[1] != b[1] for a, b in zip(back, entries)):
        raise FontError("the new font.arc does not read back as written")
    return out


def has(data, set_name):
    """Whether every Latin font of this font.arc has the whole glyph set."""
    entries = dict((n, r) for n, r in read_arc(data))
    for f in FONTS:
        kbf = next((r for n, r in entries.items() if n.startswith("data/font/") and n.endswith(f + ".kbf")), None)
        if kbf is None:
            return False
        _recs, codes = _records(kbf, f)
        if not set(SETS[set_name]) <= set(codes):
            return False
    return True


def sha256(data):
    return hashlib.sha256(data).hexdigest()
