"""Behaviour mods (groundwork; the HoD proxy's behaviour engine is in its dev builds only): a .hodmod's "behaviour"
block (docs/research/behaviour_api/BEHAVIOUR_API_SPEC.md §1), checked when the mod is read, and the files the Mod
Loader's start build writes for it into HOD_FEATURE_DATA\\behaviour\\<mod id>\\ (the proxy reads them:
tools/hodproxy/behaviour/bh_loader.h; contract: docs/start_here/HOD_PROXY_START_HERE.md §8.3,
docs/research/behaviour_api/LOADER_CONTRACT_2026-11-29.md).

    "behaviour": {"api": 1,
                  "scripts": [{"id": "rod", "lua": "files/behaviour/rod.lua"}, {"id": "beam", "wasm": "files/behaviour/beam.wasm"}],
                  (a wasm script may say "compile": "auto" (the default) or "never": "never" keeps it on wasm3, the
                   interpreter, even where the Mod Loader compiles WASM: a "nocompile" line, WASM_LOADTIME_COMPILE.md §13)
                  "pure": [{"id": "dmg", "script": "beam", "export": "damage", "kind": "damage_formula",
                            "default": "native"}],
                  (0-8 pure functions, WASM_LOADTIME_COMPILE.md §14: an export of a wasm script of the block, of an
                   engine kind (wasmpure.KINDS: today damage_formula, stat_curve, shot_path and cell_height, §15-17), checked against the pure
                   profile; "default":
                   "native" (the default) or a number in the kind's range, the answer when a call fails)
                  "data": {"spells": "files/behaviour/spells.json",
                           "art": {"build": {"kind": "sotn-familiar-art", "params": {"behaviour": true}, "output": "art.json"},
                                   "sha256": "..."}},
                  "bins": {"timelines": "files/behaviour/timelines.bin"},
                  "rows": [{"kind": 5, "index": 300, "default": "native"}],
                  "assets": {"sprites": [{"id": "rod", "path": "data/opd/weapon/ar/p_arsw1b.opd"}],
                             "sounds": [{"id": "voice", "bank": "data/sound/vx_nathn.xsb"}]},
                  "characters": {"hero": {"character": "<character uuid>"}},
                  "enemies": [{"id": "pworm", "slot": "0x87600000", "think": "instead", "base": "bat",
                               "options": {"poison_touch": true, "floor_walker": 8, "bank": "VX_ENEMY_X"},
                               "preload_shots": [{"category": 11, "id": 3}]}],
                  "shots": [{"id": "body", "slot": "0x87A00000", "think": "beside", "base": "legion_body"}],
                  "families": ["wrexxial"]}

"rows": the skill rows the mod adds are found by the loader (derive_rows, at each start: the mod's item_slots items of
a cast kind, and the rows past the official ones of every item table its overlays and packages make: table-row
recipes and the tables' own files) and pre-claimed "refuse"; the block lists only what differs or what the loader
can't see: {"kind", "index", "default": "native"} or {"item": ..., "default"} (a row that works natively), or a row
not in those tables (spec v0.9, v0.10, v0.12; the decisions: BEHAVIOUR_API_SPEC.md "Mod Loader side, 2026-11-30").

"assets" (spec §1): ids for the game paths the scripts load, written as the data file "assets" ({"sprites": {id:
{"path", "names"}}, "sounds": {id: {"xsb", "xwb"}}}, read with hod.data("assets")): sprites "data/....opd" (at most
16, the proxy's hod.sprite rules), sound banks "data/sound/<name>.xsb" (+ "wave", default the same name's .xwb; at
most 4, hod.sound_bank's), and the mod's own pictures "textures": [{"id", "png": "files/....png"}] (1-16; spec
v0.52): the loader makes them one sprite (hodlib/texture_art.py, at the check) and the data file gets "textures":
{id: {"path", "frame", "w", "h"}}; the proxy registers it at load (one of the mod's 16 sprites) for hod.texture and
draw_quads' source = {texture = id}.

"characters" (spec §10, CHARACTER_SLOTS_DESIGN.md): {local name: a character reference (charseats.py: the mod's own
character's uuid, or another mod's with "tested")}, written per start as the data file "characters" ({name: {"uuid",
"id", "bit", "index", "base"}}, this start's seat: hodmod.check(seats=)). The character itself is the mod's
"characters" block (S2) and its package; the behaviour block only names the ones its scripts use. An entry with
"host" (spec v0.23 B, CHARACTER_HOST_DESIGN.md §6.2; at most 4) is a host character, a markup character that runs on
a built-in character host (tools/charhost/templates/<host>.json): it names the mod's own character and takes "scripts"
(its script ids), "motions" (a data name: named motions, check_motions), "commands" (a data name: answers to the
template's command query, check_commands), "states" (its script-state ids, at most the template's slots),
"native_off" (the template's groups), "move" (the template's movement fields, range-checked), "voice_bank" (a sound
asset id), "held" (spec v0.29: hold-to-continue rules on native states, check_held) and "select_voice" ({"bank": a
sound asset id, "cue": a cue of that bank, optional "cue_ja" for the game's Japanese voices}: played when the character
is confirmed on Character Select, as the game's own select voices; the bank counts as one of the block's 4),
"borrow" (spec v0.31: other characters' native states in its last script slots, check_borrow), "menu_palettes"
({"<costume 0-7>": a row 0-255 of its body's palette bank}: the row its body sprite uses in the menus, as
hod.menu_palette), "hurt" (spec v0.44 hurt_react: the hurt reaction TryHurt picks sent to one of its
states instead, check_hurt) and "menu_column" ({"as_character": a base character's number 1-11}: the equipment
screens' icon columns draw as that character's; only 1, Soma, changes them: the Enchanted slot shows).
Its data file entry gets those keys too, and behaviour.txt a character line.

"enemies" (COTM_ENEMIES_BEHAVIOUR_PLAN parts A, C, F, G): the mod's enemies, each a clone of a DLC enemy module at its
clone slot (the clone's image base: 1 MB aligned, 0x86000000-0x87F00000 or 0x89F00000-0x8BE00000; a module of the mod's own enemy_kit may say
"slot": "auto" with "module": <its name>, which takes the kit's slot for it, A6), whose
`think` handlers run instead of or beside the template's think; "base" names the template (bat or legion) for the
options that need it; "options" are the proxy's named options (never raw pokes): poison_touch, floor_walker [sensor
0-64 px, true: 8], no_collision_dying, hide_layers "a-b" (1-30), no_corpses, own_shots_only (bat or legion: while it
dies beside its template, the template's own shot requests are cut to its preloaded shots), bank <name>;
"preload_shots" the shots it fires ({"category" 0-11, "id" 0-0xFFFF}, at most 4), preloaded when it is made. "shots"
(part D): shot module clones whose update (`shot_think`) runs beside or instead of the template's, "base" legion_body
or zombie_soul (the souls' and spells' template, CotM plan part D2; or none), and "path" an optional {"pure": the id
of the block's shot_path pure function, "args": [p0, p1, p2]} (WASM_LOADTIME_COMPILE.md 15.4); they share the enemies' 16 per mod, 48
in all and slot space. The spec's other enemy keys (stats, drops, soul, compendium,
sprites, voice_bank, script, touch) are refused until built.

The WebAssembly files pass hodlib/wasmcheck.py (spec §8.4): the proxy's own pre-validator and WebAssembly 1.0's
validation, with the behaviour API's import table.

The manifest, behaviour.txt (ASCII lines):

    api <n>                              first line
    lua <script id> | wasm <script id>   one per script, in the block's order (1-16)
    data <name>                          one per data file (0-32), the file <name>.json next to it
    debug 1                              the Mod Loader's per-mod Debug switch (no line: off)
    row <kind 1-11> <index 0-65535> [native]   one per skill row the mod adds (0-64): pre-claimed "refuse" (or
                                         "native") before any script runs
    character <name> <seat> <template>   one per host character (0-4), in the block's order: its local name, this
                                         start's seat 12-15, its template (spec v0.23 B; the line also scopes the
                                         mod's v0.10 claims to that seat's module)
    enemy <id> <slot hex> beside|instead one per enemy or shot (0-16 together), then its lines:
    | shot <id> <slot hex> beside|instead
    option <enemy id> <name> [value]     template bat|legion (a shot: legion_body|zombie_soul only), and the named
                                         options above
    preload <enemy id> <category> <id>   0-4 per enemy (not a shot): the shots it fires
    uuid <uuid32>                        the mod's store key (mod save data; only with a proxy that keeps stores:
                                         hodlib/modstores.py PROXY_MARK, which also writes behaviour\\stores.txt)
    store_from <uuid32>                  0-4: other mods' stores to copy at the first load (the block's "store_from")
    motion <template> <action> <anim>    0-16 (the block's "motions", parse_motions, resolved at each start; only for a
                                         proxy with MOTIONS_MARK): word 0 of that base-game character's motion table
                                         entry, in every player's own copy (bh_basemotions.h)
    debug_store 1                        debug mode's test store (no line: the real one)

Everything here is checked the way the proxy checks it, so a mod the loader writes is never refused for its manifest;
plus the rules across mods (a row or an enemy slot listed by two mods refuses the later one; at most 48 enemies in
all), which row_clashes and enemy_clashes find before the start.
"""
import collections
import hashlib
import json
import math
import os
import re
import shutil
import struct
import time
import uuid

from . import kinds, texture_art, wasmcheck, wasmpure

API = 1                                              # the behaviour API these tools write for (bh_api.h kApiVersion)
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}\Z")   # (script ids, data names, mod ids: the .hodmod id rule)
MAX_SCRIPTS = 16
MAX_DATA = 32
MAX_ROWS = 64
MAX_KIND, MAX_INDEX = 11, 65535
MANIFEST_MAX = 4096                                  # bytes (bh_loader.h kManifestMaxBytes)
LUA_MAX = 1 << 20                                    # a .lua file (bh_loader.h kLuaMaxBytes)
WASM_MAX = 4 << 20                                   # a .wasm file (kWasmMaxBytes)
DATA_MAX = 4 << 20                                   # all of a mod's JSON files (bh_data.h kDataMaxBytes)
DATA_DEPTH = 32                                      # nesting (kDataMaxDepth)
FOLDER = "files/behaviour/"                          # where a mod carries its scripts and data
DEBUG_OPTION = "behaviour-debug"                     # the per-mod Debug switch: an option the loader adds
DEBUG_STORE = "store"                                 # its choice "on, with a test store" (debug_store 1)
ITEMS_DATA = "items"                                 # the data file the loader writes for a block's "items" (item slots:
#                                                      {local name: {kind, type, index, id, cast, uuid}}, hodlib/itemslots.py; uuid:
#                                                      the item's identity, the local names are the script's own)
ASSETS_DATA = "assets"                               # the block's "assets" by id (assets_data)
CHARACTERS_DATA = "characters"                       # the block's "characters" with this start's seats (hodmod.check)
LOADER_DATA = (ITEMS_DATA, ASSETS_DATA, CHARACTERS_DATA)   # (data names only the loader writes; in this order)
COMPILE = ("auto", "never")   # (a wasm script's "compile": never keeps it on wasm3; WASM_LOADTIME_COMPILE.md §13)
BLOCK_KEYS = {"api", "scripts", "data", "bins", "rows", "families", "store_from", "enemies", "shots", "assets",
              "characters", "pure", "motions", "reload", "collision_shapes", "gimmick_tags", "menu_icons",
              "menu_labels"}   # (the last four: engine kinds, hodlib/kinds.py)
# "data" and "bins" values: a file the mod carries, or {"build": {kind, params, output}, "sha256"}: a resource recipe's
# output made at each start (audit C3; hodmod checks the build: a data build's output must be a "data" output of its
# kind, resrecipes.output; a bin's a "data", "bin" or "feature" one), written as <name>.json / <name>.bin. A data value
# may also be {"computed": feature id}: that hub feature's settings the loader works out at each start
# (hodmod.COMPUTED_SETTINGS, hodmods.hub_computed; the mod names the feature), written as {key: number}.
MAX_BINS = 8                                         # (bh_bytes.h kMaxBinFiles)
BIN_MAX = 32 << 20                                   # all of a mod's .bin files (bh_bytes.h)
RELOAD_FILE = "reload.txt"   # (beside the mods' folders: the Mod Loader's Reload requests, bh_reload.h)
RELOAD_KINDS = ("stage", "now")   # (the block's "reload": when a Reload takes effect; spec v0.20 F, v0.21 F)
SRCMAP_MAX = 1 << 20                                 # a wasm script's source map (bh_wasmtrace.h kSrcMapMaxBytes)
SHA_RE = re.compile(r"^[0-9a-f]{64}\Z")
MAX_STORE_FROM = 4                                   # (mod save data: other mods' stores to take over, by UUID)
UUID32_RE = re.compile(r"^[0-9a-f]{32}\Z")
MAX_SPRITES, MAX_BANKS = 16, 4                       # (bh_draw_api.h kMaxModSprites, bh_sound.h kMaxModBanks)
SPRITE_PATH_RE = re.compile(r"^data/[a-z0-9_\-./]{1,86}\.opd\Z")   # (bh_draw_api.h sprite_path_ok: 10-95 bytes)
SPRITE_NAME_RE = re.compile(r"^[!-~]{1,31}\Z")      # (sprite_name_ok: 1-31 bytes, no space or control)
BANK_PATH_RE = re.compile(r"^data/sound/([A-Za-z0-9_]{1,40})\.(xsb|xwb)\Z")   # (bh_sound.h bank_path)
MAX_CHARACTERS = 16                                  # (character references in one block)
MAX_HOSTS = 4                                        # (host characters in one block: the seats, spec v0.23 B)
HOST_KEYS = ("host", "scripts", "motions", "commands", "states", "native_off", "move",
             "voice_bank", "held", "select_voice", "borrow", "menu_palettes", "hurt",
             "menu_column")   # (a host entry's own keys)
MENU_COSTUMES, MENU_ROWS = 8, 256                    # (menu_palettes: bh_menupal.h kMenuPalCostumes, a .col's rows)
OPTIONAL_HOST_KEYS = ("borrow", "menu_palettes", "hurt", "menu_column")   # (left out of the engine's data when empty)
MENU_COLUMN_BASES = range(1, 12)                     # (menu_column.as_character: bh_character_api.h char_menu_column)
SELECT_VOICE_KEYS = ("bank", "cue", "cue_ja")        # (select_voice: bh_character_api.h char_select_voice)
CUE_RE = re.compile(r"^[A-Za-z0-9_]{1,63}\Z")        # (a cue name: bh_sound.h sound_name_ok, kCueMax)
MAX_HELD = 4                                         # (a host entry's held rules: bh_mod.h kMaxCharHeld)
MAX_HURT = 8                                         # (a host entry's hurt rules: bh_mod.h kMaxCharHurt, spec v0.44)
HURT_KEYS = ("kind", "native", "from", "state")      # (a hurt rule: bh_character_api.h char_hurt_parse)
HELD_KEYS = ("state", "release", "swing", "motion", "button")
HELD_OPTIONAL = ("phase",)   # (a held rule's phase field, spec v0.29 addendum: {"field", "held", "release"})
MAX_COMMANDS, MAX_COMMAND, MAX_ART = 32, 63, 4095    # (a commands file: bh_mod.h kMaxCharCommands, bh_character_api.h)
COMMAND_TYPES = (9, 10)                              # (a command's type: 9 weapon skill, 10 martial art)
MAX_MOTIONS = 128                                    # (a motions file: bh_mod.h kMaxCharMotions)
MAX_MOTION_LINES = 16                                # (the block's "motions": bh_basemotions.h kMaxMotionLines)
MOTION_ACTION_MAX, MOTION_ANIM_MAX = 1023, 65535     # (a motion line's numbers: kMotionMaxAction, kMotionMaxAnim)
MOTIONS_MARK = b"hodmotions 1"                       # (in a HoD proxy build that reads "motion" lines, bh_basemotions.h)
MOTION_NAME_RE = re.compile(r"^[a-z0-9_\-]{1,40}\Z")  # (bh_character_api.h char_motion_name_ok)
HOST_FREE_MOTIONS = {"simon": 43, "soma": 0}         # (the free motion ids' count of a template whose motions table
                                                     #  lists no "free" yet: gen_charhost.py FREE_MOTIONS, host_motions)
