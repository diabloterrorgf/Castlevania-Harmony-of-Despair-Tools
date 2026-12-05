"""The CotM enemy readers and the Poison Worm's art (hodlib/cotm_gfx.py, hodlib/cotm_enemy_art.py), byte for byte
against Dana's own builders.

Dana's tools are never run (CVHDmods rule: read, never execute). DANA below is a line-for-line transcription of them,
from work/cvhdmods_dl/x/CVHDmods-main:
  core/tools/cotm_sprites.py            enemy_frames(), render() (the contact sheet left out)
  mods/catacombs/tools/poison_worm_art.py   _lz77, cotm_frames(), _pack(), build_module(), explosion_frames(),
                                        build_shot_sprite(), build_soul_sprite(), build_dictionary_picture()'s canvas
                                        (its DXT1 writer left out: ours writes the picture as Enemy Maker portraits)
  core/tools/hodsprite.py               read/write opd, csr, col (test_ooe_glyphs.DANA's transcription, reused)
The only other changes: paths are parameters (the ROM is passed in; nathan_paths.cotm_rom and hodpaths are not
used), and the ROM check can be left off for synthetic bytes. The transcription uses Pillow as Dana's tools do;
without it those comparisons are skipped. The converters themselves use neither.

  .venv/Scripts/python.exe -I tools/hodlib/test_cotm_enemy_art.py
Synthetic checks always; with the 8-bit DLC's Bat in the game in use (gamepaths.detect(), paths.json) and the
player's "Castlevania - Circle of the Moon (USA).zip" in the checkout's root, the ROM checks. Nothing is written but
a temp folder; the ROM and the game's files are only read.
"""
import copy
import hashlib
import os
import shutil
import struct
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
REPO = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
sys.path.insert(0, HERE)
from hodlib import cotm_enemy_art as ea, cotm_gfx as cg, gamepaths, sotn_sprites as ss  # noqa: E402

try:
    from PIL import Image
except ImportError:          # (the transcription needs Pillow, as Dana's tools do)
    Image = None
if Image is not None:
    from test_ooe_glyphs import DANA as HS  # noqa: E402  (hodsprite.py transcription)

COTM_ZIP = os.path.join(REPO, "Castlevania - Circle of the Moon (USA).zip")
FC_PACKAGE = "B7ED140B15B0633AF9A9CDC03BA3FCDCAE40188D58"
CONTENT_SUB = os.path.join("0000000000000000", gamepaths.TITLE_ID, "00000002")
FAILS = []


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def raises(fn, what, part=""):
    try:
        fn()
    except cg.CotmGfxError as e:
        check(part in str(e), "%s (%s)" % (what, e))
        return
    except Exception as e:  # noqa: BLE001
        check(False, "%s: raised %s: %s" % (what, type(e).__name__, e))
        return
    check(False, what + " (no error)")


def sha(b):
    return hashlib.sha256(b).hexdigest()


def idle_frame(rom, index, frames):   # (2026-12-05: animation 0's first step names a part index, not a frame:
    # cotm_sprites reads it as a frame number; ours maps it to the frame that starts at that part, cg.frame_of_part)
    script = struct.unpack_from("<I", rom, cg.SPRITE_TABLE + 12 * index)[0] - 0x08000000
    return cg.frame_of_part(frames, struct.unpack_from("<H", rom, script + 2)[0])


