"""Item slots: items a mod adds (glyphs, spells, souls, weapons, armour, ...) get their indexes from the Mod Loader at each
start, so no two mods collide and no modder picks a number (docs/research/ITEM_SLOTS_SPEC.md).

A .hodmod names its items in an "item_slots" block (needs "item-slots"):

    "item_slots": [{"uuid": "b13f8b09-...", "id": "refectio", "kind": "glyph", "tested_index": 8,
               "from": "dlc:07/data/item/glyphset_dlc07.dat", "from_sha256": "...", "row": 0,
               "check": [[46, "u32", 32]], "set": [[40, "u16", 40]], "fill": [],
               "text": {"en": ["Refectio", "Slowly restores HP..."], "de": [...]}}]

and refers to them by UUID wherever it writes a number (recipe params, feature settings, behaviour rows):
{"item": "<item uuid>"} (its own) or {"item": "<item uuid>", "name", "kind": "glyph", "tested": 8} (another mod's),
with "as": "index" (default) | "id" (the global item id) | "ref" (type << 16 | index, the chest/stage form). Every
key here is an item's UUID (docs/research/UUID_IDENTITY_DESIGN.md §9.1); item ids are display text. A mod made before
UUIDs may still write {"item": "<id>"} / {"item": "<mod id>/<id>"} (legacy, identity.LEGACY_NAMES).
An item of a kind with a known character mask may name the characters that may use it, "characters":
[{"character": "<uuid>"}, ...] (charseats references, another mod's with "tested"): each start ORs their seat bits
into its mask (seat_bits; docs/research/charhost/HOST_CARDS_RE.md P1). On a seatless OpenHoD start there are no seat bits:
each named character's "equips" lists the item instead, and the mask stays as the row gives it (0 is fine then).

Per start: assign() gives every item of the mods that are on an index (kept from start to start in the registry,
<loader data>/item_slots.json, v2: by item UUID), plan_hosts() puts each run of indexes ("segment") in an official package that can hold
it, and build() makes the tables and their text after the last mod's files (the loader's own step "Item slots").
"""
import collections
import glob
import json
import os
import re
import struct
import uuid

from . import charseats, identity, pkgnum, recipes, txrc

Kind = collections.namedtuple("Kind", "name type set magic version size base count official text groups mask cast tried "
                                      "base_only", defaults=(False,))
# (docs/research/ITEM_SLOTS_SPEC.md §3: offsets from a row's start in the table-row layout, 16-byte header; official:
# every index the base game and the official DLC use, installed or not; tried: the game reads a DLC table of the kind
# (a base-only kind: the game reads rows appended to its base table); base_only: the game reads the kind from its base
# table only (martial arts, ITEM_SLOTS §10d), so the step appends the rows there and their text to the base banks)
KINDS = collections.OrderedDict((k.name, k) for k in (
    Kind("weapon", 3, "weaponset", "WEPN", 3, 150, 0x33, 500, 145, (0x3C, 0x40), (0, 1), 0x38, 1, True),
    Kind("armor", 4, "guardset", "GURD", 1, 78, 0x227, 1000, 250, (0x04, 0x08), (2, 3), 0x14, 0, True),
    Kind("subweapon", 5, "subweaponset", "SWPN", 3, 70, 0x60F, 100, 20, (0x26, 0x2A), (13, 14), 0x22, 2, True),
    Kind("soul", 6, "soulset", "SOUL", 1, 60, 0x673, 200, 90, (0x04, 0x08), (13, 14), 0x0C, 3, True),
    Kind("darkmagic", 7, "darkmagicset", "DKMG", 1, 62, 0x73B, 10, 5, (0x04, 0x08), (13, 14), 0x2E, 4, False),
    Kind("spell", 8, "learningset", "LERN", 1, 58, 0x745, 200, 26, (0x04, 0x08), (13, 14), 0x2E, 5, True),
    Kind("glyph", 9, "glyphset", "GLYP", 1, 62, 0x80D, 100, 8, (0x04, 0x08), (13, 14), 0x2E, 6, True),
    Kind("spirit", 10, "spiritset", "SPRT", 1, 62, 0x871, 50, 3, (0x04, 0x08), (13, 14), 0x2E, 7, False),
    Kind("beast", 11, "beast4set", "BST4", 1, 62, 0x8A3, 10, 5, (0x04, 0x08), (13, 14), 0x2E, 8, False),
    # (martial arts: read by the base table's header count, ids 0x8AD-0x910, so indexes up to 99; a character's
    # Martial Arts list shows at most 5 it may use: sub_8246E8E8, sub_823E42B0, ITEM_SLOTS §10d)
    Kind("martial", 12, "martialartsset", "MART", 1, 60, 0x8AD, 100, 11, (0x04, 0x08), (13, 14), 0x2C, 0, True, True),
    Kind("consumable", 13, "useset", "USEI", 1, 58, 0x911, 5000, 64, (0x04, 0x08), (4, 5), None, 0, True),
    Kind("special", 14, "specialset", "SPCL", 1, 54, 0x1C99, 1010, 12, (0x04, 0x08), (13, 14), None, 0, True),
))
# The lobby shop's row fields (docs/research/SHOP_RE.md §2.1): {kind: (shop class u16, price u32)} in the table-row
# layout (the game record's offsets + 4). The shop lists a row the character may use with class 1 (2: only while the
# game's unlock byte game+18142 is set) and a name; 0 is not sold. Only these kinds have both fields: special is never
# sold, martial is read from the base table only, the skill kinds have no price (they would be listed for free).
SHOP = {"weapon": (150, 52), "armor": (78, 70), "subweapon": (70, 30), "consumable": (58, 48)}
SHOP_CLASS = {"always": 1, "unlock": 2}
SHOP_MAX_PRICE = 99999999   # (the game's gold cap)
BY_MAGIC = {k.magic: k for k in KINDS.values()}
BY_SET = {k.set: k for k in KINDS.values()}
LANGS = ("de", "en", "es", "fr", "it", "ja")
CAPABILITY = "item-slots"
REGISTRY_FILE = "item_slots.json"
MAX_ITEMS = 64                      # (items in one mod)
MAX_CHARACTERS = 256                # (an item's "characters": as charseats.MAX_PER_MOD, only so that a broken file is refused)
CHAR_REF_KEYS = {"character", "name", "tested"}   # (an item's character reference: always its seat's bit, no "as")
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}\Z")
KEY_RE = re.compile(r"^([a-z0-9][a-z0-9-]{0,39})/([a-z0-9][a-z0-9-]{0,39})\Z")
REF_KEYS = {"item", "as", "kind", "tested", "name"}   # ("name": what the referring mod's author saw, for messages)
AS = ("index", "id", "ref")
REGISTRY_VERSION = 2   # (v2: keyed by item UUID; v1, "<mod id>/<item id>" keys, is migrated when read: ITEM_SLOTS §6)
# Extension ids (OpenHoD builds whose stamp lists EXT_FEATURE; docs/research/OPENHOD_MOVE_SLOTS.md §3.1, the fork's
# src/hod/items/items.h): an index at or past a kind's stock range (its count) is the id
# EXT_BASE + (type << EXT_SHIFT) + (index - count), so a kind takes up to count + EXT_SPAN indexes there. Elsewhere
# (the older PC build, the HoD proxy, older OpenHoD builds) an item's index stays below count.
EXT_FEATURE = "item-ext-ids"
EXT_BASE = 0x10000
EXT_SHIFT = 20
EXT_SPAN = 1 << EXT_SHIFT
# The per-item declarations an OpenHoD build reads from hodmods\items.json (OPENHOD_MOVE_SLOTS.md §4.2, §5; written by
# items_decls): the slot category ("slot", the kinds that have one to choose), the shot it fires and its motion.
SLOT_KINDS = {"glyph", "spell", "subweapon", "soul", "spirit", "beast", "darkmagic", "martial"}
SLOT_VALUES = ("skill", "special", "enchant")
SHOT_KINDS = {"glyph", "spell", "subweapon", "soul", "spirit", "beast", "darkmagic", "martial"}
# The shot type the game asks the shot registry with for each kind's cast (the fork's src/hod/items/items_shots.h,
# OPENHOD_MOVE_SLOTS.md §5.1: sub_824881C8): an item's "shot.type" must be its kind's, or the game never asks that key.
# Martial arts have no shot launcher (their moves are state requests), so a martial item declares no shot.
SHOT_TYPE = {"soul": 0, "subweapon": 1, "darkmagic": 2, "glyph": 3, "spirit": 6, "beast": 7, "spell": 8}
MOTIONS = ("cast", "throw")
# a weapon's equipment-menu page (OPENHOD_MOVE_SLOTS.md §4.4a (b)): a stock weapon category that has a page (the fork's
# items/wcat.cpp: sub_823E0A98's pages 3-20), or a new category's name (the menu lists such names after the stock pages)
MENU_CATEGORIES = (1, 2, 4, 5, 6, 7, 8, 9, 10, 11, 12, 14, 15, 16, 17, 18, 19, 20)
MENU_CATEGORY_NAME = 60   # bytes (UTF-8)
SHOT_NAME_RE = re.compile(r"^dllshot[A-Za-z0-9]{1,24}\Z")   # (a shot module's file name without .dll: moduleclone.NAME_RE)


# (a kind's stock range as the game's type table gives it, where it differs from KINDS' count: specials are type 14,
# ids 7321-8320; 8321-8330 are type 15, which no kind here names, so a "special" index 1000-1009 is never a special)
STOCK_RANGE = {"special": 1000}


def stock_range(kind):
    """The number of stock indexes of a kind: an index from here on is an extension index (items.h range(type))."""
    return STOCK_RANGE.get(kind, KINDS[kind].count)


def index_cap(kind, ext=False):
    """The first index a kind can't have: its stock range's end, or with extension ids that plus EXT_SPAN."""
    n = stock_range(kind)
    return n + EXT_SPAN if ext else n
