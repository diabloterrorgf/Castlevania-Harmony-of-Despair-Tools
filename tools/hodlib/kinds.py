"""Engine kinds (spec v0.28 "level and menu kinds", plan COMPILED_MODS_TO_LUA_PLAN.md §3, §8, §9): tables a mod's
.hodmod markup fills and the HoD proxy applies natively. Three kinds, in a mod's "behaviour" block:

  collision_shapes  [{id, name?, kind, rects | mask | height, water?, default_code?}]   your own cell shapes (§8)
  gimmick_tags      [{gimmick, tag, draw?, activation?, prompt_text?}]        warpMirror options by params word 3
  menu_icons        [{slot, characters, frame, dim_frame}]                     the Enchanted slot's icon per character
  menu_labels       [{slot, characters, text}]                                 the equipment list's header per character

This module parses and validates them (the Mod Loader at every check, the Level Editor for its picker), derives the
per-shape engine tables the proxy builds too (§8.7: both must agree byte for byte on tests/collision_shape_vectors.json),
merges the start's mods (conflicts refuse the start, naming both mods), resolves the installed chapters' per-room
shape tables (§8.8) and writes the kind files into HOD_FEATURE_DATA\\kinds\\.

Codes (K1a, 2026-11-30): every library and official DLC stage (the 6 base stages and the 5 stage DLC, 11 hit2 files on
HarmonyRecomp v0.6.0) was scanned: none uses 0x10-0x1F, so 0x10 is allocatable too: ALLOC_CODES, 16 shapes per room. The
editor takes the first free one in ALLOC_CODES' order (0x11-0x1F, then 0x10). Without the engine a 0x1N cell reads like
the stock 0x0N.

Kind files (ASCII, LF, positional fields; the proxy's own reading of them is K2-K4, tools/hodproxy):

  collision_shapes.txt
    kinds 1
    shape <n> <mod id> <shape id> <kind> <water 0|1> <mask>      n = 1.., every shape some stage of the start uses;
                                                                   mask = 16 rows x 4 hex digits, row 0 first, bit 15 = x 0,
                                                                   or pure:<pure id> (kinds 3: the mod's cell_height
                                                                   function makes the body at the start)
    stage <stage name>                                             a stage of the start's chapters with a table
    row <r> <code>=<n> ...                                         r = 1.., code 2 hex digits; that room row's slots
    room <room> <r>                                                room 0-255 -> its row (rooms not listed: default_row)
    default_row <r>                                                0 = stock (rooms not listed have no custom code)
    end                                                            closes the stage
  gimmick_tags.txt
    kinds 1
    tag <gimmick> <tag: 8 hex digits> <draw 0|1> <activation prompt|touch|switched> <prompt_text: 8 hex digits, 0 = keep> <mod id>
    ("kinds 2" at the top when a row is "switched": a mirror off until the gimmick it is linked under sends it on;
    it needs a proxy with GATES_MARK, docs/research/ENEMY_GATES.md)
  menu_icons.txt
    kinds 1
    icon <slot> <character> <frame> <dim_frame> <mod id>          character: 2, 12-15, or (OpenHoD with UUID_ROWS) a
                                                                   mod character's UUID, 36 characters, lower case
  menu_labels.txt
    kinds 1
    label <slot> <character> <mod id> <text>                       slot rb | enchanted; text: the rest of the line
    (written only for a proxy with LABELS_MARK, "hodlabels 1"; an older one shows the game's own headers)
    kinds 2                                                        (OpenHoD with HEADERS_FEATURE only, when a row needs it)
    header <slot number 0-14> <character> <mod id> <text id: 8 hex digits>    any slot; the text in the player's language

A proxy build that reads them carries PROXY_MARK ("hodkinds 1"); without it a start with kinds is refused. A start whose
shapes include a v2 body (free heights) writes "kinds 2" at the top of collision_shapes.txt and needs PROXY_MARK2
("hodkinds 2"); a start with v1 bodies only still writes "kinds 1", so older proxies keep running it. A start with a
shape made by a cell_height pure function ("height": "<pure id>", WASM_LOADTIME_COMPILE.md §17) writes "kinds 3" and
needs PROXY_MARK3 ("hodkinds 3"): the proxy bakes the function after the mods load and builds the body then (a body
the v2 rule refuses, or a failed function, makes that shape act like its stock code; the loader can't check it ahead).
A start with a one-way kind (KINDS_ONEWAY, docs/research/ONE_WAY_COLLISION.md §2: oneway-wall-right stops bodies going
right, oneway-wall-left going left, oneway-ceiling going up; no floor, everyone else reads air there; oneway-floor, §7: a
floor you jump up through and can't drop down through) writes "kinds 4"
and needs PROXY_MARK4 ("hodkinds 4"). So does a start with a player-only shape (KIND_PLAYER, ONE_WAY_COLLISION.md §5:
"alias": a stock one-way floor code, written "alias:<2 hex digits>" in place of the mask; the player reads that code,
the game's enemy code reads air: stairs enemies ignore).
"""
import json
import os
import re

from . import identity

PROXY_MARK = b"hodkinds 1"
PROXY_MARK2 = b"hodkinds 2"         # (the proxy also builds v2 bodies: collision_shapes.txt "kinds 2")
PROXY_MARK3 = b"hodkinds 3"         # (... and shapes made by a cell_height pure function: "kinds 3", "pure:<id>")
PROXY_MARK4 = b"hodkinds 4"         # (... and the one-way kinds: "kinds 4", ONE_WAY_COLLISION.md §2)
GATES_MARK = b"hodgates 1"          # (... and "switched" mirror tags and enemy-switch groups: ENEMY_GATES.md)
BOSS_MARK = b"hodboss 1"            # (... and Stage boss rows, boss_rules.txt "kinds 3": hodlib/bossrules.py, ANY_ENEMY_BOSS.md)
LABELS_MARK = b"hodlabels 1"        # (... and menu_labels.txt: the equipment list's header per character, cardicon.h)
# A mod character has no number on an OpenHoD start without seats (run ids are given at run time), so menu_icons.txt and
# menu_labels.txt name it by its UUID there. Builds read that since the unlimited character table (fork c12d0d1,
# cardicon.h row_character); older ones refuse the whole file over such a row. No stamp key tells the two apart (feature,
# mark and API lists are the same), so the exe is asked for a log text that came with the table. UUID_ROWS: the name
# ready() is asked by (hodmods.Mods.fork_has).
UUID_ROWS = "menu-uuid-rows"
UUID_ROWS_MARK = b"openhod: chars: every installed character is in the table"
PURE_KIND = "cell_height"
FOLDER = "kinds"                     # HOD_FEATURE_DATA\kinds\ (a folder of its own: no mod id clashes with it)
FILES = {"collision_shapes": "collision_shapes.txt", "gimmick_tags": "gimmick_tags.txt", "menu_icons": "menu_icons.txt",
         "menu_labels": "menu_labels.txt"}
KEYS = tuple(FILES)                  # (the behaviour block's kind keys)
# the engine kinds whose rows come from the installed chapters, not from a mod's behaviour block (written and taken
# away by write_files with the others: hodlib/bossrules.py, hodlib/enemypaths.py)
ENGINE_FILES = ("boss_rooms.txt", "boss_rules.txt", "enemy_grab.txt", "enemy_paths.txt", "music_zones.txt", "next_chapter.txt", "skeletons.txt", "stage_time.txt",
                "survival_arena.txt", "text_keys.txt", "game_names.txt", "stage_fp.txt", "mod_match.txt")
# (stage_fp.txt: an OpenHoD build's online stage versions, each chapter's stage files by UUID, hodlib/stagefp.py)
# (music_zones.txt: an OpenHoD build's music zones, hodlib/musiczones.py fork_text)
# (next_chapter.txt: the stages of an OpenHoD build that lead into another chapter, hodlib/nextchapter.py text)
# (skeletons.txt: the stages of an OpenHoD build that go on when every player is a skeleton, hodlib/skeletons.py text)
# (stage_time.txt: an OpenHoD build's stage time limits, hodlib/stagetime.py fork_text; survival_arena.txt: its
# Survival arena, hodlib/survivalarena.py fork_text, or the old pick for a "survival-chapters" build, which deletes it; text_keys.txt: the mods' text by name, hodlib/textkeys.py
# fork_text, the one UTF-8 file; game_names.txt: the "game:" names scripts use, hodlib/gamenames.py fork_text)
UTF8_FILES = ("text_keys.txt", "boss_rooms.txt", "mod_match.txt")   # (boss_rooms: the HP bar label may be any language;
# mod_match: the mods' titles, hodlib/modmatch.py fork_text)
HUB_IDS = {"gimmick_tags": "gimmick-tags", "menu_icons": "menu-icons", "menu_labels": "menu-icons"}   # (hub rows the loader names in HOD_FEATURES)

SHAPE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}\Z")
SHAPE_KEYS = {"id", "name", "kind", "rects", "mask", "height", "water", "default_code", "slopes", "alias"}
KINDS_V1 = ("solid", "platform", "hazard", "hazard-platform")
# One-way kinds (ONE_WAY_COLLISION.md §2): only the right wall probe (823C2720: a body moving right), only the left one
# (823C2468: moving left), or only the ceiling probe sees the body; no floor; every other caller reads air (0x00), so
# the walk and ground checks let bodies in and the probes push them back from the one side. A whole cell is allowed.
# oneway-floor (ONE_WAY_COLLISION.md §7): only the floor probe sees the body, as a platform's but never dropped through
# (Down + jump does not pass it); the other callers read a platform's stand-ins, the player's ground check solid ground
# on its top row (the proxy's own rule, not in the tables).
KINDS_ONEWAY = ("oneway-wall-right", "oneway-wall-left", "oneway-ceiling", "oneway-floor")
KINDS = KINDS_V1 + KINDS_ONEWAY   # (the kinds with a body)
# The player-only kind (ONE_WAY_COLLISION.md §5): no body; "alias" names a stock one-way floor code (ALIAS_CODES) that
# the proxy hands every caller but the game's enemy code, which reads air there (stairs the enemies ignore).
KIND_PLAYER = "player-only"
# The kinds that may have water. Water + hazard (spikes under water) is OpenHoD's only: the stock rule can't hurt in water
# (the player's hazard check wants 0x04 with 0x08 clear), and the HoD proxy refuses it (collshapes.h kWaterHazard). An
# OpenHoD build that runs it lists WATER_HAZARD_FEATURE in its stamp (src/hod/host.h kFeatures); the Mod Loader refuses a
# start whose stages use such a shape on any other game (water_hazard_shapes).
KINDS_WATER = ("solid", "platform", "hazard")
WATER_HAZARD_FEATURE = "water-hazard"


