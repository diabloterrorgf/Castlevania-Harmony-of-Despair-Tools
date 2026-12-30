"""Room ids for levels with more than 255 rooms (docs/research/OPENHOD_ROOM_IDS.md section 2, task T-le-room-id-reuse).

The game's room id is one byte (map format, collision handles, DLC module ABI), so a level can have 255 rooms at most.
The Level Editor lifts that limit by keeping its own room numbers (1..65535, "editor rooms") in the project and giving
every room a game id 1..255 only when the level is exported:

* a level whose highest room number is 255 or less: room n keeps id n (identity, nothing else changes);
* a level whose rooms number 255 or fewer but are numbered higher: the rooms are renumbered 1..n in order (every room
  has an id of its own, so no rule can be broken);
* otherwise ids are reused where the game can't tell two rooms apart (rules R1-R5, OPENHOD_ROOM_IDS.md section 1):
    R1  rooms that touch get different ids,
    R2  rooms that share an id are at least SHARE_GAP_CELLS (40 cells = 640 px) apart (Chebyshev gap between their
        bounding boxes; every distance gate the RE found is smaller),
    R3  boss rooms (the level's boss_room and boss_rooms_more, rooms holding a boss enemy) have an id of their own,
    R4  rooms holding an enemySwitch or a spawner / enemy group have an id of their own,
    R5  rooms holding an enemy with an ungated "a player is in my room" test (White Dragon, Skeleton Gunman, Succubus,
        Ukobach, Mummy, Frankenstein, a custom enemy of the level) have an id of their own,
    and the custom collision shapes of the rooms that share an id must fit in the 16 shape codes (shapes.js
    SHAPE_PER_ROOM): a room whose shapes would not fit joins another id, else gets one of its own.

Everything here is pure (numpy only); build_package.apply_room_ids wires it into the export.
"""
import json

import numpy as np

from .stage import g_px, x_px, y_px

MAX_GAME_ROOMS = 255
SHARE_GAP_CELLS = 40            # R2: 640 px between bounding boxes
SHAPE_CODES = tuple(range(0x10, 0x20))
SHAPE_PER_ROOM = len(SHAPE_CODES)
MAX_EDITOR_ROOM = 0xFFFF

# R3 (exe bosses, DLC bosses; all lower case) and R5 (ungated room tests, RE 2.2 / 2.3).
BOSS_NAMES = frozenset(n.lower() for n in (
    "x1dr00", "x1dr01", "dra3", "asyu", "brau", "fafni", "last", "puppet", "death",
    "DLL_FcDracula", "DLL_PsBeel", "DLL_Region", "DLL_Ryukotsu", "DLL_FCdeath"))
UNGATED_NAMES = frozenset(n.lower() for n in (
    "wdrag", "fu_sg", "sakyu", "DLL_PSukobach", "DLL_FCmummy", "DLL_FCfranc"))
SWITCH_GIMMICKS = frozenset(("enemyswitch",))
PLACEMENT_MODES = ("normal", "hard")   # (the Survival layer's placements are added by modes_of)


class RoomIdError(ValueError):
    """The level needs more than 255 game room ids (or has a room number out of range)."""


def project_hit(project, n):
    """The level's collision layer as packed u32 cells (room << 8 | collision code): the project's "hit32" (levels
    with a room above 255) or its u16 "hit"."""
    import base64
    raw32, raw16 = project.get("hit32"), project.get("hit")
    if raw32:
        a = np.frombuffer(base64.b64decode(raw32), "<u4")
    elif raw16:
        a = np.frombuffer(base64.b64decode(raw16), "<u2").astype(np.uint32)
    else:
        a = np.zeros(n, np.uint32)
    if a.size != n:
        raise ValueError("layer size %d != %d cells" % (a.size, n))
    return a


def modes_of(project):
    try:
        from .survivalarena import PLACEMENT_MODES as modes
    except Exception:  # noqa: BLE001 (stand-alone use)
        modes = PLACEMENT_MODES
    return [m for m in modes if isinstance(project.get(m), dict)]


def _cell_room(rooms2d, cx, cy):
    h, w = rooms2d.shape
    if 0 <= cx < w and 0 <= cy < h:
        return int(rooms2d[cy, cx])
    return 0


