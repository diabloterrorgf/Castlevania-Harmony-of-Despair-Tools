"""Enemies built of parts (big armours, golems, many bosses) as raw data: what the game does each tick, not finished pictures (Enemy
Import, the reading half). For the games of castle_room.py. Nothing of a game is in this file.

  record(game, rom, key)   the enemy's poses and, for each state of its code, the runs it was seen in
  bake(raw, rom)           frames and animations for the making half out of that, one frame for a pose
  fill(...)                a whole reading of such an enemy (what <game>.read gives)

A pose is a list of parts, the front one first: {"sheet", "frame", "palette", "at": [x, y] of its own point from the enemy's, "flip":
[across, down], "turn": the game's own angle or None (65536 all around; clockwise as
it is seen on the screen, around its own point, after "flip"),
"size": [across, down], "depth"}. The enemy looks left. A box: {"at": [l, t, r, b], "hits", "hittable",
"part": the part it belongs to, None for a helper that shows nothing,
"touch": it hurts where the body is, no weapon}.

Where the enemy is: its own actor stays where it was placed while its parts walk away. The big armours have a helper that shows nothing and
carries the box that can be hit; it goes with the body, so across it counts, and up and down the enemy's own actor (the floor).
"""
from collections import Counter

from . import castle_room
from . import enemy_watch as ew
from . import gba_art

__all__ = ["record", "bake", "fill", "source", "MAX_PARTS"]

MAX_PARTS = 40                       # (the Gorgon of Portrait of Ruin has 29; ownedit takes 64)
MAX_KEYS = 255                       # (of one animation, as scratch/ownedit.py has it)
_ALWAYS = 0.9                        # (a part is there this much of the enemy's life; what comes and goes is a shot or a puff)
_STATE = 0x0A                        # (where both games keep the state of an actor's code, its step in the next byte)


def _scene(game, rom, row, scene, variant):
    """[(state, step, the enemy's place, everything look() gave)] of one scene until the enemy is beaten, and who is always there."""
    px, up, walk, seed, stands, fights, ends = scene
    st = game.Stage(rom, row, player=px, player_y=up, seed=seed, variant=variant)
    st.stand_in(stands)
    ticks, there = [], Counter()
    for t in range(ends):
        if fights and t % 100 == 99:
            st.strike(1)
        if walk:
            st.move_player(int(px + walk * t), up)
        st.tick()
        if st.root not in st.actors or st.root in st.lived and st.hp(st.root) <= 0:
            break
        p, now = st.root & 0xFFFFFFFF, st.look()
        me = next(a for a in now if a["at"] == st.root)
        ticks.append((me["state"] if "state" in me else (st.mem.u8(p + _STATE), st.mem.u8(p + _STATE + 1))) + ((me["x"], me["y"]), now))
        there.update(a["at"] for a in now)
    always = {a for a, n in there.items() if n >= _ALWAYS * len(ticks)}
    # (the helper that goes with the body: the first that shows nothing and can be hit all the time)
    soft, order = Counter(), {}
    for _, _, _, now in ticks:
        for k, a in enumerate(now):
            order.setdefault(a["at"], k)
            soft[a["at"]] += a["sprite"] is None and any(b["hittable"] for b in a["boxes"])
    helpers = [a for a in always if soft[a] >= _ALWAYS * len(ticks) and a != st.root]
    helper = min(helpers, key=order.get, default=None)
    out = []
    for state, step, me, now in ticks:
        with_ = next((a for a in now if a["at"] == helper), None)
        if with_:
            if (with_["x"], with_["y"]) == (0, 0):         # (made, but not in its place yet)
                continue
            me = (with_["x"], me[1])
        out.append((state, step, me, now, with_ and (with_["x"], with_["y"])))
    return out, always


def _box(b, a, me, side):
    """A box from the enemy's point, looking left. An actor that is mirrored has its box mirrored around its own point."""
    l, t, r, d = ew.ltrb(b)
    if a["mirrored"]:
        l, r = -r, -l
    l, r = l + a["x"] - me[0], r + a["x"] - me[0]
    if side < 0:
        l, r = -r, -l
    return [round(l), round(t + a["y"] - me[1]), round(r), round(d + a["y"] - me[1])]


