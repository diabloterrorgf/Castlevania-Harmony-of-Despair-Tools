"""Castlevania: Circle of the Moon's Cerberus (enemy 68, the Catacombs boss) as HoD art, made from the player's own
USA ROM and the player's own official DLC (nothing of either game is shipped): the CotM enemies mod's converter
`cotm-cerberus-art` (CATACOMBS_PORT.md §5, chapter step C4).

A clean port of DanaCrysalis's builder (CVHDmods, mods/catacombs/tools/cerberus_art.py, ported with permission), read
from its source and never run. Dana's art moved through 16 builds (CATACOMBS_NOTES.md "Cerberus boss"); only the final
layout is ported:
  body sprite   p_Cm068.opd, c_Cm068.col, f_Cm068_NN.csr   cerberus_art.build: 84 poses composited from the body sheet,
                                                          the head (turned for the laser), the resting tail and the
                                                          crouch / leap overlays; cut on a 32 px grid anchored at the
                                                          feet, identical blocks shared, 16 blocks a 128 x 128 page;
                                                          one blank frame (one transparent block); 128 animations
                                                          (ANIM: walk 0, walk_open 1, stand 2, rear 3, crouch 4,
                                                          crouch_open 5, leap 6, lowered 7, aim_open 8-38, aim_closed
                                                          39-69, walk_frame 70-77, walk_open_frame 78-85, then blank)
  palettes      c_Cm068.col                               3 sets (walk, laser, orbs): CotM bank 8 with bank 9's shades
                                                          3-7 moved into bank 8's free slots 8, 11, 13, 14, 15
  shot sprite   p_Cm068s.opd, c_Cm068s.col, f_Cm068s_NN.csr  cerberus_art.build_shots (for dllshotCm068 and both
                                                          souls): the small orb at 6 scales (boxed, then unboxed for the
                                                          fade), the blue orb, flare, puff, flash, 4 bolts, an invisible
                                                          beam hit box, the beam's three 64 px pieces, CotM's explosion
                                                          (SHOT_ANIM); palettes: orb banks 8 / 10 / 11, the beam's, the
                                                          explosion's
  Compendium    384 x 272 picture                         the walking pose (cerberus_art.picture), scaled and centred as
                                                          catacombs_enemies.picture_canvas does
The beam pieces are straight: the shot stretches and turns them (Dana's build 5; the pieces turned in the art, builds
3-4, left seams). The aim poses are the head turned to the BEAM's angle at 31 angles x 2 mouth states (build 9). On
Legion's layers the module asks for FRAME numbers (build 11's calibration), so the frame order is part of the layout.

Every sprite file is byte for byte what Dana's builder writes, checked by test_cotm_cerberus_art.py against a
transcription of it. The Compendium picture's pixels are Dana's canvas; the file is written as the Enemy Maker writes
portraits (32-bit ARGB with alpha, dds.encode_argb), not Dana's DXT1 (CATACOMBS_PORT.md R5).

Inputs (all the player's own):
  rom        the USA ROM (bytes, or an opened hodlib.dumps.GbaRom): game code AAME, SHA-1 d661b01e...c522
  read(rel)  the official DLC 02's (9CF52007...58, Legion's) data/ folder: rel like "enemy/DLL_region/p_region.opd"
             (hodlib.sotn_sprites.folder_reader makes one)
Every function returns bytes (or {file name: bytes}); nothing is written. Errors are cotm_gfx.CotmGfxError.
The picture needs numpy (dds.encode_argb); the rest is the standard library.
"""
import hashlib
import math
import re
import struct

from . import cotm_enemy_art as ea
from . import cotm_gfx as cg
from . import sotn_sprites as ss

__all__ = ["CotmCerberusArtError", "sheet_frames", "palette_sets", "poses", "shot_frames", "body_sprite",
           "shot_sprite", "compendium_canvas", "compendium_picture", "build", "CERBERUS", "STEM", "SHOT_NAME",
           "TEMPLATE_PACKAGE", "TEMPLATE_FOLDER", "TEMPLATE_FILES", "TEMPLATE_SHA256", "ANIM", "SHOT_ANIM",
           "BODY_ANIMS", "SHOT_ANIMS", "HEAD_ANGLES", "ORB_SCALES", "BEAM_PIECE"]

CotmCerberusArtError = cg.CotmGfxError       # (one error type for the readers and the art)
_need = cg._need

