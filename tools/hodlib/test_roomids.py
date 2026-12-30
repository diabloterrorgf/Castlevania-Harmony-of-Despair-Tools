"""hodlib/roomids.py: editor room numbers -> game room ids (OPENHOD_ROOM_IDS.md section 2).

  py -3 -I tools/hodlib/test_roomids.py
Synthetic grids only; nothing is written."""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import roomids as ri  # noqa: E402

FAILS = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        FAILS.append(what)


def strip_level(n, room_w=10, gap=0, start=1):
    """n rooms in a row, each room_w cells wide (and 5 high), `gap` empty cells between them; room numbers from start."""
    w = n * (room_w + gap)
    g = np.zeros((5, w), np.uint32)
    for i in range(n):
        g[:, i * (room_w + gap):i * (room_w + gap) + room_w] = start + i
    return g


def valid(g, a, special=()):
    """R1/R2/R3-R5 hold for the assignment a on grid g."""
    geo = ri.room_geometry(g)
    conf = ri.conflicts(geo)
    for r, near in conf.items():
        for q in near:
            if a.mapping[r] == a.mapping[q]:
                return "rooms %d and %d are close and share id %d" % (r, q, a.mapping[r])
    ids = {}
    for r in special:
        if r in a.mapping:
            ids.setdefault(a.mapping[r], []).append(r)
    mem = {}
    for r, gid in a.mapping.items():
        mem.setdefault(gid, []).append(r)
    for r in special:
        if r in a.mapping and len(mem[a.mapping[r]]) != 1:
            return "special room %d shares id %d" % (r, a.mapping[r])
    if not all(1 <= v <= 255 for v in a.mapping.values()):
        return "id out of 1..255"
    return None


# identity at 255 rooms or fewer
g = strip_level(255)
a = ri.assign(g)
check(a.identity and all(a.mapping[r] == r for r in range(1, 256)), "255 rooms: identity")
g = strip_level(40)
a = ri.assign(g, {5: "boss"})
check(a.identity and a.mapping == {r: r for r in range(1, 41)}, "40 rooms: identity, special rooms change nothing")
check(ri.assign(np.zeros((3, 3), np.uint32)).mapping == {}, "no rooms: empty")

# numbered above 255 but fewer than 256 rooms: compact 1..n in order
g = strip_level(3, start=300)
a = ri.assign(g)
check(not a.identity and a.mapping == {300: 1, 301: 2, 302: 3}, "3 rooms numbered 300-302: ids 1-3 in order")

# 300 touching rooms in a row: ids differ for neighbours and rooms closer than 40 cells; far rooms reuse
g = strip_level(300, room_w=10)
a = ri.assign(g)
check(valid(g, a) is None, "300 rooms in a row: R1/R2 hold (%s)" % valid(g, a))
check(len(set(a.mapping.values())) <= 255 and len(set(a.mapping.values())) < 300, "300 rooms: ids are reused")
# 10-cell rooms: a room conflicts with the 4 rooms each side (gap 30 cells < 40, the fifth is 40 apart): 5 colours
check(len(set(a.mapping.values())) <= 6, "300 rooms of 10 cells need about 5 ids (%d used)" % len(set(a.mapping.values())))
check(abs(a.mapping[1] - a.mapping[2]) != 0 and a.mapping[1] != a.mapping[2], "neighbouring rooms differ")
far = [r for r in range(2, 301) if a.mapping[r] == a.mapping[1]]
check(far and min(far) - 1 >= 5, "room 1's id returns no sooner than 5 rooms (50 cells) away: %s" % far[:3])

