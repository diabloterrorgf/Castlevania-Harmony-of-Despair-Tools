"""Enemy Import's check (docs/research/ENEMY_IMPORT.md, section 4): does our script do what the original does?

The original's own code runs in the reading half's test room (cotm_enemies.Stage, the player's ROM); our script runs in the
preview's room, in the engine OpenHoD is built from (enemyrun.Session). Both get the same scenes: a flat floor, the player at the
same distance, several runs of chance. Chance falls differently in the two, so not the frames are compared but what can be
measured over all runs of a scene: how fast it walks, how long it keeps a direction, whether it looks at the player, how often it
attacks, when, where and how its shots start and how they fly, how far it strays from home, how near to the player it stays.

  python -m hodlib.enemyimport_compare ROM [KEY ...] [--jobs N]     a table for each enemy; exit code 1 when something differs

What we chose to do differently stands in the book with its reason ("differs": the beginning of a measure's name, or "scene: measure" for
one scene only) and is shown as "known". A measure that only one side has counts as a difference (but for how long
it keeps a direction, when both do that less than once a run); one that neither has is named as not measured. Not seen here: walls,
ledges, slopes, being hit, a player who moves, what ends a shot, which pictures are shown when.
"""
import contextlib
import math
import random
import re
import statistics
import sys

TICKS, SEEDS, HOME = 1500, 16, 160     # (HOME: the original moves only what is on its screen, 240 pixels wide)
SETTLED = 60          # (the first second: both are still being placed)
# where the player is: (pixels to the left of the enemy, pixels higher up)
SCENES = {"far": (100, 0), "near": (80, 0), "close": (18, 0), "above": (60, 48)}
# (the same from the other side: whoever begins with his back to the player, or goes one way only, shows it here. It stands as far from the right edge of the
# original's screen as else from its left one; the rooms of both are open to the right, so who runs on runs farther there)
RIGHT = {name + ", right": (-left, up) for name, (left, up) in SCENES.items()}
# (asked for by name: "struck", he stands a little farther than in "far" and his weapon hits it at these ticks; it is left with so much of its HP. A weak one, that has fewer than
# 5 HP in its own game, isn't looked at)
STRUCK, BLOWS, BLOW_WAITS = {"struck": (130, 0), "struck, right": (-130, 0)}, ((300, 0.8), (480, 0.6), (660, 0.45), (840, 0.25)), 60       # (hidden or not to be hit just then: up to so many ticks later)
LATER = (60, 150)     # (ticks after which a shot that comes after the player is compared: first its place, then only how far from him it is, as
                      # a hair decides to which side it curls back once it flew through him)
# measure: (how much may differ: part of the bigger one, and at least that much, in its unit), unit
MEASURES = {"walking speed": (0.05, 0.02, "px/tick"), "keeps a direction (mean)": (0.2, 4, "ticks"), "keeps a direction (half of them)": (0.25, 8, "ticks"),
            "from attack to attack (mean)": (0.2, 8, "ticks"), "from attack to attack (least)": (0.2, 8, "ticks"), "attacks in a run": (0.25, 1.5, ""),
            "covers in a run": (0.15, 15, "px"), "strays from home (mean of runs)": (0.3, 12, "px"), "distance to the player (mean)": (0.2, 12, "px"),
            "looks at the player, walking": (0, 0.1, "of 1"), "looks at the player, attacking": (0, 0.1, "of 1"),
            "looks at the player as it begins": (0, 0.1, "of 1"),
            "lets another go first after": (0.1, 8, "ticks"), "lets others go in a run": (0.25, 0.6, ""),
            "shot leaves after": (0, 2, "ticks"), "shot starts ahead": (0, 3, "px"), "shot starts up": (0, 3, "px"),
            **{"shot after %d ticks, %s" % (LATER[0], way): (0.12, 8, "px") for way in ("ahead", "up")},
            "shot after %d ticks, from the player" % LATER[1]: (0.12, 8, "px"),
            "shot ahead": (0.1, 0.05, "px/tick"), "shot up": (0.05, 0.1, "px/tick"), "shot falls": (0.05, 0.004, "px/tick/tick")}