REF_KEYS = ("character", "name", "tested")           # (a character reference's keys: charseats)
TEMPLATE_RE = re.compile(r"^[a-z][a-z0-9]{0,15}\Z")  # (character host template names: charhost template.NAME_RE)
SEAT_FIRST, SEAT_LAST = 12, 15                       # (character seats: charseats.SEATS)
PARK_FIRST, PARK_LAST = 17, 31                       # (bench parking ids: charseats.PARKING, the roster)
MAX_ENEMIES, MAX_ENEMIES_ALL = 16, 48                # (bh_enemies.h kMaxEnemiesPerMod, kMaxEnemyDecls: shots count too)
from .enemyclone import SLOT_SIZE, is_slot as _is_slot, slot_text as _slot_text   # (clone slots: bh_enemies.h kEnemySlotRuns)
# The enemy and shot module templates and their named fields (spec v0.30 A/B): the HoD proxy's generated catalogue,
# tools/enemyhost/catalogue.json (proxy df59267; never edited by hand). Template names, "base" and "fields" are checked
# against it (catalogue()).
CATALOGUE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "enemyhost", "catalogue.json")
CATALOGUE_SCHEMA = "hod-enemy-catalogue/1"
FIELDS_MARK = b"hodfields 1"   # (in a HoD proxy build that reads field lines; without it the old option lines are
#                                written and a mod with its own "fields" can't be on)
ENEMY_KEYS = {"id", "slot", "module", "think", "base", "options", "preload_shots", "fields", "touch"}
SHOT_KEYS = {"id", "slot", "module", "think", "base", "path"}
# Spec section 9's enemy keys that are dropped (spec v0.36): each says where the thing lives now. %(kit)s is the enemy kit's
# entry of the enemy's module ("enemy_kit.enemies.DLL_ab123", or "enemy_kit.enemies.<module>" without a "module").
ENEMY_MOVED = {
    "stats": "an enemy's stats are its enemy kit's (%(kit)s.stats: hp, attack, defense, points, resist)",
    "drops": "an enemy's drops are its enemy kit's stats (%(kit)s.stats: common, rare, common_chance, rare_chance)",
    "soul": "an enemy's soul is its enemy kit's stats (%(kit)s.stats: soul, the soul item's global index, soul_chance)",
    "compendium": "an enemy's Compendium entry is its enemy kit's title, desc and portrait.png (%(kit)s)",
    "sprites": "an enemy's art is its enemy kit's (enemy_kit.files sprites/..., or an art recipe); scripts change the "
               "picture with hod.enemy_sprite",
    "voice_bank": "an enemy's sound bank is its enemy kit's voice (%(kit)s.voice, VX_ENEMY_<name>); a script plays "
                  "another bank with hod.sound on an assets.sounds id",
    "script": "every script of the mod gets its enemies' events; pick this one with hod.on(\"think\", fn, "
              "{filter = {enemy = \"<id>\"}})",
}
TOUCH_STATUS = {"poison": 0x4000, "curse": 0x2000, "stone": 0x8000}   # (the proxy's kElementBits status part, 0xE000)
MAX_PRELOADS, MAX_SHOT_CATEGORY, MAX_SHOT_ID = 4, 11, 0xFFFF   # (kMaxPreloads, kMaxShotCategory, kMaxShotId)
FLAG_OPTIONS = ("poison_touch", "no_collision_dying", "no_corpses", "own_shots_only")
ENEMY_OPTIONS = FLAG_OPTIONS + ("floor_walker", "hide_layers", "bank")
# The five old options spec v0.30 F turns into field lines (in this order: the golden test's), for one release (K8
# drops the translation); with field lines only these stay option lines:
FIELD_OPTIONS = ("poison_touch", "floor_walker", "no_collision_dying", "no_corpses", "hide_layers")
LINE_OPTIONS = ("own_shots_only", "bank")
INT_TYPES = {"u8": (0, 0xFF), "u16": (0, 0xFFFF), "u32": (0, 0xFFFFFFFF), "i8": (-0x80, 0x7F),
             "i16": (-0x8000, 0x7FFF), "i32": (-0x80000000, 0x7FFFFFFF)}
F32_MAX = 3.4e38   # (the proxy's limit: gen_enemy_templates.parse_value, bh_fields.h)
INT_RE = re.compile(r"^-?(0x[0-9A-Fa-f]{1,16}|0|[1-9][0-9]{0,19})\Z")   # (no leading zero: is 010 eight or ten?)
NUM_RE = re.compile(r"^-?([0-9]{1,20}(\.[0-9]{0,20})?|\.[0-9]{1,20})([eE][-+]?[0-9]{1,3})?\Z")
# (field names as the proxy resolves them, gen_enemy_templates.resolve: a[i].f / a[i..j].f for an array field;
#  name, name[i] or name.sub for the others)
ARRAY_NAME_RE = re.compile(r"^([a-z][a-z0-9_]*)\[([0-9]{1,3})(?:\.\.([0-9]{1,3}))?\]\.([a-z][a-z0-9_]*)\Z")
PLAIN_NAME_RE = re.compile(r"^([a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)?)(?:\[([0-9]{1,3})\])?\Z")
MAX_FIELD_LINE = 191   # (bh_fields.h: a field line of 192 characters or more is refused)
MAX_FIELD_REST = 223   # (bh_loader.h: "field <id> <tail>": the text after "field " under 224 characters)
_CAT = []
BANK_RE = re.compile(r"^[A-Za-z0-9_]{1,31}\Z")
LAYERS_RE = re.compile(r"^([0-9]{1,2})-([0-9]{1,2})\Z")
WASM_HEAD = b"\0asm\x01\0\0\0"
ROW_DEFAULTS = ("refuse", "native")
KIND_NAMES = {1: "weapon", 2: "subweapon", 5: "spell", 6: "glyph"}   # (the cast kinds named so far; others by number)


class BehaviourError(ValueError):
    pass


def _int(v, what, lo, hi):
    if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
        raise BehaviourError("%s is a whole number %d-%d" % (what, lo, hi))
    return v


def parse_rows(v, what="behaviour.rows"):
    """The block's "rows" ([{"kind": 1-11, "index": 0-65535, "default": "refuse" | "native"}], default "refuse") ->
    [(kind, index, native)] in order. Raises BehaviourError."""
    if v is None:
        return []
    if not isinstance(v, list):
        raise BehaviourError("%s is a list" % what)
    if len(v) > MAX_ROWS:
        raise BehaviourError("%s: at most %d rows" % (what, MAX_ROWS))
    out, seen = [], set()
    for i, r in enumerate(v):
        w = "%s[%d]" % (what, i)
        if not isinstance(r, dict) or set(r) - {"kind", "index", "default"}:
            raise BehaviourError("%s is {kind, index, default}" % w)
        kind = _int(r.get("kind"), w + ".kind", 1, MAX_KIND)
        index = _int(r.get("index"), w + ".index", 0, MAX_INDEX)
        default = r.get("default", "refuse")
        if default not in ROW_DEFAULTS:
            raise BehaviourError("%s.default is refuse or native" % w)
        if (kind, index) in seen:
            raise BehaviourError("%s: row %d %d listed twice" % (w, kind, index))
        seen.add((kind, index))
        out.append((kind, index, default == "native"))
    return out


def parse_store_from(v, what="behaviour.store_from"):
    """The block's "store_from": up to 4 other mods' UUIDs (any case, dashes or not) -> [uuid32]. Raises
    BehaviourError."""
    if v is None:
        return []
    if not isinstance(v, list) or len(v) > MAX_STORE_FROM:
        raise BehaviourError("%s: a list of up to %d mod UUIDs" % (what, MAX_STORE_FROM))
    out = []
    for i, x in enumerate(v):
        try:
            h = uuid.UUID(x.strip().strip("{}")).hex if isinstance(x, str) else None
        except ValueError:
            h = None
        if h is None or h in ("0" * 32, "f" * 32):
            raise BehaviourError("%s[%d]: a mod's UUID" % (what, i))
        if h in out:
            raise BehaviourError("%s[%d]: listed twice" % (what, i))
        out.append(h)
    return out


def _slot(v, what):
    """A clone slot ("0x87600000", "87600000" or a number) -> int, as the proxy's enemy_slot_ok takes it."""
    if isinstance(v, str) and re.match(r"^(0[xX])?[0-9A-Fa-f]{1,8}\Z", v.strip()):
        v = int(v.strip(), 16)
    if not _is_slot(v):
        raise BehaviourError("%s: the clone's image base, %s (e.g. \"0x87600000\")" % (what, _slot_text()))
    return v


def _sensor(v, what):
    """floor_walker's value: true (the proxy's 8 px) or a sensor 0-64 px -> the line's value text ("" for true)."""
    if v is True:
        return ""
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 <= v <= 64:
        raise BehaviourError("%s: true, or a floor sensor 0-64 (px)" % what)
    return "%d" % v if float(v).is_integer() else repr(float(v))


def _preloads(v, what):
    """An enemy's "preload_shots" ([{"category": 0-11, "id": 0-0xFFFF}], at most 4, each once) -> [(category, id)]."""
    if v is None:
        return []
    if not isinstance(v, list) or len(v) > MAX_PRELOADS:
        raise BehaviourError("%s: a list of up to %d {category, id}" % (what, MAX_PRELOADS))
    out = []
    for i, x in enumerate(v):
        w = "%s[%d]" % (what, i)
        if not isinstance(x, dict) or set(x) != {"category", "id"}:
            raise BehaviourError("%s: {category, id} (the shot's category 0-%d and id)" % (w, MAX_SHOT_CATEGORY))
        c = _int(x["category"], w + ".category", 0, MAX_SHOT_CATEGORY)
        n = _int(x["id"], w + ".id", 0, MAX_SHOT_ID)
        if (c, n) in out:
            raise BehaviourError("%s: listed twice" % w)
        out.append((c, n))
    return out


def catalogue():
    """The enemy catalogue (CATALOGUE), read once. Raises BehaviourError when it is missing or not one."""
    if not _CAT:
        try:
            with open(CATALOGUE, encoding="utf-8") as f:
                c = json.load(f)
        except (OSError, ValueError) as e:
            raise BehaviourError("the enemy catalogue %s can't be read (%s): reinstall the tools" % (CATALOGUE, e)) \
                from None
        if not isinstance(c, dict) or c.get("schema") != CATALOGUE_SCHEMA or not isinstance(c.get("templates"), dict):
            raise BehaviourError("%s is not an enemy catalogue (%s)" % (CATALOGUE, CATALOGUE_SCHEMA))
        _CAT.append(c)
    return _CAT[0]


def templates(kind):
    """The catalogue's template names of kind "enemy" or "shot", in its order."""
    return tuple(n for n, t in catalogue()["templates"].items() if t.get("kind") == kind)


def _field_value(tok, typ, what):
    """One value of a field line for type typ -> its number (refused when it doesn't fit)."""
    if typ in INT_TYPES:
        if not INT_RE.match(tok):
            raise BehaviourError("%s: %s is not a whole number (decimal without leading zeros, or 0x)" % (what, tok))
        n = int(tok.lstrip("-"), 16 if tok.lstrip("-")[:2] in ("0x", "0X") else 10) * (-1 if tok.startswith("-") else 1)
        lo, hi = INT_TYPES[typ]
        if not lo <= n <= hi:
            raise BehaviourError("%s: %s does not fit a %s (%d to %d)" % (what, tok, typ, lo, hi))
        return n
    if not NUM_RE.match(tok):
        raise BehaviourError("%s: %s is not a number" % (what, tok))
    x = float(tok)
    if abs(x) > F32_MAX:
        raise BehaviourError("%s: %s does not fit a %s" % (what, tok, typ))
    return x


def _resolve(name, table, what):
    """A field name against {name: {"type", "count"[, "array"]}} (the catalogue's base fields and the template's) ->
    (key, first, last, record) as the proxy resolves it (gen_enemy_templates.resolve), or None when the table has no
    such field. Raises BehaviourError on a bad index or a malformed name."""
    m = ARRAY_NAME_RE.match(name)
    if m:
        key = "%s.%s" % (m.group(1), m.group(4))
        d = table.get(key)
        if d is None:
            return None
        if not d.get("array"):
            raise BehaviourError("%s: %s is not an array field" % (what, key))
        a = int(m.group(2))
        b = int(m.group(3)) if m.group(3) is not None else a
        if not a <= b < d["array"]:
            raise BehaviourError("%s: %s: indexes 0-%d, first <= last" % (what, name, d["array"] - 1))
        return key, a, b, d
    m = PLAIN_NAME_RE.match(name)
    if not m:
        raise BehaviourError("%s: %s is not a field name" % (what, name))
    d = table.get(m.group(1))
    if d is None:
        return None
    if d.get("array"):
        p, _, q = m.group(1).partition(".")
        raise BehaviourError("%s: %s is an array of %d: name an element, %s[i].%s or %s[a..b].%s" % (
            what, name, d["array"], p, q, p, q))
    if m.group(2) is not None:
        k = int(m.group(2))
        if d["count"] == 1 or k >= d["count"]:
            raise BehaviourError("%s: %s has no element %d" % (what, m.group(1), k))
        return m.group(1), k, k, d
    return m.group(1), 0, d["count"] - 1, d


