"""The Enemy Maker's preview (enemyai.SimHost) walks as the engine does (B-em-preview-patrol-walks-off-ledges).

    py -3 tools/hodlib/test_preview_walk.py

A patrol, a patrol and a chase on a leash, in rooms with a ledge, a pit, a wall and a slope: every frame's place in the preview beside
that of the same script in the engine. The engine here is the compiled module of an enemy made from scratch on our interpreter,
under the game's own rules (scratch/m3world.py); OpenHoD's own host does the same bit for bit (the fork's test_enemyhost.cpp)."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from hodlib import aiscenarios as A, enemyai  # noqa: E402
from hodlib.scratch import aidiff, hosttrace, m3world  # noqa: E402

FRAMES = 900
MOVES = {"a patrol": (0, "patrol"), "a patrol on a leash": (60, "patrol"), "a chase on a leash": (60, "toward")}
# (room, move): what the walk has to show, so that the comparison is about something. t: turns, lo / hi: how far left / right
SEEN = {
    ("ledge", "a patrol"): lambda t, lo, hi: t == 1 and -56 < lo < -30 and hi > 600,          # turns at the ledge
    ("ledge", "a patrol on a leash"): lambda t, lo, hi: t >= 6 and -56 < lo < -30 and 57 < hi <= 60,   # and at the leash's other end
    ("ledge", "a chase on a leash"): lambda t, lo, hi: t == 0 and -60 <= lo < -57,
    ("pit", "a patrol"): lambda t, lo, hi: t == 1 and lo > -100,
    ("wall", "a patrol"): lambda t, lo, hi: t == 1 and lo > -110,
    ("wall", "a patrol on a leash"): lambda t, lo, hi: t >= 6 and lo < -57 and hi > 57,
    ("wall", "a chase on a leash"): lambda t, lo, hi: t == 0 and -60 <= lo < -57,
    ("slope2_down", "a patrol"): lambda t, lo, hi: lo < -200,                                  # a slope is no ledge
}
FAILS = []


def check(ok, what, more=""):
    print(("ok   " if ok else "FAIL ") + what + ("" if ok else "\n     " + str(more)))
    if not ok:
        FAILS.append(what)


def walks(room_id, move):
    """(the preview's places, the engine's), (x, y) from where it starts, frame by frame."""
    leash, how = MOVES[move]
    room = A.build(room_id)
    x = float(room["enemy"]["x"])
    y = A.grid_of(room).surface(int(x), max(0, room["enemy"]["floor"] - 40)) - 1.0
    player = float(room["player"]["x"])
    src = "state a:\n%s    move %s 1.3\n    wait 100\n" % ("    leash %d\n" % leash if leash else "", "toward player" if how == "toward" else how)
    world = m3world.World(hosttrace.build(src, {})[1], room, x, y, face=room["face"], player=(player, y - 20))
    engine = [(f.x - x, f.y - y) for f in world.run(FRAMES + 1)][1:]   # (its first frame only begins)
    sim = enemyai.SimHost(room=room, x=x, y=y, player_x=player, box=list(aidiff.BOX), face=room["face"], half_width=aidiff.BOX[2])
    sim.leash(leash)
    sim.move(enemyai.MOVES[how], 1.3)
    preview = []
    for _ in range(FRAMES):
        sim.physics()
        preview.append((sim.x - x, sim.y - y))
    return preview, engine


def main():
    for (room, move), seen in SEEN.items():
        preview, engine = walks(room, move)   # (on slopes the two round the height differently, by up to a pixel)
        n = next((i for i, (p, e) in enumerate(zip(preview, engine)) if abs(p[0] - e[0]) > 0.1 or abs(p[1] - e[1]) > 1.01), None)
        check(n is None, "%s, %s: the preview goes where the engine goes" % (room, move), n is not None and "frame %d: preview %.1f, %.1f, engine %.1f, %.1f" % ((n,) + preview[n] + engine[n]))
        xs = [e[0] for e in engine]
        steps = [b - a for a, b in zip(xs, xs[1:]) if b != a]
        got = sum(a * b < 0 for a, b in zip(steps, steps[1:])), min(xs), max(xs)
        check(seen(*got), "%s, %s: the engine's walk shows it" % (room, move), "%d turns, %.1f to %.1f" % got)
    print("%d failed" % len(FAILS) if FAILS else "all passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
