"""Many small made-up saves, each sent through a random row of the ways a player can take, and everything the player owns compared
after every step. No game is started and no save of the player's is read.

A case: a few made-up mods (items of every kind, characters, levels 12 to 99, enemies), one or two PCs that number them
differently and know all or some of them, and a save in the old or in OpenHoD's format. Then up to STEPS of: a start of OpenHoD or
of the old game with some mods off, some play, seats swapped in the old game, "To stock" and "To OpenHoD", a backup and an import
from it, a level editor Play that is put back, a .hodsave to another PC and on from there.
After each step the save is read by UUID (a save in the old format: converted in a copy first, as the next start would) and
compared with what the player has (`own`), which only the steps that play change. A difference is allowed only when a rule of RULES
names it; each rule says why, and how often it was used is printed.

  .venv/Scripts/python.exe -I tools/modloader/test_save_ways.py                 the short run (the suite's)
  .venv/Scripts/python.exe -I tools/modloader/test_save_ways.py --cases 5000    longer
      --only STEP   only the rows of steps in ROWS that have this one, such as taken_over
      --seed N      another row of cases       --case N     that case alone, with its steps printed
      --exe PATH    the fork's test_items_save.exe: every start of OpenHoD goes through the game's own load and write (default: the
                    newest one built, test_modswap.built_exe; with none that part is left out and said so)
"""
import argparse
import collections
import copy
import json
import os
import random
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import traceback
import types
import uuid
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from hodlib import (charmodules, charsave, charseats, identity, itemslots, modstores, savebackups, saveconvert as sc,  # noqa: E402
                    saveparts, saveremap as sr)
from modloader import hodmods, modloader as ml  # noqa: E402

XUID = "B13EBABEBABEBABE"
STEPS = 6
CASES = 120
SEATS = charsave.SEATS
OFFICIALS = {3: "subweapon", 6: "glyph", 8: "spirit", 9: "beast", 1: None, 2: None, 7: None}   # (character id: the mastery kind it has here)
FIELDS = ("cleared", "high_score", "best_time")
ROOMY = {k for k in itemslots.KINDS if itemslots.stock_range(k) - itemslots.KINDS[k].official > 20}   # (always a free number for one more)
START = 1767225600   # (the made-up clock: 1 Jan 2026)

RULES = {
    "unnamed-seat": "rows at a seat that nobody was ever named for: the old route files them under a new made-up name, all of them there",
    "bgm-of-33-up": "the old game keeps no music choice for a level from 33 on: one that comes to such a number there loses it (or "
                    "has the one before again, kept aside for OpenHoD)",
    "own-weapon-not-held": "B-tools-convert-own-weapon-not-held: no record says which rows a host character's own weapons are; the one "
                           "it holds is found, another is not; the old game's own start doesn't move it to another number",
    "old-game-number-taken": "a start of the old game with a mod's thing it doesn't know, whose number another one has here: the old route's "
                             "remap has no place for a level, an enemy or one of the kinds with five numbers in all (its backup has the save as it was)",
    "older-hodsave": "a .hodsave of tools that left out the records of levels from 33 on",
    "replaced-save's-character": "a character the imported save has nothing of, that a replaced save had without a seat: its files are "
                                 "the mods', beside every save of the profile (nothing of the player's is gone)",
}
used = collections.Counter()


# ------------------------------------------------------------------ the clock: every step is an hour after the one before
class Clock:
    now = START

    def __init__(self):
        import datetime as dt
        clock = self

        class Date(dt.datetime):
            @classmethod
            def now(cls, tz=None):
                return cls.fromtimestamp(clock.now)
        self.date = types.SimpleNamespace(datetime=Date)

    def tick(self, *roots):
        """The files a step wrote get the step's time, and an hour goes by."""
        for root in roots:
            for here, _d, files in os.walk(root):
                for f in files:
                    p = os.path.join(here, f)
                    if os.path.getmtime(p) > START + 200 * 86400:   # (a real time: written just now)
                        os.utime(p, (self.now, self.now))
        self.now += 3600


CLOCK = Clock()


# ------------------------------------------------------------------ the mods
ROWS = (("to_stock", "renumber", "cut_off_old", "old_start"), ("to_stock", "new_level", "cut_off_old", "old_start"),
        ("to_stock", "old_start", "off", "other_old_pc", "old_start", "start"), ("to_stock", "off", "backup", "old_start", "restore", "old_start"),
        ("start", "cut_off_stock", "renumber", "start", "to_stock", "old_start"), ("start", "cut_off_stock", "new_level", "start", "to_stock", "start"),
        ("taken_over", "renumber", "start"), ("old_start", "fresh_numbers", "taken_over", "start"), ("fresh_numbers", "taken_over", "exe_again", "start"),
        ("to_stock", "fresh_numbers", "taken_over", "to_stock", "old_start"), ("old_start", "taken_over", "exe_again", "start"), ("to_stock", "taken_over", "exe_again", "to_stock", "old_start"),
        ("to_stock", "old_start", "taken_over", "exe_again", "other_pc", "start"), ("old_start", "taken_over", "new_level", "to_stock", "old_start"), ("old_start", "renumber", "taken_over", "start"), ("to_stock", "renumber", "taken_over", "to_stock", "old_start"),
        ("old_start", "clear", "old_start", "start"), ("old_start", "clear", "start"), ("to_stock", "off", "start", "clear", "to_stock", "start"), ("start", "clear", "to_stock", "old_start"),
        ("to_stock", "clear", "start"), ("start", "to_stock", "old_start", "clear", "start"),
        ("to_stock", "old_start", "taken_over", "start"), ("to_stock", "taken_over", "other_pc", "start"), ("to_stock", "off", "taken_over", "backup", "start", "restore"))


class PowerCut(BaseException):
    """Nothing after it runs, no undoing either."""


Item = collections.namedtuple("Item", "uuid kind mod host")


class World:
    def __init__(self, rng):
        def u():
            return str(uuid.UUID(int=rng.getrandbits(128), version=4))
        self.items, self.chars, self.levels, self.enemies, self.mods, self.char_kind = {}, {}, [], [], [], {}
        kinds = list(sr.MASTERY_KINDS) * 2 + ["weapon", "armor", "soul", "spell", "consumable", "special", "martial", "darkmagic"]
        for _m in range(rng.randint(1, 4)):
            m = u()
            self.mods.append(m)
            for _i in range(rng.randint(0, 5)):
                i = u()
                self.items[i] = Item(i, rng.choice(kinds), m, None)
            for _c in range(rng.choice((0, 0, 1, 1, 2, 3))):
                c = u()
                self.chars[c] = m
                self.char_kind[c] = rng.choice(sr.MASTERY_KINDS + (None,))
                if rng.random() < .25:   # (a host character: its own weapon rows)
                    for k in range(rng.randint(1, 2)):
                        i = identity.host_item(c, k)
                        self.items[i] = Item(i, "weapon", m, (c, k))
        self.levels = [u() for _ in range(rng.randint(0, 5))]
        self.enemies = [u() for _ in range(rng.randint(0, 3))]


def item_id(kind, index):
    return itemslots.value(kind, index, "id")


class PC:
    """One install of the tools and its game: what it knows, its numbers, its save."""

    def __init__(self, tmp, name, world, rng, knows):
        self.name, self.world, self.dir = name, world, os.path.join(tmp, name)
        self.root, self.data = os.path.join(self.dir, "content"), os.path.join(self.dir, "loader_data")
        self.exe = os.path.join(self.dir, "game", "harmonyrecomp.exe")
        self.save = os.path.join(self.root, XUID, ml.TITLE_ID, "00000001", "dchd_savedata", "savedata.dat")
        for d in (os.path.dirname(self.save), self.data, os.path.dirname(self.exe)):
            os.makedirs(d)
        self.knows, self.reg, self.hosts = set(knows), {}, {}
        self.roster = rng.random() < .7   # (the old game's own list of seats: older versions of it wrote none)
        self.bench = {}
        self.fork = True   # (the game the tools are set to: OpenHoD, else the old one)
        taken = {k: set(itemslots.LEGACY[k]) | itemslots.RESERVED.get(k, set()) for k in itemslots.KINDS}
        for it in sorted(world.items.values()):
            if it.host and it.host[1] == 0:
                self.hosts[it.uuid] = n = next(n for n in range(150 + rng.randint(0, 40), 400) if not {n, n + 1} & taken["weapon"])
                self.hosts[identity.host_item(it.host[0], 1)] = n + 1
                taken["weapon"] |= {n, n + 1}
        self.hosts = {u: n for u, n in self.hosts.items() if u in world.items}
        for it in sorted(world.items.values(), key=lambda i: rng.random()):
            if it.host or it.mod not in self.knows:
                continue
            first = itemslots.KINDS[it.kind].official
            free = [n for n in range(first, min(first + 12, itemslots.stock_range(it.kind))) if n not in taken[it.kind]]
            if not free:   # (the game's place for the kind is full: an extension number, as the loader gives one)
                free = [n for n in range(itemslots.stock_range(it.kind), itemslots.stock_range(it.kind) + 20) if n not in taken[it.kind]]
            n = rng.choice(free)
            taken[it.kind].add(n)
            self.reg.setdefault(it.kind, {})[it.uuid] = n
        self.other = {"chapter": dict(zip(world.levels, rng.sample(range(12, 33), len(world.levels)) if rng.random() < .3 else rng.sample(range(12, 100), len(world.levels)))),
                      "enemy_record": dict(zip(world.enemies, rng.sample(range(130, 256), 3)))}
        itemslots.save_registry(os.path.join(self.data, itemslots.REGISTRY_FILE), self.reg)
        self.record()
        self.mods = hodmods.Mods(os.path.join(self.dir, "none"), self.data, lambda n, d: d, lambda n, v: None, lambda c: None, None, ml.save_folders)
        self.cfg = {"exe": self.exe, "content_root": self.root}

    def record(self):
        """The tools' own files of numbers and of what belongs to which mod."""
        itemslots.save_registry(os.path.join(self.data, itemslots.REGISTRY_FILE), self.reg)

        def fn(c):
            c.other["numbers"] = copy.deepcopy(self.other)
            for u, m in self.world.chars.items():
                if m in self.knows:
                    c.see(m, "mod", "mod")
                    c.see(u, "character", "somebody", owner=m)
        identity.Catalog.update(os.path.join(self.data, "identity.json"), fn)

    def numbers(self):
        """{item uuid: global id} of every item this PC has a number for."""
        out = {u: item_id(k, n) for k, by in self.reg.items() for u, n in by.items()}
        out.update({u: item_id("weapon", n) for u, n in self.hosts.items() if self.world.items[u].mod in self.knows})
        return out

    def use(self):
        ml.DATA, ml.HODMODS = self.data, self.mods
        ml.config = lambda: self.cfg
        ml.packages = lambda cfg: []
        ml.game_running = lambda: False
        ml.forkstamp.is_fork = lambda exe, *a: self.fork

    def read(self):
        with open(self.save, "rb") as f:
            return f.read()

    def write(self, b):
        with open(self.save, "wb") as f:
            f.write(b)

    def openhod(self):
        return os.path.getsize(self.save) > sc.STOCK_SIZE

    # ---- the starts, in the Mod Loader's order (test_convert_start.py checks that this is it)
    def start_openhod(self, on):
        self.use()
        nums = self.numbers()
        self.mods.start_seats = charmodules.SeatlessSeats()
        self.mods.start_on = set(on)
        self.mods.start_item_decls = {"items": [{"uuid": u, "id": n} for u, n in nums.items() if self.world.items[u].mod in on]}
        ml.write_fork_identity(self.exe, [])
        notes = ml.convert_stock_saves(self.cfg, self.exe, pk=[])
        notes += ml.remap_saves(self.cfg, [])
        return notes + ml.convert_stock_saves(self.cfg, self.exe)

    def start_old(self, seats, bench):
        self.use()
        s = charseats.Seats()
        s.at = dict(seats)
        s.bench = {u: 17 + n for n, u in enumerate(bench)}
        s.owner = {u: self.world.chars[u] for u in [*seats, *bench]}
        self.mods.start_seats = s
        got = {}
        notes = ml.remap_saves(self.cfg, [], got)
        self.bench = {u: got.get(XUID, {}).get("rows", {}).get(u, bytes(charsave.ROW_SIZE)) for u in bench}
        return notes