# a room exactly 40 cells away may share, 39 may not
g = np.zeros((3, 100), np.uint32)
g[:, 0:10] = 1
g[:, 49:60] = 2      # gap = 49 - 9 - 1 = 39 cells
g[:, 50 + 40:] = 3   # irrelevant extra
check(ri.conflicts(ri.room_geometry(g))[1] >= {2}, "39 cells apart: conflict")
g = np.zeros((3, 100), np.uint32)
g[:, 0:10] = 1
g[:, 50:60] = 2      # gap = 50 - 9 - 1 = 40 cells
check(ri.conflicts(ri.room_geometry(g))[1] == set(), "40 cells apart: may share")
g = np.zeros((90, 4), np.uint32)   # vertical gap counts as well (Chebyshev: either axis)
g[0:10, :] = 1
g[50:60, :] = 2
check(ri.conflicts(ri.room_geometry(g))[1] == set(), "40 cells apart vertically: may share")

# own ids for special rooms; they are never shared
g = strip_level(300, room_w=10)
special = {r: "boss" for r in (7, 100, 250, 299)}
a = ri.assign(g, special)
check(valid(g, a, special) is None, "special rooms keep ids of their own (%s)" % valid(g, a, special))
check(sorted(a.mapping[r] for r in special) == [1, 2, 3, 4], "special rooms take the first ids")
check(a.own == set(special), "own = the special rooms")

# budget: too many own ids
special = {r: "enemySwitch" for r in range(1, 256)}
try:
    ri.assign(strip_level(300), special)
    check(False, "255 own rooms in a 300-room level: error")
except ri.RoomIdError as e:
    check("id of their own" in str(e) and "enemySwitch" in str(e), "255 own rooms: error names them (%s)" % str(e)[:60])
# not enough shared ids left: 300 touching rooms in one block need more than 1 shared id
g = np.zeros((30, 30), np.uint32)   # 900 one-cell rooms, all within 40 cells of each other: 900 ids would be needed
g[:] = np.arange(1, 901, dtype=np.uint32).reshape(30, 30)
try:
    ri.assign(g)
    check(False, "900 rooms close together: error")
except ri.RoomIdError as e:
    check("no game id is left" in str(e), "900 close rooms: budget error")

# room number out of range
g = np.zeros((2, 2), np.uint32)
g[0, 0] = 70000
try:
    ri.assign(g)
    check(False, "room 70000: error")
except ri.RoomIdError:
    check(True, "room 70000: error")

# shape budget: rooms with 9 shapes each can't share an id with another such room (18 > 16)
g = strip_level(300, room_w=10)
shapes = {r: {("m", "s%d" % (r % 2 * 9 + k)) for k in range(9)} for r in range(1, 301)}   # odd rooms and even rooms differ
a = ri.assign(g, shapes_of=shapes)
mem = {}
for r, gid in a.mapping.items():
    mem.setdefault(gid, set()).update(shapes[r])
check(valid(g, a) is None and all(len(v) <= 16 for v in mem.values()), "shape sets of a shared id fit in 16 codes")

# special_rooms: boss rooms, enemies by kind, spawners, enemySwitch
g = strip_level(5, room_w=10)   # rooms 1..5 side by side, cells x 0..49
cell = lambda room: dict(x=(room * 10 - 5) * 16 * 2, y=3 * 16 + 8)   # (the enemy x field = pixel << 1)
pr = {"boss_room": 2, "boss_rooms_more": [4],
      "custom_enemies": [{"id": "abc", "base": "own"}, {"id": "bos", "base": "DLL_FCbat", "boss": True}],
      "normal": {"enemies": [dict(name="zombi", **cell(1)), dict(name="wdrag", **cell(3)),
                             dict(name="@abc", **cell(5)), dict(name="FAFNI", **cell(1))],
                 "spawners": [], "gimmicks": []},
      "hard": {"enemies": [], "spawners": [{"x1": 20 * 16, "y1": 0, "x2": 22 * 16, "y2": 40, "name": "sf_bor"}],
               "gimmicks": [{"x": 1 * 16, "y": 32, "name": "enemySwitch"}]}}
