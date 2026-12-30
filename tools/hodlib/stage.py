"""Stage data files: *_set.dat (placements), *_hit.hit2 (collision/rooms), stageNN_def.dat.

All big-endian. Unknown fields are kept as raw bytes so files round-trip byte-exact.

set.dat ('SSD*')
  0x00 'SSD*'
  0x04 u32 players_off (0x40)   0x08 u32 spawners_off   0x0C u32 enemies_off
  0x10 u32 gimmicks_off         0x14 u32 gimmicks_size
  0x18 u16 n_players, n_spawners, n_enemies, 0, 0, floats_off (0x40 + 4*n_players), 0, 0
  players : n * (u16 x, u16 y) then 6 floats
  spawners: 0x28 each  u16 x1,y1,x2,y2 | 8 bytes params | char name[16] | 8 bytes
  enemies : 0x20 each  u32 flags | u16 x, y | char name[16] | 8 bytes params
  gimmicks: variable   u16 flags<<14|len | s16 x, y | char name[26] (kept as name[16] + 10 tail bytes) | len bytes params
            The game hashes all 26 name bytes, so the tail must be kept (it finishes "ceilingGuillotine",
            "lightningWeather"). A leading '+' / '++' on the name makes the object a child of the most recent
            object one level shallower (switch -> door, sluice -> water, ...).
Enemy/player x = pixel << 1 | facing (1 = right); spawner x1/x2 are plain pixels (the stages hold odd values, and
Origins' fishman areas only cover its water read that way). Enemy/player y fields are 14-bit pixels whose
top bits gate placement: 0x4000 = only in multiplayer sessions, 0x8000 = only otherwise (0xC000 = always). A spawner's y
has no such switch: the stages never set those bits, and in a solo test a spawner with them spawned nothing.
Gimmicks carry that gate in the flags of their length word instead; their x and y are plain signed pixels
(falling rocks start at y = -32).

A level over 512 cells a side (OpenHoD builds with "wide-placements" only, docs/research/OPENHOD_WIDE_PLACEMENTS.md):
  0x28 'WPL1'   0x2C u32 table_off (both 0 in every other file)
  the table, 4-aligned, behind the gimmicks and the trailer: 'WPL1', u32 bytes of it all, u32 n_players, n_spawners,
  n_enemies, n_gimmicks, then s32 pixels: players x, y | spawners x1, y1, x2, y2 | enemies x, y | gimmicks x, y
Its old records hold the nearest place they can say. SetFile and the projects keep the record's words, extended past
16 bits (x_px .. g_word below are the only place that knows how).

hit2 ('*HT*')
  0x04 u16 width, u16 height (cells of 16 px), 0x08 u32 grid_off, 0x0C u32 n_rooms
  0x10 room adjacency lists: n_rooms * (u8 count, u8 neighbours[count])
  grid_off: width*height u16 cells, high byte = room id (0 = outside), low byte = collision.
"""
import struct
from dataclasses import dataclass, field, replace


GIMMICK_LEN_MASK = 0x3FFF   # gimmick record u16: low 14 bits = param byte count, top 2 bits = flags


WIDE_FEATURE = "wide-placements"    # (the OpenHoD stamp feature of a build that reads the table)
WIDE_MAGIC = b"WPL1"
WIDE_OVER = 512                     # (cells a side: a level past this gets the table)
# The highest word of a player's or an enemy's x, of their y (a spawner's too), and of a gimmick's x or y
MAX_X_WORD, MAX_Y_WORD, MAX_G_WORD = 0x3FFFF, 0x7FFFF, 0x1FFFF
MAX_PX = 0xFFFF                     # (the game's stage size in pixels is a u16)
Y_GATE = 0xC000                     # a y word's solo / co-op bits


def _s16(v):
    return (v & 0xFFFF) - ((v & 0x8000) << 1)


def _in(px, low, what):
    if not low <= px <= MAX_PX:
        raise ValueError("%s %d px is outside %d..%d" % (what, px, low, MAX_PX))
    return px


