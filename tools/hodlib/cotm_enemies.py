"""Castlevania: Circle of the Moon's enemies as data, read from the player's own ROM (Enemy Import, the reading half).

Nothing of the game is in this file: names (our own list, the game keeps none that can be read), offsets and actor
numbers only. Everything else is read or recorded from the ROM in memory; nothing is written.

Builds on DanaCrysalis's work (CVHDmods, ported with permission, MIT: NOTICE.md): the picture tables and their formats, through cotm_gfx.py;
from CVHDmods' tools/trace_cotm_summons.py, by way of our cotm_trace.py, the place of the actor table, the code the game copies into fast memory, and
the way of running the game's own routines with stand-ins for its engine. The lists of strength, attacks and rooms, the test room and what is
recorded in it are our own.

  Rom(data)              a checked ROM: the USA and European cartridge and their Advance Collection copies
  catalogue(rom)         every enemy row: key, name, hp, attack, defence, exp, drops, element
  enemy(rom, key)        one enemy whole: catalogue entry + palettes, frames, anims, boxes, shots, sounds, places
  Stage(rom, actor)      the test room itself: the game's own code for one enemy, run tick by tick on arm7.py

How the ROM keeps an enemy (row i, 0-141; ROM base 0x08000000, little-endian):
  0x0CB2B8 + 20 i   u16 kind, s16 hp, attack, defence, u32 exp, then two drops (u16 item, u16 chance of 10000)
  0x0CBDD0 + 40 i   s16 ?, s16 ?, then 8 attacks (s16 kind, s16 power)
  0x0CD400 + 12 i   animation script, OAM parts (cotm_gfx)      0x0CDAA8 + 16 i   palette, packed tiles (cotm_gfx)
  0x0D7DD0 + 28 r   room r: its placement list, the 8 enemy rows whose pictures it loads, u16 the actor that sends
                    enemies into it all the time (Medusa Heads, Zombies; 0 none), u16 ?, u32 ?
  a placement       s16 x, y, u16 actor, u16 variant, u16 ?, u16 flags; flags 0x8000 ends the list
  kind              low 4 bits the element (ELEMENTS); an enemy takes half damage from its own (function 0x080137B8)
Drops: chance grows with luck, chance + chance * (luck - 100) / 200, at most half (0x08013D4E).

Hit boxes, shots, timing and sounds are NOT tables: each enemy's code sets them. So the enemy's own code is run, in a
flat test room with a stand-in player, and what it does is recorded (Stage). An actor is 0xBC bytes, its functions
from the actor table; at +0x38 its sprite (0x14/0x18 position on the screen, 0x28 the part shown, 2 flags: 0x10
mirrored), at +0x3C its own values (+0x18 hp, +0x1C row, +0 bit 0 dead). A box (0x34 bytes, list at 0x020202A8) has
half sizes at +6/+8, the centre's offset at +0xA/+0xC, kind at +4, power at +0xE and at +1 bit 0 "hits the player",
bit 2 "can be hit". Pictures are drawn facing left; the game mirrors them to face right.

Every kind of data says how sure it is (SURE): "code" (read or run from the game's code), "picture" (checked by
looking at the pictures), "outside" (known from outside the ROM), "guess".
"""
import re
import struct
from collections import Counter

from . import arm7
from . import cotm_gfx as cg
from . import enemy_watch as ew
from . import gba_art

__all__ = ["CotmEnemyError", "Rom", "Stage", "catalogue", "enemy", "places", "key_of", "NAMES", "ACTORS", "BOSSES",
           "ELEMENTS", "SURE", "ROWS", "COPY_OF", "read", "keys"]


class CotmEnemyError(cg.CotmGfxError):
    pass


def _need(cond, what):
    if not cond:
        raise CotmEnemyError(what)


ROWS = 142
STATS, ATTACKS, ROOMS, ROOM_COUNT = 0xCB2B8, 0xCBDD0, 0xD7DD0, 260
ELEMENTS = {1: "fire", 2: "ice", 3: "plant", 4: "earth", 5: "stone", 6: "poison", 7: "wind", 8: "lightning",
            9: "holy", 10: "dark"}
SURE = {"stats": "code", "drops": "code", "element": "picture", "names": "outside", "palettes": "picture",
        "frames": "picture", "anims": "code", "boxes": "code", "shots": "code", "sounds": "code", "places": "code"}

NAMES = tuple("""Medusa Head|Zombie|Ghoul|Wight|Clinking Man|Zombie Thief|Skeleton|Skeleton Bomber|Electric Skeleton
Skeleton Spear|Skeleton Boomerang|Skeleton Soldier|Skeleton Knight|Bone Tower|Fleaman|Poltergeist|Bat|Spirit|Ectoplasm
Specter|Axe Armor|Flame Armor|Flame Demon|Ice Armor|Thunder Armor|Wind Armor|Earth Armor|Poison Armor|Forest Armor
Stone Armor|Ice Demon|Holy Armor|Thunder Demon|Dark Armor|Wind Demon|Bloody Sword|Golem|Earth Demon|Were-wolf|Man Eater
Devil Tower|Skeleton Athlete|Harpy|Siren|Imp|Mudman|Gargoyle|Slime|Frozen Shade|Heat Shade|Poison Worm|Myconid
Will o' the Wisp|Spearfish|Merman|Minotaur|Were-horse|Marionette|Gremlin|Hopper|Evil Pillar|Were-panther|Were-jaguar
Bone Head|Fox Archer|Fox Hunter|Were-bear|Grizzly|Cerberus|Beast Demon|Arch Demon|Demon Lord|Gorgon|Catoblepas|Succubus
Fallen Angel|Necromancer|Hyena|Fishhead|Dryad|Mimic Candle|Brain Float|Evil Hand|Abiondarg|Iron Golem|Devil|Witch|Mummy
Hipogriff|Adramelech|Arachne|Death Mantis|Alraune|King Moth|Killer Bee|Dragon Zombie|Lizardman|Franken|Legion|Dullahan
Death|Camilla|Hugh|Dracula|Dracula 2|Skeleton Medalist|Were-jaguar 2|Were-wolf 2|Catoblepas 2|Hipogriff 2|Wind Demon 2
Witch 2|Stone Armor 2|Devil Tower 2|Skeleton 2|Skeleton Bomber 2|Electric Skeleton 2|Skeleton Spear 2|Flame Demon 2
Bone Tower 2|Fox Hunter 2|Poison Armor 2|Bloody Sword 2|Abiondarg 2|Legion 2|Marionette 2|Minotaur 2|Arachne 2
Succubus 2|Demon Lord 2|Alraune 2|Hyena 2|Dark Armor 2|Evil Pillar 2|Holy Armor 2|Devil 2|Mimic Candle 2|Mimic Candle 3
Fallen Angel 2|Fallen Angel 3|Fallen Angel 4|Mummy 2""".replace("\n", "|").split("|"))

