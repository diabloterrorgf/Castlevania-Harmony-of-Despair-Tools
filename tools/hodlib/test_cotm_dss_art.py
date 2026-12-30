"""Nathan's DSS art (hodlib/cotm_dss_art.py), byte for byte against Dana's own chain.

Dana's tools are never run (CVHDmods rule: read, never execute). DANA below is a line-for-line transcription of what
they do, from work/cvhdmods_dl/x/CVHDmods-main/mods/nathan/tools:
  nathan_whip.py               the weapon sprite part of main() (Simon's p_wpaa/ab/ac stripped; the blank page/palette)
  nathan_whip_hitboxes.py      pixels(), box(), fit(), main()
  nathan_spin_hitboxes.py      measure()           nathan_spin_weapon.py   main()
  nathan_firewhip_assets.py    build() (the comparison/preview renders and the OUT copies left out: nothing reads them)
  nathan_mercury_assets.py     append(), weapons()
  nathan_card_swap_assets.py   append() (prepare() and unpack() are test_cotm_nathan.DANA's)
  nathan_uranus_assets.py      prepare(), append()
  nathan_salamander_assets.py  prepare(), append()
  nathan_all_dss_assets.py     prepare(), append(), weapon_palettes()
  nathan_palette_layers.py     split()
  core/tools/hodsprite.py      render_frame() (read/write are test_ooe_glyphs.DANA's)
On top of test_cotm_nathan.DANA (cotm_extract.sprites/effect_records, nathan_rom_animations.build, clear_body), which
makes the CotM extraction folder and the D5 body these read. The only other changes: paths are parameters, the
generated headers go to a temp folder, Dana's summon traces are cotm_trace's JSON (the same bytes as his, checked by
test_cotm_trace.py), and Dana's config/nathan_summon_visuals.json is read from his repo (his own data).

  .venv/Scripts/python.exe -I tools/hodlib/test_cotm_dss_art.py
Synthetic checks always; with the ROM zip, Simon (8-bit)'s files, the base game's data and Dana's repo (as
test_cotm_nathan.py finds them), the full byte match. Nothing is written but a temp folder.
"""
import copy
import hashlib
import json
import math
import os
import re
import shutil
import struct
import sys
import tempfile
import time
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
REPO = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
sys.path.insert(0, HERE)
from hodlib import cotm_dss_art as da, cotm_nathan as cn, cotm_trace as ct, sotn_sprites as ss  # noqa: E402
from hodlib import gamefiles  # noqa: E402
import test_cotm_nathan as tcn  # noqa: E402

try:
    from PIL import Image
except ImportError:
    Image = None
if Image is not None:
    from test_ooe_glyphs import DANA as HS  # noqa: E402
    DN = tcn.DANA

GAME_DATA = gamefiles.DATA
DANA_NATHAN = os.path.join(REPO, "work", "cvhdmods_dl", "x", "CVHDmods-main", "mods", "nathan")
check, raises, sha, FAILS = tcn.check, tcn.raises, tcn.sha, tcn.FAILS
clone = copy.deepcopy


