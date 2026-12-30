"""Castlevania: Harmony of Dissonance's enemies as data, read from the player's own ROM (Enemy Import): the list (names, numbers, elements,
items, places) and, through castle_room.py's test room, each enemy whole. docs/research/HODIS_ENEMIES_FROM_ROM.md says how far that
carries. Nothing of the game is in this file but places and layouts.

How the ROM keeps an enemy (row i, 0-99; ROM base 0x08000000, little-endian):
  table + 36 i     u32 function that makes it, u32 function that runs it each tick, u16 item, u16 rarer item (high byte the kind, low byte
                   the number), u16 hp, u16 exp, u8 level, u8 defence, u8 and u8 the
                   two items' chances of 1024 (0x080313A0, before luck and rings; the rarer is tried first), 4 x u16 attack, 4 x u8 the attacks' elements (bits),
                   u8 resists, u8 weak to (bits), u16 ?
  a second table for Hard mode follows the first (125 rows each; rows 100-124 are parts, shots and a tester's enemy)
  a room           36 bytes: 6 pointers (its placement list the fourth), then flags; the rooms lie together
  a placement      s16 x, y, u8 kind (upper 2 bits, 0 an enemy) and number, u8 row, u8 ?, u8 ?, 2 x u16 for the enemy's code; sorted by
                   x; x 0x7FFF ends the list
  names + 4 i      its name: u16 letters, 0x82xx capitals, 0x85xx small ones, 0xF006 and 0xF00A its end
The damage function (0x0803124C) takes a quarter off for an element the enemy resists and adds half for one it is weak to.
"""
import re
import struct
import sys

from . import castle_room
from . import gba_art
from .castle_room import EFFECTS, animation  # noqa: F401 (part of what this module gives)

__all__ = ["HodisEnemyError", "Rom", "Stage", "catalogue", "keys", "read", "animation", "places", "ACTORS", "BOSSES", "EFFECTS",
           "ELEMENTS", "ROWS", "SURE", "CODE_END"]

BASE = 0x08000000
ROWS, TABLE_ROWS = 100, 125
CODE_END = 0xC0000                   # (its code lies below; pictures, animations and tables above)
# release: (table, names, where the rooms lie). Another release of the same game has its own places.
PLACES = {"ACHE": (0xC7E38, 0x495C30, (0x498000, 0x4B1000))}
# (worked out from who strikes with them and who resists them, and from the player's spells, which stand in the damage table
# (0xE2504) in the order of the spell books: fire, ice, bolt, wind)
ELEMENTS = {1: "fire", 2: "ice", 4: "lightning", 8: "wind"}
SURE = {"stats": "code", "drops": "code", "names": "code", "element": "guess"}


class HodisEnemyError(castle_room.RoomError):
    pass


def _need(cond, what):
    if not cond:
        raise HodisEnemyError(what)


class Rom:
    def __init__(self, rom):
        try:
            self.data, self.release = gba_art.release(rom, "ACHE")
        except gba_art.GbaArtError as e:
            raise HodisEnemyError(str(e)) from None
        self.table, self.names, self.rooms = PLACES["ACHE"]

    def unpack(self, fmt, off):
        _need(0 <= off <= len(self.data) - struct.calcsize("<" + fmt), "0x%X is outside the ROM" % off)
        return struct.unpack_from("<" + fmt, self.data, off)

    def attack(self, row, k):
        """(power, element bits) of attack k (0-3) of a row, as the functions at 0x08032348 and 0x08032370 give them."""
        if not 0 <= row < TABLE_ROWS:
            return 0, 0
        off = self.table + 36 * row
        return self.unpack("H", off + 0x14 + 2 * (k & 3))[0], self.data[off + 0x1C + (k & 3)]


def _letter(c):
    if c >> 8 == 0x82:
        return chr((c & 255) - 0x1F)
    if c >> 8 == 0x85:
        return " " if c == 0x8540 else chr((c & 255) + 0x19)
    return {0x8140: " ", 0x817C: "-", 0: ""}.get(c, "?")


def name(rom, i):
    at, out = rom.unpack("I", rom.names + 4 * i)[0] - BASE, ""
    for k in range(40):
        c = rom.unpack("H", at + 2 * k)[0]
        if c >= 0xF000:
            break
        out += _letter(c)
    out = out.replace("|", "(").replace("}", ")").strip()
    _need(out and re.fullmatch(r"[A-Za-z0-9 ()-]+", out), "row %d has no readable name" % i)
    return out


def _bits(v):
    return [ELEMENTS.get(1 << k, "unknown %d" % (1 << k)) for k in range(8) if v >> k & 1]


def keys(rom):
    """The enemies' stable names, by row: from their names in the ROM, a second one of a name with a number."""
    out = []
    for i in range(ROWS):
        k = "hodis:" + re.sub(r"[^a-z0-9]+", "_", name(rom, i).lower()).strip("_")
        n = 2
        while (k if n == 2 else "%s_%d" % (k, n - 1)) in out:
            n += 1
        out.append(k if n == 2 else "%s_%d" % (k, n - 1))
    return out