def parse_field(line, kind, template, what):
    """One field line's tail "<moment>[:before|:after] <name> <op> [<value>]" (spec v0.30 B) for a declaration of
    kind "enemy" with template (or None) -> the tail, spaces normalised. Checked as the proxy's field_line_parse /
    gen_enemy_templates.parse_line check it. Raises BehaviourError."""
    cat = catalogue()
    if not isinstance(line, str) or not line.isascii() or "\n" in line or "\r" in line:
        raise BehaviourError("%s: a line of ASCII text" % what)
    tok = line.split()
    if len(tok) < 3:
        raise BehaviourError("%s: \"<moment>[:before|:after] <name> <op> [<value>]\"" % what)
    moment, colon, side = tok[0].partition(":")
    if moment not in cat["moments"]:
        raise BehaviourError("%s: the moment is one of %s" % (what, ", ".join(cat["moments"])))
    if colon and (side not in ("before", "after") or moment not in cat["sides"]):
        raise BehaviourError("%s: :before / :after only on %s" % (what, " and ".join(cat["sides"])))
    table = dict((cat["templates"].get(template) or {}).get("fields") or {}) if template else {}
    table.update(cat["bases"].get(kind) or {})

    def find(name):
        t = _resolve(name, table, what)
        if t is not None:
            return t
        others = [n for n, x in cat["templates"].items() if x.get("kind") == kind and n != template and
                  _quiet(lambda: _resolve(name, x.get("fields") or {}, what))]
        if others:
            raise BehaviourError("%s: %s is a field of the template %s (%s)" % (
                what, name, " / ".join(others), "this enemy's base is %s" % template if template else
                "give the enemy that base"))
        raise BehaviourError("%s: unknown field %s" % (what, name))
    key, first, last, d = find(tok[1])
    typ, op, vals = d["type"], tok[2], tok[3:]
    if op not in cat["ops"]:
        raise BehaviourError("%s: the op is one of %s" % (what, ", ".join(cat["ops"])))
    if op == "copy":
        if not 1 <= len(vals) <= 2:
            raise BehaviourError("%s: copy <field> [k]" % what)
        _skey, sf, sl, sd = find(vals[0])
        if sd["type"] != typ or sl - sf != last - first or sd.get("array") or d.get("array"):
            raise BehaviourError("%s: copy takes a field of the same type and count, not an array field (%s is %s, "
                                 "%s is %s)" % (what, tok[1], typ, vals[0], sd["type"]))
        if (sf, sl) != (0, sd["count"] - 1) or (first, last) != (0, d["count"] - 1):
            raise BehaviourError("%s: copy names whole fields (no element)" % what)
        if len(vals) == 2:
            if d["count"] != 1:
                raise BehaviourError("%s: copy ... k is for one-element fields" % what)
            if moment in ("setup", "activate"):
                raise BehaviourError("%s: copy ... k is refused at setup and activate (they run twice)" % what)
            _field_value(vals[1], typ if typ == "f32" else "i32", what)
    else:
        if op in ("or", "clear") and typ not in INT_TYPES:
            raise BehaviourError("%s: %s is for whole-number fields (%s is %s)" % (what, op, tok[1], typ))
        if len(vals) != 1:
            raise BehaviourError("%s: %s takes one value" % (what, op))
        v = vals[0]
        if v.startswith("["):
            if not v.endswith("]") or d.get("array") or (first, last) != (0, d["count"] - 1) or d["count"] == 1:
                raise BehaviourError("%s: a list of values is for a whole run (%s)" % (what, tok[1]))
            items = v[1:-1].split(",")
            if len(items) != d["count"]:
                raise BehaviourError("%s: %d values for a run of %d (no spaces)" % (what, len(items), d["count"]))
            for x in items:
                _field_value(x, typ, what)
        else:
            _field_value(v, typ, what)
    out = " ".join(tok)
    if len(out) > MAX_FIELD_LINE:
        raise BehaviourError("%s: a field line of at most %d characters" % (what, MAX_FIELD_LINE))
    return out


def _quiet(fn):
    try:
        return fn()
    except BehaviourError:
        return None


def old_option_fields(name, value):
    """Spec v0.30 F: an old option's field lines (value as parse_enemies' option line value)."""
    if name == "poison_touch":
        return ["setup attributes or 0x4000"]
    if name == "floor_walker":
        return ["setup collision_on set 1", "setup floor_probe set [1,1,1,1]", "setup sensor_x set 12",
                "setup sensor_y set 0", "setup body_top set -34", "setup body_left set -8", "setup body_right set -14",
                "setup floor_sensor set %s" % (value or "8"), "setup collision_mask set 0x24012",
                "setup collision_mask2 set 0", "setup body_bottom set -14", "setup sprite.ground set 1"]
    if name == "no_collision_dying":
        return ["death_start collision_on set 0"]
    if name == "no_corpses":
        return ["died corpse_mask or 0x1FF", "death_beside corpse_mask or 0x1FF"]
    if name == "hide_layers":
        a, b = value.split("-")
        return ["activate layer[0].shown set 1", "activate layer[%s..%s].shown set 0" % (a, b),
                "death_beside:after layer[0].shown set 1", "death_beside:after layer[%s..%s].shown set 0" % (a, b)]
    raise BehaviourError("option %s has no field lines" % name)


def _module_slot(e, w, shot, kit_slots):
    """The clone slot of a behaviour enemy or shot (audit A6): its "slot", or "auto" with a "module": the slot of that
    module of the mod's own enemy_kit (kit_slots: {module name: slot}); an explicit slot beside a "module" must be
    the module's own."""
    mod, raw = e.get("module"), e.get("slot")
    if mod is None:
        if isinstance(raw, str) and raw.strip().lower() == "auto":
            raise BehaviourError("%s.slot: auto needs a module (one of this mod's enemy_kit)" % w)
        return _slot(raw, w + ".slot")
    if not kit_slots:
        raise BehaviourError("%s.module: names a module of this mod's enemy_kit, which it has none" % w)
    if not isinstance(mod, str) or mod not in kit_slots or mod.startswith("DLL_") == shot:
        raise BehaviourError("%s.module: one of the enemy_kit's %s" % (
            w, "shot modules (dllshot...)" if shot else "enemy modules (DLL_...)"))
    if isinstance(raw, str) and raw.strip().lower() == "auto":
        return kit_slots[mod]
    if _slot(raw, w + ".slot") != kit_slots[mod]:
        raise BehaviourError("%s.slot: %s is at %08X in the enemy_kit (use auto)" % (w, mod, kit_slots[mod]))
    return kit_slots[mod]


def _touch_mask(v, w):
    """An enemy's "touch": {"status": ["poison" | "curse" | "stone", ...]} (spec v0.36) -> the attack attribute bits."""
    st = v.get("status") if isinstance(v, dict) and set(v) == {"status"} else None
    if (not isinstance(st, list) or not 1 <= len(st) <= 3 or len(set(map(str, st))) != len(st) or
            any(not isinstance(x, str) or x not in TOUCH_STATUS for x in st)):
        raise BehaviourError("%s: {\"status\": [1-3 different names of poison, curse, stone]}" % w)
    mask = 0
    for x in st:
        mask |= TOUCH_STATUS[x]
    return mask


def parse_enemies(v, what="behaviour.enemies", shots=None, kit_slots=None):
    """The block's "enemies" and "shots" -> [{"id", "slot", "instead", "shot", "options": [(name, value)],
    "preload": [(category, id)], "fields": [tail], "own_fields": n, "translated": [old option names]}] in order (the
    enemies, then the shots), checked as the proxy's behaviour.txt reader checks the enemy, shot, option, field and
    preload lines (bh_loader.h, bh_enemies.h: ids and slots unique across both, 16 together; spec v0.30 B). "options"
    keeps the old options (written as option lines for a proxy without field lines); "fields" are their field lines
    (spec v0.30 F, first) and the enemy's own. Raises BehaviourError."""
    v = [] if v is None else v
    shots = [] if shots is None else shots
    if not isinstance(v, list) or not isinstance(shots, list) or len(v) + len(shots) > MAX_ENEMIES:
        raise BehaviourError("%s: a list of up to %d enemies (shots included)" % (what, MAX_ENEMIES))
    out, ids, slots = [], set(), set()
    for i, (shot, e) in enumerate([(False, x) for x in v] + [(True, x) for x in shots]):
        w = "%s[%d]" % ("behaviour.shots" if shot else what, i - len(v) if shot else i)
        if not isinstance(e, dict):
            raise BehaviourError("%s: {id, slot, think, base%s}" % (w, "" if shot else ", options, fields, "
                                                                                     "preload_shots"))
        if shot and "fields" in e:
            raise BehaviourError("%s.fields: field lines are for enemies (shots get recipes and reads, spec v0.30)" % w)
        if shot and "touch" in e:
            raise BehaviourError("%s.touch: touch is for enemies" % w)
        moved = [k for k in ENEMY_MOVED if k in e]
        if moved and not shot:
            kit = "enemy_kit.enemies.%s" % (e["module"] if isinstance(e.get("module"), str) else "<module>")
            raise BehaviourError("%s.%s: %s (spec v0.36)" % (w, moved[0], ENEMY_MOVED[moved[0]] % {"kit": kit}))
        extra = sorted(set(e) - (SHOT_KEYS if shot else ENEMY_KEYS))
        if extra:
            raise BehaviourError("%s: unknown key %s" % (w, extra[0]))
        eid = e.get("id")
        if not isinstance(eid, str) or not ID_RE.match(eid):
            raise BehaviourError("%s.id: lower-case letters, digits and - (up to 40)" % w)
        slot = _module_slot(e, w, shot, kit_slots)
        if eid in ids or slot in slots:
            raise BehaviourError("%s: enemy or shot id %s or slot %08X listed twice" % (w, eid, slot))
        ids.add(eid)
        slots.add(slot)
        think = e.get("think")
        if think not in ("instead", "beside"):
            raise BehaviourError("%s.think: instead or beside (the template's %s)" % (w, "update" if shot else "think"))
        base = e.get("base")
        if shot:
            if base is not None and base not in templates("shot"):
                raise BehaviourError("%s.base: %s (the shot template; leave it out for another)" % (
                    w, " or ".join(templates("shot"))))
            out.append({"id": eid, "slot": slot, "instead": think == "instead", "shot": True,
                        "options": ([("template", base)] if base else []) + _shot_path(e.get("path"), w + ".path"),
                        "preload": [], "fields": [], "own_fields": 0, "translated": []})
            continue
        if base is not None and base not in templates("enemy"):
            raise BehaviourError("%s.base: %s (the template, for its options and fields; leave it out for another)" % (
                w, " or ".join(templates("enemy"))))
        opts = e.get("options", {})
        if not isinstance(opts, dict):
            raise BehaviourError("%s.options: {name: value}" % w)
        lines = [("template", base)] if base else []
        for name, val in opts.items():
            ow = "%s.options.%s" % (w, name)
            if name not in ENEMY_OPTIONS:
                raise BehaviourError("%s: unknown option (%s)" % (ow, ", ".join(ENEMY_OPTIONS)))
            if name in FLAG_OPTIONS:
                if not isinstance(val, bool):
                    raise BehaviourError("%s: true or false" % ow)
                if val:
                    lines.append((name, ""))
            elif name == "floor_walker":
                if val is not False:
                    lines.append((name, _sensor(val, ow)))
            elif name == "hide_layers":
                m = LAYERS_RE.match(val) if isinstance(val, str) else None
                if not m or not 1 <= int(m.group(1)) <= int(m.group(2)) <= 30:
                    raise BehaviourError("%s: \"<first>-<last>\", layers 1-30" % ow)
                lines.append((name, "%d-%d" % (int(m.group(1)), int(m.group(2)))))
            else:   # bank
                if not isinstance(val, str) or not BANK_RE.match(val):
                    raise BehaviourError("%s: a sound bank name of 1-31 letters, digits or _" % ow)
                lines.append((name, val))
        given = {n for n, _v in lines}
        if "floor_walker" in given and base != "bat":
            raise BehaviourError("%s: option floor_walker needs base bat" % w)
        if given & {"hide_layers", "no_corpses"} and base != "legion":
            raise BehaviourError("%s: options hide_layers and no_corpses need base legion" % w)
        if "own_shots_only" in given and base is None:
            raise BehaviourError("%s: option own_shots_only needs a base (an enemy template: %s)" % (
                w, " or ".join(templates("enemy"))))
        old = {n: v for n, v in lines}
        translated = [n for n in FIELD_OPTIONS if n in old]
        fields = []
        if "touch" in e:
            mask = _touch_mask(e["touch"], w + ".touch")
            fields.append(parse_field("setup attributes or 0x%X" % mask, "enemy", base, "%s.touch" % w))
        fields += [parse_field(t, "enemy", base, "%s: option %s's field line" % (w, n))
                   for n in translated for t in old_option_fields(n, old[n])]
        own = e.get("fields", [])
        if not isinstance(own, list):
            raise BehaviourError("%s.fields: a list of field lines (\"<moment> <name> <op> [<value>]\")" % w)
        fields += [parse_field(t, "enemy", base, "%s.fields[%d]" % (w, j)) for j, t in enumerate(own)]
        if len(fields) > catalogue()["max_lines"]:
            raise BehaviourError("%s: %d field lines (its old options' included), at most %d an enemy" % (
                w, len(fields), catalogue()["max_lines"]))
        out.append({"id": eid, "slot": slot, "instead": think == "instead", "shot": False, "options": lines,
                    "preload": _preloads(e.get("preload_shots"), w + ".preload_shots"), "fields": fields,
                    "own_fields": len(own), "translated": translated})
    return out


def _path_number(v):
    """A path_args number as the proxy reads it back (strtod), shortest form."""
    return repr(float(v)) if v != int(v) else "%d" % int(v)


def _shot_path(v, w):
    """A shot's "path": {"pure": <id of a shot_path pure function>, "args": [p0, p1, p2] (optional, each within 1e9)}
    (WASM_LOADTIME_COMPILE.md 15.4) -> its option lines [("path", id)[, ("path_args", "p0,p1,p2")]]. The pure id's
    kind is checked against the block's pure list (check_shot_paths). Raises BehaviourError."""
    if v is None:
        return []
    if not isinstance(v, dict) or set(v) - {"pure", "args"} or "pure" not in v:
        raise BehaviourError("%s: {pure: <a shot_path pure function's id>, args: [p0, p1, p2]}" % w)
    pid = v["pure"]
    if not isinstance(pid, str) or not ID_RE.match(pid):
        raise BehaviourError("%s.pure: the id of one of the block's pure functions (kind shot_path)" % w)
    out = [("path", pid)]
    if "args" in v:
        a = v["args"]
        if not isinstance(a, list) or len(a) != 3 or any(
                isinstance(x, bool) or not isinstance(x, (int, float)) or not -1e9 <= x <= 1e9 for x in a):
            raise BehaviourError("%s.args: three numbers [p0, p1, p2], each within 1e9" % w)
        text = ",".join(_path_number(x) for x in a)
        if len(text) > 47:   # (bh_loader.h reads an option's value as one word of at most 47 characters)
            raise BehaviourError("%s.args: too long written out (%s): use fewer digits" % (w, text))
        out.append(("path_args", text))
    return out


def check_shot_paths(enemies, pure):
    """Raises BehaviourError when a shot's path names no pure function of kind shot_path (parse_pure's entries)."""
    kinds = {p["id"]: p["kind"] for p in pure}
    for e in enemies:
        for name, val in e["options"]:
            if name == "path" and kinds.get(val) != "shot_path":
                raise BehaviourError("behaviour.shots: %s.path.pure: %s is not one of the block's pure functions of "
                                     "kind shot_path" % (e["id"], val))


def _enemy_lines(enemies, fields=False):
    """behaviour.txt's enemy and shot lines, each followed by its option, field and preload lines (parse_enemies'
    entries). fields: the proxy reads field lines (FIELDS_MARK): the old options go as their field lines; without, as
    option lines, and an enemy with its own field lines is refused."""
    if len(enemies) > MAX_ENEMIES:
        raise BehaviourError("at most %d enemies and shots" % MAX_ENEMIES)
    lines, ids, slots = [], set(), set()
    for e in enemies:
        shot = bool(e.get("shot"))
        if not ID_RE.match(e["id"]) or not _is_slot(e["slot"]) or \
                e["id"] in ids or e["slot"] in slots:
            raise BehaviourError("bad enemy %r" % (e,))
        ids.add(e["id"])
        slots.add(e["slot"])
        lines.append("%s %s %08X %s" % ("shot" if shot else "enemy", e["id"], e["slot"],
                                        "instead" if e["instead"] else "beside"))
        for name, val in e["options"]:
            if shot and name in ("path", "path_args"):
                pass
            elif (name not in ("template",) + ENEMY_OPTIONS) or (shot and (name != "template" or
                                                                           val not in templates("shot"))):
                raise BehaviourError("bad %s option %r" % ("shot" if shot else "enemy", name))
            if fields and name in FIELD_OPTIONS:
                continue
            lines.append("option %s %s%s" % (e["id"], name, " " + val if val else ""))
        tails = list(e.get("fields") or ())
        if shot and tails or len(tails) > catalogue()["max_lines"] or \
                any(not isinstance(t, str) or not t.isascii() or "\n" in t or not t.strip() for t in tails):
            raise BehaviourError("bad field lines for %s" % e["id"])
        if any(len("%s %s" % (e["id"], t)) > MAX_FIELD_REST for t in tails):   # (bh_loader.h manifest_parse)
            raise BehaviourError("enemy %s: a field line over %d characters with its id" % (e["id"], MAX_FIELD_REST))
        if fields:
            lines.extend("field %s %s" % (e["id"], t) for t in tails)
        elif e.get("own_fields"):
            raise BehaviourError("enemy %s has field lines (spec v0.30), which this tools' HoD proxy doesn't read: "
                                 "update the tools" % e["id"])
        pre = list(e.get("preload") or ())
        if (shot and pre) or len(pre) > MAX_PRELOADS or len(set(pre)) != len(pre):
            raise BehaviourError("bad preloads for %s" % e["id"])
        for c, n in pre:
            _int(c, "preload category", 0, MAX_SHOT_CATEGORY)
            _int(n, "preload id", 0, MAX_SHOT_ID)
            lines.append("preload %s %d %d" % (e["id"], c, n))
    return lines


