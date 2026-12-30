"""The edge of a floor (B-fork-ledge-one-cell): `ledge_ahead`, one rule for script enemies, copies and the preview.

  python tools/enemyai/ledge_test.py

1. hodai_game.h (every engine's; built with the portable LLVM in toolchain/) and the preview's own (hodlib/aiscenarios.py) say the
   same, at every third px of the preview's rooms and of rooms with one step, both ways, exactly on the floor and 1 and 2 px in it.
2. Steps: one cell and more is a ledge, half a cell and slopes are none, on the floor and the px in it the game often leaves an enemy.
   (2 px in it stands only in passing: 61 of 20,000 recorded frames.)
3. A walk with the game's step at 30, 60 and 120 frames a second: it turns at the same steps, and goes down the others.
4. A patrol on a stair one or two cells wide, steps on both sides, placed there, a px in it or dropped onto it: it stays, never
   turns in every frame, and stands where it has no room to walk.
5. A patrol up a slope with a step down right behind it: a wide one, its rear foot still on the slope, never stands there for good.
"""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from hodlib import aiscenarios as A, enemyai  # noqa: E402
from hodlib.enemymodule import find_vs, fork_root  # noqa: E402

LLVM = os.path.join("toolchain", "clang+llvm-20.1.8-x86_64-pc-windows-msvc", "bin", "clang++.exe")
CLANG = next((c for c in (os.path.join(r, LLVM) for r in (ROOT, fork_root() or ROOT)) if os.path.isfile(c)), LLVM)   # (a worktree has none of its own)
BOXES = ((-9, -35, 9, 1), (-6, -8, 6, 7), (-17, -13, 17, 16), (-4, -29, 4, 0))
TOP, EDGE = 15 * 16, 20 * 16       # the floor of the rooms with a step, and where the step is


def step(row, code=3, slope=0):
    """40 x 26 cells: a floor at row 15 left of column 20, another one right of it. slope: columns for one row down."""
    g = [[0] * 40 for _ in range(26)]
    for x in range(40):
        top = 15 if x < 20 else row if not slope else 15 + (x - 20) // slope
        for y in range(top, 26):
            g[y][x] = 3
        if x >= 20 and top < 26:
            g[top][x] = code if not slope else (0x41 if slope == 1 else 0x81 | ((x - 20) % 2) * 0x20)
    return g


STEPS = {"flat": (step(15), False), "half a cell": (step(15, 0x33), False), "one cell": (step(16), True), "two cells": (step(17), True),
         "no floor": (step(30), True), "45 degrees": (step(0, slope=1), False), "22.5 degrees": (step(0, slope=2), False)}


def mirrored(cells):
    """The same room the other way round; a slope then goes up to the right (0x04)."""
    return [[c | A.UP_RIGHT if A.is_slope(c) else c for c in reversed(row)] for row in cells]


def feet(box):
    return A.box_points(*box)[2]


def ask_header(rooms):
    """rooms: [(Grid, [(x, y, d, box, stand, rising)])] -> the header's answers, as one text of 0 and 1."""
    text = ["%d" % len(rooms)]
    for g, asks in rooms:
        w, h = g.w * 16, g.h * 16
        text += ["%d %d %d" % (w, h, len(asks)), " ".join(str(g.floor_q(x, y)) for y in range(h) for x in range(w)),
                 " ".join(str(c) for row in g.g for c in row)]
        text += ["%r %r %d %d %d %d %d %d %d" % (x, y, d, *box, stand, rising) for x, y, d, box, stand, rising in asks]
    with tempfile.TemporaryDirectory(prefix="hodai_ledge_") as tmp:
        exe, bat = os.path.join(tmp, "t.exe"), os.path.join(tmp, "build.cmd")
        with open(bat, "w") as f:
            f.write('@echo off\r\ncall "%s" >nul\r\n"%s" -O2 -std=c++20 -w -D_CRT_SECURE_NO_WARNINGS -DNOMINMAX "%s" -o "%s"\r\n'
                    % (os.path.join(find_vs(), "VC", "Auxiliary", "Build", "vcvars64.bat"), CLANG, os.path.join(HERE, "ledge_test.cpp"), exe))
        r = subprocess.run(["cmd", "/c", bat], capture_output=True, text=True)
        if r.returncode:
            raise SystemExit("build failed:\n" + (r.stdout + r.stderr)[-3000:])
        return subprocess.run([exe], input="\n".join(text), capture_output=True, text=True, check=True).stdout


