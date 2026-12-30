"""Collision shapes for Game-sense's map: the engine kind collision_shapes (docs/research/COLLISION_SHAPES.md; the
HoD proxy's collshapes.h, the Mod Loader's tools/hodlib/kinds.py).

A start whose chapters use shapes (the Level Editor's half and quarter blocks, a mod's own shapes) gives cells codes
0x10-0x1F. With the proxy's ports on, those codes are the shapes the start's kind file allocates to them, room by room
(HOD_FEATURE_DATA\\kinds\\collision_shapes.txt); read raw, 0x14-0x16 would look like base-game hazards (0x04 / 0x05 /
0x06 with the unused 0x10 bit) and 0x13 like a solid 0x03, which is how GTC 6's R2 C7 autoplay stopped at x 548 in
front of quarter blocks it took for spikes (2026-12-10). So Game-sense's Grid swaps every shape cell for a stock code
its map rules already know (stand_in): the shape's kind and the rough height of its body.

Where the table comes from:
  * live (Grid.from_memory): the kind file in the folder HOD_FEATURE_DATA names, taken from HODSENSE_FEATURE_DATA or
    HOD_FEATURE_DATA in Game-sense's own environment, else from the game process's environment (its PEB, read with the
    handle Game-sense already holds). No file: the proxy runs no shapes, the codes are stock (0x14 really hurts then).
  * a level file (Grid.from_level): the project's own "collision_shapes" rows (room, code, mod, shape), the six
    shapes of Enhanced Level Editor Features resolved by id (blocks, one-way, player-only-<xx>); codes 0x11-0x16 with no row are those six blocks (what
    every level made before shape tables means by them); another mod's shape, unknown offline, counts as solid.

Stand-ins (the walk check's view, COLLISION_SHAPES.md section 6: a top quarter answers 0x03 in all 16 rows):
  solid            body reaching the top half -> 0x03, body only in the bottom half -> 0x33 (stand 8 px down, a wall)
  platform         0x01 / 0x31 by the same rule (water: 0x09 / 0x39)
  hazard           0x04            hazard-platform   0x05
  oneway-floor     0x01            oneway walls 0x03 (blocked both ways), oneway ceiling 0x22 (head block, open sideways)
  player-only      its alias code  an empty body: 0x00 (0x08 with water)
  a body made by a cell_height function (pure:, unknown until the game builds it): the kind's whole-cell code.
"""
import ctypes
import json
import os

SHAPE_CODES = range(0x10, 0x20)


def rects_mask(rects):
    m = [0] * 256
    for x0, y0, x1, y1 in rects:
        for y in range(y0, y1):
            for x in range(x0, x1):
                m[y * 16 + x] = 1
    return m


# Enhanced Level Editor Features' six blocks (kinds.ELEF_SHAPES, COLLISION_SHAPES.md section 1): id -> (code, rects)
ELEF = {"half-left": (0x11, [(0, 0, 8, 16)]), "half-right": (0x12, [(8, 0, 16, 16)]),
        "quarter-top-left": (0x13, [(0, 0, 8, 8)]), "quarter-top-right": (0x14, [(8, 0, 16, 8)]),
        "quarter-bottom-left": (0x15, [(0, 8, 8, 16)]), "quarter-bottom-right": (0x16, [(8, 8, 16, 16)])}
WHOLE = {"solid": 0x03, "platform": 0x01, "hazard": 0x04, "hazard-platform": 0x05, "oneway-floor": 0x01}


