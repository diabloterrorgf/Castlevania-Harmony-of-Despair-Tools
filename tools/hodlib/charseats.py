"""Character seats: the game ids 12-15 the Mod Loader hands to new characters at each start, by character UUID
(docs/research/CHARACTER_SLOTS_DESIGN.md §3, piece S1; the user's decisions CS-1..CS-4).

Id 16 is the base game's Axe Armor (hidden from the select list, refused by the equipment readers), so the seats are
12, 13, 14 and 15: four. A character is an entry of its mod's "characters" block (manifest S2) with its own UUID; every
key here is that UUID, names are display text only.

The rule (per start, deterministic from the set of characters that are on, the same on every PC with that set):
  1. a pinned character takes its pin; a pin's seat is kept for it whether its mod is on or off. No character is
     pinned after 0.7.1 (PINS is empty): the compiled Nathan's pin to 12 was dropped once the host Nathan replaced
     him (Dana's request, the user's OK 2026-12-04), so 12 is a seat like 13-15 and four new characters fit;
  2. every other character, in UUID order (the 128-bit value, not the mod order), takes its entry's preferred
     "seat" when that is free, otherwise the lowest free seat; nothing from this PC's history goes in;
  3. a mod is seated whole or not at all: mods are taken in the order of their first character's UUID, and each one
     joins only when steps 1-2 over the mods taken so far plus it give every character a seat; a mod that doesn't
     fit is incompatible for this start (never silently dropped), and a later mod that fits still joins. The seats
     are steps 1-2 over the mods that joined, so they depend only on the set that is on.
  4. the roster (docs/research/CHARACTER_ROSTER_DESIGN.md §2 R-a, §7; only when the placed HoD proxy carries the mark
     `hodroster 1`, assign(roster=True)): a mod step 3 leaves out is **benched** instead of incompatible when each of
     its characters is on a character host whose template a seated character has (the seats' templates: the seated
     characters' hosts) and the bench has room (at most 15 characters). Bench characters get the parking ids 17, 18,
     ... in UUID order (17-31: the id mask's limit); the proxy swaps them onto a seat of their template on the
     character-select screen. With an older proxy the step-3 refusal stands.

A mod refers to a character wherever it writes a number (recipe params, feature settings, behaviour rows):
{"character": "<uuid>", "as": "id" | "bit" | "index" | "base"} (+ "plus": n with "base"; "name" for messages; a
reference to another mod's character gives "tested": the seat it was made with). "id" is the seat (12-15), "bit" the
equipment-permission bit 1 << (id - 1), "index" id - 1 (save rows, menu art NN), "base" the seat's player-module
image base (+ "plus": a vtable's offset in the module). For a benched character (rule step 4): "id" its parking id
(17-31), "index" parking id - 1 (its menu art NN), "base" the base of the first seat holding its template (the
module it plays on after a swap), "bit" the bits of every seat holding its template (the seats it can be swapped
onto). Seats.resolve gives this start's numbers (hodmod check(slots=));
probe gives the numbers the mod was made with.

identity.json "numbers"."character" = {uuid: seat} of this start (record(), at before_start with Catalog.update): for
display and the build caches only. The save move (S6) never reads it: each save's holder comes from that save's own
snapshot.
"""
import uuid

from . import identity

KIND = "character"                 # (the identity.json "numbers" kind and the catalog's kind word)
SEATS = (12, 13, 14, 15)           # (16 is Axe Armor's: CHARACTER_SLOTS §2)
FIRST, LAST = SEATS[0], SEATS[-1]
BASES = {12: 0x836C0000,           # (the gap after the official player images, the compiled Nathan's base before:
         #                          every official player module fits its room, playermodule.SLOTS[12])
         13: 0x85700000, 14: 0x85900000, 15: 0x85B00000}   # (the pool, §4: 0x85700000 + (seat - 13) * 0x200000)
