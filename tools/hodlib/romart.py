"""Generic ROM art: HoD sprites made from frames of the player's own Order of Ecclesia, Dawn of Sorrow or Portrait of
Ruin (NDS), Circle of the Moon, Harmony of Dissonance or Aria of Sorrow (GBA, every region on hodlib/gba_art's list)
ROM, Rusty's PC-98 hard disk (pc98-tbl sheets), a DxLib game's install (dxlib-cells sheets: Rosenkreuzstilette and
Freudenstachel on Steam) or a PC game's install whose art is .png pages (png-sheet: Cave Story+, La-Mulana) or an Inti
Creates game's install (inti-osb sprite banks: Bloodstained: Curse of the Moon 1 and 2, Grim Guardians: Demon Purge and
Gal Guardians: Servants of the Dark on Steam) or a J2ME phone game's .jar (j2me-frames: Castlevania: Order of Shadows),
as a mod's data says
(resource recipe kind "rom-sprite", docs/research/ROM_ART_RECIPES.md). No mod's art is written here: a .hodmod names the
ROM, the source frames, what to do with them and the files that come out; the built-in mods' recipes are data too
(hodlib/rom_art/*.json).

  parse(p)           the params checked and normalised (RomArtError)
  rom_spec(p)        {"kind", "game_code", "game_codes", "inputs", "fallback", "capability"} of parsed params
                     (game_codes: the releases the recipe runs on, gba_art.codes: its ROM and those keeping its offsets)
  outputs(p)         {output name: ("file", game path, True) | ("package", package path)} (ROM run and fallback)
  carried(p)         the mod's own files (files/...) the fallback and the sprites' "own" animations read
  run(p, rom, read, carried_files)   {output name: bytes}; rom None: the fallback (an optional ROM not given)

rom: read_file(key) over the ROM's files (a path in the NDS filesystem) and ranges ("@0x<offset>:<size>", as
hodlib/ooe_glyphs.range_key). read(rel) -> bytes: a game file under data/ ("opd/...") or an official DLC's
("dlc:NN/data/..."). Readers and writers are the shared ones (hodlib/cotm_gfx.py, sotn_sprites.py); everything
comes out byte for byte as the converters they generalise (test_romart.py).
"""
import io
import math
import re
import struct

from . import cotm_gfx as cg
from . import dxlib
from . import gba_art as ga
from . import j2me
from . import cavestory_lamulana as cslm
from . import inti
from . import pc98
from . import pcgames
from . import nes_gfx
from . import sotn_sprites as ss

PAGE = 128


class RomArtError(ValueError):
    pass


def _need(cond, what):
    if not cond:
        raise RomArtError(what)


def range_key(offset, size):
    return "@0x%X:%d" % (offset, size)


def _range_of(key):
    """(offset, size) of a range key."""
    off, size = key[3:].split(":")
    return int(off, 16), int(size)


# The ROMs whose readers are written: game code -> its dump kind, name, capability, the source formats it has and,
# for a ROM read whole, its size (the one range every recipe of it reads).
ROMS = {
    "YR9E": {"source": "nds-rom", "name": "Castlevania: Order of Ecclesia (USA)", "capability": "ooe-convert",
             "formats": ("ooe-sprite", "ds-sprite"), "whole": None},
    # (the two other DS games on the same engine: ds-sprite reads their so/ sprite files, or a sprite kept in the
    # game's code (arm9 or an overlay, by RAM address: Dawn of Sorrow keeps its players' there), their sc/ pages and
    # palettes; docs/research/ROM_ART_RECIPES.md section 12)
    "ACVE": {"source": "nds-rom", "name": "Castlevania: Dawn of Sorrow (USA)", "capability": "dos-convert",
             "formats": ("ds-sprite",), "whole": None},
    "ACBE": {"source": "nds-rom", "name": "Castlevania: Portrait of Ruin (USA)", "capability": "por-convert",
             "formats": ("ds-sprite",), "whole": None},
    # (the Japanese and Korean DS releases: the same sprite, page and sound files as the USA ones, the code moved;
    # each its own code, so a recipe's RAM addresses and sha256 pins are that release's. ACBJ is both Japanese
    # revisions: their files' sha256 tell them apart. ROM_ART_RECIPES.md section 12)
    "ACVJ": {"source": "nds-rom", "name": "Akumajou Dracula: Sougetsu no Juujika (Japan)", "capability": "dos-convert",
             "formats": ("ds-sprite",), "whole": None},
    "ACBJ": {"source": "nds-rom", "name": "Akumajou Dracula: Gallery of Labyrinth (Japan)",
             "capability": "por-convert", "formats": ("ds-sprite",), "whole": None},
    "YR9J": {"source": "nds-rom", "name": "Akumajou Dracula: Ubawareta Kokuin (Japan)", "capability": "ooe-convert",
             "formats": ("ooe-sprite", "ds-sprite"), "whole": None},
    "YR9K": {"source": "nds-rom", "name": "Castlevania: Order of Ecclesia (Korea)", "capability": "ooe-convert",
             "formats": ("ooe-sprite", "ds-sprite"), "whole": None},
    "AAME": {"source": "gba-rom", "name": "Castlevania: Circle of the Moon (USA)", "capability": "cotm-convert",
             "formats": ("cotm-enemy", "cotm-sheet"), "whole": cg.ROM_SIZE},
    # (Harmony of Dissonance and Aria of Sorrow, each release its own code, read whole as CotM is: gba-sprite reads a
    # sprite's frames of parts, gba-cells a page cut into equal cells (Soma's poses, which the game swaps into one
    # frame). A European release that keeps the USA one's offsets (AAMP, ACHP) runs the USA code's recipes:
    # gba_art.RELEASES, ROM_ART_RECIPES.md section 13)
    "ACHE": {"source": "gba-rom", "name": "Castlevania: Harmony of Dissonance (USA)", "capability": "hodis-convert",
             "formats": ("gba-sprite", "gba-cells"), "whole": ga.ROM_SIZE},
    "ACHJ": {"source": "gba-rom", "name": "Castlevania: Byakuya no Concerto (Japan)", "capability": "hodis-convert",
             "formats": ("gba-sprite", "gba-cells"), "whole": ga.ROM_SIZE},
    "A2CE": {"source": "gba-rom", "name": "Castlevania: Aria of Sorrow (USA)", "capability": "aos-convert",
             "formats": ("gba-sprite", "gba-cells"), "whole": ga.ROM_SIZE},
    "A2CP": {"source": "gba-rom", "name": "Castlevania: Aria of Sorrow (Europe)", "capability": "aos-convert",
             "formats": ("gba-sprite", "gba-cells"), "whole": ga.ROM_SIZE},
    "A2CJ": {"source": "gba-rom", "name": "Castlevania: Akatsuki no Minuet (Japan)", "capability": "aos-convert",
             "formats": ("gba-sprite", "gba-cells"), "whole": ga.ROM_SIZE},
    # (the Double Packs: one code per game on the cart, its whole 16 MB ROM read; the dump's game code is BXKE/BXKP)
    "BXKE-ACH": {"source": "gba-rom", "name": "Castlevania Double Pack (USA): Harmony of Dissonance",
                 "capability": "hodis-convert", "formats": ("gba-sprite", "gba-cells"), "whole": ga.DOUBLE_PACK_SIZE},
    "BXKE-A2C": {"source": "gba-rom", "name": "Castlevania Double Pack (USA): Aria of Sorrow",
                 "capability": "aos-convert", "formats": ("gba-sprite", "gba-cells"), "whole": ga.DOUBLE_PACK_SIZE},
    "BXKP-ACH": {"source": "gba-rom", "name": "Castlevania Double Pack (Europe): Harmony of Dissonance",
                 "capability": "hodis-convert", "formats": ("gba-sprite", "gba-cells"), "whole": ga.DOUBLE_PACK_SIZE},
    "BXKP-A2C": {"source": "gba-rom", "name": "Castlevania Double Pack (Europe): Aria of Sorrow",
                 "capability": "aos-convert", "formats": ("gba-sprite", "gba-cells"), "whole": ga.DOUBLE_PACK_SIZE},
    # (a PC-98 hard disk has no game code: this is the name the resources block's pc98-hdi accepts give the game;
    # the release, Japanese or the English patch, is told by its files' sha256)
    "PC98-RUSTY": {"source": "pc98-hdi", "name": "Rusty (PC-98, C-Lab)", "capability": "pc98-convert",
                   "formats": ("pc98-tbl",), "whole": None},
    # (a DxLib game's install folder has no game code either: the names its dxlib-game accepts give the game, the
    # release told by its files' sha256 (the program); dxlib-cells cuts a .bmp sheet in its archives into cells.
    # ROM_ART_RECIPES.md section 15)
    "RKS-STEAM": {"source": "dxlib-game", "name": "Rosenkreuzstilette (Steam)", "capability": "rks-convert",
                  "formats": ("dxlib-cells",), "whole": None},
    "RKSF-STEAM": {"source": "dxlib-game", "name": "Rosenkreuzstilette Freudenstachel (Steam)",
                   "capability": "rks-convert", "formats": ("dxlib-cells",), "whole": None},
    # (a GameMaker or Unity game's install folder (pc-game, hodlib/pcgames.py): no game code either, the release
    # told by its files' sha256; pc-frames reads a sprite's frames out of data.win or a Unity .assets file.
    # ROM_ART_RECIPES.md section 16)
    "LUNANIGHTS-STEAM": {"source": "pc-game", "name": "Touhou Luna Nights (Steam)",
                         "capability": "pcgame-convert", "formats": ("pc-frames",), "whole": None},
    "GESTALT-STEAM": {"source": "pc-game", "name": "Gestalt: Steam & Cinder (Steam)",
                      "capability": "pcgame-convert", "formats": ("pc-frames",), "whole": None},
    "LAMULANA2-STEAM": {"source": "pc-game", "name": "La-Mulana 2 (Steam)",
                        "capability": "pcgame-convert", "formats": ("pc-frames",), "whole": None},
    # (a PC game whose art is .png pages, its folder read as a png-game source; no game code: the names its accepts
    # give the game, the release told by its files' sha256. png-sheet cuts a page into cells, the recipe's rects or a
    # La-Mulana .mdd's rects. ROM_ART_RECIPES.md section 18)
    "CSPLUS-STEAM": {"source": "png-game", "name": "Cave Story+ (Steam)", "capability": "csplus-convert",
                     "formats": ("png-sheet",), "whole": None},
    "LAMULANA-STEAM": {"source": "png-game", "name": "La-Mulana (Steam)", "capability": "lamulana-convert",
                       "formats": ("png-sheet",), "whole": None},
    # (an Inti Creates game's install: no game code either, the release told by its program's sha256; inti-osb draws
    # a sprite bank's frames. ROM_ART_RECIPES.md section 17)
    "COTM-STEAM": {"source": "inti-game", "name": "Bloodstained: Curse of the Moon (Steam)",
                   "capability": "inti-convert", "formats": ("inti-osb",), "whole": None},
    "COTM2-STEAM": {"source": "inti-game", "name": "Bloodstained: Curse of the Moon 2 (Steam)",
                    "capability": "inti-convert", "formats": ("inti-osb",), "whole": None},
    "GGDP-STEAM": {"source": "inti-game", "name": "Grim Guardians: Demon Purge (Steam)",
                   "capability": "inti-convert", "formats": ("inti-osb",), "whole": None},
    "GGSD-STEAM": {"source": "inti-game", "name": "Gal Guardians: Servants of the Dark (Steam)",
                   "capability": "inti-convert", "formats": ("inti-osb",), "whole": None},
    # (a J2ME phone game's .jar, or a .zip holding it: its resources by number, both v1.0.8 builds the same; j2me-frames
    # cuts a picture into the frames metainfo.bin gives it. ROM_ART_RECIPES.md section 22)
    j2me.GAME_CODE: {"source": "j2me-jar", "name": j2me.GAME_NAME, "capability": "oos-convert",
                     "formats": ("j2me-frames",), "whole": None},
}
# (the three USA Castlevania games on the NES: an iNES file has no game code, so these are the names hodlib/dumps
# gives them by the SHA-1 of the ROM's body; nes-sprite reads their metasprites and patterns, the ROM read whole,
# offsets into its body (the header not counted); docs/research/ROM_ART_RECIPES.md section 14)
for _code, _g in sorted((g["code"], g) for g in nes_gfx.dumps.NES_GAMES.values()):
    ROMS[_code] = {"source": "nes-rom", "name": _g["name"], "capability": _g["capability"],
                   "formats": ("nes-sprite",), "whole": _g["size"]}
del _code, _g
# ds-sprite: the ROM's header (the arm9's RAM address at 0x28), and the code files hodlib/dumps.NdsRom names as
# DSVEdit does (its /ftc/ folder): the arm9, the overlay table and each overlay (overlay9_<id>)
NDS_HEADER = range_key(0, 0x200)
FTC_ARM9, FTC_Y9, FTC_OVERLAY = "ftc/arm9.bin", "ftc/arm9_overlay_table.bin", "ftc/overlay9_%d"
DS_RAM = (0x02000000, 0x023FFFFF)   # (the DS's main RAM: where a RAM address may point)
DS_PAGES = {0x2000: 128, 0x8000: 256}   # (a 4-bit page file's size -> its width: 128x128 or 256x256)
DS_PAGE_8BIT = (0x4000, 0x10000)        # (8-bit pages, 256-colour: not read)
DS_MAGIC = 0xBEEFF00D                   # (a so/ sprite file's first word)
PC98_ORIGINS = ("bottom-center", "center", "top-left", "game")
# (origin "game": where the game draws each frame. PAGE0 (Rusty) and PAGE1's whip from JO.EXE's tables
# (pc98.rusty_offsets, pc98.whip_offsets), the origin at her 64x48 player box's bottom centre, where the game centres
# her frames (all but the rope-swing poses 36-38), so the whip lines up with her; every other frame at the game's
# bottom-centre draw point (pc98.draw_anchor), which needs no JO.EXE)
PC98_GAME_ANCHOR_X, PC98_GAME_ANCHOR_Y = pc98.BOX_W // 2, pc98.BOX_H
PC98_GAME_TABLES = ("PAGE0.TBL", "PAGE1.TBL")
# (a pc98-tbl source's "scale": the PC-98's 640x400 screen is shown 4:3, so its pixels are 1.2 times taller than wide
# and the raw frames look squashed in HoD, whose pixels are square)
PC98_SCALE_MODES = ("aspect", "none", "match", "factor")
PC98_PIXEL_ASPECT = 1.2
# (standing height in pixels, opaque rows of the first frame of animation 0, of HoD's full-size characters, measured
# from the game's own OPD sprites by Dana: what "match" can name)
PC98_MATCH_HEIGHTS = {"alucard": 48, "shanoa": 46, "richter": 44, "yoko": 44}
PC98_SCALE_KEYS = {"aspect": ("pixel_aspect", "keep", "slim"), "none": (),
                   "match": ("match", "frame", "pixel_aspect", "slim"), "factor": ("x", "y")}