# The glyphs mod's indexes before item slots (its versions 1-4 fixed them): saves made with it hold items 0x815/0x816.
# Keyed by the items' stored UUIDs (make_hodmods.BUILTIN_UUIDS: Refectio, Arma Custos).
SEED = {"glyph": {"b13f8b09-daa8-535d-96e0-7649388a674e": 8, "c58f9173-ee07-5a2e-a167-3384b99ca4fb": 9}}
SEED_OWNER = {u: "9e10c84c-f890-58aa-b863-e1243c9c6b46" for u in SEED["glyph"]}   # (the glyphs mod's UUID: its seed
#                                                                                   is never "gone" while it is here)
# Indexes the tools' own mods still fix by hand in their own tables (taken whether those mods are on or not, so an
# item never has to move when one is turned on), pinned to their mods' UUIDs: the CotM enemies' souls 116-118 and
# Lightning Orb (spell 26). (Shield Rod's weapon 0xA0 left it for an item_slots item, version 5: its old pin is a
# registry "former" pin its item takes over, _take_over_pin.) Each pin is an entry of the registry's "pins" with the UUID
# v5(mod uuid, "pin/<kind>/<index>") (pin_uuid). A mod moved onto item slots leaves this list.
_NATHAN, _COTM, _SHIELD_ROD = ("bdfa65ec-5776-56e0-aff3-5faf57048e5b", "df6aba9f-4ba9-5eed-968b-bc070f0fe895",
                               "f1e44835-7d51-5ac2-8150-fc467dbe4b53")
PINS = {"soul": {i: _COTM for i in (116, 117, 118)}, "weapon": {0x91: _NATHAN, 0x92: _NATHAN},
        "spell": {26: _COTM},
        "martial": {11: _NATHAN}}   # (Nathan's Tackle: his own base append, text 166, CHARACTER_SLOTS §7)
# (Nathan's Hunter Whip and Card Swap rows, weapons 0x91-0x92, stay in his own package's table: the loader's step
# would need an official package without a weapon table, and Simon's DLC, which he needs, has one: ITEM_SLOTS §10c.)
# Built-in item_slots items whose index never moves (character slots S8, ITEM_SLOTS §10c 3): Nathan's cards (souls
# 90-110). They are ordinary items of his mod (named by UUID, their table and text made by the loader's step), but
# always at these indexes, and the indexes are taken for every other item whether his mod is on or not: his compiled
# module and the proxy's nathan-dss compare these item ids (tools/nathanmodule/src/nathan_dss_state.h:11,
# nathan_dss_guest.h:131; the settings take only the first of each run), so the save remap (C2) can't move them.
# {item uuid: (mod uuid, kind, index)}, the UUIDs make_hodmods.BUILTIN_UUIDS stores for "item/soul/<id>".
_NATHAN_CARDS = (   # (souls 90-110 in order; 101 is Dana's retired Card Swap row: RESERVED)
    ("mercury", "bb886799-f44e-46c8-926d-65bae11f91a3"), ("salamander", "d893bbb7-479c-41da-ae26-a05a228ed18d"),
    ("serpent", "b86930da-3329-4720-9002-92133f456e0e"), ("mandragora", "f9fdf6fb-0a20-43f9-a23c-7b08fd35187c"),
    ("golem", "52c47b79-54dc-4280-8412-be8af35e57bb"), ("cockatrice", "38eb1f79-27bf-409c-8805-7c097fb6c4ef"),
    ("manticore", "0241524f-1c3a-4b0d-a6e5-0610e803d6e1"), ("griffin", "eccd9649-d391-4d25-a08a-c4493473e091"),
    ("thunderbird", "73a35617-62f7-4a8b-94f0-0c04a5784b92"), ("unicorn", "167694d1-a35a-4219-b650-6e4975f9ad04"),
    ("black-dog", "e21afade-dad6-41d8-a779-bb34b59c784b"), None,
    ("venus", "29c109bb-9c06-4ee0-86f9-093a62cac220"), ("jupiter", "50de85f7-af2b-4ca3-9057-a58a5bf857c1"),
    ("mars", "af82013d-626c-4fea-9269-0b8469362d20"), ("diana", "67128cae-ae60-486d-9e38-8c48e8036547"),
    ("apollo", "0b52b63a-0656-4e4c-8de0-24af641bd487"), ("neptune", "31ddf0d6-b9e2-4f39-8f69-c254884c5dfc"),
    ("saturn", "1f8c5b31-c683-443c-be4b-0233c7254779"), ("uranus", "a1253e4e-2097-446b-88d1-828042036f87"),
    ("pluto", "54bb973f-4298-4abe-af05-5c2acf3e636a"))
FIXED_IDS = {"item/soul/%s" % c[0]: (c[1], "soul", 90 + n) for n, c in enumerate(_NATHAN_CARDS) if c}
FIXED = {u: (_NATHAN, kind, i) for u, kind, i in FIXED_IDS.values()}
# What older tools left out of a save's record of numbers (numbers.json), for saveremap.known_rows. Like the pins, a list of
# what is in players' saves already: nothing new goes in here, items made since have their numbers in the record.
# PIN_ITEMS: the item that sits at a pinned number since its mod has item slots, at the same number: {(kind, index): (mod
# uuid, item uuid)}. (The Shield Rod's pin is in old records only: PINS has it no more.)
PIN_ITEMS = {("soul", 116): (_COTM, "56e4d462-09ea-464a-9569-eab72e96087d"), ("soul", 117): (_COTM, "571608db-43c0-4d94-b799-21541ca4db15"),
             ("soul", 118): (_COTM, "f0c03f20-7a3c-4b2c-bc9c-7dedd4c5df1c"), ("spell", 26): (_COTM, "c96cf5e0-125a-448b-8a27-727098bb2a60"),
             ("weapon", 160): (_SHIELD_ROD, "c9b59d9e-014e-4a08-8c44-7b0fa7f3a3ab")}
# HOST_ROWS: the weapon rows of a host character's own table (identity.host_item gives them UUIDs since 14 Dec 2026):
# {character uuid: (its first index, how many rows, uuids of its mod's other items: one of them, or the character, in the
# record says that the mod was there)}. Nathan's Hunter Whip and Card Swap, Rusty's whip.
HOST_ROWS = {"a7d99a26-f2e1-4c2b-b4da-0ab2b0cb0676": (149, 2, frozenset(FIXED)),
             "900586b1-dcf0-42ee-bbf3-e66b1a2429fe": (164, 1, frozenset((
                 "bfa3fa36-9965-4edf-a5b6-6829c666a0b4", "f415c1b8-2317-4652-92e3-ada5ba81e41f",
                 "07d0e597-6df1-422c-96a4-7d12c22c0920", "633957a2-c813-4690-87c0-30a5c097cc75")))}
# Indexes never given to any item, inside a fixed run (so its table stays one: the step writes a placeholder there)
RESERVED = {"soul": {101}}
LEGACY = {k: set(PINS.get(k, ())) | {i for _m, kd, i in FIXED.values() if kd == k} for k in KINDS}
#   (the pinned and fixed indexes of each kind: always taken for every item but a fixed item itself)
PLACEHOLDER = ("Unused slot", "A mod that added this is off.")
STEP_ID, STEP_TITLE = "item-slots", "Item slots"
TABLE_RE = re.compile(r"^([a-z0-9]+)_dlc(%s)\.dat\Z" % pkgnum.NUM)


class ItemError(ValueError):
    pass


def table_target(kind, pkg):
    k = KINDS[kind]
    if k.base_only:   # (pkg is BASE: the base table, which the step appends to)
        return "data/player/%s.dat" % k.set
    return "dlc:%02d/data/item/%s_dlc%02d.dat" % (pkg, k.set, pkg)


BASE = 0   # (a segment's host for a base-only kind: the base game's table and text)


def bank_target(pkg, lang):
    if pkg == BASE:
        return "data/text/textres_%s.txrc" % lang
    return "dlc:%02d/data/text/textres%02d_%s.txrc" % (pkg, pkg, lang)


def composes(target):
    """Whether the step's file target is built on the mods' version of it (the base table of a base-only kind and every
    text bank), not a new file only the step makes."""
    return target.endswith(".txrc") or any(k.base_only and target == table_target(k.name, BASE) for k in KINDS.values())


# ------------------------------------------------------------------ the block
def _text_value(v, what):
    if isinstance(v, dict):
        if set(v) != {"game"} or not isinstance(v["game"], list) or len(v["game"]) != 2:
            raise ItemError("%s: a string or {\"game\": [group, index]}" % what)
        try:
            return {"game": [recipes._int(v["game"][0], what, 0, 63), recipes._int(v["game"][1], what, 0, 65535)]}
        except recipes.RecipeError as e:
            raise ItemError(str(e)) from None
    try:
        return recipes._text(v, what)
    except (recipes.RecipeError, AttributeError, TypeError):
        raise ItemError("%s: a string of under 1024 bytes" % what) from None


def _source_kind(path):
    """The kind whose table a game path is: data/player/<set>.dat or dlc:NN/data/item/<set>_dlcNN.dat (else None)."""
    m = re.fullmatch(r"data/player/([a-z0-9]+)\.dat", path)
    if m:
        return BY_SET.get(m.group(1))
    m = re.fullmatch(r"dlc:(%s)/data/item/([a-z0-9]+)_dlc(%s)\.dat" % (pkgnum.NUM, pkgnum.NUM), path)
    if m and m.group(1) == m.group(3):
        return BY_SET.get(m.group(2))
    return None