SLOT_SIZE = 0x200000               # (one pool slot: the largest official player image and its call table)
AS = ("id", "bit", "index", "base")
REF_KEYS = {"character", "as", "plus", "name", "tested"}
ENTRY_KEYS = {"uuid", "name", "seat", "pin", "hidden", "equips", "weapon_sprites"}   # (what this module reads of a
#   "characters" entry; the rest is S2's. hidden, equips and weapon_sprites: OpenHoD only, OPENHOD_UUID_CONTENT §4a.3,
#   OPENHOD_CHAR_MODULES.md §6)
EQUIPS_KEYS = ("like", "items", "kinds")   # (a character's "equips": forkchars.equips_decl)
MAX_EQUIPS_ITEMS = 4096
MAX_PER_MOD = 256                  # (no limit of the game's, as hodmod2.MAX_CHARACTERS: only so that a broken file is
#                                    refused. On OpenHoD characters need no seat; with seats, assign() refuses a mod with
#                                    more of them than the game has)
PARKING = tuple(range(17, 32))     # (bench parking ids, CHARACTER_ROSTER_DESIGN §7: 17.. in UUID order, the id mask's
#                                    limit 31; 16 stays Axe Armor's)
MAX_NAME = 80

NATHAN = "6e55c659-a89a-5382-a312-6a40a141cc7b"   # (the compiled Nathan's character, retired: v5(his mod bdfa65ec-...,
#                                                   "character/nathan"); stored as it is, kept for his saves (charsave))
PINS = {}                          # (built-in characters only: {uuid: seat}. The compiled Nathan's pin to 12 (up to
#                                    0.7.1) was dropped after 0.7.1: his rows move like anyone's, charsave)
BUILTIN = frozenset({NATHAN})      # (character UUIDs only the mods that come with the tools may carry)


class SeatError(ValueError):
    pass


def _int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def _check_pins():
    seats = list(PINS.values())
    if len(set(seats)) != len(seats) or any(s not in SEATS for s in seats) or \
            any(identity.parse(u) != u for u in PINS):
        raise SeatError("charseats.PINS: each pin is one seat 12-15, one character per seat, canonical uuids")


_check_pins()


def free_seats():
    """The seats no pin holds (all four: no pins after 0.7.1)."""
    return [s for s in SEATS if s not in PINS.values()]


def _seat_range(seats):
    if not seats:
        return "none"
    return "%d-%d" % (seats[0], seats[-1]) if seats == list(range(seats[0], seats[-1] + 1)) else \
        ", ".join(map(str, seats))


# ------------------------------------------------------------------ a mod's characters
def parse_block(v, what="characters", builtin=False):
    """[{"uuid", "name", "seat" (preferred, or None), "pin" (or None)}] from a mod's "characters" block (a list of
    entries). Reads uuid (required), name (display text), seat (preferred, 12-15) and pin (built-in mods only, and only
    the pin charseats.PINS gives that UUID); the entry's other keys (its package and def recipe, S2) are the caller's.
    SeatError on any refusal."""
    if not isinstance(v, list) or not v:
        raise SeatError("%s is a list of characters" % what)
    if len(v) > MAX_PER_MOD:
        raise SeatError("%s: %d characters in one mod (at most %d)" % (what, len(v), MAX_PER_MOD))
    out = []
    for i, e in enumerate(v):
        w = "%s entry %d" % (what, i + 1)
        if not isinstance(e, dict):
            raise SeatError("%s is an object" % w)
        if "uuid" not in e:
            raise SeatError("%s has no uuid (each character has its own)" % w)
        try:
            u = identity.parse(e["uuid"], w + " uuid")
        except identity.IdentityError as err:
            raise SeatError(str(err)) from None
        name = e.get("name", "")
        if not isinstance(name, str) or len(name) > MAX_NAME:
            raise SeatError("%s: name is text of at most %d characters" % (w, MAX_NAME))
        seat = e.get("seat")
        if seat is not None and (not _int(seat) or seat not in SEATS):
            raise SeatError("%s: seat is the preferred id, %s (16 is Axe Armor's)" % (w, _seat_range(list(SEATS))))
        pin = e.get("pin")
        if pin is not None:
            if not builtin:
                raise SeatError("%s: pin is for the built-in characters only" % w)
            if PINS.get(u) != pin:
                raise SeatError("%s: pin %r is not this character's (charseats.PINS gives it %s)" % (
                    w, pin, PINS.get(u, "none")))
        c = {"uuid": u, "name": name.strip(), "seat": seat, "pin": pin}
        if "hidden" in e:   # (OpenHoD's: only when given, so a proxy-route entry parses as it always did)
            if not isinstance(e["hidden"], bool):
                raise SeatError("%s: hidden is true or false" % w)
            c["hidden"] = e["hidden"]
        if e.get("equips") is not None:
            c["equips"] = parse_equips(e["equips"], w)
        if e.get("weapon_sprites") is not None:
            c["weapon_sprites"] = parse_weapon_sprites(e["weapon_sprites"], w)
        out.append(c)
    try:
        identity.check_unique([(c["uuid"], c["name"] or "entry %d" % (i + 1)) for i, c in enumerate(out)], what)
    except identity.IdentityError as err:
        raise SeatError(str(err)) from None
    return out