def record(game, rom, which, progress=None, scenes=ew.SCENES):
    """The raw data of one enemy. game: the game's module (hodis_enemies, aos_enemies)."""
    told = progress or (lambda done, steps: None)
    rom = rom if isinstance(rom, game.Rom) else game.Rom(rom)
    names = game.keys(rom)
    row = names.index(which) if which in names else which
    if type(row) is not int or not 0 <= row < game.ROWS:
        raise castle_room.RoomError("%s has no enemy %r" % (game.TITLE, which))
    variants = [v for v, _ in Counter(p["variant"] for p in game.places(rom).get(row, [])).most_common(4)] or [0]
    sheets, poses, known, runs, others = [], [], {}, [], set()
    for n, scene in enumerate(scenes):
        told(n, len(scenes))
        ticks, always = _scene(game, rom, row, scene, variants[n % len(variants)])
        last, colours = None, {}
        for state, step, me, now, soft in ticks:
            for a in now:                                # (it flashes when it is hit: other colours for a moment, which are no part of it)
                if a["colours"]:
                    colours[a["at"]] = a["colours"]
            # (some parts are made by a function every enemy uses: with pictures of the enemy's own sheet they are its own)
            parts = [a for a in now if a["at"] in always and (a["actor"] < castle_room.EFFECTS or a["sheet"])]
            others |= {a["actor"] for a in now if a["at"] not in always and any(b["hits"] for b in a["boxes"])}
            drawn = [a for a in parts if a["sprite"] is not None and a["gfx"] is not None and a["at"] in colours and not a["hidden"]]
            # (which way it looks: as most of its parts do that are not turned; the turned ones have pictures of their own for the other way)
            plain = [a for a in drawn if a["turn"] is None] or drawn
            side = -1 if sum(a["mirrored"] for a in plain) > len(plain) / 2 else 1
            drawn.sort(key=lambda a: a["depth"])
            pose = {"parts": [], "boxes": []}
            for a in drawn:
                sheet = {"sprite": a["sprite"], "gfx": a["gfx"], "palettes": colours[a["at"]][0] - castle_room.BASE}
                if sheet not in sheets:
                    sheets.append(sheet)
                pose["parts"].append({"sheet": sheets.index(sheet), "frame": a["part"], "palette": colours[a["at"]][1],
                                      "at": [round(side * (a["x"] - me[0])), round(a["y"] - me[1])],
                                      "flip": [a["mirrored"] != (side < 0), a["flipped"]],
                                      "turn": a["turn"] if side > 0 or a["turn"] is None else -a["turn"] % 65536, "size": list(a["scale"]), "depth": a["depth"]})
            for a in parts:
                part = next((k for k, d in enumerate(drawn) if d is a), None)
                pose["boxes"] += [{"at": _box(b, a, me, side), "hits": b["hits"], "hittable": b["hittable"], "part": part,
                                   "touch": b["hits"] and (b["hittable"] or part is None and (a["x"], a["y"]) == soft)} for b in a["boxes"]]
            key = repr(pose)
            if key not in known:
                known[key] = len(poses)
                poses.append(pose)
            if last is None or last["state"] != state:
                last = {"state": state, "scene": n, "from": me, "looks": side, "steps": []}
                runs.append(last)
            elif side != last["looks"]:                    # (it turns round, and its point with it: that is no way it went)
                last["from"], last["looks"] = (me[0] - side * last["steps"][-1][2][0], last["from"][1]), side
            moved = [round(side * (me[0] - last["from"][0]), 2) + 0.0, round(me[1] - last["from"][1], 2) + 0.0]
            now_ = [known[key], moved, step]
            if last["steps"] and last["steps"][-1][1:] == now_:
                last["steps"][-1][0] += 1
            else:
                last["steps"].append([1] + now_)
        if last:
            last["cut"] = True                             # (the scene ended in it)
    for r in runs:
        r.pop("from")
    told(len(scenes), len(scenes))
    return {"v": 1, "game": game.GAME, "key": names[row], "row": row, "sheets": sheets, "poses": poses, "runs": runs, "others": sorted(others),
            "missing": []}


