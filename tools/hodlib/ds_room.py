"""The test room of the Nintendo DS Castlevanias (Enemy Import, the reading half): Order of Ecclesia, Portrait of Ruin and Dawn of Sorrow run on one
engine with other places. A game's module (ooe_enemies.py, por_enemies.py) gives a `Game` with its places; the reading itself is castle_room.watched, shared
with the GBA games. Nothing of a game is in this file.

An actor (Dawn of Sorrow keeps much of it elsewhere: AT): +0 what runs it, +4 what draws it, +0xD its state, +0xE its step, +0x30 x, y (20.12), +0x6C its sprite, +0x74 bits
(0x80 it looks right), +0x7C animation, +0x7E step, +0x80 bits (1 at its end, 2 plays once), +0x84 the picture shown, +0x86 palette, +0x8C its
angle, +0xA0 how far off its point its pictures and boxes are drawn, +0xA4 how it hits and is hit, +0x128 hp, +0x132 its row, +0x13C two
numbers from its place in the room.
"""
import re
import struct
import types

from . import arm7, arm9, castle_room, romart

__all__ = ["DsRoomError", "Game", "Rom", "Stage"]

BASE, EFFECTS = castle_room.BASE, castle_room.EFFECTS
# Where an actor (of `size` bytes) keeps what the room uses, in Order of Ecclesia and Portrait of Ruin.
AT = dict(size=0x160, x=0x30, y=0x34, z=0x38, sprite=0x6C, bits=0x74, anims=0x78, anim=0x7C, step=0x7E, play=0x80, frame=0x84, colour=0x86, more=0x8A,
          angle=0x8C, dx=0xA0, dy=0xA2, beaten=0x124, hp=0x128, row=0x132)
FREE_END, STACK = 0x02400000, 0x027E3F00
_TRAP, _HURT, _STEPS = 0x02000000 - 0x10, 0x01FFFF00, 4000000
_BODY = (6, 32)
CHEST = 20, 30                                  # (in these ticks the player opens a chest)
WEAPON = 0x31                                   # (any number no actor of an enemy has)


class DsRoomError(castle_room.RoomError):
    pass


def _need(cond, what):
    if not cond:
        raise DsRoomError(what)