def parse_block(v, what="item_slots"):
    """The "item_slots" block -> [{"id", "kind", "tested_index", "from", "from_sha256", "row", "blank", "check", "set",
    "fill", "text": {lang: [name, desc]}}] (every language, "en" for one left out). Raises ItemError."""
    if not isinstance(v, list) or not 1 <= len(v) <= MAX_ITEMS:
        raise ItemError("%s: a list of 1 to %d items" % (what, MAX_ITEMS))
    out, ids = [], set()
    for n, it in enumerate(v):
        w = "%s[%d]" % (what, n)
        if not isinstance(it, dict):
            raise ItemError("%s: an object" % w)
        extra = sorted(set(it) - {"id", "kind", "tested_index", "from", "from_sha256", "row", "blank", "check", "set",
                                  "fill", "text", "shop", "characters", "package", "max_index", "slot", "shot",
                                  "motion", "menu_category", "glyph"})
        if extra:
            raise ItemError("%s: unknown key %s" % (w, extra[0]))
        iid = it.get("id")
        if not isinstance(iid, str) or not ID_RE.match(iid):
            raise ItemError("%s.id: lower-case letters, digits and - (up to 40)" % w)
        if iid in ids:
            raise ItemError("%s: item id %s used twice" % (w, iid))
        ids.add(iid)
        w = "item %s" % iid
        kind = KINDS.get(it.get("kind"))
        if kind is None:
            raise ItemError("%s: kind is one of %s" % (w, ", ".join(KINDS)))
        ti = it.get("tested_index")   # (past the stock range: made on an OpenHoD build with extension ids; elsewhere
        # the item gets a free index below the range's end, as any item whose tested index is taken)
        cap = index_cap(kind.name, True)
        if isinstance(ti, bool) or not isinstance(ti, int) or not kind.official <= ti < cap:
            raise ItemError("%s: tested_index is the index it was made with, %d-%d (above the official %ss)" % (
                w, kind.official, cap - 1, kind.name))
        mx = it.get("max_index")   # (the highest index the item may get: a game check it must pass, as Shanoa's weapon
        # gate 139-163, WEAPON_INDEX_CAPS.md; never above it, else the mod can't be on)
        if mx is not None and (isinstance(mx, bool) or not isinstance(mx, int) or not ti <= mx < cap):
            raise ItemError("%s: max_index is the highest index it may get, %d-%d (at least its tested_index)" % (
                w, ti, cap - 1))
        decl = _decls(it, kind, w)
        spec = {k: it[k] for k in ("row", "blank", "check", "set", "fill") if k in it}
        try:   # (offsets 4 .. size + 3: the row as the table-row recipe slices it, and the word after it, which is the
            # game's record's last u32; +0..+3 is the record before's, never this item's)
            row = recipes._row_spec(spec, kind.size + 4, w)
        except recipes.RecipeError as e:
            raise ItemError(str(e)) from None
        if any(f[0] < 4 for f in row["check"] + row["set"]) or any(f[0] < 4 for f in row["fill"]):
            raise ItemError("%s: +0x00-0x03 belongs to the row before (offsets are 4 to %d)" % (w, kind.size + 3))
        src = sha = None
        if row.get("blank"):
            if "from" in it or "from_sha256" in it:
                raise ItemError("%s: a blank row is made from zeros (no from)" % w)
        else:
            try:
                src = recipes._path(it.get("from"), w + " from", dlc=True)
            except recipes.RecipeError as e:
                raise ItemError(str(e)) from None
            if _source_kind(src) is not kind:
                raise ItemError("%s: from is a %s table (data/player/%s.dat or dlc:NN/data/item/%s_dlcNN.dat)" % (
                    w, kind.name, kind.set, kind.set))
            sha = str(it.get("from_sha256", "")).lower()
            if not re.fullmatch(r"[0-9a-f]{64}", sha):
                raise ItemError("%s: from_sha256 is the sha256 of the table it was made from" % w)
        mine = [(o, o + 4) for o in kind.text]
        for off, t, _v in row["set"]:
            if any(off < b and off + recipes.TYPES[t][1] > a for a, b in mine):
                raise ItemError("%s: +0x%X is its text, which the Mod Loader writes" % (w, off))
        shop = _shop(it, kind, w)
        chars = _characters(it, kind, w)
        pkg = it.get("package")   # (the official package its table must go in: files of its own the game looks up in
        # the package that holds its row, a weapon's sprite: Shield Rod, in-game test 2026-11-23)
        if pkg is not None and (isinstance(pkg, bool) or not isinstance(pkg, int) or not 1 <= pkg <= 99):
            raise ItemError("%s: package is the number of the official DLC package its table must go in, 1-99" % w)
        if pkg is not None and kind.base_only:
            raise ItemError("%s: package: a %s goes in the game's base table, never a package" % (w, kind.name))
        if kind.name in SHOP:   # (the class is always the loader's: 0 without "shop"; the price too with "shop")
            cls, price = SHOP[kind.name]
            mine = [("class", cls, cls + 2)] + ([("price", price, price + 4)] if shop else [])
            for off, t, _v in row["set"]:
                for name, a, b in mine:
                    if off < b and off + recipes.TYPES[t][1] > a:
                        raise ItemError("%s: +0x%X is its shop %s, which the Mod Loader writes (the \"shop\" key)" % (
                            w, off, name))
        tx = it.get("text")
        if not isinstance(tx, dict) or "en" not in tx or set(tx) - set(LANGS):
            raise ItemError("%s: text is {lang: [name, description]} for %s, en required" % (w, ", ".join(LANGS)))
        text = {}
        for lang in LANGS:
            pair = tx.get(lang, tx["en"])
            if not isinstance(pair, list) or len(pair) != 2:
                raise ItemError("%s: text.%s is [name, description]" % (w, lang))
            text[lang] = [_text_value(pair[0], "%s text.%s name" % (w, lang)),
                          _text_value(pair[1], "%s text.%s description" % (w, lang))]
        out.append({"id": iid, "kind": kind.name, "tested_index": ti, "from": src, "from_sha256": sha,
                    "row": row["row"], "blank": bool(row.get("blank")), "check": row["check"], "set": row["set"],
                    "fill": row["fill"], "text": text, "shop": shop, "characters": chars,
                    "package": pkg, "max_index": mx, **{f: v for f, v in decl.items() if v is not None}})
        if shop and out[-1]["blank"]:   # (a blank row is known now: a sold one nobody may use is refused here, not at
            item_row(lambda _p: None, out[-1], w)   # the start; a copied row's mask is checked when it is made)
    return out


def _decls(it, kind, w):
    """An item's OpenHoD declarations (OPENHOD_MOVE_SLOTS.md §4.2, §4.4a, §5) -> {"slot", "shot", "motion",
    "menu_category", "glyph"}, each None when left out: "slot" the slot category ("skill" | "special" | "enchant"; left out: the
    kind's own rule), "shot" {"type": 0-255, "module": the behaviour module's UUID} the shot it fires, "motion" "cast" |
    "throw" | a motion id 0-65535, "menu_category" (weapons) the equipment menu's category page it is listed under: a
    stock category number (MENU_CATEGORIES) or a new category's name, "glyph" (weapons) true: in Shanoa's hands it casts
    as her weapon glyphs do, false: it thrusts as her rapier (left out: the game goes by its row). Only an OpenHoD build reads them
    (hodmods\\items.json); the HoD proxy and the older PC build ignore them. Raises ItemError."""
    out = {"slot": None, "shot": None, "motion": None, "menu_category": None, "glyph": None}
    if "slot" in it:
        if kind.name not in SLOT_KINDS:
            raise ItemError("%s: slot: a %s's slot comes from its row (slot is for %s)" % (
                w, kind.name, ", ".join(sorted(SLOT_KINDS))))
        if it["slot"] not in SLOT_VALUES:
            raise ItemError("%s: slot is one of %s" % (w, ", ".join(SLOT_VALUES)))
        out["slot"] = it["slot"]
    if "shot" in it:
        sh = it["shot"]
        if kind.name not in SHOT_KINDS:
            raise ItemError("%s: shot: a %s fires no shot of its own (shot is for %s)" % (
                w, kind.name, ", ".join(sorted(SHOT_KINDS))))
        if not isinstance(sh, dict) or not {"type", "module"} <= set(sh) or set(sh) - {"type", "module", "line"}:
            raise ItemError("%s: shot is {\"type\": 0-255, \"module\": the behaviour mod's uuid or a shot module's "
                            "name (dllshot...), optional \"line\": the id of one of the mod's behaviour shots}" % w)
        if isinstance(sh["type"], bool) or not isinstance(sh["type"], int) or not 0 <= sh["type"] <= 255:
            raise ItemError("%s: shot.type is the shot type, 0-255" % w)
        want = SHOT_TYPE.get(kind.name)
        if want is None:
            raise ItemError("%s: shot: a %s has no shot launcher (its moves are state requests), so it declares no "
                            "shot" % (w, kind.name))
        if sh["type"] != want:
            raise ItemError("%s: shot.type for a %s is %d (the type the game asks the shot registry with for that kind; "
                            "%d would never be asked)" % (w, kind.name, want, sh["type"]))
        mod = sh["module"]
        named = isinstance(mod, str) and SHOT_NAME_RE.match(mod) is not None
        if not named and not identity.is_uuid(mod):
            raise ItemError("%s: shot.module is the behaviour mod's uuid or a shot module's name (dllshot...)" % w)
        line = sh.get("line")
        if "line" in sh and (named or not isinstance(line, str) or not ID_RE.match(line)):
            raise ItemError("%s: shot.line is the id of one of the behaviour mod's shots (with its uuid as module)" % w)
        out["shot"] = {"type": sh["type"], "module": mod if named else str(identity.parse(mod))}
        if line is not None:
            out["shot"]["line"] = line
    if "motion" in it:
        mo = it["motion"]
        if kind.name not in SHOT_KINDS:
            raise ItemError("%s: motion: a %s has no cast motion (motion is for %s)" % (
                w, kind.name, ", ".join(sorted(SHOT_KINDS))))
        if not (mo in MOTIONS or (isinstance(mo, int) and not isinstance(mo, bool) and 0 <= mo <= 0xFFFF)):
            raise ItemError("%s: motion is %s or a motion id 0-65535" % (w, " or ".join(MOTIONS)))
        out["motion"] = mo
    if "menu_category" in it:
        mc = it["menu_category"]
        if kind.name != "weapon":
            raise ItemError("%s: menu_category is for weapons (a %s has no category page)" % (w, kind.name))
        ok_num = isinstance(mc, int) and not isinstance(mc, bool) and mc in MENU_CATEGORIES
        ok_name = (isinstance(mc, str) and 1 <= len(mc.encode("utf-8")) <= MENU_CATEGORY_NAME and
                   not any(ord(c) < 0x20 or ord(c) == 0x7F for c in mc))
        if not (ok_num or ok_name):
            raise ItemError("%s: menu_category is a stock weapon category with a page (%s) or a new category's name "
                            "(1-%d bytes, no control characters)" % (
                                w, ", ".join(map(str, MENU_CATEGORIES)), MENU_CATEGORY_NAME))
        out["menu_category"] = mc
    if "glyph" in it:
        if kind.name != "weapon":
            raise ItemError("%s: glyph is for weapons (it says how Shanoa uses one)" % w)
        if not isinstance(it["glyph"], bool):
            raise ItemError("%s: glyph is true or false" % w)
        out["glyph"] = it["glyph"]
    return out


