"""Watching an enemy of a GBA Castlevania in its test room (Enemy Import, the reading half): what cotm_enemies.py and hodis_enemies.py
share. Nothing of a game is in this file.

A test room is a game module's Stage: the game's own code for one enemy, run tick by tick. `make(player=, player_y=, seed=)` builds a
fresh one. Used of it: tick(), look(), move_player(x, up), stand_in(body), strike(power), weaken(row), kill(actor),
kind_of(actor), hit_by(kind), actors, events, floor, open, cage, t, and feet where an enemy's point is not at its feet: how far above
them it is.
"""
import statistics
from collections import Counter

# What the stand-in player does: (its x at the start, how high above the floor it is, pixels it walks a tick, the seed,
# has it a body that can be hit, does it strike now and then, when it strikes to kill). The enemy stands at 160: far,
# near, close, behind it, in the air, high above, walking past, fighting, and a place that
# brings out the Holy Armor's other shots.
SCENES = ((60, 0, 0, 1, False, False, 720), (112, 0, 0, 2, True, False, 720), (142, 0, 0, 3, True, True, 240),
          (232, 0, 0, 4, False, False, 720), (110, 40, 0, 5, True, False, 480), (100, 100, 0, 7, False, False, 720),
          (20, 0, 0.5, 6, False, False, 720), (60, 0, 0, 8, True, True, 600), (129, 0, 0, 3, True, False, 720))
TICKS, DEATH_TICKS = 720, 240
WEAK = "weak"                        # (in place of "does it strike now and then": it doesn't, but the enemy has a quarter of its HP from the start)
LONG = 600                           # (a shot is watched no longer)
MOST = 1800                          # (nor does one live longer in OpenHoD)


def count(d, k, what):
    """One more of `what` in the Counter d[k]."""
    c = d.get(k)
    if c is None:
        c = d[k] = Counter()
    c[what] += 1


class Seen:
    """What one actor kind was seen doing."""

    def __init__(self):
        self.anims, self.boxes, self.still, self.flights, self.scales = {}, {}, {}, [], set()
        self.turns = {}                  # {(animation, picture): how often it was seen at which angle}, of those its code turns
        self.beside = {}                 # {(animation, step): how often which still pictures sat on it, drawn by actors of their own}
        self.living = 0                  # (ticks it was seen while its enemy could not have been beaten yet)
        self.ticks, self.rows, self.sheet, self.dying, self.alive, self.steps = 0, Counter(), False, set(), set(), Counter()


