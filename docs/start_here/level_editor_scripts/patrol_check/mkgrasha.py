"""The Glasya Labolas path fixes' game check (ENEMY_PATROL_PATHS.md §8): one Glasya Labolas on mklevel.py's floor
(feet y 735) on path 1, ping-pong 650 <-> 1000, pause 0.5 s, Resume on; the player starts at x 248, far out of its
sight box (dx -200..180). It should hop along the path by its own lunge (no slide), then fight when the player comes
near, and once the player has been out of its sight for 3 s go back to hopping along its path.
Written to %TEMP%\\patrol_check\\grasha_level.json.   py -3.12 -I mkgrasha.py"""
import base64
import copy
import json
import os

REPO = r"C:\Users\<you>\Desktop\HoD Map Editor"
WORK = os.path.join(os.environ["TEMP"], "patrol_check")
os.makedirs(WORK, exist_ok=True)
F, FEET = 46, 735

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

paths = [{"id": 1, "points": [[650, FEET], [1000, FEET]], "mode": "pingpong", "speed": 60, "pause": 0.5, "resume": True}]
enemies = [{"x": 800 << 1, "y": FEET, "name": "grasha", "flags": 0, "params": "0000000000000000", "path": 1}]
p = copy.deepcopy(base)
pl = [[(248 << 1) | 1, FEET]] + [[((300 + 24 * i) << 1) | 1, FEET] for i in range(5)]
p["normal"].update(enemies=enemies, spawners=[], gimmicks=[], players=pl, paths=paths)
p.pop("hard", None)
p["hit"] = base64.b64encode(bytes(hit)).decode()
p["fg"] = base64.b64encode(bytes(fg)).decode()
p.update(tilesets=["stage00_00"], name="zz_test_patrol_grasha", title="Glasya Labolas path test",
         id="zztestpatrolgrasha", format=10, collision_ext=True, collision_shapes=[], former_names=[], custom_enemies=[])
for k in ("package", "chapter", "stage"):
    p.pop(k, None)
json.dump(p, open(os.path.join(WORK, "grasha_level.json"), "w", encoding="utf-8"))
print("wrote", WORK)
