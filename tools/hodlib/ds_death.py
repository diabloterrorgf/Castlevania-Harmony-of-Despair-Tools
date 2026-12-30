"""How an enemy of a Nintendo DS Castlevania dies (Enemy Import, the reading half): what its own code shows from the last hit on until nothing of
it is left - its own animation, the pieces it breaks into, and the pictures all enemies share (flames, puffs, dust). The game's own code runs in the
test room (ds_room.py); this file reads what each actor would draw, as the game's drawing functions do. Nothing of a game is in this file.

  death(game, rom, row) -> {"sources": {name: romart source} beside the enemy's own, "keys": [[[part, ...], ticks], ...], "sounds": [[tick, number]],
                            "ends": the tick its last picture is gone, "missing": [...]}

A part, the front one first, places from the point where it died, looking left, y down:
  {"src", "frame", "palette", "at": [x, y], "flip": [across, down], "turn": 65536 all around, clockwise}      as in any ROM frame made of parts
  "piece": n           only the n-th part of that frame is shown (many enemies break into the parts of one picture)
  "m": [a, b, c, d]    in 4096ths, instead of flip and turn (both are then plain): a point x, y of the picture is shown at (a x + b y, c x + d y). For what
                       tumbles around all three axes, grows or shrinks.
  "alpha": 0 to 30     how solid it is, of 31 (left out: solid)
These three are left out where the plain form says it all. The spark every hit makes is not part of a death and is left out.
"""
import math

from .ds_room import DsRoomError, _need, _pixel

AT_TICK, EVERY, TRIES, LONGEST, UNSEEN, LYING = 60, 30, 30, 400, 300, 60      # (first hit, then every so many ticks, how often; and how long a death may take)
SOLID = 31


def _sin(v):
    """(sine, cosine) of an angle as the game takes it: in 4096 steps all around."""
    a = (v >> 4) * 2 * math.pi / 4096
    return math.sin(a), math.cos(a)


class _Look:
    """What each actor draws in a tick: its own drawing function runs, and what reaches the game's last routines is written down instead of drawn."""

    def __init__(self, st):
        self.st, self.drawn, self.who, self.missing = st, [], 0, []
        self.shows, self.empty = set(), {}                      # (drawing functions that showed a picture; those that ran and showed none, by whom)
        g = st.game.death_
        for at, one in g["draws"].items():
            st.cpu.add_pc_hook(at, lambda c, one=one: self._put(c, one))
        self.drawing = False
        for at in g["seen"]:                                   # (is it on the screen? for drawing it always is; what asks to know when to go gets the game's answer)
            st.cpu.add_pc_hook(at, lambda c: c.return_from_call(1) if self.drawing else None)

    def note(self, text):
        if text not in self.missing:
            self.missing.append(text)

    def of(self, ident):
        """[(depth, sheet, frame, piece, colour, x, y, matrix, alpha)] of an actor, the matrix as four floats."""
        st, p = self.st, ident & 0xFFFFFFFF
        draw, self.drawn, self.who = st.mem.u32(p + 4), [], ident
        if draw:
            st.current = ident
            st.cpu.regs[4] = p
            told, self.drawing = len(st.events), True
            try:
                st._call(draw, p)
            except DsRoomError as ex:
                self.note("death: its drawing function %#x stopped (%s)" % (draw, str(ex)[:60]))
            self.drawing = False
            del st.events[told:]
            if self.drawn:
                self.shows.add(draw)
            elif st.mem.s8(p + st.game.death_["alpha"]) > 0 and not self._hidden(p):
                self.empty.setdefault(draw, st.kind_of(ident))
        return self.drawn

    def _hidden(self, p):
        o, m = self.st.game.at, self.st.mem
        return m.u32(p + o.bits) & self.st.game.unseen or not m.s32(p + o.z) or m.s8(p + self.st.game.death_["blink"])

    def _put(self, c, one):
        st, p = self.st, c.regs[0]
        o, g, m = st.game.at, st.game.death_, st.mem
        c.return_from_call(0)
        bits, slot, alpha = m.u32(p + o.bits), m.s16(p + o.sprite), m.s8(p + g["alpha"])
        obj = m.u32(st._at(st.game.sprites) + 16 * slot + 12) if 0 <= slot < 0x100 else 0
        sheet = "effect" if obj == g["sheet"] else st.files.get(obj)
        if sheet is None:
            return self.note("death: a picture of a sheet that is neither its own nor the shared one (made by %#x)" % st.kind_of(self.who))
        count = m.u16(obj)                                     # (a picture there is none of is the last one, and stays that: the Spectral Sword's glow)
        if m.s16(p + o.frame) >= count:
            m.w16h(p + o.frame, count - 1)
        if alpha <= 0:
            return
        if bits & 0x20 and sheet == "effect":
            sheet = "effect_one"                               # (its parts all in one palette, whatever each names)
        x, y = (_pixel(m.s32(p + g["shown"] + 4 * k) + m.s32(g["camera"] + 4 * k)) for k in (0, 1))
        dx, dy = m.s16(p + o.dx), m.s16(p + o.dy)
        mat = self.matrix(bits, [m.u16(p + v) for v in g["angles"]], [m.s32(p + g["scale"] + 4 * k) / 4096 for k in (0, 1)])
        self.drawn.append((m.s32(p + g["shown"] + 8), sheet, m.s16(p + o.frame), m.u8(p + g["part"]) if one else None, m.s16(p + o.colour) + m.s16(p + o.more),
                           x + round(mat[0] * dx + mat[1] * dy), y + round(mat[2] * dx + mat[3] * dy), mat, alpha))

    @staticmethod
    def matrix(bits, angles, size):
        """Sized and mirrored first, then turned around z, y and x, and seen from the front."""
        w, h = size if bits & 8 else (1.0, 1.0)
        w, h = -w if bits & 0x80 else w, -h if bits & 0x100 else h
        (sx, cx), (sy, cy), (sz, cz) = (_sin(v) if bits & 1 << k else (0.0, 1.0) for k, v in enumerate(angles))
        a, b, c, d = cz * w, -sz * h, sz * w, cz * h
        return cy * a, cy * b, cx * c + sx * sy * a, cx * d + sx * sy * b