SOUND = "sound "         # (a measure for each sound: "sound NAME", how many times a minute)
SHOWN, STRANGE = "struck, shows ", "struck, sends out what ours hasn't"        # (a measure for each animation: the share of the time after the first blow)
SOUND_MAY = (0.35, 6)    # (as MEASURES has it: many come by chance)
SCREEN = 240          # (the original takes away what is far off its screen, so a shot that starts outside it is not compared)
BEGUN = 5             # (ticks after which it has taken its side: a script begins one later than the original)
ON_YOU = 12           # (nearer than this it stands in the player: which way it looks then turns on half a pixel)
AIM = 20              # (OpenHoD gives an enemy the middle of the player's body, the original his feet)
PATH = 10             # (ticks of a shot's flight that are looked at)


def reader(key):
    """The reading half's module for a key's game."""
    import importlib
    from . import enemy_store
    game = key.split(":")[0]
    return importlib.import_module(".%s_enemies" % game if game not in enemy_store.READERS else "." + enemy_store.READERS[game][0], __package__)


def row_of(ce, rom, key):
    if hasattr(ce, "KEYS"):
        return ce.KEYS[key]
    others = getattr(getattr(ce, "GAME_", None), "others", {})
    if key in others:                                # (a companion: the row that brings it runs, the book's "room" says which body is looked at)
        return others[key][1]
    if key not in _rows:
        _rows.update({e["key"]: i for i, e in enumerate(ce.catalogue(rom))})
    return _rows[key]


_rows = {}


def _places(scene, seed, centred=False):
    """(x of the enemy, x of the player, how high up he is): each run a few pixels nearer or farther, as an enemy without chance repeats
    itself. centred: he stands in the middle of the screen, as in the game, for one that flies to a place of the screen."""
    left, up = {**SCENES, **RIGHT, **STRUCK}[scene]
    if centred:
        return SCREEN // 2 + left - (seed % 16 if left > 0 else -(seed % 16)), SCREEN // 2, up
    if left < 0:
        return SCREEN - HOME, SCREEN - HOME - left - seed % 16 + 8, up
    return HOME, HOME - left + seed % 16 - 8, up


class Trace:
    """What one run showed. x, y: the enemy's place each tick; anims: the name of its animation; faces: -1 left, 1 right;
    shots: [(tick, [(ahead, up), ...], (ahead, up) of the player)], each shot's first places from where the enemy stood then: ahead is where it looked (so a
    shot that flies backwards goes below 0)."""

    def __init__(self, player):
        self.x, self.y, self.anims, self.faces, self.shots, self.player = [], [], [], [], [], player
        self.sounds = []                             # (the name of each sound it made)
        self.struck, self.strange = None, 0          # (the tick of the first blow it felt; how many things that hurt it sent out which our book has no shot for)
        self.let = None                              # (the ticks in which it let another enemy go; None: it never does)


def called(a, shot_anims):
    """The number the reader gives what an actor of the test room shows: its animation's; of what is cast, which has pictures of its own, the
    one counted from its actor on; of one that is a single picture and has no animation, the actor itself. None: nothing the reader names."""
    if not a["anim"]:
        return a["actor"] if a["actor"] in shot_anims else None
    return a["actor"] + 1 + a["anim"][0] if is_cast(a, shot_anims) else a["anim"][0]


def is_cast(a, shot_anims):
    """Whether it is one of these shots and cast: that is drawn from a sheet of its own, not the enemy's. A single picture that has no
    animation (the Nova Skeleton's beam) goes by its actor."""
    return (a["actor"] + 1 + a["anim"][0] if a["anim"] else a["actor"]) in shot_anims


def _hp(st, p, to=None):
    """An actor's HP in the test room; to: sets them."""
    m = st.mem
    if hasattr(st, "hp"):
        if to is not None:
            m.w16h((p & 0xFFFFFFFF) + st.game.at.hp, to)
        return st.hp(p)
    v = m.u32(p + 0x3C) + 0x18                           # (Circle of the Moon)
    if to is not None:
        m.w32h(v, to)
    return m.s32(v)


