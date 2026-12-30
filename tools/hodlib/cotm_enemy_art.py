"""Castlevania: Circle of the Moon enemies' art for HoD, made from the player's own USA ROM and the player's own
official DLC (nothing of either game is shipped): the CotM enemies mod's converters (CATACOMBS_PORT.md §5).

Built so far: the Poison Worm (CotM enemy 50), in Dana's final layout (the 8-bit DLC's Bat as the template):
  body sprite   p_Cm050.opd, c_Cm050.col, f_Cm050.csr     poison_worm_art.build_module (MODULE_ANIMS, CHILD_DROP)
  shot sprite   p_Cm050w.opd, f_Cw050.csr, c_Cw050.col    poison_worm_art.build_shot_sprite (128 animations: the
                                                          crawl, falling 0x70, death 0x71, debris 0x60-0x63,
                                                          CotM's explosion 0x64; frames 4-11 SHOT_DROP lower)
  soul sprite   p_Cm050s.opd                              poison_worm_art.build_soul_sprite (unshifted; it draws
                                                          from the body's f_Cm050.csr and c_Cm050.col)
  Compendium    384 x 272 picture                         poison_worm_art.build_dictionary_picture's composition
                                                          (the mass hanging, a small worm falling, one crawling, 3x)
A clean port of DanaCrysalis's builders (CVHDmods, mods/catacombs/tools/poison_worm_art.py, ported with permission),
read from their source and never run. Only the final layout is ported: the stage-2a build() on the base game's Bat
(armc02) is retired upstream. Every sprite file is byte for byte what Dana's builder writes, checked by
test_cotm_enemy_art.py against a transcription of it. The Compendium picture's pixels are Dana's canvas; the file is
written as the Enemy Maker writes portraits (32-bit ARGB with alpha, dds.encode_argb), not Dana's DXT1
(CATACOMBS_PORT.md R5).

Inputs (all the player's own):
  rom        the USA ROM (bytes, or an opened hodlib.dumps.GbaRom): game code AAME, SHA-1 d661b01e...c522
  read(rel)  the 8-bit DLC's (B7ED140B...58) data/ folder: rel like "enemy/DLL_FCbat/p_FCbat.opd"
             (hodlib.sotn_sprites.folder_reader makes one)
Every function returns bytes (or {file name: bytes}); nothing is written. Errors are cotm_gfx.CotmGfxError.
The picture needs numpy (dds.encode_argb); the rest is the standard library.
"""
import hashlib
import re
import struct

from . import cotm_gfx as cg
from . import sotn_sprites as ss

__all__ = ["CotmEnemyArtError", "worm_frames", "explosion_frames", "body_sprite", "shot_sprite", "soul_sprite",
           "compendium_canvas", "compendium_picture", "build", "POISON_WORM", "STEM", "SHOT_STEM",
           "TEMPLATE_FOLDER", "TEMPLATE_FILES", "TEMPLATE_SHA256", "MODULE_ANIMS", "CHILD_DROP", "SHOT_DROP",
           "SHOT_ANIMS", "SHOT_DEATH_ANIM", "SHOT_FALL_ANIM", "SHOT_DEBRIS_ANIMS", "SHOT_EXPLOSION_ANIM",
           "DICT_W", "DICT_H", "DICT_SCALE"]

CotmEnemyArtError = cg.CotmGfxError          # (one error type for the readers and the art)
_need = cg._need

POISON_WORM = 50                     # CotM enemy index
WORM_FRAMES = 20                     # 0-3 the mass hanging, 4-7 a small worm falling, 8-11 crawling, 12-19 debris
STEM, SHOT_STEM = "Cm050", "Cw050"   # Dana's names (p_<STEM>.opd, p_<STEM>w.opd, p_<STEM>s.opd; f/c_<SHOT_STEM>)
PAGE = 128

