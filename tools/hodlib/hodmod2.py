"""The reader of mod format 2, the mod format with no slot numbers (docs/research/OPENHOD_100_CHAR_MODS.md).

parse(manifest, files) checks a "format_version": 2 hodmod.json and gives a Mod: plain frozen dataclasses. It assigns no
number, writes no file and knows nothing about the loader's state, so the same manifest always gives the same Mod.

  A name in a manifest becomes a Ref:
    "red-bag"                 this mod's item or character with that id
    "<uuid>"                  another mod's item or character ({"uuid", "name"} too: the name is for messages)
    "game:weapon/confodere"   the game's own (gamenames.py; hodtools names <text>)

  A field that chooses a slot number is refused with its JSON path and what to write instead (NUMBER_FIELDS; number_fields()
  lists every one of them in a manifest). Amounts are numbers as before.

Row values ("set") are named (VALUES). One with no name yet goes by its byte offset in the table-row layout (the 4 bytes
before a row belong to the row before it: offsets start at 4, as in format 1): {"+0x10": ["u16", 200]}.

Errors are Mod2Error, whose message starts with the JSON path (also in .path).
"""
import dataclasses
import difflib
import re
import struct
import uuid

from . import charlayout, gamenames, identity, itemslots, kinds, mod2enemies, recipes, resources, resrecipes, textkeys

FORMAT_VERSION = 2
MAX_ITEMS = 1024
MAX_MARTIAL = 89       # (the game reads martial arts from one table of 100 places, 11 of them its own; for all mods together)
MAX_CHARACTERS = 256   # (no limit of the game's: only so that a broken file is refused)
MAX_LOOT = 4096
MAX_SCRIPTS = 4096     # (no limit of the engine's: only so that a broken file is refused)
MAX_ART = 1024
LANGS = itemslots.LANGS
ID_RE = itemslots.ID_RE
GAME_RE = re.compile(r"^game:([a-z]+)/([a-z0-9-]+)\Z")
OFFSET_RE = re.compile(r"^\+?0x([0-9a-fA-F]{1,3})\Z")
NUMBER_RE = re.compile(r"^(0x[0-9a-f]+|[0-9]+)\Z")   # (an item id written as text)
# The game's 15 equipment slots by name, in its order.
SLOTS = ("main_hand", "off_hand", "head", "body", "arms", "feet", "accessory_1", "accessory_2", "skill", "skill_2",
         "skill_3", "skill_4", "special", "enchanted", "item")
_SKILLS = ("subweapon", "darkmagic", "spell", "spirit", "soul", "glyph", "beast")
SLOT_KINDS = dict({s: ("weapon",) for s in SLOTS[:2]}, special=("soul", "glyph", "beast", "martial"), enchanted=("soul",),
                  item=("consumable",), **{s: ("armor",) for s in SLOTS[2:8]}, **{s: _SKILLS for s in SLOTS[8:12]})
DECLARED_SLOT = {"skill": SLOTS[8:12], "special": ("special",), "enchant": ("enchanted",)}   # (an item's "slot" key)
# A character's stats and their largest values (the def record's: u16 for the first two, a byte each for the rest).
STATS = {"hp": 9999, "mp": 9999, "str": 255, "int": 255, "con": 255, "mnd": 255, "lck": 255}
GROWTH = ("none", "owned", "mastery")   # (what the items of a growth list give a character: nothing, or a bonus for each one
#                                           it owns or has mastered)
GROWTH_KINDS = ("subweapon", "glyph", "spirit", "beast")   # (the item kinds that have mastery)
MECHANICS = "char-mechanics"   # (the OpenHoD feature that reads "mechanics", and more than OLD_BORROWS borrowed moves)
CASTS = "char-casts"           # (the OpenHoD feature whose cast router runs the "mechanics" groups that cast)
ARTS = "char-arts"             # (the OpenHoD feature whose command step starts the typed "mechanics" groups)
OLD_BORROWS = 4


def _named(mechanics):
    """A character's "mechanics" ({"from": Ref, "group"}) with template names, for behaviourmod.casts_used / arts_used."""
    from . import sharedchars
    named = []
    for m in mechanics:
        try:
            named.append({"from": sharedchars.template_name(m["from"]), "group": m.get("group")})
        except sharedchars.SharedCharError:
            pass   # (not a host: refused where the character's moves are checked)
    return named


class Mod2Error(ValueError):
    def __init__(self, path, why):
        super().__init__("%s: %s" % (path, why) if path else why)
        self.path = path


# ------------------------------------------------------------------ what a manifest becomes
@dataclasses.dataclass(frozen=True)
class Ref:
    """One thing a manifest names. uuid is what code goes by. source: "local" (this mod's), "mod" (another mod's: kind
    is None for an item, since only that mod knows it) or "game". name: the local id, the other mod's name for messages,
    or the game: name's second part. number: what identity.official() takes, for "game" only."""
    source: str
    kind: str | None
    name: str
    uuid: str
    number: int | None = None

    def __str__(self):
        return "game:%s/%s" % (self.kind, self.name) if self.source == "game" else self.name or self.uuid


@dataclasses.dataclass(frozen=True)
class Asset:
    """Where a picture, art or sound comes from. source: "file" (path: the file), "folder" (path: ends in "/"), "art"
    (art: the id of an art recipe of the mod), "game" (ref: the game's item whose art or icon is used) or "cell" (cell: a
    picture of the game's icon sheet for the item's kind that no item of the game shows, gamenames.ICONS)."""
    source: str
    path: str = ""
    art: str = ""
    ref: Ref | None = None
    cell: int = 0


@dataclasses.dataclass(frozen=True)
class Text:
    """A text, {language: string}, always with "en". game: it is one of the game's own, (group, line): the Mod Loader takes it
    from the player's own files in every language, and langs has the English one alone."""
    langs: dict
    game: tuple | None = None

    def get(self, lang):
        return self.langs.get(lang, self.langs["en"])


@dataclasses.dataclass(frozen=True)
class RowValue:
    """One value put in an item's row: `type` (recipes.TYPES) at `offset` in the table-row layout. mask: only these bits
    are the value's, the row keeps the others (None: all). name: "" for one given by its offset."""
    name: str
    offset: int
    type: str
    value: int
    mask: int | None = None


@dataclasses.dataclass(frozen=True)
class Item:
    id: str
    uuid: str
    kind: str                      # (itemslots.KINDS)
    copy_of: Ref | None            # (the game's item whose row it starts from; None: a blank row)
    name: Text
    description: Text
    icon: Asset | None             # (None: the icon of its row)
    art: Asset | None              # (None: the art of its row)
    values: tuple = ()             # (RowValue, in the manifest's order)
    shop: dict | None = None       # ({"price", "class"}: itemslots' form; None: not sold)
    slot: str | None = None        # ("skill" | "special" | "enchant"; None: the kind's own rule)
    motion: str | int | None = None
    menu_category: str | int | None = None
    glyph: bool | None = None      # (weapons: in Shanoa's hands a glyph, or a plain weapon; None: by its row)
    shot: str | None = None        # (the id of the mod's shot its cast fires; None: that of copy_of)
    hit_boxes: str | None = None   # (weapons with art of their own: the mod's .json file with other hit boxes for its frames)
    chests_like: Ref | None = None   # (a game item: it turns up in the game's own chests by chance where that one does)


@dataclasses.dataclass(frozen=True)
class Equips:
    like: Ref | None = None        # (a game: character: everything it may use)
    items: tuple = ()              # (Ref)
    kinds: tuple = ()              # (item kinds it may use every item of)
    rows: tuple = ()               # (equipment rows shown although the character's own rule hides them: slot names)


@dataclasses.dataclass(frozen=True)
class Character:
    """A character the mod adds. host: the game: character whose moves and module it runs on."""
    id: str
    uuid: str
    name: Text
    title: Text | None
    bio: Text | None
    host: Ref
    stats: dict                    # ({name of STATS: value}; a missing one is the host's)
    start: dict                    # ({slot of SLOTS: Ref})
    skill_list: tuple              # (Ref: of "skill_list", or the items of "growth")
    equips: Equips | None          # (None: not given)
    body: Asset | None
    voice: Asset | None
    menu_art: Asset | None
    slot_icons: dict               # ({slot: Asset})
    scripts: tuple                 # (script ids)
    motions: str | None            # (the mod's file)
    hidden: bool = False
    empty: tuple = ()              # (start slots the manifest sets to null: nothing in them)
    growth: str | None = None      # (one of GROWTH; None: "skill_list", whose items choose the rule)
    fixed_slots: tuple | None = None   # (slots the player can't change; None: the host's)
    no_voice: bool = False         # ("voice": false: silent. voice None without it: the host's voice)
    select_voice: Asset | None = None   # (a bank with the Character Select line, made by an art recipe)
    move: dict = dataclasses.field(default_factory=dict)   # ({movement field of the host: value})
    native_off: tuple = ()         # (the host's own moves that are turned off: group names)
    borrow: tuple = ()             # (other characters' moves: {"name", "from": Ref, "state", ...}, behaviourmod.check_borrow)
    mechanics: tuple = ()          # (other characters' mechanics: {"from": Ref, "group"})
    states: tuple = ()             # (the ids of the states its scripts make with hod.state)
    held: tuple = ()               # (moves that go on while a button is held: behaviourmod.check_held)
    hurt: tuple = ()               # (states it goes to when hurt: behaviourmod.check_hurt)
    layout: dict | None = None     # (its skill sets and slot groups: an entry of charlayout.parse)
    hud_icon: str | tuple | None = None   # (its head in the HUD: the mod's .png, or (left, top, right, bottom) of the portrait.
    #                                       None: menu_art has the finished picture, g_face.dds)
    menu_boxes: dict = dataclasses.field(default_factory=dict)   # ({one of MENU_BOXES: [left, top, right, bottom]})
    menu_like: Ref | None = None   # (the game: character whose menu pictures the portrait is laid out like; None: Simon)
    slot_names: dict = dataclasses.field(default_factory=dict)   # ({slot: Text}: the header of that slot's equipment list)
    commands: tuple = ()           # (Command: what the host's typed commands ask for)
    select_cue: dict = dataclasses.field(default_factory=dict)   # ({"cue"[, "cue_ja"]}: select_voice's line by its name)


@dataclasses.dataclass(frozen=True)
class CharacterChange:
    """What the mod adds to one of the game's characters (an entry whose id is a game: name)."""
    character: Ref
    equips: Equips | None
    slot_icons: dict
    scripts: tuple
    slot_names: dict = dataclasses.field(default_factory=dict)