def original(rom, key, moving, scene, seed, names, ticks=TICKS, shot_anims=None, path_of=PATH, centred=False, begins=(), placed=0, room=None, children=()):
    """placed: the two numbers its place in the room gives it, the second above bit 16 (some are a maker of others without them; the book's "placed");
    names: {animation number: our name}; moving: not used by the original; shot_anims: the numbers of its shots' animations
    (what a shot breaks into, or an echo that hurts nobody, is an actor too, but no shot it sent out), None: all; begins: those
    a shot shows first, before its own. room: the book's "room": {"water": so many pixels above the enemy's point the water's surface is, "body": the
    address of what runs its body, when the enemy of the list only makes that one and stays unseen, "raised": both are so far above the floor (for one that swims in the open and shies at the floor), "lift": the enemy alone, where it would begin inside the floor, "aside": see ours, "as": {one of our animations: the one the original shows then}, "with": {one of the script's numbers: another value, where the room can't ask for ours}, "unseen": while it is hidden it shows no animation, "ticks": compared is only so long
    (one that leaves its room then for good, and ours comes back)}."""
    ce = reader(key)
    row = row_of(ce, rom, key)
    home, player, up = _places(scene, seed, centred)
    room = room or {}
    raised = room.get("raised", 0)
    st = ce.Stage(rom, ce.ACTORS[row] if hasattr(ce, "ACTORS") else row, row, x=home, player=player, player_y=up + raised, seed=seed, **({"variant": placed} if placed else {}))
    if raised or room.get("lift"):
        o = st.game.at
        st.mem.w32h((st.root & 0xFFFFFFFF) + o.y, st.mem.u32((st.root & 0xFFFFFFFF) + o.y) - (raised + room.get("lift", 0) << 12))
    body = int(room["body"], 16) - 0x02000000 if "body" in room else None
    if "water" in room:
        st.flood(st.floor - 1 - room["water"])
    dice = getattr(getattr(ce, "GAME_", None), "dice", None)
    if dice:
        # (in a room with nobody else who draws numbers this one's hang together: "one in two" may come out the same all through a run, as the DS
        # games take the lowest bits of a simple series. In a whole room, where many draw, that is mixed up; so it is here)
        rnd = random.Random(seed)
        st.cpu.add_pc_hook(dice, lambda c: c.return_from_call(rnd.getrandbits(31)))
    out, flying, sent, me = Trace(player), {}, [], None
    born = set()                                     # (children: the actors of those it lets go, "actor" in the book's "lets_go")
    out.let = [] if children else None

    def drawn(a):
        return called(a, shot_anims or ())
    blows, full, odd = list(BLOWS) if scene in STRUCK else [], None, set()
    for t in range(ticks):
        blow = blows and me is not None and blows[0][0] <= t
        if blow:
            was = _hp(st, me["at"])
            full = full or was
            if full < 5:
                return Trace(player)
            st.strike(1)
        st.tick()
        there = st.look()
        if blow:
            now = _hp(st, me["at"])
            if 0 < now < was:
                _hp(st, me["at"], max(1, round(full * blows[0][1])))
            if now < was:
                out.struck = t if out.struck is None else out.struck
            if now < was or t >= blows[0][0] + BLOW_WAITS:
                blows.pop(0)
        me = next((a for a in there if (a["at"] == me["at"] if me else a["at"] == st.root if body is None else a["actor"] == body)), None)
        if me is None:
            if not out.x and body is not None:
                continue                         # (its body isn't out yet)
            break
        for a in there:
            if a["actor"] in children and a["at"] not in born:
                born.add(a["at"])
                out.let.append(t)
        out.x.append(me["x"])
        out.y.append(me["y"])
        out.anims.append("" if room.get("unseen") and me["hidden"] else names.get(me["anim"][0], str(me["anim"][0])) if me["anim"] else names.get(row, ""))      # (single pictures: the reader calls them by its row)
        out.faces.append(1 if me["mirrored"] else -1)      # (its pictures look left)
        if out.struck is not None:
            for a in there:
                if a["at"] not in odd and a["at"] not in (st.root, me["at"]) and a["actor"] not in children and any(b["hits"] for b in a["boxes"]) and called(a, shot_anims or ()) not in (shot_anims or ()):
                    odd.add(a["at"])
                    out.strange += 1
            odd &= {a["at"] for a in there}
        for a in there:
            if a["at"] not in (st.root, me["at"]) and a["actor"] not in children and (a["sheet"] or is_cast(a, shot_anims or ())) and a["actor"] < getattr(ce, "EFFECTS", 1 << 40) and (a["anim"] or drawn(a) or a["at"] in flying):     # (from its first picture on)
                now = drawn(a)
                if a["at"] in flying and shot_anims and now in shot_anims and flying[a["at"]][4][:1] not in ([], [now]) and flying[a["at"]][4][0] not in begins:
                    del flying[a["at"]]                                  # (a warning that becomes the real shot: that is a new one)
                    continue
                if a["at"] not in flying:
                    flying[a["at"]] = (me["x"], me["y"], out.faces[-1], [], [])
                    sent.append((len(out.x) - 1, flying[a["at"]][3], flying[a["at"]][4]))
                x, y, face, path, shown = flying[a["at"]]
                if now is not None and not shown:
                    shown.append(now)
                if len(shown) == 1 and any(b["hits"] for b in a["boxes"]):
                    shown.append("hurts")
                if len(path) < path_of:
                    path.append(((a["x"] - x) * face, y - a["y"]))
        flying = {p: v for p, v in flying.items() if p in st.actors}
    if getattr(getattr(ce, "GAME_", None), "voices", None):
        out.sounds = [rom.voice(e[2]) for e in st.events if e[1] == "sound" and st.kinds.get(e[3]) in (row, body)]        # (not those of what it sent out)
    if not out.x:
        return out
    out.shots = [(t, path, ((player - out.x[t]) * out.faces[t], out.y[t] - (st.floor - raised - up))) for t, path, shown in sent if shot_anims is None or shown and shown[0] in shot_anims and "hurts" in shown or shot_anims is not None and shown and shown[0] in begins and "hurts" in shown]
    return out


