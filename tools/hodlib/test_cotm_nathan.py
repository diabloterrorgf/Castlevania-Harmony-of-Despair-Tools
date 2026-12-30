"""Nathan's CotM converters (hodlib/cotm_nathan.py, hodlib/cotm_nathan_audio.py), byte for byte against Dana's own
algorithm.

Dana's tools are never run (CVHDmods rule: read, never execute), and no Nathan installer with output hashes exists.
DANA below is a line-for-line transcription of what Dana's tools do, from work/cvhdmods_dl/x/CVHDmods-main:
  core/tools/cotm_extract.py           Rom, sprites() (frame PNGs, previews and the contact sheet left out: nothing
                                       reads them), effect_records()
  core/tools/sheet2hod.py              pack()
  core/tools/hodsprite.py              read/write opd, csr, col (test_ooe_glyphs.DANA's transcription, reused)
  mods/nathan/tools/nathan_rom_animations.py   configuration(), source_sequence(), png_parts(), build() up to the
                                       OPD/CSR/COL and the tackle header (the pixel check, contact sheet and previews
                                       left out; the weapon-sprite fits are D7, not here)
  mods/nathan/tools/nathan_spin_hitboxes.py    clear_body()
  mods/nathan/tools/nathan_card_swap_assets.py unpack(), prepare()
  mods/nathan/tools/nathan_audio_assets.py     pcm() (numpy, on in-memory frames instead of a WAV file), wavebank(),
                                       soundbank(), verify()
The only other changes: paths are parameters, sprites() can be limited to the resources the body uses, and Dana's
Rom can be built over synthetic bytes. The transcription uses Pillow (and numpy for pcm()) as Dana's tools do; without
them those comparisons are skipped. The converters themselves use neither.

  .venv/Scripts/python.exe -I tools/hodlib/test_cotm_nathan.py
Synthetic checks always; with Simon (8-bit)'s files in the dev game (recomps/gamefiles) and the player's
"Castlevania - Circle of the Moon (USA).zip" in the checkout's root, the ROM checks. Nothing is written but a temp
folder; the ROM is only read (in memory).
"""
import bisect
import copy
import hashlib
import io
import json
import os
import random
import shutil
import struct
import sys
import tempfile
import time
import zipfile
import zlib
from array import array
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
REPO = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
sys.path.insert(0, HERE)
from hodlib import cotm_enemy_audio as cea, cotm_nathan as cn, cotm_nathan_audio as ca, sotn_sprites as ss, xact  # noqa: E402
from hodlib import gamefiles  # noqa: E402

try:
    from PIL import Image
except ImportError:          # (the transcription needs Pillow, as Dana's tools do)
    Image = None
try:
    import numpy as np
except ImportError:
    np = None
if Image is not None:
    from test_ooe_glyphs import DANA as HS  # noqa: E402  (hodsprite.py transcription)

COTM_ZIP = os.path.join(REPO, "Castlevania - Circle of the Moon (USA).zip")
SIMON_DATA = os.path.join(gamefiles.PACKAGES, "2DFBA40020122B64483033DAAF9ABDCA3D88E1CB58", "data")
DIVE_KICK = os.path.join(REPO, "work", "cvhdmods_dl", "x", "CVHDmods-main", "mods", "nathan", "art", "dive_kick")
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


def folder_files(folder, suffixes=None):
    return {p.name: p.read_bytes() for p in Path(folder).iterdir()
            if p.is_file() and (suffixes is None or p.suffix in suffixes)}