# The 8-bit DLC's Bat, Dana's template (relative to that DLC's data/ folder). Recorded from HarmonyRecomp v0.6.0's copy
# of the official DLC (2026-11-24); the report says whether the player's match, other copies are not refused.
TEMPLATE_FOLDER = "enemy/DLL_FCbat/"
TEMPLATE_FILES = ("p_FCbat.opd", "c_FCbat.col", "f_FCbat.csr")
TEMPLATE_SHA256 = {
    "p_FCbat.opd": "d7f2fa42d3e05561f419af30e29573ad3711de74a0053aa0b2e0fb83c735d5a7",
    "c_FCbat.col": "8ff20e2516cdaa7e0c5edad731e745b05a659473291ba1402bd8d38a44f0e48f",
    "f_FCbat.csr": "411ce456969d58406a782b949a67052750ccacbf164631b14a611347e1dc5273",
}

# poison_worm_art.py: the module's animations as (frame, ticks) steps, frames under their CotM numbers.
CHILD_DROP = 8                       # px: small-worm frames 4-11 drawn lower (the exe rests them 8 px above a floor)
MODULE_ANIMS = [[(0, 8), (1, 8), (2, 8), (3, 8)],                    # 0 parent loop (the 8-bit Bat's hang)
                [(4, 4), (5, 4), (6, 4), (7, 4), (6, 4), (5, 4)],    # 1 child falling (the Bat's flight)
                [(8, 8), (9, 8), (10, 8), (11, 8)],                  # 2 child crawling
                [(12, 6), (13, 6)], [(14, 6), (15, 6)],              # 3-6 debris flickers
                [(16, 6), (17, 6)], [(18, 6), (19, 6)]]
SHOT_ANIMS = 0x80                    # Legion's body shot asks for animations up to 0x76
SHOT_DEATH_ANIM = 0x71
SHOT_FALL_ANIM = 0x70
SHOT_DEBRIS_ANIMS = (0x60, 0x61, 0x62, 0x63)
SHOT_EXPLOSION_ANIM = 0x64
SHOT_DROP = 16                       # px: Legion's body shot rests its position 16 px above the floor
# CotM's explosion (the common effects sheet, Dana's trace of 2026-11-20): parts and script, raw tiles loaded at
# OBJ tile 768, palette; animation step 5 = sheet frames 0, 1, 2, 4, 5, 6.
EXPLOSION_PARTS, EXPLOSION_SCRIPT = 0x453FA0, 0x4545A8
EXPLOSION_TILES, EXPLOSION_TILES_SIZE, EXPLOSION_TILE_BASE = 0x4548A4, 0xDE0 * 2, 768
EXPLOSION_PALETTE = 0x453F00
EXPLOSION_STEPS = [(0, 4), (1, 4), (2, 6), (4, 6), (5, 6), (6, 6)]
# The Compendium picture: 384 x 272, the CotM frames at 3x, each placed by its CotM origin (1x units) from the
# picture's centre column: (frame, dx, y).
DICT_W, DICT_H, DICT_SCALE = 384, 272, 3
DICT_POSES = ((0, 0, 14), (5, -18, 52), (9, 14, 76))     # the mass hanging, a small worm falling, one crawling

_STEM_RE = re.compile(r"^[A-Za-z0-9_]{1,5}$")            # c_<stem>.col must fit the Bat's 11-character slot


# ------------------------------------------------------------------------------------------------ CotM frames

def worm_frames(rom):
    """poison_worm_art.cotm_frames: the worm's 20 frames [(x, y, w, h, indices)] (one part each, flips baked, (x, y)
    its CotM offset from the anchor) and its 16-colour palette (r, g, b, 0), 5-bit."""
    rom = cg.check_rom(rom)
    return _worm_frames(rom)


