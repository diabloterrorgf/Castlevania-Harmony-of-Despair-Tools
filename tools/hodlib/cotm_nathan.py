"""Nathan's art from the player's own Castlevania: Circle of the Moon (USA) ROM, for the Nathan port (CVHDmods).

Clean reimplementations of DanaCrysalis's converters (CVHDmods, ported with permission), read from their source and
never run:
  * core/tools/cotm_extract.py:53-198               Rom, sprites() (what is kept: parts, indexed part pixels,
                                                     animation steps), effect_records() (the effect resource scan)
  * mods/nathan/tools/nathan_rom_animations.py      the 31 body slots on Simon (8-bit)'s p_simon.opd    (body_sprite)
  * mods/nathan/tools/nathan_spin_hitboxes.py       clear_body: the spin slots carry no hitboxes          (body_sprite)
  * core/tools/sheet2hod.py:375-396                 pack(): the 128x128 shelf packer                      (pack)
  * mods/nathan/tools/nathan_card_swap_assets.py    the 20 Card Swap illustrations (BIOS LZ77)            (card_art)
The outputs are byte for byte what Dana's tools write (hodsprite.write_opd/write_csr/write_col), checked by
test_cotm_nathan.py against a line-for-line transcription of Dana's algorithm (no Nathan installer with output hashes
exists). Every function is pure: bytes in, {file name: bytes} + a report out; nothing is written.

Inputs:
  rom        the player's USA ROM (game code AAME, SHA-1 d661b01e...c522, Dana's check): bytes, or anything with
             read_range(offset, size) and size (an opened hodlib.dumps.GbaRom)
  read(rel)  the player's own Simon (8-bit) package data/ folder (official DLC 2DFBA400...58): rel like
             "opd/player/simon/p_simon.opd" (hodlib.sotn_sprites.folder_reader makes one)
  dive_kick  Dana's two hand-made dive kick poses (mods/nathan/art/dive_kick/*.png, Dana's own art, carried by the mod):
             {"graves_down_spike.png": bytes, "graves_diagonal_spike.png": bytes}

CotM sprite formats (little-endian, ROM base 0x08000000):
  body table 0xDEA88   128 x 20 bytes: gfx pointer, VRAM destination, gfx length, parts pointer, animation pointer;
                       every body part uses the base palette 0x456464 (8 x 16 colours, BGR555)
  effect records       found by Dana's scan of 0xC0000..0x110000 (effect_records): gfx, VRAM dest, length, palette,
                       palette dest, palette size, then the parts and script that follow the tiles
  parts                8 bytes: s16 x, s16 y, u16 tile (bits 12-15 palette bank), u16 flags (bit 0 ends the frame,
                       4/5 flip x/y, 6-7 size, 14-15 shape); frame n starts at record n
  tiles                4bpp, 1D mapping (a WxH part reads W/8 x H/8 consecutive tiles), low nibble = left pixel
  scripts              (u16 word, u16 frame): ticks = word & 0x1FFF, 0x2000/0x4000 flip x/y; 0x8000 is a control
                       step, ending the script when word & 15 is 0 or 2
HoD formats: .opd/.csr/.col as hodlib/sotn_sprites.py (written with its OpdDoc and record helpers).

Standard library only.
"""
import bisect
import hashlib
import struct
import zlib

from . import sotn_sprites as ss

__all__ = ["CotmNathanError", "check_rom", "rom_bytes", "body_records", "effect_records", "Resource", "Library",
           "source_sequence", "slot_config", "pack", "decode_png", "body_sprite", "card_art", "lz77",
           "COTM_SHA1", "COTM_SHA256", "GAME_CODE", "SIMON_FILES", "SIMON_SHA256", "DIVE_KICK_FILES",
           "DIVE_KICK_SHA256", "BODY_FOLDER", "CARD_NAMES"]


class CotmNathanError(ValueError):
    pass


def _need(cond, what):
    if not cond:
        raise CotmNathanError(what)


# ------------------------------------------------------------------------------------------------ the ROM

BASE = 0x08000000
GAME_CODE = "AAME"
COTM_SHA1 = "d661b01eb94186435723ac03344792c11c20c522"         # Dana's check (cotm_extract.py:32)
COTM_SHA256 = "ad9fabaf4398e0f4a2a095bacddc6c0dc7e139903b41e088ca3590c44b684da0"
ROM_SIZE = 8 << 20
SIZES = [[(8, 8), (16, 16), (32, 32), (64, 64)],
         [(16, 8), (32, 8), (32, 16), (64, 32)],
         [(8, 16), (8, 32), (16, 32), (32, 64)]]
BODY_TABLE, BODY_COUNT, BODY_PALETTE = 0xDEA88, 128, 0x456464
TIMING_HZ = 59.727500569606                                    # (cotm_extract's timing_hz, as its JSON gives it back)


def rom_bytes(rom):
    """The ROM as bytes (from bytes or an opened dumps.GbaRom); its size checked."""
    if hasattr(rom, "read_range"):
        size = getattr(rom, "size", None)
        _need(isinstance(size, int) and size == ROM_SIZE, "not the 8 MB Circle of the Moon ROM")
        rom = rom.read_range(0, size)
    _need(isinstance(rom, (bytes, bytearray, memoryview)), "the ROM must be bytes or an opened GBA ROM")
    rom = bytes(rom)
    _need(len(rom) == ROM_SIZE, "not the 8 MB Circle of the Moon ROM (%d bytes)" % len(rom))
    return rom


def check_rom(rom):
    """The ROM bytes, checked against the one release every offset is for (Dana's SHA-1)."""
    rom = rom_bytes(rom)
    _need(rom[0xAC:0xB0] == GAME_CODE.encode(), "not Circle of the Moon USA (game code %r)" % rom[0xAC:0xB0])
    _need(hashlib.sha1(rom).hexdigest() == COTM_SHA1,
          "not the unmodified USA Circle of the Moon ROM (SHA-1 %s expected)" % COTM_SHA1)
    return rom


