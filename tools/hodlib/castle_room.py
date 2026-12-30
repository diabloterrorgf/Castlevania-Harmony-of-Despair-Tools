"""The test room and the reading that Harmony of Dissonance and Aria of Sorrow share (Enemy Import, the reading half): the two games run
on one engine with other places. hodis_enemies.py and aos_enemies.py give the places (`Stage.P`) and the lists; what is the same for
Circle of the Moon too is in enemy_watch.py. Nothing of a game is in this file.
"""
import json
import os
from collections import Counter

from . import arm7
from . import enemy_watch as ew
from . import gba_art

__all__ = ["RoomError", "Stage", "Places", "Drawn", "animation", "watched", "entries", "BASE", "EFFECTS"]

BASE = 0x08000000
EFFECTS = 0x1000000                  # actors from here on are the game's shared puffs, drops and numbers
_G = 0x02000000                      # the game's one block of memory
_SLOT = 0xFFFFFFFF                   # (the address in an actor's number)
_TRAP, _STACK, _STEPS = 0x03007E00, 0x03007C00, 600000
_CEILING = 8                         # (the ceiling: a Bat looks for one to hang from)
_DEEP = 2000                         # (how far below the floor lies when it is taken away)
_GROUND = 3                          # (a plain solid tile: bit 0 solid from above, bit 1 from below)
_OUTSIDE = 3                         # (a box this many pixels out of the body's is a weapon's, not the body's touch)


class RoomError(ValueError):
    pass


def _need(cond, what):
    if not cond:
        raise RoomError(what)


class Places:
    """Where a game keeps what the room uses. In an actor: at (its x, then its y, 16.16), flags (bit 6 mirrored, 5 hidden; the next byte's
    bit 3 "take it away"; the one after its colours, shifted by `colours`), slot (its sprite, then the frame shown), hp, row, variant.
    From the block of memory: players (pointers to the player), joined (the sprites in use). Elsewhere: actors (the first one), boxes,
    weapon and body (the player's). Functions: init, alloc, tick, idle (does nothing), plain (draws an actor as its frame is), shared
    (what makes puffs and drops for every enemy alike); drawing (from, to): the part of the tick that is skipped. hooks {place: the
    Stage's own function there}, nothing: functions that are skipped, made {place in hooks: registers of the new actor and its
    function}, met: the register that holds who asked. weapons: two of the player's, in turn. slots: those an enemy may get.
    height {row}: how far above the floor it must start. absent: the player's hit flags while it neither hits nor can be hit.
    depth (where, shift): how far back an actor is drawn. turns: where the angles and sizes of
    turned actors are, 40 bytes each."""

    def __init__(self, **k):
        self.__dict__.update(k)