# ------------------------------------------------------------------ what a player has
def blank_stock():
    b = bytearray(sc.STOCK_SIZE)
    for n in range(1, sr.CHAPTERS + 1):
        for h in (0, 1):
            struct.pack_into(">i", b, sr.HIGH_SCORE + 8 * (n - 1) + 4 * h, -1)
            struct.pack_into(">i", b, sr.BEST_TIME + 8 * (n - 1) + 4 * h, 600000)
    return b


def common(stock):
    """The block with everything 0 that is a mod's, or says where one's things are: what is left is the game's own and has to stay byte
    for byte."""
    b = bytearray(stock)
    for n in range(sr.INVENTORY_SIZE):
        ki = itemslots.index_of_id(n)
        if ki and ki[1] >= itemslots.KINDS[ki[0]].official:
            b[sr.INVENTORY + n] = 0
    for c in range(1, 17):
        rows = bytes(charsave.ROW_SIZE) if c in SEATS else bare(charsave.read_rows(b, c), OFFICIALS.get(c))
        charsave.write_rows(b, c, rows)
    for n in range(12, sr.CHAPTERS + 1):
        for at, size in ((sr.HIGH_SCORE, 8), (sr.BEST_TIME, 8), (sr.MUSIC, 12), (sr.MUSIC_SET, 3), (sr.CLEARED, 2)):
            b[at + size * (n - 1):at + size * n] = bytes(size)
    for n in range(sr.RECORDS):
        if not sc.official_enemy(n):
            struct.pack_into(">I", b, sr.KILLS + 4 * n, 0)
    b[sr.LAST_CHAPTER] = b[charsave.SELECTED] = 0
    return bytes(b)


def bare(rows, kind):
    """A character's row bytes without what is a mod's in them: worn items and the mastery of indexes past the game's own."""
    b = bytearray(rows)
    for s in range(15):
        w = struct.unpack_from(">I", b, 4 * s)[0]
        ki = itemslots.index_of_id(w) if w else None
        if ki and ki[1] >= itemslots.KINDS[ki[0]].official or s < 2 and w == sc.BARE_HAND:
            struct.pack_into(">I", b, 4 * s, 0)
    first = itemslots.KINDS[kind].official if kind else 0
    b[sc.ROW_MASTERY + 4 * first:sc.ROW_MASTERY + 200] = bytes(200 - 4 * first)
    return bytes(b)


def own_of(data, world):
    """{what: value} of an OpenHoD save, by UUID, as the game takes it: a chunk's entry, else the block's byte at OHMT's number."""
    p = saveparts.Parts(data)
    own = {("block",): common(p.stock)}
    ids = {n: u for n, u in p.numbered("item")}
    seen = {}
    for e in p.of(sc.OHIT):
        seen[e["item"]] = e["byte"]
        for c, pts in e["mastery"]:
            own["mastery", c, e["item"]] = pts
    for n, u in ids.items():
        if n < sr.INVENTORY_SIZE and p.stock[sr.INVENTORY + n]:
            seen.setdefault(u, p.stock[sr.INVENTORY + n])
    own.update({("copies", u): b for u, b in seen.items() if b})
    for n in range(sr.INVENTORY_SIZE):   # (a number with something at it that nobody is named for)
        ki = itemslots.index_of_id(n)
        if p.stock[sr.INVENTORY + n] and ki and ki[1] >= itemslots.KINDS[ki[0]].official and n not in ids:
            own["nobody's", n] = p.stock[sr.INVENTORY + n]
    for c in range(1, 17):
        for s in range(15):
            w = struct.unpack_from(">I", p.stock, sr.EQUIP + 60 * (c - 1) + 4 * s)[0]
            if w in ids and c not in SEATS:
                own["worn", sc.official_uuid("character", c), s] = ids[w]
    for e in p.of(sc.OHEQ):
        own.setdefault(("worn", e["char"], struct.unpack_from(">H", e["slot"])[0]), e["item"])
    for c, e in {**{sc_seat(p, s): {"rows": r} for s, r in p.seat_rows().items()}, **{e["char"]: e for e in p.of(sc.OHCR)}}.items():
        rows = e["rows"]
        for k in [k for k in own if k[0] == "mastery" and k[1] == c]:
            del own[k]
        own.update({("mastery", c, i): pts for i, pts in e.get("mastery", ())})
        for s in range(15):
            w = struct.unpack_from(">I", rows, 4 * s)[0]
            if w in ids:
                own["worn", c, s] = ids[w]
            elif w and itemslots.index_of_id(w) and itemslots.index_of_id(w)[1] >= itemslots.KINDS[itemslots.index_of_id(w)[0]].official:
                own["nobody's", c, s] = w
        own.update({("worn", c, s): i for s, i in e.get("equips", ())})
        rows = bare(rows, world.char_kind.get(c))
        if any(rows):
            own["row", c] = rows
    for tag, _v, _f, d, es in p.chunks:
        if tag == sc.CHUU:
            for r in sc.decode_chuu(d):
                own.update(level(r["uuid"], r, (r["bgm"], r["bgm_flags"])))
        elif es is None and tag != sc.OHMT:
            if tag != b"OHRN":   # (nothing of the player's: the save's old record was read)
                own["chunk", tag] = d
    entries = {r["uuid"] for t, _v, _f, d, _es in p.chunks if t == sc.CHUU for r in sc.decode_chuu(d)}
    for n, u in p.numbered("chapter"):   # (as the game takes them: chapters.cpp OnFinished)
        if u not in entries and 12 <= n < 33:
            own.update(level(u, *sc.stock_record(p.stock, n)))
    kills = {n: u for n, u in p.numbered("enemy") if n < sr.RECORDS}
    for n, u in kills.items():
        k = struct.unpack_from(">I", p.stock, sr.KILLS + 4 * n)[0]
        if k:
            own["kills", u] = k
    own.update({("kills", e["enemy"]): e["kills"] for e in p.of(sc.OHEN) if e["enemy"] not in saveparts.official("enemy") and e["kills"]})
    return own


def sc_seat(p, seat):
    return next((u for n, u in p.numbered("character") if n == seat), saveparts.seat_uuid(seat))


def level(u, rec, bgm=((0, 0, 0), (0, 0, 0))):
    out = {}
    for h in (0, 1):
        for f, none in zip(FIELDS, (0, sc.NO_SCORE, sc.NO_TIME)):
            if rec[f][h] != none:
                out["level", u, f, h] = rec[f][h]
    if any(bgm[0]) or any(bgm[1]):
        out["level", u, "music", 0] = (tuple(bgm[0]), tuple(bgm[1]))
    return out


def official_item(n):
    """An item number that is the game's own (or no item's)."""
    ki = itemslots.index_of_id(n)
    return not ki or ki[1] < itemslots.KINDS[ki[0]].official


def record_none():
    return {"cleared": [0, 0], "high_score": [sc.NO_SCORE] * 2, "best_time": [sc.NO_TIME] * 2}


def record(own, u):
    """(record, music) of a level in `own`."""
    none = dict(zip(FIELDS, (0, sc.NO_SCORE, sc.NO_TIME)))
    return {f: [own.get(("level", u, f, h), none[f]) for h in (0, 1)] for f in FIELDS}, own.get(("level", u, "music", 0), ((0, 0, 0), (0, 0, 0)))


# ------------------------------------------------------------------ a save made up
def made_up(world, rng, seated):
    """What a player has: `own`. seated: the characters with progress."""
    own = {}
    b = bytearray(rng.getrandbits(8) for _ in range(sc.STOCK_SIZE))
    b[sr.EQUIP:sr.EQUIP + 960] = bytes(960)
    for n in range(sr.INVENTORY_SIZE):
        b[sr.INVENTORY + n] = rng.choice((0, 0x11, 0x13, 0x23, 0x93, 1))
    for c in OFFICIALS:
        for s in rng.sample(range(2, 15), 4):
            kind = rng.choice(("weapon", "armor", "soul", "consumable"))
            struct.pack_into(">I", b, sr.EQUIP + 60 * (c - 1) + 4 * s, item_id(kind, rng.randrange(1, itemslots.KINDS[kind].official)))
    own["block",] = common(b)
    items = sorted(world.items)
    for u in items:
        if rng.random() < .85:
            own["copies", u] = rng.randint(1, 9) << 4 | 3 if rng.random() < .9 else 1   # (1: seen, none left)
    have = [u for u in items if own.get(("copies", u), 0) >> 4]
    for c in list(OFFICIALS) + sorted(seated):
        cu = sc.official_uuid("character", c) if c in OFFICIALS else c
        kind = OFFICIALS[c] if c in OFFICIALS else world.char_kind[c]
        if c not in OFFICIALS:
            rows = bytearray(rng.randrange(1, 256) for _ in range(charsave.ROW_SIZE))
            rows[:60] = bytes(60)
            for s in rng.sample(range(2, 15), 3):
                struct.pack_into(">I", rows, 4 * s, item_id("armor", rng.randrange(1, 200)))
            struct.pack_into(">I", rows, sc.ROW_PLAY_TIME, rng.randrange(60, 360000))
            own["row", cu] = bare(rows, kind)
        mine = [u for u in have if world.items[u].kind == kind]
        for u in mine:
            if rng.random() < .8:
                own["mastery", cu, u] = rng.randrange(1, 5000)
        # (a character that has mastery of a kind wears one of it, as in the game: its place for them is never empty)
        wear = ([rng.choice(mine)] if mine else []) + [u for u in rng.sample(have, min(3, len(have))) if can_wear(world, cu, kind, u)]
        slots = rng.sample(range(2, 15), len(wear))
        for u, s in zip(wear, slots):
            own["worn", cu, s] = u
            at = ("block",) if c in OFFICIALS else ("row", cu)   # (nothing of the game's own in that slot)
            was = bytearray(own[at])
            struct.pack_into(">I", was, 4 * s + (sr.EQUIP + 60 * (c - 1) if c in OFFICIALS else 0), 0)
            own[at] = bytes(was)
        for k in (0, 1):   # (a host character holds its own weapon)
            u = identity.host_item(cu, k)
            if u in world.items and (k == 0 or rng.random() < .5):
                own["copies", u] = 0x13
                own["worn", cu, k] = u
    for u in world.levels:
        if rng.random() < .8:
            rec = {"cleared": [rng.randint(0, 1), rng.randint(0, 1)], "high_score": [rng.choice((-1, rng.randrange(1, 99999))) for _ in range(2)],
                   "best_time": [rng.choice((600000, rng.randrange(1, 599999))) for _ in range(2)]}
            own.update(level(u, rec, ((rng.randrange(1, 99), 0, 5), (1, 0, 1)) if rng.random() < .4 else ((0, 0, 0), (0, 0, 0))))
    for u in world.enemies:
        own["kills", u] = rng.randrange(1, 999)
    return own


def can_wear(world, cu, kind, u):
    it = world.items[u]
    if it.host:   # (in its character's own hands only, below)
        return False
    return it.kind not in sr.MASTERY_KINDS or it.kind == kind


def put_rows(own, cu, ids, base):
    """A character's 290 bytes in the numbers `ids` {item uuid: id}."""
    rows = bytearray(base)
    for k, v in own.items():
        if k[0] == "worn" and k[1] == cu and v in ids:
            struct.pack_into(">I", rows, 4 * k[2], ids[v])
        elif k[0] == "mastery" and k[1] == cu and k[2] in ids:
            ki = itemslots.index_of_id(ids[k[2]])
            if ki[1] < sr.MASTERY_SLOTS:
                struct.pack_into(">I", rows, sc.ROW_MASTERY + 4 * ki[1], v)
    return bytes(rows)