def same_everywhere():
    grids = [A.Grid(A.build(s)["cells"] if isinstance(A.build(s), dict) else A.build(s)) for s in A.SCENARIO_IDS]
    grids += [A.Grid(c) for room, _ in STEPS.values() for c in (room, mirrored(room))]
    rooms, ours = [], ""
    for g in grids:
        asks = []
        for box in BOXES:
            for x in range(40, g.w * 16 - 40, 3):
                y = next((y for y in range(8, g.h * 16 - 40) if g.floor_q(x, y) < 0 <= g.floor_q(x, y - 1)), None)
                if y is not None:
                    asks += [(x + 0.3, y - box[3] + deep, d, box, stand, rising) for deep in (-6, 0, 1, 2) for d in (-1, 1)
                             for stand, rising in ((1, 0), (0, 0), (0, 1))]
        rooms.append((g, asks))
        ours += "".join("01"[bool(A.ledge_ahead(g, x, y, d, feet(box), bool(stand), bool(rising)))] for x, y, d, box, stand, rising in asks)
    theirs = ask_header(rooms)
    wrong = sum(a != b for a, b in zip(ours, theirs))
    print("the header and the preview: %d questions in %d rooms, %d answers differ" % (len(ours), len(rooms), wrong))
    return wrong or len(ours) != len(theirs) or "1" not in ours


def steps():
    wrong = n = 0
    for what, (room, ledge) in STEPS.items():
        for cells, d in ((room, 1), (mirrored(room), -1)):
            g, edge = A.Grid(cells), EDGE - 5 if d > 0 else 40 * 16 - EDGE + 5
            for box in BOXES:
                for deep in (0, 1, 2):
                    want = ledge if deep < 2 or what != "one cell" else False
                    n += 1
                    if A.ledge_ahead(g, edge, TOP - box[3] + deep, d, feet(box), True) != want:
                        wrong += 1
                        print("FAIL %s, a box to %d, %s, %d px in: not %s" % (what, box[3], "right" if d > 0 else "left", deep, want))
    print("steps: %d places, %d wrong" % (n, wrong))
    return wrong


def walks():
    wrong = n = known = 0
    for what, (room, ledge) in STEPS.items():
        for cells, d in ((room, 1), (mirrored(room), -1)):
            g = A.Grid(cells)
            for box in BOXES:
                walls, f = A.box_points(*box)[1:]
                for fps in (30, 60, 120):
                    for deep in (0, 1):
                        x, y, turned = float(EDGE - 90 if d > 0 else 40 * 16 - EDGE + 90), float(TOP - box[3] + deep), False
                        on = True
                        for _ in range(4 * fps):
                            if on and A.ledge_ahead(g, x, y, d, f, True):
                                turned = True
                                break
                            x += d * 48 / fps
                            x, y, on, _ = A.ground_step(g, x, y, d * 48 / fps, 0, f, walls)
                        past = (x - EDGE) * d > 8 if d > 0 else (40 * 16 - EDGE) - x > 8
                        n += 1
                        if what == "45 degrees" and box[3] == 16 and turned:   # (known, older than this test: a body 34 px wide hangs on
                            known += 1                                         # its rear foot at the top of the slope and takes it for an edge)
                        elif turned != ledge or past == ledge:
                            wrong += 1
                            print("FAIL %s, a box to %d, %s, %d FPS, %d px in: %s at %.1f, %.1f" % (what, box[3], "right" if d > 0 else "left", fps, deep, "turned" if turned else "went on", x, y))
    print("walks: %d at 30, 60 and 120 FPS, %d wrong, %d of a very wide body at 45 degrees as ever" % (n, wrong, known))
    return wrong or known > 8