def parse_equips(v, what="character"):
    """A character's "equips" (OpenHoD, OPENHOD_UUID_CONTENT §4a.3; the proxy route ignores it): None, or
    {"like": official character uuid (its equipment-mask bit is used), "items": [item uuids it may equip],
    "kinds": [item kind words (itemslots.KINDS) whose every item it may equip]}, each key optional, canonical uuids.
    A character may equip an item when `like`'s bit is set, or the item is in `items`, or its kind is in `kinds`.
    SeatError on anything else; {} (no key) is kept as {} (nothing beyond what no `like` gives: no item)."""
    if v is None:
        return None
    if not isinstance(v, dict):
        raise SeatError("%s: equips is an object (%s)" % (what, ", ".join(EQUIPS_KEYS)))
    bad = sorted(set(v) - set(EQUIPS_KEYS))
    if bad:
        raise SeatError("%s: equips has no %s (it takes %s)" % (what, ", ".join(map(repr, bad))[:90],
                                                               ", ".join(EQUIPS_KEYS)))
    out = {}
    try:
        if "like" in v:
            out["like"] = identity.parse(v["like"], what + " equips.like")
        if "items" in v:
            if not isinstance(v["items"], list) or len(v["items"]) > MAX_EQUIPS_ITEMS:
                raise SeatError("%s: equips.items is a list of at most %d item uuids" % (what, MAX_EQUIPS_ITEMS))
            out["items"] = sorted({identity.parse(x, what + " equips.items") for x in v["items"]})
    except identity.IdentityError as err:
        raise SeatError(str(err)) from None
    if "kinds" in v:
        from . import itemslots   # (itemslots imports this module)
        k = v["kinds"]
        if not isinstance(k, list) or any(not isinstance(x, str) or x not in itemslots.KINDS for x in k):
            raise SeatError("%s: equips.kinds is a list of item kinds (%s)" % (what, ", ".join(itemslots.KINDS)))
        out["kinds"] = sorted(set(k))
    return out


OFFICIAL_CHARACTER_IDS = tuple(range(1, 12)) + (16,)   # (the fork's official character ids: 1-11 and Axe Armor's 16)


def parse_weapon_sprites(v, what="character"):
    """A character's "weapon_sprites" (OpenHoD, OPENHOD_CHAR_MODULES.md §6; the proxy route ignores it): None, or
    {"like": <official character uuid>}: the character's weapons draw with that official character's sprite slot of
    each weapon row (and its path forms), not the slot of the seat it runs in. Explicit only: no default from
    equips.like. SeatError on anything else, or a `like` that is not an official character's."""
    if v is None:
        return None
    if not isinstance(v, dict) or set(v) != {"like"}:
        raise SeatError("%s: weapon_sprites is {\"like\": <official character uuid>}" % what)
    try:
        like = identity.parse(v["like"], what + " weapon_sprites.like")
    except identity.IdentityError as err:
        raise SeatError(str(err)) from None
    if like not in {identity.official("character", n) for n in OFFICIAL_CHARACTER_IDS}:
        raise SeatError("%s: weapon_sprites.like is an official character's uuid (ids %s)" % (
            what, ", ".join(map(str, OFFICIAL_CHARACTER_IDS))))
    return {"like": like}