def _alias_ok(c):
    if c in (0x01, 0x09):
        return True
    if c & 0x03 != 0x01 or not c & 0xC0:
        return False
    n, off = c >> 6, (c >> 4) & 3
    return n == 3 or (n == 2 and not off & 1) or (n == 1 and off == 0)


ALIAS_CODES = tuple(c for c in range(256) if _alias_ok(c))   # (30: the one-way floors and the floor slope pieces)


def alias_name(c):
    """A player-only alias code -> its format 2 name (OPENHOD_FORMAT2_STAGE_KEYS.md D6), "game:cell/" left off:
    ledge, stairs-45-rising-right, stairs-2-falling-right-2, stairs-4-rising-right-3, ... and "-water" at the end."""
    if c not in ALIAS_CODES:
        raise KindsError("0x%02x is not a stock one-way floor code" % c if isinstance(c, int) else "not a code")
    if c in (0x01, 0x09):
        base = "ledge"
    else:
        n, way = c >> 6, "rising-right" if c & 4 else "falling-right"
        base = "stairs-45-" + way if n == 1 else "stairs-%d-%s-%d" % (
            2 if n == 2 else 4, way, ((c >> 4) & 3) // (2 if n == 2 else 1) + 1)
    return base + ("-water" if c & 8 else "")


ALIAS_NAMES = {alias_name(c): c for c in ALIAS_CODES}
CELL_PREFIX = "game:cell/"           # (format 2: a player-only shape's alias, by name)
TEXT_PREFIX = "game:text/"           # (format 2: a mirror tag's prompt_text, a text of the game: gamenames.find_text)


def alias_code(name):
    """"game:cell/<name>" (or the bare name) -> its code; KindsError with "did you mean" for an unknown one."""
    import difflib
    n = name[len(CELL_PREFIX):] if isinstance(name, str) and name.startswith(CELL_PREFIX) else name
    if isinstance(n, str) and n in ALIAS_NAMES:
        return ALIAS_NAMES[n]
    near = difflib.get_close_matches(str(n), list(ALIAS_NAMES), 1)
    raise KindsError('%r is not a game:cell/ name%s (hodtools names --kind cell lists them)' % (
        name, ": did you mean %s%s?" % (CELL_PREFIX, near[0]) if near else ""))
KINDS_LATER = {"walls": "v1b", }     # (kinds known but not open yet: refused with the stage that opens them)
MAX_RECTS = 16
MAX_NAME = 80
DEFAULT_CODES = range(0x11, 0x20)    # (default_code: legacy levels only)
ALLOC_CODES = tuple(range(0x11, 0x20)) + (0x10,)   # (K1a cleared 0x10: the codes a room's shapes take, in this order)
CODE_0X10_FREE = True
LEGACY_CODES = range(0x11, 0x17)     # (levels made before shape tables: ELEF's six blocks)
MAX_STAGE_SHAPES = 255               # distinct shapes in one stage (the u8 slot; the HoD proxy)
# OpenHoD's collision port keeps u16 slots (collshapes.h kMaxStageShapes under HOD_FORK_HOST, OPENHOD_LIMITS.md L4): a
# build that lists STAGE_SHAPES_FEATURE in its stamp takes 4096 shapes in a stage and in the whole file, one that lists
# toolcaps.TABLES_FEATURE too takes every number a slot can name, and a file without a count. toolcaps has the numbers
# of each game; the Mod Loader refuses a start with a stage over its game's (stages_over).
MAX_STAGE_SHAPES_OPENHOD = 4096
MAX_STAGE_SHAPES_TABLES = 65535
STAGE_SHAPES_FEATURE = "collision-stage-shapes"
# Per-cell shapes (OPENHOD_LIMITS.md §5.3): cells past a room's 16 codes carry their shape per cell. A chapter's manifest
# has collision_cells {"w", "h", "cells": [[cx, cy, mod UUID, shape id]]} (check_cell_table); the kind file gets
# "kinds 5" with grid / cells lines in the stage, which only an OpenHoD build that lists CELL_SHAPES_FEATURE reads (the
# Mod Loader refuses such a start on any other game: stages_with_cells). Such a cell's code is 0x10-0x1F.
CELL_SHAPES_FEATURE = "collision-cell-shapes"
MAX_GRID_SIDE = 4096                 # (collshapes.h kf::kMaxGridSide)
MAX_GRID_CELLS = 4194304             # (collshapes.h kf::kMaxGridCells)
MAX_FILE_SHAPES = 4096               # shapes in one collision_shapes.txt (toolcaps "file_shapes")
MAX_ROOM = 255

GIMMICKS = ("warpMirror",)           # (v1)
TAG_KEYS = {"gimmick", "tag", "draw", "activation", "prompt_text"}
ACTIVATIONS = ("prompt", "touch", "switched")

ICON_KEYS = {"slot", "characters", "frame", "dim_frame"}
SLOTS = ("enchanted",)               # (v1)
ICON_CHARACTERS = (2, 12, 13, 14, 15)   # (Alucard, and the added characters' seats; 1 Soma is refused)
SEAT_CHARACTERS = ICON_CHARACTERS[1:]
MAX_ICONS = 5
LABEL_KEYS = {"slot", "characters", "text"}
LABEL_SLOTS = ("rb", "enchanted")    # (the list headers of display slots 2 and 3: "Personal Skill", "Enchantment Soul")
MAX_LABELS = 10
MAX_LABEL_TEXT = 24
# Format 2's "slot_names": which of the equipment slots (hodmod2.SLOTS) the first builds with labels know, and the feature of
# those that take a header of any slot by its text's id (a text key, shown in the player's language: "header" rows)
HEADER_SLOTS = {"special": "rb", "enchanted": "enchanted"}
HEADERS_FEATURE = "slot-headers"
FRAME_REF_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}/[a-z0-9_]{1,40}\Z")   # ("<overlay id>/<value key>")

# Mod ids a chapter's needs_hodmods may name for another (the feature id "hidden-warp" of Enhanced Level Editor Features,
# written by levels built since 2026-11-29; "time-limit" and "music-zones", the game mods Custom time limit and Music
# zones, folded into it 2026-12-06: stagetime.LEGACY_ID, musiczones.LEGACY_ID): the needs check reads them as that mod.
NEED_ALIASES = {"hidden-warp": "collision-shapes", "time-limit": "collision-shapes", "music-zones": "collision-shapes"}
LEGACY_FEATURES = ("collision-shapes", "hidden-warp")   # (the old proxy features a manifest may still name: one release)
LEGACY_MOD = "collision-shapes"