def _flight(speed, angle, start, shot, player, wait=0, path_of=PATH, face=1):
    """A shot's first places as OpenHoD flies it (scriptenemy/shot.cpp): it moves, then it falls faster, gets slower or turns to the
    player. speed: pixels a tick; shot: its numbers, in seconds; player: his place (ahead, up) from where the enemy stood.
    (His feet, to compare the flight: the game's own shot goes for his body.) The first place is the one after its first move, as that is where the original first shows its own."""
    held = [(start[0], -start[1])] * round(wait * 60)                # (it hangs there first)
    x, y, way, chase, out = start[0], -start[1], math.radians(angle), shot.get("chase"), []
    vx, vy = speed * math.cos(way), speed * math.sin(way)
    for t in range(1, path_of + 2):
        out.append((x, y))
        x, y, before, now = x + vx, y + vy, (t - 1) / 60, t / 60
        if chase and now >= chase.get("after", 0) - 1e-6:
            starts = t == 1 or before < chase.get("after", 0) - 1e-6
            turns = chase.get("turn", 0) and (not chase.get("turn_for") or before < chase.get("after", 0) + chase["turn_for"])
            to, most = math.atan2(player[1] - y, player[0] - x), math.radians(chase.get("turn", 0)) / 60
            if starts:
                way = to - math.radians(chase.get("aside", 0)) * face      # (clockwise on the screen; here ahead is to the right)
            elif turns:
                way += max(-most, min(most, math.remainder(to - way, 2 * math.pi)))
            top, more = chase["speed"] / 60, chase.get("faster", 0) / 3600
            fast = min((0 if starts else math.hypot(vx, vy)) + more, top) if more else top
            vx, vy = fast * math.cos(way), fast * math.sin(way)
        elif shot.get("slower"):
            fast = math.hypot(vx, vy)
            left = max(0, fast - shot["slower"] / 3600) / fast if fast else 0
            vx, vy = vx * left, vy * left
        else:
            vx, vy = vx * shot.get("keeps_ahead", 1) ** (1 / 60), vy - shot.get("gravity", 0) / 3600
    return (held + out[1:])[:len(out) - 1]


def seen_for(path_of, left, life, wait):
    """How many ticks of our shot's flight count: no more than are looked at, than it lives (life and wait in seconds), and than the run has
    left, as with the original's. (Else a shot sent just before the end counts "after 150 ticks" on our side only.)"""
    return max(0, min(path_of, left, round(60 * (life + wait))))


