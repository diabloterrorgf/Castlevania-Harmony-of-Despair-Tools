"""Group Switch Example: doors and mirrors that open when enemies are beaten (docs/research/ENEMY_GATES.md).

Writes "examples/levels/Group Switch Example.json"; the release package ships it (tools/make_package.py
EXAMPLE_LEVELS) and the editor copies it into projects/ once (server.py add_example_levels). Base-game content only; one room on
test_level_bosses' floor, 24 rows taller (176 x 72 cells; floor row 70, feet y 1119). Left to right:
  x 120        player start
  x 400, 520   two zombies in switch group 1
  x 640        enemySwitch "Waits for group 1", send on; the bossDoor at x 704 is linked under it
  x 880        a zombie in switch group 2
  x 960        enemySwitch "Waits for group 2", send on; the warpMirror at x 1040 (Behaviour "off until switched on",
               one way to x 1400) is linked under it
  col 75       a wall up to the ceiling: past it only through the mirror
The level needs the game mod Enhanced Level Editor Features (the level asks for it by itself).
Run:  python examples/build_group_switch_example.py"""
import base64
import copy
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from hodlib import gamepieces   # noqa: E402  (what is Chapter 1's own is named in the file, not copied)
NAME = "Group Switch Example"
UUID = "266ef528-9d69-43b3-af07-0b9991807c83"   # fixed: a rebuild keeps the level's identity (UUID_IDENTITY_DESIGN)
UP = 24       # rows added under the ceiling: 176 x 72 cells, over the editor's minimum 120 x 68 (the game's view)
F = 46 + UP   # floor row (solid)
FEET = 735 + 16 * UP   # feet y on that floor
WALL = 75     # the column of the full-height wall

BASE = os.path.join(ROOT, "projects", "test_level_bosses.json")   # (a test level of ours: the public source leaves it out)
if not os.path.isfile(BASE):
    raise SystemExit("this script starts from projects/test_level_bosses.json, which is not in this copy of the source")
p = json.load(open(BASE, encoding="utf-8"))
W, H0 = p["width"], p["height"]
layers = {k: bytearray(base64.b64decode(p[k])) for k in ("hit", "fg", "bg")}
wall_fg = bytes(layers["fg"][0:4])
empty_fg = bytes(layers["fg"][4 * (2 * W + 2):4 * (2 * W + 2) + 4])
for k, b in layers.items():   # (row 1 again UP times, under row 0)
    n = len(b) // (W * H0)
    layers[k] = b[:W * n] + b[W * n:2 * W * n] * UP + b[W * n:]
H = H0 + UP
hit, fg = layers["hit"], layers["fg"]
for y in range(H):
    for x in range(W):
        i = y * W + x
        hit[2 * i + 1] = 1   # (one room)
        if 1 <= y < F and 1 <= x < W - 1:   # (the letters and ledges go: one floor)
            hit[2 * i] = 0
            fg[4 * i:4 * i + 4] = empty_fg
for y in range(1, F):
    i = y * W + WALL
    hit[2 * i] = 0x03
    fg[4 * i:4 * i + 4] = wall_fg


def zombie(px, gates):
    return {"x": (px << 1), "y": FEET, "name": "zombi", "flags": 0, "params": "0" * 16, "gates": gates}


def hexw(*w):
    return "".join("%08x" % (v & 0xFFFFFFFF) for v in w)


MID = "00" * 10
GROUP = 0x45470000   # ("EG" in word 1: the switch waits for that group)
SWON = 0x53574F4E    # ("SWON" in word 3: the mirror is off until switched on)
enemies = [zombie(400, [1]), zombie(520, [1]), zombie(880, [2])]
gimmicks = [
    {"name": "enemySwitch", "x": 640, "y": FEET - 35, "params": hexw(1, GROUP | 1), "mid": MID, "flags": 0},   # send on
    {"name": "+bossDoor", "x": 704, "y": FEET, "params": hexw(0, 0x3F800000), "mid": MID, "flags": 0},
    {"name": "enemySwitch", "x": 960, "y": FEET - 35, "params": hexw(1, GROUP | 2), "mid": MID, "flags": 0},
    {"name": "+warpMirror", "x": 1040, "y": FEET, "params": hexw(1400, FEET, 1, SWON), "mid": MID, "flags": 0},
]
players = [[(120 << 1) | 1, FEET]] + [[((136 + 16 * i) << 1) | 1, FEET] for i in range(5)]
for m in ("normal", "hard"):
    p[m].update(enemies=copy.deepcopy(enemies), spawners=[], gimmicks=copy.deepcopy(gimmicks), players=players)
for k, b in layers.items():
    p[k] = base64.b64encode(bytes(b)).decode()
p["uuid"] = UUID
p.update(height=H, name=NAME, title="Group Switch\nExample", boss_room=0)
for k in ("package", "chapter", "stage", "id"):
    p.pop(k, None)
out = os.path.join(ROOT, "examples", "levels", NAME + ".json")
gamepieces.write(out, gamepieces.link(p))
print("written", out)
