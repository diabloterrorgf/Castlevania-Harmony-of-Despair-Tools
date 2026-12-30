"""The game save's remap when numbers move (docs/research/UUID_IDENTITY_DESIGN.md §6, decision D2; piece C2).

The save (savedata.dat, 15,104 bytes, big-endian, no checksum) holds things by their game number: items by item id,
mastery by an item's index within its kind, chapter records by chapter number, kill counts by enemy record. The
fields are mapped in docs/research/SAVE_NUMBER_KEYED_FIELDS.md (P0). The tools number things per install by UUID
(identity.json "numbers", item_slots.json); a number can move (another PC's save, a reinstall, an official DLC
installed later).

Per save, <content root>/hodmods/_profiles/<XUID>/numbers.json, next to the save, records the numbering it is in now
(every install that plays the save reads it; MOD_SAVE_DATA_DESIGN §6.1. C2 first kept it per install in
<loader data>/hodmods/_profiles/<xuid>/<save key>/: migrate_snapshot moves it once. The caller holds store.lock):

    {"version": 1, "numbers": {kind: {uuid: number}}, "save_sha256": "...", "updated": "...",
     "pending": {"to": {kind: {uuid: number}} or null, "save_sha256_before": "..."}}   (pending: only mid-change)

Kinds: the item kinds of itemslots.KINDS (number = index within the kind), "chapter" (1-32), "enemy_record" (the
kill-count index), and any other kind (kept as is: "package"; "character" is CHARACTER_SLOTS S6's, through `hooks`).

At each start (the game is closed), remap_profile() takes the snapshot's numbering B and this start's N:
  1. numbers.json gets "pending" (N and the save's sha256 before);
  2. the save is rewritten from a copy, all moves at once (swaps and chains work); a number N gives to a UUID that
     had none in B, and a number a UUID moved away from that nothing has now, are cleared; the old save is kept in
     <loader data>/save_backups/<xuid>-<date>-remap.dat; temp + replace;
  3. numbers.json = N (plus B's entries for things that are off, whose numbers nothing has now), no "pending".
A pending entry found at a start is resolved first by the save's sha256 (unchanged: B; anything else: the new one).
With no snapshot, nothing is remapped and the snapshot starts from N (with a note, once).
Things that are off keep their bytes at their old numbers; pinned and official numbers are never touched.
"""
import datetime
import hashlib
import json
import os
import re
import shutil
import struct
import time
import uuid
import zipfile

from . import identity, itemslots, saveio, ziputil

SAVE_SIZE = 0x3B00                # 15,104
SNAPSHOT_VERSION = 1
SNAPSHOT_FILE = "numbers.json"
TITLE_ID = "58410A7A"
BUNDLE_EXT = ".hodsave"           # an exported save: savedata.dat + numbers.json + hodsave.json (zip)
BUNDLE_SAVE, BUNDLE_NUMBERS, BUNDLE_INFO = "savedata.dat", "numbers.json", "hodsave.json"
BUNDLE_ROWS, ROWS_MOST = "character_rows.bin", 64 << 20   # (in a .hodsave: the same as ROWS_EXT; the most bytes read)
ROWS_EXT = ".characters.bin"      # (beside a backup: the characters without a seat, charsave's rows file)
BUNDLE_CHUNKS, CHUNKS_EXT, NUMBERS_EXT = "chunks.bin", ".chunks.bin", ".numbers.json"   # (what "to stock" kept aside: in a .hodsave, beside a backup)
BUNDLE_LEVELS, LEVELS_EXT = "chapters.json", ".chapters.json"   # (the records of levels 33 to 99, which a save of the old format has beside it)
MAX_SAVE = 16 << 20               # an OpenHoD save (the stock block plus its extension area) read at most this big

# (offsets: SAVE_NUMBER_KEYED_FIELDS.md §2)
CHARS = 16
EQUIP, EQUIP_WORDS = 0x0028, 15          # u32[16][15]: item ids, 0 = empty
INVENTORY, INVENTORY_SIZE = 0x03E8, 8331  # u8 per item id: copies << 4 | flags
MASTERY, MASTERY_SLOTS = 0x2638, 50       # u32[16][50]: by an item's index within its kind
HIGH_SCORE, BEST_TIME = 0x32DC, 0x33DC    # s32[32][2] each (normal, hard): -1 / 600000 = none
MUSIC, MUSIC_SET = 0x34DC, 0x365C         # u32[32][3] cue keys, u8[32][3] flags
CLEARED = 0x36BC                          # u8[32][2]
LAST_CHAPTER = 0x36FC                     # u8: a chapter number
KILLS, RECORDS = 0x3700, 256              # u32[256] by enemy record
CHAPTERS = 32
NO_SCORE, NO_TIME = -1, 600000

ITEM_KINDS = tuple(itemslots.KINDS)
MASTERY_KINDS = ("subweapon", "glyph", "spirit", "beast")   # (the only kinds the game awards mastery for, §3.1)
# Characters known to use a mastery kind (the item rows' masks, ITEM_SLOTS_SPEC §3: glyph 0x20 = Shanoa, id 6). The
# others' masks aren't known: a kind's users are these plus every character with an item of that kind equipped.
KNOWN_USERS = {"glyph": {6}}
REMAPPED_KINDS = ITEM_KINDS + ("chapter", "enemy_record")

_KIND_RE = re.compile(r"^[a-z][a-z0-9_-]{0,31}\Z")
_SHA_RE = re.compile(r"^[0-9a-f]{64}\Z")


class RemapError(ValueError):
    pass


# ------------------------------------------------------------------ numberings
def _valid_range(kind, n):
    """Whether n is a number of this kind the remap handles (registry numbers; official ones are never in them)."""
    if kind in itemslots.KINDS:
        k = itemslots.KINDS[kind]
        return k.official <= n < k.count
    if kind == "chapter":
        return 1 <= n <= CHAPTERS
    if kind == "enemy_record":
        return 0 <= n
    return True


def clean_numbers(v, what="numbers"):
    """{kind: {uuid: number}} checked: kind words, canonical UUIDs, ints, one number per UUID and one UUID per number
    within a kind. Raises RemapError."""
    if not isinstance(v, dict):
        raise RemapError("%s is not an object" % what)
    out = {}
    for kind, entries in v.items():
        if not isinstance(kind, str) or not _KIND_RE.match(kind) or not isinstance(entries, dict):
            raise RemapError("%s: %r is not a kind of numbers" % (what, kind))
        got, seen = {}, set()
        for u, n in entries.items():
            if not identity.is_uuid(u) or isinstance(n, bool) or not isinstance(n, int) or n < 0:
                raise RemapError("%s: %s %r: %r is not a uuid and a number" % (what, kind, u, n))
            u = identity.parse(u)
            if u in got or n in seen:
                raise RemapError("%s: %s %d is given twice" % (what, kind, n))
            got[u] = n
            seen.add(n)
        out[kind] = got
    return out


def fixed_numbers():
    """{kind: set of numbers} the remap never moves or clears: the legacy pins (itemslots.PINS), fixed in code."""
    return {k: set(v) for k, v in itemslots.LEGACY.items()}


def current_numbers(item_registry, other=None):
    """This start's numbering: the item registry ({kind: {uuid: index}}, itemslots.load_registry) with the legacy
    pins, plus `other` ({kind: {uuid: number}}: identity.json's chapter, package and enemy_record)."""
    out = {}
    for kind, entries in (other or {}).items():
        if isinstance(entries, dict):
            out[kind] = dict(entries)
    for kind, entries in (item_registry or {}).items():
        if kind in itemslots.KINDS and isinstance(entries, dict):
            out[kind] = dict(entries)
    for kind, entries in itemslots.pins().items():
        held = set((item_registry or {}).get(kind, {}).values()) if isinstance((item_registry or {}).get(kind), dict) else set()
        # (a number the registry gives an item is that item's: a mod that took its pinned index over keeps it under its
        # own uuid. The legacy pin numbers are fixed (itemslots.fixed_numbers), so plan() never moves them and merge()
        # files an old record's pin entry under the item: the pin is not a second owner)
        out.setdefault(kind, {}).update({u: n for u, n in entries.items() if n not in held})
    return clean_numbers(out, "this start's numbers")


def rename(old, aliases):
    """`old` (a save's numbering) with each alias {kind: {former uuid: uuid}} applied: an entry under a former uuid
    (a mod's pin before the mod moved its item onto item slots, itemslots.Registry.aliases) is filed under the item's
    uuid, unless the item already has one."""
    if not any((aliases or {}).values()) or not old:
        return old
    out = {k: dict(v) if isinstance(v, dict) else v for k, v in old.items()}
    for kind, pairs in aliases.items():
        b = out.get(kind)
        if not isinstance(b, dict):
            continue
        for fu, u in pairs.items():
            if fu in b and u not in b:
                b[u] = b.pop(fu)
    return out


def known_rows(numbers):
    """A save's numbering with what older tools left out of it (itemslots.PIN_ITEMS, HOST_ROWS): the CotM enemies' items
    under their own UUIDs instead of the pins, and the weapons of a host character's own table, when the record knows the
    character's mod. A number the record gives something else, or an item it has already, stays as it is. The same object when
    nothing is missing."""
    if not numbers:
        return numbers
    out = {k: dict(v) if isinstance(v, dict) else v for k, v in numbers.items()}
    for (kind, n), (mod, u) in itemslots.PIN_ITEMS.items():
        by, pin = out.get(kind), itemslots.pin_uuid(mod, kind, n)
        if isinstance(by, dict) and by.get(pin) == n and u not in by:
            del by[pin]
            by[u] = n
    has = {u for by in out.values() if isinstance(by, dict) for u in by}
    for char, (first, rows, others) in itemslots.HOST_ROWS.items():
        if char not in has and not others & has:
            continue
        by = out.setdefault("weapon", {})
        for k in range(rows):
            u = identity.host_item(char, k)
            if u not in by and first + k not in by.values():
                by[u] = first + k
    return numbers if out == numbers else out