def ours(lua, anims, shots, scene, seed, sounds=(), ticks=TICKS, lengths=None, flies=False, holds=None, path_of=PATH, centred=False, point=0, aside=0, limits=None, unseen=False, lets_go=(), parts=(), brought=False):
    """lua: the script with its numbers; anims: the names, in order; lengths: {number: ticks} of each animation; shots: {name: the
    enemy's own shot as made ("at", "gravity" in pixels a second, each second)}; point: how far above the floor its own point is;
    aside: how far the scene is moved to the right in our room (its left wall is only 160 px from HOME).
    brought: another one lets it go, and it begins with that one's side: to the player."""
    from . import enemyai, enemyrun
    home, player, up = _places(scene, seed, centred)
    host = enemyai.SimHost(width=1900.0, x=float(home + aside), player_x=float(player + aside), anim_lengths=lengths or {}, flyer=flies)
    if brought and player > home:
        host.face_dir = 1
    host.seed = seed * 7919
    host.random01 = random.Random(seed * 7919).random         # (as fair as the original's side has it)
    host.player = (host.player[0], host.player[1] - up - AIM + point)
    out, now = Trace(player), ""
    out.let, host.let_most = [] if lets_go else None, dict(enumerate(lets_go.values())) if lets_go else {}
    host.part_rows = parts
    with enemyrun.Session(enemyrun.Script(lua, "enemy", anims, sounds, list(shots), limits=limits, lets_go=list(lets_go), parts=parts)) as s:
        blows = list(BLOWS) if scene in STRUCK else []
        for t in range(ticks):
            host.struck = bool(blows and blows[0][0] <= t and (host.pic.get("shown", 1) or t >= blows[0][0] + BLOW_WAITS))
            if host.struck:
                out.struck = t if out.struck is None else out.struck
                host.hp = max(1, round(host.hp_max * blows.pop(0)[1]))
            if s.step(host) == "DEAD":
                raise RuntimeError("the script stopped: %s" % "; ".join(s.log[-2:]))
            host.physics()
            for ev in host.events:
                if ev[0] == "own_sound":
                    out.sounds.append(sounds[ev[1]])
                elif ev[0] == "let_go":
                    out.let.append(t)
                elif ev[0] == "anim":
                    now = (holds or {}).get(anims[ev[1]], [anims[ev[1]]])[0]     # (a held picture counts as its animation)
                elif ev[0] == "shoot":
                    shot = shots[ev[1].split(":")[-1]]
                    if shot.get("harmless", 0) >= shot["life"]:       # (it hurts nobody: not looked at, as the original's)
                        continue
                    him = ((player + aside - host.x) * host.face_dir, host.y + up)
                    out.shots.append((t, _flight(ev[2], ev[3], (ev[4] if len(ev) > 4 else None) or shot["at"], shot, him, ev[5] if len(ev) > 5 else 0,
                                                 seen_for(path_of, ticks - t, shot["life"], ev[5] if len(ev) > 5 else 0), host.face_dir), him))
            host.events = []
            out.faces.append(host.face_dir)
            out.x.append(host.x - aside)
            out.y.append(host.y)
            out.anims.append("" if unseen and not host.pic.get("shown", 1) else now)
    return out


def _way(xs, i):
    """-1 or 1: which way it goes at tick i; 0: it stands, or that lasts for this one tick only (less than half a pixel, not to be seen)."""
    s = [(d > 1e-3) - (d < -1e-3) for d in (xs[k] - xs[k - 1] if 0 < k < len(xs) else 0 for k in (i - 1, i, i + 1))]
    return s[1] if s[1] in (s[0], s[2]) else 0