def items_decls(s, layouts=()):
    """hodmods\\items.json for an OpenHoD build (docs/research/OPENHOD_MOVE_SLOTS.md §4.1, §4.2, §5): this start's
    items of the mods that are on (s: Slots after drop_errors), each with its UUID, id, kind and the declarations it
    has; layouts: [{"character": uuid, "sets": n}] (charlayout.merged). The new weapon categories the items name
    ("menu_category" strings) are listed once each, in the items' order, as "weapon_categories". "shot_of" (mod2check): the
    official UUID of the game's skill, or Shanoa glyph weapon, an item is a copy of, whose shot it fires. -> the dict to write."""
    items, cats = [], []
    for key in sorted(s.at, key=lambda kk: (list(KINDS).index(s.at[kk][0]), s.at[kk][1])):
        kind, idx = s.at[key]
        it = s.items[key]
        e = {"uuid": str(identity.parse(key)), "id": value(kind, idx, "id"), "kind": kind}
        for f in ("slot", "shot", "motion", "menu_category", "glyph", "shot_of"):
            if it.get(f) is not None:
                e[f] = {k: v for k, v in it[f].items() if k not in ("line", "own")} if f == "shot" else it[f]
        if isinstance(it.get("menu_category"), str) and it["menu_category"] not in cats:
            cats.append(it["menu_category"])
        items.append(e)
    out = {"version": 1, "items": items, "layouts": [dict(x) for x in layouts]}
    if cats:
        out["weapon_categories"] = [{"name": c} for c in cats]
    return out


def shot_files(s, mods):
    """Each item's shot of this start gets the shot module file it fires (OPENHOD_MOVE_SLOTS.md §5.2: the fork binds the
    item to the registry entry whose module path ends in "file"): shot["file"] = "dllshot<name>.dll", a bare name.
    s: Slots (items of the mods that go in); mods: {mod uuid: (title, behaviour block or None, {kit shot name: slot})},
    or {kit module name: its file's name on this PC} for a mod whose kit has no slots (its own names are no files'), or a
    format 2 mod's {shot id: mod2enemies.shot_name},
    of the mods that are on. A shot that names a module (dllshot...) fires that file; one that names a behaviour mod
    fires the module of that mod's shot line (its only one, or the one "line" names), found by the line's clone slot in
    the mod's enemy_kit shots. Anything else leaves "file" out and puts a note on the item's mod (s.notes)."""
    for key in s.at:
        it = s.items.get(key)
        sh = it.get("shot") if it else None
        if not sh:
            continue
        sh = {k: v for k, v in sh.items() if k != "file"}
        mod, why = sh["module"], None
        if sh.get("own") is not None:   # (a format 2 item's: the shot of its mod with this id, scripts or not)
            title, _block, kit = mods.get(mod) or ("its mod", None, None)
            name = (kit or {}).get(sh["own"])
            if isinstance(name, str):
                sh["file"] = name + ".dll"
            else:
                why = "%s has no shot %s here" % (title, sh["own"])
        elif SHOT_NAME_RE.match(mod):   # (the item's own mod's, by its name there)
            mine = (mods.get(s.owner.get(key)) or (None, None, None))[2] or {}
            sh["file"] = (mine[mod] if isinstance(mine.get(mod), str) else mod) + ".dll"
        elif mod not in mods:
            why = "the mod that makes its shot (%s) is not on" % mod
        else:
            title, block, kit = mods[mod]
            lines = [e for e in (block or {}).get("enemies") or [] if e.get("shot")]
            if sh.get("line") is not None:
                lines = [e for e in lines if e["id"] == sh["line"]]
            if len(lines) != 1:
                why = ("%s has %s shot lines (name one with shot.line)" % (title, len(lines))
                       if not sh.get("line") and lines else "%s has no such shot line" % title)
            else:
                names = [(kit or {}).get(lines[0]["module"])] if "module" in lines[0] else [
                    n for n, sl in (kit or {}).items() if sl == lines[0]["slot"] and SHOT_NAME_RE.match(n)]
                names = [n for n in names if n]
                if len(names) == 1:
                    sh["file"] = names[0] + ".dll"
                else:
                    why = "%s's shot line %s has no shot module of its enemy_kit" % (title, lines[0]["id"])
        s.items[key] = dict(it, shot=sh)
        if why:
            s.notes.setdefault(s.owner.get(key), []).append(
                "item %s: its shot won't fire on OpenHoD, %s" % (it.get("id", key), why))


def _shop(it, kind, w):
    """An item's "shop" key -> {"price": n, "class": 1 or 2} or None (not sold). Raises ItemError."""
    if "shop" not in it:
        return None
    if kind.name not in SHOP:
        why = {"special": "the game never sells special items",
               "martial": "the game reads martial arts from its base table only",
               "soul": "the game never sells souls"}.get(
            kind.name, "a %s row has no price field, so the shop would give it away" % kind.name)
        raise ItemError("%s: shop is for weapon, armor, subweapon and consumable items (%s)" % (w, why))
    v = it["shop"]
    if not isinstance(v, dict) or "price" not in v or set(v) - {"price", "unlock"}:
        raise ItemError("%s: shop is {\"price\": n, \"unlock\": \"always\" or \"unlock\"}" % w)
    p = v["price"]
    if isinstance(p, bool) or not isinstance(p, int) or not 1 <= p <= SHOP_MAX_PRICE:
        raise ItemError("%s: shop price is a whole number of gold, 1 to %d (it sells back for a quarter)" % (
            w, SHOP_MAX_PRICE))
    u = v.get("unlock", "always")
    if not isinstance(u, str) or u not in SHOP_CLASS:
        raise ItemError("%s: shop unlock is \"always\" (listed from the start) or \"unlock\" (listed once the game "
                        "unlocks its extra shop stock)" % w)
    return {"price": p, "class": SHOP_CLASS[u]}


def _characters(it, kind, w):
    """An item's "characters" key (HOST_CARDS_RE P1: the characters that may use it, by their seats on each start) ->
    [character reference] or None. Each is {"character": "<uuid>"} (the mod's own) or another mod's with "tested" (and
    "name"), as charseats reads them; hodmod checks them against the mod's "characters" block (charseats.ref_uuids).
    At each start the step ORs each one's seat bit into the kind's mask (seat_bits, build). Raises ItemError."""
    if "characters" not in it:
        return None
    if kind.mask is None:   # (consumable, special: the game's mask field is not known, ITEM_SLOTS §3)
        raise ItemError("%s: characters is for kinds whose character mask is known (%s), not %s" % (
            w, ", ".join(k.name for k in KINDS.values() if k.mask is not None), kind.name))
    v = it["characters"]
    if not isinstance(v, list) or not 1 <= len(v) <= MAX_CHARACTERS:
        raise ItemError("%s: characters is a list of 1 to %d character references ({\"character\": \"<uuid>\"})" % (
            w, MAX_CHARACTERS))
    seen = set()
    for n, ref in enumerate(v):
        if not isinstance(ref, dict) or not isinstance(ref.get("character"), str) or set(ref) - CHAR_REF_KEYS:
            raise ItemError("%s: characters[%d] is {\"character\": \"<uuid>\"} (another mod's also \"tested\": the seat "
                            "it was made with, and \"name\"); the bit is always the seat's" % (w, n))
        if ref["character"].lower() in seen:
            raise ItemError("%s: characters names %s twice" % (w, ref["character"]))
        seen.add(ref["character"].lower())
    return [dict(ref) for ref in v]


def seat_bits(s, seats, chars_of):
    """This start's mask bits of the items with "characters" (s.bits {item uuid: bits}), from the seats (charseats.Seats)
    of the start. chars_of: {mod uuid: its parsed "characters" block or None} (own references). A listed character with
    no seat on this start makes the item's mod unable to be on (s.errors, the seat registry's rule for its other
    references; never a silent drop). Call after charseats.assign and before the mods' checks."""
    for key, it in s.items.items():
        if not it.get("characters"):
            continue
        mod = s.owner.get(key)
        if mod in s.errors:
            continue
        bits = 0
        n = len(getattr(seats, "bits", None) or ())   # (seatless: the characters each ref named, SeatlessSeats.bits)
        try:
            for ref in it["characters"]:
                bits |= seats.resolve(dict(ref, **{"as": "bit"}), mod, chars_of.get(mod),
                                      "item %s characters" % it["id"])
        except charseats.SeatError as e:
            s.mod_error(mod, str(e))
            continue
        s.bits[key] = bits
        if getattr(seats, "seatless", False):   # (OpenHoD "char-modules": no seat bit; the item goes into each named
            for _m, cu, _w in seats.bits[n:]:     # character's equips.items, OPENHOD_CHAR_MODULES.md T-8)
                lst = seats.equip_items.setdefault(cu, [])
                if identity.parse(key) not in lst:
                    lst.append(identity.parse(key))
            s.by_equips.add(key)   # (so a sold one may keep mask 0: item_row)


# ------------------------------------------------------------------ official items (behaviour.items, spec v0.41)
OFFICIAL_KEYS = {"official", "kind", "name"}
# (each kind's base-game indexes are 0 to this - 1; from here to KINDS[kind].official - 1 an official DLC adds them,
# so they exist only when that DLC is installed; read from the official packages' table headers)
BASE_COUNT = {"weapon": 135, "armor": 231, "subweapon": 12, "soul": 53, "darkmagic": 5, "spell": 23, "glyph": 5,
              "spirit": 3, "beast": 5, "martial": 11, "consumable": 62, "special": 9}


def is_official(v):
    """A behaviour.items entry that names one of the game's own items: {"official": index, "kind": name}."""
    return isinstance(v, dict) and "official" in v and "item" not in v