def watch(make, row, scene, seen, sounds, step=lambda a: a["part"]):
    """Runs one scene and adds what was seen to seen {kind: Seen} and sounds {(number, kind): {"life", "death"}}. step: which
    step of its animation an actor shows, a key of Seen.boxes. The room is given back."""
    px, up, walk, seed, stands, fights, ends = scene
    st = make(player=px, player_y=up, seed=seed)
    st.stand_in(stands)
    live, killed, told = {}, None, 0
    for t in range(ends + DEATH_TICKS):
        if fights == WEAK:
            if t in (5, 6):
                st.weaken(row)
        elif fights and t % 100 == 99 and t < ends:
            st.strike(1)
            if killed is None and t == 399:
                st.weaken(row)
        elif t >= ends and t % 30 == 0:
            st.strike(9999)
        if walk:
            st.move_player(int(px + walk * t), up)
        st.tick()
        now = st.look()
        body = next((a for a in now if a["row"] == row and a["sheet"]), None)
        beside = []
        for a in now if body else ():
            # (some carry their weapon's boxes in an actor of its own that sits on them and shows nothing that moves)
            if a is not body and a["sheet"] and not a["anim"] and abs(a["x"] - body["x"]) < 1 and abs(a["y"] - body["y"]) < 1:
                blade = [b for b in a["boxes"] if b["hits"] and not b["hittable"]]
                body["boxes"] = body["boxes"] + blade
                a["boxes"] = [b for b in a["boxes"] if b not in blade]
                if not a.get("hidden") and a["mirrored"] == body["mirrored"]:
                    side = -1 if body["mirrored"] else 1
                    beside.append((a["part"], round(side * (a["x"] - body["x"])), round(a["y"] - body["y"])))
        if body and body["anim"]:
            count(seen.setdefault(body["actor"], Seen()).beside, (body["anim"][0], step(body)), tuple(sorted(beside)))
        for a in now:
            s = seen.get(a["actor"]) or seen.setdefault(a["actor"], Seen())
            s.ticks += 1
            s.living += t < ends
            s.sheet |= a["sheet"]
            if a["row"] is not None:
                s.rows[a["row"]] += 1
            if a.get("turn") is not None and not a.get("hidden"):
                turn = -a["turn"] if a["mirrored"] else a["turn"]
                count(s.turns, (a["anim"][0] if a["anim"] else None, a["part"]), turn % 65536)
            if a["scale"] != (1.0, 1.0):
                s.scales.add(a["scale"])
            where = a["anim"][0] if a["anim"] else None
            key = tuple(sorted(tuple(sorted(b.items())) for b in a["boxes"]))
            if where is not None:
                s.anims.setdefault(where, a["anim"][1])
            # (a DS game asks whom an actor touches before it goes on to the next picture: the boxes are the earlier picture's)
            was = a.get("boxed") or (where, step(a) if where is not None else a["part"])
            if was[0] is None:
                count(s.still, was[1], key)
            else:
                count(s.boxes, was, key)
                (s.dying if a["dead"] else s.alive).add(where)
            f = live.get(a["at"])
            if f is None and not a["anim"] and not a["boxes"]:
                continue                                              # (made, but not there yet)
            if f is None or f["actor"] != a["actor"]:
                f = live[a["at"]] = {"actor": a["actor"], "x": a["x"], "y": a["y"], "path": [], "from": None}
                if body and body["at"] != a["at"]:
                    side = -1 if body["mirrored"] else 1
                    f["from"] = (side * (a["x"] - body["x"]), a["y"] - body["y"])
                    f["side"] = side
                    f["turned"] = a["mirrored"] != body["mirrored"]
                s.flights.append(f)
            elif not a["dead"]:
                s.steps[(abs(a["x"] - f["last"][0]), a["y"] - f["last"][1])] += 1
            f["last"] = (a["x"], a["y"])
            f["ticks"] = f.get("ticks", 0) + 1
            if len(f["path"]) < 180:
                f["path"].append((round(a["x"] - f["x"], 3), round(a["y"] - f["y"], 3)))
        kinds = {a["at"]: a["actor"] for a in now}
        for e in st.events[told:]:
            if e[1] == "sound":
                who = kinds[e[3]] if e[3] in kinds else st.kind_of(e[3])
                sounds.setdefault((e[2], who), set()).add("death" if killed == e[3] else "life")
            elif e[1] == "gone":
                f = live.pop(e[3], None)
                if f:
                    f["ended"] = True
        told = len(st.events)
        if killed is None and t >= ends and body:
            killed = body["at"]
        if t == ends + 61 and body and body["at"] == killed and not body["dead"]:
            st.kill(killed)                      # (out of the weapon's reach)
    return st


def usual_boxes(counter, kind):
    """The boxes most often seen at one step, one that is there before none. kind(raw): what the game says of a hit, as a dict."""
    best = max(counter.items(), key=lambda kv: (bool(kv[0]), kv[1], kv[0]))[0]
    out = []
    for b in best:
        b = dict(b)
        b.update(kind(b.pop("kind")))
        out.append(b)
    return out


def flights(s, limit=4):
    out = []
    for f in s.flights:
        side = f.get("side", 1)
        path = [(side * x, y) for x, y in f["path"]]
        if len(path) > 1 and path not in [o["path"] for o in out]:
            out.append({"from": f["from"], "path": path, "ticks": f["ticks"], "ended": f.get("ended", False)})
    out.sort(key=lambda o: -len(o["path"]))
    return out[:limit]