def merge(old, new):
    """The numbering recorded after a start: `new`, plus the entries of `old` for UUIDs `new` doesn't have whose number
    nothing in `new` has (things that are off: their bytes stay at those numbers). A legacy pin (itemslots.pins: only a
    number kept free, on every install) gives its number back to the item the save's record has there: a tools folder that
    never numbered that item would file it under the pin, and no mod has an item with the pin's UUID."""
    out, pins = {}, itemslots.pins()
    for kind in sorted(set(old or {}) | set(new or {})):
        now = dict((new or {}).get(kind) or {})
        pin = pins.get(kind, {})
        theirs = {n for u, n in ((old or {}).get(kind) or {}).items() if u not in pin and u not in now}
        now = {u: n for u, n in now.items() if u not in pin or n not in theirs}
        used = set(now.values())
        for u, n in ((old or {}).get(kind) or {}).items():
            if u not in now and n not in used:
                now[u] = n
                used.add(n)
        out[kind] = dict(sorted(now.items(), key=lambda kv: (kv[1], kv[0])))
    return out


def parked(old, new, data):
    """`new` (this start's numbering) with a free number for each item of the save that this PC doesn't know and whose number something
    else has here: it moves there and stays in the record, so that a PC that knows it finds it again (B-tools-old-route-unknown-item-copies).
    Only for one the save `data` has something of. A number counts as free when neither numbering names it and the save has nothing there
    (it may be an item no record names, such as a host character's own weapon). With none free the item is cleared, as before."""
    worn = {_u32(data, EQUIP + 4 * i) for i in range(CHARS * EQUIP_WORDS)}

    def there(i):
        return i in worn or i < INVENTORY_SIZE and data[INVENTORY + i] != 0
    out = new
    for kind in ITEM_KINDS:
        b, n, pin = (old or {}).get(kind) or {}, (new or {}).get(kind) or {}, itemslots.pins().get(kind, {})
        fixed = set(itemslots.LEGACY[kind]) | set(itemslots.RESERVED.get(kind, ()))
        held = {x for u, x in n.items() if u not in pin}
        lost = [u for u, x in sorted(b.items(), key=lambda e: e[1]) if u not in n and x in held and x not in fixed
                and _valid_range(kind, x) and there(_item_id(kind, x))]
        if not lost:
            continue
        used = fixed | set(n.values()) | set(b.values())
        free = [x for x in range(itemslots.stock_range(kind) - 1, itemslots.KINDS[kind].official - 1, -1) if x not in used and not there(_item_id(kind, x))]
        if kind in MASTERY_KINDS:   # (from the end, as the next new item takes the first free one; below 50 its mastery stays, too, best
            # where no character has any: the kinds share the words)
            free.sort(key=lambda x: (x >= MASTERY_SLOTS, x < MASTERY_SLOTS and any(_u32(data, MASTERY + 200 * c + 4 * x) for c in range(CHARS))))
        out = {**out, kind: {**n, **dict(zip(lost, free))}}
    return out


class Plan:
    """What a remap does. moves[kind] = {old number: new number}; clear[kind] = numbers whose bytes are reset;
    moved = [(kind, uuid, old, new)] for the notes; dropped = [(kind, uuid, old, new)]: moved onto a number the save
    can't hold (mastery >= 50 is per character and noted only through `moved`; records >= 256)."""

    def __init__(self):
        self.moves, self.clear, self.moved, self.dropped = {}, {}, [], []

    def __bool__(self):
        return any(self.moves.values()) or any(self.clear.values())


def plan(old, new, fixed=None):
    """The remap from numbering `old` (B, the save's) to `new` (N, this start's), for the kinds the remap handles.
    A UUID in both at different numbers moves; a number N gives to a UUID B doesn't have is cleared; a number a UUID
    moved away from that nobody has in N is cleared. Fixed numbers are never touched."""
    p = Plan()
    fixed = fixed if fixed is not None else fixed_numbers()
    for kind in REMAPPED_KINDS:
        b, n = (old or {}).get(kind) or {}, (new or {}).get(kind) or {}
        fx = fixed.get(kind, set())
        b = {u: x for u, x in b.items() if _valid_range(kind, x) and x not in fx}
        n = {u: x for u, x in n.items() if _valid_range(kind, x) and x not in fx}
        moves, clear = {}, set()
        for u, x in n.items():
            if u in b:
                if b[u] != x:
                    moves[b[u]] = x
                    p.moved.append((kind, u, b[u], x))
            else:
                clear.add(x)   # (a newcomer at x: the old bytes there are not its)
        owned = set(n.values())
        for src in moves:
            if src not in owned:
                clear.add(src)   # (vacated: nothing has it now)
        clear -= set(moves.values())
        if moves:
            p.moves[kind] = moves
        if clear:
            p.clear[kind] = clear
    return p


# ------------------------------------------------------------------ the bytes
def _u32(data, off):
    return struct.unpack_from(">I", data, off)[0]


def _item_id(kind, index):
    return itemslots.KINDS[kind].base + index


def _kind_of_id(item_id):
    for k in itemslots.KINDS.values():
        if k.base <= item_id < k.base + k.count:
            return k.name
    return None


def mastery_users(data):
    """{mastery kind: set of character ids} whose mastery row the kind's slots are in: KNOWN_USERS plus each character
    with an item of that kind equipped (in this save, before the remap)."""
    out = {k: set(KNOWN_USERS.get(k, ())) for k in MASTERY_KINDS}
    for c in range(CHARS):
        for s in range(EQUIP_WORDS):
            kind = _kind_of_id(_u32(data, EQUIP + 60 * c + 4 * s))
            if kind in out:
                out[kind].add(c + 1)
    return out


def apply(data, p, users=None):
    """The save bytes with plan p applied (a new bytearray; `data` is not changed). users: {mastery kind: character
    ids} (default mastery_users(data))."""
    if len(data) != SAVE_SIZE:
        raise RemapError("the save is %d bytes, not %d" % (len(data), SAVE_SIZE))
    src = bytes(data)
    out = bytearray(src)
    users = users if users is not None else mastery_users(src)
    # Items: one id permutation over every item kind (inventory bytes and equipped words).
    id_moves, id_clear = {}, set()
    for kind in ITEM_KINDS:
        for o, n in p.moves.get(kind, {}).items():
            id_moves[_item_id(kind, o)] = _item_id(kind, n)
        id_clear |= {_item_id(kind, x) for x in p.clear.get(kind, ())}
    for o, n in id_moves.items():
        if n < INVENTORY_SIZE:
            out[INVENTORY + n] = src[INVENTORY + o] if o < INVENTORY_SIZE else 0
    for x in id_clear:
        if x < INVENTORY_SIZE:
            out[INVENTORY + x] = 0
    arrived = set(id_moves.values()) - set(id_moves)
    if id_moves or id_clear:
        for i in range(CHARS * EQUIP_WORDS):
            w = _u32(src, EQUIP + 4 * i)
            if w in id_moves:
                struct.pack_into(">I", out, EQUIP + 4 * i, id_moves[w])
            elif w in id_clear or w in arrived:   # (an item nobody here knows was worn: the one that has its number now isn't)
                struct.pack_into(">I", out, EQUIP + 4 * i, 0)
    # Mastery: per character, only for the kinds that character uses (the rows are shared by the four kinds).
    for kind in MASTERY_KINDS:
        moves, clear = p.moves.get(kind, {}), p.clear.get(kind, set())
        if not moves and not clear:
            continue
        for cid in sorted(users.get(kind, ())):
            if not 1 <= cid <= CHARS:
                continue
            row = MASTERY + 200 * (cid - 1)
            for o, n in moves.items():
                if n < MASTERY_SLOTS:
                    out[row + 4 * n:row + 4 * n + 4] = src[row + 4 * o:row + 4 * o + 4] if o < MASTERY_SLOTS else bytes(4)
                if o < MASTERY_SLOTS and o not in moves.values() and n >= MASTERY_SLOTS:
                    out[row + 4 * o:row + 4 * o + 4] = bytes(4)   # (moved past what the game keeps: lost)
            for x in clear:
                if x < MASTERY_SLOTS:
                    out[row + 4 * x:row + 4 * x + 4] = bytes(4)
    # Chapters: records, music rows, cleared flags; the last-chapter byte follows its chapter.
    moves, clear = p.moves.get("chapter", {}), p.clear.get("chapter", set())

    def rows(n):   # (offset, length) of each chapter-keyed field of chapter n
        return ((HIGH_SCORE + 8 * (n - 1), 8), (BEST_TIME + 8 * (n - 1), 8), (MUSIC + 12 * (n - 1), 12),
                (MUSIC_SET + 3 * (n - 1), 3), (CLEARED + 2 * (n - 1), 2))
    for o, n in moves.items():
        for (so, ln), (do, _) in zip(rows(o), rows(n)):
            out[do:do + ln] = src[so:so + ln]
    for x in clear:
        for h in (0, 1):
            struct.pack_into(">i", out, HIGH_SCORE + 8 * (x - 1) + 4 * h, NO_SCORE)
            struct.pack_into(">i", out, BEST_TIME + 8 * (x - 1) + 4 * h, NO_TIME)
        out[MUSIC + 12 * (x - 1):MUSIC + 12 * x] = bytes(12)
        out[MUSIC_SET + 3 * (x - 1):MUSIC_SET + 3 * x] = bytes(3)
        out[CLEARED + 2 * (x - 1):CLEARED + 2 * x] = bytes(2)
    if src[LAST_CHAPTER] in moves:
        out[LAST_CHAPTER] = moves[src[LAST_CHAPTER]]
    # Kill counts.
    moves, clear = p.moves.get("enemy_record", {}), p.clear.get("enemy_record", set())
    for o, n in moves.items():
        if n < RECORDS:
            out[KILLS + 4 * n:KILLS + 4 * n + 4] = src[KILLS + 4 * o:KILLS + 4 * o + 4] if o < RECORDS else bytes(4)
    for x in clear | {o for o, n in moves.items() if n >= RECORDS and o not in moves.values()}:
        if x < RECORDS:
            out[KILLS + 4 * x:KILLS + 4 * x + 4] = bytes(4)
    return out