def x_px(word):
    """The pixel of a player's or an enemy's x word (pixel << 1 | facing)."""
    return (word >> 1) & 0xFFFF if word >> 16 else _s16(word) >> 1


def x_word(px, right=0):
    """The x word of a player or an enemy at pixel px (right: facing right)."""
    w = _in(px, -0x4000, "x") << 1 | (1 if right else 0)
    return w + 0x20000 if px > 0x3FFF else w & 0xFFFF


def y_px(word):
    """The pixel of a player's, an enemy's or a spawner's y word, without its solo / co-op bits."""
    return (word & 0x1FFF) | (word >> 16) << 13 if word >> 16 else (word & 0x1FFF) - (word & 0x2000)


def y_word(px, gate=0):
    """The y word of pixel px; gate: a word whose solo / co-op bits (Y_GATE) it takes."""
    _in(px, -0x2000, "y")
    return (px & 0x1FFF | (px >> 13) << 16 if px > 0x1FFF else px & 0x3FFF) | gate & Y_GATE


def g_px(word):
    """The pixel of a gimmick's x or y word."""
    return word & 0xFFFF if word >> 16 else _s16(word)


def g_word(px):
    """The word of a gimmick's x or y at pixel px."""
    _in(px, -0x8000, "a gimmick's place")
    return px + 0x10000 if px > 0x7FFF else px & 0xFFFF


def is_wide(width, height):
    """Whether a level of this many cells carries the 32-bit table of its placements."""
    return max(width, height) > WIDE_OVER


def has_wide_table(b):
    """Whether a set file's bytes say they carry the table (only a build with WIDE_FEATURE reads it)."""
    return b[:4] == b"SSD*" and b[0x28:0x2C] == WIDE_MAGIC


def _name(raw):
    return raw.split(b"\0")[0].decode("ascii")


def _pad_name(s, n=16):
    b = s.encode("ascii")
    if len(b) > n:
        raise ValueError("name too long: %r" % s)
    return b.ljust(n, b"\0")


@dataclass
class Spawner:
    x1: int
    y1: int
    x2: int
    y2: int
    name: str
    params: bytes = b"\0" * 8
    tail: bytes = b"\0" * 8


@dataclass
class Enemy:
    x: int
    y: int
    name: str
    flags: int = 0
    params: bytes = b"\0" * 8


@dataclass
class Gimmick:
    x: int
    y: int
    name: str
    params: bytes = b""
    mid: bytes = b"\0" * 10
    flags: int = 0             # top two bits of the u16 length field (seen: 0x4000 on ironMaiden)

    @property
    def depth(self):
        return len(self.name) - len(self.name.lstrip("+"))