def _label(c):
    return c.get("name") or identity.short(c["uuid"])


# ------------------------------------------------------------------ one start's seats
class Seats:
    """One start's seats: at {character uuid: seat}, characters {uuid: entry}, owner {uuid: mod uuid}, mod_ids
    {mod uuid: mod id or title} (messages), errors {mod uuid: why it can't be on this start}, notes {mod uuid: [text]}
    (a preferred seat it didn't get). The roster (rule step 4): bench {character uuid: parking id 17-31}, templates
    {character uuid: its host template, for seated and benched characters on a host}."""

    def __init__(self):
        self.at, self.characters, self.owner, self.mod_ids = {}, {}, {}, {}
        self.errors, self.notes = {}, {}
        self.bench, self.templates = {}, {}

    def seat_templates(self):
        """{seat: template} of the seated characters on a host."""
        return {s: self.templates[u] for u, s in self.at.items() if self.templates.get(u)}

    def bench_seats(self, u):
        """The seats a benched character can be swapped onto (holding its template), lowest first."""
        t = self.templates.get(identity.parse(u))
        return sorted(s for s, x in self.seat_templates().items() if t and x == t)

    def bench_value(self, u, as_="id", plus=0):
        """A benched character's number (the module docstring's bench rule)."""
        u = identity.parse(u)
        pid, seats = self.bench[u], self.bench_seats(u)
        if as_ not in AS:
            raise SeatError("as is %s" % ", ".join(AS))
        if not seats:
            raise SeatError("the benched character %s has no seat of its template this start" % identity.short(u))
        if as_ == "id":
            return pid
        if as_ == "index":
            return pid - 1
        if as_ == "base":
            return BASES[seats[0]] + plus
        bits = 0
        for s in seats:
            bits |= 1 << (s - 1)
        return bits

    def numbers(self):
        """{uuid: seat}, ordered by seat: identity.json "numbers"."character" for this start."""
        return dict(sorted(self.at.items(), key=lambda kv: (kv[1], kv[0])))

    def holder(self, seat):
        return next((u for u, s in self.at.items() if s == seat), None)

    def info(self, u):
        u = identity.parse(u)
        if u in self.bench:
            return dict({"uuid": u, "seat": None, "bench": self.bench[u]},
                        **{a: self.bench_value(u, a) for a in AS})
        s = self.at[u]
        return {"uuid": identity.parse(u), "seat": s, "id": s, "bit": 1 << (s - 1), "index": s - 1,
                "base": BASES[s]}

    def resolve(self, v, mod_uuid, characters, what):
        """v with every character reference replaced by this start's number (item references are left for itemslots).
        mod_uuid / characters: the referring mod and its parsed block (None: it adds none). SeatError when a
        referenced character has no seat on this start."""
        own = {c["uuid"] for c in characters or []}

        def fn(ref):
            u, as_, plus, _t = _ref_parts(ref, characters, what)
            if u in self.bench:
                return self.bench_value(u, as_, plus)
            if u not in self.at:
                raise SeatError("%s: the character %s has no seat on this start (%s)" % (
                    what, _ref_name(ref, u), "this mod can't be on" if u in own else "its mod is off or not added"))
            return value(self.at[u], as_, plus)
        return walk(v, fn)


