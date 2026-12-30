"""Castlevania: Aria of Sorrow's enemies as data, read from the player's own ROM (Enemy Import): the list (names, numbers,
elements, items, souls, places) and, through castle_room.py's test room, each enemy whole (docs/research/AOS_ENEMIES_FROM_ROM.md). Nothing of the game is in this file but places and layouts.

How the ROM keeps an enemy (row i, 0-112; ROM base 0x08000000, little-endian):
  table + 36 i     u32 function that makes it, u32 function that runs it each tick, u16 item, u16 rarer item (0 none), u16 hp, mp,
                   exp, u8 how often its soul comes, u8 attack, u8 defence, u8 how often its items come, u8 ?, u8 its soul's
                   kind (0 bullet, 1 guardian, 2 enchant, 3 ability), u8 its soul's number, u8 ?, u16 weak to, u16 resists (bits),
                   u16 ?, s16 ?, s16 ?, u16 ?
  a room           5 pointers (its placement list the fourth) among other numbers; the rooms lie together
  a placement      s16 x, y, u8 number, u8 what (1 an enemy), u8 row, u8 ?, 2 x u16 for the enemy's code; sorted by x; x 0x7FFF ends it
  names + 4 i      a pointer to its name: u16 1, plain letters, 0x06 ends it
"""
import re
import struct
import sys

from . import castle_room
from . import gba_art
from .castle_room import EFFECTS, animation  # noqa: F401 (part of what this module gives)

__all__ = ["AosEnemyError", "Rom", "Stage", "catalogue", "keys", "name", "read", "places", "animation", "ACTORS", "BOSSES", "EFFECTS",
           "ELEMENTS", "ROWS", "SOULS", "SURE", "CODE_END"]

BASE = 0x08000000
ROWS = 113
CODE_END = 0xE0000                   # (its code lies below; pictures, animations and tables above)
# release: (table, names, where the rooms lie). Another release of the same game has its own places.
PLACES = {"A2CE": (0xE9644, 0x5074AC, (0x50F000, 0x5C1000))}
# (worked out from who is weak to them, who resists them and who strikes with them: fish and ice, skeletons and holy, the Poison Worm, ...;
# the others stay numbers)
ELEMENTS = {2: "fire", 4: "ice", 8: "lightning", 16: "dark", 32: "holy", 64: "poison", 128: "curse"}
SOULS = ("bullet", "guardian", "enchant", "ability")
SURE = {"stats": "guess", "drops": "guess", "names": "code", "element": "guess"}


class AosEnemyError(castle_room.RoomError):
    pass


def _need(cond, what):
    if not cond:
        raise AosEnemyError(what)


class Rom:
    def __init__(self, rom):
        try:
            self.data, self.release = gba_art.release(rom, "A2CE")
        except gba_art.GbaArtError as e:
            raise AosEnemyError(str(e)) from None
        _need(self.release in ("A2CE", "A2CE-ADV"), "only the USA Aria of Sorrow is read so far, this is %s" % self.release)
        self.table, self.names, self.rooms = PLACES["A2CE"]

    def unpack(self, fmt, off):
        _need(0 <= off <= len(self.data) - struct.calcsize("<" + fmt), "0x%X is outside the ROM" % off)
        return struct.unpack_from("<" + fmt, self.data, off)


def name(rom, i):
    at = rom.unpack("I", rom.names + 4 * i)[0] - BASE
    _need(0 <= at < len(rom.data) - 64 and rom.data[at:at + 2] == b"\1\0", "row %d has no name" % i)
    text = rom.data[at + 2:at + 42].split(b"\6")[0].decode("latin-1").strip()
    _need(re.fullmatch(r"[A-Za-z][A-Za-z0-9 .'-]*", text), "row %d has no readable name" % i)
    return text


def keys(rom):
    """The enemies' stable names, by row."""
    out = ["aos:" + re.sub(r"[^a-z0-9]+", "_", name(rom, i).lower()).strip("_") for i in range(ROWS)]
    _need(len(set(out)) == ROWS, "two enemies have one name")
    return out


def _bits(v):
    return [ELEMENTS.get(1 << k, "unknown %d" % (1 << k)) for k in range(16) if v >> k & 1]


def catalogue(rom):
    """Every enemy row: key, name, hp, attack, defence, exp, what it resists and is weak to, items, soul."""
    names, out = keys(rom), []
    for i in range(ROWS):
        make, run, item, rare, hp, mp, exp, soul_chance, attack, defence, item_chance, _, kind, soul, _, weak, resist = \
            rom.unpack("II5H8BHH", rom.table + 36 * i)
        _need(make & 1 and run & 1 and BASE < make < BASE + len(rom.data) and BASE < run < BASE + len(rom.data) and hp and
              kind < len(SOULS), "row %d is no enemy" % i)
        out.append({"game": "aos", "key": names[i], "name": name(rom, i),
                    "stats": {"hp": hp, "mp": mp, "attack": attack, "defence": defence, "exp": exp, "resist": _bits(resist),
                              "weak": _bits(weak), "absorb": []},
                    "drops": [{"item": n} for n in (item, rare) if n], "item_chance": item_chance,
                    "soul": {"kind": SOULS[kind], "number": soul, "chance": soul_chance} if soul_chance else None,
                    "source": {"row": i, "release": rom.release}})
    return out