def stock_from(own, pc, seats):
    """Writes `own` as a save of the old game in this PC's numbers, with its records beside it. seats: {character: seat}."""
    ids = {u: n for u, n in pc.numbers().items() if n < sr.INVENTORY_SIZE}
    b = bytearray(own["block",])
    for u, n in ids.items():
        b[sr.INVENTORY + n] = own.get(("copies", u), 0)
    for c in OFFICIALS:
        charsave.write_rows(b, c, put_rows(own, sc.official_uuid("character", c), ids, charsave.read_rows(b, c)))
    for u, s in seats.items():
        charsave.write_rows(b, s, put_rows(own, u, ids, own["row", u]))
    beside = {}
    for n in range(12, 33):
        set_level(b, n, *record({}, ""))
    for u, n in pc.other["chapter"].items():
        rec, bgm = record(own, u)
        if n < 33:
            set_level(b, n, rec, bgm)
        else:
            beside[n] = rec
            own.pop(("level", u, "music", 0), None)   # (the old game has no place for it)
    for u, n in pc.other["enemy_record"].items():
        struct.pack_into(">I", b, sr.KILLS + 4 * n, own.get(("kills", u), 0))
    pc.write(b)
    path = sc.paths(pc.root, XUID)[1]
    if any(not sc.is_default(r) for r in beside.values()):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(sc.chapters_json_text(XUID, beside))
    numbers = {**copy.deepcopy(pc.other), **{k: {u: n for u, n in by.items() if n < itemslots.stock_range(k)} for k, by in pc.reg.items()},
               "character": dict(seats)}
    sr.write_snapshot(sc.numbers_path(pc.root, XUID), numbers, sr.sha256(bytes(b)))


def set_level(b, n, rec, bgm):
    struct.pack_into(">2i", b, sr.HIGH_SCORE + 8 * (n - 1), *rec["high_score"])
    struct.pack_into(">2i", b, sr.BEST_TIME + 8 * (n - 1), *rec["best_time"])
    struct.pack_into(">3I", b, sr.MUSIC + 12 * (n - 1), *bgm[0])
    b[sr.MUSIC_SET + 3 * (n - 1):sr.MUSIC_SET + 3 * n] = bytes(bgm[1])
    b[sr.CLEARED + 2 * (n - 1):sr.CLEARED + 2 * n] = bytes(rec["cleared"])


def openhod_from(own, pc, extra=()):
    """`own` as an OpenHoD save in this PC's numbers: what has none here only in the chunks."""
    ids = pc.numbers()
    world = pc.world
    b = bytearray(own["block",])
    officials = {sc.official_uuid("character", c): c for c in OFFICIALS}
    ohit, oheq, ohcr = b"", [], []
    for u in sorted({k[1] for k in own if k[0] == "copies"} | {k[2] for k in own if k[0] == "mastery" and k[1] in officials}):
        ohit += sc.encode_ohit_entry(u, own.get(("copies", u), 0), sorted((k[1], v) for k, v in own.items() if k[0] == "mastery" and k[2] == u and k[1] in officials))
        if ids.get(u, 1 << 30) < sr.INVENTORY_SIZE:
            b[sr.INVENTORY + ids[u]] = own.get(("copies", u), 0)
    for k, u in own.items():
        if k[0] == "worn" and k[1] in officials:
            if ids.get(u, 1 << 30) < sr.INVENTORY_SIZE:
                struct.pack_into(">I", b, sr.EQUIP + 60 * (officials[k[1]] - 1) + 4 * k[2], ids[u])
            else:
                oheq.append({"char": k[1], "slot": k[2], "item": u})
    for c in sorted(k[1] for k in own if k[0] == "row"):
        ohcr.append({"char": c, "version": 1, "rows": own["row", c], "equips": sorted((k[2], u) for k, u in own.items() if k[0] == "worn" and k[1] == c),
                     "mastery": sorted((k[2], v) for k, v in own.items() if k[0] == "mastery" and k[1] == c)})
    chuu = []
    for u in world.levels:
        rec, bgm = record(own, u)
        if level(u, rec, bgm):
            chuu.append(dict(rec, uuid=u, bgm=bgm[0], bgm_flags=bgm[1]))
    for n in range(12, 33):
        set_level(b, n, *record({}, ""))
    for u, n in pc.other["chapter"].items():
        if n < 33:   # (in play the game has them in the block, and writes that too)
            set_level(b, n, *record(own, u))
    nums = [(sc.KIND_ITEM, n, u) for u, n in ids.items()] + [(sc.KIND_CHAPTER, n, u) for u, n in pc.other["chapter"].items()] + \
           [(sc.KIND_ENEMY, n, u) for u, n in pc.other["enemy_record"].items()]
    ohen = b"".join(sc._ub(k[1]) + struct.pack(">III", v, 1, 7) for k, v in own.items() if k[0] == "kills")
    s13 = own.get(("row", saveparts.seat_uuid(13)))
    if s13:
        charsave.write_rows(b, 13, s13)
    chunks = [(sc.OHMT, 1, 1, sc.encode_ohmt({"numbers": sorted(nums)})), (sc.CHUU, 1, 1, sc.encode_chuu(chuu)), (sc.OHIT, 1, 1, ohit),
              (sc.OHEQ, 2, 1, b"".join(sc._ub(e["char"]) + struct.pack(">HH", e["slot"], 0) + sc._ub(e["item"]) for e in oheq)),
              (sc.OHEN, 1, 1, ohen), (sc.OHCR, 1, 0, saveparts._enc_ohcr(ohcr, 1)), *extra]
    pc.write(bytes(b) + sc.build_area([c for c in chunks if c[3] or c[0] == sc.OHMT]))


# ------------------------------------------------------------------ the game's own load and write
class Game:
    def __init__(self, exe):
        self.exe, self.runs, self.records, self.refused, self.tidy = exe, 0, False, 0, False
        if exe:
            with open(exe, "rb") as f:
                b = f.read()
            self.records = b"record:" in b   # (a game that reads an old save by the numbers kept beside it)
            self.tidy = b"whose own rows say what they wear" in b   # (one that keeps no second word on what a mod's character wears)

    def session(self, pc, on, record=False):
        """A start of OpenHoD with these mods on that saves: the file through the game's code. The chunks the test program has no code
        for go round it. record: an old save, read as the game reads it by itself; False when it refuses the save (nothing is written)."""
        if not self.exe:
            return
        self.runs += 1
        w, nums = pc.world, pc.numbers()
        d = os.path.join(pc.dir, "session")
        os.makedirs(d, exist_ok=True)
        items = [{"id": n, "uuid": u, "name": "item", "owner": w.items[u].mod} for u, n in sorted(nums.items(), key=lambda e: e[1])]
        chars = [{"def": "data/player/player_test%d.def" % (20 + n), "uuid": c, "name": "somebody", "hidden": False, "owner": m}
                 for n, (c, m) in enumerate(sorted(w.chars.items())) if m in pc.knows]
        ids, a, b = (os.path.join(d, n) for n in ("ids.json", "in.dat", "out.dat"))
        with open(ids, "w", encoding="utf-8") as f:
            json.dump({"version": 1, "package": {"uuid": "5a7e0000-0000-4000-8000-000000000001", "name": "Numbers"}, "items": items, "characters": chars}, f)
        stock, chunks = sc.split_save(pc.read())
        ours = (sc.OHIT, sc.OHEQ, sc.OHCR, sc.OHMT)
        mine, rest = [c for c in chunks or [] if c[0] in ours], [c for c in chunks or [] if c[0] not in ours]
        with open(a, "wb") as f:
            f.write(stock + (sc.build_area(mine) if chunks is not None else b""))
        r = subprocess.run([self.exe, "--play", ids, a, b, *(["record:" + sc.numbers_path(pc.root, XUID)] if record else []),
                            *[m for m in w.mods if m not in on]], capture_output=True, text=True, timeout=60)
        if record and r.returncode == 3:
            self.refused += 1
            return False
        if r.returncode:
            raise AssertionError("the game's save code said %d: %s" % (r.returncode, (r.stdout + r.stderr)[-300:]))
        with open(b, "rb") as f:
            stock, chunks = sc.split_save(f.read())
        # (its OHMT names items and characters: the numbers of enemies and levels stand as they were)
        chunks = list(chunks or [])
        was = next((sc.decode_ohmt(c[3])["numbers"] for c in mine if c[0] == sc.OHMT), [])
        for i, c in enumerate(chunks):
            if c[0] == sc.OHMT:
                m = sc.decode_ohmt(c[3])
                m["numbers"] += [n for n in was if n[0] in (sc.KIND_ENEMY, sc.KIND_CHAPTER)]
                chunks[i] = c[:3] + (sc.encode_ohmt(m),)
        if was and not any(c[0] == sc.OHMT for c in chunks):
            chunks.append((sc.OHMT, 1, 1, sc.encode_ohmt({"numbers": [n for n in was if n[0] in (sc.KIND_ENEMY, sc.KIND_CHAPTER)]})))
        chunks += rest
        whole = stock + (sc.build_area(chunks) if chunks else b"")
        if self.tidy and chunks:
            p = saveparts.Parts(whole)
            full = {(e["char"], s) for e in p.of(sc.OHCR) for s in [s for s, _u in e["equips"]] + [s for s in range(15) if struct.unpack_from(">I", e["rows"], 4 * s)[0] not in ((0, sc.BARE_HAND) if s < 2 else (0,))]}
            twice = [e for e in p.of(sc.OHEQ) if (e["char"], struct.unpack_from(">H", e["slot"])[0]) in full]
            if twice:
                raise AssertionError("the game keeps a second word on what a mod's character wears: %s" % twice[:3])
        pc.write(whole)
        return True