# ------------------------------------------------------------------ numbers from before any record
# Items a mod kept at another index before the Mod Loader numbered it, with no numbers.json saying so: {kind: {item
# uuid: former index}}. The familiar cards of Dana's CVHDmods familiars (before the loader: souls 111-115, items
# 0x6E2-0x6E6, FAMILIARS_PORT.md R3); the loader numbers them above the CotM pins 116-118 (itemslots.assign: above
# every taken index), so a player's old cards showed as "Unused slot" (Dana's report, 2026-12-03).
FORMER_NUMBERS = {"soul": {
    "db7a09ad-75e0-55bc-a5db-35b248a809a8": 111,   # Bat
    "0d680d9b-1f26-5c95-a146-e591f25fa17a": 112,   # Ghost
    "3b123093-fb0a-5861-90b6-71faee5703a8": 113,   # Faerie
    "e6a19593-ecf1-5606-b42b-bf704f00e79b": 114,   # Demon
    "65755b66-9c8f-5f92-99bd-8627d957990f": 115,   # Sword
}}
COPIES_MAX = 9   # (the most copies of an item the game keeps: FAMILIARS_PORT.md "1 to 9 copies owned")


def former_numbers_hook(former=None, name=None):
    """A remap_profile hook: fn(data, old, after, xuid, save_path) -> [note]. Each item of `former` (FORMER_NUMBERS)
    that has a number in `after` (the record written: the loader numbers it, its mod on or off) and whose former index
    nothing in `after` has moves from the former index to that number: the copies are added (at most COPIES_MAX), the
    flags kept from both, and every equipment word holding the former id gets the new one. The former index is
    emptied, so the next start finds nothing there (no marker). Left alone: an item the loader never numbered, and a
    former index some item has now (its bytes are that item's). Item kinds without mastery only."""
    former = FORMER_NUMBERS if former is None else former
    for kind in former:
        if kind not in ITEM_KINDS or kind in MASTERY_KINDS:
            raise ValueError("former_numbers_hook: %s is not an item kind without mastery" % kind)

    def fn(data, old, after, xuid, save_path):
        notes = []
        for kind, items in sorted(former.items()):
            now = (after or {}).get(kind) or {}
            used = set(now.values())
            for u, src in sorted(items.items(), key=lambda kv: kv[1]):
                dst = now.get(u)
                if dst is None or src in used or not _valid_range(kind, dst):
                    continue
                a, b = _item_id(kind, src), _item_id(kind, dst)
                have, held = data[INVENTORY + a], data[INVENTORY + b]
                words = [i for i in range(CHARS * EQUIP_WORDS) if _u32(data, EQUIP + 4 * i) == a]
                if not have and not words:
                    continue
                if have:
                    copies = min(COPIES_MAX, (have >> 4) + (held >> 4))
                    data[INVENTORY + b] = copies << 4 | ((have | held) & 0x0F)
                    data[INVENTORY + a] = 0
                for i in words:
                    struct.pack_into(">I", data, EQUIP + 4 * i, b)
                notes.append("%s from before the Mod Loader moved to its number now (%s %d -> %d: %d copies%s)" % (
                    name(u) if name else u[:8], kind, src, dst, data[INVENTORY + b] >> 4,
                    ", equipped" if words else ""))
        return notes
    return fn


# ------------------------------------------------------------------ files
def sha256(data):
    return hashlib.sha256(bytes(data)).hexdigest()


def is_profile(xuid):
    return bool(re.match(r"^[0-9A-Fa-f]{16}\Z", xuid or ""))


def profile_dir(data_dir, xuid):
    if not is_profile(xuid):
        raise RemapError("%r is not a profile id" % xuid)
    return os.path.join(data_dir, "hodmods", "_profiles", xuid.upper())


def save_key(save_path):
    """The record's key for one save file: several game installs (content roots) can hold a save of one profile, each
    in its own numbering, so each has its own numbers.json (12 hex of the sha256 of its folder's normalised path)."""
    folder = os.path.normcase(os.path.abspath(os.path.dirname(save_path)))
    return hashlib.sha256(folder.encode("utf-8")).hexdigest()[:12]


def content_root_of(save_path, xuid):
    """The content root of a save at <root>/<xuid>/58410A7A/00000001/<folder>/savedata.dat, or None (another shape)."""
    folder = os.path.dirname(os.path.abspath(save_path))
    d1 = os.path.dirname(folder)
    d2 = os.path.dirname(d1)
    d3 = os.path.dirname(d2)
    if (os.path.basename(d1) != "00000001" or os.path.basename(d2).upper() != TITLE_ID
            or os.path.basename(d3).upper() != (xuid or "").upper()):
        return None
    return os.path.dirname(d3)


def legacy_snapshot_path(data_dir, xuid, save_path):
    """Where C2 first kept the record: <loader data>/hodmods/_profiles/<xuid>/<save key>/numbers.json (per install)."""
    return os.path.join(profile_dir(data_dir, xuid), save_key(save_path), SNAPSHOT_FILE)


def snapshot_path(data_dir, xuid, save_path):
    """The save's record, next to it: <content root>/hodmods/_profiles/<XUID>/numbers.json (MOD_SAVE_DATA_DESIGN §6.1:
    every install that plays this save reads the numbering it is really in). A save outside the game's layout keeps
    the per-install place (legacy_snapshot_path)."""
    profile_dir(data_dir, xuid)   # (checks the profile id)
    root = content_root_of(save_path, xuid)
    if root is None:
        return legacy_snapshot_path(data_dir, xuid, save_path)
    return os.path.join(root, "hodmods", "_profiles", xuid.upper(), SNAPSHOT_FILE)


def migrate_snapshot(data_dir, xuid, save_path):
    """The record's path, after moving a loader-data record there once (the first start with this code): copied when
    the new place has none, then renamed <name>.moved (or .unused when the new place already had one: another install
    moved its own first, and that one is the save's). -> the path."""
    new = snapshot_path(data_dir, xuid, save_path)
    old = legacy_snapshot_path(data_dir, xuid, save_path)
    if new == old or not os.path.isfile(old):
        return new
    try:
        if not os.path.exists(new):
            with open(old, "rb") as f:
                _write_atomic(new, f.read())
            os.replace(old, old + ".moved")
        else:
            os.replace(old, old + ".unused")
    except OSError as e:
        raise RemapError("the number record of your save could not be moved next to the save (%s)" % e) from None
    return new