@dataclasses.dataclass(frozen=True)
class Command:
    """What one of the host's typed commands (its place in the host's own list) asks for: a martial art, WEAPON_SKILL (the
    skill of the weapon in that hand) or None, nothing."""
    place: int
    ask: Ref | str | None


@dataclasses.dataclass(frozen=True)
class ChestEntry:
    """One item put in (or, remove=True, taken out of) a chest. difficulty: "normal", "hard" or None for both. chest:
    "boss" or the chest's place in the stage, from 1. chance: percent, None with remove."""
    stage: Ref
    difficulty: str | None
    chest: str | int
    item: Ref
    chance: float | None
    remove: bool = False


@dataclasses.dataclass(frozen=True)
class DropEntry:
    enemy: Ref                     # (a game: enemy, the mod's own (source "local") or another mod's ("mod"))
    item: Ref
    chance: float                  # (percent)


@dataclasses.dataclass(frozen=True)
class Script:
    id: str
    language: str                  # ("lua" | "wasm")
    path: str


@dataclasses.dataclass(frozen=True)
class Sound:
    """A sound bank for the mod's scripts, which find it as hod.data("assets").sounds[id]."""
    id: str
    art: str                       # (the art recipe that makes the bank)


@dataclasses.dataclass(frozen=True)
class Sprite:
    """A sprite only the mod's scripts draw, which find it as hod.data("assets").sprites[id]. uuid: what its files are named
    by, made from the mod's and the id."""
    id: str
    uuid: str
    art: Asset


@dataclasses.dataclass(frozen=True)
class ArtRecipe:
    """A resource recipe (resrecipes.KINDS) whose output other parts name with {"art": id}. params: as written, checked
    only for slot numbers; the step that runs the recipe gives it the ones it needs. output: the names of the files taken of
    those it makes (a sprite's pages and palettes come with its .opd); (): all."""
    id: str
    kind: str
    params: dict
    output: tuple = ()


@dataclasses.dataclass(frozen=True)
class Look:
    """One more color or alternate sprite of a character (hodlib/looks.py; docs/research/OPENHOD_LOOKS.md)."""
    uuid: str
    character: Ref                 # (the game's, this mod's or another mod's)
    name: Text
    base: int = 0                  # (the game's color, 0-7, that stands in for it)
    recolor: dict | None = None    # ({"color", "hue", "saturation", "brightness", "all", "keep": (color numbers)})
    colors: dict = dataclasses.field(default_factory=dict)   # ({color number 1-15: "rrggbb"})
    palette: str | None = None     # (the mod's picture with its 16 colors)
    frames: str | None = None      # (the mod's folder of pictures, "files/.../")
    filter: dict | None = None     # ({"mosaic": 2-8})


@dataclasses.dataclass(frozen=True)
class Levels:
    """What the mod gives levels ("levels", docs/research/OPENHOD_FORMAT2_STAGE_KEYS.md). kinds: its collision shapes and
    mirror tags as format 1's parsed rows (kinds.parse_levels: a tag with its own prompt text has its text key there);
    prompt_keys: those texts by key (also in Mod.text_keys)."""
    time_limit: bool = False       # (chapters that need the mod start their stages with their own time limit)
    music_zones: bool = False      # (the mod serves the music zones of chapters that need it)
    kinds: dict = dataclasses.field(default_factory=dict)
    prompt_keys: dict = dataclasses.field(default_factory=dict)

    def __bool__(self):
        return bool(self.time_limit or self.music_zones or self.kinds)


@dataclasses.dataclass(frozen=True)
class Mod:
    uuid: str
    id: str
    version: int
    title: str
    summary: str
    author: str
    warning: str
    published: dict | None
    made_with: object
    depends: tuple
    conflicts_with: tuple
    load_after: tuple
    load_before: tuple
    needs_features: tuple
    items: tuple                   # (Item)
    characters: tuple              # (Character)
    character_changes: tuple       # (CharacterChange)
    chests: tuple                  # (ChestEntry)
    drops: tuple                   # (DropEntry)
    scripts: tuple                 # (Script)
    art: tuple                     # (ArtRecipe)
    resources: dict | None         # (as written; resources.parse takes it)
    text_keys: dict                # ({key: {lang: text}})
    missing_art: tuple = ()        # (art ids named by a mod that has no "art" block: an install refuses them)
    data: dict = dataclasses.field(default_factory=dict)   # ({name: the mod's .json file}: hod.data(name) in its scripts)
    sounds: tuple = ()             # (Sound)
    extra: object = None           # (mod2files.Extra: options, replaced game files, files made for the scripts)
    charparts: dict | None = None  # (the parts the Character Builder made it from: for the Builder alone)
    enemies: tuple = ()            # (mod2enemies.Enemy)
    shots: tuple = ()              # (mod2enemies.Shot)
    looks: tuple = ()              # (Look)
    levels: Levels = dataclasses.field(default_factory=Levels)
    sprites: tuple = ()            # (Sprite)

    def item(self, name_or_uuid):
        return next((i for i in self.items if name_or_uuid in (i.id, i.uuid)), None)

    def character(self, name_or_uuid):
        return next((c for c in self.characters if name_or_uuid in (c.id, c.uuid)), None)

    def script(self, sid):
        return next((s for s in self.scripts if s.id == sid), None)


# ------------------------------------------------------------------ row values
ELEMENTS = {"slash": 1, "strike": 2, "pierce": 4, "fire": 8, "ice": 0x10, "lightning": 0x20, "holy": 0x40, "dark": 0x80,
            "curse": 0x200, "poison": 0x400, "stone": 0x800}
_ELEMENT_MASK = sum(ELEMENTS.values())
_S16 = "s16"   # (signed: stored as recipes' u16)
_STATS5 = ("str", "int", "con", "mnd", "lck")
_RESIST = ("slash", "strike", "pierce", "fire", "ice", "lightning", "holy", "dark", "curse", "poison", "stone")


def _skill(rarity=0x3C):
    return {"element": (0x10, "element"), "power": (0x20, _S16), "power_max": (0x22, _S16), "mp": (0x28, "u16"),
            "rarity": (rarity, "rarity")}


# {kind: {name: (offset, type)}}, from the game's own readers of the rows: 823CA298 (MP), 823C9ED8 (rarity), 8246C840 and
# 8245D178 (weapon attack, at no and at full mastery), 8246C8A8 (its defense), 8245DF78 / 8245E2B0 / 8245B100 (the five
# stats of weapons, armor and food), 823FE0D0 (resistances), 8246E658 (armor defense), 8246E5F0 (ability), 823CA4E0 and
# 82533608 (sub-weapon power), 8246EB20 / 8246EB90 / 8246EC00 (soul power and MP). The element bits: the official rows.
VALUES = {
    "weapon": dict({"attack": (0x20, _S16), "attack_max": (0x22, _S16), "defense": (0x24, _S16),
                    "element": (0x0E, "element"), "mp": (0x28, "u16"), "rarity": (0x94, "rarity")},
                   **{s: (0x12 + 2 * i, _S16) for i, s in enumerate(_STATS5)}),
    "armor": dict({"defense": (0x40, _S16), "ability": (0x12, "u16"), "ability_value": (0x30, _S16),
                   "rarity": (0x4C, "rarity")},
                  **{s: (0x32 + 2 * i, _S16) for i, s in enumerate(_STATS5)},
                  **{"resist_" + r: (0x18 + 2 * i, _S16) for i, r in enumerate(_RESIST)}),
    "subweapon": {"element": (0x0A, "element"), "power": (0x0E, _S16), "power_max": (0x10, _S16), "mp": (0x14, "u16"),
                  "rarity": (0x44, "rarity")},
    "soul": {"element": (0x16, "element"), "power": (0x26, _S16), "power_max": (0x28, _S16), "mp": (0x2E, "u16"),
             "rarity": (0x3E, "rarity")},
    "darkmagic": _skill(), "spell": _skill(), "glyph": _skill(), "spirit": _skill(), "beast": _skill(),
    "martial": {"element": (0x10, "element"), "power": (0x20, _S16), "mp": (0x26, "u16"), "rarity": (0x3A, "rarity")},
    "consumable": dict({"rarity": (0x38, "rarity")}, **{s: (0x22 + 2 * i, _S16) for i, s in enumerate(_STATS5)}),
    "special": {"rarity": (0x38, "rarity")},
}
# The icon word of each kind (sub_823C9448's offsets + 4: MODS_100_ICON_RE.md section 1.1).
ICON_AT = {"weapon": 0x30, "armor": 0x44, "subweapon": 0x1A, "soul": 0x34, "darkmagic": 0x32, "spell": 0x32,
           "glyph": 0x32, "spirit": 0x32, "beast": 0x32, "martial": 0x30, "consumable": 0x34, "special": 0x34}
# The game's icon sheet of each kind (special: not known).
ICON_SHEET = dict({k: "sub" for k in ("subweapon", "soul", "darkmagic", "spell", "glyph", "spirit", "beast", "martial")},
                  weapon="weapon", armor="armor", consumable="item")
# The chest pool words of each kind, number and flag (CHEST_POOLS.md's offsets + 4).
POOL_AT = {"weapon": 0x04, "armor": 0x0C, "subweapon": 0x40, "soul": 0x3A, "darkmagic": 0x38, "martial": 0x36,
           "consumable": 0x0C}


def _reserved(kind):
    """[(first byte, end, what to write instead)] of a kind's row fields that only the Mod Loader writes."""
    k = itemslots.KINDS[kind]
    out = [(o, o + 4, 'its text: use "name" and "description"') for o in k.text]
    out.append((ICON_AT[kind], ICON_AT[kind] + 2, 'its icon: use the item\'s "icon"'))
    if k.mask is not None:
        out.append((k.mask, k.mask + 4, "the characters that may use it: list the item in the character's \"equips\""))
    if kind == "weapon":
        out.append((0x54, 0x94, 'its art: use the item\'s "art"'))
    if kind in itemslots.SHOP:
        cls, price = itemslots.SHOP[kind]
        out += [(cls, cls + 2, 'its shop class: use the item\'s "shop"'), (price, price + 4,
                                                                          'its price: use "shop": {"price": ...}')]
    if kind in POOL_AT:
        out.append((POOL_AT[kind], POOL_AT[kind] + 4, 'its chest pool: name the chests in "loot"'))
    return out