CERBERUS = 68                        # CotM enemy index (its sprite row holds the shots)
STEM, SHOT_NAME = "Cm068", "Cm068s"  # Dana's names: p/c_<STEM>, f_<STEM>_NN; p/c_<SHOT_NAME>, f_<SHOT_NAME>_NN
PAGE = 128
BLOCK = 32

# Legion's sprite (DLC 02), Dana's template (relative to that DLC's data/ folder). Recorded from HarmonyRecomp v0.6.0's
# copy of the official DLC (2026-11-24); the report says whether the player's match, other copies are not refused.
TEMPLATE_PACKAGE = "9CF520072EB8FA1F1BFFAE7F2C4CC375043CDA9658"
TEMPLATE_FOLDER = "enemy/DLL_region/"
TEMPLATE_FILES = ("p_region.opd", "c_region.col", "f_rgio_1.csr")
TEMPLATE_SHA256 = {
    "p_region.opd": "156edc712454f6ad85079f86b6c26e20dc77f4631c818810daef684d92693fb4",
    "c_region.col": "fbb3953953e237f655e854a075dd2aa541125126187ba53fccbe9f1005a0f7a5",
    "f_rgio_1.csr": "0dbad5f7adc305490efd267911e45eb5f2b42d60c8e7b9c7da044000e4fb1d19",
}

# ---- the body (cerberus_art.py; ROM offsets, not GBA addresses)
PARTS, SCRIPT, TILES, PALETTES = 0x3C72AC, 0x3C7784, 0x3C782C, 0x3C6A04   # body def 0x08101884's sheet
SHEET_FRAMES = 26                    # the frames used: 0-9 body, 10 crouch, 12-17 tail, 18-23 head/overlays, 24-25
BANK9_REMAP = {3: 8, 4: 11, 5: 13, 6: 14, 7: 15}        # bank 9's own shades -> bank 8's free slots
BODY_BANK, HEAD_BANK = 8, 9
HEAD_AT = {8: (26, -42), 9: (23, -42), 10: (8, -23), 24: (12, -38)}     # table 0x08101890, by body frame
HEAD_DEFAULT = (20, -38)
TAIL_REST = 17
HEAD_CLOSED, HEAD_OPEN, HEAD_RAISED, HEAD_UP = 18, 19, 20, 21
TORSO, HAUNCH = 22, 23
OVERLAYS = {10: [(HAUNCH, 32, -32, 0x800), (TORSO, 0, -24, 0x800)],     # 0x0809C3F4: (frame, dx, dy, angle)
            24: [(HAUNCH, 28, -36, -0x400), (TORSO, 0, -36, -0x400)]}
HEAD_ANGLES = [0x2400 - 0x200 * k for k in range(31)]   # the beam's angle, 51 deg down ... 34 deg up
WALK_TICKS = [16, 10, 10, 12, 16, 10, 10, 12]
BODY_ANIMS = 128                     # ours (86), then blanks (Legion's layers ask for numbers up to 0x59)
ANIM = {"walk": 0, "walk_open": 1, "stand": 2, "rear": 3, "crouch": 4, "crouch_open": 5, "leap": 6, "lowered": 7,
        "aim_open": 8, "aim_closed": 39, "walk_frame": 70, "walk_open_frame": 78}   # mirrored in Dana's module

# ---- the shots (cerberus_art.py, second half)
SHOT_TILES, SHOT_TILE_BASE = 0x3CE604, 192               # LZ77, OBJ tile base 192
SHOT_BANKS = {8: 0, 10: 1, 11: 2}                       # CotM bank -> HoD palette
SHOT_SHEET_FRAMES = 11
BEAM_TILES, BEAM_PALETTE = 0x3C71A4, 0x3C6B84            # 8bpp BG tiles (colours 0xC0-0xC3), LZ77
BEAM_MAPS = {3: 0x3C6BA4, 2: 0x3C6DA4, 1: 0x3C6FA4}      # mode -> 128 x 2 tile strip
BEAM_COLOUR = 0xC0
BEAM_PIECE = 64
ORB_SCALES = [0.5, 0.75, 1.0, 1.33, 1.6, 2.0]
SHOT_ANIM = {"small": 0, "small_fade": 6, "orb": 12, "flare": 13, "puff": 14, "flash": 15, "bolt": 16,
             "beam_hit": 20, "beam": 21, "explosion": 24, "blank": 25}
SHOT_ANIMS = 128