def _now():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _write_atomic(path, data):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".%s.tmp" % uuid.uuid4().hex[:6]
    try:
        with open(tmp, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        saveio.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def _json_bytes(d):
    return (json.dumps(d, indent=1, sort_keys=False) + "\n").encode("utf-8")


def read_snapshot_data(d, what="numbers.json"):
    """A numbers.json's content checked -> {"numbers", "save_sha256", "pending": None or {"to": numbers or None,
    "save_sha256_before"}}. Raises RemapError."""
    if not isinstance(d, dict) or d.get("version") != SNAPSHOT_VERSION:
        raise RemapError("%s is not a numbers record of this version" % what)
    pend = d.get("pending")
    # (numbers null: no record, only while a change is pending: an import over a save that had none)
    nums = None if d.get("numbers") is None and pend is not None else clean_numbers(d.get("numbers"), what)
    out = {"numbers": nums, "save_sha256": d.get("save_sha256"), "pending": None}
    if pend is not None:
        if not isinstance(pend, dict) or not _SHA_RE.match(str(pend.get("save_sha256_before", ""))):
            raise RemapError("%s: its pending change is damaged" % what)
        to = pend.get("to")
        out["pending"] = {"to": None if to is None else clean_numbers(to, what + " (pending)"),
                          "save_sha256_before": pend["save_sha256_before"]}
        for word in ("to_stock", "import", "converted"):   # (drop_unfinished_to_stock; saveconvert.taken_over; mark_converted)
            if pend.get(word) is True:
                out["pending"][word] = True
        if pend.get("import") is True and isinstance(pend.get("beside"), dict):
            out["pending"]["beside"] = {str(p): str(h) for p, h in pend["beside"].items()}
        if isinstance(pend.get("levels"), str):   # (settle_levels)
            out["pending"].update(levels=pend["levels"], levels_before=str(pend.get("levels_before")), alone=pend.get("alone") is True)
    return out


def load_snapshot(path):
    """numbers.json -> read_snapshot_data(), or None when there is none. Raises RemapError when it can't be read."""
    try:
        with open(path, "rb") as f:
            raw = f.read()
    except FileNotFoundError:
        return None
    except OSError as e:
        raise RemapError("%s could not be read (%s)" % (path, e)) from None
    try:
        d = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        raise RemapError("%s is damaged" % path) from None
    return read_snapshot_data(d, path)


def write_snapshot(path, numbers, save_sha, pending=None):
    d = {"version": SNAPSHOT_VERSION, "numbers": numbers, "save_sha256": save_sha, "updated": _now()}
    if pending is not None:
        d["pending"] = pending
    _write_atomic(path, _json_bytes(d))


def resolve_pending(snap, save_sha):
    """The numbering the save is in, from a snapshot that may hold an interrupted change: the save unchanged since the
    change began -> the old numbers; anything else -> the change's (None: no record)."""
    if snap is None:
        return None
    pend = snap.get("pending")
    if not pend:
        return snap["numbers"]
    if pend.get("alone"):   # (the save itself doesn't change: the level records do, and pending_levels has them)
        return pend["to"]
    return snap["numbers"] if save_sha == pend["save_sha256_before"] else pend["to"]


def pending_levels(snap, levels_path, save_sha):
    """The text of the chapters.json that goes with resolve_pending's numbering when a start's change of it was cut off before that
    file was written (_move_levels); None: the file as it is."""
    pend = (snap or {}).get("pending")
    if not pend or pend.get("levels") is None or save_sha == pend["save_sha256_before"] and not pend["alone"]:
        return None
    return pend["levels"] if _file_sha(levels_path) == pend["levels_before"] else None


def _saved_at(path, at):
    """The file counts as saved at that time (seconds; None, or one still to come: as now): both sides say by it which of two saves is newer."""
    if at is not None and 0 < at <= time.time():
        try:
            os.utime(path, (at, at))
        except OSError:   # (the save is there all the same)
            pass


def _bundle_time(src):
    """When the save to import was saved: a .hodsave says so (since 1.0.0), a backup's or a bare save's file has it. None: not known."""
    try:
        if not zipfile.is_zipfile(src):
            return os.path.getmtime(src)
        with ziputil.SafeZip(src) as z:
            if BUNDLE_INFO not in z.namelist() or z.getinfo(BUNDLE_INFO).file_size > 1 << 20:
                return None
            at = json.loads(z.read(BUNDLE_INFO).decode("utf-8")).get("saved")
            return float(at) if isinstance(at, (int, float)) and not isinstance(at, bool) else None
    except (OSError, ValueError, OverflowError, AttributeError, RecursionError, zipfile.BadZipFile):
        return None


def _backup(data_dir, xuid, data, why):
    folder = os.path.join(data_dir, "save_backups")
    os.makedirs(folder, exist_ok=True)
    base = "%s-%s-%s" % (xuid.upper(), datetime.datetime.now().strftime("%Y%m%d-%H%M%S"), why)
    path = os.path.join(folder, base + ".dat")
    while os.path.exists(path):
        path = os.path.join(folder, "%s-%s.dat" % (base, uuid.uuid4().hex[:4]))
    _write_atomic(path, bytes(data))
    return path


# ------------------------------------------------------------------ notes
_KIND_TEXT = {"chapter": "chapter", "enemy_record": "kill-count record"}


def notes_of(p, name=None, limit=8):
    """Player-facing lines for what moved (D2's note): "Refectio moved from glyph 8 to 12"."""
    name = name or identity.short
    lines = []
    for kind, u, o, n in p.moved:
        lines.append("%s moved from %s %d to %d" % (name(u), _KIND_TEXT.get(kind, kind), o, n))
    if len(lines) > limit:
        lines = lines[:limit - 1] + ["%d more things moved" % (len(lines) - limit + 1)]
    return lines


# ------------------------------------------------------------------ at a start
def remap_profile(save_path, xuid, numbers_now, data_dir, name=None, hooks=(), aliases=None):
    """The §6 remap of one profile's save at a start (the game closed). numbers_now: this start's numbering
    (current_numbers). name(uuid) -> display name. hooks: [fn(data, old, new, xuid, save_path) -> [note]] run on the
    remapped bytes before they are written, in the same write (CHARACTER_SLOTS S6's character move, charsave.py); old
    is None for a save with no record yet; a hook may change `new` (the record written after) for its own kind; a
    hook raises to stop the start. aliases: {kind: {former uuid: uuid}} applied to the save's record first (rename).
    -> {"state": "new" | "same" | "remapped" | "skipped", "notes": [...], "backup": path or None}. Raises RemapError
    when the save or its record can't be written (the start must not go ahead: the save would be read in the wrong
    numbering)."""
    try:
        with open(save_path, "rb") as f:
            data = f.read()
    except OSError as e:
        return {"state": "skipped", "notes": ["your save %s could not be read (%s): items of mods were not checked"
                                              % (xuid, e)], "backup": None}
    if len(data) > SAVE_SIZE:
        from . import saveconvert
        if saveconvert.is_openhod(data):
            # (OPENHOD_UUID_CONTENT §6.1: an OpenHoD save holds mod items, equips, kills and chapter records by UUID in
            # its extension area, and the game's load puts each where this run's numbers say (OHIT, OHEQ, OHEN, CHUU;
            # OHMT's numbers for the stock block's older bytes). Moving the stock block's bytes here as well would move
            # them twice. Going back to stock, the converter writes numbers.json for this remap to take over.)
            return {"state": "openhod", "notes": [], "backup": None}
    if len(data) != SAVE_SIZE:
        return {"state": "skipped", "notes": ["your save %s is %d bytes, not %d: items of mods were not checked"
                                              % (xuid, len(data), SAVE_SIZE)], "backup": None}
    sha = sha256(data)
    notes = []
    snap_path = migrate_snapshot(data_dir, xuid, save_path)
    levels_at = _levels_path(save_path, xuid)
    try:
        settle_levels(snap_path, levels_at, sha)
        snap = load_snapshot(snap_path)
    except OSError as e:
        raise RemapError("a change of your save that was cut off could not be finished (%s)" % e) from None
    except RemapError as e:
        snap = None
        try:   # (kept aside for a look; the save is treated as one with no record)
            os.replace(snap_path, snap_path + ".damaged-%s" % datetime.datetime.now().strftime("%Y%m%d-%H%M%S"))
        except OSError:
            pass
        notes.append("the number record of your save could not be read (%s): items of mods were not checked" % e)
    old, begun = known_rows(rename(resolve_pending(snap, sha), aliases)), False
    try:
        if old is None:   # (no record: nothing is remapped; the hooks still run, with old None)
            if not notes:
                notes.append("no number record for this save yet: items of mods were not checked (from now on, a "
                             "moved number updates your save)")
            p, after, new = Plan(), {k: dict(v) for k, v in numbers_now.items()}, bytearray(data)
        else:
            numbers_now = parked(old, numbers_now, data)
            p = plan(old, numbers_now)
            after = merge(old, numbers_now)
            new = apply(data, p) if p else bytearray(data)
        levels = _move_levels(data, new, old, after, levels_at, notes) if old is not None and levels_at else None
        pending = {"to": after, "save_sha256_before": sha}
        if levels is not None:
            pending.update(levels=_levels_bytes(xuid, levels).decode("utf-8"), levels_before=_file_sha(levels_at))
        for fn in hooks:   # (a hook may set `after`'s entries of its own kind: the record written)
            notes += list(fn(new, old, after, xuid, save_path) or ())
        if bytes(new) == data and levels is None:
            if old is None or snap.get("pending") or after != snap["numbers"]:
                write_snapshot(snap_path, after, sha)
            return {"state": "new" if old is None else "same", "notes": notes, "backup": None}
        if levels is not None:
            pending["alone"] = bytes(new) == data
        backup = _backup(data_dir, xuid, data, "remap")                                          # (2)
        try:
            _keep_beside(backup, save_path, xuid, old, data)
        except (OSError, ValueError):   # (the backup itself is made: a start isn't stopped for what goes with it)
            pass
        begun = True
        write_snapshot(snap_path, old, sha, pending=pending)                                     # (1)
        if bytes(new) != data:
            _write_atomic(save_path, bytes(new))
        if levels is not None:   # (cut off from here on: settle_levels)
            _write_atomic(levels_at, pending["levels"].encode("utf-8"))
        write_snapshot(snap_path, after, sha256(new))                                            # (3)
    except OSError as e:
        try:   # (nothing changed: no word of a change stays, or the save played without the tools now would be taken for the changed one)
            if begun and _file_sha(save_path) == sha and (levels is None or _file_sha(levels_at) == pending["levels_before"]):
                if old is None:
                    saveio.remove(snap_path)
                else:
                    write_snapshot(snap_path, old, sha)
        except OSError:
            pass
        raise RemapError("your save could not be updated for items, chapters or enemies whose numbers moved (%s)"
                         % saveio.plain(e)) from None
    moved = notes_of(p, name)
    notes = (["your save was updated (backup kept: %s): " % os.path.basename(backup) + "; ".join(moved)]
             if moved else ["your save was updated for this start's numbers (backup kept: %s)"
                            % os.path.basename(backup)]) + notes
    return {"state": "remapped", "notes": notes, "backup": backup}


def remap_all(saves, numbers_now, data_dir, name=None, hooks=(), aliases=None):
    """remap_profile for each save [{"xuid", "path"}] -> notes (one profile's failure raises: RemapError). A folder
    that isn't a profile's (a copy such as "<xuid> - Copy") is not checked."""
    notes = []
    for s in saves:
        if not is_profile(s["xuid"]):
            notes.append("the save in %s is not in a profile's folder: not checked" % s["xuid"])
            continue
        notes += remap_profile(s["path"], s["xuid"], numbers_now, data_dir, name, hooks, aliases)["notes"]
    return notes


# ------------------------------------------------------------------ export / import ("Import a save")
def _is_openhod(data):
    from . import saveconvert
    return len(data) > SAVE_SIZE and saveconvert.is_openhod(data)


def _kept_chunks(save_path, xuid):
    """The path of what a conversion to the old format kept aside for this save (saveconvert.to_stock), or None (no such place)."""
    from . import saveconvert
    root = content_root_of(save_path, xuid)
    return saveconvert.paths(root, xuid)[0] if root else None


def _read_chunks(raw):
    """[chunk] of such a file's bytes; None when it is damaged."""
    from . import saveconvert
    try:
        chunks = saveconvert.parse_chunk_list(raw)
        saveconvert.check_chunks(chunks)
        return chunks
    except (saveconvert.ConvertError, ValueError, struct.error):
        return None


def _beside(src):
    """(number record, chunks, rows, level records): the paths of what a backup of the tools has with a bare savedata.dat: files named after it
    (import_save's), or the folder of a start's or a Play's backup (savebackups.MOD_DATA; rows is the XUID there, the rows are in
    the folders as in the game's)."""
    from . import savebackups
    here = src + NUMBERS_EXT, src + CHUNKS_EXT, src + ROWS_EXT, src + LEVELS_EXT
    if any(map(os.path.isfile, here)) or os.path.basename(src).lower() != BUNDLE_SAVE:   # (an older save beside it is another state)
        return here
    folder, xuid = os.path.dirname(os.path.abspath(src)), None
    for _ in range(8):   # (<backup>/<XUID>/58410A7A/00000001/<folder>/savedata.dat)
        name = os.path.basename(folder)
        if is_profile(name):
            xuid = name.upper()
        folder = os.path.dirname(folder)
        data = os.path.join(folder, savebackups.MOD_DATA)
        if xuid and os.path.isdir(data):
            return (os.path.join(data, "_profiles", xuid, SNAPSHOT_FILE), os.path.join(data, "_save_ext", xuid, BUNDLE_CHUNKS), xuid,
                    os.path.join(data, savebackups.MOD_CHAPTERS, xuid, BUNDLE_LEVELS))
    return here


def _kept_characters(chunks, kept_at):
    """(the characters an OHCR among the chunks has, "Y-m-d H:M:S" of when they were kept or ""): charsave.rows_in's have, since."""
    from . import saveparts
    have = next((d for t, v, _f, d in chunks or () if t == saveparts.OHCR and v == 1), b"")
    try:
        have = {e["char"] for e in saveparts._dec_ohcr(have, 1)}
    except ValueError:
        have = set()
    return have, datetime.datetime.fromtimestamp(kept_at).strftime("%Y-%m-%d %H:%M:%S") if have and kept_at is not None else ""


def _own_characters(save_path, xuid, old, data):
    """(numbers with the seats as the game last saved them, {character uuid: entry of a rows file}) of the stock save `data` at
    save_path: the characters without a seat, old lives (charsave.rows_in) left out. Raises OSError."""
    from . import charsave, modstores
    ext, root = _kept_chunks(save_path, xuid), content_root_of(save_path, xuid)
    if root is None or old is None:
        return old, {}
    have, since = set(), ""
    if os.path.isfile(ext):
        with open(ext, "rb") as f:
            have, since = _kept_characters(_read_chunks(f.read()), os.path.getmtime(ext))
    old, filed, _notes = charsave.rows_in(modstores.base(root), xuid, charsave.characters_path(save_path, xuid), sha256(data), old, have, since)
    return old, {u: {"rows": rows, "items": items, "seat": 0, "name": "", "written": at} for u, rows, items, at in filed}


def _characters_beside(src, data, nums, chunks, kept_at):
    """(numbers with the seats as the game last saved them, [(character uuid, rows, numbering)], [note]) of a stock save from a
    backup of the tools (charsave.rows_in): the characters without a seat are not in the save itself. Raises OSError."""
    from . import charsave
    if not nums:
        return nums, [], []
    if zipfile.is_zipfile(src):   # (export_save has put the seats right and left old lives out)
        try:
            with ziputil.SafeZip(src) as z:
                if BUNDLE_ROWS not in z.namelist() or z.getinfo(BUNDLE_ROWS).file_size > ROWS_MOST:
                    return nums, [], []
                entries = charsave.decode_file(z.read(BUNDLE_ROWS), "its " + BUNDLE_ROWS)
            return nums, [(u, e["rows"], e["items"]) for u, e in sorted(entries.items())], []
        except (charsave.CharSaveError, zipfile.BadZipFile) as e:
            return nums, [], [str(e)]
    have, since = _kept_characters(chunks, kept_at)
    record, _ext, rows, _levels = _beside(src)
    if is_profile(rows):
        nums, filed, notes = charsave.rows_in(os.path.dirname(os.path.dirname(os.path.dirname(record))), rows, os.path.join(
            os.path.dirname(record), charsave.CHARACTERS_FILE), sha256(data), nums, have, since)
    else:
        charsave._readable(rows)
        try:
            filed, notes = [(u, e["rows"], e["items"], e.get("written") or "") for u, e in sorted(charsave.load_file(rows, ROWS_MOST).items())
                            if u not in have or (e.get("written") or "") > since], []
        except charsave.CharSaveError as e:
            filed, notes = [], [str(e)]
    return nums, [f[:3] for f in filed], notes


def _levels_path(save_path, xuid):
    """The path of a stock save's records of levels 33 to 99, or None (no such place)."""
    from . import saveconvert
    root = content_root_of(save_path, xuid)
    return saveconvert.paths(root, xuid)[1] if root else None


def _levels_to_import(src, nums, ident, save_path, xuid, old, cur):
    """({level uuid: record}, [note]): the records of levels 33 to 99 that go with a stock save to
    import. A record is at a chapter number, so each is taken by the numbering of the save it was beside: the source's own (a
    .hodsave's chapters.json, a backup's), else, when the source says nothing of them (older tools, a bare save), the ones of this
    profile."""
    from . import savebackups, saveconvert
    notes = []

    def named(recs, whose):
        gone = sum(n not in whose for n in recs)
        if gone:
            notes.append("%d record(s) of levels above 32 have no name in its record of numbers and were left out" % gone)
        return {whose[n]: r for n, r in recs.items() if n in whose}
    try:
        if zipfile.is_zipfile(src):
            with ziputil.SafeZip(src) as z:
                if BUNDLE_LEVELS in z.namelist() and z.getinfo(BUNDLE_LEVELS).file_size <= 1 << 20:
                    # (another PC's: its own record names them, never this one's numbers)
                    return named(saveconvert.parse_chapters_json(z.read(BUNDLE_LEVELS).decode("utf-8")), saveconvert.chapter_uuids({}, nums)), notes
        else:
            p = _beside(src)[3]
            try:   # (a start's backup may hold a change that was cut off)
                with open(src, "rb") as f:
                    text = pending_levels(load_snapshot(_beside(src)[0]), p, sha256(f.read()))
            except RemapError:
                text = None
            if text is not None:
                return named(saveconvert.parse_chapters_json(text), saveconvert.chapter_uuids(ident, nums)), notes
            if os.path.isfile(p):
                return named(saveconvert.read_chapters_json(p), saveconvert.chapter_uuids(ident, nums)), notes
            if os.path.isfile(os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(p))), savebackups.LEVELS_MARK)):
                return {}, notes   # (a start's or a Play's backup of a save that had none)
    except (saveconvert.ConvertError, zipfile.BadZipFile, ValueError, TypeError, AttributeError) as e:
        notes.append("its records of levels above 32 can't be read (%s)" % e)
    p = _levels_path(save_path, xuid)
    if p is None or _is_openhod(cur) and zipfile.is_zipfile(src):   # (an OpenHoD save has its own in it)
        return {}, notes
    try:   # (an older backup beside an OpenHoD save: what older tools left there when they converted it)
        whose = saveconvert.chapter_uuids(ident, nums if _is_openhod(cur) else old)
        inside = {u for u, n in ((nums or {}).get("chapter") or {}).items() if n <= CHAPTERS}   # (the save to import has its own of these)
        return {whose[n]: r for n, r in saveconvert.read_chapters_json(p).items() if n in whose and whose[n] not in inside}, notes
    except (saveconvert.ConvertError, ValueError, TypeError, AttributeError) as e:   # (kept aside with the replaced save's other files)
        return {}, notes + ["the records of levels above 32 beside your save can't be read and were left out (%s)" % e]