@dataclass
class SetFile:
    players: list = field(default_factory=list)      # [(x, y)]
    player_floats: bytes = struct.pack(">6f", *[1.0] * 6)
    spawners: list = field(default_factory=list)
    enemies: list = field(default_factory=list)
    gimmicks: list = field(default_factory=list)
    trailer: bytes = b""
    size_delta: int = 0     # some shipped files declare a gimmick size a few bytes off; kept for exact output
    wide: bool = False      # the file carries the 32-bit table: words past 16 bits are allowed

    @classmethod
    def parse(cls, b):
        if b[:4] != b"SSD*":
            raise ValueError("not a set file")
        p_off, s_off, e_off, g_off, g_size = struct.unpack_from(">5I", b, 4)
        n_p, n_s, n_e = struct.unpack_from(">3H", b, 0x18)
        sf = cls()
        table = None
        if has_wide_table(b):   # (cut off before the trailer and the size are taken)
            b, table = sf._cut_table(b, (n_p, n_s, n_e), g_off + g_size)
        sf.players = [struct.unpack_from(">HH", b, p_off + 4 * i) for i in range(n_p)]
        sf.player_floats = b[p_off + 4 * n_p:s_off]
        for i in range(n_s):
            o = s_off + 0x28 * i
            x1, y1, x2, y2 = struct.unpack_from(">4H", b, o)
            sf.spawners.append(Spawner(x1, y1, x2, y2, _name(b[o + 16:o + 32]), b[o + 8:o + 16], b[o + 32:o + 40]))
        for i in range(n_e):
            o = e_off + 0x20 * i
            flags, x, y = struct.unpack_from(">IHH", b, o)
            sf.enemies.append(Enemy(x, y, _name(b[o + 8:o + 24]), flags, b[o + 24:o + 32]))
        o, end = g_off, g_off + g_size
        while o + 0x20 <= end:
            raw, x, y = struct.unpack_from(">3H", b, o)
            extra = raw & GIMMICK_LEN_MASK
            sf.gimmicks.append(Gimmick(x, y, _name(b[o + 6:o + 22]), b[o + 32:o + 32 + extra], b[o + 22:o + 32],
                                       raw & ~GIMMICK_LEN_MASK))
            o += 0x20 + extra
        sf.trailer = b[o:]
        sf.size_delta = g_size - (len(b) - g_off)
        if table is not None:
            sf._take_table(table)
        return sf

    @staticmethod
    def _cut_table(b, counts, end):
        """(the file without its table, the table's counts and pixels). ValueError on a table the game would not take:
        a tool that went on with the old records would write every far placement back at the wrong place."""
        off = struct.unpack_from(">I", b, 0x2C)[0]
        if off % 4 or off < max(end, 0x40) or off + 24 > len(b) or b[off:off + 4] != WIDE_MAGIC:
            raise ValueError("damaged set file: its placement table is not where the file says")
        size, n_p, n_s, n_e, n_g = struct.unpack_from(">5I", b, off + 4)
        n = 2 * n_p + 4 * n_s + 2 * n_e + 2 * n_g
        if (n_p, n_s, n_e) != counts or size != 24 + 4 * n or off + size != len(b):
            raise ValueError("damaged set file: its placement table does not fit its placements")
        return b[:off], (n_g, struct.unpack_from(">%di" % n, b, off + 24))

    def _take_table(self, table):
        """The table's places into the records' words (facing and solo / co-op bits are the old record's)."""
        n_g, px = table
        if n_g != len(self.gimmicks):
            raise ValueError("damaged set file: its placement table does not fit its placements")
        it = iter(px)
        self.wide = True
        self.players = [(x_word(next(it), x & 1), y_word(next(it), y)) for x, y in self.players]
        for s in self.spawners:
            s.x1, s.y1, s.x2, s.y2 = next(it), y_word(next(it), s.y1), next(it), y_word(next(it), s.y2)
        for e in self.enemies:
            e.x, e.y = x_word(next(it), e.x & 1), y_word(next(it), e.y)
        for g in self.gimmicks:
            g.x, g.y = g_word(next(it)), g_word(next(it))

    def _table(self):
        px = [v for x, y in self.players for v in (x_px(x), y_px(y))]
        for s in self.spawners:
            px += [_in(s.x1, 0, "a spawner's x"), y_px(s.y1), _in(s.x2, 0, "a spawner's x"), y_px(s.y2)]
        px += [v for e in self.enemies for v in (x_px(e.x), y_px(e.y))]
        px += [v for g in self.gimmicks for v in (g_px(g.x), g_px(g.y))]
        return (WIDE_MAGIC + struct.pack(">5I", 24 + 4 * len(px), len(self.players), len(self.spawners), len(self.enemies),
                                         len(self.gimmicks)) + struct.pack(">%di" % len(px), *px))

    def _near(self):
        """This file with words of 16 bits: every place past them at the nearest one the old record can say."""
        def x(w):
            return w if w <= 0xFFFF else 0x7FFE | w & 1

        def y(w):
            return w if w <= 0xFFFF else 0x1FFF | w & Y_GATE

        def g(w):
            return w if w <= 0xFFFF else 0x7FFF
        return replace(self, wide=False, players=[(x(a), y(b)) for a, b in self.players],
                       spawners=[replace(s, x1=min(s.x1, 0x7FFF), y1=y(s.y1), x2=min(s.x2, 0x7FFF), y2=y(s.y2))
                                 for s in self.spawners],
                       enemies=[replace(e, x=x(e.x), y=y(e.y)) for e in self.enemies],
                       gimmicks=[replace(m, x=g(m.x), y=g(m.y)) for m in self.gimmicks])

    def _check_words(self):
        """ValueError on a word no placement has (a record's 16 bits, or the extended words with `wide`)."""
        tops = (MAX_X_WORD, MAX_Y_WORD, MAX_G_WORD) if self.wide else (0xFFFF,) * 3
        for what, rows in (("a player start", [(x, y, 0, 0) for x, y in self.players]),
                           ("an enemy", [(e.x, e.y, 0, 0) for e in self.enemies]),
                           ("a spawner", [(0, s.y1, s.x1, 0) for s in self.spawners] + [(0, s.y2, s.x2, 0) for s in self.spawners]),
                           ("a gimmick", [(0, 0, 0, max(g.x, g.y)) for g in self.gimmicks])):
            for x, y, sx, g in rows:
                if x > tops[0] or y > tops[1] or sx > 0xFFFF or g > tops[2]:
                    raise ValueError("%s stands outside what the stage file can say%s" % (
                        what, "" if self.wide else " in a level of at most %d cells a side" % WIDE_OVER))

    def serialize(self):
        self._check_words()
        if self.wide:
            b = bytearray(self._near().serialize())
            g_off, g_size = struct.unpack_from(">2I", b, 0x10)
            b += b"\0" * (max(len(b), g_off + g_size) - len(b))
            b += b"\0" * (-len(b) % 4)
            b[0x28:0x30] = WIDE_MAGIC + struct.pack(">I", len(b))
            return bytes(b) + self._table()
        n_p = len(self.players)
        players = b"".join(struct.pack(">HH", x, y) for x, y in self.players) + self.player_floats
        spawners = b"".join(struct.pack(">4H", s.x1, s.y1, s.x2, s.y2) + s.params + _pad_name(s.name) + s.tail
                            for s in self.spawners)
        enemies = b"".join(struct.pack(">IHH", e.flags & 0xFFFFFFFF, e.x, e.y) + _pad_name(e.name) + e.params
                           for e in self.enemies)
        for g in self.gimmicks:
            if len(g.params) > GIMMICK_LEN_MASK or len(g.mid) != 10 or len(g.params) % 4:
                raise ValueError("gimmick %s: params must be whole words (<= %d bytes), mid 10 bytes"
                                 % (g.name, GIMMICK_LEN_MASK))
        for e in self.enemies:
            if len(e.params) != 8:
                raise ValueError("enemy %s: params must be 8 bytes" % e.name)
        for sp in self.spawners:
            if len(sp.params) != 8 or len(sp.tail) != 8:
                raise ValueError("spawner %s: params and tail must be 8 bytes each" % sp.name)
        gimmicks = b"".join(struct.pack(">3H", (g.flags & ~GIMMICK_LEN_MASK) | len(g.params), g.x, g.y)
                            + _pad_name(g.name) + g.mid + g.params for g in self.gimmicks)
        p_off = 0x40
        s_off = p_off + len(players)
        e_off = s_off + len(spawners)
        g_off = e_off + len(enemies)
        head = bytearray(0x40)
        head[0:4] = b"SSD*"
        struct.pack_into(">5I", head, 4, p_off, s_off, e_off, g_off, len(gimmicks) + len(self.trailer) + self.size_delta)
        struct.pack_into(">8H", head, 0x18, n_p, len(self.spawners), len(self.enemies), 0, 0, 0x40 + 4 * n_p, 0, 0)
        return bytes(head) + players + spawners + enemies + gimmicks + self.trailer