def stand_in(kind, water=False, mask=None, alias=None):
    """The stock code Game-sense's map reads in place of a shape cell (module doc)."""
    if kind == "player-only":
        return alias if alias is not None else 0x01
    if kind in ("oneway-wall-right", "oneway-wall-left"):
        return 0x03   # (a wall both ways: the map never plans through it from the blocked side)
    if kind == "oneway-ceiling":
        return 0x22   # (ceiling bit, no floor, a top-half piece: jumps stop under it, walks pass it [ONE_WAY_COLLISION.md 2.2])
    if mask is None:   # (pure: or unknown body)
        return WHOLE.get(kind, 0x03)
    rows = [y for y in range(16) if any(mask[y * 16:(y + 1) * 16])]
    if not rows:
        return 0x08 if water else 0x00
    low = rows[0] >= 8
    if kind == "solid":
        return 0x33 if low else 0x03
    if kind in ("platform", "oneway-floor"):
        return (0x30 if low else 0x00) | (0x09 if water and kind == "platform" else 0x01)
    if kind == "hazard":
        return 0x04
    if kind == "hazard-platform":
        return 0x05
    return 0x03


def hex_mask(h):
    """16 rows x 4 hex digits, row 0 first, bit 15 = x 0 -> 256 ints (y * 16 + x), or None."""
    if len(h) != 64:
        return None
    try:
        rows = [int(h[i * 4:i * 4 + 4], 16) for i in range(16)]
    except ValueError:
        return None
    return [(rows[y] >> (15 - x)) & 1 for y in range(16) for x in range(16)]


