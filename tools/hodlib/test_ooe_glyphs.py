"""The Glyphs mod's art converter (hodlib/ooe_glyphs.py, resource kinds ooe-refectio-art and ooe-arma-custos-art),
byte for byte against Dana's own algorithm.

Dana's tools are never run (CVHDmods rule: read, never execute). Instead this file holds DANA, a line-for-line
transcription of what Dana's tools do, from work/cvhdmods_dl/x/CVHDmods-main:
  core/tools/ndsfs.py             NDS (the ROM's file table; arm9 offsets)
  core/tools/hodsprite.py         read_col/write_col, read_csr/write_csr, Part/Frame/Texture/Sprite, read_opd/write_opd
  mods/glyphs/tools/refectio_fx.py  raster/ring/wisp/flicker/add_smoke_bands/generated_art, read_ooe_art, write_art
  mods/glyphs/tools/arma_custos.py  crop/tilt/ooe_art/pack/write_art
The only changes: functions take bytes or a folder instead of hodpaths, and asserts/SystemExit stay as they are. It
follows the effect table's palette pointers in the ROM itself (as Dana does), where our converter takes the 68 bytes
at the offsets the mod pins, so the two read the ROM independently. Dana's installer data has no hash of these files
(the Shield Rod installer's resources_refectio.json carries only config), so this is the reference.

  .venv/Scripts/python.exe -I tools/hodlib/test_ooe_glyphs.py
Synthetic checks always; with the game's rbc08 files (recomps/gamefiles) the generated Refectio art; with the
player's Order of Ecclesia (USA) zip in the checkout's root, both glyphs from the ROM. Nothing is written but a temp
folder; the ROM is only read.
"""
import copy
import hashlib
import math
import os
import shutil
import struct
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
REPO = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
sys.path.insert(0, HERE)
from hodlib import dumps, ooe_glyphs as og, resrecipes, sotn_sprites as ss  # noqa: E402
from hodlib import gamefiles  # noqa: E402
from test_sotn_sprites import frame_head, make_opd  # noqa: E402

GAME_DATA = gamefiles.DATA
OOE_ZIP = os.path.join(REPO, "Castlevania - Order of Ecclesia (USA) (En,Fr).zip")
FAILS = []


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def raises(fn, what, part="", exc=Exception):
    try:
        fn()
    except exc as e:
        check(part in str(e), "%s (%s)" % (what, e))
        return
    except Exception as e:  # noqa: BLE001
        check(False, "%s: raised %s: %s" % (what, type(e).__name__, e))
        return
    check(False, what + " (no error)")


def sha(b):
    return hashlib.sha256(b).hexdigest()