def _place_levels(data, nums, levels, ident, chunks=()):
    """(save bytes, numbering, {chapter number: record}) for a save that stays a stock one: each level's records at this PC's number
    of it (no start moves the ones above 32), or at one nothing here has, and the numbering naming it there. chunks: what was kept aside with it (the music chosen for such a level)."""
    from . import saveconvert
    music = {e["uuid"]: e for t, _v, _f, d in chunks or () if t == saveconvert.CHUU for e in saveconvert.decode_chuu(d)}
    at = {u: n for u, n in ((nums or {}).get("chapter") or {}).items() if n <= CHAPTERS}
    now, recs, out = {u: n for n, u in ident.items()}, {}, bytearray(data)
    for u, r in sorted(levels.items()):
        n, new = at.get(u), u not in at
        if n is None:
            free = [x for x in range(saveconvert.LAST, CHAPTERS, -1) if x not in at.values() and x not in ident]   # (from the end:
            #                          the next level installed takes the first number that is free)
            was = ((nums or {}).get("chapter") or {}).get(u)
            n = now[u] if now.get(u, saveconvert.LAST + 1) <= saveconvert.LAST and now[u] not in at.values() else was if was in free else free[0] if free else None
            if n is None:
                continue
            at[u] = n
        if n > CHAPTERS:
            recs[n] = r
            continue
        if not new:   # (its place in the imported save is in the block)
            r = saveconvert.merge_record(r, saveconvert.stock_record(data, n)[0])
        m = music.get(u) if new else None
        _put_level(out, n, r, saveconvert.stock_record(data, n)[1] if not new else (m["bgm"], m["bgm_flags"]) if m else None)
    return bytes(out), dict(nums, chapter=at) if nums else nums, recs