# ------------------------------------------------------------------ one case
class Case:
    only = None   # (--only: the rows of ROWS with this step)

    def __init__(self, n, seed, tmp, game, say=False):
        self.n, self.rng, self.game, self.say = n, random.Random("%s/%s" % (seed, n)), game, say
        self.tmp, self.log, self.bad = os.path.join(tmp, "case"), [], []
        self.world = w = World(self.rng)
        self.pcs = [PC(self.tmp, "a", w, self.rng, w.mods)]
        self.pc = self.pcs[0]
        self.lives = {}   # ({character: its short lives in the old game})
        self.exports, self.theirs = [], {}   # ({character: its rows' values} (characters of a save an import replaced)
        self.lost = {}   # ({key: rule}: what may be gone, and why)
        rng = self.rng
        seated = [c for c in w.chars if rng.random() < .85]
        self.own = made_up(w, rng, seated)
        self.backup = None
        if rng.random() < .5:
            rng.shuffle(seated)
            seats = dict(zip(seated, rng.sample(SEATS, 4)))
            for c in seated[4:]:
                self.forget(c)
            for u in self.pc.numbers():   # (no room in the old game for an extension number)
                if self.pc.numbers()[u] >= sr.INVENTORY_SIZE:
                    self.forget_item(u)
            for k in [k for k in self.own if k[0] == "mastery" and itemslots.index_of_id(self.pc.numbers()[k[2]])[1] >= sr.MASTERY_SLOTS]:
                del self.own[k]
            self.host_rule()
            stock_from(self.own, self.pc, seats)
            self.did("an old save, %d seats" % len(seats))
        else:
            if rng.random() < .2:   # (a seat's rows from before anybody was named for it)
                self.own["row", saveparts.seat_uuid(13)] = bare(bytes(60) + bytes(rng.randrange(1, 256) for _ in range(charsave.ROW_SIZE - 60)), None)
            extra = [(b"OHPL", 1, 0, bytes(range(40)))] if rng.random() < .5 else []
            if extra:
                self.own["chunk", b"OHPL"] = extra[0][3]
            openhod_from(self.own, self.pc, extra)
            if rng.random() < .25:   # (converted by older tools, which left the records of levels beside it, at numbers of that time)
                np, cj = sc.numbers_path(self.pc.root, XUID), sc.paths(self.pc.root, XUID)[1]
                for p, t in ((np + ".used-20251201-000000", "{}"), (cj, sc.chapters_json_text(XUID, {
                        n: {"cleared": [1, 1], "high_score": [99999, 99999], "best_time": [1, 1]} for n in range(33, 100)}))):
                    os.makedirs(os.path.dirname(p), exist_ok=True)
                    with open(p, "w", encoding="utf-8") as f:
                        f.write(t)
            self.did("an OpenHoD save")
        CLOCK.tick(self.tmp)

    def forget(self, c):
        for k in [k for k in self.own if len(k) > 1 and k[1] == c]:
            del self.own[k]

    def forget_item(self, u):
        for k in [k for k, v in self.own.items() if k == ("copies", u) or k[0] == "mastery" and k[2] == u or k[0] == "worn" and v == u]:
            del self.own[k]

    def host_rule(self):
        """No old record names a host character's own weapons: one that isn't held is nobody's."""
        for u, it in self.world.items.items():
            if it.host and self.own.get(("worn", it.host[0], it.host[1])) != u and ("copies", u) in self.own:
                self.lost["copies", u] = "own-weapon-not-held"

    def did(self, what):
        self.log.append(what)
        if self.say:
            print("   " + what)

    # ---- comparing
    def seen(self):
        """`own` as the next start of OpenHoD would find it."""
        pc = self.pc
        if pc.openhod():
            b, (ext, cj) = pc.read(), sc.paths(pc.root, XUID)
            whole = sr._whole(b, (sc.numbers_path(pc.root, XUID), ext, None, cj), None, pc.other["chapter"],
                              lambda record: sr.old_characters(pc.root, XUID, sc.numbers_path(pc.root, XUID), ext, record))
            return own_of(whole[0] if whole else b, self.world)
        keep = pc.dir + "-asis"
        shutil.copytree(pc.dir, keep)   # (copy2: the files' times stay)
        try:
            pc.start_openhod(pc.knows)
            b = pc.read()
            if len(b) == sc.STOCK_SIZE:   # (nothing of a mod's in it)
                b += sc.build_area([])
            return own_of(b, self.world)
        finally:
            shutil.rmtree(pc.dir)
            os.rename(keep, pc.dir)

    def compare(self, step):
        got, bad = self.seen(), []
        s13 = ("row", saveparts.seat_uuid(13))
        for k in sorted(set(got) | set(self.own), key=repr):
            a, b = self.own.get(k), got.get(k)
            if a == b:
                continue
            if s13 in self.own and s13 not in got and k[0] == "row" and self.own[s13] == (b if a is None and k[1] not in self.world.chars else None):
                used["unnamed-seat"] += 1
                self.own[k] = self.own.pop(s13)
                got[k] = b
                continue
            if k == s13 and k not in self.own or k == s13 and self.own[s13] in [v for x, v in got.items() if x[0] == "row" and x[1] not in self.world.chars]:
                continue
            if a is None and len(k) > 1 and ("row", k[1]) not in self.own and b in self.theirs.get(k[1], {}).get(k, ()):
                used["replaced-save's-character"] += 1
                continue
            if k[0] == "worn" and b is None and a in self.world.items and self.world.items[a].host and k[1] == self.world.items[a].host[0] and \
                    not self.pc.openhod() and len({pc.hosts.get(a) for pc in self.pcs}) > 1:   # (the old route can't move it to its other number)
                used["own-weapon-not-held"] += 1
                self.own.pop(k)
                continue
            if k[0] == "level" and self.lost.get(k[1]) == "older-hodsave" and (b is None or b in self.theirs.get(k[1], {}).get(k, ())):
                used["older-hodsave"] += 1   # (the replaced save's are kept then: nobody can tell them apart)
                continue
            if self.lost.get(k) == "old-game-number-taken" and k[0] == "copies" and b in self.kept_aside(k[1]):
                used["old-game-number-taken"] += 1   # (what "To stock" kept of it comes back: fewer than the old game's own play had made it)
                self.own[k] = b
                continue
            if self.lost.get(k) == "bgm-of-33-up" and b in self.lives.get(k, ()):
                used["bgm-of-33-up"] += 1
                continue
            if k in self.lost and b is None or k[0] == "nobody's" and k[1] in {item_id("weapon", n) for pc in self.pcs for n in pc.hosts.values()} and "own-weapon-not-held" in self.lost.values() or \
                    k[0] == "copies" and "own-weapon-not-held" in self.lost.values() and self.pc.numbers().get(k[1]) in {
                        item_id("weapon", n) for pc in self.pcs for n in pc.hosts.values()}:   # (such a byte, at a number that is another item's here)
                used[self.lost.get(k, "own-weapon-not-held")] += 1
                continue
            at = next((" at 0x%X" % i for i in range(min(len(a), len(b))) if a[i] != b[i]), "") if isinstance(a, bytes) and isinstance(b, bytes) else ""
            bad.append("%s: %s, was %s%s" % (self.word(k), short(b), short(a), at))
        if bad:
            self.bad.append((step, bad))
        return not bad

    def kept_aside(self, u):
        """The count of an item in what "To stock" kept beside the save."""
        path = sc.paths(self.pc.root, XUID)[0]
        if not os.path.isfile(path):
            return []
        with open(path, "rb") as f:
            return [e["byte"] for c in sc.parse_chunk_list(f.read()) if c[0] == sc.OHIT for e in sc.decode_ohit(c[3]) if e["uuid"] == u]

    def compare_old(self, step, seats):
        """The save as the old game reads it, by this PC's numbers: never somebody else's records; none at all only where the next
        OpenHoD start has them (compare) or a rule says why."""
        pc, bad = self.pc, []
        b, beside = pc.read(), sc.read_chapters_json(sc.paths(pc.root, XUID)[1])
        for u, n in pc.other["chapter"].items():
            if n > sc.LAST:
                continue
            rec = beside.get(n) if n > 32 else sc.stock_record(b, n)[0]
            want = record(self.own, u)[0]
            aside = os.path.isfile(sc.paths(pc.root, XUID)[0])   # (what "To stock" left there: the old game may know only a part)
            part = aside and rec and all(rec[f][h] in (want[f][h], none) for f, none in zip(FIELDS, (0, sc.NO_SCORE, sc.NO_TIME)) for h in (0, 1))
            if rec and not sc.is_default(rec) and rec != want and not part and u not in self.lost:
                bad.append("the old game's level %s at %d: %s, was %s" % (u[:8], n, rec, want))
            elif sc.is_default(rec or want) and not sc.is_default(want) and ("level", u, "cleared", 0) not in self.lost and u not in self.lost and \
                    not os.path.isfile(sc.paths(pc.root, XUID)[0]):
                bad.append("the old game's level %s at %d: nothing, was %s" % (u[:8], n, want))
        for c, s in seats.items():
            rows = bare(charsave.read_rows(b, s), self.world.char_kind[c])
            if any(rows) and rows != self.own.get(("row", c)) and rows not in self.lives.get(c, ()) and \
                    (("row", c) in self.own or rows not in self.theirs.get(c, {}).get(("row", c), ())):
                bad.append("the old game's seat %d, %s: %s, was %s" % (s, c[:8], short(rows), short(self.own.get(("row", c)))))
        if bad:
            self.bad.append((step, bad))

    def replaced(self, own):
        """What a save has of characters, before another takes its place."""
        for k, v in own.items():
            if k[0] == "level" or k[0] in ("row", "worn", "mastery") and k[1] in self.world.chars:
                self.theirs.setdefault(k[1], {}).setdefault(k, set()).add(v)
                if k[0] == "row":   # (the mods' files may have an earlier state of it: filed before it was seated and played)
                    self.theirs[k[1]][k] |= {x for x in self.lives.get(k[1], ()) if isinstance(x, bytes)}

    def word(self, k):
        def one(x):
            if x in self.world.items:
                return "%s %s" % (self.world.items[x].kind, x[:8])
            return x[:8] if isinstance(x, str) and len(x) == 36 else str(x)
        return " ".join(one(x) for x in k)

    # ---- the steps
    def some_on(self):
        return {m for m in sorted(self.pc.knows) if self.rng.random() < .75} if self.rng.random() < .6 else set(self.pc.knows)

    def step_start(self):
        on = self.some_on()
        self.pc.fork = True
        self.pc.start_openhod(on)
        self.compare("a start of OpenHoD, %d mods on, converted" % len(on))
        if self.pc.openhod():
            self.game.session(self.pc, on)
            self.compare("a start of OpenHoD, %d mods on, loaded and written by the game" % len(on))
        self.play(on)
        return "a start of OpenHoD, %d of %d mods on" % (len(on), len(self.pc.knows))

    def step_to_stock(self):
        pc = self.pc
        if not pc.openhod():
            return None
        pc.use()
        named = any(c[0] == sc.OHMT for c in sc.split_save(pc.read())[1])
        self.to_stock(pc)
        ident, beside = os.path.join(os.path.dirname(pc.exe), "hodmods", "identity.txt"), sc.read_chapters_json(sc.paths(pc.root, XUID)[1])
        for n, u in (sc.read_identity(ident) if os.path.isfile(ident) else {}).items():
            want, at = record(self.own, u)[0], n
            if named:   # (where the save's own numbers have it: in the block, or beside it under its name)
                at = sr.load_snapshot(sc.numbers_path(pc.root, XUID))["numbers"].get("chapter", {}).get(u, n if n > 32 else 999)   # (no place there: OpenHoD's alone, kept aside)
                if n in beside and at != n:
                    self.bad.append(("To stock", ["level %s beside the save at %d, and its numbers say %d" % (u[:8], n, at)]))
            rec = sc.stock_record(pc.read(), at)[0] if at < 33 else beside.get(at, record({}, u)[0]) if at <= sc.LAST else want
            if u not in self.lost and (at > 32 or named) and rec != want:
                self.bad.append(("To stock", ["level %s at %d: %s, was %s" % (u[:8], at, rec, want)]))
        return "To stock"

    def step_cut_off_old(self):
        """A start of the old game cut off at every place it writes, one after the other, each from the same state."""
        pc, seed, said = self.pc, self.rng.random(), None
        if pc.openhod():
            return None
        keep, own, lost, now = pc.dir + "-before", dict(self.own), dict(self.lost), CLOCK.now
        shutil.copytree(pc.dir, keep)
        try:
            for k in range(1, 40):
                self.rng.seed(seed)
                self.own, self.lost, CLOCK.now = dict(own), dict(lost), now
                said = self.step_cut_off("the old game", k)
                if not said or self.bad or not said.endswith("cut off"):
                    break
                shutil.rmtree(pc.dir)
                shutil.copytree(keep, pc.dir)
        finally:
            shutil.rmtree(keep, ignore_errors=True)
        return said and said + " (at each of %d places)" % (k - 1)

    def step_off(self):
        """The old game with every mod off: its characters are filed."""
        if self.pc.openhod() or any(n >= sr.INVENTORY_SIZE for n in self.pc.numbers().values()):
            return None
        self.taken_rule()
        self.pc.fork = False
        self.pc.start_old({}, [])
        return "the old game, all mods off"

    def step_other_old_pc(self):
        return self.step_other_pc(old=True)

    def step_cut_off_stock(self):
        return self.step_cut_off("To stock")

    def exe_numbers(self, on):
        """{(kind, number): uuid} of the exe's own numbers with these mods on."""
        pc = self.pc
        out = {(sc.KIND_ITEM, n): u for u, n in pc.numbers().items() if self.world.items[u].mod in on}
        out.update({(sc.KIND_CHAPTER, n): u for u, n in pc.other["chapter"].items()})
        return {**out, **{(sc.KIND_ENEMY, n): u for u, n in pc.other["enemy_record"].items()}}

    def step_exe_again(self):
        """OpenHoD's exe by itself once more on a save it has, with other numbers and other mods on: it moves everything by UUID."""
        pc = self.pc
        if not pc.openhod() or not self.game.exe:
            return None
        self.step_renumber()
        on = self.some_on()
        snap = sr.load_snapshot(sc.numbers_path(pc.root, XUID)) if os.path.isfile(sc.numbers_path(pc.root, XUID)) else None
        named = {(k, n) for c in sc.split_save(pc.read())[1] if c[0] == sc.OHMT for k, n, _u in sc.decode_ohmt(c[3])["numbers"]}
        now = self.exe_numbers(on)
        if snap and any(x not in named and now.get(x, u) != u for x, u in ((x[:2], x[2]) for x in sc.numbers_to_ohmt(snap["numbers"] or {}))):
            return "other numbers"   # (a thing whose mod was off at the first start, at a number another has now: exe_numbers' bug in step_taken_over)
        self.game.session(pc, on)
        stock, chunks = sc.split_save(pc.read())
        if chunks is None:
            return None
        b, now = bytearray(stock), self.exe_numbers(on)
        m = next((sc.decode_ohmt(c[3]) for c in chunks if c[0] == sc.OHMT), {"numbers": []})
        levels = {e["uuid"]: e for c in chunks if c[0] == sc.CHUU for e in sc.decode_chuu(c[3])}
        kills = {e["enemy"]: e["kills"] for c in chunks if c[0] == sc.OHEN for e in saveparts._dec_ohen(c[3], 1)}
        for (k, n), u in now.items():   # (one no numbering names yet is played at its number)
            if k == sc.KIND_CHAPTER and n < 33 and u not in levels and (k, n) not in named:
                r, (keys, flags) = sc.stock_record(b, n)
                levels[u] = dict(r, bgm=keys, bgm_flags=flags)
        for k, n, _u in m["numbers"]:
            if k == sc.KIND_CHAPTER and n < 33:
                set_level(b, n, record_none(), ((0, 0, 0), (0, 0, 0)))
            elif k == sc.KIND_ENEMY and n < sr.RECORDS:
                struct.pack_into(">I", b, sr.KILLS + 4 * n, 0)
        for (k, n), u in now.items():
            if k == sc.KIND_CHAPTER and n < 33:
                e = levels.get(u)
                set_level(b, n, e or record_none(), (e["bgm"], e["bgm_flags"]) if e else ((0, 0, 0), (0, 0, 0)))
            elif k == sc.KIND_ENEMY:
                struct.pack_into(">I", b, sr.KILLS + 4 * n, kills.get(u, 0))
        m["numbers"] = [x for x in m["numbers"] if x[0] not in (sc.KIND_CHAPTER, sc.KIND_ENEMY)] + [(k, n, u) for (k, n), u in now.items() if k != sc.KIND_ITEM]
        pc.write(bytes(b) + sc.build_area([c for c in chunks if c[0] != sc.OHMT] + [(sc.OHMT, 1, 1, sc.encode_ohmt(m))]))
        return "OpenHoD alone again, other numbers, %d mods on" % len(on)

    def exe_alone(self, stock, on, record):
        """The old save as OpenHoD's exe writes it after a start by itself (items_save.cpp, rows.cpp, chapters.cpp, bestiary_save.cpp): read
        by this PC's numbers of the mods that are on, whatever the record says; no mastery of mods' items; every level it knows gets an entry; the
        block stays as it was."""
        pc, rng = self.pc, self.rng
        ids = {n: u for u, n in pc.numbers().items() if n < sr.INVENTORY_SIZE and self.world.items[u].mod in on}
        was = {n: u for k, n, u in sc.numbers_to_ohmt(record) if k == sc.KIND_ITEM}
        officials = {c: sc.official_uuid("character", c) for c in OFFICIALS}
        won = {}
        oheq = b""
        for c, cu in officials.items():
            for s, w in enumerate(struct.unpack_from(">15I", stock, sr.EQUIP + 60 * (c - 1))):
                if w in ids:
                    oheq += sc._ub(cu) + struct.pack(">HH", s, 0) + sc._ub(ids[w])
                    if self.own.get(("mastery", cu, was.get(w)), 0) > 1 and rng.random() < .3:   # (a little play with it)
                        won.setdefault(w, []).append((cu, 1))
        ohit = b"".join(sc.encode_ohit_entry(u, stock[sr.INVENTORY + n], sorted(set(won.get(n, [])))) for n, u in sorted(ids.items()) if stock[sr.INVENTORY + n])
        ohcr = []
        for s in SEATS:
            rows, equips = bytearray(charsave.read_rows(stock, s)), []
            if any(rows):
                for k, w in enumerate(struct.unpack_from(">15I", rows, 0)):
                    if w in ids:
                        equips.append((k, ids[w]))
                        struct.pack_into(">I", rows, 4 * k, 0)
                ohcr.append({"char": saveparts.seat_uuid(s), "version": 1, "rows": bytes(rows), "equips": equips, "mastery": []})
        if not any(e["equips"] for e in ohcr):   # (the block holds them all)
            ohcr = []
        levels, chuu = pc.other["chapter"], []
        for u, n in levels.items():
            r, (keys, flags) = sc.stock_record(stock, n) if n < 33 else (record_none(), ((0, 0, 0), (0, 0, 0)))
            chuu.append(dict(r, uuid=u, bgm=keys, bgm_flags=flags))
        ohen = b"".join(sc._ub(u) + struct.pack(">III", struct.unpack_from(">I", stock, sr.KILLS + 4 * n)[0], 1, 7)
                        for u, n in pc.other["enemy_record"].items() if struct.unpack_from(">I", stock, sr.KILLS + 4 * n)[0])
        nums = [(sc.KIND_ITEM, n, u) for u, n in pc.numbers().items() if self.world.items[u].mod in on] + \
               [(sc.KIND_CHAPTER, n, u) for u, n in levels.items()] + [(sc.KIND_ENEMY, n, u) for u, n in pc.other["enemy_record"].items()]
        return bytes(stock) + sc.build_area([c for c in (
            (sc.OHMT, 1, 1, sc.encode_ohmt({"numbers": sorted(nums)}) if nums else b""), (sc.CHUU, 1, 1, sc.encode_chuu(chuu)), (sc.OHIT, 1, 1, ohit),
            (sc.OHEQ, 2, 1, oheq), (sc.OHEN, 1, 1, ohen), (sc.OHCR, 1, 0, saveparts._enc_ohcr(ohcr, 1))) if c[3]])

    def step_taken_over(self):
        """OpenHoD's exe started by itself on an old save, which it takes over: it sees the save alone, nothing of what is beside it."""
        pc = self.pc
        snap = sr.load_snapshot(sc.numbers_path(pc.root, XUID)) if not pc.openhod() else None
        if not snap or snap["pending"]:
            return None
        nums = sr.known_rows(snap["numbers"])
        low = {n: u for u, n in nums.get("chapter", {}).items() if n < 33}
        before = pc.read()
        out = sc.plan_to_openhod(before, [], low, {}, nums)[0]   # (what it all is, by the record)
        if len(out) == sc.STOCK_SIZE:
            return None
        on = self.some_on()
        if self.game.records:
            return self.by_its_numbers(before, on, snap["numbers"], out)
        old = {(k, n): u for k, n, u in sc.numbers_to_ohmt(nums)}
        if any(old.get(x, u) != u for x, u in self.exe_numbers(on).items()):   # (B-openhod-exe-reads-old-save-by-own-numbers: only the game can mend it)
            return None
        pc.write(self.exe_alone(before, on, nums))
        if self.game.exe and self.rng.random() < .7:   # (items and characters by the game's own code)
            mine = pc.read()
            pc.write(before)
            self.game.session(pc, on)
            stock, chunks = sc.split_save(pc.read())
            kept = [c for c in sc.split_save(mine)[1] if c[0] in (sc.CHUU, sc.OHEN)]
            m = next((sc.decode_ohmt(c[3]) for c in chunks or () if c[0] == sc.OHMT), {"numbers": []})
            m["numbers"] = [n for n in m["numbers"] if n[0] not in (sc.KIND_CHAPTER, sc.KIND_ENEMY)] + [
                (k, n, u) for (k, n), u in self.exe_numbers(on).items() if k != sc.KIND_ITEM]
            pc.write(stock + sc.build_area([c for c in chunks or () if c[0] != sc.OHMT] + kept + ([(sc.OHMT, 1, 1, sc.encode_ohmt(m))] if m["numbers"] else [])))
        self.found_again(out)
        return "taken over by OpenHoD alone"

    def found_again(self, out):
        for u, byte in ((e["item"], e["byte"]) for e in saveparts.Parts(out).of(sc.OHIT)):   # (found again while some were kept aside:
            for aside in self.kept_aside(u):   # nobody can tell any more whether they add up, so the larger count stays)
                if ("copies", u) in self.own and byte >> 4 and aside >> 4 and byte != self.own["copies", u]:
                    self.own["copies", u] = max(byte, aside)

    def by_its_numbers(self, before, on, numbers, out):
        """step_taken_over with a game that reads the save by the record beside it (the fork's save_record.h), whatever this start's
        numbers are: items and characters by the game's own code, levels and kills as its rules say."""
        pc = self.pc
        rec, now = {(k, n): u for k, n, u in sc.numbers_to_ohmt(numbers)}, self.exe_numbers(on)
        unknown = self.rng.random() < .3   # (a first start: no identity.txt, which alone names the levels)
        if unknown:
            now = {x: u for x, u in now.items() if x[0] != sc.KIND_CHAPTER}
        at = {(k, u): n for (k, n), u in now.items()}
        held = {(sc.KIND_CHAPTER, n) for n in range(12, 33) if any(sc.stock_record(before, n)[1][0]) or any(sc.stock_record(before, n)[1][1]) or
                not sc.is_default(sc.stock_record(before, n)[0])}
        held |= {(sc.KIND_ENEMY, n) for n in range(sr.RECORDS) if not sc.official_enemy(n) and struct.unpack_from(">I", before, sr.KILLS + 4 * n)[0]}
        if any(x in now and x not in rec for x in held):
            return "OpenHoD alone, refused: a number the record doesn't name"
        things = {(sc.KIND_ITEM, n) for n in range(51, 8321) if before[sr.INVENTORY + n] and not official_item(n)}
        things |= {(sc.KIND_ITEM, w) for c in range(16) for w in struct.unpack_from(">15I", before, sr.EQUIP + 60 * c) if w and not official_item(w)}
        unsure = [x for x in things if x in now and (x not in rec or rec[x] != now[x] and (sc.KIND_ITEM, rec[x]) not in at)]
        if not self.game.session(pc, on, True):
            if not unsure or pc.read() != before:
                self.bad.append(("OpenHoD alone", ["it refused the save without a reason, or wrote it (%s)" % unsure]))
            return "OpenHoD alone, refused"
        if unsure:
            self.bad.append(("OpenHoD alone", ["read a save whose numbers aren't sure: %s" % unsure[:4]]))
        stock, chunks = sc.split_save(pc.read())
        if chunks is None and not things and not held and not any(any(charsave.read_rows(before, c)) for c in SEATS):
            return "OpenHoD alone, nothing of a mod in the save"
        if chunks is None or not any(c[0] == b"OHRN" for c in chunks):
            self.bad.append(("OpenHoD alone", ["the save has no mark that its record was read"]))
            return "taken over by its numbers"
        b, chuu, ohen = bytearray(stock), [], {}
        for (k, n), u in rec.items():
            if k == sc.KIND_CHAPTER and unknown:   # (it stays at its number, and is played there)
                if u not in self.world.levels or u in self.lost or self.rng.random() < .5:
                    continue
                r, bgm = sc.stock_record(before, n)
                r["high_score"] = [max(r["high_score"][0], 0) + 1000, r["high_score"][1]]
                set_level(b, n, r, bgm)
                self.own["level", u, "high_score", 0] = max(r["high_score"][0], self.own.get(("level", u, "high_score", 0), -1))
            elif k == sc.KIND_CHAPTER:
                r, (keys, flags) = sc.stock_record(before, n)
                chuu.append(dict(r, uuid=u, bgm=keys, bgm_flags=flags))
                set_level(b, n, record_none(), ((0, 0, 0), (0, 0, 0)))
            elif k == sc.KIND_ENEMY and n < sr.RECORDS:
                kills = struct.unpack_from(">I", before, sr.KILLS + 4 * n)[0]
                if kills:
                    ohen[u] = kills
                struct.pack_into(">I", b, sr.KILLS + 4 * n, 0)
        for e in chuu:
            n = at.get((sc.KIND_CHAPTER, e["uuid"]), 999)
            if n < 33:
                set_level(b, n, e, (e["bgm"], e["bgm_flags"]))
        for u, kills in ohen.items():
            n = at.get((sc.KIND_ENEMY, u))
            if n is not None:
                struct.pack_into(">I", b, sr.KILLS + 4 * n, kills)
        m = next((sc.decode_ohmt(c[3]) for c in chunks if c[0] == sc.OHMT), {"numbers": []})
        m["numbers"] = [x for x in m["numbers"] if x[0] not in (sc.KIND_CHAPTER, sc.KIND_ENEMY)] + [(k, n, u) for (k, n), u in now.items() if k != sc.KIND_ITEM]
        mine = [(sc.OHMT, 1, 1, sc.encode_ohmt(m)), (sc.CHUU, 1, 1, sc.encode_chuu(chuu)),
                (sc.OHEN, 1, 1, b"".join(sc._ub(u) + struct.pack(">III", kills, 1, 7) for u, kills in sorted(ohen.items())))]
        pc.write(bytes(b) + sc.build_area([c for c in mine if c[3]] + [c for c in chunks if c[0] not in (sc.OHMT, sc.CHUU, sc.OHEN)]))
        self.found_again(out)
        return "taken over by its numbers"

    def step_cut_off(self, name=None, at=None):
        """A start or a conversion that stops halfway (another program holds a file, or the PC goes off); then the next one."""
        pc, rng = self.pc, self.rng
        name = name or rng.choice(("the old game", "To stock", "OpenHoD"))
        if name == "To stock" and not pc.openhod() or name != "To stock" and pc.openhod():
            return None
        old = name == "the old game"
        if old and any(n >= sr.INVENTORY_SIZE for n in pc.numbers().values()):
            return None
        if old:
            self.taken_rule()
            pc.fork = False
        chars = sorted(c for c in self.world.chars if self.world.chars[c] in pc.knows)
        seats = dict(zip(chars, rng.sample(SEATS, 4)))

        def go():
            if old:
                pc.start_old(seats, [])
            elif name == "To stock":
                pc.use()
                self.to_stock(pc)
            else:
                pc.start_openhod(pc.knows)
        held = []
        left, off, real = [at or rng.randint(1, 12)], rng.random() < .5, (os.replace, time.sleep)

        def replace(a, b):
            left[0] -= 1
            if left[0] == 0:
                held.append(b)
            if left[0] == 0 or not off and b in held:   # (a file held by another program: for the whole of it)
                raise PowerCut() if off else OSError("held by another program")
            return real[0](a, b)
        os.replace, time.sleep = replace, lambda s: None
        try:
            go()
            cut = left[0] <= 0
        except (ml.chapterpack.PackError, sc.ConvertError, OSError, PowerCut):
            cut = True
        finally:
            os.replace, time.sleep = real
        CLOCK.tick(self.tmp)
        self.compare(name + ", cut off")
        if at and cut and off and not self.bad:   # (the next start's backup is of this state)
            pc.use()
            where = savebackups.start_backup(pc.mods, pc.cfg, pc.data, ml.save_folders(pc.cfg))
            self.import_(pc, os.path.join(where, os.path.relpath(pc.save, pc.root)))
            CLOCK.tick(self.tmp)
            self.compare(name + ", cut off, the backup of that imported")
        elif at and cut and not self.bad and not pc.openhod():   # (played without the tools: a byte of the game's own changes)
            b = bytearray(pc.read())
            b[4] ^= 1
            pc.write(b)
            self.own["block",] = common(b)
            self.compare(name + ", refused, then played without the tools")
        if old and not self.bad:
            go()
            self.compare("the old game after a cut off start")
            self.compare_old("the old game after a cut off start, as it reads the save", seats)
        return name + (", cut off" if cut else "")

    def step_new_level(self):
        """A level taken out, and another installed at its number."""
        pc, rng, w = self.pc, self.rng, self.world
        if not pc.other["chapter"] or len(w.levels) > 9:
            return None
        gone = rng.choice(sorted(pc.other["chapter"]))
        u = str(uuid.UUID(int=rng.getrandbits(128), version=4))
        w.levels.append(u)
        pc.other["chapter"][u] = pc.other["chapter"].pop(gone)
        if rng.random() < .3:   # (the first one comes back at another)
            pc.other["chapter"][gone] = rng.choice([n for n in range(12, 100) if n not in pc.other["chapter"].values()])
        pc.record()
        return "a level replaced at %d" % pc.other["chapter"][u]

    @staticmethod
    def to_stock(pc):
        ident = os.path.join(os.path.dirname(pc.exe), "hodmods", "identity.txt")
        ident = ident if os.path.isfile(ident) else None
        with modstores.StoreLock(pc.root):
            return sc.to_stock(pc.save, pc.root, XUID, ident)

    def step_to_openhod(self):
        pc = self.pc
        if pc.openhod() or not os.path.isfile(sc.numbers_path(pc.root, XUID)):
            return None
        pc.use()
        pc.mods.start_item_decls, pc.mods.start_on = None, set()
        ml.write_fork_identity(pc.exe, [])
        with modstores.StoreLock(pc.root):
            sc.to_openhod(pc.save, pc.root, XUID, os.path.join(os.path.dirname(pc.exe), "hodmods", "identity.txt"))
        return "To OpenHoD"

    def step_old_start(self):
        """A start of the old game: seats for up to four characters, the rest on the bench or off; it plays and saves, or not."""
        pc, rng, w = self.pc, self.rng, self.world
        if pc.openhod() or any(n >= sr.INVENTORY_SIZE for n in pc.numbers().values()):
            return None
        self.taken_rule()
        on = self.some_on()
        chars = [c for c in w.chars if w.chars[c] in on]
        rng.shuffle(chars)
        n = min(len(chars), rng.randint(0, 4))
        seats, bench = dict(zip(chars[:n], rng.sample(SEATS, n))), chars[n:] if pc.roster and rng.random() < .6 else []
        pc.fork = False
        pc.start_old(seats, bench)
        self.compare("a start of the old game, before playing")
        self.compare_old("a start of the old game, as it reads the save", seats)
        said = "the old game, %d mods on, %d seats, %d on the bench" % (len(on), len(seats), len(bench))
        if rng.random() < .3:
            return said + ", closed at once"
        CLOCK.tick(self.tmp)
        swapped = 0
        if bench and seats and rng.random() < .7:   # (a swap in the character select)
            a, b = rng.choice(sorted(seats)), rng.choice(sorted(bench))
            data = bytearray(pc.read())
            s = seats.pop(a)
            seats[b] = s
            bench[bench.index(b)] = a
            leaving = charsave.read_rows(data, s)
            charsave.write_rows(data, s, pc.bench.pop(b))
            pc.bench[a] = leaving
            pc.write(data)
            swapped = 1
        self.play(on, seats)
        if pc.roster:
            listing = charsave.characters_path(pc.save, XUID)
            with open(listing, "w", encoding="utf-8") as f:
                json.dump({"format": 1, "written": "", "save_sha256": sr.sha256(pc.read()),
                           "seats": {str(s): {"character": c, "mod": w.chars[c]} for c, s in seats.items()},
                           "bench": {c: {"mod": w.chars[c], "rows": pc.bench[c].hex()} for c in bench if any(pc.bench[c])}}, f)
        return said + (", a seat swapped" if swapped else "") + ", played and saved"

    def taken_rule(self):
        """Items this PC doesn't know, at a number something here has: the old route's remap clears them."""
        pc = self.pc
        snap = sr.load_snapshot(sc.numbers_path(pc.root, XUID))
        if not snap:
            return
        old, now = sr.resolve_pending(snap, sr.sha256(pc.read())) or {}, pc.other
        for u, n in (old.get("chapter") or {}).items():
            if n < 33 <= pc.other["chapter"].get(u, 0):
                self.lost["level", u, "music", 0] = "bgm-of-33-up"
        mine = {**{k: set(v.values()) for k, v in now.items()}, **{k: set(v.values()) for k, v in pc.reg.items()}}
        known = {u for v in [*now.values(), *pc.reg.values()] for u in v}
        for kind, by in old.items():
            for u, n in by.items():
                if u not in known and n in mine.get(kind, ()) and kind not in ROOMY:
                    for k, v in self.own.items():
                        if u in k or v == u:
                            self.lost[k] = "old-game-number-taken"

    def step_clear(self):
        """Clear Save Data Options: a level's scores, a character or the enemies' kills in an old save, a character in an OpenHoD one."""
        pc, rng = self.pc, self.rng
        pc.use()
        pc.mods.list = lambda *a: []   # (no mod files here: names only)
        if pc.openhod():
            if os.path.isfile(sc.numbers_path(pc.root, XUID)):   # (not read in completely yet)
                return None
            here = sorted(k[1] for k in self.own if k[0] == "row" and k[1] in self.world.chars)
            if not here:
                return None
            c = rng.choice(here)
            ml.clear_selected(pc.save, ["char:" + c])
            self.forget(c)
            self.theirs.pop(c, None)
            return "a character cleared"
        path = sc.numbers_path(pc.root, XUID)
        if not os.path.isfile(path):
            return None
        from hodlib import saveclear
        nums = saveclear.save_numbering(pc.save, XUID, pc.data, pc.read(), {})[0]
        at = {n: u for u, n in (nums.get("chapter") or {}).items() if 12 <= n < 33}
        page = [i["key"] for g in ml.clear_options(pc.save)["groups"] for i in g["items"] if not i["empty"]]
        what = rng.choice(("level", "level", "character", "kills"))
        if what == "character":   # (one with every place it has progress at)
            holder = {"seat:%d" % s: u for u, s in (nums.get("character") or {}).items() if s in SEATS}
            who = {k: holder[k] if k in holder else k.split(":")[2] for k in page if k in holder or k.startswith("rows:")}
            who = {k: c for k, c in who.items() if c in self.world.chars and ("row", c) in self.own}
            if not who:
                return None
            c = rng.choice(sorted(set(who.values())))
            ml.clear_selected(pc.save, [k for k in who if who[k] == c])
            self.forget(c)
            self.theirs.pop(c, None)
            self.lives.pop(c, None)
            self.host_rule()   # (nobody holds its own weapon now)
            return "a character cleared in the old save"
        if what == "kills":
            if "kills:unknown" not in page:
                return None
            b = pc.read()
            here = [u for u, n in nums["enemy_record"].items() if struct.unpack_from(">I", b, sr.KILLS + 4 * n)[0]]
            ml.clear_selected(pc.save, ["kills:unknown"])
            for u in here:
                self.own.pop(("kills", u), None)
            return "the enemies' kills cleared"
        keys = {k: int(k[8:]) for k in page if k.startswith("chapter:")}
        keys = {k: n for k, n in keys.items() if n in at}
        if not keys:
            return None
        k = rng.choice(sorted(keys))
        ml.clear_selected(pc.save, [k])
        for f in [f for f in self.own if f[:2] == ("level", at[keys[k]]) and f[2] != "cleared"]:
            del self.own[f]
        return "a level's scores cleared"

    def step_backup(self):
        """The backup a start makes."""
        pc = self.pc
        pc.use()
        where = savebackups.start_backup(pc.mods, pc.cfg, pc.data, ml.save_folders(pc.cfg))
        self.backup = (pc, os.path.join(where, os.path.relpath(pc.save, pc.root)), dict(self.own), dict(self.lost))
        return "a backup"

    def step_restore(self):
        """That backup imported."""
        if not self.backup or self.backup[0] is not self.pc or not os.path.isfile(self.backup[1]):
            return None
        pc, src, own, lost = self.backup
        now = dict(self.own), dict(self.lost)
        self.replaced(self.own)
        r = self.import_(pc, src)
        CLOCK.tick(self.tmp)
        self.own, self.lost = dict(own), dict(lost)
        self.backup = (pc, r["backup"], *now)   # (the replaced save's own backup: the next restore takes it)
        return "the backup imported"

    def import_(self, pc, src):
        pc.use()
        return ml.import_save(pc.save, src)

    def step_failed_import(self):
        """An import another program stops halfway: the save it was to replace is as before."""
        if not self.exports:
            return None
        pc, rng = self.pc, self.rng
        src, own, lost = rng.choice(self.exports)
        left, real = [rng.randint(1, 14)], (sr._write_atomic, sr._move_aside)

        def tree():
            return {p: open(f, "rb").read() for p, f in savebackups._files(pc.root).items()
                    if not p.startswith("hodmods/store.lock") and ".replaced-" not in p and not p.endswith("/" + sr.SNAPSHOT_FILE)}
        before = tree()

        def once(fn):
            def go(*a, **kw):
                left[0] -= 1
                if left[0] == 0:
                    raise OSError("held by another program")
                return fn(*a, **kw)
            return go
        sr._write_atomic, sr._move_aside = once(real[0]), once(real[1])
        self.replaced(self.own)
        try:
            self.import_(pc, src)
        except ml.chapterpack.PackError:
            after = tree()
            wrong = sorted(p for p in set(before) | set(after) if before.get(p) != after.get(p))
            if wrong:
                self.bad.append(("an import that failed", ["not as before it: %s" % p for p in wrong]))
            return "an import that failed"
        finally:
            sr._write_atomic, sr._move_aside = real
        self.own, self.lost, self.backup = dict(own), dict(lost), None
        return "an earlier .hodsave imported"

    def step_renumber(self):
        """The tools give things other numbers: an official DLC installed, a mod or a level taken out and added again."""
        pc, rng = self.pc, self.rng
        for kind, by in pc.reg.items():
            if rng.random() < .5:
                ns = list(by.values())
                rng.shuffle(ns)
                pc.reg[kind] = dict(zip(by, ns))
        ns = list(pc.other["chapter"].values())
        if rng.random() < .3:
            ns = rng.sample(range(12, 130), len(ns))
        rng.shuffle(ns)
        pc.other["chapter"] = dict(zip(pc.other["chapter"], ns))
        pc.record()
        return "other numbers"

    def step_fresh_numbers(self):
        """The tools give some things numbers that nothing had before."""
        pc, rng = self.pc, self.rng
        path = sc.numbers_path(pc.root, XUID)
        was = (sr.load_snapshot(path)["numbers"] if os.path.isfile(path) else None) or {}
        for kind, by in pc.reg.items():
            taken = {*by.values(), *was.get(kind, {}).values(), *itemslots.LEGACY[kind], *itemslots.RESERVED.get(kind, ())} | (set(pc.hosts.values()) if kind == "weapon" else set())
            for u in sorted(by):
                free = [n for n in range(itemslots.KINDS[kind].official, itemslots.stock_range(kind)) if n not in taken]
                if free and by[u] < itemslots.stock_range(kind) and rng.random() < .5:
                    by[u] = rng.choice(free[:20])
                    taken.add(by[u])
        for kind, room in (("chapter", range(12, 100)), ("enemy_record", range(130, 256))):
            by = pc.other[kind]
            taken = {*by.values(), *was.get(kind, {}).values()}
            for u in sorted(by):
                if rng.random() < .5:
                    by[u] = rng.choice([n for n in room if n not in taken])
                    taken.add(by[u])
        pc.record()
        return "numbers nothing had before"

    def step_editor_play(self):
        """A Play of the level editor: whatever happens in it is put back."""
        pc = self.pc
        pc.use()
        keep = dict(self.own), dict(self.lost)
        def tree():
            return {p: open(f, "rb").read() for p, f in savebackups._files(pc.root).items() if not p.startswith("hodmods/store.lock")}
        before = tree()
        savebackups.play_begin(pc.mods, pc.cfg, pc.data, ml.save_folders(pc.cfg))
        CLOCK.tick(self.tmp)
        on = self.some_on()
        if pc.openhod() or self.rng.random() < .5:
            pc.start_openhod(on)
            self.play(on)
        else:
            pc.start_old({}, [])
            path = sc.paths(pc.root, XUID)[1]
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(sc.chapters_json_text(XUID, {44: {"cleared": [1, 0], "high_score": [3, -1], "best_time": [4, 5]}}))
        CLOCK.tick(self.tmp)
        savebackups.play_restore(pc.data, lambda root: ml.save_folders({"content_root": root}), late=self.rng.random() < .3)
        self.own, self.lost = keep
        after = tree()
        wrong = sorted(p for p in set(before) | set(after) if before.get(p) != after.get(p) and not p.startswith("hodmods/_characters/"))
        if wrong:
            self.bad.append(("the level editor's Play", ["not as before the Play: %s" % p for p in wrong]))
        return "the level editor's Play, put back"

    def step_other_pc(self, old=False):
        """A .hodsave onto another PC, whose own save is there: the player goes on with it."""
        rng, pc, w = self.rng, self.pc, self.world
        pc.use()
        dest = os.path.join(self.tmp, "x%d.hodsave" % len(self.log))
        with modstores.StoreLock(pc.root):
            sr.export_save(pc.save, XUID, pc.data, dest)
        if not pc.openhod() and rng.random() < .2 and not os.path.isfile(sc.paths(pc.root, XUID)[0]):
            self.older(dest)
        self.exports.append((dest, dict(self.own), dict(self.lost)))
        new = PC(self.tmp, "p%d" % len(self.pcs), w, rng, [m for m in w.mods if rng.random() < .8] if rng.random() < .5 else w.mods)
        self.pcs.append(new)
        theirs = made_up(w, rng, [c for c in w.chars if w.chars[c] in new.knows and rng.random() < .5])
        what = "old" if old else rng.choice(("OpenHoD", "old", "fresh"))
        theirs = {k: v for k, v in theirs.items() if not any(x in w.items and w.items[x].mod not in new.knows for x in [*k, v] if isinstance(x, str))}
        if what == "OpenHoD":
            openhod_from(theirs, new)
        elif what == "fresh":
            new.write(bytes(blank_stock()))
        else:
            chars = sorted(k[1] for k in theirs if k[0] == "row")[:4]
            theirs = {k: v for k, v in theirs.items() if k[0] in ("block", "level") or k[0] == "row" and k[1] in chars}
            stock_from(theirs, new, dict(zip(chars, rng.sample(SEATS, 4))))
            if rng.random() < .6:   # (their characters are off: filed in the mods' folders)
                CLOCK.tick(self.tmp)
                new.start_old({}, [])
        new.fork = rng.random() < .8 and not old
        CLOCK.tick(self.tmp)
        self.replaced(theirs)
        r = self.import_(new, dest)
        self.pc, self.backup = new, (new, r["backup"], theirs if what != "fresh" else {("block",): common(blank_stock())}, {})
        return "a .hodsave to another PC (%d of %d mods, its save %s%s)" % (len(new.knows), len(w.mods), what, "" if new.fork else ", the old game")

    def older(self, dest):
        """The .hodsave as older tools wrote it."""
        with zipfile.ZipFile(dest) as z:
            parts = {n: z.read(n) for n in z.namelist() if n != sr.BUNDLE_LEVELS}
        with zipfile.ZipFile(dest, "w") as z:
            for n, d in parts.items():
                z.writestr(n, d)
        at = (sr.load_snapshot(sc.numbers_path(self.pc.root, XUID)) or {}).get("numbers", {}).get("chapter", {})
        self.lost.update({u: "older-hodsave" for u in self.world.levels if at.get(u, 99) > 32})

    # ---- playing: `own` and the save change alike
    def play(self, on, seats=None):
        """A little play with these mods on. seats: the old game's."""
        rng, pc, w, own = self.rng, self.pc, self.world, self.own
        old, all_seats = seats is not None, seats
        if not old and not pc.openhod():
            return   # (a save with nothing of a mod's: nothing to add to)
        ids = pc.numbers()
        gain, aside, block = {}, {}, pc.read()
        if not old:
            there = {k[1] for k in own_of(block, w) if k[0] == "row"}
        if old:   # (a character that has its progress in OpenHoD only is a new one in the old game: some play it a little)
            theirs = [c for c in seats if ("row", c) not in own and any(charsave.read_rows(block, seats[c]))]
            seats = {c: s for c, s in seats.items() if c not in theirs}   # (a replaced save's, "replaced-save's-character": left alone)
            fresh = [c for c in seats if ("row", c) in own and charsave.read_rows(block, seats[c])[60:64] != own["row", c][60:64]]
            seats = {c: s for c, s in seats.items() if c not in fresh}
        for u, it in w.items.items():
            if it.mod in on and u in ids and not it.host and rng.random() < .4 and ("copies", u) not in self.lost:
                have = own.get(("copies", u), 0)
                if old and block[sr.INVENTORY + ids[u]] != have:   # (some are kept aside with what "To stock" left: found again, they add up)
                    n = block[sr.INVENTORY + ids[u]]
                    aside[u], gain["copies", u] = min(9, (n >> 4) + 1) << 4 | 3, min(9, (have >> 4) + 1) << 4 | 3
                    continue
                gain["copies", u] = min(9, (have >> 4) + 1) << 4 | 3 if rng.random() < .8 or not have >> 4 else have - 16 or 3
        # (a character of a replaced save, "replaced-save's-character", is left alone)
        who = [c for c in w.chars if w.chars[c] in on and (c in seats if old else ("row", c) in own or c not in there)]
        for c in who:
            if rng.random() < .6:
                kind = w.char_kind[c]
                rows = bytearray(own.get(("row", c)) or bare(bytes([1]) * 60 + bytes(charsave.ROW_SIZE - 60), kind))
                struct.pack_into(">I", rows, sc.ROW_PLAY_TIME, struct.unpack_from(">I", rows, sc.ROW_PLAY_TIME)[0] + rng.randrange(1, 5000))
                gain["row", c] = bytes(rows)
        for c in list(OFFICIALS) + who:
            cu = sc.official_uuid("character", c) if c in OFFICIALS else c
            kind = OFFICIALS[c] if c in OFFICIALS else w.char_kind[c]
            for u in [x for x in w.items if w.items[x].kind == kind and w.items[x].mod in on and x in ids]:
                worn = any(k[0] == "worn" and k[1] == cu and v == u for k, v in own.items())
                if old and worn:   # (in the old game's block: one that was off at "To stock" is worn in OpenHoD only, and earns nothing here)
                    at = sr.EQUIP + 60 * ((c if c in OFFICIALS else seats[c]) - 1)
                    worn = ids[u] in struct.unpack_from(">15I", block, at)
                if worn and rng.random() < .7 and itemslots.index_of_id(ids[u])[1] < sr.MASTERY_SLOTS and (c in OFFICIALS or ("row", c) in gain):
                    gain["mastery", cu, u] = own.get(("mastery", cu, u), 0) + rng.randrange(1, 300)
        for u in w.levels:
            if rng.random() < .3 and pc.other["chapter"].get(u, 999) <= (sc.LAST if old else 998):
                n = pc.other["chapter"][u]
                rec, _bgm = record(own, u)
                rec["high_score"][0] = max(rec["high_score"][0], 0) + rng.randrange(1, 500)
                rec["best_time"][1] = rec["best_time"][1] - 1
                rec["cleared"][0] = 1
                music = {("level", u, "music", 0): ((rng.randrange(1, 90), 2, 3), (1, 1, 1))} if rng.random() < .3 and (not old or n < 33) else {}
                gain.update({**{k: v for k, v in level(u, rec).items() if k[2:] in (("high_score", 0), ("best_time", 1), ("cleared", 0))}, **music})
        for u in w.enemies:
            if rng.random() < .4:
                gain["kills", u] = own.get(("kills", u), 0) + rng.randrange(1, 20)
        gain = {k: v for k, v in gain.items() if k not in self.lost and not (k[0] == "level" and k[1] in self.lost)}
        for k in gain:   # (a character's earlier states: the old game may show one, OpenHoD's is kept aside meanwhile)
            if k[0] == "row" and k in own:
                self.lives.setdefault(k[1], set()).add(own[k])
            elif k[0] == "level" and k[2] == "music" and k in own:
                self.lives.setdefault(k, set()).add(own[k])
        own.update(gain)
        if not old:
            return self.play_openhod(gain)
        self.play_old({**gain, **{("copies", u): b for u, b in aside.items()}}, ids, seats)
        if fresh and rng.random() < .5:
            b = bytearray(pc.read())
            for c in fresh:   # (shorter than its life in OpenHoD: that one stands, as the player is told)
                rows = bytearray(charsave.ROW_SIZE)
                struct.pack_into(">I", rows, sc.ROW_PLAY_TIME, min(50, struct.unpack_from(">I", own["row", c], sc.ROW_PLAY_TIME)[0] - 1))
                charsave.write_rows(b, all_seats[c], rows)
                self.lives.setdefault(c, set()).add(bytes(rows))
            pc.write(b)

    def play_old(self, gain, ids, seats):
        pc, own = self.pc, self.own
        b = bytearray(pc.read())
        path = sc.paths(pc.root, XUID)[1]
        beside = sc.read_chapters_json(path)
        officials = {sc.official_uuid("character", c): c for c in OFFICIALS}
        for k, v in gain.items():
            if k[0] == "copies":
                b[sr.INVENTORY + ids[k[1]]] = v
            elif k[0] == "row":
                rows = bytearray(charsave.read_rows(b, seats[k[1]]))
                if not any(rows):
                    rows = bytearray(v)
                rows[sc.ROW_PLAY_TIME:sc.ROW_PLAY_TIME + 4] = v[sc.ROW_PLAY_TIME:sc.ROW_PLAY_TIME + 4]
                charsave.write_rows(b, seats[k[1]], rows)
            elif k[0] == "mastery":
                c = officials.get(k[1]) or seats[k[1]]
                struct.pack_into(">I", b, sr.MASTERY + 200 * (c - 1) + 4 * itemslots.index_of_id(ids[k[2]])[1], v)
            elif k[0] == "kills":
                struct.pack_into(">I", b, sr.KILLS + 4 * pc.other["enemy_record"][k[1]], v)
        for u in {k[1] for k in gain if k[0] == "level"}:
            n = pc.other["chapter"][u]
            rec, bgm = sc.stock_record(b, n) if n < 33 else (beside.get(n) or record({}, u)[0], None)
            for k, v in gain.items():
                if k[:2] == ("level", u) and k[2] != "music":
                    rec[k[2]][k[3]] = v
            if n < 33:
                set_level(b, n, rec, gain.get(("level", u, "music", 0), bgm))
            else:
                beside[n] = rec
        pc.write(b)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(sc.chapters_json_text(XUID, beside))

    def play_openhod(self, gain):
        """The same in an OpenHoD save: only what is gained changes in it."""
        p, officials = saveparts.Parts(self.pc.read()), {sc.official_uuid("character", c) for c in OFFICIALS}
        ids, b = {u: n for n, u in p.numbered("item")}, bytearray(p.stock)

        def entries(tag, ver=1):
            if not p.has(tag):
                es = [{"char": sc_seat(p, s), "version": 1, "rows": r, "equips": [], "mastery": []} for s, r in p.seat_rows().items()] if tag == sc.OHCR else []
                p.chunks.append([tag, ver, 1 if tag != sc.OHCR else 0, b"", es])   # (the seats' rows go in with the first one, as in the game)
            return next(c for c in p.chunks if c[0] == tag)[4]

        def entry(tag, key, u, **new):
            es = entries(tag)
            if not any(e[key] == u for e in es):
                es.append({key: u, **new})
            return next(e for e in es if e[key] == u)

        def item(u):
            n = ids.get(u, 1 << 30)   # (a byte only the block has comes along, as at a load)
            return entry(sc.OHIT, "item", u, byte=b[sr.INVENTORY + n] if n < sr.INVENTORY_SIZE else 0, pad=bytes(3), mastery=[])
        for k, v in gain.items():
            if k[0] == "copies":
                item(k[1])["byte"] = v
                if ids.get(k[1], 1 << 30) < sr.INVENTORY_SIZE:
                    b[sr.INVENTORY + ids[k[1]]] = v
            elif k[0] == "row":
                e = entry(sc.OHCR, "char", k[1], version=1, rows=v, equips=[], mastery=[])
                e["rows"] = e["rows"][:60] + v[60:64] + e["rows"][64:]
            elif k[0] == "mastery":
                e = item(k[2]) if k[1] in officials else entry(sc.OHCR, "char", k[1])
                e["mastery"] = [m for m in e["mastery"] if m[0] != (k[1] if k[1] in officials else k[2])] + [(k[1] if k[1] in officials else k[2], v)]
            elif k[0] == "kills":
                entry(sc.OHEN, "enemy", k[1], kills=0, rest=bytes(8))["kills"] = v
        levels = {k[1] for k in gain if k[0] == "level"}
        if levels:
            at = next((c for c in p.chunks if c[0] == sc.CHUU), None)
            if at is None:
                p.chunks.append([sc.CHUU, 1, 1, b"", None])
                at = p.chunks[-1]
            recs = {e["uuid"]: e for e in sc.decode_chuu(at[3])}
            old = {u: n for k, n, u in next((sc.decode_ohmt(c[3])["numbers"] for c in p.chunks if c[0] == sc.OHMT), []) if k == sc.KIND_CHAPTER}
            for u, n in old.items():   # (one with no entry comes from the block)
                if u in levels and u not in recs and 12 <= n < 33:
                    r, (keys, flags) = sc.stock_record(p.stock, n)
                    recs[u] = dict(r, uuid=u, bgm=keys, bgm_flags=flags)
            for u in sorted(levels):
                e = recs.setdefault(u, dict(record({}, u)[0], uuid=u, bgm=(0, 0, 0), bgm_flags=(0, 0, 0)))
                for k, v in gain.items():
                    if k[:2] == ("level", u) and k[2] == "music":
                        e["bgm"], e["bgm_flags"] = v
                    elif k[:2] == ("level", u):
                        e[k[2]][k[3]] = v
                if old.get(u, 99) < 33:
                    set_level(b, old[u], e, (e["bgm"], e["bgm_flags"]))
            at[3] = sc.encode_chuu(recs.values())
        p.stock = bytes(b)
        self.pc.write(p.build())

    # ----
    def run(self):
        steps = [("start", 4), ("to_stock", 4), ("to_openhod", 1), ("old_start", 5), ("backup", 2), ("restore", 3), ("editor_play", 1), ("other_pc", 2), ("failed_import", 1), ("renumber", 1), ("cut_off", 2), ("new_level", 1), ("taken_over", 1), ("clear", 2)]
        self.compare(self.log[0])
        # (a fifth of the cases take a row of steps that chance seldom makes)
        only = [r for r in ROWS if self.only in r] if self.only else ()
        row = self.rng.choice(only) if only else self.rng.choice(ROWS) if self.rng.random() < .2 else [None] * self.rng.randint(2, STEPS)
        for name in row:
            if self.bad:
                break
            name = name or self.rng.choices([s for s, _w in steps], [w for _s, w in steps])[0]
            what = getattr(self, "step_" + name)()
            if not what:
                continue
            self.did(what)
            CLOCK.tick(self.tmp)
            self.compare(what)
        return self