def enemy_clashes(mods, refused=()):
    """mods: [(mod id, enemies)] in load order (parse_enemies' entries); refused: mods already left out (they claim
    nothing). -> {mod id: why} for each mod whose enemy slot an earlier mod declared, or whose enemies would pass the
    proxy's 48 in all (the proxy would refuse that mod at load)."""
    owner, out, total = {}, {}, 0
    for mid, enemies in mods:
        if mid in refused or not enemies:
            continue
        clash = [e for e in enemies if e["slot"] in owner]
        if clash:
            out[mid] = "its %s %s's clone slot %08X is also an enemy of %s" % (
                "shot" if clash[0].get("shot") else "enemy", clash[0]["id"], clash[0]["slot"], owner[clash[0]["slot"]])
            continue
        if total + len(enemies) > MAX_ENEMIES_ALL:
            out[mid] = "the behaviour mods on would have more than %d enemies and shots in all" % MAX_ENEMIES_ALL
            continue
        total += len(enemies)
        for e in enemies:
            owner[e["slot"]] = mid
    return out


def _store_lines(store):
    """behaviour.txt's store lines for {"uuid": uuid32, "store_from": [uuid32], "debug_store": bool}, [] for None."""
    if store is None:
        return []
    own, frm = store.get("uuid"), list(store.get("store_from") or [])
    if not isinstance(own, str) or not UUID32_RE.match(own):
        raise BehaviourError("bad store uuid %r" % (own,))
    if len(frm) > MAX_STORE_FROM or len(set(frm)) != len(frm):
        raise BehaviourError("at most %d store_from mods, each once" % MAX_STORE_FROM)
    lines = ["uuid %s" % own]
    for f in frm:
        if not isinstance(f, str) or not UUID32_RE.match(f) or f == own:
            raise BehaviourError("bad store_from %r" % (f,))
        lines.append("store_from %s" % f)
    if store.get("debug_store"):
        lines.append("debug_store 1")
    return lines


EXPORT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}\Z")   # (a pure function's export: bh_loader.h manifest_pure)


def _pure_default(v, kind, what):
    """A pure entry's default -> its manifest word: "native" or the number (in the kind's range)."""
    lo, hi = wasmpure.KINDS[kind][4:6]
    if v == "native":
        return "native"
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not lo <= v <= hi:
        raise BehaviourError('%s.default: "native" or a number from %g to %g' % (what, lo, hi))
    return "%d" % v if isinstance(v, int) else repr(float(v))


def parse_pure(v, scripts, what="behaviour.pure"):
    """behaviour.pure (§14) against the block's scripts [{"id", "kind"}] -> [{"id", "script", "export", "kind",
    "default"}] (default: its manifest word). Raises BehaviourError."""
    if v is None:
        return []
    if not isinstance(v, list) or len(v) > wasmpure.MAX_PURE:
        raise BehaviourError("%s: a list of at most %d pure functions" % (what, wasmpure.MAX_PURE))
    wasm = {x["id"] for x in scripts if x["kind"] == "wasm"}
    out, ids = [], set()
    for i, e in enumerate(v):
        w = "%s[%d]" % (what, i)
        if not isinstance(e, dict) or set(e) - {"id", "script", "export", "kind", "default"} or \
                not {"id", "script", "export", "kind"} <= set(e):
            raise BehaviourError("%s: {id, script, export, kind, and an optional default}" % w)
        pid = e["id"]
        if not isinstance(pid, str) or not ID_RE.match(pid):
            raise BehaviourError("%s.id: lower-case letters, digits and - (up to 40)" % w)
        if pid in ids:
            raise BehaviourError("%s: id %s used twice" % (w, pid))
        ids.add(pid)
        if not isinstance(e["script"], str) or e["script"] not in wasm:
            raise BehaviourError("%s.script: the id of one of the block's wasm scripts" % w)
        if not isinstance(e["export"], str) or not EXPORT_RE.match(e["export"]):
            raise BehaviourError("%s.export: a function export's name (letters, digits, _; up to 64)" % w)
        k = wasmpure.KINDS.get(e["kind"]) if isinstance(e["kind"], str) else None
        if k is None:
            raise BehaviourError("%s.kind: one of %s" % (w, ", ".join(sorted(wasmpure.KINDS))))
        if not k[3]:
            raise BehaviourError("%s.kind: %s is %s" % (w, e["kind"], k[6]))
        out.append({"id": pid, "script": e["script"], "export": e["export"], "kind": e["kind"],
                    "default": _pure_default(e.get("default", "native"), e["kind"], w)})
    return out


def pure_lines(block):
    """manifest_text's pure: (id, script, kind, default, export) of a parsed block."""
    return [(p["id"], p["script"], p["kind"], p["default"], p["export"]) for p in block.get("pure") or ()]


def manifest_text(api, scripts, data=(), rows=(), debug=False, store=None, enemies=(), characters=(), item_rows=(),
                  fields=False, bins=(), pure=(), motions=()):
    """behaviour.txt's text (ASCII, LF). scripts: [(id, "lua" | "wasm")] in order, or (id, "wasm", "never") for a
    script that stays on wasm3 (a "nocompile" line after the script lines); data: [name]; bins: [name] (the
    "bin" lines, hod.bytes: bh_loader.h); rows: [(kind, index,
    native)] (parse_rows); debug: the Debug switch; store: the mod save lines (_store_lines; None: none, for a proxy
    without stores); enemies: parse_enemies' entries; characters: [(name, seat, template)] (host_lines); item_rows:
    [(type, index)] of the consumable item_slots rows the mod adds this start (spec v0.27 "item" lines: refused natively
    unless its own script answers); fields: the proxy reads field lines (FIELDS_MARK, _enemy_lines); pure: [(id,
    script, kind, default word, export)] (pure_lines: "pure" lines after the nocompile lines); motions: [(template,
    action, anim)] (motion_lines; only for a proxy with MOTIONS_MARK). Raises BehaviourError on anything the proxy
    would refuse."""
    api = _int(api, "api", 1, 99999)
    scripts, data, rows = list(scripts), list(data), list(rows)
    if not 1 <= len(scripts) <= MAX_SCRIPTS:
        raise BehaviourError("a behaviour mod has 1-%d scripts" % MAX_SCRIPTS)
    if len(data) > MAX_DATA:
        raise BehaviourError("at most %d data files" % MAX_DATA)
    if len(rows) > MAX_ROWS:
        raise BehaviourError("at most %d rows" % MAX_ROWS)
    lines = ["api %d" % api]
    mv = (store or {}).get("mod_version")   # (the mod's .hodmod version, only for a proxy that guards: hodstores 2)
    if mv is not None:
        lines.append("mod_version %d" % _int(mv, "mod_version", 1, 1000000))
    ids, never = set(), []
    for s in scripts:
        sid, kind, comp = (tuple(s) + ("auto",))[:3]
        if not isinstance(sid, str) or not ID_RE.match(sid):
            raise BehaviourError("bad script id %r" % (sid,))
        if kind not in ("lua", "wasm"):
            raise BehaviourError("script %s: lua or wasm" % sid)
        if sid in ids:
            raise BehaviourError("script id %s used twice" % sid)
        if comp not in COMPILE or (comp == "never" and kind != "wasm"):
            raise BehaviourError("script %s: compile is auto or never (a wasm script's)" % sid)
        ids.add(sid)
        lines.append("%s %s" % (kind, sid))
        if comp == "never":
            never.append(sid)
    lines += ["nocompile %s" % sid for sid in never]   # (after every script line: the proxy wants the wasm line above)
    pure = list(pure)
    if len(pure) > wasmpure.MAX_PURE:
        raise BehaviourError("at most %d pure functions" % wasmpure.MAX_PURE)
    wasm_ids = {tuple(x)[0] for x in scripts if tuple(x)[1] == "wasm"}
    pids = set()
    for pid, script, kind, default, export in pure:
        ok = (isinstance(pid, str) and ID_RE.match(pid) and pid not in pids and script in wasm_ids and
              kind in wasmpure.KINDS and isinstance(export, str) and EXPORT_RE.match(export))
        if ok and default != "native":
            try:
                dv = float(default)
            except (TypeError, ValueError):
                dv = None
            lo, hi = wasmpure.KINDS[kind][4:6]
            ok = dv is not None and math.isfinite(dv) and lo <= dv <= hi
        if not ok:
            raise BehaviourError("pure function %r: a bad entry" % (pid,))
        pids.add(pid)
        lines.append("pure %s %s %s %s %s" % (pid, script, kind, default, export))
    names = set()
    for name in data:
        if not isinstance(name, str) or not ID_RE.match(name):
            raise BehaviourError("bad data name %r" % (name,))
        if name in names:
            raise BehaviourError("data name %s used twice" % name)
        names.add(name)
        lines.append("data %s" % name)
    bins = list(bins)
    if len(bins) > MAX_BINS:
        raise BehaviourError("at most %d bin files" % MAX_BINS)
    for name in bins:
        if not isinstance(name, str) or not ID_RE.match(name):
            raise BehaviourError("bad bin name %r" % (name,))
        if bins.count(name) > 1:
            raise BehaviourError("bin name %s used twice" % name)
        lines.append("bin %s" % name)
    if debug:
        lines.append("debug 1")
    seen = set()
    for kind, index, native in rows:
        _int(kind, "row kind", 1, MAX_KIND)
        _int(index, "row index", 0, MAX_INDEX)
        if (kind, index) in seen:
            raise BehaviourError("row %d %d listed twice" % (kind, index))
        seen.add((kind, index))
        lines.append("row %d %d%s" % (kind, index, " native" if native else ""))
    item_rows = list(item_rows)
    if len(item_rows) > MAX_ROWS:
        raise BehaviourError("at most %d item rows" % MAX_ROWS)
    for ty, ix in item_rows:
        _int(ty, "item row type", 1, 15)
        _int(ix, "item row index", 0, 65535)
        if item_rows.count((ty, ix)) > 1:
            raise BehaviourError("item row %d %d listed twice" % (ty, ix))
        lines.append("item %d %d" % (ty, ix))
    lines.extend(_character_lines(list(characters)))
    lines.extend(motion_lines(motions))
    lines.extend(_enemy_lines(list(enemies), fields))
    lines.extend(_store_lines(store))
    text = "\n".join(lines) + "\n"
    if len(text) > MANIFEST_MAX:
        raise BehaviourError("behaviour.txt would be %d bytes (the proxy reads at most %d)" % (len(text), MANIFEST_MAX))
    return text


def _character_lines(characters):
    """The host characters' "character <name> <seat> <template>" lines (0-4; names and seats each once). A benched
    character (the roster, CHARACTER_ROSTER_DESIGN §7: only with a proxy carrying `hodroster 1`) has its parking id
    17-31 for a seat: its scripts load with no player until the proxy swaps it onto a seat."""
    if len(characters) > MAX_HOSTS:
        raise BehaviourError("at most %d host characters" % MAX_HOSTS)
    out, names, seats = [], set(), set()
    for name, seat, template in characters:
        if not isinstance(name, str) or not ID_RE.match(name) or name in names:
            raise BehaviourError("bad or repeated character name %r" % (name,))
        if not (isinstance(seat, int) and PARK_FIRST <= seat <= PARK_LAST):
            _int(seat, "character %s seat" % name, SEAT_FIRST, SEAT_LAST)
        if seat in seats:
            raise BehaviourError("two host characters in seat %d" % seat)
        if not isinstance(template, str) or not TEMPLATE_RE.match(template):
            raise BehaviourError("character %s: bad template name %r" % (name, template))
        names.add(name)
        seats.add(seat)
        out.append("character %s %d %s" % (name, seat, template))
    return out


def _table_kind(rel):
    """The item kind (itemslots.KINDS) whose table a game path names (<set>_dlcNN.dat, or the base <set>.dat), or None."""
    from . import itemslots   # (here: itemslots is the item tables' one description)
    base = rel.lower().rpartition("/")[2].rpartition(":")[2]
    m = itemslots.TABLE_RE.match(base)
    return itemslots.BY_SET.get(m.group(1) if m else base[:-4] if base.endswith(".dat") else "")


def _table_rows(raw, k):
    """The global indexes a table file holds ([] when it is not k's table): its header's count and first index."""
    if not isinstance(raw, (bytes, bytearray)) or len(raw) < 16 or raw[:4] != k.magic.encode():
        return []
    count, first = struct.unpack_from(">II", raw, 8)
    return range(first, min(first + count, MAX_INDEX + 1))


def derive_rows(p, files, overlays, item_index, params=None):
    """The skill rows a mod adds (spec v0.9, v0.10, v0.12), as the loader finds them: [(cast kind, index)] in a fixed
    order, each once. p: the parsed manifest; files: its files ({zip name: bytes}); overlays: its overlays that are on
    (the check's plan; None: all of them); item_index(item) -> an item_slots item's index this start; params(overlay)
    -> its recipe's params this start (None: as parsed). Found: (1) its item_slots items of a kind that has a cast
    kind; (2) every item table its overlays or packages make (table-row recipes, by their magic, first index and row
    count; the tables it carries, by their header), the rows past the kind's official ones (itemslots.KINDS official:
    the base game's and the official DLC's own indexes are the game's rows, which a mod may claim but never adds).
    Not found (list them in "rows"): a table-row recipe of a kind the tools don't know, a table a resource recipe or a
    package kind makes, and rows another mod's files add."""
    from . import itemslots
    found = []

    def add(k, indexes):
        if k is not None and k.cast:
            found.extend((k.cast, i) for i in indexes if k.official <= i <= MAX_INDEX)
    for it in p.get("item_slots") or []:
        k = itemslots.KINDS.get(it["kind"])
        if k is not None and k.cast:
            add(k, [item_index(it)])

    def recipe(b, prm):
        if isinstance(b, dict) and b.get("kind") == "table-row" and isinstance(prm, dict) and \
                isinstance(prm.get("first"), int) and not isinstance(prm["first"], bool):
            add(itemslots.BY_MAGIC.get(prm.get("magic")), range(prm["first"], prm["first"] + len(prm.get("rows") or [prm])))
    for o in p.get("overlays") or [] if overlays is None else overlays:
        b = o.get("build")
        if b:
            recipe(b, params(o) if params else b.get("params"))
        elif o.get("file"):
            k = _table_kind(o["target"])
            add(k, _table_rows(files.get(o["file"]), k) if k else [])
    for s in p.get("packages") or []:
        for rel in s.get("own") or []:
            k = _table_kind(rel)
            if k:
                add(k, _table_rows(files.get("files/packages/%s/%s" % (s["id"], rel)), k))
        for rel, r in sorted((s.get("make") or {}).items()):
            recipe(r, r.get("params") if isinstance(r, dict) else None)
    return list(dict.fromkeys(found))


