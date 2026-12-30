"""Two of Order of Ecclesia put together picture by picture (enemyimport.pictured(), "posed" in the book): the White Dragon's body, and at the end the tongue of
the Cave Troll as it whirls.

In its own game the dragon is a root that never moves, 16 links and a head, all on one line that sways: link n stands n times a step away from the root, and the
step itself swings to the side and up and down, each link a bit later than the one before. A pose is eight numbers:
  (step ahead, step down, how far the step swings ahead, and up and down, both waves in turns, how far the head looks down in degrees, its jaw 0 to 4)
The same poses stand in white_dragon.lua, which needs them for what hurts: change both. Each attack begins and ends where the swaying does, so that no picture
jumps; the original starts its attacks anywhere in its swaying. Measures and times are the original's (read in its code), rounded where poses have to meet.
"""
import math

LINKS = 16
BREATH, LUNGE, BALLS = 24, 32, 60                 # (ticks until it stands still before each attack)
DOWN = (0, 20, 40, 60)                            # (the lunge: degrees down from straight ahead)
LOOKS = (-30, 0, 30)                              # (its head while it spits: degrees down)
TURN = 65536


def _jaw(k):                                      # it opens its mouth, and then it trembles
    return min(k // 2, 4) if k < 10 else 3 + k // 2 % 2


def sway(k):
    return 6 + math.sin(2 * math.pi * k / 256), 0, 2, 2.5, k / 128, k / 64, 0, 0


def breath_1(k):                                  # comes to rest, its mouth open
    s = k - k * k / (2 * BREATH)
    return 5, 0, 2 * (1 - k / BREATH), 2.5, .5 + s / 128, s / 64, 0, _jaw(k)


def breath_2(k):
    return breath_1(BREATH)[:7] + (3 + k // 2 % 2,)


def breath_3(k):                                  # its head sweeps down, up and back
    return breath_1(BREATH)[:6] + (45 * math.sin(2 * math.pi * k / 64), 3)


def breath_4(k):
    return 5 + k / 52, 0, 2 * min(1, k / 16), 2.5, .59375 + k / 128, .1875 + k / 64, 0, max(0, 3 - k // 4)


def lunge_1(k):                                   # draws itself together
    return max(2.5, 5 - k / 8), 0, 2 - k / 16, 2.5, .5 + k / 128, k / 64, 0, 0


def lunge_2(k):
    return 2.5, 0, 0, 2.5, .75, .5 + k / 60, 0, (0, 1, 2, 3, 2, 1)[k // 2 % 6] if k < 24 else 0


def lunge_3(k, down):                             # stretched out, as long as it is
    a, u = math.radians(down), k / 2
    return 2.5 + u * math.cos(a), u * math.sin(a), 0, 2.5 * (1 - k / 16), .75, .5, 0, min(3, k // 2)


def lunge_4(k, down):
    a, u = lunge_3(16, down), k / 32
    return a[0] + (6 - a[0]) * (1 - (1 - u) ** 3), a[1] * (1 - u), 2 * u, 2.5 * u, .75 + k / 128, .5 + k / 64, 0, max(0, 3 - k // 2)


def balls_1(k):
    s = k - k * k / (2 * BALLS)
    return 5, 0, 2 * (1 - k / BALLS), 2.5, .5 + s / 128, (k + s) / 128, 0, _jaw(k)


def balls_2(k, look):                             # with each ball it draws its neck back once
    return 5, 0, -2.5 * abs(math.sin(math.pi * k / 32)), 2.5, .25, .703125 + k / 128, look, max(0, 3 - k % 32 // 2) if k % 32 < 16 else min(3, (k % 32 - 16) // 2)


def balls_3(k, after):                            # after so many balls more than a multiple of 4
    from_, u = (.703125 + after / 4) % 1, k / 32
    far = 1 - from_ if from_ < .9 else 2 - from_
    return 5 + u, 0, 2 * min(1, k / 16), 2.5, .75 + k / 128, from_ + far * u, 0, max(0, 3 - k // 2)


def place(pose, n):
    """Where link n is (the head: LINKS), from the root: pixels ahead and down."""
    x, y, wide, high, a, b = pose[:6]
    return n * (x + wide * math.sin(2 * math.pi * (a + n / 16))), n * (y + high * math.sin(2 * math.pi * (b + n / 32)))


# name: (its pose, ticks, ticks a picture)
ANIMS = {"sway": (sway, 192, 3), "breath_1": (breath_1, BREATH, 4), "breath_2": (breath_2, 4, 2), "breath_3": (breath_3, 64, 4), "breath_4": (breath_4, 52, 4),
         "lunge_1": (lunge_1, LUNGE, 4), "lunge_2": (lunge_2, 60, 4), "balls_1": (balls_1, BALLS, 4)}
for _i, _d in enumerate(DOWN):
    ANIMS["lunge_3_%d" % _i] = (lambda k, d=_d: lunge_3(k, d), 16, 2)
    ANIMS["stretched_%d" % _i] = (lambda k, d=_d: lunge_3(16, d), 60, 60)
    ANIMS["lunge_4_%d" % _i] = (lambda k, d=_d: lunge_4(k, d), 32, 4)
for _i, _d in enumerate(LOOKS):
    ANIMS["balls_2_%d" % _i] = (lambda k, d=_d: balls_2(k, d), 128, 4)
for _i in range(4):
    ANIMS["balls_3_%d" % _i] = (lambda k, d=_i: balls_3(k, d), 32, 4)


# The Cave Troll's tongue while it whirls: an arc of a circle that begins in its mouth. It gets longer and bends tighter as it comes out, and both go back again.
# cave_troll.lua lays what hurts along the same arc: change both.
TONGUE, ROOT, ARC, GROWS, BENDS, WHIRL = 32, 5, 6, 84, 1.875, 22.5         # (ticks; pixels from its middle to where the arc begins; how long it is at first and how much longer it gets; degrees it bends a pixel at the most; degrees it whirls a tick)
HAZE, COLUMN, PIECE = 6, 2, 6                     # (the red it leaves behind it: of 31; drawn in columns of so many pixels; the tongue in pieces of so many, at the most)


def tongue(k, late=0, pieces=None):
    """The ends of its pieces after k ticks: [(x, y)] from the middle of the troll, which looks left and whirls head down. late: degrees the whole arc lags."""
    out, turn = math.sin(math.pi * k / TONGUE), math.radians(late)
    bend, long = math.radians(BENDS) * max(out, 0.01), ARC + GROWS * out
    pieces = pieces or math.ceil(long / PIECE)
    to = [turn + bend * long * i / pieces for i in range(pieces + 1)]
    return [(-ROOT * math.cos(turn) - (math.sin(a) - math.sin(turn)) / bend, -ROOT * math.sin(turn) - (math.cos(turn) - math.cos(a)) / bend) for a in to]


def swept(now, before):
    """The area between two curves, as columns: [(x, top, bottom)]."""
    three = [t for i in range(len(now) - 1) for t in ((now[i], now[i + 1], before[i]), (now[i + 1], before[i], before[i + 1]))]
    out = []
    for x in range(math.floor(min(p[0] for t in three for p in t) / COLUMN) * COLUMN, math.ceil(max(p[0] for t in three for p in t)), COLUMN):
        at, runs = x + COLUMN / 2, []
        for t in three:
            cut = [a[1] + (b[1] - a[1]) * (at - a[0]) / (b[0] - a[0]) for a, b in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])) if min(a[0], b[0]) <= at < max(a[0], b[0])]
            if cut:
                runs.append((min(cut), max(cut)))
        merged = []
        for a, b in sorted(runs):
            if merged and a <= merged[-1][1] + 0.01:
                merged[-1][1] = max(b, merged[-1][1])
            else:
                merged.append([a, b])
        out += [(x, round(a), round(b)) for a, b in merged if round(b) > round(a)]
    return out


def tongue_steps(of):
    """of: {"body": its own picture, "piece": a level piece of the tongue: its upper row light, its lower row dark, their border at its point}"""
    out, long = [], of["long"]
    for k in range(TONGUE):
        joints, parts = tongue(k), []
        for (a, b), (c, d) in zip(joints, joints[1:]):
            each = math.hypot(c - a, d - b)
            x, y = (c - a) / each, (d - b) / each
            parts.append({"frame": of["piece"], "at": [round(a), round(b)], "m": [round(4096 * v) for v in (x * (each + 1) / long, y * 1.5, y * (each + 1) / long, -x * 1.5)]})
        for x, top, bottom in swept(joints, tongue(k - 1, WHIRL, len(joints) - 1)) if k else ():
            parts.append({"frame": of["piece"], "at": [x + COLUMN, top], "m": [0, 4096 * COLUMN, round(4096 * (bottom - top) / long), 0], "cut": [-COLUMN, 0], "alpha": HAZE})
        out.append([1, parts + [{"frame": of["body"]}], of["box"]])
    return out


def steps(name, of):
    """[[ticks, [part, ...], box], ...] of an animation, looking left, from its root. of: {"link": the picture of a link, "box": the head's box}"""
    if name == "tongue":
        return tongue_steps(of)
    pose, ticks, every = ANIMS[name]
    out = []
    for k in range(0, ticks, every):
        now = pose(k + every // 2 if every > 2 else k)
        x, y = place(now, LINKS)
        parts = [{"frame": now[7], "at": [round(-x), round(y)], "turn": round(-now[6] / 360 * TURN) % TURN}]
        for n in range(LINKS):                       # (the one at its root lies on top)
            a, b = place(now, n)
            parts.append({"frame": of["link"], "at": [round(-a), round(b)]})
        box = of["box"]
        out.append([every, parts, [round(box[0] - x), round(box[1] + y), round(box[2] - x), round(box[3] + y)]])
    return out