def assign(wanted, known=None, roster=False, templates=None):
    """wanted: [(mod uuid, mod id or title, [character])] of the mods that are on and otherwise compatible (characters
    as parse_block gives them; the order does not matter). known: the catalog (identity.Catalog) or None: a character
    UUID it knows as another kind is refused. roster: the placed proxy has the roster (rule step 4: a mod with no seat
    is benched); templates: {character uuid: host template} of the characters on a character host. -> Seats."""
    s = Seats()
    templates = {identity.parse(u): t for u, t in (templates or {}).items() if t}
    mods = {}
    for mod_uuid, mod_id, chars in wanted:
        mod_uuid = identity.parse(mod_uuid, "mod uuid")
        if mod_uuid in mods:
            raise SeatError("mod %s is given twice" % identity.short(mod_uuid))
        mods[mod_uuid] = [dict(c, uuid=identity.parse(c["uuid"], "character uuid")) for c in chars or []]
        s.mod_ids[mod_uuid] = mod_id
    by_char = {}
    for mod_uuid in sorted(mods, key=lambda u: uuid.UUID(u).int):
        for c in mods[mod_uuid]:
            if c["uuid"] == mod_uuid:
                s.errors.setdefault(mod_uuid, "its character %s has the mod's own uuid" % _label(c))
            by_char.setdefault(c["uuid"], []).append(mod_uuid)
            if known is not None and known.kind(c["uuid"]) not in (None, KIND):
                s.errors.setdefault(mod_uuid, "its character %s has the uuid of %s \"%s\" (a uuid copied onto "
                                    "another thing)" % (_label(c), known.kind(c["uuid"]),
                                                        known.name(c["uuid"]) or "?"))
            if PINS.get(c["uuid"]) != c.get("pin"):   # (a pin only from its built-in mod's entry: parse_block)
                s.errors.setdefault(mod_uuid, "its character %s %s" % (_label(c), "claims pin %s" % c["pin"]
                                    if c.get("pin") is not None else "has the uuid of a built-in character"))
    for cu, ms in by_char.items():   # (two mods with one character: a copy; neither runs until one is off)
        if len(ms) > 1:
            names = [str(s.mod_ids[m]) for m in ms]
            for m in ms:
                s.errors.setdefault(m, "its character %s is also in %s (one character, two mods: turn one off)" % (
                    identity.short(cu), " and ".join(n for n, x in zip(names, ms) if x != m)))
    full, ok = [], {}
    for m in sorted((m for m in mods if m not in s.errors and mods[m]),   # (rule step 3: whole mods, in the order of
                    key=lambda m: min(uuid.UUID(c["uuid"]).int for c in mods[m])):   # their first character's UUID)
        if _place(dict(ok, **{m: mods[m]}))[1] is None:
            ok[m] = mods[m]
        else:
            full.append(m)
    for m in [m for m in full if not roster and len(mods[m]) > len(SEATS)]:   # (no other mod's fault)
        s.errors[m] = ("it adds %d characters, and this game has %d character seats (%s): only OpenHoD takes more" % (
            len(mods[m]), len(SEATS), _seat_range(list(SEATS))))
        full.remove(m)
    at = _place(ok)[0]
    s.templates = {u: templates[u] for cs in mods.values() for u in (c["uuid"] for c in cs) if u in templates}
    if roster and full:   # (rule step 4: the bench)
        have = {templates[u] for u in at if templates.get(u)}
        benched, count = [], 0
        for m in full:
            cs = mods[m]
            bare = [c for c in cs if not templates.get(c["uuid"])]
            other = [c for c in cs if templates.get(c["uuid"]) and templates[c["uuid"]] not in have]
            if bare:
                s.errors[m] = ("all character seats (%s) are in use by %s, and its character %s can't wait on the bench "
                               "(only a character on a character host can be swapped in)" % (
                                   _seat_range(free_seats()), ", ".join(_holders(mods, at)), _label(bare[0])))
            elif other:
                s.errors[m] = ("all character seats (%s) are in use, and none holds a character of %s's template (%s) "
                               "this start, so it can't be swapped in: turn a seated one off" % (
                                   _seat_range(free_seats()), _label(other[0]), templates[other[0]["uuid"]]))
            elif count + len(cs) > len(PARKING):
                s.errors[m] = "the bench is full (%d characters wait there): turn one off" % len(PARKING)
            else:
                benched.append(m)
                count += len(cs)
        order = sorted((c["uuid"] for m in benched for c in mods[m]), key=lambda u: uuid.UUID(u).int)
        s.bench = {u: PARKING[i] for i, u in enumerate(order)}
        full = [m for m in full if m not in benched and m not in s.errors]
    holders = ", ".join(_holders(mods, at))
    for m in full:   # (the message names this start's final holders)
        s.errors[m] = "all character seats (%s) are in use by %s: turn one off" % (_seat_range(free_seats()), holders)
    s.at = at
    for m, cs in mods.items():
        if m in s.errors:
            continue
        for c in cs:
            s.characters[c["uuid"]], s.owner[c["uuid"]] = c, m
            if c["uuid"] in s.bench:
                s.notes.setdefault(m, []).append("%s waits on the bench (id %d): swap it in on seat %s on the "
                                                 "character-select screen" % (
                                                     _label(c), s.bench[c["uuid"]],
                                                     " or ".join(map(str, s.bench_seats(c["uuid"])))))
                continue
            if c.get("seat") is not None and at[c["uuid"]] != c["seat"] and c["uuid"] not in PINS:
                other = next((x for x, n in at.items() if n == c["seat"]), None)
                s.notes.setdefault(m, []).append("%s is on seat %d: its preferred seat %d is %s" % (
                    _label(c), at[c["uuid"]], c["seat"], "kept for %s" % _pin_name(c["seat"])
                    if c["seat"] in PINS.values() else "held by %s" % _label(_entry(mods, other))))
    return s


