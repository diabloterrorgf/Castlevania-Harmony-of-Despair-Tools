"""Owed game test 303's level (ENEMY_PATROL_PATHS.md §8, "extend" copies hand back with `move path`): one Enemy Maker
Skeleton copy with an `extend` AI (mkphase2.py's CHASE_BACK: calm -> chase when the player is within 220 px, chase ->
back when they are over 500 px away, back says `move path`) on path 1, ping-pong 1200 <-> 1450 on mklevel.py's floor
(feet y 735), and a stock Skeleton far right as a control on path 2 (1900 <-> 2150). The copy is penned (walls at x 1136 and 1504); the player
starts at x 248, walks right to the pen (it chases), then runs back left: it should go back onto its path and on along it.
Written to %TEMP%\\patrol_check\\h303_level.json.   py -3.12 -I mk303.py"""
import base64
import copy
import json
import os

REPO = r"C:\Users\<you>\Desktop\HoD Map Editor"
WORK = os.path.join(os.environ["TEMP"], "patrol_check")
os.makedirs(WORK, exist_ok=True)
F, FEET = 46, 735
CHASE_BACK = ("state calm:\n    if distance(player) < 220:\n        goto chase\n"
              "state chase:\n    move toward player 1.5\n    if distance(player) > 500:\n        goto back\n"
              "state back:\n    move path\n    if distance(player) < 220:\n        goto chase\n")

base = json.load(open(os.path.join(REPO, "projects", "test_level_bosses.json"), encoding="utf-8"))
W, H = base["width"], base["height"]
hit = bytearray(base64.b64decode(base["hit"]))
fg = bytearray(base64.b64decode(base["fg"]))
empty_fg = bytes(fg[4 * (2 * W + 2):4 * (2 * W + 2) + 4])
for y in range(H):
    for x in range(W):
        i = y * W + x
        hit[2 * i + 1] = 1
        if 1 <= y < F and 1 <= x < W - 1:
            hit[2 * i] = 0
            fg[4 * i:4 * i + 4] = empty_fg

# (the pen: walls 7 cells high at cells 71 and 94, x 1136-1152 and 1504-1520, so the copy can't follow the player out
# and they can get over 500 px away; the floor cell's code makes them solid)
solid = hit[2 * (F * W + 10)]
for y in range(F - 7, F):
    for x in (71, 94):
        hit[2 * (y * W + x)] = solid
paths = [{"id": 1, "points": [[1200, FEET], [1450, FEET]], "mode": "pingpong", "speed": 60, "pause": 0.5, "resume": True},
         {"id": 2, "points": [[1900, FEET], [2150, FEET]], "mode": "pingpong", "speed": 60, "pause": 0.5, "resume": True}]
enemies = [{"x": 1300 << 1, "y": FEET, "name": "@pext", "flags": 0, "params": "0000000000000000", "path": 1},
           {"x": 2000 << 1, "y": FEET, "name": "ya_skl", "flags": 0, "params": "0000000000000000", "path": 2}]
p = copy.deepcopy(base)
pl = [[(248 << 1) | 1, FEET]] + [[((300 + 24 * i) << 1) | 1, FEET] for i in range(5)]
p["normal"].update(enemies=enemies, spawners=[], gimmicks=[], players=pl, paths=paths)
p.pop("hard", None)
p["hit"] = base64.b64encode(bytes(hit)).decode()
p["fg"] = base64.b64encode(bytes(fg)).decode()
p.update(tilesets=["stage00_00"], name="zz_test_patrol_h303", title="Enemy patrol path hand-back test (303)",
         id="zztestpatrolh303", format=10, collision_ext=True, collision_shapes=[], former_names=[],
         custom_enemies=[{"id": "pext", "base": "ya_skl", "name": "Path extend", "desc": "patrol check",
                          "bestiary": False, "ai": {"mode": "extend", "level": "script", "script": CHASE_BACK}}])
for k in ("package", "chapter", "stage"):
    p.pop(k, None)
json.dump(p, open(os.path.join(WORK, "h303_level.json"), "w", encoding="utf-8"))
print("wrote", WORK)