# ------------------------------------------------------------------ slot numbers
_INDEX = "leave it out: the Mod Loader picks the index at each start, and everything names the item by its id"
_ROW = 'write "copy_of": "game:<kind>/<name>" (hodtools names <text> finds it), or "blank": true'
_ICON = 'write "icon": "files/<picture>.png", a 16x16 picture'
_SEAT = "leave it out: characters have no seat, and scripts name the character by its id"
_PACKAGE = "leave it out: the Mod Loader puts every mod in one package of its own making"
_TEXT = "write the text itself where it is used (a string, or {\"en\": ..., \"ja\": ...})"
_SHOT = "leave it out: the Mod Loader numbers shots, and everything names them"
_EQUIPS = 'list the item in "equips" of each character that may use it'
_CODE = kinds.NO_CODE
_ALIAS = 'write "alias": "game:cell/<name>" (hodtools names --kind cell)'
_PROMPT = 'write "game:text/<name>" (hodtools names --kind text) or the text itself'
NUMBER_FIELDS = {
    "default_code": _CODE, "code": _CODE, "codes": _CODE,
    "index": _INDEX, "tested_index": _INDEX, "max_index": _INDEX, "first": _INDEX, "last": _INDEX, "item_id": _INDEX,
    "weapon_index": 'write "start": {"main_hand": "<the weapon\'s id>"}', "weapon": 'write "start": {"main_hand": "<the weapon\'s id>"}',
    "table-row": _ROW, "row": _ROW, "from": _ROW, "from_sha256": _ROW, "check": _ROW, "fill": _ROW, "expect_rows": _ROW,
    "cell": _ICON, "cells": _ICON, "sheet": _ICON, "icon_cell": _ICON, "icon_id": _ICON, "icon_index": _ICON,
    "seat": _SEAT, "seats": _SEAT, "pin": _SEAT, "character_id": _SEAT, "def": _SEAT,
    "seat_bits": _EQUIPS, "bits": _EQUIPS, "mask": _EQUIPS, "characters_mask": _EQUIPS, "table-bits": _EQUIPS,
    "package": _PACKAGE, "packages": _PACKAGE, "built_package": _PACKAGE, "max_package": _PACKAGE,
    "text": _TEXT, "text_id": _TEXT, "text_ids": _TEXT, "text_index": _TEXT, "text_group": _TEXT, "text_groups": _TEXT,
    "name_text": _TEXT, "title_text": _TEXT, "bio_text": _TEXT,
    "shot": _SHOT, "shot_id": _SHOT, "shot_type": _SHOT, "art_id": 'write "art": "files/<folder>/"',
    "sprite_id": 'write "art": "files/<folder>/"', "menu_slot": 'write "menu_art": "files/<folder>/"',
    "portrait_slot": 'write "menu_art": "files/<folder>/"',
}
# Inside an art recipe's params, where words like "index", "first" or "from" are places in the art's own source.
ART_NUMBER_FIELDS = {k: _ICON + '; the recipe\'s result is named {"art": "<id>"}' for k in (
    "cell", "cells", "sheet", "icon_cell", "icon_id")}
ART_NUMBER_FIELDS.update({k: NUMBER_FIELDS[k] for k in (
    "seat", "package", "built_package", "max_package", "tested_index", "max_index", "character_id", "expect_rows")})
ART_NUMBER_FIELDS.update({"cell%d" % n: ART_NUMBER_FIELDS["cell"] for n in range(2, 10)})
ART_NUMBER_FIELDS["slot"] = "leave it out: the Mod Loader gives it a place"
ART_NUMBER_FIELDS["sprite_id"] = "leave it out: the item that uses this art names it with \"art\""
# A rom-weapon recipe's "slot" is the weapon's place in the disc's own WEAPON0.BIN.
ROM_WEAPON_FIELDS = {k: v for k, v in ART_NUMBER_FIELDS.items() if k != "slot"}
MENU_RECIPES = ("character-menu-art", "nathan-menu-art")   # (the recipes that make all four menu pictures, g_face.dds with them)
# Whole blocks of format 1.
OLD_BLOCKS = {
    "item_slots": 'write the items in "items"', "needs": "leave it out: the Mod Loader sees what a mod uses",
    "groups": "format 2 has no memory or code changes", "builds": "leave it out: format 2 runs on OpenHoD only",
    "behaviour": 'write the scripts in "scripts" and name them in the characters that use them',
    "character_layout": 'write "layout" in the character', "enemy_kit": 'write the enemies in "enemies" and their shots in "shots"',
    "features": "format 2 has no features: OpenHoD has them built in", "loader": "leave it out",
    "requires": 'write "depends", by uuid', "conflicts": 'write "conflicts_with", by uuid',
}
_OPAQUE = ("resources", "text_keys", "made_with", "published", "depends", "conflicts_with", "load_after", "load_before",
           "data", "bins", "options", "overlays", "charparts")
_OPAQUE_CHARACTER = ("commands", "move", "borrow", "mechanics", "layout", "held", "hurt")   # (words like "from" mean something else there)


_DEVICE = re.compile(r"(?i)(con|prn|aux|nul|com[0-9]|lpt[0-9])(\..*)?")


def _safe_name(v, path):
    """Refuse a file or folder name Windows reads as another file, a device or a stream."""
    for part in v.split("/") if isinstance(v, str) else ():
        if re.search(r'[<>:"|?*\x00-\x1f]', part) or (part not in (".", "..") and part != part.rstrip(". ")) or \
                _DEVICE.fullmatch(part):
            raise Mod2Error(path, "Windows can't hold a file named %r" % part[:40])


def _same_names(files):
    """Refuse files whose names differ only in upper and lower case: Windows would write one over the other."""
    seen = {}
    for n in sorted(files or ()):
        if seen.setdefault(n.lower(), n) != n:
            raise Mod2Error("files", "%s and %s differ only in upper and lower case" % (seen[n.lower()], n))


def _join(path, key):
    if isinstance(key, int):
        return "%s[%d]" % (path, key)
    return "%s.%s" % (path, key) if path else str(key)


def _number_why(key, value, advice):
    v = value if isinstance(value, (int, str)) and len(str(value)) < 24 else None
    return "format 2 has no slot numbers%s; %s" % ("" if v is None else " (%s here)" % (v,), advice)


def _scan(v, path, fields, out):
    if isinstance(v, list):
        for i, x in enumerate(v):
            _scan(x, _join(path, i), fields, out)
    elif isinstance(v, dict):
        if "item" in v and "as" in v:   # (a format 1 reference: {"item": ..., "as": "id"})
            out.append((path, "write the item's id itself instead of {\"item\": ..., \"as\": ...}"))
            return
        for key, x in v.items():
            p = _join(path, key)
            if not path and key in _OPAQUE:
                continue
            if not path and key in OLD_BLOCKS:
                out.append((p, "not in format 2: %s" % OLD_BLOCKS[key]))
            elif mod2enemies.scan_script(x, path, key):
                continue
            elif key in fields:
                out.append((p, _number_why(key, x, fields[key])))
            elif key == "characters" and path.startswith("items["):
                out.append((p, _number_why(key, None, _EQUIPS)))
            elif key == "icon" and fields is NUMBER_FIELDS and isinstance(x, (int, float)):
                out.append((p, _number_why(key, x, _ICON)))
            elif key == "art" and path.startswith("items[") and isinstance(x, (int, float)):
                out.append((p, _number_why(key, x, NUMBER_FIELDS["art_id"])))
            elif key == "mask" and re.fullmatch(r"levels\.collision_shapes\[\d+\]", path):
                continue   # (a picture of the shape's body, 16 strings: not format 1's character mask)
            elif key in ("alias", "prompt_text") and isinstance(x, (int, float)) and not isinstance(x, bool):
                out.append((p, _number_why(key, x, _ALIAS if key == "alias" else _PROMPT)))
            elif key in ("name", "title", "bio", "description") and path and isinstance(x, (int, float)):
                out.append((p, _number_why(key, x, _TEXT)))
            elif key in ("set", "stats") and re.fullmatch(r"(items|characters|enemies)\[\d+\]", path):
                continue   # (its keys are names and offsets: _values)
            elif key in _OPAQUE_CHARACTER and re.fullmatch(r"characters\[\d+\]", path):
                continue
            elif key == "params" and path.startswith("art["):
                for k, y in x.items() if isinstance(x, dict) else ():
                    if k != "sources":   # (where the picture lies in the other game's files: "cell" is its size there)
                        _scan({k: y}, p, ROM_WEAPON_FIELDS if v.get("kind") == "rom-weapon" else ART_NUMBER_FIELDS, out)
            else:
                _scan(x, p, fields, out)


def number_fields(m):
    """[(JSON path, what to write instead)] of every field of a manifest that chooses a slot number, or that belongs to
    format 1's numbered blocks."""
    out = []
    _scan(m, "", NUMBER_FIELDS, out)
    return out


# ------------------------------------------------------------------ small checks
def _keys(v, path, known, what="it"):
    if not isinstance(v, dict):
        raise Mod2Error(path, "an object")
    for k in v:
        if k not in known:
            near = difflib.get_close_matches(str(k), known, 1)
            raise Mod2Error(_join(path, k), "%s has no such key%s (it takes %s)" % (
                what, ": did you mean %s?" % near[0] if near else "", ", ".join(known)))


def _list(v, path, most):
    if not isinstance(v, list):
        raise Mod2Error(path, "a list")
    if most is not None and len(v) > most:
        raise Mod2Error(path, "at most %d (%d here)" % (most, len(v)))
    return v


def _need(v, path, key):
    if key not in v:
        raise Mod2Error(path, 'needs "%s"' % key)
    return v[key]


def _whole(v, path, lo, hi):
    if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
        raise Mod2Error(path, "a whole number from %d to %d" % (lo, hi))
    return v


def _line(v, path, most):
    if not isinstance(v, str) or len(v) > most or any(ord(c) < 32 for c in v):
        raise Mod2Error(path, "text of at most %d characters, in one line" % most)
    if any(0xD800 <= ord(c) < 0xE000 for c in v):
        raise Mod2Error(path, "text without half of a character (an emoji cut in two)")
    return v


def _uuid(v, path):
    try:
        return identity.parse(v, "it")
    except identity.IdentityError:
        raise Mod2Error(path, "a uuid (`identity.py --mint` makes a new one)") from None


def _id(v, path):
    if not isinstance(v, str) or not ID_RE.match(v) or identity.is_uuid(v) or NUMBER_RE.match(v):
        raise Mod2Error(path, "a name: lower-case letters, digits and - (up to 40), not only digits")
    return v