class Stage:
    """One enemy's code in a flat room, with the same names as cotm_enemies.Stage. A game's module gives `P`, its places. actor: the enemy's row (row is the same); x,
    player: their x; floor: the floor's y; player_y: how high above it the player is; y: the enemy's own height, else on the
    floor; variant: the two numbers its place in a room gives it (the first in the low half). An actor in `actors` and `look` is a number: its address, and above bit 32 how many had
    that place before."""

    P = None

    def __init__(self, rom, actor, row=None, x=160, player=60, floor=160, player_y=0, variant=0, seed=1, y=None):
        self.rom, self.row, self.floor, self.t = rom, actor if row is None else row, floor, 0
        self.mem = m = arm7.Memory(rom=rom.data, strict=False)        # (one enemy reads through a pointer it cleared: harmless on the machine)
        self.cpu = c = arm7.ARM7(m)
        self.actors, self.events, self.struck, self.current = [], [], [], 0
        self.open, self.cage = False, None                 # (as in cotm_enemies: no floor; solid but for some pixels around a point)
        self.ids, self.shown = {}, {}                      # ({address: actor}, {actor: (animation, step) it showed last})
        self.kind, self.lived = {}, set()                  # ({actor: what it is}, those that ever had hit points)
        self.gfx, self.sprites, self.palettes, self.taken = [], {}, {}, set()
        self.painted = set()
        self.body = self.weapon = False
        g = self.P
        for at, f in [(at, getattr(self, f)) for at, f in g.hooks.items()] + [(at, _nothing) for at in g.nothing] + [
                (g.drawing[0], lambda c: c.set_pc(g.drawing[1], True))]:                          # (no drawing)
            c.add_pc_hook(at, f)
        self.seed = seed
        self.prepare()
        self._call(g.init)
        self.player = self._call(g.alloc, 0, 0, g.idle + BASE | 1)
        for at in g.players:
            m.w32h(_G + at, self.player)
        m.w8h(self.player + 0x70, g.weapons[0])
        m.w8h(self.player + 0x72, g.absent)
        self.move_player(player, player_y)
        # what the game does with a place of a room's list
        make, run, _, _, hp = rom.unpack("IIHHH", rom.table + 36 * self.row)
        self.root = p = self._call(g.alloc, g.slots[0], g.slots[1], g.idle + BASE | 1)
        self.kind[p] = self.row
        m.w8h(p + g.flags, 0x40 if x < player else 0)
        m.w8h(p + g.flags + 1, 2)
        m.w32h(p + g.variant, variant)
        m.w8h(p + g.row, self.row)
        m.w16h(p + g.hp, hp)
        m.w32h(p + 4, BASE + g.plain | 1)
        m.w32h(p, run)
        m.w32h(p + g.at, x << 16)
        m.w32h(p + g.at + 4, (floor - 1 - g.height.get(self.row, 0) if y is None else y) << 16)
        self.current = p
        self._call(make & ~1, p)
        self.events.clear()

    def prepare(self):
        """What a game's module sets in memory before the room is made."""

    def set_strike(self, power):
        """How a game's module makes the player's weapon hit with about `power`."""

    @property
    def seed(self):
        """The game's own random number; it goes on by itself."""
        return self.mem.u32(_G + 8)

    @seed.setter
    def seed(self, v):
        self.mem.w32h(_G + 8, v & 0xFFFFFFFF)

    def move_player(self, x, up=0):
        m, y = self.mem, self.floor - 1 - up
        m.w32h(self.player + self.P.at, x << 16)
        m.w32h(self.player + self.P.at + 4, y << 16)
        for at, box in ((self.P.body, (x - 6, y - 32, x + 6, y)), (self.P.weapon, (-2000, -2000, 2000, 2000))):
            for k, v in enumerate(box):
                m.w16h(at + 2 * k, v & 0xFFFF)

    # ---------------------------------------------------------------- the engine's services
    def _call(self, at, *args):
        res = self.cpu.run_call(at | 1, args, ra_trap=_TRAP, max_steps=_STEPS, sp=_STACK)
        _need(res.reason == "trap", "the function at %#x did not return" % at)
        return res.r0

    def _turn(self, c):
        self.current = self.ids.get(c.regs[4], c.regs[4])                           # (goes on into the actor's own function)

    def _kind(self, fn):
        kind = (fn & ~1) - BASE
        return kind + EFFECTS if kind in self.P.shared else kind

    def _made(self, c):
        slot, fn = (c.regs[k] for k in self.P.made[c.pc & ~1])
        if slot in self.ids:
            self._ended(self.ids[slot])
        at = self.ids[slot] = self.ids[slot] + (1 << 32) if slot in self.ids else slot
        self.kind[at] = self._kind(fn)
        if self.t or slot != self.P.actors:                      # (the first is the player)
            self.actors.append(at)
        self.events.append((self.t, "spawn", self.kind[at], self.current, at))

    def _ended(self, at):
        if at in self.actors:
            self.actors.remove(at)
            self.events.append((self.t, "gone", self.kind[at], at, at))

    def _step(self, c):
        at = c.regs[1]
        if not self.mem.u8(at + 0x6C) & 8 or not BASE <= c.regs[0] < BASE + len(self.rom.data):
            # (no animation was started and the game reads the sprite as one, or its code makes one up in memory: single frames then)
            self.shown.pop(self.ids.get(at, at), None)
            return
        self.shown[self.ids.get(at, at)] = (c.regs[0] - BASE, self.mem.u8(at + 0x6E))

    def _load(self, c):
        """Pictures: nothing is unpacked, a number stands for them."""
        if c.regs[0] not in self.gfx:
            self.gfx.append(c.regs[0])
        c.return_from_call(self.gfx.index(c.regs[0]))

    def _colours(self, c):
        """A palette of a list: the slot it is in (10 to 13 as in the game, then any other)."""
        key = (c.regs[0], max(0, _s32(c.regs[1])))
        slot = next((k for k, v in self.palettes.items() if v == key), None)
        if slot is None:
            slot = next((k for k in (10, 11, 12, 13, 14, 15, 4, 5, 6, 7) if k not in self.palettes), 15)
            self.palettes[slot] = key
        c.return_from_call(slot)

    def _colours_at(self, c):
        for k in range(max(1, c.regs[2] & 15) if BASE <= c.regs[0] < BASE + len(self.rom.data) else 0):     # (else made up in memory)
            self.palettes[(c.regs[3] + k) & 15] = (c.regs[0], (c.regs[1] & 0xFF) + k)
        c.return_from_call(0)

    def _join(self, c):
        used = self.taken | {self.mem.u8((p & _SLOT) + self.P.slot) for p in self.actors}
        n = next((k for k in range(0xEF) if k not in used), None)
        _need(n is not None, "the test room ran out of sprites")
        self.taken.add(n)
        gfx = c.regs[1]
        self.sprites[n] = (c.regs[0] - BASE, self.gfx[gfx] - BASE if gfx < len(self.gfx) else None)
        self.mem.w32h(_G + self.P.joined + 16 * n, c.regs[0])
        self.mem.w32h(_G + self.P.joined - 4 + 16 * n, gfx)
        c.return_from_call(n)

    def _unjoin(self, c):
        self.mem.w8h(c.regs[0] + self.P.slot, 0xFF)
        c.return_from_call(0)

    def _paint(self, c):
        self.painted.add(self.ids.get(c.regs[0], c.regs[0]))            # (some draw themselves in their own turn)
        c.return_from_call(0)

    def _tile(self, c):
        x, y = (_s16(v) for v in c.regs[:2])
        if self.cage:
            # (solid all around, but not without end: some look up until they find room)
            solid = (abs(x - self.cage[0]) > self.cage[2] or abs(y - self.cage[1]) > self.cage[2]) and abs(y - self.cage[1]) < _DEEP
        else:
            # (an open room still has a floor far below: some look down for one until they find it)
            solid = y >= self.floor + _DEEP if self.open else y >= self.floor or y < _CEILING or x < 0 or x >= 1900
        c.return_from_call(_GROUND if solid else 0)

    def _sound(self, c):
        self.events.append((self.t, "sound", c.regs[0] & 0xFFFF, self.current, self.current))
        c.return_from_call(0)

    def _hurt(self, c):
        """What reaches the player's damage function : the actor's kind, the power, the element bits."""
        at = c.regs[0]
        self.events.append((self.t, "hurt", (self.kind_of(self.current), self.mem.u16(at), self.mem.u16(at + 2)), self.current, self.current))
        c.return_from_call(0)

    def _met(self, c):
        """The end of the function that looks who hits whom: bit 0 of its answer is "the player was hit"."""
        who = c.regs[self.P.met]
        if self.mem.u16(c.regs[5]) & 1:
            self.struck.append((self.t, self.ids.get(who, who)))

    # ---------------------------------------------------------------- running
    def tick(self):
        """One 60th of a second: the game's own walk over its actors."""
        m, flags = self.mem, 1
        self.taken.clear()
        self.painted.clear()
        flags |= 0 if self.body else 4
        flags |= 0 if self.weapon else 2
        m.w8h(self.player + 0x72, flags if self.body or self.weapon else self.P.absent)
        m.w8h(self.player + 0x73, 0)
        try:
            self._call(self.P.tick)
        except arm7.CpuError as e:
            raise RoomError("actor %#x stopped at tick %d: %s" % (self.kind.get(self.current, 0), self.t, e)) from None
        self.weapon = False
        for p in [p for p in self.actors if not m.u32(p & _SLOT)]:
            self._ended(p)
        for p in self.actors:                              # (made with a function that does nothing, and given its own after that)
            if self.kind[p] == self.P.idle:
                self.kind[p] = self._kind(m.u32(p & _SLOT))
        self.lived.update(p for p in self.actors if self.hp(p) > 0)
        self.t += 1

    def stand_in(self, body):
        """With `body` the player has a body that enemies and their shots can hit."""
        self.body = body

    def strike(self, power):
        """The player's weapon hits everything that can be hit, during the next tick, for about `power`."""
        m = self.mem
        w = self.P.weapons
        now = w[1] if m.u8(self.player + 0x70) == w[0] else w[0]
        m.w8h(self.player + 0x70, now)
        self.set_strike(power)
        self.weapon = True

    def hp(self, p):
        return self.mem.s16((p & _SLOT) + self.P.hp)

    def kind_of(self, p):
        return self.kind.get(p, 0)

    def below(self, c):
        """How far below its point an actor asks for a tile."""
        return _s16(c.regs[1]) - self.mem.s16((self.current & _SLOT) + self.P.at + 6)

    def power_of(self, p):
        """(power, element bits) an actor hits with: from its row and the number of its attack, or what the game's module says."""
        return 0, 0

    def hit_by(self, kind):
        """The actor of this kind that hit the player's body since the last call, or None."""
        hit = next((p for _, p in self.struck if self.kind_of(p) == kind), None)
        self.struck.clear()
        return hit

    def kill(self, p):
        """(Nothing to do: the player's weapon reaches everything that lets itself be hit.)"""

    def weaken(self, row):
        for p in self.actors:
            if p in self.lived and self.mem.u8((p & _SLOT) + self.P.row) == row:
                self.mem.w16h((p & _SLOT) + self.P.hp, max(1, self.hp(p) // 2))

    def look(self):
        """The same as cotm_enemies.Stage.look, and for each actor its pictures: `sprite` and `gfx` (places in the ROM),
        `colours` (list, number), `hidden`, `draw` (the function that draws it), `depth` (0 in front),
        `turn` (its angle, 65536 all around, None: it is not turned). `part` is the frame shown, `anim` (place in the ROM, loops, step)."""
        m, g, out = self.mem, self.P, []
        mine = self.sprites.get(m.u8(self.root + g.slot), (None,))[0]
        for ident in self.actors:
            p = ident & _SLOT
            slot, flags = m.u8(p + g.slot), m.u8(p + g.flags)
            sprite, gfx = self.sprites.get(slot, (None, None)) if slot < 0xF0 else (None, None)
            boxes, shown = [], self.shown.get(ident) if sprite is not None else None
            anim = (shown[0], bool(m.u8(p + 0x6C) & 1), shown[1]) if shown else None
            active = m.u8(p + 0x72)
            if active & 1:
                b = g.boxes + 8 * m.u8(p + 0x73)
                power, bits = self.power_of(p)
                touch = not m.u8(p + 0x71)
                # (2: it does not hit; 4: it cannot be hit, a sword or a flame still hurts)
                for q, hits, hittable in ((b, not active & 2, False),
                                          (b + 4, touch and not active & 2, not active & 4)):
                    w, h = m.u8(q + 2), m.u8(q + 3)
                    if w and h and (hits or hittable):
                        boxes.append(dict(x=m.s8(q), y=m.s8(q + 1), w=w, h=h, hits=hits, hittable=hittable, kind=bits,
                                          power=power if hits else 0))
            turn, size = None, (1.0, 1.0)
            if m.u8(p + g.flags + 1) & 0x10:               # (it has one of 32 places for turned and stretched pictures)
                q = g.turns + 40 * (flags & 0x1F)
                if m.u32(q + 4) and m.u32(q + 8):
                    turn, size = m.u16(q), (m.s32(q + 4) / 65536, m.s32(q + 8) / 65536)
            lived = ident in self.lived
            out.append(dict(actor=self.kind[ident], at=ident, x=m.s32(p + g.at) / 65536, y=m.s32(p + g.at + 4) / 65536, part=m.u8(p + g.slot + 1),
                            sheet=sprite is not None and sprite == mine, mirrored=bool(flags & 0x40), flipped=bool(flags & 0x80),
                            hidden=bool(flags & 0x20) or not (m.u32(p + 4) or ident in self.painted),
                            draw=(m.u32(p + 4) & ~1) - BASE if m.u32(p + 4) else g.plain, scale=size, anim=anim,
                            row=m.u8(p + g.row) if lived else None,
                            dead=lived and self.hp(ident) <= 0, boxes=boxes, sprite=sprite, gfx=gfx,
                            depth=m.u8(p + g.depth[0]) >> g.depth[1], turn=turn,
                            colours=self.palettes.get(m.u8(p + g.flags + 2) >> g.colours & 15)))
        return out


def _s16(v):
    return ((v & 0xFFFF) ^ 0x8000) - 0x8000


def _s32(v):
    return (v ^ 0x80000000) - 0x80000000


def _nothing(c):
    c.return_from_call(0)


# ------------------------------------------------------------------------------------------------ one enemy whole

def animation(rom, at):
    """[(frame, ticks, attack box, body box)] of the animation at this place of the ROM; a box is None where the animation holds none
    (the enemy's code sets it then), else (x, y, w, h), w 0 for "none now"."""
    count, kind = rom.unpack("HH", at)
    _need(0 < count <= gba_art.MAX_STEPS and kind <= 3, "no animation at 0x%X" % at)
    steps = rom.unpack("I", at + 4)[0] - BASE if kind == 0 else at + 4
    out = []
    for k in range(count):
        if kind <= 1:
            out.append(rom.unpack("BB", steps + (4 if kind else 16) * k) + (None, None))
            continue
        frame, ticks = rom.unpack("HH", steps + 4 * (kind) * k)
        out.append((frame, ticks, rom.unpack("bbBB", steps + 4 * kind * k + 4),
                    rom.unpack("bbBB", steps + 4 * kind * k + 8) if kind == 3 else None))
    return out


class Drawn:
    """What the shared watching does not note: with which pictures each kind of actor was drawn (for each of its animations), by which
    function, which frames in turn where no animation shows them, what of it hurt the player, and whether it feels for a floor."""

    def __init__(self, stage):
        self.stage = stage
        self.pictures, self.by, self.poses, self.hurt, self.heard, self.dying = {}, {}, {}, {}, {}, {}
        self.floor, self.stood, self.there = set(), Counter(), Counter()
        self.entered = Counter()                           # (how often each step was begun: {(kind, _anim's): times}, to know how often its sound comes)
        self.count, self.on = 0, True                      # (rooms so far; off: the shots' trials are not noted)

    def room(self, rom, row, variant):
        me, Stage = self, self.stage

        class Room(Stage):
            def __init__(self, *a, **k):
                me.count += 1
                self.number, self.at_step = me.count, {}
                Stage.__init__(self, *a, **k)
                me.feet = getattr(self, "feet", 0)

            def look(self):
                now = Stage.look(self)
                for a in now if me.on else ():
                    kind, first = a["actor"], a["anim"] and a["anim"][0]
                    me.there[kind] += 1
                    if hasattr(self, "_anim"):
                        step = (a["anim"][0], a["anim"][-1]) if a["anim"] else (None, a["part"])
                        if self.at_step.get(a["at"]) != step:
                            self.at_step[a["at"]] = step
                            me.entered[kind, step] += 1
                    me.stood[kind] += abs(a["y"] + getattr(self, "feet", 0) - self.floor) <= 1.5
                    if a["sprite"] is not None and a["gfx"] is not None and a["colours"] and not a["hidden"]:
                        at = (a["sprite"], a["gfx"], a["colours"][0] - BASE), a["colours"][1]
                        ew.count(me.pictures.setdefault(kind, {}), first, at)
                        ew.count(me.by, kind, a["draw"])
                        if first is None:
                            run = me.poses.setdefault(kind, {}).setdefault((self.number, a["at"]), [])
                            if not run or run[-1][0] != a["part"]:
                                run.append([a["part"], 0])
                            run[-1][1] += 1
                return now

            def _sound(self, c):
                Stage._sound(self, c)
                if me.on and hasattr(self, "_anim") and self.current:
                    kind = self.kind_of(self.current)
                    key = self.events[-1][2], kind
                    step = self._anim(self.current & 0xFFFFFFFF)
                    ew.count(me.heard, key, step)
                    if self.at_step.get(self.current) != step:         # (a step that is over again within this tick: look() never sees it)
                        self.at_step[self.current] = step
                        me.entered[kind, step] += 1
                    me.dying.setdefault(key, set()).add(self.hp(self.current) <= 0)

            def _tile(self, c):
                if self.current & _SLOT:
                    down = self.below(c)
                    if -1 <= down <= 12:
                        me.floor.add(self.kind_of(self.current))
                Stage._tile(self, c)

            def _hurt(self, c):
                Stage._hurt(self, c)
                kind, power, bits = self.events[-1][2]
                if me.on:
                    ew.count(me.hurt, kind, (power, bits))
        return lambda **k: Room(rom, row, variant=variant, **k)

    def steps(self, kind):
        """[(frame, ticks)] of a kind that shows frames without an animation: what comes round again in its longest showing, or its one
        frame, or all as they came once. With it: does it go round? None: it showed none."""
        run = max(self.poses.get(kind, {}).values(), key=len, default=None)
        if not run:
            return None
        if len(run) == 1:
            return [(run[0][0], min(run[0][1], 60))], True
        middle = [tuple(r) for r in run[1:-1]]
        for n in range(1, len(middle) // 2 + 1):
            if all(a == b for a, b in zip(middle, middle[n:])):
                return middle[:n], True
        return [tuple(r) for r in run], False


def _attached(seen, body):
    """Is this kind of actor a part of the body: there as long as the body is, and never far from it?"""
    return bool(seen.flights) and all(f["from"] is not None and f["ticks"] > 0.6 * max(b["ticks"] for b in body.flights)
                                      for f in seen.flights[:3]) if body.flights else False


def watched(game, rom, which, progress=None, table=None):
    """(what read gives, the pictures it was drawn with: {source: {"sprite", "gfx", "palettes"}}). table: the picture table's entries
    by id, else those of rom_enemies/<game>.json (tools/rom_enemy_tables.py makes that from this). game: the game's module."""
    told = progress or (lambda done, steps: None)
    rom = rom if isinstance(rom, game.Rom) else game.Rom(rom)
    names, _hit_kind = game.keys(rom), game.hit_kind
    row = names.index(which) if which in names else which
    _need(type(row) is int and 0 <= row < game.ROWS, "%s has no enemy %r" % (game.TITLE, which))
    entry, drawn, missing = game.catalogue(rom)[row], Drawn(game.Stage), []
    placed = game.places(rom).get(row, [])
    variants = [v for v, _ in Counter(p["variant"] for p in placed).most_common(4)] or [0]
    make = drawn.room(rom, row, variants[0])
    seen, sounds = {}, {}
    scenes = ew.SCENES + tuple(getattr(game, "scenes", ())) + tuple(getattr(game, "more", {}).get(row, ()))
    for n, scene in enumerate(scenes):
        told(60 * n // len(scenes), 100)
        ew.watch(drawn.room(rom, row, variants[n % len(variants)]), row, scene, seen, sounds, step=lambda a: a["anim"][2])
    drawn.on = False
    told(60, 100)
    stats = {k: v for k, v in entry["stats"].items() if k not in ("level", "mp")}
    out = {"v": 1, "game": game.GAME, "key": entry["key"], "source": row, "name": entry["name"], "boss": row in game.BOSSES, "copy_of": None,
           "stats": dict(stats, drops=entry["drops"]), "faces": "left", "rom": None, "stands": None,
           "flies": None, "touch": None, "frames": [], "anims": [], "shots": [], "sounds": [],
           "places": [dict(p, area=None) for p in placed],
           "sure": {**game.SURE, "frames": "code", "anims": "code",
                    "boxes": "code", "shots": "code", "sounds": "code", "stands": "guess", "flies": "code"}, "missing": missing}
    missing.append("places: the name of the castle's area a room belongs to" if placed else
                   "places: no room's list holds it (another enemy or an event brings it)")

    def sound(number, kind, when):
        """"by" and "at" only where the game's streams are known: who plays it (null: the enemy itself, else its shot's code) and in which steps
        of which animations it began, the most frequent first ([null, picture]: its code had set a picture by itself). "often": for each of
        them, how many times it comes when that step is shown (0.5: one time in two; 2.5: two or three times while it lasts)."""
        out = {"number": number, "name": None, "when": "death" if when == {"death"} else None}
        if getattr(game, "voices", None):
            if kind in (row, body):                          # (its HP says it: it may have died before the end of a scene)
                out["when"] = "death" if drawn.dying.get((number, kind)) == {True} else None
            out.update(name=rom.voice(number), by=None if kind in (row, body) else game.SHOT_NAMES.get(kind, "shot%x" % kind),
                       at=[list(p) for p, _ in drawn.heard.get((number, kind), Counter()).most_common(24)],
                       often=[round(n / max(1, drawn.entered[kind, tuple(p)]), 3) for p, n in drawn.heard.get((number, kind), Counter()).most_common(24)])
        return out
    mine = [a for a, s in seen.items() if s.rows[row] and a in drawn.pictures]
    body = row if row in mine else max(mine, key=lambda a: seen[a].ticks, default=None)
    entry_id = entry["key"].split(":")[1]
    listed = (entries(game.GAME) if table is None else table).get(entry_id)
    if listed and (body is None and listed.get("parts") or row in getattr(game, "PARTS", ())):
        from . import enemy_parts
        for (number, kind), when in sorted(sounds.items()):
            out["sounds"].append(sound(number, kind, when))
        return enemy_parts.fill(game, rom, row, out, listed), {}
    if body is None:
        parts = sum(1 for a in seen if a < EFFECTS and a in drawn.pictures)
        missing.append("everything but its numbers: %s" % ("its body is made of parts, %d kinds of actors that its code moves" % parts if parts
                                                            else "it never drew itself in the test room"))
        return out, {}
    sources, known = {}, {}
    for name, src in (listed or {"sources": {}})["sources"].items():
        sources[game.place_of(src) if hasattr(game, "place_of") else
                (int(src["sprite"], 16), int(src.get("gfx_list") or src["pages"][0], 16), int(src["palettes"], 16))] = name

    def source(kind, first):
        """(name of the source, palette, sprite) of what this kind is drawn with most in this animation; None: it never showed itself."""
        c = drawn.pictures[kind].get(first)
        if not c:
            return None
        at, colours = c.most_common(1)[0][0]
        if at not in sources:
            sources[at] = "body" if not sources else "part%d" % len(sources)
            if listed:
                missing.append("rom: some of its pictures are not in the table")
        if hasattr(game, "pictures"):                      # (a DS game: its files, not places in the ROM)
            return (sources[at], colours) + game.pictures(rom, at)
        pages = 1 if rom.data[at[1]] < 2 else len(gba_art.gfx_list(rom.data, at[1], entry["name"]))
        return sources[at], colours, gba_art.Sprite(rom.data, game.GAME, at[0], entry["name"]), pages

    def steps_of(sprite, first):
        if hasattr(game, "pictures"):                      # (of the sprite this kind is drawn with, which may be another enemy's)
            return [(n, ticks, None, None) for n, ticks in sprite.anims[first]]
        return animation(rom, first)

    def draws(where, n):
        """Can this frame be drawn from its source? (the parts of some big ones lie on pages that other actors load)"""
        frames = where[2].frames
        return n < len(frames) and frames[n] and all(p[6] < where[3] for p in frames[n])

    drawing, drawn_off = [body], getattr(game, "off", {}).get(row, (0, 0))         # (whose pictures are being taken; how far off its point its code draws the body)

    def frame(where, n, box, weapon, across=False):
        name, colours, sprite, _ = where
        k = (name, colours, n, tuple(box or ()), tuple(weapon or ()), across, drawing[0] == body)
        if k not in known:
            parts = sprite.frames[n]
            known[k] = len(out["frames"])
            ox, oy = drawn_off if where[0] == "body" and drawing[0] == body else (0, 0)
            if across:                                       # (it looks the other way from who sends it: turned to look left as all do)
                l, t = min(p[0] for p in parts), min(p[1] for p in parts)
                r = max(p[0] + p[4] for p in parts)
                part = {"src": name, "frame": n, "palette": colours, "at": [0, 0], "flip": [True, False], "turn": 0}
                box, weapon = ([-b[2], b[1], -b[0], b[3]] if b else b for b in (box, weapon))
                out["frames"].append({"rom": {"parts": [part]}, "palette": colours, "body": box, "attack": weapon, "pivot": [r, -t]})
                return known[k]
            out["frames"].append({"rom": {"src": name, "frame": n}, "palette": colours, "body": box, "attack": weapon,
                                  "pivot": [-min(p[0] for p in parts) - ox, -min(p[1] for p in parts) - oy] if parts else [0, 0]})
        return known[k]

    further = {}                                             # (the boxes of a step beside its first that hurts, by its animation's list of steps)

    def anims(kind, box, label):
        """[(number, loops, keys, does it hurt, only seen dying)] of a kind of actor."""
        s, made = seen[kind], []
        drawing[0] = kind
        sides = [f["turned"] for f in s.flights if "turned" in f]
        across = kind != body and getattr(game, "HELD", None) is not None and bool(sides) and all(sides)      # (what a glyph casts is drawn looking right)

        def still(n):
            return ew.usual_boxes(s.still[n], _hit_kind) if n in s.still else None
        for first in sorted(s.anims):
            steps, hurts, more = [], False, []
            where = source(kind, first)
            if where is None:
                continue
            dying = first in s.dying and first not in s.alive
            for k, (n, ticks, attack, bodybox) in enumerate(steps_of(where[2], first)):
                c = s.boxes.get((first, k))
                boxes = ew.usual_boxes(c, _hit_kind) if c else None
                if not draws(where, n):
                    missing.append("%s: a step of animation %d has no picture of its own (nothing, or parts on other actors' pages)" % (label, first))
                    continue
                if boxes is None and not dying:
                    missing.append("%s: the boxes of a step that was never seen" % label)
                hurts |= any(b["hits"] for b in boxes or ())
                steps.append([frame(where, n, *box(boxes), across), max(1, ticks)])
                more.append([[-b[2], b[1], -b[0], b[3]] if across else b for b in ew.more_hits(boxes)])
            if steps:
                made.append((first, s.anims[first], steps, hurts, dying))
                further[id(steps)] = more
        plain = sum(drawn.pictures[kind].get(None, Counter()).values())
        # (the body shows a frame or two before its first animation; that is no pose of its own)
        if plain and (kind != body or not made or plain > sum(sum(c.values()) for c in drawn.pictures[kind].values()) / 5):
            where, steps, (shown, round_) = source(kind, None), [], drawn.steps(kind)
            if not round_:
                missing.append("%s: its code picks its frames; they stand as they came in one flight" % label)
            for n, ticks in shown:
                boxes = still(n)
                if not draws(where, n):
                    missing.append("%s: its frame %d has no picture of its own (nothing, or parts on other actors' pages)" % (label, n))
                else:
                    steps.append([frame(where, n, *box(boxes), across), ticks])
            if steps:                    # (its number: the place of its code, no animation stands there)
                made.append((kind, round_, steps, any(b["hits"] for n, _ in shown for b in
                                                    still(n) or ()), False))
        elif plain and getattr(game, "HELD", None):          # (single pictures its code sets between its animations: a leap, a fall)
            where, longest = source(kind, None), {}
            for run in drawn.poses[kind].values():
                for n, ticks in run:
                    longest[n] = max(longest.get(n, 0), ticks)
            for n, ticks in sorted(longest.items()):
                if ticks > 1 and draws(where, n):            # (one tick: what it shows before its first animation)
                    boxes = still(n)
                    made.append((game.HELD + n, False, [[frame(where, n, *box(boxes)), ticks]], any(b["hits"] for b in boxes or ()), False))
        return made

    def composed(kind):
        """(as anims gives one) something its code draws of several pictures at once, sized and see-through; None: it wasn't seen, or not all can be drawn."""
        from . import ds_death
        from .scratch import ownrom
        got = ds_death.composed(game, rom, row, kind, sources)
        if not got:
            return None
        again, shown, power = got
        if power:                                            # (where the player stood it may not have reached him)
            drawn.hurt.setdefault(kind, Counter())[power] += 1
        opened, keys = ownrom.open_sources({"rom": {"game": game.CODE, "sources": listed["sources"]}}, rom.files), []
        for parts, ticks, box_ in shown:
            pivot = ownrom.draw(opened, {"parts": parts}, 0)[1] if parts else (0, 0)
            keys.append([len(out["frames"]), ticks])
            out["frames"].append({"rom": {"parts": parts}, "palette": 0, "body": box_, "attack": None, "pivot": [int(v) for v in pivot]})
        return kind, again, keys, any(b for _, _, b in shown), False

    def split(boxes):
        """(its body, the other boxes) of a picture of a DS game: all boxes that can be hit and touch each other, around the biggest one (a body is often an
        upper and a lower half); one that lies apart (the tip of a raised spear) is a weapon's."""
        can = sorted((b for b in boxes or () if b["hittable"]), key=lambda b: -b["w"] * b["h"])
        if not can or not getattr(game, "HELD", None):
            return ew.body_box(boxes), list(boxes or ())
        l, t, r, d = ew.ltrb(can.pop(0))
        for _ in range(len(can)):
            for b in list(can):
                q = ew.ltrb(b)
                if q[0] <= r + 1 and q[2] >= l - 1 and q[1] <= d + 1 and q[3] >= t - 1:
                    l, t, r, d = min(l, q[0]), min(t, q[1]), max(r, q[2]), max(d, q[3])
                    can.remove(b)
        # (a half of the body that only hurts for a while, right above or below the rest and as wide, is no weapon)
        half = [b for b in boxes if not b["hittable"] and abs(b["x"] - l) <= 2 and abs(b["x"] + b["w"] - r) <= 2 and b["y"] <= d + 1 and b["y"] + b["h"] >= t - 1]
        return [l, t, r, d], [dict(b, hittable=False) for b in can] + [b for b in boxes if not b["hittable"] and b not in half]

    def body_box(boxes):
        return split(boxes)[0]

    all_boxes = [ew.usual_boxes(c, _hit_kind) for cs in (seen[body].boxes, seen[body].still) for c in cs.values()]
    usual = Counter(tuple(b) for bs in all_boxes for b in [body_box(bs)] if b).most_common(1)
    usual = list(usual[0][0]) if usual else None

    def touches(b, against):
        l, t, r, d = ew.ltrb(b)
        return bool(against) and (l >= against[0] - _OUTSIDE and t >= against[1] - _OUTSIDE and
                                  r <= against[2] + _OUTSIDE and d <= against[3] + _OUTSIDE)

    def of_body(boxes):
        if boxes is None:
            return usual, None
        box, rest = split(boxes)
        return box, ew.weapon_box([b for b in rest if not touches(b, box or usual)])
    deaths = 0
    for number, loop, steps, _, dying in anims(body, of_body, "its body"):
        name = None
        if dying:
            deaths += 1
            name = "die" if deaths == 1 else "die_%d" % deaths
        elif getattr(game, "HELD", None) and number >= game.HELD and number != body:
            name = "held_%d" % (number - game.HELD)
        out["anims"].append({"number": number, "name": name, "loop": loop, "keys": steps})
    for n in getattr(game, "over", {}).get(row, ()):         # (what its code lays over its body: single pictures around the spot they are turned by)
        where = next((source(body, k) for k in seen[body].anims if source(body, k)), None)
        _need(where and draws(where, n), "%s has no picture %d" % (entry["name"], n))
        drawing[0] = None
        out["anims"].append({"number": game.HELD + n, "name": "held_%d" % n, "loop": False, "keys": [[frame(where, n, None, None), 1]]})
        drawing[0] = body
    for number in getattr(game, "unseen_", {}).get(row, ()):
        if any(a["number"] == number for a in out["anims"]):
            continue
        st = make(player=60, player_y=0, seed=1)
        st.tick()
        who = next((a["at"] for a in st.look() if a["actor"] == body), None)
        shown = next((source(body, k) for k in seen[body].anims if source(body, k)), None)
        _need(who and shown and 0 <= number < len(shown[2].anims), "%s has no animation %d" % (entry["name"], number))
        boxes, steps = st.forced(who, number), []
        for k, (n, ticks, _, _) in enumerate(steps_of(shown[2], number)):
            if draws(shown, n):
                found = [dict({x: v for x, v in b.items() if x != "kind"}, **_hit_kind(b["kind"])) for b in boxes[k]] if k in boxes else None
                steps.append([frame(shown, n, *of_body(found)), max(1, ticks)])
        if steps:
            out["anims"].append({"number": number, "name": None, "loop": False, "keys": steps, "forced": True})
    if getattr(game, "HELD", None) and sources:
        have = {a["number"] for a in out["anims"]}
        sheet = next(at for at, n in sources.items() if n == "body")[0] if "body" in sources.values() else None
        unseen = [str(k) for k in range(len(rom.steps(sheet)) if sheet else 0) if k not in have or k == body]
        if unseen:
            missing.append("anims: number %s of its sheet never came up (another enemy's with the same sheet, those of what it sends out, ones the game never uses, or moves the test room did not bring out)" % ", ".join(unseen))
    out["touch"] = any(b["hits"] and touches(b, body_box(bs) or usual) for bs in all_boxes for b in bs)
    try:
        falls = ew.falls(make, body)
    except RoomError:                                        # (without a floor its code looks for one without end: Tin Man. So it stands on one)
        _need(getattr(game, "HELD", None), "%s can't be without a floor" % entry["name"])
        falls = True
    if falls is None:
        out["sure"]["flies"] = "guess"
        missing.append("flies: it was not there long enough to see, or it leaps and was never seen to land")
    else:
        steps = seen[body].steps
        level = not any(y for _, y in steps)
        falls = falls or body in drawn.floor and drawn.stood[body] > drawn.there[body] / 2       # (it feels for the floor and is on it)
        out["flies"] = not (falls or level)
        out["sure"]["flies"] = "code" if falls else "guess"
    if usual:
        out["stands"] = usual[:3] + [round(drawn.feet) if falls else usual[3]]
    else:
        missing.append("stands: no box that can be hit was seen")
    others = [a for a in sorted(seen) if a != body and a < EFFECTS and a in drawn.pictures]
    if getattr(game, "HELD", None):                          # (what is only there once it is beaten: its pieces, a blast)
        after = [a for a in others if not seen[a].living]
        others = [a for a in others if a not in after]
        blast = sorted({drawn.hurt[a].most_common(1)[0][0][0] for a in after if a in drawn.hurt})
        if blast:
            missing.append("death: something it leaves behind when it is beaten hurts the player (power %s)" % ", ".join(map(str, blast)))
    held = [a for a in others if a not in getattr(game, "loose", {}).get(row, ()) and _attached(seen[a], seen[body])]
    hurting = [a for a in others if a not in held and
               (a in drawn.hurt or any(b[1] for s in (seen[a].boxes, seen[a].still) for c in s.values() for k in c for q in k
                                       for b in q if b[0] == "hits"))]
    for n, kind in enumerate(hurting):
        told(65 + 35 * n // len(hurting), 100)
        s, name = seen[kind], game.SHOT_NAMES.get(kind, "shot%x" % kind)
        made = [a for a in anims(kind, lambda bs: (next((ew.ltrb(b) for b in bs or () if b["hits"]), None), None), "shot %s" % name)]
        if not made:
            missing.append("shot %s: its pictures (not drawn as an animation)" % name)
            continue
        if set(drawn.by[kind]) - {game.Stage.P.plain}:
            missing.append("shot %s: its code draws it turned, stretched or shining, its frames show it plain" % name)
        if kind in getattr(game, "composed", {}).get(row, ()):
            whole_ = composed(kind)
            if whole_:
                made = [whole_]
                missing[:] = [m for m in missing if not m.startswith("shot %s: " % name)]          # (what was missing without it)
        main, nth, numbers = next((k for k, a in enumerate(made) if a[3]), 0), 0, []
        for k, (number, loop, steps, _, _) in enumerate(made):
            nth += k != main
            there = next((o for o in out["anims"] if o["number"] == number), None)
            if there and there["keys"] != steps:                     # (the same steps with other boxes: a number of its own, in its code)
                number, there = kind + 1 + k, None
            numbers.append(number)
            if there:                                                # (two shots with the same picture and boxes)
                continue
            out["anims"].append({"number": number, "name": name if k == main else "%s_%d" % (name, nth), "loop": loop, "keys": steps})
            if any(further.get(id(steps), ())):
                out.setdefault("more_boxes", {})[number] = further[id(steps)]
        if kind in drawn.hurt:
            power, bits = drawn.hurt[kind].most_common(1)[0][0]
        else:
            hits = [b for cs in (s.boxes, s.still) for c in cs.values() for b in ew.usual_boxes(c, _hit_kind) if b["hits"]]
            power, bits = (hits[0]["power"], hits[0]["raw"]) if hits else (None, 0)
            missing.append("shot %s: it never hit the player; its power and element are the enemy's own" % name)
        life, walls, leaves = ew.shot_lives(make, kind)
        shot = {"name": name, "anim": numbers[main], "attack": power, "element": _hit_kind(bits)["element"], **{k: v for k, v in _hit_kind(bits).items() if k == "elements"},      # (all of them, where the game's reader says)
                "gravity": ew.fall(ew.flights(s)), "life": life, "at": ew.start([f["from"] for f in s.flights if f["from"]]),
                "walls": walls, "hit": ew.shot_ends(make, kind), "struck": ew.shot_struck(make, kind)}
        if leaves:
            shot["leaves"] = True                                    # (as in cotm_enemies)
        for k, v in shot.items():
            if v is None:
                missing.append("shot %s: %s" % (name, "no element, a plain hit" if k == "element" else
                                                ew.starts_text([f["from"] for f in s.flights if f["from"]]) if k == "at" else k))
        out["shots"].append(shot)
    unseen = [k for k in drawn.hurt if k != body and k not in drawn.pictures]
    if unseen:
        missing.append("shots: %d kinds of attack hurt the player without a picture of their own (power %s)" % (
            len(unseen), ", ".join(str(drawn.hurt[k].most_common(1)[0][0][0]) for k in unseen)))
    if not deaths:
        missing.append("die: it has no animation of dying (it goes in a puff, burns or breaks into pieces)")
    if held:
        missing.append("frames: %d kinds of parts are drawn by actors of their own beside the body (limbs, a weapon it holds), so the "
                       "body's frames lack them" % len(held))
        if any(k in drawn.hurt for k in held):
            missing.append("boxes: some of those parts hurt, and their boxes are not in the body's frames")
    for (number, kind), when in sorted(sounds.items()):
        out["sounds"].append(sound(number, kind, when))
    if listed:
        out["rom"] = {"table": game.GAME, "enemy": entry_id}
    else:
        missing.append("rom: its pictures are not in the table yet")
    out["missing"] = list(dict.fromkeys(missing))
    told(100, 100)
    return out, {name: {"sprite": at[0], "gfx": at[1], "palettes": at[2]} for at, name in sources.items()}


def entries(game):
    """{id: its entry in rom_enemies/<game>.json}, by which an enemy's pictures travel."""
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "rom_enemies", game + ".json")
    if not os.path.isfile(p):
        return {}
    with open(p, encoding="utf-8") as f:
        return {e["id"]: e for e in json.load(f)["enemies"]}