class Table:
    """One stage's shape table: rows [{code: stand-in}], rooms {room: row number}, default_row (0 = stock)."""

    def __init__(self, rows, rooms=None, default_row=0):
        self.rows, self.rooms, self.default_row = rows, dict(rooms or {}), default_row
        self.cells = {}   # (OpenHoD kinds 5, per-cell shapes: {(column, row): stand-in} for cells holding code 0x10)

    def code(self, room, c):
        """The stand-in for code c in room, or None when the cell is stock."""
        if c not in SHAPE_CODES:
            return None
        r = self.rooms.get(room, self.default_row)
        return self.rows[r - 1].get(c) if 0 < r <= len(self.rows) else None

    def apply(self, grid):
        """Swaps grid.codes' shape cells for their stand-ins in place; returns how many cells changed."""
        n = 0
        codes, rooms = grid.codes, grid.rooms
        w = grid.w
        for i, c in enumerate(codes):
            if 0x10 <= c <= 0x1F:
                # (collshapes.h shape_here: a cell's own grid shape wins for any code 0x10-0x1F; else the room table)
                s = self.cells.get((i % w, i // w)) if self.cells and w else None
                if s is None:
                    s = self.code(rooms[i], c)
                if s is not None and s != c:
                    codes[i] = s
                    n += 1
        grid.shapes = n
        return n


def parse_kinds(text):
    """collision_shapes.txt (kinds.files_text) -> {stage name: Table}. Lines it can't read are skipped (the proxy
    refuses such a file; Game-sense only needs a best view of a good one)."""
    shapes, stages, cur = {}, {}, None
    for ln in text.splitlines():
        t = ln.split()
        if not t:
            continue
        try:
            if t[0] == "shape" and len(t) >= 7:
                n, kind, water, body = int(t[1]), t[4], t[5] == "1", t[6]
                alias = int(body[6:], 16) if body.startswith("alias:") else None
                mask = None if alias is not None or body.startswith("pure:") else hex_mask(body)
                shapes[n] = stand_in(kind, water, mask, alias)
            elif t[0] == "stage" and len(t) >= 2:
                cur = stages[t[1]] = Table([])
            elif cur is not None and t[0] == "row":
                row = {}
                for kv in t[2:]:
                    c, n = kv.split("=")
                    if int(n) in shapes:
                        row[int(c, 16)] = shapes[int(n)]
                r = int(t[1])
                while len(cur.rows) < r:
                    cur.rows.append({})
                cur.rows[r - 1] = row
            elif cur is not None and t[0] == "room" and len(t) >= 3:
                cur.rooms[int(t[1])] = int(t[2])
            elif cur is not None and t[0] == "default_row" and len(t) >= 2:
                cur.default_row = int(t[1])
            elif cur is not None and t[0] == "cells" and len(t) >= 4:   # (kinds 5: cells ROW COL n n n ...)
                for k, n in enumerate(t[3:]):
                    if int(n) in shapes:
                        cur.cells[(int(t[2]) + k, int(t[1]))] = shapes[int(n)]
            elif t[0] == "end":
                cur = None
        except (ValueError, IndexError):
            continue
    return stages


def pick(stages, name):
    """The table of the stage being played: by name, or the only one in the file."""
    if name and name in stages:
        return stages[name]
    return next(iter(stages.values())) if len(stages) == 1 else None


ONEWAY_IDS = ("oneway-wall-right", "oneway-wall-left", "oneway-ceiling", "oneway-floor")   # (ids = kinds there)


def elef_stand_in(shape):
    """The stand-in of an Enhanced Level Editor Features shape id (kinds.ELEF_SHAPES); 0x03 for any other id (another
    mod's shape, unknown offline)."""
    if not isinstance(shape, str):
        return 0x03
    if shape in ELEF:
        return stand_in("solid", False, rects_mask(ELEF[shape][1]))
    if shape in ONEWAY_IDS:
        return stand_in(shape, False, rects_mask([(0, 0, 16, 16)]))
    if shape.startswith("player-only-"):
        try:
            return stand_in("player-only", alias=int(shape[12:], 16))
        except ValueError:
            return 0x03
    return 0x03


def level_table(project):
    """A level project's Table (module doc): its "collision_shapes" rows over the six legacy blocks."""
    legacy = {code: stand_in("solid", False, rects_mask(r)) for code, r in ELEF.values()}
    rooms = {}
    for e in project.get("collision_shapes") or []:
        if not isinstance(e, dict) or not isinstance(e.get("room"), int) or not isinstance(e.get("code"), int):
            continue
        rooms.setdefault(e["room"], {})[e["code"]] = elef_stand_in(e.get("shape"))
    rows = [legacy] + [{**legacy, **own} for own in rooms.values()]
    t = Table(rows, {room: i + 2 for i, room in enumerate(rooms)}, 1)
    w = project.get("width")
    for r in project.get("collision_shape_cells") or []:   # (per-cell shapes, level format 13: [[cell index, mod, shape]])
        if isinstance(w, int) and w > 0 and isinstance(r, list) and len(r) == 3 and isinstance(r[0], int) and r[0] >= 0:
            t.cells[(r[0] % w, r[0] // w)] = elef_stand_in(r[2])
    return t


# ------------------------------------------------------------------------------------- the live table
_cache = {}   # {"env:<pid>": feature dir or ""; path: (mtime, stages)}


def process_env(pid, handle=None):
    """{name: value} of another process's environment (Windows x64: PEB +0x20 -> RTL_USER_PROCESS_PARAMETERS,
    +0x80 Environment, +0x3F0 EnvironmentSize), or {} when it can't be read."""
    if os.name != "nt" or not pid:
        return {}
    from ctypes import wintypes as wt
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    nt = ctypes.WinDLL("ntdll")
    k.OpenProcess.restype = wt.HANDLE
    k.ReadProcessMemory.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t,
                                    ctypes.POINTER(ctypes.c_size_t)]
    k.CloseHandle.argtypes = [wt.HANDLE]
    nt.NtQueryInformationProcess.argtypes = [wt.HANDLE, ctypes.c_int, ctypes.c_void_p, ctypes.c_ulong,
                                             ctypes.POINTER(ctypes.c_ulong)]
    own = not handle
    h = k.OpenProcess(0x0410, False, pid) if own else handle   # (QUERY_INFORMATION | VM_READ)
    if not h:
        return {}
    try:
        def rd(a, n):
            buf, got = ctypes.create_string_buffer(n), ctypes.c_size_t()
            if not a or not k.ReadProcessMemory(h, ctypes.c_void_p(a), buf, n, ctypes.byref(got)) or got.value != n:
                return None
            return buf.raw

        def ptr(a):
            d = rd(a, 8)
            return int.from_bytes(d, "little") if d else 0

        pbi = (ctypes.c_void_p * 6)()   # (PROCESS_BASIC_INFORMATION: [1] = PebBaseAddress)
        ret = ctypes.c_ulong()
        if nt.NtQueryInformationProcess(h, 0, pbi, ctypes.sizeof(pbi), ctypes.byref(ret)) != 0 or not pbi[1]:
            return {}
        params = ptr(pbi[1] + 0x20)
        env, size = ptr(params + 0x80), ptr(params + 0x3F0)
        if not env:
            return {}
        data = rd(env, size) if 0 < size <= (1 << 20) else None
        if data is None:   # (no size: read pages until the double NUL)
            data = b""
            while len(data) < (1 << 20):
                part = rd(env + len(data), 4096)
                if not part:
                    break
                data += part
                if b"\0\0\0\0" in data:
                    break
        out = {}
        for item in data.decode("utf-16-le", "replace").split("\0"):
            if not item:
                if out:
                    break
                continue
            kk, sep, v = item.partition("=")
            if sep and kk:   # (entries like "=C:=C:\\" have an empty name: skipped)
                out[kk.upper()] = v
        return out
    finally:
        if own:
            k.CloseHandle(h)


def feature_dir(pid=None, handle=None):
    """The folder HOD_FEATURE_DATA names for the game: Game-sense's own environment first, then the game's."""
    d = os.environ.get("HODSENSE_FEATURE_DATA") or os.environ.get("HOD_FEATURE_DATA")
    if d:
        return d
    key = "env:%s" % pid
    if key not in _cache:
        try:
            _cache[key] = process_env(pid, handle).get("HOD_FEATURE_DATA", "") if pid else ""
        except Exception:   # noqa: BLE001  (unreadable: no shapes)
            _cache[key] = ""
    return _cache[key]


def stages_of(fdir):
    """{stage: Table} of <fdir>\\kinds\\collision_shapes.txt (cached by mtime), {} without the file."""
    if not fdir:
        return {}
    p = os.path.join(fdir, "kinds", "collision_shapes.txt")
    try:
        mt = os.path.getmtime(p)
    except OSError:
        return {}
    got = _cache.get(p)
    if not got or got[0] != mt:
        try:
            got = (mt, parse_kinds(open(p, encoding="ascii", errors="replace").read()))
        except OSError:
            return {}
        _cache[p] = got
    return got[1]


def stage_name(mem):
    """The stage being played (the stage manager's index into its list, as hs_stage.stage_name), "" unreadable."""
    try:
        import hs_menu
        import hodsense as hs
        mg = mem.u32(hs_menu.STAGE_MGR)
        i = mem.u32(mg + 0x0C) if hs.is_ptr(mg) else None
        rows = hs_menu.stage_rows(mem)
        return rows[i][0] if i is not None and 0 <= i < len(rows) else ""
    except Exception:   # noqa: BLE001
        return ""


def apply_live(grid, mem):
    """Grid.from_memory's hook: the start's table (if any) applied to grid; returns the cells changed."""
    if not any(0x10 <= c <= 0x1F for c in grid.codes):
        return 0
    m = getattr(mem, "m", None)
    stages = stages_of(feature_dir(getattr(m, "pid", None), getattr(m, "h", None)))
    if not stages:
        return 0
    t = pick(stages, stage_name(mem) if len(stages) > 1 else "")
    return t.apply(grid) if t else 0


def apply_api(grid, sn):
    """apply_live on OpenHoD: the kind file's folder from mods.loaded (feature_data), the stage's name from the API."""
    if not any(0x10 <= c <= 0x1F for c in grid.codes):
        return 0
    stages = stages_of(sn.feature_data())
    t = pick(stages, sn.stage_name() if len(stages) > 1 else "") if stages else None
    return t.apply(grid) if t else 0


def apply_level(grid, project):
    if not any(0x10 <= c <= 0x1F for c in grid.codes):
        return 0
    return level_table(project).apply(grid)


# ------------------------------------------------------------------------------------- selftest
def selftest():
    import subprocess
    import sys
    import tempfile
    import hodsense as hs
    fails = []

    def ok(name, cond, info=""):
        print("%s %s%s" % ("ok  " if cond else "FAIL", name, (" (%s)" % (info,)) if not cond and info != "" else ""))
        if not cond:
            fails.append(name)

    six = {code: stand_in("solid", False, rects_mask(r)) for code, r in ELEF.values()}
    ok("the six blocks: halves and top quarters stand in as 0x03, bottom quarters as 0x33",
       six == {0x11: 3, 0x12: 3, 0x13: 3, 0x14: 3, 0x15: 0x33, 0x16: 0x33}, six)
    ok("no stand-in hurts or is water", not any(hs.code_class(c) in ("hazard", "water") for c in six.values()))
    import hs_nav
    ok("raw 0x14 / 0x15 would hurt (why the swap is needed)", hs_nav.hurts(0x14) and hs_nav.hurts(0x15))
    ok("stand-ins: no hurt; bottom quarter is a wall with a +8 surface",
       not any(hs_nav.hurts(c) for c in six.values()) and hs.is_wall(0x33) and hs_nav.surface(0x33, 2, 0) == 40)
    ok("kinds: platform low / high, hazard, hazard-platform, oneway, player-only alias, empty water, pure",
       [stand_in("platform", False, rects_mask([(0, 8, 16, 16)])), stand_in("platform", False, rects_mask([(0, 0, 16, 4)])),
        stand_in("platform", True, rects_mask([(0, 0, 16, 4)])),
        stand_in("hazard", False, rects_mask([(0, 12, 16, 16)])), stand_in("hazard-platform", False, rects_mask([(0, 0, 16, 16)])),
        stand_in("oneway-wall-left", False, rects_mask([(0, 0, 16, 16)])), stand_in("player-only", alias=0x45),
        stand_in("solid", True, [0] * 256), stand_in("solid", False, None)] ==
       [0x31, 0x01, 0x09, 0x04, 0x05, 0x03, 0x45, 0x08, 0x03])
    ok("one-way ceiling: a head block with no floor, no wall", stand_in("oneway-ceiling") == 0x22 and hs_nav.head_block(0x22) and not hs.is_wall(0x22) and not hs_nav.has_floor(0x22))
    q14, q16 = "00FF" * 8 + "0000" * 8, "0000" * 8 + "00FF" * 8
    kc = parse_kinds("\n".join(["kinds 5", "shape 1 m a solid 0 " + q14, "shape 2 m b solid 0 " + q16, "stage S_K",
                               "row 1 11=1", "default_row 1", "grid 40 12", "cells 10 5 1 2 1", "end", ""]))["S_K"]
    gk = hs.Grid(40, 12, bytearray([0x10] * 480), bytearray(480), "synthetic")
    ok("kinds 5: per-cell shapes (cells ROW COL n n n) replace their 0x10 cells",
       kc.cells == {(5, 10): 3, (6, 10): 0x33, (7, 10): 3} and kc.apply(gk) == 3 and
       [gk.code(c, 10) for c in (4, 5, 6, 7, 8)] == [0x10, 3, 0x33, 3, 0x10], kc.cells)
    kr = parse_kinds("\n".join(["kinds 5", "shape 1 m a solid 0 " + q14, "shape 2 m b solid 0 " + q16, "stage S_R",
                                "row 1 10=1 11=1", "default_row 1", "grid 4 1", "cells 0 0 2 2 0 0", "end", ""]))["S_R"]
    gr = hs.Grid(4, 1, bytearray([0x10, 0x11, 0x10, 0x11]), bytearray(4), "synthetic")
    kr.apply(gr)
    ok("kinds 5: a cell's own shape wins over the room row for its code (0x10 and 0x11); entry 0 keeps the room's",
       [gr.code(c, 0) for c in range(4)] == [0x33, 0x33, 3, 3], [gr.code(c, 0) for c in range(4)])
    ok("level format 13: collision_shape_cells give the same stand-ins",
       level_table({"width": 40, "collision_shape_cells": [[10 * 40 + 5, "u", "quarter-bottom-left"]]}).cells == {(5, 10): 0x33})
    ok("hex mask: bit 15 is x 0, row 0 first",
       hex_mask("8000" + "0000" * 14 + "0001") == [1] + [0] * 254 + [1])
    # a kind file as kinds.files_text writes it: two stages, room rows, default row
    q14 = "00FF" * 8 + "0000" * 8        # (x 8-15, rows 0-7: quarter top right)
    q16 = "0000" * 8 + "00FF" * 8        # (quarter bottom right)
    spike = "0000" * 12 + "FFFF" * 4
    text = "\n".join(["kinds 1", "shape 1 enhanced-level-editor-features quarter-top-right solid 0 " + q14,
                      "shape 2 enhanced-level-editor-features quarter-bottom-right solid 0 " + q16,
                      "shape 3 spikes-mod low-spikes hazard 0 " + spike,
                      "stage S_A", "row 1 14=1 16=2", "row 2 14=3", "room 7 2", "default_row 1", "end",
                      "stage S_B", "row 1 15=2", "default_row 0", "room 3 1", "end", ""])
    st = parse_kinds(text)
    a, b = st.get("S_A"), st.get("S_B")
    ok("kind file: both stages read", a is not None and b is not None, sorted(st))
    ok("kind file: default row in rooms not listed; room 7's own row; codes outside the row stock",
       a and a.code(0, 0x14) == 0x03 and a.code(0, 0x16) == 0x33 and a.code(7, 0x14) == 0x04 and
       a.code(7, 0x16) is None and a.code(0, 0x13) is None and a.code(0, 0x04) is None)
    ok("kind file: default_row 0 leaves unlisted rooms stock", b and b.code(0, 0x15) is None and b.code(3, 0x15) == 0x33)
    ok("pick: by name, the only one, none when ambiguous",
       pick(st, "S_B") is b and pick({"X": a}, "") is a and pick(st, "") is None)
    # a grid with quarter blocks across the floor: raw, the walk sees a hazard; with the table, a step
    w, h = 40, 12
    codes, rooms = bytearray(w * h), bytearray(w * h)
    for x in range(w):
        codes[(h - 1) * w + x] = 0x03
    for x in (20, 21):
        codes[(h - 2) * w + x] = 0x16 if x == 20 else 0x14
    g = hs.Grid(w, h, bytearray(codes), bytearray(rooms), "synthetic")
    ok("raw grid: the quarter block reads as a hazard ahead", g.wall_ahead(20 * 16 - 10, (h - 1) * 16, 1)[2])
    n = a.apply(g)
    ok("table applied: 2 cells changed, no hazard ahead", n == 2 and g.shapes == 2 and not g.wall_ahead(20 * 16 - 10, (h - 1) * 16, 1)[2])
    ok("table applied: 0x16 -> 0x33, 0x14 -> 0x03", g.code(20, h - 2) == 0x33 and g.code(21, h - 2) == 0x03)
    ok("hs_stage.hazards_of: no hazard cells left", not any(hs.code_class(c) == "hazard" for c in g.codes))
    # level files: legacy codes with no table, a table row with another mod's shape
    lt = level_table({})
    ok("level, no table: 0x11-0x16 are the six blocks", [lt.code(5, c) for c in range(0x11, 0x17)] ==
       [3, 3, 3, 3, 0x33, 0x33] and lt.code(5, 0x17) is None)
    lt2 = level_table({"collision_shapes": [{"room": 4, "code": 0x17, "mod": "x", "shape": "quarter-bottom-left"},
                                            {"room": 4, "code": 0x18, "mod": "y", "shape": "my-ramp"}]})
    ok("level table: a room's rows over the legacy six; an unknown mod shape solid",
       lt2.code(4, 0x17) == 0x33 and lt2.code(4, 0x18) == 0x03 and lt2.code(4, 0x14) == 0x03 and lt2.code(1, 0x17) is None)
    lt3 = level_table({"collision_shapes": [{"room": 2, "code": c, "mod": "m", "shape": s} for c, s in (
        (0x17, "player-only-45"), (0x18, "oneway-floor"), (0x19, "oneway-wall-left"), (0x1A, "oneway-ceiling"),
        (0x1B, "player-only-zz"), (0x1C, ["bad"]))]})
    ok("level table: player-only stairs keep their alias, one-way kinds by id, bad ids solid",
       [lt3.code(2, c) for c in range(0x17, 0x1D)] == [0x45, 0x01, 0x03, 0x22, 0x03, 0x03],
       [lt3.code(2, c) for c in range(0x17, 0x1D)])
    # Grid.from_level / from_memory hooks
    tmp = tempfile.mkdtemp()
    import base64
    hit = bytearray()
    for i in range(w * h):
        hit += bytes((codes[i], 2))
    lp = os.path.join(tmp, "lv.json")
    json.dump({"width": w, "height": h, "hit": base64.b64encode(bytes(hit)).decode()}, open(lp, "w"))
    gl = hs.Grid.from_level(lp)
    ok("Grid.from_level swaps the quarter blocks", gl.code(20, h - 2) == 0x33 and gl.code(21, h - 2) == 0x03)
    fd = os.path.join(tmp, "features")
    os.makedirs(os.path.join(fd, "kinds"))
    open(os.path.join(fd, "kinds", "collision_shapes.txt"), "w").write(
        text.replace("stage S_B", "stage S_C"))
    old = {k: os.environ.pop(k, None) for k in ("HODSENSE_FEATURE_DATA", "HOD_FEATURE_DATA")}
    try:
        g2 = hs.Grid(w, h, bytearray(codes), bytearray(rooms), "memory")
        ok("live, no feature data: stock codes kept (the proxy runs no shapes)", apply_live(g2, None) == 0 and
           g2.code(21, h - 2) == 0x14)
        os.environ["HODSENSE_FEATURE_DATA"] = fd
        _cache.clear()

        class M:   # (two stages in the file: the name read from memory picks S_A)
            m = None
        import hs_menu
        real = hs_menu.stage_rows
        hs_menu.stage_rows = lambda mem: [("S_C",), ("S_A",)]
        M.u32 = lambda self, a: 0x82000000 if a == hs_menu.STAGE_MGR else 1
        try:
            n2 = apply_live(g2, M())
        finally:
            hs_menu.stage_rows = real
        ok("live, feature data set: the played stage's table applied", n2 == 2 and g2.code(21, h - 2) == 0x03, n2)
    finally:
        for k_, v_ in old.items():
            if v_ is None:
                os.environ.pop(k_, None)
            else:
                os.environ[k_] = v_
        _cache.clear()
    # another process's environment (the game's HOD_FEATURE_DATA): a child started with a known value
    if os.name == "nt":
        env = dict(os.environ, HOD_FEATURE_DATA=r"C:\some where\features")
        p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(20)"], env=env)
        try:
            got = {}
            for _ in range(20):
                got = process_env(p.pid)
                if got.get("HOD_FEATURE_DATA"):
                    break
                import time
                time.sleep(0.1)
            ok("process_env reads a child's HOD_FEATURE_DATA", got.get("HOD_FEATURE_DATA") == r"C:\some where\features",
               got.get("HOD_FEATURE_DATA"))
            ok("feature_dir falls back to the game's environment", feature_dir(p.pid) == r"C:\some where\features")
        finally:
            p.kill()
            p.wait()
            _cache.clear()
    print("hs_shapes selftest: %d failed" % len(fails))
    if fails:
        raise AssertionError("hs_shapes selftest failed: %s" % "; ".join(fails))
    return True


if __name__ == "__main__":
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    selftest()