def official_info(ref, what):
    """{"kind", "type", "index", "id", "cast", "uuid": None} of an official entry. Its number never moves, so it has no
    identity and no part in the registry or the save remap. Raises ItemError."""
    if not set(ref) <= OFFICIAL_KEYS:
        raise ItemError("%s: an official item takes only \"official\", \"kind\" and \"name\"" % what)
    kind, i = ref.get("kind"), ref.get("official")
    if kind in ("money", "hearts"):
        raise ItemError("%s: money and hearts (kinds 1 and 2) are not inventory items" % what)
    if not isinstance(kind, str) or kind not in KINDS:
        raise ItemError("%s: \"kind\" is one of %s" % (what, ", ".join(KINDS)))
    k = KINDS[kind]
    if not isinstance(i, int) or isinstance(i, bool) or not 0 <= i < k.official:
        raise ItemError("%s: \"official\" is a base-game or official DLC %s index 0-%d (higher numbers are mods' "
                        "items: name those with \"item\")" % (what, kind, k.official - 1))
    if "name" in ref and not (isinstance(ref["name"], str) and len(ref["name"]) <= 80):
        raise ItemError("%s: \"name\" is text of up to 80 characters" % what)
    return {"kind": kind, "type": k.type, "index": i, "id": k.base + i, "cast": k.cast, "uuid": None}


# ------------------------------------------------------------------ references
def is_ref(v):
    return isinstance(v, dict) and "item" in v and set(v) <= REF_KEYS


def has_refs(v):
    if is_ref(v):
        return True
    if isinstance(v, dict):
        return any(has_refs(x) for x in v.values())
    if isinstance(v, list):
        return any(has_refs(x) for x in v)
    return False


def _walk(v, fn):
    if is_ref(v):
        return fn(v)
    if isinstance(v, dict):
        return {k: _walk(x, fn) for k, x in v.items()}
    if isinstance(v, list):
        return [_walk(x, fn) for x in v]
    return v


def ref_key(ref, mod_id, items, what):
    """A reference's key and whether it names another mod's item: (item uuid, False) for the mod's own item, (item
    uuid, True) for another mod's. Legacy (identity.LEGACY_NAMES, a mod made before UUIDs): "<item id>" or "<own mod
    id>/<item id>" is the own item's uuid; "<mod id>/<item id>" of another mod is kept as that text, True (Slots finds
    the item of this start with that mod id and item id). items: the mod's parsed block, each item with its "uuid"
    (hodmod gives them; a block parsed without them, as make_hodmods probes before its UUIDs are stamped, keys its
    own items "<mod id>/<item id>": probe only, never assign)."""
    key, item = _ref(ref, mod_id, items, what)
    return key, item is None


def _ref(ref, mod_id, items, what):
    """(key, the own item or None for another mod's): ref_key."""
    name = ref.get("item")
    if not isinstance(name, str):
        raise ItemError("%s: item is an item's uuid" % what)
    own = {it["uuid"]: it for it in items or [] if it.get("uuid")}
    if identity.is_uuid(name):
        u = identity.parse(name)
        return u, own.get(u)
    m = KEY_RE.match(name)
    if not m and not ID_RE.match(name):
        raise ItemError("%s: item is an item's uuid (not %r)" % (what, name[:90]))
    if not identity.legacy_allowed():
        raise ItemError("%s: the item %s is named by id, which this version no longer reads: name it by its uuid" % (
            what, name[:90]))
    if m and m.group(1) != mod_id:
        return name, None
    iid = m.group(2) if m else name
    it = next((x for x in items or [] if x["id"] == iid), None)
    if it is None:
        raise ItemError("%s: this mod adds no item %s" % (what, iid))
    return it.get("uuid") or "%s/%s" % (mod_id, iid), it


def value(kind, index, as_="index"):
    """An index as a mod writes it: "index" itself, "id" the global item id (an index past the stock range: its
    extension id, EXT_BASE), "ref" type << 16 | index (the chest/stage form: an index up to 0xFFFF)."""
    k = KINDS[kind]
    if as_ == "index":
        return index
    if as_ == "id":
        n = stock_range(kind)
        return k.base + index if index < n else EXT_BASE + (k.type << EXT_SHIFT) + (index - n)
    if index > 0xFFFF:
        raise ItemError("the %s index %d doesn't fit the type << 16 | index form (\"as\": \"ref\")" % (kind, index))
    return k.type << 16 | index


def index_of_id(item_id):
    """(kind, index) of a global item id, an extension id too; None for an id no kind here has."""
    if item_id >= EXT_BASE:
        t, off = (item_id - EXT_BASE) >> EXT_SHIFT, (item_id - EXT_BASE) & (EXT_SPAN - 1)
        k = next((k for k in KINDS.values() if k.type == t), None)
        return (k.name, stock_range(k.name) + off) if k else None
    k = next((k for k in KINDS.values() if k.base <= item_id < k.base + stock_range(k.name)), None)
    return (k.name, item_id - k.base) if k else None


def _ref_parts(ref, mod_id, items, what, need_tested):
    key, item = _ref(ref, mod_id, items, what)
    as_ = ref.get("as", "index")
    if as_ not in AS:
        raise ItemError("%s: as is %s" % (what, ", ".join(AS)))
    if "name" in ref and not isinstance(ref["name"], str):
        raise ItemError("%s: name is the item's name as text" % what)
    if item is None:
        kind = ref.get("kind")
        if kind not in KINDS:
            raise ItemError("%s: a reference to another mod's item names its kind (%s)" % (what, ", ".join(KINDS)))
        tested = ref.get("tested")
        if tested is None and need_tested:
            raise ItemError("%s: a reference to another mod's item in a recipe gives the index it was tested with "
                            "(tested)" % what)
        if tested is not None and (isinstance(tested, bool) or not isinstance(tested, int) or
                                   not 0 <= tested < index_cap(kind, True)):
            raise ItemError("%s: tested is an index 0-%d" % (what, index_cap(kind, True) - 1))
        return key, kind, as_, (KINDS[kind].official if tested is None else tested)
    if ref.get("kind", item["kind"]) != item["kind"] or "tested" in ref:
        raise ItemError("%s: a reference to the mod's own item %s gives no kind or tested (it is a %s)" % (
            what, item["id"], item["kind"]))
    return key, item["kind"], as_, item["tested_index"]


def probe(v, mod_id, items, what, need_tested=False):
    """v with every reference replaced by its tested number (the own item's tested_index, a foreign reference's
    tested): what the mod was made and checked with. items: the mod's parsed block (or None). Raises ItemError."""
    def fn(ref):
        _key, kind, as_, tested = _ref_parts(ref, mod_id, items, what, need_tested)
        return value(kind, tested, as_)
    return _walk(v, fn)


def ref_kinds(v, mod_id, items, what):
    """[(key, kind)] of the references in v (key: the item's uuid, or a legacy "<mod id>/<item id>", ref_key)."""
    out = []

    def fn(ref):
        key, kind, _as, _t = _ref_parts(ref, mod_id, items, what, False)
        out.append((key, kind))
        return 0
    _walk(v, fn)
    return out


# ------------------------------------------------------------------ the registry and one start's indexes
class Registry(dict):
    """{kind: {item uuid: index}} as read from item_slots.json; migrated: it was a v1 file (written as v2 at the next
    start that writes the registry). problem: why the file could not be used ("" when it could, or there is none):
    the loader then never writes it and refuses the start (a damaged or newer file is not overwritten with this start's
    numbers alone, which would lose the numbers of every mod that is off)."""
    migrated = False
    problem = ""

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.aliases = {}   # ({kind: {former pin uuid: item uuid}}: the save remap renames the first to the second)
        self.former = {}    # ({kind: {pin uuid: index}}: pins PINS no longer has, held until their item takes them)


def pin_uuid(mod_uuid, kind, index):
    """The UUID of a legacy pin (PINS): v5(the mod's uuid, "pin/<kind>/<index>")."""
    return identity._v5(mod_uuid, ["pin", kind, "%d" % index], "pin")


def pins():
    """{kind: {pin uuid: index}}: the legacy pins as registry entries."""
    return {kind: {pin_uuid(mod, kind, i): i for i, mod in sorted(by.items())} for kind, by in PINS.items()}


def v1_uuid(mod_id, kind, item_id):
    """The UUID a v1 registry key "<mod id>/<item id>" migrates to when no mod in the loader and no catalog entry has
    it: the item's migration UUID under the mod's (author unknown), or None once LEGACY_NAMES is off."""
    try:
        return identity.migrate_item(identity.migrate_hodmod(mod_id, ""), kind, item_id)
    except identity.IdentityError:
        return None


def load_registry(path, migrate=None):
    """The registry file -> Registry ({} when there is none or it can't be read). A v1 file (keys "<mod id>/<item
    id>") is migrated (ITEM_SLOTS §6): migrate(mod id, kind, item id) -> uuid or None (default v1_uuid); a key it gives
    no UUID for is left out. The "pins" section is read only for pins PINS no longer has (a mod moved onto item slots)
    -> out.former: their indexes stay held (never given to another item, never reused when a kind is full) until the
    item takes one over (assign); one on an index a pin, a fixed item or a registry entry has now is dropped.
    "former_pins" ({kind: {pin uuid: item uuid}}, the takeovers so far) -> out.aliases."""
    out = Registry()
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
    except FileNotFoundError:
        return out
    except OSError as e:
        out.problem = "can't be read (%s)" % e
        return out
    except (ValueError, RecursionError) as e:   # (UnicodeDecodeError is a ValueError)
        out.problem = "is damaged (%s)" % e
        return out
    if not isinstance(d, dict) or isinstance(d.get("version"), bool) or d.get("version") not in (1, REGISTRY_VERSION):
        ver = d.get("version") if isinstance(d, dict) else None
        newer = isinstance(ver, int) and not isinstance(ver, bool) and ver > REGISTRY_VERSION
        out.problem = "was written by a newer version of the tools" if newer else "is not an item numbers file"
        return out
    v1 = d["version"] == 1
    out.migrated = v1
    for kind, entries in d.items():
        if kind not in KINDS or not isinstance(entries, dict):
            continue
        k, seen = KINDS[kind], set()
        out[kind] = {}
        for key, idx in entries.items():   # (a hand-edited file: one key an index, official ones left out)
            if isinstance(idx, bool) or not isinstance(idx, int) or not k.official <= idx < index_cap(kind, True) or \
                    idx in seen:   # (past the stock range: an OpenHoD start's extension index, assign)
                continue
            if v1:
                m = KEY_RE.match(key) if isinstance(key, str) else None
                u = (migrate or v1_uuid)(m.group(1), kind, m.group(2)) if m else None
            else:
                u = identity.parse(key) if identity.is_uuid(key) else None
            if u is None or u in out[kind]:
                continue
            out[kind][u] = idx
            seen.add(idx)
    if not v1:
        now = pins()
        old_pins = d.get("pins") if isinstance(d.get("pins"), dict) else {}
        for kind, entries in old_pins.items():
            if kind not in KINDS or not isinstance(entries, dict):
                continue
            k, used = KINDS[kind], set(out.get(kind, {}).values()) | LEGACY[kind]
            for key, idx in entries.items():
                u = identity.parse(key) if identity.is_uuid(key) else None
                if u is None or u in now.get(kind, {}) or isinstance(idx, bool) or not isinstance(idx, int) or \
                        not k.official <= idx < k.count or idx in used:
                    continue
                out.former.setdefault(kind, {})[u] = idx
                used.add(idx)
        former = d.get("former_pins") if isinstance(d.get("former_pins"), dict) else {}
        for kind, entries in former.items():
            if kind not in KINDS or not isinstance(entries, dict):
                continue
            for a, b in entries.items():
                if identity.is_uuid(a) and identity.is_uuid(b):
                    out.aliases.setdefault(kind, {})[identity.parse(a)] = identity.parse(b)
    return out


