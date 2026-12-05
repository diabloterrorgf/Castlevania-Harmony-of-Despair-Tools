"""Castlevania: Circle of the Moon (USA) sprite graphics, read from the player's own ROM: the shared reader for every
CotM port (the CotM enemies mod; Nathan's converters may move onto it later).

A clean reimplementation of DanaCrysalis's readers (CVHDmods, ported with permission), read from their source and
never run:
  * core/tools/cotm_sprites.py:31-79                  enemy_frames(), render()       (enemy_sprite, render_rgba)
  * mods/catacombs/tools/poison_worm_art.py:31-45     _lz77                          (lz77)
  * mods/catacombs/tools/poison_worm_art.py:48-86     the part-to-pixel loop, flips, _pack (part_pixels, baked,
                                                      row_pack)
  * mods/catacombs/tools/poison_worm_art.py:196-230   the effects-sheet frames       (read_parts, compose)
Nothing is written: bytes in, Python values out. Standard library only.

CotM formats (little-endian, ROM base 0x08000000):
  enemy graphics row  0x080CDAA8 + 16 i: palette pointer, BIOS-LZ77 tile pointer (4bpp), 2 words
  enemy sprite row    0x080CD400 + 12 i: animation script pointer, OAM parts pointer, 1 word
  parts               8 bytes: s16 x, s16 y, u16 tile (bits 12-15 palette bank), u16 flags (bit 0 ends a frame,
                      4/5 flip x/y, 6-7 size, 14-15 shape); shape 3 ends the block (cotm_sprites)
  tiles               4bpp, 1D mapping (a WxH part reads W/8 x H/8 consecutive tiles), low nibble = left pixel
  scripts             (u16 duration, u16 frame) steps; a word with 0x8000 set ends the animation
  palettes            16 BGR555 colours (32 bytes); a part's bank minus the lowest bank the enemy's parts use picks
                      the 16-colour block from the palette pointer
An image here is (w, h, pixels): pixels a bytes of palette indices row by row, 0 = transparent.
"""
import hashlib
import struct

__all__ = ["CotmGfxError", "check_rom", "rom_bytes", "lz77", "palette5", "rgb8", "part_pixels", "flip_x", "flip_y",
           "baked", "read_parts", "Part", "EnemySprite", "enemy_sprite", "frame_of_part", "script_steps", "compose", "render_rgba", "row_pack",
           "page_pixels", "Canvas", "BASE", "SIZES", "COTM_SHA1", "GAME_CODE", "ROM_SIZE", "GFX_TABLE",
           "SPRITE_TABLE"]


class CotmGfxError(ValueError):
    """Every refusal of the CotM graphics readers and the art built on them (one error type)."""


def _need(cond, what):
    if not cond:
        raise CotmGfxError(what)


BASE = 0x08000000
GAME_CODE = "AAME"
COTM_SHA1 = "d661b01eb94186435723ac03344792c11c20c522"         # Dana's check (poison_worm_art.SHA1)
ROM_SIZE = 8 << 20
SIZES = [[(8, 8), (16, 16), (32, 32), (64, 64)],
         [(16, 8), (32, 8), (32, 16), (64, 32)],
         [(8, 16), (8, 32), (16, 32), (32, 64)]]
GFX_TABLE, SPRITE_TABLE = 0xCDAA8, 0xCD400
ENEMY_INDEXES = 256                      # (a bound for the index only; the tables' real length is not stored)
MAX_LZ77 = 1 << 20
SCAN_LIMIT = 0x4000                      # cotm_sprites: parts read when the script does not follow them


# ------------------------------------------------------------------------------------------------ the ROM

def rom_bytes(rom):
    """The ROM as bytes (from bytes or an opened dumps.GbaRom); its size checked."""
    if hasattr(rom, "read_range"):
        size = getattr(rom, "size", None)
        _need(isinstance(size, int) and size == ROM_SIZE, "not the 8 MB Circle of the Moon ROM")
        try:
            rom = rom.read_range(0, size)
        except (OSError, ValueError) as e:
            raise CotmGfxError("the ROM cannot be read (%s)" % e) from None
    _need(isinstance(rom, (bytes, bytearray, memoryview)), "the ROM must be bytes or an opened GBA ROM")
    rom = bytes(rom)
    _need(len(rom) == ROM_SIZE, "not the 8 MB Circle of the Moon ROM (%d bytes)" % len(rom))
    return rom


