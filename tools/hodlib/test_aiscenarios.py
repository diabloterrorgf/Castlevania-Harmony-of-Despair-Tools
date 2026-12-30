"""The preview rooms' collision (aiscenarios): floors, walls and a body's step on the ground, in small made-up rooms.

    py -3 tools/hodlib/test_aiscenarios.py"""
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from hodlib import aiscenarios as A  # noqa: E402

FAILS = []
BOX = (-10, -20, 10, 23)   # (its feet points are 22 px below its position: on a floor at 64 it stands at y 41)


def check(got, want, what):
    ok = got == want
    print(("ok   " if ok else "FAIL ") + what + ("" if ok else "\n     %r, expected %r" % (got, want)))
    if not ok:
        FAILS.append(what)


def room(*rows):
    """A Grid from rows of text: . air, # block, \\ and / 45° slopes, 1 2 a two-cell slope down to the right."""
    codes = {".": 0, "#": 3, "\\": 0x41, "/": 0x45, "1": 0x81, "2": 0xA1}
    return A.Grid([[codes[c] for c in row] for row in rows])


FLAT = room("......#.", "......#.", "......#.", "......#.", "########", "########")


def cells():
    check([FLAT.floor_q(20, y) for y in (63, 64, 70, 79, 80, 95, 96)], [0, -1, -7, -16, -17, -32, -17],
          "a floor's depth: the point's cell and the one above count")
    check((FLAT.cell(-1, 0), FLAT.cell(20, 96), FLAT.surface(20)), (3, 3, 64), "outside is a block; the floor's surface")
    # one cell with air above it and a block below: where the ground is at columns 0, 5 and 15 (16 = the cell's top)
    for code, want in ((0x41, [16, 21, 31]), (0x45, [31, 26, 16]), (0x81, [16, 18, 23]), (0xA1, [24, 26, 31]),
                       (0xF5, [31, 30, 28]), (0x49, [16, 21, 31]), (0x23, [16] * 3), (0x21, [16] * 3), (0x33, [24] * 3),
                       (0xFF, [16] * 3), (0x43, [32] * 3), (2, [32] * 3)):
        g = A.Grid([[0], [code], [3]])
        check([g.surface(x) for x in (0, 5, 15)], want, "the ground on a cell 0x%02X" % code)
    g = A.Grid([[0], [0x41], [3]])
    check((g.floor_q(5, 28), g.floor_q(5, 28, 1)), (-8, 0), "a slope is no floor when only walls count")
    for code, want in ((3, (-5, 12, -5, 12)), (0xFF, (-5, 12, -5, 12)), (0x23, (-5, 12, 0, 0)), (0x33, (0, 0, -5, 12)),
                       (0x41, (0,) * 4), (0x43, (0,) * 4), (1, (0,) * 4)):
        g = A.Grid([[0, code, 0]])
        check(tuple(g.wall(20, y, right) for y in (8, 9) for right in (True, False)), want, "the push out of 0x%02X" % code)
    check([A.is_slope(c) for c in (0x41, 0x47, 0xFD, 0x4B, 0xB1, 0xFF, 3)], [True] * 3 + [False] * 4, "which codes are slopes")


def boxes():
    check(A.box_points(*BOX), ((0, -19), [(10, 19), (10, 3), (10, -13)], [(0, 22), (-10, 22), (10, 22)]), "a body's points")
    check(A.box_points(-7, 0, 8, 10), ((0, 1), [(8, 5)], [(0, 9), (-8, 9), (7, 9)]), "a low, uneven box: one wall point")
    check(A.box_points(-60, -8, 60, 8)[1:], ([(25, 0)], [(0, 7), (-25, 7), (25, 7)]), "a wide box: 25 px at most")
    check([A.end_adjust(p) for p in (-5, 12, 0)], [-4, 11, 0], "a push is one px short")


def steps():
    _, walls, feet = A.box_points(*BOX)

    def step(g, x, y, dx=0.0, vy=0.0):
        return A.ground_step(g, x, y, dx, vy, feet, walls)
    check(step(FLAT, 40.0, 41.0, 1.0), (40.0, 41.0, True, False), "walking on a flat floor")
    check(step(FLAT, 40.0, 44.5, 0.0, 3.0), (40.0, 42.5, True, False), "landing: up out of the floor")
    check(step(FLAT, 40.0, 44.5, 0.0, -1.0), (40.0, 44.5, True, False), "rising: the floor does not lift it")
    check(step(FLAT, 40.0, 30.0, 1.0, 2.0), (40.0, 30.0, False, False), "in the air")
    check(step(FLAT, 90.0, 41.0, 2.0), (85.0, 41.0, True, True), "a wall pushes it back")
    check(step(FLAT, 90.0, 41.0), (90.0, 41.0, True, False), "no push while it stands still")
    down = room("........", "........", "........", "........", "###\\....", "####\\...", "########")
    check([step(down, 56.0, 49.0, dx)[1] for dx in (1.0, 0.0, -1.0)], [50.0, 49.0, 49.0], "a 45° slope: down with it, up as it is")
    up = room("........", "........", "........", "........", "..../###", ".../####", "########")
    check([step(up, 72.0, 48.0, dx)[1] for dx in (-1.0, 0.0, 1.0)], [49.0, 48.0, 48.0], "the same the other way round")
    flat2 = room("........", "........", "........", "........", "###12...", "########")
    check([step(flat2, 56.0, 45.0, dx)[1] for dx in (1.0, 2.0, -1.0)], [45.5, 46.0, 45.0], "a two-cell slope: half a px per px")


def walks(step, how):
    """Bodies walk about in every preview room at random speeds: always on the ground, never lost in it."""
    rnd = random.Random(1227)
    _, walls, feet = A.box_points(*BOX)
    for sid in A.SCENARIO_IDS:
        r = A.build(sid)
        g, x, vy, worst = A.grid_of(r), float(r["enemy"]["x"]), 0.0, 0
        y = r["enemy"]["floor"] - 23.0
        for i in range(600):
            if i % 60 == 0:
                dx = rnd.choice((-1, 1)) * rnd.uniform(0.5, 3.0)
            x, y, grounded, _ = step(g, x + dx, y + vy, dx, vy, feet, walls)
            vy = 0.0 if grounded else min(vy + 0.3, 6.0)
            worst = min(worst, g.floor_q(x, y + 22))
        check((worst >= -3, y > 0), (True, True), "a walk in the room %s (%s)" % (sid, how))


if __name__ == "__main__":
    cells()
    boxes()
    from hodlib import gamestep
    if hasattr(gamestep, "ground_step"):
        steps()
        walks(A.ground_step, "as in the game")
    else:
        print("skip the game's own step: gamestep.py is still locked (build OpenHoD once)")
    walks(A._plain_step, "without gamestep.py")
    print("%d failed" % len(FAILS) if FAILS else "all passed")
    sys.exit(1 if FAILS else 0)