@dataclass
class Hit2:
    width: int
    height: int
    cells: list           # height rows of width ints (u16)
    rooms: list           # adjacency lists, index 0 = room 1
    head_tail: bytes = b""

    @classmethod
    def parse(cls, b):
        if b[:4] != b"*HT*":
            raise ValueError("not a hit2 file")
        w, h, grid_off, n_rooms = struct.unpack_from(">HHII", b, 4)
        rooms, o = [], 0x10
        for _ in range(n_rooms):
            n = b[o]
            rooms.append(list(b[o + 1:o + 1 + n]))
            o += 1 + n
        flat = struct.unpack_from(">%dH" % (w * h), b, grid_off)
        cells = [list(flat[r * w:(r + 1) * w]) for r in range(h)]
        return cls(w, h, cells, rooms, b[o:grid_off])

    def serialize(self, recompute_rooms=False):
        rooms = self.adjacency() if recompute_rooms else self.rooms
        lists = b"".join(bytes([len(r)] + list(r)) for r in rooms)
        tail = self.head_tail if not recompute_rooms else b""
        grid_off = 0x10 + len(lists) + len(tail)
        if recompute_rooms:
            grid_off = (grid_off + 0x1F) & ~0x1F
            tail = b"\0" * (grid_off - 0x10 - len(lists))
        out = b"*HT*" + struct.pack(">HHII", self.width, self.height, grid_off, len(rooms)) + lists + tail
        return out + b"".join(struct.pack(">%dH" % self.width, *row) for row in self.cells)

    def adjacency(self):
        """Room neighbour lists from the grid: rooms whose cells touch (4-neighbourhood)."""
        n = max((c >> 8 for row in self.cells for c in row), default=0)
        adj = [set() for _ in range(n)]
        for y in range(self.height):
            for x in range(self.width):
                a = self.cells[y][x] >> 8
                if not a:
                    continue
                for dx, dy in ((1, 0), (0, 1)):
                    if x + dx < self.width and y + dy < self.height:
                        b = self.cells[y + dy][x + dx] >> 8
                        if b and b != a:
                            adj[a - 1].add(b)
                            adj[b - 1].add(a)
        return [sorted(s) for s in adj]