def short(v):
    if isinstance(v, bytes):
        return "%d bytes %s.." % (len(v), v[60:68].hex())
    return hex(v) if isinstance(v, int) else "nothing" if v is None else str(v)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", type=int, default=CASES)
    ap.add_argument("--seed", default="24dec")
    ap.add_argument("--case", type=int)
    ap.add_argument("--exe")
    ap.add_argument("--only")
    ap.add_argument("--show", type=int, default=5)
    a = ap.parse_args(argv)
    Case.only = a.only
    if a.exe is None:
        sys.path.append(HERE)
        import test_modswap
        a.exe = test_modswap.built_exe()
    print("the game's own save code: %s" % (a.exe or "NOT HERE: no start of OpenHoD goes through it (build the fork's test_items_save)"))
    real = {(m, k): getattr(m, k) for m, k in ((ml, "DATA"), (ml, "HODMODS"), (ml, "config"), (modstores, "game_running"), (charsave, "datetime"),
                                              (sr, "datetime"), (ml, "packages"), (ml, "game_running"), (ml.forkstamp, "is_fork"))}
    modstores.game_running = lambda running=None: False
    charsave.datetime = sr.datetime = CLOCK.date
    tmp = tempfile.mkdtemp(prefix="save_ways_")
    if a.exe:   # (a copy: the checkout it is from may be built again meanwhile)
        a.exe = shutil.copy2(a.exe, tmp)
    game = Game(a.exe)
    t0, failed, kinds, steps = time.time(), [], collections.Counter(), 0
    try:
        for n in [a.case] if a.case is not None else range(a.cases):
            shutil.rmtree(os.path.join(tmp, "case"), ignore_errors=True)
            CLOCK.now = START
            case = None
            try:
                case = Case(n, a.seed, tmp, game, a.case is not None)
                case.run()
                steps += len(case.log)
                if case.bad:
                    failed.append((n, case.log, case.bad))
            except Exception:  # noqa: BLE001  (a way that refuses or breaks is a finding too)
                failed.append((n, case.log if case else [], [("broke", [traceback.format_exc()[-900:]])]))
            if failed and failed[-1][0] == n:
                for _step, bad in failed[-1][2]:
                    kinds.update({(failed[-1][1] or ["?"])[-1].split(",")[0] + " | " + b.split(" ")[0].split("\n")[0] for b in bad})
    finally:
        for (m, k), v in real.items():
            setattr(m, k, v)
        shutil.rmtree(tmp, ignore_errors=True)
    for n, log, bad in failed[:a.show]:
        print("FAIL case %d (--seed %s --case %d): %s" % (n, a.seed, n, " > ".join(log)))
        for _step, lines in bad:
            print("       " + "\n       ".join(lines[:8]))
    for k, c in kinds.most_common():
        print("  %4d x %s" % (c, k))
    if game.refused:
        print("  the game refused %d old save(s) by itself, each with a reason" % game.refused)
    for r, c in used.most_common():
        print("  allowed %d x %s: %s" % (c, r, RULES[r]))
    print("%d case(s), %d step(s), %d session(s) in the game's save code, %.0f s: %d failure(s)" % (
        1 if a.case is not None else a.cases, steps, game.runs, time.time() - t0, len(failed)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