# ---- the Compendium (catacombs_enemies.picture_canvas, poison_worm_art's size and scale)
DICT_W, DICT_H, DICT_SCALE = ea.DICT_W, ea.DICT_H, ea.DICT_SCALE

_NAME_RE = re.compile(r"^[A-Za-z0-9_]{1,6}$")            # c_<name>.col must fit Legion's 12-character slot


# ------------------------------------------------------------------------------------------------ the body sheet

class _Sheet:
    """The body sheet's frames as pixel lists in Dana's paint order, and the turned copies asked for (cached)."""

    def __init__(self, rom):
        frames, trailing = cg.read_parts(rom, PARTS, SCRIPT)
        _need(not trailing, "Cerberus: the body sheet's parts do not end on a frame")
        _need(len(frames) >= SHEET_FRAMES, "Cerberus: the body sheet has %d frames, %d needed" %
              (len(frames), SHEET_FRAMES))
        self.frames = frames
        self.tiles = memoryview(rom)[TILES:]
        self._px, self._turned = {}, {}

    def pixels(self, index):
        """draw(): [(x, y, colour)] of a sheet frame, origin (0, 0), later entries painted over earlier ones (the
        parts drawn last to first, so earlier parts are on top); bank 9's shades remapped."""
        if index not in self._px:
            out = []
            for p in reversed(self.frames[index]):
                _need(p.bank in (BODY_BANK, HEAD_BANK), "Cerberus: a body part on palette bank %d" % p.bank)
                x, y, w, h, px = cg.baked(p, self.tiles)
                remap = p.bank == HEAD_BANK
                for r in range(h):
                    for c in range(w):
                        v = px[r * w + c]
                        if v:
                            out.append((x + c, y + r, BANK9_REMAP.get(v, v) if remap else v))
            self._px[index] = out
        return self._px[index]

    def turned(self, index, angle):
        """rotated(): {(x, y): colour} of a sheet frame turned about its origin (positive = the left-facing art's
        front end down, visually counter-clockwise), nearest pixel, as Dana's float steps."""
        key = (index, angle)
        if key not in self._turned:
            src = {}
            for x, y, v in self.pixels(index):
                src[(x, y)] = v
            if angle:
                _need(src, "Cerberus: sheet frame %d is empty" % index)
                a = angle / 0x10000 * 2 * math.pi
                c, s = math.cos(a), math.sin(a)
                xs = [q[0] for q in src]
                ys = [q[1] for q in src]
                rad = int(max(map(abs, xs + ys))) + 4
                out = {}
                for y in range(-rad, rad + 1):
                    for x in range(-rad, rad + 1):
                        sx = c * (x + 0.5) - s * (y + 0.5)
                        sy = s * (x + 0.5) + c * (y + 0.5)
                        v = src.get((math.floor(sx), math.floor(sy)))
                        if v:
                            out[(x, y)] = v
                src = out
            self._turned[key] = src
        return self._turned[key]

    def pose(self, body, head=HEAD_CLOSED, head_angle=0, tail=True):
        """{(x, y): colour}, origin at Cerberus's feet, art facing left (CotM facing -1)."""
        canvas = {}
        if tail and body != 24:
            for x, y, v in self.pixels(TAIL_REST):
                canvas[(x, y)] = v
        for x, y, v in self.pixels(body):
            canvas[(x, y)] = v
        for fr, dx, dy, ang in OVERLAYS.get(body, []):
            for (x, y), v in self.turned(fr, ang).items():
                canvas[(x + dx, y + dy)] = v
        hx, hy = HEAD_AT.get(body, HEAD_DEFAULT)
        hx = -hx
        for (x, y), v in self.turned(head, head_angle).items():
            canvas[(x + hx, y + hy)] = v
        return canvas


def sheet_frames(rom):
    """The body sheet's frames (lists of cotm_gfx.Part) from the checked ROM."""
    return _Sheet(cg.check_rom(rom)).frames


def palette_sets(rom):
    """The 3 HoD palettes (walk, laser, orbs) as 16 (r, g, b, 0), 5-bit: bank 8 with bank 9's shades merged in."""
    return _palette_sets(cg.check_rom(rom))


def _palette_sets(rom):
    out = []
    for s in range(3):
        merged = list(cg.palette5(rom, PALETTES + 0x80 * s))
        b9 = cg.palette5(rom, PALETTES + 0x80 * s + 0x20)
        for src, dst in BANK9_REMAP.items():
            merged[dst] = b9[src]
        out.append(merged)
    return out