class Game:
    """One game's places (USA release), and what castle_room.watched asks a game's module for.

    GAME, TITLE, CODE     its short name, its name, its game code            ROWS, BOSSES
    table, stride         the enemy table and how long a row is              layout: a row's struct, fields: what its values are
    elements              {bit: what we call it}
    names                 the address of a row's pointer to its name (function of the row), texts: the overlays the names are in
    files, assets, end    the enemies' file lists; the list of all files, its end, path_at: where a path stands in its entry's 32 bytes
    overlays              what is there in every stage                       shared: code below it serves the whole game
    force_, unseen_       the functions that play an animation (actor, number, 2: once), take it a step on, and set and test its boxes (actor, 0); {row: numbers of
                          animations its code plays but the scenes never bring out}: read by playing them, marked "forced"
    chests                (where the buttons pressed anew stand, the one for Up, the rows that wait as a chest until the player opens them)
    spells                what casting a glyph needs of the stage: found (r0 pages: in which place of the picture memory are they, or -1), room (r0 bytes: memory),
                          file (r0 a file, r1 where to: 1 when it is read), lists ((a pointer, bytes) the stage fills in), drops (calls that would leave its glyph
                          for the player when it dies: passed over, their answer is 0); attacks: the actors' places from which
                          only what enemies attack with is made, though its code may serve the whole game (None: not known)
    thrown                {row: (functions,)} of the whole game's streams of pieces (a breath of fire) that this enemy attacks with
    composed              {row: {kinds}} of what it sends out that its code draws of several pictures at once, sized and see-through (ds_death.composed)
    off, over             {row: how far off its point its code draws the body}; {row: (pictures,)} its code lays over it (read as held_<picture>, around that spot)
    more, loose           {row: (scenes of its own,)}, as enemy_watch.SCENES; {row: (kinds,)} of actors that are there as long as their enemy but fly off (no limbs)
    cast                  {row: (sprite, pages, palettes)} of what a glyph casts for it
    coded                 {row: places of sprites that stand in the code, drawn with that enemy's own pages and palettes}; such a sprite goes by its place
    opens                 files its code opens that belong to no enemy
    own                   {row: (overlays,)} of the enemies whose code lies in one of their own (None: looked for each time, in all overlays)
    block                 where the address of the game's block of memory stands (None: it has none); places below 0x100000 are in that block
    pool, actors, enemies, weapons   the actors, how many, the first enemy's place, the first weapon's
    sprites, heads        the sprites in use, the two ends of their free list         boxes, counts, layers, layer (a pointer, or None)
    player, partner       where the player's actor stands, and a second one (or None)      seed, frames (counts the ticks, or None)
    moved                 {what: where} for what an actor keeps elsewhere than AT says; entry: how long a file's entry in the list of all files is
    free                  from here on the memory is unused
    calls                 {what: function}: spawn, kill, tile, sounds, load (r0 a row), one (r0 a file), pages, shown, colours, setups (r1 a
                          sprite), tests (r1 an actor: whom does it touch?), clear, fill, copy, nothing, busy (answers 1), empty (makes the pool), place (r0 a room list's entry), ready
    plain                 draws an actor as its picture is
    turns, unseen, size_  the bit that says an actor is turned by its `angle` (0: it always is), the one that hides it, where its size stands (0: not known)
    common                the palettes all share: their first row, how many, where the list stands (None: not known)
    voices                (the file of its sounds, the bits of a sound's number that say it is a stream, those of a sequence of the first archive): the
                          lowest 12 say which (None: not known)
    water                 (where the room's bits stand, the bit that says there is water in it, where the line of its surface stands; None: not known)
    death_                how its drawing functions work, for ds_death.py (None: not known yet)"""

    others = {}      # {key: (the row whose pictures it has, the row that brings it, its name, "one part of": of that row's HP, how the reader calls it among what that row sends out, or None)}: a companion with no row of its own
    SURE = {"stats": "guess", "drops": "guess", "names": "code", "element": "guess"}
    entry = 32
    states, spark = {}, 0        # (bits beside the elements: the states a blow can bring, and in "weak" which of them take hold; one that only shows a spark)
    turns, unseen, size_, death_, common, voices, own, opens, chests, force_, unseen_, water = 0, 0, 0, None, None, None, None, (), None, None, {}, None
    coded, spells, cast, more, loose, off, over, composed, thrown = {}, None, {}, {}, {}, {}, {}, {}, {}
    HELD = 0x7000                                # (from here on: single pictures its code holds, + the picture's number)
    PARTS = frozenset()                          # (the rows that are put together from several actors: enemy_parts.py)
    BASE, CODE_END, EFFECTS = BASE, 0, EFFECTS               # (animation numbers are the sprite file's own)

    def __init__(self, **k):
        self.SHOT_NAMES = {}
        self.at = types.SimpleNamespace(**dict(AT, **k.pop("moved", {})))
        self.__dict__.update(k)
        self.Rom = type("Rom", (Rom,), {"game": self})
        self.Stage = type("Stage", (Stage,), {"P": castle_room.Places(plain=self.plain), "game": self})

    def code_files(self):
        """The ROM files a reading needs beside an enemy's own sheets: what a picture table has to keep on a player's PC for it (its "code")."""
        extra = {o for v in (self.own or {}).values() for o in v}
        return list(self.opens) + [romart.NDS_HEADER, romart.FTC_ARM9, romart.FTC_Y9] + [romart.FTC_OVERLAY % o for o in sorted({*self.overlays, *self.texts, *extra})]

    # ---------------------------------------------------------------- the list
    def name(self, rom, i):
        raw = rom.code(struct.unpack("<I", rom.code(self.names(i), 4, self.texts))[0] + 2, 40, self.texts)
        _need(0xEA in raw, "row %d: its name has no end" % i)
        s = raw[:raw.index(0xEA)]
        _need(all(c < 0x5F for c in s), "row %d: its name is not plain letters" % i)
        return "".join(chr(c + 0x20) for c in s)

    def keys(self, rom):
        """The enemies' stable names, by row; of two with one name the second has a 2."""
        out = []
        for i in range(self.ROWS):
            k = first = self.GAME + ":" + re.sub(r"[^a-z0-9]+", "_", self.name(rom, i).lower()).strip("_")
            n = 1
            while k in out:
                n += 1
                k = "%s_%d" % (first, n)
            out.append(k)
        return out

    def _bits(self, v):
        """The elements and states of these bits, by name. In a game whose states we know, a bit we don't know is told, not dropped."""
        known = {**self.elements, **self.states}
        _need(not self.states or not v & ~(sum(known) | self.spark), "unknown bits of an element: 0x%X" % v)
        return [n for b, n in known.items() if v & b]

    def catalogue(self, rom):
        names, out = self.keys(rom), []
        for i in range(self.ROWS):
            r = dict(zip(self.fields.split(), struct.unpack(self.layout, rom.code(self.table + self.stride * i, struct.calcsize(self.layout)))))
            _need(self.shared < r["make"] < 0x02400000 and self.shared < r["run"] < 0x02400000, "row %d is no enemy" % i)
            out.append({"game": self.GAME, "key": names[i], "name": self.name(rom, i),
                        "stats": {"hp": r["hp"], "attack": r["attack"], "defence": r["defence"], **({"magic_defence": r["magic_defence"]} if "magic_defence" in r else {}), "exp": r["exp"], "resist": self._bits(r["resist"]),
                                  "weak": self._bits(r["weak"]), "absorb": []},
                        "drops": [{"item": n} for n in (r["item"], r["rare"]) if n], "source": {"row": i, "release": self.CODE}})
        return out

    def places(self, rom):
        """(The rooms' lists are not read yet.)"""
        return {}

    def pictures(self, rom, at):
        """(the sprite, 256: more pages than there are) of a place place_of gives. A frame that can't be drawn with its enemy's pages and
        colours is an empty one there."""
        return rom.sprite(at[0], at[2]), 256

    @staticmethod
    def place_of(src):
        return (coded_name(int(src["sprite"]["ram"], 16)) if isinstance(src["sprite"], dict) else src["sprite"].lstrip("/")), 1, int(src["palettes"]["ram"], 16)

    def hit_kind(self, raw):
        bits = self._bits(raw & (sum(self.elements) | sum(self.states)))        # (the rest says how it strikes)
        return {"element": (bits or [None])[0], "elements": bits, "raw": raw}

    def read(self, rom, which, progress=None):
        """One enemy in the form the making half takes, as cotm_enemies.read (docs/research/ENEMY_IMPORT.md, section 6)."""
        if which not in self.others:
            return self.watched(rom, which, progress)[0]
        row, of, name, part, called = self.others[which]         # (another's companion: it looks like one row and is as strong as a part of another)
        rom = rom if isinstance(rom, Rom) else self.Rom(rom)
        out, stats = self.watched(rom, row, progress)[0], self.catalogue(rom)[of]["stats"]
        if called:                                               # (read as what its master sends out: only its own sounds)
            out["sounds"] = [dict(s, by=None) for s in out["sounds"] if s.get("by") == called]
        return dict(out, key=which, name=name, shots=[], stats=dict(out["stats"], **dict({k: stats[k] for k in ("attack", "defence", "magic_defence", "weak", "resist", "absorb") if k in stats}, hp=stats["hp"] // part, exp=0, drops=[])))

    def watched(self, rom, which, progress=None, table=None):
        rom = rom if isinstance(rom, Rom) else self.Rom(rom)
        names = self.keys(rom)
        row = names.index(which) if which in names else which
        _need(type(row) is int and 0 <= row < self.ROWS, "%s has no enemy %r" % (self.TITLE, which))
        own = [rom.assets[v][1] for kind, v in rom.lists(row) if kind == 2]
        _need(not any(p.startswith("jnt") for p in own), "%s is built of joints: not read yet" % self.name(rom, row))
        out, sources = castle_room.watched(self, rom, row, progress, table)
        if self.death_:
            from . import ds_death
            out["death"] = None
            listed = (castle_room.entries(self.GAME) if table is None else table).get(names[row].split(":")[1])
            try:
                _need(listed, "its pictures are not in the table yet")
                out["death"] = d = ds_death.thin(ds_death.death(self, rom, row, {self.place_of(src): n for n, src in listed["sources"].items() if n not in self.death_["sources"]}))
                out["missing"] += d.pop("missing")
            except castle_room.RoomError as ex:
                out["missing"].append("death: %s" % ex)
        return out, sources


class Rom:
    """The checked ROM, as the DS has it in memory after its start: code, overlays, and the sprite files on demand (so an opened dump has
    to stay open). files: dumps.open_dump's, or resrecipes.RomFiles."""

    def __init__(self, files):
        if not hasattr(files, "sha256"):
            from . import resrecipes
            files = resrecipes.RomFiles(files)
        self.files = files
        head = files.read_file(romart.NDS_HEADER)
        _need(head[0x0C:0x10] == self.game.CODE.encode(), "not %s (USA)" % self.game.TITLE)
        arm = files.read_file(romart.FTC_ARM9)
        self.arm = (struct.unpack_from("<I", head, 0x28)[0], arm)
        self.data = head + arm                     # (what enemy_store.py tells one release from another by)
        y9 = files.read_file(romart.FTC_Y9)
        self.overlays = {e[0]: (e[1], e[2], e[3]) for i in range(0, len(y9) - 31, 32) for e in [struct.unpack_from("<8I", y9, i)]}
        self._start, self._sprites, self._steps, self._sounds = {}, {}, {}, None
        self.assets = []
        at = self.game.assets - self.arm[0]
        while at < self.game.end - self.arm[0]:
            ptr = struct.unpack_from("<I", arm, at)[0]
            self.assets.append((ptr, arm[at + 6:at + self.game.entry].split(b"\0")[0].decode("latin-1").lstrip("/")))
            at += self.game.entry

    def memory(self, extra=()):
        """The parts of a DSMemory after the start, with these overlays beside the usual ones."""
        k = tuple(extra)
        if k not in self._start:
            m = arm9.DSMemory()
            base, arm = self.arm
            m.load(base, arm)
            i = arm.find(b"\x21\x06\xC0\xDE")
            _need(i >= 28, "the main program has no table of what it copies")
            first, end, src = struct.unpack_from("<3I", arm, i - 28)
            for t in range(first, end, 12):
                at, n, _ = struct.unpack_from("<3I", arm, t - base)
                m.load(at, arm[src - base:src - base + n])
                src += n
            zero, stop = struct.unpack_from("<2I", arm, i - 16)
            m.load(zero, bytes(stop - zero))
            for o in self.game.overlays + k:
                at, n, bss = self.overlays[o]
                m.load(at, self.files.read_file(romart.FTC_OVERLAY % o)[:n] + bytes(bss))
            self._start[k] = (bytes(m.main), bytes(m.high), bytes(m.itcm))
        m = arm9.DSMemory()
        m.main[:], m.high[:], m.itcm[:] = self._start[k]
        return m

    def own_overlay(self, i):
        """The overlay beside the usual ones that holds an enemy's code, as (its number,), or (): several lie at the same address, the right
        one names the enemy's sprite. (Where the game's `own` says it, no other overlay has to be there: on a player's PC only the needed files are kept.)"""
        if self.game.own is not None:
            return tuple(self.game.own.get(i, ()))
        make, run = struct.unpack_from("<II", self.arm[1], self.game.table - self.arm[0] + self.game.stride * i)
        if any(at <= make < at + n for at, n, _ in (self.overlays[o] for o in self.game.overlays)):
            return ()
        named = [struct.pack("<I", self.assets[v][0]) for kind, v in self.lists(i) if kind == 2 and self.assets[v][0]]
        out = []
        for o, (at, n, _) in sorted(self.overlays.items()):
            if o not in self.game.overlays and at <= make < at + n and at <= run < at + n:
                d = self.files.read_file(romart.FTC_OVERLAY % o)
                if named and all(c in d for c in named):
                    out.append(o)
        _need(len(out) == 1, "row %d: its code may be in the overlays %s" % (i, out))
        return tuple(out)

    def code(self, at, n, more=()):
        """n bytes at an address of the main program, the overlays that are always there, or `more` overlays."""
        base, arm = self.arm
        if base <= at and at + n <= base + len(arm):
            return arm[at - base:at - base + n]
        for o in tuple(more) + self.game.overlays:
            b, size, _ = self.overlays[o]
            if b <= at < b + size:
                return self.files.read_file(romart.FTC_OVERLAY % o)[at - b:at - b + n]
        raise DsRoomError("0x%08X is in no code read" % at)

    def holds(self, o, at):
        """Does "arm9" or this overlay hold an address?"""
        b, n = (self.arm[0], len(self.arm[1])) if o == "arm9" else self.overlays[o][:2]
        return b <= at < b + n

    def lists(self, i):
        """[(kind, what)] of an enemy's files: 1 a page, 2 a sprite or its joints, 3 a palette's place."""
        arm, base = self.arm[1], self.arm[0]
        at, out = struct.unpack_from("<I", arm, self.game.files - base + 4 * i)[0] - base, []
        while True:
            v, kind = struct.unpack_from("<II", arm, at)
            if 0xFFFFFFFF in (v, kind) or not kind:
                return out
            out.append((kind, v))
            at += 8


    def voice(self, number):
        """The name of the stream or of the sequence (of the first sequence archive) a sound's number plays, None when it is another kind of sound."""
        if not self.game.voices or number & 0x70000000 not in self.game.voices[1:]:
            return None
        if self._sounds is None:
            from . import nds_sseq
            self._sounds = nds_sseq.Sdat(self.files.read_file(self.game.voices[0]))
        if number & 0x70000000 != self.game.voices[1]:
            return self._sounds.effect_name(0, number & 0xFFF)
        names = self._sounds.names("strm")
        return names[number & 0xFFF] if number & 0xFFF < len(names) else None

    def steps(self, path):
        """[[(frame, ticks)]] of a sprite file's animations."""
        if path not in self._steps:
            self._steps[path] = self._opened(path).anims
        return self._steps[path]

    def _opened(self, path):
        return _CodedSprite(self, int(path[1:], 16)) if path.startswith("@") else _Sprite(self.files.read_file(path), path)

    def sprite(self, path, colours):
        """A sprite file as _Sprite, with the pages and the palette list (its address) an enemy has it with."""
        k = path, colours
        if k not in self._sprites:
            self._sprites[k] = s = self._opened(path)
            held, rows = {p for sheet, pages, at in self.game.cast.values() if (sheet, at) == k for p in range(4 * len(pages))}, 256
            for i in range(self.game.ROWS):
                own = self.lists(i)
                if ((3, colours) in own or self.game.common and colours == self.game.common[2] or not any(kind == 3 for kind, _ in own)) and any(kind == 2 and self.assets[v][1] == path for kind, v in own) or path in map(coded_name, self.game.coded.get(i, ())):
                    n = 0
                    for v in [v for kind, v in own if kind == 1]:
                        held.add(n)
                        n += 1 if len(self.files.read_file(self.assets[v][1])) == 0x2000 else 4      # (a large page counts as four)
                    break
            try:
                rows = self.code(colours, 4)[2]
            except DsRoomError:
                pass                                    # (in an overlay of the enemy's own)
            s.frames = [f if all(p[6] in held and p[7] < rows for p in f) else [] for f in s.frames]
        return self._sprites[k]


class _Sprite:
    """A sprite file's frames as gba_art.Sprite has them: [(x, y, ?, ?, w, h, page, palette)] a frame; and its animations [[(frame, ticks)]]."""

    def __init__(self, d, path):
        hd = struct.unpack_from("<11I", d)
        _need(hd[0] == 0xBEEFF00D, "%s: not a sprite file" % path)
        self.frames, self.anims = [], []
        for k in range(hd[9]):
            _, _, n, _, at = struct.unpack_from("<HBBII", d, hd[3] + 12 * k)
            self.frames.append([(q[0], q[1], q[2], q[3], q[4], q[5], q[6], q[8]) for i in range(n) for q in [struct.unpack_from("<hhHHHHBBBB", d, hd[1] + at + 16 * i)]])
        for k in range(hd[10] if hd[5] else 0):
            n, at = struct.unpack_from("<II", d, hd[5] + 8 * k)
            self.anims.append([struct.unpack_from("<HH", d, hd[4] + at + 8 * i) for i in range(n)])


class _CodedSprite:
    """The same of a sprite that stands in the code: counts, then the places of its frames and its animations; every place in it is an address."""

    def __init__(self, rom, at):
        frames, anims, f, a = struct.unpack("<HHII", rom.code(at, 12))
        self.frames, self.anims = [], []
        for k in range(frames):
            _, _, n, _, p = struct.unpack("<HBBII", rom.code(f + 12 * k, 12))
            self.frames.append([(q[0], q[1], q[2], q[3], q[4], q[5], q[6], q[8]) for i in range(n) for q in [struct.unpack("<hhHHHHBBBB", rom.code(p + 16 * i, 16))]])
        for k in range(anims):
            n, p = struct.unpack("<II", rom.code(a + 8 * k, 8))
            self.anims.append([struct.unpack("<HH", rom.code(p + 8 * i, 4)) for i in range(n)])


def coded_name(at):
    return "@0x%08X" % at


# ------------------------------------------------------------------------------------------------ the test room

class Stage:
    """One enemy's code in a flat room, with the same names as castle_room.Stage. An actor in `actors` and `look` is a number: its address, and
    above bit 32 how many were made before it."""

    SCREEN = 256, 192

    def __init__(self, rom, actor, row=None, x=160, player=60, floor=160, player_y=0, variant=0, seed=1, y=None):
        o = self.game.at
        row = actor if row is None else row
        var = variant & 0xFFFF, variant >> 16
        self.rom, self.row, self.floor, self.t = rom, row, floor, 0
        self.mem = m = rom.memory(rom.own_overlay(row))
        self.cpu = c = arm9.ARM9(m)
        g = self.game
        self.block = m.u32(g.block) if g.block else 0
        self.pool = self._at(g.pool)
        self.heap = g.free
        self.events, self.kinds, self.ids, self.lived, self.struck = [], {}, {}, set(), []
        self.current, self.open, self.cage, self.body, self.made = 0, False, None, False, 0
        self.files, self.read, self.power, self.tested, self.shown, self.began = {}, {}, 0, {}, {}, {}
        self.streams = {}                                              # (actors that hurt at single points: where they did in this tick)
        self.unknown = set()                                           # (places looked up in vain: again only when more files are read)
        self.files.update((at, coded_name(at)) for at in g.coded.get(row, ()))
        self.rom_sheet = next((rom.assets[v][1] for k, v in rom.lists(row) if k == 2 and rom.assets[v][1].startswith("so")), None)
        self.slots, self.palettes = {}, {}                             # (picture memory: slot -> its page list, palette rows -> their list)
        nothing = lambda c: c.return_from_call(0)                       # noqa: E731
        c_, answer = g.calls, lambda v: lambda c: c.return_from_call(v)
        hooks = [(at, self._test) for at in c_.get("tests", ())]
        hooks += [(c_["spawn"], self._spawn), (c_["kill"], self._gone), (c_["tile"], self._tile), (c_["pages"], self._pages), (_HURT, self._hurt),
                 (c_["shown"], lambda c: c.return_from_call(c.regs[1])), (c_["colours"], self._palette)]
        for what, f in (("sounds", self._sound), ("load", self._more), ("one", self._one), ("setups", self._sprite), ("clear", self._clear),
                        ("copy", self._copy), ("nothing", nothing), ("busy", answer(1))):
            hooks += [(at, f) for at in c_.get(what, ())]
        if g.spells:
            hooks += [(g.spells["found"], self._found), (g.spells["room"], lambda c: c.return_from_call(self._alloc(c.regs[0]))), (g.spells["file"], self._read_to)]
            hooks += [(at, self._passed) for at in g.spells["drops"]]
            for at, n in g.spells["lists"]:
                m.w32h(at, self._alloc(n))
        for at, f in hooks:
            c.add_pc_hook(at, f)
        c.add_stop(_TRAP)                                              # (for good: every call comes back there)
        self._call(c_["empty"])                                        # (the empty pool)
        sprites = self._at(g.sprites)
        for k in range(0x100):                                         # (the list of free sprites: before, after)
            m.w16h(sprites + 16 * k, k - 1)
            m.w16h(sprites + 16 * k + 2, k + 1 if k < 0xFF else 0xFFFF)
        m.w16h(g.heads, 0)
        m.w16h(g.heads + 2, 0xFFFF)
        m.w32h(self._at(g.seed), (seed * 0x10DCD + 0x1E86EF) & 0xFFFFFFFF)
        room = self._alloc(16)                                         # (the room: 8 screens wide, 2 high, all tiles empty)
        m.load(room, struct.pack("<BBHIII", 8, 2, 0, 0, self._alloc(16), self._alloc(2 * 16 * 8 * 12 * 2)))
        for k in range(4):
            m.w32h(g.layers + 0x70 * k, room)
        if g.layer:
            m.w32h(self._at(g.layer), room)
        for kind, v in rom.lists(row):
            if kind == 2:
                self._load(v)
        self.player, self.weapon = self.pool, self.pool + g.weapons * o.size
        m.w32h(self._at(g.player), self.player)
        if g.partner:
            m.w32h(self._at(g.partner), self.pool + o.size)
        self.move_player(player, player_y)
        rec = self._alloc(12)
        for k, v in enumerate((x, floor - 1 if y is None else y, 0x100, row, var[0], var[1])):
            m.w16h(rec + 2 * k, v & 0xFFFF)
        m.w8h(rec + 4, 0)
        m.w8h(rec + 5, 1)
        m.w8h(rec + 6, row)
        self._call(c_["place"], rec)
        root = next((p for p in (self.pool + o.size * i for i in range(g.enemies, g.actors)) if self._there(p) and p in self.ids), None)
        _need(root, "the enemy was not made")
        self.root = self.ids[root]                                     # (some only put another actor in their place)
        self.kinds[self.root] = row
        # (the game itself has set it on the floor: how far above it are its point, and where its pictures and boxes are drawn from)
        self.above = floor - m.s32(root + o.y) / 4096
        self.feet = self.above - m.s16(root + o.dy)

    # ---------------------------------------------------------------- the engine's services
    def _call(self, at, *args):
        try:
            res = self.cpu.run_call(at, args, ra_trap=_TRAP, max_steps=_STEPS, sp=STACK if not self.cpu._depth else None)
        except arm7.CpuError as e:
            raise DsRoomError("%s at tick %d: %s" % ("actor %#x stopped" % self.kind_of(self.current) if self.current else "it could not be made", self.t, e)) from None
        _need(res.reason == "trap", "the function at %#x did not return" % at)
        return res.r0

    def _at(self, v):
        """A place: an address, or how far into the game's block it is."""
        return v if v >= 0x100000 else self.block + v

    def _there(self, p):
        """Is this actor's place taken? (Portrait of Ruin has no bit for it: what runs it says so.)"""
        return bool(self.mem.u8(p + 0x0C) & 1 if self.game.bit else self.mem.u32(p))

    def _taken(self, first):
        """(number, address) of each actor there is, as `_there` says, one after another: those made on the way are seen when their turn comes."""
        size, main, none = self.game.at.size, self.mem.main, bytes(4)
        off, bit = self.pool & len(main) - 1, self.game.bit
        for i in range(first, self.game.actors):
            k = off + size * i
            if main[k + 0x0C] & 1 if bit else main[k:k + 4] != none:
                yield i, self.pool + size * i

    def _alloc(self, n):
        p, self.heap = self.heap, self.heap + (n + 15 & ~15)
        _need(self.heap <= FREE_END, "the test room ran out of memory")
        return p

    def _load(self, asset):
        """A sprite file as the game has it in memory: its own function makes the numbers in it into addresses. Joints: as they are."""
        ptr, path = self.rom.assets[asset]
        ptr = ptr or self.game.assets + self.game.entry * asset                        # (joints have no place of their own: the list itself holds them)
        if self.mem.u32(ptr) or not path.startswith(("so", "jnt")):
            return
        d = self.rom.files.read_file(path)
        if path.startswith("jnt"):
            self.mem.w32h(ptr, self._file(asset))
            return
        _need(d[:4] == b"\x0D\xF0\xEF\xBE", "%s: not a sprite file" % path)
        at = self._alloc(len(d) + 16)
        self.mem.load(at, d)
        me = self._call(self.game.calls["ready"], at, self._alloc(16) if self.game.returns else 0)
        if self.game.returns:                                   # (Portrait of Ruin's writes its answer where r1 says)
            me = self.mem.u32(self.heap - 16)
        self.mem.w32h(ptr, me)
        self.files[me] = path

    def _file(self, asset):
        if asset in self.read:
            return self.read[asset]
        d = self.rom.files.read_file(self.rom.assets[asset][1])
        self.read[asset] = at = self._alloc(len(d))
        self.mem.load(at, d)
        return at

    def _found(self, c):
        c.return_from_call(next((k for k, v in self.slots.items() if v == c.regs[0]), 0xFFFFFFFF))

    def _passed(self, c):
        c.regs[0] = 0
        c.jump(c.pc + 4)

    def _read_to(self, c):
        self.mem.load(c.regs[1], self.rom.files.read_file(self.rom.assets[c.regs[0]][1]))
        c.return_from_call(1)

    def _path(self, obj):
        """The sprite file whose numbers stand at this address, or None. (What a glyph casts is loaded by another way than an enemy's own.)"""
        if obj not in self.files and self.game.spells and obj and (obj, len(self.read)) not in self.unknown:
            self.unknown.add((obj, len(self.read)))
            for asset, at in self.read.items():
                path = self.rom.assets[asset][1]
                if path.startswith("so") and at <= obj < at + len(self.rom.files.read_file(path)):
                    self.files[obj] = path
        return self.files.get(obj)

    def _more(self, c):
        """Some bring others with them: the files of row r0."""
        lr = c.regs[14]
        for kind, v in self.rom.lists(c.regs[0]) if c.regs[0] < self.game.ROWS else ():
            if kind == 2:
                self._load(v)
        c.regs[14] = lr
        c.return_from_call(1)

    def _one(self, c):
        c.return_from_call(self._file(c.regs[0]) if c.regs[0] < len(self.rom.assets) else 0)

    def _spawn(self, c):
        o = self.game.at
        first, last, run = c.regs[:3]
        m = self.mem
        for i in range(first, last + 1):
            p = self.pool + o.size * i
            if not self._there(p):
                count = self._at(self.game.made)
                n = m.u16(count)
                m.w32h(p, run)
                if self.game.bit:
                    m.w32h(p + 4, 0)
                    m.w8h(p + 0x0C, m.u8(p + 0x0C) | 1)
                m.w16h(p + 0x10, 1)
                m.w16h(p + 0x12, n)
                m.w16h(count, n % 0xFFFF + 1)
                self.made += 1
                self.ids[p] = who = p | self.made << 32
                own = run >= self.game.shared or run in self.game.thrown.get(self.row, ()) or self.game.spells and first == self.game.spells["attacks"]
                if run in self.game.thrown.get(self.row, ()):
                    self.streams[p] = []
                self.kinds[who] = run - 0x02000000 if own else run         # (those below castle_room.EFFECTS are the enemy's own)
                self.events.append((self.t, "spawn", self.kinds[who], self.current, who))
                c.return_from_call(p)
                return
        c.return_from_call(0)

    def _gone(self, c):
        p = self.ids.get(c.regs[0])
        if p and self._there(c.regs[0]):
            self.events.append((self.t, "gone", self.kinds[p], p, p))

    def _clear(self, c):
        self.mem.load(c.regs[0], bytes([c.regs[1] & 0xFF]) * c.regs[2])
        c.return_from_call(c.regs[0])

    def _copy(self, c):
        """The DS's copy hardware, at once: from, to, units, and how both go on."""
        src, dst, ctl = c.regs[1:4]
        size, m = 4 if ctl >> 26 & 1 else 2, self.mem
        n, to, of = ctl & 0x1FFFFF, ctl >> 21 & 3, ctl >> 23 & 3
        if of == 2:
            m.load(dst, m.read_bytes(src, size) * n)
        else:
            _need(of in (0, 3) and to in (0, 3), "a copy that runs backwards")
            m.load(dst, m.read_bytes(src, size * n))
        c.return_from_call(0)

    def _sprite(self, c):
        if not c.regs[1]:                                              # (its file is not loaded here: a puff or a spark)
            p, lr = c.regs[0], c.regs[14]
            c.run_call(self.game.calls["kill"], (p,), ra_trap=_TRAP - 0x10, max_steps=_STEPS)
            c.regs[14] = lr
            c.return_from_call(0)

    def _pages(self, c):
        n = next((k for k, v in self.slots.items() if v == c.regs[0]), len(self.slots))
        self.slots[n] = c.regs[0]
        c.return_from_call(n & 0x3F)

    def _palette(self, c):
        n = next((k for k, v in self.palettes.items() if v == c.regs[0]), 0xB7 + 16 * len(self.palettes))
        self.palettes[n] = c.regs[0]
        c.return_from_call(n)

    def _sound(self, c):
        self.events.append((self.t, "sound", c.regs[0] & (0xFFFFFFFF if self.game.voices else 0xFFFF), self.current, self.current))
        c.return_from_call(0)

    def _tile(self, c):
        x, y = arm9._signed(c.regs[0], 32), arm9._signed(c.regs[1], 32)
        if self.cage:
            solid = abs(x - self.cage[0]) > self.cage[2] or abs(y - self.cage[1]) > self.cage[2]
        else:
            solid = not self.open and (y >= self.floor or x < 0 or x >= 1900)
        c.return_from_call(3 if solid else 0)

    def _hurt(self, c):
        p = c.regs[1]
        who, m = self.ids.get(p, p), self.mem
        self.struck.append((self.t, who))
        self.events.append((self.t, "hurt", (self.kinds.get(who, 0), m.s16(p + 0xA8), m.u32(p + 0xAC)), who, who))
        c.return_from_call(0)

    def kind_of(self, p):
        return self.kinds.get(p, 0)

    def hit_by(self, kind):
        """The actor of this kind that hit the player's body since the last call, or None."""
        hit = next((p for _, p in self.struck if self.kind_of(p) == kind), None)
        self.struck.clear()
        return hit

    def below(self, c):
        """How far below its point an actor asks for a tile."""
        o = self.game.at
        return arm9._signed(c.regs[1], 32) - (self.mem.s32((self.current & 0xFFFFFFFF) + o.y) >> 12) - round(self.above)

    def kill(self, p):
        """(Nothing to do: the player's weapon reaches everything that lets itself be hit.)"""

    def hp(self, p):
        o = self.game.at
        return self.mem.s16((p & 0xFFFFFFFF) + o.hp)

    def weaken(self, row):
        o = self.game.at
        for p in self.actors:
            if p in self.lived and self.mem.u8((p & 0xFFFFFFFF) + o.row) == row:
                self.mem.w16h((p & 0xFFFFFFFF) + o.hp, max(1, self.hp(p) // 2))

    # ---------------------------------------------------------------- the player
    def flood(self, y):
        """Water from this line of the room down."""
        bits, bit, line = self.game.water
        self.mem.w32h(bits, self.mem.u32(bits) | bit)
        self.mem.w16h(line, y & 0xFFFF)

    def move_player(self, x, up=0):
        self.stood = x, up
        o = self.game.at
        self.mem.w32h(self.player + o.x, x << 12)
        self.mem.w32h(self.player + o.y, (self.floor - 1 - up) << 12)

    def _box(self, p, kind, l, t, r, b):
        o = self.game.at
        m = self.mem
        i, at = (p - self.pool) // o.size, self.game.boxes
        m.w8h(p + 0xA7, i)
        m.w8h(p + 0xA6, 1)
        m.w8h(self.game.counts + i, 2)
        x, y = m.s32(p + o.x) >> 12, m.s32(p + o.y) >> 12
        m.w8h(at + 20 * i, kind)
        for k, v in enumerate((x + l, y + t, x + r, y + b)):
            m.w16h(at + 20 * i + 2 + 2 * k, v & 0xFFFF)

    def stand_in(self, body):
        self.body = body
        self.mem.w32h(self.player + 0xCC, _HURT)

    def strike(self, power):
        # (who hits: what was hit remembers the last three by this number and lets none of them hit again at once; 0 stands for "nobody", so it hits nothing)
        self.mem.w8h(self.weapon + 0xA4, WEAPON)
        self.mem.w16h(self.weapon + 0xA8, power)
        self.power = power

    def forced(self, who, number):
        """Plays animation `number` of an actor by the game's own functions, without its code: {step: the boxes it has there}."""
        play, go_on, touch = self.game.force_
        p, o, m, out = who & 0xFFFFFFFF, self.game.at, self.mem, {}
        self._call(play, p, number, 2)
        for _ in range(1200):
            self.tested.clear()
            self.began.clear()
            at = self._anim(p)
            if at[0] != number:
                break
            for i, _ in self._taken(0):                            # (what the last step's box was goes, as at the start of a tick)
                m.w8h(self.game.boxes + 20 * i, 0)
                m.w8h(self.game.boxes + 20 * i + 10, 0)
            self._call(touch, p, 0)
            boxes = [b for b, _ in self.tested.get(who, ())] or self._boxes(p)
            out.setdefault(at[1], boxes)
            self._call(go_on, p)
            if m.u16(p + o.play) & 1:
                break
        return out

    def _open_chest(self):
        """An enemy that waits as a chest until the player stands at it and presses Up: he goes there, opens it, and goes back to where he was."""
        place, bit, rows = self.game.chests
        if self.row not in rows or not CHEST[0] <= self.t <= CHEST[1]:
            return
        x, up = self.stood
        me = self.root & 0xFFFFFFFF
        if self.t < CHEST[1]:
            self.move_player(self.mem.s32(me + self.game.at.x) >> 12)
            self.stood = x, up
        else:
            self.move_player(x, up)
        self.mem.w16h(place, bit if CHEST[0] + 2 <= self.t < CHEST[1] else 0)

    def tick(self):
        if self.game.chests:
            self._open_chest()
        self.tested.clear()
        self.shown.clear()
        self.began.clear()
        for v in self.streams.values():
            v.clear()
        o = self.game.at
        m, at = self.mem, self.game.boxes
        for i, _ in self._taken(0):
            m.w8h(at + 20 * i, 0)
            m.w8h(at + 20 * i + 10, 0)
        if self.body:
            self._box(self.player, 2, -_BODY[0], -_BODY[1], _BODY[0], 0)
        m.w8h(self.weapon + 0xA6, 0)
        if self.power:
            m.load(self.weapon + o.x, m.read_bytes(self.player + o.x, 8))
            self._box(self.weapon, 1, -400, -400, 400, 400)
            m.w32h(self.weapon + 0xAC, 1)
            self.power = 0
        for _, p in self._taken(0):
            f = m.u32(p)
            if f:
                self.current = self.ids.get(p, p)
                self.began[self.current] = self._point(p)
                self.cpu.regs[4] = p                   # (the game's loop has the actor there, and two of its functions count on it)
                self._call(f, p)
        if self.game.frames:
            m.w32h(self._at(self.game.frames), self.t + 1)
        self.t += 1

    @property
    def actors(self):
        return [self.ids[p] for _, p in self._taken(self.game.enemies) if p in self.ids]

    def _boxes(self, p):
        """An actor's boxes as they stand now, from its point, looking left."""
        o, m, out = self.game.at, self.mem, []
        if not m.u8(p + 0xA6) & 1:
            return out
        right = bool(m.u32(p + o.bits) & 0x80)
        x, y = _pixel(m.s32(p + o.x)) + m.s16(p + o.dx) * (-1 if right else 1), _pixel(m.s32(p + o.y)) + m.s16(p + o.dy)
        for k in range(2):
            b = self.game.boxes + 20 * ((p - self.pool) // o.size) + 10 * k
            kind = m.u8(b)
            l, t, r, d = (m.s16(b + 2 + 2 * n) for n in range(4))
            if kind and r > l and d > t:
                l, r = (x - r, x - l) if right else (l - x, r - x)
                out.append(dict(x=l, y=t - y, w=r - l, h=d - t, hits=bool(kind & 1) and m.s16(p + 0xA8) > 0, hittable=bool(kind & 2),
                                kind=m.u32(p + 0xAC), power=m.s16(p + 0xA8)))
        return out

    def _point(self, p):
        o, m = self.game.at, self.mem
        return _pixel(m.s32(p + o.x)), _pixel(m.s32(p + o.y))

    def _drawn(self, ident, box, at):
        """A box that was tested with the actor's point at `at`, from the point its picture is drawn at. Some code moves the point for the time of its tick only
        (the Bone Scimitar's stands 19 pixels lower while it sets its blade's box): how far it was off the way from where the tick began to where it ended."""
        p = ident & 0xFFFFFFFF
        end, off = self._point(p), []
        for k, v in enumerate(at):
            low, high = sorted((self.began.get(ident, end)[k], end[k]))
            off.append(v - high if v > high else v - low if v < low else 0)
        if not any(off):
            return box
        right = bool(self.mem.u32(p + self.game.at.bits) & 0x80)
        return dict(box, x=box["x"] + (-off[0] if right else off[0]), y=box["y"] + off[1])

    def _anim(self, p):
        """(animation, step) an actor is at, or (None, its picture)."""
        o, m = self.game.at, self.mem
        slot = m.s16(p + o.sprite)
        path = self._path(m.u32(self._at(self.game.sprites) + 16 * slot + 12)) if 0 <= slot < 0x100 else None
        at, step, n = m.s16(p + o.anim), m.s16(p + o.step), m.u16(p + o.frame)
        # (some code sets a picture by hand while its last animation still stands there: the Werewolf's leap)
        steps = self.rom.steps(path)[at:at + 1] if path and m.u32(p + o.anims) and at >= 0 else None
        return (at, step) if steps and (not 0 <= step < len(steps[0]) or steps[0][step][0] == n) else (None, n)

    def _test(self, c):
        """The game asks whom an actor touches: its boxes are what they are now. It may ask several times a tick, with others each time (a picture of more
        than two boxes; a blade's box its code sets), and at the end of the tick only the last ones stand there."""
        p = c.regs[1]
        if p in self.ids:
            at = self._point(p)
            found = self._boxes(p)
            if not found and p in self.streams:                  # (a stream hurts at single points, one a piece: no box has a size)
                b = self.game.boxes + 20 * ((p - self.pool) // self.game.at.size)
                if self.mem.u8(p + 0xA6) & 1 and self.mem.u8(b) & 1:
                    self.streams[p].append((self.mem.s16(b + 2), self.mem.s16(b + 4), self.mem.s16(p + 0xA8), self.mem.u32(p + 0xAC)))
            self.tested.setdefault(self.ids[p], []).extend((b, at) for b in found)
            self.shown[self.ids[p]] = self._anim(p)

    def look(self):
        o = self.game.at
        m, out = self.mem, []
        for ident in self.actors:
            p = ident & 0xFFFFFFFF
            f, sprite = m.u32(p + o.bits), m.s16(p + o.sprite)
            right = bool(f & 0x80)
            dx, dy = m.s16(p + o.dx) * (-1 if right else 1), m.s16(p + o.dy)          # (its pictures and boxes are drawn this far off its point)
            anim, frame = self._anim(p), m.u16(p + o.frame)
            boxes = []
            for b, at in self.tested.get(ident, ()):
                b = self._drawn(ident, b, at)
                if b not in boxes:
                    boxes.append(b)
            boxes += [b for b in self._boxes(p) if not any((b["hits"], b["hittable"]) == (q["hits"], q["hittable"]) for q in boxes)]
            obj = m.u32(self._at(self.game.sprites) + 16 * sprite + 12) if 0 <= sprite < 0x100 else 0
            path, hp = self._path(obj), self.hp(ident)
            if hp > 0 and m.u8(p + o.row) == self.row:
                self.lived.add(ident)
            lived, colour = ident in self.lived, m.s16(p + o.colour) + m.s16(p + o.more)
            first = max((n for n in self.palettes if n <= colour < n + 16), default=None)
            # (a cloud of ink, a glow: its own pictures in the colours all share, which are always there)
            common = self.game.common if first is None and self.game.common and 0 <= colour - self.game.common[0] < self.game.common[1] else None
            scale = tuple(m.s32(p + self.game.size_ + k) / 4096 for k in (0, 4)) if self.game.size_ and f & 8 else (1.0, 1.0)
            out.append(dict(actor=self.kinds[ident], at=ident, x=m.s32(p + o.x) / 4096 + dx, y=m.s32(p + o.y) / 4096 + dy, part=frame, sheet=path == self.rom_sheet and path is not None,
                            mirrored=right, flipped=bool(f & 0x100), scale=scale, state=(m.u8(p + 0xD), m.u8(p + 0xE)), turn=(not self.game.turns or f & self.game.turns) and m.u16(p + o.angle) or None, depth=m.s32(p + o.z),
                            anim=None if anim[0] is None else (m.s16(p + o.anim), not m.u16(p + o.play) & 2, m.s16(p + o.step)),
                            hidden=not m.u32(p + 4) or bool(f & self.game.unseen), draw=m.u32(p + 4), row=self.row if lived else None, dead=lived and (hp <= 0 or m.u16(p + o.beaten) & 1 == 1),
                            boxes=boxes, boxed=self.shown.get(ident), sprite=path, gfx=1, colours=(common[2] + BASE, colour - common[0]) if common else None if first is None else (self.palettes[first] + BASE, colour - first)))
        return out


def _pixel(v):
    """A place in whole pixels as the game rounds it (towards 0)."""
    return (v + ((v >> 11 & 0xFFFFFFFF) >> 20)) >> 12