def _entry(mods, u):
    return next((c for cs in mods.values() for c in cs if c["uuid"] == u), {"uuid": u, "name": ""})


def _pin_name(seat):
    u = next(x for x, n in PINS.items() if n == seat)
    return "Nathan" if u == NATHAN else identity.short(u)


def _place(mods):
    """({character uuid: seat}, the mod of the first character in UUID order left without a seat, or None) for mods
    {mod uuid: [character]}: rule steps 1 and 2."""
    at = {}
    taken = set(PINS.values())       # (a pin's seat is its character's, on or off)
    rest = []
    for m, cs in mods.items():
        for c in cs:
            if c["uuid"] in PINS:
                at[c["uuid"]] = PINS[c["uuid"]]
            else:
                rest.append((uuid.UUID(c["uuid"]).int, c, m))
    for _n, c, m in sorted(rest, key=lambda r: r[0]):
        free = [x for x in SEATS if x not in taken]
        if not free:
            return at, m
        seat = c["seat"] if c.get("seat") in free else free[0]
        at[c["uuid"]] = seat
        taken.add(seat)
    return at, None


def _holders(mods, at):
    names = {}
    for cs in mods.values():
        for c in cs:
            names[c["uuid"]] = _label(c)
    return [names.get(u, identity.short(u)) for u, _s in sorted(at.items(), key=lambda kv: kv[1])] or ["nobody"]


def moved(previous, seats):
    """[(uuid, old seat, new seat)] of the characters whose seat differs from `previous` ({uuid: seat}, e.g. the last
    start's numbers.character): for the details pane and the build caches. A character new this start is not listed."""
    out = []
    for u, s in seats.numbers().items():
        old = (previous or {}).get(u)
        if _int(old) and old != s:
            out.append((u, old, s))
    return out


def record(path, seats):
    """identity.json: numbers.character = this start's seats, and each seated character seen in the catalog (kind
    "character", owner its mod). Catalog.update (other tools write "numbers" too). Run at before_start only; a scan
    computes without writing. Returns the saved catalog. IdentityError when the catalog can't be read or written."""
    nums = seats.numbers()

    def fn(c):
        n = c.other.get("numbers") if isinstance(c.other.get("numbers"), dict) else {}
        c.other["numbers"] = dict(n, **{KIND: nums})
        for u in list(nums) + sorted(seats.bench):   # (benched characters are seen too; their ids are not numbers)
            c.see(u, KIND, seats.characters.get(u, {}).get("name", ""), owner=seats.owner.get(u))
    return identity.Catalog.update(path, fn)


# ------------------------------------------------------------------ references
def is_ref(v):
    """A character reference: a dict whose "character" is text and that is no item reference (a key it doesn't know
    is refused by _ref_parts, not passed over as plain data)."""
    return isinstance(v, dict) and isinstance(v.get("character"), str) and "item" not in v