def _part(src, frame, piece, palette, x, y, mat, alpha):
    a, b, c, d = mat
    out = {"src": src, "frame": frame, "palette": palette, "at": [x, y], "flip": [False, False], "turn": 0}
    grid = [round(v * 4096) for v in mat]
    # (is it only flipped and turned? its two columns are then as long as before and stand square)
    if all(abs(v - 1) < 0.004 for v in (a * a + c * c, b * b + d * d)) and abs(a * b + c * d) < 0.004:
        side = a * d - b * c < 0
        if side:
            a, c = -a, -c
        turn = round(math.atan2(c, a) / (2 * math.pi) * 65536) % 65536
        if side and abs(turn - 32768) < 16:                     # (mirrored across and turned half round is upside down)
            out["flip"] = [False, True]
        elif not side and abs(turn - 32768) < 16:
            out["flip"] = [True, True]
        else:
            out["flip"], out["turn"] = [side, False], 0 if min(turn, 65536 - turn) < 16 else turn
    else:
        out["m"] = grid
    if piece is not None:
        out["piece"] = piece
    if alpha != SOLID:
        out["alpha"] = alpha
    return out


def _parts(look, base, drawn, side, at, used):
    """What was drawn as a frame's parts, the front one first, from the place `at` (side -1: it looked right, and is turned)."""
    st, game, parts = look.st, look.st.game, []
    drawn.sort(key=lambda q: -q[0])                           # (the largest depth is in front; of two alike the one drawn first)
    for _, sheet, frame, piece, colour, x, y, mat, alpha in drawn:
        if sheet.startswith("effect"):
            src, palette = sheet, colour - game.death_["colours"]
        else:
            first = max((n for n in st.palettes if n <= colour < n + 16), default=None)
            lit = game.common and first is None and 0 <= colour - game.common[0] < game.common[1]          # (its own picture in the colours all share)
            src = base.get((sheet, lit and game.common[2] or None))
            if lit:
                first = game.common[0]
            if first is None or src is None:
                look.note("death: pictures of a sheet of its own that the picture table does not name (%s)" % sheet)
                continue
            palette = colour - first
        if side < 0:                                      # (it looked right: all of it the other way round)
            mat = (-mat[0], -mat[1], mat[2], mat[3])
        if sheet.startswith("effect") and not st.mem.u8(st.mem.u32(game.death_["sheet"] + 4) + 12 * frame + 3):
            continue                                      # (an empty picture)
        used.add(src)
        parts.append(_part(src, frame, piece, palette, int(side * (x - at[0])), int(y - at[1]), mat, alpha))
    return parts