def _keep_beside(backup, save_path, xuid, old, cur):
    """What belongs to the stock save `cur` in the backup `backup` of it: its number record (with the seats as the game last saved
    them), the characters without a seat, the records of levels 33 to 99, and what a conversion to the old format kept aside."""
    from . import charsave
    ext = _kept_chunks(save_path, xuid)
    if ext is not None and os.path.isfile(ext):
        shutil.copy2(ext, backup + CHUNKS_EXT)
    levels = _levels_path(save_path, xuid)
    if levels is not None and not _is_openhod(cur):
        if os.path.isfile(levels):
            shutil.copy2(levels, backup + LEVELS_EXT)
        else:   # (none, told apart from a backup of older tools)
            _write_atomic(backup + LEVELS_EXT, _levels_bytes(xuid, {}))
    if old is None or _is_openhod(cur):
        return
    old, filed = _own_characters(save_path, xuid, old, cur)
    if filed:
        charsave.write_file(backup + ROWS_EXT, filed)
    write_snapshot(backup + NUMBERS_EXT, old, sha256(cur))


def _levels_bytes(xuid, recs):
    from . import saveconvert
    return saveconvert.chapters_json_text(xuid, recs).encode("utf-8")


def _bundle_chunks(src):
    """(bytes, file time or None) of what was kept aside with a stock save to import (a .hodsave's chunks.bin, or a backup's,
    _beside), (b"", None) when there is none."""
    try:
        if zipfile.is_zipfile(src):
            with ziputil.SafeZip(src) as z:
                if BUNDLE_CHUNKS in z.namelist() and z.getinfo(BUNDLE_CHUNKS).file_size <= MAX_SAVE:
                    return z.read(BUNDLE_CHUNKS), None
            return b"", None
        p = _beside(src)[1]
        with open(p, "rb") as f:
            return f.read(MAX_SAVE), os.path.getmtime(p)
    except (OSError, zipfile.BadZipFile):
        return b"", None


def export_save(save_path, xuid, data_dir, dest):
    """A .hodsave of this profile's save: savedata.dat plus its numbers.json (the numbering it is in), for another
    PC's "Import a save". An OpenHoD save (OPENHOD_UUID_CONTENT §4) goes whole, with no numbers.json: its OHMT chunk
    holds its numbering. What a conversion to the old format kept aside goes along (chunks.bin). -> {"path", "numbers": bool, "openhod": bool}."""
    saved = os.path.getmtime(save_path)
    with open(save_path, "rb") as f:
        data = f.read(MAX_SAVE + 1)
    openhod = _is_openhod(data)
    if len(data) != SAVE_SIZE and not openhod:
        raise RemapError("the save is %d bytes, not %d (or an OpenHoD save)" % (len(data), SAVE_SIZE))
    nums, filed = None, {}
    if openhod:
        whole = _whole(data, (migrate_snapshot(data_dir, xuid, save_path), _kept_chunks(save_path, xuid), None, _levels_path(save_path, xuid)),
                       filed=lambda record: old_characters(content_root_of(save_path, xuid), xuid, snapshot_path(data_dir, xuid, save_path),
                                                                  _kept_chunks(save_path, xuid), record))
        data = whole[0] if whole else data
    else:
        settle_levels(migrate_snapshot(data_dir, xuid, save_path), _levels_path(save_path, xuid), sha256(data))
        snap = load_snapshot(migrate_snapshot(data_dir, xuid, save_path))
        nums, filed = _own_characters(save_path, xuid, resolve_pending(snap, sha256(data)), data)
    tmp = dest + ".%s.tmp" % uuid.uuid4().hex[:6]
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr(BUNDLE_SAVE, data)
            if nums is not None:
                z.writestr(BUNDLE_NUMBERS, _json_bytes({"version": SNAPSHOT_VERSION, "numbers": nums,
                                                        "save_sha256": sha256(data), "updated": _now()}))
            ext = None if openhod else _kept_chunks(save_path, xuid)
            if ext and os.path.isfile(ext):
                z.write(ext, BUNDLE_CHUNKS)
            levels = None if openhod else _levels_path(save_path, xuid)
            if levels:
                if os.path.isfile(levels):
                    z.write(levels, BUNDLE_LEVELS)
                else:
                    z.writestr(BUNDLE_LEVELS, _levels_bytes(xuid, {}))
            if filed:   # (the characters without a seat are not in the save)
                from . import charsave
                z.writestr(BUNDLE_ROWS, charsave.encode_file({u: dict(e, rows=e["rows"].hex()) for u, e in filed.items()}))
            info = {"version": 1, "xuid": xuid.upper(), "exported": _now(), "saved": saved}
            if openhod:
                info["openhod"] = True
            z.writestr(BUNDLE_INFO, _json_bytes(info))
        saveio.replace(tmp, dest)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return {"path": dest, "numbers": nums is not None, "openhod": openhod}


def old_characters(root, xuid, record_path, ext, record, folder=None):
    """(the numbering with the seats as the old game last saved them, [(character uuid, rows, numbering)] of the characters without a seat)
    beside a save OpenHoD took over (saveconvert.taken_over): its list of characters is of the save before that, so it counts when it
    is newer than the record. folder: the hodmods folder (default the content root's). Raises OSError."""
    from . import charsave, modstores
    listing, sha, have, since = os.path.join(os.path.dirname(record_path), charsave.CHARACTERS_FILE), "", set(), ""
    if os.path.isfile(ext):   # (a file from before then is an old life)
        with open(ext, "rb") as f:
            have, since = _kept_characters(_read_chunks(f.read()), os.path.getmtime(ext))
    try:
        if os.path.getmtime(listing) > os.path.getmtime(record_path):
            with open(listing, "rb") as f:
                sha = str(json.loads(f.read().decode("utf-8")).get("save_sha256") or "")
    except (FileNotFoundError, ValueError, AttributeError):
        pass
    nums, filed, _notes = charsave.rows_in(folder or modstores.base(root), xuid, listing, sha, record, have, since)
    return nums, [f[:3] for f in filed]


def _characters_of_backup(src, record):
    record_path, ext, rows, _levels = _beside(src)
    if not is_profile(rows):
        return record, []
    return old_characters(None, rows, record_path, ext, record, os.path.dirname(os.path.dirname(os.path.dirname(record_path))))


def _whole(data, beside, identity_path=None, chapters_here=None, filed=None):
    """saveconvert.taken_over of an OpenHoD save with these files beside it (_beside's), or None."""
    from . import saveconvert
    if None in (beside[1], beside[3]) or not _is_openhod(data):
        return None
    try:
        ident = {n: u for u, n in chapters_here.items()} if chapters_here is not None else \
            saveconvert.read_identity(identity_path if identity_path and os.path.isfile(identity_path) else None)
        return saveconvert.taken_over(data, beside[0], beside[1], beside[3], ident, filed=filed)
    except (saveconvert.ConvertError, ValueError, struct.error):   # (a chunk of a newer game's: the save as it is)
        return None


def _save_size_ok(n):
    return n == SAVE_SIZE or SAVE_SIZE < n <= MAX_SAVE


def read_bundle(src):
    """A save to import -> (save bytes, numbers or None): a .hodsave (with its numbers.json when it has one) or a
    bare savedata.dat (no record). The save is a stock one (15,104 bytes) or an OpenHoD one (the stock block plus a
    well-formed extension area; its numbers.json, if any, is not used: OHMT holds its numbering). Raises RemapError."""
    try:
        if zipfile.is_zipfile(src):
            with ziputil.SafeZip(src) as z:
                names = set(z.namelist())
                if BUNDLE_SAVE not in names:
                    raise RemapError("this file holds no savedata.dat")
                if not _save_size_ok(z.getinfo(BUNDLE_SAVE).file_size):
                    raise RemapError("its savedata.dat is not %d bytes (or an OpenHoD save)" % SAVE_SIZE)
                data = z.read(BUNDLE_SAVE)
                nums = None
                if BUNDLE_NUMBERS in names:
                    if z.getinfo(BUNDLE_NUMBERS).file_size > 8 << 20:
                        raise RemapError("its numbers.json is too big")
                    try:
                        d = json.loads(z.read(BUNDLE_NUMBERS).decode("utf-8"))
                    except (ValueError, UnicodeDecodeError):
                        raise RemapError("its numbers.json is damaged") from None
                    nums = read_snapshot_data(d, "its numbers.json")["numbers"]
        else:
            if not _save_size_ok(os.path.getsize(src)):
                raise RemapError("a save file is %d bytes (or more for an OpenHoD save); this one is %d"
                                 % (SAVE_SIZE, os.path.getsize(src)))
            with open(src, "rb") as f:
                data, nums = f.read(MAX_SAVE + 1), None
            whole = _whole(data, _beside(src), filed=lambda record: _characters_of_backup(src, record))
            data = whole[0] if whole else data
            if len(data) == SAVE_SIZE:   # (a backup of the tools: its record is with it)
                try:
                    nums = resolve_pending(load_snapshot(_beside(src)[0]), sha256(data))
                except RemapError:   # (damaged: as a save without one)
                    nums = None
    except (OSError, zipfile.BadZipFile) as e:
        raise RemapError("the save could not be read (%s)" % e) from None
    if len(data) != SAVE_SIZE and not _is_openhod(data):
        raise RemapError("the save is not %d bytes, nor an OpenHoD save (a damaged extension area?)" % SAVE_SIZE)
    if len(data) != SAVE_SIZE:
        nums = None   # (an OpenHoD save's numbering is its OHMT chunk)
    return data, nums


