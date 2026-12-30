"""Tiles and backgrounds from the player's own GBA and DS Castlevania ROMs (and Order of Shadows's J2ME .jar), for the
level editor (ROM_TILES.md).

A level never carries the art. It carries a recipe: which game, which room, which of its layers, what part of it, and
the sha256 of the picture that comes out. The player's own ROM, read in place (never copied), makes the picture again
on each PC: in the editor when a share pack is imported, and in the Mod Loader when a chapter is installed.

  recipe = {"game": "ACVE", "sector": 3, "room": 5, "layer": 1, "part": "tiles" | "layer", "scale": 1 | 2,
            "sha256": "<of the picture's RGBA bytes>"}

  part "layer"   the room's layer as laid out in the game (a whole room's art: stamp it, or use it as a background)
  part "tiles"   every block of the layer's tileset, in a grid (to paint with)

The picture is then cut into 16 px tiles by tilesets.slice_image (the same cut every time, so tile numbers in a level
stay valid on every PC whose ROM makes the same picture: the sha256 says so).

Games (USA releases; their structures checked by drawing their rooms, ROM_TILES.md 2-3 and 6-7):
  ACVE  Castlevania: Dawn of Sorrow (NDS)   rooms in overlays by sector, 16x16 blocks, 4- and 8-bit pages
  A2CE  Castlevania: Aria of Sorrow (GBA)   32x32 blocks of 8x8 minitiles, LZ77 tilesets and pages
  YR9E  Castlevania: Order of Ecclesia (NDS)   as Dawn, with up to 4 palettes a room, of which it shows one
  AAME  Castlevania: Circle of the Moon (GBA)  32x32 blocks as Aria, in room rows of its own; the first picture of moving tiles
  OOS-J2ME  Castlevania: Order of Shadows (J2ME .jar, either v1.0.8 build, or a .zip holding it)   31 rooms, one
        layer each of 8x8 tiles (sector 0, room 0-30, layer 0: hodlib/j2me.py, ROM_ART_RECIPES.md 22); scale 2 makes
        a tile one 16 px cell

Where the player's ROMs are: the list of Settings > Your games (hodlib/gamelibrary.py; before it rom_sources.json), written when the
player picks one (in the editor or the Mod Loader); both tools read it. Everything here only reads the ROM; every
offset and size read from it is checked before use (a ROM is untrusted input).
"""
import hashlib
import json
import os
import re
import struct
import threading

import numpy as np

from . import dumps

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCES = _SOURCES = os.path.join(TOOLS, "modloader", "loader_data", "rom_sources.json")   # (the list before Your games: read in once)
SHA_RE = re.compile(r"^[0-9a-f]{64}\Z")
PARTS = ("tiles", "layer")
SCALES = (1, 2)
MAX_SIDE = 8192            # (a picture wider or taller is refused: the level's own limit)
LZ77_MAX = 1 << 20

GAMES = {
    "ACVE": {"name": "Castlevania: Dawn of Sorrow (USA)", "short": "Dawn of Sorrow", "kind": "nds-rom",
             "engine": "ds",
             # (DSVEdit's constants, checked on the ROM: the sector list's pointer is in the arm9; each sector's rooms
             # are in the overlay the game loads for it; the asset list names each GFX wrapper's page file)
             "area": 0x02006FC4, "always": (0, 1, 2, 3, 4, 5), "assets": (0x0208CC6C, 0x0209A0C3, 0x28),
             "sectors": (14, 11, 6, 16, 8, 7, 17, 15, 9, 10, 12, 13, 18, 19, 20, 21, 22)},
    "A2CE": {"name": "Castlevania: Aria of Sorrow (USA)", "short": "Aria of Sorrow", "kind": "gba-rom",
             "engine": "gba", "area": 0x08001990},
    "YR9E": {"name": "Castlevania: Order of Ecclesia (USA)", "short": "Order of Ecclesia", "kind": "nds-rom",
             "engine": "ds-ooe",
             # (each area's room list, in overlay 19, with the overlay that holds its tiles; of the lists
             # after these, 8 repeat rooms and 6 hold 11 rooms more, not offered yet)
             "always": (1, 19, 22), "assets": (0x020D8CEC, 0x020ECA0C, 0x20),
             "areas": ((0x0221F860, 75), (0x0221F870, 67), (0x0221F888, 73), (0x0221F8A4, 66), (0x0221F8C8, 77), (0x0221F8F0, 70),
                       (0x0221F918, 65), (0x0221F944, 76), (0x0221F988, 69), (0x0221F9D4, 71), (0x0221FA28, 74), (0x0221FA7C, 72),
                       (0x0221FAF4, 68), (0x02220560, 41), (0x02220568, 40), (0x022205E4, 42), (0x02220654, 43), (0x022207B8, 44),
                       (0x0222085C, 45), (0x022208F0, 47), (0x0222091C, 46), (0x02220C10, 49), (0x02220C28, 48), (0x02220E30, 52),
                       (0x02220E54, 50), (0x02220E84, 51), (0x02221070, 53), (0x02221138, 55), (0x02221164, 54), (0x022213DC, 57),
                       (0x02221400, 56), (0x02221610, 58), (0x0222171C, 59), (0x0222183C, 60), (0x02221908, 61), (0x022219D4, 62),
                       (0x022219E0, 63), (0x02221A84, 64), (0x02221B5C, 79), (0x02221B68, 78))},
    "AAME": {"name": "Castlevania: Circle of the Moon (USA)", "short": "Circle of the Moon", "kind": "gba-rom",
             "engine": "gba-cotm", "area": 0x0866F840, "tilesets": 0x080E7368,
             "rooms": (6, 26, 8, 25, 4, 26, 9, 28, 26, 24, 20, 6, 21, 3, 25, 1), "tilesets_n": 353,
             # (moving tiles, which the game copies over a room's while it runs, from the routine at 0x0808BBE0: the first picture of
             # each, (rooms): (ROM, video memory, bytes). Room 0-2's are its rotating background's,
             # 0x080BDF04. Rooms 7-8, 7-21, 7-24 to 7-26, 9-6, 10-4, 10-14 and 10-18 only have the same tileset: it is drawn whole there too)
             "moving": {((0, 2),): (0x085127E0, 0x0600C000, 0x2000),
                        ((1, 5),): (0x0852F618, 0x0600C000, 0x400),
                        ((5, 1),): (0x0856B4A8, 0x0600B000, 0x300),
                        ((5, 8), (5, 9), (5, 12), (5, 15), (5, 18), (5, 24)): (0x085763D0, 0x0600C000, 0x5C0),
                        ((6, 0), (6, 1), (6, 2), (6, 3), (6, 5)): (0x0857C500, 0x0600C000, 0x120),
                        ((7, 2), (7, 8), (7, 20), (7, 21), (7, 24), (7, 25), (7, 26)): (0x0858433C, 0x0600D000, 0xB00),
                        ((9, 6), (9, 10)): (0x085C7198, 0x0600E000, 0x1E0),
                        ((10, 1), (10, 3), (10, 4), (10, 5), (10, 6), (10, 9), (10, 10), (10, 11), (10, 14), (10, 18)): (0x085D6B90, 0x0600C000, 0x3E0),
                        ((10, 13),): (0x085E2CC8, 0x0600B400, 0x260)},
             # (the water's 16 colors, which the game loads after a room's own, 0x0808C18C: three of the rooms hold a stand-in, pure green)
             "water": (((10, 1), (10, 3), (10, 5), (10, 6), (10, 9), (10, 10), (10, 11)), 0x085D3D24),
             # (room, layer) not offered: what is drawn can't change once levels are made with it, and these are not whole by themselves.
             # Layer 0 of the rooms to save and warp in is a black slab the game only blends a glow over; 3-4's, 3-18's and 9-13's
             # layer 1 has blocks in wrong colors that layer 0 hides; 15-0 (the developers' test room) has a block in colors it never loads
             "left_out": {(s, r, 0) for s, rs in {1: (11, 17, 25), 2: (2,), 3: (0, 5, 13, 14, 17), 5: (6, 10, 19), 6: (4,), 7: (0, 7, 16, 27),
                                                  8: (4, 16), 9: (2, 23), 10: (8, 12), 12: (4, 7), 15: (0,)}.items() for r in rs}
                         | {(3, 4, 1), (3, 18, 1), (9, 13, 1)}},
    "OOS-J2ME": {"name": "Castlevania: Order of Shadows (J2ME)", "short": "Order of Shadows", "kind": "j2me-jar",
                 "engine": "j2me"},
}