# Enhanced Level Editor Features' markup (version 7, plan §3.1): its six blocks at the legacy codes 0x11-0x16 and the
# three mirror tags. make_hodmods.py writes it into the mod; the loader's legacy translation (a manifest that still
# names features collision-shapes / hidden-warp) uses it as that mod's kinds for one release.
ELEF_SHAPES = [
    {"id": "half-left", "name": "Half block, left", "kind": "solid", "rects": [[0, 0, 8, 16]], "default_code": 17},
    {"id": "half-right", "name": "Half block, right", "kind": "solid", "rects": [[8, 0, 16, 16]], "default_code": 18},
    {"id": "quarter-top-left", "name": "Quarter block, top left", "kind": "solid", "rects": [[0, 0, 8, 8]],
     "default_code": 19},
    {"id": "quarter-top-right", "name": "Quarter block, top right", "kind": "solid", "rects": [[8, 0, 16, 8]],
     "default_code": 20},
    {"id": "quarter-bottom-left", "name": "Quarter block, bottom left", "kind": "solid", "rects": [[0, 8, 8, 16]],
     "default_code": 21},
    {"id": "quarter-bottom-right", "name": "Quarter block, bottom right", "kind": "solid", "rects": [[8, 8, 16, 16]],
     "default_code": 22},
    {"id": "oneway-wall-right", "name": "One-way wall, stops going right", "kind": "oneway-wall-right",
     "rects": [[0, 0, 16, 16]]},
    {"id": "oneway-wall-left", "name": "One-way wall, stops going left", "kind": "oneway-wall-left",
     "rects": [[0, 0, 16, 16]]},
    {"id": "oneway-ceiling", "name": "One-way ceiling (solid from below only)", "kind": "oneway-ceiling",
     "rects": [[0, 0, 16, 16]]},
    {"id": "oneway-floor", "name": "One-way floor (jump up through, no dropping down)", "kind": "oneway-floor",
     "rects": [[0, 0, 16, 16]]},
    # (water + hazard, OpenHoD only: WATER_HAZARD_FEATURE; the Mod Loader refuses a start that uses them on other games)
    {"id": "water-hazard", "name": "Water hazard (hurts in water; OpenHoD only)", "kind": "hazard", "water": True,
     "rects": [[0, 0, 16, 16]]},
    {"id": "water-hazard-bottom", "name": "Water hazard, bottom half (spikes under water; OpenHoD only)",
     "kind": "hazard", "water": True, "rects": [[0, 8, 16, 16]]},
] + [{"id": "player-only-%02x" % c, "kind": KIND_PLAYER, "alias": c, "name": "Player-only %s%s" % (
    "ledge" if c in (0x01, 0x09) else "stairs %s, %s%s" % (
        {1: "45°", 2: "over 2 cells", 3: "over 4 cells"}[c >> 6], "rising right" if c & 4 else "falling right",
        "" if c >> 6 == 1 else ", piece %d from the top" % (((c >> 4) & 3) // (2 if c >> 6 == 2 else 1) + 1)),
    " (water)" if c & 8 else "")} for c in ALIAS_CODES]   # (the Slope line's "player only" stairs: the editor hides them)
ELEF_TAGS = [
    {"gimmick": "warpMirror", "tag": "HIDE", "draw": False},
    {"gimmick": "warpMirror", "tag": "AUTO", "draw": False, "activation": "touch"},
    {"gimmick": "warpMirror", "tag": "DOOR", "draw": False, "prompt_text": 0x000C001C},   # ("Enter": group 12 line 28)
    {"gimmick": "warpMirror", "tag": "SWON", "activation": "switched"},   # (off until switched on: ENEMY_GATES.md)
]

VECTORS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tests", "collision_shape_vectors.json")
VECTORS_V2 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tests", "collision_shape_vectors_v2.json")


class KindsError(ValueError):
    pass


def _int(v, what, lo, hi):
    if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
        raise KindsError("%s: a whole number %d-%d" % (what, lo, hi))
    return v


# ---------------------------------------------------------------- collision shapes: bodies
def rects_mask(rects, what="rects", most=MAX_RECTS):
    """[[x0, y0, x1, y1]] (cell pixels, ends exclusive) -> 256 ints 0/1, index y * 16 + x."""
    if not isinstance(rects, list) or not 1 <= len(rects) <= most:
        raise KindsError("%s: a list of 1 to %d [x0, y0, x1, y1]" % (what, most))
    m = [0] * 256
    for i, r in enumerate(rects):
        w = "%s[%d]" % (what, i)
        if not isinstance(r, list) or len(r) != 4:
            raise KindsError("%s: [x0, y0, x1, y1]" % w)
        x0, y0, x1, y1 = (_int(v, w, 0, 16) for v in r)
        if x0 >= x1 or y0 >= y1:
            raise KindsError("%s: x0 < x1 and y0 < y1 (ends exclusive)" % w)
        for y in range(y0, y1):
            for x in range(x0, x1):
                m[y * 16 + x] = 1
    return m


def picture_mask(lines, what="mask"):
    """16 strings of 16 '#' (body) / '.' (open) -> 256 ints 0/1."""
    if not isinstance(lines, list) or len(lines) != 16:
        raise KindsError("%s: 16 strings of 16 characters, # body and . open" % what)
    m = []
    for y, s in enumerate(lines):
        if not isinstance(s, str) or len(s) != 16 or set(s) - {"#", "."}:
            raise KindsError("%s[%d]: 16 characters, # body and . open" % (what, y))
        m.extend(1 if c == "#" else 0 for c in s)
    return m


def mask_hex(mask):
    """256 ints 0/1 -> 64 hex digits (16 rows x 4, row 0 first, bit 15 = x 0): the kind file's and the vectors' form."""
    return "".join("%04x" % sum(mask[y * 16 + x] << (15 - x) for x in range(16)) for y in range(16))


def hex_mask(h):
    if not isinstance(h, str) or not re.match(r"^[0-9a-fA-F]{64}\Z", h):
        raise KindsError("a mask is 64 hex digits")
    return [(int(h[y * 4:y * 4 + 4], 16) >> (15 - x)) & 1 for y in range(16) for x in range(16)]


def mask_picture(mask):
    return ["".join("#" if mask[y * 16 + x] else "." for x in range(16)) for y in range(16)]


def column_profile(mask, x):
    """A body column's v1 profile: "E" empty, "F" full, "T" rows 0-7, "B" rows 8-15, or None (anything else)."""
    col = tuple(mask[y * 16 + x] for y in range(16))
    return {(0,) * 16: "E", (1,) * 16: "F", (1,) * 8 + (0,) * 8: "T", (0,) * 8 + (1,) * 8: "B"}.get(col)


# v2, free heights (plan K10; COLLISION_SHAPES.md §7): the probes answer any body exactly; every other caller of the
# cell read gets the stand-in of the column's QUANTISED profile: a half (rows 0-7, rows 8-15) counts as body when at
# least HALF_MIN of its 8 rows are. A body is allowed when, in every column, each body row lies within V2_TOLERANCE rows
# of a quantised row and the other way round (so the code readers' view is within 4 px of the probes'), and the
# quantised profiles change only at column 8, as v1's do. For a v1 body the quantised profile is its exact profile.
HALF_MIN = 4
V2_TOLERANCE = 4
PROFILE_ROWS = {"E": (), "F": tuple(range(16)), "T": tuple(range(8)), "B": tuple(range(8, 16))}


def quantised_profile(mask, x):
    """The column's profile as the stand-ins see it (v2): "E", "F", "T" or "B" by the HALF_MIN rule."""
    top = sum(mask[y * 16 + x] for y in range(8)) >= HALF_MIN
    bottom = sum(mask[y * 16 + x] for y in range(8, 16)) >= HALF_MIN
    return "F" if top and bottom else "T" if top else "B" if bottom else "E"


def column_offset(mask, x, prof):
    """The largest distance in rows between a body row of column x and the nearest row of profile prof, or the other
    way round (16 when one of them is empty and the other is not; 0 when both are)."""
    body = [y for y in range(16) if mask[y * 16 + x]]
    rows = PROFILE_ROWS[prof]
    if not body or not rows:
        return 16 if body or rows else 0
    return max(max(min(abs(a - b) for b in rows) for a in body), max(min(abs(a - b) for a in body) for b in rows))


# The stand-in table (§8.4; spec v0.28 B): (kind, water) -> profile -> (code at rows < 8, code at rows >= 8). The solid
# column is today's cell_standin for the six blocks (tested in game 2026-11-22): T is 0x03 in all rows, B 0x33 below.
# (The proxy gives T's open rows under the body the empty code instead, to every caller but the player's walk check:
# collshapes.h cell(), B-editor-floating-quarter 2026-12-08. These tables stay the walk check's.)
STANDINS = {
    ("solid", False): {"E": (0x00, 0x00), "F": (0x03, 0x03), "T": (0x03, 0x03), "B": (0x00, 0x33)},
    ("solid", True): {"E": (0x08, 0x08), "F": (0x0B, 0x0B), "T": (0x0B, 0x0B), "B": (0x08, 0x3B)},
    ("platform", False): {"E": (0x00, 0x00), "F": (0x01, 0x01), "T": (0x21, 0x21), "B": (0x00, 0x31)},
    ("platform", True): {"E": (0x08, 0x08), "F": (0x09, 0x09), "T": (0x29, 0x29), "B": (0x08, 0x39)},
    ("hazard-platform", False): {"E": (0x00, 0x00), "F": (0x05, 0x05), "T": (0x05, 0x00)},   # (no B: refused)
    ("hazard", False): {"E": (0x00, 0x00), "F": (0x04, 0x04), "T": (0x04, 0x00), "B": (0x00, 0x04)},
    # (water + hazard, OpenHoD only: WATER_HAZARD_FEATURE. The water codes, 0x0C on the body (read as 0x08): every caller
    # sees water there; the fork's hazard check alone reads the dry hazard's codes, so the body hurts in water)
    ("hazard", True): {"E": (0x08, 0x08), "F": (0x0C, 0x0C), "T": (0x0C, 0x08), "B": (0x08, 0x0C)},
    **{(k, False): {"E": (0x00, 0x00), "F": (0x00, 0x00), "T": (0x00, 0x00), "B": (0x00, 0x00)} for k in KINDS_ONEWAY},
    ("oneway-floor", False): {"E": (0x00, 0x00), "F": (0x01, 0x01), "T": (0x21, 0x21), "B": (0x00, 0x31)},   # (a platform's)
}


def body_version(mask):
    """1 when every column is a v1 profile (E/F/T/B), else 2 (free heights)."""
    return 1 if all(column_profile(mask, x) for x in range(16)) else 2


def check_body(mask, kind, water, what):
    """The v1 and v2 body rules (spec v0.28 E, plan §9.3; v2: COLLISION_SHAPES.md §7). -> the 16 column profiles the
    stand-ins use (exact for v1, quantised for v2). Raises KindsError naming the shape and the rule."""
    if not any(mask):
        raise KindsError("%s: the body is empty" % what)
    if all(mask) and kind not in KINDS_ONEWAY and not (kind == "hazard" and water):   # (a one-way or water + hazard
        # whole cell has no stock code)
        raise KindsError("%s: the body is the whole cell (use the game's own codes for a full cell)" % what)
    profiles = []
    for x in range(16):
        p = quantised_profile(mask, x)
        if column_offset(mask, x, p) > V2_TOLERANCE:
            raise KindsError("%s: column %d is more than %d rows from the cell's halves (other game code sees each "
                             "column by halves, a half counting as body when %d or more of its 8 rows are: every body "
                             "row must be within %d rows of such a half and the other way round; free heights, v2)"
                             % (what, x, V2_TOLERANCE, HALF_MIN, V2_TOLERANCE))
        profiles.append(p)
    for g in (0, 8):
        if len(set(profiles[g:g + 8])) != 1:
            raise KindsError("%s: columns %d-%d differ by halves (bodies change halves only at column 8; 1-px "
                             "columns come with v1b)" % (what, g, g + 7))
    if water and kind not in KINDS_WATER:
        raise KindsError("%s: water only with solid, platform or hazard" % what)
    if kind == "hazard-platform" and "B" in profiles:
        raise KindsError("%s: a hazard-platform body starts at row 0 (the game has no hazard ledge at row 8)" % what)
    return profiles


def shape_tables(shape):
    """Per shape (§8.7): {"mode", "top", "bottom", "left", "right", "standin"}, each 256 ints indexed y * 16 + x.
    mode 1 on a body pixel, else 0; top / bottom: the vertical run through the pixel (first row, exclusive end);
    left / right: the horizontal run (first column, exclusive end); all four 0 on open pixels. standin: the stock code
    every other caller sees at that point (§8.4): the column's quantised profile's code, except that open rows above
    the column's first body row take the empty code and body rows whose half reads empty take the other half's code
    (COLLISION_SHAPES.md §7.2, K10-G2: the ground-class check calls a full code ground whatever the floor probe says,
    and the walk check samples the row above the surface). v1 bodies: unchanged."""
    mask, kind, water = shape["mask"], shape["kind"], bool(shape.get("water"))
    t = {k: [0] * 256 for k in ("mode", "top", "bottom", "left", "right", "standin")}
    table = STANDINS[(kind, water)]
    empty = table["E"][0]
    for x in range(16):
        prof = quantised_profile(mask, x)
        lo, hi = table[prof]
        first = next((y for y in range(16) if mask[y * 16 + x]), 16)
        for y in range(16):
            i = y * 16 + x
            code = lo if y < 8 else hi
            if not mask[i] and y < first:
                code = empty
            elif mask[i] and code == empty:
                code = hi if y < 8 else lo
            t["standin"][i] = code
            if not mask[i]:
                continue
            t["mode"][i] = 1
            a = y
            while a > 0 and mask[(a - 1) * 16 + x]:
                a -= 1
            b = y
            while b < 16 and mask[b * 16 + x]:
                b += 1
            t["top"][i], t["bottom"][i] = a, b
            a = x
            while a > 0 and mask[y * 16 + a - 1]:
                a -= 1
            b = x
            while b < 16 and mask[y * 16 + b]:
                b += 1
            t["left"][i], t["right"][i] = a, b
    return t


def pure_heights(pure):
    """{pure id: kind} of a behaviour block's "pure" list as written (entries that aren't {id, kind} are skipped: the
    behaviour parse refuses them)."""
    out = {}
    for p in pure if isinstance(pure, list) else ():
        if isinstance(p, dict) and isinstance(p.get("id"), str) and isinstance(p.get("kind"), str):
            out[p["id"]] = p["kind"]
    return out


def parse_shape(e, what, pure=None):
    """pure: {pure id: kind} of the block (pure_heights), for "height"."""
    if not isinstance(e, dict):
        raise KindsError("%s: {id, name, kind, rects or mask or height, water, default_code}" % what)
    extra = sorted(set(e) - SHAPE_KEYS)
    if extra:
        raise KindsError("%s: unknown key %s" % (what, extra[0]))
    sid = e.get("id")
    if not isinstance(sid, str) or not SHAPE_ID_RE.match(sid):
        raise KindsError("%s.id: lower-case letters, digits and - (up to 40, not starting with -)" % what)
    w = "collision shape %s" % sid
    if "slopes" in e:
        raise KindsError("%s: slopes come with v3 (reserved)" % w)
    name = e.get("name", "")
    if not isinstance(name, str) or len(name) > MAX_NAME or any(ord(c) < 32 for c in name):
        raise KindsError("%s: name is text of up to %d characters" % (w, MAX_NAME))
    kind = e.get("kind")
    if kind in KINDS_LATER:
        raise KindsError("%s: kind %s comes with %s" % (w, kind, KINDS_LATER[kind]))
    if kind not in KINDS and kind != KIND_PLAYER:
        raise KindsError("%s: kind is one of %s" % (w, ", ".join(KINDS + (KIND_PLAYER,))))
    dc = e.get("default_code")
    if dc is not None and (isinstance(dc, bool) or dc not in DEFAULT_CODES):
        raise KindsError("%s: default_code is one of 0x11-0x1F (17-31; only for levels made before shapes had ids)" % w)
    if (kind == KIND_PLAYER) != ("alias" in e):
        raise KindsError("%s: alias goes with kind %s (and it needs one)" % (w, KIND_PLAYER))
    if kind == KIND_PLAYER:   # (no body: the proxy gives the player the stock code, enemies air)
        a = e["alias"]
        if set(e) & {"rects", "mask", "height", "water"}:
            raise KindsError("%s: a player-only shape has an alias code only (no rects, mask, height or water)" % w)
        if isinstance(a, bool) or a not in ALIAS_CODES:
            raise KindsError("%s: alias is a stock one-way floor code (0x01, 0x09 or a floor slope piece without the "
                             "wall bit)" % w)
        return {"id": sid, "name": name or sid, "kind": kind, "water": False, "mask": None, "profiles": "",   # (the code
                # carries water: the file line says 0, as the proxy wants)
                "version": 4, "default_code": dc, "pure": None, "alias": a}
    if ("rects" in e) + ("mask" in e) + ("height" in e) != 1:
        raise KindsError("%s: rects, mask or height (one of them)" % w)
    water = e.get("water", False)
    if not isinstance(water, bool):
        raise KindsError("%s: water is true or false" % w)
    hp = e.get("height")
    if "height" in e:   # (made at the start by the mod's cell_height function: the proxy applies the body rules)
        if not isinstance(hp, str) or (pure or {}).get(hp) != PURE_KIND:
            raise KindsError("%s.height: the id of one of the block's pure functions of kind %s" % (w, PURE_KIND))
        if water and kind not in KINDS_WATER:
            raise KindsError("%s: water only with solid, platform or hazard" % w)
        if kind in KINDS_ONEWAY:
            raise KindsError("%s: a one-way kind takes rects or mask, not height" % w)
        mask, profiles = None, []
    else:
        mask = rects_mask(e["rects"], w + " rects") if "rects" in e else picture_mask(e["mask"], w + " mask")
        profiles = check_body(mask, kind, water, w)
    return {"id": sid, "name": name or sid, "kind": kind, "water": water, "mask": mask, "profiles": "".join(profiles),
            "version": 4 if kind in KINDS_ONEWAY else 3 if mask is None else body_version(mask), "default_code": dc,
            "pure": hp, "alias": None}


def parse_collision_shapes(v, pure=None):
    """A block's collision_shapes -> [{id, name, kind, water, mask (256 ints 0/1, y * 16 + x; None for a shape made by
    a cell_height function), profiles, version (1, 2, 3: made by a function, or 4: a one-way kind), default_code, pure (its pure id or
    None)}]. pure: {pure id: kind} of the block (pure_heights). Raises KindsError."""
    if not isinstance(v, list):   # (no count here: only the shapes the start's chapters use reach the game, whose own
        raise KindsError("behaviour.collision_shapes: a list of shapes")   # bounds are toolcaps "stage_shapes", "file_shapes")
    out, ids, codes = [], set(), {}
    for i, e in enumerate(v):
        s = parse_shape(e, "behaviour.collision_shapes[%d]" % i, pure)
        if s["id"] in ids:
            raise KindsError("collision shape %s: the id is used twice" % s["id"])
        ids.add(s["id"])
        if s["default_code"] is not None:
            if s["default_code"] in codes:
                raise KindsError("collision shapes %s and %s: both have default_code 0x%02X" % (
                    codes[s["default_code"]], s["id"], s["default_code"]))
            codes[s["default_code"]] = s["id"]
        out.append(s)
    return out


# ---------------------------------------------------------------- gimmick tags, menu icons
def tag_value(tag):
    """4 printable ASCII characters -> the u32 the game holds in params word 3 (big-endian)."""
    return int.from_bytes(tag.encode("ascii"), "big")


def parse_gimmick_tags(v, text_ok=None):
    """A block's gimmick_tags -> [{gimmick, tag, value, draw, activation, prompt_text}]. text_ok(tid) -> bool checks a
    prompt_text against the game's text (None: the range only). Raises KindsError."""
    if not isinstance(v, list):   # (no count here: the Mod Loader keeps to the game's, toolcaps "mirror_tags")
        raise KindsError("behaviour.gimmick_tags: a list of rows")
    out, seen = [], set()
    for i, e in enumerate(v):
        w = "behaviour.gimmick_tags[%d]" % i
        if not isinstance(e, dict) or set(e) - TAG_KEYS or not {"gimmick", "tag"} <= set(e):
            raise KindsError("%s: {gimmick, tag, draw, activation, prompt_text}" % w)
        if e["gimmick"] not in GIMMICKS:
            raise KindsError("%s.gimmick: one of %s" % (w, ", ".join(GIMMICKS)))
        tag = e["tag"]
        if not isinstance(tag, str) or len(tag) != 4 or any(not 0x20 <= ord(c) <= 0x7E for c in tag):
            raise KindsError("%s.tag: 4 printable ASCII characters" % w)
        w = "gimmick tag %s %s" % (e["gimmick"], tag)
        if (e["gimmick"], tag) in seen:
            raise KindsError("%s: listed twice" % w)
        seen.add((e["gimmick"], tag))
        draw = e.get("draw", True)
        if not isinstance(draw, bool):
            raise KindsError("%s: draw is true or false" % w)
        act = e.get("activation", "prompt")
        if act not in ACTIVATIONS:
            raise KindsError("%s: activation is prompt, touch or switched" % w)
        pt = e.get("prompt_text")
        if pt is not None:
            _int(pt, w + " prompt_text (group << 16 | line)", 1, 0xFFFFFFFF)
            if text_ok is not None and not text_ok(pt):
                raise KindsError("%s: prompt_text 0x%08X (group %d line %d) is not in the game's text" % (
                    w, pt, pt >> 16, pt & 0xFFFF))
        out.append({"gimmick": e["gimmick"], "tag": tag, "value": tag_value(tag), "draw": draw, "activation": act,
                    "prompt_text": pt or 0})
    return out


def parse_menu_icons(v):
    """A block's menu_icons -> [{slot, characters, frame, dim_frame}] (frame: a number, or "<values id>/<value key>"
    resolved at the start from the mod's recipe values: frame_refs, resolve_frames, audit A9). Raises KindsError."""
    if not isinstance(v, list) or len(v) > MAX_ICONS:
        raise KindsError("behaviour.menu_icons: a list of up to %d rows" % MAX_ICONS)
    out, seen = [], set()
    for i, e in enumerate(v):
        w = "behaviour.menu_icons[%d]" % i
        if not isinstance(e, dict) or set(e) != ICON_KEYS:
            raise KindsError("%s: {slot, characters, frame, dim_frame}" % w)
        if e["slot"] not in SLOTS:
            raise KindsError("%s.slot: one of %s" % (w, ", ".join(SLOTS)))
        ch = e["characters"]
        if not isinstance(ch, list) or not 1 <= len(ch) <= 5 or len(set(map(repr, ch))) != len(ch):
            raise KindsError("%s.characters: 1 to 5 character numbers, each once" % w)
        for c in ch:
            if isinstance(c, dict):   # (a character reference, {"character": uuid[, "as": "id"][, "name"]}: one of the
                if not isinstance(c.get("character"), str) or c.get("as", "id") != "id" or \
                        set(c) - {"character", "as", "name"}:   # mod's own, its id at each start: resolve_characters)
                    raise KindsError("%s.characters: a character number or {\"character\": its UUID, \"as\": \"id\"}"
                                     % w)
                continue
            if c == 1:
                raise KindsError("%s.characters: 1 (Soma) has no card icon slot" % w)
            if isinstance(c, bool) or c not in ICON_CHARACTERS:
                raise KindsError("%s.characters: from %s" % (w, ", ".join(map(str, ICON_CHARACTERS))))
            if (e["slot"], c) in seen:
                raise KindsError("%s: character %d's %s icon is listed twice" % (w, c, e["slot"]))
            seen.add((e["slot"], c))
        fr = {}
        for k in ("frame", "dim_frame"):
            f = e[k]
            if isinstance(f, str):
                if not FRAME_REF_RE.match(f):
                    raise KindsError("%s.%s: a frame number or \"<overlay id>/<value key>\"" % (w, k))
            else:
                _int(f, "%s.%s" % (w, k), 0, 0xFFFF)
            fr[k] = f
        out.append({"slot": e["slot"], "characters": list(ch), "frame": fr["frame"], "dim_frame": fr["dim_frame"]})
    return out


def parse_menu_labels(v):
    """A block's menu_labels -> [{slot, characters, text}] (characters: numbers from ICON_CHARACTERS, or references
    resolved at the start: resolve_characters). Raises KindsError."""
    if not isinstance(v, list) or len(v) > MAX_LABELS:
        raise KindsError("behaviour.menu_labels: a list of up to %d rows" % MAX_LABELS)
    out, seen = [], set()
    for i, e in enumerate(v):
        w = "behaviour.menu_labels[%d]" % i
        if not isinstance(e, dict) or set(e) != LABEL_KEYS:
            raise KindsError("%s: {slot, characters, text}" % w)
        if e["slot"] not in LABEL_SLOTS:
            raise KindsError("%s.slot: one of %s" % (w, ", ".join(LABEL_SLOTS)))
        t = e["text"]
        if not isinstance(t, str) or not 1 <= len(t) <= MAX_LABEL_TEXT or t != t.strip(" ") or \
                any(not 0x20 <= ord(ch) <= 0x7E for ch in t):
            raise KindsError("%s.text: 1-%d characters, printable ASCII, no space at either end" % (w, MAX_LABEL_TEXT))
        ch = e["characters"]
        if not isinstance(ch, list) or not 1 <= len(ch) <= 5 or len(set(map(repr, ch))) != len(ch):
            raise KindsError("%s.characters: 1 to 5 character numbers, each once" % w)
        for c in ch:
            if isinstance(c, dict):
                if not isinstance(c.get("character"), str) or c.get("as", "id") != "id" or \
                        set(c) - {"character", "as", "name"}:
                    raise KindsError("%s.characters: a character number or {\"character\": its UUID, \"as\": \"id\"}"
                                     % w)
                continue
            if c == 1:
                raise KindsError("%s.characters: 1 (Soma) keeps the game's headers" % w)
            if isinstance(c, bool) or c not in ICON_CHARACTERS:
                raise KindsError("%s.characters: from %s" % (w, ", ".join(map(str, ICON_CHARACTERS))))
            if (e["slot"], c) in seen:
                raise KindsError("%s: character %d's %s label is listed twice" % (w, c, e["slot"]))
            seen.add((e["slot"], c))
        out.append({"slot": e["slot"], "characters": list(ch), "text": t})
    return out


def frame_refs(rows):
    """{values id: {value keys}} the menu_icons rows' frames name ("<values id>/<value key>": the computed settings a
    resource recipe's values output gives, hodmod.COMPUTED_SETTINGS, e.g. "card-icon/card_frame")."""
    out = {}
    for ic in rows or []:
        for k in ("frame", "dim_frame"):
            if isinstance(ic[k], str):
                fid, key = ic[k].split("/", 1)
                out.setdefault(fid, set()).add(key)
    return out


def _own_uuid(c, own, what):
    """A row's character on a start without seats: the UUID of one of the mod's own characters (own: their UUIDs), or an
    official character's number. KindsError for a seat number (no seats: it names nobody) and for any other character."""
    if not isinstance(c, dict):
        if c in SEAT_CHARACTERS:
            raise KindsError("%s: %d is a seat number, which OpenHoD characters don't have: name the mod's own character "
                             "by its UUID, {\"character\": UUID, \"as\": \"id\"}" % (what, c))
        return c
    u = identity.parse(c["character"]) if identity.is_uuid(c.get("character")) else None
    if u is None or u not in own:
        raise KindsError("%s: the character %s is not one this mod declares" % (
            what, c.get("name") or (identity.short(u) if u else c.get("character"))))
    return u


def header_rows(mod):
    """The menu_labels rows of a format 2 mod's "slot_names" (hodmod2.Mod): each character by its UUID, "text" the English
    header; "key": the text key of one only a build with HEADERS_FEATURE shows (hodmod2.plain_header), with "plain": whether
    its English text alone can stand in for it elsewhere."""
    from . import hodmod2
    out = []
    for c in mod.characters + mod.character_changes:
        own = isinstance(c, hodmod2.Character)
        for slot, t in c.slot_names.items():
            row = {"slot": HEADER_SLOTS.get(slot, slot), "at": hodmod2.SLOTS.index(slot),
                   "characters": [c.uuid if own else c.character.uuid], "text": t.langs["en"]}
            if not hodmod2.plain_header(slot, t):
                row.update(key=hodmod2.header_key(c.id if own else "game-" + c.character.name, slot),
                           plain=hodmod2.plain_header(slot, hodmod2.Text({"en": t.langs["en"]})))
            out.append(row)
    return out


def old_headers(rows):
    """(header_rows' rows as a build without HEADERS_FEATURE shows them, [the texts it can't show])."""
    return [{k: v for k, v in r.items() if k != "key"} for r in rows if "key" not in r or r["plain"]], \
        [r["text"] for r in rows if "key" in r and not r["plain"]]


def last_headers(mods):
    """Take out of mods ([(mod id, UUID, title, kinds)], changed) the headers of a game character's slot that a format 2 mod
    lower in the list gives too: the lower one is shown, as with "slot_icons" (sloticons.shown). -> [(title, text)]."""
    last = {}
    for n, (_m, _u, _t, k) in enumerate(mods):
        for r in k.get("menu_labels") or []:
            if "at" in r:
                last.update(((r["slot"], c), n) for c in r["characters"])
    gone = []
    for n, (mid, uuid, title, k) in enumerate(mods):
        rows = []
        for r in k.get("menu_labels") or []:
            if "at" in r and any(last[(r["slot"], c)] != n for c in r["characters"]):
                gone.append((title, r["text"]))
            else:
                rows.append(r)
        if rows != (k.get("menu_labels") or []):
            mods[n] = (mid, uuid, title, dict(k, menu_labels=rows))
    return gone


def drop_numbered_icons(mods, key="menu_icons"):
    """Take out of mods ([(mod id, UUID, title, kinds)], changed) the characters of `key`'s rows (menu_icons, menu_labels) written
    as a number (format 1) whose slot another row gives by the character's UUID (format 2): the engine would show the first it
    reads. -> [(title, number, slot)] of those taken out."""
    from . import gamenames
    named = {(ic["slot"], c) for _m, _u, _t, k in mods for ic in k.get(key) or [] for c in ic["characters"]
             if isinstance(c, str)}
    number = {g.number: g.uuid for g in gamenames.names()["character"].values()} if named else {}
    gone = []
    for n, (mid, uuid, title, k) in enumerate(mods):
        rows = []
        for ic in k.get(key) or []:
            out = [c for c in ic["characters"] if isinstance(c, int) and (ic["slot"], number.get(c)) in named]
            gone += [(title, c, ic["slot"]) for c in out]
            left = [c for c in ic["characters"] if c not in out]
            if left:
                rows.append(dict(ic, characters=left))
        if rows != (k.get(key) or []):
            mods[n] = (mid, uuid, title, dict(k, **{key: rows}))
    return gone


def resolve_characters(rows, resolve, what="behaviour.menu_icons", own=None):
    """The menu_icons / menu_labels rows with every character reference replaced by its id on this start:
    resolve(ref, what) -> id (hodmod's check). own: on an OpenHoD start without seats, the UUIDs of the mod's own
    characters; the references then become UUIDs (_own_uuid), never numbers. A seat outside ICON_CHARACTERS, or a
    character listed twice for one slot, raises KindsError."""
    out, seen = [], set()
    for i, ic in enumerate(rows or []):
        w = "%s[%d].characters" % (what, i)
        if own is not None:
            ch = [_own_uuid(c, own, w) for c in ic["characters"]]
            for c in ch:
                if (ic["slot"], c) in seen:
                    raise KindsError("%s: one character's %s slot is listed twice" % (w, ic["slot"]))
                seen.add((ic["slot"], c))
            out.append(dict(ic, characters=ch))
            continue
        ch = [resolve(dict(c, **{"as": "id"}), w) if isinstance(c, dict) else c for c in ic["characters"]]
        if any(isinstance(c, bool) or c not in ICON_CHARACTERS for c in ch) or len(set(ch)) != len(ch):
            raise KindsError("%s: ids %s on this start (from %s, each once)" % (
                w, ch, ", ".join(map(str, ICON_CHARACTERS))))
        out.append(dict(ic, characters=ch))
    return out


def without_uuid_rows(k):
    """(a mod's kinds without the menu_icons / menu_labels characters named by UUID, how many were left out): for a build
    that can't read them (UUID_ROWS). A row or kind with nothing left goes."""
    out, gone = dict(k), 0
    for key in ("menu_icons", "menu_labels"):
        rows = []
        for r in k.get(key) or []:
            ch = [c for c in r["characters"] if not isinstance(c, str)]
            gone += len(r["characters"]) - len(ch)
            if ch:
                rows.append(dict(r, characters=ch))
        if key in out:
            out[key] = rows
            if not rows:
                del out[key]
    return out, gone


def resolve_frames(rows, values, who="a mod"):
    """The menu_icons rows with every named frame replaced by its number: values {values id: {key: number}} (the mod's
    plan["feature_values"]). Raises KindsError for one the mod's runs gave no number for."""
    out = []
    for ic in rows or []:
        ic = dict(ic)
        for k in ("frame", "dim_frame"):
            if isinstance(ic[k], str):
                fid, key = ic[k].split("/", 1)
                v = (values or {}).get(fid, {}).get(key)
                if isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= 0xFFFF:
                    raise KindsError("%s: menu_icons %s %s: its files give no number for %s" % (who, ic["slot"], k, ic[k]))
                ic[k] = v
        out.append(ic)
    return out


def parse_block(b, text_ok=None):
    """The kind keys of a behaviour block -> {key: parsed rows} for the keys it has ({} with none). Raises KindsError."""
    out = {}
    if "collision_shapes" in b:
        out["collision_shapes"] = parse_collision_shapes(b["collision_shapes"], pure_heights(b.get("pure")))
    if "gimmick_tags" in b:
        out["gimmick_tags"] = parse_gimmick_tags(b["gimmick_tags"], text_ok)
    if "menu_icons" in b:
        out["menu_icons"] = parse_menu_icons(b["menu_icons"])
    if "menu_labels" in b:
        out["menu_labels"] = parse_menu_labels(b["menu_labels"])
    return {k: v for k, v in out.items() if v}


def legacy_block():
    """Enhanced Level Editor Features' kinds (ELEF_SHAPES, ELEF_TAGS) parsed: what a manifest that still names the
    features collision-shapes / hidden-warp runs as (one release)."""
    return parse_block({"collision_shapes": ELEF_SHAPES, "gimmick_tags": ELEF_TAGS})


# ---------------------------------------------------------------- format 2: the "levels" block
# (docs/research/OPENHOD_FORMAT2_STAGE_KEYS.md: the same rows as parse_block, with no number that picks a place)
LEVEL_KEYS = ("time_limit", "music_zones", "collision_shapes", "gimmick_tags")
LEVEL_SHAPE_KEYS = ("id", "name", "kind", "rects", "mask", "alias", "water")
MAX_LEVEL_RECTS = 256                # (a cell has 256 pixels: more rects must overlap)
PROMPT_KEY = "gimmick-tag.%08x"      # (the text key a tag's own prompt_text goes under in the mod's text keys)
NO_CODE = ("leave it out: a level names a shape by its mod and id, and the level's cells get their codes when it is "
           "built")
NO_PURE = "format 2 has no pure functions yet: draw the body with mask"


def prompt_key(tag):
    return PROMPT_KEY % tag_value(tag)


def _at(path, e):
    s = str(e)
    return KindsError(s if s.startswith(path) else "%s: %s" % (path, s))


def _plain_text(v, path):
    if isinstance(v, str) and v:
        return {"en": v}
    if isinstance(v, dict) and isinstance(v.get("en"), str) and all(isinstance(x, str) for x in v.values()):
        return dict(v)
    raise KindsError('%s: a text: a string, or {"en": ..., "de": ...} with en' % path)


def parse_levels(v, text=None, find_text=None):
    """A format 2 manifest's "levels" block -> (rows, keys). rows: as parse_block gives them ({"collision_shapes",
    "gimmick_tags"}, only those with rows), so everything after is shared with format 1; a tag whose prompt_text is a
    text has its text key (prompt_key) as its prompt_text, which the start turns into that key's id
    (modloader._kinds_tables). keys: {text key: the text}. text(v, path) checks a text and gives {lang: text};
    find_text(name) -> (group, line) of a game:text/ name or None (gamenames.find_text). Raises KindsError, the JSON
    path in front."""
    text = text or _plain_text
    if find_text is None:
        from . import gamenames
        find_text = gamenames.find_text
    if not isinstance(v, dict):
        raise KindsError("levels: an object")
    shapes, tags = v.get("collision_shapes", []), v.get("gimmick_tags", [])
    if not isinstance(shapes, list):
        raise KindsError("levels.collision_shapes: a list of shapes")
    if not isinstance(tags, list):
        raise KindsError("levels.gimmick_tags: a list of tags")
    rows, ids = [], set()
    for i, e in enumerate(shapes):
        p = "levels.collision_shapes[%d]" % i
        if not isinstance(e, dict):
            raise KindsError("%s: {id, name, kind, rects or mask or alias, water}" % p)
        if "height" in e:
            raise KindsError("%s.height: %s" % (p, NO_PURE))
        if "default_code" in e:
            raise KindsError("%s.default_code: format 2 has no slot numbers; %s" % (p, NO_CODE))
        extra = sorted(set(e) - set(LEVEL_SHAPE_KEYS))
        if extra:
            import difflib
            near = difflib.get_close_matches(extra[0], LEVEL_SHAPE_KEYS, 1)
            raise KindsError("%s.%s: a shape has no such key%s (it takes %s)" % (
                p, extra[0], ": did you mean %s?" % near[0] if near else "", ", ".join(LEVEL_SHAPE_KEYS)))
        e1 = dict(e)
        if "alias" in e:
            if not isinstance(e["alias"], str) or not e["alias"].startswith(CELL_PREFIX):
                raise KindsError('%s.alias: "game:cell/<name>", the game\'s one-way floor or stairs piece the player reads '
                                 'there (hodtools names --kind cell)' % p)
            try:
                e1["alias"] = alias_code(e["alias"])
            except KindsError as x:
                raise _at(p + ".alias", x) from None
        if "rects" in e and "mask" not in e and e.get("kind") != KIND_PLAYER:   # (up to 256: as a picture, the same body)
            e1["mask"] = mask_picture(rects_mask(e1.pop("rects"), p + ".rects", MAX_LEVEL_RECTS))
        try:
            s = parse_shape(e1, p)
        except KindsError as x:
            raise _at(p, x) from None
        if s["id"] in ids:
            raise KindsError("%s.id: %r is used twice" % (p, s["id"]))
        ids.add(s["id"])
        rows.append(s)
    conv, own = [], {}
    for i, e in enumerate(tags):
        p = "levels.gimmick_tags[%d]" % i
        if isinstance(e, dict) and "prompt_text" in e:
            pt, e = e["prompt_text"], dict(e)
            if isinstance(pt, str) and pt.startswith(TEXT_PREFIX):
                at = find_text(pt[len(TEXT_PREFIX):])
                if at is None:
                    from . import gamenames
                    near = gamenames.near_text(pt[len(TEXT_PREFIX):])
                    raise KindsError("%s.prompt_text: %s is not a text of the game's%s (hodtools names --kind text)" % (
                        p, pt, ": did you mean %s?" % near[0] if near else ""))
                e["prompt_text"] = at[0] << 16 | at[1]
            elif isinstance(pt, (str, dict)):
                own[i] = text(pt, p + ".prompt_text")
                del e["prompt_text"]
            else:
                raise KindsError('%s.prompt_text: "game:text/<name>" (hodtools names --kind text) or the text itself' % p)
        conv.append(e)
    try:
        trows = parse_gimmick_tags(conv)
    except KindsError as x:
        raise KindsError(str(x).replace("behaviour.gimmick_tags", "levels.gimmick_tags")) from None
    keys = {}
    for i, t in own.items():
        trows[i]["prompt_text"] = prompt_key(trows[i]["tag"])
        keys[trows[i]["prompt_text"]] = t
    return {k: x for k, x in (("collision_shapes", rows), ("gimmick_tags", trows)) if x}, keys


def level_features(v, rows, keys=None):
    """The OpenHoD features (stamp names) a format 2 "levels" block needs: v as written, rows and keys parse_levels'."""
    out = set()
    if v.get("time_limit"):
        out.add("stage-time")          # (hodmod.FORK_STAGE_TIME)
    if v.get("music_zones"):
        out.add("music-zones")         # (musiczones.FORK_FEATURE)
    if rows:
        out.add("kinds")
    for s in rows.get("collision_shapes") or []:
        if s["version"] in (2, 4):
            out.add("kinds%d" % s["version"])
        if s["kind"] == "hazard" and s["water"]:
            out.add(WATER_HAZARD_FEATURE)
    if rows.get("gimmick_tags"):
        out.add(HUB_IDS["gimmick_tags"])
        if any(t["activation"] == "switched" for t in rows["gimmick_tags"]):
            out.add("gates")
    if keys:
        out.add("text-keys")           # (textkeys.FORK_FEATURE)
    return out


def shape_to_levels(e):
    """A format 1 collision_shapes entry -> its format 2 form: default_code left out (D5), an alias code by name (D6)."""
    out = {k: x for k, x in e.items() if k != "default_code"}
    if not isinstance(e.get("alias"), bool) and e.get("alias") in ALIAS_CODES:
        out["alias"] = CELL_PREFIX + alias_name(e["alias"])
    return out


def tag_to_levels(t):
    """A format 1 gimmick_tags entry -> (its format 2 form, None), or (the form without prompt_text, the number) when the
    game:text/ list has no name for its prompt_text (D9)."""
    from . import gamenames
    pt = t.get("prompt_text")
    if isinstance(pt, bool) or not isinstance(pt, int):
        return dict(t), None
    name = gamenames.text_name(pt >> 16, pt & 0xFFFF)
    if name is None:
        return {k: x for k, x in t.items() if k != "prompt_text"}, pt
    return dict(t, prompt_text=TEXT_PREFIX + name), None


def base_text_ok(game_data):
    """text_ok for parse_gimmick_tags from the game's own text table (data/text/textres_en.txrc: group = its category,
    line = the string), or None when it can't be read (the range is checked only)."""
    from . import txrc
    try:
        with open(os.path.join(game_data, "data", "text", "textres_en.txrc"), "rb") as f:
            cats = txrc.read(f.read())[1][0]
    except (OSError, ValueError, IndexError, TypeError):
        return None
    return lambda tid: (tid >> 16) < len(cats) and (tid & 0xFFFF) < len(cats[tid >> 16])


# ---------------------------------------------------------------- catalogue (the Level Editor's picker)
def catalogue(mods):
    """mods: [(mod id, mod UUID, title, behaviour block as written)] -> [{mod_id, mod_uuid, title, shapes: parsed}]
    for the mods with collision shapes (a mod whose shapes fail is left out: the Mod Loader shows why). A format 2 mod
    gives its "levels" block instead, marked {"levels": block} (parse_levels)."""
    out = []
    for mid, uuid, title, b in mods:
        try:
            if isinstance(b, dict) and "levels" in b:
                shapes = parse_levels({"collision_shapes": (b["levels"] or {}).get("collision_shapes") or []},
                                      find_text=lambda _n: None)[0].get("collision_shapes") or []
            else:
                shapes = parse_collision_shapes((b or {}).get("collision_shapes") or [], pure_heights((b or {}).get("pure")))
        except KindsError:
            continue
        if shapes:
            out.append({"mod_id": mid, "mod_uuid": str(uuid).lower(), "title": title, "shapes": shapes})
    return out


# ---------------------------------------------------------------- a level's shape table
UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\Z")


def check_stage_table(entries, what="collision_shapes", max_shapes=MAX_STAGE_SHAPES):
    """A stage's shape table [{room, code, mod (UUID), shape}] (project, .hodchapter, installed mod.json) -> the
    cleaned list sorted by (room, code). max_shapes: distinct shapes it may hold (toolcaps "stage_shapes" for a level
    being built; MAX_STAGE_SHAPES_TABLES in the Mod Loader, which checks the game with stages_over). Raises KindsError."""
    if entries is None:
        return []
    if not isinstance(entries, list):
        raise KindsError("%s: a list of {room, code, mod, shape}" % what)
    out, seen, distinct = [], set(), set()
    for i, e in enumerate(entries):
        w = "%s[%d]" % (what, i)
        if not isinstance(e, dict) or set(e) != {"room", "code", "mod", "shape"}:
            raise KindsError("%s: {room, code, mod, shape}" % w)
        room = _int(e["room"], w + ".room", 0, MAX_ROOM)
        code = e["code"]
        if isinstance(code, bool) or code not in ALLOC_CODES:
            raise KindsError("%s.code: one of 0x%02X-0x%02X" % (w, min(ALLOC_CODES), max(ALLOC_CODES)))
        mod = e["mod"].lower() if isinstance(e["mod"], str) else None
        if not mod or not UUID_RE.match(mod):
            raise KindsError("%s.mod: the mod's UUID" % w)
        if not isinstance(e["shape"], str) or not SHAPE_ID_RE.match(e["shape"]):
            raise KindsError("%s.shape: a shape id" % w)
        if (room, code) in seen:
            raise KindsError("%s: room %d code 0x%02X is listed twice" % (w, room, code))
        seen.add((room, code))
        distinct.add((mod, e["shape"]))
        out.append({"room": room, "code": code, "mod": mod, "shape": e["shape"]})
    if len(distinct) > max_shapes:
        raise KindsError("%s: %d different shapes (at most %d in one stage)" % (what, len(distinct), max_shapes))
    return sorted(out, key=lambda e: (e["room"], e["code"]))


def check_cell_table(v, what="collision_cells", max_shapes=MAX_STAGE_SHAPES_TABLES):
    """A stage's per-cell shapes {"w", "h", "cells": [[cx, cy, mod (UUID), shape]]} (a .hodchapter's or installed
    mod.json's collision_cells) -> the cleaned dict with cells sorted by (cy, cx), or None for none. Raises KindsError."""
    if v is None:
        return None
    if not isinstance(v, dict) or set(v) != {"w", "h", "cells"} or not isinstance(v["cells"], list):
        raise KindsError("%s: {w, h, cells: [[x, y, mod, shape]]}" % what)
    w = _int(v["w"], what + ".w", 1, MAX_GRID_SIDE)
    h = _int(v["h"], what + ".h", 1, MAX_GRID_SIDE)
    if w * h > MAX_GRID_CELLS:
        raise KindsError("%s: %d x %d cells (at most %d)" % (what, w, h, MAX_GRID_CELLS))
    out, seen, distinct = [], set(), set()
    for i, e in enumerate(v["cells"]):
        ww = "%s.cells[%d]" % (what, i)
        if not isinstance(e, list) or len(e) != 4:
            raise KindsError("%s: [x, y, mod, shape]" % ww)
        cx, cy = _int(e[0], ww + " x", 0, w - 1), _int(e[1], ww + " y", 0, h - 1)
        mod = e[2].lower() if isinstance(e[2], str) else None
        if not mod or not UUID_RE.match(mod):
            raise KindsError("%s: the mod's UUID" % ww)
        if not isinstance(e[3], str) or not SHAPE_ID_RE.match(e[3]):
            raise KindsError("%s: a shape id" % ww)
        if (cx, cy) in seen:
            raise KindsError("%s: cell %d, %d is listed twice" % (ww, cx, cy))
        seen.add((cx, cy))
        distinct.add((mod, e[3]))
        out.append([cx, cy, mod, e[3]])
    if len(distinct) > max_shapes:
        raise KindsError("%s: %d different shapes (at most %d in one stage)" % (what, len(distinct), max_shapes))
    return {"w": w, "h": h, "cells": sorted(out, key=lambda e: (e[1], e[0]))} if out else None


def stage_keys(t):
    """Every (mod UUID, shape id) a stage_tables() entry uses: its rows' and its grid's."""
    keys = {k for row in t["rows"] for k in row.values()}
    if t.get("grid"):
        keys.update(t["grid"]["cells"].values())
    return keys


def stages_with_cells(tables):
    """The stage names whose tables have per-cell shapes (OpenHoD only: CELL_SHAPES_FEATURE), sorted."""
    return sorted(st for st in tables if tables[st].get("grid"))


def legacy_defaults(shapes):
    """{code: shape id} of a mod's default_codes (legacy levels)."""
    return {s["default_code"]: s["id"] for s in shapes if s.get("default_code") is not None}


# Enhanced Level Editor Features' six blocks by shape id -> the legacy code a level made before shape tables holds for
# it (format 8, cells 0x11-0x16 and no table: build_package.LEGACY_SHAPES). Format 2 has no default_code (D5): merge
# gives that mod these codes when its shapes carry none.
LEGACY_DEFAULTS = {s["id"]: s["default_code"] for s in ELEF_SHAPES if s.get("default_code") is not None}


def legacy_uuid():
    from . import levelrefs   # (Enhanced Level Editor Features' UUID; levelrefs imports more than kinds needs at load)
    return levelrefs.ELEF_UUID


# ---------------------------------------------------------------- merging the start's mods
def merge(mods):
    """mods: [(mod id, mod UUID, title, kinds parse_block result)] in load order -> {"shapes": {(uuid, shape id):
    shape + mod_id/title}, "defaults": {mod id: {code: (uuid, shape id)}}, "gimmick_tags": [row + mod_id],
    "menu_icons": [{slot, character, frame, dim_frame, mod_id}], "menu_labels": [{slot, character, text, mod_id}]}.
    Identical tag / icon / label rows of two mods are kept once; different ones, or one default_code from two mods,
    raise KindsError naming both mods."""
    shapes, defaults, code_by = {}, {}, {}
    tags, tag_by = {}, {}
    icons, icon_by = {}, {}
    labels, label_by = {}, {}
    for mid, uuid, title, k in mods:
        uuid = str(uuid).lower()
        own = k.get("collision_shapes") or []
        codes = [(s.get("default_code"), s) for s in own]
        if not any(dc is not None for dc, _s in codes) and uuid == legacy_uuid():   # (format 2 Enhanced Level Editor
            # Features: no default_code, the six blocks keep the legacy codes 0x11-0x16, OPENHOD_FORMAT2_STAGE_KEYS.md D5)
            codes = [(LEGACY_DEFAULTS.get(s["id"]), s) for s in own]
        for dc, s in codes:
            shapes[(uuid, s["id"])] = dict(s, mod_id=mid, mod_uuid=uuid, title=title)
            if dc is not None:
                if dc in code_by and code_by[dc][0] != mid:
                    raise KindsError("%s and %s both give legacy code 0x%02X a collision shape (default_code): turn one "
                                     "of them off" % (code_by[dc][1], title, dc))
                code_by[dc] = (mid, title)
                defaults.setdefault(mid, {})[dc] = (uuid, s["id"])
        for t in k.get("gimmick_tags") or []:
            key = (t["gimmick"], t["tag"])
            row = {x: t[x] for x in ("draw", "activation", "prompt_text")}
            if key in tags and tags[key][0] != row:
                raise KindsError("%s and %s both tag %s %s with other options: turn one of them off" % (
                    tag_by[key], title, key[0], key[1]))
            if key not in tags:
                tags[key], tag_by[key] = (row, mid), title
        for ic in k.get("menu_icons") or []:
            for c in ic["characters"]:
                key = (ic["slot"], c)
                row = (ic["frame"], ic["dim_frame"])
                if key in icons and icons[key][0] != row:
                    raise KindsError("%s and %s both give character %s's %s slot an icon: turn one of them off" % (
                        icon_by[key], title, c, ic["slot"]))
                if key not in icons:
                    icons[key], icon_by[key] = (row, mid), title
        for lb in k.get("menu_labels") or []:
            for c in lb["characters"]:
                key = (lb["slot"], c)
                row = (lb["text"], lb["at"], lb["id"]) if "id" in lb else (lb["text"],)
                if key in labels and labels[key][0] != row:
                    raise KindsError("%s and %s both give character %s's %s list a header: turn one of them off" % (
                        label_by[key], title, c, lb["slot"]))
                if key not in labels:
                    labels[key], label_by[key] = (row, mid), title
    return {"shapes": shapes, "defaults": defaults,
            "gimmick_tags": [dict(v[0], gimmick=g, tag=t, value=tag_value(t), mod_id=v[1]) for (g, t), v in tags.items()],
            "menu_icons": [{"slot": s, "character": c, "frame": v[0][0], "dim_frame": v[0][1], "mod_id": v[1]}
                           for (s, c), v in icons.items()],
            "menu_labels": [dict({"slot": s, "character": c, "text": v[0][0], "mod_id": v[1]},
                                 **({"at": v[0][1], "id": v[0][2]} if len(v[0]) > 1 else {})) for (s, c), v in labels.items()]}


def short(uuid):
    return str(uuid)[:8]


def stage_tables(chapters, merged):
    """The per-stage code tables (§8.8) of the start's chapters. chapters: [{"title", "stages": [stage names],
    "table": check_stage_table entries or None, "needs": [mod ids the chapter needs], "cells": check_cell_table's
    result or None (optional)}]; merged: merge()'s result -> {stage name: {"rows": [{code: (uuid, shape id)}], "rooms":
    {room: row number}, "default_row": row number or 0, "grid": None or {"w", "h", "cells": {(cx, cy): (uuid, shape
    id)}}}}.
    Each room with entries of its own gets a row: its entries plus the stage's legacy defaults (the default_codes of
    the mods the chapter needs) for codes it doesn't use; every other room the defaults-only row (0 when there are no
    defaults). A shape no enabled mod defines, or two chapters with one stage name, raise KindsError."""
    out, owner = {}, {}
    for ch in chapters:
        table = ch.get("table") or []
        need = {NEED_ALIASES.get(h, h) for h in ch.get("needs") or [] if isinstance(h, str)}
        defaults = {}
        for mid in sorted(need):
            defaults.update(merged["defaults"].get(mid, {}))
        cells = ch.get("cells")
        if not table and not defaults and not cells:
            continue

        def known(mod, shape, title=ch["title"]):
            if (mod, shape) not in merged["shapes"]:
                raise KindsError("%s uses the collision shape %s of the game mod %s, which is not on (or has no such "
                                 "shape): turn it on in Game mods, or take the chapter out" % (title, shape, short(mod)))
            return (mod, shape)
        rooms = {}
        for e in table:
            rooms.setdefault(e["room"], {})[e["code"]] = known(e["mod"], e["shape"])
        grid = {"w": cells["w"], "h": cells["h"],
                "cells": {(c[0], c[1]): known(c[2], c[3]) for c in cells["cells"]}} if cells else None
        rows, index = [], {}

        def row_of(slots):
            k = tuple(sorted(slots.items()))
            if k not in index:
                rows.append(dict(slots))
                index[k] = len(rows)
            return index[k]
        default_row = row_of(defaults) if defaults else 0
        room_rows = {r: row_of({**defaults, **own}) for r, own in sorted(rooms.items())}
        used = {k for r in rows for k in r.values()} | (set(grid["cells"].values()) if grid else set())
        if len(used) > MAX_STAGE_SHAPES_TABLES:   # (what the start's game takes: stages_over)
            raise KindsError("%s uses %d different collision shapes (at most %d in one stage)" % (
                ch["title"], len(used), MAX_STAGE_SHAPES_TABLES))
        for st in ch["stages"]:
            if st in owner:
                raise KindsError("%s and %s both have a stage named %s: take one of them out" % (
                    owner[st], ch["title"], st))
            owner[st] = ch["title"]
            out[st] = {"rows": rows, "rooms": {r: n for r, n in room_rows.items() if n != default_row},
                       "default_row": default_row, "grid": grid}
    return out


def stages_over(tables, limit=None):
    """[(stage name, distinct shapes)] of the stage tables holding more than `limit` (None: MAX_STAGE_SHAPES) shapes
    (OpenHoD only: STAGE_SHAPES_FEATURE), sorted by name; [] when none does."""
    limit = MAX_STAGE_SHAPES if limit is None else limit
    out = []
    for st in sorted(tables):
        n = len(stage_keys(tables[st]))
        if n > limit:
            out.append((st, n))
    return out


def water_hazard_shapes(merged, tables):
    """The shapes the stage tables use that are water + hazard (OpenHoD only: WATER_HAZARD_FEATURE), as sorted
    ["<mod title>: <shape name>"]; [] when there are none."""
    out = set()
    for st in tables:
        for key in stage_keys(tables[st]):
            s = merged["shapes"][key]
            if s["kind"] == "hazard" and s["water"]:
                out.add("%s: %s" % (s["title"], s["name"]))
    return sorted(out)


# ---------------------------------------------------------------- the kind files
STAGE_NAME_RE = re.compile(r"^[A-Za-z0-9_]{1,31}\Z")


def files_text(merged, tables, max_shapes=MAX_FILE_SHAPES):
    """{file name: text} of the kind files with rows (a kind with none has no file). max_shapes: the collision shapes
    one file may hold (toolcaps "file_shapes" of the game; None: no cap)."""
    out = {}
    used = {}   # (in the order they are first used)
    for st in sorted(tables):
        g = tables[st].get("grid")
        for key in [k for row in tables[st]["rows"] for k in row.values()] + (
                [g["cells"][c] for c in sorted(g["cells"], key=lambda c: (c[1], c[0]))] if g else []):
            used.setdefault(key)
    if max_shapes is not None and len(used) > max_shapes:
        raise KindsError("the start's chapters use %d collision shapes (at most %d on this game): uninstall chapters you "
                         "don't play" % (len(used), max_shapes))
    if tables:
        num = {k: i + 1 for i, k in enumerate(used)}
        lines = ["kinds %d" % max([5 if stages_with_cells(tables) else 1] + [4 if merged["shapes"][k]["kind"] in KINDS_ONEWAY + (KIND_PLAYER,) else
                                          3 if merged["shapes"][k]["mask"] is None else
                                          body_version(merged["shapes"][k]["mask"]) for k in used])]
        for k in used:
            s = merged["shapes"][k]
            lines.append("shape %d %s %s %s %d %s" % (num[k], s["mod_id"], s["id"], s["kind"], int(s["water"]),
                                                      "alias:%02x" % s["alias"] if s.get("alias") is not None else
                                                      "pure:" + s["pure"] if s["mask"] is None else mask_hex(s["mask"])))
        for st in sorted(tables):
            if not STAGE_NAME_RE.match(st):
                raise KindsError("bad stage name %r" % st)
            t = tables[st]
            lines.append("stage %s" % st)
            for r, row in enumerate(t["rows"], 1):
                lines.append("row %d %s" % (r, " ".join("%02x=%d" % (c, num[row[c]]) for c in sorted(row))))
            lines.extend("room %d %d" % (room, n) for room, n in sorted(t["rooms"].items()))
            lines.append("default_row %d" % t["default_row"])
            if t.get("grid"):   # (kinds 5: per-cell shapes, one cells line per run of neighbouring cells in a row)
                g = t["grid"]
                lines.append("grid %d %d" % (g["w"], g["h"]))
                run = []
                for c in sorted(g["cells"], key=lambda c: (c[1], c[0])) + [None]:
                    if run and (c is None or c[1] != run[0][1] or c[0] != run[-1][0] + 1 or len(run) >= 256):
                        lines.append("cells %d %d %s" % (run[0][1], run[0][0], " ".join(
                            str(num[g["cells"][k]]) for k in run)))
                        run = []
                    if c is not None:
                        run.append(c)
            lines.append("end")
        out[FILES["collision_shapes"]] = "\n".join(lines) + "\n"
    if merged["gimmick_tags"]:
        out[FILES["gimmick_tags"]] = "\n".join([
            "kinds 2" if any(t["activation"] == "switched" for t in merged["gimmick_tags"]) else "kinds 1"] + [
            "tag %s %08x %d %s %08x %s" % (t["gimmick"], t["value"], int(t["draw"]), t["activation"], t["prompt_text"],
                                           t["mod_id"]) for t in merged["gimmick_tags"]]) + "\n"
    if merged["menu_icons"]:
        for ic in merged["menu_icons"]:
            if isinstance(ic["frame"], str) or isinstance(ic["dim_frame"], str):
                raise KindsError("%s: a menu_icons frame named by a recipe value was not resolved (resolve_frames)"
                                 % ic["mod_id"])
        out[FILES["menu_icons"]] = "\n".join(["kinds 1"] + [
            "icon %s %s %d %d %s" % (ic["slot"], ic["character"], ic["frame"], ic["dim_frame"], ic["mod_id"])
            for ic in merged["menu_icons"]]) + "\n"
    if merged.get("menu_labels"):
        out[FILES["menu_labels"]] = "\n".join(["kinds 2" if any("id" in lb for lb in merged["menu_labels"]) else "kinds 1"] + [
            "header %d %s %s %08x" % (lb["at"], lb["character"], lb["mod_id"], lb["id"]) if "id" in lb else
            "label %s %s %s %s" % (lb["slot"], lb["character"], lb["mod_id"], lb["text"])
            for lb in merged["menu_labels"]]) + "\n"
    return out


def write_files(root, texts):
    """The kind files into root\\kinds\\ (files of kinds not in texts go: the proxy reads no stale table)."""
    folder = os.path.join(root, FOLDER)
    if texts:
        os.makedirs(folder, exist_ok=True)
    for name in list(FILES.values()) + [n for n in ENGINE_FILES if n not in FILES.values()]:
        p = os.path.join(folder, name)
        if name in texts:
            tmp = p + ".tmp"
            with open(tmp, "w", encoding="utf-8" if name in UTF8_FILES else "ascii", newline="\n") as f:
                f.write(texts[name])
            os.replace(tmp, p)
        else:
            try:
                os.remove(p)
            except OSError:
                pass


def summary(merged, tables):
    """Short lines for the Start summary and the debug list: the merged kind tables."""
    out = []
    for st in sorted(tables):
        keys = stage_keys(tables[st])
        mods = sorted({merged["shapes"][k]["title"] for k in keys})
        out.append("kinds: collision_shapes on (stage %s: %d shapes from %s)" % (st, len(keys), ", ".join(mods)))
    if merged["gimmick_tags"]:
        out.append("kinds: gimmick_tags %s" % ", ".join("%s %s" % (t["gimmick"], t["tag"]) for t in merged["gimmick_tags"]))
    if merged["menu_icons"]:
        out.append("kinds: menu_icons %s" % ", ".join("%s %s" % (i["slot"], i["character"]) for i in merged["menu_icons"]))
    if merged.get("menu_labels"):
        out.append("kinds: menu_labels %s" % ", ".join('%s %s "%s"' % (i["slot"], i["character"], i["text"])
                                                       for i in merged["menu_labels"]))
    return out


# ---------------------------------------------------------------- the shared vector file (kinds.py <-> the proxy)
def v1_bodies():
    """Every v1 body: the unions of the four quarters, without the empty and the full cell (14)."""
    q = [[0, 0, 8, 8], [8, 0, 16, 8], [0, 8, 8, 16], [8, 8, 16, 16]]
    out = []
    for bits in range(1, 15):
        out.append(rects_mask([q[i] for i in range(4) if bits >> i & 1]))
    return out


def vectors():
    """[{kind, water, mask (hex), tables: {name: 512 hex digits, one u8 per entry}}]: every v1 body under every kind
    and water it allows (the one-way kinds and water + hazard also as a whole cell)."""
    out = []
    for mask in v1_bodies() + [[1] * 256]:
        for kind in KINDS:
            for water in (False, True):
                try:
                    check_body(mask, kind, water, "vector")
                except KindsError:
                    continue
                t = shape_tables({"mask": mask, "kind": kind, "water": water})
                out.append({"kind": kind, "water": water, "mask": mask_hex(mask),
                            "tables": {k: "".join("%02x" % v for v in t[k]) for k in sorted(t)}})
    return out


def v2_bodies():
    """Sample v2 bodies (free heights) for the proxy's v2 derivation: floors and ledges at every allowed top row,
    hanging bodies at every allowed bottom row, two runs in one column, a free-height left part, and a cell_height-style
    floor made of 4-px steps."""
    out = []
    for t in (1, 2, 3, 4, 5, 6, 7, 9, 10, 11, 12):
        out.append(rects_mask([[0, t, 16, 16]]))                      # (a floor whose top is row t)
        out.append(rects_mask([[0, t, 8, 16]]))                       # (the same, left part)
    for b in (4, 5, 6, 7, 9, 10, 11, 12, 13, 14, 15):
        out.append(rects_mask([[0, 0, 16, b]]))                       # (a hanging body down to row b - 1)
    out.append(rects_mask([[0, 2, 16, 6]]))                           # (a floating 4-row ledge: rows 2-5)
    out.append(rects_mask([[0, 0, 16, 4], [0, 12, 16, 16]]))          # (two runs in one column)
    out.append(rects_mask([[0, 3, 8, 13]]))                           # (rows 3-12 in the left part)
    out.append(rects_mask([[0, 3, 4, 16], [4, 4, 8, 16], [8, 5, 12, 16], [12, 6, 16, 16]]))   # (1-px steps per 4 px)
    return [m for m in out if body_version(m) == 2]


def vectors_v2():
    """As vectors(), for v2_bodies(): the proxy checks them once it carries PROXY_MARK2."""
    out = []
    for mask in v2_bodies():
        for kind in KINDS_V1:
            for water in (False, True):
                try:
                    check_body(mask, kind, water, "vector")
                except KindsError:
                    continue
                t = shape_tables({"mask": mask, "kind": kind, "water": water})
                out.append({"kind": kind, "water": water, "mask": mask_hex(mask),
                            "tables": {k: "".join("%02x" % v for v in t[k]) for k in sorted(t)}})
    return out


def write_vectors_v2(path=VECTORS_V2):
    data = {"about": "kinds.py shape_tables for sample v2 bodies (free heights, COLLISION_SHAPES.md §7) x kind x water: "
                     "the same layout as collision_shape_vectors.json. The standin table comes from each column's "
                     "quantised profile (a half is body when 4 or more of its 8 rows are). A proxy with hodkinds 2 "
                     "must derive the same tables byte for byte.",
            "vectors": vectors_v2()}
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="ascii", newline="\n") as f:
        json.dump(data, f, indent=1, sort_keys=True)
        f.write("\n")


def write_vectors(path=VECTORS):
    data = {"about": "kinds.py shape_tables for every v1 body x kind x water (spec v0.28 B, plan §8.7): masks are 16 rows "
                     "x 4 hex digits, bit 15 = x 0; each table is 256 u8 as hex, index y * 16 + x. The proxy's "
                     "test_collshapes.cpp derives the same tables from the masks and must match byte for byte.",
            "vectors": vectors()}
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="ascii", newline="\n") as f:
        json.dump(data, f, indent=1, sort_keys=True)
        f.write("\n")