def merge_rows(listed, derived, what="behaviour.rows"):
    """The block's rows (parse_rows: [(kind, index, native)]) plus the derived ones it doesn't list (pre-claimed
    refuse) -> [(kind, index, native)], the listed first. Raises BehaviourError past the proxy's 64."""
    have = {(k, i) for k, i, _n in listed}
    out = list(listed) + [(k, i, False) for k, i in derived if (k, i) not in have]
    if len(out) > MAX_ROWS:
        raise BehaviourError("%s: the mod adds %d skill rows (its items and tables, and the rows it lists), more than "
                             "the proxy's %d" % (what, len(out), MAX_ROWS))
    return out


def parse_assets(v, what="behaviour.assets", names=None):
    """The block's "assets" -> {"sprites": [{"id", "path", "names"}], "sounds": [{"id", "xsb", "xwb"}], "textures":
    [{"id", "png"}]}, each path as the proxy's hod.sprite / hod.sound_bank take it (a game path; whether the file is
    there is the proxy's to say at boot: one log line, nothing drawn or played); each png one of the mod's files
    (names: the mod's file names; None: not checked). None for none. Raises BehaviourError."""
    if v is None:
        return None
    if not isinstance(v, dict):
        raise BehaviourError("%s: {sprites, sounds, textures}" % what)
    extra = sorted(set(v) - {"sprites", "sounds", "textures"})
    if extra:
        raise BehaviourError("%s: unknown key %s" % (what, extra[0]))
    out, ids = {"sprites": [], "sounds": [], "textures": []}, set()
    sp = v.get("sprites", [])
    if not isinstance(sp, list) or len(sp) > MAX_SPRITES:
        raise BehaviourError("%s.sprites: a list of up to %d" % (what, MAX_SPRITES))
    for i, a in enumerate(sp):
        w = "%s.sprites[%d]" % (what, i)
        if not isinstance(a, dict) or set(a) - {"id", "path", "names"}:
            raise BehaviourError("%s: {id, path, names}" % w)
        aid, path = a.get("id"), a.get("path")
        if not isinstance(aid, str) or not ID_RE.match(aid) or ("s", aid) in ids:
            raise BehaviourError("%s.id: lower-case letters, digits and - (up to 40), each once" % w)
        ids.add(("s", aid))
        if not isinstance(path, str) or not SPRITE_PATH_RE.match(path) or "//" in path or "/." in path or \
                ".." in path:
            raise BehaviourError("%s.path: the sprite's game path, \"data/....opd\" (lower case, a-z 0-9 _ - . /, at "
                                 "most 95 bytes)" % w)
        names = a.get("names")
        if names is not None and (not isinstance(names, list) or not 1 <= len(names) <= 4 or
                                  not all(isinstance(n, str) and SPRITE_NAME_RE.match(n) for n in names)):
            raise BehaviourError("%s.names: 1-4 names the game's sprite lookup knows it by (1-31 characters, no "
                                 "spaces)" % w)
        out["sprites"].append({"id": aid, "path": path, "names": list(names) if names else None})
    so = v.get("sounds", [])
    if not isinstance(so, list) or len(so) > MAX_BANKS:
        raise BehaviourError("%s.sounds: a list of up to %d sound banks" % (what, MAX_BANKS))
    for i, a in enumerate(so):
        w = "%s.sounds[%d]" % (what, i)
        if not isinstance(a, dict) or set(a) - {"id", "bank", "wave"}:
            raise BehaviourError("%s: {id, bank, wave}" % w)
        aid = a.get("id")
        if not isinstance(aid, str) or not ID_RE.match(aid) or ("b", aid) in ids:
            raise BehaviourError("%s.id: lower-case letters, digits and - (up to 40), each once" % w)
        ids.add(("b", aid))
        xm = BANK_PATH_RE.match(a["bank"]) if isinstance(a.get("bank"), str) else None
        if not xm or xm.group(2) != "xsb":
            raise BehaviourError("%s.bank: the bank's game path, \"data/sound/<name>.xsb\" (A-Z a-z 0-9 _, up to 40)" % w)
        wave = a.get("wave", "data/sound/%s.xwb" % xm.group(1))
        wm = BANK_PATH_RE.match(wave) if isinstance(wave, str) else None
        if not wm or wm.group(2) != "xwb":
            raise BehaviourError("%s.wave: the wave bank's game path, \"data/sound/<name>.xwb\"" % w)
        out["sounds"].append({"id": aid, "xsb": a["bank"], "xwb": wave})
    tx = v.get("textures", [])
    if not isinstance(tx, list) or len(tx) > texture_art.MAX_TEXTURES:
        raise BehaviourError("%s.textures: a list of up to %d pictures" % (what, texture_art.MAX_TEXTURES))
    for i, a in enumerate(tx):
        w = "%s.textures[%d]" % (what, i)
        if not isinstance(a, dict) or set(a) != {"id", "png"}:
            raise BehaviourError("%s: {id, png}" % w)
        aid, png = a["id"], a["png"]
        if not isinstance(aid, str) or not ID_RE.match(aid) or ("t", aid) in ids:
            raise BehaviourError("%s.id: lower-case letters, digits and - (up to 40), each once" % w)
        ids.add(("t", aid))
        if not isinstance(png, str) or not png.startswith("files/") or not png.lower().endswith(".png") or                 (names is not None and png not in names):
            raise BehaviourError("%s.png: one of the mod's own pictures, \"files/....png\"" % w)
        out["textures"].append({"id": aid, "png": png})
    if len(out["sprites"]) + (1 if out["textures"] else 0) > MAX_SPRITES:
        raise BehaviourError("%s: the textures are one more sprite, and a mod has at most %d" % (what, MAX_SPRITES))
    return out


def assets_data(assets, textures=None):
    """The "assets" data file's value for parse_assets' result: {"sprites": {id: {"path", "names"}}, "sounds": {id:
    {"xsb", "xwb"}}} (names: null for the proxy's defaults), and "textures": textures (texture_art.files' info: {id:
    {"path", "frame", "w", "h"}}) when the block has textures."""
    out = {"sprites": {a["id"]: {"path": a["path"], "names": a["names"]} for a in assets["sprites"]},
           "sounds": {a["id"]: {"xsb": a["xsb"], "xwb": a["xwb"]} for a in assets["sounds"]}}
    if assets.get("textures"):
        if textures is None or sorted(textures) != sorted(a["id"] for a in assets["textures"]):
            raise BehaviourError("the textures' sprite of this start is missing (a check without its files)")
        out["textures"] = textures
    return out


def charhost_template():
    """tools/charhost/template.py, the character host templates' module (tools/ is on sys.path in the tools; added here
    when a script was started from elsewhere)."""
    try:
        from charhost import template
    except ImportError:
        import sys
        tools = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        if tools not in sys.path:
            sys.path.insert(0, tools)
        from charhost import template
    return template


def host_template(name):
    """The character host template `name` (tools/charhost/templates/<name>.json, validated). Templates are HoD Tools
    data (spec v0.23 A), so a mod naming one these tools don't have is refused when it is read. Raises BehaviourError."""
    if not isinstance(name, str) or not TEMPLATE_RE.match(name):
        raise BehaviourError("%r is not a character host template name" % (name,))
    template = charhost_template()
    try:
        return template.load(name)
    except template.TemplateError as e:
        raise BehaviourError("character host %s: %s (these tools have %s)" % (
            name, e, ", ".join(template.names()) or "none")) from None


def _number(v):
    return not isinstance(v, bool) and isinstance(v, (int, float)) and v == v and abs(v) != float("inf")


def _host(r, w, scripts, data, sounds):
    """A host entry's own keys checked against its template and the block -> {key: value} for HOST_KEYS (defaults
    filled: motions, commands, voice_bank and select_voice None, states and native_off [], move {})."""
    t = host_template(r["host"])
    out = {"host": r["host"]}
    sc = r.get("scripts")
    if not isinstance(sc, list) or not 1 <= len(sc) <= MAX_SCRIPTS or \
            any(not isinstance(x, str) or x not in scripts for x in sc) or len(set(sc)) != len(sc):
        raise BehaviourError("%s.scripts: 1 to %d of the block's script ids, each once (%s)" % (
            w, MAX_SCRIPTS, ", ".join(scripts)))
    out["scripts"] = list(sc)
    mo = r.get("motions")
    if mo is not None and (not isinstance(mo, str) or mo not in data):
        raise BehaviourError("%s.motions: the name of one of the block's data files (%s)" % (
            w, ", ".join(data) or "none"))
    out["motions"] = mo
    co = r.get("commands")
    if co is not None:
        if not isinstance(co, str) or co not in data:
            raise BehaviourError("%s.commands: the name of one of the block's data files (%s)" % (
                w, ", ".join(data) or "none"))
        if not any(h.get("kind") == "command" and h.get("answerable") for h in t["hooks"]):
            raise BehaviourError("%s.commands: host %s has no command query to answer" % (w, r["host"]))
    out["commands"] = co
    st = r.get("states", [])
    k = len(t["states"]["slots"])
    if not isinstance(st, list) or len(st) > k or any(not isinstance(x, str) or not ID_RE.match(x) for x in st) or \
            len(set(st)) != len(st):
        raise BehaviourError("%s.states: up to %d script-state ids (host %s's slots), lower-case letters, digits and "
                             "-, each once" % (w, k, r["host"]))
    out["states"] = list(st)
    groups = [g["group"] for g in t["native_off"]]
    no = r.get("native_off", [])
    if not isinstance(no, list) or any(not isinstance(g, str) or g not in groups for g in no) or \
            len(set(no)) != len(no):
        raise BehaviourError("%s.native_off: host %s's groups, each once (%s)" % (w, r["host"], ", ".join(groups)))
    # (a template's "required" groups are always off, listed or not: Soma's guardian, whose state 39 the script
    # states replace)
    out["native_off"] = list(no) + [g["group"] for g in t["native_off"] if g.get("required") and g["group"] not in no]
    mv = r.get("move", {})
    if not isinstance(mv, dict):
        raise BehaviourError("%s.move: {field: value} for host %s's movement fields (%s)" % (
            w, r["host"], ", ".join(t["move"])))
    for f, v in mv.items():
        d = t["move"].get(f)
        if d is None:
            raise BehaviourError("%s.move: host %s has no movement field %r (%s)" % (
                w, r["host"], str(f)[:40], ", ".join(t["move"])))
        lo, hi = d["range"]
        whole = d.get("kind") != "scale" and isinstance(lo, int) and isinstance(hi, int)
        if not _number(v) or (whole and not isinstance(v, int)) or not lo <= v <= hi:
            raise BehaviourError("%s.move.%s: %s from %s to %s" % (
                w, f, "a whole number" if whole else "a number", lo, hi))
    out["move"] = dict(mv)
    vb = r.get("voice_bank")
    if vb is not None and (not isinstance(vb, str) or vb not in sounds):
        raise BehaviourError("%s.voice_bank: the id of one of the block's sound banks (assets.sounds: %s)" % (
            w, ", ".join(sounds) or "none"))
    out["voice_bank"] = vb
    out["held"] = check_held(r.get("held", []), t, "%s.held" % w)
    sv = r.get("select_voice")
    if sv is not None:
        if not isinstance(sv, dict) or set(sv) - set(SELECT_VOICE_KEYS) or not isinstance(sv.get("bank"), str) or \
                sv["bank"] not in sounds or \
                "cue" not in sv or \
                any(k in sv and (not isinstance(sv[k], str) or not CUE_RE.match(sv[k])) for k in ("cue", "cue_ja")):
            raise BehaviourError("%s.select_voice: {\"bank\": one of the block's sound banks (assets.sounds: %s), \"cue\": "
                                 "its cue name ([A-Za-z0-9_], 1-63), optional \"cue_ja\"}" % (w, ", ".join(sounds) or "none"))
        sv = dict(sv)
    out["select_voice"] = sv
    out["borrow"] = check_borrow(r.get("borrow", []), t, r["host"], out["states"], "%s.borrow" % w)   # (spec v0.31)
    mp = r.get("menu_palettes")
    if mp is not None:
        if not isinstance(mp, dict) or any(
                not isinstance(k, str) or len(k) != 1 or not "0" <= k < str(MENU_COSTUMES) or isinstance(v, bool) or
                not isinstance(v, int) or not 0 <= v < MENU_ROWS for k, v in mp.items()):
            raise BehaviourError("%s.menu_palettes: {\"<costume 0-%d>\": a palette row 0-%d, ...}" % (
                w, MENU_COSTUMES - 1, MENU_ROWS - 1))
        mp = dict(mp) or None
    out["menu_palettes"] = mp
    mc = r.get("menu_column")
    if mc is not None:
        a = mc.get("as_character") if isinstance(mc, dict) and set(mc) == {"as_character"} else None
        if isinstance(a, bool) or not isinstance(a, int) or a not in MENU_COLUMN_BASES:
            raise BehaviourError("%s.menu_column: {\"as_character\": a base character's number 1-11 (1 Soma: the "
                                 "Enchanted slot shows)}" % w)
        mc = {"as_character": a}
    out["menu_column"] = mc
    out["hurt"] = check_hurt(r.get("hurt", []), t, out["states"] + [b["name"] for b in out["borrow"]],
                             bool(out["states"]), "%s.hurt" % w)   # (spec v0.44)
    return out


def check_hurt(v, t, names=(), names_known=False, what="hurt"):
    """A host entry's "hurt" rules (spec v0.44 hurt_react, as the proxy's char_hurt_parse reads them) -> the list: at
    most MAX_HURT, each {"kind": a hurt kind 1-13, a list of those or "any" (or "native": TryHurt's reaction 26-30; one
    of the two), optional "from": a state, "state": a state}. A state is a script-state or borrowed move's id (one of
    names when names_known: the entry lists its "states"; else the proxy checks it once the scripts load) or a native
    state number 1 up to the template's count (not death for "state"). Raises BehaviourError."""
    st = t["states"]
    count, death = st["count"], st["death"]
    shape = ("%s: a list of at most %d rules {\"kind\": 1-13, a list of those or \"any\" (or \"native\": 26-30), "
             "optional \"from\": a state, \"state\": a script state's id or a native state number 1-%d (not death)}" % (
                 what, MAX_HURT, count - 1))
    if not isinstance(v, list) or len(v) > MAX_HURT:
        raise BehaviourError(shape)

    def whole(x, lo, hi):
        return isinstance(x, int) and not isinstance(x, bool) and lo <= x <= hi

    def state(x, to):
        if isinstance(x, str):
            return bool(ID_RE.match(x)) and (not names_known or x in names)
        return whole(x, 1, count - 1) and not (to and x == death)

    def kind(x):
        if isinstance(x, list):
            return 1 <= len(x) <= 13 and all(whole(k, 1, 13) for k in x)
        return x == "any" or whole(x, 1, 13)
    out = []
    for k, r in enumerate(v):
        ok = isinstance(r, dict) and not set(r) - set(HURT_KEYS) and ("kind" in r) != ("native" in r) and             ("kind" not in r or kind(r["kind"])) and ("native" not in r or whole(r["native"], 26, 30)) and             "state" in r and state(r["state"], True) and ("from" not in r or state(r["from"], False))
        if not ok:
            raise BehaviourError("%s (rule %d)" % (shape, k + 1))
        out.append({key: (list(r[key]) if isinstance(r[key], list) else r[key]) for key in HURT_KEYS if key in r})
    return out