def has_refs(v):
    if is_ref(v):
        return True
    if isinstance(v, dict):
        return any(has_refs(x) for x in v.values())
    if isinstance(v, list):
        return any(has_refs(x) for x in v)
    return False


def walk(v, fn):
    """v with fn(ref) in place of each character reference (anything else, item references included, as it is)."""
    if is_ref(v):
        return fn(v)
    if isinstance(v, dict):
        return {k: walk(x, fn) for k, x in v.items()}
    if isinstance(v, list):
        return [walk(x, fn) for x in v]
    return v


def value(seat, as_="id", plus=0):
    if seat not in SEATS:
        raise SeatError("seat %r is not one of %s" % (seat, _seat_range(list(SEATS))))
    if as_ not in AS:
        raise SeatError("as is %s" % ", ".join(AS))
    return seat if as_ == "id" else 1 << (seat - 1) if as_ == "bit" else seat - 1 if as_ == "index" else \
        BASES[seat] + plus


def _ref_name(ref, u):
    n = ref.get("name")
    return n.strip() if isinstance(n, str) and n.strip() else identity.short(u)


def _ref_parts(ref, characters, what):
    """(uuid, as, plus, the seat it was made with) of a character reference; SeatError on a malformed one."""
    bad = sorted(set(ref) - REF_KEYS)
    if bad:
        raise SeatError("%s: a character reference has no %s (it takes %s)" % (
            what, ", ".join(map(repr, bad))[:90], ", ".join(sorted(REF_KEYS))))
    try:
        u = identity.parse(ref.get("character"), what + " character")
    except identity.IdentityError:
        raise SeatError("%s: character is a character's uuid (names are for display only)" % what) from None
    as_ = ref.get("as", "id")
    if as_ not in AS:
        raise SeatError("%s: as is %s" % (what, ", ".join(AS)))
    plus = ref.get("plus", 0)
    if "plus" in ref and (as_ != "base" or not _int(plus) or not 0 <= plus < SLOT_SIZE):
        raise SeatError("%s: plus is an offset 0-0x%X inside the module, with \"as\": \"base\" only" % (
            what, SLOT_SIZE - 1))
    if "name" in ref and (not isinstance(ref["name"], str) or len(ref["name"]) > MAX_NAME):
        raise SeatError("%s: name is the character's name as text" % what)
    own = next((c for c in characters or [] if c["uuid"] == u), None)
    if own is not None:
        if "tested" in ref:
            raise SeatError("%s: a reference to the mod's own character %s gives no tested seat (its entry's seat "
                            "is used)" % (what, _label(own)))
        tested = _place({"": characters})[0].get(u) or (free_seats() or [FIRST])[0]   # (the mod's own characters
        #                                                     seated together, as a start with only this mod gives them)
    else:
        tested = ref.get("tested")
        if u in PINS:
            if tested is not None and tested != PINS[u]:
                raise SeatError("%s: %s is pinned to seat %d (tested %r)" % (what, _ref_name(ref, u), PINS[u], tested))
            tested = PINS[u]
        elif tested is None:
            raise SeatError("%s: a reference to another mod's character gives the seat it was made with (tested)" %
                            what)
        elif not _int(tested) or tested not in SEATS:
            raise SeatError("%s: tested is a seat %s" % (what, _seat_range(list(SEATS))))
    return u, as_, plus, tested


def probe(v, characters, what):
    """v with every character reference replaced by the number it was made with (own: the pin, else the entry's
    preferred seat, else the first free seat; another mod's: its pin or tested). SeatError on a malformed one."""
    def fn(ref):
        _u, as_, plus, tested = _ref_parts(ref, characters, what)
        return value(tested, as_, plus)
    return walk(v, fn)


def ref_uuids(v, characters, what):
    """[character uuid] of the references in v (in order), checked as probe checks them."""
    out = []

    def fn(ref):
        out.append(_ref_parts(ref, characters, what)[0])
        return 0
    walk(v, fn)
    return out