class RomTilesError(ValueError):
    """A recipe that isn't valid, a ROM that isn't one of GAMES, or data in it that isn't what the reader expects."""


def _need(cond, what):
    if not cond:
        raise RomTilesError(what)


def _bgr555(cols):
    """BGR555 words -> (n, 4) RGBA uint8 (5 bits widened as the DS does: x << 3 | x >> 2)."""
    c = np.asarray(cols, np.uint16).astype(np.uint32)
    out = np.empty((len(c), 4), np.uint8)
    for i, s in enumerate((0, 5, 10)):
        v = (c >> s) & 31
        out[:, i] = (v << 3) | (v >> 2)
    out[:, 3] = 255
    return out


def _nibbles(data):
    """4-bit pixels, low nibble first, as a uint8 array."""
    b = np.frombuffer(data, np.uint8)
    out = np.empty(b.size * 2, np.uint8)
    out[0::2], out[1::2] = b & 15, b >> 4
    return out


def lz77(read, at, limit):
    """GBA BIOS LZ77 (type 0x10) data at `at` (read(at, n) -> bytes), cut to its stated size."""
    h = read(at, 4)
    _need(len(h) == 4 and h[0] == 0x10, "no LZ77 data at 0x%X" % at)
    size = int.from_bytes(h[1:4], "little")
    _need(size <= limit, "LZ77 data at 0x%X is too large" % at)
    src = read(at + 4, min(size * 9 // 8 + 16, 4 << 20))
    out = bytearray()
    p = 0
    while len(out) < size:
        _need(p < len(src), "LZ77 data at 0x%X runs short" % at)
        flags = src[p]
        p += 1
        for bit in range(8):
            if len(out) >= size:
                break
            if flags & (0x80 >> bit):
                _need(p + 2 <= len(src), "LZ77 data at 0x%X runs short" % at)
                n, d = (src[p] >> 4) + 3, ((src[p] & 15) << 8 | src[p + 1]) + 1
                p += 2
                _need(d <= len(out), "LZ77 data at 0x%X refers before its start" % at)
                for _ in range(n):
                    out.append(out[-d])
            else:
                _need(p < len(src), "LZ77 data at 0x%X runs short" % at)
                out.append(src[p])
                p += 1
    return bytes(out[:size])


# ------------------------------------------------------------------------------------------------ the DS engine

class _Game:
    """What the engines share: a level keeps the sha256 of its pictures, so a picture drawn wrong once can still be drawn that way."""
    before = False

    def picture_before(self, s, r, li, part):
        """The picture as drawn up to 29 Dec 2026: Aria's jumbled (a tileset's length read as its first two tiles), and holes in Dawn's
        room 9-26 (the first block of a room's first page taken for an empty one)."""
        self.before = True
        try:
            return self.picture(s, r, li, part)
        finally:
            del self.before


class _DsGame(_Game):
    """Dawn of Sorrow's rooms (DSVEdit's format notes, checked by drawing every room)."""
    BLOCK, SW, SH = 16, 16, 12          # (a block is 16 px; a screen 16 x 12 blocks)
    LAYERS = 4

    def __init__(self, code, dump):
        g = GAMES[code]
        self.code, self.dump, self.g = code, dump, g
        h = dump.read_range(0, 0x200)
        self.arm9 = (struct.unpack_from("<I", h, 0x28)[0], dump.read_file("ftc/arm9.bin"))
        y9 = dump.read_file("ftc/arm9_overlay_table.bin")
        self.ov_at = {}
        for i in range(0, len(y9) - 31, 32):
            e = struct.unpack_from("<8I", y9, i)
            _need(not (e[7] >> 24) & 1, "overlay %d is compressed (not read)" % e[0])
            self.ov_at[e[0]] = e[1]
        self._ov = {}
        self.base = [self.arm9] + [self._overlay(o) for o in g["always"]]
        a0, a1, n = g["assets"]
        self.assets = {}
        for at in range(a0, a1, n):
            ent = self._read(self.base, at, n)
            ptr = struct.unpack_from("<I", ent)[0]
            if ptr:
                self.assets[ptr] = ent[6:].split(b"\0")[0].decode("latin-1").lstrip("/")
        self.sectors = []
        for s in range(len(self._overlays())):
            mem = self.mem(s)
            first = self._first(mem, s)
            rooms, at = [], first
            while len(rooms) < 256:
                try:
                    r = self._u32(mem, at)
                except RomTilesError:
                    break
                if r == 0 or not 0x02000000 <= r < 0x02400000:
                    break
                rooms.append(r)
                at += 4
            self.sectors.append(rooms)
        self._pages = {}

    def _overlay(self, o):
        if o not in self._ov:
            _need(o in self.ov_at, "the ROM has no overlay %d" % o)
            self._ov[o] = (self.ov_at[o], self.dump.read_file("ftc/overlay9_%d" % o))
        return self._ov[o]

    def _overlays(self):
        """The overlay each sector loads."""
        return self.g["sectors"]

    def _first(self, mem, s):
        """Where a sector's room list begins."""
        return self._u32(mem, self._u32(self.base, self.g["area"]) + 4 * s)

    @staticmethod
    def _palette(w):
        """Where a room (its 8 words) has the pointer to its palette."""
        return w[4]

    def mem(self, sector):
        """The code the game has loaded while in that sector: the arm9, the overlays always there and the sector's."""
        return self.base + [self._overlay(self._overlays()[sector])]

    @staticmethod
    def _read(mem, at, n):
        for b, d in reversed(mem):
            if b <= at and at + n <= b + len(d):
                return d[at - b:at - b + n]
        raise RomTilesError("RAM 0x%08X is in none of the code loaded for that room" % at)

    def _u32(self, mem, at):
        return struct.unpack("<I", self._read(mem, at, 4))[0]

    def _room(self, s, r):
        _need(0 <= s < len(self.sectors) and 0 <= r < len(self.sectors[s]), "no room %d in sector %d" % (r, s))
        mem = self.mem(s)
        return mem, struct.unpack("<8I", self._read(mem, self.sectors[s][r], 32))

    def layers(self, s, r):
        """[{"layer", "w", "h" (pixels), "z", "scroll"}] of the room's layers that have tiles."""
        mem, w = self._room(s, r)
        out = []
        try:   # (a room whose page list or palette is a buffer the game fills while running: not readable here)
            self._read(mem, w[3], 8)
            self._read(mem, self._u32(mem, self._palette(w)), 4)
        except RomTilesError:
            return out
        for li in range(self.LAYERS):
            z, scroll, _, _, _, _, _, _, _, meta = struct.unpack("<BBBBHHBBHI", self._read(mem, w[2] + 16 * li, 16))
            if not meta:
                continue
            W, H, _, tsp, _, td = struct.unpack("<BBHIII", self._read(mem, meta, 16))
            try:   # (a layer whose tiles are in code another sector loads: not listed)
                self._read(mem, tsp, 4 * 1023)
                self._read(mem, td, 2 * self.SW * self.SH * W * H)
            except RomTilesError:
                continue
            if 1 <= W <= 15 and 1 <= H <= 15:
                out.append({"layer": li, "w": W * self.SW * self.BLOCK, "h": H * self.SH * self.BLOCK, "z": z,
                            "scroll": scroll})
        return out

    def _page(self, gp):
        """A GFX wrapper's page: (width, pixel array (h, w), bits)."""
        if gp not in self._pages:
            _need(gp in self.assets, "GFX wrapper 0x%08X is not a file in the asset list" % gp)
            data = self.dump.read_file(self.assets[gp])
            sizes = {0x2000: (128, 4), 0x8000: (256, 4), 0x4000: (128, 8), 0x10000: (256, 8)}
            _need(len(data) in sizes, "%s: not a page" % self.assets[gp])
            w, bits = sizes[len(data)]
            px = _nibbles(data) if bits == 4 else np.frombuffer(data, np.uint8)
            self._pages[gp] = (w, px.reshape(-1, w), bits)
        return self._pages[gp]

    def _parts(self, s, r, li):
        """(tile entries (n,) u32 with entry 0 blank, the layer's block grid (h, w) u16, pages, palette rows)."""
        mem, w = self._room(s, r)
        _need(0 <= li < self.LAYERS, "no layer %d" % li)
        meta = struct.unpack("<BBBBHHBBHI", self._read(mem, w[2] + 16 * li, 16))[9]
        _need(meta, "room %d-%d has no layer %d" % (s, r, li))
        W, H, _, tsp, col, td = struct.unpack("<BBHIII", self._read(mem, meta, 16))
        _need(1 <= W <= 15 and 1 <= H <= 15, "layer %d: a size of %dx%d screens" % (li, W, H))
        ts = np.zeros(1024, np.uint32)
        m = min(1023, (col - tsp) // 4) if col > tsp else 1023   # (a tileset's collision follows it: a few of Order of Ecclesia's are shorter)
        ts[1:m + 1] = np.frombuffer(self._read(mem, tsp, 4 * m), "<u4")
        n = self.SW * self.SH * W * H
        grid = np.frombuffer(self._read(mem, td, 2 * n), "<u2").reshape(self.SH * H, self.SW * W)
        pages, k = [], 0
        while k < 32:
            gp = self._u32(mem, w[3] + 8 * k)
            if gp == 0:
                break
            pages.append(self._page(gp))
            k += 1
        pl = self._u32(mem, self._palette(w))
        _need(pl, "room %d-%d has no palette" % (s, r))
        z0, _, rows, z1 = self._read(mem, pl, 4)
        _need(z0 == 0 and z1 == 0 and rows, "room %d-%d: not a palette list at 0x%08X" % (s, r, pl))
        pal = _bgr555(np.frombuffer(self._read(mem, pl + 4, rows * 32), "<u2"))
        return ts, grid, pages, pal

    def _blocks(self, ts, pages, pal):
        """Every tileset entry drawn: (1024, 16, 16, 4)."""
        out = np.zeros((len(ts), 16, 16, 4), np.uint8)
        for i in range(1, len(ts)):
            e = int(ts[i])
            ip, page, hf, vf, p = e & 63, (e >> 12) & 31, (e >> 17) & 1, (e >> 18) & 1, e >> 24
            if (self.before and ip == 0 and page == 0) or page >= len(pages) or p == 0xFF:
                continue
            w, px, bits = pages[page]
            bx, by = (ip % (w // 16)) * 16, (ip // (w // 16)) * 16
            if by + 16 > px.shape[0]:
                continue
            idx = px[by:by + 16, bx:bx + 16].astype(np.int32)
            col = p * 16 + idx
            col = np.where(col < len(pal), col, 0)
            blk = pal[col]
            blk[idx == 0] = 0
            if hf:
                blk = blk[:, ::-1]
            if vf:
                blk = blk[::-1]
            out[i] = blk
        return out

    def picture(self, s, r, li, part):
        ts, grid, pages, pal = self._parts(s, r, li)
        blocks = self._blocks(ts, pages, pal)
        if part == "tiles":
            used = [i for i in range(1, len(ts)) if blocks[i, :, :, 3].any()]
            return _grid(blocks[used], 16)
        return _lay(blocks, grid, 16)


class _OoeGame(_DsGame):
    """Order of Ecclesia's rooms: Dawn's format, with the areas' room lists in one overlay and up to 4 palettes a room, of which the
    room's last word names the one it shows."""

    def _overlays(self):
        return [o for _, o in self.g["areas"]]

    def _first(self, mem, s):
        return self.g["areas"][s][0]

    @staticmethod
    def _palette(w):
        return w[4] + 8 * ((w[7] >> 23) & 31)

    def layers(self, s, r):
        """Without the 35 layers that hold nothing but blank blocks."""
        return [la for la in super().layers(s, r) if self._shows(s, r, la["layer"])]

    def _shows(self, s, r, li):
        ts, grid, pages, _ = self._parts(s, r, li)
        for t in np.unique(grid & 0x3FFF):
            e = int(ts[t]) if t < len(ts) else 0
            cell, page = e & 63, (e >> 12) & 31
            if e >> 24 == 0xFF or page >= len(pages) or (cell == 0 and page == 0):
                continue
            w, px, _ = pages[page]
            y, x = divmod(cell, w // 16)
            if px[y * 16:y * 16 + 16, x * 16:x * 16 + 16].any():
                return True
        return False


# ------------------------------------------------------------------------------------------------ the GBA engine

class _GbaGame(_Game):
    """Aria of Sorrow's rooms (DSVEdit's format notes, checked by drawing every room)."""
    BLOCK, SW, SH = 32, 8, 8            # (a block is 32 px, 4x4 minitiles of 8 px; a screen 8 x 8 blocks)
    LAYERS = 3
    BASE = 0x08000000

    def __init__(self, code, dump):
        self.code, self.dump, self.g = code, dump, GAMES[code]
        _need(dump.size <= 32 << 20, "a GBA ROM is at most 32 MB")
        self.rom = dump.read_range(0, dump.size)
        area = self._u32(self.g["area"])
        firsts = []
        while len(firsts) < 64:
            p = self._u32(area + 4 * len(firsts))
            if not self._is(p):
                break
            firsts.append(p)
        self.sectors = []
        for k, first in enumerate(firsts):
            rooms, at = [], first
            while len(rooms) < 256:
                rp = self._u32(at)
                if rp in (0, 0xDEADBEEF) or not self._is(rp) or at == area or (k + 1 < len(firsts) and at == firsts[k + 1]):
                    break
                rooms.append(rp)
                at += 4
            self.sectors.append(rooms)
        self._lz = {}

    def _is(self, p):
        return self.BASE <= p < self.BASE + len(self.rom)

    def _read(self, at, n):
        _need(self._is(at) and at + n <= self.BASE + len(self.rom), "ROM 0x%08X (%d bytes) is past the ROM" % (at, n))
        return self.rom[at - self.BASE:at - self.BASE + n]

    def _u32(self, at):
        return struct.unpack("<I", self._read(at, 4))[0]

    def _unlz(self, at):
        if at not in self._lz:
            self._lz[at] = lz77(lambda a, n: self.rom[a - self.BASE:a - self.BASE + n] if self._is(a) else b"",
                                at, LZ77_MAX)
        return self._lz[at]

    def _room(self, s, r):
        _need(0 <= s < len(self.sectors) and 0 <= r < len(self.sectors[s]), "no room %d in sector %d" % (r, s))
        return struct.unpack("<HHIIIIIIII", self._read(self.sectors[s][r], 36))

    def layers(self, s, r):
        f = self._room(s, r)
        out = []
        for li in range(self.LAYERS):
            z, scroll, bgc, _, _, meta = struct.unpack("<BBHHHI", self._read(f[3] + 12 * li, 12))
            if not meta or bgc & 0x80:   # (a 256-colour layer: not read)
                continue
            W, H = self._read(meta, 2)
            if 1 <= W <= 15 and 1 <= H <= 15:
                out.append({"layer": li, "w": W * self.SW * self.BLOCK, "h": H * self.SH * self.BLOCK, "z": z,
                            "scroll": scroll})
        return out

    def _parts(self, s, r, li):
        f = self._room(s, r)
        _need(0 <= li < self.LAYERS, "no layer %d" % li)
        _, _, bgc, _, _, meta = struct.unpack("<BBHHHI", self._read(f[3] + 12 * li, 12))
        _need(meta, "room %d-%d has no layer %d" % (s, r, li))
        _need(not bgc & 0x80, "layer %d is a 256-colour layer (not read)" % li)
        W, H, tt, tsp, _, td = struct.unpack("<BBHIII", self._read(meta, 16))
        _need(1 <= W <= 15 and 1 <= H <= 15, "layer %d: a size of %dx%d screens" % (li, W, H))
        if tt & 2:
            tsd = self._unlz(tsp)[0 if self.before else 4:]   # (a packed tileset begins with its own length, as a packed page does)
        else:
            _need(tt == 1, "layer %d: tileset type %d (not read)" % (li, tt))
            tsd = self._read(tsp, 0x1000)
        n = len(tsd) // 32
        mts = np.zeros((n + 1, 16), np.uint16)
        mts[1:] = np.frombuffer(tsd[:n * 32], "<u2").reshape(n, 16)
        grid = np.frombuffer(self._read(td, 2 * self.SW * self.SH * W * H), "<u2").reshape(self.SH * H, self.SW * W)
        chunks, k = {}, 0   # (VRAM 2 KB chunk -> (pixels of its wrapper, the wrapper's chunk))
        while k < 16:
            gp, lo, fc, nc, _ = struct.unpack("<IBBBB", self._read(f[4] + 8 * k, 8))
            if gp == 0:
                break
            dt, bpp, _, n512 = self._read(gp, 4)
            k += 1
            if bpp == 8:   # (a 256-colour layer's page: a 16-colour layer never draws from its chunks)
                continue
            _need(bpp == 4 and dt in (0, 1), "a GFX page at 0x%08X of %d bits, type %d (not read)" % (gp, bpp, dt))
            data = self._unlz(self._u32(gp + 4))[4:] if dt == 1 else self._read(gp + 4, 512 * n512)
            px = _nibbles(data)
            for i in range(nc):
                chunks[lo + i] = (px, fc + i)
        pal = np.zeros((16, 16, 4), np.uint8)
        pal[:, :] = (255, 0, 0, 255)   # (a slot the room never loads: red, as DSVEdit shows it)
        k = 0
        while k < 32:
            pl, lo, pi, num, _ = struct.unpack("<IBBBB", self._read(f[5] + 8 * k, 8))
            if pl == 0:
                break
            z0, _, rows, z1 = self._read(pl, 4)
            _need(z0 == 0 and z1 == 0, "room %d-%d: not a palette list at 0x%08X" % (s, r, pl))
            lst = _bgr555(np.frombuffer(self._read(pl + 4, rows * 32), "<u2")).reshape(rows, 16, 4)
            for i in range(num):
                if lo + i < 16 and pi + i < rows:
                    pal[lo + i] = lst[pi + i]
            k += 1
        return mts, grid, chunks, pal, (bgc & 0xC) >> 2

    def _blocks(self, mts, chunks, pal, base):
        out = np.zeros((len(mts), 32, 32, 4), np.uint8)
        cache = {}
        for i in range(1, len(mts)):
            for q in range(16):
                mt = int(mts[i, q])
                if mt not in cache:
                    ip, page, hf, vf, p = mt & 255, (mt >> 8) & 3, (mt >> 10) & 1, (mt >> 11) & 1, mt >> 12
                    ci = base * 8 + page * 4 + ((ip & 0xC0) >> 6)
                    m = np.zeros((8, 8, 4), np.uint8)
                    if ci in chunks:
                        px, cofs = chunks[ci]
                        o = ((ip & 0x3F) + cofs * 0x40) * 64
                        if o + 64 <= px.size:
                            idx = px[o:o + 64].reshape(8, 8)
                            m = pal[p][idx]
                            m[idx == 0] = 0
                            if hf:
                                m = m[:, ::-1]
                            if vf:
                                m = m[::-1]
                    cache[mt] = m
                my, mx = divmod(q, 4)
                out[i, my * 8:my * 8 + 8, mx * 8:mx * 8 + 8] = cache[mt]
        return out

    def picture(self, s, r, li, part):
        mts, grid, chunks, pal, base = self._parts(s, r, li)
        blocks = self._blocks(mts, chunks, pal, base)
        if part == "tiles":
            used = [i for i in range(1, len(mts)) if blocks[i, :, :, 3].any()]
            return _grid(blocks[used], 8)
        return _lay(blocks, grid, 32)


class _CotmGame(_GbaGame):
    """Circle of the Moon's rooms: a row of 96 bytes each (three LZ77 packs of tiles, the palette, two layers); a layer names its
    tileset by number. Blocks and tiles are Aria's, but for two rotating layers (a byte a tile, 256 colors)."""
    LAYERS = 2
    ROTATES = 0x02000200   # (a tileset's word 7, the size its layer wraps at: 512 x 512 for a rotating layer, the screen's 240 x 160 for all others)

    def __init__(self, code, dump):
        self.code, self.dump, self.g = code, dump, GAMES[code]
        _need(dump.size <= 32 << 20, "a GBA ROM is at most 32 MB")
        self.rom, self._lz = dump.read_range(0, dump.size), {}
        self.sectors = [[self._u32(self.g["area"] + 4 * a) + 96 * r for r in range(n)] for a, n in enumerate(self.g["rooms"])]
        self.moving = {room: m for rooms_, m in self.g["moving"].items() for room in rooms_}
        # a tileset doesn't say how long it is: it ends where the next thing begins (its collision or another tileset, a map, a palette...).
        # So counted, each has a whole number of blocks, and most exactly as many as their rooms use.
        words = [struct.unpack("<24I", self._read(at, 96)) for rs in self.sectors for at in rs]
        words += [struct.unpack("<2I", self._read(self.g["tilesets"] + 64 * t, 8)) for t in range(self.g["tilesets_n"])]
        self.starts = sorted({w for ws in words for w in ws if 0x08000000 < w < 0x0A000000})

    def _room(self, s, r):
        _need(0 <= s < len(self.sectors) and 0 <= r < len(self.sectors[s]), "no room %d in sector %d" % (r, s))
        return self.sectors[s][r]

    def _layer(self, at, li):
        """(its tileset's number, mode, width and height in screens, its map, the map's size in bytes)."""
        return struct.unpack("<IBBBxII", self._read(at + 48 + 16 * li, 16))

    def layers(self, s, r):
        out = []
        for li in range(self.LAYERS):
            t, _, W, H, m, _ = self._layer(self._room(s, r), li)
            if m and 1 <= W <= 15 and 1 <= H <= 15 and (s, r, li) not in self.g["left_out"]:
                out.append({"layer": li, "w": self._wide(W, self._tileset(t)) * self.BLOCK, "h": H * self.SH * self.BLOCK, "z": li, "scroll": 1})
        return out

    def _tileset(self, t):
        _need(t < self.g["tilesets_n"], "no tileset %d" % t)
        return struct.unpack("<8I", self._read(self.g["tilesets"] + 64 * t, 32))

    def _wide(self, W, row):
        """A layer's width in blocks: the tileset's own (word 3, low half) where it is less than the room's (10-0 and 10-17)."""
        w = min(W * self.SW, row[3] & 0xFFFF)
        _need(w, "a tileset of no width")
        return w

    def _parts(self, s, r, li):
        at = self._room(s, r)
        _need(0 <= li < self.LAYERS and (s, r, li) not in self.g["left_out"], "room %d-%d: layer %d is not offered" % (s, r, li))
        t, _, W, H, m, size = self._layer(at, li)
        _need(m, "room %d-%d has no layer %d" % (s, r, li))
        _need(1 <= W <= 15 and 1 <= H <= 15, "layer %d: a size of %dx%d screens" % (li, W, H))
        row = self._tileset(t)
        wide = self._wide(W, row)
        _need(size >= 2 * wide * self.SH * H, "layer %d: a map of %d bytes for %dx%d blocks" % (li, size, wide, self.SH * H))
        grid = np.frombuffer(self._read(m, 2 * wide * self.SH * H), "<u2")
        rotates = row[7] == self.ROTATES
        kind = np.dtype(np.uint8 if rotates else "<u2")
        end = next((x for x in self.starts if x > row[0]), 0)
        n = (end - row[0]) // (16 * kind.itemsize)
        _need(int((grid & 0x3FFF).max()) < n <= 1024, "layer %d: a tileset of %d blocks" % (li, n))
        mts = np.zeros((n + 1, 16), np.uint16)   # (its block 0 is a block like the others: all go one up)
        mts[1:] = np.frombuffer(self._read(row[0], n * 16 * kind.itemsize), kind).reshape(n, 16)
        grid = (grid + 1).reshape(self.SH * H, wide)
        px, chunks = np.zeros(0x20000, np.uint8), {}
        packs = [(self._unlz(src), dst) for src, dst, _ in struct.iter_unpack("<III", self._read(at, 36)) if src]
        if (s, r) in self.moving:
            src, dst, size = self.moving[s, r]
            packs.append((self._read(src, size), dst))
        for d, dst in packs:
            o = dst - 0x06000000
            _need(0 <= o and o + len(d) <= 0x10000, "room %d-%d: tiles go to 0x%08X" % (s, r, dst))
            px[2 * o:2 * (o + len(d))] = _nibbles(d)
            chunks.update((c, (px, c)) for c in range(o // 0x800, -(-(o + len(d)) // 0x800)))
        pal = np.zeros((256, 4), np.uint8)
        pal[:] = (255, 0, 0, 255)   # (as Aria's: a color the room never loads is red)
        src, dst, size = struct.unpack("<III", self._read(at + 36, 12))
        o = (dst - 0x05000000) // 2
        _need(0 <= o and o + size // 2 <= 256, "room %d-%d: a palette at 0x%08X" % (s, r, dst))
        pal[o:o + size // 2] = _bgr555(np.frombuffer(self._read(src, size & ~1), "<u2"))
        rooms_, src = self.g["water"]
        if (s, r) in rooms_:
            pal[240:] = _bgr555(np.frombuffer(self._read(src, 32), "<u2"))
        return mts, grid, chunks, pal if rotates else pal.reshape(16, 16, 4), 3 if rotates else 2   # (the last: where tile 0 is, in 16 KB)

    def _blocks(self, mts, chunks, pal, base):
        if pal.ndim == 3:
            return super()._blocks(mts, chunks, pal, base)
        px = next(iter(chunks.values()))[0]   # (rotating: 64 bytes a tile, here as their halves)
        px = px[base * 0x8000:base * 0x8000 + 256 * 128].reshape(256, 64, 2)
        tiles = pal[px[..., 0] | px[..., 1] << 4]
        tiles[(px == 0).all(2)] = 0
        out = tiles.reshape(256, 8, 8, 4)[mts].reshape(-1, 4, 4, 8, 8, 4).transpose(0, 1, 3, 2, 4, 5).reshape(-1, 32, 32, 4)
        out[0] = 0
        return out


def _lay(blocks, grid, size):
    """The layer: each grid cell's block (u16: index bits 0-13, x flip 14, y flip 15)."""
    h, w = grid.shape
    out = np.zeros((h * size, w * size, 4), np.uint8)
    for y in range(h):
        for x in range(w):
            t = int(grid[y, x])
            i = t & 0x3FFF
            if i == 0 or i >= len(blocks):
                continue
            b = blocks[i]
            if t & 0x4000:
                b = b[:, ::-1]
            if t & 0x8000:
                b = b[::-1]
            out[y * size:(y + 1) * size, x * size:(x + 1) * size] = b
    return out


def _grid(blocks, cols):
    """Blocks in rows of `cols` (the tileset as a sheet)."""
    n, size = len(blocks), blocks.shape[1] if len(blocks) else 16
    rows = max(1, -(-n // cols))
    out = np.zeros((rows * size, cols * size, 4), np.uint8)
    for i in range(n):
        y, x = divmod(i, cols)
        out[y * size:(y + 1) * size, x * size:(x + 1) * size] = blocks[i]
    return out


class _J2meGame:
    """Order of Shadows's rooms (hodlib/j2me.py): one sector, its rooms in the .jar's order, one layer each."""
    BLOCK = 8

    def __init__(self, code, dump):
        from . import j2me
        self.code, self.dump, self.g = code, dump, GAMES[code]
        try:
            self.rooms = j2me.rooms(dump)
        except j2me.J2meError as e:
            raise RomTilesError(str(e)) from None
        _need(self.rooms, "the .jar has no rooms this reader knows")
        self.sectors = [self.rooms]

    def layers(self, s, r):
        _need(s == 0 and 0 <= r < len(self.rooms), "no room %d in sector %d" % (r, s))
        m = self.rooms[r]
        return [{"layer": 0, "w": m["w"] * self.BLOCK, "h": m["h"] * self.BLOCK, "z": 0, "scroll": 1}]

    def picture(self, s, r, li, part):
        from . import j2me
        _need(s == 0 and 0 <= r < len(self.rooms) and li == 0, "no room %d-%d layer %d" % (s, r, li))
        try:
            return j2me.room_picture(self.dump, r, part)
        except j2me.J2meError as e:
            raise RomTilesError(str(e)) from None


ENGINES = {"ds-ooe": _OoeGame, "gba-cotm": _CotmGame, "ds": _DsGame, "gba": _GbaGame, "j2me": _J2meGame}


# ------------------------------------------------------------------------------------------------ the player's ROMs

_LOCK = threading.Lock()
_READ = threading.RLock()   # (every ROM read: a DS game reads its pages and overlays through one file handle,
#                              and caches them; the servers' threads take turns)
_OPEN = {}   # (code -> (path, mtime, size, game))


def _library():
    from . import gamelibrary
    return gamelibrary.of(None if SOURCES == _SOURCES else os.path.dirname(SOURCES))


def sources(look=False):
    """{game code: path} of the player's linked ROMs (paths that are gone are left in: tell them by have()). look: files not looked
    at yet are opened first (never for a page's state)."""
    from . import gamelibrary
    from .scratch import ownrom
    if ownrom.KEPT:   # (the phone's app: the copies it keeps)
        return {c: p for c in GAMES for p in [ownrom.kept_path(c)] if os.path.isfile(p)}
    try:
        return _library().paths_for({c: g["kind"] for c, g in GAMES.items()}, collections=False, look=look, gone=True)
    except (gamelibrary.LibraryError, OSError):
        return {}


def have(code):
    return os.path.isfile(sources().get(code, ""))


def status():
    """The games, each with whether the player's ROM is known (for the editor's and the loader's lists)."""
    src = sources()
    return [{"game": c, "name": g["name"], "short": g["short"], "kind": g["kind"],
             "have": os.path.isfile(src.get(c, "")), "path": src.get(c, "")} for c, g in GAMES.items()]


def _open_path(path, kind=None):
    """kind: where the caller knows it (a kept copy's name doesn't say it)."""
    low = path.lower()
    if kind is None:
        kind = "nds-rom" if low.endswith(".nds") else "gba-rom" if low.endswith(".gba") else "j2me-jar" if low.endswith(".jar") else None
    if kind is None and low.endswith(".zip"):
        for k in ("nds-rom", "gba-rom", "j2me-jar"):
            try:
                return dumps.open_dump(path, k)
            except dumps.DumpError:
                continue
        raise RomTilesError("the zip holds no .nds or .gba ROM, nor Order of Shadows's .jar")
    _need(kind, "a .nds or .gba ROM, Order of Shadows's .jar (or a .zip holding one)")
    try:
        return dumps.open_dump(path, kind)
    except dumps.DumpError as e:
        raise RomTilesError(str(e)) from None


def add_source(path):
    """Remember the player's ROM at `path` (its game code must be one of GAMES). Returns the game code."""
    d = _open_path(path)
    try:
        code = d.game_code
        _need(code in GAMES, "%s is a ROM with game code %s; ROM tiles read %s" % (
            os.path.basename(path), code, ", ".join("%s (%s)" % (g["name"], c) for c, g in GAMES.items())))
        _need(d.kind == GAMES[code]["kind"], "not a %s ROM" % GAMES[code]["kind"])
    finally:
        d.close()
    with _READ, _LOCK:   # (_READ first, as render() takes them: the old dump closes when no thread reads it)
        from . import gamelibrary
        try:
            _library().link(path, GAMES[code]["kind"])
        except gamelibrary.LibraryError as e:
            raise RomTilesError(str(e)) from None
        old = _OPEN.pop(code, None)
        if old:
            old[3].dump.close()
    return code


def game(code):
    """The opened game of the player's ROM for `code` (cached while the file is unchanged). Use it under _READ."""
    _need(code in GAMES, "unknown game %r" % code)
    path = sources(look=True).get(code)
    _need(not path or os.path.isfile(path), "your %s ROM was at %s and isn't there any more: pick it again, here or in Settings > Your games" % (
        GAMES[code]["name"], path))
    _need(path, "this needs your own %s ROM: pick it (ROM tiles, Pick ROM)" % GAMES[code]["name"])
    st = os.stat(path)
    with _LOCK:
        got = _OPEN.get(code)
        if got and got[:3] == (path, st.st_mtime, st.st_size):
            return got[3]
        if got:
            got[3].dump.close()
            del _OPEN[code]
        d = _open_path(path, GAMES[code]["kind"])
        try:   # (kept open while cached: a DS game reads its page files as rooms are drawn)
            _need(d.game_code == code, "%s is no longer a %s ROM: pick it again" % (path, GAMES[code]["name"]))
            g = ENGINES[GAMES[code]["engine"]](code, d)
        except (struct.error, IndexError, dumps.DumpError) as e:
            d.close()
            raise RomTilesError("%s: damaged data (%s)" % (GAMES[code]["name"], e)) from None
        except BaseException:
            d.close()
            raise
        _OPEN[code] = (path, st.st_mtime, st.st_size, g)
        return g


def close(path):
    """The file at path is no longer read here (it is about to be replaced or removed)."""
    with _READ, _LOCK:
        for code in [c for c, got in _OPEN.items() if got[0] == path]:
            _OPEN.pop(code)[3].dump.close()


def fits(code, dump, recipes):
    """Whether this opened dump makes the pictures of these recipes (all of the game code), before it becomes the kept copy. Raises RomTilesError."""
    _need(getattr(dump, "game_code", None) == code, "another game")
    try:
        g = ENGINES[GAMES[code]["engine"]](code, dump)
    except (struct.error, IndexError, dumps.DumpError) as e:
        raise RomTilesError("%s: damaged data (%s)" % (GAMES[code]["name"], e)) from None
    for r in recipes:
        render(r, of=g)


def rooms(code):
    """[{"sector", "room", "layers": [...]}] of the game (rooms whose layers can't be read are left out)."""
    out = []
    with _READ:
        g = game(code)
        for s, rs in enumerate(g.sectors):
            for r in range(len(rs)):
                try:
                    ls = g.layers(s, r)
                except (RomTilesError, dumps.DumpError, struct.error, IndexError):   # (one damaged file: only its rooms are left out)
                    continue
                if ls:
                    out.append({"sector": s, "room": r, "layers": ls})
    return out


# ------------------------------------------------------------------------------------------------ recipes

def check_recipe(r, need_sha=True):
    """A recipe cleaned to its known keys (raises RomTilesError)."""
    _need(isinstance(r, dict), "a ROM tiles recipe is an object")
    _need(set(r) <= {"game", "sector", "room", "layer", "part", "scale", "sha256"}, "unknown recipe keys: %s" % ", ".join(
        sorted(set(r) - {"game", "sector", "room", "layer", "part", "scale", "sha256"})))
    _need(isinstance(r.get("game"), str) and r["game"] in GAMES, "game: one of %s" % ", ".join(GAMES))
    out = {"game": r["game"]}
    for k, hi in (("sector", 63), ("room", 255), ("layer", 3)):
        v = r.get(k)
        _need(isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= hi, "%s: a number from 0 to %d" % (k, hi))
        out[k] = v
    out["part"] = r.get("part", "tiles")
    _need(out["part"] in PARTS, "part: %s" % " or ".join(PARTS))
    out["scale"] = r.get("scale", 1)
    _need(out["scale"] in SCALES and not isinstance(out["scale"], bool), "scale: 1 or 2")
    if need_sha or "sha256" in r:
        _need(isinstance(r.get("sha256"), str) and SHA_RE.match(r["sha256"]), "sha256: 64 hex digits")
        out["sha256"] = r["sha256"]
    return out


def picture_sha(rgba):
    a = np.ascontiguousarray(rgba, np.uint8)
    return hashlib.sha256(struct.pack("<II", a.shape[1], a.shape[0]) + a.tobytes()).hexdigest()


def render(recipe, check=True, of=None):
    """The recipe's picture from the player's ROM: (h, w, 4) uint8. With check, a picture whose sha256 differs from
    the recipe's is refused (another release or a changed ROM: tile numbers would not match); without check a sha256 only picks
    the old drawing where a level was made with it. of: an opened game to read instead."""
    r = check_recipe(recipe, need_sha=check)

    def same(p):
        return picture_sha(p.repeat(2, 0).repeat(2, 1) if r["scale"] == 2 else p) == r["sha256"]
    try:
        with _READ:   # (game() may also close the dump of a ROM that changed: never while another thread reads it)
            g, at = of or game(r["game"]), (r["sector"], r["room"], r["layer"], r["part"])
            pic = g.picture(*at)
            if r["game"] in ("A2CE", "ACVE") and "sha256" in r and not same(pic):   # (a level made before these were mended keeps
                old = g.picture_before(*at)                                          #  the tiles it was made with)
                pic = old if same(old) else pic
    except (struct.error, IndexError, ValueError) as e:
        if isinstance(e, RomTilesError):
            raise
        raise RomTilesError("%s room %d-%d layer %d: damaged data (%s)" % (
            GAMES[r["game"]]["name"], r["sector"], r["room"], r["layer"], e)) from None
    if r["scale"] == 2:
        pic = pic.repeat(2, 0).repeat(2, 1)
    _need(max(pic.shape[:2]) <= MAX_SIDE, "that picture is larger than %d px" % MAX_SIDE)
    if check:
        _need(picture_sha(pic) == r["sha256"], "your %s ROM makes another picture for room %d-%d layer %d than the "
              "level's author's (another release, a changed ROM, or a level made with newer HoD Tools)" % (GAMES[r["game"]]["name"], r["sector"], r["room"],
                                                                        r["layer"]))
    return pic


def recipe_before(recipe):
    """The recipe with the old picture's sha256, when it is one of a picture mended since (picture_before) and this ROM draws it as the
    recipe says (not another copy of the game); else None."""
    r = check_recipe(recipe)
    if r["game"] not in ("A2CE", "ACVE"):
        return None
    if not drawn_now(r):
        return None
    try:
        with _READ:
            old = game(r["game"]).picture_before(r["sector"], r["room"], r["layer"], r["part"])
    except (struct.error, IndexError, ValueError, OSError):   # (no such ROM here, or a damaged one)
        return None
    sha = picture_sha(old.repeat(2, 0).repeat(2, 1) if r["scale"] == 2 else old)
    return None if sha == r["sha256"] else dict(r, sha256=sha)


def drawn_now(recipe):
    """Whether importing the recipe's room again gives its picture (not for one from before a mend, or without the ROM)."""
    try:
        return picture_sha(render({k: v for k, v in recipe.items() if k != "sha256"}, check=False)) == recipe["sha256"]
    except (RomTilesError, OSError):
        return False


def label(r):
    """Words for a recipe ("Dawn of Sorrow, sector 3 room 5, layer 1 tiles")."""
    return "%s, sector %d room %d, layer %d %s" % (GAMES.get(r.get("game"), {}).get("short", r.get("game")),
                                                   r.get("sector", 0), r.get("room", 0), r.get("layer", 0),
                                                   "tiles" if r.get("part") == "tiles" else "layout")


# ------------------------------------------------------------------------------------------------ levels and packages
# A built package of a level that paints with ROM tiles (or has a ROM far background) holds romtiles.json:
#   {"version": 1, "w", "h" (cells), "tilesets": {"<layer value's tileset number>": recipe, ...},
#    "fg": base64 u32 per cell (only the ROM tilesets' cells, else 0), "bg": the same, "far": recipe or null,
#    "far_fit": "tile" | "cover"}
# A level built as tile maps (tilemap.py, OpenHoD) has no layer pictures: its romtiles.json is version 2 with "tiled":
# true, w and h up to the tile map's 4095, and the cells are written into stage*_fg.tmap / _bg.tmap instead.
# Exporting a chapter clears those cells out of the layer pictures and leaves the far background black; installing it
# draws them again from the player's own ROM (finalize_package).
PACKAGE_FILE = "romtiles.json"
CELL = 16


def project_recipes(project, meta_of):
    """{tileset number (1-based, as layer values count them): recipe} of the project's ROM tilesets.
    meta_of(name) -> the custom tileset's checked metadata."""
    out = {}
    for i, key in enumerate(project.get("tilesets") or []):
        if isinstance(key, str) and key.startswith("custom:"):
            try:
                m = meta_of(key[7:])
            except (OSError, ValueError):
                continue
            if m.get("rom"):
                out[i + 1] = m["rom"]
    return out


def package_info(project, layers, w, h, meta_of, tiled=False):
    """romtiles.json's content for a level (None when it uses nothing from a ROM). layers: {"fg": u32 array, ...}."""
    import base64
    recipes = project_recipes(project, meta_of)
    far = project.get("far_rom")
    if far is not None:
        far = check_recipe(far)
    if not recipes and not far:
        return None
    out = {"version": 2 if tiled else 1, "w": w, "h": h, "tilesets": {str(k): v for k, v in recipes.items()}, "far": far,
           "far_fit": project.get("far_fit") if project.get("far_fit") in ("tile", "cover") else "tile"}
    if tiled:
        out["tiled"] = True
    for name, cells in layers.items():
        c = np.asarray(cells, "<u4").copy()
        keep = np.isin(c >> 24, np.array(sorted(recipes), np.uint32)) if recipes else np.zeros(c.shape, bool)
        c[~keep] = 0
        out[name] = base64.b64encode(c.tobytes()).decode() if keep.any() else None
    return out


def read_info(blob):
    """A package's romtiles.json, checked (someone else's file). Raises RomTilesError."""
    import base64
    from . import safejson
    try:
        d = safejson.loads(blob.decode("utf-8") if isinstance(blob, bytes) else blob)
    except (ValueError, UnicodeDecodeError):
        raise RomTilesError("damaged romtiles.json") from None
    _need(isinstance(d, dict) and d.get("version") in (1, 2), "romtiles.json: a newer version (update the tools)")
    tiled = d["version"] == 2 and d.get("tiled") is True
    w, h = d.get("w"), d.get("h")
    _need(all(isinstance(v, int) and not isinstance(v, bool) and 1 <= v <= 4095 for v in (w, h)),
          "romtiles.json: size")
    ts = d.get("tilesets")
    _need(isinstance(ts, dict) and len(ts) <= 255, "romtiles.json: tilesets")
    out = {"w": w, "h": h, "tiled": tiled, "tilesets": {}, "far": None, "far_fit": d.get("far_fit") if d.get("far_fit") in ("tile", "cover") else "tile"}
    for k, v in ts.items():
        _need(re.fullmatch(r"[1-9][0-9]{0,2}", k) and int(k) <= 255, "romtiles.json: tileset number %r" % k)
        out["tilesets"][int(k)] = check_recipe(v)
    if d.get("far") is not None:
        out["far"] = check_recipe(d["far"])
    for name in ("fg", "bg"):
        v = d.get(name)
        if v is None:
            out[name] = None
            continue
        _need(isinstance(v, str) and len(v) <= 4 * w * h * 4 // 3 + 8, "romtiles.json: %s cells" % name)
        try:
            a = np.frombuffer(base64.b64decode(v, validate=True), "<u4")
        except ValueError:
            raise RomTilesError("romtiles.json: %s cells" % name) from None
        _need(a.size == w * h, "romtiles.json: %s cells" % name)
        _need(np.isin(a[a != 0] >> 24, np.array(sorted(out["tilesets"]) or [0], np.uint32)).all(),
              "romtiles.json: %s cells name a tileset it has no recipe for" % name)
        out[name] = a
    return out


def games_of(info):
    """The game codes a package's romtiles.json needs, sorted."""
    return sorted({r["game"] for r in info["tilesets"].values()} | ({info["far"]["game"]} if info["far"] else set()))


def _arc_layers(pkg_dir):
    """{"fg"/"bg": the package's layer arc path}."""
    import glob
    out = {}
    for name in ("fg", "bg"):
        got = glob.glob(os.path.join(glob.escape(pkg_dir), "data", "arc", "stage*_%s.arc" % name))
        if len(got) == 1:
            out[name] = got[0]
    return out


def _tmap_layers(pkg_dir):
    """{"fg"/"bg": the package's layer tile map path} (a level built as tile maps)."""
    import glob
    out = {}
    for name in ("fg", "bg"):
        got = glob.glob(os.path.join(glob.escape(pkg_dir), "data", "arc", "stage*_%s.tmap" % name))
        if len(got) == 1:
            out[name] = got[0]
    return out


def _far_path(pkg_dir):
    import glob
    got = glob.glob(os.path.join(glob.escape(pkg_dir), "data", "stage", "stage*_far.dds"))
    return got[0] if len(got) == 1 else None


def _edit_layer(arc_path, edit):
    """Run edit(rgba) on the layer picture inside an arc and write it back (data= bytes; returns the new arc)."""
    from . import dds
    from .arc import read_arc, write_arc
    with open(arc_path, "rb") as f:
        entries = read_arc(f.read())
    _need(len(entries) == 1, "a layer arc with %d pictures" % len(entries))
    name, tex = entries[0]
    img = np.array(dds.decode(tex))
    edit(img)
    return write_arc([(name, dds.encode_argb(img, mips=2))])


def stripped_files(pkg_dir):
    """{package-relative path: bytes} replacing the files that hold ROM art, for a chapter export: the layer pictures
    with the ROM cells cleared, a black far background. {} when the package has no romtiles.json."""
    p = os.path.join(pkg_dir, PACKAGE_FILE)
    if not os.path.exists(p):
        return {}
    with open(p, "rb") as f:
        info = read_info(f.read())
    out = {}
    if info["tiled"]:   # (tile maps: the ROM cells emptied and their tiles dropped, tilemap.strip_cells)
        from . import tilemap
        for name, path in _tmap_layers(pkg_dir).items():
            if info.get(name) is not None:
                with open(path, "rb") as f:
                    data = f.read()
                out[os.path.relpath(path, pkg_dir).replace("\\", "/")] = tilemap.strip_cells(
                    data, (info[name] != 0).reshape(info["h"], info["w"]))
    for name, arc in ({} if info["tiled"] else _arc_layers(pkg_dir)).items():
        cells = info.get(name)
        if cells is None:
            continue

        def clear(img, cells=cells):
            m = (cells != 0).reshape(info["h"], info["w"])
            mask = np.repeat(np.repeat(m, CELL, 0), CELL, 1)
            img[:mask.shape[0], :mask.shape[1]][mask] = 0
        out[os.path.relpath(arc, pkg_dir).replace("\\", "/")] = _edit_layer(arc, clear)
    far = _far_path(pkg_dir)
    if info["far"] and far:
        from . import dds
        with open(far, "rb") as f:
            hd = dds.header(f.read(128))
        out[os.path.relpath(far, pkg_dir).replace("\\", "/")] = dds.encode_dxt1(
            np.zeros((hd["height"], hd["width"], 4), np.uint8) + np.array([0, 0, 0, 255], np.uint8))
    return out


def _atlas(recipe):
    from . import tilesets
    from PIL import Image
    atlas, _, _ = tilesets.slice_image(Image.fromarray(render(recipe), "RGBA"))
    return np.asarray(atlas)


def finalize_package(pkg_dir):
    """Draw a package's ROM tiles and far background from the player's own ROMs (a chapter just unpacked).
    Raises RomTilesError naming the ROM that is missing or differs. Nothing to do without romtiles.json."""
    p = os.path.join(pkg_dir, PACKAGE_FILE)
    if not os.path.exists(p):
        return []
    with open(p, "rb") as f:
        info = read_info(f.read())
    missing = [GAMES[c]["name"] for c in games_of(info) if not have(c)]
    _need(not missing, "this chapter's art comes from your own %s ROM%s: pick %s in the Mod Loader (ROM tiles), "
          "then install it again" % (" and ".join(missing), "s" if len(missing) > 1 else "", "them" if len(missing) > 1 else "it"))
    atlases = {}

    def tile_of(v):
        ts, tile = v >> 24, v & 0x7FFFFF
        if ts not in atlases:
            atlases[ts] = _atlas(info["tilesets"][ts])
        a = atlases[ts]
        r, c = divmod(tile, 64)
        _need((r + 1) * CELL <= a.shape[0], "tile %d is past its ROM tileset" % tile)
        return a[r * CELL:(r + 1) * CELL, c * CELL:(c + 1) * CELL]
    if info["tiled"]:   # (a tile map level: the tiles go into the .tmap files' lists, tilemap.set_cells)
        from . import tilemap
        for name, path in _tmap_layers(pkg_dir).items():
            cells = info.get(name)
            if cells is None:
                continue
            with open(path, "rb") as f:
                data = f.read()
            tw, th, _, _ = tilemap.read_tmap(data)
            _need((tw, th) == (info["w"], info["h"]), "the level's tile map isn't the size romtiles.json says")
            try:
                data = tilemap.set_cells(data, {int(i): tile_of(int(cells[i])) for i in np.nonzero(cells)[0]})
            except ValueError as e:
                if isinstance(e, RomTilesError):
                    raise
                raise RomTilesError(str(e)) from None
            tmp = path + ".tmp"
            with open(tmp, "wb") as f:
                f.write(data)
            os.replace(tmp, path)
    for name, arc in ({} if info["tiled"] else _arc_layers(pkg_dir)).items():
        cells = info.get(name)
        if cells is None:
            continue

        def paint(img, cells=cells):
            for idx in np.nonzero(cells)[0]:
                v = int(cells[idx])
                y, x = divmod(int(idx), info["w"])
                img[y * CELL:(y + 1) * CELL, x * CELL:(x + 1) * CELL] = tile_of(v)
        data = _edit_layer(arc, paint)
        with open(arc, "wb") as f:
            f.write(data)
    far = _far_path(pkg_dir)
    if info["far"] and far:
        from . import dds
        from .build_package import far_from_image, far_size
        from PIL import Image
        img = far_from_image(Image.fromarray(render(info["far"]), "RGBA"), *far_size(info["w"], info["h"]),
                             info["far_fit"], pixel_art=True)
        with open(far, "wb") as f:
            f.write(dds.encode_dxt1(img))
    return games_of(info)