MAX_BORROWS, MAX_BORROW_FIELDS, MAX_BORROW_REMAPS = 4, 8, 8   # (bh_mod.h kMaxCharBorrows, kMaxBorrowFields, ...Remaps)
BORROW_CTRL = {"simon": 844, "julius": 844, "jonathan": 844, "richter": 844, "fuma": 848}   # (charhost_borrow.h: the
#                                                       ctrl sizes past the common 840 bytes; the rest are 840)


def check_borrow(v, t, host, states=(), what="borrow"):
    """A host entry's "borrow" list (spec v0.31, as the proxy's char_borrow_parse reads it) -> the list: at most 4 (and
    the template's slots); each {"name": a script-state id not in "states", each once, "from": a template name or its
    character id, "state": 1 up to the donor's state count, optional "fields": {"<ctrl offset>" (hex "0x.." or decimal;
    8 up to the host's ctrl size - 4, a multiple of 4, not the state slots 0x5C-0x133 nor the words 556-595): a whole
    number from -2^31 to 2^32-1} (at most 8), optional "remap": {"<donor state>": a host native state that is no script
    slot, or a script-state / borrowed name} (at most 8), optional "attack": 0 or 1 (the game's weapon-attack kind the
    borrowed enter starts)}. Raises BehaviourError."""
    template = charhost_template()
    cap = min(MAX_BORROWS, len(t["states"]["slots"]))
    if not isinstance(v, list) or len(v) > cap:
        raise BehaviourError("%s: a list of at most %d moves" % (what, cap))
    nslots = len(t["states"]["slots"])
    if len(v) + len(states) > nslots:   # (the borrows and the script states share the template's script slots)
        raise BehaviourError("%s: %d borrowed moves and %d script states need %d script slots; %s has %d"
                             % (what, len(v), len(states), len(v) + len(states), host, nslots))
    ids = {}
    for name in template.names():
        try:
            ids[_template_id(template.load(name))] = name
        except (template.TemplateError, KeyError, ValueError, TypeError):
            pass
    size = BORROW_CTRL.get(host, 840)
    count = int(t["states"].get("count", 54))
    slots = set(t["states"]["slots"])
    out, names = [], set()
    for i, b in enumerate(v):
        w = "%s[%d]" % (what, i)
        d = None
        if isinstance(b, dict):
            f = b.get("from")
            d = f if isinstance(f, str) and f in template.names() else ids.get(f) if _number(f) and f == int(f) else None
        dt = host_template(d) if d else None
        st = b.get("state") if isinstance(b, dict) else None
        if not isinstance(b, dict) or set(b) - {"name", "from", "state", "fields", "remap", "attack"} or dt is None or \
                not (_number(st) and st == int(st) and 1 <= st < int(dt["states"].get("count", 54))) or \
                not isinstance(b.get("name"), str) or not ID_RE.match(b["name"]):
            raise BehaviourError("%s: {\"name\": a script-state id, \"from\": a host template's name or character id, "
                                 "\"state\": one of its states (1 up), optional \"fields\", \"remap\", \"attack\"}" % w)
        if b["name"] in names:
            raise BehaviourError("%s: %r is named twice" % (w, b["name"]))
        if b["name"] in states:
            raise BehaviourError("%s: %r is also in \"states\" (a borrowed move is not a script state)" % (w, b["name"]))
        names.add(b["name"])
        e = {"name": b["name"], "from": b["from"], "state": int(st)}
        fl = b.get("fields")
        if fl is not None:
            if not isinstance(fl, dict) or len(fl) > MAX_BORROW_FIELDS:
                raise BehaviourError("%s.fields: {\"<ctrl offset>\": n} (at most %d)" % (w, MAX_BORROW_FIELDS))
            seen = set()
            for k, x in fl.items():
                try:
                    o = int(k, 16) if isinstance(k, str) and k[:2].lower() == "0x" else int(k, 10)
                except (TypeError, ValueError):
                    o = -1
                ok = 8 <= o and o + 4 <= size and not o & 3 and not 0x5C <= o < 0x5C + 4 * 54 and not 556 <= o < 596
                if not ok or not (_number(x) and x == int(x) and -2 ** 31 <= x <= 2 ** 32 - 1) or o in seen:
                    raise BehaviourError("%s.fields: %r: a ctrl offset (8-0x%X, a multiple of 4, not the state slots "
                                         "0x5C-0x133 or the state words 556-595), each once, and a whole number" % (
                                             w, str(k)[:15], size - 4))
                seen.add(o)
            e["fields"] = dict(fl)
        rm = b.get("remap")
        if rm is not None:
            if not isinstance(rm, dict) or len(rm) > MAX_BORROW_REMAPS:
                raise BehaviourError("%s.remap: {\"<donor state>\": a host state} (at most %d)" % (w, MAX_BORROW_REMAPS))
            for k, x in rm.items():
                ok = isinstance(k, str) and k.isdigit() and 1 <= int(k) < int(dt["states"].get("count", 54))
                ok = ok and (isinstance(x, str) and ID_RE.match(x) or
                             _number(x) and x == int(x) and 1 <= x < count and int(x) not in slots)
                if not ok:
                    raise BehaviourError("%s.remap: %r: a donor state (1 up) to a host native state (1-%d, not a "
                                         "script slot) or a script-state / borrowed name" % (w, str(k)[:7], count - 1))
            e["remap"] = dict(rm)
        if "attack" in b:
            if isinstance(b["attack"], bool) or b["attack"] not in (0, 1):
                raise BehaviourError("%s.attack: 0 or 1 (the game's weapon-attack kind)" % w)
            e["attack"] = int(b["attack"])
        out.append(e)
    return out


def _template_id(t):
    """A template's character id (its def's stock id field)."""
    v = t["def"]["fields"]["id"]["stock"]
    return int(v, 0) if isinstance(v, str) else int(v)


def check_held(v, t, what="held"):
    """A host entry's "held" rules (spec v0.29, as the proxy's char_held_parse reads them) -> the list: at most
    MAX_HELD, each {"state", "release": native states of template t (not a script slot, not death, not equal; one rule
    per state), "swing": a motion id of its motions table, "motion": a named motion's name or another motion id,
    "button": a native_off group that suppresses pressed buttons, optional "phase": {"field": a ctrl i32/u32 field of
    the template that is read in its "fields", "held", "release": whole numbers of that type, written while the button is
    held and at the release}}. Raises BehaviourError."""
    st = t["states"]
    count, death, slots = st["count"], st["death"], set(st["slots"])
    mo = next((h for h in t["hooks"] if h.get("kind") == "table" and h.get("name") == "motions"), None) or {}
    mcount = int(str(mo.get("count", 0)), 0)
    buttons = [g["group"] for g in t["native_off"] if "suppress_pressed" in g]
    shape = ("%s: a list of at most %d rules {\"state\", \"release\": host %s's native states (not a script slot, not "
             "death, not the same), \"swing\": a motion id 0-%d, \"motion\": a named motion or another motion id, "
             "\"button\": one of %s}" % (what, MAX_HELD, t["template"], max(mcount - 1, 0), ", ".join(buttons)))
    if not isinstance(v, list) or len(v) > MAX_HELD:
        raise BehaviourError(shape)

    def whole(x, lo, hi):
        return isinstance(x, int) and not isinstance(x, bool) and lo <= x <= hi

    def native(x):
        return whole(x, 1, count - 1) and x != death and x not in slots

    def phase_ok(ph):
        f = (t.get("fields") or {}).get(ph.get("field")) if isinstance(ph, dict) and isinstance(ph.get("field"), str) else None
        if not isinstance(f, dict) or f.get("object") != "ctrl" or f.get("type") not in ("i32", "u32") or                 f.get("access") != "read" or set(ph) != {"field", "held", "release"}:
            return False
        lo, hi = (-2 ** 31, 2 ** 31 - 1) if f["type"] == "i32" else (0, 2 ** 32 - 1)
        return whole(ph["held"], lo, hi) and whole(ph["release"], lo, hi)
    out, seen = [], set()
    for k, r in enumerate(v):
        m = r.get("motion") if isinstance(r, dict) else None
        ok = isinstance(r, dict) and set(HELD_KEYS) <= set(r) and set(r) - set(HELD_KEYS) <= set(HELD_OPTIONAL) and             ("phase" not in r or phase_ok(r["phase"])) and native(r["state"]) and native(r["release"]) and \
            r["state"] != r["release"] and whole(r["swing"], 0, mcount - 1) and r["button"] in buttons and \
            ((isinstance(m, str) and MOTION_NAME_RE.match(m)) or (whole(m, 0, mcount - 1) and m != r["swing"]))
        if not ok:
            raise BehaviourError("%s (rule %d)" % (shape, k + 1))
        if r["state"] in seen:
            raise BehaviourError("%s: two rules for state %d" % (what, r["state"]))
        seen.add(r["state"])
        out.append({key: (dict(r[key]) if key == "phase" else r[key]) for key in HELD_KEYS + HELD_OPTIONAL if key in r})
    return out


def parse_characters(v, what="behaviour.characters", scripts=(), data=(), sounds=()):
    """The block's "characters" ({local name: character reference}, the names the scripts use) -> the dict, its shape
    checked (the references themselves: charseats, by hodmod). An entry with "host" is a host character (spec v0.23
    B): its keys (HOST_KEYS) are checked against its template and the block's script ids (scripts), data names (data)
    and sound bank ids (sounds), and kept with their defaults; at most MAX_HOSTS, each naming another character.
    None for none. Raises BehaviourError."""
    if v is None:
        return None
    if not isinstance(v, dict) or not 1 <= len(v) <= MAX_CHARACTERS or not all(
            isinstance(k, str) and ID_RE.match(k) and isinstance(r, dict) and isinstance(r.get("character"), str)
            and "item" not in r for k, r in v.items()):
        raise BehaviourError("%s: {local name: {\"character\": \"<uuid>\", ...}} for 1 to %d characters" % (
            what, MAX_CHARACTERS))
    out = {}
    for k, r in v.items():
        w = "%s.%s" % (what, k)
        if "host" not in r:
            bad = sorted(set(r) & set(HOST_KEYS))
            if bad:
                raise BehaviourError("%s: %s goes with host (a host character's key)" % (w, bad[0]))
            out[k] = dict(r)
            continue
        bad = sorted(set(r) - set(REF_KEYS) - set(HOST_KEYS))
        if bad:
            raise BehaviourError("%s: no key %r (a host character takes character, name and %s)" % (
                w, str(bad[0])[:40], ", ".join(HOST_KEYS)))
        if "tested" in r:
            raise BehaviourError("%s: a host character is one of the mod's own characters (no tested)" % w)
        out[k] = dict({x: r[x] for x in REF_KEYS if x in r}, **_host(r, w, scripts, data, sounds))
    hosts = host_names({"characters": out})
    if len(hosts) > MAX_HOSTS:
        raise BehaviourError("%s: at most %d host characters (the seats)" % (what, MAX_HOSTS))
    if len({out[k]["character"].strip("{}").lower() for k in hosts}) != len(hosts):   # (identity.parse's forms)
        raise BehaviourError("%s: two host characters name one character" % what)
    return out


def host_keys(ref):
    """[(key, value)] of a host entry's own keys for the engine's characters data: every HOST_KEYS key (None when the
    entry lacks it), except "borrow" (spec v0.31), "menu_palettes", "hurt" (spec v0.44) and "menu_column", which are
    left out unless the entry has them, so a mod without them gives the same data as before."""
    return [(k, ref.get(k)) for k in HOST_KEYS if k not in OPTIONAL_HOST_KEYS or ref.get(k)]


def host_names(block):
    """The block's host characters' local names, in its order ([] with none)."""
    return [k for k, r in (block.get("characters") or {}).items() if "host" in r]


def host_lines(block):
    """[(name, seat, template)] of the block's host characters this start (the seats: block["characters_data"])."""
    names = host_names(block)
    if not names:
        return []
    got = block.get("characters_data")
    if got is None:
        raise BehaviourError("the characters' seats of this start are missing (a check without seats)")
    return [(k, got[k]["id"], block["characters"][k]["host"]) for k in names]


def parse_motions(v, what="behaviour.motions"):
    """The block's "motions" (spec "Base-module motions"): base-game characters' motion table entries this mod gives
    other animations, [{"base": a character host template's name (the base game's own character of that module, e.g.
    "charlotte"), "action": a motion id of its table, "anim": the .opd animation number}] (0-16). "anim" may also be
    {"overlay": one of the mod's opd-append recipes, "new_anim": n} (the number that recipe's n-th new animation gets
    in this start's file) or {"<option>=<value>": either of those, ...} (1-8; hodmod checks the overlays and options
    and resolves it at each start). -> [{"base", "action", "anim"}] ([] for None). Raises BehaviourError."""
    if v is None:
        return []
    if not isinstance(v, list) or len(v) > MAX_MOTION_LINES:
        raise BehaviourError("%s: a list of at most %d entries" % (what, MAX_MOTION_LINES))
    out, seen = [], set()
    for i, e in enumerate(v):
        w = "%s[%d]" % (what, i)
        if not isinstance(e, dict) or set(e) != {"base", "action", "anim"}:
            raise BehaviourError("%s: {base, action, anim}" % w)
        size = host_motions(e["base"])[1]   # (host_template refuses a name these tools don't have)
        if not isinstance(size, int):
            raise BehaviourError("%s.base: template %s has no motion table" % (w, e["base"]))
        act = _int(e["action"], w + ".action", 0, min(size, MOTION_ACTION_MAX + 1) - 1)
        if (e["base"], act) in seen:
            raise BehaviourError("%s: %s action %d listed twice" % (w, e["base"], act))
        seen.add((e["base"], act))
        a = e["anim"]
        if isinstance(a, dict) and "new_anim" not in a:
            if not 1 <= len(a) <= 8:
                raise BehaviourError("%s.anim: 1 to 8 option values" % w)
            vals = list(a.values())
        else:
            vals = [a]
        for x in vals:
            if isinstance(x, dict):
                if set(x) != {"overlay", "new_anim"} or not isinstance(x["overlay"], str):
                    raise BehaviourError("%s.anim: a value from a recipe is {overlay, new_anim}" % w)
                _int(x["new_anim"], w + ".anim new_anim", 0, 255)
            else:
                _int(x, w + ".anim", 0, MOTION_ANIM_MAX)
        out.append({"base": e["base"], "action": act, "anim": a})
    return out


def motion_lines(motions):
    """manifest_text's motions checked: [(template, action, anim)] with plain numbers (0-16, each (template, action)
    once). -> the "motion" lines. Raises BehaviourError."""
    motions = list(motions)
    if len(motions) > MAX_MOTION_LINES:
        raise BehaviourError("at most %d motion lines" % MAX_MOTION_LINES)
    out, seen = [], set()
    for t, act, anim in motions:
        if not isinstance(t, str) or not TEMPLATE_RE.match(t):
            raise BehaviourError("motion: bad template %r" % (t,))
        _int(act, "motion action", 0, MOTION_ACTION_MAX)
        _int(anim, "motion anim", 0, MOTION_ANIM_MAX)
        if (t, act) in seen:
            raise BehaviourError("motion %s %d listed twice" % (t, act))
        seen.add((t, act))
        out.append("motion %s %d %d" % (t, act, anim))
    return out