def measure(traces, moving, attack=None):
    """{measure: value} over the runs of one scene. moving: the animation it moves in; attack: that of its attack, those of it (a
    list: each begins one), or None."""
    targets = []
    attacks, attack = (attack, "attacks") if isinstance(attack, (list, tuple)) else ([attack] if attack else [], attack)
    speeds, kept, gaps, starts, strays, dist, looks, late, paths = [], [], [], [], [], [], {moving: [], attack: []}, [], []
    for t in traces:
        run, last, side = 0, None, 0
        began = []
        for i in range(1, len(t.x)):
            shown = attack if t.anims[i] in attacks else t.anims[i]
            if shown in looks and abs(t.x[i] - t.player) > ON_YOU:
                looks[shown].append(t.faces[i] * (t.player - t.x[i]) > 0)
            if t.anims[i] in attacks and t.anims[i - 1] != t.anims[i]:
                began.append(i)
            dx, dy = t.x[i] - t.x[i - 1], t.y[i] - t.y[i - 1]
            if t.anims[i] != moving or t.anims[i - 1] != moving:
                run, side = 0, 0              # (an attack cut this stretch short)
                continue
            if abs(dx) > 1e-3 or abs(dy) > 1e-3:
                speeds.append(math.hypot(dx, dy))
            s = _way(t.x, i) or side
            if s != side and side:
                if last is not None and last >= SETTLED:
                    kept.append(run)          # (a whole one: from turn to turn)
                run, last = 0, i
            elif s != side:
                last = None
            side = s
            run += 1
        starts.append(len(began))
        for tick, path, him in t.shots:
            before = [b for b in began if b <= tick]
            seen = path and -8 <= t.x[tick] + t.faces[tick] * path[0][0] <= SCREEN + 8
            if before and seen and len(path) >= PATH:  # (one cut short at the end of the run, or that hit something at once: not looked at)
                late.append(tick - before[-1])
                paths.append(path)
                targets.append(him)
        gaps += [b - a for a, b in zip(began, began[1:])]
        strays.append(max(max(abs(x - t.x[0]) for x in t.x), max(abs(y - t.y[0]) for y in t.y)))
        dist.append(statistics.fmean(abs(x - t.player) for x in t.x[len(t.x) // 3:]))
    out = {"strays from home (mean of runs)": statistics.fmean(strays), "distance to the player (mean)": statistics.fmean(dist),
           "covers in a run": statistics.fmean(sum(abs(b - a) for a, b in zip(t.x, t.x[1:])) for t in traces)}
    if speeds:
        out["walking speed"] = statistics.fmean(speeds)
    out["turns"] = len(kept) / len(traces)
    if len(kept) >= 5:
        out["keeps a direction (mean)"], out["keeps a direction (half of them)"] = statistics.fmean(kept), statistics.median(kept)
    if attack:
        out["attacks in a run"] = statistics.fmean(starts)
        if len(gaps) >= 5:
            out["from attack to attack (mean)"], out["from attack to attack (least)"] = statistics.fmean(gaps), min(gaps)
    first = [t.faces[BEGUN] * (t.player - t.x[BEGUN]) > 0 for t in traces if len(t.x) > BEGUN and abs(t.x[BEGUN] - t.player) > ON_YOU]
    if first:
        out["looks at the player as it begins"] = statistics.fmean(first)
    if looks[moving]:
        out["looks at the player, walking"] = statistics.fmean(looks[moving])
    if attack and looks[attack]:
        out["looks at the player, attacking"] = statistics.fmean(looks[attack])
    minutes = sum(len(t.x) for t in traces) / 3600
    for name in {n for t in traces for n in t.sounds if n}:
        out[SOUND + name] = sum(t.sounds.count(name) for t in traces) / minutes
    hurt = [t for t in traces if t.struck is not None and len(t.anims) > t.struck + 1]
    if hurt:
        shown = [n for t in hurt for n in t.anims[t.struck + 1:]]
        for name in set(shown):
            out[SHOWN + (name or "nothing")] = shown.count(name) / len(shown)
        out[STRANGE] = sum(t.strange for t in hurt) / len(hurt)
    let = [t.let for t in traces if t.let is not None]
    if let:
        out["lets others go in a run"] = statistics.fmean(len(v) for v in let)
        if any(let):
            out["lets another go first after"] = statistics.fmean(v[0] for v in let if v)
    if paths:
        out["shot leaves after"] = statistics.fmean(late)
        out["shot starts ahead"], out["shot starts up"] = (statistics.fmean(p[0][k] for p in paths) for k in (0, 1))
        # (over the same ticks of the same flight on both sides; from the third place on: the first tick may only put it there)
        out["shot ahead"], out["shot up"] = (statistics.fmean((p[PATH - 1][k] - p[2][k]) / (PATH - 3) for p in paths) for k in (0, 1))
        out["shot falls"] = statistics.fmean((p[2][1] - p[3][1] - p[PATH - 2][1] + p[PATH - 1][1]) / -(PATH - 4) for p in paths)
        first, then = ([(p[n], him) for p, him in zip(paths, targets) if len(p) > n] for n in LATER)
        if first:
            for k, way in enumerate(("ahead", "up")):
                out["shot after %d ticks, %s" % (LATER[0], way)] = statistics.fmean(p[k] for p, _ in first)
        if then:
            out["shot after %d ticks, from the player" % LATER[1]] = statistics.fmean(math.dist(p, him) for p, him in then)
    return out


def differences(a, b, heard=()):
    """[(measure, original, ours, same?)] of two measure() results. heard: the names of the sounds to compare."""
    out = []
    a, b = (dict({SOUND + n: 0.0 for n in heard}, **v) for v in (a, b))
    both = STRANGE in a and STRANGE in b             # (one whose original felt no blow, as it was hidden or of stone, has nothing to set beside ours)
    shown = sorted({m for v in (a, b) for m in v if m.startswith(SHOWN)}) if both else []
    a, b = ({**{m: 0.0 for m in shown}, **v} for v in (a, b))
    for m, (part, least, _) in list(MEASURES.items()) + [(SOUND + n, SOUND_MAY + ("a minute",)) for n in heard] + [(m, (0.35, 0.1, "of 1")) for m in shown] + [(STRANGE, (0, 0.5, ""))] * both:
        x, y = a.get(m), b.get(m)
        if x is None and y is None:
            continue
        if m.startswith("keeps a direction") and None in (x, y) and max(a.get("turns", 0), b.get("turns", 0)) < 1:
            continue                          # (it all but never walks from turn to turn: less than once a run on both sides)
        same = x is not None and y is not None and abs(x - y) <= max(least, part * max(abs(x), abs(y)))
        out.append((m, x, y, same))
    return out


def check(rom, key, scenes=SCENES, seeds=SEEDS, ticks=TICKS):
    """{scene: differences()} of one enemy with a script."""
    from . import enemyimport as ei
    ce = reader(key)
    rom = rom if isinstance(rom, ce.Rom) else ce.Rom(rom)
    place = rom if hasattr(rom, "code") else rom.data    # (a DS game's code is asked by address)
    data, book = ce.read(rom, key), ei.behaviours(key.split(":")[0])["enemies"][key]
    data, known = ei.complete(data, book, place), book.get("differs", {})
    made, shots = ei.make_script(data, place), {s["name"]: s for s in ei.make(data, place)["own"].get("shots") or ()}
    shots = {n: dict(s, harmless=s["life"]) if n.replace(" ", "_") in book.get("drawn", {}) else s for n, s in shots.items()}   # (drawn by our book: the test room shows no picture of it, so it is not compared)
    names = {n: name for name, n in made["entry"]["anims"].items()}
    moving, attack = (list(made["entry"]["anims"]) + [None])[:2]
    attack = made["entry"].get("attacks", attack)
    called = dict({a["name"]: a["number"] for a in data["anims"]}, **{s["name"]: s["anim"] for s in data["shots"]})
    begins = {called[n] for n in made["entry"].get("begins", ())}
    added = {n for more in made["entry"].get("others", {}).values() for n in more}       # (the same shot with pictures the original doesn't know)
    sent = {called[ei.picture(made["entry"], n)] for n in made["entry"]["shots"] if n not in book.get("drawn", {}) and n not in added} or None
    path_of = LATER[-1] + 1 if any("chase" in s for s in shots.values()) or "shoot_later" in made["lua"] else PATH
    room = book.get("room", {})
    children = {int(v["actor"], 16) - 0x02000000 for v in book.get("lets_go", {}).values() if "actor" in v}
    ticks = min(ticks, room.get("ticks", ticks))
    first, second = book.get("placed", (0, 0))
    placed = first | second << 16
    # (how far above the floor the original's own point is: its game sets most of them on the floor, but not one that flies. Of a body its maker lets
    # go, and of one our book gives a box of its own: as it stands here)
    if "point" in room:                                  # (one that bobs: how high it really floats, not where it was as we looked)
        point = room["point"]
    elif hasattr(ce, "ACTORS"):
        point = 0
    elif "body" in room or book.get("stands"):
        point = (book.get("stands") or data["stands"])[3]
    else:
        point = ce.Stage(rom, row_of(ce, rom, key), x=HOME, player=HOME - 100, variant=placed).feet
    for name, v in room.get("with", {}).items():
        made["lua"] = re.sub(r"(?m)^local %s = \S+" % name, "local %s = %s" % (name, v), made["lua"])
    holds = dict(made["entry"].get("holds") or {}, **{n: v[0] for n, v in made["entry"].get("made", {}).items()}, **{n: [of] for n, of in room.get("as", {}).items()})
    centred, seeds = bool(made["entry"].get("centred")), seeds * made["entry"].get("runs", 1)
    itself = (None, ei.body_shot(book))              # (whose sounds a script plays: not a blow's, a death's, and what belongs to a shot)
    heard = sorted({s["name"] for s in data.get("sounds") or () if s.get("name") and s.get("at") and (s.get("by") or None) in itself and not s.get("when") and s["name"] not in book.get("unheard", ())
                    and not ei.HURT.search(s["name"]) and not ei.NOT_ITS_OWN.match(s["name"])})
    out = {}
    for sc in scenes:
        if centred and {**SCENES, **RIGHT, **STRUCK}[sc][1]:               # (up there the screen would have gone with him)
            out[sc] = []
            continue
        a = [original(rom, key, moving, sc, s, names, ticks, sent, path_of, centred, begins, placed, room, children) for s in range(1, seeds + 1)]
        if not any(t.x for t in a):                 # (its maker lets nobody go in this scene)
            out[sc] = []
            continue
        b = [ours(made["lua"], made["anims"], shots, sc, s, made["sounds"], ticks, made["lengths"], holds=holds, path_of=path_of, centred=centred, point=point,
                  aside=room.get("aside", 0), limits=made["entry"].get("limits"), unseen=room.get("unseen", False), lets_go={n: v["at_once"] for n, v in made["entry"].get("lets_go", {}).items()}, parts=made["parts"], brought=bool(book.get("companion"))) for s in range(1, seeds + 1)]
        out[sc] = [(m, x, y, same or next((why for part, why in known.items() if m.startswith(part) or "%s: %s" % (sc.removesuffix(", right"), m) == part), False))
                   for m, x, y, same in differences(measure([t for t in a if t.x], moving, attack), measure(b, moving, attack), heard)]
    return out


def _one(job):
    path, key, scene = job
    if key.split(":")[0] in ("dos", "por", "ooe"):
        from . import dumps
        with contextlib.closing(dumps.open_dump(path, "nds-rom")) as d:
            return key, scene, check(d, key, [scene])[scene]
    with open(path, "rb") as f:
        return key, scene, check(f.read(), key, [scene])[scene]


def main(argv):
    from concurrent.futures import ProcessPoolExecutor

    from . import enemyimport as ei
    jobs = 2
    if "--jobs" in argv:
        i = argv.index("--jobs")
        jobs, argv = max(1, int(argv[i + 1])), argv[:i] + argv[i + 2:]
    if not argv:
        print(__doc__)
        return 2
    bad = 0
    with ProcessPoolExecutor(jobs) as pool:
        for key, sc, rows in pool.map(_one, [(argv[0], k, s) for k in argv[1:] or ei.behaviours("cotm")["enemies"] for s in {**SCENES, **RIGHT}]):
            print("%s, player %s" % (key, sc))
            for m, x, y, same in rows:
                bad += not same
                print("  %-5s %-34s %9s  ours %9s %s" % ("ok" if same is True else "known" if same else "DIFF", m, *("-" if v is None else "%.2f" % v for v in (x, y)), MEASURES[m][2]) + (" (%s)" % same if isinstance(same, str) else ""))
            print("  not measured (neither has it, or too seldom): %s" % (", ".join(m for m in MEASURES if m not in [r[0] for r in rows]) or "-"))
    print("%d measures differ" % bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