# =========================================================================== DANA (transcription, see the docstring)
class DANA:
    # ------------------------------------------------------------ ndsfs.py
    class NDS:
        def __init__(self, data):
            self.data = data
            d = self.data
            self.fnt_off, self.fnt_size, self.fat_off, self.fat_size = struct.unpack_from('<IIII', d, 0x40)
            self.arm9_off, _, self.arm9_ram, self.arm9_size = struct.unpack_from('<IIII', d, 0x20)
            self.files = {}
            self._walk(0xF000, '')

        def fat(self, fid):
            return struct.unpack_from('<II', self.data, self.fat_off + fid * 8)

        def _walk(self, dir_id, prefix):
            d = self.data
            base = self.fnt_off + (dir_id & 0xFFF) * 8
            sub_off, first_id, _ = struct.unpack_from('<IHH', d, base)
            p = self.fnt_off + sub_off
            fid = first_id
            while True:
                t = d[p]; p += 1
                if t == 0:
                    break
                n = t & 0x7F
                name = d[p:p + n].decode('latin1'); p += n
                if t & 0x80:
                    sub = struct.unpack_from('<H', d, p)[0]; p += 2
                    self._walk(sub, prefix + name + '/')
                else:
                    self.files[prefix + name] = fid
                    fid += 1

        def read(self, path):
            s, e = self.fat(self.files[path])
            return self.data[s:e]

    # ------------------------------------------------------------ hodsprite.py
    @staticmethod
    def col_depth(header):
        return {2: 31, 1: 63, 0: 255}[header[0x1F]]

    @staticmethod
    def read_col(path):
        d = Path(path).read_bytes()
        cols = [(d[0x22+i*4], d[0x21+i*4], d[0x20+i*4], d[0x23+i*4]) for i in range(4096)]
        return d[:0x20], [cols[p * 16:(p + 1) * 16] for p in range(256)]

    @staticmethod
    def write_col(path, header, palettes):
        top = DANA.col_depth(header)
        out = bytearray(header)
        for pal in palettes:
            for c in pal:
                r, g, b = c[:3]
                pad = c[3] if len(c) > 3 else 0
                assert max(r, g, b) <= top
                out += bytes((b, g, r, pad))
        Path(path).write_bytes(bytes(out))

    @staticmethod
    def csr_bits(header):
        return 8 if header[0x24] == 1 else 4

    @staticmethod
    def read_csr(path):
        d = Path(path).read_bytes()
        hdr = d[:0x230]
        w, h = struct.unpack_from('>HH', d, 0x20)
        n = w * h * DANA.csr_bits(hdr) // 8
        data = d[0x230:0x230 + n]
        if DANA.csr_bits(hdr) == 8:
            px = list(data)
        else:
            px = []
            for b in data:
                px += (b >> 4, b & 15)
        return hdr, w, h, px, d[0x230 + n:]

    @staticmethod
    def write_csr(path, header, w, h, px, extra=b''):
        bits = DANA.csr_bits(header)
        assert len(px) == w * h and (w * h) % 2 == 0
        assert max(px, default=0) < (1 << bits)
        hdr = bytearray(header)
        struct.pack_into('>HH', hdr, 0x20, w, h)
        if bits == 8:
            data = bytes(px)
        else:
            data = bytes((px[i] << 4) | px[i + 1] for i in range(0, len(px), 2))
        Path(path).write_bytes(bytes(hdr) + data + extra)

    @dataclass
    class Part:
        x: int; y: int; page: int; gx: int; gy: int; w: int; h: int; flags: int  # noqa: E702
        tail: bytes = bytes(6)

    @dataclass
    class Frame:
        head: bytes
        hitboxes: list = field(default_factory=list)
        parts: list = field(default_factory=list)

    @dataclass
    class Anim:
        head: bytes
        steps: list = field(default_factory=list)

    @dataclass
    class Texture:
        name: str
        w: int = 128
        h: int = 128
        flag: int = 1
        raw: bytes = b''

        def encode(self):
            if self.raw and self._decode(self.raw) == (self.name, self.w, self.h, self.flag):
                return self.raw
            name = self.name.encode('ascii')
            assert len(name) <= 32
            return bytes([len(name)]) + name.ljust(32, b'\0') + struct.pack('>HHB', self.w, self.h, self.flag)

        @staticmethod
        def _decode(raw):
            n = raw[0]
            w, h, flag = struct.unpack_from('>HHB', raw, 33)
            return raw[1:1 + n].decode('ascii'), w, h, flag

    @dataclass
    class Sprite:
        head: bytes
        size_field_extra: int
        info: bytes
        palette_block: bytes
        texture_head: bytes
        textures: list
        frames_head: bytes
        frames: list
        anims_head: bytes
        anims: list

        @property
        def palette(self):
            n = self.palette_block[5]
            return self.palette_block[6:6 + n].decode('ascii')

        @palette.setter
        def palette(self, name):
            raw = name.encode('ascii')
            old = self.palette_block[5]
            assert len(raw) <= max(old, 11)
            b = bytearray(self.palette_block)
            b[5] = len(raw)
            b[6:6 + max(old, len(raw))] = raw.ljust(max(old, len(raw)), b'\0')
            self.palette_block = bytes(b)

    @staticmethod
    def read_opd(path):
        d = Path(path).read_bytes()
        assert d[:2] in (b'\x03t', b'\x00\x04')
        size = struct.unpack_from('>I', d, 0x20)[0]
        secs = [struct.unpack_from('>II', d, 0x24 + i * 8) for i in range(5)]
        for i in range(4):
            assert secs[i][0] + secs[i][1] == secs[i + 1][0]
        end = secs[4][0] + secs[4][1]
        assert end == len(d)

        def body(i):
            return d[secs[i][0]:secs[i][0] + secs[i][1]]
        tex = body(2)
        ntex = struct.unpack_from('>H', tex, 0)[0]
        textures = []
        for i in range(ntex):
            raw = tex[16 + i * 38:16 + (i + 1) * 38]
            name, w, h, flag = DANA.Texture._decode(raw)
            textures.append(DANA.Texture(name, w, h, flag, raw))
        assert len(tex) == 16 + ntex * 38
        fr = body(3)
        frames, p = [], 16
        for _ in range(struct.unpack_from('>H', fr, 0)[0]):
            head = fr[p:p + 45]
            nh, np_ = struct.unpack_from('>HH', head, 39)
            p += 45
            f = DANA.Frame(head)
            for _ in range(nh):
                f.hitboxes.append(struct.unpack_from('>hhhh', fr, p)); p += 8
            for _ in range(np_):
                vals = struct.unpack_from('>hhHHHHHH', fr, p)
                f.parts.append(DANA.Part(*vals, tail=fr[p + 16:p + 22])); p += 22
            frames.append(f)
        assert p == len(fr)
        an = body(4)
        anims, p = [], 16
        for _ in range(struct.unpack_from('>H', an, 0)[0]):
            head = an[p:p + 39]
            n = struct.unpack_from('>H', head, 33)[0]
            p += 39
            a = DANA.Anim(head)
            for _ in range(n):
                fi, delay = struct.unpack_from('>HH', an, p)
                a.steps.append([fi, delay, an[p + 4:p + 21]]); p += 21
            anims.append(a)
        assert p == len(an)
        return DANA.Sprite(d[:secs[0][0]], len(d) - size, body(0), body(1), tex[:16], textures,
                           fr[:16], frames, an[:16], anims)

    @staticmethod
    def write_opd(path, sp):
        pages = len(sp.textures)
        tex = bytearray(sp.texture_head)
        struct.pack_into('>H', tex, 0, pages)
        for t in sp.textures:
            tex += t.encode()
        fr = bytearray(sp.frames_head)
        struct.pack_into('>H', fr, 0, len(sp.frames))
        for f in sp.frames:
            h = bytearray(f.head)
            struct.pack_into('>HH', h, 39, len(f.hitboxes), len(f.parts))
            fr += h
            for hb in f.hitboxes:
                fr += struct.pack('>hhhh', *hb)
            for pt in f.parts:
                fr += struct.pack('>hhHHHHHH', pt.x, pt.y, pt.page, pt.gx, pt.gy, pt.w, pt.h, pt.flags)
                fr += pt.tail
        an = bytearray(sp.anims_head)
        struct.pack_into('>H', an, 0, len(sp.anims))
        for a in sp.anims:
            h = bytearray(a.head)
            struct.pack_into('>H', h, 33, len(a.steps))
            an += h
            for fi, delay, tail in a.steps:
                an += struct.pack('>HH', fi, delay) + tail
        sections = [sp.info, sp.palette_block, bytes(tex), bytes(fr), bytes(an)]
        out = bytearray(sp.head)
        table = []
        for s in sections:
            table.append((len(out), len(s)))
            out += s
        struct.pack_into('>I', out, 0x20, len(out) - sp.size_field_extra)
        for i, (o, n) in enumerate(table):
            struct.pack_into('>II', out, 0x24 + i * 8, o, n)
        if path:
            Path(path).write_bytes(bytes(out))
        return bytes(out)

    # ------------------------------------------------------------ refectio_fx.py
    RING_FRAMES, WISP_FRAMES = 6, 8
    RING_A0, RING_B0, WISP0 = 0, 6, 12
    FLECK_FRAMES, SMOKE_BANDS = 6, 10
    FLECK0 = 12 + 8
    SMOKE_BAND0 = 20 + 6
    FRAMES = 26 + 8 * 10
    PAGE = 128
    OOE_SPRITE = 'so/p_rbc05.dat'
    OOE_TEXTURE = 'sc2/f_rbc05.dat'
    OOE_EFFECT_ENTRY = 0xF7EBC
    OOE_PALETTE = 1
    OOE_FILES = {OOE_SPRITE: '8505362fc1eeb964ee4aaa1031cffa5ccb05618d',
                 OOE_TEXTURE: 'bc0e976e03e782e6e8559f33b8b8939eed1d660f'}
    OOE_PALETTE_HASH = 'a00b11ffc09d7132d3676a05a76985a6b9971909'

    @staticmethod
    def raster(width, height, shade):
        pixels = []
        for y in range(-height // 2, height // 2):
            for x in range(-width // 2, width // 2):
                light = sum(shade(x + u, y + v) for u in (0.25, 0.75) for v in (0.25, 0.75)) / 4
                pixels.append(min(15, round(light * 15)))
        return width, height, pixels, -width // 2, -height // 2

    @staticmethod
    def ring(step, direction):
        radius = (14, 21, 27, 33, 37, 40)[step]
        strength = (0.77, 0.96, 1, 0.86, 0.56, 0.32)[step]
        tilt = math.radians(direction * 43)
        c, s = math.cos(tilt), math.sin(tilt)

        def shade(x, y):
            u, v = (c * x + s * y) / radius, (-s * x + c * y) / (radius * 0.44)
            angle = math.atan2(v, u)
            distance = abs(math.hypot(u, v) - 1) * radius * 0.64
            sweep = (0.5 + 0.5 * math.cos(angle - direction * (step * 0.9 + 1))) ** 3
            core = math.exp(-2.5 * distance ** 2)
            glow = math.exp(-0.55 * distance ** 2)
            return strength * (0.69 * core + 0.31 * glow) * (0.48 + 0.52 * sweep)
        return DANA.raster(72, 68, shade)

    @staticmethod
    def wisp(step):
        progress = step / (DANA.WISP_FRAMES - 1)
        width = 1.30 + 1.80 * progress
        height = 10 + 8 * progress
        strength = (0.45, 0.78, 0.9, 0.82, 0.65, 0.44, 0.25, 0.11)[step]

        def shade(x, y):
            t = (y + height * 0.72) / height
            envelope = math.exp(-9 * (t - 0.42) ** 2)
            curl = math.sin(t * 6.1 + step * 0.38) * (1.8 + progress)
            core = math.exp(-0.5 * ((x - curl) / width) ** 2)
            eddy = 2.4 * math.cos(8 * t - step * 0.4)
            filament = math.exp(-1.3 * ((x - curl + eddy) / width) ** 2)
            breaks = 0.80 + 0.20 * math.sin(t * 13 - step * 0.7)
            return strength * envelope * (0.73 * core + 0.27 * filament) * breaks
        return DANA.raster(20, 28, shade)

    @staticmethod
    def flicker(step):
        phase = step * 1.7

        def shade(x, y):
            curl = math.sin(y * 0.9 + phase)
            return 0.8 * math.exp(-0.66 * (x - curl) ** 2 - 0.30 * y ** 2)
        return DANA.raster(8, 8, shade)

    @staticmethod
    def add_smoke_bands(frames):
        for frame in frames[DANA.WISP0:DANA.FLECK0]:
            (x, y, page, u, v, w, h, flags), = frame
            for band in range(DANA.SMOKE_BANDS):
                top = band * h // DANA.SMOKE_BANDS
                height = (band + 1) * h // DANA.SMOKE_BANDS - top
                frames.append([(x, y + top, page, u, v + top, w, height, flags)] if height else [])
        return frames

    @staticmethod
    def generated_art():
        PAGE, WISP0, FLECK0 = DANA.PAGE, DANA.WISP0, DANA.FLECK0
        images = [DANA.ring(step, direction) for direction in (1, -1) for step in range(DANA.RING_FRAMES)]
        images.extend(DANA.wisp(step) for step in range(DANA.WISP_FRAMES))
        images.extend(DANA.flicker(step) for step in range(DANA.FLECK_FRAMES))
        frames, pages = [], []
        x, y, row = 0, 0, 0
        for width, height, pixels, origin_x, origin_y in images:
            occupied = [(i % width, i // width) for i, value in enumerate(pixels) if value]
            left = min(u for u, _ in occupied)
            top = min(v for _, v in occupied)
            right = max(u for u, _ in occupied) + 1
            bottom = max(v for _, v in occupied) + 1
            part_width, part_height = right - left, bottom - top
            if x + part_width > PAGE:
                x, y, row = 0, y + row, 0
            if not pages or y + part_height > PAGE:
                pages.append([0] * (PAGE * PAGE))
                x, y, row = 0, 0, 0
            page = pages[-1]
            for v in range(part_height):
                start = (y + v) * PAGE + x
                source = (top + v) * width + left
                page[start:start + part_width] = pixels[source:source + part_width]
            if WISP0 <= len(frames) < FLECK0:
                origin_y -= 13
            frames.append([(origin_x + left, origin_y + top, len(pages) - 1, x, y, part_width, part_height, 0)])
            x += part_width
            row = max(row, part_height)
        palette = [(round(27 * (i / 15) ** 1.45), round(31 * (i / 15) ** 0.82), round(30 * (i / 15) ** 0.90))
                   for i in range(16)]
        return DANA.add_smoke_bands(frames), pages, palette

    @staticmethod
    def read_ooe_art(rom_bytes):
        PAGE, RING_FRAMES, WISP_FRAMES, FLECK_FRAMES = DANA.PAGE, DANA.RING_FRAMES, DANA.WISP_FRAMES, DANA.FLECK_FRAMES
        OOE_SPRITE, OOE_TEXTURE, OOE_PALETTE = DANA.OOE_SPRITE, DANA.OOE_TEXTURE, DANA.OOE_PALETTE
        rom = DANA.NDS(rom_bytes)
        sprite = rom.read(OOE_SPRITE)
        texture = rom.read(OOE_TEXTURE)
        for name, data in ((OOE_SPRITE, sprite), (OOE_TEXTURE, texture)):
            if hashlib.sha1(data).hexdigest() != DANA.OOE_FILES[name]:
                raise ValueError('unexpected %s data' % name)
        palette_ptr, = struct.unpack_from('<I', rom.data, DANA.OOE_EFFECT_ENTRY)
        palette_at = palette_ptr - rom.arm9_ram + rom.arm9_off
        if not rom.arm9_off <= palette_at <= rom.arm9_off + rom.arm9_size - 68:
            raise ValueError('invalid Refectio palette pointer')
        flags, count = struct.unpack_from('<HH', rom.data, palette_at)
        palette_at += 4 + 32 * OOE_PALETTE
        colors = rom.data[palette_at:palette_at + 32]
        if flags != 0x100 or count <= OOE_PALETTE or hashlib.sha1(colors).hexdigest() != DANA.OOE_PALETTE_HASH:
            raise ValueError('unexpected Refectio palette data')
        parts_at, _, frames_at, steps_at, anims_at = struct.unpack_from('<5I', sprite, 4)
        frame_ids = []
        for anim, (count, hold) in enumerate(((RING_FRAMES, 2), (WISP_FRAMES, 3))):
            step_count, _, start = struct.unpack_from('<HHI', sprite, anims_at + anim * 8)
            assert step_count == count
            steps = [struct.unpack_from('<HH', sprite, steps_at + start + i * 8) for i in range(count)]
            assert all(ticks == hold for _, ticks in steps)
            frame_ids.append([frame for frame, _ in steps])
        page = [index for byte in texture for index in (byte & 15, byte >> 4)]
        flipped_page = [page[row + x] for row in range(0, len(page), PAGE) for x in range(PAGE - 1, -1, -1)]
        palette = [(c & 31, (c >> 5) & 31, (c >> 10) & 31) for c in struct.unpack('<16H', colors)]

        def frame_parts(frame, ring):
            at = frames_at + frame * 12
            count = sprite[at + 3]
            offset, = struct.unpack_from('<I', sprite, at + 8)
            pieces = []
            for i in range(count):
                x, y, u, v, w, h, page_index, flip, _, _ = struct.unpack_from(
                    '<hhHHHHBBBB', sprite, parts_at + offset + i * 16)
                assert page_index == 0 and flip in (0, 2)
                if ring:
                    y += 30
                if flip:
                    u = PAGE - u - w
                pieces.append((x, y, int(bool(flip)), u, v, w, h, 0))
            return pieces
        rings = [frame_parts(frame, ring=True) for frame in frame_ids[0]]
        ring_a = [[part for part in frame if part[2] == 0] for frame in rings]
        ring_b = [[part for part in frame if part[2] == 1] for frame in rings[1:]] + [[]]
        smoke = [frame_parts(frame, ring=False) for frame in frame_ids[1]]
        first_fleck = max(frame_ids[1]) + 1
        flecks = [frame_parts(i, ring=False) for i in range(first_fleck, first_fleck + FLECK_FRAMES)]
        return DANA.add_smoke_bands(ring_a + ring_b + smoke + flecks), [page, flipped_page], palette

    @staticmethod
    def refectio_write_art(out_dir, art, template_dir):
        NAME, FOLDER, PAGE = 'rfx00', 'data/opd/skill/rfx', DANA.PAGE
        template_dir = Path(template_dir)
        frames, pages, palette = art
        folder = Path(out_dir)/FOLDER; folder.mkdir(parents=True, exist_ok=True)
        template = DANA.read_opd(template_dir/'p_rbc08.opd')
        csr_header = DANA.read_csr(template_dir/'f_rbc08.csr')[0]
        col_header, _ = DANA.read_col(template_dir/'c_rbc08.col')
        assert col_header[0x1F] == 2
        head = template.frames[0].head
        assert struct.unpack_from('>hh', head, 33) == (0, 0)
        tail = template.frames[0].parts[0].tail
        sp = copy.deepcopy(template)
        sp.palette = f'c_{NAME}.col'
        sp.textures = [DANA.Texture(f'f_{NAME}' + (f'_{k}' if k else '') + '.csr') for k in range(len(pages))]
        sp.frames = [DANA.Frame(head=head, hitboxes=[], parts=[DANA.Part(x, y, pg, gx, gy, w, h, flip, tail)
                                                               for x, y, pg, gx, gy, w, h, flip in parts])
                     for parts in frames]
        sp.anims = []
        for k, px in enumerate(pages):
            DANA.write_csr(folder/sp.textures[k].name, csr_header, PAGE, PAGE, px)
        palettes = [[(0, 0, 0, 0)] * 16 for _ in range(256)]
        palettes[0] = [(r, g, b, 0) for r, g, b in palette]
        DANA.write_col(folder/f'c_{NAME}.col', col_header, palettes)
        DANA.write_opd(folder/f'p_{NAME}.opd', sp)
        back = DANA.read_opd(folder/f'p_{NAME}.opd')
        assert len(back.frames) == DANA.FRAMES and [len(f.parts) for f in back.frames] == [len(f) for f in frames]
        return folder

    # ------------------------------------------------------------ arma_custos.py
    A_RING_FRAMES, A_HEAD_FRAMES = 6, 3
    A_FRAMES = 12 + 3
    RING_TILT, RING_SQUASH = 75.0, 0.5
    A_SPRITE, A_TEXTURE, A_ENTRY = 'so/p_rbc09.dat', 'sc2/f_rbc09.dat', 0xF7EFC
    A_SHA1 = {A_SPRITE: '8db139151e2c9d56c2cad020352bcd7a254c1088',
              A_TEXTURE: 'd1668d677f16baafde5c0f2a46ec52e1f0e1bb8c',
              'palettes': '8bf645a06d415423a57b83aa2a25746d16cad3f5'}

    @staticmethod
    def crop(canvas, size, origin):
        xs = [i % size for i, v in enumerate(canvas) if v]; ys = [i // size for i, v in enumerate(canvas) if v]
        if not xs: return (0, 0, [], 0, 0)  # noqa: E701
        x0, x1, y0, y1 = min(xs), max(xs) + 1, min(ys), max(ys) + 1
        return (x1 - x0, y1 - y0, [canvas[y * size + x] for y in range(y0, y1) for x in range(x0, x1)], x0 - origin, y0 - origin)

    @staticmethod
    def tilt(image, degrees, squash):
        w, h, px, ox, oy = image
        if not w: return image  # noqa: E701
        r = int(math.ceil(max(math.hypot(x, y) for x in (ox, ox + w) for y in (oy, oy + h)))) + 2
        size = 2 * r; out = [0] * (size * size)
        c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
        for v in range(size):
            for u in range(size):
                x, y = u - r + 0.5, v - r + 0.5
                sx, sy = c * x + s * y, (-s * x + c * y) / squash
                ix, iy = math.floor(sx) - ox, math.floor(sy) - oy
                if 0 <= ix < w and 0 <= iy < h: out[v * size + u] = px[iy * w + ix]  # noqa: E701
        return DANA.crop(out, size, r)

    @staticmethod
    def ooe_art(rom_bytes):
        PAGE, RING_FRAMES, HEAD_FRAMES = DANA.PAGE, DANA.A_RING_FRAMES, DANA.A_HEAD_FRAMES
        OOE_SPRITE, OOE_TEXTURE, OOE_ENTRY = DANA.A_SPRITE, DANA.A_TEXTURE, DANA.A_ENTRY
        bad = 'not Castlevania - Order of Ecclesia (USA)'
        rom = DANA.NDS(rom_bytes); so, page = rom.read(OOE_SPRITE), rom.read(OOE_TEXTURE)
        pal_ptr, gid, sid, _ = struct.unpack_from('<IHHI', rom.data, OOE_ENTRY)
        blob = pal_ptr - rom.arm9_ram + rom.arm9_off
        flag, count = struct.unpack_from('<HH', rom.data, blob)
        palbytes = rom.data[blob + 4:blob + 4 + 64]
        if sid != rom.files[OOE_SPRITE] - 0x58 or gid != rom.files[OOE_TEXTURE] - 0x58 or flag != 0x100 or count < 2:
            raise SystemExit(bad + ' (effect table differs)')
        got = {OOE_SPRITE: hashlib.sha1(so).hexdigest(), OOE_TEXTURE: hashlib.sha1(page).hexdigest(),
               'palettes': hashlib.sha1(palbytes).hexdigest()}
        if any(v and got[k] != v for k, v in DANA.A_SHA1.items()):
            raise SystemExit(bad + ' (data differs from the USA release)')
        parts_at, _, frames_at = struct.unpack_from('<III', so, 4)
        pixels = [n for b in page for n in (b & 15, b >> 4)]
        palettes = [[((c & 31), (c >> 5) & 31, (c >> 10) & 31) for c in struct.unpack_from('<16H', palbytes, 32 * k)] for k in range(2)]
        for p in palettes: p[0] = (0, 0, 0)  # noqa: E701

        def compose(i, dy=0):
            f = frames_at + 12 * i; n = so[f + 3]; po = struct.unpack_from('<I', so, f + 8)[0]
            size = 192; o = size // 2; canvas = [0] * (size * size)
            for k in reversed(range(n)):
                q = parts_at + po + 16 * k
                x, y, gx, gy, w, h = struct.unpack_from('<hhHHHH', so, q); fl = so[q + 15]
                for yy in range(h):
                    for xx in range(w):
                        v = pixels[(gy + (h - 1 - yy if fl & 1 else yy)) * PAGE + gx + (w - 1 - xx if fl & 2 else xx)]
                        X, Y = o + x + xx, o + y + yy + dy
                        if v and 0 <= X < size and 0 <= Y < size: canvas[Y * size + X] = v  # noqa: E701
            return DANA.crop(canvas, size, o)
        full = [compose(i) for i in (2, 3)]
        cy = round(sum(img[4] + img[1] / 2 for img in full) / 2)
        rings = [compose(i, -cy) for i in range(RING_FRAMES)]
        heads = [compose(RING_FRAMES + k) for k in range(HEAD_FRAMES)]
        images = [(DANA.tilt(i, DANA.RING_TILT, DANA.RING_SQUASH), 0) for i in rings] + \
                 [(DANA.tilt(i, -DANA.RING_TILT, DANA.RING_SQUASH), 0) for i in rings] + [(i, 1) for i in heads]
        return images, palettes, got

    @staticmethod
    def pack(images):
        PAGE = DANA.PAGE
        pages, frames = [], []; cx = cy = row = 0; page = None
        for (w, h, px, ox, oy), pal in images:
            if not w: frames.append([]); continue  # noqa: E701,E702
            assert w <= PAGE and h <= PAGE
            if page is None or cx + w > PAGE: cx, cy, row = 0, cy + row, 0  # noqa: E701
            if page is None or cy + h > PAGE:
                page = [0] * (PAGE * PAGE); pages.append(page); cx = cy = row = 0
            for y in range(h): page[(cy + y) * PAGE + cx:(cy + y) * PAGE + cx + w] = px[y * w:(y + 1) * w]  # noqa: E701
            frames.append([(ox, oy, len(pages) - 1, cx, cy, w, h, pal << 8)])
            cx += w; row = max(row, h)
        return frames, pages

    @staticmethod
    def arma_write_art(images, palettes, out_dir, tpl):
        NAME, FOLDER, PAGE = 'acx00', 'data/opd/skill/acx', DANA.PAGE
        tpl = Path(tpl)
        frames, pages = DANA.pack(images)
        folder = Path(out_dir)/FOLDER; folder.mkdir(parents=True, exist_ok=True)
        template = DANA.read_opd(tpl/'p_rbc08.opd'); csr_header = DANA.read_csr(tpl/'f_rbc08.csr')[0]
        col_header, _ = DANA.read_col(tpl/'c_rbc08.col')
        head = template.frames[0].head; tail = template.frames[0].parts[0].tail
        assert struct.unpack_from('>hh', head, 33) == (0, 0)
        sp = copy.deepcopy(template)
        sp.palette = f'c_{NAME}.col'
        sp.textures = [DANA.Texture(f'f_{NAME}' + (f'_{k}' if k else '') + '.csr') for k in range(len(pages))]
        sp.frames = [DANA.Frame(head=head, hitboxes=[], parts=[DANA.Part(*p, tail) for p in parts]) for parts in frames]
        sp.anims = []
        for k, px in enumerate(pages): DANA.write_csr(folder/sp.textures[k].name, csr_header, PAGE, PAGE, px)  # noqa: E701
        cols = [[(0, 0, 0, 0)] * 16 for _ in range(256)]
        for k, p in enumerate(palettes): cols[k] = [(r, g, b, 0) for r, g, b in p]  # noqa: E701
        DANA.write_col(folder/f'c_{NAME}.col', col_header, cols)
        DANA.write_opd(folder/f'p_{NAME}.opd', sp)
        back = DANA.read_opd(folder/f'p_{NAME}.opd')
        assert len(back.frames) == DANA.A_FRAMES and [len(f.parts) for f in back.frames] == [len(f) for f in frames]
        return folder


def folder_files(folder):
    return {p.name: p.read_bytes() for p in Path(folder).iterdir()}


# =========================================================================== checks
def template_files():
    """A synthetic p_rbc08 container (pivot at the origin, one part), page and 5-bit palette."""
    head = frame_head("rbc08_00", 0, 0)
    part = struct.pack(">hhHHHHHH", -4, -4, 0, 0, 0, 8, 8, 0) + bytes.fromhex("0102030405ff")
    opd = make_opd(["f_rbc08.csr"], [ss.frame_record(head, [(1, 2, 3, 4)], [tuple(struct.unpack(">hhHHHHHH", part[:16]))
                                                                        + (part[16:],)])], [], "c_rbc08.col")
    csr = bytearray(0x230)
    csr[0:4] = b"CSR\0"
    struct.pack_into(">HH", csr, 0x20, 128, 128)
    csr = bytes(csr) + bytes(128 * 64)
    col = bytearray(0x20)
    col[0x1F] = 2
    col = bytes(col) + bytes(4096 * 4)
    return {"p_rbc08.opd": opd, "f_rbc08.csr": csr, "c_rbc08.col": col}


def reader_over(files):
    def read(rel):
        name = rel.rsplit("/", 1)[-1]
        if not rel.startswith(og.TEMPLATE) or name not in files:
            raise KeyError(rel)
        return files[name]
    return read


def synthetic(tmp):
    tpl = template_files()
    tdir = os.path.join(tmp, "tpl")
    os.makedirs(tdir)
    for n, b in tpl.items():
        open(os.path.join(tdir, n), "wb").write(b)
    read = reader_over(tpl)
    ours = og.refectio_files(None, read)
    dana = folder_files(DANA.refectio_write_art(os.path.join(tmp, "dana_gen"), DANA.generated_art(), tdir))
    check(sorted(ours) == sorted(dana) and all(ours[n] == dana[n] for n in dana),
          "generated Refectio art on a synthetic container: byte for byte as Dana's (%s)" % ", ".join(sorted(dana)))
    doc = ss.OpdDoc(ours["p_rfx00.opd"])
    check(len(doc.frames) == og.REFECTIO_FRAMES == 106 and doc.palette == "c_rfx00.col" and not doc.anims and
          doc.texture_names() == ["f_rfx00.csr"] + ["f_rfx00_%d.csr" % k for k in range(1, len(doc.textures))],
          "Refectio: 106 frames, its own palette and pages, no animations (%d pages)" % len(doc.textures))
    check(og.arma_custos_files(None, read) == {}, "Arma Custos without the ROM: no art at all")
    # the layout the recipe names must be the one made
    raises(lambda: og.refectio_files(None, read, dict(og.REFECTIO_LAYOUT, smoke_bands=9)),
           "a Refectio recipe naming another layout is refused", "frame layout", og.GlyphArtError)
    raises(lambda: og.check_layout("arma-custos", og.ARMA_LAYOUT, [[]] * 14, []),
           "art with fewer frames than the layout is refused", "15", og.GlyphArtError)
    # the container's checks (as Dana's asserts)
    bad = dict(tpl, **{"c_rbc08.col": tpl["c_rbc08.col"][:0x1F] + b"\x01" + tpl["c_rbc08.col"][0x20:]})
    raises(lambda: og.refectio_files(None, reader_over(bad)), "a 6-bit palette template is refused for Refectio", "5-bit",
           og.GlyphArtError)
    moved = make_opd(["f_rbc08.csr"], [ss.frame_record(frame_head("x", 3, 0), [], [(0, 0, 0, 0, 0, 8, 8, 0)])], [])
    raises(lambda: og.refectio_files(None, reader_over(dict(tpl, **{"p_rbc08.opd": moved}))),
           "a template whose pivot is not at the origin is refused", "pivot", og.GlyphArtError)
    # ROM inputs that are not the USA ROM's
    raises(lambda: og.refectio_ooe(b"x" * 1200, b"\0" * 8192, bytes(68)), "another sprite file is refused", "USA",
           og.GlyphArtError)
    raises(lambda: og.arma_ooe(b"x", b"y", bytes(68)), "another Arma Custos sprite is refused", "USA", og.GlyphArtError)

    # resrecipes: params, outputs, the kinds' sources
    lay = dict(og.REFECTIO_LAYOUT)
    check(resrecipes.parse("ooe-refectio-art", lay) == lay and resrecipes.CAPABILITY["ooe-refectio-art"] == "ooe-convert"
          and resrecipes.source_kind("ooe-arma-custos-art") == "nds-rom" and resrecipes.fallback("ooe-refectio-art"),
          "ooe- kinds: the layout as params, capability ooe-convert, an NDS ROM source they can run without")
    for bad_p, what in (({}, "no layout"), (dict(lay, extra=1), "an unknown key"), (dict(lay, ring_frames=0), "0 frames"),
                        (dict(lay, fleck0=1.5), "a fraction")):
        raises(lambda: resrecipes.parse("ooe-refectio-art", bad_p), "params with %s are refused" % what, "frame layout",
               resrecipes.RecipeError)
    check(resrecipes.output("ooe-refectio-art", lay, "f_rfx00_1.csr") == ("file", "data/opd/skill/rfx/f_rfx00_1.csr", True)
          and resrecipes.output("ooe-arma-custos-art", og.ARMA_LAYOUT, "c_acx00.col")[1] == "data/opd/skill/acx/c_acx00.col",
          "outputs: new files in rfx/ and acx/")
    for kind, name in (("ooe-refectio-art", "p_acx00.opd"), ("ooe-arma-custos-art", "f_acx00_0.csr"),
                       ("ooe-refectio-art", "../p_rfx00.opd")):
        raises(lambda: resrecipes.output(kind, og.LAYOUTS[resrecipes.OOE_KINDS[kind][0]], name),
               "%s never makes %s" % (kind, name), "does not make", resrecipes.RecipeError)
    out = resrecipes.run("ooe-refectio-art", lay, None, read)
    check(out == ours, "the kind without the ROM is the generated art")
    check(resrecipes.run("ooe-arma-custos-art", og.ARMA_LAYOUT, None, read) == {}, "the Arma Custos kind without the ROM: nothing")
    check(resrecipes._base_key("ooe-refectio-art", lay, None) != resrecipes._base_key("ooe-arma-custos-art", og.ARMA_LAYOUT, None),
          "cache keys differ by kind")


def real_game(tmp):
    tdir = os.path.join(GAME_DATA, "opd", "skill", "rbc")
    if not all(os.path.isfile(os.path.join(tdir, n)) for n in og.TEMPLATE_FILES):
        print("skip: the game's rbc08 files are not here (%s)" % tdir)
        return None
    from hodlib import sotn_sprites
    read = sotn_sprites.folder_reader(GAME_DATA)
    ours = og.refectio_files(None, read)
    dana = folder_files(DANA.refectio_write_art(os.path.join(tmp, "dana_gen_real"), DANA.generated_art(), tdir))
    check(sorted(ours) == sorted(dana) and all(ours[n] == dana[n] for n in dana),
          "generated Refectio art in the game's p_rbc08 container: byte for byte as Dana's")
    for n in sorted(ours):
        print("     %-14s %7d bytes  sha256 %s" % (n, len(ours[n]), sha(ours[n])))
    return tdir, read


def real_rom(tmp, game):
    if not os.path.isfile(OOE_ZIP):
        print("skip: the Order of Ecclesia (USA) zip is not here (%s)" % OOE_ZIP)
        return
    if game is None:
        print("skip: the ROM checks need the game's rbc08 files")
        return
    tdir, read = game
    d = dumps.open_dump(OOE_ZIP, "nds-rom")
    try:
        check(d.game_code == og.OOE_GAME_CODE, "the zip holds the USA ROM (%s)" % d.game_code)
        rom = resrecipes.RomFiles(d)
        rfx = og.refectio_files(rom, read)
        acx = og.arma_custos_files(rom, read)
        whole = d.read_range(0, d.size)
        for k in og.REFECTIO_INPUTS + og.ARMA_INPUTS:
            print("     input %-18s sha256 %s" % (k, rom.sha256(k)))
    finally:
        d.close()
    dana_r = folder_files(DANA.refectio_write_art(os.path.join(tmp, "dana_rfx"), DANA.read_ooe_art(whole), tdir))
    check(sorted(rfx) == sorted(dana_r) and all(rfx[n] == dana_r[n] for n in dana_r),
          "Refectio from the ROM: byte for byte as Dana's (%s)" % ", ".join(sorted(dana_r)))
    images, palettes, _got = DANA.ooe_art(whole)
    dana_a = folder_files(DANA.arma_write_art(images, palettes, os.path.join(tmp, "dana_acx"), tdir))
    check(sorted(acx) == sorted(dana_a) and all(acx[n] == dana_a[n] for n in dana_a),
          "Arma Custos from the ROM: byte for byte as Dana's (%s)" % ", ".join(sorted(dana_a)))
    for n, b in sorted(list(rfx.items()) + list(acx.items())):
        print("     %-14s %7d bytes  sha256 %s" % (n, len(b), sha(b)))
    doc = ss.OpdDoc(acx["p_acx00.opd"])
    check(len(doc.frames) == og.ARMA_FRAMES and all(p[7] >> 8 == (1 if i >= og.HEAD0 else 0)
                                                     for i in range(len(doc.frames)) for p in doc.frame_parts(i)),
          "Arma Custos: 15 frames, rings on palette 0, the head on palette 1")


def main():
    tmp = tempfile.mkdtemp(prefix="ooe_glyphs_")
    try:
        synthetic(tmp)
        game = real_game(tmp)
        real_rom(tmp, game)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("\n%d failed" % len(FAILS) if FAILS else "\nall passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