def ltrb(b):
    return [b["x"], b["y"], b["x"] + b["w"], b["y"] + b["h"]]


def more_hits(boxes):
    """What hurts in a shot's picture beside its first box."""
    return [ltrb(b) for b in boxes or () if b["hits"]][1:]


def body_box(boxes):
    return next((ltrb(b) for b in boxes or () if b["hittable"]), None)


def weapon_box(boxes):
    """One box around the weapon's boxes (a sword is often three small ones along the blade)."""
    all_ = [ltrb(b) for b in boxes or () if b["hits"] and not b["hittable"]]
    if not all_:
        return None
    return [min(b[0] for b in all_), min(b[1] for b in all_), max(b[2] for b in all_), max(b[3] for b in all_)]


def falls(make, body):
    """Is it held up by the floor: does it stand on it most of the time, and drop out of the room when it is taken away?
    body: the actor that is the enemy itself (its shots carry its row too). None when it was not there for a second to
    see, or when it leaps in arcs and was never seen to land. (Watched for 9 seconds: a Merman floats before it leaps.)"""
    drops, stood, arcs, there, paths = False, 0, False, Counter(), {}
    for floor in (False, True):
        st = make(player=60, player_y=0, seed=1)
        for t in range(300 if floor else 540):
            st.open = not floor and t >= 30
            st.tick()
            for a in st.look():
                if a["actor"] != body or t < 30:
                    continue
                there[floor, a["at"]] += 1
                if floor:
                    stood += abs(a["y"] + getattr(st, "feet", 0) - st.floor) <= 1.5
                else:
                    paths.setdefault(a["at"], []).append(a["y"])
                    drops |= a["y"] > st.floor + 40                   # (in steps: the game stops what is off the screen)
        if not drops:
            return False if max(there.values(), default=0) >= 60 else None
    for ys in paths.values():
        run = 0
        for a, b, c, d in zip(ys, ys[1:], ys[2:], ys[3:]):
            pull = c - 2 * b + a
            run = run + 1 if pull >= 0.05 and abs(d - 2 * c + b - pull) < 0.0045 else 0
            arcs |= run >= 12
    seen = sum(n for (floor, _), n in there.items() if floor)
    if seen < 60:
        return None
    return True if stood > seen / 2 else None if arcs else False


def _goes_on(st, at, ticks):
    """([does it hurt], [can it be hit]) of one actor in each of the next ticks, until it is gone. (One without a box of its own hurts as long as it is there.)"""
    out, boxed = [], False
    for _ in range(ticks):
        st.tick()
        here = next((a for a in st.look() if a["at"] == at), None)
        if here is None or at not in st.actors:
            break
        out.append([any(b["hits"] for b in here["boxes"]), any(b["hittable"] for b in here["boxes"])])
        boxed |= out[-1][0]
    return [hurts or not boxed for hurts, _ in out], [can for _, can in out]


def _last(hurts):
    """After how many ticks it hurts no more."""
    return max((n + 1 for n, h in enumerate(hurts) if h), default=0)


AFTER = 60                           # (ticks a shot is watched after something met it: it may show its own end first, but it hurts no more)


def _cut_short(met, free):
    """What a meeting did to a shot: "end" when it hurts no more sooner than the same shot without it, or is gone sooner or later than that (a rock or a
    ball that breaks may still have its box while it does), "pass" when not; None when it was over just then anyway. (Many are over by themselves before AFTER: a spark, a gust, a
    flame; and one that leaves the screen is taken away.)"""
    if _last(met) >= AFTER:
        return "pass"
    if _last(free) <= 1:
        return None
    return "end" if _last(met) < _last(free) - 1 or abs(len(met) - len(free)) > 1 else "pass"