def check_rom(rom):
    """The ROM bytes, checked against the one release every offset is for (game code AAME, Dana's SHA-1)."""
    rom = rom_bytes(rom)
    _need(rom[0xAC:0xB0] == GAME_CODE.encode(), "not Circle of the Moon USA (game code %r)" % rom[0xAC:0xB0])
    _need(hashlib.sha1(rom).hexdigest() == COTM_SHA1,
          "not the unmodified USA Circle of the Moon ROM (SHA-1 %s expected)" % COTM_SHA1)
    return rom


def _words(rom, p, n):
    _need(0 <= p and p + 4 * n <= len(rom), "ROM read out of range at 0x%X" % p)
    return struct.unpack_from("<%dI" % n, rom, p)


def _pointer(rom, at, what):
    """The ROM offset the word at `at` points to; a pointer outside the ROM is refused by name."""
    ptr = _words(rom, at, 1)[0]
    _need(BASE <= ptr < BASE + len(rom), "%s pointer at ROM 0x%X is 0x%08X, not into the ROM" % (what, at, ptr))
    return ptr - BASE


def lz77(rom, p):
    """The GBA BIOS LZ77 (type 0x10) data at ROM offset p (Dana's _lz77), cut to its stated size."""
    _need(0 <= p and p + 4 <= len(rom) and rom[p] == 0x10, "no LZ77 data at 0x%X" % p)
    size = int.from_bytes(rom[p + 1:p + 4], "little")
    _need(size <= MAX_LZ77, "LZ77 data at 0x%X too large" % p)
    p += 4
    out = bytearray()
    while len(out) < size:
        _need(p < len(rom), "LZ77 data runs past the ROM")
        flags = rom[p]
        p += 1
        for bit in range(8):
            if len(out) >= size:
                break
            if flags & (0x80 >> bit):
                _need(p + 2 <= len(rom), "LZ77 data runs past the ROM")
                b1, b2 = rom[p], rom[p + 1]
                p += 2
                n, d = (b1 >> 4) + 3, ((b1 & 15) << 8 | b2) + 1
                _need(d <= len(out), "LZ77 reference before the start")
                for _ in range(n):
                    out.append(out[-d])
            else:
                _need(p < len(rom), "LZ77 data runs past the ROM")
                out.append(rom[p])
                p += 1
    return bytes(out[:size])


def palette5(rom, off):
    """16 colours (r, g, b, 0), 5-bit channels, of the BGR555 palette at ROM offset off."""
    _need(0 <= off and off + 32 <= len(rom), "palette out of range at 0x%X" % off)
    return [(v & 31, (v >> 5) & 31, (v >> 10) & 31, 0) for v in struct.unpack_from("<16H", rom, off)]