# The actor that is each row's enemy (found by running every actor and noting the row it takes). Row 141 has none.
ACTORS = dict(enumerate((
    0xB8, 0xBE, 0xBF, 0xC0, 0xC1, 0xC2, 0xC3, 0xC6, 0xC9, 0xCC, 0xD5, 0xD7, 0xD8, 0xD9, 0xFF, 0x158, 0x131, 0x16B, 0x16C,
    0x16D, 0xDE, 0xE0, 0x94, 0xE2, 0xE4, 0xE6, 0xE8, 0xEA, 0xEC, 0xED, 0x98, 0xEF, 0x9B, 0xF2, 0x9E, 0x15C, 0xFA, 0xA1,
    0x109, 0x143, 0x14F, 0xCF, 0x127, 0x128, 0xB9, 0xFE, 0x129, 0x165, 0x105, 0x107, 0x160, 0x149, 0x171, 0x139, 0x11C,
    0x11E, 0x120, 0x155, 0x12D, 0x100, 0x150, 0x10C, 0x10D, 0xDA, 0x116, 0x117, 0x10F, 0x115, 0x174, 0xA4, 0xA5, 0xA6,
    0x132, 0x133, 0xA9, 0xAC, 0x17F, 0x110, 0x13A, 0x14A, 0x14C, 0x169, 0x168, 0x163, 0x18A, 0x86, 0xB3, 0x103, 0x136,
    0x191, 0x124, 0x13C, 0x140, 0x13D, 0x13F, 0x199, 0x11D, 0x101, 0x172, 0xF9, 0x1A6, 0x1B7, 0x1BF, 0x1CA, 0x1D1, 0xD2,
    0x10E, 0x10A, 0x134, 0x137, 0x9F, 0xB4, 0xF5, 0x151, 0xC4, 0xC7, 0xCA, 0xCD, 0x95, 0xDB, 0x118, 0xF6, 0x15D, 0x164,
    0x173, 0x156, 0x123, 0x125, 0xAA, 0xA7, 0x141, 0x111, 0xF7, 0x152, 0xF8, 0x8D, 0x14D, 0x14E, 0xAD, 0xAE, 0xAF)))
# (they load their pictures piece by piece and need their own rooms: only their numbers and places are read here)
BOSSES = frozenset((68, 76, 84, 89, 95, 100, 101, 102, 103, 104))
EFFECTS = 0x201                      # actors from here on are the game's shared puffs, splashes and numbers


def key_of(row):
    return "cotm:" + re.sub(r"[^a-z0-9]+", "_", NAMES[row].lower().replace("'", "")).strip("_")


KEYS = {key_of(i): i for i in range(ROWS)}
# {row: the row it is a copy of, with other numbers}, most of them for the Battle Arena (Dracula 2 is a form of its own)
COPY_OF = {i: NAMES.index(NAMES[i][:-2]) for i in range(106, ROWS)}


def _row(which):
    row = KEYS.get(which) if isinstance(which, str) else which
    _need(type(row) is int and 0 <= row < ROWS, "Circle of the Moon has no enemy %r" % (which,))
    return row


class Rom:
    """A checked Circle of the Moon ROM (bytes or an opened dumps.GbaRom)."""

    def __init__(self, rom):
        try:
            self.data, self.release = gba_art.release(rom, "AAME")
        except gba_art.GbaArtError as e:
            raise CotmEnemyError(str(e)) from None

    def unpack(self, fmt, off):
        return struct.unpack_from("<" + fmt, self.data, off)


# ------------------------------------------------------------------------------------------------ tables

def _kind(k):
    return {"element": ELEMENTS.get(k & 15), "raw": k & 0xFFFF}


def _entry(rom, i):
    kind, hp, attack, defence, exp, i1, c1, i2, c2 = rom.unpack("HhhhIHHHH", STATS + 20 * i)
    powers = rom.unpack("20h", ATTACKS + 40 * i)[2:18]
    attacks = []
    for k in range(8):
        a = dict(_kind(powers[2 * k]), power=powers[2 * k + 1])
        attacks.append(a)
    while len(attacks) > 1 and attacks[-1] == attacks[-2]:       # (the table is filled up with its last attack)
        attacks.pop()
    return {"game": "cotm", "key": key_of(i), "name": NAMES[i], "boss": i in BOSSES,
            "copy_of": key_of(COPY_OF[i]) if i in COPY_OF else None,
            "stats": {"hp": hp, "attack": attack, "defence": defence, "exp": exp, "element": ELEMENTS.get(kind & 15),
                      "half_damage_from": ELEMENTS.get(kind & 15)},
            "attacks": attacks,
            "drops": [{"item": n, "chance": c / 10000} for n, c in ((i1, c1), (i2, c2)) if n and c],
            "source": {"row": i, "release": rom.release}}


def catalogue(rom):
    return [_entry(rom, i) for i in range(ROWS)]


def places(rom):
    """{actor: [{"room", "x", "y", "variant"}]}: every placed enemy of the game's rooms (x, y in the room's pixels;
    None for enemies the room sends in all the time)."""
    out = {}
    for r in range(ROOM_COUNT):
        at = rom.unpack("I", ROOMS + 28 * r)[0] - cg.BASE
        sender = rom.unpack("H", ROOMS + 28 * r + 0x14)[0]
        if sender in ACTORS.values():
            out.setdefault(sender, []).append({"room": r, "x": None, "y": None, "variant": 0})
        if not 0 <= at < len(rom.data):
            continue
        for _ in range(200):
            x, y, actor, variant, _, flags = rom.unpack("hhHHHH", at)
            if flags & 0x8000:
                break
            at += 12
            if flags & 0x0F00 in (0x100, 0x300):
                out.setdefault(actor, []).append({"room": r, "x": x, "y": y, "variant": variant})
    return out


# ------------------------------------------------------------------------------------------------ the test room

_G = 0x02025FF0                      # the game's globals: +0x186C the player, +0x174C/+0x1750 its position (16.16)
_TRAP = 0x03007E00
_HEAP, _HEAP_END = 0x02030000, 0x0203FF00
_STEPS = 400000
_FLOOR = 1                           # (the game's plain solid tile: floor, wall and ceiling, no slope)