def shot_ends(make, shot):
    """What a shot does when it hits the player's body: "end", "pass", or None when none ever hit or they did not all do
    the same (the first of each of up to three scenes). The same scene without a body to hit says how long it would have gone on."""
    seen, over = [], False
    for px, up, _, seed, _, _, _ in SCENES:
        st = make(player=px, player_y=up, seed=seed)
        st.stand_in(True)
        for t in range(TICKS):
            st.tick()
            hit = st.hit_by(shot)
            if hit is None:
                continue
            met = _goes_on(st, hit, AFTER)[0]
            free = ()
            if _last(met) < AFTER:
                st = make(player=px, player_y=up, seed=seed)
                st.stand_in(False)
                for _ in range(t + 1):
                    st.tick()
                free = _goes_on(st, hit, AFTER)[0] if hit in st.actors and st.kind_of(hit) == shot else ()
            did = _cut_short(met, free)
            over |= did is None
            seen += [did] if did else []
            break
        if len(seen) == 3:
            break
    if not seen and over:                        # (it is always over by itself at once)
        return "pass"
    return seen[0] if len(set(seen)) == 1 else None


def shot_struck(make, shot):
    """What the player's weapon does to a shot: "end" when one stroke takes it away, "pass" when it can't be hit or goes on all the same; None when none was
    seen or they did not all do the same (as shot_ends)."""
    seen = []
    for px, up, _, seed, _, _, _ in SCENES:
        st = make(player=px, player_y=up, seed=seed)
        st.stand_in(False)
        at = None
        for t in range(TICKS):
            st.tick()
            at = next((a["at"] for a in st.look() if a["actor"] == shot and any(b["hits"] for b in a["boxes"])), None)
            if at is not None:
                break
        if at is None:
            continue
        hurts, can = _goes_on(st, at, LONG)
        if not any(can):
            seen.append("pass")
        else:
            wait = can.index(True)
            st = make(player=px, player_y=up, seed=seed)
            st.stand_in(False)
            for _ in range(t + 1 + wait):
                st.tick()
            st.strike(9999)
            did = _cut_short(_goes_on(st, at, AFTER)[0], hurts[wait:wait + AFTER])
            seen += [did] if did else []
        if len(seen) == 3:
            break
    return seen[0] if len(set(seen)) == 1 else None


ROOM_SCREEN = (240, 160)             # (what a GBA game shows; a DS game's Stage says its own, SCREEN)
HOD_SCREEN, BEYOND = (320, 180), 65  # (what HoD shows of a stage at its usual zoom, and how far outside the original takes a shot away)


def _left_the_screen(path, screen):
    """Did it end outside the original's screen, and on its way out?"""
    (x0, y0), (x, y) = path[-2:]
    return x < 0 and x < x0 or x > screen[0] and x > x0 or y < 0 and y < y0 or y > screen[1] and y > y0


def _until_out(path):
    """How many ticks a shot needs to leave HoD's screen from where it started, when it goes on as it went at last (it may be falling)."""
    ways = []
    for k in (0, 1):
        v = [b[k] - a[k] for a, b in zip(path[-8:], path[-7:])]
        pull = [b - a for a, b in zip(v, v[1:])]
        ways.append([path[-1][k], v[-1], statistics.fmean(pull) if pull and max(pull) - min(pull) < 0.01 else 0.0])
    n = len(path)
    while n < MOST and all(abs(w[0] - at) < size + BEYOND for w, at, size in zip(ways, path[0], HOD_SCREEN)):
        n += 1
        for w in ways:
            w[1] += w[2]
            w[0] += w[1]
    return n


def _flown(make, shot, scene, cage=None, aside=0):
    """The places of the first shot of a scene in each tick, with nothing in its way; None: there was none. cage: solid ground so near around its start.
    aside: the whole scene stands so far to the right of its usual place, and lower."""
    px, up, _, seed, _, _, _ = scene
    st = make(player=px + aside, player_y=up, seed=seed, **({"x": 160 + aside, "floor": 160 + aside} if aside else {}))
    at, path = None, []
    for _ in range(TICKS + LONG):
        st.tick()
        if at is None:
            at = next((p for p in st.actors if st.kind_of(p) == shot), None)
            if at is None:
                if st.t >= TICKS:
                    break
                continue
            st.open = True
        here = next((a for a in st.look() if a["at"] == at), None)
        if at not in st.actors or len(path) >= LONG:
            break
        if here:
            if cage and not path:
                st.cage = (here["x"], here["y"], cage)
            path.append((here["x"], here["y"]))
    return None if at is None else path, getattr(st, "SCREEN", ROOM_SCREEN)


