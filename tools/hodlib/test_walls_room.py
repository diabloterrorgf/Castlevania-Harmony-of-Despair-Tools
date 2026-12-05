"""build_package.walls_room_notes: a cloned flyer that says `walls on` where its body box (enemyclone.FLY_BOX) does
not fit gets a note; one that fits, a walker, an AI without `walls on` and an empty level get none.

  .venv/Scripts/python.exe -I tools/hodlib/test_walls_room.py
Synthetic levels only; nothing is written."""
import base64
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import build_package as bp, enemyclone  # noqa: E402

FAILS = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        FAILS.append(what)


def level(ceiling_row, base, script, x=300, y=735, mode="replace"):
    w, h = 40, 48
    hit = np.zeros(w * h, "<u2")
    for cx in range(w):
        hit[46 * w + cx] = 0x03   # floor row 46 (y 736)
        hit[47 * w + cx] = 0x03
        if ceiling_row is not None:
            hit[ceiling_row * w + cx] = 0x03
    for cy in range(h):   # walls at cols 0 and 39
        hit[cy * w] = hit[cy * w + w - 1] = 0x03
    p = {"width": w, "height": h, "hit": base64.b64encode(hit.tobytes()).decode(),
         "custom_enemies": [{"id": "t1", "name": "Test flyer", "base": base, "ai": {"mode": mode, "script": script}}],
         "normal": {"enemies": [{"x": x << 1, "y": y, "name": "@t1"}]}, "hard": {"enemies": []}}
    return p, hit, w, h


def notes(*a, **k):
    p, hit, w, h = level(*a, **k)
    return bp.walls_room_notes(p, hit, w, h)


WALLS = "state start:\n    walls on\n    gravity on\n"
g = "DLL_PSgaibon"
l, t, r, b = enemyclone.fly_box(g)
check(b - t == 72, "Gaibon's walls-on box is 72 px tall (FLY_BOX)")
n = notes(41, g, WALLS)   # 64 px between the ceiling (row 41) and the floor (row 46)
check(len(n) == 1 and "72" in n[0] and "64" in n[0] and "Test flyer" in n[0], "Gaibon under a 64 px ceiling: a note")
check(notes(40, g, WALLS) == [], "Gaibon under an 80 px ceiling: no note")
check(notes(None, g, WALLS) == [], "Gaibon in the open: no note")
check(notes(41, "DLL_FCbat", WALLS) == [], "a bat fits under the same 64 px ceiling: no note")
check(notes(41, g, "state start:\n    move stop\n") == [], "no `walls on` in the AI: no note")
check(notes(41, "DLL_FCzombi", WALLS) == [], "a walker (box of its own): no note")
check(notes(41, g, "state start:\n    # walls on\n") == [], "`walls on` in a comment: no note")
p, hit, w, h = level(41, g, WALLS)
p["hard"]["enemies"] = list(p["normal"]["enemies"])
check(len(bp.walls_room_notes(p, hit, w, h)) == 1, "the same placement on normal and hard: one note")
check(notes(41, g, WALLS, mode="original") == [], "an \"original\" copy (no AI installed): no note")
check(notes(41, "armc02", WALLS) == [], "a base-game copy: no note")
check(bp.walls_room_notes({"width": 2, "height": 2}, np.zeros(4, "<u2"), 2, 2) == [], "no enemies: no notes")
print("FAILED: %d" % len(FAILS) if FAILS else "all passed")
sys.exit(1 if FAILS else 0)