def save_registry(path, reg):
    """The registry as v2 ({"version": 2, kind: {item uuid: index}, "pins": {kind: {pin uuid: index}}}: the pins
    from PINS for the record, and the former pins still held (reg.former, read back); "former_pins": reg.aliases
    ({kind: {pin uuid: item uuid}}) when there are any), atomic replace."""
    d = {"version": REGISTRY_VERSION}
    d.update({k: dict(sorted(reg[k].items(), key=lambda kv: (kv[1], kv[0]))) for k in KINDS if reg.get(k)})
    d["pins"] = pins()
    for kind, held in (getattr(reg, "former", None) or {}).items():
        d["pins"].setdefault(kind, {}).update(held)
    aliases = getattr(reg, "aliases", None)
    if any((aliases or {}).values()):
        d["former_pins"] = {k: dict(sorted(v.items())) for k, v in sorted(aliases.items()) if v}
    tmp = path + ".%s.tmp" % uuid.uuid4().hex[:6]
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(d, f, indent=1)
        f.write("\n")
    os.replace(tmp, path)


def disk_tables(content_root, skip=()):
    """{kind: {index: folder}}: the item tables of every package folder in the content folder (official and mod
    packages): each <set>_dlcNN.dat's rows from its first index. skip: the names of folders left out (the package of the
    format 2 mods, whose items are numbered again at each start: hodlib/mod2check.py)."""
    out = {k: {} for k in KINDS}
    if not content_root or not os.path.isdir(content_root):
        return out
    for folder in sorted(os.listdir(content_root)):
        if folder in skip:
            continue
        for p in glob.glob(os.path.join(glob.escape(os.path.join(content_root, folder)), "data", "item", "*.dat")):
            m = TABLE_RE.match(os.path.basename(p).lower())
            k = BY_SET.get(m.group(1)) if m else None
            if not k:
                continue
            try:
                with open(p, "rb") as f:
                    head = f.read(16)
            except OSError:
                continue
            if len(head) == 16 and head[:4] == k.magic.encode():
                count, first = struct.unpack_from(">II", head, 8)
                for i in range(first, min(first + count, index_cap(k.name, True))):   # (an OpenHoD build's tables go past count)
                    out[k.name].setdefault(i, folder)
    return out


def declared_tables(manifest, mod_id):
    """[(kind, first, count, target)]: the item tables a mod's overlays still make with their own numbers (a table-row
    recipe, new or appended), whatever their options (all of them are taken), and the tables its packages make (a
    host character's weapon row, CHARACTER_HOST_DESIGN.md §12g; Nathan's whip rows): taken before the package is
    installed, so no item gets the index in the same start (target: "package <id>: <path>")."""
    out = []
    for o in manifest.get("overlays") or []:
        b = o.get("build") or {}
        p = b.get("params") or {}
        k = BY_MAGIC.get(p.get("magic")) if b.get("kind") == "table-row" else None
        if k and isinstance(p.get("first"), int):
            out.append((k.name, p["first"], len(p.get("rows") or [p]), o["target"]))
    for s in manifest.get("packages") or []:
        for rel, r in (s.get("make") or {}).items():
            p = (r.get("params") or {}) if isinstance(r, dict) else {}
            k = BY_MAGIC.get(p.get("magic")) if isinstance(r, dict) and r.get("kind") == "table-row" else None
            if k and isinstance(p.get("first"), int) and not isinstance(p.get("first"), bool):
                out.append((k.name, p["first"], len(p.get("rows") or [p]), "package %s: %s" % (s.get("id"), rel)))
    return out


def table_clashes(mods):
    """{mod uuid: why it can't be on}: a mod whose declared tables (declared_tables: a host character's weapon row,
    an old-style table-row) give an index that a mod above it in mods also gives for the same kind. The game would see
    two rows with one index (CHARACTER_HOST_DESIGN.md §12g). mods: [(uuid, title, manifest)] of the mods that are on,
    in the loader's order; the first keeps its index."""
    taken, out = {}, {}   # (taken: (kind, index) -> (title, target))
    for u, title, m in mods:
        mine = declared_tables(m, None)
        for kind, first, count, target in mine:
            hit = next(((i, taken[(kind, i)]) for i in range(first, first + count) if (kind, i) in taken), None)
            if hit and u not in out:
                out[u] = ("its %s index %d (%s) is also %s's (%s): two mods can't make one index; choose another "
                          "index for one of them (its \"first\"), or keep only one on" % (
                              kind, hit[0], target, hit[1][0], hit[1][1]))
        if u not in out:
            for kind, first, count, target in mine:
                for i in range(first, first + count):
                    taken.setdefault((kind, i), (title, target))
    return out


class Slots:
    """One start's indexes, keyed by item UUID: at {uuid: (kind, index)} for the items of the mods that are on, items
    {uuid: item}, owner {uuid: mod uuid}, mod_ids {mod uuid: mod id} (messages), legacy {"<mod id>/<item id>": uuid}
    (D5: the legacy references of mods made before UUIDs), errors {mod uuid: why it can't be on}, notes {mod uuid:
    [text]}, registry (after this start) and whether it changed, segments [{"kind", "first", "last", "host", "keys":
    {index: uuid}}] (plan_hosts)."""

    def __init__(self):
        self.at, self.items, self.errors, self.notes = {}, {}, {}, {}
        self.owner, self.mod_ids, self.legacy = {}, {}, {}
        self.registry, self.changed, self.segments, self.taken = {}, False, [], {}
        self.by_equips = set()   # ({item uuid}: a seatless start's items with "characters", allowed by equips: seat_bits)
        self.bits = {}   # ({item uuid: this start's seat bits} of the items with "characters": seat_bits)
        self.aliases = {}   # ({kind: {former pin uuid: item uuid}}: Registry.aliases plus this start's takeovers;
        #                     the same dict as registry.aliases)
        self.problem = ""   # (Registry.problem: the registry file can't be used, so it is never written)

    def info(self, key):
        kind, index = self.at[key]
        k = KINDS[kind]
        return {"kind": kind, "type": k.type, "index": index, "id": value(kind, index, "id"), "cast": k.cast,
                "uuid": key}

    def uuid_of(self, key):
        """A reference key (ref_key) -> the item's UUID: itself, or the item of this start a legacy key names
        (None: no such item on)."""
        return key if identity.is_uuid(key) else self.legacy.get(key)

    def resolve(self, v, mod_id, items, what):
        """v with every reference replaced by this start's number. Raises ItemError (an item that isn't on)."""
        def fn(ref):
            key, kind, as_, _t = _ref_parts(ref, mod_id, items, what, False)
            u = self.uuid_of(key)
            if u not in self.at:
                own = any(it.get("uuid") == key for it in items or [])
                shown = ref.get("name") if isinstance(ref.get("name"), str) and ref["name"].strip() else \
                    key if u is None else identity.short(u)
                raise ItemError("%s: the item %s is not on this start (%s)" % (
                    what, shown, "this mod can't add it" if own else "its mod is off or not added"))
            if self.items[u].get("mod2"):   # (its number is settled after the format 1 mods' files are made)
                raise ItemError("%s: the item %s is a format 2 mod's, which only format 2 mods can name" % (
                    what, self.items[u]["id"]))
            if self.at[u][0] != kind:
                raise ItemError("%s: %s is a %s, not a %s" % (what, self.items[u]["id"], self.at[u][0], kind))
            return value(kind, self.at[u][1], as_)
        return _walk(v, fn)

    def mod_error(self, mod_uuid, why):
        self.errors.setdefault(mod_uuid, why)