def _worm_frames(rom):
    sp = cg.enemy_sprite(rom, POISON_WORM)
    o = sp.offsets
    _need(o["script"] > o["parts"], "Poison Worm: its parts do not end at its script")
    _need(not sp.trailing and sum(len(f) for f in sp.frames) * 8 == o["script"] - o["parts"],
          "Poison Worm: its part block does not end on a frame")
    _need(all(len(f) == 1 for f in sp.frames), "Poison Worm: worm frames are single-part")
    _need(len(sp.frames) == WORM_FRAMES, "Poison Worm: expected %d frames, found %d" % (WORM_FRAMES, len(sp.frames)))
    frames = [cg.baked(f[0], sp.tiles) for f in sp.frames]
    return frames, cg.palette5(rom, o["palette"])


def explosion_frames(rom):
    """poison_worm_art.explosion_frames: CotM's explosion, the six frames [(x, y, w, h, indices)] (parts composed,
    earlier parts on top) and its palette (r, g, b, 0), 5-bit."""
    rom = cg.check_rom(rom)
    return _explosion_frames(rom)


def _explosion_frames(rom):
    tiles = rom[EXPLOSION_TILES:EXPLOSION_TILES + EXPLOSION_TILES_SIZE]
    sheet, _ = cg.read_parts(rom, EXPLOSION_PARTS, EXPLOSION_SCRIPT)
    out = []
    for index, _ in EXPLOSION_STEPS:
        _need(index < len(sheet), "the effects sheet has no frame %d" % index)
        for p in sheet[index]:
            _need(p.tile >= EXPLOSION_TILE_BASE, "an explosion part below the sheet's first tile")
        out.append(cg.compose([cg.baked(p, tiles, EXPLOSION_TILE_BASE) for p in sheet[index]]))
    return out, cg.palette5(rom, EXPLOSION_PALETTE)


# ------------------------------------------------------------------------------------------------ HoD files

class _Sprite:
    """An OPD as Dana's hodsprite holds it: frames [head, hitboxes, parts (8 values + 6-byte tail)] and
    anims [head, steps (frame, ticks, 17-byte tail)] over an OpdDoc (written back as Dana's write_opd)."""

    def __init__(self, data, what):
        try:
            self.doc = ss.OpdDoc(data)
        except ss.SotnSpriteError as e:
            raise CotmEnemyArtError("%s: %s" % (what, e)) from None
        self.frames = []
        for i, rec in enumerate(self.doc.frames):
            nh = struct.unpack_from(">H", rec, 39)[0]
            boxes = [struct.unpack_from(">hhhh", rec, 45 + 8 * k) for k in range(nh)]
            at = 45 + 8 * nh
            parts = [list(p) + [rec[at + 22 * k + 16:at + 22 * k + 22]]
                     for k, p in enumerate(self.doc.frame_parts(i))]
            self.frames.append([rec[:45], boxes, parts])
        self.anims = [[rec[:39], [list(s) for s in ss.anim_steps(rec)]] for rec in self.doc.anims]

    def rename_page(self, name):
        """Dana's Texture.encode: the entry kept as read when nothing changes, else written anew (name, w, h, flag)."""
        raw = self.doc.textures[0]
        w, h, flag = struct.unpack_from(">HHB", raw, 33)
        if raw[1:1 + raw[0]] != name.encode("ascii"):
            self.doc.textures[0] = ss.texture_entry(name, w, h, flag)

    def to_bytes(self, what):
        for i, (_, steps) in enumerate(self.anims):
            for f, _, tail in steps:
                _need(0 <= f < len(self.frames) and len(tail) == 17, "%s: animation %d uses frame %d" % (what, i, f))
        try:
            self.doc.frames = [ss.frame_record(head, boxes, [tuple(p) for p in parts])
                               for head, boxes, parts in self.frames]
            self.doc.anims = [ss.anim_record(head, [tuple(s) for s in steps]) for head, steps in self.anims]
            return self.doc.to_bytes()
        except (struct.error, ss.SotnSpriteError) as e:
            raise CotmEnemyArtError("%s: a value does not fit the sprite file (%s)" % (what, e)) from None