def motion_clashes(mods, refused=()):
    """mods: [(mod id, [(template, action, anim)])] in load order -> {mod id: why} for each mod naming a (template,
    action) an earlier mod (not refused) already named (the proxy would refuse the later mod at load)."""
    owner, out = {}, {}
    for mid, lines in mods:
        if mid in refused:
            continue
        clash = [(t, a) for t, a, _n in lines if (t, a) in owner]
        if clash:
            t, a = clash[0]
            out[mid] = "its %s motion %d is also changed by %s" % (t, a, owner[(t, a)])
            continue
        for t, a, _n in lines:
            owner[(t, a)] = mid
    return out


GRANT_NAME = b"modify_item"   # (hod.modify_item: a Lua name or a WASM import that changes the player's save inventory)


def grants_items(block, files):
    """True when one of a parsed block's scripts names modify_item (a Lua call or a WASM import, a plain byte scan as
    the proxy's lua_names): the Mod Loader says the mod can add or remove items in the save and backs the saves up."""
    return any(GRANT_NAME in (files.get(s["file"]) or b"") for s in (block or {}).get("scripts") or [])


def data_names(block, items=False):
    """The data files a block's start writes, in order: its own, then the loader's (items: it has "items")."""
    return [d["name"] for d in block["data"]] + [n for n, on in zip(LOADER_DATA, (
        items, bool(block.get("assets")), block.get("characters") is not None)) if on]


def row_clashes(mods):
    """mods: [(mod id, rows)] in load order (rows as parse_rows gives). -> {mod id: why} for each mod that lists a row
    an earlier mod in the list already listed (the proxy would refuse that mod at load; the loader leaves it out)."""
    owner, out = {}, {}
    for mid, rows in mods:
        clash = [(k, i) for k, i, _n in rows if (k, i) in owner]
        if clash:
            k, i = clash[0]
            out[mid] = "its skill row %s %d is also added by %s" % (KIND_NAMES.get(k, "kind %d" % k), i, owner[(k, i)])
            continue   # (a refused mod claims nothing)
        for k, i, _n in rows:
            owner[(k, i)] = mid
    return out


def parse_block(b, names, families, kit_slots=None):
    """The .hodmod's "behaviour" block checked against the mod's file names (names) and the known build families ->
    {"api", "scripts": [{"id", "kind", "file"}], "data" and "bins": [{"name", "file"} or {"name", "build", "sha256"}
    (build unchecked: hodmod's)], "rows": parse_rows, "families"}. The files' contents are checked by check_files once
    the mod's files are read (a built one's at the start: write_mods). kit_slots: {module name: slot} of the mod's
    enemy_kit (an enemy or shot says "slot": "auto" with its "module"). Raises BehaviourError."""
    if not isinstance(b, dict):
        raise BehaviourError("behaviour: an object")
    extra = sorted(set(b) - BLOCK_KEYS)
    if extra:
        raise BehaviourError("behaviour: unknown key %s" % extra[0])
    api = b.get("api")
    if isinstance(api, bool) or not isinstance(api, int) or api < 1:
        raise BehaviourError("behaviour.api: the API version the mod was made for (1 or more)")
    if api > API:
        raise BehaviourError("made for behaviour API %d, these tools have %d: update the tools" % (api, API))
    try:   # (engine kinds: tables the markup fills, applied natively; spec v0.28. A block with kinds may have no scripts)
        kind_rows = kinds.parse_block(b)
    except kinds.KindsError as e:
        raise BehaviourError(str(e)) from None
    sc = b.get("scripts", [] if kind_rows else None)
    if not isinstance(sc, list) or not (0 if kind_rows else 1) <= len(sc) <= MAX_SCRIPTS:
        raise BehaviourError("behaviour.scripts: a list of 1 to %d (0 to %d in a block with collision_shapes, "
                             "gimmick_tags, menu_icons or menu_labels)" % (MAX_SCRIPTS, MAX_SCRIPTS))
    if b.get("reload", "stage") not in RELOAD_KINDS:
        raise BehaviourError('behaviour.reload: "stage" (the default: a Reload takes effect at the next stage start) or '
                             '"now" (at once, for a mod with no stage-scoped state)')
    if not sc:
        extra = sorted(k for k in b if k not in ("api", "scripts", "families") + kinds.KEYS)
        if extra:
            raise BehaviourError("behaviour.%s: only for a block with scripts" % extra[0])
    scripts, ids = [], set()
    for i, s in enumerate(sc):
        w = "behaviour.scripts[%d]" % i
        if not isinstance(s, dict) or set(s) - {"id", "lua", "wasm", "compile"} or ("lua" in s) == ("wasm" in s):
            raise BehaviourError("%s: {id, and lua or wasm (one of them), and for wasm an optional compile}" % w)
        sid = s.get("id")
        if not isinstance(sid, str) or not ID_RE.match(sid):
            raise BehaviourError("%s.id: lower-case letters, digits and - (up to 40)" % w)
        if sid in ids:
            raise BehaviourError("%s: script id %s used twice" % (w, sid))
        ids.add(sid)
        kind = "lua" if "lua" in s else "wasm"
        comp = s.get("compile", "auto")
        if "compile" in s and (kind != "wasm" or comp not in COMPILE):
            raise BehaviourError("%s.compile: \"auto\" or \"never\", on a wasm script only (never: it stays on wasm3, "
                                 "the interpreter, and is not compiled on the player's PC)" % w)
        scripts.append({"id": sid, "kind": kind, "file": _file(s[kind], "%s.%s" % (w, kind), "." + kind, names),
                        "compile": comp})
    data = _named_files(b.get("data", {}), "data", MAX_DATA, ".json", names)
    for d in data:
        if d["name"] in LOADER_DATA:
            raise BehaviourError("behaviour.data: %s is the Mod Loader's own data file (pick another name)" % d["name"])
    bins = _named_files(b.get("bins", {}), "bins", MAX_BINS, ".bin", names)
    fams = b.get("families")
    if not isinstance(fams, list) or not fams or any(f not in families for f in fams):
        raise BehaviourError("behaviour.families: from %s" % ", ".join(families))
    rows = parse_rows(b.get("rows"))
    store_from = parse_store_from(b.get("store_from"))
    enemies = parse_enemies(b.get("enemies"), shots=b.get("shots"), kit_slots=kit_slots)
    assets = parse_assets(b.get("assets"), names=names)
    out = {"api": api, "scripts": scripts, "data": data, "bins": bins, "rows": rows, "families": sorted(set(fams)),
           "store_from": store_from, "enemies": enemies, "assets": assets,
           "characters": parse_characters(b.get("characters"), scripts=[x["id"] for x in scripts],
                                          data=[d["name"] for d in data],
                                          sounds=[x["id"] for x in (assets or {}).get("sounds", [])]),
           "kinds": kind_rows, "pure": parse_pure(b.get("pure"), scripts), "motions": parse_motions(b.get("motions")),
           "reload": b.get("reload", "stage")}
    check_shot_paths(enemies, out["pure"])
    if scripts:   # (a kinds-only block writes no behaviour.txt: HOD_BEHAVIOUR doesn't list it)
        fits(out)
    return out


def script_lines(block):
    """manifest_text's scripts from a parsed block: (id, kind, compile)."""
    return [(s["id"], s["kind"], s.get("compile", "auto")) for s in block["scripts"]]


def fits(block, rows=None, items=False):
    """Raises BehaviourError when the block's behaviour.txt could pass the proxy's limits (4 KB, 32 data files...):
    with its rows (or the given ones: the derived rows merged), the loader's data files (items: it has "items") and
    the store lines at their longest, written with field lines and (unless an enemy has its own) with option lines."""
    for fields in (True, False) if not any(e.get("own_fields") for e in block["enemies"]) else (True,):
        manifest_text(block["api"], script_lines(block), data_names(block, items),
                      block["rows"] if rows is None else rows, True,
                      {"uuid": "0" * 31 + "1", "store_from": [("%032x" % (i + 2)) for i in range(len(block["store_from"]))],
                       "debug_store": True, "mod_version": 1000000}, block["enemies"],
                      [(k, SEAT_FIRST + i, block["characters"][k]["host"]) for i, k in enumerate(host_names(block))],
                      fields=fields, bins=[d["name"] for d in block.get("bins") or ()], pure=pure_lines(block),
                      motions=[(m["base"], m["action"], MOTION_ANIM_MAX) for m in block.get("motions") or ()])


def _file(path, what, ext, names):
    if not isinstance(path, str) or not path.startswith(FOLDER) or not path.endswith(ext) or ".." in path.split("/"):
        raise BehaviourError("%s: a %s file under %s" % (what, ext, FOLDER))
    if path not in names:
        raise BehaviourError("%s: %s is not in the mod" % (what, path))
    return path


def _named_files(v, key, most, ext, names):
    """behaviour.data / behaviour.bins: {name: a carried file | {"build", "sha256"} | data only: {"computed": feature
    id}} -> [{"name", "file"}, {"name", "build", "sha256"} or {"name", "computed"}] in the mod's order."""
    w = "behaviour.%s" % key
    if not isinstance(v, dict) or len(v) > most:
        raise BehaviourError("%s: {name: a %s file, or {build, sha256}} for up to %d files" % (w, ext, most))
    out = []
    for name, x in v.items():
        if not ID_RE.match(name):
            raise BehaviourError("%s: bad name %r (lower-case letters, digits and -, up to 40)" % (w, name[:50]))
        if isinstance(x, dict) and "computed" in x:   # (a hub feature's computed settings, at each start)
            if key != "data" or set(x) != {"computed"} or not isinstance(x["computed"], str) or \
                    not ID_RE.match(x["computed"]):
                raise BehaviourError("%s.%s: {computed: a feature id} is for behaviour.data only" % (w, name))
            out.append({"name": name, "computed": x["computed"]})
        elif isinstance(x, dict):   # (a resource recipe's output, made at each start)
            if set(x) != {"build", "sha256"} or not isinstance(x["build"], dict):
                raise BehaviourError("%s.%s: a %s file under %s, or {build: {kind, params, output}, sha256}" % (
                    w, name, ext, FOLDER))
            sha = str(x["sha256"]).lower()
            if not SHA_RE.match(sha):
                raise BehaviourError("%s.%s: sha256 is 64 hex digits" % (w, name))
            out.append({"name": name, "build": x["build"], "sha256": sha})
        else:
            out.append({"name": name, "file": _file(x, "%s.%s" % (w, name), ext, names)})
    return out


def _no_dup(pairs):
    d = {}
    for k, v in pairs:
        if k in d:
            raise BehaviourError("duplicate key %r" % k[:40])
        d[k] = v
    return d


def _no_constant(name):
    raise BehaviourError("%s is not JSON" % name)


def _depth(v):
    """The deepest nesting of objects and arrays (a top-level object or array is 1), without recursion."""
    deepest, todo = 0, [(v, 1)]
    while todo:
        x, d = todo.pop()
        if isinstance(x, (dict, list)):
            deepest = max(deepest, d)
            todo.extend((y, d + 1) for y in (x.values() if isinstance(x, dict) else x))
    return deepest


def check_json(raw, what):
    """A data file as the proxy's hod.data reads it (bh_data.h): strict JSON in UTF-8 (a BOM is allowed), no duplicate
    keys, nested at most 32 deep. Raises BehaviourError."""
    try:
        text = raw.decode("utf-8-sig")
        v = json.loads(text, object_pairs_hook=_no_dup, parse_constant=_no_constant)
    except UnicodeDecodeError:
        raise BehaviourError("%s: not UTF-8" % what) from None
    except BehaviourError as e:
        raise BehaviourError("%s: %s" % (what, e)) from None
    except (ValueError, RecursionError) as e:
        raise BehaviourError("%s: not valid JSON (%s)" % (what, str(e)[:80])) from None
    if _depth(v) > DATA_DEPTH:
        raise BehaviourError("%s: nested more than %d deep" % (what, DATA_DEPTH))


_WASM_OK = collections.OrderedDict()   # (sha256 of modules that passed wasmcheck this run: a scan reads every mod again)


def _wasm(raw, name):
    key = hashlib.sha256(raw).digest()
    if key in _WASM_OK:
        return
    try:
        wasmcheck.check(raw)
    except wasmcheck.WasmError as e:
        raise BehaviourError("%s: %s" % (name, e)) from None
    _WASM_OK[key] = True
    while len(_WASM_OK) > 256:
        _WASM_OK.popitem(last=False)


def check_files(block, files):
    """The block's files (files: {zip name: bytes}) as the proxy loads them: Lua text (UTF-8, at most 1 MB, no
    precompiled chunk), WebAssembly at most 4 MB that passes wasmcheck (the proxy's pre-validator, WebAssembly 1.0's
    validation, the API's imports), data as check_json and at most 4 MB together. Raises BehaviourError."""
    for s in block["scripts"]:
        raw = files[s["file"]]
        if s["kind"] == "lua":
            if len(raw) > LUA_MAX:
                raise BehaviourError("%s: over 1 MB" % s["file"])
            if raw[:1] == b"\x1b":
                raise BehaviourError("%s: a compiled Lua chunk (only Lua text is loaded)" % s["file"])
            try:
                raw.decode("utf-8")
            except UnicodeDecodeError:
                raise BehaviourError("%s: not UTF-8 text" % s["file"]) from None
        else:
            if len(raw) > WASM_MAX:
                raise BehaviourError("%s: over 4 MB" % s["file"])
            if raw[:8] != WASM_HEAD:
                raise BehaviourError("%s: not a WebAssembly module (version 1)" % s["file"])
            _wasm(raw, s["file"])
    tx = (block.get("assets") or {}).get("textures")
    if tx:   # (assets.textures: each picture as the check will convert it; the stem does not matter here)
        try:
            texture_art.files("check", tx, files.get)
        except texture_art.TextureError as e:
            raise BehaviourError("behaviour.assets.%s" % e) from None
    files_of = {s["id"]: s["file"] for s in block["scripts"]}
    for p in block.get("pure") or ():   # (the pure profile: wasmpure, the proxy's own check again at load)
        try:
            wasmpure.pure_check(files[files_of[p["script"]]], p["export"], p["kind"])
        except wasmpure.PureError as e:
            raise BehaviourError("behaviour.pure %s: %s" % (p["id"], e)) from None
    total = 0
    for d in block["data"]:
        if "file" not in d:   # (a recipe's output: checked when it is made, write_mods)
            continue
        raw = files[d["file"]]
        total += len(raw)
        if total > DATA_MAX:
            raise BehaviourError("behaviour.data: over 4 MB together")
        check_json(raw, d["file"])
    if sum(len(files[d["file"]]) for d in block.get("bins") or () if "file" in d) > BIN_MAX:
        raise BehaviourError("behaviour.bins: over 32 MB together")
    names = {d["name"]: d["file"] for d in block["data"] if "file" in d}   # (a host's commands or motions file made
    #                                                                         by a recipe: checked by the proxy)
    all_names = {d["name"] for d in block["data"]}
    hosts = host_names(block)
    for k in hosts:
        cf = block["characters"][k].get("commands")
        if cf is None and len(hosts) == 1 and "commands" in all_names:
            cf = "commands"   # (the proxy's fallback: one host character and a data file named commands)
        if cf is not None and cf in names:
            check_commands(json.loads(files[names[cf]].decode("utf-8-sig")), "%s (%s's commands)" % (names[cf], k))
        mf = block["characters"][k].get("motions")
        if mf is None and len(hosts) == 1 and "motions" in all_names:
            mf = "motions"    # (the same fallback for a data file named motions)
        mv = None
        if mf is not None and mf in names:
            mv = json.loads(files[names[mf]].decode("utf-8-sig"), object_pairs_hook=collections.OrderedDict)
            check_motions(mv, block["characters"][k]["host"], "%s (%s's motions)" % (names[mf], k))
        for r in block["characters"][k].get("held") or []:   # (a held rule's named motion: one of its motions file's)
            if mf is not None and mf not in names:   # (a motions file made by a recipe: the proxy checks it)
                break
            if isinstance(r["motion"], str) and not (isinstance(mv, dict) and r["motion"] in mv):
                raise BehaviourError("behaviour.characters.%s.held: motion %r is no named motion of its motions file" % (
                    k, r["motion"]))