def _pc98_scale(v, what):
    """A pc98-tbl source's scale, as {"mode", ...} with every value filled in. A string is a mode name, or a
    character's name for "match"."""
    if isinstance(v, str):
        v = {"mode": "match", "match": v} if v in PC98_MATCH_HEIGHTS else {"mode": v}
    _need(isinstance(v, dict), "%s: a mode name (%s), a character (%s) or {\"mode\": ...}" % (
        what, " | ".join(PC98_SCALE_MODES), " | ".join(PC98_MATCH_HEIGHTS)))
    mode = v.get("mode", "aspect")
    _need(mode in PC98_SCALE_MODES, "%s: mode is %s" % (what, " | ".join(PC98_SCALE_MODES)))
    _keys(v, what, (), ("mode",) + PC98_SCALE_KEYS[mode])
    out = {"mode": mode}
    if "pixel_aspect" in PC98_SCALE_KEYS[mode]:
        out["pixel_aspect"] = v.get("pixel_aspect", PC98_PIXEL_ASPECT)
        _need(_num(out["pixel_aspect"], 0.5, 2), "%s: pixel_aspect (pixel height / width) is 0.5 to 2" % what)
        out["slim"] = v.get("slim", 1)
        _need(_num(out["slim"], 0.5, 1.5), "%s: slim (an extra width factor) is 0.5 to 1.5" % what)
    if mode == "aspect":
        out["keep"] = v.get("keep", "height")
        _need(out["keep"] in ("height", "width"), "%s: keep is height (narrower) or width (taller)" % what)
    elif mode == "match":
        _need("match" in v, "%s: match names a character (%s) or a height in pixels" % (
            what, " | ".join(PC98_MATCH_HEIGHTS)))
        m = v["match"]
        _need((isinstance(m, str) and m in PC98_MATCH_HEIGHTS) or _whole(m, 8, 256), "%s: match is %s or a height of 8 to 256 pixels" % (
            what, " | ".join(PC98_MATCH_HEIGHTS)))
        out["match"] = PC98_MATCH_HEIGHTS.get(m, m) if isinstance(m, str) else m
        out["frame"] = v.get("frame", 0)
        _need(_whole(out["frame"], 0, 4095), "%s: frame (the pose whose height is matched) is a frame number" % what)
    elif mode == "factor":
        for k in ("x", "y"):
            out[k] = v.get(k, 1)
            _need(_num(out[k], 0.25, 4), "%s: %s is 0.25 to 4" % (what, k))
    return out
CARRIED_FORMATS = ("png-pages",)
NOTE_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9 .,;:'()\-]{0,119}\Z")
NAME_RE = re.compile(r"[A-Za-z0-9_.-]{1,64}\Z")
SRC_RE = re.compile(r"[a-z0-9][a-z0-9_-]{0,31}\Z")
ROM_PATH_RE = re.compile(r"[A-Za-z0-9_\-]{1,64}(/[A-Za-z0-9_.\-]{1,64}){0,7}\Z")
PC98_PATH_RE = re.compile(r"[A-Za-z0-9_.\-]{1,64}(/[A-Za-z0-9_.\-]{1,64}){0,7}\Z")   # (a DOS file at the root)
GAME_RE = re.compile(r"(dlc:\d\d/data/)?[A-Za-z0-9_\-]{1,64}(/[A-Za-z0-9_.\-]{1,64}){0,7}\Z")
CARRIED_RE = re.compile(r"files/[A-Za-z0-9_\-./]{1,200}\Z")
FOLDER_RE = re.compile(r"(file:data/(opd|enemy)|package:data)(/[A-Za-z0-9_\-]{1,64}){1,6}/\Z")
OPS = {"move": 2, "flip": 1, "tilt": 2, "rotate": 1, "scale": 1, "crop": 4}
MAX_FRAMES, MAX_ANIMS, MAX_STEPS = 4096, 256, 512
MAX_SIDE = 512            # (an image, after each op: wider or taller is refused)
MAX_WORK = 16 << 20       # (pixels the ops of one run may touch in all: a recipe can't keep the loader busy)
MAX_PNG = 1 << 20         # (a carried page's file size)
MAX_PARTS = 256           # (parts in one source frame)
MAX_BOXES = 16            # (a frame's boxes, "boxes")
MAX_PAGES = 64            # (pages of a rows sprite with "pages_max"; HoD's own bodies use up to 61)


# ------------------------------------------------------------------------------------------------ checking params

def _whole(v, lo, hi):
    return isinstance(v, int) and not isinstance(v, bool) and lo <= v <= hi


def _num(v, lo, hi):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and (isinstance(v, int) or math.isfinite(v)) and lo <= v <= hi


def _offset(v, what, limit):
    """A ROM offset: a whole number or a hex string "0x..."."""
    if isinstance(v, str) and re.fullmatch(r"0x[0-9A-Fa-f]{1,8}", v):
        v = int(v, 16)
    _need(_whole(v, 0, limit), "%s: an offset in the ROM (0 to 0x%X, a number or \"0x...\")" % (what, limit))
    return v


def _keys(d, what, need, allow=()):
    _need(isinstance(d, dict), "%s: an object" % what)
    extra = set(d) - set(need) - set(allow)
    _need(not extra, "%s: unknown keys %s" % (what, ", ".join(sorted(extra))))
    miss = [k for k in need if k not in d]
    _need(not miss, "%s: needs %s" % (what, ", ".join(miss)))


def _path(v, rx, what):
    _need(isinstance(v, str) and rx.match(v) and not any(x in ("", ".", "..") for x in v.replace(":", "/").split("/")),
          "%s: a path (%s)" % (what, v if isinstance(v, str) else type(v).__name__))
    return v


def _dxlib_source(s, what):
    """A dxlib-cells source: a .bmp sheet in the game's folder or archives (file), cut into cells of cell [w, h]."""
    _keys(s, what, ("format", "file", "cell"), ("origin", "key", "palette", "colours"))
    f = _path(s["file"], dxlib.PATH_RE, what + " file")
    _need(f.lower().endswith(".bmp"), "%s: file names a .bmp sheet" % what)
    c = s["cell"]
    _need(isinstance(c, list) and len(c) == 2 and all(_whole(v, 1, dxlib.MAX_CELL) for v in c),
          "%s: cell is [w, h], 1 to %d" % (what, dxlib.MAX_CELL))
    o = s.get("origin", dxlib.ORIGINS[0])
    _need(o in dxlib.ORIGINS or (isinstance(o, list) and len(o) == 2 and _whole(o[0], 0, c[0]) and
                                 _whole(o[1], 0, c[1])),
          "%s: origin is %s or [x, y] inside the cell" % (what, " | ".join(dxlib.ORIGINS)))
    k = s.get("key", [0, 0, 0])
    _need(isinstance(k, list) and len(k) == 3 and all(_whole(v, 0, 255) for v in k),
          "%s: key is the transparent colour [r, g, b], 0 to 255 (absent: black)" % what)
    _need(s.get("palette", "sheet") in ("sheet", "cell"), "%s: palette is sheet (one for every cell) or cell (palette "
          "n from cell n)" % what)
    _need(_whole(s.get("colours", 15), 1, 15), "%s: colours 1 to 15" % what)
    return {"format": "dxlib-cells", "file": f, "cell": list(c), "origin": o if isinstance(o, str) else list(o),
            "key": list(k), "palette": s.get("palette", "sheet"), "colours": s.get("colours", 15)}


def _inti_source(s, what):
    """An inti-osb source: a sprite bank (.osb) by the game's name for it (file), drawn frame by frame."""
    _keys(s, what, ("format", "file"), ("palette", "colours", "palette_from"))
    f = _path(s["file"], inti.PATH_RE, what + " file")
    _need(f.lower().endswith(".osb"), "%s: file names a sprite bank (.osb)" % what)
    _need(s.get("palette", "sheet") in inti.PALETTES, "%s: palette is sheet (one for the bank) or frame (palette n "
          "from frame n)" % what)
    _need(_whole(s.get("colours", 15), 1, 15), "%s: colours 1 to 15" % what)
    out = {"format": "inti-osb", "file": f, "palette": s.get("palette", "sheet"), "colours": s.get("colours", 15)}
    if "palette_from" in s:
        pf = s["palette_from"]
        _need(out["palette"] == "sheet" and isinstance(pf, list) and 1 <= len(pf) <= 256 and
              all(_whole(n, 0, inti.MAX_FRAMES - 1) for n in pf), "%s: palette_from is a list of 1 to 256 frame "
              "numbers whose colours make the bank's palette (palette sheet only)" % what)
        out["palette_from"] = list(pf)
    return out


def _png_source(s, what):
    """A png-sheet source: a .png page in the game's folder (file), cut into cells of cell [w, h], or into rects
    [[x, y, w, h], ...], or into the rects of a La-Mulana .mdd (mdd: its path)."""
    _keys(s, what, ("format", "file"), ("cell", "rects", "mdd", "origin", "key", "palette", "colours"))
    f = _path(s["file"], cslm.PATH_RE, what + " file")
    _need(f.lower().endswith(".png"), "%s: file names a .png page" % what)
    how = [k for k in ("cell", "rects", "mdd") if k in s]
    _need(len(how) == 1, "%s: give one of cell [w, h], rects [[x, y, w, h], ...] or mdd (a .mdd's path)" % what)
    out = {"format": "png-sheet", "file": f}
    side = cslm.MAX_CELL
    if "cell" in s:
        c = s["cell"]
        _need(isinstance(c, list) and len(c) == 2 and all(_whole(v, 1, cslm.MAX_CELL) for v in c),
              "%s: cell is [w, h], 1 to %d" % (what, cslm.MAX_CELL))
        out["cell"] = list(c)
    elif "rects" in s:
        rs = s["rects"]
        _need(isinstance(rs, list) and 1 <= len(rs) <= cslm.MAX_RECTS and all(
            isinstance(r, list) and len(r) == 4 and _whole(r[0], 0, cslm.MAX_SHEET - 1) and
            _whole(r[1], 0, cslm.MAX_SHEET - 1) and _whole(r[2], 1, cslm.MAX_CELL) and
            _whole(r[3], 1, cslm.MAX_CELL) for r in rs),
            "%s: rects is a list of 1 to %d [x, y, w, h], w and h 1 to %d" % (what, cslm.MAX_RECTS, cslm.MAX_CELL))
        out["rects"] = [list(r) for r in rs]
    else:
        m = _path(s["mdd"], cslm.PATH_RE, what + " mdd")
        _need(m.lower().endswith(".mdd"), "%s: mdd names a .mdd file (La-Mulana's rect lists)" % what)
        out["mdd"] = m
    o = s.get("origin", cslm.ORIGINS[0])
    _need(o in cslm.ORIGINS or (isinstance(o, list) and len(o) == 2 and _whole(o[0], -side, side) and
                                  _whole(o[1], -side, side)),
          "%s: origin is %s or [x, y] from the frame's top left (-%d to %d)" % (what, " | ".join(cslm.ORIGINS),
                                                                              side, side))
    k = s.get("key")
    _need(k is None or (isinstance(k, list) and len(k) == 3 and all(_whole(v, 0, 255) for v in k)),
          "%s: key is a colour [r, g, b], 0 to 255, also drawn transparent (absent: alpha alone)" % what)
    _need(s.get("palette", "sheet") in ("sheet", "cell"), "%s: palette is sheet (one for every frame) or cell (palette "
          "n from frame n)" % what)
    _need(_whole(s.get("colours", 15), 1, 15), "%s: colours 1 to 15" % what)
    out.update(origin=o if isinstance(o, str) else list(o), key=None if k is None else list(k),
               palette=s.get("palette", "sheet"), colours=s.get("colours", 15))
    return out


def _j2me_source(s, what):
    """A j2me-frames source: a picture of the .jar (file: its resource number), cut into the frames metainfo.bin gives
    it (cells of its frame width, the picture's full height; no width: the whole picture), or into the recipe's own
    rects [[x, y, w, h], ...]."""
    _keys(s, what, ("format", "file"), ("rects", "origin", "palette", "colours"))
    f = s["file"]
    _need(isinstance(f, str) and j2me.MIDI_RE.match(f), "%s: file is a picture's resource number in the .jar (\"35\")"
          % what)
    out = {"format": "j2me-frames", "file": f}
    side = cslm.MAX_CELL
    if "rects" in s:
        rs = s["rects"]
        _need(isinstance(rs, list) and 1 <= len(rs) <= cslm.MAX_RECTS and all(
            isinstance(r, list) and len(r) == 4 and _whole(r[0], 0, j2me.MAX_SIDE - 1) and
            _whole(r[1], 0, j2me.MAX_SIDE - 1) and _whole(r[2], 1, cslm.MAX_CELL) and
            _whole(r[3], 1, cslm.MAX_CELL) for r in rs),
            "%s: rects is a list of 1 to %d [x, y, w, h], w and h 1 to %d" % (what, cslm.MAX_RECTS, cslm.MAX_CELL))
        out["rects"] = [list(r) for r in rs]
    o = s.get("origin", cslm.ORIGINS[0])
    _need(o in cslm.ORIGINS or (isinstance(o, list) and len(o) == 2 and _whole(o[0], -side, side) and
                                  _whole(o[1], -side, side)),
          "%s: origin is %s or [x, y] from the frame's top left (-%d to %d)" % (what, " | ".join(cslm.ORIGINS),
                                                                              side, side))
    _need(s.get("palette", "sheet") in ("sheet", "cell"), "%s: palette is sheet (one for every frame) or cell (palette "
          "n from frame n)" % what)
    _need(_whole(s.get("colours", 15), 1, 15), "%s: colours 1 to 15" % what)
    out.update(origin=o if isinstance(o, str) else list(o), palette=s.get("palette", "sheet"),
               colours=s.get("colours", 15))
    return out


def _pc_source(s, what):
    """A pc-frames source: the frames a path into a GameMaker or Unity game's data gives (hodlib/pcgames.py)."""
    _keys(s, what, ("format", "file"), ("origin", "palette", "colours"))
    f = _path(s["file"], pcgames.PATH_RE, what + " file")
    _need(pcgames.frames_path(f), "%s: file is data.win/sprites/<name>, <file>.assets/sprites/<prefix>[/<set>] or "
          "<file>.assets/textures/<name>" % what)
    o = s.get("origin", pcgames.ORIGINS[0])
    _need(o in pcgames.ORIGINS or (isinstance(o, list) and len(o) == 2 and all(_whole(v, 0, pcgames.MAX_SIDE)
                                                                             for v in o)),
          "%s: origin is %s or [x, y] in the frame" % (what, " | ".join(pcgames.ORIGINS)))
    _need(s.get("palette", "sheet") in ("sheet", "cell"), "%s: palette is sheet (one for every frame) or cell "
          "(palette n from frame n)" % what)
    _need(_whole(s.get("colours", 15), 1, 15), "%s: colours 1 to 15" % what)
    return {"format": "pc-frames", "file": f, "origin": o if isinstance(o, str) else list(o),
            "palette": s.get("palette", "sheet"), "colours": s.get("colours", 15)}