def _read(read, rel):
    try:
        b = read(rel)
    except (OSError, KeyError, ValueError) as e:
        raise CotmEnemyArtError("%s: %s" % (rel, e)) from None
    _need(isinstance(b, (bytes, bytearray)), "%s: not read" % rel)
    return bytes(b)


class _Template:
    """The Bat's three files, checked as Dana's builder asserts (a 5-bit palette file, one 128x128 4-bit page)."""

    def __init__(self, read):
        opd, col, csr = (_read(read, TEMPLATE_FOLDER + n) for n in TEMPLATE_FILES)
        self.matches = {n: hashlib.sha256(b).hexdigest() == TEMPLATE_SHA256[n]
                        for n, b in zip(TEMPLATE_FILES, (opd, col, csr))}
        _need(len(col) >= 0x20 + 4096 * 4, "c_FCbat.col: short palette file")
        self.col_header = col[:0x20]
        _need(self.col_header[0x1F] == 2, "c_FCbat.col: expected a 5-bit palette file")
        _need(len(csr) >= ss.CSR_HEADER, "f_FCbat.csr: short page")
        self.csr_header = csr[:ss.CSR_HEADER]
        w, h = struct.unpack_from(">HH", csr, 0x20)
        _need((w, h) == (PAGE, PAGE) and csr[0x24] != 1, "f_FCbat.csr: expected a 128x128 4-bit page")
        self.csr_extra = csr[ss.CSR_HEADER + PAGE * PAGE // 2:]
        self.opd = opd
        sp = _Sprite(opd, "p_FCbat.opd")
        _need(sp.doc.textures and sp.frames and sp.frames[0][2], "p_FCbat.opd: no page or no first part")
        _need(len(sp.anims) >= 2 and sp.anims[1][1], "p_FCbat.opd: expected the Bat's two animations")
        _need(sp.doc.palette_block[5] <= 11, "p_FCbat.opd: unexpected palette name")


def _csr(tpl, page):
    _need(len(page) == PAGE * PAGE and max(page, default=0) <= 15, "a pixel index above 15 on a 4-bit page")
    hdr = bytearray(tpl.csr_header)
    struct.pack_into(">HH", hdr, 0x20, PAGE, PAGE)
    return bytes(hdr) + bytes((page[i] << 4) | page[i + 1] for i in range(0, len(page), 2)) + tpl.csr_extra


def _col(tpl, palettes):
    """Dana's write_col: the header, then every palette's (b, g, r, pad)."""
    return tpl.col_header + b"".join(bytes((c[2], c[1], c[0], c[3])) for pal in palettes for c in pal)


def _check_stem(stem, what):
    _need(isinstance(stem, str) and _STEM_RE.match(stem), "%s %r: 1 to 5 letters, digits or _" % (what, stem))


def _body(tpl, frames, stem, child_drop):
    """poison_worm_art.build_module's sprite (in memory): the Bat's OPD with the worm's frames and MODULE_ANIMS."""
    sp = _Sprite(tpl.opd, "p_FCbat.opd")
    spots = cg.row_pack([(f[2], f[3]) for f in frames], PAGE)
    sp.rename_page("f_%s.csr" % stem)
    _palette_name(sp, "c_%s.col" % stem)
    head, part0 = sp.frames[0][0], sp.frames[0][2][0]
    sp.frames = []
    for k, ((fx, fy, fw, fh, _), (gx, gy)) in enumerate(zip(frames, spots)):
        if 4 <= k <= 11:                     # small worm: drawn lower
            fy += child_drop
        part = [fx, fy, 0, gx, gy, fw, fh, 0, part0[8]]
        sp.frames.append([head, [(fx + 2, fy + 1, max(fw - 4, 2), max(fh - 2, 2))], [part]])
    template_anim = sp.anims[1]
    tail = template_anim[1][0][2]
    sp.anims = [[sp.anims[k][0] if k < len(sp.anims) else template_anim[0], [[f, t, tail] for f, t in steps]]
                for k, steps in enumerate(MODULE_ANIMS)]
    return sp


def _palette_name(sp, name):
    try:
        sp.doc.palette = name
    except ss.SotnSpriteError as e:
        raise CotmEnemyArtError("%s: %s" % (name, e)) from None


def _page(frames):
    return cg.page_pixels([f[2:] for f in frames], cg.row_pack([(f[2], f[3]) for f in frames], PAGE), PAGE)


def body_sprite(rom, read, stem=STEM):
    """The worm's own sprite: {p_<stem>.opd, c_<stem>.col, f_<stem>.csr: bytes} (poison_worm_art.build_module)."""
    _check_stem(stem, "stem")
    frames, palette = worm_frames(rom)
    return _body_files(_Template(read), frames, palette, stem)


def _body_files(tpl, frames, palette, stem):
    sp = _body(tpl, frames, stem, CHILD_DROP)
    return {"p_%s.opd" % stem: sp.to_bytes("p_%s.opd" % stem), "c_%s.col" % stem: _col(tpl, [palette] * 256),
            "f_%s.csr" % stem: _csr(tpl, _page(frames))}


def shot_sprite(rom, read, stem=STEM, shot_stem=SHOT_STEM):
    """The small-worm shot's sprite: {p_<stem>w.opd, f_<shot_stem>.csr, c_<shot_stem>.col: bytes}
    (poison_worm_art.build_shot_sprite): the worm's frames SHOT_DROP lower, then CotM's explosion (palette 1)."""
    _check_stem(stem, "stem")
    _check_stem(shot_stem, "shot stem")
    rom = cg.check_rom(rom)
    frames, palette = _worm_frames(rom)
    boom, boom_palette = _explosion_frames(rom)
    return _shot_files(_Template(read), frames, palette, boom, boom_palette, stem, shot_stem)


def _shot_files(tpl, frames, palette, boom, boom_palette, stem, shot_stem):
    sp = _body(tpl, frames, stem, SHOT_DROP)
    spots = cg.row_pack([(f[2], f[3]) for f in frames + boom], PAGE)
    page = cg.page_pixels([f[2:] for f in frames + boom], spots, PAGE)
    sp.rename_page("f_%s.csr" % shot_stem)
    _palette_name(sp, "c_%s.col" % shot_stem)
    head, part0 = sp.frames[0][0], sp.frames[0][2][0]
    first = len(sp.frames)
    for (fx, fy, fw, fh, _), (gx, gy) in zip(boom, spots[len(frames):]):
        sp.frames.append([head, [], [[fx, fy, 0, gx, gy, fw, fh, 1 << 8, part0[8]]]])
    template = sp.anims[2]
    tail = template[1][0][2]
    crawl = [[f, t, tail] for f, t in MODULE_ANIMS[2]]
    pick = {SHOT_DEATH_ANIM: [[f, t, tail] for f, t in MODULE_ANIMS[3]],
            SHOT_FALL_ANIM: [[f, t, tail] for f, t in MODULE_ANIMS[1]],
            SHOT_EXPLOSION_ANIM: [[first + k, t, tail] for k, (_, t) in enumerate(EXPLOSION_STEPS)]}
    for k, anim in enumerate(SHOT_DEBRIS_ANIMS):
        pick[anim] = [[f, t, tail] for f, t in MODULE_ANIMS[3 + k]]
    for frame in sp.frames[12:20]:          # debris chunks: no hitboxes (harmless, can't be hit)
        frame[1] = []
    sp.anims = [[template[0], [list(s) for s in pick.get(k, crawl)]] for k in range(SHOT_ANIMS)]
    name = "p_%sw.opd" % stem
    return {name: sp.to_bytes(name), "f_%s.csr" % shot_stem: _csr(tpl, page),
            "c_%s.col" % shot_stem: _col(tpl, [palette, boom_palette] + [palette] * 254)}


def soul_sprite(rom, read, stem=STEM):
    """The soul's copy of the worm sprite: {p_<stem>s.opd: bytes} (poison_worm_art.build_soul_sprite): unshifted
    frames, every animation the crawl. It draws from the body's f_<stem>.csr and c_<stem>.col."""
    _check_stem(stem, "stem")
    frames, _ = worm_frames(rom)
    return _soul_files(_Template(read), frames, stem)


def _soul_files(tpl, frames, stem):
    sp = _body(tpl, frames, stem, 0)
    for anim in sp.anims:
        tail = anim[1][0][2]
        anim[1] = [[f, t, tail] for f, t in MODULE_ANIMS[2]]
    name = "p_%ss.opd" % stem
    return {name: sp.to_bytes(name)}


# ------------------------------------------------------------------------------------------------ the Compendium

def compendium_canvas(rom):
    """The worm's Compendium picture as (DICT_W, DICT_H, RGBA bytes): Dana's composition, transparent elsewhere."""
    frames, palette = worm_frames(rom)
    return _canvas(frames, palette)


def _canvas(frames, palette):
    rgb = [cg.rgb8(c) for c in palette]
    canvas = cg.Canvas(DICT_W, DICT_H)
    cx = DICT_W // (2 * DICT_SCALE)
    for frame, dx, y in DICT_POSES:
        fx, fy, w, h, px = frames[frame]
        canvas.paste(w, h, px, rgb, (cx + dx + fx) * DICT_SCALE, (y + fy) * DICT_SCALE, DICT_SCALE)
    return DICT_W, DICT_H, canvas.rgba()


def _argb_dds(canvas):
    try:
        import numpy as np
        from . import dds
    except ImportError:
        raise CotmEnemyArtError("numpy is needed to write the Compendium picture") from None
    w, h, rgba = canvas
    return dds.encode_argb(np.frombuffer(rgba, np.uint8).reshape(h, w, 4), mips=1)


def compendium_picture(rom):
    """The worm's Compendium picture as a 384 x 272 32-bit ARGB .dds with alpha (as Enemy Maker portraits); the game
    loads it as data/enemy/dictionary/enemy_<key>.dds from the enemy's package."""
    return _argb_dds(compendium_canvas(rom))


# ------------------------------------------------------------------------------------------------ everything

def build(rom, read, stem=STEM, shot_stem=SHOT_STEM):
    """Every Poison Worm file: {"sprites": {file name: bytes} (body, shot and soul; Dana puts all of them in the
    enemy's data/enemy/<module>/ folder), "picture": the Compendium .dds, "report": {...}}."""
    _check_stem(stem, "stem")
    _check_stem(shot_stem, "shot stem")
    _need(stem != shot_stem, "the shot's page and palette need their own stem")
    rom = cg.check_rom(rom)
    tpl = _Template(read)
    frames, palette = _worm_frames(rom)
    boom, boom_palette = _explosion_frames(rom)
    files = {}
    body = _body_files(tpl, frames, palette, stem)
    shot = _shot_files(tpl, frames, palette, boom, boom_palette, stem, shot_stem)
    soul = _soul_files(tpl, frames, stem)
    for part in (body, shot, soul):
        files.update(part)
    report = {
        "enemy": POISON_WORM, "frames": len(frames), "explosion_frames": len(boom),
        "template_matches": tpl.matches,
        "body": sorted(body), "shot": sorted(shot), "soul": sorted(soul),
        "soul_uses": ["f_%s.csr" % stem, "c_%s.col" % stem],
        "module_anims": {"parent": 0, "falling": 1, "crawling": 2, "debris": [3, 4, 5, 6]},
        "shot_anims": {"count": SHOT_ANIMS, "falling": SHOT_FALL_ANIM, "death": SHOT_DEATH_ANIM,
                       "debris": list(SHOT_DEBRIS_ANIMS), "explosion": SHOT_EXPLOSION_ANIM, "other": "crawl"},
        "sha256": {n: hashlib.sha256(b).hexdigest() for n, b in sorted(files.items())},
    }
    return {"sprites": files, "picture": _argb_dds(_canvas(frames, palette)), "report": report}