def rgb8(c):
    """A 5-bit colour as 8-bit (r, g, b), as Dana scales them (v * 255 // 31)."""
    return tuple(v * 255 // 31 for v in c[:3])


# ------------------------------------------------------------------------------------------------ parts and pixels

class Part:
    """One OAM part: position, size, flips, palette bank and first tile (tile & 0x3FF)."""
    __slots__ = ("x", "y", "w", "h", "flip_x", "flip_y", "bank", "tile", "flags", "offset")

    def __init__(self, x, y, tile, flags, offset=None):
        shape, size = (flags >> 14) & 3, (flags >> 6) & 3
        _need(shape < 3, "a part with shape 3")
        self.x, self.y = x, y
        self.w, self.h = SIZES[shape][size]
        self.flip_x, self.flip_y = bool(flags & 0x10), bool(flags & 0x20)
        self.bank, self.tile, self.flags, self.offset = tile >> 12, tile & 0x3FF, flags, offset

    def __repr__(self):
        return "Part(%d, %d, %dx%d, bank %d, tile %d)" % (self.x, self.y, self.w, self.h, self.bank, self.tile)


def read_parts(rom, start, end, stop_at_shape3=False):
    """The part records from ROM offset start up to end, grouped into frames (a part with flags bit 0 ends one) ->
    (frames, trailing): trailing are the parts after the last frame end. A shape-3 record ends the block when
    stop_at_shape3 (cotm_sprites' rule) and is refused otherwise."""
    _need(0 <= start <= end <= len(rom), "part block 0x%X..0x%X outside the ROM" % (start, end))
    frames, cur, q = [], [], start
    while q + 8 <= end:
        x, y, t, fl = struct.unpack_from("<hhHH", rom, q)
        if (fl >> 14) & 3 == 3:
            _need(stop_at_shape3, "a part with shape 3 at ROM 0x%X" % q)
            break
        cur.append(Part(x, y, t, fl, q))
        q += 8
        if fl & 1:
            frames.append(cur)
            cur = []
    return frames, cur


def part_pixels(tiles, tile, w, h, missing=None):
    """A part's palette indices, row by row, unflipped (Dana's loop: 1D tile mapping, low nibble = left pixel).
    A pixel past the end of the tiles is refused, or reads as `missing` when it is given (cotm_sprites.render: 0)."""
    _need(tile >= 0, "a part before the first tile")
    px = bytearray(w * h)
    n = len(tiles)
    for yy in range(h):
        row = (tile + (yy // 8) * (w // 8)) * 32 + (yy % 8) * 4
        for xx in range(w):
            off = row + (xx // 8) * 32 + (xx % 8) // 2
            if off < n:
                px[yy * w + xx] = (tiles[off] >> (4 * (xx % 2))) & 15
            else:
                _need(missing is not None, "a part reads past the end of its tiles")
                px[yy * w + xx] = missing
    return bytes(px)


def flip_x(im):
    w, h, px = im
    return w, h, b"".join(px[r * w:(r + 1) * w][::-1] for r in range(h))


def flip_y(im):
    w, h, px = im
    return w, h, b"".join(px[r * w:(r + 1) * w] for r in range(h - 1, -1, -1))


def baked(part, tiles, tile_base=0, missing=None):
    """(x, y, w, h, pixels) of a part with its own flips applied (x first, then y, as Dana's loop)."""
    im = (part.w, part.h, part_pixels(tiles, part.tile - tile_base, part.w, part.h, missing))
    if part.flip_x:
        im = flip_x(im)
    if part.flip_y:
        im = flip_y(im)
    return (part.x, part.y) + im


def compose(pieces):
    """One indexed image of placed pieces [(x, y, w, h, pixels)], earlier pieces drawn on top, 0 transparent ->
    (x0, y0, w, h, pixels) with (x0, y0) the top-left corner relative to the frame origin."""
    _need(pieces, "an empty frame")
    x0, y0 = min(p[0] for p in pieces), min(p[1] for p in pieces)
    x1, y1 = max(p[0] + p[2] for p in pieces), max(p[1] + p[3] for p in pieces)
    w, h = x1 - x0, y1 - y0
    img = bytearray(w * h)
    for x, y, pw, ph, px in reversed(pieces):
        for r in range(ph):
            base = (y - y0 + r) * w + x - x0
            for c in range(pw):
                v = px[r * pw + c]
                if v:
                    img[base + c] = v
    return x0, y0, w, h, bytes(img)


# ------------------------------------------------------------------------------------------------ enemies

class EnemySprite:
    """One CotM enemy's sprite (cotm_sprites.enemy_frames): frames of Parts, palettes per bank (5-bit), the tiles,
    the idle frame (the first step's frame of animation 0, 0 when out of range) and the ROM offsets read."""

    def __init__(self, index, frames, trailing, palettes, tiles, idle, offsets):
        self.index, self.frames, self.trailing = index, frames, trailing
        self.palettes, self.tiles, self.idle, self.offsets = palettes, tiles, idle, offsets

    def banks(self):
        return sorted(self.palettes)

    def frame_pieces(self, frame, missing=None):
        """[(x, y, w, h, pixels)] of a frame's parts, flips baked."""
        _need(0 <= frame < len(self.frames), "enemy %d has no frame %d" % (self.index, frame))
        return [baked(p, self.tiles, 0, missing) for p in self.frames[frame]]


def enemy_sprite(rom, index):
    """Enemy `index`'s sprite from its graphics and sprite rows (cotm_sprites.enemy_frames). rom: bytes of the
    checked ROM (check_rom), or any ROM-shaped bytes in tests. The parts run up to the script when it follows them,
    else SCAN_LIMIT bytes; a shape-3 record ends them."""
    _need(isinstance(index, int) and 0 <= index < ENEMY_INDEXES, "no enemy index %r" % (index,))
    g, s = GFX_TABLE + 16 * index, SPRITE_TABLE + 12 * index
    pal = _pointer(rom, g, "enemy %d palette" % index)
    lz = _pointer(rom, g + 4, "enemy %d tiles" % index)
    script = _pointer(rom, s, "enemy %d script" % index)
    parts = _pointer(rom, s + 4, "enemy %d parts" % index)
    tiles = lz77(rom, lz)
    end = script if script > parts else min(parts + SCAN_LIMIT, len(rom))
    frames, trailing = read_parts(rom, parts, end, stop_at_shape3=True)
    _need(frames, "enemy %d has no frames" % index)
    banks = sorted({p.bank for f in frames for p in f})
    palettes = {b: palette5(rom, pal + 32 * (b - banks[0])) for b in banks}
    _need(script + 4 <= len(rom), "enemy %d script out of range" % index)
    idle = frame_of_part(frames, struct.unpack_from("<H", rom, script + 2)[0])
    return EnemySprite(index, frames, trailing, palettes, tiles, idle,
                       {"palette": pal, "tiles": lz, "script": script, "parts": parts})


def frame_of_part(frames, part):
    """The frame whose first part is part `part` of the enemy's part list (a script step's second value is a part index:
    frame k starts at the sum of the part counts of frames 0..k-1; Skeleton walk 0,4,9,4 = frames 0,1,2,1), 0 when no
    frame starts there. For enemies with one part per frame it equals the frame number."""
    at = 0
    for k, f in enumerate(frames):
        if at == part:
            return k
        at += len(f)
    return 0


def script_steps(rom, off, limit=4096):
    """[(duration, frame)] of the animation script at ROM offset off, up to its first word with 0x8000 set."""
    out = []
    for _ in range(limit):
        _need(0 <= off and off + 4 <= len(rom), "script out of range at 0x%X" % off)
        word, frame = struct.unpack_from("<HH", rom, off)
        off += 4
        if word & 0x8000:
            return out
        out.append((word, frame))
    raise CotmGfxError("unterminated script")


def render_rgba(sprite, frame=None):
    """cotm_sprites.render: one frame (default the idle frame) as (w, h, RGBA bytes) and its origin within the
    image. Pixels past the tiles read as transparent, as Dana's render."""
    f = sprite.idle if frame is None else frame
    _need(0 <= f < len(sprite.frames), "enemy %d has no frame %r" % (sprite.index, frame))
    parts = sprite.frames[f]
    x0, y0 = min(p.x for p in parts), min(p.y for p in parts)
    w, h = max(p.x + p.w for p in parts) - x0, max(p.y + p.h for p in parts) - y0
    out = bytearray(w * h * 4)
    for p in reversed(parts):                          # earlier parts draw on top
        pal = sprite.palettes[p.bank]
        _, _, pw, ph, px = baked(p, sprite.tiles, 0, missing=0)
        for r in range(ph):
            for c in range(pw):
                v = px[r * pw + c]
                if v:
                    o = ((p.y - y0 + r) * w + p.x - x0 + c) * 4
                    out[o:o + 4] = bytes(rgb8(pal[v]) + (255,))
    return (w, h, bytes(out)), (-x0, -y0)


# ------------------------------------------------------------------------------------------------ HoD pages

def row_pack(sizes, page=128):
    """Dana's _pack: (w, h) pieces left to right in rows on one page x page sheet, in order -> [(x, y)]."""
    spots, x, y, row_h = [], 0, 0, 0
    for w, h in sizes:
        _need(0 < w <= page and 0 < h <= page, "a %dx%d piece does not fit a page" % (w, h))
        if x + w > page:
            x, y, row_h = 0, y + row_h, 0
        _need(y + h <= page, "the frames do not fit one %dx%d page" % (page, page))
        spots.append((x, y))
        x += w
        row_h = max(row_h, h)
    return spots


def page_pixels(pieces, spots, page=128):
    """The page's palette indices (page x page, row by row) with each (w, h, pixels) piece at its spot."""
    out = bytearray(page * page)
    for (w, h, px), (x, y) in zip(pieces, spots):
        _need(len(px) == w * h, "a piece's pixel count")
        for r in range(h):
            out[(y + r) * page + x:(y + r) * page + x + w] = px[r * w:(r + 1) * w]
    return bytes(out)


class Canvas:
    """An RGBA picture (transparent to start) that takes nearest-neighbour scaled, fully opaque or fully
    transparent pieces, as Dana's Pillow steps do (resize NEAREST, alpha_composite)."""

    def __init__(self, w, h):
        self.w, self.h = w, h
        self.px = bytearray(w * h * 4)

    def paste(self, w, h, indices, palette8, x, y, scale=1):
        """Indexed pixels (0 transparent) coloured by palette8 [(r, g, b)], scaled, drawn at (x, y). A position
        left of or above the canvas is refused (Pillow refuses it); what falls past the right or bottom is cut."""
        _need(x >= 0 and y >= 0, "a piece left of or above the picture")
        for r in range(h * scale):
            ty = y + r
            if ty >= self.h:
                break
            src = (r // scale) * w
            for c in range(w * scale):
                tx = x + c
                if tx >= self.w:
                    break
                v = indices[src + c // scale]
                if v:
                    o = (ty * self.w + tx) * 4
                    self.px[o:o + 4] = bytes(tuple(palette8[v]) + (255,))

    def rgba(self):
        return bytes(self.px)
