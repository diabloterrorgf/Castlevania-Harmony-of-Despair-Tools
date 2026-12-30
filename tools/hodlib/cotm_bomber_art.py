"""The Skeleton Bomber's art (Castlevania: Circle of the Moon enemy 7) for HoD, made from the player's own USA ROM and
the player's own official DLC (nothing of either game is shipped): the CotM enemies mod's `cotm-bomber-art` converter
(CATACOMBS_PORT.md §5, C6).

CotM keeps the bomber, its bomb and the bomb's explosion on one sheet (enemy 7's rows). Its animation script is one
flat list of (u16 ticks, u16 frame) steps, a word with 0x8000 ending each animation, and the frame numbers are PART
indices (the index of a frame's first OAM part). The bomber's code starts animations by step index into that list:
0 walk, 5 throw, 9 bomb, 14 explosion, 27 death.

Two sprites, in Dana's final layout:
  body  p_Cm007.opd, c_Cm007.col, f_Cm007_NN.csr     the 8-bit DLC's Bat as the template: every CotM frame (26) at
                                                     its CotM offset (Dana's FLOOR_DROP 8 px lower sank it into the
                                                     floor: 0 here, see FLOOR_DROP); animations BODY_ANIM (walk, throw,
                                                     death); CotM's body box (8 x 28 above the feet) on the frames
                                                     those three use
  shot  p_Cm007s.opd, c_Cm007s.col, f_Cm007s_NN.csr  Legion's body shot (DLC 02's DLL_region) as the template: the
                                                     bomb's spin and the explosion's frames, then one blank frame;
                                                     animations SHOT_ANIM (bomb, explosion), padded to 128 with the
                                                     blank; CotM's boxes: bomb 6 x 6, explosion 16 x 16 (parts 44-52),
                                                     24 x 24 six px up (56-65), none after
  Compendium  384 x 272 picture                      catacombs_enemies.picture_canvas(7): the idle frame (the first
                                                     step's frame), scaled up to 3x, centred
A clean port of DanaCrysalis's builders (CVHDmods, mods/catacombs/tools/skeleton_bomber_art.py build_body(),
build_shot(), write(); catacombs_enemies.py picture_canvas(); ported with permission), read from their source and
never run. Every sprite file is byte for byte what Dana's builder writes with our FLOOR_DROP (0, his 8), checked by
test_cotm_bomber_art.py against a transcription of it. The picture's pixels are Dana's canvas; the file is written as the Enemy Maker writes portraits
(32-bit ARGB with alpha, dds.encode_argb), not Dana's DXT1 (CATACOMBS_PORT.md R5). Dana's own
skeleton_bomber_art.picture() (the walk's first frame at 1x) is not what the Compendium uses; on the USA ROM it is the
same frame.

Inputs (all the player's own):
  rom          the USA ROM (bytes, or an opened hodlib.dumps.GbaRom), checked as cotm_gfx.check_rom does
  read_fc(rel) the 8-bit DLC's (B7ED140B...58) data/ folder: rel like "enemy/DLL_FCbat/p_FCbat.opd"
  read_dlc02(rel)  DLC 02's (9CF52007...58, Legion) data/ folder: rel like "enemy/DLL_region/p_region.opd"
               (hodlib.sotn_sprites.folder_reader makes either)
Every function returns bytes (or {file name: bytes}); nothing is written. Errors are cotm_gfx.CotmGfxError.
The picture needs numpy (dds.encode_argb); the rest is the standard library.
"""
import hashlib
import re
import struct

from . import cotm_enemy_art as ea
from . import cotm_gfx as cg
from . import sotn_sprites as ss

__all__ = ["CotmBomberArtError", "bomber_frames", "animation", "body_sprite", "shot_sprite", "compendium_canvas",
           "compendium_picture", "build", "SKELETON_BOMBER", "STEM", "SHOT_STEM", "FLOOR_DROP", "STEP_WALK",
           "STEP_THROW", "STEP_BOMB", "STEP_EXPLOSION", "STEP_DEATH", "BODY_BOX", "BOMB_BOX", "BLAST_BOXES",
           "BODY_ANIM", "SHOT_ANIM", "SHOT_ANIMS", "BLANK_TICKS", "FC_TEMPLATE", "LEGION_TEMPLATE", "LEGION_PACKAGE",
           "DICT_W", "DICT_H", "DICT_SCALE"]

CotmBomberArtError = cg.CotmGfxError
_need = cg._need