def _sparks(game, rom, row, variant, seed):
    """The kinds of actors a hit makes that does not kill it."""
    st, out = game.Stage(rom, row, variant=variant, player=100, seed=seed), set(game.death_["sparks"])
    st.stand_in(False)
    for t in range(AT_TICK + 5):
        told = len(st.events)
        hp = {p: st.hp(p) for p in st.actors if p in st.lived}
        if t == AT_TICK and min(hp.values(), default=0) > 60:
            st.strike(1)
        st.tick()
        st.look()
        if any(0 < st.hp(p) < v for p, v in hp.items() if p in st.actors):
            return out | {e[2] for e in st.events[told:] if e[1] == "spawn"}
    return out


# How it is brought to die, one after the other until one works: (where the player stands, the first blow). The second is for one that
# runs away once he is near (Yeti).
WAYS = (100, AT_TICK), (60, 30)


def death(game, rom, row, sources, variant=0, seed=1):
    """See the head of this file. sources: {(sprite file, what, palettes): the name the enemy's own pictures have}, as castle_room.watched has them."""
    _need(getattr(game, "death_", None), "death: %s's drawing functions are not known yet" % game.TITLE)
    for way in WAYS:
        out = _one(game, rom, row, sources, variant, seed, *way)
        if out:
            return out
    raise DsRoomError("it did not die in the test room")


def _one(game, rom, row, sources, variant, seed, player, first_blow):
    """The death brought about in one way; None: it did not die."""
    whole, rises = row in game.death_["whole"], row in game.death_["rises"]
    sparks = _sparks(game, rom, row, variant, seed)
    st = game.Stage(rom, row, variant=variant, player=player, seed=seed)
    st.stand_in(False)
    if row in game.death_.get("wet", {}):                    # (one that lives in water and dies otherwise there: so many pixels of it above its feet)
        st.flood(st.floor - 1 - game.death_["wet"][row])
    look = _Look(st)
    o = game.at

    def where(k):
        return tuple(math.floor(now[k][v]) for v in ("x", "y"))         # (where it is drawn: some stand off their own point, +0xA0 and +0xA2)
    seen, struck = False, -9
    before, spot, died, ours, keys, sounds, told, used = {}, {}, None, set(), [], [], 0, set()
    shared = game.common and game.common[2]
    base = {(path, colours if colours == shared else None): name for (path, _, colours), name in sources.items()}
    for t in range(first_blow + EVERY * TRIES + LONGEST):
        if died is None:
            # (when it can be seen: one that digs or hides has a death for being above the ground; one that never shows itself is hit after a while)
            if t >= first_blow and (t - first_blow) % EVERY == 0 and (seen or t > first_blow + UNSEEN):
                st.strike(9999)
                struck = t
            told = len(st.events)
        st.tick()
        now = {a["at"]: a for a in st.look()}
        if died is None:
            mine = {k: a for k, a in now.items() if a["row"] == row}
            gone = next((k for k, a in mine.items() if a["dead"]), None) or next((k for k in before if k not in now and struck >= t - 1), None)   # (one that only leaves is not dead)
            if gone is None and rises:                       # (one that always gets up again: a blow leaves it with 1 HP, and it falls)
                gone = next((k for k in mine if struck >= t - 1 and st.hp(k) == 1), None)
            if gone is None:
                look.empty.clear()
                seen = False
                for k in now:
                    seen |= bool(look.of(k)) and k in mine                                # (some keep a trail of where they were: they draw from the start, as in the game)
                before, spot = mine, {k: where(k) for k in mine}
                if t >= first_blow + EVERY * TRIES or t > first_blow and not mine:
                    return None
                continue
            died, point, ours = t, mine.get(gone) or before[gone], {k for k, a in now.items() if a["actor"] not in sparks} | {gone} if whole else {gone}
            side, (x0, y0) = -1 if point["mirrored"] else 1, where(gone) if gone in now else spot[gone]
        for e in st.events[told:]:
            if e[1] == "spawn" and e[3] in ours and not (t == died and e[2] in sparks):
                ours.add(e[4])
            elif e[1] == "sound" and e[3] in ours:
                sounds.append([t - died, e[2]])
        told = len(st.events)
        here = [k for k in now if k in ours]
        if not here:
            break
        if t - died >= LONGEST or rises and keys and keys[-1][1] > LYING:
            if keys and keys[-1][1] > LYING:
                keys[-1][1] = LYING
                look.note("death: it stays lying there; shown for %d ticks" % LYING)
            else:
                look.note("death: something of it stays longer than %d ticks" % LONGEST)
            break
        parts = _parts(look, base, [q for k in here for q in look.of(k)], side, (x0, y0), used)
        if keys and keys[-1][0] == parts:
            keys[-1][1] += 1
        else:
            keys.append([parts, 1])
    if died is None:
        return None
    for draw, who in look.empty.items():
        if draw not in look.shows:
            look.note("death: what the actor %#x shows is no picture (lines, shapes or light, drawn by %#x)" % (who, draw))
    while keys and not keys[-1][0]:
        keys.pop()
    if not keys:
        look.note("death: it is gone at once and shows nothing of its own, only the spark of the hit")
    return {"sources": {k: v for k, v in game.death_["sources"].items() if k in used}, "keys": keys, "sounds": sounds,
            "ends": sum(k[1] for k in keys), "missing": look.missing}