def _source(name, s, code, carried_only):
    what = "source %s" % name
    _need(isinstance(s, dict) and isinstance(s.get("format"), str), "%s: an object with a format" % what)
    fmt = s["format"]
    allowed = CARRIED_FORMATS if carried_only else ROMS[code]["formats"]
    _need(fmt in allowed, "%s: format is %s here" % (what, " | ".join(allowed)))
    limit = 0x7FFFFFFF if ROMS[code]["whole"] is None else ROMS[code]["whole"] - 1
    if fmt == "ooe-sprite":
        _keys(s, what, ("format", "sprite", "texture"), ("palettes",))
        out = {"format": fmt, "sprite": _path(s["sprite"], ROM_PATH_RE, what + " sprite"),
               "texture": _path(s["texture"], ROM_PATH_RE, what + " texture")}
        if "palettes" in s:
            pl = s["palettes"]
            _keys(pl, what + " palettes", ("at", "size"), ("skip",))
            size, skip = pl["size"], pl.get("skip", 0)
            _need(_whole(size, 32, 32 * 256 + 64) and _whole(skip, 0, 64) and skip + 32 <= size,
                  "%s palettes: size 32 to 8256 bytes, skip 0 to 64 (a palette after it)" % what)
            out["palettes"] = {"at": _offset(pl["at"], what + " palettes", limit), "size": size, "skip": skip}
        return out
    if fmt == "ds-sprite":
        return _ds_source(s, what, limit)
    if fmt == "nes-sprite":
        body = {k: v for k, v in s.items() if k != "format"}
        try:
            out = nes_gfx.parse_source(body, what, limit + 1)
        except nes_gfx.NesGfxError as e:
            raise RomArtError(str(e))
        out.update(format=fmt, body=limit + 1)   # (the body size: the one range the ROM is read as)
        return out
    if fmt == "pc98-tbl":
        _keys(s, what, ("format", "tbl", "rgb"), ("dat", "black", "origin", "scale", "exe"))
        tbl = _path(s["tbl"], PC98_PATH_RE, what + " tbl")
        _need(tbl.upper().endswith(".TBL"), "%s: tbl names a .TBL file" % what)
        dat = _path(s.get("dat", tbl[:-4] + ".DAT"), PC98_PATH_RE, what + " dat")
        _need(_whole(s.get("black", 0), 0, 15), "%s: black is the palette slot 1 to 15 for the sheet's opaque colour "
              "0 (0 or absent: the first slot the sheet never draws)" % what)
        origin = s.get("origin", PC98_ORIGINS[0])
        _need(origin in PC98_ORIGINS, "%s: origin is %s" % (what, " | ".join(PC98_ORIGINS)))
        out = {"format": fmt, "tbl": tbl, "dat": dat, "rgb": _path(s["rgb"], PC98_PATH_RE, what + " rgb"),
               "black": s.get("black", 0), "origin": origin,
               "scale": _pc98_scale(s.get("scale", "aspect"), what + " scale")}
        tables = origin == "game" and tbl.upper().rsplit("/", 1)[-1] in PC98_GAME_TABLES
        _need(tables == ("exe" in s), "%s: origin game on PAGE0 or PAGE1 (Rusty, her whip) reads their places from the "
              "game's program: name it in exe (JO.EXE), and only then" % what)
        if tables:
            out["exe"] = _path(s["exe"], PC98_PATH_RE, what + " exe")
            _need(out["exe"].upper().endswith(".EXE"), "%s: exe names the game's program (JO.EXE)" % what)
        return out
    if fmt in ("gba-sprite", "gba-cells"):
        return _gba_source(s, fmt, what, limit)
    if fmt == "dxlib-cells":
        return _dxlib_source(s, what)
    if fmt == "pc-frames":
        return _pc_source(s, what)
    if fmt == "png-sheet":
        return _png_source(s, what)
    if fmt == "j2me-frames":
        return _j2me_source(s, what)
    if fmt == "inti-osb":
        return _inti_source(s, what)
    if fmt == "cotm-enemy":
        _keys(s, what, ("format", "enemy"))
        _need(_whole(s["enemy"], 0, cg.ENEMY_INDEXES - 1), "%s: enemy is 0 to %d" % (what, cg.ENEMY_INDEXES - 1))
        return {"format": fmt, "enemy": s["enemy"]}
    if fmt == "cotm-sheet":
        _keys(s, what, ("format", "parts", "script", "tiles", "tiles_size", "palette"), ("tile_base", "lz77"))
        out = {"format": fmt}
        for k in ("parts", "script", "tiles", "palette"):
            out[k] = _offset(s[k], "%s %s" % (what, k), limit)
        _need(out["parts"] < out["script"] <= out["parts"] + (1 << 16), "%s: parts before script, at most 64 KB of "
              "parts" % what)
        _need(_whole(s["tiles_size"], 32, 1 << 20), "%s: tiles_size 32 to 1 MB" % what)
        _need(_whole(s.get("tile_base", 0), 0, 1023), "%s: tile_base 0 to 1023" % what)
        _need(isinstance(s.get("lz77", False), bool), "%s: lz77 is true or false" % what)
        out.update(tiles_size=s["tiles_size"], tile_base=s.get("tile_base", 0), lz77=s.get("lz77", False))
        return out
    _keys(s, what, ("format", "pages"))   # png-pages
    _need(isinstance(s["pages"], list) and 1 <= len(s["pages"]) <= 16, "%s: pages, 1 to 16 files" % what)
    return {"format": fmt, "pages": [_path(x, CARRIED_RE, what + " page") for x in s["pages"]]}