# ---------------------------------------------------------------- K1a: the stage scan
def scan_stage_codes(hit_files):
    """{low code: {file name: cells}} for the codes 0x10-0x1F in the given hit2 files (K1a)."""
    from .stage import Hit2
    out = {}
    for p in hit_files:
        with open(p, "rb") as f:
            h = Hit2.parse(f.read())
        for row in h.cells:
            for c in row:
                if 0x10 <= c & 0xFF <= 0x1F:
                    d = out.setdefault(c & 0xFF, {})
                    d[os.path.basename(p)] = d.get(os.path.basename(p), 0) + 1
    return out


def library_hit_files():
    """The hit2 files of every library stage: the base game's and each installed official DLC's."""
    from . import library
    return [s.path("stage", s.key + "_hit.hit2") for s in library.stages()
            if os.path.isfile(s.path("stage", s.key + "_hit.hit2"))]


if __name__ == "__main__":   # (python -m hodlib.kinds scan | vectors)
    import sys
    if sys.argv[1:] == ["vectors"]:
        write_vectors()
        write_vectors_v2()
        print("wrote", VECTORS, "and", VECTORS_V2)
    else:
        files = library_hit_files()
        found = scan_stage_codes(files)
        print("%d stages scanned" % len(files))
        for c in range(0x10, 0x20):
            print("0x%02X" % c, found.get(c) or "unused")
