"""The sign some casters of Order of Ecclesia draw in the air: streaks of light rush together, a disc grows out of them and turns, paler ones spread out from it, rays
shoot out on all sides, and in the middle stands a glyph. One picture law for all of them, by time alone, written by us after what it looks like; the book says for each
which glyph, which colours, where and for how long (an entry's "sign"):
  "page", "glyph": the sheet with the glyph and its picture; "white": the row of its white; "disc": the disc's picture; "row": the row of all colours
  "at": [x, y] of its middle from the enemy's point, as it looks to the left; "behind": disc and rays stand behind the enemy (the glyph never does)
  "in": {animation: [the sign's age as it begins, how many ticks the animation lasts then, or 0: over and over, once it stands; its own "until", if it has one]}
  "until": its age when it begins to go; left out: it stays
  "only_glyph": the rest of it is in the pictures already"""
import math

GATHERS, GROWS, FULL = 65, 64, 1.5                    # (ticks until the glyph comes and until the disc has its size; how large that is)
LAP, TURNS = 160, 2.25                                # (once it stands everything comes round again in so many ticks; degrees the disc turns a tick)
SPREADS, RAYS = 16, 32                                # (ticks from one paler disc to the next, and that a ray lives)
STREAK, RAY = 34, (355, 363)                          # (pictures of the sheet all enemies share: a streak, and the two kinds of rays, eight pictures each)
GOES, STEP = 31, 4                                    # (ticks until all of it is gone; how long each picture of ours stands)
SHEETS = {"sign_light": ("0x020C4E24", "0x020C9854", None), "sign_white": ("0x020C554C", "0x020C8E50", "sc/f_rune%02d.dat"), "sign_glyph": ("0x020C554C", "0x020C9854", "sc/f_rune%02d.dat")}


def _shape(long, wide, degrees):
    a = math.radians(degrees)
    return [round(4096 * v) for v in (long * math.cos(a), -wide * math.sin(a), long * math.sin(a), wide * math.cos(a))]


def look(of, t):
    """(what is in front of the enemy, what lies in front of or behind it) at the age t: parts, front first."""
    if t < 0:
        return [], []
    x, y = of["at"]
    until = of.get("until", math.inf)
    left = min(1, max(0, (until + GOES - t) / (GOES / 2)))           # (disc and rays go in the second half of the time)

    def lay(frame, far, way, long, wide, alpha, turn=None):
        a = math.radians(way)
        return {"src": "sign_light", "frame": frame, "palette": of["row"], "at": [round(x + far * math.cos(a)), round(y + far * math.sin(a))],
                "m": _shape(long, wide, way if turn is None else turn), "alpha": max(1, round(alpha))}

    streaks, disc, rays, glyph = [], [], [], []
    for n in range(16):                              # (two rounds of eight)
        age = t - n % 8 * 3 - n // 8 * 50
        if 0 <= age < 48:
            slows = 0.92 ** age
            streaks.append(lay(STREAK, 60 * slows, 137.5 * n + 30, 2.2 * 1.02 ** age, 1.9 * 0.95 ** age, 17 - 15 * slows))
    if left:
        size, turn = FULL * min(1, max(0.02, t / GROWS)), TURNS * t % 360
        disc.append(lay(of["disc"], 0, 0, size, size, 17 * left, turn))
        if t >= GROWS:
            age = (t - GROWS) % SPREADS
            wide = FULL + age * 0.031
            disc.append(lay(of["disc"], 0, 0, wide, wide, (13 - 0.8 * age) * left, TURNS * (t - age) % 360))
        for n in range(8):
            age = t - GATHERS - 4 * n
            if age >= 0:
                begun, age = age // RAYS % (LAP // RAYS), age % RAYS
                rays.append(lay(RAY[n % 2] + age * 8 // RAYS, min(8, 2 + age / 2), 137.5 * (n + 8 * begun) + 47, 1.05 * 1.022 ** age, 0.95 * 0.98 ** age, 13 * left))
    solid = min(1, (t - GATHERS + STEP) / 16, (until + 16 - t) / 16)
    if solid > 0:                                    # (white and coloured in turn, sixty times a second: that is both at once to the eye)
        each = {"at": [x, y], "frame": of["glyph"]}
        glyph = [dict(each, src="sign_glyph", palette=of["row"], alpha=max(1, round(15 * solid))), dict(each, src="sign_white", palette=of["white"], **({} if solid == 1 else {"alpha": min(30, max(1, round(31 * solid)))}))]
    if of.get("only_glyph"):
        return glyph, []
    return streaks + glyph, disc + rays


def steps(of, begins, ticks):
    """[[ticks, (front, back)], ...] from the age it has as an animation begins."""
    return [[min(STEP, ticks - t), look(of, begins + t + STEP // 2)] for t in range(0, ticks, STEP)]


def sources(of, common):
    """{name: the sheet it draws from} beside those all enemies share, and the names of their files."""
    out, files = {}, set()
    for name, (sprite, colours, page) in SHEETS.items():
        if of.get("only_glyph") and page is None:
            continue
        out[name] = dict(common["effect_one"], sprite={"ram": sprite}, palettes={"ram": colours}, **({"pages": [page % of["page"]]} if page else {}))
        files.update("raw/rom/" + p for p in out[name]["pages"])
    return out, files