def _gba_source(s, fmt, what, limit):
    """gba-sprite: {sprite, pages | gfx_list, palettes, anims?}; gba-cells: {pages | gfx_list, palettes, cell [w, h],
    origin [x, y]?, anims?}. Offsets in the ROM (numbers or "0x..."); anims {at, count}: a list of u32 animation
    pointers (a HoD sprite has none of its own; an AoS sprite's own list is read when it is absent)."""
    need = ("format", "palettes") + (("sprite",) if fmt == "gba-sprite" else ("cell",))
    _keys(s, what, need, ("pages", "gfx_list", "anims") + (("origin",) if fmt == "gba-cells" else ()))
    _need(("pages" in s) != ("gfx_list" in s), "%s: pages (a list of graphics page offsets) or gfx_list (a graphics "
          "list's offset), one of them" % what)
    out = {"format": fmt, "palettes": _offset(s["palettes"], what + " palettes", limit)}
    if "pages" in s:
        _need(isinstance(s["pages"], list) and 1 <= len(s["pages"]) <= 64, "%s: pages, 1 to 64 offsets" % what)
        out["pages"] = [_offset(x, what + " page", limit) for x in s["pages"]]
    else:
        out["gfx_list"] = _offset(s["gfx_list"], what + " gfx_list", limit)
    if fmt == "gba-sprite":
        out["sprite"] = _offset(s["sprite"], what + " sprite", limit)
    else:
        c = s["cell"]
        _need(isinstance(c, list) and len(c) == 2 and all(_whole(v, 8, 128) and v % 8 == 0 for v in c) and
              128 % c[0] == 0, "%s: cell [w, h], multiples of 8 up to 128 (w dividing 128)" % what)
        o = s.get("origin", [-(c[0] // 2), -c[1]])
        _need(isinstance(o, list) and len(o) == 2 and all(_whole(v, -256, 256) for v in o), "%s: origin [x, y], where "
              "the cell's top left corner is drawn (-256 to 256; default the bottom centre)" % what)
        out.update(cell=list(c), origin=list(o))
    if "anims" in s:
        a = s["anims"]
        _keys(a, what + " anims", ("at", "count"))
        _need(_whole(a["count"], 1, ga.MAX_ANIMS), "%s anims: count 1 to %d" % (what, ga.MAX_ANIMS))
        out["anims"] = {"at": _offset(a["at"], what + " anims", limit), "count": a["count"]}
    return out


def _ram(v, what):
    """A RAM address in the DS's main RAM: a whole number or a hex string "0x..."."""
    if isinstance(v, str) and re.fullmatch(r"0x[0-9A-Fa-f]{1,8}", v):
        v = int(v, 16)
    _need(_whole(v, *DS_RAM), "%s: a RAM address 0x%08X to 0x%08X (a number or \"0x...\")" % ((what,) + DS_RAM))
    return v


def _ds_source(s, what, limit):
    _keys(s, what, ("format", "sprite", "pages"), ("palettes", "code", "part_palettes"))
    out = {"format": "ds-sprite"}
    if "part_palettes" in s:                   # (each part in its own palette: only for enemies' pictures, ownrom.draw)
        _need(s["part_palettes"] is True, "%s part_palettes: true, or leave it out" % what)
        out["part_palettes"] = True
    code = s.get("code", [])
    _need(isinstance(code, list) and len(code) <= 8 and all(c == "arm9" or _whole(c, 0, 255) for c in code) and
          len(set(map(str, code))) == len(code), "%s: code lists up to 8 of \"arm9\" and overlay numbers, each once" % what)
    sp = s["sprite"]
    if isinstance(sp, dict):
        out["sprite"] = _ram_ref(sp, what + " sprite")
    else:
        out["sprite"] = _path(sp, ROM_PATH_RE, what + " sprite")
    pg = s["pages"]
    _need(isinstance(pg, list) and 1 <= len(pg) <= 64, "%s: pages, 1 to 64 ROM files (sc/...), in the sprite's page "
          "order" % what)
    out["pages"] = [_path(x, ROM_PATH_RE, what + " page") for x in pg]
    _need(len(set(x.lower() for x in out["pages"])) == len(out["pages"]), "%s: a page twice" % what)
    if "palettes" in s:
        pl = s["palettes"]
        _need(isinstance(pl, dict), "%s palettes: {ram}, {ptr} or {at, size, skip}" % what)
        if "ram" in pl or "ptr" in pl:
            out["palettes"] = _ram_ref(pl, what + " palettes")
        else:
            _keys(pl, what + " palettes", ("at", "size"), ("skip",))
            size, skip = pl["size"], pl.get("skip", 0)
            _need(_whole(size, 32, 32 * 256 + 64) and _whole(skip, 0, 64) and skip + 32 <= size,
                  "%s palettes: size 32 to 8256 bytes, skip 0 to 64 (a palette after it)" % what)
            out["palettes"] = {"at": _offset(pl["at"], what + " palettes", limit), "size": size, "skip": skip}
    in_ram = isinstance(out["sprite"], dict) or "at" not in out.get("palettes", {"at": 0})
    _need(in_ram == bool(code), "%s: code (the arm9 and the overlays a RAM address is in) is needed for a sprite or "
          "palettes given by ram or ptr, and only then" % what)
    if code:
        out["code"] = list(code)
    return out


def _ram_ref(v, what):
    """{"ram": address} (the data is there) or {"ptr": address} (a u32 there holds the data's address: a game table's
    field, as DSVEdit's player list)."""
    _need(isinstance(v, dict) and len(v) == 1 and ("ram" in v or "ptr" in v), "%s: {ram} or {ptr}" % what)
    k = "ram" if "ram" in v else "ptr"
    return {k: _ram(v[k], "%s %s" % (what, k))}


def _ds_inputs(s):
    """The ROM files and ranges a parsed ds-sprite source reads."""
    keys = [] if isinstance(s["sprite"], dict) else [s["sprite"]]
    keys += s["pages"]
    pl = s.get("palettes", {})
    if "at" in pl:
        keys.append(range_key(pl["at"], pl["size"]))
    code = s.get("code", [])
    if "arm9" in code:
        keys += [NDS_HEADER, FTC_ARM9]
    ovl = [c for c in code if c != "arm9"]
    if ovl:
        keys.append(FTC_Y9)
        keys += [FTC_OVERLAY % c for c in ovl]
    return keys


def _pal_ref(r, sources, what):
    """{src, index, clear0} a source's palette, or {template: row} the template palette file's row (its transparency
    bytes too); "set" {"1"-"15": "rrggbb"}: single colours changed after."""
    if isinstance(r, dict) and "set" in r:
        st = r["set"]
        _need(isinstance(st, dict) and st and all(isinstance(k, str) and re.fullmatch(r"[1-9]|1[0-5]", k) and
                                                  isinstance(v, str) and re.fullmatch(r"[0-9a-fA-F]{6}", v)
                                                  for k, v in st.items()),
              "%s: set is {colour 1-15: \"rrggbb\"}" % what)
        out = _pal_ref({k: v for k, v in r.items() if k != "set"}, sources, what)
        return dict(out, set={k: st[k].lower() for k in sorted(st, key=int)})
    if isinstance(r, dict) and "template" in r:
        _keys(r, what, ("template",))
        _need(_whole(r["template"], 0, 255), "%s: template is a row of its palette file, 0 to 255" % what)
        return {"template": r["template"]}
    _keys(r, what, ("src",), ("index", "clear0"))
    _need(r["src"] in sources, "%s: src names one of the sources" % what)
    _need(_whole(r.get("index", 0), 0, 255) and isinstance(r.get("clear0", False), bool),
          "%s: index 0 to 255, clear0 true or false" % what)
    return {"src": r["src"], "index": r.get("index", 0), "clear0": r.get("clear0", False)}


def _src_ref(r, what):
    """A picture's palette: a source's only (no sprite template to take rows from)."""
    _need(isinstance(r, dict) and "template" not in r and "set" not in r, "%s palette: {src, index, clear0}" % what)
    return r


def _op(o, what):
    _need(isinstance(o, list) and o and o[0] in OPS and len(o) == 1 + OPS[o[0]],
          "%s: an op is [name, ...] (%s)" % (what, ", ".join("%s/%d" % kv for kv in OPS.items())))
    n, a = o[0], o[1:]
    if n == "move":
        _need(all(_whole(v, -1024, 1024) for v in a), "%s: move dx dy, -1024 to 1024" % what)
    elif n == "flip":
        _need(a[0] in ("x", "y"), "%s: flip x or y" % what)
    elif n == "tilt":
        _need(_num(a[0], -360, 360) and _num(a[1], 0.125, 8), "%s: tilt degrees (-360 to 360) squash (1/8 to 8)" % what)
    elif n == "rotate":
        _need(_num(a[0], -360, 360), "%s: rotate degrees, -360 to 360" % what)
    elif n == "scale":
        _need(_num(a[0], 0.125, 8), "%s: scale 1/8 to 8" % what)
    else:
        _need(_whole(a[0], -1024, 1024) and _whole(a[1], -1024, 1024) and _whole(a[2], 1, 1024) and
              _whole(a[3], 1, 1024), "%s: crop x y w h" % what)
    return [n] + list(a)


def _frame(f, i, sources, mode, what):
    what = "%s frame %d" % (what, i)
    _need(isinstance(f, dict), "%s: an object" % what)
    if f.get("empty") is True:
        _keys(f, what, ("empty",))
        return {"empty": True}
    if "band_of" in f:
        _need(mode == "pages", "%s: band_of needs pack pages" % what)
        _keys(f, what, ("band_of", "band", "bands"))
        _need(_whole(f["band_of"], 0, i - 1) and _whole(f["bands"], 1, 64) and _whole(f["band"], 0, f["bands"] - 1),
              "%s: band_of an earlier frame, band 0 to bands-1, bands 1 to 64" % what)
        return {"band_of": f["band_of"], "band": f["band"], "bands": f["bands"]}
    if "raw" in f:
        _need(mode == "pages", "%s: raw parts need pack pages" % what)
        _keys(f, what, ("raw",))
        _need(isinstance(f["raw"], list) and len(f["raw"]) <= 64, "%s: raw is up to 64 parts" % what)
        for p in f["raw"]:
            _need(isinstance(p, list) and len(p) == 8 and all(_whole(v, -32768, 32767) for v in p[:2]) and
                  all(_whole(v, 0, 65535) for v in p[2:]), "%s: a raw part is [x, y, page, u, v, w, h, flags]" % what)
        return {"raw": [list(p) for p in f["raw"]]}
    _need(f.get("src") in sources, "%s: src names one of the sources (or empty, band_of, raw)" % what)
    src = sources[f["src"]]
    _need(src["format"] not in CARRIED_FORMATS, "%s: a png-pages source has only raw frames" % what)
    common = ("src", "frame", "anim", "step")
    if mode == "pages":
        _need(src["format"] == "ooe-sprite", "%s: pack pages keeps ooe-sprite parts only" % what)
        _keys(f, what, ("src",), common[1:] + ("only", "dx", "dy", "palette"))
        _need(f.get("only", "all") in ("all", "flipped", "unflipped"), "%s: only is flipped or unflipped" % what)
    else:
        _keys(f, what, ("src",), common[1:] + ("flips", "trim", "ops", "palette", "box", "boxes", "part_palettes"))
    out = {"src": f["src"]}
    if "anim" in f or "step" in f:
        _need(src["format"] in ("ooe-sprite", "ds-sprite", "gba-sprite", "gba-cells") and "frame" not in f,
              "%s: anim/step only for ooe-sprite, ds-sprite, gba-sprite and gba-cells, not with frame" % what)
        _need(_whole(f.get("anim"), 0, 1023) and _whole(f.get("step"), 0, 1023), "%s: anim and step 0 to 1023" % what)
        out.update(anim=f["anim"], step=f["step"])
    else:
        _need(_whole(f.get("frame"), 0, 65535), "%s: frame (or anim + step)" % what)
        out["frame"] = f["frame"]
    _need(_whole(f.get("palette", 0), 0, 255), "%s: palette 0 to 255" % what)
    out["palette"] = f.get("palette", 0)
    if mode == "pages":
        _need(_whole(f.get("dx", 0), -1024, 1024) and _whole(f.get("dy", 0), -1024, 1024), "%s: dx, dy" % what)
        out.update(only=f.get("only", "all"), dx=f.get("dx", 0), dy=f.get("dy", 0))
        return out
    _need(isinstance(f.get("flips", True), bool) and isinstance(f.get("trim", False), bool),
          "%s: flips and trim are true or false" % what)
    ops = f.get("ops", [])
    _need(isinstance(ops, list) and len(ops) <= 16, "%s: ops, up to 16" % what)
    out.update(flips=f.get("flips", True), trim=f.get("trim", False), ops=[_op(o, what) for o in ops])
    if "box" in f:
        b = f["box"]
        _need(b is False or (isinstance(b, list) and len(b) == 4 and all(_whole(v, -32768, 32767) for v in b)),
              "%s: box is false or [x, y, w, h]" % what)
        out["box"] = b if b is False else list(b)
    if "boxes" in f:   # (several boxes, in order: the game reads box 0 as the hurt box, 1 as the attack box)
        b = f["boxes"]
        _need("box" not in f and isinstance(b, list) and len(b) <= MAX_BOXES and
              all(isinstance(x, list) and len(x) == 4 and all(_whole(v, -32768, 32767) for v in x) for x in b),
              "%s: boxes is a list of up to %d [x, y, w, h] (not with box)" % (what, MAX_BOXES))
        out["boxes"] = [list(x) for x in b]
    if "part_palettes" in f:   # (the sprite's own palette number of a part -> the palette written for it)
        pp = f["part_palettes"]
        _need(src["format"] == "ds-sprite" and not out["trim"] and not out["ops"],
              "%s: part_palettes only for ds-sprite, without trim or ops" % what)
        _need(isinstance(pp, dict) and 1 <= len(pp) <= 16 and all(
            isinstance(k, str) and re.fullmatch(r"\d{1,3}", k) and int(k) < 256 and _whole(v, 0, 255)
            for k, v in pp.items()), "%s: part_palettes is {a part's palette: palette 0 to 255}" % what)
        out["part_palettes"] = {str(int(k)): pp[k] for k in sorted(pp, key=int)}
    return out


def _steps(s, what, nframes):
    _need(isinstance(s, list) and 1 <= len(s) <= MAX_STEPS, "%s: 1 to %d steps" % (what, MAX_STEPS))
    for st in s:
        _need(isinstance(st, list) and len(st) == 2 and _whole(st[0], 0, nframes - 1) and _whole(st[1], 0, 65535),
              "%s: a step is [frame of this sprite, ticks]" % what)
    return [list(st) for st in s]


def _sprite(s, i, sources, base_template):
    what = "sprite %d" % i
    _keys(s, what, ("opd", "pages", "col", "to", "frames"),
          ("pack", "palettes", "rest", "boxes", "anims", "frame_count", "template", "share", "pages_max", "origin", "up", "own"))
    opd, col = s["opd"], s["col"]
    _need(isinstance(opd, str) and NAME_RE.match(opd) and opd.lower().endswith(".opd"), "%s: opd, a .opd name" % what)
    _need(isinstance(col, str) and NAME_RE.match(col) and col.lower().endswith(".col"), "%s: col, a .col name" % what)
    _need(len(col) <= ss.PALETTE_NAME_MAX, "%s: col %s is %d characters; the sprite keeps its .col name in an "
          "%d-character slot (c_<5 characters>.col)" % (what, col, len(col), ss.PALETTE_NAME_MAX))
    pages = s["pages"]
    if isinstance(pages, str):
        _need(re.fullmatch(r"[A-Za-z0-9_\-]{1,26}", pages), "%s: pages, a stem (f_x) or a list of .csr names" % what)
    else:
        _need(isinstance(pages, list) and 1 <= len(pages) <= 16 and
              all(isinstance(n, str) and NAME_RE.match(n) and n.lower().endswith(".csr") and len(n) <= 32
                  for n in pages) and len(set(pages)) == len(pages), "%s: pages, 1 to 16 .csr names" % what)
    _need(isinstance(s["to"], str) and FOLDER_RE.match(s["to"]), "%s: to is file:data/<folder>/ or "
                                                                  "package:data/<folder>/" % what)
    tpl = _template(s.get("template", base_template), what)
    pack = s.get("pack", "rows")
    if pack == "rows":
        mode, keep = "rows", None
    else:
        _keys(pack, what + " pack", ("pages",))
        _need(isinstance(pack["pages"], list) and 1 <= len(pack["pages"]) <= 16, "%s: pack pages, 1 to 16" % what)
        keep = []
        for k, pg in enumerate(pack["pages"]):
            _keys(pg, "%s pack page %d" % (what, k), ("src",), ("mirror", "page"))
            _need(pg["src"] in sources and sources[pg["src"]]["format"] in ("ooe-sprite", "png-pages"),
                  "%s pack page %d: src names an ooe-sprite or png-pages source" % (what, k))
            _need(isinstance(pg.get("mirror", False), bool) and _whole(pg.get("page", 0), 0, 15),
                  "%s pack page %d: mirror true or false, page 0 to 15" % (what, k))
            keep.append({"src": pg["src"], "mirror": pg.get("mirror", False), "page": pg.get("page", 0)})
        _need(len({(p["src"], p["mirror"], p["page"]) for p in keep}) == len(keep), "%s: a pack page twice" % what)
        mode = "pages"
    fr = s["frames"]
    _need(isinstance(fr, list) and 1 <= len(fr) <= MAX_FRAMES, "%s: frames, 1 to %d" % (what, MAX_FRAMES))
    frames = [_frame(f, k, sources, mode, what) for k, f in enumerate(fr)]
    pals = s.get("palettes", [])
    _need(isinstance(pals, list) and 1 <= len(pals) <= 256, "%s: palettes, 1 to 256" % what)
    palettes = [_pal_ref(r, sources, "%s palette %d" % (what, k)) for k, r in enumerate(pals)]
    rest = s.get("rest")
    _need(rest is None or rest == "template" or _whole(rest, 0, len(palettes) - 1),
          "%s: rest is a palette number, \"template\" (the template file's own rows) or absent" % what)
    out = {"opd": opd, "col": col, "pages": pages if isinstance(pages, str) else list(pages), "to": s["to"],
           "template": tpl, "pack": "rows" if keep is None else {"pages": keep}, "frames": frames,
           "palettes": palettes, "rest": rest}
    if "share" in s or "pages_max" in s:
        _need(mode == "rows" and isinstance(s.get("share", False), bool) and _whole(s.get("pages_max", 16), 1, MAX_PAGES),
              "%s: share (true or false) and pages_max (1 to %d) need pack rows" % (what, MAX_PAGES))
        _need(isinstance(pages, str) or len(pages) >= s.get("pages_max", 16) or "pages_max" not in s,
              "%s: pages_max is more than its pages list names" % what)
        out["share"], out["pages_max"] = s.get("share", False), s.get("pages_max", 16)
    if "origin" in s:   # (a template whose frames have an origin of their own: the parts are placed from it)
        _need(s["origin"] == "template", "%s: origin is \"template\" or absent" % what)
        out["origin"] = "template"
    if "up" in s:   # (a player's body on a frame whose module has its position elsewhere: hostparts.rise)
        _need(_whole(s["up"], -128, 128) and s["up"], "%s: up is -128 to 128 pixels, not 0" % what)
        out["up"] = s["up"]
    if "boxes" in s and s["boxes"] is not None:
        b = s["boxes"]
        _keys(b, what + " boxes", ("inset",), ("min",))
        _need(isinstance(b["inset"], list) and len(b["inset"]) == 2 and all(_whole(v, -64, 64) for v in b["inset"]) and
              _whole(b.get("min", 1), 0, 64), "%s boxes: inset [ix, iy] (-64 to 64), min 0 to 64" % what)
        _need(mode == "rows", "%s: boxes need pack rows" % what)
        out["boxes"] = {"inset": list(b["inset"]), "min": b.get("min", 1)}
    if "anims" in s:
        a = s["anims"]
        _keys(a, what + " anims", ("count", "tail"), ("default", "set", "head"))
        n = len(frames)
        _need(_whole(a["count"], 1, MAX_ANIMS) and _whole(a["tail"], 0, 255) and
              (a.get("head", "own") == "own" or _whole(a.get("head"), 0, 255)),
              "%s anims: count 1 to %d, tail and head template animation numbers (head may be own)" % (what, MAX_ANIMS))
        st = a.get("set", {})
        _need(isinstance(st, dict) and all(isinstance(k, str) and re.fullmatch(r"\d{1,3}", k) and int(k) < a["count"]
                                           for k in st), "%s anims: set keys are animation numbers below count" % what)
        _need("default" in a or len(st) == a["count"], "%s anims: a default for the animations set leaves out" % what)
        out["anims"] = {"count": a["count"], "tail": a["tail"], "head": a.get("head", "own"),
                        "set": {str(int(k)): _steps(v, "%s anims %s" % (what, k), n) for k, v in st.items()}}
        if "default" in a:   # (absent when set names every animation: the normalised params parse again)
            out["anims"]["default"] = _steps(a["default"], what + " anims default", n)
    if "own" in s:   # (a character's own animations, merged in after the ROM's: hodlib/moveart.py)
        _need(isinstance(pages, str) and "anims" in out, "%s: own needs a pages stem and anims" % what)
        out["own"] = _own(s["own"], what)
    if "frame_count" in s:
        _need(s["frame_count"] == len(frames), "%s: frame_count %r, frames lists %d" % (what, s["frame_count"],
                                                                                         len(frames)))
    return out


def _own(v, what):
    """A sprite's "own": {move_art.json: files/..., <animation name>.png: files/..., ...}, the mod's carried files."""
    from . import moveart
    _need(isinstance(v, dict) and moveart.SPEC in v and 2 <= len(v) <= moveart.MAX_ANIMS + 1 and all(
        isinstance(n, str) and (n == moveart.SPEC or n.endswith(".png") and moveart.NAME_RE.match(n[:-4])) and
        isinstance(f, str) and CARRIED_RE.match(f) and not any(x in ("", ".", "..") for x in f.split("/"))
        for n, f in v.items()), "%s: own is {%s: files/..., <animation name>.png: files/..., ...}" % (what, moveart.SPEC))
    return dict(v)


def _template(t, what):
    _need(t is not None, "%s: a template (opd, csr, col) is needed" % what)
    _keys(t, what + " template", ("opd", "csr", "col"))
    return {k: _path(t[k], GAME_RE, "%s template %s" % (what, k)) for k in ("opd", "csr", "col")}


def _picture(pc, i, sources):
    what = "picture %d" % i
    _keys(pc, what, ("name", "to", "w", "h", "palette", "poses"), ("scale",))
    name = pc["name"]
    _need(isinstance(name, str) and NAME_RE.match(name) and name.lower().endswith((".png", ".dds")),
          "%s: name, a .png or .dds name" % what)
    _need(isinstance(pc["to"], str) and FOLDER_RE.match(pc["to"]), "%s: to is file:data/<folder>/ or "
                                                                    "package:data/<folder>/" % what)
    _need(_whole(pc["w"], 1, 1024) and _whole(pc["h"], 1, 1024) and _whole(pc.get("scale", 1), 1, 8),
          "%s: w, h 1 to 1024, scale 1 to 8" % what)
    poses = pc["poses"]
    _need(isinstance(poses, list) and 1 <= len(poses) <= 64, "%s: poses, 1 to 64" % what)
    out = []
    for k, ps in enumerate(poses):
        _keys(ps, "%s pose %d" % (what, k), ("src", "frame", "x", "y"))
        _need(ps["src"] in sources and sources[ps["src"]]["format"] not in CARRIED_FORMATS and
              _whole(ps["frame"], 0, 65535) and _whole(ps["x"], -1024, 1024) and _whole(ps["y"], -1024, 1024),
              "%s pose %d: src (a ROM source), frame, x, y" % (what, k))
        out.append({"src": ps["src"], "frame": ps["frame"], "x": ps["x"], "y": ps["y"]})
    return {"name": name, "to": pc["to"], "w": pc["w"], "h": pc["h"], "scale": pc.get("scale", 1),
            "palette": _pal_ref(_src_ref(pc["palette"], what), sources, what + " palette"), "poses": out}


def _body(b, code, carried_only, base_template):
    """sources, sprites, pictures of the ROM run or of the fallback."""
    srcs = b.get("sources", {})
    _need(isinstance(srcs, dict) and len(srcs) <= 16, "sources: up to 16, by name")
    sources = {}
    for name, s in srcs.items():
        _need(isinstance(name, str) and SRC_RE.match(name), "source name %r: a-z, 0-9, _ or -" % (name,))
        sources[name] = _source(name, s, code, carried_only)
    sp = b.get("sprites", [])
    _need(isinstance(sp, list) and len(sp) <= 16, "sprites: up to 16")
    pc = b.get("pictures", [])
    _need(isinstance(pc, list) and len(pc) <= 8, "pictures: up to 8")
    out = {"sources": sources, "sprites": [_sprite(s, i, sources, base_template) for i, s in enumerate(sp)],
           "pictures": [_picture(p, i, sources) for i, p in enumerate(pc)]}
    names = _names(out)
    _need(len(names) == len(set(n.lower() for n in names)), "an output file name is made twice")
    return out


def _page_names(s):
    """The .csr names of a parsed sprite with n pages (its stem's, or its list)."""
    if isinstance(s["pages"], list):
        return s["pages"]
    return ["%s%s.csr" % (s["pages"], "_%d" % k if k else "") for k in range(s.get("pages_max", 16))]


def _own_pages(s):
    """The .csr names a parsed sprite's own animations may take."""
    if "own" not in s:
        return []
    from . import moveart
    return moveart.page_names(s["pages"])


def _names(body):
    out = []
    for s in body["sprites"]:
        out += [s["opd"], s["col"]] + _page_names(s) + _own_pages(s)
    return out + [p["name"] for p in body["pictures"]]


def parse(p):
    """The params checked and normalised (RomArtError)."""
    _keys(p, "rom-sprite params", ("rom", "sources", "sprites"), ("template", "pictures", "settings", "fallback"))
    code = p["rom"]
    _need(code in ROMS, "rom is a game code the loader reads: %s" % ", ".join(
        "%s (%s)" % (k, v["name"]) for k, v in ROMS.items()))
    tpl = p.get("template")
    if tpl is not None:
        tpl = _template(tpl, "params")
    main = _body(p, code, False, tpl)
    _need(main["sprites"] or main["pictures"], "rom-sprite params: at least one sprite or picture")
    _need(main["sources"], "rom-sprite params: at least one source")
    out = {"rom": code, "sources": main["sources"], "sprites": main["sprites"], "pictures": main["pictures"]}
    if tpl is not None:
        out["template"] = tpl
    if "settings" in p:
        st = p["settings"]
        _keys(st, "settings", ("feature", "values"))
        _need(isinstance(st["feature"], str) and re.fullmatch(r"[a-z0-9][a-z0-9-]{0,40}", st["feature"]) and
              isinstance(st["values"], dict) and 1 <= len(st["values"]) <= 64 and
              all(isinstance(k, str) and re.fullmatch(r"[a-z][a-z0-9_]{0,40}", k) and _whole(v, 0, 65535)
                  for k, v in st["values"].items()), "settings: {feature: id, values: {name: 0 to 65535}}")
        out["settings"] = {"feature": st["feature"], "values": dict(st["values"])}
    if "fallback" in p:
        fb = p["fallback"]
        _keys(fb, "fallback", (), ("sources", "sprites", "pictures", "note"))
        fbb = _body(fb, code, True, tpl)
        if "note" in fb:   # (what the Mod Loader tells the player the no-ROM art is: the mod's words, plain text)
            _need(isinstance(fb["note"], str) and NOTE_RE.match(fb["note"]),
                  "fallback note: 1 to 120 characters of plain text (letters, digits, spaces, .,;:'()-)")
            fbb["note"] = fb["note"]
        mine = set(n.lower() for n in _names(main))
        _need(all(n.lower() in mine for n in _names(fbb)), "fallback: its files are some of the ROM run's")
        _need(not any("own" in s for s in main["sprites"] + fbb["sprites"]), "fallback: not with a sprite's own animations")
        _need(not any(s["to"].startswith("package:") for s in main["sprites"] + main["pictures"]),
              "fallback: a package's files come from a required source (a recipe with a fallback makes file: outputs)")
        for s in fbb["sprites"]:
            m = next(x for x in main["sprites"] if x["opd"].lower() == s["opd"].lower())
            _need(m["to"] == s["to"], "fallback sprite %s: the same to as the ROM run's" % s["opd"])
        out["fallback"] = fbb
    return out


def rom_spec(p):
    """{kind, game_code, inputs, fallback, capability} of parsed params: the ROM files and ranges the run reads."""
    r = ROMS[p["rom"]]
    if r["whole"] is not None:
        inputs = (range_key(0, r["whole"]),)
    else:
        seen = []
        for s in p["sources"].values():
            if s["format"] == "pc98-tbl":
                seen += [k for k in (s["tbl"], s["dat"], s["rgb"]) + ((s["exe"],) if "exe" in s else ())
                         if k not in seen]
                continue
            if s["format"] == "ds-sprite":
                seen += [k for k in _ds_inputs(s) if k not in seen]
                continue
            if s["format"] in ("dxlib-cells", "inti-osb", "pc-frames"):
                seen += [s["file"]] if s["file"] not in seen else []
                continue
            if s["format"] == "png-sheet":
                seen += [k for k in (s["file"], s.get("mdd")) if k and k not in seen]
                continue
            if s["format"] == "j2me-frames":   # (metainfo.bin gives the frames, unless the recipe gives rects)
                seen += [k for k in (s["file"], None if "rects" in s else j2me.META) if k and k not in seen]
                continue
            keys = [s["sprite"], s["texture"]]
            if "palettes" in s:
                keys.append(range_key(s["palettes"]["at"], s["palettes"]["size"]))
            seen += [k for k in keys if k not in seen]
        inputs = tuple(seen)
    return dict({"kind": r["source"], "game_code": p["rom"], "inputs": inputs, "fallback": "fallback" in p,
                 "capability": r["capability"]}, **ga.spec_codes(p["rom"]))


def outputs(p):
    """{name: ("file", game path, True) | ("package", path in the mod's package)} of every file the params make."""
    out = {}
    for body in [p] + ([p["fallback"]] if "fallback" in p else []):
        for s in body["sprites"]:
            pages = s["pages"] if isinstance(s["pages"], list) else _page_names(s)
            for n in [s["opd"], s["col"]] + pages + _own_pages(s):
                out[n] = _dest(s["to"], n)
        for pc in body["pictures"]:
            out[pc["name"]] = _dest(pc["to"], pc["name"])
    return out


def _dest(to, name):
    kind, _, folder = to.partition(":")
    return ("file", folder + name, True) if kind == "file" else ("package", folder + name)


def package_folders(p):
    return tuple(sorted({s["to"][8:] for b in [p] + ([p["fallback"]] if "fallback" in p else [])
                         for s in b["sprites"] + b["pictures"] if s["to"].startswith("package:")}))


def fallback_note(p):
    """The fallback's note (what its art is, in the mod's words), None without one."""
    return p.get("fallback", {}).get("note")


def carried(p):
    """{files/...: files/...}: the mod's own files the fallback and the sprites' own animations read."""
    out = {f: f for s in p.get("sprites", []) for f in s.get("own", {}).values()}
    for s in p.get("fallback", {}).get("sources", {}).values():
        for f in s.get("pages", []):
            out[f] = f
    return out


# ------------------------------------------------------------------------------------------------ images
# An image is (x, y, w, h, pixels): pixels a list of palette indices row by row (0 transparent), (x, y) its top-left
# corner relative to the frame's origin.

def trim(im):
    """Cropped to its drawn pixels ((0, 0, 0, 0, []) when it has none)."""
    x, y, w, h, px = im
    xs = [i % w for i, v in enumerate(px) if v] if w else []
    if not xs:
        return (0, 0, 0, 0, [])
    ys = [i // w for i, v in enumerate(px) if v]
    x0, x1, y0, y1 = min(xs), max(xs) + 1, min(ys), max(ys) + 1
    return (x + x0, y + y0, x1 - x0, y1 - y0, [px[r * w + c] for r in range(y0, y1) for c in range(x0, x1)])


def tilt(im, degrees, squash):
    """Squash vertically, then rotate (nearest pixel) around the origin, then crop (the DS's affine draw, as Dana's
    arma_custos.py writes it)."""
    ox, oy, w, h, px = im
    if not w:
        return im
    r = int(math.ceil(max(math.hypot(x, y) for x in (ox, ox + w) for y in (oy, oy + h)))) + 2
    size = 2 * r
    out = [0] * (size * size)
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    for v in range(size):
        for u in range(size):
            x, y = u - r + 0.5, v - r + 0.5
            sx, sy = c * x + s * y, (-s * x + c * y) / squash
            ix, iy = math.floor(sx) - ox, math.floor(sy) - oy
            if 0 <= ix < w and 0 <= iy < h:
                out[v * size + u] = px[iy * w + ix]
    return trim((-r, -r, size, size, out))


def scale(im, f):
    x, y, w, h, px = im
    if not w:
        return im
    nw, nh = max(1, int(round(w * f))), max(1, int(round(h * f)))
    out = [px[min(h - 1, int(r / f)) * w + min(w - 1, int(c / f))] for r in range(nh) for c in range(nw)]
    return (int(math.floor(x * f)), int(math.floor(y * f)), nw, nh, out)


def flip(im, axis):
    x, y, w, h, px = im
    if axis == "x":
        return (-(x + w), y, w, h, [px[r * w + (w - 1 - c)] for r in range(h) for c in range(w)])
    return (x, -(y + h), w, h, [px[(h - 1 - r) * w + c] for r in range(h) for c in range(w)])


def crop(im, cx, cy, cw, ch):
    x, y, w, h, px = im
    out = [px[(r - y) * w + (c - x)] if 0 <= r - y < h and 0 <= c - x < w else 0
           for r in range(cy, cy + ch) for c in range(cx, cx + cw)]
    return (cx, cy, cw, ch, out)


def _spend(budget, n, what):
    budget[0] -= n
    _need(budget[0] >= 0, "the recipe's ops touch more than %d pixels in one run (%s)" % (MAX_WORK, what))


def apply_ops(im, ops, budget=None):
    """The ops in order; budget [pixels left] is spent by each op's work (an image past MAX_SIDE is refused)."""
    budget = [MAX_WORK] if budget is None else budget
    for o in ops:
        n, a = o[0], o[1:]
        x, y, w, h = im[:4]
        if n in ("tilt", "rotate") and w:
            r = max(math.hypot(px, py) for px in (x, x + w) for py in (y, y + h)) + 3
            _need(2 * r <= 2 * MAX_SIDE, "%s: the image is too large to turn" % n)
            _spend(budget, int(4 * r * r), n)
        elif n == "scale":
            _spend(budget, int(w * h * a[0] * a[0]) + 1, n)
        else:
            _spend(budget, w * h + (a[2] * a[3] if n == "crop" else 0), n)
        if n == "move":
            im = (im[0] + a[0], im[1] + a[1]) + tuple(im[2:])
        elif n == "flip":
            im = flip(im, a[0])
        elif n == "tilt":
            im = tilt(im, a[0], a[1])
        elif n == "rotate":
            im = tilt(im, a[0], 1.0)
        elif n == "scale":
            im = scale(im, a[0])
        else:
            im = crop(im, *a)
        _need(im[2] <= MAX_SIDE and im[3] <= MAX_SIDE, "%s: an image over %d pixels a side" % (n, MAX_SIDE))
    return im


def compose(pieces):
    """One image of placed pieces [(x, y, w, h, pixels)], earlier pieces on top (the bounds of the pieces). Refused
    before anything is drawn when the bounds are over MAX_SIDE a side (a damaged or misread frame)."""
    if not pieces:
        return (0, 0, 0, 0, [])
    _need(len(pieces) <= MAX_PARTS, "a frame of %d parts (at most %d)" % (len(pieces), MAX_PARTS))
    w = max(p[0] + p[2] for p in pieces) - min(p[0] for p in pieces)
    h = max(p[1] + p[3] for p in pieces) - min(p[1] for p in pieces)
    _need(w <= MAX_SIDE and h <= MAX_SIDE, "a frame %dx%d, over %d pixels a side (not the frame data it names?)" % (
        w, h, MAX_SIDE))
    x, y, w, h, px = cg.compose([(a, b, c, d, bytes(e)) for a, b, c, d, e in pieces])
    return (x, y, w, h, list(px))


# ------------------------------------------------------------------------------------------------ sources

class _OoeSprite:
    """An Order of Ecclesia so/*.dat sprite with its sc2/*.dat page: header u32 parts, ?, frames, steps, anims at 4;
    a frame is 12 bytes (part count at +3, u32 part offset at +8); a part 16 bytes (s16 x, y, u16 u, v, w, h, u8 page,
    u8 flip: bit 1 x, bit 0 y); an animation 8 bytes (u16 steps, ?, u32 first step offset), a step 8 (u16 frame,
    u16 ticks)."""

    def __init__(self, spec, rom):
        self.so = rom.read_file(spec["sprite"])
        tex = rom.read_file(spec["texture"])
        self.page = [v for b in tex for v in (b & 15, b >> 4)]
        _need(len(self.page) % PAGE == 0 and self.page, "%s: not a 128-wide 4-bit page" % spec["texture"])
        self.name = spec["sprite"]
        try:
            self.parts_at, _, self.frames_at, self.steps_at, self.anims_at = struct.unpack_from("<5I", self.so, 4)
        except struct.error:
            raise RomArtError("%s: not a sprite file" % self.name) from None
        self.nframes = ((self.steps_at - self.frames_at) // 12 if self.steps_at > self.frames_at else
                        (len(self.so) - self.frames_at) // 12)
        self.block = None
        if "palettes" in spec:
            pl = spec["palettes"]
            self.block = rom.read_file(range_key(pl["at"], pl["size"]))
            _need(len(self.block) == pl["size"], "palette range: short")
            self.skip = pl["skip"]

    def parts(self, n):
        _need(0 <= n < self.nframes, "%s has no frame %d (%d)" % (self.name, n, self.nframes))
        try:
            at = self.frames_at + 12 * n
            count, off = self.so[at + 3], struct.unpack_from("<I", self.so, at + 8)[0]
            _need(count <= MAX_PARTS, "%s frame %d: %d parts" % (self.name, n, count))
            out = []
            for i in range(count):
                x, y, u, v, w, h, page, fl = struct.unpack_from("<hhHHHHBB", self.so, self.parts_at + off + 16 * i)
                out.append((x, y, u, v, w, h, page, bool(fl & 2), bool(fl & 1)))
            return out
        except (struct.error, IndexError):
            raise RomArtError("%s: frame %d is damaged" % (self.name, n)) from None

    def anim_frame(self, a, k):
        try:
            count, _, start = struct.unpack_from("<HHI", self.so, self.anims_at + 8 * a)
            _need(k < count, "%s: animation %d has %d steps, no step %d" % (self.name, a, count, k))
            return struct.unpack_from("<H", self.so, self.steps_at + start + 8 * k)[0]
        except (struct.error, IndexError):
            raise RomArtError("%s: no animation %d step %d" % (self.name, a, k)) from None

    def image(self, n, flips=True):
        pieces = []
        rows = len(self.page) // PAGE
        for x, y, u, v, w, h, page, fx, fy in self.parts(n):
            _need(page == 0, "%s frame %d: a part on page %d (one page is read)" % (self.name, n, page))
            _need(u + w <= PAGE and v + h <= rows, "%s frame %d: a part outside its page" % (self.name, n))
            fx, fy = fx and flips, fy and flips
            px = [self.page[(v + (h - 1 - r if fy else r)) * PAGE + u + (w - 1 - c if fx else c)]
                  for r in range(h) for c in range(w)]
            pieces.append((x, y, w, h, px))
        return compose(pieces)

    def palette(self, i):
        _need(self.block is not None, "%s: the source names no palettes" % self.name)
        at = self.skip + 32 * i
        _need(at + 32 <= len(self.block), "%s: no palette %d in its range" % (self.name, i))
        return [(c & 31, (c >> 5) & 31, (c >> 10) & 31) for c in struct.unpack_from("<16H", self.block, at)]

    def pages(self, page, mirror):
        _need(page == 0, "%s: one page" % self.name)
        _need(len(self.page) == PAGE * PAGE, "%s: the page is not 128x128" % self.name)
        if not mirror:
            return list(self.page)
        return [self.page[r + x] for r in range(0, len(self.page), PAGE) for x in range(PAGE - 1, -1, -1)]


class _DsMemory:
    """The arm9 and overlays a ds-sprite source lists, placed at their RAM addresses (the ROM's header and overlay
    table), read by RAM address. Overlays are not compressed in the three DS games (checked on Order of Ecclesia:
    no overlay table entry has the compressed flag); a compressed one is refused."""

    def __init__(self, code, rom):
        self.blocks = []
        for c in code:
            if c == "arm9":
                h = rom.read_file(NDS_HEADER)
                _need(len(h) >= 0x30, "the ROM's header is short")
                at, data, what = struct.unpack_from("<I", h, 0x28)[0], rom.read_file(FTC_ARM9), "the arm9"
            else:
                y9 = rom.read_file(FTC_Y9)
                ent = [struct.unpack_from("<8I", y9, i) for i in range(0, len(y9) - 31, 32)]
                ent = [e for e in ent if e[0] == c]
                _need(ent, "the ROM has no overlay %d" % c)
                _need(not (ent[0][7] >> 24) & 1, "overlay %d is compressed (not read)" % c)
                at, data, what = ent[0][1], rom.read_file(FTC_OVERLAY % c), "overlay %d" % c
            for b, d, w in self.blocks:
                _need(at + len(data) <= b or b + len(d) <= at, "%s and %s share RAM: list one of them" % (what, w))
            self.blocks.append((at, data, what))

    def read(self, addr, n):
        for b, d, _ in self.blocks:
            if b <= addr and addr + n <= b + len(d):
                return d[addr - b:addr - b + n]
        raise RomArtError("RAM 0x%08X (%d bytes) is in none of the code the source lists" % (addr, n))

    def unpack(self, fmt, addr):
        return struct.unpack(fmt, self.read(addr, struct.calcsize(fmt)))


class _DsFile:
    """A so/ sprite file read like _DsMemory, its offsets as addresses."""

    def __init__(self, data):
        self.data = data

    def read(self, addr, n):
        _need(0 <= addr and addr + n <= len(self.data), "an offset past the sprite file's end")
        return self.data[addr:addr + n]

    def unpack(self, fmt, addr):
        return struct.unpack(fmt, self.read(addr, struct.calcsize(fmt)))


class _DsSprite:
    """A sprite of Dawn of Sorrow, Portrait of Ruin or Order of Ecclesia (the DS engine DSVEdit reads; checked on
    Order of Ecclesia's ROM, docs/research/ROM_ART_RECIPES.md section 12).

    The sprite is a so/ file (u32 0xBEEFF00D; u32 offsets at 4: parts, hitboxes, frames, frame delays, animations,
    two unused, the footer; u32 frames, u32 animations at 0x24) or kept in the game's code at a RAM address (u16
    frames, u16 animations, u32 frame list, u32 animation list: pointers are RAM addresses). A frame is 12 bytes
    (u16 ?, u8 hitboxes, u8 parts, u32 first hitbox, u32 first part: in a file the part offset counts from the parts
    list); a part 16 (s16 x, y, u16 u, v, w, h, u8 page, u8 flip: bit 1 x, bit 0 y, u8 palette, u8 ?); an animation
    8 (u32 steps, u32 first step: in a file from the frame delays list), a step 8 (u16 frame, u16 ticks, u32 ?).
    Pages are the sc/ files in the sprite's page order, 4-bit, 128x128 (0x2000 bytes) or 256x256 (0x8000: it takes
    four page numbers, as the game counts them). Palettes: a ROM range (as ooe-sprite) or a palette list at a RAM
    address (u8 0, u8 ?, u8 rows, u8 0, then rows of 16 colours BGR555)."""

    def __init__(self, spec, rom):
        sp = spec["sprite"]
        self.mem = _DsMemory(spec["code"], rom) if spec.get("code") else None
        if isinstance(sp, dict):
            at = self._follow(sp, "sprite")
            self.name = "the sprite at RAM 0x%08X" % at
            m = self.src = self.mem
            try:
                self.nframes, self.nanims, self.frames_at, self.anims_at = m.unpack("<HHII", at)
            except RomArtError:
                raise RomArtError("%s: not in the code the source lists" % self.name) from None
            self.parts_at = self.steps_at = 0
        else:
            self.name = sp
            m = self.src = _DsFile(rom.read_file(sp))
            try:
                hd = m.unpack("<11I", 0)
            except RomArtError:
                raise RomArtError("%s: not a sprite file" % sp) from None
            _need(hd[0] == DS_MAGIC, "%s: not a sprite file (no 0xBEEFF00D)" % sp)
            self.parts_at, self.frames_at, self.steps_at, self.anims_at = hd[1], hd[3], hd[4], hd[5]
            self.nframes, self.nanims = hd[9], hd[10]
        self.page_of = {}
        self.page = []
        n = 0
        for k, path in enumerate(spec["pages"]):
            tex = rom.read_file(path)
            _need(len(tex) not in DS_PAGE_8BIT, "%s: an 8-bit (256-colour) page, not read" % path)
            _need(len(tex) in DS_PAGES, "%s: not a page (0x2000 or 0x8000 bytes, 4-bit)" % path)
            w = DS_PAGES[len(tex)]
            self.page.append((w, [v for b in tex for v in (b & 15, b >> 4)]))
            self.page_of[n] = k
            n += 1 if w == 128 else 4
        self.pals, self.by_part = spec.get("palettes"), spec.get("part_palettes", False)
        if self.pals and "at" in self.pals:
            self.block = rom.read_file(range_key(self.pals["at"], self.pals["size"]))
            _need(len(self.block) == self.pals["size"], "palette range: short")

    def _follow(self, ref, what):
        """The RAM address of {ram} or {ptr}."""
        if "ram" in ref:
            return ref["ram"]
        at = self.mem.unpack("<I", ref["ptr"])[0]
        _need(DS_RAM[0] <= at <= DS_RAM[1], "the %s pointer at RAM 0x%08X holds 0x%08X, not a RAM address" % (
            what, ref["ptr"], at))
        _need(any(b <= at < b + len(d) for b, d, _ in self.mem.blocks), "the %s pointer at RAM 0x%08X points to "
              "0x%08X, in none of the code the source lists (an asset? name its so/ file as the sprite)" % (
                  what, ref["ptr"], at))
        return at

    def parts(self, n):
        _need(0 <= n < self.nframes, "%s has no frame %d (%d)" % (self.name, n, self.nframes))
        def damaged():
            return RomArtError("%s: frame %d is damaged" % (self.name, n))
        try:
            _, _, count, _, off = self.src.unpack("<HBBII", self.frames_at + 12 * n)
        except RomArtError:
            raise damaged() from None
        _need(count <= MAX_PARTS, "%s frame %d: %d parts" % (self.name, n, count))
        out = []
        for i in range(count):
            try:
                x, y, u, v, w, h, page, fl, _, _ = self.src.unpack("<hhHHHHBBBB", self.parts_at + off + 16 * i)
            except RomArtError:
                raise damaged() from None
            out.append((x, y, u, v, w, h, page, bool(fl & 2), bool(fl & 1)))
        return out

    def anim_frame(self, a, k):
        _need(0 <= a < self.nanims, "%s has no animation %d (%d)" % (self.name, a, self.nanims))
        try:
            count, start = self.src.unpack("<II", self.anims_at + 8 * a)
        except RomArtError:
            raise RomArtError("%s: animation %d is damaged" % (self.name, a)) from None
        _need(k < count, "%s: animation %d has %d steps, no step %d" % (self.name, a, count, k))
        try:
            return self.src.unpack("<H", self.steps_at + start + 8 * k)[0]
        except RomArtError:
            raise RomArtError("%s: animation %d step %d is damaged" % (self.name, a, k)) from None

    def part_palettes(self, n):
        """The palette number each part of frame n names."""
        _, _, count, _, off = self.src.unpack("<HBBII", self.frames_at + 12 * n)
        return [self.src.unpack("<B", self.parts_at + off + 16 * i + 14)[0] for i in range(count)]

    def layers(self, n, flips, pals, main):
        """[(image, palette)] of frame n, back to front as HoD draws its parts (the DS lists them front to back): one
        image per run of parts written with one palette (pals: {a part's palette: palette}, main for the others)."""
        parts = self.parts(n)
        runs = []
        for i, q in enumerate(self.part_palettes(n)):
            pal = pals.get(str(q), main)
            if not runs or runs[-1][1] != pal:
                runs.append(([], pal))
            runs[-1][0].append(parts[i])
        return [(self.image(n, flips, r), pal) for r, pal in reversed(runs)]

    def image(self, n, flips=True, parts=None):
        pieces = []
        parts = self.parts(n) if parts is None else parts
        _need(sum(p[4] * p[5] for p in parts) <= MAX_SIDE * MAX_SIDE * 8, "%s frame %d: too many pixels" % (self.name, n))
        for x, y, u, v, w, h, page, fx, fy in parts:
            _need(page in self.page_of, "%s frame %d: a part on page %d, which the source's pages do not hold" % (
                self.name, n, page))
            pw, px_ = self.page[self.page_of[page]]
            _need(u + w <= pw and v + h <= pw, "%s frame %d: a part outside its page" % (self.name, n))
            fx, fy = fx and flips, fy and flips
            px = [px_[(v + (h - 1 - r if fy else r)) * pw + u + (w - 1 - c if fx else c)]
                  for r in range(h) for c in range(w)]
            pieces.append((x, y, w, h, px))
        return compose(pieces)

    def palette(self, i):
        _need(self.pals is not None, "%s: the source names no palettes" % self.name)
        if "at" in self.pals:
            at = self.pals["skip"] + 32 * i
            _need(at + 32 <= len(self.block), "%s: no palette %d in its range" % (self.name, i))
            cols = struct.unpack_from("<16H", self.block, at)
        else:
            ram = self._follow(self.pals, "palettes")
            z0, _, rows, z1 = self.mem.read(ram, 4)
            _need(z0 == 0 and z1 == 0, "%s: no palette list at RAM 0x%08X" % (self.name, ram))
            _need(i < rows, "%s: no palette %d (the list has %d)" % (self.name, i, rows))
            cols = self.mem.unpack("<16H", ram + 4 + 32 * i)
        return [(c & 31, (c >> 5) & 31, (c >> 10) & 31) for c in cols]


class _CotmFrames:
    """Circle of the Moon OAM part frames: an enemy's (its graphics and sprite rows) or a sheet's (offsets). have: the
    release (gba_art.RELEASES): on the European ROM a sheet's own offsets must be where it keeps the USA one's."""

    def __init__(self, spec, rom_bytes, have="AAME"):
        rom = rom_bytes
        if spec["format"] == "cotm-enemy":
            ga.check_range(have, cg.SPRITE_TABLE, cg.GFX_TABLE + 16 * cg.ENEMY_INDEXES - cg.SPRITE_TABLE,
                           "the enemy tables")
            sp = cg.enemy_sprite(rom, spec["enemy"])
            self.frames, self.tiles, self.base = sp.frames, sp.tiles, 0
            self.pals = [sp.palettes[b] for b in sp.banks()]
            self.name = "enemy %d" % spec["enemy"]
        else:
            t = spec["tiles"]
            for k, size in (("parts", spec["script"] - spec["parts"]), ("palette", 32),
                            ("tiles", spec["tiles_size"] + (spec["tiles_size"] // 8 + 8 if spec["lz77"] else 0))):
                ga.check_range(have, spec[k], min(size, cg.ROM_SIZE - spec[k]), "the sheet's " + k)
            self.tiles = cg.lz77(rom, t) if spec["lz77"] else rom[t:t + spec["tiles_size"]]
            _need(len(self.tiles) == spec["tiles_size"] or spec["lz77"], "the sheet's tiles run past the ROM")
            self.frames, _ = cg.read_parts(rom, spec["parts"], spec["script"])
            self.base = spec["tile_base"]
            self.pals = [cg.palette5(rom, spec["palette"])]
            self.name = "the sheet at 0x%X" % spec["parts"]

    def image(self, n, flips=True):
        _need(0 <= n < len(self.frames), "%s has no frame %d (%d)" % (self.name, n, len(self.frames)))
        _need(len(self.frames[n]) <= MAX_PARTS, "%s frame %d: %d parts" % (self.name, n, len(self.frames[n])))
        pieces = []
        for p in self.frames[n]:
            _need(p.tile >= self.base, "%s frame %d: a part below the first tile" % (self.name, n))
            if flips:
                x, y, w, h, px = cg.baked(p, self.tiles, self.base)
            else:
                x, y, w, h = p.x, p.y, p.w, p.h
                px = cg.part_pixels(self.tiles, p.tile - self.base, w, h)
            pieces.append((x, y, w, h, list(px)))
        return compose(pieces)

    def palette(self, i):
        _need(0 <= i < len(self.pals), "%s has no palette %d" % (self.name, i))
        return [tuple(c[:3]) for c in self.pals[i]]


class _GbaFrames:
    """Harmony of Dissonance / Aria of Sorrow art (gba_art): gba-sprite, a sprite's frames of parts on its pages;
    gba-cells, the pages cut into cells (frame n: cell n, counting each page's cells left to right, top to bottom, page
    after page), each drawn with its top left corner at origin. have: the release; the recipe's own offsets are
    checked against where it differs from the release whose code the recipe names (gba_art.check_range)."""

    def __init__(self, spec, rom, game, have):
        def guard(off, size):
            ga.check_range(have, off, size, self.name)
        self.rom, self.spec, self.guard = rom, spec, guard
        self.name = "the sprite at 0x%X" % spec["sprite"] if "sprite" in spec else "the cells of %s" % (
            "the list at 0x%X" % spec["gfx_list"] if "gfx_list" in spec else "the page at 0x%X" % spec["pages"][0])
        pages = spec["pages"] if "pages" in spec else ga.gfx_list(rom, spec["gfx_list"], self.name, guard)
        for at in spec.get("pages", ()):
            guard(at, 4)
        self.page_at, self.pages = pages, {}
        self.sprite = ga.Sprite(rom, game, spec["sprite"], self.name, guard) if "sprite" in spec else None
        if "anims" in spec:
            self.anims = ga.anim_list(rom, spec["anims"]["at"], spec["anims"]["count"], self.name, guard)
        else:
            self.anims = self.sprite.anims if self.sprite else None

    def _page(self, k):
        _need(0 <= k < len(self.page_at), "%s: no page %d (%d)" % (self.name, k, len(self.page_at)))
        if k not in self.pages:
            self.pages[k] = ga.Page(self.rom, self.page_at[k], self.name, self.guard if "pages" in self.spec else None)
        return self.pages[k]

    def anim_frame(self, a, k):
        _need(self.anims is not None, "%s: no animations (name a list in anims)" % self.name)
        return ga.anim_step(self.rom, self.anims, a, k, self.name)

    def image(self, n, flips=True):
        if self.sprite is None:
            w, h = self.spec["cell"]
            pg = self._page(0)
            per = (PAGE // w) * (pg.rows // h)
            _need(per > 0, "%s: a page smaller than a cell" % self.name)
            pg = self._page(n // per)
            c = n % per
            _need((c // (PAGE // w) + 1) * h <= pg.rows, "%s: page %d has no cell %d" % (self.name, n // per, c))
            px = pg.crop((c % (PAGE // w)) * w, (c // (PAGE // w)) * h, w, h, what="%s cell %d" % (self.name, n))
            return compose([(self.spec["origin"][0], self.spec["origin"][1], w, h, px)])
        _need(0 <= n < len(self.sprite.frames), "%s has no frame %d (%d)" % (self.name, n, len(self.sprite.frames)))
        pieces = []
        for x, y, u, v, w, h, page, fx, fy in self.sprite.frames[n]:
            px = self._page(page).crop(u, v, w, h, fx and flips, fy and flips, "%s frame %d" % (self.name, n))
            pieces.append((x, y, w, h, px))
        return compose(pieces)

    def palette(self, i):
        return ga.palette(self.rom, self.spec["palettes"], i, self.name, self.guard)


class _PngPages:
    """The mod's own indexed PNG pages (128x128, at most 16 colours): its palette is the first page's."""

    def __init__(self, spec, files):
        try:
            from PIL import Image
        except ImportError:
            raise RomArtError("Pillow is needed to read the mod's PNG pages") from None
        self.px, self.pal = [], None
        for f in spec["pages"]:
            _need(f in files, "the mod carries no %s" % f)
            _need(len(files[f]) <= MAX_PNG, "%s: over %d bytes" % (f, MAX_PNG))
            try:
                im = Image.open(io.BytesIO(files[f]))
                _need(im.mode == "P" and im.size == (PAGE, PAGE), "%s: an indexed (palette) 128x128 PNG" % f)
                im.load()
            except RomArtError:
                raise
            except Exception as e:  # noqa: BLE001  (a damaged or foreign file)
                raise RomArtError("%s: not a PNG (%s)" % (f, e)) from None
            _need(im.mode == "P" and im.size == (PAGE, PAGE), "%s: an indexed (palette) 128x128 PNG" % f)
            px = list(im.getdata())
            _need(max(px) < 16, "%s: more than 16 colours" % f)
            self.px.append(px)
            if self.pal is None:
                raw = (im.getpalette() or [])[:48]
                raw += [0] * (48 - len(raw))
                self.pal = [(raw[3 * i] >> 3, raw[3 * i + 1] >> 3, raw[3 * i + 2] >> 3) for i in range(16)]

    def palette(self, i):
        _need(i == 0, "a png-pages source has one palette")
        return list(self.pal)

    def pages(self, page, mirror):
        _need(page < len(self.px), "the source has %d pages" % len(self.px))
        p = self.px[page]
        return list(p) if not mirror else [p[r + x] for r in range(0, len(p), PAGE) for x in range(PAGE - 1, -1, -1)]


class _NesSprites:
    """An NES game's metasprites (hodlib/nes_gfx.py): one image per frame, at the game's own offsets from the
    object's position; its sprite palettes are one 16-colour palette (index 0)."""

    def __init__(self, spec, body):
        self.sp = nes_gfx.Sprites(spec, body, "the NES sprites")

    def image(self, n, flips=True):
        try:
            return self.sp.image(n, flips)
        except nes_gfx.NesGfxError as e:
            raise RomArtError(str(e))

    def palette(self, i):
        _need(i == 0, "the NES sprites: their sprite palettes are one palette (index 0)")
        return self.sp.palette5()


class _Pc98Sheet:
    """A PC-98 .TBL/.DAT sheet with its .RGB palette (hodlib/pc98.py): one image per frame, its origin at the
    source's `origin` (bottom-center by default: x = -w/2, y = -h). Pixels outside the mask are 0 (transparent);
    the sheet's opaque colour 0 (the black outlines) is moved to the slot `black`, which the palette gives colour 0's
    RGB, as HoD draws index 0 transparent."""

    def __init__(self, spec, rom):
        self.name = spec["tbl"]
        try:
            self.sheet = pc98.Sheet(rom.read_file(spec["tbl"]), rom.read_file(spec["dat"]), spec["tbl"])
            self.pal = pc98.palette(rom.read_file(spec["rgb"]), spec["rgb"])
        except pc98.Pc98Error as e:
            raise RomArtError(str(e)) from None
        self.origin = spec["origin"]
        self.offsets = {}   # (origin game: {frame: (x, y)} of its top-left in Rusty's box, from JO.EXE's tables)
        if "exe" in spec:
            try:
                exe = rom.read_file(spec["exe"])
                if spec["tbl"].upper().rsplit("/", 1)[-1] == PC98_GAME_TABLES[0]:
                    self.offsets = pc98.rusty_offsets(exe, spec["exe"])
                else:
                    self.offsets = pc98.whip_anchors(pc98.whip_offsets(exe, spec["exe"]))
            except pc98.Pc98Error as e:
                raise RomArtError(str(e)) from None
        self.black = spec["black"]
        try:
            used = self.sheet.used()
        except pc98.Pc98Error as e:
            raise RomArtError(str(e)) from None
        free = [c for c in range(1, 16) if c not in used]
        if 0 not in used:   # (no opaque black to move)
            self.black = None
        elif not self.black:
            _need(free, "%s draws all 16 colours: there is no slot left for its opaque black" % self.name)
            self.black = free[0]
        else:
            _need(self.black not in used, "%s draws colour %d itself: black must be a slot it never draws (%s)" % (
                self.name, self.black, ", ".join(map(str, free)) or "none"))
        sc = spec["scale"]
        mode = sc["mode"]
        if mode == "none":
            self.sx = self.sy = 1
        elif mode == "factor":
            self.sx, self.sy = sc["x"], sc["y"]
        else:
            if mode == "match":
                try:
                    w, h, px = self.sheet.frame(sc["frame"])
                except pc98.Pc98Error as e:
                    raise RomArtError("%s scale: %s" % (self.name, e)) from None
                tall = pc98.opaque_rows(w, h, px)
                _need(tall, "%s scale: frame %d draws nothing, so it has no height to match" % (self.name, sc["frame"]))
                self.sy = sc["match"] / tall
                self.sx = self.sy / sc["pixel_aspect"]
            elif sc["keep"] == "height":
                self.sx, self.sy = 1 / sc["pixel_aspect"], 1
            else:
                self.sx, self.sy = 1, sc["pixel_aspect"]
            self.sx *= sc["slim"]

    def image(self, n, flips=True):
        try:
            w, h, px = self.sheet.frame(n)
        except pc98.Pc98Error as e:
            raise RomArtError(str(e)) from None
        if n in self.offsets:
            gx, gy = self.offsets[n]
            ax, ay = PC98_GAME_ANCHOR_X - gx, PC98_GAME_ANCHOR_Y - gy   # (the origin in the frame's own pixels)
        elif self.origin == "game":
            ax, ay = pc98.draw_anchor(w, h)
        else:
            ax, ay = {"bottom-center": (w // 2, h), "center": (w // 2, h // 2), "top-left": (0, 0)}[self.origin]
        if (self.sx, self.sy) != (1, 1):
            _need(w * self.sx <= MAX_SIDE + 1 and h * self.sy <= MAX_SIDE + 1, "%s frame %d: %dx%d scaled is over %d "
                  "a side" % (self.name, n, w, h, MAX_SIDE))
            w0, h0 = w, h
            w, h, px = pc98.resize(w, h, px, self.sx, self.sy)
            # (the origin moves with the pixels: columns from the centre, rows from the bottom, as resize counts them)
            ax, ay = round(w / 2 + (ax - w0 / 2) * self.sx), round(h - (h0 - ay) * self.sy)
        _need(w <= MAX_SIDE and h <= MAX_SIDE, "%s frame %d: %dx%d, over %d a side" % (self.name, n, w, h, MAX_SIDE))
        x, y = -ax, -ay
        b = self.black
        return (x, y, w, h, [0 if v is None else b if v == 0 else v for v in px])

    def palette(self, i):
        _need(i == 0, "%s: a .RGB is one palette (index 0)" % self.name)
        pal = [tuple(pc98.rgb5(c) for c in rgb) for rgb in self.pal]
        if self.black is not None:
            pal[self.black] = pal[0]
        return pal


class _DxlibCells:
    """A dxlib-cells source (hodlib/dxlib.Sheet): frame n is cell n, trimmed, its origin at the source's origin;
    palette i is the sheet's one (i 0) or cell i's (palette "cell")."""

    def __init__(self, spec, rom):
        self.name = spec["file"]
        try:
            self.sheet = dxlib.Sheet(rom.read_file(spec["file"]), spec["cell"], spec["file"], spec["key"],
                                     spec["origin"], spec["palette"], spec["colours"])
        except dxlib.DxlibError as e:
            raise RomArtError(str(e)) from None

    def image(self, n, flips=True):
        try:
            return self.sheet.frame(n)
        except dxlib.DxlibError as e:
            raise RomArtError(str(e)) from None

    def palette(self, i):
        try:
            return self.sheet.palette(i)
        except dxlib.DxlibError as e:
            raise RomArtError(str(e)) from None


class _IntiFrames:
    """An inti-osb source (hodlib/inti.Frames): frame n is the bank's frame n drawn, its origin the game's; palette
    i is the bank's one (i 0) or frame i's (palette "frame")."""

    def __init__(self, spec, rom):
        self.name = spec["file"]
        try:
            self.frames = inti.Frames(inti.Sprites(rom.read_file(spec["file"]), spec["file"]), spec["palette"],
                                      spec["colours"], spec.get("palette_from"))
        except inti.IntiError as e:
            raise RomArtError(str(e)) from None

    def image(self, n, flips=True):
        try:
            x, y, w, h, px = self.frames.image(n)
        except inti.IntiError as e:
            raise RomArtError(str(e)) from None
        _need(w <= MAX_SIDE and h <= MAX_SIDE, "%s frame %d: %dx%d, over %d a side" % (self.name, n, w, h, MAX_SIDE))
        return (x, y, w, h, px)

    def palette(self, i):
        try:
            return self.frames.palette(i)
        except inti.IntiError as e:
            raise RomArtError(str(e)) from None


class _PngSheet:
    """A png-sheet source (hodlib/cavestory_lamulana.Sheet): frame n is cell n, rect n or the .mdd's rect n, trimmed,
    its origin at the source's origin; palette i is the sheet's one (i 0) or frame i's (palette "cell")."""

    def __init__(self, spec, rom):
        self.name = spec["file"]
        try:
            rects = spec.get("rects")
            if "mdd" in spec:
                rects = cslm.mdd_rects(rom.read_file(spec["mdd"]), spec["mdd"])
            self.sheet = cslm.Sheet(rom.read_file(spec["file"]), rects, spec.get("cell"), spec["file"], spec["key"],
                                      spec["origin"], spec["palette"], spec["colours"])
        except cslm.PngGameError as e:
            raise RomArtError(str(e)) from None

    def image(self, n, flips=True):
        try:
            return self.sheet.frame(n)
        except cslm.PngGameError as e:
            raise RomArtError(str(e)) from None

    def palette(self, i):
        try:
            return self.sheet.palette(i)
        except cslm.PngGameError as e:
            raise RomArtError(str(e)) from None


class _J2meFrames:
    """A j2me-frames source: frame n is the picture's frame n as the game cuts it (j2me.frame_rects: metainfo.bin's
    frame width) or the recipe's rect n, trimmed (hodlib/cavestory_lamulana.Sheet: palette transparency kept, 15
    colours); palette i is the sheet's one (i 0) or frame i's (palette "cell")."""

    def __init__(self, spec, rom):
        self.name = "resource " + spec["file"]
        try:
            png = rom.read_file(spec["file"])
            rects = spec.get("rects") or j2me.frame_rects(png, j2me.metainfo(rom.read_file(j2me.META)),
                                                          int(spec["file"]))
            self.sheet = cslm.Sheet(png, rects, None, self.name, None, spec["origin"], spec["palette"],
                                    spec["colours"])
        except (cslm.PngGameError, j2me.J2meError) as e:
            raise RomArtError(str(e)) from None

    def image(self, n, flips=True):
        try:
            return self.sheet.frame(n)
        except cslm.PngGameError as e:
            raise RomArtError(str(e)) from None

    def palette(self, i):
        try:
            return self.sheet.palette(i)
        except cslm.PngGameError as e:
            raise RomArtError(str(e)) from None


class _PcFrames:
    """A pc-frames source (hodlib/pcgames.Frames): frame n is the path's frame n, trimmed, its origin at the source's
    origin; palette i is the frames' one (i 0) or frame i's (palette "cell")."""

    def __init__(self, spec, rom):
        self.name = spec["file"]
        try:
            self.frames = pcgames.Frames(rom.read_file(spec["file"]), spec["file"], spec["origin"],
                                         spec["palette"], spec["colours"])
        except pcgames.PcGameError as e:
            raise RomArtError(str(e)) from None

    def image(self, n, flips=True):
        try:
            return self.frames.frame(n)
        except pcgames.PcGameError as e:
            raise RomArtError(str(e)) from None

    def palette(self, i):
        try:
            return self.frames.palette(i)
        except pcgames.PcGameError as e:
            raise RomArtError(str(e)) from None


def _open_sources(specs, rom, files, code=None):
    out, whole = {}, None
    for name, s in specs.items():
        if s["format"] == "pc98-tbl":
            out[name] = _Pc98Sheet(s, rom)
        elif s["format"] == "dxlib-cells":
            out[name] = _DxlibCells(s, rom)
        elif s["format"] == "pc-frames":
            out[name] = _PcFrames(s, rom)
        elif s["format"] == "png-sheet":
            out[name] = _PngSheet(s, rom)
        elif s["format"] == "j2me-frames":
            out[name] = _J2meFrames(s, rom)
        elif s["format"] == "inti-osb":
            out[name] = _IntiFrames(s, rom)
        elif s["format"] == "ooe-sprite":
            out[name] = _OoeSprite(s, rom)
        elif s["format"] == "ds-sprite":
            out[name] = _DsSprite(s, rom)
        elif s["format"] == "nes-sprite":
            if whole is None:
                whole = rom.read_file(range_key(0, s["body"]))
            try:
                out[name] = _NesSprites(s, whole)
            except nes_gfx.NesGfxError as e:
                raise RomArtError(str(e))
        elif s["format"] in ("cotm-enemy", "cotm-sheet", "gba-sprite", "gba-cells"):
            if whole is None:
                try:
                    whole = ga.release(rom.read_file(range_key(0, ga.size(code or "AAME"))), code or "AAME")
                except ga.GbaArtError as e:
                    raise RomArtError(str(e)) from None
            if s["format"].startswith("cotm-"):
                out[name] = _CotmFrames(s, whole[0], whole[1])
            else:
                out[name] = _GbaFrames(s, whole[0], ga.RELEASES[whole[1]]["game"], whole[1])
        else:
            out[name] = _PngPages(s, files)
    return out


# ------------------------------------------------------------------------------------------------ frames, pages

def _frame_no(src, f):
    return src.anim_frame(f["anim"], f["step"]) if "anim" in f else f["frame"]


def _pages_frames(s, srcs):
    """(frames [[part]], pages [pixels]) of a pack-pages sprite."""
    keep = s["pack"]["pages"]
    pages = [srcs[k["src"]].pages(k["page"], k["mirror"]) for k in keep]
    index = {(k["src"], k["mirror"], k["page"]): i for i, k in enumerate(keep)}
    frames = []
    for i, f in enumerate(s["frames"]):
        if f.get("empty"):
            frames.append([])
        elif "raw" in f:
            for p in f["raw"]:
                _need(p[2] < len(pages), "frame %d: a raw part on page %d of %d" % (i, p[2], len(pages)))
            frames.append([tuple(p) for p in f["raw"]])
        elif "band_of" in f:
            src = frames[f["band_of"]]
            _need(len(src) == 1, "frame %d: band_of frame %d, which has %d parts, not one" % (i, f["band_of"], len(src)))
            x, y, page, u, v, w, h, flags = src[0]
            top = f["band"] * h // f["bands"]
            height = (f["band"] + 1) * h // f["bands"] - top
            frames.append([(x, y + top, page, u, v + top, w, height, flags)] if height else [])
        else:
            src = srcs[f["src"]]
            parts = []
            for x, y, u, v, w, h, page, fx, fy in src.parts(_frame_no(src, f)):
                _need(not fy, "%s: a y-flipped part (pack pages keeps x flips only)" % f["src"])
                if f["only"] == ("unflipped" if fx else "flipped"):
                    continue
                key = (f["src"], fx, page)
                _need(key in index, "frame %d: a%s part of %s page %d, which pack pages does not list" % (
                    i, "n x-flipped" if fx else "", f["src"], page))
                parts.append((x + f["dx"], y + f["dy"], index[key], PAGE - u - w if fx else u, v, w, h,
                              f["palette"] << 8))
            frames.append(parts)
    return frames, pages


def _rows_frames(s, srcs, budget):
    """(frames [[part]], pages, boxes) of a pack-rows sprite: each frame one image, packed in rows (Dana's pack)."""
    images = []   # ([(image, palette)] back to front, box)
    for i, f in enumerate(s["frames"]):
        if f.get("empty"):
            images.append(([((0, 0, 0, 0, []), 0)], False))
            continue
        src = srcs[f["src"]]
        if "part_palettes" in f:
            ims = src.layers(_frame_no(src, f), f["flips"], f["part_palettes"], f["palette"])
            _spend(budget, sum(im[2] * im[3] for im, _ in ims), "frame %d" % i)
        else:
            im = src.image(_frame_no(src, f), f["flips"])
            if f["trim"]:
                im = trim(im)
            _spend(budget, im[2] * im[3], "frame %d" % i)
            ims = [(apply_ops(im, f["ops"], budget), f["palette"])]
        images.append((ims, [tuple(x) for x in f["boxes"]] if "boxes" in f else f.get("box")))
    limit = s.get("pages_max", 16)
    placed = {}   # (share: identical images and palettes drawn once)
    pages, frames, boxes = [], [], []
    cx = cy = row = 0
    page = None
    b = s.get("boxes")
    for ims, box in images:
        ims = [(im, pal) for im, pal in ims if im[2]]
        if not ims:
            frames.append([])
            boxes.append([])
            continue
        parts = []
        for (x, y, w, h, px), pal in ims:
            _need(w <= PAGE and h <= PAGE, "a %dx%d frame does not fit a 128x128 page" % (w, h))
            key = (x, y, w, h, tuple(px), pal) if s.get("share") else None
            if key in placed:
                parts.append(placed[key])
                continue
            if page is None or cx + w > PAGE:
                cx, cy, row = 0, cy + row, 0
            if page is None or cy + h > PAGE:
                _need(len(pages) < limit, "%s: the frames need more than %d pages" % (s["opd"], limit))
                page = [0] * (PAGE * PAGE)
                pages.append(page)
                cx = cy = row = 0
            for r in range(h):
                page[(cy + r) * PAGE + cx:(cy + r) * PAGE + cx + w] = px[r * w:(r + 1) * w]
            parts.append((x, y, len(pages) - 1, cx, cy, w, h, pal << 8))
            if key is not None:
                placed[key] = parts[-1]
            cx += w
            row = max(row, h)
        frames.append(parts)
        if box is False:
            boxes.append([])
        elif isinstance(box, list) and (not box or isinstance(box[0], tuple)):
            boxes.append(box)
        elif box is not None:
            boxes.append([tuple(box)])
        elif b:
            ix, iy = b["inset"]
            x, y = min(im[0] for im, _ in ims), min(im[1] for im, _ in ims)
            w, h = max(im[0] + im[2] for im, _ in ims) - x, max(im[1] + im[3] for im, _ in ims) - y
            boxes.append([(x + ix, y + iy, max(w - 2 * ix, b["min"]), max(h - 2 * iy, b["min"]))])
        else:
            boxes.append([])
    return frames, pages, boxes


# ------------------------------------------------------------------------------------------------ the HoD files

def _template_files(t, read):
    def get(rel):
        b = read(rel)
        _need(isinstance(b, (bytes, bytearray)), "the game's %s is missing" % rel)
        return bytes(b)
    try:
        doc = ss.OpdDoc(get(t["opd"]))
    except ss.SotnSpriteError as e:
        raise RomArtError("the template %s: %s" % (t["opd"], e)) from None
    csr, col = get(t["csr"]), get(t["col"])
    _need(len(csr) >= ss.CSR_HEADER and csr[0x24] != 1, "the template %s: not a 4-bit page" % t["csr"])
    _need(len(col) >= 0x20 + 4096 * 4 and col[0x1F] == 2, "the template %s: not a 5-bit palette file" % t["col"])
    _need(doc.frames and doc.frame_parts(0) and doc.textures, "the template %s: no first part or page" % t["opd"])
    return doc, csr, col


def _template_row(col, k):
    """Row k of a palette file: [(r, g, b, its fourth byte)]."""
    at = 0x20 + 64 * k
    return [(col[i + 2], col[i + 1], col[i], col[i + 3]) for i in range(at, at + 64, 4)]


def write_sprite(s, frames, pages, palettes, boxes, read):
    """{file name: bytes}: the sprite's .opd, pages and .col in its template."""
    doc, csr, col = _template_files(s["template"], read)
    rec = doc.frames[0]
    head = rec[:45]
    at = 45 + 8 * struct.unpack_from(">H", rec, 39)[0]
    tail = rec[at + 16:at + 22]
    _need(1 <= len(pages) <= s.get("pages_max", 16), "%s: %d pages" % (s["opd"], len(pages)))
    names = _page_names(s)
    _need(len(pages) <= len(names), "%s: %d pages made, its pages list names %d" % (s["opd"], len(pages), len(names)))
    names = names[:len(pages)]
    if s.get("origin"):   # (the head's two s16 at +33: parts and boxes are stored from it, the game takes it off)
        ox, oy = struct.unpack_from(">hh", head, 33)
        frames = [[(p[0] + ox, p[1] + oy) + tuple(p[2:]) for p in f] for f in frames]
    if s.get("up"):   # (the origin alone moves: every frame's parts and boxes are drawn that much higher)
        head = head[:35] + struct.pack(">h", struct.unpack_from(">h", head, 35)[0] + s["up"]) + head[37:]
    tw, th, tflag = struct.unpack_from(">HHB", doc.textures[0], 33)
    tnames = doc.texture_names()
    try:
        doc.textures = [doc.textures[k] if k < len(tnames) and tnames[k] == n else ss.texture_entry(n, tw, th, tflag)
                        for k, n in enumerate(names)]
        doc.palette = s["col"]
    except ss.SotnSpriteError as e:
        raise RomArtError("%s: %s" % (s["opd"], e)) from None
    for i, f in enumerate(frames):
        for p in f:
            _need(0 <= p[2] < len(pages), "%s frame %d: a part on page %d of %d" % (s["opd"], i, p[2], len(pages)))
            _need(0 <= p[3] and p[3] + p[5] <= PAGE and 0 <= p[4] and p[4] + p[6] <= PAGE,
                  "%s frame %d: a part outside its page" % (s["opd"], i))
            _need(p[7] >> 8 < max(1, len(palettes)) or s["rest"] is not None,
                  "%s frame %d: palette %d is not written" % (s["opd"], i, p[7] >> 8))
    try:
        doc.frames = [ss.frame_record(head, boxes[i] if boxes else [], [tuple(p) + (tail,) for p in f])
                      for i, f in enumerate(frames)]
        doc.anims = _anims(s.get("anims"), doc, len(frames)) if s.get("anims") else []
        data = doc.to_bytes()
    except (struct.error, ss.SotnSpriteError) as e:
        raise RomArtError("%s: a value does not fit the sprite file (%s)" % (s["opd"], e)) from None
    back = ss.OpdDoc(data)
    _need(len(back.frames) == len(frames) and [len(back.frame_parts(i)) for i in range(len(frames))] ==
          [len(f) for f in frames], "%s: the written sprite does not read back" % s["opd"])
    out = {s["opd"]: data}
    cw, ch = struct.unpack_from(">HH", csr, 0x20)
    extra = csr[ss.CSR_HEADER + cw * ch // 2:]
    for n, px in zip(names, pages):
        _need(len(px) == PAGE * PAGE and max(px, default=0) < 16, "%s: a pixel index above 15" % n)
        out[n] = ss.csr_bytes(csr[:ss.CSR_HEADER], PAGE, PAGE, px) + extra
    entries = [[0, 0, 0, 0] for _ in range(4096)]
    full = list(palettes)
    if s["rest"] == "template":
        full += [_template_row(col, k) for k in range(len(palettes), 256)]
    elif s["rest"] is not None:
        full += [palettes[s["rest"]]] * (256 - len(palettes))
    for k, pal in enumerate(full[:256]):
        for i, c in enumerate(pal):   # (r, g, b, and a template row's fourth byte)
            entries[16 * k + i] = [c[2], c[1], c[0], c[3] if len(c) > 3 else 0]
    try:
        out[s["col"]] = ss.col_bytes(col[:0x20], entries)
    except ss.SotnSpriteError as e:
        raise RomArtError("%s: %s" % (s["col"], e)) from None
    return out


def _anims(a, doc, nframes):
    tpl = [(rec[:39], ss.anim_steps(rec)) for rec in doc.anims]
    _need(a["tail"] < len(tpl) and tpl[a["tail"]][1], "the template has no animation %d with steps" % a["tail"])
    tail = tpl[a["tail"]][1][0][2]
    out = []
    for k in range(a["count"]):
        h = k if a["head"] == "own" else a["head"]
        head = tpl[h][0] if h < len(tpl) else tpl[a["tail"]][0]
        steps = a["set"].get(str(k), a.get("default"))
        out.append(ss.anim_record(head, [(f, t, tail) for f, t in steps]))
    return out


def _palettes(refs, srcs, template, read):
    out, col = [], None
    for r in refs:
        if "template" in r:
            if col is None:
                _, _, col = _template_files(template, read)
            pal = _template_row(col, r["template"])
        else:
            pal = srcs[r["src"]].palette(r["index"])
            if r["clear0"]:
                pal = [(0, 0, 0)] + list(pal[1:])
        if "set" in r:   # (8 bits a channel to the file's 5, as hostparts.with_costumes)
            pal = list(pal)
            for k, rgb in r["set"].items():
                c = tuple((int(rgb[j:j + 2], 16) * 31 + 127) // 255 for j in (0, 2, 4))
                pal[int(k)] = c + tuple(pal[int(k)][3:])
        out.append(pal)
    return out


def _png(w, h, rgba):
    try:
        from PIL import Image
    except ImportError:
        raise RomArtError("Pillow is needed to write a PNG picture") from None
    buf = io.BytesIO()
    Image.frombytes("RGBA", (w, h), bytes(rgba)).save(buf, "PNG")
    return buf.getvalue()


def picture(pc, srcs):
    """(w, h, RGBA bytes) of a picture: each pose's frame scaled, its origin at (x, y) unscaled."""
    pal = srcs[pc["palette"]["src"]].palette(pc["palette"]["index"])
    if pc["palette"]["clear0"]:
        pal = [(0, 0, 0)] + list(pal[1:])
    rgb = [cg.rgb8(c) for c in pal]
    canvas = cg.Canvas(pc["w"], pc["h"])
    sc = pc["scale"]
    for ps in pc["poses"]:
        x, y, w, h, px = srcs[ps["src"]].image(ps["frame"])
        if w:
            try:
                canvas.paste(w, h, bytes(px), rgb, (ps["x"] + x) * sc, (ps["y"] + y) * sc, sc)
            except cg.CotmGfxError as e:
                raise RomArtError("%s: %s" % (pc["name"], e)) from None
    return pc["w"], pc["h"], canvas.rgba()


def _picture_file(pc, srcs):
    w, h, rgba = picture(pc, srcs)
    if pc["name"].lower().endswith(".png"):
        return _png(w, h, rgba)
    try:
        import numpy as np
        from . import dds
    except ImportError:
        raise RomArtError("numpy is needed to write a .dds picture") from None
    return dds.encode_argb(np.frombuffer(rgba, np.uint8).reshape(h, w, 4), mips=1)


def _with_own(s, files, carried_files, notes):
    """A written sprite's files with its own animations merged in, after the ROM's."""
    from . import moveart
    _need(all(isinstance(carried_files.get(f), (bytes, bytearray)) for f in s["own"].values()),
          "%s: the mod carries not every file of its own animations" % s["opd"])
    try:
        files, more = moveart.merge(files, s["opd"], {n: bytes(carried_files[f]) for n, f in s["own"].items()}, "",
                                    (_own_pages(s), s["col"]))
    except moveart.ArtError as e:
        raise RomArtError("%s: %s" % (s["opd"], e)) from None
    if notes is not None:
        notes += more
    return files


def run(p, rom, read, carried_files=None, notes=None):
    """{output name: bytes} of parsed params: from the ROM (rom: read_file over its files and ranges), or, rom None,
    the fallback (the mod's own carried art; {} when the fallback is empty). notes: a list the own animations' notes
    are added to."""
    if rom is None:
        _need("fallback" in p, "the recipe needs its ROM (it has no fallback)")
        body = p["fallback"]
    else:
        body = p
    try:
        srcs = _open_sources(body["sources"], rom, carried_files or {}, p["rom"])
        out, budget = {}, [MAX_WORK]
        for s in body["sprites"]:
            if s["pack"] == "rows":
                frames, pages, boxes = _rows_frames(s, srcs, budget)
            else:
                frames, pages = _pages_frames(s, srcs)
                boxes = None
            _need(pages, "%s: no frame draws anything" % s["opd"])
            made = write_sprite(s, frames, pages, _palettes(s["palettes"], srcs, s["template"], read), boxes, read)
            out.update(_with_own(s, made, carried_files or {}, notes) if "own" in s else made)
        for pc in body["pictures"]:
            out[pc["name"]] = _picture_file(pc, srcs)
    except (cg.CotmGfxError, ga.GbaArtError) as e:
        raise RomArtError(str(e)) from None
    return out