def poses(rom):
    """cerberus_art.poses: [(name, {(x, y): colour})] in HoD frame order, and the animations
    [(name, [(frame, ticks)])]."""
    return _poses(_Sheet(cg.check_rom(rom)))


def _poses(sheet):
    out, anims = [], []

    def add(name, **kw):
        out.append((name, sheet.pose(**kw)))
        return len(out) - 1
    walk = [add("walk%d" % k, body=k) for k in range(8)]
    walk_open = [add("walk%d_open" % k, body=k, head=HEAD_OPEN) for k in range(8)]
    raised = add("rear_raised", body=8, head=HEAD_RAISED)
    up = add("rear_up", body=9, head=HEAD_UP)
    crouch = add("crouch", body=10)
    crouch_open = add("crouch_open", body=10, head=HEAD_OPEN)
    leap = add("leap", body=24, head=HEAD_OPEN)
    lowered = add("lowered", body=25)
    aim_open = [add("aim_open_%04x" % (a & 0xFFFF), body=25, head=HEAD_OPEN, head_angle=a) for a in HEAD_ANGLES]
    aim_closed = [add("aim_closed_%04x" % (a & 0xFFFF), body=25, head=HEAD_CLOSED, head_angle=a) for a in HEAD_ANGLES]
    anims.append(("walk", list(zip(walk, WALK_TICKS))))
    anims.append(("walk_open", list(zip(walk_open, WALK_TICKS))))
    anims.append(("stand", [(walk[0], 60)]))
    anims.append(("rear", [(walk[0], 10), (raised, 13), (up, 20), (raised, 13), (walk[0], 10)]))
    anims.append(("crouch", [(crouch, 60)]))
    anims.append(("crouch_open", [(crouch_open, 60)]))
    anims.append(("leap", [(leap, 60)]))
    anims.append(("lowered", [(lowered, 60)]))
    anims += [("aim_open_%d" % k, [(f, 60)]) for k, f in enumerate(aim_open)]
    anims += [("aim_closed_%d" % k, [(f, 60)]) for k, f in enumerate(aim_closed)]
    anims += [("walk_frame%d" % k, [(f, 60)]) for k, f in enumerate(walk)]
    anims += [("walk_open_frame%d" % k, [(f, 60)]) for k, f in enumerate(walk_open)]
    return out, anims


def _blocks(canvas):
    """{(bx, by): 32x32 tuple of colours} on the feet-anchored grid, blank blocks left out."""
    out = {}
    for (x, y), v in canvas.items():
        bx, by = x // BLOCK, y // BLOCK
        cell = out.setdefault((bx, by), [0] * (BLOCK * BLOCK))
        cell[(y - by * BLOCK) * BLOCK + (x - bx * BLOCK)] = v
    return {k: tuple(v) for k, v in out.items()}


def _hitbox(canvas):
    """The solid bounding box, trimmed a little (x, y, w, h)."""
    _need(canvas, "Cerberus: an empty pose")
    xs = [p[0] for p in canvas]
    ys = [p[1] for p in canvas]
    x0, x1, y0, y1 = min(xs), max(xs) + 1, min(ys), max(ys) + 1
    return [(x0 + 6, y0 + 4, max(x1 - x0 - 12, 4), max(y1 - y0 - 6, 4))]


# ------------------------------------------------------------------------------------------------ HoD files