# =========================================================================== DANA (transcription, see the docstring)
class DANA:
    IDENT = '000000000000000000000000000000000C00001758'

    # ------------------------------------------------------------ hodsprite.render_frame
    @staticmethod
    def render_frame(sp, index, base_dir):
        f = sp.frames[index]
        if not f.parts:
            return None
        col_header, palettes = HS.read_col(Path(base_dir) / sp.palette)
        top = HS.col_depth(col_header)
        pages = {}
        x0 = min(p.x for p in f.parts); y0 = min(p.y for p in f.parts)  # noqa: E702
        x1 = max(p.x + p.w for p in f.parts); y1 = max(p.y + p.h for p in f.parts)  # noqa: E702
        img = Image.new('RGBA', (x1 - x0, y1 - y0), (0, 0, 0, 0))
        for pt in reversed(f.parts):
            if pt.page not in pages:
                pages[pt.page] = HS.read_csr(Path(base_dir) / sp.textures[pt.page].name)
            _, w, h, px, _ = pages[pt.page]
            cols = palettes[pt.flags >> 8]
            tile = Image.new('RGBA', (pt.w, pt.h), (0, 0, 0, 0))
            tp = tile.load()
            for yy in range(pt.h):
                for xx in range(pt.w):
                    v = px[(pt.gy + yy) * w + pt.gx + xx]
                    if v:
                        tp[xx, yy] = tuple(c * 255 // top for c in cols[v][:3]) + (255,)
            img.alpha_composite(tile, (pt.x - x0, pt.y - y0))
        return img

    # ------------------------------------------------------------ nathan_whip_hitboxes.py
    BODY = 'data/opd/player/nathan/p_nathan.opd'
    WEAPONS = ('f0', 'f1', 'f2')
    SLOTS = (16, 17)
    MARGIN = 3; MIN_REACH = 12; MIN_H = 10  # noqa: E702

    @staticmethod
    def pixels(sp, i, folder):
        img = DANA.render_frame(sp, i, folder)
        if img is None:
            return set()
        f = sp.frames[i]
        x0 = min(p.x for p in f.parts); y0 = min(p.y for p in f.parts)  # noqa: E702
        a = img.getchannel('A').load()
        return {(x0 + x, y0 + y) for y in range(img.height) for x in range(img.width) if a[x, y]}

    @staticmethod
    def box(pts):
        x0 = min(x for x, _ in pts); x1 = max(x for x, _ in pts) + 1  # noqa: E702
        y0 = min(y for _, y in pts); y1 = max(y for _, y in pts) + 1  # noqa: E702
        if y1 - y0 < DANA.MIN_H:
            mid = (y0 + y1) // 2
            y0, y1 = mid - DANA.MIN_H // 2, mid - DANA.MIN_H // 2 + DANA.MIN_H
        return (x0, y0, x1 - x0, y1 - y0)

    @staticmethod
    def fit(sp, folder):
        idle = DANA.pixels(sp, sp.anims[0].steps[0][0], folder)
        bx0 = min(x for x, _ in idle); bx1 = max(x for x, _ in idle)  # noqa: E702
        per_slot = []
        for slot in DANA.SLOTS:
            steps = []
            for fr, delay, *_ in sp.anims[slot].steps:
                pts = DANA.pixels(sp, fr, folder)
                boxes = []
                for side in ([p for p in pts if p[0] > bx1 + DANA.MARGIN], [p for p in pts if p[0] < bx0 - DANA.MARGIN]):
                    if side and max(x for x, _ in side) - min(x for x, _ in side) + 1 >= DANA.MIN_REACH:
                        boxes.append(DANA.box(side))
                steps.append((delay, boxes))
            per_slot.append(steps)
        return per_slot

    @staticmethod
    def fit_whip_main(packages):
        for pkg in map(Path, packages):
            folder = pkg / DANA.BODY.rsplit('/', 1)[0]
            per_slot = DANA.fit(HS.read_opd(pkg / DANA.BODY), folder)
            for wid in DANA.WEAPONS:
                path = pkg / f'data/opd/weapon/wp/p_wp{wid}.opd'
                sp = HS.read_opd(path)
                frame_t, step_t = clone(sp.frames[0]), clone(sp.anims[0].steps[0])
                frame_t.parts = []
                frames = []
                for anim, steps in zip(sp.anims, per_slot):
                    anim.steps = []
                    for delay, boxes in steps:
                        f = clone(frame_t); f.hitboxes = boxes  # noqa: E702
                        st = clone(step_t); st[0] = len(frames); st[1] = delay  # noqa: E702
                        frames.append(f); anim.steps.append(st)  # noqa: E702
                old_frames = HS.read_opd(path).frames; moved = {}  # noqa: E702
                for anim in sp.anims[len(per_slot):]:
                    for st in anim.steps:
                        if st[0] not in moved: moved[st[0]] = len(frames); frames.append(clone(old_frames[st[0]]))  # noqa: E701,E702
                        st[0] = moved[st[0]]
                sp.frames = frames
                HS.write_opd(path, sp)
                chk = HS.read_opd(path)
                assert not any(f.parts for f in chk.frames)

    # ------------------------------------------------------------ nathan_spin_hitboxes.measure / nathan_spin_weapon
    @staticmethod
    def measure(sp, slot, rest, folder):
        MARGIN, MIN_SIZE = 3, 10
        idle = DANA.pixels(sp, sp.anims[rest].steps[-1][0], folder)
        bx0 = min(x for x, _ in idle) - MARGIN; bx1 = max(x for x, _ in idle) + MARGIN  # noqa: E702
        by0 = min(y for _, y in idle) - MARGIN
        out = []
        for fr, *_ in sp.anims[slot].steps:
            whip = [(x, y) for x, y in DANA.pixels(sp, fr, folder) if x < bx0 or x > bx1 or y < by0]
            boxes = []
            if whip:
                x0 = min(x for x, _ in whip); x1 = max(x for x, _ in whip) + 1  # noqa: E702
                y0 = min(y for _, y in whip); y1 = max(y for _, y in whip) + 1  # noqa: E702
                if x1 - x0 < MIN_SIZE:
                    c = (x0 + x1) // 2; x0, x1 = c - MIN_SIZE // 2, c - MIN_SIZE // 2 + MIN_SIZE  # noqa: E702
                if y1 - y0 < MIN_SIZE:
                    c = (y0 + y1) // 2; y0, y1 = c - MIN_SIZE // 2, c - MIN_SIZE // 2 + MIN_SIZE  # noqa: E702
                boxes = [(x0, y0, x1 - x0, y1 - y0)]
            out.append(boxes)
        return out

    @staticmethod
    def extend_spin_main(packages):
        RESTS = {28: 0, 29: 2}
        SPINS = ((0, 16, 28), (1, 17, 29))
        MIN_SPIN_TICKS = 960
        for pkg in map(Path, packages):
            body_path = pkg / DANA.BODY
            body = HS.read_opd(body_path)
            for wid in DANA.WEAPONS:
                path = pkg / f'data/opd/weapon/wp/p_wp{wid}.opd'
                sp = HS.read_opd(path)
                for weapon_anim, swing_slot, spin_slot in SPINS:
                    if spin_slot >= len(body.anims): continue  # noqa: E701
                    delays = [st[1] for st in body.anims[spin_slot].steps]
                    revolutions = max(60, math.ceil(MIN_SPIN_TICKS / sum(delays)))
                    boxes = DANA.measure(body, spin_slot, RESTS[spin_slot], body_path.parent)
                    assert any(boxes), 'no whip pixels found in the spin frames'
                    anim = sp.anims[weapon_anim]
                    assert len(anim.steps) == len(body.anims[swing_slot].steps), 'run nathan_whip_hitboxes.py first'
                    assert [s[1] for s in anim.steps] == [s[1] for s in body.anims[swing_slot].steps], 'swing timing differs from body'
                    first = len(sp.frames)
                    for b in boxes:
                        f = clone(sp.frames[0]); f.parts = []; f.hitboxes = list(b)  # noqa: E702
                        sp.frames.append(f)
                    tail = anim.steps[-1]
                    for _ in range(revolutions):
                        for i in range(len(boxes)):
                            st = clone(tail); st[0] = first + i; st[1] = delays[i]  # noqa: E702
                            anim.steps.append(st)
                HS.write_opd(path, sp)

    # ------------------------------------------------------------ nathan_whip.py (weapon sprites only)
    @staticmethod
    def whip_main(simon, packages):
        SPRITE_IDS = (0xF0, 0xF1, 0xF2)
        BLANK_PAGE, BLANK_PAL = 'f_wpf0.csr', 'c_wpf0.col'
        wp = Path(simon) / 'data/opd/weapon/wp'
        page_header = HS.read_csr(wp / 'f_wpaa.csr')[0]
        col_header, _ = HS.read_col(wp / 'c_wpaa.col')
        for pkg in map(Path, packages):
            out = pkg / 'data/opd/weapon/wp'
            out.mkdir(parents=True, exist_ok=True)
            HS.write_csr(out / BLANK_PAGE, page_header, 128, 128, [0] * (128 * 128))
            HS.write_col(out / BLANK_PAL, col_header, [[(0, 0, 0, 0)] * 16 for _ in range(256)])
            for old, new in zip((0xAA, 0xAB, 0xAC), SPRITE_IDS):
                sp = HS.read_opd(wp / f'p_wp{old:02x}.opd')
                hit = sum(len(f.hitboxes) for f in sp.frames)
                for f in sp.frames:
                    f.parts = []
                sp.textures = [HS.Texture(BLANK_PAGE)]
                sp.palette = BLANK_PAL
                HS.write_opd(out / f'p_wp{new:02x}.opd', sp)
                chk = HS.read_opd(out / f'p_wp{new:02x}.opd')
                assert sum(len(f.hitboxes) for f in chk.frames) == hit and not any(f.parts for f in chk.frames)

    # ------------------------------------------------------------ nathan_mercury_assets.py
    NAMES = ['Salamander', 'Serpent', 'Mandragora', 'Golem', 'Cockatrice', 'Manticore', 'Griffin', 'Thunderbird', 'Unicorn', 'Black Dog']
    BODIES = [54, 57, 60, 66, 63, 78, 69, 72, 75, 81]
    SCRIPTS = [[0x479430, 0x479498, 0x479464], [0x47bed4, 0x47bf24, 0x47befc], [0x47f554, 0x47f520, 0x47f588], [0x482d0c, 0x482d50, 0x482cb0], [0x4863bc, 0x48643c, 0x4863fc], [0x489b1c, 0x489b58, 0x489ae0], [0x48eb58, 0x48ebf8, 0x48eba8], [0x4923d4, 0x49243c, 0x492408], [0x495f98, 0x495ff8, 0x495fc8], [0x4995e8, 0x499658, 0x499620]]

    @staticmethod
    def mercury_append(sp, original, palettes, rom, pending, add, ASSETS):
        slots = [[31, 32, 0, 31, 33, 34]]; report = []  # noqa: E702
        used = {p.flags >> 8 for f in sp.frames for p in f.parts} | {q for _, _, q in pending}

        def palette(offset, body=False):
            vals = struct.unpack_from('<16H', rom, offset)
            colors = [(v & 31, (v >> 5) & 31, (v >> 10) & 31, 0) for v in vals]
            if body:
                assert colors == palettes[0], hex(offset)
                return 0
            for i in sorted(used):
                if palettes[i] == colors: return i  # noqa: E701
            i = max(used) + 1; assert i < 176; palettes[i] = colors; used.add(i); return i  # noqa: E702

        def parts(folder, data, number, fx=False, flipx=False, flipy=False):
            out = []
            for p in data['parts']:
                im = Image.open(folder / f'frame_{number:03d}_part_{p["offset"]:06x}_indexed.png').copy(); x, y = p['x'], p['y']  # noqa: E702
                if p['flags'] & 16: im = im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)  # noqa: E701
                if p['flags'] & 32: im = im.transpose(Image.Transpose.FLIP_TOP_BOTTOM)  # noqa: E701
                if flipx: im = im.transpose(Image.Transpose.FLIP_LEFT_RIGHT); x = -x - im.width  # noqa: E701,E702
                if flipy: im = im.transpose(Image.Transpose.FLIP_TOP_BOTTOM); y = -y - im.height  # noqa: E701,E702
                pal = palette(p['palette_offset'], body=not fx)
                out.append((x, y, add(im), pal))
            return out

        def emit(seq, over, fxfolder, fxdata, name, template):
            timeline = set([0]); t = 0; bseq = []; eseq = []  # noqa: E702
            for st in seq: bseq.append((t, st)); t += st['delay']; timeline.add(t)  # noqa: E701,E702
            bodytotal = t; t = 0  # noqa: E702
            for ticks, number in over: eseq.append((t, number)); t += ticks; timeline.add(t)  # noqa: E701,E702
            assert abs(t - bodytotal) <= 1, (name, t, bodytotal)
            total = max(t, bodytotal); times = sorted(timeline); anim = clone(original.anims[template]); anim.steps = []  # noqa: E702
            for start, end in zip(times, times[1:]):
                if start >= total: break  # noqa: E701
                st = next(st for at, st in reversed(bseq) if at <= start)
                number = next(n for at, n in reversed(eseq) if at <= start)
                f = clone(original.frames[original.anims[template].steps[0][0]]); f.parts = []  # noqa: E702
                art = parts(st['folder'], st['frame'], st['argument'], flipx=st['flip_x'], flipy=st['flip_y'])
                art = parts(fxfolder, fxdata['frames'][str(number)], number, fx=True) + art
                for x, y, index, pal in art: pending.append((len(sp.frames), [(x, y, index)], pal))  # noqa: E701
                sp.frames.append(f); anim.steps.append([len(sp.frames) - 1, end - start, original.anims[template].steps[0][2]])  # noqa: E702
            label = name.encode()[:15]; head = bytearray(anim.head); head[0] = len(label); head[1:16] = label.ljust(15, b'\0'); anim.head = bytes(head)  # noqa: E702
            slot = len(sp.anims); sp.anims.append(anim); return slot  # noqa: E702
        for attr in range(10):
            row = []; fxfolder = ASSETS / 'effects' / f'{attr:03d}'; fxdata = json.loads((fxfolder / 'sprite.json').read_text())  # noqa: E702
            for pose in range(3):
                if attr == 0 and pose < 2: row.append(31 + pose); continue  # noqa: E701,E702
                seq = DN.source_sequence({'source': DANA.BODIES[attr] + pose}, ASSETS); over = []; a = DANA.SCRIPTS[attr][pose]  # noqa: E702
                while True:
                    d, n = struct.unpack_from('<HH', rom, a); a += 4  # noqa: E702
                    if d & 0x8000: break  # noqa: E701
                    assert d < 4095; over.append((d, n))  # noqa: E702
                row.append(emit(seq, over, fxfolder, fxdata, DANA.NAMES[attr] + ' ' + str(pose), 17 if pose == 1 else 16))
            if attr == 0: slots[0][2] = row[2]; continue  # noqa: E701,E702
            spins = []
            for pose in range(2):
                if attr in (6, 7):
                    anim = clone(sp.anims[row[pose]]); anim.steps = anim.steps[5:-2] or anim.steps[-3:]  # noqa: E702
                    sp.anims.append(anim); spins.append(len(sp.anims) - 1)  # noqa: E702
                else:
                    anim = clone(sp.anims[row[pose]]); anim.steps = anim.steps[-5:-1]  # noqa: E702
                    sp.anims.append(anim); spins.append(len(sp.anims) - 1)  # noqa: E702
            slots.append([row[0], row[1], row[2], row[0], *spins])
            report.append({'attribute': DANA.NAMES[attr], 'body_resources': [DANA.BODIES[attr] + i for i in range(3)], 'effect_bank': attr, 'scripts': [hex(a) for a in DANA.SCRIPTS[attr]], 'slots': slots[-1]})
        return slots, report

    @staticmethod
    def weapons(root, source, stage, body, slots, folder):
        idle = DANA.pixels(body, body.anims[0].steps[0][0], folder); left = min(x for x, y in idle) - 3; right = max(x for x, y in idle) + 3  # noqa: E702
        boxes = {}
        for row in slots:
            for slot in row:
                for fi, delay, tail in body.anims[slot].steps:
                    if fi in boxes: continue  # noqa: E701
                    pts = DANA.pixels(body, fi, folder); bs = []  # noqa: E702
                    for side in ([p for p in pts if p[0] > right], [p for p in pts if p[0] < left]):
                        if side and max(x for x, y in side) - min(x for x, y in side) >= 11:
                            if max(y for x, y in side) - min(y for x, y in side) > 24:
                                x0 = min(x for x, y in side); x1 = max(x for x, y in side)  # noqa: E702
                                for x in range(x0, x1 + 1, 16):
                                    segment = [p for p in side if x <= p[0] < x + 16]
                                    if segment: bs.append(DANA.box(segment))  # noqa: E701
                            else: bs.append(DANA.box(side))  # noqa: E701
                    boxes[fi] = bs
        for wid in ('f0', 'f1', 'f2'):
            rel = Path(f'data/opd/weapon/wp/p_wp{wid}.opd'); sp = HS.read_opd(source / rel); sp.anims = sp.anims[:2]  # noqa: E702
            for attr, row in enumerate(slots):
                for pose in range(3):
                    anim = clone(sp.anims[min(pose, 1)]); anim.steps = []  # noqa: E702
                    for slot, repeat in [(row[pose], 1), (row[5 if pose == 1 else 4], 240)]:
                        cycle = []
                        for fi, delay, tail in body.anims[slot].steps:
                            f = clone(sp.frames[0]); f.parts = []; f.hitboxes = boxes[fi]; sp.frames.append(f)  # noqa: E702
                            cycle.append([len(sp.frames) - 1, delay, tail])
                        for _ in range(repeat): anim.steps.extend(clone(cycle))  # noqa: E701
                    sp.anims.append(anim)
            (stage / rel).parent.mkdir(parents=True, exist_ok=True); HS.write_opd(stage / rel, sp)  # noqa: E702
            for name in [sp.palette, *[t.name for t in sp.textures]]: shutil.copy2((root / '.setup/package/src/mods/000000000000000000000000000000000C00001758' / rel.parent / name), (stage / rel.parent / name))  # noqa: E701
            checked = HS.read_opd(stage / rel); assert len(checked.anims) == 32  # noqa: E702
            for attr, row in enumerate(slots):
                for pose in range(3):
                    attack = body.anims[row[pose]].steps; weapon = checked.anims[2 + attr * 3 + pose].steps  # noqa: E702
                    assert [d for f, d, t in weapon[:len(attack)]] == [d for f, d, t in attack]
                    for (bf, bd, bt), (wf, wd, wt) in zip(attack, weapon): assert checked.frames[wf].hitboxes == boxes[bf]  # noqa: E701
            assert all(not f.parts for f in checked.frames)
        return boxes

    # ------------------------------------------------------------ nathan_card_swap_assets.append
    @staticmethod
    def card_append(sp, specs, positions, firstpage, original, root):
        first = len(sp.frames)
        for index, pal in specs:
            pg, gx, gy = positions[index]
            for x in (-68, 4):
                f = clone(original.frames[0]); f.parts = [HS.Part(x, -208, firstpage + pg, gx, gy, 64, 96, pal << 8)]; f.hitboxes = []  # noqa: E702
                sp.frames.append(f)
        assert len(sp.frames) < 65536
        (root / '.setup/package/src/src/nathan_card_swap_assets.h').write_text('#pragma once\nnamespace harmony::nathan {\nconstexpr unsigned kCardArtFirst=' + str(first) + ', kCardArtCount=20;\n}\n')
        return first

    # ------------------------------------------------------------ nathan_uranus_assets.py
    @staticmethod
    def uranus_prepare(palettes, rom, add, COTM, config, traces):
        hz = config['tick_hz']; count = config['timeline_ticks']; left, top, right, bottom = config['visual_clip']  # noqa: E702
        frames = []; body = []; effects = []; allocated = []; cache = {}; beam_spec = []  # noqa: E702

        def chunks(folder, frame, dx=0, dy=0, fx=False, fy=False, body=False, coverage=16, clip=False):
            parts = []
            for c in frame['parts']:
                key = (str(folder), frame['number'], c['offset'], fx, fy, coverage)
                x, y = c['x'], c['y']
                if key not in cache:
                    im = Image.open(folder / f'frame_{frame["number"]:03d}_part_{c["offset"]:06x}_indexed.png').copy()
                    x, y = c['x'], c['y']
                    if c['flags'] & 16: im = im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)  # noqa: E701
                    if c['flags'] & 32: im = im.transpose(Image.Transpose.FLIP_TOP_BOTTOM)  # noqa: E701
                    if fx: im = im.transpose(Image.Transpose.FLIP_LEFT_RIGHT); x = -x - im.width  # noqa: E701,E702
                    if fy: im = im.transpose(Image.Transpose.FLIP_TOP_BOTTOM); y = -y - im.height  # noqa: E701,E702
                    vals = struct.unpack_from('<16H', rom, c['palette_offset']); colors = [(v & 31, (v >> 5) & 31, (v >> 10) & 31, 0)for v in vals]  # noqa: E702
                    pal = next((i for i, p in enumerate(palettes)if p == colors), None)
                    if pal is None:
                        pal = 220
                        while any(pal == i for i, _ in allocated): pal += 1  # noqa: E701
                        assert pal < 256; palettes[pal] = colors; allocated.append((pal, colors))  # noqa: E702
                    cache[key] = (im, x, y, pal, add(im))
                im, x, y, pal, index = cache[key]; x += round(dx); y += round(dy)  # noqa: E702
                if clip:
                    box = (max(0, left - x), max(0, top - y), min(im.width, right - x), min(im.height, bottom - y))
                    if box[2] <= box[0]or box[3] <= box[1]: continue  # noqa: E701
                parts.append((x, y, index, pal))
            return parts
        for resource in (87, 89, 90):
            sequence = []
            for step in DN.source_sequence({'source': resource}, COTM):
                if step['delay'] >= 4095: continue  # noqa: E701
                f = dict(step['frame'], number=step['argument'])
                frames.append(chunks(step['folder'], f, fx=step['flip_x'], fy=step['flip_y'], body=True))
                sequence.append((len(frames) - 1, step['delay']))
            body.append(sequence)
        particle_ticks = []; core_ticks = []  # noqa: E702
        for i, profile in enumerate(config['creatures']):
            trace_file = traces / f'{i}.json'
            trace = json.loads(trace_file.read_text())
            assert trace['rom_sha1'] == hashlib.sha1(rom).hexdigest(), 'Stale summon trace for a different ROM'
            folder = COTM / f'effects/{80+i:03d}'; d = json.loads((folder / 'sprite.json').read_text()); native = d['frames']; start = len(frames)  # noqa: E702
            assert d['parts_offset'] + 0x08000000 == trace['frames'][1][0]['bank']
            identities = {p: j for j, p in enumerate(sorted({x['instance']for f in trace['frames']for x in f}))}
            core_number = profile['core']; core_frame = len(frames); frames.append(chunks(folder, dict(native[str(core_number)], number=core_number)))  # noqa: E702
            start = len(frames); timeline = []; cores = []  # noqa: E702
            lead = config['cast_entrance_ticks']
            for tick in range(count):
                parts = []; hits = []; core_record = (0, 0, 0, 256, 256)  # noqa: E702
                for actor in trace['frames'][tick - lead] if 0 <= tick - lead < len(trace['frames']) else []:
                    assert actor['bank'] == d['parts_offset'] + 0x08000000
                    frame = dict(native[str(actor['frame'])], number=actor['frame'])
                    scale_x = 256 / max(1, actor['sx']); scale_y = 256 / max(1, actor['sy'])  # noqa: E702
                    assert actor['angle'] == 0
                    ax = actor['x'] // 65536 - 68; ay = actor['y'] // 65536 - 148  # noqa: E702
                    is_core = actor['id'] % 2 == 0
                    if is_core: core_record = (core_frame, ax, ay, actor['sx'], actor['sy'])  # noqa: E701
                    drawn = []; bounds = []  # noqa: E702
                    for c in frame['parts']:
                        im = Image.open(folder / f'frame_{frame["number"]:03d}_part_{c["offset"]:06x}_indexed.png').copy()
                        if c['flags'] & 16: im = im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)  # noqa: E701
                        if c['flags'] & 32: im = im.transpose(Image.Transpose.FLIP_TOP_BOTTOM)  # noqa: E701
                        x0, y0 = round(c['x'] * scale_x), round(c['y'] * scale_y)
                        w, h = max(1, round(im.width * scale_x)), max(1, round(im.height * scale_y))
                        im = im.resize((w, h), Image.Resampling.NEAREST)
                        vals = struct.unpack_from('<16H', rom, c['palette_offset']); colors = [(v & 31, (v >> 5) & 31, (v >> 10) & 31, 0)for v in vals]  # noqa: E702
                        pal = next((n for n, p in enumerate(palettes)if p == colors), None)
                        if pal is None:
                            pal = next(n for n in range(220, 256)if n not in dict(allocated)); palettes[pal] = colors; allocated.append((pal, colors))  # noqa: E702
                        box = im.getbbox()
                        if box: bounds.append((ax + x0 + box[0], ay + y0 + box[1], ax + x0 + box[2], ay + y0 + box[3]))  # noqa: E701
                        for yy in range(0, 0 if is_core else h, 128):
                            for xx in range(0, w, 128):
                                tile = im.crop((xx, yy, min(w, xx + 128), min(h, yy + 128)))
                                drawn.append((ax + x0 + xx, ay + y0 + yy, add(tile), pal))
                    if not is_core: parts.extend(drawn)  # noqa: E701
                    harmful = i != 8 and (actor['id'] % 2 == 1 or i == 9)
                    if harmful and bounds:
                        l = max(left, min(b[0]for b in bounds)); t = max(top, min(b[1]for b in bounds)); r = min(right, max(b[2]for b in bounds)); b = min(bottom, max(b[3]for b in bounds))  # noqa: E702,E741
                        if l < r and t < b: hits.append((identities[actor['instance']], l, t - 1, r, b - 1))  # noqa: E701
                frames.append(parts); timeline.append(hits); cores.append(core_record)  # noqa: E702
            effects.append((start, count)); particle_ticks.append(timeline); core_ticks.append(cores)  # noqa: E702
        DANA.uranus_prepare.particle_ticks = particle_ticks; DANA.uranus_prepare.core_ticks = core_ticks  # noqa: E702
        beam = Image.new('P', (12, 64)); beam.putdata([max(1, 15 - abs(2 * x - 11))for y in range(64)for x in range(12)])  # noqa: E702
        colors = [(n * 31 // 15, n * 31 // 15, n * 31 // 15, 0)for n in range(16)]
        pal = next((n for n, p in enumerate(palettes)if p == colors), None)
        if pal is None:
            pal = next(n for n in range(220, 256)if n not in dict(allocated)); palettes[pal] = colors; allocated.append((pal, colors))  # noqa: E702
        index = add(beam); beam_spec = [(-6, y, index, pal)for y in (-180, -116, -52)]  # noqa: E702
        beam_frame = len(frames); frames.append(beam_spec)  # noqa: E702
        aura = []; folder = COTM / 'effects/089'; native = json.loads((folder / 'sprite.json').read_text())['frames']  # noqa: E702
        aura_bounds = []
        for number, ticks in ((0, 2), (2, 2), (4, 2), (6, 2), (8, 4), (9, 3), (10, 7)):
            frames.append(chunks(folder, dict(native[str(number)], number=number)))
            aura.append((len(frames) - 1, ticks)); aura_bounds.append(native[str(number)]['bounds'])  # noqa: E702
        DANA.uranus_prepare.aura = aura; DANA.uranus_prepare.aura_bounds = aura_bounds  # noqa: E702
        shield = []; folder = COTM / 'effects/026'; native = json.loads((folder / 'sprite.json').read_text())['frames']  # noqa: E702
        for key in ('0', '3', '7'):
            frames.append(chunks(folder, dict(native[key], number=int(key)), dy=-20)); shield.append(len(frames) - 1)  # noqa: E702
        return frames, body, effects, shield, beam_frame

    @staticmethod
    def uranus_append(sp, spec, positions, firstpage, original, root, config):
        prepare = DANA.uranus_prepare
        frames, body, effects, shield, beam = spec; first = len(sp.frames)  # noqa: E702
        effect_start = effects[0][0]; effect_end = effects[-1][0] + effects[-1][1]  # noqa: E702
        for local, parts in enumerate(frames):
            f = clone(original.frames[0]); f.parts = []; f.hitboxes = []  # noqa: E702
            for x, y, index, pal in parts:
                pg, gx, gy = positions[index]
                w, h = DANA.uranus_append.sizes[index]
                if effect_start <= local < effect_end:
                    x0, y0 = max(x, -160), max(y, -180); x1, y1 = min(x + w, 160), min(y + h, 12)  # noqa: E702
                    if x1 <= x0 or y1 <= y0: continue  # noqa: E701
                    gx += x0 - x; gy += y0 - y; x, y, w, h = x0, y0, x1 - x0, y1 - y0  # noqa: E702
                f.parts.append(HS.Part(x, y, firstpage + pg, gx, gy, w, h, pal << 8))
            sp.frames.append(f)
        out = root / '.setup/package/src/src/nathan_uranus_assets.h'
        lines = ['#pragma once', 'namespace harmony::nathan {', 'struct SummonPose { unsigned frame,ticks; };', 'constexpr float kSummonOpacity=' + str(config['opacity']) + 'f;']
        for name, seq in zip(('Enter', 'Float', 'Exit'), body):
            lines.append('constexpr SummonPose kSummon' + name + '[] = {' + ','.join('{' + f'{first+f},{t}' + '}'for f, t in seq) + '};')
        lines += ['constexpr unsigned kSummonBeamFrame=' + str(first + beam) + ';', 'constexpr unsigned kSummonEffects[10] = {' + ','.join(str(first + s)for s, n in effects) + '};', 'constexpr unsigned kSummonEffectFrames=' + str(effects[0][1]) + ';', 'constexpr unsigned kMovingShieldFrames[] = {' + ','.join(str(first + f) for f in shield) + '};', '}']
        lines.insert(-1, 'constexpr SummonPose kBlackDogAura[] = {' + ','.join('{' + f'{first+f},{t}' + '}'for f, t in prepare.aura) + '};')
        lines.insert(-1, 'constexpr int kBlackDogAuraBounds[][4] = {' + ','.join('{' + ','.join(map(str, b)) + '}'for b in prepare.aura_bounds) + '};')
        lines.pop()
        lines += ['struct SummonParticle { unsigned id; int left,top,right,bottom; };', 'struct SummonTick { unsigned first,count; };']
        records = []; ticks = []  # noqa: E702
        for timeline in prepare.particle_ticks:
            row = []
            for particles in timeline:
                row.append((len(records), len(particles))); records.extend(particles)  # noqa: E702
            ticks.append(row)
        lines.append('struct SummonCore { unsigned frame; int x,y; unsigned sx,sy; };')
        lines.append('constexpr SummonCore kSummonCores[10][' + str(effects[0][1]) + '] = {' + ','.join('{' + ','.join('{' + ','.join(map(str, (first + f if f else 0, x, y, sx, sy))) + '}'for f, x, y, sx, sy in row) + '}'for row in prepare.core_ticks) + '};')
        lines.append('constexpr SummonParticle kSummonParticles[] = {' + ','.join('{' + ','.join(map(str, p)) + '}'for p in records) + '};')
        lines.append('constexpr SummonTick kSummonTicks[10][' + str(effects[0][1]) + '] = {' + ','.join('{' + ','.join('{' + str(a) + ',' + str(b) + '}'for a, b in row) + '}'for row in ticks) + '};')
        lines.append('}')
        temp = out.with_suffix('.h.new'); temp.write_text('\n'.join(lines) + '\n'); temp.replace(out)  # noqa: E702
        return {'first_frame': first, 'frames': len(frames), 'casting_resources': [87, 89, 90], 'effect_resources': list(range(80, 90)), 'timeline_ticks': effects[0][1], 'timing_hz': 59.72750057, 'reference': 'https://www.youtube.com/watch?v=V5c8smOx61A', 'choreography': 'Original ARM actor trajectories, spawns, inverse affine scales and animation scripts; native HoD alpha and local view clipping'}

    # ------------------------------------------------------------ nathan_salamander_assets.py
    @staticmethod
    def salamander_prepare(palettes, rom, add, summons, ASSETS, game):
        frames = []; seqs = {}; refs = []  # noqa: E702
        used = set(range(16, 192)) | set(range(200, 220))
        for parts in summons[0]: used.update(p for x, y, i, p in parts)  # noqa: E701
        used.update(range(16))

        def palette(offset, body=False):
            vals = struct.unpack_from('<16H', rom, offset)
            colors = [(v & 31, (v >> 5) & 31, (v >> 10) & 31, 0) for v in vals]
            if body:
                assert colors == palettes[0]
                return 0
            for p in sorted(used - set(range(16, 192))):
                if palettes[p] == colors: return p  # noqa: E701
            p = next(p for p in [*range(192, 200), *range(220, 256)] if p not in used)
            palettes[p] = colors; used.add(p); return p  # noqa: E702

        def parts(folder, frame, number, fx=False, fy=False, body=False):
            out = []
            for c in frame['parts']:
                im = Image.open(folder / f'frame_{number:03d}_part_{c["offset"]:06x}_indexed.png').copy()
                x, y = c['x'], c['y']
                if c['flags'] & 16: im = im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)  # noqa: E701
                if c['flags'] & 32: im = im.transpose(Image.Transpose.FLIP_TOP_BOTTOM)  # noqa: E701
                if fx: im = im.transpose(Image.Transpose.FLIP_LEFT_RIGHT); x = -x - im.width  # noqa: E701,E702
                if fy: im = im.transpose(Image.Transpose.FLIP_TOP_BOTTOM); y = -y - im.height  # noqa: E701,E702
                out.append((x, y, add(im), palette(c['palette_offset'], body)))
            return out

        def sequence(name, resource, address=None, family='effects'):
            folder = ASSETS / family / f'{resource:03d}'; data = json.loads((folder / 'sprite.json').read_text())  # noqa: E702
            p = data['animation_offset'] if address is None else address; start = p; steps = []  # noqa: E702
            while True:
                word, n = struct.unpack_from('<HH', rom, p); p += 4  # noqa: E702
                if word & 0x8000: break  # noqa: E701
                assert 0 < word & 0x1fff < 4095
                key = str(n); frame = data['frames'][key]  # noqa: E702
                frames.append(parts(folder, frame, n, bool(word & 0x2000), bool(word & 0x4000), family == 'sprites'))
                steps.append((len(frames) - 1, word & 0x1fff))
            seqs[name] = steps; refs.append(dict(name=name, resource=resource, family=family, script=hex(start), ticks=sum(t for f, t in steps)))  # noqa: E702
        sequence('JupiterFire', 20)
        sequence('DianaFire', 40)
        sequence('ApolloBomb', 50)
        sequence('ApolloBlast', 50, 0x4d8df4)
        sequence('SaturnBat', 70)
        sequence('SaturnBatAttack', 70, 0x4e25d4)
        sequence('SaturnFire', 70, 0x4e25e8)
        sequence('NeptuneFire', 60)
        sequence('FireImpact', 10)
        sequence('ApolloBody', 24, family='sprites')
        sequence('CrashBody', 86, family='sprites')
        for pose in range(3):
            sequence('MarsBody' + str(pose), 91 + pose, family='sprites')
            sequence('MarsFire' + str(pose), 30, (0x4aad5c, 0x4aadcc, 0x4aad94)[pose])
            assert sum(t for f, t in seqs['MarsBody' + str(pose)]) == sum(t for f, t in seqs['MarsFire' + str(pose)])
        for name, resource, numbers in [('CrashKnife', 'uy00', [15]), ('CrashAxe', 'uy00', [4]),
                                        ('CrashCross', 'uy00', [0, 2]), ('CrashBible', 'uy00', [13, 14]),
                                        ('CrashJavelin', 'uy00', [18]), ('CrashHoly', 'uy01', list(range(2, 14))),
                                        ('CrashRock', 'uy02', [4])]:
            path = game / f'assets/data/opd/skill/uy/p_{resource}.opd'; sp = HS.read_opd(path)  # noqa: E702
            h, colors = HS.read_col(path.parent / sp.palette); seqs[name] = []  # noqa: E702
            for n in numbers:
                raw = []
                for part in sp.frames[n].parts:
                    _, w, hh, px, _ = HS.read_csr(path.parent / sp.textures[part.page].name)
                    im = Image.new('P', (part.w, part.h)); im.putdata([px[(part.gy + y) * w + part.gx + x] for y in range(part.h) for x in range(part.w)])  # noqa: E702
                    assert not part.flags & 255
                    cs = colors[part.flags >> 8]
                    if max(v for c in cs for v in c[:3]) > 31: cs = [tuple(round(v * 31 / 255) for v in c[:3]) + (0,) for c in cs]  # noqa: E701
                    pal = next((i for i in sorted(used - set(range(16, 192))) if palettes[i] == cs), None)
                    if pal is None:
                        pal = next(p for p in [*range(192, 200), *range(220, 256)] if p not in used)
                        palettes[pal] = cs; used.add(pal)  # noqa: E702
                    raw.append((part.x, part.y, add(im), pal))
                frames.append(raw); seqs[name].append((len(frames) - 1, 4))  # noqa: E702
            refs.append(dict(name=name, source=str(path), source_frames=numbers, ticks=len(numbers) * 4))
        return frames, seqs, refs

    @staticmethod
    def salamander_append(sp, spec, positions, firstpage, original, root, images):
        frames, seqs, refs = spec; first = len(sp.frames)  # noqa: E702
        for parts in frames:
            f = clone(original.frames[0]); f.parts = []; f.hitboxes = []  # noqa: E702
            for x, y, index, pal in parts:
                pg, gx, gy = positions[index]; w, h = images[index].size  # noqa: E702
                f.parts.append(HS.Part(x, y, firstpage + pg, gx, gy, w, h, pal << 8))
            sp.frames.append(f)
        body = set(f for name, steps in seqs.items() if name.startswith('MarsBody') or name in ('ApolloBody', 'CrashBody') for f, t in steps)
        out = ['#pragma once', 'namespace harmony::nathan {',
               'struct DssPose { unsigned frame,ticks; };',
               f'constexpr unsigned kSalamanderArtFirst={first},kSalamanderArtEnd={len(sp.frames)};']
        for name, steps in seqs.items():
            out.append('constexpr DssPose k' + name + '[] = {' + ','.join('{' + str(first + f) + ',' + str(t) + '}' for f, t in steps) + '};')
        mars_slots = []
        for pose in range(3):
            a = clone(original.anims[17 if pose == 1 else 16]); a.steps = []  # noqa: E702
            for f, t in seqs['MarsBody' + str(pose)]: a.steps.append([first + f, t, original.anims[16].steps[0][2]])  # noqa: E701
            label = ('fire sword ' + str(pose)).encode(); h = bytearray(a.head); h[0] = len(label); h[1:16] = label.ljust(15, b'\0'); a.head = bytes(h)  # noqa: E702
            mars_slots.append(len(sp.anims)); sp.anims.append(a)  # noqa: E702
        out.append('constexpr unsigned kMarsSlots[3] = {' + ','.join(map(str, mars_slots)) + '};')
        out.append('inline bool SalamanderBody(unsigned f) { return ' + ' || '.join(f'f=={first+f}' for f in sorted(body)) + '; }')
        out.append('}')
        (root / '.setup/package/src/src/nathan_salamander_assets.h').write_text('\n'.join(out) + '\n')
        return dict(first_frame=first, frame_count=len(frames), sequences=refs, pulse_frame_variants=0)

    # ------------------------------------------------------------ nathan_all_dss_assets.py
    @staticmethod
    def all_prepare(rom, add, A):
        frames = []; sequences = [[]]; fx = []; body = []; palettes = []; meta = []; cache = {}  # noqa: E702

        def emit(folder, j, n, flips, isbody):
            key = (str(folder), n, flips, isbody)
            if key in cache: return cache[key]  # noqa: E701
            parts = []
            if n != 65535:
                for c in j['frames'][str(n)]['parts']:
                    im = Image.open(folder / f'frame_{n:03d}_part_{c["offset"]:06x}_indexed.png').copy(); x, y = c['x'], c['y']  # noqa: E702
                    if c['flags'] & 16: im = im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)  # noqa: E701
                    if c['flags'] & 32: im = im.transpose(Image.Transpose.FLIP_TOP_BOTTOM)  # noqa: E701
                    if flips & 0x2000: im = im.transpose(Image.Transpose.FLIP_LEFT_RIGHT); x = -x - im.width  # noqa: E701,E702
                    if flips & 0x4000: im = im.transpose(Image.Transpose.FLIP_TOP_BOTTOM); y = -y - im.height  # noqa: E701,E702
                    vals = struct.unpack_from('<16H', rom, c['palette_offset']); cs = [(v & 31, (v >> 5) & 31, (v >> 10) & 31, 0) for v in vals]  # noqa: E702
                    if isbody: pal = 0  # noqa: E701
                    else:
                        if cs not in palettes: palettes.append(cs)  # noqa: E701
                        pal = palettes.index(cs)
                    parts.append((x, y, add(im), pal))
            cache[key] = len(frames); frames.append(parts); return len(frames) - 1  # noqa: E702

        def resource(family, n, isbody=False):
            folder = A / family / f'{n:03d}'; j = json.loads((folder / 'sprite.json').read_text()); scripts = []; p = j['animation_offset']; source = p  # noqa: E702,F841
            if p:
                for phase in range(16):
                    start = p; seq = []; valid = True  # noqa: E702
                    for step in range(512):
                        word, arg = struct.unpack_from('<HH', rom, p); p += 4  # noqa: E702
                        if word & 0x8000:
                            if word & 15 not in (0, 1, 2): valid = False  # noqa: E701
                            break
                        if not 0 < word & 0x1fff < 4095 or (arg != 65535 and str(arg) not in j['frames']): valid = False; break  # noqa: E701,E702
                        seq.append((arg, word & 0x1fff, word & 0x6000))
                    else: valid = False  # noqa: E701
                    if not valid or not seq: break  # noqa: E701
                    scripts.append((start, seq))
            if not scripts:
                scripts = [(None, [(int(n), 4, 0) for n in j['frames']])]
            ids = []
            for start, steps in scripts:
                seq = [(emit(folder, j, n, f, isbody), t) for n, t, f in steps]
                ids.append(len(sequences)); sequences.append(seq)  # noqa: E702
                meta.append(dict(family=family, resource=n, script=start, steps=steps, sequence=ids[-1], timing_verified=start is not None))
            return ids
        for n in range(10, 101): fx.append(resource('effects', n))  # noqa: E701
        folder = A / 'effects/099'; j = json.loads((folder / 'sprite.json').read_text())  # noqa: E702
        (c,) = j['frames']['61']['parts']
        source = Image.open(folder / f'frame_061_part_{c["offset"]:06x}_indexed.png')
        assert source.size == (64, 64) and not c['flags'] & 48
        vals = struct.unpack_from('<16H', rom, c['palette_offset']); cs = [(v & 31, (v >> 5) & 31, (v >> 10) & 31, 0) for v in vals]  # noqa: E702
        if cs not in palettes: palettes.append(cs)  # noqa: E701
        seq = []; rotations = [45 * k for k in range(8)]  # noqa: E702
        for angle in rotations:
            im = source.rotate(-angle, resample=Image.Resampling.NEAREST, fillcolor=0)
            frames.append([(c['x'], c['y'], add(im), palettes.index(cs))]); seq.append((len(frames) - 1, 3))  # noqa: E702
        big = fx[89][5]; sequences[big] = seq  # noqa: E702
        record = next(m for m in meta if m['sequence'] == big)
        record.update(steps=[(61, 3, 0)] * 8, rotations=rotations, timing_verified=False)
        body_first = len(frames)
        for n in range(94, 128): body.append(resource('sprites', n, True))  # noqa: E701
        assert len(palettes) <= 256
        return frames, sequences, fx, body, palettes, meta, body_first

    @staticmethod
    def all_append(sp, spec, positions, firstpage, original, root, images, A):
        frames, seqs, fx, body, palettes, meta, body_first = spec; first = len(sp.frames)  # noqa: E702
        bounds = []
        for parts in frames:
            f = clone(original.frames[0]); f.parts = []; f.hitboxes = []  # noqa: E702
            for x, y, i, p in parts:
                page, gx, gy = positions[i]; w, h = images[i].size; f.parts.append(HS.Part(x, y, firstpage + page, gx, gy, w, h, p << 8))  # noqa: E702
            sp.frames.append(f)
            bounds.append((min((p.x for p in f.parts), default=0), min((p.y for p in f.parts), default=0), max((p.x + p.w for p in f.parts), default=0), max((p.y + p.h for p in f.parts), default=0)))
        allslots = []
        for attr in range(1, 10):
            slots = []
            for pose in range(3):
                resource = (91, 94, 97, 100, 103, 106, 109, 115, 118, 121)[attr] + pose; seq = seqs[body[resource - 94][0]]; a = clone(original.anims[17 if pose == 1 else 16]); a.steps = []  # noqa: E702
                elapsed = 0; last = 0  # noqa: E702
                for frame, t in seq:
                    elapsed += t * 60 / 59.72750057; end = round(elapsed); a.steps.append([first + frame, max(1, end - last), original.anims[16].steps[0][2]]); last = end  # noqa: E702
                label = f'mars {attr} {pose}'.encode(); h = bytearray(a.head); h[0] = len(label); h[1:16] = label.ljust(15, b'\0'); a.head = bytes(h)  # noqa: E702
                slots.append(len(sp.anims)); sp.anims.append(a)  # noqa: E702
            allslots.append(slots)
        poses = []; desc = []  # noqa: E702
        for seq in seqs:
            desc.append((len(poses), len(seq), sum(t for f, t in seq))); poses.extend((first + f, t) for f, t in seq)  # noqa: E702
        out = ['#pragma once', 'namespace harmony::nathan {', f'constexpr unsigned kAllDssFirst={first},kAllDssBodyFirst={first+body_first},kAllDssEnd={len(sp.frames)};',
               'struct DssSequence {unsigned offset,count,ticks;};',
               'constexpr DssPose kAllPoses[] = {' + ','.join('{' + f'{f},{t}' + '}' for f, t in poses) + '};',
               'constexpr DssSequence kAllSequences[] = {' + ','.join('{' + ','.join(map(str, d)) + '}' for d in desc) + '};']
        for name, rows in [('kAllFx', fx), ('kAllBody', body)]:
            out.append('constexpr unsigned ' + name + '[][16] = {' + ','.join('{' + ','.join(map(str, row + [row[-1]] * (16 - len(row)))) + '}'for row in rows) + '};')
        wind = json.loads((A / 'effects/036/sprite.json').read_text())
        lookup = {int(key): frame for key, (frame, t) in zip(wind['frames'], seqs[fx[36 - 10][0]])}
        slashes = [[[82, 84, 86, 88], [89, 90, 93, 95], [97, 99, 103, 103], [105, 108, 113, 113]],
                   [[115, 117, 119, 121], [122, 123, 125, 127], [129, 131, 135, 135], [137, 140, 145, 145]],
                   [[147, 148, 150, 152], [154, 155, 156, 158], [160, 162, 164, 168], [170, 173, 178, 180]]]
        out.append('constexpr unsigned kWindSlashes[3][4][4] = {' + ','.join('{' + ','.join('{' + ','.join(str(first + lookup[k])for k in row) + '}'for row in pose) + '}'for pose in slashes) + '};')
        out.append('constexpr unsigned kWindChargeFrames[4] = {' + ','.join(str(first + lookup[k])for k in (7, 12, 17, 22)) + '};')
        out.append('constexpr unsigned kAllMarsSlots[10][3] = {{kMarsSlots[0],kMarsSlots[1],kMarsSlots[2]},' + ','.join('{' + ','.join(map(str, row)) + '}'for row in allslots) + '};')
        out.append('constexpr int kAllBounds[][4] = {' + ','.join('{' + ','.join(map(str, b)) + '}' for b in bounds) + '};')
        out += ['inline bool AllDssBody(unsigned f){return f>=kAllDssBodyFirst && f<kAllDssEnd;}', '}']
        (root / '.setup/package/src/src/nathan_all_dss_assets.h').write_text('\n'.join(out) + '\n')
        return dict(first_frame=first, body_first_frame=first + body_first, frame_count=len(frames), palette_count=len(palettes), sequences=meta, original_body_clips_preserved=82, new_melee_clips=27)

    @staticmethod
    def weapon_palettes(stage, spec):
        pals = spec[4] + [[(0, 0, 0, 0)] * 16 for _ in range(256 - len(spec[4]))]
        for name in ('f0', 'f1', 'f2'):
            folder = stage / 'data/opd/weapon/wp'; sp = HS.read_opd(folder / f'p_wp{name}.opd'); h, _ = HS.read_col(folder / sp.palette)  # noqa: E702
            HS.write_col(folder / sp.palette, h, pals)

    # ------------------------------------------------------------ nathan_palette_layers.split
    @staticmethod
    def split(sp, count, source, added_pages, firstpage):
        NONE = 0xFFFFFFFF
        source_cache = {}; images = []; ids = {}; pending = []; tintable = []  # noqa: E702

        def pixels(p):
            if p.page >= firstpage: return 128, added_pages[p.page - firstpage]  # noqa: E701
            if p.page not in source_cache: source_cache[p.page] = HS.read_csr(source / sp.textures[p.page].name)  # noqa: E701
            _, w, h, px, _ = source_cache[p.page]; return w, px  # noqa: E702
        for fi in range(count):
            original = sp.frames[fi]; body = [p for p in original.parts if p.flags >> 8 == 0]  # noqa: E702
            tintable.append(bool(body))
            if not body: continue  # noqa: E701
            coverage = set(); effects = []  # noqa: E702
            for p in original.parts:
                assert p.flags & 255 == 0, 'ROM builder pre-applies part flips'
                w, px = pixels(p)
                if p.flags >> 8 == 0:
                    coverage.update((p.x + x, p.y + y) for y in range(p.h) for x in range(p.w) if px[(p.gy + y) * w + p.gx + x])
                    continue
                tile = [px[(p.gy + y) * w + p.gx + x] for y in range(p.h) for x in range(p.w)]
                changed = False
                for y in range(p.h):
                    for x in range(p.w):
                        if tile[y * p.w + x] and (p.x + x, p.y + y) in coverage:
                            tile[y * p.w + x] = 0; changed = True  # noqa: E702
                if not any(tile): continue  # noqa: E701
                q = clone(p)
                if changed:
                    key = (p.w, p.h, bytes(tile))
                    if key not in ids:
                        ids[key] = len(images); im = Image.new('P', (p.w, p.h)); im.putdata(tile); images.append(im)  # noqa: E702
                    effects.append((q, ids[key]))
                else: effects.append((q, None))  # noqa: E701
            original.parts = body
            if effects: pending.append((fi, clone(original), effects))  # noqa: E701
        positions, npages = DN.pack([im.size for im in images]) if images else ([], 0)
        pages = [[0] * 16384 for _ in range(npages)]
        for im, (pg, gx, gy) in zip(images, positions):
            data = list(im.get_flattened_data() if hasattr(im, 'get_flattened_data') else im.getdata())
            for y in range(im.height): pages[pg][(gy + y) * 128 + gx:(gy + y) * 128 + gx + im.width] = data[y * im.width:(y + 1) * im.width]  # noqa: E701
        layers = [NONE] * count
        for fi, f, effects in pending:
            f.parts = []; f.hitboxes = []  # noqa: E702
            for p, index in effects:
                if index is not None:
                    pg, p.gx, p.gy = positions[index]; p.page = firstpage + len(added_pages) + pg  # noqa: E702
                f.parts.append(p)
            layers[fi] = len(sp.frames); sp.frames.append(f)  # noqa: E702
        return layers, tintable, pages

    # ------------------------------------------------------------ nathan_firewhip_assets.build
    @staticmethod
    def firewhip_build(rom, COTM, SOURCE, STAGE, OUT, ROOT, traces, config, game):
        FOOT_LINE_SHIFT = -1
        BODY = Path('data/opd/player/nathan/p_nathan.opd')
        EFFECT = COTM / 'effects/000'
        (ROOT / '.setup/package/src/src').mkdir(parents=True, exist_ok=True)
        OUT.mkdir(parents=True, exist_ok=True)
        folder = SOURCE / BODY.parent; dest = STAGE / BODY.parent; dest.mkdir(parents=True, exist_ok=True)  # noqa: E702
        for old in dest.glob("f_ndss*.csr"): old.unlink()  # noqa: E701
        sp = HS.read_opd(SOURCE / BODY)
        if len(sp.anims) > 31:
            sp.anims = sp.anims[:31]
            sp.frames = sp.frames[:max(f for a in sp.anims for f, *_ in a.steps) + 1]
            sp.textures = [t for t in sp.textures if not t.name.startswith('f_ndss')]
        original = clone(sp); assert len(sp.anims) == 31  # noqa: E702
        header, palettes = HS.read_col(folder / sp.palette)
        native = json.loads((EFFECT / 'sprite.json').read_text())
        paloff = native['palette_preview_offset']; values = struct.unpack_from('<16H', rom, paloff)  # noqa: E702
        firepalette = [(v & 31, (v >> 5) & 31, (v >> 10) & 31, 0) for v in values]
        used = max(p.flags >> 8 for f in original.frames for p in f.parts) + 1
        palettes[used] = firepalette
        images = []; ids = {}; pending = []  # noqa: E702

        def add(im):
            key = (im.size, im.tobytes())
            if key not in ids: ids[key] = len(images); images.append(im)  # noqa: E701,E702
            return ids[key]

        def native_parts(number):
            if number == 76: return []  # noqa: E701
            frame = native['frames'][str(number)]; parts = []  # noqa: E702
            for p in frame['parts']:
                im = Image.open(EFFECT / f'frame_{number:03d}_part_{p["offset"]:06x}_indexed.png').copy()
                if p['flags'] & 0x10: im = im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)  # noqa: E701
                if p['flags'] & 0x20: im = im.transpose(Image.Transpose.FLIP_TOP_BOTTOM)  # noqa: E701
                parts.append((p['x'], p['y'], add(im)))
            return parts

        def script(address):
            result = []
            while True:
                word, number = struct.unpack_from('<HH', rom, address); address += 4  # noqa: E702
                if word & 0x8000: return result  # noqa: E701
                assert word < 4095
                result.append((number, word))
        stand = script(0x479430)
        stand = [(stand[1][0], stand[0][1] + stand[1][1])] + stand[2:]
        crouch = script(0x479498)
        for source_slot, overlay, label in [(16, stand, b'fire whip'), (17, crouch, b'fire crouch')]:
            anim = clone(sp.anims[source_slot]); anim.steps = []  # noqa: E702
            assert len(overlay) == len(sp.anims[source_slot].steps)
            for (fr, delay, tail), (number, ticks) in zip(sp.anims[source_slot].steps, overlay):
                assert delay == ticks
                f = clone(original.frames[fr]); pending.append((len(sp.frames), native_parts(number), used))  # noqa: E702
                sp.frames.append(f); anim.steps.append([len(sp.frames) - 1, delay, tail])  # noqa: E702
            h = bytearray(anim.head); h[0] = len(label); h[1:16] = label.ljust(15, b'\0'); anim.head = bytes(h); sp.anims.append(anim)  # noqa: E702
        candidates = [i for i, (r, g, b, _) in enumerate(firepalette) if i and r >= g >= b and r >= 12]
        candidates.sort(key=lambda i: sum(firepalette[i][:3]))
        assert candidates
        for source_slot, rest, label in [(28, 0, b'fire spin'), (29, 2, b'fire crouchspin')]:
            idle = DANA.pixels(original, original.anims[rest].steps[-1][0], folder)
            bx0 = min(x for x, y in idle) - 3; bx1 = max(x for x, y in idle) + 3; by0 = min(y for x, y in idle) - 3  # noqa: E702
            anim = clone(original.anims[source_slot]); anim.steps = []  # noqa: E702
            for fr, delay, tail in original.anims[source_slot].steps:
                f = clone(original.frames[fr]); additions = []  # noqa: E702
                for p in f.parts:
                    _, w, h, px, _ = HS.read_csr(folder / original.textures[p.page].name)
                    im = Image.new('P', (p.w, p.h)); out = [0] * (p.w * p.h)  # noqa: E702
                    assert p.flags & 0xFF == 0
                    for y in range(p.h):
                        for x in range(p.w):
                            c = px[(p.gy + y) * w + p.gx + x]
                            if c and (p.x + x < bx0 or p.x + x > bx1 or p.y + y < by0):
                                rgb = palettes[p.flags >> 8][c][:3]
                                rank = min(len(candidates) - 1, max(0, round(sum(rgb) / 93 * (len(candidates) - 1))))
                                out[y * p.w + x] = candidates[rank]
                    if any(out): im.putdata(out); additions.append((p.x, p.y, add(im)))  # noqa: E701,E702
                pending.append((len(sp.frames), additions, used)); sp.frames.append(f)  # noqa: E702
                anim.steps.append([len(sp.frames) - 1, delay, tail])
            h = bytearray(anim.head); h[0] = len(label); h[1:16] = label.ljust(15, b'\0'); anim.head = bytes(h); sp.anims.append(anim)  # noqa: E702
        base_count = len(sp.frames)
        cast = clone(sp.anims[0]); cast.steps = []  # noqa: E702
        for step in DN.source_sequence({'source': 53}, COTM):
            f = clone(original.frames[0]); f.parts = []; parts = []  # noqa: E702
            for chunk in step['frame']['parts']:
                im = Image.open(step['folder'] / f'frame_{step["argument"]:03d}_part_{chunk["offset"]:06x}_indexed.png').copy()
                x, y = chunk['x'], chunk['y']
                if chunk['flags'] & 0x10: im = im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)  # noqa: E701
                if chunk['flags'] & 0x20: im = im.transpose(Image.Transpose.FLIP_TOP_BOTTOM)  # noqa: E701
                if step['flip_x']: im = im.transpose(Image.Transpose.FLIP_LEFT_RIGHT); x = -x - im.width  # noqa: E701,E702
                if step['flip_y']: im = im.transpose(Image.Transpose.FLIP_TOP_BOTTOM); y = -y - im.height  # noqa: E701,E702
                vals = struct.unpack_from('<16H', rom, chunk['palette_offset'])
                colors = [(v & 31, (v >> 5) & 31, (v >> 10) & 31, 0) for v in vals]
                pal = next((i for i, p in enumerate(palettes) if p == colors), None)
                if pal is None:
                    pal = used + 1
                    while any(pal == q for _, _, q in pending): pal += 1  # noqa: E701
                    palettes[pal] = colors
                parts.append((x, y, add(im), pal))
            for x, y, index, pal in parts: pending.append((len(sp.frames), [(x, y, index)], pal))  # noqa: E701
            sp.frames.append(f); cast.steps.append([len(sp.frames) - 1, step['delay'], original.anims[0].steps[0][2]])  # noqa: E702
        sp.anims.append(cast)
        mercury_slots, mercury_report = DANA.mercury_append(sp, original, palettes, rom, pending, add, COTM)
        base_count = len(sp.frames)
        card_specs = DN.card_prepare(palettes, rom, add)
        summon_specs = DANA.uranus_prepare(palettes, rom, add, COTM, config, traces)
        salamander_specs = DANA.salamander_prepare(palettes, rom, add, summon_specs, COTM, game)
        all_specs = DANA.all_prepare(rom, add, COTM)
        DANA.uranus_append.sizes = [im.size for im in images]
        positions, npages = DN.pack([im.size for im in images]); pages = [[0] * 16384 for _ in range(npages)]  # noqa: E702
        firstpage = len(sp.textures)
        for im, (pg, gx, gy) in zip(images, positions):
            px = list(im.getdata())
            for y in range(im.height): pages[pg][(gy + y) * 128 + gx:(gy + y) * 128 + gx + im.width] = px[y * im.width:(y + 1) * im.width]  # noqa: E701
        for fi, parts, palette in pending:
            overlays = []
            for x, y, index in parts:
                pg, gx, gy = positions[index]; im = images[index]  # noqa: E702
                overlays.append(HS.Part(x, y, firstpage + pg, gx, gy, im.width, im.height, palette << 8))
            sp.frames[fi].parts = overlays + sp.frames[fi].parts
        gold_palette = 16; white_palette = 80; gold_levels, white_levels = 64, 16  # noqa: E702
        goldvals = struct.unpack_from('<16H', rom, 0x456524)
        nativegold = [(v & 31, (v >> 5) & 31, (v >> 10) & 31) for v in goldvals]
        for white in (False, True):
            levels = white_levels if white else gold_levels
            for level in range(1, levels + 1):
                alpha = level * (256 // levels)
                palettes[(white_palette if white else gold_palette) + level - 1] = [
                    tuple((v * (256 - alpha) + t * alpha) >> 8 for v, t in zip(c[:3], (31, 31, 31) if white else nativegold[i])) + (c[3],)
                    for i, c in enumerate(palettes[0])]
        generated = ROOT / '.setup/package/src/src/nathan_dss_assets.h'
        generated.write_text(f'#pragma once\nnamespace harmony::nathan {{\nconstexpr unsigned kBaseFrames={base_count}, kGoldPalette={gold_palette}, kWhitePalette={white_palette}, kCostumePalette=96, kCastSlot=35;\nconstexpr unsigned kGoldLevels={gold_levels}, kWhiteLevels={white_levels};\nconstexpr float kCastSeconds={sum(d for _,d,_ in cast.steps)/60:.8f}f;\n}}\n')
        card_first = DANA.card_append(sp, card_specs, positions, firstpage, original, ROOT)
        summon_report = DANA.uranus_append(sp, summon_specs, positions, firstpage, original, ROOT, config)
        unsplit = clone(sp)
        layer_first = len(sp.frames)
        layers, tintable, mask_pages = DANA.split(sp, base_count, folder, pages, firstpage)
        pages.extend(mask_pages); npages = len(pages)  # noqa: E702
        with generated.open('a') as g:
            g.write('namespace harmony::nathan {\nconstexpr unsigned kBodyEffects[] = {' + ','.join(str(x) + 'u' for x in layers) + '};\nconstexpr bool kBodyTintable[] = {' + ','.join('true' if x else 'false' for x in tintable) + '};\n}\n')
        salamander_report = DANA.salamander_append(sp, salamander_specs, positions, firstpage, original, ROOT, images)
        all_report = DANA.all_append(sp, all_specs, positions, firstpage, original, ROOT, images, COTM)
        pageheader = HS.read_csr(folder / original.textures[0].name)[0]
        for i, px in enumerate(pages):
            name = f'f_ndss{i}.csr'; HS.write_csr(dest / name, pageheader, 128, 128, px); sp.textures.append(HS.Texture(name))  # noqa: E702
        for t in original.textures: shutil.copy2(folder / t.name, dest / t.name)  # noqa: E701
        reference_rgb = [(13, 20, 15), (0, 0, 0), (248, 248, 248), (57, 130, 8),
                         (57, 123, 85), (48, 50, 99), (24, 26, 72), (189, 206, 196),
                         (184, 207, 216), (121, 136, 156), (81, 98, 123), (48, 50, 99),
                         (255, 99, 226), (173, 90, 168), (156, 33, 135), (113, 156, 149)]
        custom = [tuple(round(v * 31 / 255) for v in rgb) + (0,) for rgb in reference_rgb]
        custom[0] = palettes[0][0]
        for i in range(96): palettes[96 + i] = list(palettes[i])  # noqa: E701
        palettes[96] = custom
        for white in (False, True):
            levels = white_levels if white else gold_levels
            start = 80 if white else 16
            for level in range(1, levels + 1):
                alpha = level * (256 // levels)
                palettes[96 + start + level - 1] = [tuple((v * (256 - alpha) + t * alpha) >> 8 for v, t in zip(c[:3], (31, 31, 31) if white else nativegold[index])) + (c[3],) for index, c in enumerate(custom)]
        lifted = set()
        for frame in (*sp.frames, *unsplit.frames):
            for part in frame.parts:
                if id(part) not in lifted: lifted.add(id(part)); part.y += FOOT_LINE_SHIFT  # noqa: E701,E702
        HS.write_col(dest / sp.palette, header, palettes); HS.write_opd(dest / BODY.name, sp)  # noqa: E702
        check_ = HS.read_opd(dest / BODY.name)
        assert check_.anims[:31] == original.anims
        assert [f.hitboxes for f in check_.frames[:base_count]] == [f.hitboxes for f in unsplit.frames[:base_count]]
        for old, new in [(16, 31), (17, 32), (28, 33), (29, 34)]:
            assert [d for _, d, _ in check_.anims[old].steps] == [d for _, d, _ in check_.anims[new].steps]
            assert [check_.frames[f].hitboxes for f, *_ in check_.anims[old].steps] == [check_.frames[f].hitboxes for f, *_ in check_.anims[new].steps]
        assert len(check_.anims) == 112
        assert len(check_.frames) == layer_first + sum(x != 0xFFFFFFFF for x in layers) + salamander_report["frame_count"] + all_report["frame_count"]
        assert len(check_.frames) < 65535
        unsplit.textures = clone(sp.textures)
        DANA.weapons(ROOT, SOURCE, STAGE, unsplit, mercury_slots, dest)
        with generated.open("a") as g:
            g.write("namespace harmony::nathan {\nconstexpr unsigned kMercurySlots[10][6] = {\n" + "\n".join("  {" + ",".join(map(str, row)) + "}," for row in mercury_slots) + "\n};\n}\n")
        for wid in ('f0', 'f1', 'f2'):
            rel = Path(f'data/opd/weapon/wp/p_wp{wid}.opd'); wp = HS.read_opd(STAGE / rel)  # noqa: E702
            f = clone(wp.frames[0]); f.parts = []; f.hitboxes = []; wp.frames.append(f)  # noqa: E702
            a = clone(wp.anims[0]); a.steps = [[len(wp.frames) - 1, 4094, wp.anims[0].steps[0][2]]]; wp.anims.append(a)  # noqa: E702
            assert len(wp.anims) == 33
            HS.write_opd(STAGE / rel, wp)
        DANA.weapon_palettes(STAGE, all_specs)
        report = {'slots': {'31': 'fire standing/air whip', '32': 'fire crouching whip', '33': 'fire standing spin', '34': 'fire crouching spin'},
                  'native_effect': 0, 'standing_script': '0x479430', 'crouching_script': '0x479498',
                  'spin_adaptation': 'Original spin pixels outside body bounds use the native fire palette',
                  'casting_slot': 35, 'casting_source': 53, 'casting_ticks': sum(d for _, d, _ in cast.steps), 'base_frames': base_count, 'frame_count': len(check_.frames), 'gold_palette': gold_palette, 'white_palette': white_palette, 'effect_layer_frames': sum(x != 0xFFFFFFFF for x in layers), 'palette_frame_variants': 0, 'palette_effect': 'Native DSS gold palette 0x08456524, 64 blend levels; 16 white fade levels; BGR file order',
                  'mercury_combinations': 10, 'mercury_body_slots': mercury_slots, 'mp_per_swing': [6, 2, 6, 8, 6, 6, 10, 10, 20, 40], 'str_percent': [105, 71, 110, 100, 110, 89, 87, 100, 122, 141],
                  'original_animation_steps_and_hitboxes_unchanged': True, 'timings_and_hitboxes_unchanged': True,
                  'card_illustration_frames': {'first': card_first, 'count': 40, 'source_gfx_table': '0866CFEC', 'source_palette_table': '0866D03C'}, 'new_texture_pages': npages, 'uranus': summon_report, 'salamander': salamander_report, 'all_dss': all_report}
        return report, mercury_report

    # ------------------------------------------------------------ the set-up nathan_rom_animations.build ends with
    @staticmethod
    def rom_package(rom, assets, simon_dir, art, tmp):
        """nathan_rom_animations.build: the body (test_cotm_nathan.DANA.build), copied into the staging package with
        the weapon sprites nathan_whip.py made in Nathan's package, then fit_whip, fit_spin and extend_spin."""
        out = tmp / 'nathan_rom'
        DN.build(rom, assets, simon_dir / 'data/opd/player/simon/p_simon.opd', art, out)
        root = tmp / 'game'
        pkg = root / '.setup/package/src/mods' / DANA.IDENT
        DANA.whip_main(simon_dir, [pkg])
        stage = tmp / 'nathan_rom_package'
        body_out = stage / 'data/opd/player/nathan'; body_out.mkdir(parents=True, exist_ok=True)  # noqa: E702
        for file in out.iterdir():
            if file.suffix in ('.opd', '.csr', '.col'): shutil.copy2(file, body_out / file.name)  # noqa: E701
        for wid in ('f0', 'f1', 'f2'):
            rel = Path(f'data/opd/weapon/wp/p_wp{wid}.opd'); target = stage / rel  # noqa: E702
            target.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(pkg / rel, target)  # noqa: E702
        DANA.fit_whip_main([stage])
        DN.fit_spin_main(stage / DANA.BODY)
        DANA.extend_spin_main([stage])
        return root, stage


# =========================================================================== Dana's headers, read back

HEADER_ORDER = ('nathan_dss_assets.h', 'nathan_card_swap_assets.h', 'nathan_uranus_assets.h',
                'nathan_salamander_assets.h', 'nathan_all_dss_assets.h')
POSE_LISTS = ('kJupiterFire', 'kDianaFire', 'kApolloBomb', 'kApolloBlast', 'kSaturnBat', 'kSaturnBatAttack',
              'kSaturnFire', 'kNeptuneFire', 'kFireImpact', 'kApolloBody', 'kCrashBody', 'kMarsBody0', 'kMarsBody1',
              'kMarsBody2', 'kMarsFire0', 'kMarsFire1', 'kMarsFire2', 'kCrashKnife', 'kCrashAxe', 'kCrashCross',
              'kCrashBible', 'kCrashJavelin', 'kCrashHoly', 'kCrashRock', 'kSummonEnter', 'kSummonFloat',
              'kSummonExit', 'kBlackDogAura')
HEADER_NAMES = frozenset(POSE_LISTS + (
    'kBaseFrames', 'kGoldPalette', 'kWhitePalette', 'kCostumePalette', 'kCastSlot', 'kGoldLevels', 'kWhiteLevels',
    'kCastSeconds', 'kBodyEffects', 'kBodyTintable', 'kMercurySlots', 'kCardArtFirst', 'kCardArtCount',
    'kSummonOpacity', 'kSummonBeamFrame', 'kSummonEffects', 'kSummonEffectFrames', 'kMovingShieldFrames',
    'kBlackDogAuraBounds', 'kSummonCores', 'kSummonParticles', 'kSummonTicks', 'kSalamanderArtFirst',
    'kSalamanderArtEnd', 'kMarsSlots', 'SalamanderBody', 'kAllDssFirst', 'kAllDssBodyFirst', 'kAllDssEnd', 'kAllPoses',
    'kAllSequences', 'kAllFx', 'kAllBody', 'kWindSlashes', 'kWindChargeFrames', 'kAllMarsSlots', 'kAllBounds'))
_TOKEN = re.compile(r"\s*(\{|\}|,|-?\d+\.\d+f|-?\d+u?|true|false|\w+\[\d+\])")


def _c_value(tok, names):
    if tok in ("true", "false"):
        return tok == "true"
    if tok.endswith("f"):
        return float(tok[:-1])
    m = re.fullmatch(r"(\w+)\[(\d+)\]", tok)
    if m:
        if m.group(1) not in names:
            raise ValueError("unknown name %s" % tok)
        return names[m.group(1)][int(m.group(2))]
    return int(tok.rstrip("u"))


def _c_init(text, names):
    """A C initializer ({..} nested, numbers, true/false, name[i]) -> nested lists."""
    toks, at = [], 0
    while at < len(text.rstrip()):
        m = _TOKEN.match(text, at)
        if not m:
            raise ValueError("cannot read %r" % text[at:at + 30])
        toks.append(m.group(1))
        at = m.end()

    def value(i):
        if toks[i] != "{":
            return _c_value(toks[i], names), i + 1
        out, i = [], i + 1
        while toks[i] != "}":
            v, i = value(i)
            out.append(v)
            if toks[i] == ",":
                i += 1
            elif toks[i] != "}":
                raise ValueError("expected , or }")
        return out, i + 1
    v, end = value(0)
    if end != len(toks):
        raise ValueError("text after the initializer")
    return v


def _c_shape(v, dims, name):
    if not dims:
        return
    if dims[0]:
        if not isinstance(v, list) or len(v) != int(dims[0]):
            raise ValueError("%s: %s entries, [%s] declared" % (name, len(v) if isinstance(v, list) else "no",
                                                                dims[0]))
    for x in v:
        _c_shape(x, dims[1:], name)


def parse_headers(texts):
    """Dana's generated headers {file: text} -> {name: value}: every constexpr scalar and array (as nested lists, with
    declared sizes checked and kMarsSlots[i] references resolved) and SalamanderBody's frame list. Any statement it
    does not know is an error, so nothing in a header can go unread."""
    names = {}

    def declare(name, v):
        if name in names:
            raise ValueError("%s: %s declared twice" % (file, name))
        names[name] = v
    for file in HEADER_ORDER:
        for stmt in " ".join(texts[file].split("\n")).split(";"):
            stmt = re.sub(r"^(\s|#pragma once|namespace harmony::nathan \{|\})*", "", stmt).strip()
            if not stmt:
                continue
            if re.fullmatch(r"struct \w+ ?\{ ?(unsigned|int) [\w,]+(; (unsigned|int) [\w,]+)*", stmt) or \
                    re.fullmatch(r"(unsigned|int) [\w,]+", stmt):
                continue   # struct declarations (split at their own ;)
            m = re.fullmatch(r"inline bool SalamanderBody\(unsigned f\) \{ return (f==\d+( \|\| f==\d+)*)", stmt)
            if m:
                declare("SalamanderBody", [int(x) for x in re.findall(r"\d+", m.group(1))])
                continue
            if stmt == "inline bool AllDssBody(unsigned f){return f>=kAllDssBodyFirst && f<kAllDssEnd":
                continue   # nothing but the two constants
            m = re.fullmatch(r"constexpr (?:unsigned|int|bool|float|SummonPose|DssPose|DssSequence|SummonCore|"
                             r"SummonParticle|SummonTick) (.*)", stmt)
            if not m:
                raise ValueError("%s: unknown statement %r" % (file, stmt[:80]))
            am = re.fullmatch(r"(\w+)((?:\[\w*\])+) = (\{.*\})", m.group(1))
            if am:
                v = _c_init(am.group(3), names)
                _c_shape(v, re.findall(r"\[(\w*)\]", am.group(2)), am.group(1))
                declare(am.group(1), v)
                continue
            for item in m.group(1).split(","):
                k, v = item.split("=")
                declare(k.strip(), _c_value(v.strip(), names))
    return names


def proxy_mismatches(p, h, only=None):
    """Every header value against report["proxy"] (by name, and the older summon keys): [what differs]. only: the
    names (and "summon.<key>") to compare, all when None."""
    bad = ["header name %s not read" % n for n in sorted(set(HEADER_NAMES) ^ set(h))]
    for n, v in sorted(h.items()):
        if only is not None and n not in only:
            continue
        if n not in p:
            bad.append(n + " not in the proxy report")
        elif json.dumps(p[n]) != json.dumps(v):
            bad.append(n)
    s = p.get("summon", {})
    for key, v in (("beam_frame", h.get("kSummonBeamFrame")), ("effects", h.get("kSummonEffects")),
                   ("effect_frames", h.get("kSummonEffectFrames")), ("shield", h.get("kMovingShieldFrames")),
                   ("black_dog_aura", h.get("kBlackDogAura")), ("cores", h.get("kSummonCores")),
                   ("enter_float_exit", [h.get("kSummonEnter"), h.get("kSummonFloat"), h.get("kSummonExit")])):
        if only is not None and "summon." + key not in only:
            continue
        if json.dumps(s.get(key)) != json.dumps(v):
            bad.append("summon." + key)
    return bad


def _mutate(v):
    if isinstance(v, bool):
        return not v
    if isinstance(v, int):
        return v + 1
    if isinstance(v, float):
        return v + 0.5
    v = list(v)
    if v:
        v[0] = _mutate(v[0])
    else:
        v.append(0)
    return v


SUMMON_KEYS = ("beam_frame", "effects", "effect_frames", "shield", "black_dog_aura", "cores", "enter_float_exit")


def check_proxy_against(p, texts, whose):
    try:
        h = parse_headers(texts)
    except (ValueError, KeyError, IndexError, TypeError) as e:
        check(False, "%s headers read back (%s)" % (whose, e))
        return
    bad = proxy_mismatches(p, h)
    check(not bad, "every report[\"proxy\"] value with a counterpart in %s headers is the header's (%d names, "
          "kAllMarsSlots %d rows)%s" % (whose, len(h), len(p.get("kAllMarsSlots", [])),
                                        "; differ: %s" % bad[:8] if bad else ""))
    summon = p.get("summon") if isinstance(p.get("summon"), dict) else {}
    absent = [n for n in sorted(h) + ["kAllMarsSlots", "kWindSlashes"] if n not in p] + \
        ["summon." + k for k in SUMMON_KEYS if k not in summon]
    if absent:
        check(False, "a changed or missing proxy value fails the comparison with %s headers (not tried: %s missing "
              "from the report)" % (whose, absent[:8]))
        return
    missed = []
    for n in sorted(h):
        q = dict(p)
        q[n] = _mutate(p[n])
        if n not in proxy_mismatches(q, h, {n}):
            missed.append(n)
    for key in SUMMON_KEYS:
        q = dict(p, summon=dict(p["summon"]))
        q["summon"][key] = _mutate(p["summon"][key])
        if "summon." + key not in proxy_mismatches(q, h, {"summon." + key}):
            missed.append("summon." + key)
    q = dict(p, kAllMarsSlots=p["kAllMarsSlots"][1:])
    if "kAllMarsSlots" not in proxy_mismatches(q, h, {"kAllMarsSlots"}):
        missed.append("kAllMarsSlots without its Salamander row")
    q = dict(p)
    del q["kWindSlashes"]
    if "kWindSlashes not in the proxy report" not in proxy_mismatches(q, h, {"kWindSlashes"}):
        missed.append("a missing key")
    check(not missed, "a changed or missing proxy value fails the comparison with %s headers (%d values tried)%s"
          % (whose, len(h) + 9, "; not caught: %s" % missed if missed else ""))


# =========================================================================== synthetic checks

def synthetic():
    raises(lambda: da.build(b"junk", None, None, None), "a short ROM is the module's error", "8 MB", da.CotmDssError)
    raises(lambda: da.build(bytes(8 << 20), None, None, None), "a ROM that is not CotM is the module's error",
           "Circle of the Moon", da.CotmDssError)
    raises(lambda: da._script(b"\x05\x00\x00\x00" * 8, 0, "s"), "an unterminated script is refused", "out of range",
           da.CotmDssError)
    raises(lambda: da._script(b"\x05\x20\x00\x00\x00\x80\x00\x00", 0, "s"), "a flipped fire-whip step is refused",
           "script step", da.CotmDssError)
    check(da._script(b"\x05\x20\x03\x00\x00\x80\x00\x00", 0, "s", flips=True) == [(0x2005, 3)],
          "a flipped Salamander step is read with its flips")
    raises(lambda: da._script(b"\x00\x00\x03\x00\x00\x80\x00\x00", 0, "s", flips=True),
           "a zero-tick Salamander step is refused (Dana's 0 < ticks)", "script step", da.CotmDssError)
    raises(lambda: da._rgb5(bytes(40), 20), "a palette read past the data is refused", "out of range", da.CotmDssError)
    raises(lambda: da._page(bytes(100), "x.csr"), "a short page is refused", "short page", da.CotmDssError)
    raises(lambda: da._col(bytes(100), "x.col"), "a short palette file is refused", "short palette", da.CotmDssError)
    raises(lambda: da.Sprite(b"not an opd at all" * 4, "x.opd"), "a damaged sprite file is the module's error",
           "x.opd", da.CotmDssError)
    # blends and the pixel set
    base = [(i, 31 - i, i // 2, 0) for i in range(16)]
    check(da._blend(base, [(31, 31, 31)] * 16, 16, 16) == [(31, 31, 31, 0)] * 16 and
          da._blend(base, [(0, 0, 0)] * 16, 64, 1)[3] == ((3 * 252) >> 8, (28 * 252) >> 8, 0, 0),
          "palette blends as Dana's (alpha = level * 256 // levels, >> 8)")
    page = bytes([0, 1, 0, 2] + [0] * 12)
    f = da.Frame(b"", [], [da.Part(-2, 5, 0, 0, 0, 4, 1, 0)])
    check(da._pixels(f, lambda p: (16, page)) == {(-1, 5), (1, 5)}, "the drawn pixel set (non-zero indices)")
    check(da._box([(0, 0), (3, 1)]) == (0, -4, 4, 10) and da._box([(0, 0), (1, 20)]) == (0, 0, 2, 21),
          "whip boxes at least 10 high, centred (nathan_whip_hitboxes.box)")
    # malformed parts, pages and images
    raises(lambda: da._pixels(da.Frame(b"", [], [da.Part(0, 0, 0, 14, 0, 4, 1, 0)]), lambda p: (16, page)),
           "a part past its page's right edge is refused", "outside its page", da.CotmDssError)
    raises(lambda: da._pixels(da.Frame(b"", [], [da.Part(0, 0, 0, 0, -1, 4, 1, 0)]), lambda p: (16, page)),
           "a part at a negative page row is refused", "outside its page", da.CotmDssError)
    raises(lambda: da._pixels(da.Frame(b"", [], [da.Part(0, 0, 0, -2, 0, 4, 1, 0)]), lambda p: (16, page)),
           "a part at a negative page column is refused", "outside its page", da.CotmDssError)
    raises(lambda: da._pixels(da.Frame(b"", [], [da.Part(0, 0, 0, 4, 0, -2, 1, 0)]), lambda p: (16, page)),
           "a part with a negative width is refused", "negative size", da.CotmDssError)
    raises(lambda: da._pixels(da.Frame(b"", [], [da.Part(0, 0, 0, 0, 0, 1, -1, 0)]), lambda p: (16, page)),
           "a part with a negative height is refused", "negative size", da.CotmDssError)
    import types
    no_parts = types.SimpleNamespace(frames=[da.Frame(b"", [], [])])
    raises(lambda: da._overlays(types.SimpleNamespace(resource=lambda *a: None), None, None, no_parts, None, None,
                                None, None), "a D5 body with no parts is the module's error", "no parts",
           da.CotmDssError)
    row255 = types.SimpleNamespace(frames=[da.Frame(b"", [], [da.Part(0, 0, 0, 0, 0, 1, 1, 255 << 8)])])
    raises(lambda: da._overlays(types.SimpleNamespace(resource=lambda *a: None), None, None, row255, None, None,
                                None, None), "a D5 body using palette row 255 is the module's error (no row after it)",
           "palette row 255", da.CotmDssError)
    many = object.__new__(da.Sprite)
    many.frames, many.anims = [None] * 65535, []
    raises(lambda: many.to_bytes("x.opd"), "65535 frames are refused (Dana asserts fewer)", "too many frames",
           da.CotmDssError)
    actor = dict(bank=1, frame=2, sx=256, sy=128, angle=0, id=4, x=5, y=6)
    check(da._trace_actor(actor, 0, 0) == (1, 2, 256, 128, 0, 4, 5, 6), "a summon trace actor is read")
    check(da._trace_actor(dict(actor, sx=-256), 0, 0)[2] == -256,
          "a negative sx on a non-core actor is read as given (not mirrored: the tracers read sx as unsigned 16-bit, "
          "so a real trace never has one; a hand-made one is drawn at 256/max(1, sx) and is usually refused as "
          "scaled past 4096 px)")
    check(da._core_record(3, 7, 9, -68, -148, 256, 128) == (9, -68, -148, 256, 128), "a summon core record")
    for key in ("sx", "sy"):
        raises(lambda: da._core_record(3, 7, 9, 0, 0, *((-1, 256) if key == "sx" else (256, -1))),
               "a summon core actor with a negative %s is refused (written as u32)" % key, "negative scale",
               da.CotmDssError)
    raises(lambda: da._trace_actor(dict(actor, sx=1.5), 3, 7), "a summon trace actor with a fractional sx is refused",
           "whole number", da.CotmDssError)
    raises(lambda: da._trace_actor({k: v for k, v in actor.items() if k != "id"}, 3, 7),
           "a summon trace actor without an id is refused", "malformed actor", da.CotmDssError)
    check(da._pad16("kAllFx", [[1], [2, 3]]) == [[1] * 16, [2] + [3] * 15], "kAllFx/kAllBody rows padded to 16")
    check(len(da._pad16("kAllFx", [list(range(16))])[0]) == 16, "a 16-entry kAllFx row is kept")
    raises(lambda: da._pad16("kAllFx", [list(range(17))]), "a kAllFx row longer than 16 is refused", "longer than 16",
           da.CotmDssError)
    raises(lambda: da._pad16("kAllBody", [[1], []]), "an empty kAllBody row is the module's error", "empty",
           da.CotmDssError)
    raises(lambda: da._csr(bytes(0x230), bytes([16]) + bytes(16383), "x.csr"),
           "a pixel index above 15 is refused for a 4-bit page (Dana's write_csr asserts)", "above 15", da.CotmDssError)
    hdr8 = bytearray(0x230)
    hdr8[0x24] = 1
    raises(lambda: da._csr(bytes(hdr8), bytes(16384), "x.csr"), "a page header error is the module's error", "x.csr",
           da.CotmDssError)
    check(da._csr(bytes(0x230), bytes(range(16)) * 1024, "x.csr") == ss.csr_bytes(bytes(0x230), 128, 128,
                                                                                bytes(range(16)) * 1024),
          "a 4-bit page as sotn_sprites.csr_bytes")
    raises(lambda: da._pack([(4, 4), (0, 3)]), "a zero-size image is refused before packing", "zero-size",
           da.CotmDssError)
    raises(lambda: da._pack([(129, 4)]), "an image wider than a page is the module's error", "does not fit",
           da.CotmDssError)
    check(da._pack([(4, 4), (8, 2)]) == cn.pack([(4, 4), (8, 2)]), "packing as cotm_nathan.pack")
    shared = da.Part(0, 5, 0, 0, 0, 1, 1, 0)
    lift = [da.Frame(b"", [], [shared, da.Part(0, 7, 0, 0, 0, 1, 1, 0)]), da.Frame(b"", [], [shared])]
    da._lift(lift, -1)
    check(shared.y == 4 and lift[0].parts[1].y == 6, "the foot-line lift moves a part shared by two frames once")
    saved ={k: sys.modules.get(k) for k in ("PIL", "PIL.Image")}
    old_pil = types.ModuleType("PIL")
    old_pil.Image = types.ModuleType("PIL.Image")
    sys.modules["PIL"], sys.modules["PIL.Image"] = old_pil, old_pil.Image
    try:
        raises(da._pil, "a Pillow without Image.Resampling (before 9.1) is refused", "9.1", da.CotmDssError)
    finally:
        for k, v in saved.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v
    hd = parse_headers({'nathan_dss_assets.h': '#pragma once\nnamespace harmony::nathan {\nconstexpr unsigned kA=1,'
                        ' kB=2u;\nconstexpr float kC=0.5f;\nconstexpr unsigned kD[2][2] = {\n  {1,2},\n  {3,4},\n};'
                        '\n}\n',
                        'nathan_card_swap_assets.h': 'struct DssPose { unsigned frame,ticks; };\n'
                        'constexpr DssPose kE[] = {{kD[1],2}};\nconstexpr bool kF[] = {true,false};\n',
                        'nathan_uranus_assets.h': '', 'nathan_salamander_assets.h':
                        'inline bool SalamanderBody(unsigned f) { return f==7 || f==9; }\n',
                        'nathan_all_dss_assets.h': 'constexpr unsigned kG[1][3] = {{kD[0],5,6}};\n'})
    check(hd == {'kA': 1, 'kB': 2, 'kC': 0.5, 'kD': [[1, 2], [3, 4]], 'kE': [[[3, 4], 2]], 'kF': [True, False],
                 'SalamanderBody': [7, 9], 'kG': [[[1, 2], 5, 6]]}, "the header reader (scalars, arrays, references)")
    raises(lambda: parse_headers(dict.fromkeys(HEADER_ORDER, 'constexpr unsigned kX[3] = {1,2};')),
           "the header reader checks declared sizes", "declared", ValueError)
    raises(lambda: parse_headers(dict.fromkeys(HEADER_ORDER, 'static int kX = 1;')),
           "the header reader refuses a statement it does not know", "unknown statement", ValueError)
    twice = dict.fromkeys(HEADER_ORDER, '')
    twice[HEADER_ORDER[0]], twice[HEADER_ORDER[-1]] = 'constexpr unsigned kX=1;', 'constexpr unsigned kX[1] = {2};'
    raises(lambda: parse_headers(twice), "the header reader refuses a name declared twice across the headers",
           "declared twice", ValueError)
    malformed = dict.fromkeys(HEADER_ORDER, 'constexpr unsigned kX[][] = {{1},2};')
    raises(lambda: parse_headers(malformed), "a malformed header array is a TypeError", "", TypeError)
    seen = []
    real_check = globals()["check"]
    globals()["check"] = lambda ok, what: seen.append((ok, what))
    try:
        check_proxy_against({}, malformed, "malformed")
    finally:
        globals()["check"] = real_check
    check(len(seen) == 1 and not seen[0][0] and "malformed headers read back" in seen[0][1],
          "check_proxy_against reports a malformed header array as one failed check (%s)" % seen)
    if Image is None:
        print("skip: Pillow is not installed (split against Dana's needs it)")
        return
    # nathan_palette_layers.split on a small synthetic sprite, against the transcription
    import random
    rnd = random.Random(11)
    src = [rnd.choice([0, 0, 3, 5, 9]) for _ in range(16384)]
    added = [[rnd.choice([0, 0, 0, 4, 7]) for _ in range(16384)]]
    frames = []
    for i in range(12):
        parts = []
        for k in range(rnd.randint(0, 4)):
            pal = rnd.choice([0, 0, 5, 9])
            w, h = rnd.choice([(8, 8), (16, 8), (16, 16)])
            parts.append(HS.Part(rnd.randint(-12, 4), rnd.randint(-20, 0), rnd.choice([0, 1]), rnd.randrange(0, 112),
                                 rnd.randrange(0, 112), w, h, pal << 8, bytes(range(6))))
        frames.append(HS.Frame(bytes(range(45)), [(1, 2, 3, 4)] if i % 3 else [], parts))
    tmp = Path(tempfile.mkdtemp(prefix="cotm_dss_syn_"))
    try:
        HS.write_csr(tmp / "p0.csr", bytes(0x230), 128, 128, src)
        hs = HS.Sprite(b"", 0, b"", b"", b"", [HS.Texture("p0.csr")], b"", clone(frames), b"", [])
        mine = object.__new__(da.Sprite)
        mine.frames = [da.Frame(f.head, list(f.hitboxes), [da.Part(p.x, p.y, p.page, p.gx, p.gy, p.w, p.h, p.flags,
                                                                     p.tail) for p in f.parts]) for f in frames]
        mine.anims = []
        theirs = DANA.split(hs, 12, tmp, added, 1)
        ours = da._split(mine, 12, lambda pg: (128, src) if pg == 0 else (128, added[0]), added, 1)
        same = theirs[0] == ours[0] and theirs[1] == ours[1] and [list(p) for p in ours[2]] == theirs[2] and \
            len(hs.frames) == len(mine.frames) and all(
                a.head == b.head and a.hitboxes == b.boxes and
                [(p.x, p.y, p.page, p.gx, p.gy, p.w, p.h, p.flags, p.tail) for p in a.parts] ==
                [(p.x, p.y, p.page, p.gx, p.gy, p.w, p.h, p.flags, p.tail) for p in b.parts]
                for a, b in zip(hs.frames, mine.frames))
        check(same, "palette layer split of a synthetic sprite as nathan_palette_layers.split (%d layers, %d mask "
              "pages)" % (sum(x != da.NONE for x in ours[0]), len(ours[2])))
        bad = object.__new__(da.Sprite)
        bad.frames = [da.Frame(b"", [], [da.Part(0, 0, 0, 0, 0, 4, 4, 0), da.Part(0, 0, 0, 120, 0, 16, 4, 5 << 8)])]
        raises(lambda: da._split(bad, 1, lambda pg: (128, src), [], 1), "a part outside its page is refused by the "
               "palette layer split", "outside its page", da.CotmDssError)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# =========================================================================== ROM checks

def real_rom(tmp):
    rom = tcn.load_rom()
    if rom is None:
        print("skip: the Circle of the Moon (USA) zip is not here (%s)" % tcn.COTM_ZIP)
        return
    simon = os.path.join(tcn.SIMON_DATA, "opd", "player", "simon")
    need = [os.path.join(simon, n) for n in cn.SIMON_FILES] + \
        [os.path.join(tcn.SIMON_DATA, "opd", "weapon", "wp", n) for n in
         ("p_wpaa.opd", "p_wpab.opd", "p_wpac.opd", "c_wpaa.col", "f_wpaa.csr")] + \
        [os.path.join(GAME_DATA, "opd", "skill", "uy", "p_uy0%d.opd" % k) for k in range(3)] + \
        [os.path.join(tcn.DIVE_KICK, n) for n in cn.DIVE_KICK_FILES]
    missing = [p for p in need if not os.path.isfile(p)]
    if missing:
        print("skip: inputs missing (%s)" % missing[0])
        return
    read, game_read = ss.folder_reader(tcn.SIMON_DATA), ss.folder_reader(GAME_DATA)
    dive = {n: Path(tcn.DIVE_KICK, n).read_bytes() for n in cn.DIVE_KICK_FILES}
    t0 = time.perf_counter()
    lib = cn.Library(rom)
    body, _ = cn.body_sprite(lib, read, dive)
    traces = ct.all_traces(rom)
    t1 = time.perf_counter()
    files, rep = da.build(lib, read, game_read, dive, traces=traces, body=body)
    t2 = time.perf_counter()
    print("     D5 body + traces %.1f s; DSS art %.1f s: %d files, %d frames, %d animations, %d images" %
          (t1 - t0, t2 - t1, len(files), rep["proxy"]["frames"], rep["proxy"]["animations"], rep["images"]))
    for n in sorted(files):
        if not n.endswith(".csr") or n.endswith("f_wpf0.csr"):
            print("     %-40s %8d bytes  sha256 %s" % (n, len(files[n]), sha(files[n])))
    p = rep["proxy"]
    print("     kBaseFrames %d, kCastSlot %d, kCardArtFirst %d, summon first frame %d, %d body effect layers" %
          (p["kBaseFrames"], p["kCastSlot"], p["kCardArtFirst"], p["summon"]["first_frame"],
           sum(x != da.NONE for x in p["kBodyEffects"])))
    check(len(p["kAllMarsSlots"]) == 10 and p["kAllMarsSlots"][0] == p["kMarsSlots"],
          "kAllMarsSlots has ten rows, attribute 0 (Salamander) being kMarsSlots")
    check_proxy_against(p, rep["headers"], "the module's own")
    check(json.loads(json.dumps(p)) is not None, "report[\"proxy\"] is plain JSON")
    t3 = time.perf_counter()
    again = da.build(lib, read, game_read, dive, traces=traces, body=body)
    check(again == (files, rep), "a second run gives the same bytes and report (%.1f s)" % (time.perf_counter() - t3))
    check(da.build(rom, read, game_read, dive)[0] == files, "the ROM bytes alone (body and traces made inside) "
          "give the same files")
    # errors on real inputs
    short = dict(body)
    doc = ss.OpdDoc(body[cn.BODY_OPD])
    doc.anims = doc.anims[:30]
    short[cn.BODY_OPD] = doc.to_bytes()
    raises(lambda: da.build(lib, read, game_read, dive, traces=traces, body=short), "a body without 31 slots is "
           "refused", "31", da.CotmDssError)
    stale = dict(traces)
    stale[3] = dict(traces[3], rom_sha1="0" * 40)
    raises(lambda: da.build(lib, read, game_read, dive, traces=stale, body=body), "a stale summon trace is refused",
           "Stale", da.CotmDssError)
    raises(lambda: da.build(lib, read, game_read, dive, traces={k: v for k, v in traces.items() if k != 5}, body=body),
           "a missing summon trace is refused", "trace 5", da.CotmDssError)

    def no_wp(rel):
        if rel.endswith("p_wpab.opd"):
            raise OSError("not there")
        return read(rel)
    raises(lambda: da.build(lib, no_wp, game_read, dive, traces=traces, body=body), "a missing Simon weapon sprite is "
           "refused by name", "p_wpab.opd", da.CotmDssError)

    def no_uy(rel):
        if rel.endswith("p_uy01.opd"):
            raise OSError("not there")
        return game_read(rel)
    raises(lambda: da.build(lib, read, no_uy, dive, traces=traces, body=body), "a missing base-game Item Crash sprite "
           "is refused by name", "p_uy01.opd", da.CotmDssError)

    def short_col(rel):
        return read(rel)[:100] if rel.endswith("c_wpaa.col") else read(rel)
    raises(lambda: da.build(lib, short_col, game_read, dive, traces=traces, body=body), "a short c_wpaa.col is refused",
           "c_wpaa.col: short palette file", da.CotmDssError)
    bare = dict(body)
    doc = ss.OpdDoc(body[cn.BODY_OPD])
    doc.textures = []
    bare[cn.BODY_OPD] = doc.to_bytes()
    raises(lambda: da.build(lib, read, game_read, dive, traces=traces, body=bare), "a body OPD without texture pages "
           "is refused", "no texture pages", da.CotmDssError)

    def bad_trace(k, change):
        frames = [list(f) for f in traces[k]["frames"]]
        change(frames)
        out = dict(traces)
        out[k] = dict(traces[k], frames=frames)
        return out

    def str_id(frames):
        t = next(t for t in range(len(frames)) if frames[t] and t + da.SUMMON_VISUALS["cast_entrance_ticks"] <
                 da.SUMMON_VISUALS["timeline_ticks"])
        frames[t][0] = dict(frames[t][0], id="7")
    raises(lambda: da.build(lib, read, game_read, dive, traces=bad_trace(4, str_id), body=body),
           "a summon actor whose id is not a number is refused", "not a whole number", da.CotmDssError)

    def not_dict(frames):
        frames[1] = [5] + frames[1][1:]
    raises(lambda: da.build(lib, read, game_read, dive, traces=bad_trace(2, not_dict), body=body),
           "a summon trace whose first actor is not a record is refused", "not drawn from", da.CotmDssError)

    def not_list(frames):
        frames[3] = 7
    raises(lambda: da.build(lib, read, game_read, dive, traces=bad_trace(6, not_list), body=body),
           "a summon trace tick that is not a list is refused", "not a list", da.CotmDssError)
    if Image is None:
        print("skip: Pillow is not installed (the transcription needs it)")
        return
    if not os.path.isfile(os.path.join(DANA_NATHAN, "config", "nathan_summon_visuals.json")):
        print("skip: Dana's repo is not here (%s)" % DANA_NATHAN)
        return
    config = json.loads(Path(DANA_NATHAN, "config", "nathan_summon_visuals.json").read_text())
    check(config["timeline_ticks"] == da.SUMMON_VISUALS["timeline_ticks"] and
          tuple(config["visual_clip"]) == da.SUMMON_VISUALS["visual_clip"] and
          tuple(c["core"] for c in config["creatures"]) == da.SUMMON_VISUALS["cores"] and
          config["opacity"] == da.SUMMON_VISUALS["opacity"] and
          config["cast_entrance_ticks"] == da.SUMMON_VISUALS["cast_entrance_ticks"] and
          config["tick_hz"] == da.SUMMON_VISUALS["tick_hz"] and
          [c["resource"] for c in config["creatures"]] == list(range(80, 90)),
          "the summon visuals as Dana's config/nathan_summon_visuals.json")
    tmp = Path(tmp)
    t4 = time.perf_counter()
    drom = DN.Rom(rom)
    assets = tmp / "cotm"
    DN.sprites(drom, assets / "sprites")
    effects, _missing = DN.effect_records(drom)
    DN.sprites(drom, assets / "effects", effects, only=set(range(101)))
    tdir = tmp / "cotm_summon_trace"
    tdir.mkdir()
    for a, tr in traces.items():
        (tdir / ("%d.json" % a)).write_bytes(ct.trace_json(tr))
    simon_dir = Path(tcn.SIMON_DATA).parent
    root, source = DANA.rom_package(rom, assets, simon_dir, Path(tcn.DIVE_KICK), tmp)
    t5 = time.perf_counter()
    stage = tmp / "nathan_firewhip_package"
    game_root = Path(GAME_DATA).parent.parent
    report, mercury = DANA.firewhip_build(rom, assets, source, stage, tmp / "nathan_firewhip", root, tdir, config,
                                          game_root)
    t6 = time.perf_counter()
    dana = {}
    for sub in ("data/opd/player/nathan", "data/opd/weapon/wp"):
        for f in (stage / sub).iterdir():
            dana[sub + "/" + f.name] = f.read_bytes()
    print("     transcription: extraction + D5 + weapon fits %.1f s, DSS chain %.1f s" % (t5 - t4, t6 - t5))
    diff = sorted(n for n in set(dana) | set(files) if dana.get(n) != files.get(n))
    body_opd = "data/opd/player/nathan/p_nathan.opd"
    check(diff == [body_opd], "every file byte for byte as Dana's chain but the body sprite (%d files: body OPD/COL, %d "
          "DSS pages, the D5 pages, three weapon sprites, weapon COL and page)%s" % (
              len(dana), sum("f_ndss" in n for n in dana), "; differ: %s" % diff[:6] if diff != [body_opd] else ""))
    # The body sprite differs on purpose in the summon cores only: Dana's chain clips every frame from the first
    # summon timeline to the last to the view (visual_clip), which cut the cores of summons 2-10 (they lie between
    # the timelines: the user saw the Thunderbird cut off, 2026-11-25); ours keeps every core part whole.
    ours_sp, dana_sp = da.Sprite(files[body_opd], body_opd), da.Sprite(dana[body_opd], body_opd)
    cores = sorted({c[0] for row in p["kSummonCores"] for c in row if c[0]})
    other = [n for n in range(max(len(ours_sp.frames), len(dana_sp.frames))) if n not in cores and (
        n >= len(ours_sp.frames) or n >= len(dana_sp.frames) or
        [tuple(getattr(x, k) for k in da.Part.__slots__) for x in ours_sp.frames[n].parts] !=
        [tuple(getattr(x, k) for k in da.Part.__slots__) for x in dana_sp.frames[n].parts])]
    check(len(cores) == 10 and not other, "the body sprite: every frame as Dana's but the ten summon cores (%s)" % (
        "other frames differ: %s" % other[:6] if other else "frames %s" % cores))
    bird = da.SUMMON_VISUALS["cores"][7]
    native = lib.resource("effects", 87).frames[bird]["parts"]
    tb = [c for c in cores if len(ours_sp.frames[c].parts) == len(native) and
          max(x.y + x.h for x in ours_sp.frames[c].parts) == max(c2.y + c2.h for c2 in native)]
    check(tb and all(len(ours_sp.frames[c].parts) >= len(dana_sp.frames[c].parts) for c in cores),
          "the summon cores keep all their parts (the Thunderbird's lower part to y %d, which Dana's chain cut at %d)" % (
              max(c2.y + c2.h for c2 in native), da.SUMMON_VISUALS["visual_clip"][3]))
    gen = root / ".setup/package/src/src"
    for name, text in rep["headers"].items():
        check((gen / name).read_text() == text, "%s as Dana's" % name)
    check_proxy_against(p, {name: (gen / name).read_text() for name in HEADER_ORDER}, "Dana's (transcription's)")
    for s in report["salamander"]["sequences"]:
        if "source" in s:
            s["source"] = "assets/data/" + Path(s["source"]).relative_to(Path(GAME_DATA)).as_posix()
    check(rep["report"] == report, "report.json as Dana's")
    check(rep["mercury_assets"] == mercury, "mercury_assets.json as Dana's")
    effects_line = (gen / "nathan_dss_assets.h").read_text().split("kBodyEffects[] = {")[1].split("}")[0]
    check([int(x[:-1]) for x in effects_line.split(",")] == p["kBodyEffects"] and
          p["kCardArtFirst"] == report["card_illustration_frames"]["first"] and
          p["summon"]["first_frame"] == report["uranus"]["first_frame"] and p["kBaseFrames"] == report["base_frames"],
          "the proxy numbers match Dana's headers and report")


def main():
    tmp = tempfile.mkdtemp(prefix="cotm_dss_")
    try:
        synthetic()
        real_rom(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("\n%d failed" % len(FAILS) if FAILS else "\nall passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
