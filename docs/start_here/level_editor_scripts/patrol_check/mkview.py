"""The slide check's levels (2026-12-05: the user saw path enemies slide in a still picture): every class a path moves,
in view at once while the player stands at x 60 (out of every wake range; the camera then shows world x 0..~1970).
Each enemy on its own short ping-pong path at 60 px/s, pause 0.5 s, Resume on. Frames: PATROL_CROP=0,0,1280,720 (full
size), cut per enemy afterwards by its logged position.
  py -3.12 -I mkview.py fly    -> %TEMP%\\patrol_check\\vfly_level.json   (the 11 flyers, two rows, y 470 / 620)
  py -3.12 -I mkview.py walk   -> %TEMP%\\patrol_check\\vwalk_level.json  (walkers, bosses, copies, on the floor)
Run: PATROL_LEVEL=vfly (or vwalk) PATROL_CROP=0,0,1280,720 patrol_run.py <port> (steps "vfly" / "vwalk")."""
import base64
import copy
import json
import os
import sys

REPO = r"C:\Users\<you>\Desktop\HoD Map Editor"
WORK = os.path.join(os.environ["TEMP"], "patrol_check")
os.makedirs(WORK, exist_ok=True)
F, FEET, PLAYER_X = 46, 735, 60
FLY = ["DLL_FCbat", "eye", "DLL_FCbigbat", "harpy", "DLL_PSgaibon", "sf_bor", "DLL_FCcrow", "fu_he", "DLL_FuKetsugan",
       "imp", "majo"]
WALK = ["ya_skl", "@pskl", "axe_am", "@paxe", "succ", "@prep", "sakyu", "minoHD", "majo"]   # (+ the Witch, a
# flyer off the fly level's view)
CUSTOM = [{"id": "pskl", "base": "ya_skl", "name": "Patrol skeleton", "desc": "patrol path check", "bestiary": False},
          {"id": "paxe", "base": "axe_am", "name": "Patrol axe", "desc": "patrol path check", "bestiary": False,
           "gravity": 1.25},
          {"id": "prep", "base": "ya_skl", "name": "Path replace", "desc": "patrol check", "bestiary": False,
           "ai": {"mode": "replace", "level": "script",
                  "script": "state calm:\n    move path\n    if distance(player) < 200:\n        goto chase\n"
                            "state chase:\n    move toward player 1.5\n    if distance(player) > 450:\n"
                            "        goto calm\n"}}]

kind = sys.argv[1]
names = FLY if kind == "fly" else WALK
x0, x1 = 420, 1800   # (x 1800 + its path: the view's right edge is about x 1940)
step = (x1 - x0) / (len(names) - 1)
length = 120 if kind == "fly" else 110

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

paths, enemies = [], []
for k, nm in enumerate(names):
    x = int(x0 + k * step)
    y = (470 if k % 2 else 620) if kind == "fly" else 520 if nm == "majo" else FEET
    paths.append({"id": k + 1, "points": [[x, y], [x + length, y]], "mode": "pingpong", "speed": 60, "pause": 0.5,
                  "resume": True})
    enemies.append({"x": x << 1, "y": y, "name": nm, "flags": 1 if nm == "sakyu" else 0,   # (sakyu: "No disguise")
                    "params": "0000000000000000", "path": k + 1})
p = copy.deepcopy(base)
pl = [[(PLAYER_X << 1) | 1, FEET]] + [[((PLAYER_X + 16 * (i + 1)) << 1) | 1, FEET] for i in range(5)]
p["normal"].update(enemies=enemies, spawners=[], gimmicks=[], players=pl, paths=paths)
p.pop("hard", None)
p["hit"] = base64.b64encode(bytes(hit)).decode()
p["fg"] = base64.b64encode(bytes(fg)).decode()
lv = "v" + kind
p.update(tilesets=["stage00_00"], name="zz_test_patrol_" + lv, title="Enemy patrol path slide check (%s)" % kind,
         id="zztestpatrol" + lv, format=10, collision_ext=True, collision_shapes=[], former_names=[],
         custom_enemies=CUSTOM if kind == "walk" else [])
for k in ("package", "chapter", "stage"):
    p.pop(k, None)
json.dump(p, open(os.path.join(WORK, lv + "_level.json"), "w", encoding="utf-8"))
print("wrote", lv, [(e["name"], e["x"] >> 1, e["y"]) for e in enemies])