def assign(registry, wanted, taken, live=(), owners=None, ext=False):
    """wanted: [(mod uuid, mod id, [item])] of the mods that are on, in the loader's order (each item with its "uuid");
    taken: {kind: set of indexes} no mod item may have; live: the UUIDs of every mod in the loader; owners: {item uuid:
    mod uuid} (the catalog's owner, identity.json): a full kind reuses the entries of items whose mod is not live (or
    whose owner is unknown). ext: the game is an OpenHoD build with extension ids (EXT_FEATURE): a kind is never full,
    its indexes go on past the stock range (the stock range is still filled first). -> Slots."""
    s = Slots()
    s.changed = bool(getattr(registry, "migrated", False))
    s.problem = getattr(registry, "problem", "")
    reg = Registry({k: dict(v) for k, v in (registry or {}).items()})
    reg.aliases = s.aliases = {k: dict(v) for k, v in (getattr(registry, "aliases", None) or {}).items()}
    reg.former = {k: dict(v) for k, v in (getattr(registry, "former", None) or {}).items()}
    for kind, seeds in SEED.items():
        for key, idx in seeds.items():
            if key not in reg.get(kind, {}) and idx not in reg.get(kind, {}).values():
                reg.setdefault(kind, {})[key] = idx
                s.changed = True
    s.taken = {k: set(taken.get(k, ())) | LEGACY.get(k, set()) for k in KINDS}
    reserved = {k: s.taken[k] | RESERVED.get(k, set()) | set(reg.former.get(k, {}).values()) for k in KINDS}
    #   (never given to a new item; a former pin's index: only to its own item, _take_over_pin)
    live = set(live)
    owners = dict(SEED_OWNER, **(owners or {}))
    claims = {}   # (item uuid -> the first mod with it: a copy of a mod, "Save as", keeps its items' UUIDs)
    for mod_uuid, mod_id, items in wanted:
        s.mod_ids[mod_uuid] = mod_id
        for it in items:
            first = claims.setdefault(it["uuid"], mod_uuid)
            if first != mod_uuid:   # (one item, two mods: the later one is refused, the first keeps the item)
                s.mod_error(mod_uuid, "its %s %s is also in %s (one item, two mods: turn one off)" % (
                    it["kind"], it["id"], s.mod_ids.get(first, first)))
    for mod_uuid, mod_id, items in wanted:
        if mod_uuid in s.errors:
            continue
        for it in items:
            owners[it["uuid"]] = mod_uuid
            s.legacy.setdefault("%s/%s" % (mod_id, it["id"]), it["uuid"])
    placed = {}   # (mod uuid -> its items' (key, kind, index, item); items with a max_index are numbered first, in
    #               every mod, so an uncapped item never takes the last index a capped one could have)
    for capped in (True, False):
        for mod_uuid, mod_id, items in wanted:
            if mod_uuid in s.errors:
                continue
            keys = placed.setdefault(mod_uuid, [])
            for it in [it for it in items if (it.get("max_index") is not None) == capped]:
                kind, k = it["kind"], KINDS[it["kind"]]
                key = it["uuid"]
                mine = reg.setdefault(kind, {})
                fx = FIXED.get(key)
                if fx is not None:   # (a built-in item at its fixed index: never moved, never refused for a table there)
                    if fx != (mod_uuid, kind, it["tested_index"]):
                        s.mod_error(mod_uuid, "its %s %s has the UUID of a built-in item with a fixed index, but is not "
                                              "that item (another mod, kind or index)" % (kind, it["id"]))
                        break
                    idx = fx[2]
                    for kk in [kk for kk, v in mine.items() if v == idx and kk != key]:
                        del mine[kk]   # (an entry there from before: its item moves when it is numbered, idx is taken)
                    if mine.get(key) != idx:
                        mine[key] = idx
                        s.changed = True
                    keys.append((key, kind, idx, it))
                    continue
                if PINS.get(kind, {}).get(it["tested_index"]) == mod_uuid:
                    # (an item of the mod that pins its tested index, PINS: it takes exactly that index, as a fixed item
                    # does, never moved and never refused for the pin (LEGACY) there; the CotM enemies' scripted build puts
                    # its souls 116-118 and spell 26 on item slots while their scripts still name those numbers)
                    idx = it["tested_index"]
                    for kk in [kk for kk, v in mine.items() if v == idx and kk != key]:
                        del mine[kk]   # (an entry there from before: its item moves when it is numbered, idx is the pin's)
                    if mine.get(key) != idx:
                        mine[key] = idx
                        s.changed = True
                    keys.append((key, kind, idx, it))
                    continue
                if key not in mine and _take_over_pin(s, reg, key, kind, it, mod_uuid) is not None:
                    reserved[kind].discard(mine[key])
                held = {v for kk, v in mine.items() if kk != key}
                idx = mine.get(key)
                cap = index_cap(kind, ext)
                top = cap if it.get("max_index") is None else min(it["max_index"] + 1, cap)   # (indexes below top only)
                if idx is not None and idx >= cap:   # (an OpenHoD start's extension index, on a game without them)
                    s.notes.setdefault(mod_uuid, []).append(
                        "its %s %s moved from index %d (past the %s range, which only an OpenHoD build has): a save "
                        "holding the old one shows another item" % (kind, it["id"], idx, kind))
                    idx = None
                elif idx is not None and idx in s.taken[kind]:
                    s.notes.setdefault(mod_uuid, []).append(
                        "its %s %s moved from index %d (another table now has it): a save holding the old one shows "
                        "another item" % (kind, it["id"], idx))
                    idx = None
                elif idx is not None and idx >= top:
                    s.notes.setdefault(mod_uuid, []).append(
                        "its %s %s moved from index %d (above its max_index %d): a save holding the old one shows "
                        "another item" % (kind, it["id"], idx, top - 1))
                    idx = None
                if idx is None:
                    def free(i):
                        return k.official <= i < top and i not in reserved[kind] and i not in held
                    start = max([k.official - 1] + list(s.taken[kind])) + 1   # (above every taken index: one table)
                    if (it["tested_index"] >= start or top < cap) and free(it["tested_index"]) and \
                            (it["tested_index"] < stock_range(kind) or start >= stock_range(kind)):   # (a capped item takes its tested
                        # index under a taken one too: a table of its own, still under its cap; an extension index
                        # only once the stock range is full, so a mod made on OpenHoD gets a stock id while one is free)
                        idx = it["tested_index"]
                    else:
                        idx = next((i for i in range(start, top) if free(i)), None)
                        if idx is None and top < cap:   # (a capped item: any free index under its cap, a table of
                            idx = next((i for i in range(k.official, top) if free(i)), None)   # its own if need be)
                        if idx is None:   # (full: the entries of items whose mod is no longer in the loader, lowest first)
                            dead = sorted((v, kk) for kk, v in mine.items() if owners.get(kk) not in live
                                          and v not in reserved[kind] and kk != key and v < top)
                            if dead:
                                idx = dead[0][0]
                                del mine[dead[0][1]]
                    if idx is None:
                        s.mod_error(mod_uuid, "no free %s index is left (%d-%d are all in use)" % (
                            kind, k.official, top - 1) if top == cap else
                            "its %s %s needs an index of at most %d (its max_index) and %d-%d are all in use" % (
                            kind, it["id"], top - 1, k.official, top - 1))
                        break
                    mine[key] = idx
                    s.changed = True
                keys.append((key, kind, idx, it))
    for mod_uuid, mod_id, items in wanted:
        if mod_uuid in s.errors:
            continue
        order = {it["uuid"]: n for n, it in enumerate(items)}
        for key, kind, idx, it in sorted(placed.get(mod_uuid, ()), key=lambda r: order[r[0]]):
            s.at[key], s.items[key], s.owner[key] = (kind, idx), it, mod_uuid
    s.registry = reg
    return s


def _take_over_pin(s, reg, key, kind, it, mod_uuid):
    """An item with no registry entry whose mod held its tested index as a pin (PINS before the mod moved onto item
    slots: pin_uuid(mod uuid, kind, tested_index), reg.former from load_registry) takes that index over, with an alias
    so the save remap renames the pin to the item (saveremap.rename). -> the index or None (no such pin, or a table
    has the index now: the pin stays held)."""
    fp = pin_uuid(mod_uuid, kind, it["tested_index"])
    held = reg.former.get(kind, {})
    idx = held.get(fp)
    if idx is None or idx != it["tested_index"] or idx in s.taken[kind] or idx in reg.get(kind, {}).values():
        return None
    del held[fp]
    reg.setdefault(kind, {})[key] = idx
    s.aliases.setdefault(kind, {})[fp] = key
    s.changed = True
    return idx


# ------------------------------------------------------------------ segments and hosts
def _segments(s):
    out = []
    for kind in KINDS:
        idxs = sorted(i for kk, (kd, i) in s.at.items() if kd == kind)
        seg = None
        for i in idxs:
            if seg and not any(t in s.taken[kind] for t in range(seg["last"] + 1, i)):
                seg["last"] = i
            else:
                seg = {"kind": kind, "first": i, "last": i, "host": None, "keys": {}}
                out.append(seg)
            seg["keys"][i] = next(kk for kk, v in s.at.items() if v == (kind, i))
    return out


def _bank_groups(stack, pkg, lang):
    b = stack.original(bank_target(pkg, lang))
    if b is None:
        return None
    try:
        return len(txrc.read(b)[1][0])
    except (ValueError, IndexError, struct.error):
        return None


def plan_hosts(s, stack, made_targets=(), new_folders=False):
    """Each segment of s gets an official package to hold its table (s.segments); a segment that gets none makes its
    mods' errors. made_targets: the files the enabled mods make themselves (a table there rules a host out)."""
    s.segments = _segments(s)
    made = {t.lower() for t in made_targets}
    hosts = []
    for n in range(1, 100):
        if stack.dlc_folder(n) and stack.dlc_claimed(n) == 1:
            hosts.append(n)
    groups = {}
    named = lambda g: any(s.items[key].get("package") for key in g["keys"].values())   # noqa: E731
    for seg in sorted(s.segments, key=lambda g: not named(g)):   # (segments naming a package pick first: one
        # without could otherwise take that package)
        k = KINDS[seg["kind"]]
        if k.base_only:   # (one run appended to the base table: a second run of the kind would need a gap that
            # another mod's fixed row holds, which an append can't leave)
            first = min(g["first"] for g in s.segments if g["kind"] == k.name)
            if seg["first"] == first and stack.original(table_target(k.name, BASE)) is not None:
                seg["host"] = BASE
            else:
                for mid in sorted({s.owner[key] for key in seg["keys"].values()}):
                    s.mod_error(mid, "its %s can't be appended to the game's %s table (%s)" % (
                        k.name, k.set, "a row another mod fixes is in the way" if seg["first"] != first else
                        "the game has no such table"))
            continue
        used = {g["host"] for g in s.segments if g["kind"] == seg["kind"] and g["host"]}
        want = {s.items[key].get("package") for key in seg["keys"].values()} - {None}
        if len(want) > 1:   # (one table per segment: items next to each other that name two packages)
            for mid in sorted({s.owner[key] for key in seg["keys"].values()}):
                s.mod_error(mid, "its %s table would have to go in official DLC packages %s at once (items next to "
                                 "each other name different packages)" % (k.name, " and ".join(map(str, sorted(want)))))
            continue
        for n in hosts:
            if want and n not in want:
                continue
            t = table_target(k.name, n)
            if n in used or t in made or stack.original(t) is not None:
                continue
            if not new_folders and not stack.has_folder(t):
                continue
            if n not in groups:
                groups[n] = min([_bank_groups(stack, n, lang) or 0 for lang in LANGS])
            if groups[n] <= max(k.groups):
                continue
            seg["host"] = n
            break
        if seg["host"] is None:
            mods = sorted({s.owner[key] for key in seg["keys"].values()})
            for mid in mods:
                if want:
                    s.mod_error(mid, "its %s table must go in official DLC package %d, which can't hold it (not "
                                     "installed, it already has a %s table, or it lacks the data/item folder or the "
                                     "text)" % (k.name, min(want), k.name))
                    continue
                s.mod_error(mid, "no installed official DLC package can hold its %s table (each holds one table of a "
                                 "kind: install another official DLC%s)" % (
                                     k.name, "" if new_folders else ", or a HoD proxy that adds new folders"))
    return s.segments


