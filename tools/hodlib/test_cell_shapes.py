"""Per-cell collision shapes, the tools' side (OPENHOD_LIMITS.md §5.3: more than 16 shapes in a room, OpenHoD only):
build_package.cell_shapes / collision_shapes, roomids.to_game with cell indices, chapterpack's collision_cells and format
13, sharepack's level format 13 / share pack 11, toolcaps cell_shapes. Synthetic data; nothing is written.

  .venv/Scripts/python.exe -I tools/hodlib/test_cell_shapes.py
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import build_package as bp, chapterpack, roomids, sharepack, toolcaps, version  # noqa: E402

FAILS = []
M = "0269e513-dc78-5ec0-896b-21ec5404af07"   # (Enhanced Level Editor Features: its six are known without SHAPE_MODS)
OTHER = "11111111-2222-3333-4444-555555555555"


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        FAILS.append(what)


# ---------------------------------------------------------------- cell_shapes: entries count only on 0x10 cells
hit = np.array([(1 << 8) | 0x10, (1 << 8) | 0x11, (1 << 8) | 0x10, (2 << 8) | 0x03], np.uint32)
proj = {"collision_shape_cells": [[0, M.upper(), "half-left"], [1, M, "half-right"], [2, M, "quarter-top-left"],
                                  [9, M, "half-left"], [3, M, "bad id!"], "junk"]}
cells = bp.cell_shapes(proj, hit)
check(cells == {0: (M, "half-left"), 2: (M, "quarter-top-left")},
      "cell_shapes: entries on 0x10 cells only, UUID lower-cased; off-level, bad and non-0x10 entries left out (%r)" % cells)
check(bp.cell_shapes({}, hit) == {}, "cell_shapes: a level without them: {}")

# ---------------------------------------------------------------- collision_shapes counts them and needs their mods
proj2 = {"collision_shapes": [{"room": 1, "code": 0x11, "mod": M, "shape": "half-right"}]}
got = bp.collision_shapes(proj2, hit.astype(np.uint16), cells)
check(got["cells"] == 3 and got["table"] == [{"room": 1, "code": 0x11, "mod": M, "shape": "half-right"}],
      "collision_shapes: the room row's cell plus the 2 per-cell shapes; the 0x10 cells read no room row (%r)" % got["cells"])
check(M in got["mods"] and not got["missing"], "collision_shapes: the per-cell shapes' mod is needed")
gone = bp.collision_shapes({}, hit.astype(np.uint16), {0: (OTHER, "spiky")})
check(gone["missing"] == ["spiky (mod %s)" % OTHER], "collision_shapes: a per-cell shape no mod here has is missing")
only = bp.collision_shapes({}, np.array([(1 << 8) | 0x10], np.uint16), {0: (M, "half-left")})
check(only["cells"] == 1 and only["table"] is None and M in only["mods"],
      "collision_shapes: a level whose only shapes are per-cell ones: no table, but the cells and the mod count")

# ---------------------------------------------------------------- roomids.to_game with per-cell shapes
# rooms 300 and 301 share game id 1. Room 300 has per-cell shapes (cell 0); room 301 has a 0x10 row of its own.
hit3 = np.array([(300 << 8) | 0x10, (300 << 8) | 0x11, (301 << 8) | 0x10, (301 << 8) | 0x11, (300 << 8) | 0x10],
                np.uint32)
rows = {(300, 0x11): ("m", "a"), (301, 0x10): ("m", "b"), (301, 0x11): ("m", "a")}
g, t = roomids.to_game(hit3, {300: 1, 301: 1}, rows, {}, {0})
codes = [int(v) & 0xFF for v in g]
tab = {(r["room"], r["code"]): (r["mod"], r["shape"]) for r in t}
check(codes[0] == 0x10, "to_game: a per-cell shape's cell keeps 0x10")
check((1, 0x10) not in tab and tab.get((1, codes[2])) == ("m", "b") and codes[2] != 0x10,
      "to_game: a game id holding per-cell shapes gives 0x10 to no room shape (room 301's moves to %s)" % hex(codes[2]))
check(codes[1] == codes[3] and tab[(1, codes[1])] == ("m", "a"), "to_game: one shape of two rooms shares its code")
check(codes[4] == 0x00, "to_game: a stray 0x10 (no entry) in a game id with per-cell shapes is plain air")
g0, t0 = roomids.to_game(hit3, {300: 1, 301: 1}, rows, {})
check(any(r["code"] == 0x10 for r in t0), "to_game without per-cell shapes: 0x10 stays a room code as before")

# ---------------------------------------------------------------- the chapter: collision_cells, format 13
cct = {"w": 4, "h": 2, "cells": [[1, 0, M, "half-left"]]}
check(chapterpack.clean_cell_table(cct) == cct and chapterpack.clean_cell_table({"w": 0}) is None and
      chapterpack.clean_cell_table(None) is None, "clean_cell_table: the dict, None for none or a damaged one")
check(chapterpack.FORMAT_COLLISION_CELLS == 13 and 13 in chapterpack.FORMATS, "chapter format 13 is known")

# ---------------------------------------------------------------- the level file and share packs
lvl = {"format": 9, "collision_shape_cells": [[0, M, "half-left"]]}
check(sharepack._level_format(lvl) == 13 <= version.LEVEL_FORMAT, "a level with per-cell shapes: format 13")
check(sharepack.pack_version_of(lvl) == 11 <= version.SHARE_PACK_VERSION, "its share pack: version 11")
check(sharepack._level_format({"format": 9}) == 9, "a level without them: as before")

# ---------------------------------------------------------------- toolcaps
check(toolcaps.WREX["cell_shapes"] == 0 and toolcaps.FORK["cell_shapes"] == 1, "toolcaps: cell_shapes Wrex 0, OpenHoD 1")

print("%d failure(s)" % len(FAILS))
sys.exit(1 if FAILS else 0)