def special_rooms(project, rooms2d):
    """{editor room: reason} for the rooms that need an id of their own (R3-R5)."""
    out = {}

    def mark(room, why):
        if room:
            out.setdefault(int(room), why)
    for key, why in (("boss_room", "the boss room"),):
        v = project.get(key)
        if isinstance(v, int) and not isinstance(v, bool):
            mark(v, why)
    more = project.get("boss_rooms_more")
    for r in more if isinstance(more, list) else []:
        if isinstance(r, int) and not isinstance(r, bool):
            mark(r, "an extra boss room")
    for e in project.get("boss_rooms") if isinstance(project.get("boss_rooms"), list) else []:   # (OpenHoD's boss rooms)
        r = e.get("room") if isinstance(e, dict) else None
        if isinstance(r, int) and not isinstance(r, bool):
            mark(r, "a boss room (Rules panel)")
    custom = {c.get("id"): c for c in project.get("custom_enemies") or [] if isinstance(c, dict)}
    for mode in modes_of(project):
        q = project[mode]
        for e in q.get("enemies") or []:
            try:
                cx, cy = x_px(int(e["x"])) // 16, (y_px(int(e["y"])) - 8) // 16
            except (KeyError, TypeError, ValueError):
                continue
            room = _cell_room(rooms2d, cx, cy)
            name = str(e.get("name", ""))
            low = name.lower()
            if e.get("boss"):
                mark(room, "a stage boss (%s)" % name)
            elif name.startswith("@"):
                c = custom.get(name[1:]) or {}
                mark(room, "a custom boss (%s)" % name if c.get("boss") else "a custom enemy (%s)" % name)
            elif low in BOSS_NAMES:
                mark(room, "the boss %s" % name)
            elif low in UNGATED_NAMES:
                mark(room, "%s (it tests \"a player is in my room\" at any distance)" % name)
        for s in q.get("spawners") or []:
            try:
                x1, x2 = sorted((int(s["x1"]) // 16, int(s["x2"]) // 16))
                y1, y2 = sorted((y_px(int(s["y1"])) // 16, y_px(int(s["y2"])) // 16))   # (bits 14-15: co-op/solo condition)
            except (KeyError, TypeError, ValueError):
                continue
            h, w = rooms2d.shape
            box = rooms2d[max(0, y1):min(h, y2 + 1), max(0, x1):min(w, x2 + 1)]
            for r in np.unique(box) if box.size else ():
                mark(r, "a spawner or enemy group (%s)" % s.get("name", ""))
        for g in q.get("gimmicks") or []:
            name = str(g.get("name", "")).lstrip("+")
            if name.lower() in SWITCH_GIMMICKS:
                try:
                    mark(_cell_room(rooms2d, g_px(int(g["x"])) // 16, g_px(int(g["y"])) // 16), "an enemySwitch")
                except (KeyError, TypeError, ValueError):
                    pass
    return out


def room_geometry(rooms2d):
    """{room: (x0, y0, x1, y1, cells)} (cell coordinates, x1/y1 inclusive) of every room present."""
    h, w = rooms2d.shape
    flat = rooms2d.reshape(-1).astype(np.int64)
    idx = np.nonzero(flat)[0]
    if not idx.size:
        return {}
    r = flat[idx]
    xs, ys = idx % w, idx // w
    order = np.argsort(r, kind="stable")
    r, xs, ys = r[order], xs[order], ys[order]
    cuts = np.nonzero(np.diff(r))[0] + 1
    starts = np.concatenate(([0], cuts))
    ends = np.concatenate((cuts, [r.size]))
    out = {}
    for a, b in zip(starts, ends):
        out[int(r[a])] = (int(xs[a:b].min()), int(ys[a:b].min()), int(xs[a:b].max()), int(ys[a:b].max()), int(b - a))
    return out


def conflicts(geo, gap=SHARE_GAP_CELLS):
    """{room: set of rooms it can't share an id with}: bounding boxes closer than `gap` cells (R1 is covered: touching
    rooms have a gap of 0)."""
    rooms = sorted(geo)
    n = len(rooms)
    if not n:
        return {}
    box = np.array([geo[r][:4] for r in rooms], np.int64)
    out = {}
    for i, r in enumerate(rooms):
        dx = np.maximum(0, np.maximum(box[:, 0] - box[i, 2] - 1, box[i, 0] - box[:, 2] - 1))
        dy = np.maximum(0, np.maximum(box[:, 1] - box[i, 3] - 1, box[i, 1] - box[:, 3] - 1))
        near = np.nonzero(np.maximum(dx, dy) < gap)[0]
        out[r] = {rooms[j] for j in near if j != i}
    return out


class Assignment:
    """mapping {editor room: game id}; identity: room n keeps id n; own: editor rooms with an id of their own."""

    def __init__(self, mapping, identity, own, reasons=None):
        self.mapping, self.identity, self.own, self.reasons = mapping, identity, own, reasons or {}

    def to_json(self):
        return {"format": 1, "identity": self.identity, "rooms": {str(k): v for k, v in sorted(self.mapping.items())},
                "own": sorted(self.own)}

    def dumps(self):
        return json.dumps(self.to_json(), sort_keys=True, indent=1)


def assign(rooms2d, special=None, shapes_of=None, gap=SHARE_GAP_CELLS):
    """The game id of every editor room of the grid `rooms2d` (u32 room numbers, 0 = outside).

    special   {room: reason}: rooms with an id of their own (special_rooms).
    shapes_of {room: set of shape keys}: the custom collision shapes of a room; rooms that share an id must have at
              most SHAPE_PER_ROOM different shapes between them.
    Raises RoomIdError when the ids don't suffice (the message names the rooms with an id of their own)."""
    special = special or {}
    shapes_of = shapes_of or {}
    geo = room_geometry(rooms2d)
    rooms = sorted(geo)
    if not rooms:
        return Assignment({}, True, set())
    if rooms[-1] > MAX_EDITOR_ROOM:
        raise RoomIdError("room number %d is out of range (1-%d)" % (rooms[-1], MAX_EDITOR_ROOM))
    if rooms[-1] <= MAX_GAME_ROOMS:
        return Assignment({r: r for r in rooms}, True, set(rooms))
    if len(rooms) <= MAX_GAME_ROOMS:   # numbered high but few: every room gets an id of its own
        return Assignment({r: i + 1 for i, r in enumerate(rooms)}, False, set(rooms))
    own = [r for r in rooms if r in special]
    if len(own) >= MAX_GAME_ROOMS:
        raise RoomIdError(_budget_message(own, special, "%d rooms need an id of their own" % len(own)))
    conf = conflicts(geo, gap)
    mapping = {r: i + 1 for i, r in enumerate(own)}
    pool_first = len(own) + 1
    members = {}          # shared id -> list of rooms
    shapes = {}           # shared id -> set of shape keys
    rest = [r for r in rooms if r not in special]
    rest.sort(key=lambda r: (-len(conf[r]), -geo[r][4], r))   # (most constrained first)
    for r in rest:
        need = shapes_of.get(r, set())
        if len(need) > SHAPE_PER_ROOM:
            raise RoomIdError("room %d has %d custom collision shapes: a room holds at most %d"
                              % (r, len(need), SHAPE_PER_ROOM))
        placed = None
        for gid in range(pool_first, MAX_GAME_ROOMS + 1):
            mem = members.get(gid)
            if mem is None:
                placed = gid
                break
            if any(m in conf[r] for m in mem):
                continue
            if len(shapes[gid] | need) > SHAPE_PER_ROOM:
                continue
            placed = gid
            break
        if placed is None:
            raise RoomIdError(_budget_message(own, special, "no game id is left for room %d (255 ids: %d rooms have "
                                              "an id of their own, the rest need more than %d shared ids)"
                                              % (r, len(own), MAX_GAME_ROOMS - len(own))))
        members.setdefault(placed, []).append(r)
        shapes.setdefault(placed, set()).update(need)
        mapping[r] = placed
    return Assignment(mapping, False, set(own), {r: special[r] for r in own})


def _budget_message(own, special, head):
    names = ["%d (%s)" % (r, special[r]) for r in own[:12]]
    more = "" if len(own) <= 12 else ", and %d more" % (len(own) - 12)
    return "%s. Rooms with an id of their own: %s%s. Give fewer rooms bosses, switches, spawners or custom enemies, " \
           "or merge rooms." % (head, ", ".join(names), more)


def room_shape_keys(hit, rows, legacy):
    """{editor room: set of (mod, shape)} for the cells holding a custom shape code.
    rows: {(room, code): (mod, shape)} (the project's table); legacy: {code: (mod, shape)} (codes with no row)."""
    out = {}
    lo = hit & 0xFF
    sel = (lo >= SHAPE_CODES[0]) & (lo <= SHAPE_CODES[-1])
    for v in np.unique(hit[sel]).tolist():
        room, code = v >> 8, v & 0xFF
        key = rows.get((room, code)) or legacy.get(code)
        if key:
            out.setdefault(room, set()).add(tuple(key))
    return out


def to_game(hit, rooms_map, rows, legacy, cells=None):
    """(u16 game cells, rows of the game table) from the packed editor cells: the room byte is the game id and the
    custom shape codes of rooms that share an id are renumbered so each (id, code) names one shape.
    rows: {(editor room, code): (mod, shape)}; the result's rows: [{"room": id, "code": c, "mod": m, "shape": s}].
    cells: the indices of per-cell shapes' cells (OPENHOD_LIMITS.md §5.3): they keep code 0x10 and stay out of the
    renumbering, and a game id holding one gives 0x10 to no room shape."""
    rooms = (hit >> 8).astype(np.int64)
    lut = np.zeros(MAX_EDITOR_ROOM + 1, np.int64)
    for r, g in rooms_map.items():
        lut[r] = g
    gid = lut[rooms]
    lo = (hit & 0xFF).astype(np.int64)
    out_lo = lo.copy()
    sel = (lo >= SHAPE_CODES[0]) & (lo <= SHAPE_CODES[-1]) & (rooms > 0)
    taken = {}                           # game id -> {code: key}
    if cells:
        idx = np.fromiter(cells, np.int64, len(cells))
        sel = sel.copy()
        sel[idx] = False
        for g in set(gid[idx].tolist()):
            taken[g] = {0x10: None}      # (the per-cell marker: no room shape of this game id gets it)
    table = {}
    if sel.any():
        pairs = np.unique(np.stack((gid[sel], rooms[sel], lo[sel])), axis=1).T.tolist()
        newcode = {}                     # (editor room, code) -> code
        # rooms that keep their codes first (the identity of a level without sharing never changes a code)
        for g, r, c in pairs:
            key = rows.get((r, c)) or legacy.get(c)
            if key is None:
                continue
            key = tuple(key)
            t = taken.setdefault(g, {})
            same = next((cc for cc, k in t.items() if k == key), None)
            if same is not None:
                newcode[(r, c)] = same
            elif c not in t:
                t[c] = key
                newcode[(r, c)] = c
            else:
                free = next((x for x in SHAPE_CODES if x not in t), None)
                if free is None:
                    raise RoomIdError("game room id %d needs more than %d shape codes" % (g, SHAPE_PER_ROOM))
                t[free] = key
                newcode[(r, c)] = free
        for g, t in taken.items():
            for c, k in t.items():
                if k is not None:
                    table[(g, c)] = {"room": g, "code": c, "mod": k[0], "shape": k[1]}
        for (r, c), nc in newcode.items():
            if nc != c:
                m = sel & (rooms == r) & (lo == c)
                out_lo[m] = nc
        # a stray 0x1N with no shape (the game reads it as 0x0N) must not become a shape of a shared id's table
        stray = sel & ~np.isin(rooms * 256 + lo, [r * 256 + c for (r, c) in newcode])
        for i in np.nonzero(stray)[0]:
            if (int(gid[i]), int(out_lo[i])) in table:
                out_lo[i] = int(out_lo[i]) & 0x0F
            elif int(out_lo[i]) == 0x10 and taken.get(int(gid[i]), {}).get(0x10, 1) is None:
                out_lo[i] = 0x00             # (the per-cell marker of a game id with per-cell shapes: plain air)
    game = ((gid << 8) | out_lo).astype(np.uint16)
    return game, [table[k] for k in sorted(table)]