def _plainest(runs):
    """(the run of a state that is given, its ticks [(pose, step, how far it came)], does it go round). The plainest: one that was seen to its end, of the
    order of steps seen most often, the shortest of those. One whose steps begin anew is given once, with all its steps, and goes round."""
    def told(r):
        out = []
        for n, _, _, step in r["steps"]:
            if not out or out[-1] != step:
                out.append(step)
        return tuple(out)

    def once(r):
        ticks = [(s[1], s[3], s[2]) for s in r["steps"] for _ in range(s[0])]
        first = ticks[0][1]
        again = next((k for k in range(1, len(ticks)) if ticks[k][1] == first and ticks[k - 1][1] != first), None)
        return (ticks[:again], True) if again else (ticks, False)
    round_ = [r for r in runs if once(r)[1]]
    whole = round_ or [r for r in runs if not r.get("cut")] or runs
    often = Counter(tuple(told(r)) if not round_ else () for r in whole).most_common(1)[0][0]
    # (of those that go round the one through the most steps: a walk may skip the step with the other leg)
    run = min((r for r in whole if round_ or told(r) == often), key=lambda r: (-len({s[1] for s in once(r)[0]}) if round_ else 0, len(once(r)[0])))
    return (run,) + once(run)


def bake(raw, rom, every=2, angles=128, most=MAX_PARTS, game=None):
    """{"frames", "anims", "missing"} for the making half (ENEMY_IMPORT.md section 6): one run of each state, a pose every `every` ticks, the
    turns in `angles` steps all around. A frame's "rom" is {"parts": [...]}, the front one first; its boxes go around all parts that
    can be hit, and around those that only hurt. An animation's "path": how far the enemy came until each key begins and until its end, looking
    left (its code walks it with its legs, not evenly)."""
    from .scratch import ownrom
    sprites = [game.pictures(rom, (s["sprite"], s["gfx"], s["palettes"]))[0] if hasattr(game, "pictures") else
               gba_art.Sprite(rom.data, raw["game"], s["sprite"], raw["key"]) for s in raw["sheets"]]
    frames, known, soles, anims, missing, step = [], {}, {}, [], [], 65536 // angles

    def around(boxes):
        return [f(b[k] for b in boxes) for k, f in enumerate((min, min, max, max))] if boxes else None

    def frame(n):
        pose = raw["poses"][n]
        parts, edges = [], []
        for p in pose["parts"]:
            q = sprites[p["sheet"]].frames[p["frame"]] if p["frame"] < len(sprites[p["sheet"]].frames) else None
            if not q:
                continue
            if p["size"] != [1.0, 1.0]:
                missing.append("frames: a part is stretched in the original, here it keeps its size")
            turn = round((p["turn"] or 0) / step) * step % 65536
            parts.append({"src": source(p["sheet"]), "frame": p["frame"], "palette": p["palette"], "at": p["at"], "flip": p["flip"], "turn": turn})
            x, y = min(v[0] for v in q), min(v[1] for v in q)
            l, t, _, b = ownrom.turned_box(x, y, max(v[0] + v[4] for v in q) - x, max(v[1] + v[5] for v in q) - y, p["flip"], turn)
            edges.append((l + p["at"][0], t + p["at"][1], b + p["at"][1]))
        if not parts:
            return None
        if len(parts) > most:
            missing.append("frames: more than %d parts at once; the ones farthest back are left out" % most)
        made = {"rom": {"parts": parts[:most]}, "palette": 0, "pivot": [-min(e[k] for e in edges[:most]) for k in (0, 1)],
                "body": around([b["at"] for b in pose["boxes"] if b["hittable"]]),
                "attack": around([b["at"] for b in pose["boxes"] if b["hits"] and not b["touch"]])}
        soles[repr(made)] = max(e[2] for e in edges[:most])
        return known.setdefault(repr(made), (len(known), made))[0]
    for state in sorted({r["state"] for r in raw["runs"]}):
        runs = [r for r in raw["runs"] if r["state"] == state]
        run, ticks, loop = _plainest(runs)
        keys, path = [], []
        apart = max(every, -(-len(ticks) // MAX_KEYS))         # (a long one gets fewer poses)
        if apart > every:
            missing.append("anim %d: it is so long that it has a pose every %d ticks only" % (state, apart))
        for k in range(0, len(ticks), apart):
            f, long = frame(ticks[k][0]), len(ticks[k:k + apart])
            if f is None:
                continue
            if keys and keys[-1][0] == f:
                keys[-1][1] += long
            else:
                keys.append([f, long])
                path.append(ticks[k][2])
        if not keys:
            continue
        anims.append({"number": state, "name": None, "loop": loop, "keys": keys, "path": path + [ticks[-1][2]]})
        if run.get("cut") and not loop:
            missing.append("anim %d: it was not seen to its end" % state)
        more = sorted({s[3] for r in runs for s in r["steps"]} - {s[1] for s in ticks})
        if more:
            missing.append("anim %d: other runs of it go through steps this one has not: %s" % (state, ", ".join(map(str, more))))
    frames += [f for _, f in sorted(known.values(), key=lambda v: v[0])]
    # (the game places each at a height of its own; here its soles stand at its point: as deep as its parts reach most of the time)
    deep = sorted(soles[repr(f)] for a in anims for n, long in a["keys"] for f in [frames[n]] for _ in range(long))
    down = deep[len(deep) // 2] if deep else 0
    for f in frames:
        for p in f["rom"]["parts"]:
            p["at"] = [p["at"][0], p["at"][1] - down]
        f["pivot"] = [f["pivot"][0], f["pivot"][1] + down]
        for k in ("body", "attack"):
            if f[k]:
                f[k] = [f[k][0], f[k][1] - down, f[k][2], f[k][3] - down]
    return {"frames": frames, "anims": anims, "missing": list(dict.fromkeys(missing))}


def source(n):
    """The name of sheet n in the picture table."""
    return "part%d" % n if n else "body"


def fill(game, rom, row, out, listed):
    """castle_room.watched's value for an enemy made of parts, whose own actor draws nothing: its frames, animations and boxes from the
    raw record. listed: its entry of the picture table."""
    raw = record(game, rom, row)
    sheets = {source(n): (s["sprite"], s["gfx"], s["palettes"]) for n, s in enumerate(raw["sheets"])}
    table = {k: game.place_of(s) if hasattr(game, "place_of") else
             (int(s["sprite"], 16), int(s.get("gfx_list") or s["pages"][0], 16), int(s["palettes"], 16)) for k, s in listed["sources"].items()}
    if sheets != table:
        raise castle_room.RoomError("%s: its parts are drawn from other sheets than the picture table says" % out["name"])
    got = bake(raw, rom, game=game)
    out.update(frames=got["frames"], anims=got["anims"], rom={"table": game.GAME, "enemy": out["key"].split(":")[1]})
    boxes = [b for p in raw["poses"] for b in p["boxes"]]
    out["touch"] = any(b["touch"] for b in boxes)
    usual = Counter(tuple(f["body"]) for a in out["anims"] for n, long in a["keys"] for f in [out["frames"][n]] if f["body"] for _ in range(long))
    level = Counter(round(s[2][1]) for r in raw["runs"] for s in r["steps"]).most_common(1)
    out["flies"] = not level or level[0][0] != 0
    out["sure"].update(flies="guess", stands="guess")
    lines = [m for m in out["missing"] if not m.startswith("everything but its numbers")] + raw["missing"] + got["missing"]
    if usual:
        # (its middle half stands on the floor: the body's box is around all its parts, a sword's reach included or not)
        out["stands"] = list(usual.most_common(1)[0][0][:3]) + [0]
    else:
        lines.append("stands: no box that can be hit was seen")
    if raw["others"]:
        lines.append("shots: %d kinds of things that hurt come and go beside its parts; they are not read for an enemy made of parts yet"
                     % len(raw["others"]))
    lines.append("die: how it falls apart is not given")
    out["missing"][:] = list(dict.fromkeys(lines))
    return out