SKELETON_BOMBER = 7                  # CotM enemy index
STEM, SHOT_STEM = "Cm007", "Cm007s"  # Dana's names (skeleton_bomber.py STEM, SHOT_STEM); both in DLL_<module>/
PAGE = 128
FLOOR_DROP = 0                       # px the frames (and the body box) are drawn below CotM's offsets. Dana's 8 (his
#                                      "Bat-based floor walkers rest 8 px above the floor") sank the bomber 8 px into the
#                                      floor in game: its module (moduleclone of CotM's code) keeps its feet exactly on
#                                      the floor (memory read: y = the floor's 1184; the user saw it half in the ground,
#                                      2026-11-25). CotM's own offsets put the feet at the origin (the body box sits
#                                      above it), so no drop.
SCRIPT_STEPS = 40                    # Dana's cap on the steps read (terminators counted)

# CotM animations by step index (script order); frames are part indices
STEP_WALK, STEP_THROW, STEP_BOMB, STEP_EXPLOSION, STEP_DEATH = 0, 5, 9, 14, 27
BODY_BOX = (-4, -29, 8, 28)                      # 0x080CEA20: half 4 x 14, centre (0, -15)
BOMB_BOX = (-3, -3, 6, 6)                        # 0x080CEA28
BLAST_BOXES = [((44, 52), (-8, -8, 16, 16)),     # 0x080CEA30
               ((56, 65), (-12, -18, 24, 24))]   # 0x080CEA38 (centre 6 px up); parts 69-76: none
BODY_ANIM = {"walk": 0, "throw": 1, "death": 2}  # (Dana's skeleton_bomber_module.cpp uses these numbers)
SHOT_ANIM = {"bomb": 0, "explosion": 1, "blank": 2}
SHOT_ANIMS = 128
BLANK_TICKS = 60

# Templates (relative to their DLC's data/ folder), sha256s recorded from HarmonyRecomp v0.6.0's copy of the official DLC
# (2026-11-24); the report says whether the player's match, other copies are not refused.
FC_TEMPLATE = (ea.TEMPLATE_FOLDER, ea.TEMPLATE_FILES, ea.TEMPLATE_SHA256)
LEGION_PACKAGE = "9CF520072EB8FA1F1BFFAE7F2C4CC375043CDA9658"
LEGION_TEMPLATE = ("enemy/DLL_region/", ("p_region.opd", "c_region.col", "f_rgio_1.csr"), {
    "p_region.opd": "156edc712454f6ad85079f86b6c26e20dc77f4631c818810daef684d92693fb4",
    "c_region.col": "fbb3953953e237f655e854a075dd2aa541125126187ba53fccbe9f1005a0f7a5",
    "f_rgio_1.csr": "0dbad5f7adc305490efd267911e45eb5f2b42d60c8e7b9c7da044000e4fb1d19",
})

# The Compendium picture (catacombs_enemies.picture_canvas with poison_worm_art's DICT_*)
DICT_W, DICT_H, DICT_SCALE = 384, 272, 3
DICT_MARGIN_W, DICT_MARGIN_H = 40, 30

_STEM_RE = re.compile(r"^[A-Za-z0-9_]{1,6}$")     # c_<stem>.col must fit the template's palette slot (11 or 12)


# ------------------------------------------------------------------------------------------------ CotM frames

def bomber_frames(rom):
    """skeleton_bomber_art.cotm(): ({part index: (x, y, w, h, indices) or None}, steps, palette). A frame is its parts
    composed (earlier parts on top, pixels past the tiles transparent) and cut to its drawn pixels, (x, y) the top-left
    of those from the CotM anchor; None for a frame with nothing drawn. steps: Dana's flat [(ticks, part index)],
    0x8000 terminators included, up to the first terminator after STEP_DEATH (at most 40). palette: 16 colours
    (r, g, b, 0), 5-bit, from the enemy's palette pointer."""
    rom = cg.check_rom(rom)
    return _bomber_frames(rom)


def _crop(img):
    x0, y0, w, h, px = img
    cols = [c for c in range(w) if any(px[r * w + c] for r in range(h))]
    if not cols:
        return None
    rows = [r for r in range(h) if any(px[r * w:(r + 1) * w])]
    c0, c1, r0, r1 = cols[0], cols[-1] + 1, rows[0], rows[-1] + 1
    cw = c1 - c0
    return (x0 + c0, y0 + r0, cw, r1 - r0, b"".join(px[r * w + c0:r * w + c1] for r in range(r0, r1)))