def places(rom):
    """{row: [{"room", "x", "y", "variant"}]}: every enemy of the rooms' lists (x, y in the room's pixels). room: the room's place in
    the ROM."""
    out, (lo, hi) = {}, rom.rooms

    def points(at):
        return BASE <= rom.unpack("I", at)[0] < BASE + len(rom.data)
    for at in range(lo, hi, 4):
        if points(at - 4) or not all(points(at + 4 * k) for k in range(5)):
            continue
        p, found = rom.unpack("I", at + 12)[0] - BASE, []
        for k in range(200):
            if p + 12 * k + 12 > len(rom.data):
                break
            x, y, _, what, row, _, a, b = rom.unpack("hhBBBBHH", p + 12 * k)
            if x == 0x7FFF:
                for e in found:
                    out.setdefault(e.pop("row"), []).append(dict(e, room=at))
                break
            if not (-64 <= x <= 5000 and -64 <= y <= 5000) or what > 6 or what == 1 and row >= ROWS or found and x < found[-1]["x"]:
                break
            if what == 1:
                found.append({"row": row, "x": x, "y": y, "variant": a | b << 16})
    return out


# ------------------------------------------------------------------------------------------------ the test room

ACTORS = {i: i for i in range(ROWS)}               # (an enemy is made by its row)


class Stage(castle_room.Stage):
    """castle_room.Stage with this game's places."""
    P = castle_room.Places(
        actors=0x020004E4, at=0x40, flags=0x58, slot=0x64, hp=0x34, row=0x36, variant=0x30, colours=3,
        players=(0x13110, 0x13168, 0x13118), joined=0x1017C, boxes=0x03001A58, weapon=0x03001A48, body=0x03001A50,
        init=0x08000D44, alloc=0x08000DA0, tick=0x08000B64, idle=0xF38, plain=0x3B9D0, drawing=(0x08000BD6, 0x08000C02),
        shared=frozenset((0x42DE8, 0x6E524, 0x45C9C)), slots=(0x1B, 0x48), weapons=(22, 28), met=9, depth=(0x5C, 0), turns=0x03001458, absent=7,        # (without 1 "on" this game goes on looking: 2 and 4 must be set)
        hooks={0x08000B96: "_turn", 0x08000DEC: "_made", 0x08000B3C: "_made", 0x0803B800: "_load", 0x0803AFB8: "_load",
               0x08068264: "_colours", 0x0803C918: "_colours_at", 0x0803C7B4: "_colours_at", 0x08039614: "_join",
               0x0803AAEC: "_unjoin", 0x0803AC40: "_paint", 0x08001A00: "_tile", 0x080D7910: "_sound", 0x08021654: "_hurt",
               0x0804252E: "_met", 0x0806B7D8: "_damage",
               0x0803EBA8: "_step", 0x0803EC34: "_step", 0x0803ECC0: "_step", 0x0803ED6C: "_step"},
        made={0x08000DEC: (3, 12), 0x08000B3C: (2, 7)}, nothing=(0x0803943C, 0x0803B840, 0x0803AA20),
        height={})
    power = 1

    def prepare(self):
        m = self.mem
        m.w16h(0x02011072, 0xFFFF)                         # (no picture is loaded yet)
        m.w16h(0x020143F4 + 2, 0x1FF)                      # (the big ones' extra memory: one free piece)
        m.w32h(0x0200A094, 0x0203FF00)                     # (the room's size in screens: some leave when they are outside of it)
        m.load(0x0203FF00, bytes((8, 4)))
        m.w16h(0x030019D8 + 0x30, 32)                      # (how many enemies may turn and stretch at once)

    def set_strike(self, power):
        self.power = power

    def _damage(self, c):
        """What the player's hit takes off, before the game takes it off itself."""
        c.return_from_call(max(1, min(20000, self.power)))

    def power_of(self, p):
        return self.mem.u8(p + 0x3C), 0


# ------------------------------------------------------------------------------------------------ one enemy whole

GAME, TITLE = "aos", "Aria of Sorrow"
BOSSES = frozenset((33, 60, 69, 80, 107, 108, 109, 110, 111, 112))
SHOT_NAMES = {}                      # our names for what an enemy throws, where one of our scripts asks for it by name


def hit_kind(bits):
    return {"element": (_bits(bits & ~1) or [None])[0], "raw": bits}         # (1: a plain blow with a weapon)


def read(rom, which, progress=None):
    """One enemy in the form the making half takes, as hodis_enemies.read."""
    return castle_room.watched(sys.modules[__name__], rom, which, progress)[0]


def watched(rom, which, progress=None, table=None):
    """castle_room.watched for this game (what read gives, the pictures it was drawn with)."""
    return castle_room.watched(sys.modules[__name__], rom, which, progress, table)