# =========================================================================== DANA (transcription, see the docstring)
class DANA:
    SHA1 = 'd661b01eb94186435723ac03344792c11c20c522'
    SIZES = [[(8, 8), (16, 16), (32, 32), (64, 64)], [(16, 8), (32, 8), (32, 16), (64, 32)],
             [(8, 16), (8, 32), (16, 32), (32, 64)]]
    ENEMY_INDEX = 50
    PAGE = 128
    B = 0x08000000

    # ------------------------------------------------------------ poison_worm_art.py
    @staticmethod
    def _lz77(rom, off):
        assert rom[off] == 0x10, 'not BIOS LZ77'
        size = int.from_bytes(rom[off + 1:off + 4], 'little')
        out = bytearray(); p = off + 4  # noqa: E702
        while len(out) < size:
            flags = rom[p]; p += 1  # noqa: E702
            for bit in range(8):
                if len(out) >= size: break  # noqa: E701
                if flags & (0x80 >> bit):
                    b1, b2 = rom[p], rom[p + 1]; p += 2  # noqa: E702
                    n = (b1 >> 4) + 3; d = ((b1 & 15) << 8 | b2) + 1  # noqa: E702
                    for _ in range(n): out.append(out[-d])  # noqa: E701
                else:
                    out.append(rom[p]); p += 1  # noqa: E702
        return bytes(out)

    @staticmethod
    def cotm_frames(rom, check_sha=True):
        if check_sha:
            assert hashlib.sha1(rom).hexdigest() == DANA.SHA1, 'needs the unmodified USA CotM ROM'
        pal_p, lz_p, _, _ = struct.unpack_from('<IIII', rom, 0xCDAA8 + DANA.ENEMY_INDEX * 16)
        script_p, parts_p, _ = struct.unpack_from('<III', rom, 0xCD400 + DANA.ENEMY_INDEX * 12)
        pal_p, lz_p, script_p, parts_p = (v - 0x08000000 for v in (pal_p, lz_p, script_p, parts_p))
        tiles = DANA._lz77(rom, lz_p)
        palette = [tuple((v >> s) & 31 for s in (0, 5, 10)) + (0,) for v in struct.unpack_from('<16H', rom, pal_p)]
        frames = []
        q = parts_p
        while q < script_p:
            x, y, t, fl = struct.unpack_from('<hhHH', rom, q); q += 8  # noqa: E702
            assert fl & 1, 'worm frames are single-part'
            w, h = DANA.SIZES[(fl >> 14) & 3][(fl >> 6) & 3]
            px = []
            for yy in range(h):
                for xx in range(w):
                    off = ((t & 0x3FF) + (yy // 8) * (w // 8) + xx // 8) * 32 + (yy % 8) * 4 + (xx % 8) // 2
                    px.append((tiles[off] >> (4 * (xx % 2))) & 15)
            if fl & 0x10: px = [px[r * w + (w - 1 - c)] for r in range(h) for c in range(w)]  # noqa: E701
            if fl & 0x20: px = [px[(h - 1 - r) * w + c] for r in range(h) for c in range(w)]  # noqa: E701
            frames.append((x, y, w, h, px))
        assert len(frames) == 20, f'expected 20 worm frames, found {len(frames)}'
        return frames, palette

    @staticmethod
    def _pack(frames):
        PAGE = DANA.PAGE
        page = [0] * (PAGE * PAGE)
        spots, x, y, row_h = [], 0, 0, 0
        for fx, fy, w, h, px in frames:
            if x + w > PAGE: x, y, row_h = 0, y + row_h, 0  # noqa: E701
            assert y + h <= PAGE, 'worm frames do not fit one page'
            for r in range(h):
                page[(y + r) * PAGE + x:(y + r) * PAGE + x + w] = px[r * w:(r + 1) * w]
            spots.append((x, y)); x += w; row_h = max(row_h, h)  # noqa: E702
        return page, spots

    CHILD_DROP = 8
    MODULE_ANIMS = [[(0, 8), (1, 8), (2, 8), (3, 8)],
                    [(4, 4), (5, 4), (6, 4), (7, 4), (6, 4), (5, 4)],
                    [(8, 8), (9, 8), (10, 8), (11, 8)],
                    [(12, 6), (13, 6)], [(14, 6), (15, 6)],
                    [(16, 6), (17, 6)], [(18, 6), (19, 6)]]

    @staticmethod
    def build_module(rom, template_dir, out_dir, stem, child_drop=None, check_sha=True):
        hs = HS
        PAGE = DANA.PAGE
        template_dir, out_dir = Path(template_dir), Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        frames, palette = DANA.cotm_frames(rom, check_sha)
        page, spots = DANA._pack(frames)
        header, _ = hs.read_col(template_dir / 'c_FCbat.col')
        assert hs.col_depth(header) == 31, 'expected a 5-bit palette file'
        hs.write_col(out_dir / f'c_{stem}.col', header, [palette] * 256)
        csr_header, w, h, _, extra = hs.read_csr(template_dir / 'f_FCbat.csr')
        assert (w, h) == (PAGE, PAGE) and hs.csr_bits(csr_header) == 4
        hs.write_csr(out_dir / f'f_{stem}.csr', csr_header, PAGE, PAGE, page, extra)
        sp = hs.read_opd(template_dir / 'p_FCbat.opd')
        sp.textures[0].name = f'f_{stem}.csr'
        sp.palette = f'c_{stem}.col'
        head, part0 = sp.frames[0].head, sp.frames[0].parts[0]
        sp.frames = []
        for k, ((fx, fy, fw, fh, _), (gx, gy)) in enumerate(zip(frames, spots)):
            if 4 <= k <= 11:
                fy += DANA.CHILD_DROP if child_drop is None else child_drop
            part = copy.deepcopy(part0)
            part.x, part.y, part.page, part.gx, part.gy, part.w, part.h, part.flags = fx, fy, 0, gx, gy, fw, fh, 0
            sp.frames.append(hs.Frame(head=head, hitboxes=[(fx + 2, fy + 1, max(fw - 4, 2), max(fh - 2, 2))],
                                      parts=[part]))
        template_anim = sp.anims[1]
        tail = template_anim.steps[0][2]
        sp.anims = [hs.Anim(head=(sp.anims[k].head if k < len(sp.anims) else template_anim.head),
                            steps=[[f, t, tail] for f, t in steps]) for k, steps in enumerate(DANA.MODULE_ANIMS)]
        hs.write_opd(out_dir / f'p_{stem}.opd', sp)
        return [f'p_{stem}.opd', f'c_{stem}.col', f'f_{stem}.csr']

    SHOT_ANIMS = 0x80
    SHOT_DEATH_ANIM = 0x71
    SHOT_FALL_ANIM = 0x70
    SHOT_DEBRIS_ANIMS = (0x60, 0x61, 0x62, 0x63)
    SHOT_EXPLOSION_ANIM = 0x64
    SHOT_DROP = 16
    SHOT_STEM = 'Cw050'
    EXPLOSION_PARTS, EXPLOSION_SCRIPT = 0x453FA0, 0x4545A8
    EXPLOSION_TILES, EXPLOSION_TILES_SIZE = 0x4548A4, 0xDE0 * 2
    EXPLOSION_PALETTE = 0x453F00
    EXPLOSION_STEPS = [(0, 4), (1, 4), (2, 6), (4, 6), (5, 6), (6, 6)]

    @staticmethod
    def explosion_frames(rom):
        SIZES = DANA.SIZES
        tiles = rom[DANA.EXPLOSION_TILES:DANA.EXPLOSION_TILES + DANA.EXPLOSION_TILES_SIZE]
        palette = [tuple((v >> s) & 31 for s in (0, 5, 10)) + (0,)
                   for v in struct.unpack_from('<16H', rom, DANA.EXPLOSION_PALETTE)]
        sheet, cur, q = [], [], DANA.EXPLOSION_PARTS
        while q < DANA.EXPLOSION_SCRIPT:
            cur.append(struct.unpack_from('<hhHH', rom, q)); q += 8  # noqa: E702
            if cur[-1][3] & 1:
                sheet.append(cur); cur = []  # noqa: E702
        out = []
        for index, _ in DANA.EXPLOSION_STEPS:
            parts = []
            for x, y, t, fl in sheet[index]:
                w, h = SIZES[(fl >> 14) & 3][(fl >> 6) & 3]
                px = []
                for yy in range(h):
                    for xx in range(w):
                        off = ((t & 0x3FF) - 768 + (yy // 8) * (w // 8) + xx // 8) * 32 + (yy % 8) * 4 + (xx % 8) // 2
                        px.append((tiles[off] >> (4 * (xx % 2))) & 15)
                if fl & 0x10: px = [px[r * w + (w - 1 - c)] for r in range(h) for c in range(w)]  # noqa: E701
                if fl & 0x20: px = [px[(h - 1 - r) * w + c] for r in range(h) for c in range(w)]  # noqa: E701
                parts.append((x, y, w, h, px))
            x0 = min(p[0] for p in parts); y0 = min(p[1] for p in parts)  # noqa: E702
            x1 = max(p[0] + p[2] for p in parts); y1 = max(p[1] + p[3] for p in parts)  # noqa: E702
            w, h = x1 - x0, y1 - y0
            img = [0] * (w * h)
            for x, y, pw, ph, px in reversed(parts):
                for r in range(ph):
                    for c in range(pw):
                        v = px[r * pw + c]
                        if v: img[(y - y0 + r) * w + x - x0 + c] = v  # noqa: E701
            out.append((x0, y0, w, h, img))
        return out, palette

    @staticmethod
    def build_shot_sprite(rom, template_dir, out_dir, stem, name, check_sha=True):
        hs = HS
        out_dir = Path(out_dir)
        with tempfile.TemporaryDirectory() as tmp:
            DANA.build_module(rom, template_dir, Path(tmp), stem, child_drop=DANA.SHOT_DROP, check_sha=check_sha)
            sp = hs.read_opd(Path(tmp) / f'p_{stem}.opd')
            worm, palette = DANA.cotm_frames(rom, check_sha)
            boom, boom_palette = DANA.explosion_frames(rom)
            page, spots = DANA._pack(worm + boom)
            csr_header, w, h, _, extra = hs.read_csr(Path(tmp) / f'f_{stem}.csr')
            col_header, _ = hs.read_col(Path(tmp) / f'c_{stem}.col')
            out_dir.mkdir(parents=True, exist_ok=True)
            hs.write_csr(out_dir / f'f_{DANA.SHOT_STEM}.csr', csr_header, w, h, page, extra)
            hs.write_col(out_dir / f'c_{DANA.SHOT_STEM}.col', col_header, [palette, boom_palette] + [palette] * 254)
            sp.textures[0].name = f'f_{DANA.SHOT_STEM}.csr'
            sp.palette = f'c_{DANA.SHOT_STEM}.col'
            head, part0 = sp.frames[0].head, sp.frames[0].parts[0]
            first = len(sp.frames)
            for (fx, fy, fw, fh, _), (gx, gy) in zip(boom, spots[len(worm):]):
                part = copy.deepcopy(part0)
                part.x, part.y, part.page, part.gx, part.gy, part.w, part.h, part.flags = \
                    fx, fy, 0, gx, gy, fw, fh, 1 << 8
                sp.frames.append(hs.Frame(head=head, hitboxes=[], parts=[part]))
            template = sp.anims[2]
            tail = template.steps[0][2]
            crawl = [[f, t, tail] for f, t in DANA.MODULE_ANIMS[2]]
            pick = {DANA.SHOT_DEATH_ANIM: [[f, t, tail] for f, t in DANA.MODULE_ANIMS[3]],
                    DANA.SHOT_FALL_ANIM: [[f, t, tail] for f, t in DANA.MODULE_ANIMS[1]],
                    DANA.SHOT_EXPLOSION_ANIM: [[first + k, t, tail] for k, (_, t) in enumerate(DANA.EXPLOSION_STEPS)]}
            for k, anim in enumerate(DANA.SHOT_DEBRIS_ANIMS):
                pick[anim] = [[f, t, tail] for f, t in DANA.MODULE_ANIMS[3 + k]]
            for frame in sp.frames[12:20]:
                frame.hitboxes = []
            sp.anims = [hs.Anim(head=template.head, steps=[list(s) for s in pick.get(k, crawl)])
                        for k in range(DANA.SHOT_ANIMS)]
            hs.write_opd(out_dir / name, sp)
        return [name, f'f_{DANA.SHOT_STEM}.csr', f'c_{DANA.SHOT_STEM}.col']

    @staticmethod
    def build_soul_sprite(rom, template_dir, out_dir, stem, name, check_sha=True):
        with tempfile.TemporaryDirectory() as tmp:
            written = DANA._build_soul_sprite(rom, template_dir, Path(tmp), stem, name, check_sha)
            Path(out_dir).mkdir(parents=True, exist_ok=True)
            (Path(out_dir) / name).write_bytes((Path(tmp) / name).read_bytes())
        return written

    @staticmethod
    def _build_soul_sprite(rom, template_dir, out_dir, stem, name, check_sha=True):
        hs = HS
        DANA.build_module(rom, template_dir, out_dir, stem, child_drop=0, check_sha=check_sha)
        sp = hs.read_opd(Path(out_dir) / f'p_{stem}.opd')
        crawl = DANA.MODULE_ANIMS[2]
        for anim in sp.anims:
            tail = anim.steps[0][2]
            anim.steps = [[f, t, tail] for f, t in crawl]
        hs.write_opd(Path(out_dir) / name, sp)
        return name

    DICT_W, DICT_H = 384, 272
    DICT_SCALE = 3

    @staticmethod
    def dictionary_canvas(rom, check_sha=True):
        """build_dictionary_picture up to write_dictionary_dds (the canvas it encodes)."""
        frames, palette = DANA.cotm_frames(rom, check_sha)
        rgb8 = [tuple(v * 255 // 31 for v in c[:3]) for c in palette]
        canvas = Image.new('RGBA', (DANA.DICT_W, DANA.DICT_H), (0, 0, 0, 0))
        S = DANA.DICT_SCALE

        def put(frame, x, y):
            fx, fy, w, h, px = frames[frame]
            im = Image.new('RGBA', (w, h), (0, 0, 0, 0))
            im.putdata([(*rgb8[v], 255) if v else (0, 0, 0, 0) for v in px])
            im = im.resize((w * S, h * S), Image.NEAREST)
            canvas.alpha_composite(im, ((x + fx) * S, (y + fy) * S))
        cx = DANA.DICT_W // (2 * S)
        put(0, cx, 14)
        put(5, cx - 18, 52)
        put(9, cx + 14, 76)
        return canvas

    # ------------------------------------------------------------ cotm_sprites.py
    @staticmethod
    def enemy_frames(rom, index):
        B = DANA.B
        pal_p, lz_p, _, _ = struct.unpack_from('<4I', rom, 0xCDAA8 + index * 16)
        script_p, parts_p, _ = struct.unpack_from('<3I', rom, 0xCD400 + index * 12)
        tiles = DANA._lz77(rom, lz_p - B)
        frames, cur, q = [], [], parts_p - B
        end = script_p - B if script_p > parts_p else q + 0x4000
        while q + 8 <= end:
            x, y, t, fl = struct.unpack_from('<hhHH', rom, q); q += 8  # noqa: E702
            shape, size = (fl >> 14) & 3, (fl >> 6) & 3
            if shape == 3:
                break
            w, h = DANA.SIZES[shape][size]
            cur.append((x, y, w, h, bool(fl & 0x10), bool(fl & 0x20), t >> 12, t & 0x3FF))
            if fl & 1:
                frames.append(cur); cur = []  # noqa: E702
        banks = sorted({p[6] for f in frames for p in f})
        palettes = {}
        for k, bank in enumerate(banks):
            off = pal_p - B + 32 * (bank - banks[0])
            palettes[bank] = [tuple(((v >> s) & 31) * 255 // 31 for s in (0, 5, 10))
                              for v in struct.unpack_from('<16H', rom, off)]
        _, idle = struct.unpack_from('<HH', rom, script_p - B)
        return frames, palettes, tiles, (idle if idle < len(frames) else 0)

    @staticmethod
    def render(rom, index, frame=None):
        frames, palettes, tiles, idle = DANA.enemy_frames(rom, index)
        f = frames[idle if frame is None else frame]
        x0 = min(p[0] for p in f); y0 = min(p[1] for p in f)  # noqa: E702
        x1 = max(p[0] + p[2] for p in f); y1 = max(p[1] + p[3] for p in f)  # noqa: E702
        img = Image.new('RGBA', (x1 - x0, y1 - y0), (0, 0, 0, 0))
        for x, y, w, h, fx, fy, bank, tile in reversed(f):
            pal = palettes[bank]
            part = Image.new('RGBA', (w, h), (0, 0, 0, 0))
            px = []
            for yy in range(h):
                for xx in range(w):
                    off = (tile + (yy // 8) * (w // 8) + xx // 8) * 32 + (yy % 8) * 4 + (xx % 8) // 2
                    v = (tiles[off] >> (4 * (xx % 2))) & 15 if off < len(tiles) else 0
                    px.append((*pal[v], 255) if v else (0, 0, 0, 0))
            part.putdata(px)
            if fx: part = part.transpose(Image.Transpose.FLIP_LEFT_RIGHT)  # noqa: E701
            if fy: part = part.transpose(Image.Transpose.FLIP_TOP_BOTTOM)  # noqa: E701
            img.alpha_composite(part, (x - x0, y - y0))
        return img, (-x0, -y0)


# =========================================================================== helpers

def files_in(folder):
    return {p.name: p.read_bytes() for p in Path(folder).iterdir() if p.is_file()}


def dana_all(rom, template_dir, out, check_sha=True):
    """Dana's chain as poison_worm_module / _shot / _soul call it: everything into one enemy folder."""
    DANA.build_module(rom, template_dir, out, "Cm050", check_sha=check_sha)
    DANA.build_shot_sprite(rom, template_dir, out, "Cm050", "p_Cm050w.opd", check_sha=check_sha)
    DANA.build_soul_sprite(rom, template_dir, out, "Cm050", "p_Cm050s.opd", check_sha=check_sha)
    return files_in(out)


def ours_all(rom, read, checked=True):
    """Our files for the same chain; checked=False uses the internals (synthetic ROMs fail the SHA-1 check)."""
    if checked:
        return ea.build(rom, read)
    tpl = ea._Template(read)
    frames, palette = ea._worm_frames(rom)
    boom, boom_palette = ea._explosion_frames(rom)
    files = {}
    files.update(ea._body_files(tpl, frames, palette, ea.STEM))
    files.update(ea._shot_files(tpl, frames, palette, boom, boom_palette, ea.STEM, ea.SHOT_STEM))
    files.update(ea._soul_files(tpl, frames, ea.STEM))
    return {"sprites": files, "canvas": ea._canvas(frames, palette)}


def lz77_literal(data):
    """BIOS LZ77 with literal runs only (8 per flag byte)."""
    out = bytearray(b"\x10" + len(data).to_bytes(3, "little"))
    for i in range(0, len(data), 8):
        out.append(0)
        out += data[i:i + 8]
    return bytes(out)


def lz77_with_refs(data):
    """A simple greedy BIOS LZ77 coder (references up to 4096 back, 3..18 bytes), to test back-references."""
    out = bytearray(b"\x10" + len(data).to_bytes(3, "little"))
    i = 0
    while i < len(data):
        flag_at = len(out)
        out.append(0)
        for bit in range(8):
            if i >= len(data):
                break
            best = (0, 0)
            for d in range(1, min(i, 4096) + 1):
                n = 0
                while n < 18 and i + n < len(data) and data[i + n - d] == data[i + n]:
                    n += 1
                if n > best[0]:
                    best = (n, d)
            if best[0] >= 3:
                n, d = best
                out[flag_at] |= 0x80 >> bit
                out += bytes((((n - 3) << 4) | ((d - 1) >> 8), (d - 1) & 0xFF))
                i += n
            else:
                out.append(data[i])
                i += 1
    return bytes(out)


def flags_for(w, h, end=True, fx=False, fy=False):
    for shape in range(3):
        for size in range(4):
            if cg.SIZES[shape][size] == (w, h):
                return (shape << 14) | (size << 6) | (0x10 if fx else 0) | (0x20 if fy else 0) | (1 if end else 0)
    raise ValueError((w, h))


WORM_SIZES = [(32, 16)] * 4 + [(8, 32)] * 4 + [(32, 8)] * 4 + [(8, 8)] * 8


def synthetic_rom(frames=WORM_SIZES, refs=True, seed=7):
    """An 8 MB ROM-shaped bytes with enemy 50 laid out as the worm (20 single-part frames, LZ77 tiles), a second
    multi-part enemy (index 3, two banks) and an effects sheet at Dana's explosion offsets."""
    import random
    rnd = random.Random(seed)
    rom = bytearray(cg.ROM_SIZE)
    rom[0xAC:0xB0] = b"AAME"
    # enemy 50: palette, tiles, parts, script
    pal, lz, parts, script = 0x200000, 0x201000, 0x210000, 0x210000 + 8 * len(frames)
    for i in range(16):
        struct.pack_into("<H", rom, pal + 2 * i, rnd.randrange(0x8000))
    ntiles = sum(w * h // 64 for w, h in frames)
    tiles = bytes(rnd.randrange(256) if rnd.random() < 0.7 else 0 for _ in range(ntiles * 32))
    tiles = tiles[:64] * 3 + tiles[192:]          # (repeats, so the reference coder finds some)
    blob = lz77_with_refs(tiles) if refs else lz77_literal(tiles)
    rom[lz:lz + len(blob)] = blob
    t = 0
    for k, (w, h) in enumerate(frames):
        struct.pack_into("<hhHH", rom, parts + 8 * k, rnd.randrange(-20, 4), rnd.randrange(-20, 4), t,
                         flags_for(w, h, True, fx=k % 3 == 1, fy=k % 5 == 2))
        t += w * h // 64
    struct.pack_into("<HH", rom, script, 8, 0)
    struct.pack_into("<HH", rom, script + 4, 0x8000, 0)
    struct.pack_into("<4I", rom, cg.GFX_TABLE + 16 * 50, cg.BASE + pal, cg.BASE + lz, 0, 0)
    struct.pack_into("<3I", rom, cg.SPRITE_TABLE + 12 * 50, cg.BASE + script, cg.BASE + parts, 0)
    # enemy 3: two frames of two parts, banks 5 and 6; parts after the script (scan rule), shape-3 end
    pal3, lz3, script3, parts3 = 0x220000, 0x221000, 0x230000, 0x230100
    for i in range(32):
        struct.pack_into("<H", rom, pal3 + 2 * i, rnd.randrange(0x8000))
    t3 = bytes(rnd.randrange(256) for _ in range(12 * 32))
    blob = lz77_literal(t3)
    rom[lz3:lz3 + len(blob)] = blob
    recs = [(-8, -16, (5 << 12) | 0, flags_for(16, 16, False)), (0, 0, (6 << 12) | 4, flags_for(16, 8, True, fx=True)),
            (-4, -4, (6 << 12) | 6, flags_for(8, 16, False, fy=True)), (2, 2, (5 << 12) | 10, flags_for(16, 8, True))]
    for k, r in enumerate(recs):
        struct.pack_into("<hhHH", rom, parts3 + 8 * k, *r)
    struct.pack_into("<hhHH", rom, parts3 + 32, 0, 0, 0, 0xC000)       # shape 3: the end
    struct.pack_into("<HH", rom, script3, 4, 1)
    struct.pack_into("<4I", rom, cg.GFX_TABLE + 16 * 3, cg.BASE + pal3, cg.BASE + lz3, 0, 0)
    struct.pack_into("<3I", rom, cg.SPRITE_TABLE + 12 * 3, cg.BASE + script3, cg.BASE + parts3, 0)
    # the effects sheet: 7 frames used (0-6), then single-part frames to the script
    for i in range(16):
        struct.pack_into("<H", rom, ea.EXPLOSION_PALETTE + 2 * i, rnd.randrange(0x8000))
    for i in range(ea.EXPLOSION_TILES_SIZE):
        rom[ea.EXPLOSION_TILES + i] = rnd.randrange(256)
    q, tile = ea.EXPLOSION_PARTS, 768
    for f in range(7):
        n = 1 + f % 3
        for k in range(n):
            struct.pack_into("<hhHH", rom, q, rnd.randrange(-16, 8), rnd.randrange(-16, 8), (3 << 12) | tile,
                             flags_for(16, 16, k == n - 1, fx=k == 1, fy=f == 4))
            q += 8
            tile += 4
    while q < ea.EXPLOSION_SCRIPT:
        struct.pack_into("<hhHH", rom, q, 0, 0, 768, flags_for(8, 8, True))
        q += 8
    return rom


def template_from(folder):
    names = ea.TEMPLATE_FILES
    return {ea.TEMPLATE_FOLDER + n: (Path(folder) / n).read_bytes() for n in names}


def reader(files):
    def read(rel):
        if rel not in files:
            raise ss.SotnSpriteError("%s is not in the game's data folder" % rel)
        return files[rel]
    return read


def fake_template():
    """A Bat-shaped template made from nothing (for the synthetic checks without a game): a 5-bit COL, a 128x128
    4-bit page and an OPD of 4 frames and 2 animations."""
    col = bytearray(0x20 + 4096 * 4)
    col[0x1F] = 2
    csr = bytearray(ss.CSR_HEADER + 128 * 128 // 2)
    struct.pack_into(">HH", csr, 0x20, 128, 128)
    tex = bytearray(16)
    struct.pack_into(">H", tex, 0, 1)
    tex += ss.texture_entry("f_FCbat.csr")[:33] + struct.pack(">HHB", 128, 128, 1)
    tex[16 + 13:16 + 17] = b"\x17\x1e\xa8\x80"                       # (garbage after the name, as the real one)
    fr = bytearray(16)
    struct.pack_into(">H", fr, 0, 4)
    for k in range(4):
        head = bytes(range(40, 85))
        fr += ss.frame_record(head, [(1, 2, 3, 4)], [(-8, -2, 0, 16 * k, 0, 16, 16, 0, b"TAIL%02d" % k)])
    an = bytearray(16)
    struct.pack_into(">H", an, 0, 2)
    an += ss.anim_record(b"A" * 39, [(0, 8, b"t" * 17)])
    an += ss.anim_record(b"B" * 39, [(1, 4, b"u" * 17), (2, 4, b"v" * 17), (3, 4, b"w" * 17)])
    pal_block = bytearray(232)
    pal_block[5] = 11
    pal_block[6:17] = b"c_FCbat.col"
    sections = [b"I" * 24, bytes(pal_block), bytes(tex), bytes(fr), bytes(an)]
    head = bytearray(0x24 + 5 * 8 + 4)
    head[0:2] = b"\x03t"
    struct.pack_into(">H", head, 0x18, 5)
    out = bytearray(head)
    table = []
    for s in sections:
        table.append((len(out), len(s)))
        out += s
    struct.pack_into(">I", out, 0x20, len(out))
    for i, (o, n) in enumerate(table):
        struct.pack_into(">II", out, 0x24 + 8 * i, o, n)
    return {ea.TEMPLATE_FOLDER + "p_FCbat.opd": bytes(out), ea.TEMPLATE_FOLDER + "c_FCbat.col": bytes(col),
            ea.TEMPLATE_FOLDER + "f_FCbat.csr": bytes(csr)}


def write_template(files, folder):
    os.makedirs(folder, exist_ok=True)
    for rel, b in files.items():
        Path(folder, rel.rsplit("/", 1)[1]).write_bytes(b)
    return folder


def compare(dana, ours, what):
    same = sorted(dana) == sorted(ours) and all(dana[n] == ours[n] for n in dana)
    check(same, "%s: %d files byte for byte as Dana's (%s)" % (what, len(dana), ", ".join(sorted(dana))))
    if not same:
        for n in sorted(set(dana) | set(ours)):
            a, b = dana.get(n), ours.get(n)
            if a != b:
                at = next((i for i in range(min(len(a or b""), len(b or b""))) if a[i] != b[i]), None)
                print("       %s: dana %s, ours %s, first difference at %s" %
                      (n, len(a) if a else None, len(b) if b else None, at))


# =========================================================================== synthetic

def synthetic(tmp):
    print("-- synthetic")
    rom = bytes(synthetic_rom())
    # lz77 (literal and back-reference coding) against Dana's
    for coder in (lz77_literal, lz77_with_refs):
        data = bytes((i * 7) % 13 for i in range(700)) + bytes(range(256))
        blob = coder(data)
        check(cg.lz77(blob, 0) == data == DANA._lz77(blob, 0)[:len(data)], "lz77 (%s) as Dana's" % coder.__name__)
    raises(lambda: cg.lz77(b"\x11\x00\x00\x00", 0), "lz77: not type 0x10", "no LZ77")
    raises(lambda: cg.lz77(b"\x10\x04\x00\x00\x80\x00\x05", 0), "lz77: a reference before the start", "before")
    raises(lambda: cg.lz77(b"\x10\x09\x00\x00\x00abc", 0), "lz77: data past the end", "runs past")
    raises(lambda: cg.lz77(b"\x10\x00\x00\x20", 0), "lz77: too large", "too large")
    # the ROM checks
    raises(lambda: cg.check_rom(b"x" * 100), "check_rom: wrong size", "8 MB")
    raises(lambda: cg.check_rom(bytes(cg.ROM_SIZE)), "check_rom: wrong game code", "game code")
    raises(lambda: cg.check_rom(rom), "check_rom: a changed ROM (SHA-1)", "SHA-1")
    raises(lambda: cg.check_rom("rom"), "check_rom: not bytes", "must be bytes")

    class Opened:
        size = cg.ROM_SIZE

        def read_range(self, o, n):
            return rom[o:o + n]
    check(cg.rom_bytes(Opened()) == rom, "rom_bytes reads an opened GBA ROM (read_range)")
    raises(lambda: ea.build(rom, reader({})), "build: a changed ROM is refused", "SHA-1")
    # the general reader against cotm_sprites (enemy 3: two banks, flips, parts after the script, shape-3 end)
    if Image is not None:
        for index in (3, 50):
            sp = cg.enemy_sprite(rom, index)
            frames, palettes, tiles, idle = DANA.enemy_frames(rom, index)
            check([[(p.x, p.y, p.w, p.h, p.flip_x, p.flip_y, p.bank, p.tile) for p in f] for f in sp.frames] == frames
                  and sp.idle == idle_frame(rom, index, frames) and {b: [cg.rgb8(c) for c in v] for b, v in sp.palettes.items()} == palettes
                  and sp.tiles == tiles, "enemy %d: frames, banks, palettes, idle frame as cotm_sprites" % index)
            for f in range(len(frames)):
                (w, h, px), origin = cg.render_rgba(sp, f)
                img, dorigin = DANA.render(rom, index, f)
                check((w, h) == img.size and px == img.tobytes() and origin == dorigin,
                      "enemy %d frame %d: rendered as cotm_sprites.render" % (index, f))
    sp3 = cg.enemy_sprite(rom, 3)
    check(sp3.banks() == [5, 6] and len(sp3.frames) == 2 and sp3.offsets["parts"] > sp3.offsets["script"],
          "enemy 3: banks 5 and 6, its parts read past its script up to the shape-3 record")
    raises(lambda: cg.enemy_sprite(rom, 300), "enemy_sprite: index out of range", "no enemy index")
    raises(lambda: cg.enemy_sprite(rom, 4), "enemy_sprite: a null pointer", "not into the ROM")
    raises(lambda: cg.read_parts(rom, 0x230100, 0x230100 + 48), "read_parts: shape 3 refused unless it ends a block",
           "shape 3")
    raises(lambda: cg.part_pixels(b"\0" * 32, 0, 16, 16), "part_pixels: past the tiles", "past the end")
    check(cg.part_pixels(b"\x21" * 32, 0, 8, 16, missing=0)[64:] == bytes(64), "part_pixels: missing pixels as 0")
    check(cg.script_steps(rom, 0x210000 + 8 * 20) == [(8, 0)], "script_steps: up to the 0x8000 word")
    raises(lambda: cg.row_pack([(64, 64)] * 5), "row_pack: frames that do not fit one page", "do not fit")
    raises(lambda: cg.row_pack([(200, 8)]), "row_pack: a piece wider than the page", "does not fit")
    raises(lambda: cg.Canvas(8, 8).paste(1, 1, b"\1", [(0, 0, 0)] * 2, -1, 0), "Canvas: left of the picture",
           "left of")
    raises(lambda: cg.compose([]), "compose: an empty frame", "empty")

    # the worm chain on the synthetic ROM, with a made-up template and (if installed) the real one
    templates = [("made-up template", fake_template())]
    real_dir = find_template_dir()
    if real_dir:
        templates.append(("the player's Bat", template_from(real_dir)))
    for what, tfiles in templates:
        tdir = write_template(tfiles, os.path.join(tmp, "tpl_" + str(len(what))))
        ours = ours_all(rom, reader(tfiles), checked=False)
        if Image is not None:
            dana = dana_all(rom, tdir, os.path.join(tmp, "dana_syn_" + str(len(what))), check_sha=False)
            compare(dana, ours["sprites"], "synthetic ROM, " + what)
            canvas = DANA.dictionary_canvas(rom, check_sha=False)
            check(ours["canvas"] == (384, 272, canvas.tobytes()), "synthetic ROM, %s: Compendium canvas as Dana's" % what)
    # each frame and animation where Dana puts it (read back)
    tfiles = templates[-1][1]
    ours = ours_all(rom, reader(tfiles), checked=False)["sprites"]
    body = ss.OpdDoc(ours["p_Cm050.opd"])
    shot = ss.OpdDoc(ours["p_Cm050w.opd"])
    soul = ss.OpdDoc(ours["p_Cm050s.opd"])
    check(len(body.frames) == 20 and len(body.anims) == 7 and body.palette == "c_Cm050.col" and
          body.texture_names() == ["f_Cm050.csr"], "body: 20 frames, 7 animations, its own page and palette")
    check(len(shot.frames) == 26 and len(shot.anims) == 128 and shot.palette == "c_Cw050.col" and
          shot.texture_names() == ["f_Cw050.csr"], "shot: 26 frames (worm + explosion), 128 animations, f/c_Cw050")
    check(len(soul.frames) == 20 and soul.palette == "c_Cm050.col" and soul.texture_names() == ["f_Cm050.csr"] and
          all([s[:2] for s in ss.anim_steps(a)] == [(8, 8), (9, 8), (10, 8), (11, 8)] for a in soul.anims),
          "soul: the body's page and palette, every animation the crawl")
    by, sy, uy = (doc.frame_parts(5)[0][1] for doc in (body, shot, soul))
    check(by - uy == ea.CHILD_DROP and sy - uy == ea.SHOT_DROP and body.frame_parts(0)[0][1] == soul.frame_parts(0)[0][1],
          "small-worm frames %d px lower in the body, %d in the shot, unshifted in the soul" % (ea.CHILD_DROP,
                                                                                             ea.SHOT_DROP))
    steps = [[s[0] for s in ss.anim_steps(a)] for a in shot.anims]
    check(steps[0x64] == list(range(20, 26)) and steps[0x70] == [4, 5, 6, 7, 6, 5] and steps[0x71] == [12, 13] and
          steps[0x63] == [18, 19] and steps[0] == [8, 9, 10, 11] and
          all(shot.frame_parts(f)[0][7] == 0x100 for f in range(20, 26)),
          "shot: explosion 0x64 on palette 1, falling 0x70, death 0x71, debris 0x60-0x63, the crawl elsewhere")
    check(all(struct.unpack_from(">H", shot.frames[f], 39)[0] == 0 for f in range(12, 26)),
          "shot: debris and explosion frames carry no hitboxes")
    col = ours["c_Cw050.col"]
    check(len(col) == 0x20 + 4096 * 4 and col[0x20:0x60] == ours["c_Cm050.col"][0x20:0x60] and
          col[0x60:0xA0] != col[0x20:0x60], "shot palette: row 0 the worm's, row 1 the explosion's")
    # synthetic errors
    raises(lambda: ea._worm_frames(bytes(synthetic_rom(WORM_SIZES[:19]))), "worm: 19 frames refused", "20 frames")
    bad = synthetic_rom()
    struct.pack_into("<H", bad, 0x210000 + 6, flags_for(32, 16, end=False))
    raises(lambda: ea._worm_frames(bytes(bad)), "worm: a two-part frame refused", "single-part")
    bad = synthetic_rom()
    struct.pack_into("<H", bad, 0x210000 + 8 * 19 + 6, flags_for(8, 8, end=False))
    raises(lambda: ea._worm_frames(bytes(bad)), "worm: a part block not ending on a frame refused", "end on a frame")
    bad = synthetic_rom()
    struct.pack_into("<I", bad, cg.SPRITE_TABLE + 12 * 50, cg.BASE + 0x200000)
    raises(lambda: ea._worm_frames(bytes(bad)), "worm: a script before the parts refused", "do not end at its script")
    bad = synthetic_rom()
    struct.pack_into("<H", bad, ea.EXPLOSION_PARTS + 4, 5)
    raises(lambda: ea._explosion_frames(bytes(bad)), "explosion: a tile below the sheet's first", "first tile")
    raises(lambda: ea._Template(reader({})), "template: the Bat's files missing", "p_FCbat.opd")
    t2 = dict(fake_template())
    col = bytearray(t2[ea.TEMPLATE_FOLDER + "c_FCbat.col"]); col[0x1F] = 1  # noqa: E702
    t2[ea.TEMPLATE_FOLDER + "c_FCbat.col"] = bytes(col)
    raises(lambda: ea._Template(reader(t2)), "template: a 6-bit palette file refused", "5-bit")
    t2 = dict(fake_template())
    csr = bytearray(t2[ea.TEMPLATE_FOLDER + "f_FCbat.csr"]); csr[0x24] = 1  # noqa: E702
    t2[ea.TEMPLATE_FOLDER + "f_FCbat.csr"] = bytes(csr)
    raises(lambda: ea._Template(reader(t2)), "template: an 8-bit page refused", "4-bit")
    t2 = dict(fake_template())
    t2[ea.TEMPLATE_FOLDER + "c_FCbat.col"] = b"\0" * 100
    raises(lambda: ea._Template(reader(t2)), "template: a short palette file refused", "short")
    t2 = dict(fake_template())
    t2[ea.TEMPLATE_FOLDER + "p_FCbat.opd"] = b"\0" * 64
    raises(lambda: ea._Template(reader(t2)), "template: not an opd refused", "p_FCbat.opd")
    raises(lambda: ea.body_sprite(rom, reader({}), stem="toolong"), "a stem over 5 characters refused", "1 to 5")
    raises(lambda: ea.shot_sprite(rom, reader({}), shot_stem="a/b"), "a shot stem with a slash refused", "1 to 5")
    raises(lambda: ea.build(rom, reader({}), stem="Cm050", shot_stem="Cm050"), "the same stem twice refused",
           "own stem")


# =========================================================================== real ROM

def load_rom():
    if not os.path.isfile(COTM_ZIP):
        return None
    with zipfile.ZipFile(COTM_ZIP) as z:
        names = [n for n in z.namelist() if n.lower().endswith(".gba")]
        return z.read(names[0]) if names else None


def find_template_dir():
    """The 8-bit DLC's DLL_FCbat folder of the game in use (read only)."""
    cr = gamepaths.detect().get("content_root")
    if not cr:
        return None
    d = os.path.join(cr, CONTENT_SUB, FC_PACKAGE, "data", "enemy", "DLL_FCbat")
    return d if all(os.path.isfile(os.path.join(d, n)) for n in ea.TEMPLATE_FILES) else None


def real_rom(tmp):
    print("-- the player's ROM and DLC")
    rom = load_rom()
    if rom is None:
        print("skip: the Circle of the Moon (USA) zip is not here (%s)" % COTM_ZIP)
        return
    tdir = find_template_dir()
    if tdir is None:
        print("skip: the 8-bit DLC's DLL_FCbat folder is not in the game in use")
        return
    if Image is None:
        print("skip: Pillow is not installed (the transcription needs it)")
        return
    check(hashlib.sha1(rom).hexdigest() == cg.COTM_SHA1, "the ROM is Dana's (SHA-1)")
    data = os.path.dirname(os.path.dirname(tdir))
    read = ss.folder_reader(data)
    print("     template: %s" % tdir)
    out = ea.build(rom, read)
    check(all(out["report"]["template_matches"].values()), "the Bat's files are the ones recorded (sha256)")
    dana = dana_all(rom, tdir, os.path.join(tmp, "dana_real"))
    compare(dana, out["sprites"], "the player's ROM")
    for n in sorted(out["sprites"]):
        print("       %-14s %6d bytes  %s" % (n, len(out["sprites"][n]), sha(out["sprites"][n])))
    canvas = DANA.dictionary_canvas(rom)
    mine = ea.compendium_canvas(rom)
    check(mine == (384, 272, canvas.tobytes()), "Compendium canvas: Dana's pixels (sha256 %s)" % sha(mine[2]))
    pic = out["picture"]
    check(len(pic) == 128 + 384 * 272 * 4 and pic[:4] == b"DDS " and
          struct.unpack_from("<II", pic, 12) == (272, 384), "Compendium picture: 384x272 32-bit ARGB .dds")
    from hodlib import dds
    check(dds.decode(pic).tobytes() == canvas.tobytes(), "Compendium picture decodes back to Dana's canvas")
    check(ea.body_sprite(rom, read) == {n: out["sprites"][n] for n in out["report"]["body"]} and
          ea.shot_sprite(rom, read) == {n: out["sprites"][n] for n in out["report"]["shot"]} and
          ea.soul_sprite(rom, read) == {n: out["sprites"][n] for n in out["report"]["soul"]},
          "body_sprite, shot_sprite and soul_sprite give build()'s files")
    # the general reader on every enemy row Dana's cotm_sprites reads (its render and ours)
    same, tried, refused = 0, 0, []
    for index in range(130):
        try:
            frames, palettes, tiles, idle = DANA.enemy_frames(rom, index)
            img, origin = DANA.render(rom, index, idle_frame(rom, index, frames))
        except Exception:  # noqa: BLE001  (rows past the table, or ones Dana's reader cannot read)
            try:
                cg.enemy_sprite(rom, index)
            except cg.CotmGfxError:
                pass
            continue
        tried += 1
        try:
            sp = cg.enemy_sprite(rom, index)
            (w, h, px), o = cg.render_rgba(sp)
        except cg.CotmGfxError as e:
            refused.append((index, str(e)))
            continue
        if ([[(p.x, p.y, p.w, p.h, p.flip_x, p.flip_y, p.bank, p.tile) for p in f] for f in sp.frames] == frames and
                sp.idle == idle_frame(rom, index, frames) and (w, h) == img.size and px == img.tobytes() and o == origin):
            same += 1
        else:
            refused.append((index, "differs"))
    check(tried > 100 and same == tried, "general reader: %d of %d enemy rows as cotm_sprites (frames and idle "
          "render)%s" % (same, tried, "" if not refused else ": " + repr(refused[:5])))


def main():
    tmp = tempfile.mkdtemp(prefix="cotm_enemy_art_")
    try:
        synthetic(tmp)
        real_rom(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("\n%d failed" % len(FAILS) if FAILS else "\nall passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