def _bomber_frames(rom):
    sp = cg.enemy_sprite(rom, SKELETON_BOMBER)
    o = sp.offsets
    _need(o["script"] > o["parts"], "Skeleton Bomber: its parts do not end at its script")
    frames, _ = cg.read_parts(rom, o["parts"], o["script"])     # (parts after the last frame end: dropped, as Dana)
    _need(frames, "Skeleton Bomber: no frames")
    out = {}
    for f in frames:
        start = (f[0].offset - o["parts"]) // 8
        out[start] = _crop(cg.compose([cg.baked(p, sp.tiles, 0, missing=0) for p in f]))
    steps, q = [], o["script"]
    while len(steps) < SCRIPT_STEPS:
        _need(q + 4 <= len(rom), "Skeleton Bomber: script out of range")
        d, fr = struct.unpack_from("<HH", rom, q)
        q += 4
        steps.append((d, fr))
        if d & 0x8000 and len(steps) > STEP_DEATH:
            break
    for name, first in (("walk", STEP_WALK), ("throw", STEP_THROW), ("bomb", STEP_BOMB),
                        ("explosion", STEP_EXPLOSION), ("death", STEP_DEATH)):
        anim = animation(steps, first)
        _need(anim, "Skeleton Bomber: the %s animation (step %d) is empty" % (name, first))
        missing = [f for _, f in anim if f not in out]
        if missing:
            raise CotmBomberArtError("Skeleton Bomber: the %s animation names part %d, which starts no frame"
                                     % (name, missing[0]))
    return out, steps, cg.palette5(rom, o["palette"])


def animation(steps, first):
    """[(ticks, part index)] of the animation starting at step `first` (up to its terminator)."""
    out = []
    for d, f in steps[first:]:
        if d & 0x8000:
            break
        out.append((d, f))
    return out


# ------------------------------------------------------------------------------------------------ HoD files

def _read(read, rel):
    try:
        b = read(rel)
    except (OSError, KeyError, ValueError) as e:
        raise CotmBomberArtError("%s: %s" % (rel, e)) from None
    _need(isinstance(b, (bytes, bytearray)), "%s: not read" % rel)
    return bytes(b)