@dataclass
class StageDef:
    """One 0x98-byte record of data/stage/stageNN_def.dat (field names from the stage object ctor)."""
    stage: str
    map: str
    chapter: int
    stage_id: int          # +0x24 -> stage object +0x08, (pkg*4)<<24 | 0x0C<<16 | n
    u28: int               # +0x28 -> u16 at object +0x18
    u2c: int               # +0x2C -> u16 at object +0x1A
    u30: int               # +0x30 -> object +0x1C
    u34: int               # +0x34 -> object +0x20
    bgm: str               # +0x38 stage music cue
    bgm_boss: str          # +0x58 boss music cue
    bgm_extra: str = ""    # +0x78
    pad: bytes = b"\0" * 0x18

    SIZE = 0x98

    @classmethod
    def parse_all(cls, b):
        out = []
        for o in range(0, len(b) - cls.SIZE + 1, cls.SIZE):
            r = b[o:o + cls.SIZE]
            ch, sid, a, c, d, e = struct.unpack_from(">6I", r, 0x20)
            out.append(cls(_name(r[0:16]), _name(r[16:32]), ch, sid, a, c, d, e,
                           _name(r[0x38:0x58]), _name(r[0x58:0x78]), _name(r[0x78:0x80]), r[0x80:0x98]))
        return out

    def serialize(self):
        return (_pad_name(self.stage) + _pad_name(self.map) +
                struct.pack(">6I", self.chapter, self.stage_id, self.u28, self.u2c, self.u30, self.u34) +
                _pad_name(self.bgm, 32) + _pad_name(self.bgm_boss, 32) + _pad_name(self.bgm_extra, 8) + self.pad)