def _words(rom, p, n=1):
    _need(0 <= p and p + 4 * n <= len(rom), "ROM read out of range at 0x%X" % p)
    return struct.unpack_from("<%dI" % n, rom, p)


def _u16(rom, p):
    _need(0 <= p and p + 2 <= len(rom), "ROM read out of range at 0x%X" % p)
    return struct.unpack_from("<H", rom, p)[0]


def _palette5(rom, off):
    """16 colours (r, g, b, 0), 5-bit channels, of the BGR555 palette at off."""
    _need(0 <= off and off + 32 <= len(rom), "palette out of range at 0x%X" % off)
    return [(v & 31, (v >> 5) & 31, (v >> 10) & 31, 0) for v in struct.unpack_from("<16H", rom, off)]


def body_records(rom):
    """cotm_extract's default records: (descriptor, gfx, vram, length, parts, animation, palette offset)."""
    return [(BODY_TABLE + i * 20,) + _words(rom, BODY_TABLE + i * 20, 5) + (BODY_PALETTE,) for i in range(BODY_COUNT)]


def effect_records(rom):
    """cotm_extract.effect_records: the DMA resource records of 0xC0000..0x110000 and their part/script pair
    -> (records, missing). A record whose script did not check out ends with the end of its parts (8 items)."""
    _need(isinstance(rom, (bytes, bytearray, memoryview)) and len(rom) >= 0x110004,
          "the effect scan needs the ROM's first 0x110004 bytes")
    lo, hi = BASE + 0x390000, BASE + 0x660000
    pairs = {}
    for p in range(0xC0000, 0x110000, 4):
        first, second = _words(rom, p, 2)
        if lo <= first < second < hi and (second - first) % 8 == 0:
            pairs.setdefault(first, []).append((second, p))
    referenced = sorted({w for w in struct.unpack_from("<%dI" % (0x110000 // 4), rom, 0) if lo <= w < hi})
    result, missing = [], []
    for p in range(0xC0000, 0x110000 - 24, 4):
        gfx, dest, n, pal, pdest, pn = _words(rom, p, 6)
        if not (lo <= gfx < hi and 0x6010000 <= dest < 0x6020000 and 0 < n <= 0x10000
                and pdest in (0x5000280, 0x5000200, 0x5000240) and 32 <= pn <= 512):
            continue
        if gfx + n not in pairs:
            at = bisect.bisect_right(referenced, gfx + n)
            _need(at < len(referenced), "effect record at 0x%X: no script after its tiles" % p)
            animation = referenced[at]
        else:
            animation = min(pairs[gfx + n])[0]
        valid = True
        q = animation - BASE
        stop = min(animation - BASE + 2048, len(rom))
        while True:
            if q + 4 > stop:                 # (Dana's q >= stop, except a step cut by the end of the data)
                valid = False
                break
            duration, frame = struct.unpack_from("<HH", rom, q)
            if duration & 0x8000:
                if duration & 15 in (0, 2):
                    break
            elif not 0 < duration & 0x1FFF < 1000 or (frame != 0xFFFF and gfx + n + frame * 8 >= animation):
                valid = False
                break
            q += 4
        if valid and (animation - gfx - n) % 8 == 0:
            result.append((p, gfx, dest, n, gfx + n, animation, pal - BASE))
            continue
        end = gfx + n
        while end < min(gfx + n + 0x10000, BASE + len(rom) - 8):
            x, y, tile, flags = struct.unpack_from("<hhHH", rom, end - BASE)
            shape, size = (flags >> 14) & 3, (flags >> 6) & 3
            t = tile & 0x3FF
            tb = (dest - 0x6010000) // 32
            if tb and t >= tb:
                t -= tb
            if shape >= 3 or abs(x) > 512 or abs(y) > 512:
                break
            w, h = SIZES[shape][size]
            if t * 32 + w * h // 2 > n:
                break
            end += 8
        if end > gfx + n:
            result.append((p, gfx, dest, n, gfx + n, 0, pal - BASE, end))
        else:
            missing.append({"descriptor_offset": p, "gfx_offset": gfx - BASE, "size": n, "palette_offset": pal - BASE})
    return result, missing


class Chunk:
    """One OAM part of a frame: position, size, flags, the palette it reads and its indexed pixels (w x h bytes,
    before the part's own flips)."""
    __slots__ = ("offset", "x", "y", "tile", "flags", "w", "h", "palette_offset", "pixels")

    def __init__(self, **kw):
        for k, v in kw.items():
            setattr(self, k, v)


class Resource:
    """One CotM sprite resource as cotm_extract.sprites keeps it: steps (dicts word, argument, ticks, flip_x, flip_y,
    offset) and frames {number: {"parts": [Chunk], "bounds": (x0, y0, x1, y1)}}."""

    def __init__(self, rom, records, index):
        _need(0 <= index < len(records), "resource %d is not in the table" % index)
        rec = records[index]
        descriptor, gfx, vram, length, parts, animation, pal_offset = rec[:7]
        self.index, self.descriptor, self.vram, self.palette_offset = index, descriptor, vram, pal_offset
        gfx -= BASE
        parts -= BASE
        animation = animation - BASE if animation else None
        if len(rec) > 7:
            parts_end = rec[7] - BASE
        else:
            parts_end = min(r[5] - BASE for r in records if r[4] - BASE == parts)
        _need(0 <= gfx < parts <= parts_end < len(rom), "resource %d: tiles/parts out of order" % index)
        self.gfx, self.length, self.parts_offset, self.parts_end, self.animation = gfx, length, parts, parts_end, \
            animation
        tiles = rom[gfx:gfx + length]
        steps = []
        if animation is not None:
            p = animation
            for _ in range(512):
                _need(0 <= p and p + 4 <= len(rom), "resource %d: script out of range" % index)
                duration, frame = struct.unpack_from("<HH", rom, p)
                steps.append({"offset": p, "word": duration, "argument": frame,
                              "ticks": None if duration & 0x8000 else duration & 0x1FFF,
                              "flip_x": bool(duration & 0x2000), "flip_y": bool(duration & 0x4000)})
                p += 4
                if duration & 0x8000 and duration & 15 in (0, 2):
                    break
            else:
                raise CotmNathanError("unterminated animation in resource %d" % index)
        self.steps = steps
        tile_base = (_u16(rom, parts + 4) & 0x3FF) & ~0xFF if vram != 0x6010000 else 0
        ids = {s["argument"] for s in steps if s["ticks"] is not None and s["argument"] != 0xFFFF}
        if (parts_end - parts) % 8 == 0:
            candidates = {0}
            for q in range(parts, parts_end - 8, 8):
                if _u16(rom, q + 6) & 1:
                    candidates.add((q + 8 - parts) // 8)
            for c in candidates:
                for q in range(parts + c * 8, parts_end, 8):
                    if _u16(rom, q + 6) & 1:
                        ids.add(c)
                        break
        bank_dest = bank_size = None
        if vram != 0x6010000:
            bank_dest, bank_size = _words(rom, descriptor + 16, 2)
        self.frames = {}
        for number in sorted(ids):
            q = parts + 8 * number
            chunks = []
            for _ in range(128):
                _need(parts <= q < parts_end and q + 8 <= len(rom),
                      "resource %d frame %d: part outside the part block" % (index, number))
                x, y, tile, flags = struct.unpack_from("<hhHH", rom, q)
                shape, size = (flags >> 14) & 3, (flags >> 6) & 3
                _need(shape < 3, "resource %d frame %d: bad part shape" % (index, number))
                w, h = SIZES[shape][size]
                chunks.append(Chunk(offset=q, x=x, y=y, tile=tile, flags=flags, w=w, h=h))
                q += 8
                if flags & 1:
                    break
            else:
                raise CotmNathanError("resource %d frame %d: unterminated frame" % (index, number))
            for c in chunks:
                off = pal_offset
                if bank_dest is not None:
                    delta = (c.tile >> 12) - (bank_dest - 0x5000200) // 32
                    if 0 <= delta < bank_size // 32:
                        off = pal_offset + 32 * delta
                c.palette_offset = off
                tn = c.tile & 0x3FF
                if tile_base and tn >= tile_base:
                    tn -= tile_base
                px = bytearray(c.w * c.h)
                row_tiles = c.w // 8
                for yy in range(c.h):
                    base = (tn + (yy // 8) * row_tiles) * 32 + (yy % 8) * 4
                    for xx in range(c.w):
                        o = base + (xx // 8) * 32 + (xx % 8) // 2
                        _need(o < len(tiles), "resource %d frame %d: tile overrun" % (index, number))
                        px[yy * c.w + xx] = (tiles[o] >> (4 * (xx % 2))) & 15
                c.pixels = bytes(px)
            x0 = min(c.x for c in chunks)
            y0 = min(c.y for c in chunks)
            x1 = max(c.x + c.w for c in chunks)
            y1 = max(c.y + c.h for c in chunks)
            self.frames[number] = {"parts": chunks, "bounds": (x0, y0, x1, y1)}


class Library:
    """The ROM's body ("sprites") and effect ("effects") resources, read when first asked for."""

    def __init__(self, rom):
        self.rom = check_rom(rom)
        self._records = {"sprites": body_records(self.rom)}
        self._cache = {}

    def records(self, family):
        _need(family in ("sprites", "effects"), "unknown resource family %r" % family)
        if family not in self._records:
            self._records[family] = effect_records(self.rom)[0]
        return self._records[family]

    def resource(self, family, index):
        key = (family, index)
        if key not in self._cache:
            self._cache[key] = Resource(self.rom, self.records(family), index)
        return self._cache[key]


# ------------------------------------------------------------------------------------------------ images
# An image is (w, h, pixels): pixels a bytes of palette indices, row by row (PIL "P" mode's tobytes()).

def _flip_x(im):
    w, h, px = im
    return w, h, b"".join(px[r * w:(r + 1) * w][::-1] for r in range(h))


def _flip_y(im):
    w, h, px = im
    return w, h, b"".join(px[r * w:(r + 1) * w] for r in range(h - 1, -1, -1))


def _crop(im, box):
    w, h, px = im
    l, t, r, b = box
    _need(0 <= l < r <= w and 0 <= t < b <= h, "crop box outside the image")
    return r - l, b - t, b"".join(px[y * w + l:y * w + r] for y in range(t, b))


def pack(sizes, page=128):
    """sheet2hod.pack: shelf-pack (w, h) rectangles into page x page sheets, tallest first (stable) -> ([(page, x, y)],
    page count)."""
    order = sorted(range(len(sizes)), key=lambda i: -sizes[i][1])
    pages, place = [], [None] * len(sizes)
    for i in order:
        w, h = sizes[i]
        _need(0 < w <= page and 0 < h <= page, "piece %dx%d does not fit a page" % (w, h))
        for pi, shelves in enumerate(pages):
            spot = None
            for s in shelves:
                if s["h"] >= h and s["x"] + w <= page:
                    spot = s
                    break
            if spot is None:
                top = sum(s["h"] for s in shelves)
                if top + h <= page:
                    spot = {"y": top, "h": h, "x": 0}
                    shelves.append(spot)
            if spot:
                place[i] = (pi, spot["x"], spot["y"])
                spot["x"] += w
                break
        else:
            pages.append([{"y": 0, "h": h, "x": w}])
            place[i] = (len(pages) - 1, 0, 0)
    return place, len(pages)


MAX_PNG_SIDE = 4096


def decode_png(data):
    """(w, h, [(r, g, b, a)]) of an 8-bit, non-interlaced PNG (grey, RGB, palette, grey+alpha, RGBA), as PIL's
    convert('RGBA') gives it."""
    _need(isinstance(data, (bytes, bytearray)) and data[:8] == b"\x89PNG\r\n\x1a\n", "not a PNG file")
    p, ihdr, idat, plte, trns = 8, None, [], None, None
    while p + 8 <= len(data):
        n, kind = struct.unpack_from(">I4s", data, p)
        _need(p + 12 + n <= len(data), "truncated PNG chunk")
        body = data[p + 8:p + 8 + n]
        _need(zlib.crc32(data[p + 4:p + 8 + n]) & 0xFFFFFFFF == struct.unpack_from(">I", data, p + 8 + n)[0],
              "PNG chunk checksum")
        if kind == b"IHDR":
            _need(n == 13, "PNG header of %d bytes (13 expected)" % n)
            ihdr = struct.unpack(">IIBBBBB", body)
        elif kind == b"IDAT":
            idat.append(body)
        elif kind == b"PLTE":
            plte = body
        elif kind == b"tRNS":
            trns = body
        elif kind == b"IEND":
            break
        p += 12 + n
    _need(ihdr is not None and idat, "PNG without header or data")
    w, h, depth, ctype, comp, filt, interlace = ihdr
    _need(0 < w <= MAX_PNG_SIDE and 0 < h <= MAX_PNG_SIDE, "PNG size %dx%d" % (w, h))
    _need(depth == 8 and comp == 0 and filt == 0 and interlace == 0 and ctype in (0, 2, 3, 4, 6),
          "unsupported PNG (8-bit, non-interlaced only)")
    bpp = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[ctype]
    stride = w * bpp
    d = zlib.decompressobj()
    try:
        raw = d.decompress(b"".join(idat), (stride + 1) * h + 1)
    except zlib.error as e:
        raise CotmNathanError("PNG data: %s" % e) from None
    _need(len(raw) >= (stride + 1) * h, "PNG data too short")
    rows, prev = [], bytearray(stride)
    for y in range(h):
        f = raw[y * (stride + 1)]
        line = bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        _need(f <= 4, "PNG filter %d" % f)
        for i in range(stride):
            a = line[i - bpp] if i >= bpp else 0
            b = prev[i]
            c = prev[i - bpp] if i >= bpp else 0
            if f == 1:
                line[i] = (line[i] + a) & 255
            elif f == 2:
                line[i] = (line[i] + b) & 255
            elif f == 3:
                line[i] = (line[i] + ((a + b) >> 1)) & 255
            elif f == 4:
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                line[i] = (line[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        rows.append(bytes(line))
        prev = line
    out = []
    for line in rows:
        for x in range(w):
            v = line[x * bpp:(x + 1) * bpp]
            if ctype == 6:
                out.append(tuple(v))
            # tRNS keys are 16-bit values; Pillow's convert('RGBA') compares only their low bytes with 8-bit samples
            # (a key of 0x0105 makes grey 5 transparent), and so does this reader, to stay Pillow's twin.
            elif ctype == 2:
                key = trns is not None and len(trns) == 6 and v == bytes(trns[1::2])
                out.append((v[0], v[1], v[2], 0 if key else 255))
            elif ctype == 0:
                key = trns is not None and len(trns) == 2 and v[0] == trns[1]
                out.append((v[0],) * 3 + (0 if key else 255,))
            elif ctype == 4:
                out.append((v[0], v[0], v[0], v[1]))
            else:
                _need(plte is not None and v[0] * 3 + 3 <= len(plte), "PNG palette index")
                a = trns[v[0]] if trns is not None and v[0] < len(trns) else 255
                out.append(tuple(plte[v[0] * 3:v[0] * 3 + 3]) + (a,))
    return w, h, out


# ------------------------------------------------------------------------------------------------ body slots

def _spec(move, source, **kw):
    return dict(move=move, source=source, **kw)


def slot_config():
    """nathan_rom_animations.configuration()['slots']: the 31 body slots (int keys)."""
    S = _spec
    return {
        0: S('idle', 0),
        1: S('walk', 7),
        2: S('crouch hold', 4, select=[2], delays=[5]),
        3: S('stand from crouch', 6),
        4: S('jump rise', 10, hold=1),
        5: S('fall', 16, hold=29),
        6: S('landing', 15, hold=1),
        7: S('slide', 22, rescale=31, adaptation='Complete native slide sequence, fitted to the existing host 31-tick '
             'slide window.'),
        8: S('dive kick (straight down)', 22, select=[5], delays=[31], png='graves_down_spike.png',
             adaptation='Hand-made pose (modding/art/dive_kick), drawn in Nathan\'s own palettes.'),
        9: S('dive kick (diagonal)', 22, select=[5], delays=[31], png='graves_diagonal_spike.png',
             adaptation='Hand-made pose (modding/art/dive_kick), drawn in Nathan\'s own palettes; facing mirrors it.'),
        10: S('standing damage', 27),
        11: S('crouching damage', 28),
        12: S('knockback', 27, select=[2, 3], delays=[7, 24], adaptation='Airborne recoil poses held for the host '
              'knockback window.'),
        13: S('petrified', 30, select=[0], delays=[16], stone=True, adaptation='Grayscale native rigid pose for the '
              'host petrification status.'),
        14: S('shake free', 30, delays=[4, 4, 4, 4], stone=True, x_offsets=[0, -1, 0, 1], adaptation='Native rigid '
              'poses with the host shake cadence.'),
        15: S('death', 29, total=160, adaptation='All native death frames at source cadence; extend final pose to '
              'retain the host death cleanup window.'),
        16: S('standing whip', 17),
        17: S('crouching whip', 18),
        18: S('subweapon throw', 24),
        19: S('crouching subweapon', 18, select=[0, 1, 2, 3, 4], delays=[4, 4, 3, 3, 5], crop=[-12, -22, 16, 1],
              adaptation='Crouched arm windup/release poses cropped to the body; no native crouched throwing sequence '
              'exists in the current body bank.'),
        20: S('co-op waiting', 25, select=[4], delays=[20], adaptation='Summoning preparation pose for the host co-op '
              'wait.'),
        21: S('co-op start', 25, select=[0, 1, 2, 3, 4], rescale=25, adaptation='Summon startup adapted to the host '
              '25-tick co-op start.'),
        22: S('co-op loop', 25, select=list(range(5, 13)), adaptation='Native summoning glow loop while the co-op state '
              'is active.'),
        23: S('landing recovery roll', 29, select=[7, 8, 9], append={'source': 6}, adaptation='Ground recovery poses '
              'followed by the native stand-up sequence.'),
        24: S('back dash', 9, rescale=21, adaptation='Native braking/recoil cycle adapted to the host 21-tick back '
              'dash.'),
        25: S('hold up', 0, select=[0], delays=[1], adaptation='Nathan has no separate look-up pose; intentional idle '
              'pose.'),
        26: S('tackle', 29, adaptation="Nathan's CotM Tackle (shoulder lunge, impact burst, roll) for his Martial Art; "
              "replaces Simon's unused shot pose. Played through motion 193."),
        27: S('fireball impact', 20, family='effects', adaptation='Native flame dissipating effect replaces the '
              'incorrectly mapped death animation.'),
        28: S('held whip rotation', 20),
        29: S('crouching held whip rotation', 21),
        30: S('lower into crouch', 4),
    }


def source_sequence(lib, spec):
    """nathan_rom_animations.source_sequence: the drawn steps of a resource's first script, retimed from 59.7275 Hz
    to 60 Hz (cumulative endpoints) and adapted by the spec (select, hold, delays, rescale, append, total, x_offsets).
    Each step: dict(resource, family, argument, frame, flip_x, flip_y, ticks, delay, x_offset)."""
    family = spec.get('family', 'sprites')
    res = lib.resource(family, spec['source'])
    steps = [dict(s) for s in res.steps if s['ticks'] is not None and s['argument'] != 0xFFFF]
    if 'select' in spec:
        _need(all(0 <= i < len(steps) for i in spec['select']), "slot selects a step the script lacks")
        steps = [dict(steps[i]) for i in spec['select']]
    offsets = spec.get('x_offsets', [0] * len(steps))
    _need(len(offsets) >= len(steps), "x_offsets shorter than the steps")
    for i, s in enumerate(steps):
        s['ticks'] = spec.get('hold', 1) if s['ticks'] == 4095 else s['ticks']
        s['family'], s['resource'] = family, spec['source']
        _need(s['argument'] in res.frames, "script frame %d missing" % s['argument'])
        s['frame'] = res.frames[s['argument']]
        s['x_offset'] = offsets[i]
    endpoint = 0
    last = 0
    for s in steps:
        endpoint += s['ticks'] * 60 / TIMING_HZ
        end = round(endpoint)
        s['delay'] = max(1, end - last)
        last = end
    if 'delays' in spec:
        _need(len(spec['delays']) == len(steps), "delays do not match the steps")
        for s, d in zip(steps, spec['delays']):
            s['delay'] = d
    if 'rescale' in spec:
        total = sum(s['delay'] for s in steps)
        endpoint = 0
        last = 0
        for s in steps:
            endpoint += s['delay'] * spec['rescale'] / total
            end = round(endpoint)
            s['delay'] = max(1, end - last)
            last = end
    if 'append' in spec:
        steps += source_sequence(lib, spec['append'])
    if 'total' in spec:
        steps[-1]['delay'] += spec['total'] - sum(s['delay'] for s in steps)
    _need(all(0 < s['delay'] < 4095 for s in steps), "a step's delay is out of range")
    return steps


def step_part_images(step, crop=None):
    """[(x, y, image, chunk)] of a script step's frame: the parts' pixels with their own flips and the step's flips
    applied, the step's x offset, and the slot's crop box (parts outside it dropped)."""
    out = []
    for c in step['frame']['parts']:
        im = (c.w, c.h, c.pixels)
        x, y = c.x, c.y
        if c.flags & 0x10:
            im = _flip_x(im)
        if c.flags & 0x20:
            im = _flip_y(im)
        if step['flip_x']:
            im = _flip_x(im)
            x = -x - im[0]
        if step['flip_y']:
            im = _flip_y(im)
            y = -y - im[1]
        x += step['x_offset']
        if crop:
            x0, y0, x1, y1 = crop
            box = (max(x, x0), max(y, y0), min(x + im[0], x1), min(y + im[1], y1))
            if box[0] >= box[2] or box[1] >= box[3]:
                continue
            im = _crop(im, (box[0] - x, box[1] - y, box[2] - x, box[3] - y))
            x, y = box[:2]
        out.append((x, y, im, c))
    return out


class _Atlas:
    """Distinct images (keyed as Dana keys them: size and pixels) and distinct palettes (5-bit, pad 0)."""

    def __init__(self):
        self.images, self._ids = [], {}
        self.palettes, self._pals = [], {}

    def add(self, im):
        key = (im[0], im[1], im[2])
        if key not in self._ids:
            self._ids[key] = len(self.images)
            self.images.append(im)
        return self._ids[key]

    def palette(self, cols):
        key = tuple(cols)
        if key not in self._pals:
            self._pals[key] = len(self.palettes)
            self.palettes.append(list(cols))
        return self._pals[key]


def _stone(cols):
    return [(round((r * 299 + g * 587 + b * 114) / 1000),) * 3 + (0,) for r, g, b, _ in cols]


def _png_parts(name, png, atlas):
    """nathan_rom_animations.png_parts: a hand-made pose split into one part per Nathan palette (nearest native
    colour, within 24), bottom edge on the origin row, centred on the origin column."""
    w, h, px = decode_png(png)
    native = [(pal, n, tuple(v * 255 // 31 for v in c[:3])) for pal, cols in enumerate(atlas.palettes)
              for n, c in enumerate(cols) if n]
    _need(native, "%s: no palette to match" % name)
    nearest, split = {}, {}
    for y in range(h):
        for x in range(w):
            r, g, b, a = px[y * w + x]
            if a < 128:
                continue
            if (r, g, b) not in nearest:
                d, pal, n = min((abs(r - c[0]) + abs(g - c[1]) + abs(b - c[2]), pal, n) for pal, n, c in native)
                _need(d <= 24, "%s: colour %s at %s is not one of Nathan's palette colours" % (name, (r, g, b), (x, y)))
                nearest[r, g, b] = (pal, n)
            pal, n = nearest[r, g, b]
            split.setdefault(pal, {})[x, y] = n
    _need(split, "%s: no opaque pixel" % name)
    x0, y0 = -(w // 2), -h
    parts = []
    for pal, pts in sorted(split.items()):
        bx = min(x for x, y in pts)
        by = min(y for x, y in pts)
        pw = max(x for x, y in pts) - bx + 1
        ph = max(y for x, y in pts) - by + 1
        img = bytearray(pw * ph)
        for (x, y), n in pts.items():
            img[(y - by) * pw + x - bx] = n
        parts.append((x0 + bx, y0 + by, atlas.add((pw, ph, bytes(img))), pal))
    return parts


# The player's Simon (8-bit) files the body is built on (relative to the package's data/ folder), as in the older PC build
# v0.6.0's copy of the official DLC (recorded 2026-11-23). Other copies give other (valid) outputs.
SIMON_FOLDER = "opd/player/simon/"
SIMON_FILES = ("p_simon.opd", "f_simon00.csr", "c_simon.col")
SIMON_SHA256 = {
    "p_simon.opd": "ad9ce6a8ed3994f3eb3065a05a3683ccbf15ba39ed1e385dedac481b0d9e46c1",
    "f_simon00.csr": "59d5924ac4075ac786f613cc3a2a6492678ffb69199f1b81a908a72a38c0609e",
    "c_simon.col": "c78606c9353d31cc009db65f6d487e75571bb95b3cb94f0dd3545bd9164a4241",
}
DIVE_KICK_FILES = ("graves_down_spike.png", "graves_diagonal_spike.png")
DIVE_KICK_SHA256 = {       # (Dana's art as in CVHDmods-main, mods/nathan/art/dive_kick)
    "graves_down_spike.png": "c18730d39dd9b0aab4b826e50f4b739570f17d1b98bc4f9334968a72747e7e6f",
    "graves_diagonal_spike.png": "f4e56147d1abd5eda08aa35a56928e29ac9b4043fe311083a0ede888993f6015",
}


def dive_kick_poses(lib):
    """{DIVE_KICK_FILES name: .png bytes} made from the ROM: Dana's two poses are cut from its own frames (the body of one on
    the legs of another), with the few pixels of the foot that are Dana's (rom_art/nathan_kicks.json)."""
    import io
    import json
    import os
    from PIL import Image
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "rom_art", "nathan_kicks.json"), encoding="utf-8") as f:
        poses = json.load(f)["poses"]
    out = {}
    for name in DIVE_KICK_FILES:
        w, h = poses[name]["size"]
        px = bytearray(4 * w * h)

        def put(x, y, rgb):
            px[4 * (y * w + x):4 * (y * w + x) + 4] = bytes(rgb) + b"\xff"
        for piece in poses[name]["from"]:
            frame = lib.resource("sprites", piece["resource"]).frames[piece["frame"]]
            left, top = frame["bounds"][0] + piece["at"][0], frame["bounds"][1] + piece["at"][1]   # (the pose's corner in the frame)
            for y, x0, x1 in piece["spans"]:
                for x in range(x0, x1):
                    for c in frame["parts"]:   # (the first part that draws here is on top)
                        cx, cy = x + left - c.x, y + top - c.y
                        if not (0 <= cx < c.w and 0 <= cy < c.h):
                            continue
                        cx, cy = c.w - 1 - cx if c.flags & 0x10 else cx, c.h - 1 - cy if c.flags & 0x20 else cy
                        n = c.pixels[cy * c.w + cx]
                        if n:
                            put(x, y, [v * 255 // 31 for v in _palette5(lib.rom, c.palette_offset)[n][:3]])
                            break
                    else:
                        raise CotmNathanError("%s: frame %d of resource %d draws nothing at %d, %d" % (name, piece["frame"], piece["resource"], x, y))
        for x, y, rgb in poses[name]["own"]:
            put(x, y, rgb)
        buf = io.BytesIO()
        Image.frombytes("RGBA", (w, h), bytes(px)).save(buf, "PNG")
        out[name] = buf.getvalue()
    return out


BODY_FOLDER = "data/opd/player/nathan/"
BODY_OPD, BODY_COL, BODY_PAGE = "p_nathan.opd", "c_nath.col", "f_nathan%02d.csr"
EXTRA_ANIMS = ((16, b"whip spin"), (17, b"crouch spin"), (2, b"crouch enter"))
SPIN_SLOTS = (28, 29, 33, 34)                # nathan_spin_hitboxes.CLEAR_SLOTS
TACKLE_SLOT = 26


def _frame_hitboxes(rec):
    nh = struct.unpack_from(">H", rec, 39)[0]
    return [struct.unpack_from(">hhhh", rec, 45 + 8 * k) for k in range(nh)]


def _labelled(rec, label):
    h = bytearray(rec)
    h[0] = len(label)
    h[1:16] = label.ljust(15, b"\0")
    return bytes(h)


def _read_doc(read, rel):
    try:
        return ss.read_opd(read, rel)
    except (OSError, KeyError, ss.SotnSpriteError) as e:
        raise CotmNathanError("%s: %s" % (rel, e)) from None


def _read(read, rel):
    try:
        b = read(rel)
    except (OSError, KeyError, ss.SotnSpriteError) as e:
        raise CotmNathanError("%s: %s" % (rel, e)) from None
    _need(isinstance(b, (bytes, bytearray)), "%s: not read" % rel)
    return bytes(b)


def body_sprite(rom, read, dive_kick, clear_spin_hitboxes=True):
    """Nathan's body (D5): {"p_nathan.opd", "c_nath.col", "f_nathan00.csr", ...: bytes} (files of BODY_FOLDER) and a
    report. rom: the ROM (bytes or an opened GbaRom, checked) or a Library made from it. The
    report: the slot table (Dana's animation_report.json), counts, the tackle timing and the frame map entries the
    module reads (Dana's nathan_tackle_assets.h, also as text). clear_spin_hitboxes: nathan_spin_hitboxes' clear_body
    (Dana's build runs it on this file before the DSS art reads it)."""
    lib = rom if isinstance(rom, Library) else Library(rom)
    _need(isinstance(dive_kick, dict) and all(isinstance(dive_kick.get(n), (bytes, bytearray))
                                              for n in DIVE_KICK_FILES), "the two dive kick poses are needed")
    template = _read_doc(read, SIMON_FOLDER + SIMON_FILES[0])
    names = template.texture_names()
    _need(len(template.anims) == 28 and names, "p_simon.opd is not Simon (8-bit)'s sprite (28 animations)")
    page_header = _read(read, SIMON_FOLDER + names[0])[:ss.CSR_HEADER]
    _need(len(page_header) == ss.CSR_HEADER and page_header[0x24] != 1, "%s: not a 4-bit page" % names[0])
    col_header = _read(read, SIMON_FOLDER + template.palette)[:0x20]
    try:
        top = ss.col_top(col_header, template.palette)
    except ss.SotnSpriteError as e:
        raise CotmNathanError(str(e)) from None
    # Dana's write_col keeps Simon's header and writes the GBA's 5-bit channels as they are: only a 5-bit file
    # (header byte 0x1F = 2) shows them at their brightness.
    _need(top == 31, "%s: a %d-level colour file; Nathan's colours are the GBA's 5-bit ones (0..31), so Simon's "
          "palette file must be the 5-bit kind (byte 0x1F = 2)" % (template.palette, top + 1))
    t_anims = [ss.anim_steps(a) for a in template.anims]
    for steps in t_anims[:28]:
        _need(steps and all(f < len(template.frames) for f, _, _ in steps), "p_simon.opd: an empty or bad animation")
    anim_heads = [a[:39] for a in template.anims] + [_labelled(template.anims[s][:39], l) for s, l in EXTRA_ANIMS]
    cfg = slot_config()
    atlas = _Atlas()
    frames, anims, report = [], [], []          # frames: [head, hitboxes, parts (x, y, image, palette)]
    for slot in range(len(cfg)):
        spec = cfg[slot]
        seq = source_sequence(lib, spec)
        tsteps = t_anims[min(slot, 27)]
        steps, refs = [], []
        for j, st in enumerate(seq):
            tstep = tsteps[min(j, len(tsteps) - 1)]
            trec = template.frames[tstep[0]]
            parts = []
            for x, y, im, c in step_part_images(st, spec.get('crop')):
                cols = _palette5(lib.rom, c.palette_offset)
                pal = atlas.palette(_stone(cols) if spec.get('stone') else cols)
                parts.append((x, y, atlas.add(im), pal))
            _need(parts, "slot %d step %d: no part" % (slot, j))
            if 'png' in spec:
                parts = _png_parts(spec['png'], bytes(dive_kick[spec['png']]), atlas)
            frames.append([trec[:45], _frame_hitboxes(trec), parts])
            steps.append((len(frames) - 1, st['delay'], tstep[2]))
            refs.append({'family': st['family'], 'resource': st['resource'], 'frame': st['argument'],
                         'delay': st['delay'], 'flip_x': st['flip_x'], 'flip_y': st['flip_y']})
        anims.append(steps)
        report.append({'slot': slot, 'move': spec['move'], 'frames': len(seq), 'ticks': sum(s['delay'] for s in seq),
                       'adaptation': spec.get('adaptation'), 'source_steps': refs})
    _need(len(atlas.palettes) <= 256, "more than 256 palettes")
    positions, npages = pack([im[:2] for im in atlas.images])
    pages = [bytearray(16384) for _ in range(npages)]
    for (w, h, px), (pg, gx, gy) in zip(atlas.images, positions):
        for y in range(h):
            pages[pg][(gy + y) * 128 + gx:(gy + y) * 128 + gx + w] = px[y * w:(y + 1) * w]
    cleared = 0
    if clear_spin_hitboxes:
        for slot in SPIN_SLOTS:
            if slot < len(anims):
                for fr, _, _ in anims[slot]:
                    if frames[fr][1]:
                        frames[fr][1] = []
                        cleared += 1
    doc = template
    doc.textures = [ss.texture_entry(BODY_PAGE % i) for i in range(npages)]
    try:
        doc.palette = BODY_COL
    except ss.SotnSpriteError as e:
        raise CotmNathanError(str(e)) from None
    doc.frames = []
    for head, boxes, parts in frames:
        recs = []
        for x, y, img, pal in parts:
            pg, gx, gy = positions[img]
            w, h, _ = atlas.images[img]
            recs.append((x, y, pg, gx, gy, w, h, pal << 8))
        doc.frames.append(ss.frame_record(head, boxes, recs))
    doc.anims = [ss.anim_record(anim_heads[i], anims[i]) for i in range(len(anims))]
    _need(len(doc.frames) < 65536, "too many frames")
    files = {BODY_OPD: doc.to_bytes(),
             BODY_COL: ss.col_bytes(col_header, [[c[2], c[1], c[0], c[3]] for pal in atlas.palettes for c in pal] +
                                    [[0, 0, 0, 0]] * (16 * (256 - len(atlas.palettes))))}
    for i, px in enumerate(pages):
        files[BODY_PAGE % i] = ss.csr_bytes(page_header, 128, 128, px)
    tackle = anims[TACKLE_SLOT]
    windup, seconds = tackle[0][1] / 60, sum(st[1] for st in tackle) / 60
    header = ('#pragma once\n// Generated by modding/tools/nathan_rom_animations.py; do not hand-edit.\n'
              'namespace harmony::nathan {\n'
              f'constexpr unsigned kTackleSlot={TACKLE_SLOT};\nconstexpr float kTackleWindupSeconds={windup:.6f}f, '
              f'kTackleSeconds={seconds:.6f}f;\n}}\n')
    slot_frames = [{'slot': s, 'first_frame': anims[s][0][0], 'frames': len(anims[s]),
                    'ticks': sum(d for _, d, _ in anims[s])} for s in range(len(anims))]
    rep = {'frames': len(frames), 'slots': len(anims), 'pages': npages, 'palettes': len(atlas.palettes),
           'images': len(atlas.images), 'spin_frames_cleared': cleared, 'animation_report': report,
           'frame_map': {'tackle_slot': TACKLE_SLOT, 'tackle_windup_seconds': round(windup, 6),
                         'tackle_seconds': round(seconds, 6), 'body_frames': len(frames), 'slots': slot_frames},
           'headers': {'nathan_tackle_assets.h': header},
           'files': {n: hashlib.sha256(b).hexdigest() for n, b in sorted(files.items())}}
    return files, rep


# ------------------------------------------------------------------------------------------------ Card Swap art

CARD_NAMES = ('Mercury', 'Venus', 'Jupiter', 'Mars', 'Diana', 'Apollo', 'Neptune', 'Saturn', 'Uranus', 'Pluto',
              'Salamander', 'Serpent', 'Mandragora', 'Golem', 'Cockatrice', 'Manticore', 'Griffin', 'Thunderbird',
              'Unicorn', 'Black Dog')
CARD_GFX_TABLE, CARD_PALETTE_TABLE = 0x66CFEC, 0x66D03C
CARD_W, CARD_H, CARD_PALETTE0 = 64, 96, 200
CARD_FRAME_X, CARD_FRAME_Y = (-68, 4), -208
MAX_LZ77 = 1 << 20


def lz77(rom, p):
    """The GBA BIOS LZ77 (type 0x10) data at ROM offset p, as nathan_card_swap_assets.unpack decodes it."""
    _need(0 <= p and p + 4 <= len(rom) and rom[p] == 16, "no LZ77 data at 0x%X" % p)
    size = int.from_bytes(rom[p + 1:p + 4], "little")
    _need(size <= MAX_LZ77, "LZ77 data too large")
    p += 4
    out = bytearray()
    while len(out) < size:
        _need(p < len(rom), "LZ77 data runs past the ROM")
        flags = rom[p]
        p += 1
        for bit in range(8):
            if len(out) >= size:
                break
            if flags & (128 >> bit):
                _need(p + 2 <= len(rom), "LZ77 data runs past the ROM")
                a, b = rom[p], rom[p + 1]
                p += 2
                count, offset = (a >> 4) + 3, ((a & 15) << 8 | b) + 1
                _need(offset <= len(out), "LZ77 reference before the start")
                for _ in range(count):
                    out.append(out[-offset])
            else:
                _need(p < len(rom), "LZ77 data runs past the ROM")
                out.append(rom[p])
                p += 1
    return bytes(out[:size])


def _rom_pointer(rom, at, what):
    """The ROM offset a table word at `at` points to; a pointer outside the ROM (0 too) is refused by name."""
    ptr = _words(rom, at)[0]
    _need(BASE <= ptr < BASE + len(rom), "%s pointer at ROM 0x%X is 0x%08X, not into the ROM" % (what, at, ptr))
    return ptr - BASE


def card_art(rom):
    """The 20 Card Swap illustrations (D6 part): [{"name", "image": (64, 96, pixels), "palette": 16 x (r, g, b, 0)
    5-bit, "palette_row": 200 + i}] in the ROM table's order, and the frames Dana makes of each (two, at x -68 and 4,
    y -208, 64x96, the card's palette row). The page and frame numbers are given when the DSS art is put together.
    rom: as body_sprite's (the ROM, or a Library, whose ROM was checked when it was made)."""
    rom = rom.rom if isinstance(rom, Library) else check_rom(rom)
    out = []
    for i, name in enumerate(CARD_NAMES):
        gfx = _rom_pointer(rom, CARD_GFX_TABLE + i * 4, "card %s: graphics" % name)
        pal = _rom_pointer(rom, CARD_PALETTE_TABLE + i * 4, "card %s: palette" % name)
        raw = lz77(rom, gfx)
        _need(len(raw) == 0xC00, "card %s: %d bytes of tiles" % (name, len(raw)))
        px = bytearray(CARD_W * CARD_H)
        for tile in range(96):
            tx, ty = tile % 8 * 8, tile // 8 * 8
            for y in range(8):
                for x in range(8):
                    px[(ty + y) * CARD_W + tx + x] = (raw[tile * 32 + y * 4 + x // 2] >> (4 * (x % 2))) & 15
        out.append({"name": name, "image": (CARD_W, CARD_H, bytes(px)), "palette": _palette5(rom, pal),
                    "palette_row": CARD_PALETTE0 + i, "gfx_offset": gfx, "palette_offset": pal,
                    "frames": [{"x": x, "y": CARD_FRAME_Y, "w": CARD_W, "h": CARD_H} for x in CARD_FRAME_X]})
    return out