def shot_lives(make, shot):
    """(ticks a shot lives with nothing in its way, what walls and floors do to it, whether only the screen's edge ended it). The ticks: its own time; of one
    that flies until it is far off the original's small screen, where the game takes it away, as long as it needs to leave HoD's, which is wider
    (else it would vanish in full view); None for longer than LONG. Walls: the same shot again with solid
    ground 24 pixels around where it started: "end" when it lives shorter, "pass" when nothing changes, None when it does
    something else there (it bounces, crawls or stops). A shot that goes less far gets a smaller space, half its way."""
    for scene in SCENES:
        free, screen = _flown(make, shot, scene)
        if not free:
            continue
        far = max(max(abs(a - free[0][0]), abs(b - free[0][1])) for a, b in free)
        held, _ = _flown(make, shot, scene, cage=min(24, max(2, far / 2)))
        if held is None:
            continue
        life, leaves = len(free) if len(free) < LONG else None, False
        if life and life > 2 and _left_the_screen(free, screen):
            # (is it the edge? then the same shot from elsewhere lives longer or shorter)
            other, _ = _flown(make, shot, scene, aside=32)
            leaves = not other or len(other) != life
            life = max(life, _until_out(free)) if leaves else life
        return life, "end" if len(held) < len(free) else "pass" if held == free else None, leaves
    return None, None, False


def fall(paths):
    """The pull on a shot: how much faster it falls each tick from its start on (0 for a straight flight); None when its
    flights follow a curve of their own (they rise faster, slow down or speed up on their way) or do not agree."""
    found = Counter()
    for p in paths:
        path = p["path"]
        first = next((k for k, at in enumerate(path) if at != path[0]), 0)      # (it may wait before it flies)
        xs, ys = ([at[k] for at in path[max(0, first - 1):]] for k in (0, 1))
        pull = [c - 2 * b + a for a, b, c in zip(ys, ys[1:], ys[2:])]
        n = next((k for k, v in enumerate(pull) if abs(v - pull[0]) > 0.0045), len(pull))      # (the paths are rounded to 1/1000)
        turn = next((k for k, (a, b, c) in enumerate(zip(xs, xs[1:], xs[2:])) if abs(c - 2 * b + a) > 0.0045), n)
        if turn < n:                             # (its speed forward changes: fine only when it stops for good)
            if len(set(zip(xs[turn + 2:], ys[turn + 2:]))) != 1:
                return None
            n = turn
        if n >= 8 and pull[0] < -0.0045:
            return None
        if n >= 8:                               # (from its start, as long as it stays the same)
            found[round(((ys[n + 1] - ys[n]) - (ys[1] - ys[0])) / n, 4)] += 1
    if len({round(v, 2) for v in found}) != 1:   # (none, or not the same in every flight)
        return None
    return found.most_common(1)[0][0] or 0


def start(at):
    """Where a shot starts, from its enemy's point; None when it starts here and there (some appear at the player)."""
    if not at or any(abs(a[k] - at[0][k]) > 6 for a in at for k in (0, 1)):
        return None
    return [round(v, 2) for v in at[0]]


def starts_text(at):
    """In words where a shot starts whose `start` is None: its few places, or that it has none of its own."""
    spots = Counter((round(x), round(y)) for x, y in at)
    if 1 < len(spots) <= 4:
        return "at: it starts at one of several places, %s" % ", ".join("(%d, %d)" % p for p, _ in spots.most_common())
    return "at: it starts here and there (at the player, in a row or around its enemy)"