def _text(v, path, empty=False):
    langs = {"en": v} if isinstance(v, str) else v
    if not isinstance(langs, dict) or set(langs) - set(LANGS) or "en" not in langs:
        raise Mod2Error(path, 'a string, or one per language: {"en": ..., "ja": ...} with en and any of %s' % (
            ", ".join(LANGS)))
    for lang, s in langs.items():
        p = path if isinstance(v, str) else _join(path, lang)
        if not isinstance(s, str) or any(ord(c) < 32 and c != "\n" for c in s):
            raise Mod2Error(p, "a string with no control characters except a newline")
        try:
            size = len(s.encode("utf-8"))
        except UnicodeEncodeError:
            raise Mod2Error(p, "a string with no broken characters") from None
        if size > 1023 or not (s or empty):
            raise Mod2Error(p, "1 to 1023 bytes of text" if not s else "at most 1023 bytes of text (%d here)" % size)
    return Text(dict(langs))


def _game_text(v, path):
    """A text that may also be one of the game's own, "game:text/<name>"."""
    if not isinstance(v, str) or not v.startswith(kinds.TEXT_PREFIX):
        return None
    name = v[len(kinds.TEXT_PREFIX):]
    if gamenames.find_text(name) is None:
        near = gamenames.near_text(name)
        raise Mod2Error(path, "the game has no text named %r%s" % (name, ": did you mean %s?" % " or ".join(near) if near else
                                                                   " (hodtools names <text> --kind text lists those a mod can name)"))
    group, line, english = gamenames.texts()[name]
    return Text({"en": english}, (group, line))


def _chance(v, path):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 < v <= 100:   # (NaN is refused too)
        raise Mod2Error(path, "a percentage above 0, up to 100")
    return float(v)


# ------------------------------------------------------------------ the reader
TOP_KEYS = ("format", "format_version", "uuid", "id", "version", "title", "summary", "author", "warning", "made_with",
            "published", "depends", "conflicts_with", "load_after", "load_before", "needs_features", "items",
            "characters", "looks", "enemies", "shots", "loot", "scripts", "data", "bins", "sounds", "sprites", "art", "resources", "options",
            "overlays", "text_keys", "charparts", "levels")
ITEM_KEYS = ("id", "uuid", "kind", "copy_of", "blank", "name", "description", "icon", "art", "set", "shop", "slot",
             "motion", "menu_category", "glyph", "shot", "chests_like", "hit_boxes")
CHARACTER_KEYS = ("id", "uuid", "name", "title", "bio", "host", "stats", "start", "fixed_slots", "skill_list", "growth",
                  "equips", "layout", "body", "voice", "select_voice", "menu_art", "menu_like", "hud_icon", "menu_boxes",
                  "slot_icons", "slot_names", "scripts", "motions", "commands", "move",
                  "native_off", "borrow", "mechanics", "states", "held", "hurt", "hidden")
MENU_BOXES = ("select", "panel")   # (the parts of a portrait for Character Select and the menus' face panel)
HUD_ICON_HOW = ('"hud_icon": "files/<name>.png" (a square picture of the head), or "hud_icon": {"portrait": [left, top, right, '
                'bottom]} (the part of the menu_art portrait with the head, from 0 to 1, such as [0.3, 0.05, 0.7, 0.3])')
SCRIPT_KEYS = ("commands", "move", "native_off", "borrow", "mechanics", "states", "held", "hurt")   # (a character's keys that the script engine reads)
CHANGE_KEYS = ("id", "equips", "slot_icons", "slot_names", "scripts", "motions")   # ("motions": mod2files)
WEAPON_SKILL = "weapon-skill"   # (a typed command that asks for the skill of the weapon in the hand)
SPRITE_NS = "sprite/"           # (a Sprite's uuid: uuid5(the mod's, this + its id))
MAX_HEADER = 80                 # (characters of a list header: one short line)
LOOK_KEYS = ("uuid", "character", "name", "base", "recolor", "colors", "palette", "frames", "filter")


def command_names(template):
    """The names of a host template's typed commands, in its own order: the game's martial art each asks for, or WEAPON_SKILL."""
    arts = {itemslots.index_of_id(g.number)[1]: g.ref for g in gamenames.names()["martial"].values()}
    return tuple(WEAPON_SKILL if c["kind"] == "weapon_skill" else arts[c["art"]] for c in template.get("commands") or ())


def plain_header(slot, text):
    """Whether every build with list headers shows it (kinds.LABEL_SLOTS and parse_menu_labels' rules): one text of printable
    ASCII for the two slots the first builds know. Any other is shown by its text's name (kinds.HEADERS_FEATURE)."""
    s = text.langs["en"]
    return slot in kinds.HEADER_SLOTS and set(text.langs.values()) == {s} and len(s) <= kinds.MAX_LABEL_TEXT and \
        all(0x20 <= ord(c) <= 0x7E for c in s)


def header_key(who, slot):
    """The text key of a header that isn't plain (the character's id, or game-<name> for one of the game's)."""
    return "slot-name.%s.%s" % (who, slot)


