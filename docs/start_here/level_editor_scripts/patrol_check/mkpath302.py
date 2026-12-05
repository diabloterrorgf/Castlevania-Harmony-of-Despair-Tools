"""Owed game test 302's level (ENEMY_PATROL_PATHS.md §8): the test mod zz-path-enemy's scripted bats (make_path302_mod.py)
on mklevel.py's open room (floor row 46, feet y 735, the player at x 248, far left):
  A "@lpath" (Lua) at x 600 y 640 on path 1, pingpong 560 <-> 760 at y 640, 60 px/s, pause 1.0 s;
  B "@lpath" (Lua) at x 1000 y 640 with no path (control: hod.enemy_path answers nil, it holds still);
  C "@wpath" (WASM, flying) at x 1300 y 600 on path 2, a loop round the box 1300-1460 x 600-680, 60 px/s, pause 0.5 s.
No Hard layer (Hard plays Normal's). Written to %TEMP%\\patrol_check\\p302_level.json.
  py -3.12 -I mkpath302.py"""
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
        hit[2 * i + 1] = 1   # (one room)
        if 1 <= y < F and 1 <= x < W - 1:
            hit[2 * i] = 0
            fg[4 * i:4 * i + 4] = empty_fg

paths = [{"id": 1, "points": [[560, 640], [760, 640]], "mode": "pingpong", "speed": 60, "pause": 1.0, "resume": True},
         {"id": 2, "points": [[1300, 600], [1460, 600], [1460, 680], [1300, 680]], "mode": "loop", "speed": 60,
          "pause": 0.5, "resume": True}]
enemies = [{"x": 600 << 1, "y": 640, "name": "@lpath", "flags": 0, "params": "0000000000000000", "path": 1},
           {"x": 1000 << 1, "y": 640, "name": "@lpath", "flags": 0, "params": "0000000000000000"},
           {"x": 1300 << 1, "y": 600, "name": "@wpath", "flags": 0, "params": "0000000000000000", "path": 2}]
p = copy.deepcopy(base)
pl = [[(248 << 1) | 1, FEET]] + [[((300 + 24 * i) << 1) | 1, FEET] for i in range(5)]
p["normal"].update(enemies=enemies, spawners=[], gimmicks=[], players=pl, paths=paths)
p.pop("hard", None)
p["hit"] = base64.b64encode(bytes(hit)).decode()
p["fg"] = base64.b64encode(bytes(fg)).decode()
p.update(tilesets=["stage00_00"], name="zz_test_patrol_p302", title="Scripted enemy patrol path test (302)",
         id="zztestpatrolp302", format=10, collision_ext=True, collision_shapes=[], former_names=[],
         custom_enemies=[{"id": "lpath", "base": "mod:zz-path-enemy/DLL_ZzPtL", "name": "", "desc": "", "bestiary": True},
                         {"id": "wpath", "base": "mod:zz-path-enemy/DLL_ZzPtW", "name": "", "desc": "",
                          "bestiary": True}])
for k in ("package", "chapter", "stage"):
    p.pop(k, None)
json.dump(p, open(os.path.join(WORK, "p302_level.json"), "w", encoding="utf-8"))
print("wrote", WORK)