def _import_form(data, nums, cur, identity_path, openhod_install, root, xuid, chunks=(), filed=(), levels=None):
    """The bytes to put in place, the numbering to record (None: none) and notes, for import_save. OpenHoD-aware
    (T-modloader-fork-import-save; OPENHOD_UUID_CONTENT §4.6): a stock save going onto a profile whose save is an
    OpenHoD one is converted to OpenHoD (saveconvert: OHMT and OHIT from its numbers.json, chapters 12-32 by
    identity.txt into CHUU), never left for the proxy route's remap; an OpenHoD save is kept whole and gets no
    numbers.json (its OHMT holds its numbering), except on a copy that is not OpenHoD (openhod_install False), where it
    is converted to stock afterwards (convert_after). levels: _levels_to_import's. -> (bytes, nums, notes, openhod, convert_after)."""
    from . import saveconvert
    if len(data) != SAVE_SIZE:
        if openhod_install is False:
            if root is None:
                raise RemapError("an OpenHoD save, and this game is not OpenHoD: convert it to stock on an OpenHoD copy "
                                 "first (the save's folder is not in the game's layout, so it can't be converted here)")
            try:   # (every read the conversion makes, done before anything is written: refused here, not after)
                saveconvert.plan_to_stock(data, saveconvert.read_identity(identity_path),
                                          {}, xuid)   # (what is beside the replaced save goes aside with it)
            except (saveconvert.ConvertError, OSError, ValueError) as e:
                raise RemapError("the OpenHoD save can't be converted to stock for this game (%s)" % e) from None
            return data, None, [], True, True
        return data, None, ["an OpenHoD save: imported whole (its extension area keeps mod items, kills and chapter "
                            "records by UUID)"], True, False
    if not _is_openhod(cur) and not (filed and openhod_install):   # (characters without a seat have no place in a stock save)
        return data, nums, [], False, False
    if not nums and {c[0] for c in chunks} & {saveconvert.OHMT, saveconvert.OHIT, saveconvert.OHEQ}:
        # (converted without its numbers, only the counts kept aside would stand: the next start numbers it)
        return data, nums, ["a stock save without its record of numbers: the next start converts it"], False, False
    try:
        ident = saveconvert.read_identity(identity_path)
        out, report = saveconvert.plan_to_openhod(data, list(chunks), ident, levels or {}, nums, filed)
    except (saveconvert.ConvertError, OSError, ValueError) as e:
        raise RemapError("the stock save could not be converted for OpenHoD (%s)" % e) from None
    if out == data:
        return data, nums, ["a stock save on an OpenHoD profile: nothing of it needs OpenHoD's extension area; "
                            "imported as it is"], False, False
    return out, None, ["a stock save converted for OpenHoD: " + "; ".join(report)], True, False


def _move_aside(path, to, tries=10):
    """os.replace, tried for 2 s while another program holds the file."""
    for n in range(tries):
        try:
            return os.replace(path, to)
        except OSError:
            if n == tries - 1:
                raise
            time.sleep(0.2)


def _file_characters(root, xuid, filed, gone):
    """gone: every character the save to import has: the entries this profile has of them are the replaced save's, and the old route
    would seat that life again, or a conversion take it for the longer one. They are left out (each changed file is kept beside itself).
    -> ({path: (its bytes now or None, its new entries)}, [damaged files, left alone]) to file the characters without a seat that came with a save which stays a
    stock one: each in the place of the entry this profile has of it (the replaced save's: its backup has that one), else in the folder
    for characters whose mod isn't known. The old route looks in the mod's own folder first, so there is never a second one. Nothing
    is written here. Raises OSError, or CharSaveError for a damaged file."""
    from . import charsave, modstores
    folder, other = modstores.base(root), charsave.rows_path(root, None, xuid)
    names = sorted(n for n in (os.listdir(folder) if os.path.isdir(folder) else ()) if n.upper().endswith(modstores.SAVES_SUFFIX.upper()))
    paths, files, was, bad = [os.path.join(folder, n, xuid.upper(), charsave.ROWS_FILE) for n in names] + [other], {}, {}, []
    for p in list(paths):
        charsave._readable(p)
        try:
            files[p] = charsave.load_file(p)
        except charsave.CharSaveError as e:
            if p == other and filed:
                raise
            paths.remove(p)   # (left as it is: only its own characters can't be told)
            bad.append(str(e))
            continue
        if os.path.isfile(p):
            with open(p, "rb") as f:
                was[p] = f.read()
    changed = set()
    for u in gone - {f[0] for f in filed}:
        for p in paths:
            if files[p].pop(u, None):
                changed.add(p)
    for u, rows, items in filed:
        at = [p for p in paths if u in files[p]] or [other]
        files[at[0]][u] = {"rows": rows, "items": items, "seat": None, "written": _now(),
                           "name": charsave.UNCLAIMED + "another PC with no record" if items is None else ""}
        for p in at[1:]:
            del files[p][u]
        changed.update(at)
    return {p: (was.get(p), files[p]) for p in sorted(changed)}, bad


def _move_levels(data, new, old, after, path, notes):
    """The {chapter number: record} chapters.json at `path` gets when a level's number changes and the old or the new one is above 32
    (else None): plan() moves only the ones in the save's own block. `new` (the save's new bytes) gets the ones that come to a number
    up to 32, and loses the ones that leave it. data, old: the save and its numbering before; after: the numbering now. A level whose
    number another one has now (it was taken out), or that has one above 99, which the old game has no place for, keeps its records at
    a free number, and `after` names it there."""
    from . import saveconvert
    b, n = (old or {}).get("chapter") or {}, after.setdefault("chapter", {})
    if not b:
        return None
    try:
        recs = saveconvert.read_chapters_json(path)
    except (saveconvert.ConvertError, ValueError, TypeError, AttributeError) as e:
        os.replace(path, saveconvert.aside_name(path, "damaged"))
        notes.append("the records of levels above 32 could not be read and were set aside (%s)" % e)
        recs = {}

    def at(o):   # (record, music or None) before
        return saveconvert.stock_record(data, o) if o <= CHAPTERS else (recs.get(o), None)
    moved = {}
    for u, o in sorted(b.items(), key=lambda e: (e[1], e[0])):
        m = n.get(u)
        if m is None or m > saveconvert.LAST:
            r = at(o)[0] if o <= saveconvert.LAST else None
            if r is None or saveconvert.is_default(r):
                continue
            used = {x for v, x in n.items() if v != u}
            free = [x for x in [o, *range(saveconvert.LAST, CHAPTERS, -1)] if x > CHAPTERS and x not in used and (x == o or x not in recs)]
            if not free:
                notes.append("the records of a level that was taken out have no place in the old game any more: the backup has them")
                continue
            m = n[u] = free[0]
        if m != o and max(o, m) > CHAPTERS and o <= saveconvert.LAST:
            moved[u] = (o, m)
    if not moved:
        return None
    out = {x: r for x, r in recs.items() if x not in {o for o, _m in moved.values()}}
    for u, (o, m) in sorted(moved.items()):
        r, music = at(o)
        if o <= CHAPTERS and o not in n.values():
            _put_level(new, o, None)
        if m > CHAPTERS:
            if r and not saveconvert.is_default(r):
                out[m] = r
            else:
                out.pop(m, None)
        else:
            _put_level(new, m, r, music)
    return out


def _file_sha(path):
    try:
        with open(path, "rb") as f:
            return sha256(f.read())
    except FileNotFoundError:
        return ""


def settle_levels(snap_path, levels_path, save_sha):
    """Finishes a start's change of the records above 32 that was cut off (_move_levels: chapters.json is written after the save and
    before the record): the pending entry holds the whole new file and what the old one was. Before anything reads the two together.
    Raises RemapError or OSError."""
    snap = load_snapshot(snap_path)
    pend = (snap or {}).get("pending")
    if pend and pend.get("import") and save_sha != pend["save_sha256_before"]:   # (an import cut off after the save: what is still
        for p, was in pend.get("beside", {}).items():   # beside it is the replaced save's, and its backup has it)
            if os.path.isfile(p) and _file_sha(p) == was:
                from . import saveconvert
                _move_aside(p, saveconvert.aside_name(p, "replaced"))
        if pend["to"] is None:
            saveio.remove(snap_path)
        else:
            write_snapshot(snap_path, pend["to"], save_sha)
        return
    if not pend or pend.get("levels") is None or levels_path is None:
        return
    if save_sha == pend["save_sha256_before"] and not pend["alone"]:
        return   # (cut off before the save was written: nothing is changed yet)
    text = pending_levels(snap, levels_path, save_sha)
    if text is not None:
        _write_atomic(levels_path, text.encode("utf-8"))
    write_snapshot(snap_path, pend["to"], save_sha)


def mark_converted(snap_path, before):
    """For a save that is converted for OpenHoD while its record can't be set aside: the record says that it is used up, if that can be
    written. (If not, the next start brings the same things in once more, which takes nothing away.) before: the save's old bytes. The
    file keeps its time (old_characters tells by it which list of characters is newer)."""
    try:
        at, snap = os.path.getmtime(snap_path), load_snapshot(snap_path)
        pend = (snap or {}).get("pending") or {}
        if pend.get("converted") or (pend.get("import") and sha256(before) != pend["save_sha256_before"]):
            return   # (used up already; or an import whose clean-up is still to come: settle_levels needs its entry)
        nums = resolve_pending(snap, sha256(before))
        if nums is not None:
            write_snapshot(snap_path, nums, snap["save_sha256"], pending={"to": nums, "save_sha256_before": sha256(before), "converted": True})
            os.utime(snap_path, (at, at))
    except (OSError, RemapError):
        pass


def drop_unfinished_to_stock(snap_path):
    """For an OpenHoD save: a "to stock" that was cut off before the save was written (saveconvert.to_stock) never happened, whatever was played
    since: its pending change goes, and the record is as before it. Raises RemapError or OSError."""
    snap = load_snapshot(snap_path)
    if not ((snap or {}).get("pending") or {}).get("to_stock"):
        return
    if snap["numbers"] is None:
        saveio.remove(snap_path)
    else:
        write_snapshot(snap_path, snap["numbers"], snap["save_sha256"])