class _Template:
    """A template's .opd, .col and .csr, checked as Dana's write() asserts (a 5-bit palette file, a 128x128 4-bit
    page) and that the OPD has a first frame with a part, a page and an animation with a step."""

    def __init__(self, read, template):
        folder, names, sums = template
        opd, col, csr = (_read(read, folder + n) for n in names)
        self.names = names
        self.matches = {n: hashlib.sha256(b).hexdigest() == sums[n] for n, b in zip(names, (opd, col, csr))}
        _need(len(col) >= 0x20 + 4096 * 4, "%s: short palette file" % names[1])
        self.col_header = col[:0x20]
        _need(self.col_header[0x1F] == 2, "%s: expected a 5-bit palette file" % names[1])
        _need(len(csr) >= ss.CSR_HEADER, "%s: short page" % names[2])
        self.csr_header = csr[:ss.CSR_HEADER]
        w, h = struct.unpack_from(">HH", csr, 0x20)
        _need((w, h) == (PAGE, PAGE) and csr[0x24] != 1, "%s: expected a 128x128 4-bit page" % names[2])
        self.csr_extra = csr[ss.CSR_HEADER + PAGE * PAGE // 2:]
        self.opd = opd
        sp = ea._Sprite(opd, names[0])
        _need(sp.doc.textures and sp.frames and sp.frames[0][2], "%s: no page or no first part" % names[0])
        tmpl = sp.anims[1] if len(sp.anims) > 1 else (sp.anims[0] if sp.anims else None)
        _need(tmpl is not None and tmpl[1], "%s: no animation step to copy" % names[0])


def _check_stem(stem, what):
    _need(isinstance(stem, str) and _STEM_RE.match(stem), "%s %r: 1 to 6 letters, digits or _" % (what, stem))


def _pack(frames):
    """Dana's write() packing: frames (None = blank) left to right in rows, a new 128x128 page when a row does not fit
    -> (pages [pixels], spots [(page, x, y) or None])."""
    pages, spots, x0, y0, rowh = [bytearray(PAGE * PAGE)], [], 0, 0, 0
    for fr in frames:
        if fr is None:
            spots.append(None)
            continue
        _, _, w, h, px = fr
        _need(w <= PAGE and h <= PAGE, "a %dx%d frame does not fit a page" % (w, h))
        if x0 + w > PAGE:
            x0, y0, rowh = 0, y0 + rowh, 0
        if y0 + h > PAGE:
            pages.append(bytearray(PAGE * PAGE))
            x0, y0, rowh = 0, 0, 0
        page = pages[-1]
        for r in range(h):
            for c in range(w):
                v = px[r * w + c]
                if v:
                    page[(y0 + r) * PAGE + x0 + c] = v
        spots.append((len(pages) - 1, x0, y0))
        x0 += w
        rowh = max(rowh, h)
    return [bytes(p) for p in pages], spots


def _write(tpl, stem, frames, boxes, anims, palette):
    """Dana's write(): {p_<stem>.opd, c_<stem>.col, f_<stem>_NN.csr: bytes}. frames [(x, y, w, h, indices) or None],
    one part each (a blank frame: one transparent pixel at the page's last pixel); boxes [box or None]; anims
    [[(frame, ticks)]], every one with the template's animation 1 head and its first step's tail."""
    pages, spots = _pack(frames)
    names = ["f_%s_%02d.csr" % (stem, k) for k in range(len(pages))]
    files = {}
    for n, pg in zip(names, pages):
        files[n] = ea._csr(tpl, pg)
    col = "c_%s.col" % stem
    files[col] = ea._col(tpl, [palette] * 256)
    sp = ea._Sprite(tpl.opd, tpl.names[0])
    flag = sp.doc.textures[0][37]
    sp.doc.textures = [ss.texture_entry(n, PAGE, PAGE, flag) for n in names]
    ea._palette_name(sp, col)
    head, part0 = sp.frames[0][0], sp.frames[0][2][0]
    sp.frames = []
    for fr, spot, box in zip(frames, spots, boxes):
        if fr is not None:
            bx, by, w, h, _ = fr
            pg, gx, gy = spot
            part = [bx, by, pg, gx, gy, w, h, 0, part0[8]]
        else:
            part = [0, 0, 0, PAGE - 1, PAGE - 1, 1, 1, 0, part0[8]]
        sp.frames.append([head, [box] if box else [], [part]])
    tmpl = sp.anims[1] if len(sp.anims) > 1 else sp.anims[0]
    tail = tmpl[1][0][2]
    sp.anims = [[tmpl[0], [[f, t, tail] for f, t in steps]] for steps in anims]
    name = "p_%s.opd" % stem
    files[name] = sp.to_bytes(name)
    return files


def _body_files(tpl, frames, steps, palette, stem):
    """skeleton_bomber_art.build_body: HoD frame k = the k-th CotM frame by part index, all FLOOR_DROP lower."""
    order = sorted(frames)
    hod = {start: k for k, start in enumerate(order)}
    used = set(f for d, f in animation(steps, STEP_WALK) + animation(steps, STEP_THROW) + animation(steps, STEP_DEATH))
    pix = [None if frames[s] is None else
           (frames[s][0], frames[s][1] + FLOOR_DROP) + frames[s][2:] for s in order]
    box = (BODY_BOX[0], BODY_BOX[1] + FLOOR_DROP, BODY_BOX[2], BODY_BOX[3])
    boxes = [box if s in used else None for s in order]
    anims = [[(hod[f], d) for d, f in animation(steps, first)] for first in (STEP_WALK, STEP_THROW, STEP_DEATH)]
    return _write(tpl, stem, pix, boxes, anims, palette), order


def blast_box(part):
    for (lo, hi), box in BLAST_BOXES:
        if lo <= part <= hi:
            return box
    return None


def _shot_files(tpl, frames, steps, palette, stem):
    """skeleton_bomber_art.build_shot: the bomb's frames, the explosion's, one blank; 128 animations."""
    bomb, blast = animation(steps, STEP_BOMB), animation(steps, STEP_EXPLOSION)
    order = [f for _, f in bomb] + [f for _, f in blast]
    pix = [frames[f] for f in order] + [None]
    boxes = [BOMB_BOX] * len(bomb) + [blast_box(f) for _, f in blast] + [None]
    blank = len(pix) - 1
    anims = [[(k, d) for k, (d, _) in enumerate(bomb)],
             [(len(bomb) + k, d) for k, (d, _) in enumerate(blast)]]
    anims += [[(blank, BLANK_TICKS)] for _ in range(SHOT_ANIMS - len(anims))]
    return _write(tpl, stem, pix, boxes, anims, palette), order


def body_sprite(rom, read_fc, stem=STEM):
    """The bomber's own sprite: {p_<stem>.opd, c_<stem>.col, f_<stem>_NN.csr: bytes} (build_body)."""
    _check_stem(stem, "stem")
    frames, steps, palette = bomber_frames(rom)
    return _body_files(_Template(read_fc, FC_TEMPLATE), frames, steps, palette, stem)[0]


def shot_sprite(rom, read_dlc02, stem=SHOT_STEM):
    """The bombs' sprite: {p_<stem>.opd, c_<stem>.col, f_<stem>_NN.csr: bytes} (build_shot)."""
    _check_stem(stem, "shot stem")
    frames, steps, palette = bomber_frames(rom)
    return _shot_files(_Template(read_dlc02, LEGION_TEMPLATE), frames, steps, palette, stem)[0]


# ------------------------------------------------------------------------------------------------ the Compendium

def compendium_canvas(rom):
    """catacombs_enemies.picture_canvas(7) as (DICT_W, DICT_H, RGBA bytes): cotm_sprites.render's idle frame, scaled
    by the largest of 1..3 that leaves a 40 x 30 margin, centred, transparent elsewhere."""
    rom = cg.check_rom(rom)
    return _canvas(cg.enemy_sprite(rom, SKELETON_BOMBER))


def _canvas(sprite):
    (w, h, rgba), _ = cg.render_rgba(sprite)
    s = max(1, min(DICT_SCALE, (DICT_W - DICT_MARGIN_W) // w, (DICT_H - DICT_MARGIN_H) // h))
    sw, sh = w * s, h * s
    _need(sw <= DICT_W and sh <= DICT_H, "the picture's frame is larger than the Compendium picture")
    x0, y0 = (DICT_W - sw) // 2, (DICT_H - sh) // 2
    out = bytearray(DICT_W * DICT_H * 4)
    for r in range(sh):
        src = (r // s) * w
        at = ((y0 + r) * DICT_W + x0) * 4
        for c in range(sw):
            o = (src + c // s) * 4
            if rgba[o + 3]:
                out[at + 4 * c:at + 4 * c + 4] = rgba[o:o + 4]
    return DICT_W, DICT_H, bytes(out)


def compendium_picture(rom):
    """The bomber's Compendium picture as a 384 x 272 32-bit ARGB .dds with alpha (as Enemy Maker portraits); the game
    loads it as data/enemy/dictionary/enemy_<key>.dds from the enemy's package."""
    return ea._argb_dds(compendium_canvas(rom))


# ------------------------------------------------------------------------------------------------ everything

def build(rom, read_fc, read_dlc02, stem=STEM, shot_stem=SHOT_STEM):
    """Every Skeleton Bomber file: {"sprites": {file name: bytes} (body and shot; Dana puts both in the enemy's
    data/enemy/<module>/ folder), "picture": the Compendium .dds, "report": {...}}."""
    _check_stem(stem, "stem")
    _check_stem(shot_stem, "shot stem")
    _need(stem != shot_stem, "the shot's pages and palette need their own stem")
    rom = cg.check_rom(rom)
    fc, legion = _Template(read_fc, FC_TEMPLATE), _Template(read_dlc02, LEGION_TEMPLATE)
    frames, steps, palette = _bomber_frames(rom)
    body, body_order = _body_files(fc, frames, steps, palette, stem)
    shot, shot_order = _shot_files(legion, frames, steps, palette, shot_stem)
    files = dict(body)
    files.update(shot)
    report = {
        "enemy": SKELETON_BOMBER, "frames": len(frames), "body_frames": body_order, "shot_frames": shot_order,
        "animations": {name: animation(steps, first) for name, first in (
            ("walk", STEP_WALK), ("throw", STEP_THROW), ("bomb", STEP_BOMB), ("explosion", STEP_EXPLOSION),
            ("death", STEP_DEATH))},
        "template_matches": {"fc_bat": fc.matches, "legion": legion.matches},
        "body": sorted(body), "shot": sorted(shot),
        "body_anims": dict(BODY_ANIM), "shot_anims": dict(SHOT_ANIM, count=SHOT_ANIMS),
        "sha256": {n: hashlib.sha256(b).hexdigest() for n, b in sorted(files.items())},
    }
    return {"sprites": files, "picture": ea._argb_dds(_canvas(cg.enemy_sprite(rom, SKELETON_BOMBER))),
            "report": report}