def host_motions(host):
    """(free motion ids, motion table size) of character host `host`: the template's motions table "free" list when
    it has one (the proxy's generator reads the same), else HOST_FREE_MOTIONS' count; size None without a table."""
    mo = next((h for h in host_template(host)["hooks"] if h.get("name") == "motions"), None) or {}
    fr = mo.get("free")
    return (len(fr) if isinstance(fr, list) else HOST_FREE_MOTIONS.get(host, 0)), mo.get("count")


def check_motions(v, host, what="motions"):
    """A host character's motions data file as the proxy reads it (bh_character_api.h char_motions, spec v0.23 "the
    proxy half" H5-14): {"<name>": {"anim": 0-254, "speed": above 0 to 8, "loop": true/false}} takes the next of the
    host's free motion ids in the file's order, {"<name>": {"action": a native motion id, "anim": n}} remaps that
    motion (each id once); names a-z, 0-9, _ and -, 1-40; at most 128; more new names than the host's free ids (host_motions)
    refuse the load. Raises BehaviourError."""
    if not isinstance(v, dict) or len(v) > MAX_MOTIONS:
        raise BehaviourError("%s: {\"<motion name>\": {\"anim\": n, ...}, ...} (at most %d)" % (what, MAX_MOTIONS))
    free, count = host_motions(host)
    if not isinstance(count, int):
        raise BehaviourError("%s: host %s has no motion table" % (what, host))
    remapped, new = set(), 0

    def whole(x, lo, hi):
        return _number(x) and x == int(x) and lo <= x <= hi
    for i, (name, e) in enumerate(v.items()):
        ok = isinstance(name, str) and MOTION_NAME_RE.match(name) and isinstance(e, dict) and \
            whole(e.get("anim"), 0, 254)
        ok = ok and ("action" not in e or whole(e["action"], 0, count - 1))
        ok = ok and ("speed" not in e or (_number(e["speed"]) and 0 < e["speed"] <= 8))
        ok = ok and ("loop" not in e or isinstance(e["loop"], bool))
        if not ok:
            raise BehaviourError("%s: motion %d: a name (a-z, 0-9, _, -; up to 40) and {\"anim\": 0-254, \"action\": "
                                 "0-%d, \"speed\": above 0 to 8, \"loop\": true/false}" % (what, i + 1, count - 1))
        if "action" in e:
            if int(e["action"]) in remapped:
                raise BehaviourError("%s: remaps motion %d twice" % (what, int(e["action"])))
            remapped.add(int(e["action"]))
        else:
            new += 1
            if new > free:
                raise BehaviourError("%s: more new motions than host %s's %d free motion ids" % (what, host, free))


def check_commands(v, what="commands"):
    """A host character's commands data file as the proxy reads it (bh_character_api.h, spec v0.23 "the proxy half,
    H5" Q2): {"martial_query": [{"command": 0-63 (each once), "art": a whole number -1..4095 (-1: none), "type": 9 or
    10}, ...]}, at most 32 entries; without "martial_query" no command is answered. Raises BehaviourError."""
    mq = v.get("martial_query") if isinstance(v, dict) else None
    if not isinstance(v, dict) or ("martial_query" in v and (not isinstance(mq, list) or len(mq) > MAX_COMMANDS)):
        raise BehaviourError("%s: {\"martial_query\": [{\"command\", \"art\", \"type\"}, ...]} (at most %d)" % (
            what, MAX_COMMANDS))
    seen = set()
    for i, e in enumerate(mq or ()):
        ok = isinstance(e, dict) and all(_number(e.get(x)) and e[x] == int(e[x]) for x in ("command", "art", "type"))
        ok = ok and 0 <= e["command"] <= MAX_COMMAND and -1 <= e["art"] <= MAX_ART and e["type"] in COMMAND_TYPES and \
            int(e["command"]) not in seen
        if not ok:
            raise BehaviourError("%s: martial_query entry %d: command 0-%d (each once), art a whole number (-1: none) "
                                 "to %d, type 9 or 10" % (what, i + 1, MAX_COMMAND, MAX_ART))
        seen.add(int(e["command"]))


def debug_option():
    """The option the loader adds to every behaviour mod (its gear): the Debug switch (spec v0.20 A); "store" is debug
    mode with a test store (MOD_SAVE_DATA §4.5: the debug_store line, so testing never touches the real one)."""
    return {"id": DEBUG_OPTION, "label": "Debug mode (a bigger log, debug lines and checks)",
            "choices": [{"value": "off", "label": "Off"}, {"value": "on", "label": "On"},
                        {"value": DEBUG_STORE, "label": "On, and use a test store (your real mod save data is not "
                                                        "touched)"}], "default": "off"}


def loader_data(block):
    """{data name: value} of the data files the loader writes for a block this start, in LOADER_DATA's order: "items"
    (block["items_data"], this start's numbers of its "items"), "assets" (assets_data) and "characters"
    (block["characters_data"], this start's seats of its "characters"; hodmods takes both from the check's plan)."""
    out = collections.OrderedDict()
    if block.get("items_data") is not None:
        out[ITEMS_DATA] = block["items_data"]
    if block.get("assets"):
        out[ASSETS_DATA] = assets_data(block["assets"], block.get("textures_data"))
    if block.get("characters") is not None:
        if block.get("characters_data") is None:
            raise BehaviourError("the characters' seats of this start are missing (a check without seats)")
        # (a host entry without a commands or motions file, or a select_voice, has no such key: the proxy reads a null
        # as a bad name; no borrowed moves: no "borrow", the entry as before spec v0.31; no menu_palettes: none)
        out[CHARACTERS_DATA] = {k: {a: x for a, x in e.items()
                                    if not (a in ("commands", "motions", "select_voice") and x is None)
                                    and not (a in ("borrow", "menu_palettes", "menu_column") and not x)}
                                if isinstance(e, dict) else e for k, e in block["characters_data"].items()}
    return out


def _mod_out(mid, block, files, debug, store, fields):
    """One mod's files for its engine folder (write_mods): {file name: bytes}, behaviour.txt first."""
    if not isinstance(mid, str) or not ID_RE.match(mid):
        raise BehaviourError("bad mod id %r" % (mid,))
    loader = loader_data(block)
    bins = block.get("bins") or []
    text = manifest_text(block["api"], script_lines(block),
                         [d["name"] for d in block["data"]] + list(loader), block["rows"], debug,
                         store, block.get("enemies") or (), host_lines(block),
                         block.get("item_rows") or (), fields, [d["name"] for d in bins], pure_lines(block),
                         block.get("motion_lines") or ())
    out = {"behaviour.txt": text.encode("ascii")}
    out.update(("%s.%s" % (s["id"], s["kind"]), files[s["file"]]) for s in block["scripts"])
    for sc in block["scripts"]:   # (a wasm script's source map when the mod ships one, beside it or as
        # files/behaviour/<id>.wasm.map: the engine's tracebacks then name file:line; a bigger one is left out)
        if sc["kind"] == "wasm":
            for name in (sc["file"] + ".map", "files/behaviour/%s.wasm.map" % sc["id"]):
                if name in files and len(files[name]) <= SRCMAP_MAX:
                    out["%s.wasm.map" % sc["id"]] = files[name]
                    break
    built = block.get("built") or {}   # ({"data" | "bins": {name: bytes}}: the recipes' outputs this start)
    for key, ext, most in (("data", "json", DATA_MAX), ("bins", "bin", BIN_MAX)):
        total = 0
        for d in block.get(key) or []:
            if "file" in d:
                raw = files[d["file"]]
            else:
                raw = (built.get(key) or {}).get(d["name"])
                if raw is None:
                    raise BehaviourError("%s: its %s file %s was not made this start" % (mid, ext, d["name"]))
                if key == "data":
                    check_json(raw, "%s's data file %s" % (mid, d["name"]))
            total += len(raw)
            if total > most:
                raise BehaviourError("%s: its behaviour.%s files are over %d MB together" % (mid, key, most >> 20))
            out["%s.%s" % (d["name"], ext)] = raw
    out.update(("%s.json" % n, json.dumps(v, sort_keys=True, indent=1).encode("ascii")) for n, v in loader.items())
    return out


def write_mods(root, mods, stores=None, fields=False):
    """This start's behaviour mods into root\\behaviour\\: mods [(mod id, block, files, debug)] in load order. Each
    mod's folder gets behaviour.txt, <script id>.lua/.wasm, <name>.json and <name>.bin (a built one's bytes:
    block["built"], {"data" | "bins": {name: bytes}}, hodmods from the check's plan); other mods' folders and other files go
    (the proxy reads no stale file). stores: {mod id: store lines} from modstores.start_stores (None: stores are off
    this start, no store lines; stores.txt beside the folders is modstores'); fields: the proxy reads field lines
    (FIELDS_MARK). Everything is checked before anything is written. -> the HOD_BEHAVIOUR value
    (the ids, comma-separated), "" with none. Raises BehaviourError (OSError when a file can't be written)."""
    plan = []
    for mid, block, files, debug in mods:
        plan.append((mid, _mod_out(mid, block, files, debug, (stores or {}).get(mid), fields)))
    value = ",".join(mid for mid, _ in plan)
    if len(value) > 2047:
        raise BehaviourError("too many behaviour mods on for one start (their ids over 2047 characters)")
    base = os.path.join(root, "behaviour")
    os.makedirs(base, exist_ok=True)
    ids = {mid for mid, _ in plan}
    for d in os.listdir(base):
        if d not in ids and os.path.isdir(os.path.join(base, d)):
            shutil.rmtree(os.path.join(base, d), ignore_errors=True)
    for mid, out in plan:
        _write_folder(os.path.join(base, mid), out)
    return value


def _write_folder(folder, out):
    """out's files into folder (each replaced at once; an unchanged one is left alone), and its other files go."""
    os.makedirs(folder, exist_ok=True)
    for name, b in out.items():
        dst = os.path.join(folder, name)
        if os.path.isfile(dst) and os.path.getsize(dst) == len(b):
            with open(dst, "rb") as f:
                if f.read() == b:
                    continue
        tmp = dst + ".%s.tmp" % uuid.uuid4().hex[:6]
        with open(tmp, "wb") as f:
            f.write(b)
        os.replace(tmp, dst)
    for n in os.listdir(folder):
        p = os.path.join(folder, n)
        if n not in out and os.path.isfile(p):
            os.remove(p)


# --- Reload without restarting the game (spec v0.20 F, v0.21 F; the engine's side: bh_reload.h) ---------------------
# The Mod Loader's Reload writes one mod's scripts and data again into its folder (behaviour.txt stays as the start
# wrote it: a reload covers scripts and data only), then a request line into behaviour\reload.txt. The engine answers
# in its log ("<mod>: reload <n>: done ..." / "refused: ..." / "failed: ...").
_STORE_WORDS = ("uuid", "store_from", "debug_store", "mod_version")   # (manifest lines start_stores decides)
_MANIFEST_PARTS = (("lua", "its scripts"), ("wasm", "its scripts"), ("nocompile", "its scripts"),
                   ("data", "its data files"), ("bin", "its binary files"), ("row", "its added rows"),
                   ("item", "its item rows"), ("enemy", "its enemies and shots"), ("shot", "its enemies and shots"),
                   ("option", "its enemies and shots"), ("preload", "its enemies and shots"),
                   ("field", "its enemies and shots"), ("character", "its host characters"),
                   ("pure", "its pure functions"), ("motion", "its base-module motions"), ("debug", "its Debug switch"),
                   ("api", "its api version"))


def _manifest_change(old, new):
    """What differs between two behaviour.txt texts, their store lines aside ("" when nothing does)."""
    def lines(t):
        return [l for l in t.splitlines() if l.strip() and not l.startswith("#") and l.split()[0] not in _STORE_WORDS]
    a, b = lines(old), lines(new)
    if a == b:
        return ""
    for word, what in _MANIFEST_PARTS:
        if [l for l in a if l.split()[0] == word] != [l for l in b if l.split()[0] == word]:
            return what
    return "its behaviour block"


def reload_files(root, mid, block, files, debug, fields=False):
    """Mod mid's scripts and data written again into root\\behaviour\\<mid>\\ for a Reload (its block and files as
    write_mods takes them). behaviour.txt is kept: a block whose manifest differs from the one this start wrote (its
    store lines aside) raises BehaviourError naming what changed, before anything is written. -> the files written
    again (names)."""
    folder = os.path.join(root, "behaviour", mid)
    try:
        with open(os.path.join(folder, "behaviour.txt"), "rb") as f:
            started = f.read()
    except OSError:
        raise BehaviourError("%s is not one of this start's behaviour mods (its folder has no behaviour.txt)" %
                             mid) from None
    out = _mod_out(mid, block, files, debug, None, fields)
    what = _manifest_change(started.decode("ascii", "replace"), out["behaviour.txt"].decode("ascii"))
    if what:
        raise BehaviourError("%s changed (%s): Reload takes new scripts and data only; that needs a new start" % (
            mid, what))
    out["behaviour.txt"] = started
    changed = []
    for name, b in out.items():
        p = os.path.join(folder, name)
        try:
            with open(p, "rb") as f:
                if f.read() == b:
                    continue
        except OSError:
            pass
        changed.append(name)
    _write_folder(folder, out)
    return changed


def reload_request(root, mid, kind):
    """A Reload request for mod mid into root\\behaviour\\reload.txt (its line replaced; the others kept; the file
    replaced at once) -> the request number (the engine does a number other than the last it read for that mod)."""
    if kind not in RELOAD_KINDS or not ID_RE.match(mid):
        raise BehaviourError("bad reload request %r %r" % (mid, kind))
    path = os.path.join(root, "behaviour", RELOAD_FILE)
    lines = {}
    try:
        with open(path, "r", encoding="ascii", errors="replace") as f:
            for line in f:
                w = line.split()
                if len(w) == 3 and ID_RE.match(w[0]) and w[1].isdigit():
                    lines[w[0]] = (int(w[1]), w[2])
    except OSError:
        pass
    prev = lines.get(mid, (0, ""))[0]
    seq = int(time.time() * 1000) % 4000000000 + 1   # (1..4e9: fits the engine's 32-bit number)
    if seq == prev:
        seq = seq % 4000000000 + 1
    lines[mid] = (seq, kind)
    tmp = path + ".%s.tmp" % uuid.uuid4().hex[:6]
    with open(tmp, "w", encoding="ascii", newline="\n") as f:
        f.write("".join("%s %d %s\n" % (k, n, v) for k, (n, v) in sorted(lines.items())))
    os.replace(tmp, path)
    return seq


def clear_reload(root):
    """A new start: the last start's Reload requests go (the engine must not take them for this start's)."""
    try:
        os.remove(os.path.join(root, "behaviour", RELOAD_FILE))
    except OSError:
        pass