class _Reader:
    def __init__(self, m, files):
        self.m, self.files = m, None if files is None else set(files)
        self.items, self.chars, self.enemies = {}, {}, {}   # ({id: (kind, uuid)}: filled before any reference is read)
        self.scripts, self.art, self.missing_art = {}, None, []
        self.features = set()   # (OpenHoD features its keys need, beside those in "needs_features")

    # ---- names -> Ref
    def game(self, v, path, kinds, what):
        """The Ref of a "game:<kind>/<name>" string whose kind is one of `kinds`."""
        g = GAME_RE.match(v)
        if not g:
            raise Mod2Error(path, "%r: a game name is game:<kind>/<name> (hodtools names <text> finds it)" % v)
        kind, name = g.groups()
        if kind not in gamenames.KINDS:
            raise Mod2Error(path, "the game has no kind %r (%s)" % (kind, ", ".join(gamenames.KINDS)))
        if kind not in kinds:
            raise Mod2Error(path, "%s is a %s, and this takes %s" % (v, kind, what))
        n = gamenames.find(kind, name)
        if n is None:
            near = gamenames.near(kind, name)
            raise Mod2Error(path, "the game has no %s named %r%s" % (
                kind, name, ": did you mean %s?" % " or ".join(near) if near else " (hodtools names <text> searches)"))
        return Ref("game", kind, n.name, n.uuid, n.number)

    def ref(self, v, path, kinds, what, local):
        """The Ref of any name: local {id: (kind, uuid)}, kinds the game kinds it may be, what: for messages."""
        label = ""
        if isinstance(v, dict) and "uuid" in v and not set(v) - {"uuid", "name"}:
            v, label = _uuid(v["uuid"], _join(path, "uuid")), _line(v.get("name", ""), _join(path, "name"), 80)
        if isinstance(v, (int, float)) or isinstance(v, str) and NUMBER_RE.match(v.lower()):
            raise Mod2Error(path, "format 2 has no slot numbers (%s here); write %s by its name: this mod's id, "
                                  "game:<kind>/<name>, or another mod's uuid" % (v, what))
        if not isinstance(v, str):
            raise Mod2Error(path, "the name of %s" % what)
        if v.startswith(gamenames.PREFIX):
            return self.game(v, path, kinds, what)
        if identity.is_uuid(v):
            u = identity.parse(v)
            for name, (kind, mine) in local.items():
                if mine == u:
                    return Ref("local", kind, name, u)
            g = gamenames.by_uuid(u)
            if g is not None:
                return self.game(g.ref, path, kinds, what)
            return Ref("mod", None, label, u)
        if v in local:
            return Ref("local", local[v][0], v, local[v][1])
        near = difflib.get_close_matches(v, list(local), 2) + [
            g.ref for g in (gamenames.find(k, gamenames.slug(v)) for k in kinds) if g]
        raise Mod2Error(path, "this mod has no %s %r%s" % (
            what.split(" ", 1)[-1], v, ": did you mean %s?" % " or ".join(near[:3]) if near else ""))

    def item_ref(self, v, path):
        return self.ref(v, path, gamenames.ITEM_KINDS, "an item", self.items)

    # ---- files
    def file(self, v, path, *ends):
        _safe_name(v, path)
        if not isinstance(v, str) or not v.startswith("files/") or "\\" in v or v.endswith("/") or \
                any(p in ("", ".", "..") for p in v.split("/")):
            raise Mod2Error(path, "a file of the mod: files/<name>%s" % (" or ".join(ends) if ends else ""))
        if ends and not v.lower().endswith(ends):
            raise Mod2Error(path, "a %s file" % " or ".join(ends))
        if self.files is not None and v not in self.files:
            near = difflib.get_close_matches(v, sorted(self.files), 1)
            raise Mod2Error(path, "the mod has no file %s%s" % (v, ": did you mean %s?" % near[0] if near else ""))
        return v

    def art_id(self, v, path):
        """The id in {"art": "<id>"}, or None when v is something else."""
        if not isinstance(v, dict):
            return None
        _keys(v, path, ("art",), "an art recipe's result")
        aid = _id(_need(v, path, "art"), _join(path, "art"))
        if self.art is None:   # (section 2's example names a recipe and shows no "art" block: noted, not refused)
            if aid not in self.missing_art:
                self.missing_art.append(aid)
        elif aid not in self.art:
            near = difflib.get_close_matches(aid, list(self.art), 1)
            raise Mod2Error(_join(path, "art"), "this mod has no art recipe %r%s" % (
                aid, ": did you mean %s?" % near[0] if near else ""))
        return aid

    def folder(self, v, path):
        aid = self.art_id(v, path)
        if aid:
            return Asset("art", art=aid)
        f = v.rstrip("/") if isinstance(v, str) else ""
        _safe_name(f, path)
        if not f.startswith("files/") or "\\" in f or any(p in ("", ".", "..") for p in f.split("/")):
            raise Mod2Error(path, 'a folder of the mod (files/<folder>/), or {"art": "<id>"}')
        f += "/"
        if self.files is not None and not any(n.startswith(f) for n in self.files):
            raise Mod2Error(path, "the mod has no files in %s" % f)
        return Asset("folder", path=f)

    def bank(self, v, path):
        """The Asset of a sound bank that an art recipe makes: {"art": "<id>"}."""
        aid = self.art_id(v, path)
        if aid is None:
            raise Mod2Error(path, 'the art recipe that makes the sound bank: {"art": "<id>"}')
        return Asset("art", art=aid)

    def picture(self, v, path, game=True):
        aid = self.art_id(v, path)
        if aid:
            return Asset("art", art=aid)
        if game and isinstance(v, str) and v.startswith(gamenames.PREFIX):
            return Asset("game", ref=self.game(v, path, gamenames.ITEM_KINDS, "an item"))
        return Asset("file", path=self.file(v, path, ".png"))

    def icon(self, v, path, kind):
        head = "%s%s/" % (gamenames.PREFIX, gamenames.ICON_KIND)
        if not isinstance(v, str) or not v.startswith(head):
            return self.picture(v, path)
        sheet, cell = gamenames.ICONS.get(v[len(head):], (None, 0))
        if sheet is None:
            raise Mod2Error(path, "the game has no icon named %r (hodtools names <text> --kind icon lists them)" % v[len(head):])
        if ICON_SHEET.get(kind) != sheet:
            raise Mod2Error(path, "%s is one of the %s icons, and a %s has none of those" % (v, sheet, kind))
        return Asset("cell", cell=cell)

    # ---- items
    def declare(self, entries, path, out, kinds=False):
        """The ids and uuids of a block's entries, before anything in it is read."""
        for i, e in enumerate(entries):
            p = _join(path, i)
            if not isinstance(e, dict):
                raise Mod2Error(p, "an object")
            if path == "characters" and isinstance(e.get("id"), str) and e["id"].startswith(gamenames.PREFIX):
                continue
            name = _id(_need(e, p, "id"), _join(p, "id"))
            if name in out:
                raise Mod2Error(_join(p, "id"), "%r is used twice" % name)
            u = _uuid(_need(e, p, "uuid"), _join(p, "uuid"))
            if u in self.uuids:
                raise Mod2Error(_join(p, "uuid"), "%s has this uuid already: each thing has its own" % self.uuids[u])
            if gamenames.by_uuid(u):
                raise Mod2Error(_join(p, "uuid"), "this is the uuid of %s: make a new one" % gamenames.by_uuid(u).ref)
            self.uuids[u] = _join(p, "uuid")[:-5]
            kind = {"enemies": "enemy"}.get(path, "character")
            if kinds:
                kind = _need(e, p, "kind")
                if not isinstance(kind, str) or kind not in itemslots.KINDS:
                    raise Mod2Error(_join(p, "kind"), "one of %s" % ", ".join(itemslots.KINDS))
            out[name] = (kind, u)

    def item(self, e, p):
        _keys(e, p, ITEM_KEYS, "an item")
        kind = itemslots.KINDS[e["kind"]]
        blank = e.get("blank", False)
        if not isinstance(blank, bool):
            raise Mod2Error(_join(p, "blank"), "true or false")
        if blank == ("copy_of" in e):
            raise Mod2Error(p, 'needs one of "copy_of" (a game item its row starts from) and "blank": true')
        copy = None
        if not blank:
            c, cp = e["copy_of"], _join(p, "copy_of")
            if not isinstance(c, str) or not c.startswith(gamenames.PREFIX):
                raise Mod2Error(cp, "an item of the game: game:%s/<name> (hodtools names <text> finds it)" % kind.name)
            copy = self.game(c, cp, (kind.name,), "a %s, as the item is" % kind.name)
        art = None
        if "art" in e:
            a, ap = e["art"], _join(p, "art")
            if isinstance(a, str) and a.startswith(gamenames.PREFIX):
                if kind.name != "weapon":
                    raise Mod2Error(ap, "only a weapon can use a game weapon's art")
                art = Asset("game", ref=self.game(a, ap, ("weapon",), "a weapon"))
            else:
                art = self.folder(a, ap)
        like = None
        if "chests_like" in e:
            lp = _join(p, "chests_like")
            if kind.name not in POOL_AT:
                raise Mod2Error(lp, "the game's own chests give only %s by chance" % ", ".join(POOL_AT))
            if not isinstance(e["chests_like"], str) or not e["chests_like"].startswith(gamenames.PREFIX):
                raise Mod2Error(lp, "an item of the game: game:<kind>/<name> (hodtools names <text> finds it)")
            like = self.game(e["chests_like"], lp, tuple(POOL_AT), "one of %s" % ", ".join(POOL_AT))
        boxes = None
        if "hit_boxes" in e:
            bp = _join(p, "hit_boxes")
            if kind.name != "weapon" or art is None or art.source == "game":
                raise Mod2Error(bp, 'only a weapon with art of its own ("art") has it: they are put in its frames')
            boxes = self.file(e["hit_boxes"], bp, ".json")
        unsold = isinstance(e.get("shop"), dict) and e["shop"].get("unlock") == "never"
        try:   # (the rules of these keys are format 1's)
            shop = itemslots._shop(dict(e, shop=dict(e["shop"], unlock="always", **(
                {"price": 1} if type(e["shop"].get("price")) is int and e["shop"]["price"] == 0 else {}))) if unsold else e, kind, p)
            decl = itemslots._decls({k: e[k] for k in ("slot", "motion", "menu_category", "glyph") if k in e}, kind, p)
        except itemslots.ItemError as err:
            why = str(err)
            raise Mod2Error(p, why[len(p) + 2:] if why.startswith(p + ": ") else why) from None
        if unsold:   # (class 0: no shop lists it. The price is what a player gets a quarter of when selling it)
            shop.update({"class": 0, "price": e["shop"]["price"]})
        return Item(
            id=e["id"], uuid=self.items[e["id"]][1], kind=kind.name, copy_of=copy,
            name=_game_text(_need(e, p, "name"), _join(p, "name")) or _text(e["name"], _join(p, "name")),
            description=_game_text(e.get("description"), _join(p, "description")) or
            _text(e.get("description", ""), _join(p, "description"), empty=True), chests_like=like, hit_boxes=boxes,
            icon=self.icon(e["icon"], _join(p, "icon"), kind.name) if "icon" in e else None, art=art,
            values=self.values(e.get("set", {}), _join(p, "set"), kind), shop=shop, slot=decl["slot"],
            motion=decl["motion"], menu_category=decl["menu_category"], glyph=decl["glyph"],
            shot=_id(e["shot"], _join(p, "shot")) if "shot" in e else None)

    def values(self, v, path, kind):
        if not isinstance(v, dict):
            raise Mod2Error(path, 'an object: {"attack": 40}')
        named, reserved, out = VALUES[kind.name], _reserved(kind.name), []
        own = {"price": 'write "shop": {"price": ...} on the item', "icon": _ICON, "art": NUMBER_FIELDS["art_id"],
               "name": 'write "name" on the item', "description": 'write "description" on the item', "mask": _EQUIPS,
               "characters": _EQUIPS}
        for key, x in v.items():
            p = _join(path, key)
            if key in named:
                out += self.named(key, x, p, named, v)
                continue
            if key in own:
                raise Mod2Error(p, "not a row value: %s" % own[key])
            m = OFFSET_RE.match(key)
            if not m:
                near = difflib.get_close_matches(key, list(named), 1)
                raise Mod2Error(p, "a %s has no value of this name%s (it has %s; another one goes by its offset, "
                                   '"+0x10": ["u16", 1])' % (kind.name, ": did you mean %s?" % near[0] if near else "",
                                                             ", ".join(named)))
            if not isinstance(x, list) or len(x) != 2 or not isinstance(x[0], str) or x[0] not in recipes.TYPES:
                raise Mod2Error(p, "a value by its offset is [type, number], with type %s" % ", ".join(recipes.TYPES))
            off, (_f, size) = int(m.group(1), 16), recipes.TYPES[x[0]]
            if off < 4 or off + size > kind.size + 4:
                raise Mod2Error(p, "a %s row's own bytes are +0x4 to +0x%X" % (kind.name, kind.size + 3))
            for a, b, why in reserved:
                if off < b and off + size > a:
                    raise Mod2Error(p, "this is %s" % why)
            for name, (a, t) in named.items():
                if off < a + 2 and off + size > a:
                    raise Mod2Error(p, 'this value has a name: write "%s"' % name)
            for r in out:
                if off < r.offset + recipes.TYPES[r.type][1] and off + size > r.offset:
                    raise Mod2Error(p, "it overlaps +0x%X, set above" % r.offset)
            out.append(RowValue("", off, x[0], _whole(x[1], p, 0, (1 << 8 * size) - 1)))
        return tuple(out)

    def named(self, key, x, p, named, v):
        off, t = named[key]
        if t == "element":
            names = [x] if isinstance(x, str) else x
            if not isinstance(names, list) or any(not isinstance(n, str) or n not in ELEMENTS for n in names):
                raise Mod2Error(p, "one or a list of %s" % ", ".join(ELEMENTS))
            return [RowValue(key, off, "u16", sum(ELEMENTS[n] for n in set(names)), _ELEMENT_MASK)]
        if t == "rarity":
            return [RowValue(key, off, "u16", _whole(x, p, 1, 5))]
        if t == "u16":
            return [RowValue(key, off, "u16", _whole(x, p, 0, 0xFFFF))]
        n = struct.unpack(">H", struct.pack(">h", _whole(x, p, -0x8000, 0x7FFF)))[0]
        got = [RowValue(key, off, "u16", n)]
        if key + "_max" in named and key + "_max" not in v:   # (attack or power alone: the same at full mastery)
            got.append(RowValue(key + "_max", named[key + "_max"][0], "u16", n))
        return got

    # ---- characters
    def equips(self, v, path):
        _keys(v, path, ("like", "items", "kinds", "rows"), '"equips"')
        like = None
        if "like" in v:
            lp = _join(path, "like")
            if not isinstance(v["like"], str) or not v["like"].startswith(gamenames.PREFIX):
                raise Mod2Error(lp, "a character of the game: game:character/simon")
            like = self.game(v["like"], lp, ("character",), "a character")
        ks = _list(v.get("kinds", []), _join(path, "kinds"), 64)
        for i, k in enumerate(ks):
            if not isinstance(k, str) or k not in itemslots.KINDS:
                raise Mod2Error(_join(_join(path, "kinds"), i), "an item kind: %s" % ", ".join(itemslots.KINDS))
        rows = _list(v.get("rows", []), _join(path, "rows"), 64)
        for i, r in enumerate(rows):
            self.slot(r, _join(_join(path, "rows"), i))
        return Equips(like, self.refs(v.get("items", []), _join(path, "items")), tuple(dict.fromkeys(ks)),
                      tuple(dict.fromkeys(rows)))

    def slot(self, v, path, known=SLOTS):
        if not isinstance(v, str) or v not in known:
            at = int(v) if isinstance(v, str) and re.fullmatch("[0-9]{1,3}", v) else v
            name = SLOTS[at] if isinstance(at, int) and not isinstance(at, bool) and 0 <= at < len(SLOTS) else None
            raise Mod2Error(path, "an equipment slot's name%s (%s)" % (
                ": slot %s is %s" % (v, name) if name in known else "", ", ".join(known)))
        return v

    def refs(self, v, path):
        out = [self.item_ref(x, _join(path, i)) for i, x in enumerate(_list(v, path, 4096))]
        seen = set()
        for i, r in enumerate(out):
            if r.uuid in seen:
                raise Mod2Error(_join(path, i), "%s is listed twice" % r)
            seen.add(r.uuid)
        return tuple(out)

    def script_ids(self, v, path):
        for i, s in enumerate(_list(v, path, MAX_SCRIPTS)):
            if not isinstance(s, str) or s not in self.scripts:
                near = difflib.get_close_matches(str(s), list(self.scripts), 1)
                raise Mod2Error(_join(path, i), "this mod has no script %r%s" % (
                    s, ": did you mean %s?" % near[0] if near else ""))
        return tuple(dict.fromkeys(v))

    def slot_icons(self, v, path):
        if not isinstance(v, dict):
            raise Mod2Error(path, 'an object: {"enchanted": "files/icons/card.png"}')
        return {self.slot(s, _join(path, s), kinds.SLOTS): self.picture(x, _join(path, s), game=False) for s, x in v.items()}

    def slot_names(self, v, path):
        if not isinstance(v, dict):
            raise Mod2Error(path, 'an object: {"special": "Action Card"}')
        out = {}
        for s, x in v.items():
            sp = _join(path, s)
            t = out[self.slot(s, sp)] = _text(x, sp)
            for lang, one in t.langs.items():
                if len(one) > MAX_HEADER or "\n" in one or one != one.strip():
                    raise Mod2Error(sp if isinstance(x, str) else _join(sp, lang),
                                    "one line of 1 to %d characters, with no space at either end" % MAX_HEADER)
        return out

    def commands(self, v, path, host):
        """The typed commands of a character, each named by what the host's own asks for."""
        from . import behaviourmod, mod2check
        if not isinstance(v, dict):
            raise Mod2Error(path, 'an object: {"%s": "<a martial art>"}' % WEAPON_SKILL)
        t = behaviourmod.host_template(mod2check.template_of(host))
        known = command_names(t) if any(h.get("kind") == "command" and h.get("answerable") for h in t["hooks"]) else ()
        if not known:
            raise Mod2Error(path, "a character made on %s has no typed commands" % host)
        out = []
        for name, x in v.items():
            np = _join(path, name)
            if name not in known:
                raise Mod2Error(np, "%s has no typed command of this name (it has %s)" % (host, ", ".join(known)))
            if x is not None and x != WEAPON_SKILL:
                x = self.ref(x, np, ("martial",), "a martial art", self.items)
                if x.kind not in (None, "martial"):
                    raise Mod2Error(np, "%s is a %s, and a typed command asks for a martial art" % (x, x.kind))
            out.append(Command(known.index(name), x))
        return tuple(sorted(out, key=lambda c: c.place))

    def menu_like(self, e, p):
        path = _join(p, "menu_like")
        if "menu_like" not in e:
            return None
        if "menu_art" not in e:
            raise Mod2Error(path, 'only a character with "menu_art" has it: it says how its portrait is laid out')
        who = self.host(e["menu_like"], path, "the game's character whose menu pictures it is laid out like")
        if who.name == "axe-armor":
            raise Mod2Error(path, "%s has no menu pictures" % who)
        return who

    def select_voice(self, v, path):
        """(the Asset of the bank, {"cue"[, "cue_ja"]})."""
        if not isinstance(v, dict):
            return self.bank(v, path), {}   # (refused there)
        _keys(v, path, ("art", "cue", "cue_ja"), '"select_voice"')
        cues = {k: _line(v[k], _join(path, k), 60) for k in ("cue", "cue_ja") if k in v}
        for k, x in cues.items():
            if not x:
                raise Mod2Error(_join(path, k), "the name of a cue of the bank")
        if "cue_ja" in cues and "cue" not in cues:
            raise Mod2Error(path, 'needs "cue" beside "cue_ja"')
        return self.bank({"art": _need(v, path, "art")}, path), cues

    def menu_boxes(self, e, p):
        if "menu_boxes" not in e:
            return {}
        v, path = e["menu_boxes"], _join(p, "menu_boxes")
        _keys(v, path, MENU_BOXES, '"menu_boxes"')
        if "menu_art" not in e:
            raise Mod2Error(path, 'only a character with "menu_art" has it: they are parts of its portrait')
        for k, b in v.items():
            self.box(b, _join(path, k))
        return {k: list(b) for k, b in v.items()}

    def box(self, b, path):
        if not isinstance(b, list) or len(b) != 4 or \
                not all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in b) or \
                not (0 <= b[0] < b[2] <= 1 and 0 <= b[1] < b[3] <= 1):
            raise Mod2Error(path, "[left, top, right, bottom] as parts of the portrait from 0 to 1, such as [0.25, 0.05, 0.75, 0.4]")
        return tuple(b)

    def hud_icon(self, e, p):
        """Every character says what its head in the HUD is: nothing is guessed. menu_art's own g_face.dds says it too."""
        path, art = _join(p, "hud_icon"), self.folder(e["menu_art"], _join(p, "menu_art")) if "menu_art" in e else None
        if "hud_icon" not in e:
            made = (self.art or {}).get(art.art) if art and art.source == "art" else None
            unseen = art and (self.files is None or art.source == "art" and (   # (an "art" list that isn't there: mod2check)
                made is None or made.kind in MENU_RECIPES and (not made.output or any("g_face" in n.lower() for n in made.output))))
            if unseen or art and any(n.lower() == art.path.lower() + "g_face.dds" for n in self.files):
                return None
            raise Mod2Error(path, "missing: every character defines its head in the HUD. Write " + HUD_ICON_HOW)
        v = e["hud_icon"]
        if isinstance(v, dict):
            _keys(v, path, ("portrait",), '"hud_icon"')
            if art is None:
                raise Mod2Error(path, 'a part of the portrait needs a portrait: "menu_art"')
            return self.box(_need(v, path, "portrait"), _join(path, "portrait"))
        if not isinstance(v, str):
            raise Mod2Error(path, HUD_ICON_HOW)
        return self.file(v, path, ".png")

    def start(self, v, path, slots):
        if not isinstance(v, dict):
            raise Mod2Error(path, 'an object: {"main_hand": "<item>"}')
        out, empty = {}, []
        for s, x in v.items():
            p = _join(path, s)
            self.slot(s, p)
            if x is None:
                empty.append(s)
                continue
            r = out[s] = self.item_ref(x, p)
            own = slots.get(r.uuid)   # (the "slot" the mod's item declares: it decides)
            if own and s not in DECLARED_SLOT[own]:
                raise Mod2Error(p, "%s goes in %s (its \"slot\" is %s)" % (r, " or ".join(DECLARED_SLOT[own]), own))
            if not own and r.kind is not None and r.kind not in SLOT_KINDS[s]:
                raise Mod2Error(p, "%s is a %s, and this slot takes %s" % (r, r.kind, " or ".join(SLOT_KINDS[s])))
        return out, tuple(empty)

    def stats(self, v, path):
        _keys(v, path, tuple(STATS), '"stats"')
        return {k: _whole(x, _join(path, k), 1 if k == "hp" else 0, STATS[k]) for k, x in v.items()}

    def host(self, v, path, what="the game's character it is made on"):
        if not isinstance(v, str):
            raise Mod2Error(path, "%s, such as \"simon\"" % what)
        return self.game(v if v.startswith(gamenames.PREFIX) else "game:character/" + v, path, ("character",), "a character")

    def growth(self, v, path):
        """(the rule, the items) of a "growth"."""
        _keys(v, path, ("by", "items"), '"growth"')
        by = _need(v, path, "by")
        if not isinstance(by, str) or by not in GROWTH:
            raise Mod2Error(_join(path, "by"), "one of %s" % ", ".join(GROWTH))
        items = self.refs(v.get("items", []), _join(path, "items"))
        for i, r in enumerate(items):
            if by == "mastery" and r.kind is not None and r.kind not in GROWTH_KINDS:
                raise Mod2Error(_join(_join(path, "items"), i), "%s is a %s, and only %s have mastery" % (
                    r, r.kind, ", ".join(GROWTH_KINDS)))
        return by, items

    def moves(self, e, p, host):
        """The SCRIPT_KEYS of a character: their shape, and who a move comes from. behaviourmod checks the rest,
        how many there may be too: held, hurt and mechanics have no count, states and borrow end at the host's places."""
        here = [k for k in SCRIPT_KEYS if k in e]
        if here and not e.get("scripts"):
            raise Mod2Error(_join(p, here[0]), 'only a character with "scripts" has it: the script engine reads it')
        out = {"commands": self.commands(e["commands"], _join(p, "commands"), host)} if "commands" in e else {}
        if "move" in e:
            if not isinstance(e["move"], dict):
                raise Mod2Error(_join(p, "move"), "an object: {movement field: value}")
            out["move"] = dict(e["move"])
        if "native_off" in e:
            for i, g in enumerate(_list(e["native_off"], _join(p, "native_off"), 64)):
                if not isinstance(g, str):
                    raise Mod2Error(_join(_join(p, "native_off"), i), "the name of a group of the host's moves")
            out["native_off"] = tuple(e["native_off"])
        for key, shape in (("states", str), ("held", dict), ("hurt", dict)):
            for i, x in enumerate(_list(e.get(key, []), _join(p, key), None)):
                if not isinstance(x, shape):
                    raise Mod2Error(_join(_join(p, key), i), "the id of a state of its scripts" if shape is str else "an object")
            out[key] = tuple(e.get(key, ()))
        for key in ("borrow", "mechanics"):
            got = []
            for i, b in enumerate(_list(e.get(key, []), _join(p, key), None)):
                bp = _join(_join(p, key), i)
                if not isinstance(b, dict):
                    raise Mod2Error(bp, "an object")
                got.append(dict(b, **{"from": self.host(_need(b, bp, "from"), _join(bp, "from"),
                                                        "the game's character it comes from")}))
            out[key] = tuple(got)
        if out["mechanics"] or len(out["borrow"]) > OLD_BORROWS:
            self.features.add(MECHANICS)
        from . import behaviourmod
        if out["mechanics"] and behaviourmod.casts_used(_named(out["mechanics"])):
            self.features.add(CASTS)
        if out["mechanics"] and behaviourmod.arts_used(_named(out["mechanics"])):
            self.features.add(ARTS)
        return out

    def layout(self, v, path, u):
        if not isinstance(v, dict) or "character" in v:
            raise Mod2Error(path, 'an object: {"sets": 2, "groups": [...]}')
        try:
            return charlayout.parse([dict(v, character=u)], [u], "layout")[0]
        except charlayout.LayoutError as e:
            raise Mod2Error(path, str(e).replace("layout[0].", "", 1).replace("layout[0]: ", "", 1)) from None

    def character(self, e, p, slots):
        _keys(e, p, CHARACTER_KEYS, "a character")
        host = self.host(_need(e, p, "host"), _join(p, "host"))
        if not isinstance(e.get("hidden", False), bool):
            raise Mod2Error(_join(p, "hidden"), "true or false")
        text = {k: _text(e[k], _join(p, k), empty=True) if k in e else None for k in ("title", "bio")}
        start, empty = self.start(e.get("start", {}), _join(p, "start"), slots)
        if "growth" in e and "skill_list" in e:
            raise Mod2Error(_join(p, "growth"), 'one of "growth" and "skill_list": they write the same list')
        by, skills = self.growth(e["growth"], _join(p, "growth")) if "growth" in e else (
            None, self.refs(e.get("skill_list", []), _join(p, "skill_list")))
        for i, r in enumerate(skills if by is None else ()):
            if r.kind is not None and r.kind not in SLOT_KINDS["skill"]:   # (another mod's: known at the install, sharedchars)
                raise Mod2Error(_join(_join(p, "skill_list"), i), "%s is a %s, and a skill list takes %s" % (
                    r, r.kind, " or ".join(SLOT_KINDS["skill"])))
        equips = self.equips(e["equips"], _join(p, "equips")) if "equips" in e else None
        fixed = None
        if "fixed_slots" in e:
            fp = _join(p, "fixed_slots")
            fixed = tuple(dict.fromkeys(self.slot(s, _join(fp, i)) for i, s in enumerate(_list(e["fixed_slots"], fp, 64))))
            both = [s for s in fixed if equips and s in equips.rows]
            if both:
                raise Mod2Error(fp, '%s is in "equips.rows" too, which lets the player change it' % both[0])
        voice, cues = self.select_voice(e["select_voice"], _join(p, "select_voice")) if "select_voice" in e else (None, {})
        return Character(
            id=e["id"], uuid=self.chars[e["id"]][1], name=_text(_need(e, p, "name"), _join(p, "name")), host=host,
            stats=self.stats(e.get("stats", {}), _join(p, "stats")),
            start=start, empty=empty, skill_list=skills, growth=by, equips=equips, fixed_slots=fixed,
            layout=self.layout(e["layout"], _join(p, "layout"), self.chars[e["id"]][1]) if "layout" in e else None,
            slot_icons=self.slot_icons(e.get("slot_icons", {}), _join(p, "slot_icons")),
            slot_names=self.slot_names(e.get("slot_names", {}), _join(p, "slot_names")),
            scripts=self.script_ids(e.get("scripts", []), _join(p, "scripts")),
            motions=self.file(e["motions"], _join(p, "motions"), ".json") if "motions" in e else None,
            hidden=e.get("hidden", False), no_voice=e.get("voice") is False, **text, **self.moves(e, p, host),
            menu_boxes=self.menu_boxes(e, p), menu_like=self.menu_like(e, p), hud_icon=self.hud_icon(e, p),
            select_voice=voice, select_cue=cues,
            **{k: self.folder(e[k], _join(p, k)) if k in e and not (k == "voice" and e[k] is False) else None
               for k in ("body", "voice", "menu_art")})

    def change(self, e, p):
        _keys(e, p, CHANGE_KEYS, "an entry for a game: character")
        return CharacterChange(
            self.game(e["id"], _join(p, "id"), ("character",), "a character"),
            self.equips(e["equips"], _join(p, "equips")) if "equips" in e else None,
            self.slot_icons(e.get("slot_icons", {}), _join(p, "slot_icons")),
            self.script_ids(e.get("scripts", []), _join(p, "scripts")),
            self.slot_names(e.get("slot_names", {}), _join(p, "slot_names")))

    # ---- loot
    def chest(self, e, p):
        _keys(e, p, ("stage", "difficulty", "chest", "item", "chance", "remove"), "a chest entry")
        stage = self.ref(_need(e, p, "stage"), _join(p, "stage"), ("stage",), "a stage", {})
        d = e.get("difficulty")
        if isinstance(d, str) and d.startswith(gamenames.PREFIX):
            d = self.game(d, _join(p, "difficulty"), ("difficulty",), "a difficulty").name
        if d is not None and (not isinstance(d, str) or gamenames.find("difficulty", d) is None):
            raise Mod2Error(_join(p, "difficulty"), "%s; leave it out for both" % " or ".join(gamenames.names()["difficulty"]))
        c = _need(e, p, "chest")
        if c != "boss" and (isinstance(c, bool) or not isinstance(c, int) or not 1 <= c <= 999):
            raise Mod2Error(_join(p, "chest"), '"boss", or the chest\'s place in the stage, from 1')
        remove = e.get("remove", False)
        if not isinstance(remove, bool):
            raise Mod2Error(_join(p, "remove"), "true or false")
        if remove and "chance" in e:
            raise Mod2Error(_join(p, "chance"), "an item taken out of a chest has no chance")
        return ChestEntry(stage, d, c, self.item_ref(_need(e, p, "item"), _join(p, "item")),
                          None if remove else _chance(_need(e, p, "chance"), _join(p, "chance")), remove)

    def drop(self, e, p):
        _keys(e, p, ("enemy", "item", "chance"), "a drop")
        return DropEntry(self.ref(_need(e, p, "enemy"), _join(p, "enemy"), ("enemy",), "an enemy", self.enemies),
                         self.item_ref(_need(e, p, "item"), _join(p, "item")),
                         _chance(_need(e, p, "chance"), _join(p, "chance")))

    # ---- looks
    def number(self, v, path, lo, hi):
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not lo <= v <= hi:   # (NaN is refused too)
            raise Mod2Error(path, "a number from %d to %d" % (lo, hi))
        return float(v)

    def recolor(self, v, path):
        _keys(v, path, ("color", "hue", "saturation", "brightness", "all", "keep"), '"recolor"')
        out = {}
        if "color" in v:
            out["color"] = _whole(v["color"], _join(path, "color"), 0, 7)
        for k, lo, hi in (("hue", -360, 360), ("saturation", 0, 4), ("brightness", 0, 4)):
            if k in v:
                out[k] = self.number(v[k], _join(path, k), lo, hi)
        if not isinstance(v.get("all", False), bool):
            raise Mod2Error(_join(path, "all"), "true or false")
        kp = _join(path, "keep")
        return dict(out, all=v.get("all", False), keep=tuple(
            _whole(x, _join(kp, i), 1, 15) for i, x in enumerate(_list(v.get("keep", []), kp, 15))))

    def look(self, e, p):
        from . import looks
        _keys(e, p, LOOK_KEYS, "a look")
        u = _uuid(_need(e, p, "uuid"), _join(p, "uuid"))
        if u in self.uuids or gamenames.by_uuid(u):
            raise Mod2Error(_join(p, "uuid"), "%s has this uuid already: each thing has its own" % (
                self.uuids.get(u) or gamenames.by_uuid(u).ref))
        self.uuids[u] = p
        how = [k for k in LOOK_KEYS[4:] if k in e]
        if not how:
            raise Mod2Error(p, "needs what is different: %s" % ", ".join('"%s"' % k for k in LOOK_KEYS[4:]))
        if "recolor" in e and "palette" in e:
            raise Mod2Error(_join(p, "palette"), 'one of "palette" and "recolor": both give all the colors')
        colors, cp = e.get("colors", {}), _join(p, "colors")
        if not isinstance(colors, dict):
            raise Mod2Error(cp, 'an object: {"1": "rrggbb"}')
        for k, rgb in colors.items():
            if not re.fullmatch(r"[1-9]|1[0-5]", str(k)):
                raise Mod2Error(_join(cp, k), 'colors are "1" to "15" (0 is transparent)')
            if not isinstance(rgb, str) or not re.fullmatch(r"[0-9a-fA-F]{6}", rgb):
                raise Mod2Error(_join(cp, k), 'a color as "rrggbb"')
        frames, effect = None, None
        if "frames" in e:
            fp = _join(p, "frames")
            got = self.folder(e["frames"], fp)
            if got.source != "folder":
                raise Mod2Error(fp, "a folder of the mod: files/<folder>/")
            frames = got.path
            try:
                looks.check_frames(n[len(frames):] for n in self.files or () if n.startswith(frames))
            except looks.LookError as x:
                raise Mod2Error(fp, str(x)) from None
        if "filter" in e:
            fp = _join(p, "filter")
            _keys(e["filter"], fp, ("mosaic",), '"filter"')
            effect = {"mosaic": _whole(_need(e["filter"], fp, "mosaic"), _join(fp, "mosaic"), 2, 8)}
        return Look(
            uuid=u, character=self.ref(_need(e, p, "character"), _join(p, "character"), ("character",), "a character", self.chars),
            name=_text(_need(e, p, "name"), _join(p, "name")), base=_whole(e.get("base", 0), _join(p, "base"), 0, 7),
            recolor=self.recolor(e["recolor"], _join(p, "recolor")) if "recolor" in e else None,
            colors={int(k): v.lower() for k, v in colors.items()},
            palette=self.file(e["palette"], _join(p, "palette"), ".png") if "palette" in e else None,
            frames=frames, filter=effect)

    # ---- the mod
    def named_block(self, key, most, keys, what):
        """{id: (entry, path)} of the "scripts" or "art" list."""
        out = {}
        for i, e in enumerate(_list(self.m.get(key, []), key, most)):
            p = _join(key, i)
            _keys(e, p, keys, what)
            sid = _id(_need(e, p, "id"), _join(p, "id"))
            if sid in out:
                raise Mod2Error(_join(p, "id"), "%r is used twice" % sid)
            out[sid] = (e, p)
        return out

    def read_scripts(self):
        for sid, (e, p) in self.named_block("scripts", MAX_SCRIPTS, ("id", "lua", "wasm"), "a script").items():
            langs = [k for k in ("lua", "wasm") if k in e]
            if len(langs) != 1:
                raise Mod2Error(p, 'needs one of "lua" and "wasm", the script\'s file')
            k = langs[0]
            self.scripts[sid] = Script(sid, k, self.file(e[k], _join(p, k), "." + k))

    def read_data(self):
        """{name: file} of "data", what the scripts read with hod.data."""
        from . import behaviourmod
        v, out = self.m.get("data", {}), {}
        if not isinstance(v, dict):
            raise Mod2Error("data", 'an object: {"moves": "files/moves.json"}')
        for name, f in v.items():
            p = _join("data", name)
            _id(name, p)
            if name in behaviourmod.LOADER_DATA:
                raise Mod2Error(p, "the Mod Loader writes this one itself: give it another name")
            if isinstance(f, dict):
                continue   # (a recipe makes it: mod2files)
            out[name] = self.file(f, p, ".json")
        return out

    def read_sounds(self):
        return tuple(Sound(sid, self.bank({"art": _need(e, p, "art")}, p).art) for sid, (e, p) in self.named_block(
            "sounds", None, ("id", "art"), "a sound bank").items())

    def read_sprites(self):
        """The sprites that belong to no item: a script draws them."""
        out = []
        for sid, (e, p) in self.named_block("sprites", None, ("id", "art"), "a sprite").items():
            if sid in self.items:
                raise Mod2Error(_join(p, "id"), "%r is an item's id: scripts find both in one list" % sid)
            out.append(Sprite(sid, str(uuid.uuid5(uuid.UUID(self.uuid), SPRITE_NS + sid)), self.folder(_need(e, p, "art"), _join(p, "art"))))
        return tuple(out)

    def recipe_output(self, v, path):
        names = [v] if isinstance(v, str) else _list(v, path, None)
        if not names:
            raise Mod2Error(path, "the name of a file the recipe makes, or a list of them")
        out = tuple(_line(n, path if isinstance(v, str) else _join(path, i), 80) for i, n in enumerate(names))
        if len({n.lower() for n in out}) != len(out):
            raise Mod2Error(path, "a file is listed twice")
        return out

    def read_levels(self):
        """The "levels" block (Levels): its time limit and music zones switches, collision shapes and mirror tags."""
        v = self.m.get("levels", {})
        _keys(v, "levels", kinds.LEVEL_KEYS, '"levels"')
        for k in ("time_limit", "music_zones"):
            if not isinstance(v.get(k, False), bool):
                raise Mod2Error(_join("levels", k), "true or false")
        try:
            rows, keys = kinds.parse_levels(v, lambda t, path: _text(t, path).langs)
        except kinds.KindsError as e:
            raise Mod2Error("", str(e)) from None
        self.features |= kinds.level_features(v, rows, keys)
        return Levels(v.get("time_limit", False), v.get("music_zones", False), rows, keys)

    def read_art(self):
        if "art" not in self.m:
            return
        self.art = {}
        for aid, (e, p) in self.named_block("art", MAX_ART, ("id", "kind", "params", "output"), "an art recipe").items():
            if not isinstance(e.get("kind"), str) or e["kind"] not in resrecipes.KINDS:
                raise Mod2Error(_join(p, "kind"), "a recipe that makes art: %s" % ", ".join(resrecipes.KINDS))
            if not isinstance(e.get("params", {}), dict):
                raise Mod2Error(_join(p, "params"), "an object")
            self.art[aid] = ArtRecipe(aid, e["kind"], e.get("params", {}),
                                      self.recipe_output(e["output"], _join(p, "output")) if "output" in e else ())

    def head(self):
        """The fields whose rules are format 1's."""
        from . import hodmod, version   # (hodmod reads format 2 through this module)
        m = self.m
        try:
            links = {k: tuple(hodmod._links(m[k], k, self.uuid, k)) if k in m else ()
                     for k in ("depends", "conflicts_with", "load_after", "load_before")}
            published = hodmod.parse_published(m.get("published"))
        except hodmod.PatchError as e:
            raise Mod2Error("", str(e)) from None
        u = {k: {x["uuid"] for x in v} for k, v in links.items()}
        for a, b in (("depends", "conflicts_with"), ("load_after", "load_before"), ("load_after", "conflicts_with"),
                     ("load_before", "conflicts_with")):
            if u[a] & u[b]:
                raise Mod2Error(a, "it and %s both name %s" % (b, identity.short(min(u[a] & u[b]))))
        nf = _list(m.get("needs_features", []), "needs_features", 32)
        for i, x in enumerate(nf):
            if not isinstance(x, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,47}", x):
                raise Mod2Error(_join("needs_features", i), "an OpenHoD feature's name")
        return dict(links, published=published, made_with=version.read_made_with(m.get("made_with")),
                    needs_features=tuple(sorted(set(nf) | self.features)))

    def read(self):
        m = self.m
        if not isinstance(m, dict) or m.get("format") != "hodmod" or type(m.get("format_version")) is not int or \
                m["format_version"] != FORMAT_VERSION:
            raise Mod2Error("", "not a format 2 .hodmod manifest")
        if "_todo" in m:   # (what `hodtools modernize` left for the author)
            n = len(m["_todo"]) if isinstance(m["_todo"], list) else 0
            raise Mod2Error("_todo", "this mod isn't finished: %s left for its author. Deal with each point (MODERNIZE.txt explains "
                                     "them), then delete \"_todo\" from hodmod.json" % (
                                         "%d open point%s %s" % (n, "" if n == 1 else "s", "is" if n == 1 else "are") if n else "its list of open points is"))
        bad = number_fields(m)
        if bad:
            more = "" if len(bad) == 1 else " (and %d more: %s%s)" % (
                len(bad) - 1, ", ".join(p for p, _w in bad[1:6]), ", ..." if len(bad) > 6 else "")
            raise Mod2Error(bad[0][0], bad[0][1] + more)
        m = self.m = {k: v for k, v in m.items() if not k.startswith("_")}   # (the author's notes; "_todo" was refused above)
        _keys(m, "", TOP_KEYS, "a format 2 mod")
        self.uuid = _uuid(_need(m, "", "uuid"), "uuid")
        self.uuids = {self.uuid: "the mod"}
        mid = _id(_need(m, "", "id"), "id")
        items = _list(m.get("items", []), "items", MAX_ITEMS)
        chars = _list(m.get("characters", []), "characters", MAX_CHARACTERS)
        self.declare(items, "items", self.items, kinds=True)
        self.declare(chars, "characters", self.chars)
        enemies = _list(m.get("enemies", []), "enemies", mod2enemies.MAX_ENEMIES)
        self.declare(enemies, "enemies", self.enemies)
        martial = sum(k == "martial" for k, _u in self.items.values())
        if martial > MAX_MARTIAL:
            raise Mod2Error("items", "at most %d martial arts, for all mods together (%d here)" % (MAX_MARTIAL, martial))
        self.read_scripts()
        self.read_art()
        got = tuple(self.item(e, _join("items", i)) for i, e in enumerate(items))
        enemies, shots = mod2enemies.read(self, enemies, _list(m.get("shots", []), "shots", mod2enemies.MAX_ENEMIES))
        mod2enemies.check_item_shots(got, shots, Mod2Error)
        slots = {i.uuid: i.slot for i in got if i.slot}
        added, changes = [], []
        for i, e in enumerate(chars):
            if e["id"].startswith(gamenames.PREFIX):
                changes.append(self.change(e, _join("characters", i)))
                if [c.character for c in changes].count(changes[-1].character) > 1:
                    raise Mod2Error("characters[%d].id" % i, "%s is used twice" % e["id"])
            else:
                added.append(self.character(e, _join("characters", i), slots))
        looks = tuple(self.look(e, _join("looks", i)) for i, e in enumerate(_list(m.get("looks", []), "looks", None)))
        data, sounds, sprites = self.read_data(), self.read_sounds(), self.read_sprites()
        motions = any("motions" in e for e in chars if e["id"].startswith(gamenames.PREFIX))
        for k, v in (("data", data or m.get("data")), ("bins", m.get("bins")), ("sounds", sounds), ("sprites", sprites), ("characters", motions)):
            if v and not self.scripts:
                raise Mod2Error(k, "a game character's \"motions\" need a script in the mod: the script engine gives them" if k == "characters"
                                else "only scripts use it, and the mod has none")
        if not isinstance(m.get("charparts", {}), dict):
            raise Mod2Error("charparts", "an object")
        loot = m.get("loot", {})
        _keys(loot, "loot", ("chests", "drops"), '"loot"')
        chests = tuple(self.chest(e, "loot.chests[%d]" % i) for i, e in enumerate(
            _list(loot.get("chests", []), "loot.chests", MAX_LOOT)))
        drops = tuple(self.drop(e, "loot.drops[%d]" % i) for i, e in enumerate(
            _list(loot.get("drops", []), "loot.drops", MAX_LOOT)))
        if "resources" in m:
            try:
                resources.parse(m["resources"])
            except resources.ResourceError as e:
                raise Mod2Error("", str(e)) from None
        try:
            texts = textkeys.parse_block(m["text_keys"]) if "text_keys" in m else {}
        except ValueError as e:
            raise Mod2Error("", str(e)) from None
        levels = self.read_levels()
        for k, t in levels.prompt_keys.items():   # (a mirror tag's own prompt: one of the mod's text keys)
            if k in texts:
                raise Mod2Error(_join("text_keys", k), "the key of a gimmick tag's prompt_text in \"levels\": give it another name")
            texts[k] = dict(t)
        for who, c in [(c.id, c) for c in added] + [("game-" + c.character.name, c) for c in changes]:
            for s, t in c.slot_names.items():   # (a header the engine takes only by its text's name: header_key)
                if not plain_header(s, t):
                    k = header_key(who, s)
                    if k in texts:
                        raise Mod2Error(_join("text_keys", k), "the key of a \"slot_names\" text: give it another name")
                    texts[k] = dict(t.langs)
        from . import mod2files
        head = self.head()
        extra = mod2files.read(m, self.files) if motions or any(k in m for k in ("options", "overlays", "data", "bins")) else None
        return Mod(uuid=self.uuid, id=mid, version=_whole(m.get("version", 1), "version", 1, 10 ** 6),
                   title=_line(m.get("title", mid), "title", 80) or mid, summary=_line(m.get("summary", ""), "summary", 600),
                   author=_line(m.get("author", ""), "author", 80), warning=_line(m.get("warning", ""), "warning", 600),
                   items=got, characters=tuple(added), character_changes=tuple(changes), chests=chests, drops=drops,
                   scripts=tuple(self.scripts.values()), art=tuple((self.art or {}).values()),
                   resources=m.get("resources"), text_keys=texts, missing_art=tuple(self.missing_art), data=data,
                   sounds=sounds, charparts=m.get("charparts"), enemies=enemies, shots=shots, looks=looks,
                   extra=extra, levels=levels, sprites=sprites, **head)


def parse(m, files=None):
    """The Mod of a format 2 manifest; Mod2Error when anything in it is wrong. files: the names of the files the mod
    carries ("files/..."), or None to leave them unchecked."""
    files = None if files is None else tuple(files)
    _same_names(files)
    try:
        return _Reader(m, files).read()
    except RecursionError:
        raise Mod2Error("", "nested too deep") from None