# =========================================================================== DANA (transcription, see the docstring)
class DANA:
    BASE = 0x08000000
    SHA1 = 'd661b01eb94186435723ac03344792c11c20c522'
    SIZES = [[(8, 8), (16, 16), (32, 32), (64, 64)],
             [(16, 8), (32, 8), (32, 16), (64, 32)],
             [(8, 16), (8, 32), (16, 32), (32, 64)]]

    # ------------------------------------------------------------ cotm_extract.py
    class Rom:
        def __init__(self, data, check=True):
            self.b = data
            if check and hashlib.sha1(self.b).hexdigest() != DANA.SHA1:
                raise ValueError('Offsets require the unmodified USA AAME ROM (SHA1 ' + DANA.SHA1 + ').')

        def words(self, p, n=1):
            return struct.unpack_from('<' + 'I' * n, self.b, p)

        def ptr(self, p):
            return self.words(p)[0] - DANA.BASE

        def valid(self, p, n=1):
            return 0 <= p <= len(self.b) - n

        def palette(self, p):
            vs = struct.unpack_from('<16H', self.b, p)
            return [tuple(((v >> s) & 31) * 255 // 31 for s in (0, 5, 10)) + (255 if i else 0,) for i, v in enumerate(vs)]

    @staticmethod
    def dump_json(p, data):
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')

    @staticmethod
    def sprites(rom, root, records=None, only=None):
        BASE, SIZES = DANA.BASE, DANA.SIZES
        root.mkdir(parents=True, exist_ok=True)
        if records is None:
            records = [(0xdea88 + i * 20, *rom.words(0xdea88 + i * 20, 5), 0x456464) for i in range(128)]
        for index, record in enumerate(records):
            if only is not None and index not in only:
                continue
            descriptor, gfx, vram, length, parts, animation, pal_offset = record[:7]
            palette = rom.palette(pal_offset)
            gfx -= BASE; parts -= BASE; animation = animation - BASE if animation else None  # noqa: E702
            parts_end = (record[7] - BASE if len(record) > 7 else min(r[5] - BASE for r in records if r[4] - BASE == parts))
            assert 0 <= gfx < parts <= parts_end < len(rom.b)
            out = root / f'{index:03d}'
            out.mkdir(exist_ok=True)
            tiles = rom.b[gfx:gfx + length]
            steps = []
            p = animation
            for _ in range(512 if animation is not None else 0):
                duration, frame = struct.unpack_from('<HH', rom.b, p)
                steps.append({'offset': p, 'word': duration, 'argument': frame,
                              'ticks': None if duration & 0x8000 else duration & 0x1fff,
                              'flip_x': bool(duration & 0x2000), 'flip_y': bool(duration & 0x4000)})
                p += 4
                if duration & 0x8000 and duration & 15 in (0, 2):
                    break
            else:
                if animation is not None:
                    raise ValueError(f'Unterminated animation {index}')
            frames = {}
            resource_tile_base = ((struct.unpack_from('<H', rom.b, parts + 4)[0] & 0x3ff) & ~0xff) if vram != 0x6010000 else 0
            frame_ids = {step['argument'] for step in steps if step['ticks'] is not None and step['argument'] != 0xffff}
            if (parts_end - parts) % 8 == 0:
                candidates = {0}
                for q in range(parts, parts_end - 8, 8):
                    if struct.unpack_from('<H', rom.b, q + 6)[0] & 1:
                        candidates.add((q + 8 - parts) // 8)
                for candidate in candidates:
                    for q in range(parts + candidate * 8, parts_end, 8):
                        if struct.unpack_from('<H', rom.b, q + 6)[0] & 1:
                            frame_ids.add(candidate)
                            break
            for frame in sorted(frame_ids):
                if frame in frames:
                    continue
                q = parts + 8 * frame
                chunks = []
                for _ in range(128):
                    assert parts <= q < parts_end, (index, frame, hex(q))
                    x, y, tile, flags = struct.unpack_from('<hhHH', rom.b, q)
                    shape = (flags >> 14) & 3; size = (flags >> 6) & 3  # noqa: E702
                    assert shape < 3
                    w, h = SIZES[shape][size]
                    chunks.append({'offset': q, 'x': x, 'y': y, 'tile': tile, 'flags': flags, 'w': w, 'h': h})
                    q += 8
                    if flags & 1:
                        break
                else:
                    raise ValueError('Unterminated frame')
                xmin = min(c['x'] for c in chunks); ymin = min(c['y'] for c in chunks)  # noqa: E702
                xmax = max(c['x'] + c['w'] for c in chunks); ymax = max(c['y'] + c['h'] for c in chunks)  # noqa: E702
                for c in reversed(chunks):
                    part_palette = palette
                    if vram != 0x6010000:
                        pal_dest, pal_size = rom.words(descriptor + 16, 2)
                        bank_delta = (c['tile'] >> 12) - (pal_dest - 0x5000200) // 32
                        if 0 <= bank_delta < pal_size // 32:
                            part_palette = rom.palette(pal_offset + 32 * bank_delta)
                    c['palette_offset'] = pal_offset if part_palette is palette else pal_offset + 32 * bank_delta
                    ids = Image.new('P', (c['w'], c['h']))
                    pix = []
                    tile_number = c['tile'] & 0x3ff
                    tile_base = resource_tile_base
                    if tile_base and tile_number >= tile_base:
                        tile_number -= tile_base
                    for y in range(c['h']):
                        for x in range(c['w']):
                            off = (tile_number + (y // 8) * (c['w'] // 8) + x // 8) * 32 + (y % 8) * 4 + (x % 8) // 2
                            if off >= len(tiles):
                                raise ValueError(f'Tile overrun {index} {frame}: {off}/{len(tiles)}')
                            pix.append((tiles[off] >> (4 * (x % 2))) & 15)
                    ids.putdata(pix)
                    ids.putpalette([v for rgba in part_palette for v in rgba[:3]])
                    ids.info['transparency'] = 0
                    ids.save(out / f'frame_{frame:03d}_part_{c["offset"]:06x}_indexed.png')
                frames[frame] = {'origin': [-xmin, -ymin], 'bounds': [xmin, ymin, xmax, ymax], 'parts': chunks,
                                 'file': f'frame_{frame:03d}.png'}
            data = {'index': index, 'descriptor_offset': descriptor, 'gfx_offset': gfx, 'gfx_size': length,
                    'vram': vram, 'parts_offset': parts, 'animation_offset': animation,
                    'palette_preview_offset': pal_offset, 'timing_hz': 59.727500569606, 'steps': steps, 'frames': frames}
            DANA.dump_json(out / 'sprite.json', data)

    @staticmethod
    def effect_records(rom):
        BASE, SIZES = DANA.BASE, DANA.SIZES
        pairs = {}
        for p in range(0xc0000, 0x110000, 4):
            first, second = rom.words(p, 2)
            if BASE + 0x390000 <= first < second < BASE + 0x660000 and (second - first) % 8 == 0:
                pairs.setdefault(first, []).append((second, p))
        referenced = sorted(set(rom.words(p)[0] for p in range(0, 0x110000, 4)
                                if BASE + 0x390000 <= rom.words(p)[0] < BASE + 0x660000))
        result = []; missing = []  # noqa: E702
        for p in range(0xc0000, 0x110000 - 24, 4):
            gfx, dest, n, pal, pdest, pn = rom.words(p, 6)
            if not (BASE + 0x390000 <= gfx < BASE + 0x660000 and 0x6010000 <= dest < 0x6020000 and 0 < n <= 0x10000
                    and pdest in (0x5000280, 0x5000200, 0x5000240) and 32 <= pn <= 512):
                continue
            if gfx + n not in pairs:
                at = bisect.bisect_right(referenced, gfx + n)
                animation = referenced[at]
            else:
                animation, ref = min(pairs[gfx + n])
            valid_script = True
            for q in range(animation - BASE, min(animation - BASE + 2048, len(rom.b)), 4):
                duration, frame = struct.unpack_from('<HH', rom.b, q)
                if duration & 0x8000:
                    if duration & 15 in (0, 2):
                        break
                elif not 0 < duration & 0x1fff < 1000 or (frame != 0xffff and gfx + n + frame * 8 >= animation):
                    valid_script = False
                    break
            else:
                valid_script = False
            if valid_script and (animation - gfx - n) % 8 == 0:
                result.append((p, gfx, dest, n, gfx + n, animation, pal - BASE))
            else:
                end = gfx + n
                while end < min(gfx + n + 0x10000, BASE + len(rom.b) - 8):
                    x, y, tile, flags = struct.unpack_from('<hhHH', rom.b, end - BASE)
                    shape = (flags >> 14) & 3; size = (flags >> 6) & 3  # noqa: E702
                    t = tile & 0x3ff; tb = (dest - 0x6010000) // 32  # noqa: E702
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
                    missing.append({'descriptor_offset': p, 'gfx_offset': gfx - BASE, 'size': n, 'palette_offset': pal - BASE})
        return result, missing

    # ------------------------------------------------------------ sheet2hod.py
    @staticmethod
    def pack(sizes, page=128):
        order = sorted(range(len(sizes)), key=lambda i: -sizes[i][1])
        pages, place = [], [None] * len(sizes)
        for i in order:
            w, h = sizes[i]
            assert w <= page and h <= page, f'piece {w}x{h} larger than a page'
            for pi, shelves in enumerate(pages):
                spot = None
                for s in shelves:
                    if s['h'] >= h and s['x'] + w <= page:
                        spot = s; break  # noqa: E702
                if spot is None:
                    top = sum(s['h'] for s in shelves)
                    if top + h <= page:
                        spot = {'y': top, 'h': h, 'x': 0}; shelves.append(spot)  # noqa: E702
                if spot:
                    place[i] = (pi, spot['x'], spot['y']); spot['x'] += w  # noqa: E702
                    break
            else:
                pages.append([{'y': 0, 'h': h, 'x': w}]); place[i] = (len(pages) - 1, 0, 0)  # noqa: E702
        return place, len(pages)

    # ------------------------------------------------------------ nathan_rom_animations.py
    @staticmethod
    def configuration(assets):
        def spec(move, source, **kw): return dict(move=move, source=source, **kw)
        return {'source_root': str(assets), 'source_hz': 59.727500569606, 'target_hz': 60,
          'slots': {
            '0': spec('idle', 0),
            '1': spec('walk', 7),
            '2': spec('crouch hold', 4, select=[2], delays=[5]),
            '3': spec('stand from crouch', 6),
            '4': spec('jump rise', 10, hold=1),
            '5': spec('fall', 16, hold=29),
            '6': spec('landing', 15, hold=1),
            '7': spec('slide', 22, rescale=31, adaptation='Complete native slide sequence, fitted to the existing host 31-tick slide window.'),
            '8': spec('dive kick (straight down)', 22, select=[5], delays=[31], png='graves_down_spike.png',
                      adaptation='Hand-made pose (modding/art/dive_kick), drawn in Nathan\'s own palettes.'),
            '9': spec('dive kick (diagonal)', 22, select=[5], delays=[31], png='graves_diagonal_spike.png',
                      adaptation='Hand-made pose (modding/art/dive_kick), drawn in Nathan\'s own palettes; facing mirrors it.'),
            '10': spec('standing damage', 27),
            '11': spec('crouching damage', 28),
            '12': spec('knockback', 27, select=[2, 3], delays=[7, 24], adaptation='Airborne recoil poses held for the host knockback window.'),
            '13': spec('petrified', 30, select=[0], delays=[16], stone=True, adaptation='Grayscale native rigid pose for the host petrification status.'),
            '14': spec('shake free', 30, delays=[4, 4, 4, 4], stone=True, x_offsets=[0, -1, 0, 1], adaptation='Native rigid poses with the host shake cadence.'),
            '15': spec('death', 29, total=160, adaptation='All native death frames at source cadence; extend final pose to retain the host death cleanup window.'),
            '16': spec('standing whip', 17),
            '17': spec('crouching whip', 18),
            '18': spec('subweapon throw', 24),
            '19': spec('crouching subweapon', 18, select=[0, 1, 2, 3, 4], delays=[4, 4, 3, 3, 5], crop=[-12, -22, 16, 1],
                       adaptation='Crouched arm windup/release poses cropped to the body; no native crouched throwing sequence exists in the current body bank.'),
            '20': spec('co-op waiting', 25, select=[4], delays=[20], adaptation='Summoning preparation pose for the host co-op wait.'),
            '21': spec('co-op start', 25, select=[0, 1, 2, 3, 4], rescale=25, adaptation='Summon startup adapted to the host 25-tick co-op start.'),
            '22': spec('co-op loop', 25, select=list(range(5, 13)), adaptation='Native summoning glow loop while the co-op state is active.'),
            '23': spec('landing recovery roll', 29, select=[7, 8, 9], append={'source': 6}, adaptation='Ground recovery poses followed by the native stand-up sequence.'),
            '24': spec('back dash', 9, rescale=21, adaptation='Native braking/recoil cycle adapted to the host 21-tick back dash.'),
            '25': spec('hold up', 0, select=[0], delays=[1], adaptation='Nathan has no separate look-up pose; intentional idle pose.'),
            '26': spec('tackle', 29, adaptation="Nathan's CotM Tackle (shoulder lunge, impact burst, roll) for his Martial Art; replaces Simon's unused shot pose. Played through motion 193."),
            '27': spec('fireball impact', 20, family='effects', adaptation='Native flame dissipating effect replaces the incorrectly mapped death animation.'),
            '28': spec('held whip rotation', 20),
            '29': spec('crouching held whip rotation', 21),
            '30': spec('lower into crouch', 4),
          }}

    @staticmethod
    def source_sequence(spec, assets):
        folder = assets / spec.get('family', 'sprites') / f'{spec["source"]:03d}'
        data = json.loads((folder / 'sprite.json').read_text())
        steps = [s.copy() for s in data['steps'] if s['ticks'] is not None and s['argument'] != 0xffff]
        if 'select' in spec:
            steps = [steps[i] for i in spec['select']]
        for i, s in enumerate(steps):
            s['ticks'] = spec.get('hold', 1) if s['ticks'] == 4095 else s['ticks']
            s['folder'] = folder; s['frame'] = data['frames'][str(s['argument'])]  # noqa: E702
            s['x_offset'] = spec.get('x_offsets', [0] * len(steps))[i]
        endpoint = 0; last = 0  # noqa: E702
        for s in steps:
            endpoint += s['ticks'] * 60 / data['timing_hz']; end = round(endpoint)  # noqa: E702
            s['delay'] = max(1, end - last); last = end  # noqa: E702
        if 'delays' in spec:
            assert len(spec['delays']) == len(steps)
            for s, d in zip(steps, spec['delays']):
                s['delay'] = d
        if 'rescale' in spec:
            total = sum(s['delay'] for s in steps); endpoint = 0; last = 0  # noqa: E702
            for s in steps:
                endpoint += s['delay'] * spec['rescale'] / total; end = round(endpoint)  # noqa: E702
                s['delay'] = max(1, end - last); last = end  # noqa: E702
        if 'append' in spec:
            steps += DANA.source_sequence(spec['append'], assets)
        if 'total' in spec:
            steps[-1]['delay'] += spec['total'] - sum(s['delay'] for s in steps)
        assert all(0 < s['delay'] < 4095 for s in steps)
        return steps

    @staticmethod
    def png_parts(art, name, palettes, images, image_ids):
        im = Image.open(art / name).convert('RGBA'); w, h = im.size; px = im.load()  # noqa: E702
        native = [(pal, n, tuple(v * 255 // 31 for v in c[:3])) for pal, cols in enumerate(palettes) for n, c in enumerate(cols) if n]
        nearest = {}
        split = {}
        for y in range(h):
            for x in range(w):
                r, g, b, a = px[x, y]
                if a < 128:
                    continue
                if (r, g, b) not in nearest:
                    d, pal, n = min((abs(r - c[0]) + abs(g - c[1]) + abs(b - c[2]), pal, n) for pal, n, c in native)
                    assert d <= 24, f'{name}: colour {(r, g, b)} at {(x, y)} is not one of Nathan\'s palette colours'
                    nearest[r, g, b] = (pal, n)
                pal, n = nearest[r, g, b]; split.setdefault(pal, {})[x, y] = n  # noqa: E702
        x0, y0 = -(w // 2), -h
        parts = []
        for pal, pts in sorted(split.items()):
            bx = min(x for x, y in pts); by = min(y for x, y in pts)  # noqa: E702
            part = Image.new('P', (max(x for x, y in pts) - bx + 1, max(y for x, y in pts) - by + 1), 0)
            for (x, y), n in pts.items():
                part.putpixel((x - bx, y - by), n)
            key = (part.size, part.tobytes())
            if key not in image_ids:
                image_ids[key] = len(images); images.append(part)  # noqa: E702
            parts.append((x0 + bx, y0 + by, image_ids[key], pal))
        return parts

    @staticmethod
    def build(rom, assets, template_path, art, out):
        """build() up to write_opd and the tackle header (returns the header text, the report and the slot config)."""
        clone = copy.deepcopy
        out.mkdir(parents=True, exist_ok=True)
        cfg = DANA.configuration(assets)
        assert hashlib.sha1(rom).hexdigest() == 'd661b01eb94186435723ac03344792c11c20c522'
        template = HS.read_opd(template_path); sp = clone(template)  # noqa: E702
        for source, label in ((16, b'whip spin'), (17, b'crouch spin'), (2, b'crouch enter')):
            extra = clone(template.anims[source]); head = bytearray(extra.head); head[0] = len(label); head[1:16] = label.ljust(15, b'\0'); extra.head = bytes(head)  # noqa: E702
            sp.anims.append(extra)
        sp.frames = []; sp.palette = 'c_nath.col'  # noqa: E702
        palettes = []; palette_ids = {}; images = []; image_ids = {}; composed = []; report = []  # noqa: E702

        def palette_id(off, stone):
            values = struct.unpack_from('<16H', rom, off)
            cols = [((v & 31), (v >> 5) & 31, (v >> 10) & 31, 0) for v in values]
            if stone:
                cols = [(round((r * 299 + g * 587 + b * 114) / 1000),) * 3 + (0,) for r, g, b, _ in cols]
            key = tuple(cols)
            if key not in palette_ids:
                palette_ids[key] = len(palettes); palettes.append(cols)  # noqa: E702
            return palette_ids[key]
        for slot in range(len(cfg['slots'])):
            spec = cfg['slots'][str(slot)]; seq = DANA.source_sequence(spec, assets); anim = sp.anims[slot]; anim.steps = []  # noqa: E702
            refs = []
            for j, st in enumerate(seq):
                tstep = template.anims[min(slot, 27)].steps[min(j, len(template.anims[min(slot, 27)].steps) - 1)]
                frame = clone(template.frames[tstep[0]]); frame.parts = []  # noqa: E702
                native = st['frame']; frame_parts = []  # noqa: E702
                for chunk in native['parts']:
                    file = st['folder'] / f'frame_{st["argument"]:03d}_part_{chunk["offset"]:06x}_indexed.png'
                    im = Image.open(file).copy(); x, y = chunk['x'], chunk['y']  # noqa: E702
                    if chunk['flags'] & 0x10: im = im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)  # noqa: E701
                    if chunk['flags'] & 0x20: im = im.transpose(Image.Transpose.FLIP_TOP_BOTTOM)  # noqa: E701
                    if st['flip_x']: im = im.transpose(Image.Transpose.FLIP_LEFT_RIGHT); x = -x - im.width  # noqa: E701,E702
                    if st['flip_y']: im = im.transpose(Image.Transpose.FLIP_TOP_BOTTOM); y = -y - im.height  # noqa: E701,E702
                    x += st['x_offset']
                    if 'crop' in spec:
                        x0, y0, x1, y1 = spec['crop']; box = (max(x, x0), max(y, y0), min(x + im.width, x1), min(y + im.height, y1))  # noqa: E702
                        if box[0] >= box[2] or box[1] >= box[3]:
                            continue
                        im = im.crop((box[0] - x, box[1] - y, box[2] - x, box[3] - y)); x, y = box[:2]  # noqa: E702
                    pal = palette_id(chunk['palette_offset'], spec.get('stone', False))
                    key = (im.size, im.tobytes())
                    if key not in image_ids:
                        image_ids[key] = len(images); images.append(im)  # noqa: E702
                    frame_parts.append((x, y, image_ids[key], pal))
                assert frame_parts, (slot, j)
                if 'png' in spec:
                    frame_parts = DANA.png_parts(art, spec['png'], palettes, images, image_ids)
                frame_index = len(sp.frames); sp.frames.append(frame); composed.append(frame_parts)  # noqa: E702
                anim.steps.append([frame_index, st['delay'], tstep[2]])
                refs.append({'family': st['folder'].parent.name, 'resource': int(st['folder'].name), 'frame': st['argument'],
                             'delay': st['delay'], 'flip_x': st['flip_x'], 'flip_y': st['flip_y']})
            report.append({'slot': slot, 'move': spec['move'], 'frames': len(seq), 'ticks': sum(s['delay'] for s in seq),
                           'adaptation': spec.get('adaptation'), 'source_steps': refs})
        positions, npages = DANA.pack([im.size for im in images]); pages = [[0] * 16384 for _ in range(npages)]  # noqa: E702
        for im, (pg, gx, gy) in zip(images, positions):
            values = list(im.getdata())
            for y in range(im.height):
                pages[pg][(gy + y) * 128 + gx:(gy + y) * 128 + gx + im.width] = values[y * im.width:(y + 1) * im.width]
        for frame, parts in zip(sp.frames, composed):
            for x, y, img, pal in parts:
                pg, gx, gy = positions[img]; im = images[img]  # noqa: E702
                frame.parts.append(HS.Part(x, y, pg, gx, gy, im.width, im.height, pal << 8))
        sp.textures = [HS.Texture(f'f_nathan{i:02d}.csr') for i in range(npages)]
        csr_header = HS.read_csr(template_path.parent / template.textures[0].name)[0]
        col_header, _ = HS.read_col(template_path.parent / template.palette)
        for i, px in enumerate(pages):
            HS.write_csr(out / sp.textures[i].name, csr_header, 128, 128, px)
        HS.write_col(out / sp.palette, col_header, palettes + [[(0, 0, 0, 0)] * 16 for _ in range(256 - len(palettes))])
        HS.write_opd(out / 'p_nathan.opd', sp)
        tackle = sp.anims[26].steps
        header = ('#pragma once\n// Generated by modding/tools/nathan_rom_animations.py; do not hand-edit.\n'
                  'namespace harmony::nathan {\n'
                  f'constexpr unsigned kTackleSlot=26;\nconstexpr float kTackleWindupSeconds={tackle[0][1]/60:.6f}f, kTackleSeconds={sum(st[1] for st in tackle)/60:.6f}f;\n}}\n')
        return header, report, cfg

    # ------------------------------------------------------------ nathan_spin_hitboxes.py
    CLEAR_SLOTS = (28, 29, 33, 34)

    @staticmethod
    def clear_body(sp):
        cleared = 0
        for slot in DANA.CLEAR_SLOTS:
            if slot >= len(sp.anims): continue  # noqa: E701
            for fr, *_ in sp.anims[slot].steps:
                if sp.frames[fr].hitboxes: sp.frames[fr].hitboxes = []; cleared += 1  # noqa: E701,E702
        return cleared

    @staticmethod
    def fit_spin_main(path):
        sp = HS.read_opd(path)
        cleared = DANA.clear_body(sp)
        HS.write_opd(path, sp)
        chk = HS.read_opd(path)
        assert not DANA.clear_body(chk)
        return cleared

    # ------------------------------------------------------------ nathan_card_swap_assets.py
    @staticmethod
    def unpack(rom, p):
        assert rom[p] == 16
        size = int.from_bytes(rom[p + 1:p + 4], 'little'); p += 4; out = bytearray()  # noqa: E702
        while len(out) < size:
            flags = rom[p]; p += 1  # noqa: E702
            for bit in range(8):
                if len(out) >= size: break  # noqa: E701
                if flags & (128 >> bit):
                    a, b = rom[p:p + 2]; p += 2; count = (a >> 4) + 3; offset = ((a & 15) << 8 | b) + 1  # noqa: E702
                    assert offset <= len(out)
                    for _ in range(count): out.append(out[-offset])  # noqa: E701
                else:
                    out.append(rom[p]); p += 1  # noqa: E702
        return out[:size]

    @staticmethod
    def card_prepare(palettes, rom, add):
        result = []
        for i, name in enumerate(cn.CARD_NAMES):
            gfx = struct.unpack_from('<I', rom, 0x66cfec + i * 4)[0] - 0x8000000
            pal = struct.unpack_from('<I', rom, 0x66d03c + i * 4)[0] - 0x8000000
            raw = DANA.unpack(rom, gfx); assert len(raw) == 0xc00  # noqa: E702
            im = Image.new('P', (64, 96)); px = im.load()  # noqa: E702
            for tile in range(96):
                tx = tile % 8 * 8; ty = tile // 8 * 8  # noqa: E702
                for y in range(8):
                    for x in range(8): px[tx + x, ty + y] = (raw[tile * 32 + y * 4 + x // 2] >> (4 * (x % 2))) & 15  # noqa: E701
            assert im.size == (64, 96)
            vals = struct.unpack_from('<16H', rom, pal)
            palettes[200 + i] = [(v & 31, (v >> 5) & 31, (v >> 10) & 31, 0) for v in vals]
            result.append((add(im), 200 + i))
        return result

    # ------------------------------------------------------------ nathan_audio_assets.py
    IDS = [101, 102, 103, 104, 105, 106, 107, 108, 120, 300, 322, 349, 350, 351, 352, 353, 354, 418, 419, 420, 421, 422]

    @staticmethod
    def align(n, a=2048): return (n + a - 1) // a * a

    @staticmethod
    def pcm(values):
        """pcm() after the WAV read: values is the (frames, 2) int16 array."""
        active = np.where(np.max(np.abs(values.astype(np.int32)), axis=1) > 12)[0]
        assert len(active)
        a = max(0, int(active[0]) - 192); b = min(len(values), int(active[-1]) + 2881)  # noqa: E702
        data = values[a:b].astype('>i2').tobytes()
        return data, b - a, a

    @staticmethod
    def wavebank(name, clips):
        align = DANA.align
        meta = bytearray(); payload = bytearray()  # noqa: E702
        for data, frames in clips:
            offset = align(len(payload)); payload.extend(bytes(offset - len(payload))); payload.extend(data)  # noqa: E702
            fmt = (2 << 2) | (48000 << 5) | (4 << 23) | (1 << 31)
            meta.extend(struct.pack('>6I', frames << 4, fmt, offset, len(data), 0, 0))
        bankdata = struct.pack('>II64sIIIIQ', 0, len(clips), name.encode(), 24, 0, 2048, 0, 0)
        assert len(bankdata) == 96
        start = align(52 + 96 + len(meta))
        header = b'DNBW' + struct.pack('>II', 46, 44) + struct.pack('>10I', 52, 96, 148, len(meta), 0, 0, 0, 0, start, len(payload))
        return header + bankdata + meta + bytes(start - 148 - len(meta)) + payload

    @staticmethod
    def soundbank(name, prefix):
        IDS = DANA.IDS
        count = len(IDS); names = [f'{prefix}_NAT_S{sid:03d}'.encode() for sid in IDS]  # noqa: E702
        sound_offset = 202; cue_offset = sound_offset + count * 12  # noqa: E702
        hash_offset = cue_offset + count * 5; index_offset = hash_offset + 32; name_offset = index_offset + count * 6  # noqa: E702
        sound = bytearray(); cue = bytearray(); indexes = bytearray(); strings = bytearray()  # noqa: E702
        for i, (sid, label) in enumerate(zip(IDS, names)):
            category = 23 if sid >= 418 or sid in (104, 106) else 9
            sound.extend(struct.pack('>BHBhBHHB', 0, category, 90, 0, 255, 12, i, 0))
            cue.extend(struct.pack('>BI', 4, sound_offset + i * 12))
            indexes.extend(struct.pack('>IH', name_offset + len(strings), i + 1 if i < count - 1 else 0xffff)); strings.extend(label + b'\0')  # noqa: E702
        header = bytearray(b'KBDS' + struct.pack('>HHH', 46, 43, 0) + bytes(8) + b'\x03')
        header.extend(struct.pack('>HHHHBHHH', count, 0, 0, 16, 1, count, 0, len(strings)))
        header.extend(struct.pack('>10I', cue_offset, 0xffffffff, name_offset, 0xffffffff, 0xffffffff, 0xffffffff, 138, hash_offset, index_offset, sound_offset))
        header.extend(name.encode().ljust(64, b'\0')); assert len(header) == 138  # noqa: E702
        return header + name.encode().ljust(64, b'\0') + sound + cue + bytes(32) + indexes + strings

    @staticmethod
    def verify(xsb, xwb):
        IDS = DANA.IDS
        assert xsb[:4] == b'KBDS' and xwb[:4] == b'DNBW'
        n = struct.unpack_from('>H', xsb, 19)[0]; cue = struct.unpack_from('>I', xsb, 34)[0]  # noqa: E702
        ix = struct.unpack_from('>I', xsb, 66)[0]
        assert n == len(IDS)
        for i in range(n):
            flags, sound = struct.unpack_from('>BI', xsb, cue + i * 5); waveid = struct.unpack_from('>H', xsb, sound + 9)[0]  # noqa: E702
            assert flags == 4 and waveid == i and xsb[sound + 3] == 90
            off, nxt = struct.unpack_from('>IH', xsb, ix + i * 6); assert xsb[off:].split(b'\0')[0].endswith(str(IDS[i]).encode())  # noqa: E702
            assert nxt == (i + 1 if i < n - 1 else 0xffff)
        count = struct.unpack_from('>I', xwb, 56)[0]; assert count == n  # noqa: E702
        waveoff, wavelen = struct.unpack_from('>II', xwb, 44)
        for i in range(n):
            dur, fmt, off, size, loop, loops = struct.unpack_from('>6I', xwb, 148 + i * 24)
            assert size == (dur >> 4) * 4 and off + size <= wavelen and fmt & 3 == 0 and not loops
        assert waveoff + wavelen == len(xwb)


# =========================================================================== synthetic checks

def synthetic_rom():
    """A small buffer with two resources sharing one part block (tiles, parts, a script) and an effect-style record
    with two palette banks, plus tables for the LZ77 checks."""
    rnd = random.Random(7)
    rom = bytearray(rnd.getrandbits(8) for _ in range(0x4000))
    B = cn.BASE
    gfx, parts, script = 0x1000, 0x1800, 0x1900
    # frame 0: 8x8 flipped x (bank 0) + 16x8 (bank 1, ends); frame 1: 8x16 flipped y (ends); frame 2: 32x16 (ends)
    recs = [(-4, -9, 0x0000, 0x0010), (2, -9, 0x1001, 0x4000 | 0x0001), (-3, -16, 0x0003, 0x8000 | 0x0020 | 1),
            (-16, -8, 0x1004, 0x4000 | 0x0080 | 1)]
    rom[parts:script] = bytes(script - parts)
    for i, r in enumerate(recs):
        struct.pack_into("<hhHH", rom, parts + 8 * i, *r)
    steps = [(3, 0), (0x2005, 1), (4095, 3 - 1), (0x8001, 0), (2, 0xFFFF), (0x8000, 0)]
    for i, s in enumerate(steps):
        struct.pack_into("<HH", rom, script + 4 * i, *s)
    # resource A: body style (vram 0x6010000); resource B: banked (descriptor +16 = palette dest/size)
    desc = 0x2000
    struct.pack_into("<6I", rom, desc, B + gfx, 0x6010400, 0x400, B + parts, 0x5000200, 64)
    records = [(0x2100, B + gfx, 0x6010000, 0x400, B + parts, B + script, 0x3000),
               (desc, B + gfx, 0x6010400, 0x400, B + parts, B + script, 0x3000)]
    return bytes(rom), records


def synthetic(tmp):
    rom, records = synthetic_rom()
    # resources against the transcription of cotm_extract.sprites
    for k in range(2):
        res = cn.Resource(rom, records, k)
        if Image is not None:
            root = Path(tmp) / ("syn%d" % k)
            DANA.sprites(DANA.Rom(rom, check=False), root, records, only={k})
            d = json.loads((root / ("%03d" % k) / "sprite.json").read_text())
            same = sorted(int(f) for f in d["frames"]) == sorted(res.frames) and \
                [(s["word"], s["argument"], s["ticks"]) for s in d["steps"]] == \
                [(s["word"], s["argument"], s["ticks"]) for s in res.steps]
            for f, fr in d["frames"].items():
                ours = res.frames[int(f)]
                same = same and tuple(fr["bounds"]) == ours["bounds"] and len(fr["parts"]) == len(ours["parts"])
                for c, o in zip(fr["parts"], ours["parts"]):
                    png = Image.open(root / ("%03d" % k) / ("frame_%03d_part_%06x_indexed.png" % (int(f), c["offset"])))
                    same = same and (c["x"], c["y"], c["flags"], c["w"], c["h"], c["palette_offset"]) == \
                        (o.x, o.y, o.flags, o.w, o.h, o.palette_offset) and png.tobytes() == o.pixels
            check(same, "synthetic resource %d (%s): frames, steps, part pixels and palettes as cotm_extract's (%d frames)"
                  % (k, "banked" if k else "body", len(res.frames)))
        else:
            print("skip: Pillow is not installed (the transcription needs it)")
    res = cn.Resource(rom, records, 1)
    check({c.palette_offset for f in res.frames.values() for c in f["parts"]} == {0x3000, 0x3020},
          "a banked resource's parts read palette blocks by their bank")
    raises(lambda: cn.Resource(rom, records, 2), "a resource beyond the table is refused", "not in the table",
           cn.CotmNathanError)
    bad = [(r[0], r[1], r[2], 0x10, r[4], r[5], r[6]) for r in records]
    raises(lambda: cn.Resource(rom, bad, 0), "tiles shorter than the parts read are refused", "tile overrun",
           cn.CotmNathanError)
    raises(lambda: cn.Resource(rom, [(0, cn.BASE + 0x3F00, 0x6010000, 8, cn.BASE + 0x100, 0, 0)], 0),
           "parts before the tiles are refused", "out of order", cn.CotmNathanError)

    # effect_records on a buffer laid out like the ROM's scan range
    big = bytearray(0x400000)
    B = cn.BASE
    struct.pack_into("<6I", big, 0xC0100, B + 0x390000, 0x6010000, 0x40, B + 0x3A0000, 0x5000200, 32)
    struct.pack_into("<2I", big, 0xC0200, B + 0x390040, B + 0x390048)          # parts start -> script after them
    struct.pack_into("<hhHH", big, 0x390040, 0, 0, 0, 1)
    struct.pack_into("<HHHH", big, 0x390048, 3, 0, 0x8000, 0)
    struct.pack_into("<6I", big, 0xC0300, B + 0x391000, 0x6010000, 0x40, B + 0x3A0020, 0x5000240, 64)  # no script
    struct.pack_into("<hhHH", big, 0x391040, 1, 1, 1, 0)
    struct.pack_into("<I", big, 0xC0400, B + 0x392000)                         # (a later reference)
    ours = cn.effect_records(bytes(big))
    check(len(ours[0]) == 2 and len(ours[0][0]) == 7 and len(ours[0][1]) == 8,
          "effect scan: a record with a valid script and one ended by its parts (%s)" % (ours[0],))
    if Image is not None:
        check(ours == DANA.effect_records(DANA.Rom(bytes(big), check=False)), "effect scan as cotm_extract's")
    raises(lambda: cn.effect_records(bytes(0x1000)), "the effect scan on a short buffer is the module's error",
           "0x110004", cn.CotmNathanError)
    cut = bytearray(0x39004E)                     # the script's second step is cut by the end of the data
    struct.pack_into("<6I", cut, 0xC0100, B + 0x390000, 0x6010000, 0x40, B + 0x3A0000, 0x5000200, 32)
    struct.pack_into("<2I", cut, 0xC0200, B + 0x390040, B + 0x390048)
    struct.pack_into("<hhHH", cut, 0x390040, 0, 0, 0, 1)
    struct.pack_into("<HH", cut, 0x390048, 3, 0)
    recs = cn.effect_records(bytes(cut))[0]
    check(len(recs) == 1 and len(recs[0]) == 8 and recs[0][7] == B + 0x390048,
          "effect scan: a script cut by the end of the data is not valid; the record ends with its parts (%s)" % (recs,))
    tiny = bytearray(64)                          # script at 0 (frame 5), parts at 20: frame 5's part is cut at 64
    struct.pack_into("<HHHH", tiny, 0, 3, 5, 0x8000, 0)
    raises(lambda: cn.Resource(bytes(tiny), [(0, B, 0x6010000, 16, B + 20, B, 0, B + 63)], 0),
           "a part read past the end of the data is the module's error", "part outside", cn.CotmNathanError)

    # pack against sheet2hod.pack
    rnd = random.Random(3)
    for trial in range(5):
        sizes = [(rnd.randint(1, 128), rnd.randint(1, 128)) for _ in range(rnd.randint(1, 120))]
        if Image is not None:
            check(cn.pack(sizes) == DANA.pack(sizes), "pack %d: %d pieces placed as sheet2hod.pack" % (trial, len(sizes)))
    raises(lambda: cn.pack([(129, 4)]), "a piece wider than a page is refused", "does not fit", cn.CotmNathanError)

    # PNG reader
    if Image is not None:
        rnd = random.Random(5)
        for mode in ("RGBA", "RGB", "L", "LA", "P"):
            im = Image.new(mode, (13, 7))
            if mode == "P":
                im.putpalette([rnd.randrange(256) for _ in range(768)])
                im.putdata([rnd.randrange(256) for _ in range(91)])
                im.info["transparency"] = 3
            else:
                n = len(mode)
                im.putdata([tuple(rnd.randrange(256) for _ in range(n)) if n > 1 else rnd.randrange(256)
                            for _ in range(91)])
            buf = io.BytesIO()
            im.save(buf, "PNG", **({"transparency": 3} if mode == "P" else {}))
            w, h, px = cn.decode_png(buf.getvalue())
            ref = Image.open(io.BytesIO(buf.getvalue())).convert("RGBA")
            check((w, h) == ref.size and px == list(zip(*[iter(ref.tobytes())] * 4)), "PNG %s: as Pillow's convert('RGBA')" % mode)
    raw = b"".join(b"\x01" + bytes([10, 20, 30, 255]) * 2 for _ in range(2))
    png = b"\x89PNG\r\n\x1a\n"
    for kind, body in ((b"IHDR", struct.pack(">IIBBBBB", 2, 2, 8, 6, 0, 0, 0)), (b"IDAT", zlib.compress(raw)),
                       (b"IEND", b"")):
        png += struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)
    check(cn.decode_png(png) == (2, 2, [(10, 20, 30, 255), (20, 40, 60, 254), (10, 20, 30, 255), (20, 40, 60, 254)]),
          "PNG: sub filter decoded")
    raises(lambda: cn.decode_png(png[:-5] + b"xxxxx"), "a damaged PNG is refused", "checksum", cn.CotmNathanError)
    raises(lambda: cn.decode_png(b"GIF89a"), "not a PNG", "not a PNG", cn.CotmNathanError)
    short_hdr = struct.pack(">IIBBBB", 2, 2, 8, 6, 0, 0)
    bad = b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 12) + b"IHDR" + short_hdr + \
        struct.pack(">I", zlib.crc32(b"IHDR" + short_hdr) & 0xFFFFFFFF)
    raises(lambda: cn.decode_png(bad), "a 12-byte PNG header is the module's error, not struct.error", "13 expected",
           cn.CotmNathanError)

    def tiny_png(ctype, row, trns):
        out = b"\x89PNG\r\n\x1a\n"
        n = {0: 1, 2: 3}[ctype]
        for kind, body in ((b"IHDR", struct.pack(">IIBBBBB", len(row) // n, 1, 8, ctype, 0, 0, 0)),
                           (b"tRNS", trns), (b"IDAT", zlib.compress(b"\0" + bytes(row))), (b"IEND", b"")):
            out += struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)
        return out
    check(cn.decode_png(tiny_png(0, [5, 7], b"\x00\x05"))[2] == [(5, 5, 5, 0), (7, 7, 7, 255)],
          "grey tRNS 0x0005 keys grey 5")
    check(cn.decode_png(tiny_png(0, [5, 7], b"\x01\x05"))[2] == [(5, 5, 5, 0), (7, 7, 7, 255)],
          "grey tRNS 0x0105 keys grey 5 (low byte, as Pillow 13's convert('RGBA'))")
    check(cn.decode_png(tiny_png(2, [10, 20, 30, 1, 2, 3], b"\x00\x0a\x00\x14\x00\x1e"))[2] ==
          [(10, 20, 30, 0), (1, 2, 3, 255)], "RGB tRNS keys its colour")
    check(cn.decode_png(tiny_png(2, [10, 20, 30, 1, 2, 3], b"\x01\x0a\x00\x14\x00\x1e"))[2] ==
          [(10, 20, 30, 0), (1, 2, 3, 255)], "RGB tRNS with a high byte: low bytes, as Pillow")
    if Image is not None:
        for ctype, row, trns in ((0, [5, 7], b"\x01\x05"), (0, [5, 7], b"\x00\x07"),
                                 (2, [10, 20, 30, 1, 2, 3], b"\x01\x0a\x00\x14\x00\x1e")):
            data = tiny_png(ctype, row, trns)
            ref = Image.open(io.BytesIO(data)).convert("RGBA")
            check(cn.decode_png(data)[2] == list(zip(*[iter(ref.tobytes())] * 4)),
                  "tRNS %s on colour type %d: as Pillow" % (trns.hex(), ctype))

    # LZ77
    data = bytes([0x10, 12, 0, 0, 0x08, 1, 2, 3, 4, 0x50, 0x03, 9])   # 4 literals, then copy 8 from 4 back
    check(cn.lz77(data, 0) == bytes([1, 2, 3, 4] * 3), "LZ77: literals and a back reference")
    if Image is not None:
        check(cn.lz77(data, 0) == bytes(DANA.unpack(data, 0)), "LZ77 as nathan_card_swap_assets.unpack")
    raises(lambda: cn.lz77(bytes([0x10, 4, 0, 0, 0x80, 0x00, 0x05]), 0), "a reference before the start is refused",
           "before the start", cn.CotmNathanError)
    raises(lambda: cn.lz77(bytes([0x11, 4, 0, 0]), 0), "another compression type is refused", "no LZ77",
           cn.CotmNathanError)
    raises(lambda: cn.lz77(bytes([0x10, 9, 0, 0, 0, 1, 2]), 0), "LZ77 running past the data is refused", "past",
           cn.CotmNathanError)

    # ROM checks
    raises(lambda: cn.check_rom(b"\0" * 100), "a short file is refused", "8 MB", cn.CotmNathanError)
    fake = bytearray(cn.ROM_SIZE)
    fake[0xAC:0xB0] = b"AAME"
    raises(lambda: cn.check_rom(bytes(fake)), "another AAME ROM (a hack, a bad dump) is refused", "unmodified",
           cn.CotmNathanError)
    raises(lambda: cn.body_sprite(bytes(fake), lambda rel: b"", {}), "body_sprite refuses it too", "unmodified",
           cn.CotmNathanError)
    raises(lambda: cn.card_art(bytes(fake)), "card_art refuses it too", "unmodified", cn.CotmNathanError)
    made = cn.Library.__new__(cn.Library)         # a Library's ROM was checked when it was made: not checked again
    made.rom = bytes(fake)
    raises(lambda: cn.card_art(made), "card_art takes a Library as body_sprite does (its ROM is read, not re-checked); "
           "a zero table pointer is named", "card Mercury: graphics pointer at ROM 0x66CFEC is 0x00000000",
           cn.CotmNathanError)
    struct.pack_into("<I", fake, cn.CARD_GFX_TABLE, cn.BASE + 0x100)
    made.rom = bytes(fake)
    raises(lambda: cn.card_art(made), "a zero palette pointer is named too",
           "card Mercury: palette pointer at ROM 0x66D03C is 0x00000000", cn.CotmNathanError)
    struct.pack_into("<I", fake, cn.CARD_PALETTE_TABLE, cn.BASE + 0x200)
    made.rom = bytes(fake)
    raises(lambda: cn.card_art(made), "pointers into the ROM reach the LZ77 check", "no LZ77 data at 0x100",
           cn.CotmNathanError)
    fake[cn.CARD_GFX_TABLE:cn.CARD_GFX_TABLE + 4] = bytes(4)
    fake[cn.CARD_PALETTE_TABLE:cn.CARD_PALETTE_TABLE + 4] = bytes(4)
    renders_all_but_one = {sid: struct.pack("<2h", 900, 900) * 400 for sid in ca.SOUND_IDS[1:]}
    raises(lambda: ca.render_clips(bytes(fake), renders=renders_all_but_one),
           "render_clips checks the ROM (Dana's SHA-1) before rendering from it", "unmodified", ca.CotmAudioError)
    raises(lambda: ca.dss_sound_banks(b"", renders=renders_all_but_one), "dss_sound_banks too (a short ROM)", "8 MB",
           ca.CotmAudioError)
    raises(lambda: ca.render_clips(b"", ids=[102, 103], renders={sid: struct.pack("<2h", 900, 900) * 400
                                                                for sid in (102, 103, 999)}),
           "a render for a sound that is not in ids is refused", "not in ids: 999", ca.CotmAudioError)

    class NoRead:
        size = cn.ROM_SIZE

        def read_range(self, a, n):
            raise AssertionError("the ROM was read")
    one = {101: struct.pack("<2h", 900, 900) * 400}
    files1, _ = ca.dss_sound_banks(NoRead(), ids=(i for i in [101]), renders=one)
    check(len(files1) == 4, "dss_sound_banks: an opened ROM is not read when every sound comes from renders "
                            "(ids from a generator)")
    clips1 = ca.render_clips(None, ids=[101], renders=one)
    check(ca.wavebank("VX_NATHN", ((c["pcm"], c["frames"]) for c in clips1), 22050, 1) ==
          ca.wavebank("VX_NATHN", [(c["pcm"], c["frames"]) for c in clips1], 22050, 1) and
          ca.soundbank("VX_NATHN", "VX", (i for i in ca.SOUND_IDS)) == ca.soundbank("VX_NATHN", "VX"),
          "wavebank and soundbank take generators")
    raises(lambda: ca.soundbank("VX_NATHN", "VX", 101), "soundbank refuses a non-iterable ids", "must be a list",
           ca.CotmAudioError)
    raises(lambda: ca.wavebank("VX_NATHN", None, 22050, 1), "wavebank refuses clips=None", "must be a list",
           ca.CotmAudioError)

    def missing(rel):
        raise KeyError(rel)
    raises(lambda: cn._read_doc(missing, "opd/player/simon/p_simon.opd"), "a missing template is the one error type",
           "p_simon.opd", cn.CotmNathanError)

    # audio: Dana's bank layout and trim, on synthetic clips
    rnd = random.Random(11)
    clips, frames_list = [], []
    for k in range(len(DANA.IDS)):
        n = rnd.randint(3000, 9000)
        quiet = rnd.randint(0, 500)
        vals = [0] * (2 * quiet) + [rnd.randint(-3000, 3000) for _ in range(2 * (n - quiet - 300))] + [5, -7] * 300
        frames_list.append(vals)
    ours, dana = [], []
    for vals in frames_list:
        a, b = ca.trim_bounds(vals, 2, 48000)
        data = ca._big_endian(vals[2 * a:2 * b])
        ours.append((data, b - a))
        if np is not None:
            dd, df, da = DANA.pcm(np.array(vals, dtype=np.int16).reshape(-1, 2))
            dana.append((dd, df, da))
    if np is not None:
        check(all(o[0] == d[0] and o[1] == d[1] for o, d in zip(ours, dana)),
              "trim: the same frames as Dana's pcm() at 48 kHz (22 clips)")
    else:
        print("skip: numpy is not installed (Dana's pcm() needs it)")
    for name, prefix in ca.BANKS:
        xwb = ca.wavebank(name, ours, 48000, 2)
        xsb = ca.soundbank(name, prefix, ca.DANA_IDS)      # (Dana's own 22: his transcription knows only those)
        ca.verify(xsb, xwb, ca.DANA_IDS)
        dxwb, dxsb = DANA.wavebank(name, ours), DANA.soundbank(name, prefix)
        DANA.verify(dxsb, dxwb)
        check(xwb == dxwb and xsb == dxsb, "%s: wave and sound bank byte for byte as Dana's (48 kHz stereo; %d + %d bytes)"
              % (name, len(xwb), len(xsb)))
    mono = [(ca._big_endian(v[0::2][:2000]), 2000) for v in frames_list]
    xwb = ca.wavebank("VX_NATHN", mono, 22050, 1)
    ca.verify(ca.soundbank("VX_NATHN", "VX", ca.DANA_IDS), xwb, ca.DANA_IDS, channels=1)
    wb = xact.read_wavebank(xwb)
    check(len(wb.entries) == 22 and all(e.data == m[0] for e, m in zip(wb.entries, mono)),
          "a mono 22050 Hz bank in Dana's layout reads back with xact.read_wavebank")
    raises(lambda: ca.verify(ca.soundbank("VX_NATHN", "VX", ca.DANA_IDS), xwb, ca.DANA_IDS, channels=2), "verify catches a channel mismatch",
           "wave 0", ca.CotmAudioError)
    raises(lambda: ca.wavebank("VX_NATHN", [(b"\0" * 6, 2)], 22050, 1), "a clip whose size is not its frames is refused",
           "frames", ca.CotmAudioError)
    raises(lambda: ca.soundbank("VX_NATHN", "VX", [101, 101]), "a duplicated sound id is refused", "twice",
           ca.CotmAudioError)
    raises(lambda: ca.trim_bounds([0, 3, -5, 1], 2, 22050), "a silent clip is refused", "silent", ca.CotmAudioError)
    pcm = struct.pack("<8h", 100, 300, 200, 400, -100, -300, 7, 9)
    check(list(ca.convert(pcm, 22050, 1)) == [250, -96] and list(ca.convert(pcm, 44100, 2)) ==
          [100, 300, 200, 400, -100, -300, 7, 9] and list(ca.convert(pcm, 22050, 2)) == [150, 350, -47, -146],
          "convert: 2:1 box average, mono downmix, floor division")
    renders = {sid: struct.pack("<2h", 0, 0) * 50 + struct.pack("<2h", 2000, 1000) * 3000 for sid in ca.SOUND_IDS}
    files, rep = ca.dss_sound_banks(b"", renders=renders)
    check(sorted(files) == ["VXJ_NATHN.xsb", "VXJ_NATHN.xwb", "VX_NATHN.xsb", "VX_NATHN.xwb"] and
          files["VX_NATHN.xwb"][52:148] != files["VXJ_NATHN.xwb"][52:148] and
          files["VX_NATHN.xwb"][148:] == files["VXJ_NATHN.xwb"][148:] and rep["channels"] == 1 and
          all(c["frames"] == 1525 for c in rep["cues"]),
          "dss_sound_banks from given renders: two banks, same waves, different names (%d bytes of waves)"
          % rep["wave_bank_bytes"])
    tail = struct.unpack(">110h", xact.read_wavebank(files["VX_NATHN.xwb"]).entries[0].data[-220:])
    before = struct.unpack(">h", xact.read_wavebank(files["VX_NATHN.xwb"]).entries[0].data[-222:-220])[0]
    check(all(c["fade_frames"] == 110 for c in rep["cues"]) and before == 1500 and tail[-1] == 0 and
          list(tail) == [1500 * (109 - k) // 110 for k in range(110)],
          "a clip ending on sound fades linearly to 0 over its last 110 frames (5 ms at 22050 Hz): %d %d .. %d %d"
          % (before, tail[0], tail[-2], tail[-1]))
    s = array("h", [101, -101] * 3)
    check(ca.fade_out(s, 2, 400) == 2 and list(s) == [101, -101, 50, -50, 0, 0],
          "fade_out: (n - 1 - k) / n, rounded toward 0, both signs alike")
    s = array("h", [1000] * 5)
    check(ca.fade_out(s, 1, 22050) == 5 and list(s) == [800, 600, 400, 200, 0], "fade_out: a short clip fades whole")
    raises(lambda: ca.dss_sound_banks(b"", renders={sid: b"\0" * 4001 for sid in ca.SOUND_IDS}),
           "an odd-length render is the module's error, not ValueError", "whole 16-bit", ca.CotmAudioError)
    raises(lambda: ca.convert(b"\0" * 6, 22050, 1), "convert refuses a part frame", "whole 16-bit", ca.CotmAudioError)


# =========================================================================== ROM checks

def load_rom():
    if not os.path.isfile(COTM_ZIP):
        return None
    with zipfile.ZipFile(COTM_ZIP) as z:
        names = [n for n in z.namelist() if n.lower().endswith(".gba")]
        return z.read(names[0]) if names else None


def real_rom(tmp):
    rom = load_rom()
    if rom is None:
        print("skip: the Circle of the Moon (USA) zip is not here (%s)" % COTM_ZIP)
        return
    simon = os.path.join(SIMON_DATA, "opd", "player", "simon")
    if not all(os.path.isfile(os.path.join(simon, n)) for n in cn.SIMON_FILES):
        print("skip: Simon (8-bit)'s files are not in the dev game (%s)" % simon)
        return
    if not all(os.path.isfile(os.path.join(DIVE_KICK, n)) for n in cn.DIVE_KICK_FILES):
        print("skip: Dana's dive kick poses are not here (%s)" % DIVE_KICK)
        return
    read = ss.folder_reader(SIMON_DATA)
    for n in cn.SIMON_FILES:
        check(sha(read(cn.SIMON_FOLDER + n)) == cn.SIMON_SHA256[n], "input %s as recorded" % n)
    dive = {n: Path(DIVE_KICK, n).read_bytes() for n in cn.DIVE_KICK_FILES}
    check(all(sha(dive[n]) == cn.DIVE_KICK_SHA256[n] for n in dive), "Dana's dive kick poses as recorded")
    t0 = time.perf_counter()
    lib = cn.Library(rom)
    files, rep = cn.body_sprite(lib, read, dive)
    t1 = time.perf_counter()
    print("     body: %d frames, %d pages, %d palettes, %d images in %.2f s" %
          (rep["frames"], rep["pages"], rep["palettes"], rep["images"], t1 - t0))
    for n in sorted(files):
        print("     %-15s %6d bytes  sha256 %s" % (n, len(files[n]), sha(files[n])))
    check(cn.body_sprite(lib, read, dive) == (files, rep), "a second run gives the same bytes and report")
    for depth, levels in ((1, 64), (0, 256)):
        def deeper(rel, depth=depth):
            b = read(rel)
            return b[:0x1F] + bytes([depth]) + b[0x20:] if rel.endswith(".col") else b
        raises(lambda: cn.body_sprite(lib, deeper, dive), "a %d-level Simon palette file is refused before writing"
               % levels, "5-bit kind", cn.CotmNathanError)
    check(cn.card_art(lib) == cn.card_art(rom), "card_art from the Library as from the ROM")
    doc = ss.OpdDoc(files[cn.BODY_OPD])
    check(len(doc.anims) == 31 and doc.palette == "c_nath.col" and len(doc.frames) == rep["frames"],
          "p_nathan.opd: 31 slots, its own palette")
    if Image is None:
        print("skip: Pillow is not installed (the transcription needs it)")
    else:
        drom = DANA.Rom(rom)
        assets = Path(tmp) / "cotm"
        used = {int(cfg["source"]) for cfg in DANA.configuration(assets)["slots"].values() if cfg.get("family") != "effects"}
        DANA.sprites(drom, assets / "sprites", only=used | {6})
        effects, missing = DANA.effect_records(drom)
        check(effects == lib.records("effects") and not missing,
              "effect scan of the ROM as cotm_extract's (%d records)" % len(effects))
        DANA.sprites(drom, assets / "effects", effects, only={20})
        out = Path(tmp) / "nathan_rom"
        header, report, _cfg = DANA.build(rom, assets, Path(simon) / "p_simon.opd", Path(DIVE_KICK), out)
        DANA.fit_spin_main(out / "p_nathan.opd")
        t2 = time.perf_counter()
        dana = folder_files(out, (".opd", ".csr", ".col"))
        check(sorted(files) == sorted(dana) and all(files[n] == dana[n] for n in dana),
              "body sprite: every file byte for byte as Dana's build + clear_body (%s; transcription %.1f s)"
              % (", ".join(sorted(dana)), t2 - t1))
        check(rep["headers"]["nathan_tackle_assets.h"] == header, "nathan_tackle_assets.h text as Dana's")
        check(rep["animation_report"] == report, "the slot report as Dana's animation_report.json")
        cards = cn.card_art(rom)
        palettes = [[(0, 0, 0, 0)] * 16 for _ in range(256)]
        images = []

        def add(im):
            images.append(im)
            return len(images) - 1
        spec = DANA.card_prepare(palettes, rom, add)
        check(all(c["image"] == (64, 96, images[i].tobytes()) and c["palette"] == palettes[pal] and
                  c["palette_row"] == pal for c, (i, pal) in zip(cards, spec)),
              "Card Swap illustrations: 20 images and palette rows as Dana's prepare()")
    # audio from the ROM
    t3 = time.perf_counter()
    files, arep = ca.dss_sound_banks(rom)
    t4 = time.perf_counter()
    print("     sound banks (mono 22050 Hz) in %.1f s: %d bytes of waves, %.2f s of sound" %
          (t4 - t3, arep["wave_bank_bytes"], arep["seconds"]))
    for c in arep["cues"]:
        print("       %3d %-28s %6.3f s  peak %6s dBFS  rms %6s dBFS%s" %
              (c["id"], c["label"][:28], c["seconds"], c["peak_dbfs"], c["rms_dbfs"],
               "" if c.get("ended", True) else "  (cut at 10 s)"))
    check(all(c.get("ended", True) and not c.get("warnings") for c in arep["cues"]),
          "all %d sounds end within 10 s with no renderer warning" % len(ca.SOUND_IDS))
    check(all("audio_seconds" in c and "render_seconds" not in c and c["fade_frames"] == 110 for c in arep["cues"]),
          "the cues report audio_seconds (audio length; not gba_m4a's wall-clock render_seconds) and a 110-frame fade")
    for name, prefix in ca.BANKS:
        cues = ["%s_NAT_S%03d" % (prefix, sid) for sid in ca.SOUND_IDS]   # (every one with the game's distance block)
        cea.verify(files[name + ".xsb"], files[name + ".xwb"], cues, [ca.category(sid) for sid in ca.SOUND_IDS], ca.VOLUME, 1, True)
        wb = xact.read_wavebank(files[name + ".xwb"])
        check(len(wb.entries) == len(ca.SOUND_IDS),
              "%s.xwb: %d waves, read back by xact.read_wavebank" % (name, len(ca.SOUND_IDS)))
    check(arep["wave_bank_bytes"] < 2000000, "a bank's waves are well under Dana's 2.5 MB per bank")


def main():
    tmp = tempfile.mkdtemp(prefix="cotm_nathan_")
    try:
        synthetic(tmp)
        real_rom(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("\n%d failed" % len(FAILS) if FAILS else "\nall passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