class _Template:
    """Legion's three files, checked as Dana's builder relies on them (a 5-bit palette file, a 128x128 4-bit page,
    an OPD with a first part and two animations)."""

    def __init__(self, read):
        opd, col, csr = (ea._read(read, TEMPLATE_FOLDER + n) for n in TEMPLATE_FILES)
        self.matches = {n: hashlib.sha256(b).hexdigest() == TEMPLATE_SHA256[n]
                        for n, b in zip(TEMPLATE_FILES, (opd, col, csr))}
        _need(len(col) >= 0x20 + 4096 * 4, "c_region.col: short palette file")
        self.col_header = col[:0x20]
        _need(self.col_header[0x1F] == 2, "c_region.col: expected a 5-bit palette file")
        _need(len(csr) >= ss.CSR_HEADER + PAGE * PAGE // 2, "f_rgio_1.csr: short page")
        self.csr_header = csr[:ss.CSR_HEADER]
        w, h = struct.unpack_from(">HH", csr, 0x20)
        _need((w, h) == (PAGE, PAGE) and csr[0x24] != 1, "f_rgio_1.csr: expected a 128x128 4-bit page")
        self.csr_extra = csr[ss.CSR_HEADER + PAGE * PAGE // 2:]
        self.opd = opd
        sp = ea._Sprite(opd, "p_region.opd")
        _need(sp.doc.textures and sp.frames and sp.frames[0][2], "p_region.opd: no page or no first part")
        _need(len(sp.anims) >= 2 and sp.anims[1][1], "p_region.opd: expected Legion's animations")
        self.flag = sp.doc.textures[0][37]


def _check_name(name, what):
    _need(isinstance(name, str) and _NAME_RE.match(name), "%s %r: 1 to 6 letters, digits or _" % (what, name))


def _sprite(tpl, page_names, palette_name):
    """Legion's OPD with its pages replaced by page_names (new entries, Legion's flag) and its palette renamed; ->
    (sprite, frame head, first part, animation head, step tail)."""
    sp = ea._Sprite(tpl.opd, "p_region.opd")
    try:
        sp.doc.textures = [ss.texture_entry(n, PAGE, PAGE, tpl.flag) for n in page_names]
    except ss.SotnSpriteError as e:
        raise CotmCerberusArtError("%s: %s" % (page_names[0], e)) from None
    ea._palette_name(sp, palette_name)
    tmpl = sp.anims[1]
    return sp, sp.frames[0][0], sp.frames[0][2][0], tmpl[0], tmpl[1][0][2]


def _part(part0, x, y, page, gx, gy, w, h, flags):
    return [x, y, page, gx, gy, w, h, flags, part0[8]]


def _body_files(tpl, sheet, rom, stem):
    """cerberus_art.build (in memory): {p_<stem>.opd, c_<stem>.col, f_<stem>_NN.csr: bytes} and the counts."""
    frames, anims = _poses(sheet)
    unique, placed = {}, []
    for _, canvas in frames:
        parts = []
        for (bx, by), px in sorted(_blocks(canvas).items()):
            if px not in unique:
                n = len(unique)
                unique[px] = (n // 16, (n % 4) * BLOCK, (n // 4 % 4) * BLOCK)
            parts.append((bx * BLOCK, by * BLOCK) + unique[px])
        placed.append((parts, _hitbox(canvas)))
    empty = tuple([0] * (BLOCK * BLOCK))
    if empty not in unique:
        n = len(unique)
        unique[empty] = (n // 16, (n % 4) * BLOCK, (n // 4 % 4) * BLOCK)
    pages = (len(unique) + 15) // 16
    page_px = [bytearray(PAGE * PAGE) for _ in range(pages)]
    for px, (pg, gx, gy) in unique.items():
        for r in range(BLOCK):
            page_px[pg][(gy + r) * PAGE + gx:(gy + r) * PAGE + gx + BLOCK] = bytes(px[r * BLOCK:(r + 1) * BLOCK])
    names = ["f_%s_%02d.csr" % (stem, k) for k in range(pages)]
    files = {n: ea._csr(tpl, bytes(px)) for n, px in zip(names, page_px)}
    sets = _palette_sets(rom)
    files["c_%s.col" % stem] = ea._col(tpl, sets + [sets[0]] * (256 - len(sets)))
    sp, head, part0, anim_head, tail = _sprite(tpl, names, "c_%s.col" % stem)
    sp.frames = []
    for parts, boxes in placed:
        sp.frames.append([head, boxes, [_part(part0, x, y, pg, gx, gy, BLOCK, BLOCK, 0) for x, y, pg, gx, gy in parts]])
    pg, gx, gy = unique[empty]
    sp.frames.append([head, [], [_part(part0, 0, 0, pg, gx, gy, BLOCK, BLOCK, 0)]])
    blank = len(sp.frames) - 1
    sp.anims = [[anim_head, [[f, t, tail] for f, t in steps]] for _, steps in anims]
    sp.anims += [[anim_head, [[blank, 60, tail]]] for _ in range(BODY_ANIMS - len(sp.anims))]
    name = "p_%s.opd" % stem
    files[name] = sp.to_bytes(name)
    return files, {"frames": len(frames), "blank_frame": blank, "animations": len(anims), "blocks": len(unique),
                   "pages": pages}


def body_sprite(rom, read, stem=STEM):
    """Cerberus's own sprite: {p_<stem>.opd, c_<stem>.col, f_<stem>_NN.csr: bytes} (cerberus_art.build)."""
    _check_name(stem, "stem")
    rom = cg.check_rom(rom)
    return _body_files(_Template(read), _Sheet(rom), rom, stem)[0]


# ------------------------------------------------------------------------------------------------ the shots

def shot_frames(rom):
    """cerberus_art.shot_frames: {name: [(x, y, colour, palette)]}, origin at the shot's position. Palettes: 0-2 =
    CotM banks 8 / 10 / 11 of the orb colour set, 3 = the beam's, 4 = the explosion's."""
    rom = cg.check_rom(rom)
    return _shot_frames(rom, ea._explosion_frames(rom)[0])


def _shot_sheet(rom):
    s = cg.SPRITE_TABLE + 12 * CERBERUS
    script = cg._pointer(rom, s, "enemy %d script" % CERBERUS)
    parts = cg._pointer(rom, s + 4, "enemy %d parts" % CERBERUS)
    _need(script > parts, "Cerberus's shots: the parts do not end at the script")
    frames, _ = cg.read_parts(rom, parts, script)
    _need(len(frames) >= SHOT_SHEET_FRAMES, "Cerberus's shots: %d frames, %d needed" %
          (len(frames), SHOT_SHEET_FRAMES))
    return frames


def _shot_frames(rom, boom):
    tiles = cg.lz77(rom, SHOT_TILES)
    sheet = _shot_sheet(rom)

    def pix(index):
        out = []
        for p in sheet[index]:
            _need(p.bank in SHOT_BANKS, "Cerberus's shots: a part on palette bank %d" % p.bank)
            _need(p.tile >= SHOT_TILE_BASE, "Cerberus's shots: a part below the first tile")
            pal = SHOT_BANKS[p.bank]
            px = cg.part_pixels(tiles, p.tile - SHOT_TILE_BASE, p.w, p.h)
            for yy in range(p.h):
                for xx in range(p.w):
                    v = px[yy * p.w + xx]
                    if v:
                        out.append((p.x + ((p.w - 1 - xx) if p.flip_x else xx),
                                    p.y + ((p.h - 1 - yy) if p.flip_y else yy), v, pal))
        return out

    def scaled(px, s):
        _need(px, "Cerberus's shots: the small orb is empty")
        src = {(x, y): (v, p) for x, y, v, p in px}
        r = int(max(max(abs(x), abs(y)) for x, y, _, _ in px) * s) + 2
        out = []
        for y in range(-r, r):
            for x in range(-r, r):
                hit = src.get((math.floor((x + .5) / s), math.floor((y + .5) / s)))
                if hit:
                    out.append((x, y) + hit)
        return out

    out = {}
    small = pix(0)
    for k, sc in enumerate(ORB_SCALES):
        out["small%d" % k] = scaled(small, sc)
    out["orb"] = pix(1)
    out["flare0"], out["flare1"] = pix(2), pix(3)
    out["puff"] = pix(4)
    out["flash0"], out["flash1"] = pix(5), pix(6)
    for k in range(4):
        out["bolt%d" % k] = pix(7 + k)
    btiles = cg.lz77(rom, BEAM_TILES)
    for mode, mp in BEAM_MAPS.items():
        col = []
        for row in range(2):
            _need(mp + row * 0x80 + 1 < len(rom), "Cerberus's beam: map out of range")
            t = rom[mp + row * 0x80 + 1] - 0x80
            _need(0 <= t and (t + 1) * 64 <= len(btiles), "Cerberus's beam: map %d names a tile it lacks" % mode)
            for yy in range(8):
                col.append([btiles[t * 64 + yy * 8 + xx] for xx in range(8)])
        rows = [y for y in range(16) if any(col[y])]
        _need(rows, "Cerberus's beam: strip %d is empty" % mode)
        _need(all(BEAM_COLOUR <= v < BEAM_COLOUR + 15 for line in col for v in line if v),
              "Cerberus's beam: a colour outside 0x%X-0x%X" % (BEAM_COLOUR, BEAM_COLOUR + 14))
        mid = (rows[0] + rows[-1] + 1) // 2
        out["long%d" % mode] = [(x, y - mid, col[y][x % 8] - BEAM_COLOUR + 1, 3)
                                for y in range(16) for x in range(BEAM_PIECE) if col[y][x % 8]]
    out["empty"] = [(0, 0, 0, 0)]
    for k, (x0, y0, w, h, img) in enumerate(boom):
        out["expl%d" % k] = [(x0 + c, y0 + r, img[r * w + c], 4) for r in range(h) for c in range(w) if img[r * w + c]]
    return out


def _shot_layout(n_expl):
    """build_shots' frame order (keys), boxes and animations [(frame, ticks)]."""
    order, boxes = [], []

    def frame(key, box=None):
        order.append(key)
        boxes.append([box] if box else [])
        return len(order) - 1
    small = [frame("small%d" % k, (-int(7 * s), -int(7 * s), int(14 * s), int(14 * s)) if s >= 1 else None)
             for k, s in enumerate(ORB_SCALES)]
    fade = [frame("small%d" % k) for k in range(len(ORB_SCALES))]
    orb = frame("orb", (-7, -7, 14, 14))
    flare = [frame("flare0", (-7, -7, 14, 14)), frame("flare1", (-7, -7, 14, 14))]
    puff = frame("puff")
    flash = [frame("flash0"), frame("flash1")]
    bolt = [frame("bolt%d" % k, (-2, -15, 4, 30)) for k in range(4)]
    beam_hit = frame("empty", (-6, -6, 12, 12))
    beam = [frame("long%d" % m) for m in (3, 2, 1)]
    blank = frame("empty")
    anims = [[(f, 60)] for f in small] + [[(f, 60)] for f in fade] + [[(orb, 60)]]
    anims += [[(flare[0], 2), (flare[1], 2)], [(puff, 60)], [(flash[0], 5), (flash[1], 5)]]
    anims += [[(f, 60)] for f in bolt]
    anims += [[(beam_hit, 60)]] + [[(f, 60)] for f in beam]
    expl = [frame("expl%d" % k) for k in range(n_expl)]
    anims += [[(f, t) for f, (_, t) in zip(expl, ea.EXPLOSION_STEPS)]]
    _need(len(anims) == SHOT_ANIM["blank"], "the shot animations")
    anims += [[(blank, 60)] for _ in range(SHOT_ANIMS - len(anims))]
    return order, boxes, anims


def _pack_shots(px, order):
    """Each frame's bounding box, one part per palette, packed left to right in rows on 128 x 128 pages (a new page
    when a row does not fit) -> (parts per frame [(x, y, page, gx, gy, w, h, palette)], page pixels)."""
    parts, page_px, x0, y0, rowh = [], [bytearray(PAGE * PAGE)], 0, 0, 0
    for key in order:
        pts = px[key]
        sub = []
        if pts:
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            bx, by = min(xs), min(ys)
            w, h = max(xs) - bx + 1, max(ys) - by + 1
            _need(w <= PAGE and h <= PAGE, "Cerberus's shots: %s is %dx%d, larger than a page" % (key, w, h))
            for pal in sorted({p[3] for p in pts}):
                if x0 + w > PAGE:
                    x0, y0, rowh = 0, y0 + rowh, 0
                if y0 + h > PAGE:
                    page_px.append(bytearray(PAGE * PAGE))
                    x0, y0, rowh = 0, 0, 0
                page = page_px[-1]
                for x, y, v, p in pts:
                    if p == pal:
                        page[(y0 + y - by) * PAGE + x0 + x - bx] = v
                sub.append((bx, by, len(page_px) - 1, x0, y0, w, h, pal))
                x0 += w
                rowh = max(rowh, h)
        parts.append(sub)
    return parts, [bytes(p) for p in page_px]


def _shot_palettes(rom, boom_palette):
    beam = [(0, 0, 0, 0)] + cg.palette5(rom, BEAM_PALETTE)[:4] + [(0, 0, 0, 0)] * 11   # 0xC0-0xC3 -> 1-4
    orb_set = PALETTES + 0x80 * 2                                                     # banks 8, 10, 11
    return [cg.palette5(rom, orb_set), cg.palette5(rom, orb_set + 0x40), cg.palette5(rom, orb_set + 0x60), beam,
            list(boom_palette)]


def _shot_files(tpl, rom, boom, boom_palette, name):
    """cerberus_art.build_shots (in memory): {p_<name>.opd, c_<name>.col, f_<name>_NN.csr: bytes} and the counts."""
    px = _shot_frames(rom, boom)
    order, boxes, anims = _shot_layout(len(boom))
    parts, pages = _pack_shots(px, order)
    names = ["f_%s_%02d.csr" % (name, k) for k in range(len(pages))]
    files = {n: ea._csr(tpl, pg) for n, pg in zip(names, pages)}
    pals = _shot_palettes(rom, boom_palette)
    files["c_%s.col" % name] = ea._col(tpl, pals + [pals[0]] * (256 - len(pals)))
    sp, head, part0, anim_head, tail = _sprite(tpl, names, "c_%s.col" % name)
    sp.frames = [[head, boxes[i], [_part(part0, bx, by, pg, gx, gy, w, h, pal << 8)
                                   for bx, by, pg, gx, gy, w, h, pal in sub]] for i, sub in enumerate(parts)]
    sp.anims = [[anim_head, [[f, t, tail] for f, t in steps]] for steps in anims]
    opd = "p_%s.opd" % name
    files[opd] = sp.to_bytes(opd)
    return files, {"frames": len(order), "animations": len(anims), "pages": len(pages)}


def shot_sprite(rom, read, name=SHOT_NAME):
    """Cerberus's shot sprite: {p_<name>.opd, c_<name>.col, f_<name>_NN.csr: bytes} (cerberus_art.build_shots)."""
    _check_name(name, "shot name")
    rom = cg.check_rom(rom)
    boom, boom_palette = ea._explosion_frames(rom)
    return _shot_files(_Template(read), rom, boom, boom_palette, name)[0]


# ------------------------------------------------------------------------------------------------ the Compendium

def compendium_canvas(rom):
    """Cerberus's Compendium picture as (DICT_W, DICT_H, RGBA bytes): the walking pose, scaled up (at most 3x) and
    centred as Dana's picture_canvas does, transparent elsewhere."""
    rom = cg.check_rom(rom)
    return _canvas(_Sheet(rom), rom)


def _canvas(sheet, rom):
    pose = sheet.pose(0)
    rgb = [cg.rgb8(c) for c in _palette_sets(rom)[0]]
    xs = [p[0] for p in pose]
    ys = [p[1] for p in pose]
    x0, y0 = min(xs), min(ys)
    w, h = max(xs) - x0 + 1, max(ys) - y0 + 1
    img = bytearray(w * h)
    for (x, y), v in pose.items():
        img[(y - y0) * w + x - x0] = v
    s = max(1, min(DICT_SCALE, (DICT_W - 40) // w, (DICT_H - 30) // h))
    canvas = cg.Canvas(DICT_W, DICT_H)
    canvas.paste(w, h, bytes(img), rgb, (DICT_W - w * s) // 2, (DICT_H - h * s) // 2, s)
    return DICT_W, DICT_H, canvas.rgba()


def compendium_picture(rom):
    """Cerberus's Compendium picture as a 384 x 272 32-bit ARGB .dds with alpha (as Enemy Maker portraits); the game
    loads it as data/enemy/dictionary/enemy_<key>.dds from the enemy's package."""
    return ea._argb_dds(compendium_canvas(rom))


# ------------------------------------------------------------------------------------------------ everything

def build(rom, read, stem=STEM, shot_name=SHOT_NAME):
    """Every Cerberus art file: {"sprites": {file name: bytes} (body and shots; Dana puts both in the enemy's
    data/enemy/DLL_Cm068/ folder), "picture": the Compendium .dds, "report": {...}}."""
    _check_name(stem, "stem")
    _check_name(shot_name, "shot name")
    _need(stem != shot_name, "the shots' pages and palette need their own name")
    rom = cg.check_rom(rom)
    tpl = _Template(read)
    sheet = _Sheet(rom)
    boom, boom_palette = ea._explosion_frames(rom)
    body, body_counts = _body_files(tpl, sheet, rom, stem)
    shot, shot_counts = _shot_files(tpl, rom, boom, boom_palette, shot_name)
    files = dict(body)
    files.update(shot)
    report = {
        "enemy": CERBERUS, "template_matches": tpl.matches,
        "body": sorted(body), "shot": sorted(shot), "body_counts": body_counts, "shot_counts": shot_counts,
        "anims": dict(ANIM), "shot_anims": dict(SHOT_ANIM), "head_angles": list(HEAD_ANGLES),
        "sha256": {n: hashlib.sha256(b).hexdigest() for n, b in sorted(files.items())},
    }
    return {"sprites": files, "picture": ea._argb_dds(_canvas(sheet, rom)), "report": report}