# What an enemy of ours can carry: pictures are solid or not there (scratch/artpack.py), and every size and angle of a flame is a picture of its own.
PICTURES, PARTS, NEAR, REACH, FAINT = 60, 24, 6, 200, 10


def thin(d):
    """The same death with fewer pictures, for an enemy of ours; it lasts as long as before. What is no more than a third solid is left out, the rest is solid;
    sizes go in eighths, angles in 32nds of a turn; a long one holds each picture for some ticks; of the shared flames and dust in a crowded picture
    those go first that lie behind others at the same spot; so does what has flown far away. "full" says how many pictures there were."""
    def part(p):
        p = dict(p)
        if p.pop("alpha", SOLID) <= FAINT or max(map(abs, p["at"])) > REACH:
            return None
        if "m" in p:
            m = [round(v / 512) * 512 for v in p["m"]]
            a, b, c, e = m
            if not 1 << 20 <= abs(a * e - b * c) <= 6 << 24:   # (seen from its edge, or almost nothing: under a sixteenth of its size; or right before one's eyes)
                return None
            q = _part(p["src"], p["frame"], p.get("piece"), p["palette"], *p["at"], tuple(v / 4096 for v in m), SOLID)
            p = q
        p["turn"] = round(p["turn"] / 2048) * 2048 % 65536
        return p

    def crowd(parts):
        out = []
        for p in parts:                                        # (the front one first)
            if len(parts) > PARTS and p["src"].startswith("effect") and sum(
                    q["src"] == p["src"] and abs(q["at"][0] - p["at"][0]) <= NEAR and abs(q["at"][1] - p["at"][1]) <= NEAR for q in out) >= 2:
                continue
            out.append(p)
        own = sum(not p["src"].startswith("effect") for p in out)
        room = max(0, PARTS * 2 - own)
        shared = [k for k, p in enumerate(out) if p["src"].startswith("effect")]
        left = set(shared[::max(1, -(-len(shared) // room))] if room else ())
        return [p for k, p in enumerate(out) if k in left or not p["src"].startswith("effect")]

    count = len({repr(k[0]) for k in d["keys"]})
    hold = max(1, -(-count // PICTURES))
    ticks = [parts for parts, n in d["keys"] for _ in range(n)]
    keys, done = [], {}
    for t in range(0, len(ticks), hold):
        k = id(ticks[t])
        if k not in done:
            done[k] = crowd([q for q in map(part, ticks[t]) if q])
        n = min(hold, len(ticks) - t)
        if keys and (keys[-1][0] == done[k] or not done[k]):   # (an animation has no empty picture: the one before stays for that moment)
            keys[-1][1] += n
        elif done[k]:                                          # (and it begins with the first that shows something)
            keys.append([done[k], n])
    used = {p["src"] for parts, _ in keys for p in parts}
    return dict(d, keys=keys, sources={k: v for k, v in d["sources"].items() if k in used}, full=count, ends=sum(n for _, n in keys))


MOST_PARTS = 64                # (of a frame, as ownedit takes them; the front ones stay)


def composed(game, rom, row, kind, sources, every=2, most=600):
    """(goes round, [[parts, ticks], ...], box) of something an enemy sends out that its own code draws of several pictures, sized and see-through (the Banshee's
    scream; a breath of fire). From its own point, looking left; one key for `every` ticks: [parts, ticks, box], the box where it hurts, [l, t, r, b] or None. Of a
    stream, which hurts at a point of each piece, it is what holds all points of that time. With it (power, bits) of a stream, else None. None: not seen in the scenes."""
    from . import enemy_watch
    base = {(at[0], c): n for at, n in sources.items() for c in {at[2], None}}
    for px, up, walk, seed, stands, _, ends in enemy_watch.SCENES + tuple(game.scenes) + tuple(game.more.get(row, ())):
        st = game.Stage(rom, row, player=px, player_y=up, seed=seed)
        st.stand_in(stands)
        look, who, ticks, boxes, power = _Look(st), None, [], [], None
        for t in range(ends):
            if walk:
                st.move_player(int(px + walk * t), up)
            st.tick()
            now = {a["at"]: a for a in st.look()}
            if who is None:
                who = next((k for k, a in now.items() if a["actor"] == kind and look.of(k)), None)
                if who is None:
                    continue
                maker = next((a for a in now.values() if a["row"] == row), now[who])
                side = -1 if maker["mirrored"] else 1
            if who not in now or len(ticks) >= most:
                break
            a = now[who]
            x0, y0 = st._point(who & 0xFFFFFFFF)
            points = [(side * (q[0] - x0), q[1] - y0) for q in st.streams.get(who & 0xFFFFFFFF, ())]
            power = power or next((q[2:] for q in st.streams.get(who & 0xFFFFFFFF, ())), None)
            seen = [q for q in look.of(who) if q[1].startswith("effect") or rom._opened(q[1]).frames[q[2]]]          # (a piece's last picture may be an empty one)
            ticks.append(_parts(look, base, seen, side, (x0, y0), set()))
            hurts = next((b for b in a["boxes"] if b["hits"]), None)
            boxes.append([hurts["x"], hurts["y"], hurts["x"] + hurts["w"], hurts["y"] + hurts["h"]] if hurts else
                         [f(q[k] for q in points) + d for f, k, d in ((min, 0, -1), (min, 1, -1), (max, 0, 1), (max, 1, 1))] if points else None)
        while ticks and not ticks[-1]:
            ticks.pop()
        if not ticks:
            continue
        # (does it go round? the shortest time after which all of it comes again, seen twice)
        again = next((n for n in range(every, len(ticks) // 2 + 1) if n % every == 0 and all(p == q for p, q in zip(ticks, ticks[n:]))), None)
        keys = []
        for k in range(0, again or len(ticks), every):
            n = min(every, (again or len(ticks)) - k)
            here = [b for b in boxes[k:k + n] if b]
            box = [f(b[i] for b in here) for i, f in enumerate((min, min, max, max))] if here else None
            if keys and (not ticks[k] or (keys[-1][0], keys[-1][2]) == (ticks[k], box)):
                keys[-1][1] += n                              # (nothing drawn for a moment: what was there stays, a picture can't be empty)
            elif ticks[k]:
                keys.append([ticks[k][:MOST_PARTS], n, box])
        return again is not None, keys, power
    return None
