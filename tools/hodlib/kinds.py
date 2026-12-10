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
Wrexxial v0.6.0) was scanned: none uses 0x10-0x1F, so 0x10 is allocatable too: ALLOC_CODES, 16 shapes per room. The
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
    icon <slot> <character> <frame> <dim_frame> <mod id>
  menu_labels.txt
    kinds 1
    label <slot> <character> <mod id> <text>                       slot rb | enchanted; text: the rest of the line
    (written only for a proxy with LABELS_MARK, "hodlabels 1"; an older one shows the game's own headers)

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

PROXY_MARK = b"hodkinds 1"
PROXY_MARK2 = b"hodkinds 2"         # (the proxy also builds v2 bodies: collision_shapes.txt "kinds 2")
PROXY_MARK3 = b"hodkinds 3"         # (... and shapes made by a cell_height pure function: "kinds 3", "pure:<id>")
PROXY_MARK4 = b"hodkinds 4"         # (... and the one-way kinds: "kinds 4", ONE_WAY_COLLISION.md §2)
GATES_MARK = b"hodgates 1"          # (... and "switched" mirror tags and enemy-switch groups: ENEMY_GATES.md)
BOSS_MARK = b"hodboss 1"            # (... and Stage boss rows, boss_rules.txt "kinds 3": hodlib/bossrules.py, ANY_ENEMY_BOSS.md)
LABELS_MARK = b"hodlabels 1"        # (... and menu_labels.txt: the equipment list's header per character, cardicon.h)
PURE_KIND = "cell_height"
FOLDER = "kinds"                     # HOD_FEATURE_DATA\kinds\ (a folder of its own: no mod id clashes with it)
FILES = {"collision_shapes": "collision_shapes.txt", "gimmick_tags": "gimmick_tags.txt", "menu_icons": "menu_icons.txt",
         "menu_labels": "menu_labels.txt"}
KEYS = tuple(FILES)                  # (the behaviour block's kind keys)
# the engine kinds whose rows come from the installed chapters, not from a mod's behaviour block (written and taken
# away by write_files with the others: hodlib/bossrules.py, hodlib/enemypaths.py)
ENGINE_FILES = ("boss_rules.txt", "enemy_paths.txt")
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


def _alias_ok(c):
    if c in (0x01, 0x09):
        return True
    if c & 0x03 != 0x01 or not c & 0xC0:
        return False
    n, off = c >> 6, (c >> 4) & 3
    return n == 3 or (n == 2 and not off & 1) or (n == 1 and off == 0)


ALIAS_CODES = tuple(c for c in range(256) if _alias_ok(c))   # (30: the one-way floors and the floor slope pieces)
KINDS_LATER = {"walls": "v1b", }     # (kinds known but not open yet: refused with the stage that opens them)
MAX_SHAPES = 64                      # per mod
MAX_RECTS = 16
MAX_NAME = 80
DEFAULT_CODES = range(0x11, 0x20)    # (default_code: legacy levels only)
ALLOC_CODES = tuple(range(0x11, 0x20)) + (0x10,)   # (K1a cleared 0x10: the codes a room's shapes take, in this order)
CODE_0X10_FREE = True
LEGACY_CODES = range(0x11, 0x17)     # (levels made before shape tables: ELEF's six blocks)
MAX_STAGE_SHAPES = 255               # distinct shapes in one stage (the u8 slot)
MAX_FILE_SHAPES = 4096               # shapes in one collision_shapes.txt
MAX_ROOM = 255

GIMMICKS = ("warpMirror",)           # (v1)
TAG_KEYS = {"gimmick", "tag", "draw", "activation", "prompt_text"}
ACTIVATIONS = ("prompt", "touch", "switched")
MAX_TAGS = 32

ICON_KEYS = {"slot", "characters", "frame", "dim_frame"}
SLOTS = ("enchanted",)               # (v1)
ICON_CHARACTERS = (2, 12, 13, 14, 15)   # (Alucard, and the added characters' seats; 1 Soma is refused)
MAX_ICONS = 5
LABEL_KEYS = {"slot", "characters", "text"}
LABEL_SLOTS = ("rb", "enchanted")    # (the list headers of display slots 2 and 3: "Personal Skill", "Enchantment Soul")
MAX_LABELS = 10
MAX_LABEL_TEXT = 24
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
def rects_mask(rects, what="rects"):
    """[[x0, y0, x1, y1]] (cell pixels, ends exclusive) -> 256 ints 0/1, index y * 16 + x."""
    if not isinstance(rects, list) or not 1 <= len(rects) <= MAX_RECTS:
        raise KindsError("%s: a list of 1 to %d [x0, y0, x1, y1]" % (what, MAX_RECTS))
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
    if all(mask) and kind not in KINDS_ONEWAY:   # (a one-way whole cell has no stock code)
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
    if water and kind not in ("solid", "platform"):
        raise KindsError("%s: water only with solid or platform (water never hurts)" % what)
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
        if water and kind not in ("solid", "platform"):
            raise KindsError("%s: water only with solid or platform (water never hurts)" % w)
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
    if not isinstance(v, list) or len(v) > MAX_SHAPES:
        raise KindsError("behaviour.collision_shapes: a list of up to %d shapes" % MAX_SHAPES)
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
    if not isinstance(v, list) or len(v) > MAX_TAGS:
        raise KindsError("behaviour.gimmick_tags: a list of up to %d rows" % MAX_TAGS)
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


def resolve_characters(rows, resolve, what="behaviour.menu_icons"):
    """The menu_icons rows with every character reference replaced by its id on this start: resolve(ref, what) -> id
    (hodmod's check). A seat outside ICON_CHARACTERS, or a character listed twice for one slot, raises KindsError."""
    out = []
    for i, ic in enumerate(rows or []):
        w = "%s[%d].characters" % (what, i)
        ch = [resolve(dict(c, **{"as": "id"}), w) if isinstance(c, dict) else c for c in ic["characters"]]
        if any(isinstance(c, bool) or c not in ICON_CHARACTERS for c in ch) or len(set(ch)) != len(ch):
            raise KindsError("%s: ids %s on this start (from %s, each once)" % (
                w, ch, ", ".join(map(str, ICON_CHARACTERS))))
        out.append(dict(ic, characters=ch))
    return out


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
    for the mods with collision shapes (a mod whose shapes fail is left out: the Mod Loader shows why)."""
    out = []
    for mid, uuid, title, b in mods:
        try:
            shapes = parse_collision_shapes((b or {}).get("collision_shapes") or [], pure_heights((b or {}).get("pure")))
        except KindsError:
            continue
        if shapes:
            out.append({"mod_id": mid, "mod_uuid": str(uuid).lower(), "title": title, "shapes": shapes})
    return out


# ---------------------------------------------------------------- a level's shape table
UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\Z")


def check_stage_table(entries, what="collision_shapes"):
    """A stage's shape table [{room, code, mod (UUID), shape}] (project, .hodchapter, installed mod.json) -> the
    cleaned list sorted by (room, code). Raises KindsError."""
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
    if len(distinct) > MAX_STAGE_SHAPES:
        raise KindsError("%s: %d different shapes (at most %d in one stage)" % (what, len(distinct), MAX_STAGE_SHAPES))
    return sorted(out, key=lambda e: (e["room"], e["code"]))


def legacy_defaults(shapes):
    """{code: shape id} of a mod's default_codes (legacy levels)."""
    return {s["default_code"]: s["id"] for s in shapes if s.get("default_code") is not None}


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
        for s in k.get("collision_shapes") or []:
            shapes[(uuid, s["id"])] = dict(s, mod_id=mid, mod_uuid=uuid, title=title)
            dc = s.get("default_code")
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
                    raise KindsError("%s and %s both give character %d's %s slot an icon: turn one of them off" % (
                        icon_by[key], title, c, ic["slot"]))
                if key not in icons:
                    icons[key], icon_by[key] = (row, mid), title
        for lb in k.get("menu_labels") or []:
            for c in lb["characters"]:
                key = (lb["slot"], c)
                if key in labels and labels[key][0] != lb["text"]:
                    raise KindsError("%s and %s both give character %d's %s list a header: turn one of them off" % (
                        label_by[key], title, c, lb["slot"]))
                if key not in labels:
                    labels[key], label_by[key] = (lb["text"], mid), title
    return {"shapes": shapes, "defaults": defaults,
            "gimmick_tags": [dict(v[0], gimmick=g, tag=t, value=tag_value(t), mod_id=v[1]) for (g, t), v in tags.items()],
            "menu_icons": [{"slot": s, "character": c, "frame": v[0][0], "dim_frame": v[0][1], "mod_id": v[1]}
                           for (s, c), v in icons.items()],
            "menu_labels": [{"slot": s, "character": c, "text": v[0], "mod_id": v[1]} for (s, c), v in labels.items()]}


def short(uuid):
    return str(uuid)[:8]


def stage_tables(chapters, merged):
    """The per-stage code tables (§8.8) of the start's chapters. chapters: [{"title", "stages": [stage names],
    "table": check_stage_table entries or None, "needs": [mod ids the chapter needs]}]; merged: merge()'s result ->
    {stage name: {"rows": [{code: (uuid, shape id)}], "rooms": {room: row number}, "default_row": row number or 0}}.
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
        if not table and not defaults:
            continue
        rooms = {}
        for e in table:
            key = (e["mod"], e["shape"])
            if key not in merged["shapes"]:
                raise KindsError("%s uses the collision shape %s of the game mod %s, which is not on (or has no such "
                                 "shape): turn it on in Game mods, or take the chapter out" % (
                                     ch["title"], e["shape"], short(e["mod"])))
            rooms.setdefault(e["room"], {})[e["code"]] = key
        rows, index = [], {}

        def row_of(slots):
            k = tuple(sorted(slots.items()))
            if k not in index:
                rows.append(dict(slots))
                index[k] = len(rows)
            return index[k]
        default_row = row_of(defaults) if defaults else 0
        room_rows = {r: row_of({**defaults, **own}) for r, own in sorted(rooms.items())}
        used = {k for r in rows for k in r.values()}
        if len(used) > MAX_STAGE_SHAPES:
            raise KindsError("%s uses %d different collision shapes (at most %d in one stage)" % (
                ch["title"], len(used), MAX_STAGE_SHAPES))
        for st in ch["stages"]:
            if st in owner:
                raise KindsError("%s and %s both have a stage named %s: take one of them out" % (
                    owner[st], ch["title"], st))
            owner[st] = ch["title"]
            out[st] = {"rows": rows, "rooms": {r: n for r, n in room_rows.items() if n != default_row},
                       "default_row": default_row}
    return out


# ---------------------------------------------------------------- the kind files
STAGE_NAME_RE = re.compile(r"^[A-Za-z0-9_]{1,31}\Z")


def files_text(merged, tables):
    """{file name: text} of the kind files with rows (a kind with none has no file)."""
    out = {}
    used = []
    for st in sorted(tables):
        for row in tables[st]["rows"]:
            for key in row.values():
                if key not in used:
                    used.append(key)
    if len(used) > MAX_FILE_SHAPES:
        raise KindsError("the start's chapters use %d collision shapes (at most %d)" % (len(used), MAX_FILE_SHAPES))
    if tables:
        num = {k: i + 1 for i, k in enumerate(used)}
        lines = ["kinds %d" % max([1] + [4 if merged["shapes"][k]["kind"] in KINDS_ONEWAY + (KIND_PLAYER,) else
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
            "icon %s %d %d %d %s" % (ic["slot"], ic["character"], ic["frame"], ic["dim_frame"], ic["mod_id"])
            for ic in merged["menu_icons"]]) + "\n"
    if merged.get("menu_labels"):
        out[FILES["menu_labels"]] = "\n".join(["kinds 1"] + [
            "label %s %d %s %s" % (lb["slot"], lb["character"], lb["mod_id"], lb["text"])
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
            with open(tmp, "w", encoding="ascii", newline="\n") as f:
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
        keys = {k for r in tables[st]["rows"] for k in r.values()}
        mods = sorted({merged["shapes"][k]["title"] for k in keys})
        out.append("kinds: collision_shapes on (stage %s: %d shapes from %s)" % (st, len(keys), ", ".join(mods)))
    if merged["gimmick_tags"]:
        out.append("kinds: gimmick_tags %s" % ", ".join("%s %s" % (t["gimmick"], t["tag"]) for t in merged["gimmick_tags"]))
    if merged["menu_icons"]:
        out.append("kinds: menu_icons %s" % ", ".join("%s %d" % (i["slot"], i["character"]) for i in merged["menu_icons"]))
    if merged.get("menu_labels"):
        out.append("kinds: menu_labels %s" % ", ".join('%s %d "%s"' % (i["slot"], i["character"], i["text"])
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
    and water it allows (the one-way kinds also as a whole cell)."""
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