def _put_level(data, n, r, music=None):
    """A level's record at chapter n (1-32) of the block; r None: none."""
    r = r or {"cleared": (0, 0), "high_score": (NO_SCORE, NO_SCORE), "best_time": (NO_TIME, NO_TIME)}
    keys, flags = music or ((0, 0, 0), (0, 0, 0))
    struct.pack_into(">2i", data, HIGH_SCORE + 8 * (n - 1), *r["high_score"])
    struct.pack_into(">2i", data, BEST_TIME + 8 * (n - 1), *r["best_time"])
    data[CLEARED + 2 * (n - 1):CLEARED + 2 * n] = bytes(r["cleared"])
    struct.pack_into(">3I", data, MUSIC + 12 * (n - 1), *keys)
    data[MUSIC_SET + 3 * (n - 1):MUSIC_SET + 3 * n] = bytes(flags)


def _resolved(snap_path, sha):
    """The numbering the save with this sha256 is in, None without a record that can be read."""
    try:
        return resolve_pending(load_snapshot(snap_path), sha)
    except RemapError:
        return None


def import_save(src, save_path, xuid, data_dir, identity_path=None, openhod_install=None, chapters_here=None):
    """Put another PC's save in place of this profile's (the game closed): the current one is kept in save_backups,
    and its numbers.json becomes the imported one's (a bare savedata.dat: no record), so the next start remaps it into
    this PC's numbers. Interrupted, the next start's pending check tells which one is in place.
    OpenHoD (OPENHOD_UUID_CONTENT §4.6): a stock save onto a profile whose save is an OpenHoD one is converted to
    OpenHoD (identity_path: the game's hodmods\\identity.txt, chapters 12-32 by UUID); an OpenHoD save is kept whole
    with no numbers.json, and on a copy that is not OpenHoD (openhod_install False) converted to stock (its extension
    area kept aside in hodmods\\_save_ext, numbers.json from its OHMT). chapters_here: {level uuid: chapter number} of this PC (without
    it identity_path's; the old route has no such file). -> {"backup", "numbers": bool, "openhod":
    bool, "notes": [...]}."""
    data, nums = read_bundle(src)
    raw, kept_at = _bundle_chunks(src) if len(data) == SAVE_SIZE else (b"", None)
    chunks = _read_chunks(raw) if raw else ()
    saved, cur_saved = _bundle_time(src), os.path.getmtime(save_path)
    snap_path = migrate_snapshot(data_dir, xuid, save_path)
    with open(save_path, "rb") as f:
        cur = f.read(MAX_SAVE + 1)
    try:
        whole = _whole(cur, (snap_path, _kept_chunks(save_path, xuid), None, _levels_path(save_path, xuid)), identity_path, chapters_here,
                       lambda record: old_characters(content_root_of(save_path, xuid), xuid, snap_path, _kept_chunks(save_path, xuid), record))
        if whole is None:
            settle_levels(snap_path, _levels_path(save_path, xuid), sha256(cur))
    except RemapError:   # (a record that can't be read: as none, below)
        pass
    except OSError as e:
        raise RemapError("a change of your save that was cut off could not be finished (%s)" % e) from None
    try:
        nums, filed, told = _characters_beside(src, data, nums, chunks, kept_at) if len(data) == SAVE_SIZE else (nums, [], [])
    except OSError as e:
        raise RemapError("the characters kept with the save can't be read now (%s): try again" % e) from None
    old, stock, ident, levels, more = whole[2] if whole else _resolved(snap_path, sha256(cur)), len(data) == SAVE_SIZE, {}, {}, []
    if stock:
        from . import saveconvert
        try:
            ident = {n: u for u, n in chapters_here.items()} if chapters_here is not None else saveconvert.read_identity(identity_path)
            levels, more = _levels_to_import(src, nums, ident, save_path, xuid, old, cur)
        except (saveconvert.ConvertError, OSError) as e:
            raise RemapError("the save could not be read (%s)" % e) from None
    data, nums, notes, openhod, convert_after = _import_form(data, nums, cur, identity_path, openhod_install,
                                                             content_root_of(save_path, xuid), xuid, chunks or (), filed, levels)
    recs = {}
    if stock and not openhod:
        data, nums, recs = _place_levels(data, nums, levels, ident, chunks)
    rows_files = {}
    if content_root_of(save_path, xuid):
        from . import charsave, saveconvert
        inside = saveconvert.split_save(data)[1] or []
        gone = _kept_characters([*(chunks or ()), *inside], None)[0] | _kept_characters(inside, None)[0] | set((nums or {}).get(charsave.KIND) or {})
        try:
            rows_files, bad = _file_characters(content_root_of(save_path, xuid), xuid, filed if stock and not openhod else [], gone | {f[0] for f in filed})
            more = [*more, *("a characters' file beside your save was left as it is: %s" % e for e in bad)]
        except charsave.CharSaveError as e:
            raise RemapError("the characters without a seat have no place to go: %s" % e) from None
        except OSError as e:
            raise RemapError("the characters' files can't be read now (%s): try again" % e) from None
    notes = [*told, *more, *notes]
    cur_sha = sha256(cur)
    try:
        if whole and whole[0] != cur:   # (the bytes themselves, too)
            _saved_at(_backup(data_dir, xuid, cur, "import-as-it-was"), cur_saved)
        backup = _backup(data_dir, xuid, whole[0] if whole else cur, "import")
        _saved_at(backup, cur_saved)   # (imported again it is as old as it is)
        ext = _kept_chunks(save_path, xuid)
        held = ext is not None and os.path.isfile(ext)
        beside = _levels_path(save_path, xuid)
        moving = [ext] if held else []
        if beside is None:
            recs = {}
        elif os.path.isfile(beside) and (whole or convert_after or not (openhod and _is_openhod(cur))):
            moving.append(beside)
        try:
            _keep_beside(backup, save_path, xuid, old, cur)
        except ValueError as e:
            raise OSError("its backup could not be made: %s" % e) from None
        # (what belongs to the replaced save is with its backup now, and comes back with it)
        from . import saveconvert
        new_ext = ext if chunks and ext is not None and not openhod else None
        fresh = [p for p in (new_ext, beside if recs else None) if p and not os.path.isfile(p)]   # (not there before)
        moved = []
        # (the backups are made: refused before here, nothing is written that a later start could take for an import)
        write_snapshot(snap_path, old, cur_sha,
                       pending={"to": nums, "save_sha256_before": cur_sha, "import": True, "beside": {
                           p: _file_sha(p) for p in (_kept_chunks(save_path, xuid), _levels_path(save_path, xuid)) if p and os.path.isfile(p)}})
        try:
            _write_atomic(save_path, data)
            for p in moving:
                to = saveconvert.aside_name(p, "replaced")
                _move_aside(p, to)
                moved.append((p, to))
            if recs:
                _write_atomic(beside, _levels_bytes(xuid, recs))
            for p, (was, entries) in rows_files.items():
                if was is not None:
                    _write_atomic(saveconvert.aside_name(p, "replaced"), was)
                charsave.write_file(p, entries)
            if new_ext:
                _write_atomic(new_ext, raw)
                if kept_at is not None:   # (when it was kept: charsave.kept_rows tells older rows by it)
                    os.utime(new_ext, (kept_at, kept_at))
            if nums is None:
                saveio.remove(snap_path)
            else:
                write_snapshot(snap_path, nums, sha256(data))
        except (OSError, RemapError) as e:   # (never the imported save with the replaced one's: that one stays, itself first)
            def gone(p):
                if os.path.isfile(p):
                    saveio.remove(p)
            undo = [lambda: _write_atomic(save_path, cur), lambda: _saved_at(save_path, cur_saved)]
            undo += [lambda p=p, b=b: _write_atomic(p, b) if b is not None else gone(p) for p, (b, _e) in rows_files.items()]
            undo += [lambda p=p: gone(p) for p in fresh] + [lambda p=p, to=to: _move_aside(to, p) for p, to in moved]
            undo.append(lambda: gone(snap_path) if old is None else write_snapshot(snap_path, old, cur_sha))
            for step in undo:
                try:
                    step()
                except OSError:   # (the others all the same; what was moved stays beside its place)
                    pass
            raise OSError(saveio.plain(e)) from None
        _saved_at(save_path, saved)
        if new_ext:
            notes.append("what this save has only for OpenHoD (kept aside when it was converted to the old format) came along")
        elif raw and chunks is None:
            notes.append("what was kept aside with this save for OpenHoD is damaged and was left out")
        elif held and not raw and not openhod:
            notes.append("what the replaced save has only for OpenHoD is kept beside its backup: import that file "
                         "(%s) to have it back" % os.path.basename(backup))
    except OSError as e:
        raise RemapError("the save could not be imported (%s)" % saveio.plain(e)) from None
    if convert_after:
        from . import saveconvert
        try:
            notes.append("an OpenHoD save converted to stock for this game: " + "; ".join(
                saveconvert.to_stock(save_path, content_root_of(save_path, xuid), xuid, identity_path)))
        except (saveconvert.ConvertError, OSError, ValueError) as e:
            raise RemapError("the OpenHoD save was imported but could not be converted to stock (%s); the save you "
                             "had is in %s" % (e, backup)) from None
        _saved_at(save_path, saved)   # (written anew just now)
        snap = load_snapshot(snap_path)
        nums, openhod = (snap or {}).get("numbers"), False
    return {"backup": backup, "numbers": nums is not None, "openhod": openhod, "notes": notes}