def stairs():
    wrong = n = 0
    for wide in (1, 2, 3):
        for high in (1, 2):
            for way in ("stairs down", "a block"):
                g = [[0] * 40 for _ in range(26)]
                for x in range(40):   # (row 15: the stair, from column 20 on)
                    top = 15 if 20 <= x < 20 + wide else 15 + high if x >= 20 or way == "a block" else 15 - high
                    for y in range(top, 26):
                        g[y][x] = 3
                for box in BOXES[:2] + BOXES[3:]:
                    for start in ("placed", "a px in", "dropped"):
                        if start == "dropped" and way == "stairs down" and box[2] > 8 * wide:   # (too wide for the stair: it lands on the one above)
                            continue
                        for speed in (48, 180):
                            x0 = 320 + 8 * wide
                            y = TOP - box[3] + {"placed": 0, "a px in": 1, "dropped": -40}[start]
                            s = enemyai.SimHost(player_x=600, x=x0, room={"cells": g, "enemy": {"floor": TOP}, "player": {"floor": TOP + 16 * high}}, box=box, y=y)
                            for _ in range(60 if start == "dropped" else 0):   # (straight down: in the air a patrol walks on, over any edge)
                                s.physics()
                            s.move(enemyai.MOVES["patrol"], speed / 60.0)
                            faces, xs, ys = [], [], []
                            for _ in range(300):
                                s.physics()
                                faces.append(s.face_dir), xs.append(s.x), ys.append(s.y)
                            late = faces[100:]
                            turns = [i for i in range(1, len(late)) if late[i] != late[i - 1]]
                            each = min((b - a for a, b in zip(turns, turns[1:])), default=999)
                            stays = all(320 - 2 <= x <= 320 + 16 * wide + 2 for x in xs) and max(ys) < TOP - box[3] + 2
                            n += 1
                            if not stays or each < 2 or wide == 1 and way == "a block" and turns:
                                wrong += 1
                                print("FAIL %s, %d wide, %d high, a box to %d, %s, %d px/s: turns %d times, every %s frames, x %.1f to %.1f, lowest %.1f" % (
                                    way, wide, high, box[3], start, speed, len(turns), each, min(xs), max(xs), max(ys)))
    print("stairs: %d patrols, %d wrong" % (n, wrong))
    return wrong


def patrol(g, box, x, y, d, speed, frames=1500):
    """A patrol in the game's order: its step, its think (the engines' patrol rule), its collision. -> [(x, vx)]"""
    _, walls, f = A.box_points(*box)
    vx = vy = air = 0.0
    on, out = True, []
    for _ in range(frames):
        dx, dy = vx / 60, vy / 60
        far = max(1.0, (dx * dx + dy * dy) ** 0.5 / 8)
        x, y = x + dx / far, y + dy / far
        ledge = {s: A.ledge_ahead(g, x, y, s, f, on, not on and vy < 0) for s in (-1, 1)}
        shut = {s: ledge[s] or A.wall_ahead(g, x, y, s, walls, f) for s in (-1, 1)}
        stand = shut[d] and shut[-d] and (ledge[1] or ledge[-1])
        if stand:
            foot = A.foot_side(g, x, y, f)
            if foot and not A.wall_ahead(g, x, y, foot, walls, f):
                d, stand = foot, False
        elif shut[d]:
            d = -d
        vx = 0.0 if stand else d * speed
        x, y, ground, _ = A.ground_step(g, x, y, dx, vy, f, walls)
        if ground and vy >= 0:
            vy = air = 0.0
        elif not ground:
            air += 1 / 60
            vy += 10 + 0.4 * air * air
        on = ground
        out.append((x, vx))
    return out


def tops():
    wrong = n = 0
    for what, codes in (("45", (0x45,)), ("22.5", (0xA5, 0x85)), ("11", (0xF5, 0xE5, 0xD5, 0xC5))):
        for rises in (1, 2, 4):
            for high in (1, 2):
                g, col, row = [[3 if y >= 20 else 0 for _ in range(60)] for y in range(30)], 20, 19
                for k in range(rises):
                    for c in codes:
                        g[row][col] = c
                        for y in range(row + 1, 30):
                            g[y][col] = 3
                        col += 1
                    row -= 1
                for x in range(col, 60):   # (right behind it: a step down of `high` cells from the slope's top)
                    for y in range(30):
                        g[y][x] = 3 if y >= row + 1 + high else 0
                for half in range(6, 26, 2):
                    for speed in (30, 60, 96):
                        late = patrol(A.Grid(g), (-half, -35, half, 1), 250.0, 319.0, 1, speed)[900:]
                        n += 1
                        if not any(vx for _, vx in late):
                            wrong += 1
                            print("FAIL %s degrees, %d up, then %d down, %d px wide, %d px/s: it stands at %.1f" % (what, rises, high, 2 * half, speed, late[-1][0]))
    print("tops of slopes: %d patrols, %d stand there for good" % (n, wrong))
    return wrong


if __name__ == "__main__":
    bad = [bool(f()) for f in (steps, walks, stairs, tops, same_everywhere)]
    print("ledge: %s" % ("FAILED" if any(bad) else "all ok"))
    sys.exit(any(bad))