def catalogue(rom, hard=False):
    """Every enemy row: key, name, hp, attack, defence, exp, the four attacks, what it resists and is weak to, items."""
    names, out = keys(rom), []
    for i in range(ROWS):
        row = rom.unpack("IIHHHHBBBB4H4BBBH", rom.table + 36 * (i + (TABLE_ROWS if hard else 0)))
        make, run, item, rare, hp, exp, level, defence = row[:8]
        _need(make & 1 and run & 1 and BASE < make < BASE + len(rom.data) and BASE < run < BASE + len(rom.data) and hp,
              "row %d is no enemy" % i)
        attacks = [{"power": p, "elements": _bits(e)} for p, e in zip(row[10:14], row[14:18])]
        while len(attacks) > 1 and attacks[-1] == attacks[-2]:
            attacks.pop()
        out.append({"game": "hodis", "key": names[i], "name": name(rom, i),
                    "stats": {"hp": hp, "attack": row[10], "defence": defence, "exp": exp, "level": level,
                              "resist": _bits(row[18]), "weak": _bits(row[19]), "absorb": []},
                    "attacks": attacks, "drops": [{"kind": n >> 8, "item": n & 255, "chance": c / 1024} for n, c in ((item, row[8]), (rare, row[9])) if n],
                    "source": {"row": i, "release": rom.release}})
    return out


def places(rom):
    """{row: [{"room", "x", "y", "variant"}]}: every enemy of the rooms' lists (x, y in the room's pixels). room: the room's place in
    the ROM."""
    out, (lo, hi) = {}, rom.rooms

    def points(at):
        return BASE <= rom.unpack("I", at)[0] < BASE + len(rom.data)
    for at in range(lo, hi, 4):
        if not all(points(at + 4 * k) for k in range(6)):
            continue
        p, found = rom.unpack("I", at + 16)[0] - BASE, []
        for k in range(200):
            if p + 12 * k + 12 > len(rom.data):
                break
            x, y, kind, row, _, _, a, b = rom.unpack("hhBBBBHH", p + 12 * k)
            if x == 0x7FFF:
                for e in found:
                    out.setdefault(e.pop("row"), []).append(dict(e, room=at))
                break
            if not (-64 <= x <= 5000 and -64 <= y <= 5000) or found and x < found[-1]["x"]:
                break
            if kind >> 6 == 0 and row < TABLE_ROWS:
                found.append({"row": row, "x": x, "y": y, "variant": a | b << 16})
    return out


# ------------------------------------------------------------------------------------------------ the test room

ACTORS = {i: i for i in range(ROWS)}               # (an enemy is made by its row)


class Stage(castle_room.Stage):
    """castle_room.Stage with this game's places."""
    P = castle_room.Places(
        actors=0x02000418, at=0x48, flags=0x60, slot=0x66, hp=0x3C, row=0x3E, variant=0x38, colours=2,
        players=(0x1848C,), joined=0x15508, boxes=0x03001A28, weapon=0x030019F0, body=0x03001A20,
        init=0x08000C04, alloc=0x08000C5C, tick=0x08000AF8, idle=0xDE8, plain=0x10638, drawing=(0x08000B68, 0x08000B90),
        shared=frozenset((0x192AC, 0x193B0, 0x1A858)), slots=(0x14, 0x3F), weapons=(22, 28), met=8, absent=0, depth=(0x63, 3), turns=0x03001400,
        hooks={0x08000B28: "_turn", 0x08000CA4: "_made", 0x08000AD4: "_made", 0x0801045C: "_load", 0x08010644: "_load",
               0x0803118C: "_colours", 0x08010F8C: "_colours_at", 0x0800E3C4: "_join", 0x0800F874: "_unjoin", 0x0800F9C0: "_paint",
               0x08001628: "_tile", 0x080BB560: "_sound", 0x08076F8C: "_hurt", 0x08016126: "_met",
               0x080130A4: "_step", 0x08013130: "_step", 0x080131BC: "_step", 0x08013268: "_step"},
        made={0x08000CA4: (1, 12), 0x08000AD4: (1, 7)}, nothing=(0x0800E1EC, 0x0801206C, 0x0801049C, 0x0800F7A8),
        height={0: 80, 4: 15})       # (a Bat hangs from the ceiling, a Zombie looks for the floor below it)

    def prepare(self):
        m = self.mem
        m.w32h(0x03002B10, BASE + self.rom.table)
        m.w16h(0x020163FE, 0xFFFF)                         # (no picture is loaded yet)
        m.w8h(0x02000011, 0xFF)
        m.w16h(0x03001980 + 0x30, 32)                      # (how many actors may turn and stretch at once)
        if self.row == 78:                                 # (a Rare Ghost shows itself once in 64 rooms, oftener with more luck)
            m.w16h(0x02018558, 2000)

    def set_strike(self, power):
        for at in (0x02018552, 0x02018556):                # (the player's attack: about half of it comes through)
            self.mem.w16h(at, max(1, min(12000, 2 * power)))

    def power_of(self, p):
        k = self.mem.u16(p + 0x40)
        return self.rom.attack(self.mem.u8(p + 0x3E), k if k <= 4 else 0)


# ------------------------------------------------------------------------------------------------ one enemy whole

GAME, TITLE = "hodis", "Harmony of Dissonance"
BOSSES = frozenset((9, 17, 31, 46, 54, 55, 66, 67, 68, 73, 84, 85, 86, 87, 96, 97, 98, 99))
SHOT_NAMES = {}                      # our names for what an enemy throws, where one of our scripts asks for it by name


def hit_kind(bits):
    return {"element": (_bits(bits) or [None])[0], "raw": bits}


def read(rom, which, progress=None):
    """One enemy in the form the making half takes, as cotm_enemies.read (docs/research/ENEMY_IMPORT.md, section 6). An animation's
    number is its place in the ROM (the place of its code where that picks the frames itself)."""
    return castle_room.watched(sys.modules[__name__], rom, which, progress)[0]


def watched(rom, which, progress=None, table=None):
    """castle_room.watched for this game (what read gives, the pictures it was drawn with)."""
    return castle_room.watched(sys.modules[__name__], rom, which, progress, table)