def drop_errors(s):
    """After plan_hosts: the items of mods that can't be on leave this start (their slots become placeholders)."""
    for key in [kk for kk in s.at if s.owner.get(kk) in s.errors]:
        del s.at[key]
        del s.items[key]
        s.owner.pop(key, None)


# ------------------------------------------------------------------ the files
def _get(row, off, t):
    return struct.unpack_from(recipes.TYPES[t][0], row, off)[0]


def item_row(read, it, what=None, bits=None, by_equips=False):
    """The item's record as the game reads it (k.size bytes: the table-row layout's +4 .. +size+3; text fields not
    yet set) made from read(game path) -> bytes or None. bits: this start's seat bits of its "characters" (seat_bits),
    ORed into the kind's mask after its sets; None: not known yet (an item with "characters" then skips the sold-but-
    nobody-may-use check, since each start gives it at least one bit). by_equips: a seatless start's item whose users
    OpenHoD knows from their "equips" (seat_bits): its mask may be 0."""
    k = KINDS[it["kind"]]
    what = what or "item %s" % it["id"]
    if it["blank"]:
        row = bytearray(k.size + 4)
    else:
        src = read(it["from"])
        if src is None or len(src) < 16 or src[:4] != k.magic.encode():
            raise ItemError("%s: %s is not a %s table" % (what, it["from"], k.magic))
        ver, count = struct.unpack_from(">II", src, 4)
        if ver != k.version:
            raise ItemError("%s: %s is table version %d, not %d" % (what, it["from"], ver, k.version))
        if it["row"] >= count or 16 + (it["row"] + 1) * k.size + 4 > len(src):
            raise ItemError("%s: %s has no row %d" % (what, it["from"], it["row"]))
        row = bytearray(src[16 + it["row"] * k.size:16 + (it["row"] + 1) * k.size + 4])
    for off, t, v in it["check"]:
        if _get(row, off, t) != v:
            raise ItemError("%s: row %d +0x%X of %s is %d, not %d (another version of the table?)" % (
                what, it["row"], off, it["from"], _get(row, off, t), v))
    for off, n, byte in it["fill"]:
        row[off:off + n] = bytes([byte]) * n
    for off, t, v in it["set"]:
        struct.pack_into(recipes.TYPES[t][0], row, off, v)
    if bits:   # (the characters it names, by their seats on this start: HOST_CARDS_RE P1)
        struct.pack_into(">I", row, k.mask, _get(row, k.mask, "u32") | bits)
    if k.name in SHOP:   # (after the sets: not sold unless "shop" says so, so a row copied from a sold item stays out)
        cls, price = SHOP[k.name]
        shop = it.get("shop")
        struct.pack_into(">H", row, cls, shop["class"] if shop else 0)
        if shop:
            struct.pack_into(">I", row, price, shop["price"])
            if k.mask is not None and not _get(row, k.mask, "u32") and not by_equips and \
                    not (it.get("characters") and bits is None):
                raise ItemError("%s: it is sold, but its character mask (+0x%X) is 0, so no character can use it and "
                                "the shop never lists it" % (what, k.mask))
    return row[4:]   # (the game's record: the row from +4 and the word after it)


def build(s, read):
    """The files of the step "Item slots" for this start: {target: bytes}. read(target): the files as the mods left
    them (Stack.get). Raises ItemError."""
    files, banks = {}, {}
    for host in sorted({seg["host"] for seg in s.segments if seg["host"] is not None}):   # (BASE first)
        segs = sorted((seg for seg in s.segments if seg["host"] == host),
                      key=lambda g: (list(KINDS).index(g["kind"]), g["first"]))
        if not any(seg["keys"] for seg in segs):
            continue
        texts = {}
        for lang in LANGS:
            b = read(bank_target(host, lang))
            if b is None:
                raise ItemError("official DLC package %d has no %s text" % (host, lang) if host != BASE else
                                "the game has no %s text" % lang)
            try:
                texts[lang] = txrc.read(b)
            except (ValueError, struct.error) as e:
                raise ItemError("package %d's %s text can't be read (%s)" % (host, lang, e)) from None
        base = {}

        def game_text(lang, g, i):
            if lang not in base:
                b = read("data/text/textres_%s.txrc" % lang)
                base[lang] = txrc.read(b)[1][0] if b is not None else None
            try:
                return base[lang][g][i]
            except (TypeError, IndexError):
                raise ItemError("the game's %s text has no string %d in group %d" % (lang, i, g)) from None

        def add(pair_of_lang, groups):
            """Appends one name/description pair in every language (pair_of_lang(lang) -> [name, desc]) at one index."""
            g1, g2 = groups
            top = max(len(texts[lang][1][0][g]) for lang in LANGS for g in (g1, g2))
            for lang in LANGS:
                gs = texts[lang][1][0]
                for g in (g1, g2):
                    gs[g].extend([""] * (top - len(gs[g])))
                name, desc = pair_of_lang(lang)
                gs[g1].append(game_text(lang, *name["game"]) if isinstance(name, dict) else name)
                gs[g2].append(game_text(lang, *desc["game"]) if isinstance(desc, dict) else desc)
            return top
        for seg in segs:
            k = KINDS[seg["kind"]]
            if not seg["keys"]:
                continue
            rows, first_real, placeholder = [], None, None
            if k.base_only:   # (appended to the base table as the mods left it: its rows up to the run are kept)
                old = read(table_target(k.name, BASE))
                if old is None or len(old) < 20 or old[:4] != k.magic.encode() or \
                        struct.unpack_from(">I", old, 4)[0] != k.version:
                    raise ItemError("the game's %s.dat is not a %s table" % (k.set, k.magic))
                count, first = struct.unpack_from(">II", old, 8)
                if first != 0 or len(old) != 20 + count * k.size:
                    raise ItemError("the game's %s.dat has an unknown layout" % k.set)
                if seg["first"] < count:
                    raise ItemError("the %s table already has %d rows (a mod adds rows of its own above index %d)" % (
                        k.name, count, seg["first"] - 1))
                rows = [None] * (seg["first"] - count)   # (indexes no item of this start holds: placeholders)
            for i in range(seg["first"], seg["last"] + 1):
                key = seg["keys"].get(i)
                if key is None:
                    rows.append(None)
                    continue
                it = s.items[key]
                if it.get("characters") and key not in s.bits:   # (never a silent drop: seat_bits first)
                    raise ItemError("item %s names characters, but this start's seats were not given (seat_bits)" %
                                    it["id"])
                row = item_row(read, it, bits=s.bits.get(key), by_equips=key in s.by_equips)
                t = add(lambda lang: it["text"][lang], k.groups)
                for off in k.text:
                    struct.pack_into(">I", row, off - 4, t)
                rows.append(bytes(row))
                first_real = first_real or bytes(row)
            for n, r in enumerate(rows):
                if r is None:
                    if placeholder is None:
                        placeholder = add(lambda lang: list(PLACEHOLDER), k.groups)
                    row = bytearray(first_real)
                    if k.mask is not None:
                        struct.pack_into(">I", row, k.mask - 4, 0)
                    else:   # (no known mask: a row of zeros, not a working copy of a real item)
                        row = bytearray(k.size)
                    if k.name in SHOP:   # (never sold: the first real row may be)
                        struct.pack_into(">H", row, SHOP[k.name][0] - 4, 0)
                    for off in k.text:
                        struct.pack_into(">I", row, off - 4, placeholder)
                    rows[n] = bytes(row)
            if k.base_only:
                files[table_target(k.name, BASE)] = old[:8] + struct.pack(">I", count + len(rows)) + old[12:] + \
                    b"".join(rows)
                continue
            files[table_target(k.name, host)] = (k.magic.encode() + struct.pack(">IIII", k.version, len(rows),
                                                                                  seg["first"], 0) + b"".join(rows))
        for lang in LANGS:
            key, groups = texts[lang]
            try:
                out = txrc.write(groups, key)
            except ValueError as e:
                raise ItemError("package %d's %s text can't be written (%s)" % (host, lang, e)) from None
            if txrc.read(out)[1] != groups:
                raise ItemError("package %d's %s text does not read back" % (host, lang))
            files[bank_target(host, lang)] = out
            banks[(host, lang)] = True
    return files


def step_overlays(files):
    """Overlay-like records of the step's files for Stack.commit (the text composes; the tables are new files)."""
    return [{"id": "item-slots-%d" % n, "target": t, "file": None, "new": not composes(t),
             "build": {"kind": "table-row" if t.endswith(".dat") else "text-add", "params": {}}}
            for n, t in enumerate(sorted(files))]


def behaviour_data(s, mod_id, mapping, items, what="behaviour.items"):
    """A behaviour mod's "items" data file: {local name: {"kind", "type", "index", "id", "cast", "uuid"}}, from its
    block's {local name: reference}. Raises ItemError."""
    out = {}
    for name, ref in (mapping or {}).items():
        if is_official(ref):
            out[name] = official_info(ref, "%s.%s" % (what, name))
            continue
        key, kind = ref_kinds(ref, mod_id, items, "%s.%s" % (what, name))[0]
        u = s.uuid_of(key)
        if u not in s.at:
            raise ItemError("%s.%s: the item %s is not on this start" % (what, name, ref.get("name") or key))
        out[name] = s.info(u)
    return out