sp = ri.special_rooms(pr, g)
check(set(sp) == {1, 2, 3, 4, 5}, "special rooms: boss, more, wdrag, spawner, switch, custom (%s)" % sorted(sp))
pr = {"normal": {"enemies": [], "spawners": [{"x1": 30 * 16, "y1": 0x4000, "x2": 32 * 16, "y2": 0x4000 + 40, "name": "sf_cond"}], "gimmicks": []}}
check(set(ri.special_rooms(pr, g)) == {4}, "a spawner with a condition in y1 bits 14-15 still marks its room")
pr = {"normal": {"enemies": [dict(name="zombi", **cell(1)), dict(name="skl", **cell(2))], "spawners": [], "gimmicks": []}}
check(ri.special_rooms(pr, g) == {}, "ordinary enemies need no own id")
pr = {"boss_room": 9, "normal": {"enemies": [dict(name="@bos", **cell(2)), dict(name="zombi", x=-5, y=0)]}}
check(set(ri.special_rooms(pr, g)) == {2, 9}, "a custom boss is special; an enemy outside the grid is ignored")

# to_game: ids and shape codes
hit = np.zeros(6, np.uint32)
hit[:] = [(300 << 8) | 0x03, (301 << 8) | 0x11, (301 << 8) | 0x12, (310 << 8) | 0x11, (310 << 8) | 0x13, 0]
mp = {300: 1, 301: 2, 310: 2}   # rooms 301 and 310 share id 2
rows = {(301, 0x11): ("elef", "half-left"), (301, 0x12): ("elef", "half-right"),
        (310, 0x11): ("elef", "quarter"), (310, 0x13): ("elef", "half-left")}
game, table = ri.to_game(hit, mp, rows, {})
cells = [(int(v) >> 8, int(v) & 0xFF) for v in game]
check(cells[0] == (1, 3) and cells[5] == (0, 0), "to_game: plain cell, empty cell")
check(cells[1] == (2, 0x11) and cells[2] == (2, 0x12), "to_game: the first room keeps its codes")
check(cells[3][0] == 2 and cells[3][1] not in (0x11, 0x12) and cells[3][1] in ri.SHAPE_CODES,
      "to_game: a clashing code gets a free one (%s)" % hex(cells[3][1]))
check(cells[4] == (2, 0x11), "to_game: the same shape shares the code of the first room's (half-left = 0x11)")
want = {(t["room"], t["code"]): (t["mod"], t["shape"]) for t in table}
check(want[(2, 0x11)] == ("elef", "half-left") and want[(2, 0x12)] == ("elef", "half-right")
      and want[(2, cells[3][1])] == ("elef", "quarter") and len(table) == 3, "to_game: table of the game ids (%s)" % table)
# a stray 0x17 (no shape) in a room whose merged id has no 0x17 shape stays; one that matches the table becomes 0x07
hit = np.array([(300 << 8) | 0x17, (301 << 8) | 0x11], np.uint32)
g2, t2 = ri.to_game(hit, {300: 1, 301: 1}, {(301, 0x11): ("elef", "half-left")}, {})
check(int(g2[0]) == (1 << 8) | 0x17, "to_game: a stray code no shape uses stays")
hit = np.array([(300 << 8) | 0x11, (301 << 8) | 0x11], np.uint32)   # 300 is a stray 0x11? it has no row and legacy has none
g2, t2 = ri.to_game(hit, {300: 1, 301: 1}, {(301, 0x11): ("elef", "half-left")}, {})
check(int(g2[0]) == (1 << 8) | 0x01, "to_game: a stray code that the merged id uses as a shape turns plain (0x11 -> 0x01)")
# legacy codes (no row): the default shape
hit = np.array([(300 << 8) | 0x11], np.uint32)
g2, t2 = ri.to_game(hit, {300: 1}, {}, {0x11: ("elef", "half-left")})
check(int(g2[0]) == (1 << 8) | 0x11 and t2 == [{"room": 1, "code": 0x11, "mod": "elef", "shape": "half-left"}],
      "to_game: legacy default code")

print("%d failure(s)" % len(FAILS))
sys.exit(1 if FAILS else 0)