class Stage:
    """One enemy's code in a flat room. actor: the actor to place; row: the enemy row (its pictures count as loaded);
    x, player: their x; floor: the floor's y; player_y: how high above it the player is (its point is at its feet, as the
    enemies' is)."""

    def __init__(self, rom, actor, row, x=160, player=60, floor=160, player_y=0, variant=0, seed=1, y=None):
        self.rom, self.row, self.floor, self.seed, self.t = rom, row, floor, seed, 0
        self.mem = m = arm7.Memory(rom=rom.data)
        m.load(0x03000000, rom.data[0xC39A8:0xC41D0])                 # (the game's code that runs in fast memory)
        self.cpu = c = arm7.ARM7(m)
        self.heap, self.pool, self.size = _HEAP, {}, {}
        self.actors, self.dead, self.events, self.current, self.open = [], set(), [], 0, False
        self.weapon, self.body, self.struck, self.cage = 0, 0, [], None   # (cage: solid but for some pixels around a point)
        self.reach = Counter()               # (how far to its side an actor feels for walls: {(actor, pixels): times})
        for at, f in ((0x0800168C, self._gfx), (0x0800355C, self._sprite), (0x08001480, self._spawn),
                      (0x080014D0, self._spawn), (0x08002C94, self._delete), (0x08005E80, self._sound),
                      (0x08004740, self._tile), (0x080057F8, self._random), (0x08000BE8, self._free),
                      (0x080035AC, lambda c: c.return_from_call(0)), (0x08002DB4, lambda c: c.return_from_call(0)),
                      (0x08000A70, lambda c: c.return_from_call(self._alloc(c.regs[1]))),
                      (0x080016F8, self._turn), (0x08011674, self._feel),
                      (0x08013C2C, lambda c: c.return_from_call(0))):  # (which of the 4 loaded pictures: the first)
            c.add_pc_hook(at, f)
        m.w16h(0x020279E0, 60)                                        # (how many more actors the room may hold)
        m.w16h(0x020279E4, 20)
        self.player = self._new(0, 0)                                 # (actor 0 is never run: it only stands there)
        s = self._alloc(0x40)
        m.w32h(self.player + 0x38, s)
        self.actors.clear()
        m.w32h(_G + 0x186C, self.player)
        self.groups = [self._new(0, 0) for _ in range(2)]             # (what enemies, and shots and puffs, hang under)
        for off, g in zip((0x1870, 0x1874), self.groups):
            m.w32h(_G + off, g)
        self.actors.clear()
        self.move_player(player, player_y)
        for k in range(4):                                            # (the room's size, per layer)
            m.w16h(0x02023130 + 64 * k + 0x10, 60)
            m.w16h(0x02023130 + 64 * k + 0x12, 40)
        rec, pos = self._alloc(16), self._alloc(16)
        for k, v in enumerate((x, floor - 1 if y is None else y, actor, variant, 0, 0x2100)):
            m.w16h(pos + 2 * k, v & 0xFFFF)
        m.w32h(rec + 4, pos)
        self.root = self._new(actor, self.groups[0])
        m.w32h(self.root + 0xAC, rec)

    def move_player(self, x, up=0):
        m, s = self.mem, self.mem.u32(self.player + 0x38)
        m.w32h(s + 0x14, x << 16)
        m.w32h(s + 0x18, (self.floor - 1) << 16)
        for off in (0x1728, 0x174C):                                  # (the game keeps it twice)
            m.w32h(_G + off, x << 16)
            m.w32h(_G + off + 4, (self.floor - up) << 16)

    # ---------------------------------------------------------------- the engine's services
    def _alloc(self, n):
        n = (n + 15) & ~15
        q = self.pool.get(n)
        if q:
            p = q.pop()
        else:
            p = self.heap
            _need(p + n <= _HEAP_END, "the test room ran out of memory")
            self.heap += n
        self.size[p] = n
        self.mem.load(p, bytes(n))
        return p

    def _release(self, p):
        n = self.size.pop(p, None)
        if n:
            self.pool.setdefault(n, []).append(p)

    def _free(self, c):
        self._release(c.regs[0])
        c.return_from_call(0)

    def _new(self, ident, parent, last=False):
        p, m = self._alloc(0xBC), self.mem
        m.w16h(p, ident)
        m.w16h(p + 0x22, 0xFFFF)
        m.w32h(p + 0x24, 0x08002D7D)
        m.w32h(p + 0x28, parent)
        if parent:                                                    # (the parent's list of children: first or last)
            at = parent + 0x30
            for _ in range(256 if last else 0):
                if not m.u32(at):
                    break
                at = m.u32(at) + 0x2C
            m.w32h(p + 0x2C, m.u32(at))
            m.w32h(at, p)
        self.actors.append(p)
        return p

    def _gfx(self, c):
        p, r, m = self._alloc(c.regs[2]), c.regs, self.mem
        m.w32h(r[0] + 0x3C + 16 * r[3], p)
        m.w16h(r[0] + 0x34, m.u16(r[0] + 0x34) | 1 << r[3])
        c.return_from_call(p)

    def _sprite(self, c):
        p, m = self._alloc(0x40), self.mem
        m.w16h(p + 4, 256)
        m.w16h(p + 6, 256)
        m.w8h(p + 0x2A, 0xC0)
        c.return_from_call(p)

    def _spawn(self, c):
        by = self.current
        p = self._new(c.regs[1] & 0x3FFF, c.regs[0], c.pc & ~1 == 0x080014D0)
        self.events.append((self.t, "spawn", c.regs[1] & 0x3FFF, by, p))
        c.return_from_call(p)

    def _delete(self, c):
        p = c.regs[0]                                                 # (then goes on into the game's own function)
        if p in self.dead:
            c.return_from_call(0)
            return
        self.dead.add(p)
        self.events.append((self.t, "gone", self.mem.u16(p) & 0x3FFF, p, p))

    def _sound(self, c):
        self.events.append((self.t, "sound", c.regs[0] & 0xFFFF, self.current, self.current))
        c.return_from_call(0)

    def _turn(self, c):
        self.current = c.regs[0]                                      # (goes on into the game's own function)

    def _feel(self, c):
        self.reach[self.mem.u16(self.current) & 0x3FFF, max(c.regs[1], c.regs[2]) >> 16] += 1

    def _tile(self, c):
        x, y = (((v >> 16) ^ 0x8000) - 0x8000 for v in c.regs[1:3])
        if self.cage:
            solid = abs(x - self.cage[0]) > self.cage[2] or abs(y - self.cage[1]) > self.cage[2]
        else:
            solid = not self.open and (y >= self.floor or x < 0 or x >= 1900)
        c.return_from_call(_FLOOR if solid else arm7.M32)

    def _random(self, c):
        """The game's next 32-bit random number (0x080057F8), here from `seed`. Its own code makes "one of n" out of it
        (0x08005820: the upper half of the number times n)."""
        self.seed = (self.seed * 0x5851F42D4C957F2D + 0x14057B7EF767814F) & 0xFFFFFFFFFFFFFFFF
        c.return_from_call(self.seed >> 32)

    # ---------------------------------------------------------------- running
    def tick(self):
        """One 60th of a second: the game's own walk (0x08001738) over its two groups of actors, a parent before its
        children, then over actors that stand alone."""
        m = self.mem
        m.w32h(_G + 0x189C, self.t)
        for p in self.groups + [p for p in self.actors if not m.u32(p + 0x28)]:
            if p in self.dead:
                continue
            try:
                res = self.cpu.run_call(0x08001739, (p,), ra_trap=_TRAP, max_steps=_STEPS, sp=0x03007C00)
            except arm7.CpuError as e:
                raise CotmEnemyError("actor %#x stopped at tick %d: %s"
                                     % (m.u16(self.current) & 0x3FFF, self.t, e)) from None
            _need(res.reason == "trap", "the room's actors did not return (%s)" % res.reason)
        for p in [p for p in self.actors if p in self.dead]:
            self.actors.remove(p)
            self.dead.discard(p)
            mask = m.u16(p + 0x34)
            for q in [m.u32(p + 0x38)] + [m.u32(p + 0x3C + 16 * k) for k in range(7) if mask >> k & 1] + [p]:
                self._release(q)
        self._hits()
        self.t += 1

    def _call(self, at, *args):
        res = self.cpu.run_call(at | 1, args, ra_trap=_TRAP, max_steps=_STEPS, sp=0x03007C00)
        _need(res.reason == "trap", "the function at %#x did not return" % at)
        return res.r0

    def _box(self, by, gets, hw, hh, y):
        """A box of the stand-in player's, made by the game's own function. by: whom it hits, gets: who hits it."""
        m, b = self.mem, self._call(0x08016190)
        _need(b, "no box left")
        m.w8h(b + 2, gets)
        m.w8h(b + 3, by)
        for k, v in ((6, hw), (8, hh), (10, 0), (12, y & 0xFFFF)):
            m.w16h(b + k, v)
        m.w32h(b + 0x10, m.u32(self.player + 0x38))
        return b

    def stand_in(self, body):
        """Gives the player a weapon, and with `body` a body that enemies and their shots can hit."""
        self.weapon = self._box(8, 0, 400, 400, 0)
        if body:
            self.body = self._box(0, 1, 6, 16, -16)
            self.mem.w8h(self.body + 1, 4)

    def strike(self, power):
        """The player's weapon hits everything that can be hit, during the next tick."""
        self.mem.w8h(self.weapon + 1, 1)
        self.mem.w16h(self.weapon + 14, power)

    def weaken(self, row):
        """Halves the hit points of the enemies of this row (some change what they do then)."""
        for p in self.actors:
            v = self.mem.u32(p + 0x3C)
            if self.size.get(v, 0) >= 0x30 and self.mem.s16(v + 0x1C) == row:
                self.mem.w32h(v + 0x18, max(1, self.mem.s32(v + 0x18) // 2))

    def kill(self, p):
        """What the game's hit function leaves behind when the last hit point goes."""
        v = self.mem.u32(p + 0x3C)
        if v in self.size:
            self.mem.w32h(v + 0x18, 0)
            self.mem.w16h(v, self.mem.u16(v) | 1)

    def _hits(self):
        """What the game does with the boxes once a tick (0x08016324), and the hits on the player's body (0x08016238)."""
        self._call(0x08016324)
        if self.weapon:
            self.mem.w8h(self.weapon + 1, 0)
        for _ in range(16 if self.body else 0):
            b = self._call(0x08016238, self.body)
            if not b:
                break
            self.struck.append((self.t, self.mem.u32(b + 0x10)))

    def kind_of(self, p):
        return self.mem.u16(p) & 0x3FFF

    def hit_by(self, kind):
        """The actor of this kind that hit the player's body since the last call, or None."""
        shots = {self.mem.u32(p + 0x38): p for p in self.actors if self.kind_of(p) == kind}
        hit = next((shots[s] for _, s in self.struck if s in shots), None)
        self.struck.clear()
        return hit

    def look(self):
        """[{actor, at, x, y, part, sheet, mirrored, flipped, scale, anim, row, dead, boxes}] of every actor now. sheet: its
        pictures are the enemy's own; turn: the angle its code turns it to (65536 all around,
        clockwise on the screen); depth: smaller is nearer; pictures: the RAM or ROM address of the sheet it draws from; anim: (first step, loops, step) of its animation, None when it shows none; hidden: it is not drawn now."""
        m, sheet = self.mem, self.rom.unpack("I", cg.SPRITE_TABLE + 12 * self.row + 4)[0]
        script = cg.BASE + cg.SPRITE_TABLE + 12 * self.row
        boxes, b = {}, m.u32(0x020202A8)
        for _ in range(128):
            if not b:
                break
            state = m.u8(b + 1)
            if state & 5 and m.s16(b + 6) > 0:
                hw, hh, x, y = (m.s16(b + k) for k in (6, 8, 10, 12))
                boxes.setdefault(m.u32(b + 0x10), []).append(dict(
                    x=x - hw, y=y - hh, w=2 * hw, h=2 * hh, hits=bool(state & 1), hittable=bool(state & 4),
                    kind=m.u16(b + 4), power=m.s16(b + 14)))
            b = m.u32(b + 0x20)
        out = []
        for p in self.actors:
            s, v = m.u32(p + 0x38), m.u32(p + 0x3C)
            if s not in self.size:
                continue
            anim, row, dead = None, None, False
            if v in self.size:
                row = m.s16(v + 0x1C) if self.size[v] >= 0x30 else None
                dead = row is not None and bool(m.u16(v) & 1)
                for k in range(0, self.size[v] - 0x10, 4):
                    if m.u32(v + k + 8) == script:
                        if m.s16(v + k + 14) >= 0:
                            anim = (m.s16(v + k + 14), bool(m.u8(v + k) & 1), m.u8(v + k + 1))
                        break
            flags = m.u16(s + 2)
            out.append(dict(depth=m.u16(s + 0x1C), pictures=m.u32(s + 0x24), actor=m.u16(p) & 0x3FFF, at=p, x=m.s32(s + 0x14) / 65536, y=m.s32(s + 0x18) / 65536,
                            part=m.u16(s + 0x28), hidden=not m.u8(s + 0x2A) & 0x40, sheet=m.u32(s + 0x24) == sheet,
                            turn=-m.u16(s + 8) % 65536, mirrored=bool(flags & 0x10),
                            flipped=bool(flags & 0x20), scale=(m.s16(s + 4) / 256, m.s16(s + 6) / 256), anim=anim,
                            row=row, dead=dead, boxes=boxes.get(s, [])))
        return out


# ------------------------------------------------------------------------------------------------ one enemy whole

def _script(rom, sprite, first):
    """[(frame, ticks)] of the animation at step `first` of the enemy's script (the step names its frame's first
    part)."""
    starts, n = {}, 0
    for k, f in enumerate(sprite.frames):
        starts[n] = k
        n += len(f)
    out = []
    for ticks, part in cg.script_steps(rom.data, sprite.offsets["script"] + 4 * first):
        out.append((starts.get(part), ticks, part))
    return out


def _pictures(sprite):
    banks = sprite.banks()
    palette = []
    for b in banks:
        for k, c in enumerate(sprite.palettes[b]):
            palette.append(cg.rgb8(c) + (0 if k == 0 else 255,))
    frames = []
    for parts in sprite.frames:
        x0, y0 = min(p.x for p in parts), min(p.y for p in parts)
        w, h = max(p.x + p.w for p in parts) - x0, max(p.y + p.h for p in parts) - y0
        px = bytearray(w * h)
        for p in reversed(parts):                                     # (earlier parts are drawn on top)
            bank = 16 * banks.index(p.bank)
            _, _, pw, ph, src = cg.baked(p, sprite.tiles, 0, 0)
            for r in range(ph):
                at = (p.y - y0 + r) * w + p.x - x0
                for c, v in enumerate(src[r * pw:(r + 1) * pw]):
                    if v:
                        px[at + c] = bank + v
        frames.append({"x": x0, "y": y0, "w": w, "h": h, "pixels": bytes(px)})
    return palette, frames


def _doing(rom, sprite, s):
    anims = []
    for first in sorted(s.anims):
        steps = _script(rom, sprite, first)
        boxes = []
        for k, (_, _, part) in enumerate(steps):
            c = s.boxes.get((first, part))
            boxes.append(ew.usual_boxes(c, _kind) if c else None)                    # (None: this step was never reached)
        anims.append({"name": "anim%d" % first, "steps": [[f, n] for f, n, _ in steps], "loop": s.anims[first],
                      "boxes": boxes, "death": first in s.dying and first not in s.alive})
        # (a weapon some hold is an actor of its own that sits on them: the frames it shows then, with their places)
        held = [s.beside[first, part].most_common(1)[0][0] if (first, part) in s.beside else () for _, _, part in steps]
        starts = {sum(map(len, sprite.frames[:k])): k for k in range(len(sprite.frames))}
        held = [[(starts.get(p), x, y) for p, x, y in h] for h in held]
        if any(held):
            anims[-1]["held"] = [[q for q in h if q[0] is not None] for h in held]
    return anims


def enemy(rom, which, scenes=ew.SCENES, progress=None):
    """One enemy whole (see the module's head and SURE). Boxes and paths are in the original's pixels, y down, from
    the enemy's own point, with the enemy facing left as it is drawn.
      palette   RGBA colours, 16 for each bank the pictures use       frames  x, y, w, h, pixels (palette indices)
      anims     steps [frame, ticks at 60 a second], loop, death, boxes: a list for each step
      shots     the actors it sends out that can hurt; parts: the ones that cannot (or that belong to its body)
      sounds    number (gba_m4a's song), by "body" or the shot's key, when "life" or "death"
      body      its own actor number
      moves     its walk and paths        reach  how far it feels for walls        never_shown  frames that never came up
      rests     [frame, boxes] it shows without an animation     turned  the frame its code turns to any angle, or None
    A boss has its numbers and places only ("whole" is False)."""
    row = _row(which)
    out = _entry(rom, row)
    actor = ACTORS.get(row)
    placed = places(rom).get(actor, [])
    out.update(sure=dict(SURE), places=placed, whole=row not in BOSSES and actor is not None, faces="left")
    if not out["whole"]:
        return out
    sprite = cg.enemy_sprite(rom.data, row)
    out["palette"], out["frames"] = _pictures(sprite)
    seen, sounds, reach = {}, {}, Counter()
    variants = [v for v, _ in Counter(p["variant"] for p in placed).most_common(4)] or [0]
    for n, scene in enumerate(scenes):
        if progress:
            progress(n, len(scenes))
        v = variants[n % len(variants)]
        reach.update(ew.watch(lambda **k: Stage(rom, actor, row, variant=v, **k), row, scene, seen, sounds).reach)
    mine = [a for a, s in seen.items() if s.rows[row] and s.sheet]
    body = actor if actor in mine else max(mine, key=lambda a: seen[a].ticks, default=None)
    _need(body is not None, "%s never showed itself in the test room" % NAMES[row])
    out["body"] = body
    out["anims"] = _doing(rom, sprite, seen[body])
    # (what it shows at rest before any animation: a table that waits; a moment at the start does not count)
    shown = {f for a in out["anims"] for f, _ in a["steps"]}
    out["rests"] = [[f, ew.usual_boxes(c, _kind)] for part, c in sorted(seen[body].still.items()) if sum(c.values()) >= 60
                    for f in [cg.frame_of_part(sprite.frames, part)] if f is not None and f not in shown]
    turns = Counter()
    for (_, part), c in seen[body].turns.items():
        if len(c) >= 16:
            turns[cg.frame_of_part(sprite.frames, part)] += sum(c.values())
    out["turned"] = turns.most_common(1)[0][0] if turns else None
    steps = seen[body].steps
    out["moves"] = {"walk": next((x for (x, y), _ in steps.most_common() if x and not y), 0),
                    "fastest": max((x for x, _ in steps), default=0), "rise": -min((y for _, y in steps), default=0),
                    "fall": max((y for _, y in steps), default=0), "paths": ew.flights(seen[body])}
    out["reach"] = {k: n for k, n in reach.items() if k[0] == body}
    out["shots"], out["parts"] = [], []
    names = {body: "body"}
    for a in sorted(seen):
        s = seen[a]
        if a == body or a >= EFFECTS or not s.ticks:
            continue
        doing = _doing(rom, sprite, s) if s.sheet else []
        still = [{"frame": cg.frame_of_part(sprite.frames, part) if s.sheet else None, "boxes": ew.usual_boxes(c, _kind)}
                 for part, c in sorted(s.still.items())]
        boxes = [b for d in doing for bs in d["boxes"] for b in bs or ()] + [b for q in still for b in q["boxes"]]
        names[a] = "%s%d" % ("shot" if any(b["hits"] for b in boxes) else "part", a)
        out["shots" if any(b["hits"] for b in boxes) else "parts"].append(
            {"key": names[a], "own_pictures": s.sheet, "anims": doing, "poses": still, "flights": ew.flights(s),
             "starts": [f["from"] for f in s.flights if f["from"]],
             "turned": any(len(c) >= 4 for c in s.turns.values()), "scales": sorted(s.scales)[:64],
             "power": max((b["power"] for b in boxes if b["hits"]), default=0),
             "element": next((b["element"] for b in boxes if b["hits"]), None)})
    used = {f for x in [out] + out["shots"] + out["parts"] for a in x["anims"] for f, _ in a["steps"]}
    used |= {f for f, _ in out["rests"]} | set(PIECES.get(row, ()))
    used |= {q["frame"] for x in out["shots"] + out["parts"] for q in x["poses"] if x["own_pictures"]}
    out["never_shown"] = [n for n in range(len(out["frames"])) if n not in used]
    out["sounds"] = [{"number": n, "by": names.get(a, "effect"), "when": sorted(w)}
                     for (n, a), w in sorted(sounds.items())]
    return out


# ------------------------------------------------------------------------------------------------ the agreed form

# Our names for what an enemy throws, where one of our scripts asks for it by name.
SHOT_NAMES = {0x112: "bullet", 0x122: "stone", 0x12B: "spear", 0x130: "feather", 0x138: "whirl", 0x13E: "dust",
              0x159: "chair", 0x15A: "book", 0x15B: "vase", 0x16A: "ball", 0x108: "flame",
              0xC5: "bone", 0xC8: "bomb", 0xCB: "bolt", 0xCE: "spear", 0xD6: "boomerang", 0xDF: "axe", 0x96: "fire", 0x97: "fire_small",
              0x99: "ice", 0x9A: "ice_shard", 0x9D: "bolt", 0xA0: "wind", 0xA2: "rock", 0xE1: "fire", 0xE3: "ice", 0xE5: "bolt",
              0xE7: "wind", 0xE9: "rock", 0xEB: "poison", 0xEE: "rock", 0xF1: "holy", 0xF4: "dark"}

# The same for what it sends out that hurts nobody, where a script needs it (a warning before a spell): its animations are given too.
EFFECT_NAMES = {0x9C: "charge", 0xA3: "ground", 0x113: "shell", 0x114: "flash", 0x121: "ground"}
# What some break into: {row: frames}, each an animation "piece" of one picture. No animation of the ROM has them.
PIECES = {35: (1, 2, 3, 4), 122: (1, 2, 3, 4)}
# The pictures all enemies share (the common effects sheet: flames, puffs, bursts) as a romart source: where they are is from Dana's trace of
# 2026-11-20, by way of our cotm_enemy_art.py. The damage number a hit shows is an actor too, and no part of a death.
EFFECT_SOURCE = {"format": "cotm-sheet", "parts": "0x453FA0", "script": "0x4545A8", "tiles": "0x4548A4", "tiles_size": 7104, "tile_base": 768, "palette": "0x453F00"}
EFFECT_BANK = 3        # (of its palettes only this one is read: that of the flames, puffs and bursts)
DAMAGE_NUMBER, DEATH_AT, DEATH_LONGEST = 0x205, 60, 250      # (an animation of ours has at most 255 pictures)
# These keep the height they were placed at, as those that only stand do; that they hang in the air is from their pictures.
FLOATS = frozenset({81})
# Numbers of ours for what is no animation of the ROM: a picture at rest or a piece (+ its frame), the body turned by its code.
OWN_ANIMS, TURNED, TURNS = 0x7000, 0x7F00, 128


def death(rom, which, variant=0):
    """How an enemy dies, as one row of pictures: what its own code shows from the last hit on until nothing of it is left, itself and what it
    sends out then. -> {"sources": {name: romart source} beside "body", "keys": [[[part, ...], ticks], ...]}, a part (the front one first) as in a
    ROM frame made of parts (scratch/ownedit.py), places from the point where it died, looking left. Flames that burst at random spots are at
    the spots of this one death. Raises CotmEnemyError with the reason when pictures alone can't show it."""
    row = _row(which)
    actor = ACTORS[row]
    sprite = cg.enemy_sprite(rom.data, row)
    shared = cg.read_parts(rom.data, int(EFFECT_SOURCE["parts"], 16), int(EFFECT_SOURCE["script"], 16), True)[0]

    def starts(frames):
        return {sum(map(len, frames[:k])): k for k in range(len(frames))}
    frame_of = {"body": starts(sprite.frames), "effect": starts(shared)}
    st = Stage(rom, actor, row, variant=variant)
    st.stand_in(False)
    body = before = died = None
    ours, told, keys = set(), 0, []
    for t in range(DEATH_AT + 600 + DEATH_LONGEST):
        if died is None and t >= DEATH_AT and (t - DEATH_AT) % 30 == 0:
            st.strike(9999)
            told = len(st.events)
        st.tick()
        now = {a["at"]: a for a in st.look()}
        if body is None:
            body = next((a["at"] for a in now.values() if a["row"] == row and a["sheet"]), None)
            _need(body is not None or t < DEATH_AT, "it never showed itself in the test room")
        me = now.get(body)
        if died is None:
            if body is None or me is not None and not me["dead"]:
                before = me
                continue
            died, point = t, me or before
            side, x0, y0 = -1 if point["mirrored"] else 1, point["x"] // 1, point["y"] // 1
            ours = {body} | {a["at"] for a in now.values() if a["sheet"] and not a["anim"] and abs(a["x"] - point["x"]) < 1 and abs(a["y"] - point["y"]) < 1}
        for e in st.events[told:]:
            if e[1] == "spawn" and e[2] != DAMAGE_NUMBER and e[3] in ours:      # (not what a shot of its that still flies breaks into)
                ours.add(e[4])
            elif e[1] == "gone":
                ours.discard(e[3])
        told = len(st.events)
        here = [a for a in now.values() if a["at"] in ours]
        if not here:
            break
        _need(t - died < DEATH_LONGEST, "something of it stays for longer than %d ticks" % DEATH_LONGEST)
        parts = []
        for a in sorted(here, key=lambda a: a["depth"]):
            if a["hidden"]:
                continue
            _need(a["scale"] == (1.0, 1.0) and not a["turn"], "its code scales or turns a picture")
            src = "body" if a["sheet"] else "effect"
            _need(a["sheet"] or a["pictures"] == cg.BASE + int(EFFECT_SOURCE["parts"], 16), "a picture that is neither its own nor one all share")
            n = frame_of[src].get(a["part"])
            _need(n is not None, "a picture that is no whole frame")
            _need(src == "body" or all(p.bank == EFFECT_BANK for p in shared[n]), "a picture in colours that are not read")
            parts.append({"src": src, "frame": n, "palette": 0, "at": [int(side * (a["x"] // 1 - x0)), int(a["y"] // 1 - y0)],
                          "flip": [a["mirrored"] != point["mirrored"], a["flipped"]], "turn": 0})
        if keys and keys[-1][0] == parts:
            keys[-1][1] += 1
        else:
            keys.append([parts, 1])
    _need(died is not None, "it did not die in the test room")
    while keys and not keys[-1][0]:
        keys.pop()
    _need(keys, "it shows nothing when it dies")
    _need(all(k[0] for k in keys), "there is a moment without a picture")
    return {"sources": {"effect": dict(EFFECT_SOURCE)} if any(p["src"] == "effect" for k in keys for p in k[0]) else {}, "keys": keys}


def keys():
    return list(KEYS)


def _table_ids():
    """{row: id in rom_enemies/cotm.json}, the entry an enemy's pictures travel by."""
    import json
    import os
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "rom_enemies", "cotm.json")
    with open(p, encoding="utf-8") as f:
        return {e["sources"]["body"]["enemy"]: e["id"] for e in json.load(f)["enemies"]}


def read(rom, which, progress=None):
    """One enemy in the form the making half takes (docs/research/ENEMY_IMPORT.md, section 6). rom: a Rom, bytes or an
    opened dump. Pictures are named, not given: "frames" say which frame of the ROM they are, where its point is and its
    boxes; a frame stands in the list once for each set of boxes it is seen with. progress(done, 100) is called now and then;
    what it raises ends the reading."""
    told = progress or (lambda done, steps: None)
    rom = rom if isinstance(rom, Rom) else Rom(rom)
    row = _row(which)
    e = enemy(rom, row, progress=lambda n, of: told(60 * n // of, 100))
    told(60, 100)
    actor = ACTORS.get(row)
    missing = []
    stats = dict(e["stats"], drops=e["drops"], weak=[], absorb=[])
    half = stats.pop("half_damage_from")
    stats.pop("element")
    stats["resist"] = [half] if half else []
    out = {"v": 1, "game": "cotm", "key": e["key"], "source": row, "name": e["name"], "boss": e["boss"],
           "copy_of": e["copy_of"], "stats": stats,
           "faces": "left", "rom": None, "stands": None, "flies": None, "touch": None, "frames": [], "anims": [],
           "shots": [], "sounds": [], "places": [dict(p, area=None) for p in e["places"]],
           "sure": dict(e["sure"], stands="guess", flies="code"), "missing": missing}
    if e["places"]:
        missing.append("places: the name of the castle's area a room belongs to")
    table = _table_ids().get(row)
    if table:
        out["rom"] = {"table": "cotm", "enemy": table}
    else:
        missing.append("rom: its pictures are not in the table yet")
    if not e["whole"]:
        missing.append("everything but its numbers: a boss loads its pictures piece by piece")
        return out
    variant = Counter(p["variant"] for p in e["places"]).most_common(1)
    variant = variant[0][0] if variant else 0

    def make(**k):
        return Stage(rom, actor, row, variant=variant, **k)
    seen = Counter(tuple(b) for a in e["anims"] for bs in a["boxes"] for b in [ew.body_box(bs)] if b)
    usual = list(seen.most_common(1)[0][0]) if seen else None
    known = {}

    def frame(n, body, weapon, held=()):
        k = (n, tuple(body or ()), tuple(weapon or ()), tuple(held))
        if k not in known:
            known[k] = len(out["frames"])
            f = e["frames"][n]
            ref = {"src": "body", "frame": n}
            if held:                                                 # (its picture is all of them together, so is its pivot)
                ref["with"] = [{"src": "body", "frame": q, "at": [x, y], "over": True} for q, x, y in held]
                together = [f] + [dict(e["frames"][q], x=e["frames"][q]["x"] + x, y=e["frames"][q]["y"] + y) for q, x, y in held]
                f = {k_: min(g[k_] for g in together) for k_ in ("x", "y")}
            out["frames"].append({"rom": ref, "palette": 0, "pivot": [-f["x"], -f["y"]],
                                  "body": body, "attack": weapon})
        return known[k]

    def anim(a, box, label):
        keys, alike = [], [bs for bs in a["boxes"] if bs is not None]
        alike = alike if all(bs == alike[0] for bs in alike) else []
        for (n, ticks), bs, held in zip(a["steps"], a["boxes"], a.get("held") or [()] * len(a["steps"])):
            if n is None:
                missing.append("%s: a step names no whole frame" % label)
                continue
            body, weapon = box(alike[0] if bs is None and alike else bs)
            if bs is None:
                missing.append("%s: the boxes of a step that was never seen; %s" % (label, "its other steps' stand there, they are all the same"
                                                                                     if alike else "the usual ones stand there"))
            keys.append([frame(n, body, weapon, held), ticks])
        return keys

    deaths = 0
    for a in e["anims"]:
        n = int(a["name"][4:])
        name = None
        if a["death"]:
            deaths += 1
            name = "die" if deaths == 1 else "die_%d" % deaths
        out["anims"].append({"number": n, "name": name, "loop": a["loop"],
                             "keys": anim(a, lambda bs: (usual if bs is None else ew.body_box(bs), ew.weapon_box(bs)), "anim %d" % n)})
    for n, boxes in e["rests"]:
        out["anims"].append({"number": OWN_ANIMS + n, "name": "rest", "loop": True, "keys": [[frame(n, ew.body_box(boxes), ew.weapon_box(boxes)), 1]]})
    for k, n in enumerate(PIECES.get(row, ())):
        out["anims"].append({"number": OWN_ANIMS + n, "name": "piece_%d" % k if k else "piece", "loop": True, "keys": [[frame(n, None, None), 1]]})
    if e["turned"] is not None:
        # (a body its code turns: a frame for each step of the angle, the first one as it is drawn; the script picks it)
        from .scratch import ownrom
        n, step = e["turned"], 65536 // TURNS
        f, first = e["frames"][n], len(out["frames"])
        for turn in range(0, 65536, step):
            l, t, _, _ = ownrom.turned_box(f["x"], f["y"], f["w"], f["h"], (False, False), turn)
            out["frames"].append({"rom": {"parts": [{"src": "body", "frame": n, "palette": 0, "at": [0, 0], "flip": [False, False], "turn": turn}]},
                                  "palette": 0, "pivot": [-l, -t], "body": usual, "attack": None})
        out["anims"].append({"number": TURNED, "name": "turned", "loop": True, "keys": [[first + k, 1] for k in range(TURNS)]})
    out["touch"] = any(b["hits"] and b["hittable"] for a in e["anims"] for bs in a["boxes"] for b in bs or ())
    reach = {px: n for (_, px), n in e["reach"].items() if px}
    falls = ew.falls(make, e["body"])
    if reach or falls is not None:
        # (some walk or stand at the height they were placed at: the game never checks for a floor under them)
        level = not e["moves"]["rise"] and not e["moves"]["fall"]
        out["flies"] = not (reach or falls or level) or row in FLOATS
        out["sure"]["flies"] = "code" if reach or falls else "guess"            # (else: from what it was seen to do)
    else:
        out["sure"]["flies"] = "guess"
        missing.append("flies: it was not there long enough to see, or it leaps and was never seen to land")
    if usual:
        out["stands"] = list(usual)
        if (reach or falls or not out["flies"]) and abs(usual[3]) <= 2:
            out["stands"][3] = 0                     # (it stands at its point: some boxes end a pixel over it)
        if reach or falls:
            out["stands"][3] = 0
            if reach:
                px = max(reach, key=reach.get)
                out["stands"][0], out["stands"][2] = -px, px
                out["sure"]["stands"] = "code"           # (its sides; its top is its body box's)
    else:
        missing.append("stands: no box that can be hit was seen")
    for k, s in enumerate(e["shots"]):
        told(65 + 35 * k // len(e["shots"]), 100)
        ident = int(s["key"][4:])
        name = SHOT_NAMES.get(ident, s["key"])
        if not s["own_pictures"] or not s["anims"]:
            missing.append("shot %s: its pictures (not on the enemy's own sheet, or not drawn as an animation)" % name)
            continue
        # (the shot's animation is the first that hurts; what it shows before or after has a name of its own)
        hurts = [any(b["hits"] for bs in a["boxes"] for b in bs or ()) for a in s["anims"]]
        main = hurts.index(True) if True in hurts else None
        if main:
            missing.append("shot %s: it begins with animation %s, which does not hurt yet" % (name, s["anims"][0]["name"][4:]))
        nth = 0
        for k_anim, a in enumerate(s["anims"]):
            nth += k_anim != main
            n = int(a["name"][4:])

            if any(o["number"] == n for o in out["anims"]):              # (two shots with the same picture)
                continue

            def hit(bs):
                b = next((ew.ltrb(b) for b in bs or () if b["hits"]), None)
                return b, None
            out["anims"].append({"number": n, "name": name if k_anim == main else "%s_%d" % (name, nth), "loop": a["loop"],
                                 "keys": anim(a, hit, "shot %s" % name)})
            known_ = [bs for bs in a["boxes"] if bs is not None]
            more = [ew.more_hits(known_[0] if bs is None and known_ else bs) for (k, _), bs in zip(a["steps"], a["boxes"]) if k is not None]
            if any(more):
                out.setdefault("more_boxes", {})[n] = more
        flights = s["flights"]
        life, walls, leaves = ew.shot_lives(make, ident)
        shot = {"name": name, "anim": None if main is None else int(s["anims"][main]["name"][4:]), "attack": s["power"], "element": s["element"], "elements": [s["element"]] if s["element"] else [],
                "gravity": ew.fall(flights), "life": life,
                "at": ew.start(s["starts"]), "walls": walls,
                "hit": ew.shot_ends(make, ident), "struck": ew.shot_struck(make, ident)}
        if leaves:
            shot["leaves"] = True                                    # (it has no time of its own: "life" is what it needs to leave HoD's screen)
        for k, v in shot.items():
            if v is None:
                missing.append("shot %s: %s" % (name, ew.starts_text(s["starts"]) if k == "at" else k))
        if s["turned"]:
            missing.append("shot %s: its code turns it as it flies; its frames show it as it is drawn" % name)
        out["shots"].append(shot)
    for s in e["sounds"]:
        out["sounds"].append({"number": s["number"], "name": None, "when": "death" if s["when"] == ["death"] else None})
    try:
        out["death"] = death(rom, row, variant)
    except CotmEnemyError as ex:
        out["death"] = None
        missing.append("death: %s" % ex)
    out["effects"] = []
    own = {f for a in e["anims"] for f, _ in a["steps"]} | {n for n, _ in e["rests"]} | set(PIECES.get(row, ()))
    own |= {q[0] for a in e["anims"] for h in a.get("held", ()) for q in h}
    for s in e["parts"]:
        name = EFFECT_NAMES.get(int(s["key"][4:]))
        for k, a in enumerate(s["anims"] if name and s["own_pictures"] else ()):
            number = int(a["name"][4:])
            _need(all(o["number"] != number for o in out["anims"]), "%s: animation %d is there twice" % (e["name"], number))
            out["anims"].append({"number": number, "name": name if k == 0 else "%s_%d" % (name, k), "loop": a["loop"],
                                 "keys": anim(dict(a, boxes=[()] * len(a["steps"])), lambda bs: (None, None), "effect %s" % name)})
            own |= {f for f, _ in a["steps"]}
            if k == 0:
                out["effects"].append({"name": name, "anim": number, "at": ew.start(s["starts"]), "gravity": ew.fall(s["flights"])})
        shown = sorted(({f for a in s["anims"] for f, _ in a["steps"] if f is not None} |
                        {q["frame"] for q in s["poses"] if q["frame"] is not None}) - own)
        if s["own_pictures"] and shown:
            missing.append("frames: %s are drawn by an actor of its own beside the body (a weapon it holds, or pieces when "
                           "it falls apart), so the body's frames lack them" % ", ".join(map(str, shown)))
    if e["never_shown"]:
        missing.append("anims: frames %s of its pictures never showed in the test room (a move or an effect of its that "
                       "was not seen)" % ", ".join(map(str, e["never_shown"])))
    out["missing"] = list(dict.fromkeys(missing))
    told(100, 100)
    return out
