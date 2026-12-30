"""Game patches (.hodmod): small, guarded changes the Mod Loader writes into the running game's memory.

A .hodmod is a zip:

  hodmod.json   the manifest (below)
  files/...     anything the patch carries, for example a file of the mod author's own for an overlay

Nothing on disk changes except an overlay, which swaps one game-data file while the patch is on: the original is backed
up first and put back when the patch is turned off. The game's exe and runtime files are never changed.

An overlay's file is either carried ("file": one of the mod's files/, which replaces the whole file) or made on the
player's machine ("build": a recipe the loader runs, so the mod holds none of the game's files). Several mods may
change one file: the loader makes it in its mod order, top first, each recipe building on what the mods above it left
(a carried file must come first: it would throw their changes away). Made from the game's own file (expect_sha256),
the result must be the overlay's sha256, byte for byte the file the mod was tested with: the mod is "compatible".
Made on another version, or on another mod's, the result is only checked for structure: "potential".

Manifest, format 1:

  {"format": "hodmod", "format_version": 1, "id": "kebab-id", "version": 1, "title": "...", "summary": "...",
   "author": "...", "online": "same-set" | "local-only" | "safe",
   "needs": ["file-overlay", "table-edit", ...],     (the Mod Loader's functions it uses: CAPABILITIES and FEATURES;
                                                      every part below that needs one must name it here)
   "made_with": {"tool": "make_hodmods.py", "version": "0.0.2-ALPHA"},     (optional: the tool and its version)
   "published": {"github": "owner/repo", "asset": "my-mod.hodmod"},     (optional: where new versions are released, for
               the Mod Loader's Check for updates: a public GitHub repository; asset, the release file's name, needed
               only when a release carries more than one .hodmod. The release's tag is the mod's version: "v3" or "3".
               modloader/modupdates.py)
   "backup": ["saves"], "warning": "...",     (backed up each time it is turned on; shown before it is turned on)
   "touches": [...], "requires": [...], "conflicts": [...],     (requires, conflicts: mod ids, legacy: read only
               without depends / conflicts_with)
   "uuid": "...",     (the mod's identity, what code keys it by; each item_slots and packages entry has one too. A mod
               without it was made before UUIDs and is refused since 2026-12-06. See "identity" below parse_manifest)
   "depends": [{"uuid", "name", "min_version", "max_version", "optional"}], "conflicts_with": [{"uuid", "name"}],
               (other mods, by UUID; max_version: the newest version of that mod it works with; optional: true = only
               the version range is checked when that mod is on, it needn't be)
   "load_after": [{"uuid", "name"}], "load_before": [{"uuid", "name"}],     (where it stands in the Mod Loader's order
               among the mods that are on: after / before those mods, the player's order is the tie-break; a circle
               of them is refused at Install and Start with the mods named)
   "needs_features": ["feature", ...],     (OpenHoD build features, the names in its stamp (src/hod/host.h kFeatures);
               the mod can't be on in a game whose build lacks one, or in any game that isn't an OpenHoD build)
   "loader":{"max_stages": 46, "max_packages": 63, "shared_chapters": true},     (parsed and kept, but the Mod Loader
               uses none of them; it never gives two chapters one number, whatever shared_chapters says)
   "resources": {"sources": [...], "files": [...]},     (needs "resources": files taken from the player's own copy of
               another game, hodlib/resources.py; the resource recipes below are made from them)
   "packages": [{"id": "...", ...}],     (needs "packages": standalone DLC packages, hodlib/modpackage.py; see below)
   "enemy_kit": {"package": "...", "recipes": [{"kind", "params"}], "enemies": {"DLL_xxxxx": {...}}, "shots": {...},
                 "items": [...], "templates": [2, 4]}     (needs "packages": the mod's enemies a level can place and
               their host libraries built on this PC, hodlib/cotmkit.py; docs/HODMOD_REFERENCE_FOR_AI.md 9.0).
               OpenHoD only, without any "slot" ("needs_features": ["enemy-by-module"], and "shots-by-name" with
               behaviour.shots): the names are the mod's own (1-40 letters, digits, - or _), "shots" is a list of them,
               and "{name}" in strings and in the "files" paths is the module's name on the player's PC
   "items": [{"type": 6, "index": 117, "name": {...}}],     (the souls, spells... its packages add, by name, for the
               editor's chest pickers: read by hodlib/items.py, not checked here)
   "options": [{"id": "frames", "label": "...", "choices": [{"value": "new", "label": "..."}], "default": "new"}],
   "builds": [{"name": "dojutsu-release-v2026.10.18", "family": "dojutsu", "sha256": "...", "tested": true}],
   "overlays": [{"id": "...", "file": "files/...", "target": "data/...", "expect_sha256": "...", "sha256": "...",
                 "enabled_if": "frames=new"}],
               (or, instead of "file", "build": {"kind": "opd-append", ...}: see hodlib/opd.py run_recipe; it needs
                sprite-edit, and may target an official DLC's sprite, dlc:NN/data/opd/...; or a table-edit kind {"kind": ..., "params": {...}}: hodlib/recipes.py, RECIPE_TARGETS.
                A target may be a file of an installed official DLC package, "dlc:NN/data/...", made by a table-edit
                recipe and served by the HoD proxy's redirects. "new": true marks a file the game doesn't have, made
                by a table-row or def-clone recipe inside such a package (a new <set>_dlcNN.dat or .def): no expect_sha256,
                and the recipe pins the file it reads instead, from_sha256. Or a resource recipe {"kind": "sotn-shield-spells",
                "params": {}, "output": "P_ARSH00.OPD"} (hodlib/resrecipes.py, capability sotn-convert): made from
                the mod's resources and the game's own files, its kind deciding the target and whether it is new;
                every output of one run must be named by an overlay or a feature's data; a kind's output may be a
                new file inside an official DLC package, dlc:NN/...: sotn-rod-sprite's sprite in the package that holds
                the rod's row)
   "features": [{"id": "nathan-dss", "families": ["harmonyrecomp"], "settings": {...},
                 "data": [{"file": "nathan-dss.dat", "build": {resource recipe}, "sha256": "..."}]}]
               (HoD proxy features; data: files the feature reads beside its settings, FEATURE_DATA)
   "item_slots": [{"id": "refectio", "kind": "glyph", "tested_index": 8, "from": "...", "from_sha256": "...", "row": 0,
              "check": [...], "set": [...], "text": {"en": [name, description]}}],
               (needs "item-slots": items the Mod Loader numbers at each start, hodlib/itemslots.py; anywhere below a
                number may be {"item": "<item uuid>"} (the mod's own) or {"item": "<item uuid>", "name", "kind": ...,
                "tested": n} (another mod's), "as": "index" | "id" | "ref": resolved by check(slots=); a mod without
                a uuid may name them {"item": "<id>"} or {"item": "<mod id>/<id>", ...}; docs/research/ITEM_SLOTS_SPEC.md.
                In a package's make, only def-clone and table-row params may hold them (a character's starting items: tools after
                0.7.3, which an older Mod Loader refuses): check(slots=) gives plan["make_params"], start_package
                puts them in before the package is made, and its content hash makes it again when they change)
   "characters": [{"uuid": "...", "name": "Nathan Graves", "seat": 13, "pin": 12, "package": "nathan",
                   "def": "data/player/player_test12.def"}],
               (needs "packages": the new player characters of the mod's packages, which the Mod Loader seats at the
                game ids 12-15 at each start by their UUIDs, hodlib/charseats.py; seat: the preferred id; pin: built-in
                characters only (charseats.PINS); package and def: the package and its def-clone recipe (a "make"
                path) that make the character's record. A mod with characters has a uuid. In table-edit recipe params
                and feature settings (not behaviour rows or items yet), a number may also be {"character": "<uuid>", "as": "id" | "bit" | "index" | "base"} (+ "plus"
                with "base"; "tested": the seat it was made with, for another mod's), resolved by check(seats=);
                docs/research/CHARACTER_SLOTS_DESIGN.md §3. An item_slots item's "characters": [{"character": ...}]
                ORs their seat bits into its mask at each start: itemslots.seat_bits, HOST_CARDS_RE P1)
   "behaviour": {"api": 1, "scripts": [{"id": "...", "lua" | "wasm": "files/behaviour/...", "compile": "auto" | "never"}],
                 "data": {name: file},
                 "bins": {name: file}, "rows": [{"kind", "index", "default"}], "assets": {...}, "characters": {name: {"character": ...}},
                 "enemies": [...], "shots": [...], "families": [...]}
               (needs "behaviour": scripts for the HoD proxy's behaviour engine, any mod may have them;
                hodlib/behaviourmod.py; the loader adds the option behaviour-debug, the Debug switch. The skill rows
                the mod adds (its item_slots items, its overlays' and packages' item tables) are found by the loader
                and pre-claimed: "rows" lists only rows that work natively or that it can't see. .wasm files pass
                hodlib/wasmcheck.py. A behaviour "characters" entry with "host" seats one of the mod's own characters on a
                built-in character host (spec v0.23 B; host_characters): that character's def is a def-clone
                {"from": {"host": <the same template>}}, and a mod that doesn't come with the tools may then have the
                character (hodmods.Mods.char_seats: a character neither on a host nor with a built-in module is the
                tools' own mods' only))
   "groups": [{"id": "...", "when": "early" | "module:dllCharlotte.dll", "families": ["dojutsu", "harmonyrecomp"],
               "enabled_if": "...", "all_or_nothing": true,
               "writes": [{"id": "...", "target": {...}, "expect": "hex", "write": "hex", "what": "..."}]}]}
               (all_or_nothing, default true: when one write's guard fails none of the group's go in; false lets
                the others in. Groups need "memory-patch" (guest targets) or "code-patch" (host-* targets: the exe's
                or a module library's code; built-in mods only))

An "enabled_if" may also name the state of one of the mod's OPTIONAL resource sources: "res.<source>=ready" or
"res.<source>=absent" (the player gave that dump, or not). An overlay made by a resource recipe whose source is optional
must name it (its outputs differ with and without it: ooe-refectio-art makes Dana's generated art without the ROM,
ooe-arma-custos-art makes nothing), so the overlays that are on always match what the run made: never half on.
An overlay's "enabled_if" may also name an official DLC package: "dlc.<NN>=installed" or "dlc.<NN>=absent" (NN: its
number, two digits), so a mod that changes files of DLC it does not need (a chest of an optional chapter) takes those
overlays only where that DLC is installed. Groups and write values can't name either kind of condition.

A mod with packages ("packages", hodlib/modpackage.py) is standalone content and changes no game file, memory or code,
with one exception (CHARACTER_PACKAGES, user 2026-11-23): a player character is the closest thing to standalone content
that still needs the game's own tables to know it (equipment permissions, drops, chests, a Martial Art) and the HoD
proxy's features (his DSS). A mod one of whose packages carries a player_module (hodlib/playerhost.py), or a host
character's record (a def-clone from a character host template: the same player character on a host built on the
player's PC, whose equipment needs the seat's bit in the game's tables, CHARACTER_HOST_DESIGN.md §12g), may also have
overlays and features, never groups (memory or code writes); and since a player module is native code built on the
player's PC, only the mods that come with the tools may carry one (the Mod Loader's hodmods.Mods.scan).

A write's "write" may instead map option conditions to values ({"frames=new": "...", "frames=slide": "..."}), and
"value_kind": "u32be" lets expect/write be numbers (a big-endian word, as the game's data is). A u32be value may
also be {"overlay": "<recipe overlay id>", "new_anim": n}: the number that recipe's n-th new animation gets in the file
as finally made (a recipe names its own new frames "new:0", "new:1", ..., so it works on any version of the file).
A mod that only changes game files has no groups.

Targets (where a write goes):

  host-rva      {"rva": {"<build name>": "0x..."}}           the exe's code, at a known offset for known builds
  host-func     {"guest_func": "0x82414180", "aob": "b8 98 03 ?? ??", "occurrence": 1, "of": 1, "rva": {...}}
                the n-th of exactly `of` matches of a byte pattern inside the host function that implements that guest
                function (found through the exe's function map), so it still works on a newer build of the same family
  host-aob      {"aob": "...", "occurrence": 1, "of": 1, "offset": 0, "rva": {...}}   a pattern in the exe's code
  guest-module  {"module": "dllCharlotte.dll", "rva": "0x30F8"}   data inside a game module, each time it loads
  host-module-func {"module": "dllCharlotte.dll", "guest_func": "0x831CB278", "aob": "...", "occurrence": 1, "of": 1,
                "offset": 0, "rva": {...}}   the program code of a game module: its host code is in its own native
                library next to the exe (harmonyrecomp_dllCharlotte.dll for dllCharlotte.dll, found through that
                library's function map); written in memory once the library is loaded, never on disk (built-in mods).
                A patch's writes there go in in the order they are listed (list them so that each step on its own is
                harmless); if one fails, the ones already in are put back, last first.

Rules that keep a patch's code changes small and in place: a host write changes at most 4 consecutive bytes (a number or
address in one instruction, or one instruction for another of the same length), except one found through its
function (host-func, host-module-func), which may rewrite up to 64 bytes of instructions but must stay inside that
function (such a write is not atomic: only for code that can't be running while it goes in); every host write
must match its guard; a guest write stays inside a module's data (not its code, not the function table after it);
every target is checked against its "expect" bytes right before it is written, and read back after.

Timing ("when"): "early" writes go in as soon as the game process exists, long before its menus (the loader starts
the game), except host-module-func writes, which go in when the game loads that module's library. An early group whose
code runs once at boot may name "late_if_set": {"guest": "0x8291E35C", "size": 4, "what": "..."}, a guest address the
game sets (from zero) when it has run that code: when it is already set, the group's writes would do nothing, so the
mod is not written and says it came too late. Optional there: "equals": one of the group's write ids (once the game
sets the address it must hold that write's value; the game's own value means the writes came too late),
"then_nonzero": "0x...", an address the game sets right after (still zero 30 s later: that code failed), and "fail":
the message then; "module:<name>" writes go in each time that module is loaded (stage start), once its data shows every
guard (which also waits for the title update's changes to it), and again after it is unloaded and loaded again.
"""
import ctypes
import ctypes.wintypes as wt
import hashlib
import io
import json
import lzma
import os
import re
import shutil
import struct
import sys
import threading
import time
import uuid
import zipfile
import zlib

from . import safejson, ziputil  # (files from other people: bounded reads, depth-checked JSON)
from . import aotcache, behaviourmod, charlayout, charmodules, charseats, gamepaths, identity, item_icons, itemslots, kinds, modpackage, nathan_dss_data, officialdlc, pkgnum, \
    opd, recipes, resources, resrecipes, texture_art, version

FORMAT, FORMAT_VERSION = "hodmod", 1
EXT = ".hodmod"
GUEST_BASE = 0x1_0000_0000          # guest memory in the game process (both runtimes)
GAME_STATE = 0x82933588
LOBBY_SCREEN = GAME_STATE + 0x1013  # 0 title, 2 main menu, 3 Single Player page, 4 in a stage

MAX_ZIP = 64 << 20                  # a patch file
MAX_UNPACKED = 128 << 20
MAX_ENTRIES = 256                  # zip entries (a character's full body: 60+ pages; the sizes guard the rest)
MAX_OVERLAYS = 64                   # game files one mod changes or adds
MAX_WRITE = 64                     # bytes in one write
HOST_SPAN = 4                       # bytes a host-rva / host-aob write may change: one immediate or displacement
FUNC_SPAN = MAX_WRITE               # bytes a host write found by its function may change (a short run of instructions)

# Builds the tools know. A patch may name more in its own "builds" (with their sha256).
KNOWN_BUILDS = {
    "893f48735316ab97e9baa812819a83f67604029da9ca4050c0bf0b73b1afdaca": ("dojutsu-release-v2026.10.18", "dojutsu"),
    "e76bcc931161b1a2c751bb3dbb414f2a06ca1294498ef8f1f025ac4afb6ffd4e": ("harmonyrecomp-v0.3.1-9255d5a", "harmonyrecomp"),
    "40b8b57890e9373a2a24be0860d3f6d0cd783885641f1b9677ae21293e836b6a": ("harmonyrecomp-v0.5.1-f966936", "harmonyrecomp"),
    "e0a7cbaecf0be595fea79a11615dd3c4b35d3e2e166cb1edc8e63c7664cf38da": ("harmonyrecomp-v0.6.0-2d977c2", "harmonyrecomp"),
}
# A known build named "<family>-v<X.Y.Z>-<commit>" was compiled from that release tag's own commit (checked
# 2026-12-12 in HarmonyRecomp: v0.3.1 = 9255d5a, v0.5.1 = f966936, v0.6.0 = 2d977c2), so it is the same game as the
# release's Setup build, which names itself "<family>-v<X.Y.Z>" by its tag (RELEASE_TAG_RE). A mod that lists either
# name fits both (B-loader-release-build-alias). "-no-title-update" and other suffixes stay builds of their own.
KNOWN_RELEASE_RE = re.compile(r"^([a-z]+-v\d{1,3}\.\d{1,3}\.\d{1,3})-[0-9a-f]{7}\Z")


# Mods from before December 2026 name the older PC build by another word (family, families, the names of its builds). It is
# read here, once, and never written: everything behind parse_manifest knows FAMILIES only.
OLD_WORD = "wrexxial"


def neutral(v, key=""):
    """A format 1 manifest's part with OLD_WORD's families and build names as they are called now. Only under the keys that
    hold them (family, families, builds' name, a target's rva): a title or a text is the author's."""
    if isinstance(v, dict):
        return {(neutral_build(k) if key == "rva" else k): neutral(x, k if k != "name" or key == "builds" else "") for k, x in v.items()}
    if isinstance(v, list):
        return [neutral(x, key) for x in v]
    if isinstance(v, str) and key in ("family", "families", "name"):
        return "harmonyrecomp" if v == OLD_WORD else neutral_build(v)
    return v


def neutral_build(name):
    return "harmonyrecomp" + name[len(OLD_WORD):] if isinstance(name, str) and name.startswith(OLD_WORD + "-v") else name


def release_alias(name):
    """The other name of the same release build: "harmonyrecomp-v0.6.0-2d977c2" <-> "harmonyrecomp-v0.6.0" for a KNOWN_BUILDS
    entry compiled from its release tag; None for any other build."""
    for known, _fam in KNOWN_BUILDS.values():
        m = KNOWN_RELEASE_RE.match(known)
        if m and name == known:
            return m.group(1)
        if m and name == m.group(1):
            return known
    return None


def named_build(named, build):
    """The mod's builds entry ({name: entry}) for the game's build, by its own name or its release alias; None."""
    if not build:
        return None
    return named.get(build) or named.get(release_alias(build))


SOUND_HEAP_UUID = "75731f05-3129-53d0-b26a-d0a4a71f6d92"   # (tools/make_hodmods.py UUIDS)
PAD_MESSAGE_BOX_UUID = "0c537d3d-ab34-4451-a16c-3d8ecad5ed33"
# Game mods an OpenHoD build (mod_host_api 2 or later) does in its own source: their uuid -> what the status says. Every
# other mod that writes the game's code is refused there (check). The heap sizes go to copy.txt (enemyproxy.sync_fork_heap).
FORK_BUILT_IN = {
    SOUND_HEAP_UUID: "built into this build: the game sizes its sound and object memory itself from hodmods/copy.txt (no "
                     "code is changed)",
    PAD_MESSAGE_BOX_UUID: "built into this build: the gamepad answers the game's message boxes with no mod",
}


# No memory patching on OpenHoD (user 2026-12-13; OPENHOD_LAUNCHER_SPEC.md §1): a mod whose work the Mod Loader would
# write into an OpenHoD game's memory is refused there, naming the fork row that moves the work into the fork's source.
FORK_ROW_BY_UUID = {
    # (yoko-dive-kick: version 3 is a behaviour mod on both routes and is never refused here (T-recomp-fork-yoko-dive-kick,
    # 2026-12-14); an older copy, version 2's dllYoko code writes, is: it names the version that runs)
    "2d43171f-69b5-4474-abc6-61bbc1a28d85": "T-recomp-fork-yoko-dive-kick, done: version 3 of this mod is a behaviour "
                                            "script and runs on OpenHoD; this copy is older",
}
FORK_ROW_BY_KIND = {"host-module-func": "T-recomp-fork-f5-late-hooks"}   # (writes into a game module's own functions)
FORK_ROW_STAGE = "T-recomp-fork-f5-stage-time"   # (stage_time and survival_arena: the Mod Loader's watcher threads)
FORK_ROW_NONE = "none yet: T-recomp-fork-no-memory-patching lists them"


def _fork_route(exe_path):
    """Whether the game is an OpenHoD build on its own route (enemyproxy.fork_without_proxy: a stamp beside the exe and no
    proxy-on-fork.keep), whatever its mod host API: the Mod Loader writes nothing into its memory."""
    try:
        from . import enemyproxy
        return enemyproxy.fork_without_proxy(game_exe(exe_path) or exe_path)
    except (OSError, ImportError, ValueError):
        return False


def fork_row(patch):
    """The fork row that moves a code-writing mod's work into OpenHoD's source (FORK_ROW_NONE when there is none yet)."""
    if patch.uuid in FORK_ROW_BY_UUID:
        return FORK_ROW_BY_UUID[patch.uuid]
    kinds = {(w.get("target") or {}).get("kind") for g in patch.m["groups"] for w in (g.get("writes") or [])
             if isinstance(w, dict) and isinstance(w.get("target"), dict)}
    rows = sorted({FORK_ROW_BY_KIND[k] for k in kinds if k in FORK_ROW_BY_KIND})
    return ", ".join(rows) if rows and len(rows) == len(kinds) else FORK_ROW_NONE


NO_WRITES = "OpenHoD takes no memory patching"


def _fork_host(exe_path):
    """Whether the game is an OpenHoD build whose mod host takes the work of mods that patched the exe (enemyproxy.fork_host)."""
    try:
        from . import enemyproxy
        return enemyproxy.fork_host(game_exe(exe_path) or exe_path)
    except (OSError, ImportError, ValueError):
        return False


FORK_HEAP_GROW_WHY = "built into this build: the game's sound and object memory grow by themselves (no size to choose)"


def heap_grows_for(exe_path):
    """Whether the game is an OpenHoD build with "heap-grow" (enemyproxy.heap_grows): the sound-heap mod reads as built in."""
    try:
        from . import enemyproxy
        return bool(exe_path) and enemyproxy.heap_grows(game_exe(exe_path) or exe_path)
    except (OSError, ImportError, ValueError):
        return False


# The sound-heap mod's third part, the file table (2048 -> 8192 records, tools/make_hodmods.py file_table_parts), is two
# older code writes: never on OpenHoD, whose table is its own source's (T-recomp-fork-limit-file-table). A build
# whose openhod.json lists this feature makes its table 16384 records at boot (filetable.h); before that it kept 2048. With
# FORK_FILE_TABLE_ANY it also grows while the game runs.
FORK_FILE_TABLE = "file-table-grow"
FORK_FILE_TABLE_ANY = "file-table-any"   # (T-recomp-fork-nolimit-file-table)
FORK_FILE_TABLE_ROW = "T-recomp-fork-limit-file-table"
SOUND_HEAP_FILES_OPTION = "files"


def fork_file_table_grows(exe_path, feature=FORK_FILE_TABLE):
    """Whether the game is an OpenHoD build with the bigger file table ("file-table-grow" in its stamp), or with
    another `feature`."""
    try:
        from . import enemyproxy
        return bool(exe_path) and enemyproxy.fork_has_feature(game_exe(exe_path) or exe_path, feature)
    except (OSError, ImportError, ValueError):
        return False


def fork_file_table_note(exe_path):
    """What the sound-heap mod's status adds on an OpenHoD build about the file table."""
    if fork_file_table_grows(exe_path, FORK_FILE_TABLE_ANY):
        return "; its file table grows by itself too"
    if fork_file_table_grows(exe_path):
        return "; its file table holds 16384 files by itself too"
    return ("; its file table stays the game's 2048 files until OpenHoD's source grows it (fork row %s)"
            % FORK_FILE_TABLE_ROW)


def shown_options(patch, exe_path):
    """The options the Mod Loader shows for a mod: the sound-heap mod on OpenHoD has none on a heap-grow build (built
    in) and no File table choice on any OpenHoD build (two older code writes, never made there)."""
    opts = patch.m["options"]
    if patch.uuid != SOUND_HEAP_UUID or not exe_path or not _fork_host(exe_path):
        return opts
    if heap_grows_for(exe_path):
        return []
    return [o for o in opts if o.get("id") != SOUND_HEAP_FILES_OPTION]


FORK_BEHAVIOUR = "behaviour"   # (openhod.json "features": the fork's src/hod/host.h kFeatures; phase F5)


def _fork_engine(exe_path):
    """For an OpenHoD build that runs the behaviour engine in its own source (a fork host whose stamp lists "behaviour"):
    the set of features its stamp lists (the hub feature ids and engine marks it serves, as hodmods.Mods.hub_ready
    names them). None for any other game: the older PC build, Dojutsu, or an older fork build."""
    try:
        from . import enemyproxy
        exe = game_exe(exe_path) or exe_path
        if not enemyproxy.fork_has_feature(exe, FORK_BEHAVIOUR):
            return None
        return enemyproxy.fork_features(exe)
    except (OSError, ImportError, ValueError):
        return None


FORK_STAGE_TIME = "stage-time"   # (openhod.json "features": the fork sets a chapter's time limit in its stage start)


def _fork_stage_time(exe_path):
    """Whether the game is an OpenHoD build whose stamp lists "stage-time" (the fork's src/hod/stagetime.h): its stage
    start in source takes each stage's limit from HOD_FEATURE_DATA\\kinds\\stage_time.txt, which the Mod Loader writes
    at the start (stagetime.fork_text), so a stage_time block needs no watcher there."""
    try:
        from . import enemyproxy
        return enemyproxy.fork_has_feature(game_exe(exe_path) or exe_path, FORK_STAGE_TIME)
    except (OSError, ImportError, ValueError):
        return False


FORK_SURVIVAL_ARENA = "survival-arena"   # (openhod.json "features": the fork's stage start plays the Survival arena)


def _fork_text_keys(exe_path):
    """Whether the game is an OpenHoD build whose stamp lists "text-keys" (the fork's src/hod/textkeys.h): its text
    lookup answers the rows of HOD_FEATURE_DATA\\kinds\\text_keys.txt, which the Mod Loader writes at the start
    (textkeys.fork_text)."""
    try:
        from . import enemyproxy, textkeys
        return enemyproxy.fork_has_feature(game_exe(exe_path) or exe_path, textkeys.FORK_FEATURE)
    except (OSError, ImportError, ValueError):
        return False


def _fork_survival_arena(exe_path):
    """Whether the game is an OpenHoD build whose stamp lists "survival-arena" (the fork's src/hod/survivalarena.h):
    its stage start in source plays the arena named in HOD_FEATURE_DATA\\kinds\\survival_arena.txt, which the Mod
    Loader writes at the start (survivalarena.fork_text), so a survival_arena block needs no watcher there."""
    try:
        from . import enemyproxy
        return enemyproxy.fork_has_feature(game_exe(exe_path) or exe_path, FORK_SURVIVAL_ARENA)
    except (OSError, ImportError, ValueError):
        return False


FORK_SURVIVAL_CHAPTERS = "survival-chapters"   # (openhod.json "features": Survival's chapter is chosen in the game's own menus)
SURVIVAL_CHAPTERS_WHY = "its Survival arena part does nothing any more: choose the chapter in the game, in Survival (Host Lobby, or Preparations)"


def fork_survival_chapters(exe_path):
    """Whether the game is an OpenHoD build whose stamp lists "survival-chapters" (docs/research/SURVIVAL_CHAPTERS.md): Survival lists
    every installed level with a Survival layout in its own menus, so a survival_arena block does nothing there."""
    try:
        from . import enemyproxy
        return bool(exe_path) and enemyproxy.fork_has_feature(game_exe(exe_path) or exe_path, FORK_SURVIVAL_CHAPTERS)
    except (OSError, ImportError, ValueError):
        return False


FAMILY_MARKERS = gamepaths.FAMILY_MARKERS   # (the strings that tell the two builds apart)
# HarmonyRecomp's setup compiles the game on each player's PC (its exe holds that PC's build folder, so no two players' exes
# have the same hash), and such a build carries its release tag as a plain string: "harmonyrecomp-v0.5.1" names it on every
# PC. A source build says "dev" and has no tag; it is known by its hash only.
RELEASE_TAG_RE = re.compile(rb"\x00(v\d{1,3}\.\d{1,3}\.\d{1,3})\x00")
FAMILIES = tuple(f for f, _ in FAMILY_MARKERS)

# Game modules a patch may write into: guest image base, image size, code start, code size (REX_IMAGE_BASE etc. of
# both runtimes' generated sources; a module can't move: its host code was compiled for these addresses).
MODULES = {   # every playable character's module: (image base, image size, code start, code size), as the recompiled
    # code has them (generated/<module>/harmonyrecomp_pch.h REX_IMAGE_*/REX_CODE_*; each library's function map agrees)
    "dllalucard.dll": (0x83000000, 0x90000, 0x83010000, 0x20244),
    "dllaxearmor.dll": (0x83510000, 0x80000, 0x83520000, 0x1BDD4),
    "dllcharlotte.dll": (0x831B0000, 0x80000, 0x831C0000, 0x1CFD4),
    "dllfuma.dll": (0x83630000, 0x80000, 0x83640000, 0x1BEC4),
    "dlljonathan.dll": (0x83120000, 0x80000, 0x83130000, 0x1E0C4),
    "dlljulius.dll": (0x832D0000, 0x80000, 0x832E0000, 0x1E144),
    "dllmaria.dll": (0x83480000, 0x80000, 0x83490000, 0x1CFC4),
    "dllrichter.dll": (0x83360000, 0x80000, 0x83370000, 0x1E594),
    "dllshanoa.dll": (0x83240000, 0x80000, 0x83250000, 0x1E0C4),
    "dllsimon.dll": (0x835A0000, 0x80000, 0x835B0000, 0x1BED4),
    "dllsoma.dll": (0x83090000, 0x80000, 0x830A0000, 0x1E044),
    "dllyoko.dll": (0x833F0000, 0x80000, 0x83400000, 0x1BFF4),
}

# What the Mod Loader can do for a mod. A .hodmod is only data: it names the functions it needs ("needs") and gives
# their inputs; every function is the loader's own, and the loader decides which ones it allows.
CAPABILITIES = {
    "memory-patch": "changes data inside a game module while the game runs",
    "code-patch": "changes small parts of the game's program code while the game runs (built-in mods only)",
    "stage-time": "sets the time limit a chapter asks for as each of its stages starts, while the game runs (the "
                  "Mod Loader stays open; built-in mods only)",
    "survival-arena": "makes Survival play an installed chapter that is a Survival arena, while the game runs (the "
                      "Mod Loader stays open; built-in mods only)",
    "text-keys": "gives the mod's own text by name (its text_keys block) on OpenHoD builds that serve text keys",
    "collision-shapes": "half and quarter collision blocks in the levels that use them, run by the HoD proxy next to the "
                        "game (built-in mods only)",
    "sotn-convert": "makes the mod's sprites, sounds and data from files taken from your own Symphony of the Night "
                    "disc and your own game files, on your machine (the mod holds none of them)",
    "ooe-convert": "makes the mod's sprites and item icons from files taken from your own Order of Ecclesia ROM (or, where the mod "
                   "allows it, without them) and your own game files, on your machine (the mod holds none of them)",
    "cotm-convert": "makes the mod's sprites, sounds and data from your own Circle of the Moon ROM and your own game "
                    "files, on your machine (the mod holds none of them)",
    "dos-convert": "makes the mod's sprites, icons and sounds from files taken from your own Dawn of Sorrow ROM and your own "
                   "game files, on your machine (the mod holds none of them)",
    "por-convert": "makes the mod's sprites, icons and sounds from files taken from your own Portrait of Ruin ROM and your "
                   "own game files, on your machine (the mod holds none of them)",
    "hodis-convert": "makes the mod's sprites, icons and sounds from your own Harmony of Dissonance ROM and your own "
                     "game files, on your machine (the mod holds none of them)",
    "aos-convert": "makes the mod's sprites, icons and sounds from your own Aria of Sorrow ROM and your own game "
                   "files, on your machine (the mod holds none of them)",
    "pc98-convert": "makes the mod's sprites and sounds from files taken from your own Rusty (PC-98) hard-disk image "
                    "and your own game files, on your machine (the mod holds none of them)",
    "rks-convert": "makes the mod's sprites, icons and sounds from files taken from your own installed "
                   "Rosenkreuzstilette or Rosenkreuzstilette Freudenstachel (Steam) and your own game files, on your "
                   "machine (the mod holds none of them; nothing in that game's folder is changed)",
    "csplus-convert": "makes the mod's sprites, icons and sounds from files taken from your own installed Cave Story+ "
                      "(Steam) and your own game files, on your machine (the mod holds none of them; nothing in that "
                      "game's folder is changed)",
    "lamulana-convert": "makes the mod's sprites, icons and sounds from files taken from your own installed La-Mulana "
                        "(Steam) and your own game files, on your machine (the mod holds none of them; nothing in "
                        "that game's folder is changed)",
    "inti-convert": "makes the mod's sprites and icons from files taken from your own installed Bloodstained: Curse "
                    "of the Moon or Curse of the Moon 2, Grim Guardians: Demon Purge or Gal Guardians: Servants of "
                    "the Dark (Steam) and your own game files, on your machine (the mod holds "
                    "none of them; nothing in that game's folder is changed)",
    "oos-convert": "makes the mod's sprites, icons and sounds from files taken from your own Castlevania: Order of "
                   "Shadows (J2ME phone game) .jar and your own game files, on your machine (the mod holds none of "
                   "them; the .jar is only read)",
    "pcgame-convert": "makes the mod's sprites, icons and sounds from files taken from your own installed Touhou Luna "
                      "Nights or Gestalt: Steam & Cinder (Steam) and your own game files, on your machine (the mod "
                      "holds none of them; nothing in that game's folder is changed)",
    "cv1-convert": "makes the mod's sprites and icons from your own Castlevania (NES) ROM and your own game files, on "
                   "your machine (the mod holds none of them)",
    "cv2-convert": "makes the mod's sprites and icons from your own Castlevania II: Simon's Quest (NES) ROM and your "
                   "own game files, on your machine (the mod holds none of them)",
    "cv3-convert": "makes the mod's sprites and icons from your own Castlevania III: Dracula's Curse (NES) ROM and your "
                   "own game files, on your machine (the mod holds none of them)",
    "nathan-dss": "Nathan's Dual Set-up System (his cards' attacks, summons and menus), run by the HoD proxy next to "
                  "the game (built-in mods only)",
    "card-icon": "the card icon on the equipment screen's Enchanted row for characters whose Enchanted slot holds "
                 "cards, run by the HoD proxy next to the game (built-in mods only)",
    "hidden-warp": "warp mirrors that work but are not drawn, in the levels that hide them, run by the HoD proxy next "
                   "to the game (built-in mods only)",
    "pad-message-box": "the gamepad answers the runtime's message boxes (A the first button, B the last), run by the "
                       "HoD proxy next to the game (built-in mods only)",
    "file-overlay": "swaps a game-data file while the mod is on (the original is kept and put back)",
    "sprite-edit": "makes the mod's version of a game sprite file from your own copy (adds frames, hitboxes and "
                   "animations)",
    "resources": "takes files the mod needs out of your own copy of another game (a disc or ROM you choose), into "
                 "the mod's own folder; the mod holds none of them",
    "table-edit": "makes the mod's version of a game table or stage file from your own copy (chest items, a record's "
                  "field)",
    "packages": "installs the mod's own content packages (new items, text, sprites) the way chapters are installed, "
                "under package numbers the Mod Loader picks",
    "behaviour": "runs the mod's scripts (Lua or WebAssembly) in the HoD proxy's behaviour engine, where they can use "
                 "only its API (needs a HoD proxy with the behaviour engine)",
    "item-slots": "adds items (glyphs, spells, souls, weapons, armour and more) by name: the Mod Loader gives each one a "
                  "free number at every start and makes their tables and text (hodlib/itemslots.py)",
    charlayout.CAPABILITY: "gives characters more skill sets, slot groups or weapon category pages "
                           "(\"character_layout\"; OpenHoD only, hodlib/charlayout.py)",
}
# Features: things the HoD proxy does for a mod while the game runs, switched on for one start by the Mod Loader
# (the environment variable, set when it starts the game) instead of bytes the mod writes. Capability -> variable.
# A mod names them in "features": [{"id": capability, "families": [...]}] (built-in mods only, like code-patch).
FEATURES = {"collision-shapes": "HOD_COLLSHAPES", "nathan-dss": "HOD_FEATURES",
            "card-icon": "HOD_FEATURES", "hidden-warp": "HOD_FEATURES", "behaviour": "HOD_BEHAVIOUR",
            "kinds": "HOD_KINDS", "gimmick-tags": "HOD_FEATURES", "menu-icons": "HOD_FEATURES",
            "boss-rules": "HOD_FEATURES", "enemy-grab": "HOD_FEATURES", "enemy-paths": "HOD_FEATURES", "pad-message-box": "HOD_FEATURES",
            "wide-maps": "HOD_FEATURES", "boss-rooms": "HOD_FEATURES"}
# (wide-maps: online positions past 6553.6 px on levels over 409 cells, B-online-wide-map-host-points: named by the
# loader for every start Enhanced Level Editor Features is on in, modloader._kinds_tables; it does nothing on a stage up
# to 409 cells, so it needs no rows)
# (boss-rules: the engine kind boss_rules, hodlib/bossrules.py: named by the loader when an installed chapter has boss
# tags or required enemies; its rows come from the chapters, not from a mod; enemy-paths the same for the engine kind
# enemy_paths, hodlib/enemypaths.py: patrol paths of placed enemies)
# (kinds, gimmick-tags, menu-icons: engine kinds, spec v0.28, hodlib/kinds.py. "kinds" is added for a behaviour block
# with collision_shapes / gimmick_tags / menu_icons (HOD_KINDS=1 only keeps the proxy next to the game; it reads
# HOD_FEATURE_DATA\kinds\ whatever the variable); the hub rows gimmick-tags / menu-icons are named by the loader when
# the start's merged table has rows. No .hodmod names any of them. collision-shapes / hidden-warp stay for the legacy
# path only: a manifest naming them runs as kinds on a proxy with kinds.PROXY_MARK, for one release.)
ENGINE_FEATURES = frozenset({"behaviour", "kinds", "gimmick-tags", "menu-icons", "boss-rules", "enemy-grab", "enemy-paths",
                             "wide-maps", "boss-rooms"})
KINDS_VAR = "HOD_KINDS"
# Features a mod still runs without (a HoD proxy that lacks one, e.g. a proxy older than the mod): the mod's other
# features run; a chapter that needs the missing one names it (needs_hodmods) and its start is refused as before.
OPTIONAL_FEATURES = frozenset({"hidden-warp"})
# The HoD proxy's feature hub (release builds from 0.5.0-SUPERALPHA, and dev builds: tools/hodproxy/hub.h) runs the
# features listed in HOD_FEATURES, each reading its settings from HOD_FEATURE_DATA\<id>\<id>.txt, which the Mod Loader writes from the mod's "settings".
HUB_VAR = "HOD_FEATURES"
HUB_DATA_VAR = "HOD_FEATURE_DATA"
# The behaviour engine (dev builds of the HoD proxy, hodlib/behaviourmod.py): a mod's "behaviour" block, never named
# in "features"; HOD_BEHAVIOUR lists this start's behaviour mods, which read their files from
# HOD_FEATURE_DATA\behaviour\<mod id>\
BEHAVIOUR_VAR = FEATURES["behaviour"]


def proxy_checked(fid):
    """Whether feature fid runs only on a HoD proxy that has it (the hub's features, the behaviour engine)."""
    return FEATURES.get(fid) in (HUB_VAR, BEHAVIOUR_VAR, KINDS_VAR)
# Each hub feature's settings: key -> (lowest, highest, whole numbers only, required). As the proxy reads them
# (tools/hodproxy/glyphs.h); a mod gives them in its feature entry, "settings": {key: number}.
HUB_SETTINGS = {}   # (feature id -> its settings; the compiled glyph, Shield Rod and familiar features are retired: K7)
# (settings that name a range: the second is never below the first)
PAIRED_SETTINGS = {}
# (the HoD proxy's own values for paired settings a mod leaves out: tools/hodproxy/glyphs.h, Dana's; one of a pair given
# alone is checked against the proxy's value of the other, as _glyph_layouts checks the art against the proxy's layout)
PAIRED_DEFAULTS = {}
# Data files a hub feature reads next to its settings (HOD_FEATURE_DATA\<id>\<file>), made by a resource recipe
# (hodlib/resrecipes.py) and named in the mod's feature entry: "data": [{"file", "build": {kind, params, output},
# "sha256"}]. The Mod Loader writes them for the start that runs the feature.
FEATURE_DATA = {"nathan-dss": ("nathan-dss.dat",)}
# Settings the Mod Loader works out itself instead of taking them from the mod: feature id -> keys. nathan-dss's
# pair_text_first names the text bank of Nathan's package, whose number the loader picks (nathan_dss_computed);
# card-icon's frames are where card-icon-art appended the icon (its "values" output, plan["feature_values"]).
COMPUTED_SETTINGS = {"nathan-dss": ("pair_text_first",), "card-icon": ("card_frame", "card_dim_frame")}
# (nathan-dss.txt's keys: nathan_dss_data.SETTINGS, every one optional for a mod, Dana's value for any left out)
HUB_SETTINGS["nathan-dss"] = {k: (lo, hi, whole, False) for k, _dana, lo, hi, whole, _req, _what, _where in
                              nathan_dss_data.SETTINGS if k not in COMPUTED_SETTINGS["nathan-dss"]}
# (card-icon: each mod names its card character, 2 Alucard (Familiars) or 12 Nathan, or a list of them (a mod with
# two card characters: Nathan and Nathan on a host, HOST_CARDS_RE P4); the loader merges the mods' into character_1 ..
# character_5: merge_settings)
HUB_SETTINGS["card-icon"] = {"character": (2, 31, True, True)}
LIST_SETTINGS = {"card-icon": {"character"}}   # (settings that may also be a list of 1 to CARD_ICON_MAX such numbers)
# Features several mods may name with settings of their own, merged into one file (merge_settings) instead of refused.
SHARED_FEATURES = ("card-icon",)


# Behaviour data files the Mod Loader works out at each start without any feature ({"computed": id} in behaviour.data):
# "package-text" -> {"package": n, "text_bank": the text-id bank byte of package n, << 24} for the mod's one package
# (chapterpack.wide_bank: its text banks' ids are text_bank | group << 16 | index).
# "music-zones" -> {"stages": {stage name: [zone, ...]}}: the installed chapters' music zones (hodlib/musiczones.py),
# for Enhanced Level Editor Features' music-zones script (until 2026-12-06 the Music zones game mod).
# "options" -> {option id: chosen value}: the mod's own options as the player chose them (any behaviour mod; the
# per-mod Debug switch left out), e.g. the Hitbox overlay's keys.
# "mod-voices" -> {"tags": [tag, ...]}: the voice-name tags (hod.voice_language's) of the sound banks the mods of this
# start with characters bring ("VX_K1A2B3C4D.xsb" -> "K1A2B3C4D"), for the Voice language mod.
BEHAVIOUR_COMPUTED = ("package-text", "music-zones", "options", "mod-voices")
# Beside the choices "options" has one entry of the loader's own (no option id starts with "_"): where the game runs,
# "windows" | "android" | "linux" | "macos". Off Windows each number the script engine reads from the game costs a question to
# the system (some 14 a map cell): the Hitbox overlay reads in pieces there. For how a mod reads and draws only, never
# for what happens in the game: it differs between the PCs of a room.
OPTIONS_SYSTEM = "_system"


def system_name(platform=None):
    """OPTIONS_SYSTEM's value (platform: sys.platform; the app's Python says android)."""
    p = platform or sys.platform
    return {"win32": "windows", "darwin": "macos"}.get(p, p)


def package_text_computed(package):
    """"package-text"'s data for a mod whose one package is installed as number `package` (above 63 only on
    a game with "wide-text-banks": chapterpack.top_package)."""
    from . import chapterpack
    if isinstance(package, bool) or not isinstance(package, int) or not 0 <= package <= chapterpack.TEXT_PACKAGES:
        raise PatchError("package-text: package must be a whole number in 0..%d, not %r" % (chapterpack.TEXT_PACKAGES, package))
    return {"package": package, "text_bank": chapterpack.wide_bank(package)}


def nathan_dss_computed(package):
    """nathan-dss's computed settings for Nathan's package installed as number `package`: {"pair_text_first": its
    text bank's id of pair (Mercury, Salamander)'s description} (nathan_dss_data.pair_text_first)."""
    try:
        return {"pair_text_first": nathan_dss_data.pair_text_first(package)}
    except nathan_dss_data.NathanDssError as e:
        raise PatchError("nathan-dss: %s" % e) from None


def merge_settings(fid, all_settings):
    """One settings dict for a SHARED_FEATURES feature from the settings of every mod that names it (in the loader's
    order). card-icon: {"character_1", "character_2", ...} from the mods' "character" values (a number or a list;
    each once; at most
    CARD_ICON_MAX, the HoD proxy's character_1 .. character_5: Alucard and the four character seats). character_1 and
    character_2 are always written (0: none), the others only when used (a proxy before S5 knows those two only)."""
    if fid != "card-icon":
        raise PatchError("feature %s: one mod's settings only" % fid)
    chars = []
    for s in all_settings:
        c = (s or {}).get("character")
        for x in c if isinstance(c, list) else [] if c is None else [c]:
            if x not in chars:
                chars.append(x)
    if len(chars) > CARD_ICON_MAX:
        raise PatchError("feature card-icon: the HoD proxy shows the card icon for %d characters at most (%s)" % (
            CARD_ICON_MAX, ", ".join(map(str, chars))))
    chars += [0] * (2 - len(chars))
    return {"character_%d" % (i + 1): c for i, c in enumerate(chars)}


CARD_ICON_MAX = 5   # (hodproxy cardicon.h: character_1 .. character_5)


def hub_settings(fid, s):
    """A hub feature's settings checked -> {key: int or float}; PatchError names what is wrong."""
    spec = HUB_SETTINGS.get(fid)
    if spec is None:
        if s is not None:
            raise PatchError("feature %s: takes no settings" % fid)
        return None
    if not isinstance(s, dict):
        raise PatchError("feature %s: settings {key: number} needed (%s)" % (fid, ", ".join(spec)))
    out = {}
    for k, v in s.items():
        if k not in spec:
            raise PatchError("feature %s: unknown setting %r (known: %s)" % (fid, k, ", ".join(spec)))
        lo, hi, whole, _req = spec[k]
        listed = isinstance(v, list) and k in LIST_SETTINGS.get(fid, ())
        if listed and not 1 <= len(v) <= CARD_ICON_MAX:
            raise PatchError("feature %s: %s is a number or a list of 1 to %d" % (fid, k, CARD_ICON_MAX))
        for x in v if listed else [v]:
            if isinstance(x, bool) or not isinstance(x, (int, float)) or x != x or not lo <= x <= hi or \
                    (whole and x != int(x)):
                raise PatchError("feature %s: %s must be a %s from %s to %s%s" % (
                    fid, k, "whole number" if whole else "number", lo, hi,
                    " (or a list of them)" if k in LIST_SETTINGS.get(fid, ()) else ""))
        out[k] = [int(x) if whole else float(x) for x in v] if listed else int(v) if whole else float(v)
    missing = [k for k, (_lo, _hi, _w, req) in spec.items() if req and k not in out]
    if missing:
        raise PatchError("feature %s: settings %s missing" % (fid, ", ".join(missing)))
    defaults = PAIRED_DEFAULTS.get(fid, {})
    for lo_key, hi_key in PAIRED_SETTINGS.get(fid, ()):   # (a range's top below its bottom: the proxy refuses it)
        if lo_key not in out and hi_key not in out:
            continue
        lo_v, hi_v = out.get(lo_key, defaults.get(lo_key)), out.get(hi_key, defaults.get(hi_key))
        if lo_v is not None and hi_v is not None and hi_v < lo_v:
            raise PatchError("feature %s: %s must be at least %s%s" % (
                fid, hi_key, lo_key, "" if lo_key in out and hi_key in out else
                " (the HoD proxy's own %s is %g when it is left out)" % (
                    lo_key if lo_key not in out else hi_key, lo_v if lo_key not in out else hi_v)))
    return out


def _feature_data(f, needs):
    """A feature entry's "data" checked: [{"file", "build": {kind, params, output}, "sha256"}] (FEATURE_DATA)."""
    ds = f.get("data")
    allowed = FEATURE_DATA.get(f["id"], ())
    if ds is None:
        if allowed:   # (the proxy's feature would start without the file it reads: never half on)
            raise PatchError("feature %s: data names the files it reads (%s)" % (f["id"], ", ".join(allowed)))
        return None
    if not allowed or not isinstance(ds, list) or not 1 <= len(ds) <= len(allowed):
        raise PatchError("feature %s: %s" % (f["id"], "data is a list of {file, build, sha256} (%s)" % ", ".join(allowed)
                                             if allowed else "reads no data files"))
    out = []
    for d in ds:
        if not isinstance(d, dict) or set(d) != {"file", "build", "sha256"} or d.get("file") not in allowed or \
                any(x["file"] == d["file"] for x in out):
            raise PatchError("feature %s: data entries are {file: one of %s, build, sha256}, each file once" % (
                f["id"], ", ".join(allowed)))
        what = "feature %s data %s" % (f["id"], d["file"])
        b = d["build"]
        if not isinstance(b, dict) or b.get("kind") not in RESOURCE_RECIPES:
            raise PatchError("%s: build is a resource recipe (%s)" % (what, ", ".join(RESOURCE_RECIPES)))
        if RECIPES[b["kind"]] not in needs:
            raise PatchError("%s: uses %s without naming it in needs" % (what, RECIPES[b["kind"]]))
        b = _resource_build(b, what)
        if resrecipes.output(b["kind"], b["params"], b["output"]) != ("feature", f["id"]) or b["output"] != d["file"]:
            raise PatchError("%s: %s's output %s is not this feature's %s" % (what, b["kind"], b["output"], d["file"]))
        sha = str(d.get("sha256", "")).lower()
        if not SHA_RE.match(sha):
            raise PatchError("%s: sha256 is 64 hex digits" % what)
        out.append({"file": d["file"], "build": b, "sha256": sha})
    missing = [x for x in allowed if not any(d["file"] == x for d in out)]
    if missing:
        raise PatchError("feature %s: data names every file it reads (%s missing)" % (f["id"], ", ".join(missing)))
    return out


def _plain_number(v):
    """A number as plain decimals (at most 6 places, never an exponent): what the proxy's number reader takes."""
    s = ("%.6f" % float(v)).rstrip("0")
    return s + "0" if s.endswith(".") else s


def hub_settings_text(fid, settings, computed=None):
    """The settings file the proxy reads (UTF-8, one "key value" per line). computed: the settings the loader works
    out itself (COMPUTED_SETTINGS: nathan-dss's pair_text_first from nathan_dss_computed(package), card-icon's frames
    from the check's plan["feature_values"]), required for those features; for card-icon, settings is
    merge_settings()'s."""
    want = COMPUTED_SETTINGS.get(fid, ())
    computed = dict(computed or {})
    if set(computed) != set(want):
        raise PatchError("feature %s: the Mod Loader's own settings for it are %s" % (fid, ", ".join(want) or "none"))
    if fid == "nathan-dss":   # (nathan_dss_data writes it: Dana's value for every key the mod leaves out)
        try:
            return nathan_dss_data.settings_text(computed["pair_text_first"], **settings)
        except nathan_dss_data.NathanDssError as e:
            raise PatchError("feature nathan-dss: %s" % e) from None
    lines = ["# %s: written by the Mod Loader for this start" % fid]
    for k, v in [(k, computed[k]) for k in want] + list(settings.items()):
        lines.append("%s %s" % (k, v if isinstance(v, int) else _plain_number(v)))
    return "\n".join(lines) + "\n"
# Ways the loader can make an overlay's file from the player's own game file: recipe kind -> the capability it is.
RECIPES = {"opd-append": "sprite-edit", "chest-items": "table-edit", "def-field": "table-edit",
           "table-row": "table-edit", "text-add": "table-edit", "enemy-drops": "table-edit",
           "table-bits": "table-edit", "def-clone": "table-edit", "font-glyphs": "table-edit"}
# Resource recipes (hodlib/resrecipes.py): files made from the mod's resources (its "resources" block: files from the
# player's own disc) and the game's own files. {"kind", "params", "output"}: one run of the kind per check makes all its
# outputs, and each overlay (or feature data file) takes one by name; the kind decides where each output goes (its
# target, and whether it is a new file), so a target is never the mod's choice.
RESOURCE_RECIPES = tuple(resrecipes.KINDS)
RECIPES.update(resrecipes.CAPABILITY)
# (the generic kinds, whose capability is their params': "rom-convert" only lists them among the kinds, never a
# capability a mod names; recipe_capability gives the real one)
RECIPES.update({k: "rom-convert" for k in resrecipes.GENERIC_KINDS})


def recipe_capability(kind, params):
    """The capability a recipe of this kind and (parsed) params needs: RECIPES[kind], or for a resource recipe
    resrecipes.capability (rom-sprite's is its ROM's). params may be None: a recipe without params (opd-append's
    build is {kind, ...} with no params key: charlotte-jump-kick)."""
    return resrecipes.capability(kind, params) if kind in resrecipes.KINDS else RECIPES[kind]
# (which game files each table-edit kind may make; a file name's package number, when it has one, must be the dlc:
# target's: table-row makes a new <set>_dlcNN.dat inside official DLC package NN, text-add appends to its textresNN)
RECIPE_TARGETS = {"chest-items": re.compile(r"^(dlc:\d\d/)?data/stage/stage\d\d_\d\d_set(_hard)?\.dat\Z"),
                  "def-field": re.compile(r"^data/player/[a-z0-9_]+\.def\Z"),
                  "table-row": re.compile(r"^dlc:(?P<pkg>\d\d)/data/item/[a-z0-9]+set_dlc(?P=pkg)\.dat\Z"),
                  "text-add": re.compile(r"^(?:data/text/textres|dlc:(?P<pkg>\d\d)/data/text/textres(?P=pkg))"
                                         r"_(?:de|en|es|fr|it|ja)\.txrc\Z"),
                  "enemy-drops": re.compile(r"^(?:data/enemy/enemyparam|dlc:(?P<pkg>\d\d)/data/enemy/enemyparam(?P=pkg))"
                                            r"\.dat\Z"),
                  "table-bits": re.compile(r"^(?:data/player/[a-z0-9]+set|dlc:(?P<pkg>\d\d)/data/item/[a-z0-9]+set_dlc"
                                           r"(?P=pkg))\.dat\Z"),
                  "def-clone": re.compile(r"^dlc:\d\d/data/player/[a-z0-9_]+\.def\Z"),
                  "font-glyphs": re.compile(r"^data/arc/font\.arc\Z")}
# (table-row "mode": "append" changes a table the game has: a base one, or an official DLC's own)
TABLE_APPEND_TARGET = RECIPE_TARGETS["table-bits"]
RECIPE_TARGET_TEXT = {"chest-items": "data/stage/stageNN_NN_set[_hard].dat (or dlc:NN/data/stage/...)",
                      "def-field": "data/player/<name>.def",
                      "table-row": "dlc:NN/data/item/<set>_dlcNN.dat (NN: that package's number)",
                      "text-add": "data/text/textres_<lang>.txrc (or dlc:NN/data/text/textresNN_<lang>.txrc)",
                      "enemy-drops": "data/enemy/enemyparam.dat (or dlc:NN/data/enemy/enemyparamNN.dat)",
                      "table-bits": "data/player/<set>.dat (or dlc:NN/data/item/<set>_dlcNN.dat)",
                      "def-clone": "dlc:NN/data/player/<name>.def",
                      "font-glyphs": "data/arc/font.arc"}
TABLE_APPEND_TEXT = "data/player/<set>.dat (or dlc:NN/data/item/<set>_dlcNN.dat) in append mode"
# Recipe kinds that make a file the game doesn't have ("new": true on the overlay): it is served beside the game's
# files (a dlc: target inside that installed package, through the HoD proxy's content: rows) and has no game copy
# to check, so the recipe pins the game files it reads instead (table-row and def-clone from_sha256). Whether one
# recipe does is recipes.makes_new (table-row in append mode changes its target instead).
NEW_RECIPES = recipes.MAKES_NEW
# What the loader backs up when a mod is turned on (its "backup"): the game's saves, every profile's save folder.
BACKUPS = {"saves": "the game's saves (every profile)"}
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}\Z")
OPT_RE = re.compile(r"^[a-z0-9_-]{1,20}\Z")
HEX_RE = re.compile(r"^(?:[0-9a-fA-F]{2})+\Z")
AOB_RE = re.compile(r"^(?:[0-9a-fA-F]{2}|\?\?)+\Z")
SHA_RE = re.compile(r"^[0-9a-f]{64}\Z")
TARGET_RE = re.compile(r"^data/[A-Za-z0-9_\-./]{1,200}\Z")
# A file inside an installed official DLC package, by its package number: dlc:NN/data/... (only through the HoD proxy's
# redirects, which serve it from the Mod Loader's folder: the DLC's own copy is never changed)
DLC_TARGET_RE = re.compile(r"^dlc:(\d\d)/(data/[A-Za-z0-9_\-./]{1,200})\Z", re.I)


def split_dlc(target):
    """(official package number, path in the package) for a dlc: target, else None."""
    m = DLC_TARGET_RE.match(target or "")
    return (int(m.group(1)), m.group(2).lower()) if m else None


# (an official DLC package's game module, read only: the template a resource recipe clones, the CotM enemies' modules
# from DLC 02 and 04, hodlib/moduleclone.py. Never an overlay target: split_dlc names data/ files only)
DLC_MODULE_RE = re.compile(r"^dlc:(\d\d)/(dll/(?:enemy|shot)/[A-Za-z0-9_]{1,40}\.dll)\Z", re.I)


def split_dlc_module(target):
    """(official package number, path in the package) for a dlc:NN/dll/(enemy|shot)/<module>.dll read, else None."""
    m = DLC_MODULE_RE.match(target or "")
    return (int(m.group(1)), m.group(2).lower()) if m else None
COND_RE = re.compile(r"^[a-z0-9_-]{1,20}=[A-Za-z0-9_\-. ]{1,40}\Z")
RES_COND_RE = re.compile(r"^res\.[a-z0-9][a-z0-9-]{0,19}=(ready|absent)\Z")   # (an optional resource source's state)
DLC_COND_RE = re.compile(r"^dlc\.(\d\d)=(installed|absent)\Z")   # (an official DLC package installed, or not)
# Mods whose packages may come with overlays and features: one of their packages carries a player module (a player
# character, standalone content that needs the game's tables and the HoD proxy; the module docstring)
CHARACTER_PACKAGES = "player_module"


def exe_game_data(exe):
    """The game data folder an older build reads (as its FindGameDataRoot: game_data_root in the harmonyrecomp.toml
    next to it, else assets next to the exe, else three folders up), whichever holds default.xex; None if none does."""
    if not exe:
        return None
    here = os.path.dirname(os.path.abspath(exe))
    tries = []
    try:
        import tomllib
        with open(os.path.join(here, "harmonyrecomp.toml"), "rb") as f:
            v = gamepaths.config_lookup(tomllib.load(f), "game_data_root")   # (v0.14: [title] game_root)
        if isinstance(v, str) and v:
            tries.append(v if os.path.isabs(v) else os.path.join(here, v))
    except (OSError, ValueError, ImportError):
        pass
    tries += [os.path.join(here, "assets"), os.path.normpath(os.path.join(here, "..", "..", "..", "assets"))]
    return next((d for d in tries if os.path.isfile(os.path.join(d, "default.xex"))), None)


def _family_names(families):
    return " and ".join(sorted({"harmonyrecomp": "the older PC build", "dojutsu": "Dojutsu's build"}.get(f, f) for f in set(families)))


class PatchError(ValueError):
    """A patch file that is damaged or asks for something a patch may not do."""


# ================================================================ reading a patch

def _num(v, what, lo=0, hi=0xFFFFFFFF):
    if isinstance(v, str) and re.fullmatch(r"0x[0-9a-fA-F]{1,8}", v):
        v = int(v, 16)
    if not isinstance(v, int) or isinstance(v, bool) or not lo <= v <= hi:
        raise PatchError("%s: not a number from %d to %d" % (what, lo, hi))
    return v


def _str(v, what, most):
    if not isinstance(v, str) or len(v) > most or any(ord(c) < 32 for c in v):
        raise PatchError("%s: text of at most %d characters" % (what, most))
    if any(0xD800 <= ord(c) < 0xE000 for c in v):   # (half an emoji: no file could be written with it)
        raise PatchError("%s: it has half of a character (an emoji cut in two)" % what)
    return v


def _hexbytes(v, what, value_kind=None):
    if value_kind == "u32be":
        return struct.pack(">I", _num(v, what))
    if not isinstance(v, str) or not HEX_RE.match(v.replace(" ", "")):
        raise PatchError("%s: hex bytes" % what)
    b = bytes.fromhex(v.replace(" ", ""))
    if not 1 <= len(b) <= MAX_WRITE:
        raise PatchError("%s: 1 to %d bytes" % (what, MAX_WRITE))
    return b


def _aob(v, what):
    v = v.replace(" ", "") if isinstance(v, str) else v
    if not isinstance(v, str) or not AOB_RE.match(v) or not 4 <= len(v) // 2 <= 64:
        raise PatchError("%s: a byte pattern of 4 to 64 bytes (hex, ?? for any byte)" % what)
    return [None if v[i:i + 2] == "??" else int(v[i:i + 2], 16) for i in range(0, len(v), 2)]


def _conds(v, what):
    """"opt=value" or "a=b,c=d" (all must hold) -> [(opt, value)]."""
    if v is None:
        return []
    parts = _str(v, what, 200).split(",")
    if not all(COND_RE.match(p.strip()) or RES_COND_RE.match(p.strip()) or DLC_COND_RE.match(p.strip())
               for p in parts):
        raise PatchError("%s: conditions look like option=value (or res.<source>=ready|absent, or "
                         "dlc.<NN>=installed|absent)" % what)
    out = [tuple(p.strip().split("=", 1)) for p in parts]
    for k, _v in out:
        if k.startswith("dlc.") and int(k[4:]) not in gamepaths.OFFICIAL_NAMES:
            raise PatchError("%s: %s is not an official DLC package's number" % (what, k[4:]))
    return out


def _group_conds(v, what):
    """A group's conditions: options only (a group's writes don't wait for the mod's files from other games)."""
    out = _conds(v, what)
    if any(k.startswith("res.") for k, _v in out):
        raise PatchError("%s: names a resource source; only overlays may" % what)
    if any(k.startswith("dlc.") for k, _v in out):
        raise PatchError("%s: names an official DLC package; only overlays may" % what)
    return out


def dlc_values(patch, stack):
    """{"dlc.<NN>": "installed" | "absent"} for each official DLC package the patch's overlays name in enabled_if, as
    the stack's content folder holds them (a package two folders claim counts as installed: its overlays then say
    what is wrong)."""
    out = {}
    for o in patch.m["overlays"]:
        for k, _v in o["if"]:
            if k.startswith("dlc.") and k not in out:
                n = int(k[4:])
                out[k] = "installed" if stack is not None and (stack.dlc_folder(n) or stack.dlc_claimed(n)) else "absent"
    return out


def package_dlc(patch):
    """The official DLC packages the patch's packages are made from (a make recipe's dlc:NN source): {NN}."""
    out = set()
    for s in patch.m.get("packages") or []:
        for r in s.get("make", {}).values():
            if r["kind"] in modpackage.MAKE_KINDS:
                for src, _sha in recipes.sources(r["kind"], r["params"]):
                    d = split_dlc(src)
                    if d:
                        out.add(d[0])
            for n in resrecipes.host_parts_of(r["kind"], r["params"]):   # (a body or voices copied from a DLC's character)
                out.add(behaviourmod.host_template(n)["module"]["package"])
    return out - {0, None}


def _write_conds(v, what, block):
    """A write value map's conditions: options only, as a group's (only overlays may depend on an optional resource
    source); a res.<source> key is refused, saying too when it is not one of the mod's optional sources."""
    out = _conds(v, what)
    for k, _v in out:
        if k.startswith("dlc."):
            raise PatchError("%s: names an official DLC package (%s); only overlays may" % (what, k))
        if k.startswith("res."):
            known = bool(block and _optional_source(block, k[4:]))
            raise PatchError("%s: names a resource source (%s%s); only overlays may" % (
                what, k, "" if known else ", which is not one of the mod's optional resource sources either"))
    return out


def menu_icon_value_ids(m):
    """The values ids ("card-icon") a parsed manifest's behaviour menu_icons frames name (kinds.frame_refs)."""
    return set(kinds.frame_refs(((m.get("behaviour") or {}).get("kinds") or {}).get("menu_icons")))


def _menu_icon_refs(p):
    """A mod's menu_icons frames named by a recipe value ("<values id>/<key>") are values of a recipe it has: the values
    id and key are COMPUTED_SETTINGS' and one of the mod's resource recipes gives that id's values (audit A9)."""
    refs = menu_icon_value_ids(p)
    if not refs:
        return
    builds = [o["build"] for o in p["overlays"] if o["build"]]   # (the overlays' runs: the ones _overlays makes at a check)
    have = {fid for b in builds if b["kind"] in resrecipes.KINDS for fid in resrecipes.VALUES_FILES.get(b["kind"], {})}
    got = kinds.frame_refs(p["behaviour"]["kinds"]["menu_icons"])
    for fid, keys in sorted(got.items()):
        bad = sorted(keys - set(COMPUTED_SETTINGS.get(fid, ())))
        if bad or fid not in have:
            raise PatchError("behaviour.menu_icons: %s is not a value this mod's recipes compute (%s)" % (
                "%s/%s" % (fid, (bad or sorted(keys))[0]), "names from %s" % ", ".join(
                    "%s/%s" % (f, k) for f in sorted(have) for k in COMPUTED_SETTINGS.get(f, ())) if have else
                "it has no recipe with values"))


def _glyph_layouts(p):
    """The Glyphs art recipes' frame layout (their params) is the one the HoD proxy's feature of the same glyph draws
    by: its settings of the same names, or the proxy's own defaults (Dana's) for those left out."""
    for o in p["overlays"]:
        b = o["build"]
        if not b or b["kind"] not in resrecipes.OOE_KINDS:
            continue
        glyph = resrecipes.OOE_KINDS[b["kind"]][0]
        f = next((f for f in p["features"] if f["id"] == glyph), None)
        if f is None:
            raise PatchError("overlay %s: %s makes art the %s feature draws: name that feature too" % (
                o["id"], b["kind"], glyph))
        defaults = resrecipes._og.LAYOUTS[glyph]
        st = f.get("settings") or {}
        off = [k for k in defaults if st.get(k, defaults[k]) != b["params"][k]]
        if off:
            raise PatchError("overlay %s: the art's frame layout differs from feature %s's settings (%s)" % (
                o["id"], glyph, ", ".join("%s %s vs %s" % (k, b["params"][k], st.get(k, defaults[k])) for k in off)))


def _rom_art_settings(p):
    """A rom-sprite recipe's "settings" ({feature, values}: frame numbers a HoD proxy feature draws by) are that
    feature's settings: the mod names the feature, and its settings state each value, the same."""
    builds = [("overlay %s" % o["id"], o["build"]) for o in p["overlays"]] + \
        [("package %s make %s" % (s["id"], rel), r) for s in p["packages"] for rel, r in s["make"].items()]
    for what, b in builds:
        if not b or b.get("kind") != "rom-sprite" or "settings" not in b["params"]:
            continue
        st = b["params"]["settings"]
        f = next((f for f in p["features"] if f["id"] == st["feature"]), None)
        if f is None:
            raise PatchError("%s: rom-sprite makes art the %s feature draws: name that feature too" % (what, st["feature"]))
        have = f.get("settings") or {}
        off = [k for k, v in st["values"].items() if have.get(k) != v]
        if off:
            raise PatchError("%s: the art's frame numbers differ from feature %s's settings (%s)" % (
                what, st["feature"], ", ".join("%s %s vs %s" % (k, st["values"][k], have.get(k, "unset")) for k in off)))


def _changed_span(a, b):
    diff = [i for i in range(len(a)) if a[i] != b[i]]
    return (diff[-1] - diff[0] + 1) if diff else 0


def _target(t, what, write_len):
    if not isinstance(t, dict) or t.get("kind") not in ("host-rva", "host-func", "host-aob", "host-module-func", "guest-module"):
        raise PatchError("%s: target kind is host-rva, host-func, host-aob, host-module-func or guest-module" % what)
    k = t["kind"]
    out = {"kind": k}
    if k.startswith("host-"):
        rv = t.get("rva", {})
        if not isinstance(rv, dict) or len(rv) > 16:
            raise PatchError("%s: rva is {build name: offset}" % what)
        out["rva"] = {_str(b, what + " build", 60): _num(r, what + " rva", 0x1000, 0x7FFFFFFF) for b, r in rv.items()}
        if k == "host-rva" and not out["rva"]:
            raise PatchError("%s: host-rva needs an offset for at least one build" % what)
        if k in ("host-func", "host-aob", "host-module-func"):
            out["aob"] = _aob(t.get("aob"), what + " aob")
            out["of"] = _num(t.get("of", 1), what + " of", 1, 64)
            out["occurrence"] = _num(t.get("occurrence", 1), what + " occurrence", 1, out["of"])
            out["offset"] = _num(t.get("offset", 0), what + " offset", 0, 63)
        if k == "host-func":
            out["guest_func"] = _num(t.get("guest_func"), what + " guest_func", 0x82000000, 0x8FFFFFFF)
        if k == "host-module-func":   # (a game module's code: its function must lie in that module's code)
            mod = str(t.get("module", "")).lower()
            if mod not in MODULES:
                raise PatchError("%s: module is one of %s" % (what, ", ".join(sorted(MODULES))))
            _base, _size, code, code_size = MODULES[mod]
            out["module"] = mod
            out["guest_func"] = _num(t.get("guest_func"), what + " guest_func", code, code + code_size - 1)
    else:
        mod = str(t.get("module", "")).lower()
        if mod not in MODULES:
            raise PatchError("%s: module is one of %s" % (what, ", ".join(sorted(MODULES))))
        base, size, code, code_size = MODULES[mod]
        rva = _num(t.get("rva"), what + " rva", 0, size - 1)
        a = base + rva
        if rva + write_len > size or (a < code + code_size and a + write_len > code):
            raise PatchError("%s: writes must stay in %s's data (not its code, not past its image)" % (what, mod))
        out.update(module=mod, rva=rva)
    return out


def _data_path(v, what, ext=None, dlc=False):
    """A game-data path, in the one spelling the loader keys its records by: lower case (Windows and Proton find
    game files in any case), no empty, "." or ".." parts. dlc: also dlc:NN/data/... (a file of official DLC NN)."""
    d = split_dlc(v) if dlc and isinstance(v, str) else None
    rel = d[1] if d else v
    if not isinstance(rel, str) or not TARGET_RE.match(rel) or any(p in ("", ".", "..") or ziputil.odd_part(p) for p in rel.split("/")) or \
            (ext and not rel.lower().endswith(ext)) or (d and d[0] not in gamepaths.OFFICIAL_NAMES):
        raise PatchError("%s: a path under the game's data/ folder%s" % (what, " (a %s file)" % ext if ext else ""))
    return ("dlc:%02d/%s" % (d[0], rel.lower())) if d else rel.lower()


def _disc_source(block, kind, params=None):
    """The id of the source of a resources block whose taken files hold every file (and ROM range) a resource recipe
    kind reads (the first such one), or None: for a disc kind a required ps1-disc source; for a ROM kind a source of
    its dump kind accepting its game code, required or optional (an optional one only for a kind that runs without
    it, resrecipes.fallback). params: the recipe's parsed params (rom-sprite's ROM and inputs are its params')."""
    rom = resrecipes.rom_of(kind, params)
    for s in block["sources"]:
        if s["kind"] != resrecipes.source_kind(kind, params):
            continue
        if rom is None and s.get("required", True) is False:
            continue
        if rom is not None and (not any(str(a.get(resrecipes._code_key(s["kind"]), "")) in resrecipes.rom_codes(rom)
                                        for a in s.get("accept", [])) or   # (a disc's: its volume id)
                                (s.get("required", True) is False and not resrecipes.fallback(kind, params))):
            continue
        have = set()
        for fl in block["files"]:
            if fl["from"] != s["id"]:
                continue
            g = fl["get"]
            if "path" in g:
                have.add(g["path"])
            elif rom is not None:
                try:
                    have.add(resrecipes._og.range_key(resources._num(g["offset"], "offset", 0, 0x7FFFFFFF),
                                                      resources._num(g["size"], "size", 1, 1 << 30)))
                except resources.ResourceError:
                    pass
        if all(x in have for x in resrecipes.inputs(kind, params)):
            return s["id"]
    return None


def _optional_source(block, sid):
    return next((s for s in block["sources"] if s["id"] == sid and s.get("required", True) is False), None)


def source_values(patch, res):
    """{"res.<source>": "ready" | "absent"} for each optional source of the patch's resources block, as the player's
    files stand (res: resources.Reader, or None: none taken). A source whose taken files are damaged is refused, so the
    mod never quietly falls back to its other art."""
    block = patch.m.get("resources")
    if not block:
        return {}
    states = {}
    if res is not None:
        states = {s["id"]: s["state"] for s in res.res.status()["sources"]}
    out = {}
    for s in block["sources"]:
        if s.get("required", True) is not False:
            continue
        st = states.get(s["id"], "missing")
        if st == "damaged":
            raise PatchError("the files taken from your %s are damaged: choose it again in the mod's settings (the gear), "
                             "or delete them there" % s.get("label", s["id"]))
        out["res." + s["id"]] = "ready" if st == "ready" else "absent"
    return out


# A behaviour block's data and bins made by a resource recipe (audit C3): the kinds of output each may take
# (resrecipes.output's first word): JSON for hod.data; bytes for hod.bytes, also a compiled feature's data file (until K7
# retires feature data).
BEHAVIOUR_OUTPUTS = {"data": ("data",), "bins": ("data", "bin", "feature")}


def _behaviour_builds(block, needs):
    """The behaviour block's data and bins entries that a resource recipe makes, checked in place (their build becomes
    {kind, params, output}: _resource_build). Raises PatchError."""
    for key, dests in BEHAVIOUR_OUTPUTS.items():
        for d in block.get(key) or []:
            if "build" not in d:
                continue
            what = "behaviour.%s.%s" % (key, d["name"])
            b = d["build"]
            if b.get("kind") not in RESOURCE_RECIPES:
                raise PatchError("%s: build is a resource recipe (%s)" % (what, ", ".join(RESOURCE_RECIPES)))
            b = _resource_build(b, what)
            cap = recipe_capability(b["kind"], b["params"])   # (a generic kind's is its ROM's: rom-convert...)
            if cap not in needs:
                raise PatchError("%s: uses %s without naming it in needs" % (what, cap))
            if resrecipes.output(b["kind"], b["params"], b["output"])[0] not in dests:
                raise PatchError("%s: %s's output %s is not one for a behaviour %s file" % (
                    what, b["kind"], b["output"], "data" if key == "data" else "bin"))
            d["build"] = b


def _behaviour_computed(block, feature_ids, packages=()):
    """The behaviour block's {"computed": feature id} data files: a feature with computed settings
    (COMPUTED_SETTINGS) that the mod names in its own features, or one of BEHAVIOUR_COMPUTED (no feature; "package-text"
    needs the mod to have exactly one package). Raises PatchError."""
    for d in block.get("data") or []:
        fid = d.get("computed")
        if fid is None:
            continue
        if fid in BEHAVIOUR_COMPUTED:   # (no feature: the mod's one package's number, package_text_computed; or
            # the installed chapters' music zones, which any mod may read)
            if fid == "package-text" and len(packages) != 1:
                raise PatchError("behaviour.data.%s: computed %s is for a mod with one package (it has %d)" % (
                    d["name"], fid, len(packages)))
            continue
        if fid not in COMPUTED_SETTINGS:
            raise PatchError("behaviour.data.%s: computed is a feature the Mod Loader works settings out for (%s)" % (
                d["name"], ", ".join(sorted(COMPUTED_SETTINGS))))
        if fid not in feature_ids:
            raise PatchError("behaviour.data.%s: computed names %s, which is not in the mod's features" % (
                d["name"], fid))


def behaviour_builds(m):
    """[(what, build)] of a parsed manifest's behaviour data and bins made by a resource recipe (audit C3)."""
    bh = m.get("behaviour") or {}
    return [("behaviour %s %s" % (key, d["name"]), d["build"]) for key in BEHAVIOUR_OUTPUTS
            for d in bh.get(key) or [] if "build" in d]


def _resource_build(b, what):
    """A resource recipe's build checked: {"kind", "params", "output"} (hodlib/resrecipes.py)."""
    if set(b) != {"kind", "params", "output"}:   # (params too, {} for a kind that takes none: as the table-edit kinds)
        raise PatchError("%s: a %s recipe is {kind, params, output}" % (what, b["kind"]))
    try:
        params = resrecipes.parse(b["kind"], b["params"])
        resrecipes.output(b["kind"], params, b.get("output"))
    except resrecipes.RecipeError as e:
        raise PatchError("%s: %s" % (what, e)) from None
    return {"kind": b["kind"], "params": params, "output": b["output"]}


def _item_rows(rows, resolve, mod_id, items):
    """Behaviour rows with item references ({"item": ref, "default"} in place of kind/index) -> plain rows
    ({"kind": cast kind, "index", "default"}): resolve(ref, what) -> the index. Raises PatchError."""
    if not isinstance(rows, list):
        raise PatchError("behaviour.rows is a list")
    out = []
    for n, r in enumerate(rows):
        w = "behaviour.rows[%d]" % n
        if isinstance(r, dict) and "item" in r:
            if set(r) - {"item", "default"}:
                raise PatchError("%s: {item, default}" % w)
            ref = r["item"] if isinstance(r["item"], dict) else {"item": r["item"]}
            if not itemslots.is_ref(ref):
                raise PatchError("%s: item is an item's name or {\"item\", \"kind\"}" % w)
            try:
                (_key, kind), = itemslots.ref_kinds(ref, mod_id, items, w)
            except itemslots.ItemError as e:
                raise PatchError(str(e)) from None
            if not itemslots.KINDS[kind].cast:
                raise PatchError("%s: a %s has no cast kind (a behaviour row is a weapon, sub-weapon, soul, dark "
                                 "magic, spell, glyph, spirit or beast)" % (w, kind))
            out.append(dict({"kind": itemslots.KINDS[kind].cast, "index": resolve(dict(ref, **{"as": "index"}), w)},
                            **({"default": r["default"]} if "default" in r else {})))
        else:
            out.append(r)
    return out


def behaviour_rows(patch, overlays, resolve):
    """The skill rows patch's own files add (behaviourmod.derive_rows): its item_slots items with this start's numbers
    (resolve: check()'s; None: the numbers it was made with) and the item tables of its overlays that are on (overlays:
    the check's plan; None: all) and of its packages."""
    m = patch.m

    def index(it):
        ref = {"item": it["uuid"], "as": "index"}
        if resolve is not None:
            return resolve(ref, "item %s" % it["id"])
        try:
            return itemslots.probe(ref, m["id"], m["item_slots"], "item %s" % it["id"])
        except itemslots.ItemError as e:
            raise PatchError(str(e)) from None

    def params(o):
        if o.get("raw_params") is not None and resolve is not None:
            return resolve(o["raw_params"], "overlay %s" % o["id"])
        return (o.get("build") or {}).get("params")
    return behaviourmod.derive_rows(m, patch.files, overlays, index, params)


def _recipe(b, what, target):
    """An overlay's "build" checked: {"kind": "opd-append", "frames": [...], "anims": [...]} (hodlib/opd.py), or a
    table-edit kind {"kind": "chest-items" | "def-field", "params": {...}} (hodlib/recipes.py)."""
    if not isinstance(b, dict) or not isinstance(b.get("kind"), str) or b["kind"] not in RECIPES:
        raise PatchError("%s: kind is %s (the ways this Mod Loader can make a file)" % (what, ", ".join(RECIPES)))
    if b["kind"] in RESOURCE_RECIPES:
        out = _resource_build(b, what)
        dst = resrecipes.output(out["kind"], out["params"], out["output"])
        if dst[0] != "file" or (target is not None and _data_path(target, what + " target", dlc=True) != dst[1].lower()):
            raise PatchError("%s: %s's output %s is %s" % (what, out["kind"], out["output"],
                                                          "made for %s only" % dst[1].lower() if dst[0] == "file" else
                                                          "a file of the mod's own package (its make), not a game file"
                                                          if dst[0] == "package" else
                                                          "feature %s's %s, not a game file" % (
                                                              dst[1], "data" if dst[0] == "feature" else "settings")))
        return out
    if b["kind"] in RECIPE_TARGETS:
        append = b["kind"] == "table-row" and isinstance(b.get("params"), dict) and b["params"].get("mode") == "append"
        pattern, text = (TABLE_APPEND_TARGET, TABLE_APPEND_TEXT) if append else \
            (RECIPE_TARGETS[b["kind"]], RECIPE_TARGET_TEXT[b["kind"]])
        if set(b) - {"kind", "params"} or not pattern.match(_data_path(target, what + " target", dlc=True)):
            raise PatchError("%s: a %s recipe is {kind, params} and makes %s" % (what, b["kind"], text))
        try:
            out = {"kind": b["kind"], "params": recipes.parse(b["kind"], b.get("params"))}
        except recipes.RecipeError as e:
            raise PatchError("%s: %s" % (what, e)) from None
        lang = out["params"].get("lang") if b["kind"] == "text-add" else None
        if lang and not target.lower().endswith("_%s.txrc" % lang):   # (game strings in the bank's own language)
            raise PatchError("%s: a text-add's lang is its text bank's language" % what)
        return out
    _data_path(target, what + " target", ".opd", dlc=True)   # (an official DLC's sprite too, dlc:NN/...: served by
    fr, an = b.get("frames", []), b.get("anims", [])        #  the HoD proxy's redirects, as its table recipes are)
    if not isinstance(fr, list) or not isinstance(an, list) or len(fr) > 32 or len(an) > 32 or not (fr or an):
        raise PatchError("%s: frames and anims are lists of up to 32" % what)
    frames = []
    for f in fr:
        bx = f.get("boxes", []) if isinstance(f, dict) else None
        if not isinstance(bx, list) or len(bx) > 8 or not all(isinstance(x, list) and len(x) == 4 for x in bx):
            raise PatchError("%s: a frame is {copy: frame number, boxes: up to 8 [x, y, w, h]}" % what)
        frames.append({"copy": _num(f.get("copy"), what + " copy", 0, 0xFFFF),
                       "boxes": [[_num(v, what + " box", -0x8000, 0x7FFF) for v in x] for x in bx]})
    def fref(v, w):
        if isinstance(v, str) and re.fullmatch(r"new:\d{1,2}", v) and int(v[4:]) < len(frames):
            return v
        if isinstance(v, str):
            raise PatchError("%s: a new frame is new:0 to new:%d" % (w, len(frames) - 1))
        return _num(v, w, 0, 0xFFFF)
    anims = []
    for a in an:
        if not isinstance(a, dict):
            raise PatchError("%s: anims are objects" % what)
        out = {"like": _num(a.get("like"), what + " like", 0, 0xFFFF)}
        if "keys" in a:
            ks = a["keys"]
            if not isinstance(ks, list) or not 1 <= len(ks) <= 64 or not all(isinstance(k, list) and len(k) == 2 for k in ks):
                raise PatchError("%s: keys are 1 to 64 [frame, ticks]" % what)
            out["keys"] = [[fref(k[0], what + " key frame"), _num(k[1], what + " key ticks", 0, 0xFFFF)] for k in ks]
        else:
            fs, tf = a.get("frames"), a.get("timing_from")
            if not isinstance(fs, list) or not 1 <= len(fs) <= 16 or not isinstance(tf, dict):
                raise PatchError("%s: an animation has keys, or frames (1 to 16) and timing_from {file, anim}" % what)
            out["frames"] = [fref(x, what + " frame") for x in fs]
            out["timing_from"] = {"file": _data_path(tf.get("file"), what + " timing_from", ".opd"),
                                  "anim": _num(tf.get("anim"), what + " timing_from anim", 0, 0xFFFF)}
        anims.append(out)
    return {"kind": b["kind"], "frames": frames, "anims": anims}


# ---------------------------------------------------------------- identity (docs/research/UUID_IDENTITY_DESIGN.md §3,
# §5, §9.1; hodlib/identity.py). Code keys a mod, its items and its packages by UUID; the id, titles and item ids are
# display text and game-file names. A mod without a top-level "uuid" was made before UUIDs: it is migrated (A1's v5
# rules, or the UUIDs the Mod Loader's catalog froze for that file) while identity.LEGACY_NAMES is on (§12 D5), and
# may still name items by id; a mod with one gives every item and package a "uuid" and names items by UUID.
MAX_LINKS = 32              # (depends, conflicts_with)


def _idn(fn, *a):
    try:
        return fn(*a)
    except identity.IdentityError as e:
        raise PatchError(str(e)) from None


def _entry_uuid(e, path, has_uuid, compute, frozen, what):
    """(uuid, "stored" | "frozen" | "migrated") of an item_slots or packages entry."""
    if not isinstance(e, dict):
        raise PatchError("%s: an object" % what)
    if e.get("uuid") is not None:
        return _idn(identity.parse, e["uuid"], what + " uuid"), "stored"
    if has_uuid:
        raise PatchError("%s: no uuid (a mod with a uuid gives each of its items and packages one: make one with "
                         "identity.py --mint, or keep the one identity.py --migrate printed for an older version)" % what)
    if frozen and frozen.get(path):
        return frozen[path], "frozen"
    return _idn(compute), "migrated"


def _links(v, key, own, what):
    """depends / conflicts_with: [{"uuid", "name", "min_version"}] (min_version 0: any)."""
    names = ["uuid", "name", "min_version", "max_version", "optional"]
    allowed = set(names) if key == "depends" else {"uuid", "name"}
    if not isinstance(v, list) or len(v) > MAX_LINKS:
        raise PatchError("%s: a list of up to %d {%s}" % (key, MAX_LINKS, ", ".join(sorted(allowed, key=names.index))))
    out, seen = [], set()
    for n, d in enumerate(v):
        w = "%s[%d]" % (key, n)
        if not isinstance(d, dict) or "uuid" not in d or set(d) - allowed:
            raise PatchError("%s: {%s}" % (w, ", ".join(sorted(allowed, key=names.index))))
        u = _idn(identity.parse, d["uuid"], w + " uuid")
        if u == own:
            raise PatchError("%s: the mod's own uuid" % w)
        if u in seen:
            raise PatchError("%s: %s is named twice" % (w, identity.short(u)))
        seen.add(u)
        e = {"uuid": u, "name": _str(d.get("name", ""), w + " name", 80)}
        if key == "depends":
            e["min_version"] = _num(d["min_version"], w + " min_version", 1, 10 ** 6) if "min_version" in d else 0
            e["max_version"] = _num(d["max_version"], w + " max_version", 1, 10 ** 6) if "max_version" in d else 0
            if e["max_version"] and e["max_version"] < e["min_version"]:
                raise PatchError("%s: max_version %d is below min_version %d" % (w, e["max_version"], e["min_version"]))
            if "optional" in d and not isinstance(d["optional"], bool):
                raise PatchError("%s optional: true or false" % w)
            e["optional"] = bool(d.get("optional"))
        out.append(e)
    return out


def _is_ref_like(v):
    return itemslots.is_ref(v)


def _has_refs(v):
    """Whether v holds an item or a character reference (numbers the Mod Loader gives at each start)."""
    return itemslots.has_refs(v) or charseats.has_refs(v)


# Icon references (the item icon merge, spec v0.21 G as built: docs/research/behaviour_api/BEHAVIOUR_API_SPEC.md
# "Item icon merge, as built"): {"icon": "<id>"} in a table-edit recipe's params or an item_slots item's "set" value
# is the cell where this start put the mod's icon with that id (item-icon-art "id"/"id2"..., rom-icon icons' "id";
# item_icons.place_icons: its own cell, or the next free one after it when that is taken). Checked and tested with the
# cell the icon names (the tested number), served with the one it got.
def _is_icon_ref(v):
    return isinstance(v, dict) and set(v) == {"icon"}


def _has_icon_refs(v):
    if _is_icon_ref(v):
        return True
    if isinstance(v, dict):
        return any(_has_icon_refs(x) for x in v.values())
    if isinstance(v, list):
        return any(_has_icon_refs(x) for x in v)
    return False


def _sub_icons(v, cells, what):
    """v with each {"icon": id} replaced by cells[id] (PatchError for an id not in cells)."""
    if _is_icon_ref(v):
        if not isinstance(v["icon"], str):
            raise PatchError("%s: {\"icon\": ...} names one of the mod's icon ids, as text" % what)
        if v["icon"] not in cells:
            raise PatchError("%s: the icon %r is not one of this mod's icons with an id (item-icon-art id, rom-icon "
                             "icons' id)%s" % (what, v["icon"], "" if not cells else ": %s" % ", ".join(sorted(cells))))
        return cells[v["icon"]]
    if isinstance(v, dict):
        return {k: _sub_icons(x, cells, what) for k, x in v.items()}
    if isinstance(v, list):
        return [_sub_icons(x, cells, what) for x in v]
    return v


def declared_icons(overlays):
    """{icon id: (sheet, cell)} of the icons with an id that a manifest's overlays declare (item-icon-art and rom-icon
    params as written); PatchError for an id given twice or more than item_icons.MAX_MOD_ICONS of them."""
    out = {}
    for o in overlays if isinstance(overlays, list) else []:
        b = o.get("build") if isinstance(o, dict) else None
        p = b.get("params") if isinstance(b, dict) else None
        if not isinstance(p, dict):
            continue
        pairs = []
        if b.get("kind") == "item-icon-art":
            pairs = [(p[k], p.get(c)) for k, c in zip(resrecipes.ITEM_IDS, resrecipes.ITEM_CELLS) if k in p]
        elif b.get("kind") == "rom-icon" and isinstance(p.get("icons"), list):
            pairs = [(ic["id"], ic.get("cell")) for ic in p["icons"] if isinstance(ic, dict) and "id" in ic]
        for iid, cell in pairs:
            if not isinstance(iid, str):
                continue   # (the recipe's own check says what is wrong)
            if iid in out:
                raise PatchError("icon id %s is given twice (one id names one icon of the mod)" % iid)
            out[iid] = (p.get("sheet"), cell)
    if len(out) > item_icons.MAX_MOD_ICONS:
        raise PatchError("at most %d icons with an id per mod" % item_icons.MAX_MOD_ICONS)
    return out


CHARACTER_KEYS = charseats.ENTRY_KEYS | {"package", "def"}   # (a "characters" entry; charseats reads ENTRY_KEYS)


def _characters(ch, p, has_uuid):
    """The "characters" block: charseats.parse_block's entries (pins allowed here; the Mod Loader refuses a pin on a
    mod that doesn't come with the tools). Their "package" and "def" are _character_records'."""
    if not has_uuid:
        raise PatchError("characters: a mod with characters has a uuid (each character has one too)")
    if "packages" not in p["needs"]:
        raise PatchError("characters: the characters of the mod's packages (needs packages)")
    if isinstance(ch, list):
        for i, e in enumerate(ch):
            bad = sorted(set(e) - CHARACTER_KEYS) if isinstance(e, dict) else []
            if bad:
                raise PatchError("characters entry %d: no %s (it takes %s)" % (
                    i + 1, ", ".join(map(repr, bad))[:90], ", ".join(sorted(CHARACTER_KEYS))))
    try:
        return charseats.parse_block(ch, "characters", builtin=True)
    except charseats.SeatError as e:
        raise PatchError(str(e)) from None


def _character_records(ch, out, p):
    """Each character's "package" and "def" (one of the package's def-clone recipes, one character each), checked
    against p["packages"] (parsed) and kept on its entry in out."""
    pkgs = {s["id"]: s for s in p["packages"]}
    seen = set()
    for e, c in zip(ch, out):
        w = "character %s" % (c["name"] or identity.short(c["uuid"]))
        pk, df = e.get("package"), e.get("def")
        if not isinstance(pk, str) or pk not in pkgs:
            raise PatchError("%s: package is the id of one of the mod's packages (%s)" % (w, ", ".join(pkgs) or "none"))
        r = pkgs[pk]["make"].get(df) if isinstance(df, str) else None
        if r is None or r.get("kind") != "def-clone":
            raise PatchError("%s: def is the path of a def-clone recipe in package %s's make (%s)" % (
                w, pk, ", ".join(k for k, x in pkgs[pk]["make"].items() if x.get("kind") == "def-clone") or "none"))
        if (pk, df) in seen:
            raise PatchError("%s: package %s's %s is another character's record" % (w, pk, df))
        seen.add((pk, df))
        c["package"], c["def"] = pk, df
    return out


def _ref_only(ref, as_):
    """A behaviour.characters entry as the character reference it holds (a host entry's own keys left out)."""
    return dict({k: v for k, v in ref.items() if k not in behaviourmod.HOST_KEYS}, **{"as": as_})


def _host_records(p):
    """A behaviour block's host characters (spec v0.23 B, CHARACTER_HOST_DESIGN.md §6.2) against the mod: each names
    one of the mod's own top-level characters, and that character's def is a def-clone from the same template; a
    def-clone from a host template is a host character's record."""
    hosts = {}
    for name, r in ((p["behaviour"] or {}).get("characters") or {}).items():
        if "host" not in r:
            continue
        w = "behaviour.characters.%s" % name
        own = {c["uuid"]: c for c in p["characters"] or []}
        u = identity.parse(r["character"]) if identity.is_uuid(r["character"]) else None
        if u not in own:
            raise PatchError("%s: a host character is one of the mod's own characters (its characters block: %s)" % (
                w, ", ".join(c["name"] or identity.short(c["uuid"]) for c in own.values()) or "none"))
        c = own[u]
        r["character"] = u   # (the canonical form: hodlib/playerhost.hosts_of_mod matches it to the character's uuid)
        rec = _def_recipe(p, c)
        if rec.get("host") != r["host"]:
            raise PatchError("%s: character %s's def (%s) is a def-clone from {\"host\": \"%s\"}" % (
                w, c["name"] or identity.short(u), c["def"], r["host"]))
        hosts[(c["package"], c["def"])] = name
    for c in p["characters"] or []:
        rec = _def_recipe(p, c)
        if rec.get("host") and (c["package"], c["def"]) not in hosts:
            raise PatchError("character %s: its def is cloned from host %s, so a behaviour.characters entry with "
                             "\"host\": \"%s\" names it (its scripts)" % (
                                 c["name"] or identity.short(c["uuid"]), rec["host"], rec["host"]))


def _def_recipe(p, c):
    """The parsed params of character c's def-clone recipe (its package's make entry)."""
    pkg = next(s for s in p["packages"] if s["id"] == c["package"])
    return pkg["make"][c["def"]]["params"]


REF_MAKE_KINDS = ("def-clone", "table-row")   # (package make kinds whose params may hold item references: tools
#                                               after 0.7.3)
TABLE_ROW_REF_KEYS = ("rows", "set", "sprites")   # (a table-row's only: its index and row count, "first", "utility" and
#                                                   the rest, are claimed before items are numbered, declared_tables)


def _package_refs(pk, probe):
    """(the packages block with each REF_MAKE_KINDS make entry's item and character references made the numbers the
    mod was made with (probe), [{make path: its params as written}] per package): check(slots=) resolves those for
    each start (plan["make_params"]), and start_package puts them in. A reference in another kind's params, or in a
    table-row's other than TABLE_ROW_REF_KEYS, is refused (an older Mod Loader refuses them all: "a number from 0 to 4294967295")."""
    if not isinstance(pk, list):
        return pk, []
    out, raws = [], []
    for x in pk:
        raw = {}
        mk = x.get("make") if isinstance(x, dict) else None
        if isinstance(mk, dict) and any(isinstance(r, dict) and _has_refs(r.get("params")) for r in mk.values()):
            made = {}
            for rel, r in mk.items():
                if isinstance(r, dict) and _has_refs(r.get("params")):
                    w = "package %s make %s" % (x.get("id"), rel)
                    if r.get("kind") not in REF_MAKE_KINDS:
                        raise PatchError("%s: item and character references go in %s params only" % (
                            w, " and ".join(REF_MAKE_KINDS)))
                    bad = [k for k, v in r["params"].items() if k not in TABLE_ROW_REF_KEYS and _has_refs(v)] \
                        if r["kind"] == "table-row" and isinstance(r["params"], dict) else []
                    if bad:
                        raise PatchError("%s: %s is a number, never a reference (a table-row takes them in %s only: "
                                         "its index and row count are claimed before items are numbered)" % (
                                             w, bad[0], ", ".join(TABLE_ROW_REF_KEYS)))
                    raw[rel] = r["params"]
                    r = dict(r, params=probe(r["params"], w, True))
                made[rel] = r
            x = dict(x, make=made)
        out.append(x)
        raws.append(raw)
    return out, raws


def start_package(spec, plan):
    """A parsed package (the manifest's "packages" entry) with this start's numbers in the make entries whose params
    hold item references (check(slots=)'s plan["make_params"]), before modpackage.reseat or bench; the same spec
    without any. The def it makes then changes when the numbers do, so the installed package (its content hash) is
    made again: never one built for another start's numbers."""
    mp = ((plan or {}).get("make_params") or {}).get(spec["id"])
    if not mp:
        return spec
    return dict(spec, make={rel: dict(r, params=mp[rel]) if rel in mp else r for rel, r in spec["make"].items()})


def host_characters(m):
    """A parsed manifest's host characters (spec v0.23 B), in its behaviour block's order: [{"name" (the local name),
    "uuid" (the character's), "character" (its display name), "host" (the template), "package", "def"}]; [] with
    none. (For the host build, hodlib/playerhost.py, and the Mod Loader's details.)"""
    if m.get("mod2"):
        from . import mod2check
        return mod2check.host_characters(m)
    bh = m.get("behaviour") or {}
    own = {c["uuid"]: c for c in m.get("characters") or []}
    out = []
    for name, r in (bh.get("characters") or {}).items():
        if "host" in r:
            c = own[identity.parse(r["character"])]
            out.append({"name": name, "uuid": c["uuid"], "character": c["name"], "host": r["host"],
                        "package": c["package"], "def": c["def"]})
    return out


def _item_uuid_refs(v, own, has_uuid, mod_id, what):
    """v with each item reference in the form itemslots reads, keyed by UUID (piece C1): {"item": "<item uuid>"} (the
    mod's own) or {"item": "<item uuid>", "name", "kind", "tested"} (another mod's: the catalog, not the reference,
    says which mod owns it; "name" is for messages). A mod made before UUIDs (legacy, identity.LEGACY_NAMES) may name
    its own items {"item": "<id>"} or "<own mod id>/<id>" (made the item's UUID here) and another mod's
    "<mod id>/<id>" (kept: itemslots finds it among the items of this start). own: {item id: item uuid}. A mod with a
    uuid names items by UUID only."""
    def fn(ref):
        it = ref.get("item")
        if isinstance(it, str) and identity.is_uuid(it):
            u = identity.parse(it)
            if u not in own.values() and ref.get("kind") not in itemslots.KINDS:
                raise PatchError("%s: the item %s is not one of this mod's items (a reference to another mod's item "
                                 "names its kind (%s) and the index it was made with, tested)" % (
                                     what, u, ", ".join(itemslots.KINDS)))
            if "name" in ref:
                _str(ref["name"], what + " name", 80)
            return dict(ref, item=u)
        if has_uuid:
            raise PatchError("%s: a mod with a uuid names items by uuid ({\"item\": \"<item uuid>\"}), not by id "
                             "(%s)" % (what, identity._show(it)))
        if isinstance(it, str):
            m = itemslots.KEY_RE.match(it)
            iid = m.group(2) if m and m.group(1) == mod_id else it if itemslots.ID_RE.match(it) else None
            if iid in own:
                return dict(ref, item=own[iid])
        return ref

    def walk(x):
        if _is_ref_like(x):
            return fn(x)
        if isinstance(x, dict):
            return {k: walk(y) for k, y in x.items()}
        if isinstance(x, list):
            return [walk(y) for y in x]
        return x
    return walk(v)


def _translate_refs(m, own, has_uuid, mod_id):
    """A shallow copy of the manifest with every item reference (recipe params, feature settings, behaviour rows and
    items) passed through _item_uuid_refs; the rest as it is."""
    m = dict(m)
    if isinstance(m.get("overlays"), list):
        ovs = []
        for o in m["overlays"]:
            if isinstance(o, dict) and isinstance(o.get("build"), dict) and "params" in o["build"]:
                o = dict(o, build=dict(o["build"], params=_item_uuid_refs(
                    o["build"]["params"], own, has_uuid, mod_id, "overlay %s" % o.get("id"))))
            ovs.append(o)
        m["overlays"] = ovs
    if isinstance(m.get("packages"), list):   # (a def-clone's params: _package_refs)
        m["packages"] = [dict(s, make={rel: dict(r, params=_item_uuid_refs(r["params"], own, has_uuid, mod_id,
                                                                           "package %s make %s" % (s.get("id"), rel)))
                                       if isinstance(r, dict) and "params" in r and r.get("kind") in REF_MAKE_KINDS
                                       else r for rel, r in s["make"].items()})
                         if isinstance(s, dict) and isinstance(s.get("make"), dict) else s for s in m["packages"]]
    if isinstance(m.get("features"), list):
        m["features"] = [dict(f, settings=_item_uuid_refs(f["settings"], own, has_uuid, mod_id,
                                                          "feature %s settings" % f.get("id")))
                         if isinstance(f, dict) and "settings" in f else f for f in m["features"]]
    bh = m.get("behaviour")
    if isinstance(bh, dict):
        bh = dict(bh)
        if isinstance(bh.get("items"), dict):
            bh["items"] = {k: _item_uuid_refs(x, own, has_uuid, mod_id, "behaviour.items.%s" % k)
                           for k, x in bh["items"].items()}
        if isinstance(bh.get("rows"), list):
            rows = []
            for n, r in enumerate(bh["rows"]):
                if isinstance(r, dict) and "item" in r:
                    ref = r["item"] if isinstance(r["item"], dict) else {"item": r["item"]}
                    if _is_ref_like(ref):
                        r = dict(r, item=_item_uuid_refs(ref, own, has_uuid, mod_id, "behaviour.rows[%d]" % n))
                rows.append(r)
            bh["rows"] = rows
        m["behaviour"] = bh
    return m


ENEMY_KIT_KEYS = {"package", "recipes", "enemies", "shots", "items", "templates", "files"}
KIT_FILE_RE = re.compile(r"^(?P<e>DLL_[A-Za-z0-9]{5})/(portrait\.png|sprites/DLL_[A-Za-z0-9_]{1,24}/[A-Za-z0-9_][A-Za-z0-9_.\-]{0,59}|"
                         r"sound/VXJ?_ENEMY_[A-Z0-9_]{1,24}\.(?:xsb|xwb))\Z")   # (what a kit may carry: its art and sounds)
ENEMY_KIT_ENEMY_KEYS = {"title", "desc", "boss", "template", "slot", "stats", "voice", "kit_shots"}
KIT_STAT_KEYS = ("hp", "attack", "defense", "points", "common", "rare", "common_chance", "rare_chance", "soul",
                 "soul_chance", "resist")


def _desc(v, what):
    """A description text of up to 200 characters, line breaks allowed (the game's own two-line texts)."""
    if not isinstance(v, str) or len(v) > 200 or any(ord(c) < 32 and c != "\n" for c in v):
        raise PatchError("%s: text of at most 200 characters" % what)
    return v


ENEMY_BY_MODULE = True   # (whether a mod may bring enemies and shots without a slot, T-recomp-fork-enemy-slots step 6: such
#                          a mod runs in an OpenHoD build with behaviourmod.MODULE_FEATURE, which the Mod Loader asks. Off:
#                          it is checked as any other, then refused)
KIT_FILE_ANY_RE = re.compile(r"^(?P<e>[A-Za-z0-9_-]{1,40})/(portrait\.png|sprites/\{name\}/[A-Za-z0-9_][A-Za-z0-9_.\-]{0,59}|"
                             r"sound/VXJ?_ENEMY_[A-Z0-9_]{1,24}\.(?:xsb|xwb))\Z")   # (KIT_FILE_RE's, for a kit without slots)


def _kit_form(kit):
    """Whether an enemy_kit block (as written) is one without slots. Raises PatchError when one part has a slot and another
    has none, naming both."""
    at = []
    for i, r in enumerate(kit["recipes"] if isinstance(kit.get("recipes"), list) else ()):
        if isinstance(r, dict) and r.get("kind") == "module-clone" and isinstance(r.get("params"), dict):
            at.append(("enemy_kit.recipes[%d]" % i, "slot" in r["params"]))
    en, shots = kit.get("enemies"), kit.get("shots")
    at += [("enemy_kit.enemies.%s" % n, "slot" in e) for n, e in (en.items() if isinstance(en, dict) else ())
           if isinstance(e, dict)]
    if shots:   # ({name: slot}, or a list of names)
        at.append(("enemy_kit.shots", not isinstance(shots, list)))
    return not _one_form(at)


def _one_form(at):
    """[(a place in the manifest, whether it has a slot)] -> whether they have; PatchError when some have and some haven't."""
    old, new = next((w for w, slot in at if slot), None), next((w for w, slot in at if not slot), None)
    if old and new:
        raise PatchError("%s has a slot and %s has none: every enemy and shot of a mod has a slot, or none has" % (old, new))
    return new is None


def _any_kit_names(en, shots):
    """The names of a kit without slots checked: the mod's own, each once (the same folder on disk in any letter case)."""
    from . import moduleclone
    seen = set()
    for what, names in (("enemies", en), ("shots", shots)):
        for n in names:
            if not isinstance(n, str) or not moduleclone.OWN_NAME_RE.match(n):
                raise PatchError("enemy_kit.%s: %r: a name of the mod's own, %s" % (what, n, moduleclone.OWN_NAME_TEXT))
            if n.lower() in seen:
                raise PatchError("enemy_kit.%s: %s is listed twice (an enemy and a shot can't share a name, and letter "
                                 "case does not count)" % (what, n))
            seen.add(n.lower())


def _enemy_kit(kit, p, names=()):
    """A manifest's "enemy_kit" block checked (audit A1; hodlib/cotmkit.py reads it): the enemies a level can place from
    the mod's own clone modules, and the shot modules of one of its packages. -> the block normalised (slots as ints). One
    without slots (_kit_form): "any_address": True, each slot None, "shots" {name: None}."""
    from . import moduleclone
    if "packages" not in p["needs"] or not p["packages"]:
        raise PatchError("enemy_kit: needs a package of the mod (packages in needs)")
    if not isinstance(kit, dict) or set(kit) - ENEMY_KIT_KEYS:
        raise PatchError("enemy_kit: {%s}" % ", ".join(sorted(ENEMY_KIT_KEYS)))
    if not isinstance(kit.get("package"), str) or kit["package"] not in {s["id"] for s in p["packages"]}:
        raise PatchError("enemy_kit: package is the id of one of the mod's packages")
    anywhere = _kit_form(kit)
    _one_form([("enemy_kit", not anywhere)] + [   # (the package's shot clones too)
        ("package %s make %s" % (s["id"], rel), "slot" in r["params"]) for s in p["packages"]
        for rel, r in s["make"].items() if r["kind"] == "module-clone"])
    rec = kit.get("recipes", [])
    if not isinstance(rec, list):
        raise PatchError("enemy_kit.recipes: a list of {kind, params}")
    recipes = []
    for i, r in enumerate(rec):
        w = "enemy_kit.recipes[%d]" % i
        if not isinstance(r, dict) or set(r) - {"kind", "params"} or r.get("kind") not in RESOURCE_RECIPES:
            raise PatchError("%s: {kind: one of the resource recipes, params}" % w)
        try:
            if not resrecipes.is_kit(r["kind"]):
                raise PatchError("%s: %s makes no enemy kit files" % (w, r["kind"]))
            params = resrecipes.parse(r["kind"], r.get("params") or {})
        except PatchError:
            raise
        except resrecipes.RecipeError as e:
            raise PatchError("%s: %s" % (w, e)) from None
        except (TypeError, ValueError, AttributeError, KeyError):   # (a param of the wrong JSON type)
            raise PatchError("%s: %s's params are not valid" % (w, r["kind"])) from None
        recipes.append({"kind": r["kind"], "params": params})
    used = {}
    en = kit.get("enemies")
    if not isinstance(en, dict) or not en:
        raise PatchError("enemy_kit.enemies: {module name: {...}}, one or more")
    shots = kit.get("shots", {})
    if anywhere:
        shots = list(shots or ())
        _any_kit_names(en, shots)
        shots = dict.fromkeys(shots)
    if not isinstance(shots, dict):
        raise PatchError("enemy_kit.shots: {module name: slot}")

    def slot(v, w):
        if anywhere:
            return None
        try:
            s = behaviourmod._slot(v, w)
        except behaviourmod.BehaviourError as e:
            raise PatchError("enemy_kit: %s" % e) from None
        if s in used:
            raise PatchError("enemy_kit: %s and %s share the clone slot 0x%08X" % (w, used[s], s))
        used[s] = w
        return s
    enemies, shot_slots = {}, {}
    for name, e in en.items():
        w = "enemy_kit.enemies.%s" % name
        if not anywhere and (not isinstance(name, str) or not moduleclone.NAME_RE.match(name) or
                             not name.startswith("DLL_")):
            raise PatchError("%s: an enemy module's name, DLL_ and five letters or digits" % w)
        if not isinstance(e, dict) or set(e) - ENEMY_KIT_ENEMY_KEYS:
            raise PatchError("%s: {%s}" % (w, ", ".join(sorted(ENEMY_KIT_ENEMY_KEYS))))
        if not isinstance(e.get("template"), str) or moduleclone.TEMPLATES.get(e["template"]) is None or                 moduleclone.template_kind(e["template"]) != "enemy":
            raise PatchError("%s: template is one of %s" % (w, ", ".join(t for t in moduleclone.TEMPLATES
                                                                         if moduleclone.template_kind(t) == "enemy")))
        stats = e.get("stats")
        if not isinstance(stats, dict) or set(stats) - set(KIT_STAT_KEYS) or "hp" not in stats:
            raise PatchError("%s: stats {%s}" % (w, ", ".join(KIT_STAT_KEYS)))
        voice = e.get("voice")
        if voice is not None and not (isinstance(voice, str) and re.match(r"^[A-Z0-9_]{1,40}\Z", voice)):
            raise PatchError("%s: voice is a sound bank's name or null" % w)
        if not isinstance(e.get("kit_shots", []), list) or not all(isinstance(x, str) for x in e.get("kit_shots", [])):
            raise PatchError("%s: kit_shots is a list of names from enemy_kit.shots" % w)
        enemies[name] = {"title": _str(e.get("title", ""), w + " title", 60), "desc": _desc(e.get("desc", ""), w + " desc"),
                         "boss": bool(e.get("boss", False)), "template": e["template"], "slot": slot(e.get("slot"), w),
                         "stats": json.loads(json.dumps(stats)), "voice": voice, "kit_shots": list(e.get("kit_shots") or [])}
    for name, v in shots.items():
        if anywhere:
            shot_slots[name] = None
            continue
        if not isinstance(name, str) or not re.match(r"^dllshot[A-Za-z0-9]{1,13}\Z", name):
            raise PatchError("enemy_kit.shots: %r is not a shot module's name (dllshot and letters or digits)" % (name,))
        if name.lower() in {x.lower() for x in shot_slots}:
            raise PatchError("enemy_kit.shots: %s is listed twice (names are the same in any letter case)" % name)
        if re.fullmatch(r"dllshot[A-Za-z0-9]{5}", name) and name not in moduleclone.KIT:
            raise PatchError("enemy_kit.shots: %s: dllshot + 5 letters is the shot module name of an enemy made from "
                             "scratch (the CotM kit's seven excepted): use 1-4 or 6-13 letters" % name)
        shot_slots[name] = slot(v, "enemy_kit.shots.%s" % name)
    for name, e in enemies.items():
        if any(x not in shot_slots for x in e["kit_shots"]):
            raise PatchError("enemy_kit.enemies.%s: kit_shots are names from enemy_kit.shots" % name)
    for r in recipes:   # (a module-clone recipe's module is one of the kit's, at the slot and template the kit names)
        if r["kind"] != "module-clone":
            continue
        q = r["params"]
        mine = enemies.get(q["name"]) or ({"slot": shot_slots[q["name"]], "template": q["template"]}
                                          if q["name"] in shot_slots else None)
        if mine is None or mine["slot"] != q.get("slot") or mine["template"] != q["template"]:
            raise PatchError("enemy_kit.recipes: module-clone %s is not one of the kit's modules at that slot and "
                             "template" % q["name"])
    items = kit.get("items", [])
    if not isinstance(items, list) or not all(
            isinstance(x, dict) and isinstance(x.get("type"), int) and isinstance(x.get("index"), int) and
            isinstance(x.get("name"), dict) for x in items):
        raise PatchError("enemy_kit.items: a list of {type, index, name: {lang: text}}")
    tpl = kit.get("templates", [])
    if not isinstance(tpl, list) or any(isinstance(x, bool) or not isinstance(x, int) or not 1 <= x <= 99 for x in tpl):
        raise PatchError("enemy_kit.templates: the official DLC numbers the modules are cloned from")
    files = kit.get("files", {})   # (the kit's art and sounds the mod carries: {path in the kit: file in the mod})
    if not isinstance(files, dict):
        raise PatchError("enemy_kit.files: {path in the kit: the mod's file}")
    for path, src in files.items():
        m = (KIT_FILE_ANY_RE if anywhere else KIT_FILE_RE).match(path) if isinstance(path, str) else None
        if not m or m.group("e") not in enemies:
            raise PatchError("enemy_kit.files: %r is not a portrait, sprite or sound file of one of the kit's enemies" %
                             (str(path)[:60],))
        if not isinstance(src, str) or not src.startswith("files/") or src not in names:
            raise PatchError("enemy_kit.files: %s is the mod's file %r, which the mod does not carry" % (path, str(src)[:60]))
    return {"package": kit["package"], "recipes": recipes, "enemies": enemies, "shots": shot_slots,
            "items": json.loads(json.dumps(items)), "templates": sorted(set(tpl)), "files": dict(files),
            **({"any_address": True} if anywhere else {})}


KIT_COUNTS = (("enemies", 16), ("shots", 16), ("recipes", 16), ("items", 64), ("files", 400))   # (of a kit with slots, on a game
#                                                                             without behaviourmod.GROWN_FEATURE)


def kit_grown_needs(kit):
    """behaviourmod.grown_needs for a parsed enemy_kit block (None: none) with slots; one without needs the feature anyway."""
    if not kit or kit.get("any_address"):
        return []
    return ["%d enemy kit %s (%d)" % (len(kit[k]), k, most) for k, most in KIT_COUNTS if len(kit[k]) > most]


def _module_features(p):
    """A mod whose enemies and shots have no slot: the OpenHoD features its needs_features must list (an engine without them
    refuses the whole mod for the unknown lines, or never finds its shots), and api 2's added. Raises PatchError."""
    kit, bh = p["enemy_kit"] or {}, p["behaviour"] or {}
    if not kit.get("any_address"):   # (a behaviour entry without a slot names the kit's module: there is a kit)
        return
    want = behaviourmod.module_features(bh.get("enemies") or []) or [behaviourmod.MODULE_FEATURE]
    for f in want:
        if f not in p["needs_features"]:
            raise PatchError('needs_features must list "%s": %s without a slot run in OpenHoD builds with it only' % (
                f, "shots" if f == behaviourmod.SHOTS_FEATURE else "enemies and shots"))
    if bh and bh["api"] >= behaviourmod.VALUES_API:   # (as a format 2 mod's: mod2check)
        bh["mod_uuid"] = p["uuid"].replace("-", "").lower()
        p["needs_features"] = sorted(set(p["needs_features"]) | {behaviourmod.VALUES_FEATURE})
    if not ENEMY_BY_MODULE:
        raise PatchError("its enemies have no slot, which these tools can't install yet: update the tools when a version "
                         "that can is out, or give every enemy and shot a slot")


def kit_builds(m):
    """[(what, build)] of a parsed manifest's enemy kit recipes (audit A1: checked like a package's make recipes)."""
    return [("enemy_kit recipe %s" % r["kind"], {"kind": r["kind"], "params": r["params"], "output": None})
            for r in (m.get("enemy_kit") or {}).get("recipes") or []]


GITHUB_REPO_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})/[A-Za-z0-9._-]{1,100}\Z")
ASSET_RE = re.compile(r"^[^\x00-\x1f/\\]{1,200}\.hodmod\Z", re.I)


def parse_published(v):
    """A manifest's "published" block -> {"github": "owner/repo", "asset": name or None}, or None without one. Raises
    PatchError for one that isn't right (modloader/modupdates.py reads it)."""
    if v is None:
        return None
    if not isinstance(v, dict) or set(v) - {"github", "asset"} or not isinstance(v.get("github"), str) or \
            not GITHUB_REPO_RE.match(v["github"]) or v["github"].split("/")[1] in (".", ".."):
        raise PatchError('published: {"github": "owner/repo", "asset": "file.hodmod" (optional)}: a public GitHub '
                         'repository whose releases carry the mod')
    a = v.get("asset")
    if a is not None and (not isinstance(a, str) or not ASSET_RE.match(a)):
        raise PatchError("published.asset: the release file's name, ending in .hodmod")
    return {"github": v["github"], "asset": a}


def parse_manifest(m, names=(), frozen=None):
    """The manifest checked and normalised (bytes as bytes, numbers as ints); raises PatchError. frozen: {entry path:
    uuid}, the migration UUIDs the Mod Loader's catalog froze for an item or package without its own uuid (a mod
    without a top-level "uuid" is refused: "item/<kind>/<id>", "package/<id>" are no longer reached)."""
    if not isinstance(m, dict) or m.get("format") != FORMAT:
        raise PatchError("not a .hodmod manifest")
    if type(m.get("format_version")) is int and m["format_version"] == 2:   # (the format with no slot numbers: read and
        from . import hodmod2, mod2check   # checked by its own module, so an author sees what is wrong)
        try:
            mod = hodmod2.parse(m, names)
        except hodmod2.Mod2Error as e:
            raise PatchError("hodmod.json %s" % e) from None
        return mod2check.shim(mod)   # (every key below, empty, and "mod2": the Mod)
    if m.get("format_version") != FORMAT_VERSION:
        made = version.describe(version.read_made_with(m.get("made_with")))
        fv = m.get("format_version")
        if isinstance(fv, int) and not isinstance(fv, bool) and fv > FORMAT_VERSION:
            raise PatchError("made for a newer Mod Loader (format %r%s): update the tools" % (fv, ", made with " + made if made else ""))
        raise PatchError("not a supported .hodmod (format %r)" % (fv,))
    m = neutral(m)
    p = {"id": m.get("id"), "version": _num(m.get("version", 1), "version", 1, 10 ** 6)}
    if not isinstance(p["id"], str) or not ID_RE.match(p["id"]):
        raise PatchError("id: lower-case letters, digits and -")
    needs = m.get("needs")
    if not isinstance(needs, list) or not needs or not all(isinstance(x, str) for x in needs):
        raise PatchError("needs: the list of Mod Loader functions this mod uses (%s)" % ", ".join(CAPABILITIES))
    unknown = [x for x in needs if x not in CAPABILITIES]
    if unknown:
        raise PatchError("needs %s, which this Mod Loader does not have: update the tools" % ", ".join(unknown))
    p["needs"] = sorted(set(needs))
    p["title"] = _str(m.get("title", p["id"]), "title", 80) or p["id"]
    p["summary"] = _str(m.get("summary", ""), "summary", 600)
    p["author"] = _str(m.get("author", ""), "author", 80)
    has_uuid = m.get("uuid") is not None
    if has_uuid:
        p["uuid"], p["uuid_from"] = _idn(identity.parse, m["uuid"], "uuid"), "stored"
    else:   # (made before UUIDs: not read since 2026-12-06; the author writes the UUID in, identity.py --migrate)
        raise PatchError("mod %s has no uuid: a .hodmod without a \"uuid\" no longer loads (it was made for an older "
                         "version of the tools). Add one to hodmod.json: `identity.py --migrate <file>` prints the "
                         "uuid the old rules gave it (the mod keeps its identity), `identity.py --mint` makes a new "
                         "one" % identity._show(p["id"]))
    p["made_with"] = version.read_made_with(m.get("made_with"))   # (None for mods from before it was written)
    p["published"] = parse_published(m.get("published"))   # (None: no update check)
    p["online"] = m.get("online", "same-set")
    if p["online"] not in ("same-set", "local-only", "safe"):
        raise PatchError("online is same-set, local-only or safe")
    b = m.get("backup", [])
    if not isinstance(b, list) or any(x not in BACKUPS for x in b):
        raise PatchError("backup: what the loader backs up each time the mod is turned on (%s)" % ", ".join(BACKUPS))
    p["backup"] = sorted(set(b))
    p["warning"] = _str(m.get("warning", ""), "warning", 600)   # (shown before it is turned on)
    for k in ("touches", "requires", "conflicts"):
        v = m.get(k, [])
        if not isinstance(v, list) or len(v) > 32:
            raise PatchError("%s: a list" % k)
        p[k] = [_str(x, k, 80) for x in v]
    # (mods by UUID, §5: a newer loader reads only these when present; requires / conflicts, mod ids, stay for older
    # loaders and are read only without them, as legacy names)
    p["depends"] = _links(m["depends"], "depends", p["uuid"], "depends") if m.get("depends") is not None else None
    p["conflicts_with"] = _links(m["conflicts_with"], "conflicts_with", p["uuid"], "conflicts_with") \
        if m.get("conflicts_with") is not None else None
    both = {d["uuid"] for d in p["depends"] or []} & {d["uuid"] for d in p["conflicts_with"] or []}
    if both:
        raise PatchError("depends and conflicts_with both name %s" % identity.short(min(both)))
    p["load_after"] = _links(m["load_after"], "load_after", p["uuid"], "load_after") if m.get("load_after") is not None else []
    p["load_before"] = _links(m["load_before"], "load_before", p["uuid"], "load_before") \
        if m.get("load_before") is not None else []
    both = {d["uuid"] for d in p["load_after"]} & {d["uuid"] for d in p["load_before"]}
    if both:
        raise PatchError("load_after and load_before both name %s" % identity.short(min(both)))
    both = {d["uuid"] for d in p["load_after"] + p["load_before"]} & {d["uuid"] for d in p["conflicts_with"] or []}
    if both:
        raise PatchError("load_after / load_before and conflicts_with both name %s" % identity.short(min(both)))
    nf = m.get("needs_features", [])
    if not isinstance(nf, list) or len(nf) > 32 or any(
            not isinstance(x, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,47}", x) for x in nf):
        raise PatchError("needs_features: a list of up to 32 OpenHoD feature names (lower case, digits, '-')")
    p["needs_features"] = sorted(set(nf))
    bb = m.get("behaviour")
    if isinstance(bb, dict) and bb.get("spawn") and behaviourmod.SPAWN_FEATURE not in nf:
        # (its behaviour.txt gets "spawn" lines, which only an OpenHoD build with the feature reads: any other engine
        #  refuses the whole mod for an unknown line)
        raise PatchError('behaviour.spawn: needs_features must list "%s" (only OpenHoD builds with run-time spawns read '
                         'the spawn lines)' % behaviourmod.SPAWN_FEATURE)
    if isinstance(bb, dict) and behaviourmod.MECHANICS_FEATURE not in nf and any(
            isinstance(c, dict) and c.get("mechanics") for c in (bb["characters"].values() if isinstance(
                bb.get("characters"), dict) else ())):
        # (an older build ignores the key: the character would lose the mechanic without a word)
        raise PatchError('behaviour.characters: a character with "mechanics" needs "%s" in needs_features (an OpenHoD '
                         'build without it does nothing with them)' % behaviourmod.MECHANICS_FEATURE)
    if isinstance(bb, dict) and behaviourmod.CASTS_FEATURE not in nf and any(
            isinstance(c, dict) and isinstance(c.get("mechanics"), list) and behaviourmod.casts_used(c["mechanics"])
            for c in (bb["characters"].values() if isinstance(bb.get("characters"), dict) else ())):
        # (a build without the cast router runs none of those groups: the character would cast nothing)
        raise PatchError('behaviour.characters: a character with a group that casts (souls, glyphs, spells ... of another '
                         'character) needs "%s" in needs_features (an OpenHoD build without it casts nothing for them)'
                         % behaviourmod.CASTS_FEATURE)
    if isinstance(bb, dict) and behaviourmod.ARTS_FEATURE not in nf and any(
            isinstance(c, dict) and isinstance(c.get("mechanics"), list) and behaviourmod.arts_used(c["mechanics"])
            for c in (bb["characters"].values() if isinstance(bb.get("characters"), dict) else ())):
        raise PatchError('behaviour.characters: a character with weapon skills or martial arts of another character needs '
                         '"%s" in needs_features (an OpenHoD build without it never starts them)' % behaviourmod.ARTS_FEATURE)
    if isinstance(bb, dict) and behaviourmod.MECHANICS_FEATURE not in nf and any(
            isinstance(c, dict) and isinstance(c.get("borrow"), list) and len(c["borrow"]) > 4
            for c in (bb["characters"].values() if isinstance(bb.get("characters"), dict) else ())):
        # (the limit was 4 before that feature: an older build refuses the whole mod)
        raise PatchError('behaviour.characters: a character with more than 4 "borrow" moves needs "%s" in needs_features '
                         '(an OpenHoD build without it takes 4)' % behaviourmod.MECHANICS_FEATURE)
    lim = m.get("loader", {})
    if not isinstance(lim, dict):
        raise PatchError("loader: an object")
    p["loader"] = {}
    if "max_stages" in lim:
        p["loader"]["max_stages"] = _num(lim["max_stages"], "loader.max_stages", 32, 99)
    if "max_packages" in lim:
        p["loader"]["max_packages"] = _num(lim["max_packages"], "loader.max_packages", 31, 99)
    if "shared_chapters" in lim:
        if not isinstance(lim["shared_chapters"], bool):
            raise PatchError("loader.shared_chapters: true or false")
        p["loader"]["shared_chapters"] = lim["shared_chapters"]
    opts = m.get("options", [])
    if not isinstance(opts, list) or len(opts) > 24:   # (8 up to 2026-12-05: an older Mod Loader refuses more)
        raise PatchError("options: a list of up to 24")
    p["options"] = []
    for o in opts:
        if not isinstance(o, dict) or not OPT_RE.match(str(o.get("id", ""))):
            raise PatchError("option id: letters, digits, _ and -")
        ch = o.get("choices", [])
        if not isinstance(ch, list) or not 1 <= len(ch) <= 8:
            raise PatchError("option %s: 1 to 8 choices" % o["id"])
        choices = [{"value": _str(c.get("value"), "choice", 40), "label": _str(c.get("label", c.get("value")), "choice", 80)}
                   for c in ch if isinstance(c, dict)]
        values = [c["value"] for c in choices]
        if len(choices) != len(ch) or not all(COND_RE.match("x=" + v) for v in values) or o.get("default") not in values:
            raise PatchError("option %s: choices {value, label} and a default among them" % o["id"])
        if any(q["id"] == o["id"] for q in p["options"]):
            raise PatchError("option %s: two options have this id" % o["id"])
        p["options"].append({"id": o["id"], "label": _str(o.get("label", o["id"]), "label", 80), "choices": choices,
                             "default": o["default"]})
    bl = m.get("builds", [])
    if not isinstance(bl, list) or len(bl) > 16:
        raise PatchError("builds: a list")
    p["builds"] = []
    for b in bl:
        if not isinstance(b, dict) or b.get("family") not in FAMILIES:
            raise PatchError("builds: {name, family (%s), sha256, tested}" % ", ".join(FAMILIES))
        sha = str(b.get("sha256", "")).lower()
        if sha and not SHA_RE.match(sha):
            raise PatchError("builds: sha256 is 64 hex digits")
        p["builds"].append({"name": _str(b.get("name"), "build name", 60), "family": b["family"], "sha256": sha,
                            "tested": bool(b.get("tested"))})
    icons = declared_icons(m.get("overlays"))   # ({"icon": id} references: the tested cells)
    p["icons"] = {k: {"sheet": sh, "cell": c} for k, (sh, c) in icons.items()}
    tested_cells = {k: c for k, (_sh, c) in icons.items()}
    it = m.get("item_slots")
    p["item_slots"] = None
    icon_sets = []   # (per item: [(index in its "set", icon id)])
    if isinstance(it, list):
        for x in it:
            sets = x.get("set") if isinstance(x, dict) else None
            refs = [(n, f[2]["icon"]) for n, f in enumerate(sets) if isinstance(f, list) and len(f) == 3 and
                    _is_icon_ref(f[2])] if isinstance(sets, list) else []
            icon_sets.append(refs)
        it = [dict(x, set=_sub_icons(x["set"], tested_cells, "item %s set" % x.get("id")))
              if isinstance(x, dict) and isinstance(x.get("set"), list) and _has_icon_refs(x["set"]) else x for x in it]
    if it is not None:   # (hodlib/itemslots.py: items numbered by the Mod Loader at each start)
        if itemslots.CAPABILITY not in p["needs"]:
            raise PatchError("item_slots: uses %s without naming it in needs" % itemslots.CAPABILITY)
        try:   # ("uuid" is this module's: itemslots reads the rest)
            p["item_slots"] = itemslots.parse_block([{k: v for k, v in x.items() if k != "uuid"}
                                                     if isinstance(x, dict) else x for x in it]
                                                    if isinstance(it, list) else it, "item_slots")
        except itemslots.ItemError as e:
            raise PatchError(str(e)) from None
        for item, refs in zip(p["item_slots"], icon_sets):
            if refs:   # (this start's cells go in at the loader's item step: hodmods.item_step)
                item["icon_sets"] = refs
        for x, item in zip(it, p["item_slots"]):
            item["uuid"], item["uuid_from"] = _entry_uuid(
                x, "item/%s/%s" % (item["kind"], item["id"]), has_uuid,
                lambda: identity.migrate_item(p["uuid"], item["kind"], item["id"]), frozen, "item %s" % item["id"])
    elif itemslots.CAPABILITY in p["needs"]:
        raise PatchError("needs %s, but has no item_slots block" % itemslots.CAPABILITY)
    m = _translate_refs(m, {it["id"]: it["uuid"] for it in p["item_slots"] or []}, has_uuid, p["id"])
    ch = m.get("characters")   # (hodlib/charseats.py: characters seated at ids 12-15 at each start)
    p["characters"] = _characters(ch, p, has_uuid) if ch is not None else None
    cl = m.get("character_layout")   # (hodlib/charlayout.py: skill sets and slot groups an OpenHoD build reads)
    if (cl is not None) != (charlayout.CAPABILITY in p["needs"]):
        raise PatchError("character_layout: a mod with one names %s in needs, and only such a mod" %
                         charlayout.CAPABILITY)
    try:
        p["character_layout"] = charlayout.parse(cl, [c["uuid"] for c in p["characters"] or []]) \
            if cl is not None else None
    except charlayout.LayoutError as e:
        raise PatchError(str(e)) from None
    for item in p["item_slots"] or []:   # (an item's "characters": checked as the seat registry checks references,
        if item.get("characters"):       # resolved per start by itemslots.seat_bits: HOST_CARDS_RE P1)
            try:
                charseats.ref_uuids(item["characters"], p["characters"], "item %s characters" % item["id"])
            except charseats.SeatError as e:
                raise PatchError(str(e)) from None

    def probe(v, what, need_tested=False):   # (references checked with the numbers the mod was made with:
        try:                                 # characters first, then items)
            v = charseats.probe(v, p["characters"], what)
        except charseats.SeatError as e:
            raise PatchError(str(e)) from None
        try:
            return itemslots.probe(v, p["id"], p["item_slots"], what, need_tested)
        except itemslots.ItemError as e:
            raise PatchError(str(e)) from None
    ov = m.get("overlays", [])
    if not isinstance(ov, list) or len(ov) > MAX_OVERLAYS:
        raise PatchError("overlays: a list of up to %d" % MAX_OVERLAYS)
    p["overlays"] = []
    if ov and "file-overlay" not in p["needs"]:
        raise PatchError("overlays: uses file-overlay without naming it in needs")
    for o in ov:
        if not isinstance(o, dict):
            raise PatchError("overlays: objects")
        oid = _str(o.get("id", ""), "overlay id", 40)
        if any(q["id"] == oid for q in p["overlays"]):
            raise PatchError("overlay %s: two overlays have this id" % oid)
        tgt = _data_path(o.get("target"), "overlay %s target" % oid, dlc=True)
        if tgt.endswith(aotcache.NATIVE_EXTS):   # (a .hodmod never hands the game native code, carried or built)
            raise PatchError("overlay %s: its target %s is native code (.dll, .exe, .o and .aot files never come from "
                             "a .hodmod: game modules are made on the player's PC)" % (oid, tgt))
        if split_dlc(tgt) and (o.get("file") is not None or not isinstance(o.get("build"), dict)
                               or not isinstance(o["build"].get("kind"), str) or
                               o["build"]["kind"] not in tuple(RECIPE_TARGETS) + RESOURCE_RECIPES + ("opd-append",)):
            raise PatchError("overlay %s: an official DLC file is only made by a table-edit, opd-append or resource "
                             "recipe (where that kind puts it): from the player's own copy, never a carried file" % oid)
        f, build = o.get("file"), o.get("build")
        if (f is None) == (build is None):
            raise PatchError("overlay %s: either a file it carries or a build recipe, one of the two" % oid)
        if f is not None and (not isinstance(f, str) or not f.startswith("files/") or ".." in f or f not in names):
            raise PatchError("overlay %s: its file must be in the patch under files/" % oid)
        raw = None
        if isinstance(build, dict) and (_has_refs(build.get("params")) or _has_icon_refs(build.get("params"))):
            if build.get("kind") not in RECIPE_TARGETS:
                raise PatchError("overlay %s: item, character and icon references go in table-edit recipes' params "
                                 "only" % oid)
            raw = build["params"]
            build = dict(build, params=probe(_sub_icons(raw, tested_cells, "overlay %s" % oid), "overlay %s" % oid,
                                             True))
        if build is not None:
            build = _recipe(build, "overlay %s build" % oid, tgt)
            if recipe_capability(build["kind"], build.get("params")) not in p["needs"]:
                raise PatchError("overlay %s: uses %s without naming it in needs" % (
                    oid, recipe_capability(build["kind"], build.get("params"))))
        new = o.get("new", False)
        if not isinstance(new, bool):
            raise PatchError("overlay %s: new is true or false" % oid)
        res_kind = bool(build and build["kind"] in RESOURCE_RECIPES)
        if res_kind:   # (the kind decides whether its output is a new file or one of the game's, changed)
            if new != resrecipes.output(build["kind"], build["params"], build["output"])[2]:
                raise PatchError("overlay %s: %s's %s is %s" % (oid, build["kind"], build["output"],
                                                               "a new file: give it new: true" if not new else
                                                               "the game's own file, changed: no new"))
        elif new != bool(build and recipes.makes_new(build["kind"], build.get("params") or {})):   # (a new file is
            # made from other files only, and such a recipe would throw a game file's own bytes away: new files only)
            raise PatchError("overlay %s: %s" % (oid, "a new file (new: true) is made by a %s recipe (table-row not in "
                                                      "append mode)" % " or ".join(NEW_RECIPES + RESOURCE_RECIPES) if new
                                                 else "a %s recipe makes a new file: give it new: true" % build["kind"]))
        if new and not res_kind and (not split_dlc(tgt) or
                                     any(not sha for _rel, sha in recipes.sources(build["kind"], build["params"]))):
            raise PatchError("overlay %s: a new file goes inside an official DLC package (dlc:NN/...), and its recipe "
                             "names the sha256 of the file it is made from (from_sha256)" % oid)
        es, ns = str(o.get("expect_sha256", "")).lower(), str(o.get("sha256", "")).lower()
        if not SHA_RE.match(ns) or (es if new else not SHA_RE.match(es)):
            raise PatchError("overlay %s: %s" % (oid, "sha256 is 64 hex digits, and a new file has no expect_sha256 (the "
                                                       "game has no copy of it)" if new else
                                                       "expect_sha256 and sha256 are 64 hex digits")
                             + " (write 64 zeros for now; `hodtools build-hashes <file.hodmod>` then writes the real hashes its "
                               "recipes make)")
        p["overlays"].append({"id": oid, "file": f, "build": build, "target": tgt, "expect_sha256": es, "sha256": ns,
                              "new": new, "if": _conds(o.get("enabled_if"), "overlay %s enabled_if" % oid)})
        if raw is not None:   # (the params as written: check(slots=) resolves them for each start)
            p["overlays"][-1]["raw_params"] = raw
    rs = m.get("resources")
    p["resources"] = None
    if rs is not None:   # (hodlib/resources.py: files from the player's own dumps of other games)
        if "resources" not in p["needs"]:
            raise PatchError("resources: uses resources without naming it in needs")
        try:
            resources.parse(rs)
        except resources.ResourceError as e:
            raise PatchError(str(e)) from None
        p["resources"] = rs
    elif "resources" in p["needs"]:
        raise PatchError("needs resources, but has no resources block")
    pk = m.get("packages")
    p["packages"], p["character"] = [], False
    if pk is not None:   # (hodlib/modpackage.py: the mod's own DLC packages, installed like chapters)
        if "packages" not in p["needs"]:
            raise PatchError("packages: uses packages without naming it in needs")
        pk, raw_make = _package_refs(pk, probe)   # (a def-clone's item references: the numbers the mod was made with
        #                                            here, this start's in check(slots=): plan["make_params"])
        try:   # ("uuid" is this module's: modpackage reads the rest)
            p["packages"] = modpackage.parse([{k: v for k, v in x.items() if k != "uuid"} if isinstance(x, dict) else x
                                              for x in pk] if isinstance(pk, list) else pk, names)
        except modpackage.ModPackageError as e:
            raise PatchError(str(e)) from None
        for s, raws in zip(p["packages"], raw_make):
            for rel, raw in raws.items():
                s["make"][rel]["raw_params"] = raw
        for x, s in zip(pk, p["packages"]):
            s["uuid"], s["uuid_from"] = _entry_uuid(x, "package/%s" % s["id"], has_uuid,
                                                    lambda: identity.migrate_package(p["uuid"], s["id"]), frozen,
                                                    "package %s" % s["id"])
        character = any(s.get(CHARACTER_PACKAGES) is not None for s in p["packages"])
        host = any(r["kind"] == "def-clone" and r["params"].get("host")   # (a host character's package: the same
                   for s in p["packages"] for r in s["make"].values())    # player character without a native module
        #                                                                   of its own; its equipment bits, §12g)
        if character or host:   # (the one exception, the module docstring: a player character's tables and proxy
            # features, never memory or code writes)
            if m.get("groups") or set(p["needs"]) & {"memory-patch", "code-patch"}:
                raise PatchError("a mod whose package brings a player character may also change game files and use "
                                 "HoD proxy features, but never game code or memory (no groups)")
        elif p["overlays"] or m.get("groups") or m.get("features") or \
                (p["item_slots"] and m.get("enemy_kit") is None) or \
                set(p["needs"]) & ({"memory-patch", "code-patch", "file-overlay", "sprite-edit", "table-edit"} |
                                   (set(FEATURES) - ENGINE_FEATURES)):   # (behaviour scripts may claim a package's rows;
            # an enemy kit's item_slots items are its enemies' drops, souls and spells: enemy_kit is built-in only)
            raise PatchError("packages are only for content that works on its own in the game (such as music or some "
                             "characters): a mod with packages can't also change game code, memory or files (only one "
                             "whose package brings a player character, with a player_module or on a character host, may change game "
                             "files)")
        p["character"] = character
        if any(s["add"] for s in p["packages"]) and not p["resources"]:
            raise PatchError("packages: files added from resources need a resources block")
        declared = {f.get("name") for f in (p["resources"] or {}).get("files", []) if isinstance(f, dict)}
        for s in p["packages"]:
            for rel, name in s["add"].items():
                if name not in declared:
                    raise PatchError("package %s add %s: res:%s is not one of the mod's resources" % (s["id"], rel, name))
    elif "packages" in p["needs"]:
        raise PatchError("needs packages, but has no packages block")
    p["enemy_kit"] = _enemy_kit(m["enemy_kit"], p, names) if m.get("enemy_kit") is not None else None
    if p["characters"] is not None:
        _character_records(ch, p["characters"], p)
    fs = m.get("features", [])
    if not isinstance(fs, list) or len(fs) > len(FEATURES):
        raise PatchError("features: a list of up to %d" % len(FEATURES))
    p["features"] = []
    for f in fs:
        if not isinstance(f, dict) or f.get("id") not in FEATURES or f["id"] in ENGINE_FEATURES:
            raise PatchError("features: {id: one of %s, families}" % ", ".join(x for x in FEATURES
                                                                              if x not in ENGINE_FEATURES))
        if f["id"] not in p["needs"]:
            raise PatchError("feature %s: name it in needs" % f["id"])
        fams = f.get("families")
        if not isinstance(fams, list) or not fams or any(x not in FAMILIES for x in fams):
            raise PatchError("feature %s: families from %s" % (f["id"], ", ".join(FAMILIES)))
        if any(x["id"] == f["id"] for x in p["features"]):
            raise PatchError("feature %s: named twice" % f["id"])
        raw = f.get("settings") if _has_refs(f.get("settings")) else None
        st = hub_settings(f["id"], probe(raw, "feature %s settings" % f["id"]) if raw is not None else f.get("settings"))
        data = _feature_data(f, p["needs"])
        p["features"].append(dict({"id": f["id"], "families": sorted(set(fams))}, **({"settings": st} if st else {}),
                                  **({"data": data} if data else {}), **({"raw_settings": raw} if raw else {})))
    bh = m.get("behaviour")
    p["behaviour"] = None
    if bh is not None:   # (hodlib/behaviourmod.py: scripts for the HoD proxy's behaviour engine)
        if "behaviour" not in p["needs"]:
            raise PatchError("behaviour: uses behaviour without naming it in needs")
        bh_items, raw_rows = None, None
        by_item = isinstance(bh, dict) and isinstance(bh.get("rows"), list) and             any(isinstance(r, dict) and "item" in r for r in bh["rows"])   # (rows named by item: {"item", "default"})
        if isinstance(bh, dict) and ("items" in bh or by_item):
            bh = dict(bh)
            bh_items = bh.pop("items", None)
            if bh_items is not None and (not isinstance(bh_items, dict) or not 1 <= len(bh_items) <= 64 or
                                         not all(isinstance(k, str) and behaviourmod.ID_RE.match(k) and
                                                 (itemslots.is_ref(v) or itemslots.is_official(v))
                                                 for k, v in bh_items.items())):
                raise PatchError("behaviour.items: {local name: {\"item\": ...} or {\"official\": index, "
                                 "\"kind\": ...}} for up to 64 items")
            if bh_items is not None:
                for k, v in bh_items.items():
                    if itemslots.is_official(v):   # (one of the game's own items: nothing to number or resolve)
                        try:
                            itemslots.official_info(v, "behaviour.items.%s" % k)
                        except itemslots.ItemError as e:
                            raise PatchError(str(e)) from None
                probe({k: v for k, v in bh_items.items() if itemslots.is_ref(v)}, "behaviour.items")
            if by_item:
                raw_rows = bh["rows"]
                bh["rows"] = _item_rows(raw_rows, lambda v, w: probe(v, w), p["id"], p["item_slots"])
        try:
            kit = p.get("enemy_kit")
            anywhere = bool(kit and kit.get("any_address"))
            p["behaviour"] = behaviourmod.parse_block(bh, names, FAMILIES, dict(kit["shots"], **{
                n: e["slot"] for n, e in kit["enemies"].items()}) if kit and not anywhere else None,
                {"enemies": list(kit["enemies"]), "shots": list(kit["shots"])} if anywhere else None)
            behaviourmod.builder_off(p["behaviour"].get("characters"), m.get("charparts"))
            _behaviour_builds(p["behaviour"], p["needs"])   # (data and bins a resource recipe makes: audit C3)
            _behaviour_computed(p["behaviour"], {f["id"] for f in p["features"]}, p.get("packages") or ())
            if bh_items is not None:
                behaviourmod.fits(p["behaviour"], items=True)
        except behaviourmod.BehaviourError as e:
            raise PatchError(str(e)) from None
        for i, mo in enumerate(p["behaviour"].get("motions") or []):   # (spec "Base-module motions": its values as a
            w = "behaviour.motions[%d].anim" % i                         # group write's, resolved at each start)

            def value(v, w=w):
                if isinstance(v, dict):   # {"overlay": id, "new_anim": k}: the number its recipe gave that animation
                    o = next((o for o in p["overlays"] if o["id"] == v["overlay"] and o["build"]
                              and o["build"]["kind"] == "opd-append"), None)
                    if not o:
                        raise PatchError("%s: %s is not one of this mod's opd-append recipes" % (w, v["overlay"]))
                    return {"overlay": o["id"], "new_anim": _num(v["new_anim"], w + " new_anim", 0,
                                                                 len(o["build"]["anims"]) - 1)}
                return v
            raw = mo["anim"]
            mo["values"] = [(_write_conds(c, w + " condition", p["resources"]), value(v)) for c, v in raw.items()] \
                if isinstance(raw, dict) and "new_anim" not in raw else [([], value(raw))]
        _host_records(p)   # (first: a host entry names one of the mod's own characters)
        for name, ref in (p["behaviour"]["characters"] or {}).items():   # (a character reference each, whole: the
            w = "behaviour.characters.%s" % name                         # data file gives every form of its seat)
            if set(ref) & {"as", "plus"}:
                raise PatchError("%s: {character, name, tested} (the data file has its id, bit, index and base)" % w)
            probe(_ref_only(ref, "id"), w)
        for key in ("menu_icons", "menu_labels"):   # (a character named by reference: one of the mod's own, its id)
            for i, ic in enumerate((p["behaviour"].get("kinds") or {}).get(key) or []):
                for c in ic["characters"]:
                    if isinstance(c, dict):
                        probe(c, "behaviour.%s[%d].characters" % (key, i))
        if bh_items is not None:
            p["behaviour"]["items"] = bh_items
        if raw_rows is not None:
            p["behaviour"]["raw_rows"] = raw_rows
        if p["behaviour"]["scripts"]:   # (a block with only kinds runs no script: no engine feature, no Debug switch)
            if any(o["id"] == behaviourmod.DEBUG_OPTION for o in p["options"]):
                raise PatchError("option %s: the Mod Loader's own (the Debug switch)" % behaviourmod.DEBUG_OPTION)
            p["features"].append({"id": "behaviour", "families": p["behaviour"]["families"]})   # (the HoD proxy runs it)
            p["options"].append(behaviourmod.debug_option())
        if p["behaviour"]["kinds"]:   # (engine kinds: the loader merges them and writes HOD_FEATURE_DATA\kinds\)
            p["features"].append({"id": "kinds", "families": p["behaviour"]["families"]})
    elif "behaviour" in p["needs"]:
        raise PatchError("needs behaviour, but has no behaviour block")
    else:
        _host_records(p)   # (a def cloned from a host still needs its host entry)
    stt = m.get("stage_time")
    p["stage_time"] = None
    if stt is not None:   # (hodlib/stagetime.py: the Mod Loader sets the chapters' time limits as their stages start)
        if "stage-time" not in p["needs"]:
            raise PatchError("stage_time: uses stage-time without naming it in needs")
        fams = stt.get("families") if isinstance(stt, dict) else None
        if not isinstance(stt, dict) or set(stt) - {"families"} or not isinstance(fams, list) or not fams or \
                any(x not in FAMILIES for x in fams):
            raise PatchError("stage_time: {families: from %s}" % ", ".join(FAMILIES))
        if p["packages"]:
            raise PatchError("stage_time: a mod with packages can't also change the game while it runs")
        p["stage_time"] = {"families": sorted(set(fams))}
    elif "stage-time" in p["needs"]:
        raise PatchError("needs stage-time, but has no stage_time block")
    sva = m.get("survival_arena")
    p["survival_arena"] = None
    if sva is not None:   # (hodlib/survivalarena.py: the Mod Loader swaps the arena in while the game is in Survival)
        if "survival-arena" not in p["needs"]:
            raise PatchError("survival_arena: uses survival-arena without naming it in needs")
        fams = sva.get("families") if isinstance(sva, dict) else None
        if not isinstance(sva, dict) or set(sva) - {"families"} or not isinstance(fams, list) or not fams or \
                any(x not in FAMILIES for x in fams):
            raise PatchError("survival_arena: {families: from %s}" % ", ".join(FAMILIES))
        if p["packages"]:
            raise PatchError("survival_arena: a mod with packages can't also change the game while it runs")
        p["survival_arena"] = {"families": sorted(set(fams))}
    elif "survival-arena" in p["needs"]:
        raise PatchError("needs survival-arena, but has no survival_arena block")
    tkb = m.get("text_keys")
    p["text_keys"] = None
    if tkb is not None:   # (hodlib/textkeys.py: text by name, served by an OpenHoD build's text lookup)
        from . import textkeys
        if "text-keys" not in p["needs"]:
            raise PatchError("text_keys: uses text-keys without naming it in needs")
        if not p.get("uuid"):
            raise PatchError("text_keys: the mod needs a uuid (its keys are kept by it)")
        try:
            p["text_keys"] = textkeys.parse_block(tkb)
        except ValueError as e:
            raise PatchError(str(e)) from None
    elif "text-keys" in p["needs"]:
        raise PatchError("needs text-keys, but has no text_keys block")
    for o in p["overlays"]:   # (res.<source> conditions name real sources)
        for k, _v in o["if"]:
            if k.startswith("res.") and not (p["resources"] and _optional_source(p["resources"], k[4:])):
                raise PatchError("overlay %s: enabled_if names %s, which is not one of the mod's optional resource "
                                 "sources" % (o["id"], k))
    builds = [(o["id"], o["build"]) for o in p["overlays"] if o["build"] and o["build"]["kind"] in RESOURCE_RECIPES] + \
        [("feature %s %s" % (f["id"], d["file"]), d["build"]) for f in p["features"] for d in f.get("data", [])] + \
        behaviour_builds(p) + kit_builds(p)
    pkg_builds = [("package %s make %s" % (s["id"], rel), r) for s in p["packages"] for rel, r in s["make"].items()
                  if r["kind"] in RESOURCE_RECIPES]
    for what, b in builds + pkg_builds:   # (the mod's own files a kind reads are in the mod; its capability named)
        for name, path in resrecipes.carried(b["kind"], b["params"]).items():
            if path not in names:
                raise PatchError("%s: %s reads the mod's %s (%s), which the mod does not carry" % (
                    what, b["kind"], path, name))
        if recipe_capability(b["kind"], b.get("params")) not in p["needs"]:
            raise PatchError("%s: uses %s without naming it in needs" % (what, recipe_capability(b["kind"], b.get("params"))))
        for fid in resrecipes.VALUES_FILES.get(b["kind"], {}):   # (its computed settings are that feature's)
            if not any(f["id"] == fid for f in p["features"]) and fid not in menu_icon_value_ids(p):   # (or a
                # menu_icons frame names them: audit A9)
                raise PatchError("%s: %s gives feature %s's settings: name that feature too" % (what, b["kind"], fid))
    builds = [(w, b) for w, b in builds + pkg_builds if not resrecipes.is_game(b["kind"])]
    if builds:   # (each resource recipe reads files the resources block takes from a disc the mod requires)
        if not p["resources"]:
            raise PatchError("%s: a resource recipe needs a resources block" % builds[0][0])
        for what, b in builds:
            sid = _disc_source(p["resources"], b["kind"], b["params"])
            if sid is None:
                rom = resrecipes.rom_of(b["kind"], b["params"])
                if rom is not None:
                    raise PatchError("%s: %s reads %s from the %s ROM (game code %s), which the resources block doesn't "
                                     "take (all from one %s source)" % (what, b["kind"], ", ".join(rom["inputs"]),
                                                                        rom["kind"], rom["game_code"], rom["kind"]))
                disc = {fl["get"]["path"] for fl in p["resources"]["files"] if "path" in fl["get"]}
                missing = [x for x in resrecipes.KINDS[b["kind"]]["disc"] if x not in disc] or \
                    list(resrecipes.KINDS[b["kind"]]["disc"])
                raise PatchError("%s: %s reads %s from the disc, which the resources block doesn't take (all from one "
                                 "required ps1-disc source)" % (what, b["kind"], ", ".join(missing)))
            if _optional_source(p["resources"], sid):   # (its outputs differ with and without the source: each overlay
                # names which state it is for, and feature data, which has no condition, can't come from such a run)
                if what.startswith(("feature ", "package ", "behaviour ", "enemy_kit ")):
                    raise PatchError("%s: %s reads the optional source %s: a feature's data, a package's file or a "
                                     "behaviour file comes from a required source" % (what, b["kind"], sid))
                o = next(x for x in p["overlays"] if x["id"] == what)
                if not any(k == "res." + sid for k, _v in o["if"]):
                    raise PatchError("overlay %s: %s reads the optional source %s: its enabled_if names res.%s=ready or "
                                     "res.%s=absent" % (what, b["kind"], sid, sid, sid))
    _glyph_layouts(p)
    _rom_art_settings(p)
    gs = m.get("groups", [])
    _menu_icon_refs(p)
    if not isinstance(gs, list) or not (0 if p["overlays"] or p["features"] or p["resources"] or p["packages"] or
                                        p["stage_time"] or p["survival_arena"] or p["item_slots"] or p["text_keys"] or
                                        p["character_layout"] else 1) <= len(gs) <= 64:
        raise PatchError("groups: a list of 1 to 64 (none for a mod that only changes game files, names features, "
                         "takes resources, brings packages, sets stage time limits or picks the Survival arena)")
    p["groups"] = []
    seen = set()
    for g in gs:
        if not isinstance(g, dict):
            raise PatchError("groups: objects")
        gid = _str(g.get("id", ""), "group id", 40)
        when = g.get("when")
        if when != "early" and not (isinstance(when, str) and when.startswith("module:") and when[7:].lower() in MODULES):
            raise PatchError("group %s: when is early or module:<one of %s>" % (gid, ", ".join(sorted(MODULES))))
        fam = g.get("families", list(FAMILIES))
        if not isinstance(fam, list) or not fam or not set(fam) <= set(FAMILIES):
            raise PatchError("group %s: families from %s" % (gid, ", ".join(FAMILIES)))
        ws = g.get("writes", [])
        if not isinstance(ws, list) or not 1 <= len(ws) <= 256:
            raise PatchError("group %s: 1 to 256 writes" % gid)
        writes = []
        for w in ws:
            if not isinstance(w, dict):
                raise PatchError("group %s: writes are objects" % gid)
            wid = "%s/%s" % (gid, _str(w.get("id", ""), "write id", 40))
            vk = w.get("value_kind")
            if vk not in (None, "u32be"):
                raise PatchError("%s: value_kind is u32be" % wid)
            expect = _hexbytes(w.get("expect"), wid + " expect", vk)
            raw = w.get("write")

            def value(v):
                if isinstance(v, dict):   # {"overlay": id, "new_anim": k}: the number its recipe gave that animation
                    o = next((o for o in p["overlays"] if o["id"] == v.get("overlay") and o["build"]
                              and o["build"]["kind"] == "opd-append"), None)
                    if vk != "u32be" or not o or set(v) != {"overlay", "new_anim"}:
                        raise PatchError("%s: a value from a recipe is {overlay: one of this mod's recipes, new_anim: "
                                         "n}, with value_kind u32be" % wid)
                    return {"overlay": o["id"], "new_anim": _num(v["new_anim"], wid + " new_anim", 0, len(o["build"]["anims"]) - 1)}
                return _hexbytes(v, wid + " write", vk)
            if isinstance(raw, dict) and "new_anim" not in raw:
                if not 1 <= len(raw) <= 8:
                    raise PatchError("%s: 1 to 8 option values" % wid)
                values = [(_write_conds(c, wid + " condition", p["resources"]), value(v)) for c, v in raw.items()]
            else:
                values = [([], value(raw))]
            if any((4 if isinstance(v, dict) else len(v)) != len(expect) for _, v in values):
                raise PatchError("%s: write and expect must be the same length" % wid)
            tgt = _target(w.get("target"), wid, len(expect))
            if tgt["kind"].startswith("host-"):
                if when != "early":
                    raise PatchError("%s: code writes go in early (when: early)" % wid)
                if any(isinstance(v, dict) for _, v in values):
                    raise PatchError("%s: a code write takes plain numbers" % wid)
                span = FUNC_SPAN if tgt["kind"] in ("host-func", "host-module-func") else HOST_SPAN
                for _, v in values:
                    if not 1 <= _changed_span(expect, v) <= span:
                        raise PatchError("%s: a code write changes 1 to %d consecutive bytes%s" % (
                            wid, span, "" if span > HOST_SPAN else " (one number in an instruction)"))
            elif when.lower() != "module:" + tgt["module"]:
                raise PatchError("%s: a %s write belongs in a group with when: module:%s" % (wid, tgt["module"], tgt["module"]))
            writes.append({"id": wid, "target": tgt, "expect": expect, "values": values,
                           "what": _str(w.get("what", ""), wid + " what", 200)})
        if gid in seen:
            raise PatchError("group %s: listed twice" % gid)
        seen.add(gid)
        used = {"code-patch" if w["target"]["kind"].startswith("host-") else "memory-patch" for w in writes}
        if not used <= set(p["needs"]):
            raise PatchError("group %s: uses %s without naming it in needs" % (gid, ", ".join(sorted(used - set(p["needs"])))))
        late = g.get("late_if_set")
        if late is not None:
            keys = {"guest", "size", "what", "equals", "then_nonzero", "fail"}
            if when != "early" or not isinstance(late, dict) or set(late) - keys:
                raise PatchError("group %s: late_if_set is {%s}, for an early group" % (gid, ", ".join(sorted(keys))))
            w_late = "group %s late_if_set" % gid
            late = {"guest": _num(late.get("guest"), w_late + " guest", 0x82000000, 0x8FFFFFF8),
                    "size": _num(late.get("size", 4), w_late + " size", 1, 8),
                    "what": _str(late.get("what", ""), w_late + " what", 120),
                    "equals": late.get("equals"),
                    "then_nonzero": None if late.get("then_nonzero") is None else
                    _num(late.get("then_nonzero"), w_late + " then_nonzero", 0x82000000, 0x8FFFFFFC),
                    "fail": _str(late.get("fail", ""), w_late + " fail", 200)}
            if not any(w["target"]["kind"] in ("host-rva", "host-func", "host-aob") for w in writes):
                raise PatchError("%s: for a group that changes the exe's code (its library writes go in later)" % w_late)
            if late["equals"] is not None:   # (a write of this group: the value the address must hold once set)
                eq = next((w for w in writes if w["id"] == "%s/%s" % (gid, late["equals"])), None)
                if not eq or len(eq["expect"]) != late["size"]:
                    raise PatchError("%s equals: one of this group's write ids, %d bytes long" % (w_late, late["size"]))
                late["equals"] = eq["id"]
        p["groups"].append({"id": gid, "when": when.lower() if when != "early" else when, "families": fam,
                            "if": _group_conds(g.get("enabled_if"), "group %s enabled_if" % gid),
                            "all_or_nothing": g.get("all_or_nothing", True) is not False, "writes": writes,
                            "late_if_set": late})
    _idn(identity.check_unique, [(p["uuid"], "the mod")] + [(it["uuid"], "item %s" % it["id"])
                                                             for it in p["item_slots"] or []] +
         [(s["uuid"], "package %s" % s["id"]) for s in p["packages"]] +
         [(c["uuid"], "character %s" % (c["name"] or identity.short(c["uuid"]))) for c in p["characters"] or []],
         "the mod")
    _module_features(p)   # (last: a mod these tools can't install yet is told what else is wrong with it first)
    return p


def _zip_read(z, name):
    """A file of the zip; a damaged one (its checksum, its packed data, its header) is a PatchError."""
    try:
        return z.read(name)
    except (zipfile.BadZipFile, zlib.error, lzma.LZMAError, EOFError, RuntimeError, OSError, ValueError, struct.error) as e:
        # (RuntimeError: marked as encrypted, and NotImplementedError: a packing method there is none of)
        raise PatchError("the file is damaged: %s can't be read (%s). Get the mod again" % (name, e)) from None


class Patch:
    """A .hodmod read from disk (or bytes): manifest checked, carried files kept in memory."""

    def __init__(self, source, frozen=None):
        """frozen: {file sha256: {entry path: uuid}} (the Mod Loader's catalog "frozen"): this file's migration UUIDs
        when it has no "uuid" of its own (hodlib/identity.py)."""
        data = open(source, "rb").read() if isinstance(source, str) else bytes(source)
        self.path = source if isinstance(source, str) else None
        if len(data) > MAX_ZIP:
            raise PatchError("patch file too large (%d MB max)" % (MAX_ZIP >> 20))
        try:
            z = ziputil.SafeZip(io.BytesIO(data), max_read=MAX_UNPACKED)
        except zipfile.BadZipFile:
            raise PatchError("not a .hodmod (it is a zip holding hodmod.json)") from None
        infos = z.infolist()
        if len(infos) > MAX_ENTRIES or sum(i.file_size for i in infos) > MAX_UNPACKED:
            raise PatchError("patch holds too much (%d entries and %d MB unpacked at most)" % (MAX_ENTRIES,
                                                                                         MAX_UNPACKED >> 20))
        names = {i.filename for i in infos if not i.is_dir()}
        if "hodmod.json" not in names:
            raise PatchError("not a .hodmod (no hodmod.json inside)")
        for n in names:
            if n != "hodmod.json" and (not n.startswith("files/") or ".." in n.split("/") or n.startswith("/")):
                raise PatchError("patch holds a file outside files/: %s" % n)
        native = aotcache.native_entry(names)   # (WASM_LOADTIME_COMPILE.md §3.1: compiled code is made on the
        if native:                               #  player's PC by the Mod Loader, never installed from a package)
            raise PatchError("patch holds native code: %s (a .hodmod carries WebAssembly as .wasm; .aot, .o, .dll, "
                             ".exe and .xex files are never installed: game modules are made on the player's PC)" % native)
        raw = _zip_read(z, "hodmod.json")
        try:
            manifest = safejson.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError) as e:
            raise PatchError("hodmod.json is damaged (%s)" % e) from None
        self.sha256 = hashlib.sha256(data).hexdigest()
        self.m = parse_manifest(manifest, names, (frozen or {}).get(self.sha256))
        self.files = {n: _zip_read(z, n) for n in names if n.startswith("files/")}
        from . import levelmodules   # (Xbox code under another name: the game takes a shot module by its name alone)
        native = next((n for n, b in sorted(self.files.items()) if levelmodules.is_xex(b[:4])), None)
        if native:
            raise PatchError("patch holds native code: %s (Xbox code is never installed from a .hodmod)" % native)
        if self.m.get("mod2"):
            from . import mod2check
            self.files.update(mod2check.lowered_files(self.m["mod2"], self.files))
        if self.m.get("behaviour"):
            try:
                behaviourmod.check_files(self.m["behaviour"], self.files)
                b = self.m["behaviour"]   # (the rows it adds, with the numbers it was made with, fit the proxy's
                #                           limits: each start's, check(), are the same rows renumbered)
                if b["scripts"]:   # (a kinds-only block has no behaviour.txt)
                    behaviourmod.fits(b, behaviourmod.merge_rows(b["rows"], behaviour_rows(self, None, None)),
                                      b.get("items") is not None)
            except behaviourmod.BehaviourError as e:
                raise PatchError(str(e)) from None
        for o in self.m["overlays"]:
            if o["file"] and hashlib.sha256(self.files[o["file"]]).hexdigest() != o["sha256"]:
                raise PatchError("overlay %s: its file does not match its sha256" % o["id"])

    @property
    def id(self):
        return self.m["id"]

    @property
    def uuid(self):
        """The mod's UUID: what code keys it by (the id is its game-file name, the title display text)."""
        return self.m["uuid"]

    def identities(self):
        """[{"path", "uuid", "from", "kind", "name", "owner", "legacy_id"}]: the mod, its items and its packages, for
        the catalog (hodlib/identity.py Catalog.see / freeze). path: the frozen entry path ("" the mod); from: "stored",
        "frozen" or "migrated"; legacy_id: the old name other files may still use for it (D5)."""
        m = self.m
        if m.get("mod2"):
            from . import mod2check
            return mod2check.identities(m)
        out = [{"path": "", "uuid": m["uuid"], "from": m["uuid_from"], "kind": "mod", "name": m["title"],
                "owner": None, "legacy_id": m["id"]}]
        for it in m.get("item_slots") or []:
            out.append({"path": "item/%s/%s" % (it["kind"], it["id"]), "uuid": it["uuid"], "from": it["uuid_from"],
                        "kind": it["kind"], "name": it["text"]["en"][0], "owner": m["uuid"],
                        "legacy_id": "%s/%s" % (m["id"], it["id"])})
        for s in m.get("packages") or []:
            out.append({"path": "package/%s" % s["id"], "uuid": s["uuid"], "from": s["uuid_from"], "kind": "package",
                        "name": s.get("title") or s["id"], "owner": m["uuid"], "legacy_id": None})
        chars = m.get("characters") or []
        for c in chars:   # (always stored: a mod with characters has a uuid. Path "character/<package id>", as
            #               make_hodmods.BUILTIN_UUIDS names it; with its def when its package has two)
            two = sum(x["package"] == c["package"] for x in chars) > 1
            out.append({"path": "character/%s" % c["package"] + ("/%s" % c["def"] if two else ""),
                        "uuid": c["uuid"], "from": "stored",
                        "kind": charseats.KIND, "name": c["name"], "owner": m["uuid"], "legacy_id": None})
        return out

    def option_values(self, chosen=None):
        """{option: value}: the defaults, overridden by `chosen` where it names a real choice."""
        out = {o["id"]: o["default"] for o in self.m["options"]}
        for o in self.m["options"]:
            v = chosen.get(o["id"]) if isinstance(chosen, dict) else None
            if v in [c["value"] for c in o["choices"]]:
                out[o["id"]] = v
        return out


def build_patch(manifest, files=None):
    """Bytes of a .hodmod (a zip) from a manifest and {path under files/: bytes}; checked like a loaded one."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("hodmod.json", json.dumps(manifest, indent=1))
        for n, b in sorted((files or {}).items()):
            z.writestr(n, b)
    data = buf.getvalue()
    Patch(data)   # (raises if anything is off)
    return data


def _holds(conds, values):
    return all(values.get(k) == v for k, v in conds)


# ================================================================ the exe on disk

class Exe:
    """The game's exe file: its build, sections, function map and code bytes (read once per file version)."""
    _cache = {}

    def __new__(cls, path):
        st = os.stat(path)
        key = (os.path.normcase(os.path.abspath(path)), st.st_size, st.st_mtime_ns)
        if key not in cls._cache:
            self = super().__new__(cls)
            self._load(path)
            # (one exe at a time, it is ~50 MB, and one module library beside it: a library never pushes the exe out)
            names = ("harmonyrecomp_", "libharmonyrecomp_")
            lib = os.path.basename(key[0]).startswith(names)
            for k in [k for k in cls._cache if os.path.basename(k[0]).startswith(names) == lib]:
                del cls._cache[k]
            cls._cache[key] = self
        return cls._cache[key]

    def _load(self, path):
        self.path = path
        self.data = open(path, "rb").read()
        self.sha256 = hashlib.sha256(self.data).hexdigest()
        if self.data[:4] == b"\x7fELF":   # (OpenHoD on Linux: no mod writes into it, so nothing in it is looked up. Its
            # family and build are None, as those of OpenHoD's Windows program)
            self.image_base, self.sections, self._pdata_dir, self._pdata, self._funcs = 0, [], (0, 0), None, None
            self.family = self.build = None
            return
        import pefile
        pe = pefile.PE(data=self.data, fast_load=True)
        if pe.FILE_HEADER.Machine != 0x8664:
            raise PatchError("not a 64-bit Windows exe")
        self.image_base = pe.OPTIONAL_HEADER.ImageBase
        self.sections = [(s.Name.rstrip(b"\0").decode("latin-1"), s.VirtualAddress, max(s.Misc_VirtualSize, s.SizeOfRawData),
                          s.PointerToRawData, s.SizeOfRawData, bool(s.Characteristics & 0x20000000)) for s in pe.sections]
        exc = pe.OPTIONAL_HEADER.DATA_DIRECTORY[3]   # IMAGE_DIRECTORY_ENTRY_EXCEPTION: RUNTIME_FUNCTION[]
        self._pdata_dir = (exc.VirtualAddress, exc.Size)
        self._pdata = None
        self._funcs = None
        known = KNOWN_BUILDS.get(self.sha256)
        self.family = next((f for f, mk in FAMILY_MARKERS if mk in self.data), None)
        self.build = known[0] if known else None
        if known and not self.family:
            self.family = known[1]
        if not self.build and self.family == "harmonyrecomp":   # (a release built by HarmonyRecomp's setup)
            tags = {m.group(1).decode() for m in RELEASE_TAG_RE.finditer(self.data)}
            if len(tags) == 1:
                self.build = "harmonyrecomp-" + tags.pop()
                # (HarmonyRecomp's setup builds without title update 2 when the player has none: other code, same tag. The
                # update leaves default.xexp in the game data next to the exe; without it the build is named apart, so
                # mods tested on the updated build show "may not work" there.)
                data = exe_game_data(self.path)
                if data and not os.path.isfile(os.path.join(data, "default.xexp")):
                    self.build += "-no-title-update"

    # -- addresses
    def rva_to_off(self, rva, n=1):
        for _, va, vs, raw, rs, _x in self.sections:
            if va <= rva and rva + n <= va + min(vs, rs):
                return raw + (rva - va)
        return None

    def executable(self, rva, n):
        return any(x and va <= rva and rva + n <= va + vs for _, va, vs, _r, _rs, x in self.sections)

    def read(self, rva, n):
        off = self.rva_to_off(rva, n)
        return self.data[off:off + n] if off is not None else None

    # -- function map (PPCFuncMappings: {u32 guest, u32 0, u64 host VA}, sorted, ends with zeros) and .pdata
    def host_func(self, guest, code_base=0x82220000):
        """The host rva of a guest function, from the function map ({u32 guest, u32 0, u64 host VA}, sorted, ends with
        zeros) that starts at the code's first function: the exe's (code_base 0x82220000), or a game module's in its own
        native library (its code start, MODULES)."""
        if self._funcs is None:
            self._funcs = {}
        if code_base not in self._funcs:
            funcs = self._funcs[code_base] = {}
            d = self.data
            pos = 0
            needle = struct.pack("<II", code_base, 0)
            while True:
                pos = d.find(needle, pos)
                if pos < 0:
                    break
                g2, z2, h2 = struct.unpack_from("<IIQ", d, pos + 16) if pos + 24 <= len(d) else (0, 1, 0)
                h1 = struct.unpack_from("<Q", d, pos + 8)[0]
                if not z2 and code_base < g2 < code_base + 0x400 and h1 > self.image_base and h2 > self.image_base:
                    p = pos
                    while p + 16 <= len(d):
                        g, z, h = struct.unpack_from("<IIQ", d, p)
                        if (g == 0 and h == 0) or z:
                            break
                        funcs[g] = h - self.image_base
                        p += 16
                    break
                pos += 1
        return self._funcs[code_base].get(guest)

    def func_range(self, rva):
        """[begin, end) of the host function holding `rva` (its .pdata entry and the chained pieces right after)."""
        if self._pdata is None:
            va, size = self._pdata_dir
            off = self.rva_to_off(va, size)
            raw = self.data[off:off + size] if off is not None else b""
            self._pdata = sorted(struct.unpack_from("<II", raw, i)[:2] for i in range(0, len(raw) - 11, 12))
        import bisect
        ent = self._pdata
        i = bisect.bisect_right(ent, (rva, 0xFFFFFFFF)) - 1
        if i < 0 or not ent[i][0] <= rva < ent[i][1]:
            return None
        b, e = ent[i]
        j = i + 1
        while j < len(ent) and ent[j][0] == e:
            e = ent[j][1]
            j += 1
        return b, e

    def func_bounds(self, guest, code_base=0x82220000):
        """[begin, end) of the host function that implements guest function `guest` (function map at `code_base`, as
        host_func), or None when the map doesn't have it. From its .pdata entry, cut at the next mapped function (a
        .pdata entry can join two). A leaf function (no stack frame) has no .pdata entry at all (dllShanoa's 83251310
        and 832513A8): it ends where the next mapped function or .pdata entry starts, or with its code section."""
        h = self.host_func(guest, code_base)
        if h is None:
            return None
        starts = self._funcs[code_base].values()
        rng = self.func_range(h)
        if rng:
            end = min([s for s in starts if h < s < rng[1]], default=rng[1])
            return max(rng[0], h), end   # (from the function's own start, if it shares an entry with the one before)
        sec = next((va + min(vs, rs) for _, va, vs, _r, rs, x in self.sections if x and va <= h < va + min(vs, rs)), None)
        if sec is None:
            return None
        end = min([s for s in starts if s > h] + [b for b, _e in self._pdata if b > h] + [sec])
        return h, end

    def find(self, aob, begin, end):
        """Offsets (rvas) where the pattern matches inside [begin, end)."""
        off = self.rva_to_off(begin, end - begin)
        if off is None:
            return []
        blob = self.data[off:off + (end - begin)]
        k, run, i = 0, 0, 0          # the longest run of fixed bytes is searched for, the rest compared
        while i < len(aob):
            if aob[i] is None:
                i += 1
                continue
            j = i
            while j < len(aob) and aob[j] is not None:
                j += 1
            if j - i > run:
                k, run = i, j - i
            i = j
        if not run:
            return []
        fixed = bytes(aob[k:k + run])
        out, pos = [], 0
        while True:
            pos = blob.find(fixed, pos)
            if pos < 0:
                break
            s = pos - k
            if 0 <= s and s + len(aob) <= len(blob) and all(c is None or blob[s + n] == c for n, c in enumerate(aob)):
                out.append(begin + s)
            pos += 1
        return out


game_exe = gamepaths.game_exe


def identify(exe_path):
    """{path, sha256, family, build (known name or None), known} of the game exe; raises PatchError if unreadable."""
    try:
        e = Exe(game_exe(exe_path))
    except Exception as err:  # noqa: BLE001  (not a program at all, damaged, cut short: pefile has its own errors)
        raise PatchError("can't read the game's exe (%s)" % err) from None
    return {"path": e.path, "sha256": e.sha256, "family": e.family, "build": e.build, "known": bool(e.build)}


def module_library(exe_path, module):
    """(library file name, Exe of it) of a game module's native library next to the game's exe: dllCharlotte.dll's
    host code is harmonyrecomp_dllCharlotte.dll (any letter case). PatchError when it isn't there."""
    want = ("harmonyrecomp_" + os.path.splitext(module)[0] + ".dll").lower()
    folder = os.path.dirname(game_exe(exe_path) or exe_path)
    try:
        name = next((f for f in os.listdir(folder) if f.lower() == want), None)
    except OSError:
        name = None
    if not name:
        raise PatchError("this game has no %s next to its exe (the program code of %s is not where this mod expects it)" % (want, module))
    try:
        return name, Exe(os.path.join(folder, name))
    except Exception as err:  # noqa: BLE001
        raise PatchError("can't read %s (%s)" % (name, err)) from None


def resolve_host(e, build, w):
    """The rva of a host write in exe `e` (build name or None); raises PatchError with the reason."""
    t = w["target"]
    n = len(w["expect"])
    # (a library's offsets would be named by the exe's build, but a game update can change the library alone: its
    # writes always find their place by function and pattern, then the guard)
    hint = t["rva"].get(build) if build and t["kind"] != "host-module-func" else None
    tried = []
    if hint is not None and "aob" in t:   # (a known offset counts only where the whole pattern is there too, and only
        start = hint - t["offset"]          # for a pattern found once: else it could be another occurrence of it)
        if t["of"] != 1 or e.find(t["aob"], start, start + len(t["aob"])) != [start]:
            hint = None
            tried.append("known offset")
    if hint is not None:
        if e.read(hint, n) == w["expect"]:
            if not e.executable(hint, n):
                raise PatchError("%s: not in the exe's code" % w["id"])
            if t["kind"] == "host-func":
                _inside_func(e, t, w, hint, n)
            return hint
        tried.append("known offset")
    if t["kind"] == "host-rva":
        raise PatchError("%s: %s" % (w["id"], "the bytes at its offset differ" if tried else "no offset for this build"))
    if t["kind"] in ("host-func", "host-module-func"):
        rng = e.func_bounds(t["guest_func"], MODULES[t["module"]][2] if t["kind"] == "host-module-func" else 0x82220000)
        if not rng:
            raise PatchError("%s: function %08X not found in %s" % (w["id"], t["guest_func"],
                                                                    "its library" if t["kind"] == "host-module-func" else "this exe"))
        hits = e.find(t["aob"], *rng)
    else:
        hits = []
        for _, va, vs, _r, _rs, x in e.sections:
            if x:
                hits += e.find(t["aob"], va, va + vs)
    if len(hits) != t["of"]:
        raise PatchError("%s: its byte pattern is found %d time(s), not %d" % (w["id"], len(hits), t["of"]))
    rva = hits[t["occurrence"] - 1] + t["offset"]
    got = e.read(rva, n)
    if got != w["expect"]:
        raise PatchError("%s: expected %s, found %s" % (w["id"], w["expect"].hex(), got.hex() if got else "nothing"))
    if not e.executable(rva, n):
        raise PatchError("%s: not in the exe's code" % w["id"])
    if t["kind"] in ("host-func", "host-module-func"):
        _inside_func(e, t, w, rva, n)
    return rva


def _inside_func(e, t, w, rva, n):
    """A write found through its function stays inside that function (a longer one rewrites a few of its instructions,
    never the start of the next)."""
    code_base = MODULES[t["module"]][2] if t["kind"] == "host-module-func" else 0x82220000
    rng = e.func_bounds(t["guest_func"], code_base)
    if not rng or not (rng[0] <= rva and rva + n <= rng[1]):
        raise PatchError("%s: does not fit inside function %08X" % (w["id"], t["guest_func"]))


# ================================================================ game files the mods change (overlays, in mod order)
# Several mods may change one game file: the loader builds it in its mod order (top first), each mod's overlay
# starting from what the mods above it left (Stack). The game's own copy is kept while the loader's version is in
# place (Files), and the file is built again from it whenever the mods or their order change.

def _sha(b):
    return hashlib.sha256(b).hexdigest()


def _as_pinned(target, data, pin):
    """Whether a made file is the one a mod's sha256 names. A sound bank also when it is but for the distance block
    our recipes add since 2026-12-27 (romsound.without_distance)."""
    if _sha(data) == pin:
        return True
    if not target.lower().endswith(".xsb"):
        return False
    from . import romsound
    return any(_sha(b) == pin for b in romsound.without_distance(data))


def _sha_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _atomic_write(path, data):
    tmp = "%s.%s.hodtmp" % (path, uuid.uuid4().hex[:8])
    try:
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


class Files:
    """The game-data files the Mod Loader changed for mods, per game (each game-data folder its own records). While
    its version of a file is in place, the game's own is kept in <backup_root>/games/<folder key>/original/<target>,
    and files.json next to it says what was written there: {target: {"original": sha256, "written": sha256,
    "by": [mod ids]}}. A file that is neither (the game was updated or repaired meanwhile) counts as the game's own
    from then on, unless it is one of the mods' own versions (`known`: {target: {sha256}}): then the game's own copy
    is lost, and the loader says so instead of building on the mod's version. A lost file's copy kept under another
    folder key (the game folder moved or was renamed, or its drive letter changed) is taken over by itself (_recover);
    `originals` ({target: {sha256 of the game's own file the mods were made on}}) names the file the message asks
    for and the copies _recover may take."""

    def __init__(self, game_data, backup_root, known=None, originals=None):
        self.game_data, self.base = game_data, backup_root
        key = hashlib.sha256(os.path.normcase(os.path.abspath(game_data)).encode("utf-8")).hexdigest()[:16]
        self.root = os.path.join(backup_root, "games", key)
        self.rec_path = os.path.join(self.root, "files.json")
        self.known = known or {}
        self.originals = originals or {}
        self._tried = set()   # (targets _recover looked for once: a lost file is looked for once per Files)
        self._adopt_old()

    def _adopt_old(self):
        """Records from before they were kept per game (one files.json for every game): those whose written version
        is this game's file now, with their copy of the game's own, move here; the others stay where they are."""
        old = os.path.join(self.base, "files.json")
        if not os.path.isfile(old):
            return
        try:
            with open(old, encoding="utf-8") as f:
                recs = json.load(f)
        except (OSError, ValueError):
            return
        if not isinstance(recs, dict):
            return
        mine, left = self.records(), {}
        for t, r in recs.items():
            if not (isinstance(t, str) and TARGET_RE.match(t) and isinstance(r, dict)):
                continue
            p, bak = self.path(t), os.path.join(self.base, "original", *t.split("/"))
            if t not in mine and os.path.isfile(p) and _sha_file(p) == r.get("written") and os.path.isfile(bak) and \
                    _sha_file(bak) == r.get("original"):
                dst = self.backup(t)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                os.replace(bak, dst)
                mine[t] = r
            else:
                left[t] = r
        if len(left) == len(recs):
            return
        self._save(mine)
        if left:
            _atomic_write(old, json.dumps(left, indent=1).encode("utf-8"))
        else:
            os.remove(old)

    def path(self, target):
        return gamepaths.spelled(self.game_data, target)

    def backup(self, target):
        return os.path.join(self.root, "original", *target.split("/"))

    def records(self):
        try:
            with open(self.rec_path, encoding="utf-8") as f:
                v = json.load(f)
        except (OSError, ValueError):
            return {}
        if not isinstance(v, dict):
            return {}
        return {k: r for k, r in v.items() if isinstance(k, str) and TARGET_RE.match(k) and isinstance(r, dict)}

    def _save(self, recs):
        os.makedirs(self.root, exist_ok=True)
        tmp = self.rec_path + ".%s.tmp" % uuid.uuid4().hex[:6]
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(recs, f, indent=1)
        os.replace(tmp, self.rec_path)

    def state(self, target):
        """'original' (the game's own), 'ours' (the loader's version, the game's own kept), 'lost' (the loader's
        version, but its copy of the game's own is gone) or 'missing'. A lost one is first looked for under the other
        folder keys (_recover)."""
        st = self._state(target)
        if st == "lost" and target not in self._tried:
            self._tried.add(target)
            if self._recover(target):
                st = self._state(target)
        return st

    def _state(self, target):
        p = self.path(target)
        if not os.path.isfile(p):
            return "missing"
        r, h = self.records().get(target), _sha_file(p)
        if not r or h != r.get("written"):
            return "lost" if h in self.known.get(target, ()) else "original"
        bak = self.backup(target)
        return "ours" if os.path.isfile(bak) and _sha_file(bak) == r.get("original") else "lost"

    def original(self, target):
        """The game's own copy of the file (bytes; None when the game has no such file)."""
        st = self.state(target)
        if st == "missing":
            return None
        if st == "lost":
            raise PatchError(self.lost_text(target))
        with open(self.backup(target) if st == "ours" else self.path(target), "rb") as f:
            return f.read()

    def lost_text(self, target):
        """What the loader says about a lost file: how to get the game's own back."""
        want = sorted(self.originals.get(target) or ())
        return ("the Mod Loader's copy of the game's own %s is missing: restore that file (from your own game files, or "
                "install OpenHoD again), then start again%s"
                % (target, " (the game's own has SHA-256 %s)" % " or ".join(want) if want else ""))

    def _recover(self, target):
        """A lost file's copy of the game's own kept under another folder key (the game folder moved or was renamed,
        or its drive letter changed): taken over (copied: that key's records stay as they are) when that record wrote
        the file as it is now, or the file is one of the mods' own versions, and its copy is the game's own it
        recorded. -> True when it was."""
        try:
            h = _sha_file(self.path(target))
            keys = sorted(os.listdir(os.path.join(self.base, "games")))
        except OSError:
            return False
        for k in keys:
            d = os.path.join(self.base, "games", k)
            if os.path.normcase(os.path.abspath(d)) == os.path.normcase(os.path.abspath(self.root)):
                continue
            try:
                with open(os.path.join(d, "files.json"), encoding="utf-8") as f:
                    r = json.load(f)
                r = r.get(target) if isinstance(r, dict) else None
                if not (isinstance(r, dict) and isinstance(r.get("original"), str)):
                    continue
                if h != r.get("written") and (h not in self.known.get(target, ()) or
                                              r["original"] not in self.originals.get(target, ())):
                    continue   # (a record that wrote another file: its copy is taken only when it is the game's own
                    #             the mods were made on, never another game build's)
                bak = os.path.join(d, "original", *target.split("/"))
                if not os.path.isfile(bak) or _sha_file(bak) != r["original"]:
                    continue
                with open(bak, "rb") as f:
                    data = f.read()
            except (OSError, ValueError):
                continue
            by = r.get("by") if isinstance(r.get("by"), list) else []
            try:
                self._keep(target, data, h, by)
            except OSError:   # (the loader's folder can't be written: stays lost; never breaks a scan)
                return False
            return True
        return False

    def _keep(self, target, data, written, by):
        """data (the game's own target) as the loader's copy of it, the game's file as it is now (sha256 written)
        recorded as the loader's version."""
        bak = self.backup(target)
        os.makedirs(os.path.dirname(bak), exist_ok=True)
        _atomic_write(bak, data)
        recs = self.records()
        old = recs.get(target) or {}
        recs[target] = {"original": _sha(data), "written": written,
                        "by": old["by"] if isinstance(old.get("by"), list) else list(by)}
        self._save(recs)

    def write(self, target, data, by):
        """This version of the file in place (the game's own kept first); nothing to do when it is there already. The
        Mod Loader never calls it since the release after 0.5.5 (no game file is ever changed: the HoD proxy hands the
        game the mods' versions); the tests use it to set up what an older loader left (records and backups)."""
        st, recs = self.state(target), self.records()
        if st == "missing":
            raise PatchError("the game's %s is missing" % target)
        if st == "lost":
            self.original(target)   # (raises)
        if st == "ours" and recs[target].get("written") == _sha(data):
            if recs[target].get("by") != list(by):
                recs[target]["by"] = list(by)
                self._save(recs)
            return
        if st == "original":   # (the game's own kept: maybe a newer one than last time)
            bak = self.backup(target)
            os.makedirs(os.path.dirname(bak), exist_ok=True)
            shutil.copy2(self.path(target), bak + ".tmp")
            os.replace(bak + ".tmp", bak)
            recs[target] = {"original": _sha_file(bak)}
        recs[target].update(written=_sha(data), by=list(by))
        self._save(recs)   # (before the file: a crash in between leaves the game's own, which reads as 'original')
        _atomic_write(self.path(target), data)
        if self.state(target) != "ours":
            raise PatchError("could not put %s in place" % target)

    def restore(self, target):
        """The game's own back in place (when no mod changes the file any more); True when it is."""
        st = self.state(target)
        if st == "lost":
            return False
        rec = self.records().get(target) or {}
        if st == "missing" and os.path.isfile(self.backup(target)) and \
                _sha_file(self.backup(target)) == rec.get("original"):   # (the game's file is gone, its own copy
            os.makedirs(os.path.dirname(self.path(target)), exist_ok=True)   # kept: put back, never thrown away)
            st = "ours"
        if st == "ours":
            with open(self.backup(target), "rb") as f:
                _atomic_write(self.path(target), f.read())
        recs = self.records()
        if target in recs:
            del recs[target]
            self._save(recs)
        if os.path.isfile(self.backup(target)):
            os.remove(self.backup(target))
        d = os.path.dirname(self.backup(target))   # (its now empty folders too)
        while os.path.normcase(d).startswith(os.path.normcase(os.path.join(self.root, "original"))):
            try:
                os.rmdir(d)
            except OSError:
                break
            d = os.path.dirname(d)
        return st != "missing"


# Recipes that compose on top of each other by design: run on another mod's version of a file they keep what it added
# and add their own, as they would on the game's own (recipes.py: chest-items' canonical merge against the game's own
# file, text-add's next free index, enemy-drops' first free slot, table-bits' or, font-glyphs' glyphs added only where
# missing; resrecipes.py: card-icon-art finds the icon another mod already appended and changes nothing, and
# sotn-card-icon and item-icon-art find their icon already in its cell). An overlay of these made on such a layered
# file is not "made on another mod's version" (no note, so no "may not work"), as long as the game's own file under it
# is the one it was tested on (_composes). A carried file, or any other recipe, built on another base still is.
COMPOSING_KINDS = frozenset({"chest-items", "card-icon-art", "text-add", "enemy-drops", "table-bits", "font-glyphs",
                             "sotn-card-icon", "item-icon-art", "rom-icon"})   # (rom-icon: as item-icon-art, A7)
# Resource recipes one mod may run more than once on one file: the icon sheet kinds, which only fill free cells of the
# sheet they read. The second runs on the sheet as the first left it (_resource_run's base), so one mod can put its own
# drawings (item-icon-art) and icons from a ROM (rom-icon) on one sheet, or more than eight of either.
CHAINING_KINDS = frozenset({"sotn-card-icon", "item-icon-art", "rom-icon"})


def _composing(o):
    """Whether the overlay is made by a recipe of COMPOSING_KINDS (not a carried file, not a new file)."""
    return bool(o.get("build")) and not o.get("file") and not o.get("new") and o["build"]["kind"] in COMPOSING_KINDS


# A note of an overlay made on another mod's version of its file (check()'s reason then says such a stack is usually
# fine: Gunner feedback 2026-12-06)
STACKED_RE = re.compile(r" is made on .+'s version, not on the file it was tested with$")


def _composes(stack, o, before, chain):
    """Whether the overlay o, made on what the mods before it (before: their titles) and this mod's own earlier
    overlays on its target left, is as tested by design: its recipe composes (COMPOSING_KINDS), every mod before it
    changed the file only with such recipes (Stack.layered), and the game's own file under them all is the one o's
    chain was tested on. chain: None for this mod's first overlay on the file (its expect_sha256 is then the game's
    own file's), else whether this mod's earlier overlays on it were (tested or composed)."""
    if not before or not _composing(o) or not stack.layered(o["target"]):
        return False
    if chain is not None:
        return chain
    orig = stack.original(o["target"])
    return orig is not None and _sha(orig) == o["expect_sha256"]


class Stack:
    """The game files as the mods so far (in the loader's order) leave them: where the next mod's overlays start."""

    def __init__(self, game_data, files=None, dlc_root=None):
        self.game_data, self.files, self.dlc_root = game_data, files, dlc_root
        self.data, self.by, self.titles, self._orig = {}, {}, {}, {}
        self._layered = {}   # (target -> layered(): every mod so far changed it only with COMPOSING_KINDS recipes)
        self.names = {}   # (new files' targets -> the game's spelling, for the redirect table's listings)
        self._dlc = None

    def dlc_claimed(self, n):
        """How many installed official folders say they are package n."""
        self.dlc_folder(n)
        return self._claims.get(n, 0)

    def dlc_folder(self, n):
        """The folder name of installed official DLC package n in dlc_root (the content packages folder), or None."""
        if self._dlc is None:
            self._dlc, self._claims = {}, {}
            spare = officialdlc.spares(self.dlc_root) if self.dlc_root else ()   # (the same DLC twice: the folder the game uses)
            for d in sorted(os.listdir(self.dlc_root)) if self.dlc_root and os.path.isdir(self.dlc_root) else []:
                if not gamepaths.is_official(d) or d in spare or \
                        d.lower().startswith(tuple(x.lower() for x in gamepaths.CUSTOM_PREFIXES)):
                    continue
                k = pkgnum.of_folder(os.path.join(self.dlc_root, d))
                if k:
                    self._dlc[k] = None if k in self._dlc else d   # (two claim it: which one the game reads is unknown)
                    self._claims[k] = self._claims.get(k, 0) + 1
        return self._dlc.get(n)

    def original(self, target):
        if target not in self._orig and (split_dlc(target) or split_dlc_module(target)):
            n, rel = split_dlc(target) or split_dlc_module(target)
            folder = self.dlc_folder(n)
            p = gamepaths.spelled(os.path.join(self.dlc_root, folder), rel) if folder else None
            if p and os.path.isfile(p):
                with open(p, "rb") as f:
                    self._orig[target] = f.read()
            else:
                self._orig[target] = None
        if target not in self._orig:
            if self.files:
                self._orig[target] = self.files.original(target)
            else:
                p = gamepaths.spelled(self.game_data, target)
                self._orig[target] = open(p, "rb").read() if os.path.isfile(p) else None
        return self._orig[target]

    def get(self, target):
        return self.data[target] if target in self.data else self.original(target)

    def has_folder(self, target):
        """Whether the folder a target's file goes in exists in the game (for a dlc: target, in that installed
        package's folder): the HoD proxy adds a new file only to a folder that does."""
        d = split_dlc(target)
        if d:
            folder = self.dlc_folder(d[0])
            base = os.path.join(self.dlc_root, folder) if folder else None
            rel = d[1]
        else:
            base, rel = self.game_data, target
        return bool(base) and os.path.isdir(os.path.dirname(gamepaths.spelled(base, rel)))

    def commit(self, mod_id, res, title=None):
        """A mod that is on: its files become the start for the mods after it."""
        self.titles[mod_id] = title or mod_id
        plan = res.get("plan") or {}
        for target, data in (plan.get("files") or {}).items():
            mine = [o for o in plan.get("overlays") or [] if o["target"] == target]
            self._layered[target] = self.layered(target) and bool(mine) and all(_composing(o) for o in mine)
            self.data[target] = data
            self.by.setdefault(target, []).append(mod_id)
        self.names.update(plan.get("names") or {})

    def layered(self, target):
        """Whether every mod so far changed target only with recipes that compose on top of each other by design
        (COMPOSING_KINDS): True for a file no mod changed, False for one changed other than through commit()."""
        return self._layered.get(target, target not in self.by and target not in self.data)


def shadowing_packages(packages_root, o):
    """Installed content packages (folders in packages_root) that carry a file at the overlay's target path: the game
    may read that copy instead of the game-data file the overlay changes."""
    if not packages_root or not os.path.isdir(packages_root):
        return []
    return sorted(d for d in os.listdir(packages_root) if os.path.isfile(gamepaths.spelled(os.path.join(packages_root, d), o["target"])))


def _texture_files(patch, plan, stack, notes):
    """A behaviour mod's assets.textures (spec v0.52): its PNGs made into one new sprite (texture_art.files,
    from the mod's files only), added to plan["files"] as new game files (plan["names"] their spelling) -> the "assets"
    data file's "textures" ({id: {"path", "frame", "w", "h"}}), or None when the block has none. A file the game or a
    mod above this one already has is refused; the conversion's notes join notes."""
    tx = ((patch.m.get("behaviour") or {}).get("assets") or {}).get("textures")
    if not tx:
        return None
    try:
        out, info, tnotes = texture_art.files(patch.id, tx, lambda n: patch.files.get(n))
    except texture_art.TextureError as e:
        raise PatchError("behaviour.assets.%s" % e) from None
    if not stack.game_data and not stack.files:
        raise PatchError("the game's data folder was not found (the textures' sprite goes there)")
    for t in sorted(out):
        before = [stack.titles.get(x, x) for x in stack.by.get(t, [])]
        if before:
            raise PatchError("%s adds %s too: only one mod may add a new file (two mods with the same textures' "
                             "file name)" % (before[-1], t))
        if t in plan["files"] or stack.original(t) is not None:
            raise PatchError("the game or this mod already has %s (the textures' file name is taken)" % t)
        plan["files"][t] = out[t]
        plan["names"][t] = t   # (the redirect table's key: the full game path, lower case already)
    notes.extend(tnotes)
    return info


class NeedsResources(Exception):
    """A resource recipe can't run: the mod's files from the player's own disc are not taken yet."""


def _resource_run(patch, build, stack, res, runs, values=None, base=None):
    """One run of a resource recipe for this check (shared by every overlay and feature data file naming the same kind
    and params): {"outputs": {name: bytes}, "inputs": {game path: sha256}}. Its game files are the stack's (what the
    mods above this one left), never this mod's own earlier overlays, except base: (target, bytes), the file as this
    mod's earlier overlays of CHAINING_KINDS left it, which the run reads instead of the stack's. values: the mod's
    option values (only the overlays that are on for them take an output)."""
    key = json.dumps([build["kind"], build["params"]], sort_keys=True)
    rkey = key if base is None else json.dumps([build["kind"], build["params"], base[0], _sha(base[1])], sort_keys=True)
    read = stack.get if base is None else (lambda path: base[1] if path == base[0] else stack.get(path))
    if rkey not in runs:
        if resrecipes.is_game(build["kind"]):   # (reads only the game's files and the mod's own: no dump)
            src = None
        else:
            sid = _disc_source(patch.m["resources"], build["kind"], build["params"])   # (its files' source)
            if sid is None:
                raise PatchError("%s: the mod's resources block takes none of its disc files" % build["kind"])
            optional = _optional_source(patch.m["resources"], sid)
            given = not optional or (values or {}).get("res." + sid) == "ready"
            if res is None and given:
                raise NeedsResources()
            if not given:   # (an optional source not given: the kind makes what it can without it)
                src = None
            elif resrecipes.rom_of(build["kind"], build["params"]) is not None:
                src = resrecipes.ResourceFiles(res, sid)
            else:
                src = res.dump(sid)
        try:
            outputs, inputs = resrecipes.made(build["kind"], build["params"], src, read,
                                              res.out_dir if res is not None else None,
                                              files=getattr(patch, "files", None))
        except (resrecipes.RecipeError, resources.ResourceError) as e:
            raise PatchError("the mod's files can't be made from your disc and game files (%s)" % e) from None
        claimed = {o["build"]["output"] for o in patch.m["overlays"] if o["build"] and
                   o["build"]["kind"] in RESOURCE_RECIPES and _holds(o["if"], values or {}) and
                   json.dumps([o["build"]["kind"], o["build"]["params"]], sort_keys=True) == key}
        claimed |= {d["file"] for f in patch.m.get("features") or [] for d in f.get("data", []) if
                    json.dumps([d["build"]["kind"], d["build"]["params"]], sort_keys=True) == key}
        claimed |= {b["output"] for _w, b in behaviour_builds(patch.m) if   # (behaviour data and bins: audit C3)
                    json.dumps([b["kind"], b["params"]], sort_keys=True) == key}
        made_by_package = any(json.dumps([r["kind"], r["params"]], sort_keys=True) == key
                              for s in patch.m.get("packages") or [] for r in s.get("make", {}).values()) or \
            _art_run(patch, key)
        named = {f["id"] for f in patch.m.get("features") or []} | menu_icon_value_ids(patch.m)   # (a menu_icons
        # frame names a values output too: audit A9)
        for name in outputs:   # (a package's files are its make's: hodlib/modpackage.py; computed settings are
            dst = resrecipes.output(build["kind"], build["params"], name)   # the features' the mod names)
            # (a "data" output is a behaviour data file, never a game file: a package's run may make one the mod
            # doesn't take, as cotm-nathan-art's dss_art.json for a mod without the host Nathan)
            # (and a "feature" output the mod names no feature for: cotm-nathan-art's nathan-dss.dat for the host-only
            # Nathan, whose package makes the run and whose compiled feature is retired)
            if (dst[0] in ("package", "headers", "data", "feature") and made_by_package) or \
                    (dst[0] == "values" and dst[1] in named) or dst[0] == "cells":   # (where its icons with an id
                # went: _overlays reads it, never served)
                claimed.add(name)
        extra = sorted(set(outputs) - claimed)
        if extra:   # (files the sprites name that the mod would not serve: another version of a game file)
            raise PatchError("%s made %s, which this mod doesn't serve (another version of a game file it reads?)" % (
                build["kind"], ", ".join(extra[:4]) + (" ..." if len(extra) > 4 else "")))
        runs[rkey] = {"outputs": outputs, "inputs": inputs, "kind": build["kind"], "params": build["params"]}
    return runs[rkey]


def _art_run(patch, key):
    """Whether one of a format 2 mod's "art" recipes is this run ([kind, params] as JSON): its files are the shared package's."""
    mod = patch.m.get("mod2")
    if mod is None:
        return False
    from . import sharedpack
    for a in mod.art:
        try:
            if json.dumps([a.kind, sharedpack.recipe_params(a)], sort_keys=True) == key:
                return True
        except sharedpack.PackError:   # (mod2check.readiness says so)
            continue
    return False


def _icon_ids(v):
    """The icon ids v's {"icon": id} references name."""
    if _is_icon_ref(v):
        return [v["icon"]]
    if isinstance(v, dict):
        return [i for x in v.values() for i in _icon_ids(x)]
    if isinstance(v, list):
        return [i for x in v for i in _icon_ids(x)]
    return []


def _probe_tested(patch, v, what):
    """v's item and character references with the numbers the mod was made with (no start's numbers given)."""
    try:
        v = charseats.probe(v, patch.m.get("characters"), what)
        return itemslots.probe(v, patch.id, patch.m.get("item_slots"), what, True)
    except (charseats.SeatError, itemslots.ItemError) as e:
        raise PatchError(str(e)) from None


def _overlays(patch, values, game_data, stack, packages_root, notes, res=None, runs=None, names=None, fdata=None,
              feature_ids=(), fvalues=None, resolve=None, bdata=None, record=None, icells=None, skip=()):
    """The patch's files, made on what the mods before it left: ({target: bytes}, {overlay id: recipe info}).
    Several overlays of one mod may build one file in turn: each one's expect_sha256 is the file as the one before left
    it, so the chain is as tested while every step is. res: the mod's resources (resources.Reader) for its resource
    recipes, or None when they are not taken yet (NeedsResources); runs: {} that keeps their runs for this check; names:
    {} that gets the game's spelling of each new file a resource recipe makes (for the redirect table's listings);
    fdata: {} that gets {feature id: {file: bytes}}, the data files of the features in feature_ids; fvalues: {} that
    gets {feature id: {key: number}}, their computed settings (COMPUTED_SETTINGS) from the same runs; bdata: {} that
    gets {"data" | "bins": {name: bytes}}, the behaviour block's files a recipe makes (audit C3), when "behaviour" is
    in feature_ids. record: {} that gets what the files come out as, for `hodtools build-hashes` (hodlib/modcheck.py):
    {("overlay", id): {"expect_sha256": the file it starts from (None: a new file), "sha256": the file made with the
    tested numbers}, ("feature", id, file) / ("behaviour", "data" | "bins", name): {"sha256"}}. resolve(v, what):
    an overlay's item references (raw_params) with this start's numbers; when they differ from the ones the mod was
    made with, the file is made with those first (its sha256 must match: the chain is the tested one), then with these
    (the file served). icells: {} that gets {icon id: cell}, where this start put the mod's icons with an id (their
    runs' cells outputs); a later overlay's {"icon": id} references take these cells."""
    out, infos = {}, {}
    tout = {}   # (target -> the file as this mod's overlays so far make it with the tested numbers: the chain the pins
    #            check; out holds the one served)

    placed = {} if icells is None else icells   # (icon id -> this start's cell)

    def params_now(o):
        if o.get("raw_params") is None or (resolve is None and not _has_icon_refs(o["raw_params"])):
            return o["build"]["params"]
        v = o["raw_params"]
        if _has_icon_refs(v):
            missing = sorted({r for r in _icon_ids(v) if r not in placed})
            if missing:
                raise PatchError("overlay %s names the icon %s, which no overlay before it puts on a sheet with these "
                                 "options (an icon recipe goes above the rows that name its icons)" % (
                                     o["id"], missing[0]))
            v = _sub_icons(v, placed, "overlay %s" % o["id"])
        try:
            return recipes.parse(o["build"]["kind"], resolve(v, "overlay %s" % o["id"]) if resolve is not None else
                                 _probe_tested(patch, v, "overlay %s" % o["id"]))
        except recipes.RecipeError as e:
            raise PatchError("overlay %s: %s" % (o["id"], e)) from None
    runs = {} if runs is None else runs
    tested = {}   # (target -> whether this mod's version of it so far is the one it was tested with)
    composed = {}   # (target -> whether it is made on other mods' versions by recipes that compose by design: _composes)
    other = set()   # (targets this mod's other overlays make: a resource recipe must not read them)
    chains = set()   # (targets only CHAINING_KINDS recipes of this mod made so far: the next such one runs on out[t])
    for o in patch.m["overlays"]:
        if not _holds(o["if"], values) or o["id"] in skip:
            continue
        t = o["target"]
        if o["build"] and o["build"]["kind"] in RESOURCE_RECIPES:
            if not game_data:
                raise PatchError("the game's data folder was not found (it holds %s)" % t)
            before = [stack.titles.get(x, x) for x in stack.by.get(t, [])]
            d = split_dlc(t)
            shadow = [] if d else shadowing_packages(packages_root, o)   # (as for any overlay: changed or new, a
            if shadow:                                                   # package's copy may be what the game reads)
                raise PatchError("the DLC package %s has its own %s, which the game may read instead of the one this "
                                 "mod %s" % (shadow[0], t, "adds" if o["new"] else "changes"))
            if d and stack.dlc_claimed(d[0]) > 1:
                raise PatchError("%d installed folders say they are official DLC package %d: take out the copies that "
                                 "aren't the game's" % (stack.dlc_claimed(d[0]), d[0]))
            if d and not stack.dlc_folder(d[0]):
                raise PatchError("official DLC package %d (this mod adds %s to it) is not installed" % d)
            chained = t in out and t in chains and o["build"]["kind"] in CHAINING_KINDS and not o["new"]
            if t in out and not chained:
                raise PatchError("%s is made twice by this mod" % t)
            run = _resource_run(patch, o["build"], stack, res, runs, values, base=(t, out[t]) if chained else None)
            data = run["outputs"].get(o["build"]["output"])
            if data is None:
                raise PatchError("%s did not come out of %s (another version of a game file it reads?)" % (
                    o["build"]["output"], o["build"]["kind"]))
            for name, b in run["outputs"].items():   # (where its icons with an id went: item_icons.place_icons)
                if o["build"]["kind"] in CHAINING_KINDS and name.endswith(".cells.json") and \
                        resrecipes.output(o["build"]["kind"], o["build"]["params"], name)[0] == "cells":
                    try:
                        got = json.loads(b.decode("utf-8"))
                    except ValueError:
                        got = None
                    if not isinstance(got, dict) or not all(isinstance(c, int) for c in got.values()):
                        raise PatchError("%s: %s is not {icon id: cell}" % (o["build"]["kind"], name))
                    placed.update(got)
            if o["new"]:
                if before:
                    raise PatchError("%s adds %s too: only one mod may add a new file" % (before[-1], t))
                if stack.original(t) is not None:
                    raise PatchError("official DLC package %d already has its own %s (another version of that DLC?)" % d
                                     if d else "the game already has its own %s (another version of the game?)" % t)
                stock = True
                if names is not None:
                    names[t] = resrecipes.output(o["build"]["kind"], o["build"]["params"], o["build"]["output"])[1]
            elif chained:   # (on the sheet as this mod's earlier icon overlays left it: tested while they were)
                src = out[t]
                noted = not tested[t] and not composed.get(t)   # (an earlier overlay said so already)
                stock = not before and tested[t] and _sha(src) == o["expect_sha256"]
                composed[t] = not stock and _composes(stack, o, before, tested[t] or composed.get(t, False))
                if not stock and not noted and not composed[t]:
                    notes.append("%s is made on %s, not on the file it was tested with" % (
                        t, "%s's version" % " and ".join(before) if before else "another version of the game's"))
            else:
                src = stack.get(t)
                if src is None:
                    raise PatchError("the game's %s is missing" % t)
                stock = not before and _sha(src) == o["expect_sha256"]
                composed[t] = not stock and _composes(stack, o, before, None)   # (card-icon-art: by design)
                if not stock and not composed[t]:
                    notes.append("%s is made on %s, not on the file it was tested with" % (
                        t, "%s's version" % " and ".join(before) if before else "another version of the game's"))
            same = _as_pinned(t, data, o["sha256"])
            if stock and not same:
                notes.append("%s comes out different from the file tested (another version of a game file it reads)" % t)
            if record is not None:
                record[("overlay", o["id"])] = {"expect_sha256": None if o["new"] else _sha(src), "sha256": _sha(data)}
            out[t] = data
            tested[t] = stock and same
            if o["build"]["kind"] in CHAINING_KINDS and not o["new"] and (t in chains or not chained):
                chains.add(t)
            continue
        other.add(t)
        chains.discard(t)
        shadow = [] if split_dlc(t) else shadowing_packages(packages_root, o)
        if shadow:
            raise PatchError("the DLC package %s has its own %s, which the game may read instead of the one this mod "
                             "changes" % (shadow[0], t))
        if not game_data:
            raise PatchError("the game's data folder was not found (it holds %s)" % t)
        before = [stack.titles.get(x, x) for x in stack.by.get(t, [])]
        d = split_dlc(t)

        def read(rel):
            b = stack.get(rel)
            if b is None:
                raise ValueError("the game's %s is missing" % rel)
            return b
        if o.get("new"):   # (a file the game doesn't have: made from other game files, into an installed package)
            if d and stack.dlc_claimed(d[0]) > 1:
                raise PatchError("%d installed folders say they are official DLC package %d: take out the copies that "
                                 "aren't the game's" % (stack.dlc_claimed(d[0]), d[0]))
            if d and not stack.dlc_folder(d[0]):
                raise PatchError("official DLC package %d (this mod adds %s to it) is not installed" % d)
            if before or t in out:
                raise PatchError("%s adds %s too: only one mod may add a new file" % (
                    before[-1] if before else "another of its overlays", t))
            if stack.original(t) is not None:
                raise PatchError("official DLC package %d already has its own %s (another version of that DLC?)" % d
                                 if d else "the game already has its own %s" % t)
            kind, params, now = o["build"]["kind"], o["build"]["params"], params_now(o)
            try:
                tried = recipes.run(kind, params, read, None, pkg=d[0] if d else 0)   # (with the tested numbers)
                data = tried if now is params else recipes.run(kind, now, read, None, pkg=d[0] if d else 0)
                pins = [(rel, sha) for rel, sha in recipes.sources(kind, params) if sha]
                stock = all(_sha(read(rel)) == sha for rel, sha in pins)
            except (ValueError, IndexError, struct.error, OSError) as e:
                raise PatchError("%s can't be made from the game's files (%s)" % (t, e)) from None
            if not stock:
                notes.append("%s is made from another version of %s than the one it was tested with" % (
                    t, " and ".join(rel for rel, sha in pins if _sha(read(rel)) != sha)))
            elif _sha(tried) != o["sha256"]:
                notes.append("%s comes out different from the file tested" % t)
            out[t], tout[t] = data, tried
            tested[t] = stock and _sha(tried) == o["sha256"]
            if record is not None:
                record[("overlay", o["id"])] = {"expect_sha256": None, "sha256": _sha(tried)}
            continue
        src = out[t] if t in out else stack.get(t)
        if src is None:
            raise PatchError("the game's %s is missing" % t if not d else
                             "%d installed folders say they are official DLC package %d: take out the copies that aren't "
                             "the game's" % (stack.dlc_claimed(d[0]), d[0]) if stack.dlc_claimed(d[0]) > 1 else
                             "official DLC package %d has no %s (another version of that DLC?)" % d
                             if stack.dlc_folder(d[0]) else
                             "official DLC package %d (it holds %s) is not installed" % d)
        tsrc = tout.get(t, src)   # (what the overlays before made with the tested numbers: what the pins check)
        noted = t in out and not tested[t] and not composed.get(t)   # (an earlier overlay of this mod on it said so
        stock = not before and (t not in out or tested[t]) and _sha(tsrc) == o["expect_sha256"]   # already)
        composed[t] = not stock and _composes(stack, o, before, (tested[t] or composed.get(t, False)) if t in out else None)
        if o["file"]:
            if before:
                raise PatchError("%s changes %s before it, and this mod replaces the whole file: put it above %s in the "
                                 "list" % (before[-1], t, before[-1]))
            data = tried = patch.files[o["file"]]   # (tried: the mod's own file, what its sha256 names)
            if t.lower().endswith(".xsb"):   # (a finished bank of the mod's: its stage sounds fade with the distance)
                from . import hostparts
                data = hostparts.near_bank(data)[0]
            if not stock:
                notes.append("the game's %s is not the version this mod was made for (its own file replaces it)" % t)
        else:
            tried = None   # (the file made with the tested numbers, when they differ from this start's)
            try:
                if o["build"]["kind"] == "opd-append":
                    data, infos[o["id"]] = opd.build(src, o["build"], read)
                    tried = data if tsrc is src else opd.build(tsrc, o["build"], read)[0]
                else:   # (hodlib/recipes.py: a table or stage file made from the player's own)
                    now = params_now(o)
                    base = stack.original(t) if o["build"]["kind"] == "chest-items" else None   # (chest-items: the
                    # game's own; text ids: the package the file is in; item references: tested first, see above)
                    tried = recipes.run(o["build"]["kind"], o["build"]["params"], read, tsrc, base, pkg=d[0] if d else 0)
                    data = tried if now is o["build"]["params"] and tsrc is src else \
                        recipes.run(o["build"]["kind"], now, read, src, base, pkg=d[0] if d else 0)
            except (ValueError, IndexError, struct.error, OSError) as e:
                raise PatchError("%s can't be made from %s (%s)" % (
                    t, "%s's version" % before[-1] if before else "the game's", e)) from None
            if stock and _sha(tried) != o["sha256"]:
                notes.append("%s comes out different from the file tested (another version of a game file it reads)" % t)
            elif not stock and not noted and not composed[t]:
                notes.append("%s is made on %s, not on the file it was tested with" % (
                    t, "%s's version" % " and ".join(before) if before else "another version of the game's"))
        tried = data if tried is None else tried
        out[t], tout[t] = data, tried
        tested[t] = stock and _sha(tried) == o["sha256"]
        if record is not None:
            record[("overlay", o["id"])] = {"expect_sha256": _sha(tsrc), "sha256": _sha(tried)}
    for f in patch.m.get("features") or []:   # (data files of the features this start runs, from the same runs)
        if fdata is None or f["id"] not in feature_ids:
            continue
        for d in f.get("data", []):
            if not game_data:
                raise PatchError("the game's data folder was not found")
            data = _resource_run(patch, d["build"], stack, res, runs, values)["outputs"].get(d["build"]["output"])
            if data is None:
                raise PatchError("%s did not come out of %s" % (d["file"], d["build"]["kind"]))
            if _sha(data) != d["sha256"]:
                notes.append("%s's %s comes out different from the file tested (another version of a game file it "
                             "reads)" % (f["id"], d["file"]))
            if record is not None:
                record[("feature", f["id"], d["file"])] = {"sha256": _sha(data)}
            fdata.setdefault(f["id"], {})[d["file"]] = data
    if bdata is not None and "behaviour" in feature_ids:   # (behaviour data and bins from the same runs: audit C3)
        for key in BEHAVIOUR_OUTPUTS:
            for d in (patch.m.get("behaviour") or {}).get(key) or []:
                if "build" not in d:
                    continue
                data = _resource_run(patch, d["build"], stack, res, runs, values)["outputs"].get(d["build"]["output"])
                if data is None:
                    raise PatchError("%s did not come out of %s" % (d["build"]["output"], d["build"]["kind"]))
                if _sha(data) != d["sha256"]:
                    notes.append("its behaviour %s file %s comes out different from the file tested (another version "
                                 "of a game file it reads)" % ("data" if key == "data" else "bin", d["name"]))
                if record is not None:
                    record[("behaviour", key, d["name"])] = {"sha256": _sha(data)}
                bdata.setdefault(key, {})[d["name"]] = data
    if fvalues is not None:   # (computed settings of the features this start runs: card-icon-art's frames)
        for run in runs.values():
            try:
                got = resrecipes.values(run["kind"], run["params"], run["outputs"])
            except (resrecipes.RecipeError, ValueError) as e:
                raise PatchError(str(e)) from None
            for fid, vals in got.items():
                if fid in feature_ids or fid in menu_icon_value_ids(patch.m):   # (a menu_icons frame names them: A9)
                    fvalues.setdefault(fid, {}).update(vals)
    for run in runs.values():   # (a conversion read the game's file where this mod hands the game its own version)
        clash = sorted(other & set(run["inputs"]))
        if clash:
            raise PatchError("this mod's resource recipe reads %s, which this mod also changes" % ", ".join(clash))
    return out, infos


def check(patch, exe_path, game_data=None, chosen=None, allowed=None, packages_root=None, stack=None, resources=None,
          slots=None, seats=None, record=None):
    """How the patch fits the configured game, before anything is written:
    {status: compatible | potential | incompatible, reason, build, family, plan}.
    plan = {"early": [(write id, rva, expect, write, group)], "early_lib": [(write id, library file, rva, expect,
            write, group)], "modules": {module: [group]}, "overlays": [overlay], "files": {target: bytes}}.
    stack: the game files as the mods above this one leave them (Stack; None: as the game has them).
    packages_root: the folder of installed DLC packages (an overlay is refused when one of them has the same file).
    resources: the mod's files from the player's own disc (resources.Reader) for its resource recipes, None when they
    are not taken yet: then the status is "needs-files" (no plan). The plan also holds "names" ({new file's target: the
    game's spelling}), "feature_data" ({feature id: {file: bytes}}), "feature_values" ({feature id: {key: number}},
    the settings the loader works out from the mod's runs: COMPUTED_SETTINGS) and "behaviour_data" ({"data" | "bins":
    {name: bytes}}: its behaviour files a recipe makes, audit C3).
    slots: this start's item numbers (itemslots.Slots, the Mod Loader's scan) for a mod that is on: its item references
    resolve to them (plan["settings"]: its features' settings so resolved; plan["behaviour"]: its behaviour rows and
    items data); None: to the numbers the mod was made with.
    seats: this start's character seats (charseats.Seats, the Mod Loader's scan) for a mod that is on: its character
    references resolve to them first, then its item references to slots (plan["seats"]: {character uuid: seat} of its
    own characters); None: to the seats it was made with (charseats.probe).
    record: {} that gets what each overlay's and data file's file comes out as (_overlays: hodlib/modcheck.py)."""
    if patch.m.get("mod2"):   # (hodtools check; the Mod Loader's scan asks mod2check itself, with its start)
        from . import mod2check
        stack = stack or Stack(game_data, None, packages_root)
        env = mod2check.env_of(exe_path, stack)
        return mod2check.check(patch, mod2check.Start(env, [(patch, False)]), slots, seats, stack=stack, chosen=chosen,
                               packages=packages_root, reader=resources, record=record)
    values = patch.option_values(chosen)
    try:   # (an optional source's state, for res.<source> conditions)
        values.update(source_values(patch, resources))
    except PatchError as err:
        return {"status": "incompatible", "reason": str(err), "build": None, "family": None, "plan": None}
    dlc_stack = stack if stack is not None and stack.dlc_root else Stack(game_data, None, packages_root)
    values.update(dlc_values(patch, dlc_stack))   # (dlc.<NN> conditions: that official package installed or not)
    gone = sorted(n for n in package_dlc(patch) if not dlc_stack.dlc_folder(n))
    if gone:   # (its package is made from that DLC's files: hodlib/modpackage.py)
        return {"status": "incompatible", "reason": "needs the %s DLC (official package %s), which is not installed" % (
            " and ".join(gamepaths.OFFICIAL_NAMES.get(n, "%02d" % n) for n in gone), ", ".join("%02d" % n for n in gone)),
            "build": None, "family": None, "plan": None}
    off = [c for c in patch.m["needs"] if allowed is not None and c not in allowed]
    if off:
        return {"status": "incompatible", "reason": "needs %s, which the Mod Loader is set not to allow" % ", ".join(off),
                "build": None, "family": None, "plan": None}
    try:
        ident = identify(exe_path)
    except PatchError as err:
        return {"status": "incompatible", "reason": str(err), "build": None, "family": None, "plan": None}
    fam, build = ident["family"], ident["build"]
    for b in patch.m["builds"]:   # (builds the patch knows by hash, newer than this loader)
        if b["sha256"] and b["sha256"] == ident["sha256"]:
            build, fam = b["name"], b["family"]
    res = {"status": "incompatible", "reason": "", "build": build, "family": fam, "plan": None}
    exe_bound = bool(patch.m["groups"])   # (a mod that only changes game files does not depend on the exe)
    feats = patch.m.get("features") or []
    stt = patch.m.get("stage_time")
    sva = patch.m.get("survival_arena")
    fork_why = None   # (an OpenHoD build with its own mod host, API 2 or later: its source does what these mods did)
    fork_heap = None
    heap_grow = False   # (the sound-heap mod on a heap-grow OpenHoD build: plan["heap_grow"], Game-sense's check)
    fork_route =_fork_route(exe_path)
    fork_stt = False   # (an OpenHoD build that sets a chapter's time limit in its own stage start: no watcher)
    if fork_route and stt and _fork_stage_time(exe_path):
        fork_stt = True   # (the limits go in kinds\stage_time.txt: plan["fork_stage_time"], stagetime.fork_text)
    sva_off = bool(fork_route and sva and fork_survival_chapters(exe_path))   # (the chapter is chosen in the game: the block does nothing)
    if sva_off:
        sva = None
    fork_sva = False   # (an OpenHoD build that plays the Survival arena in its own stage start: no watcher)
    if fork_route and sva and _fork_survival_arena(exe_path):
        fork_sva = True   # (the pick goes in kinds\survival_arena.txt: plan["fork_survival_arena"], survivalarena.fork_text)
    if patch.m.get("text_keys") and not (fork_route and _fork_text_keys(exe_path)):   # (only OpenHoD's text lookup
        # answers text keys: elsewhere the mod's text would show as nothing)
        res["reason"] = ("it has text by name (text_keys), which only an OpenHoD build with %s shows (fork row "
                         "T-recomp-fork-text-keys)" % "text-keys")
        return res
    if fork_route and ((stt and not fork_stt) or (sva and not fork_sva)):   # (the Mod Loader's watcher would write
        # the game's memory: never on OpenHoD)
        res["reason"] = ("it uses a %s block, which the Mod Loader sets in the game's memory; %s, and this build doesn't do "
                         "it in source yet (fork row %s)" % ("stage_time" if stt and not fork_stt else "survival_arena",
                                                             NO_WRITES, FORK_ROW_STAGE))
        return res
    if fork_route and (exe_bound or patch.uuid in FORK_BUILT_IN) and not _fork_host(exe_path):
        res["reason"] = ("this OpenHoD build is older than its mod host (mod host API 2, or its openhod.json can't be read): "
                         "%s and this build doesn't do the mod's work itself; update it from the Mod Loader's OpenHoD page" % NO_WRITES)
        return res
    if fork_route and (exe_bound or patch.uuid in FORK_BUILT_IN):
        if patch.uuid not in FORK_BUILT_IN:
            res["reason"] = ("changes the game's code by address; this game is the OpenHoD build, which doesn't take code "
                             "patches (%s; fork row: %s)" % (NO_WRITES, fork_row(patch)))
            return res
        fork_why = FORK_BUILT_IN[patch.uuid]
        build, fam = "hodfork", fam or "harmonyrecomp"
        res["build"], res["family"] = build, fam
        if patch.uuid == SOUND_HEAP_UUID and heap_grows_for(exe_path):
            fork_why = FORK_HEAP_GROW_WHY   # (the heaps grow by themselves: no size to pass on)
            heap_grow = True
        elif patch.uuid == SOUND_HEAP_UUID:   # (the sizes go into the copy's hodmods/copy.txt: enemyproxy.sync_fork_heap)
            def mib(v):   # (an option's MiB; anything else: no choice)
                return int(v) if isinstance(v, str) and v.isdigit() else None
            fork_heap = {"sound": mib(values.get("size")) or None, "objects": mib(values.get("objects")) or None}
        if patch.uuid == SOUND_HEAP_UUID:   # (its file table part: the fork's own, T-recomp-fork-limit-file-table)
            fork_why += fork_file_table_note(exe_path)
        exe_bound, feats = False, []   # (nothing is written to the exe, and no HoD proxy feature is asked for)
    fork_engine = None   # (an OpenHoD build that runs the behaviour engine and hub features in source: phase F5)
    if not exe_bound and (feats or stt or sva) and not fork_why:
        fork_engine = _fork_engine(exe_path)
    if fork_engine is not None:   # (stage_time and survival_arena are refused above on an OpenHoD build without
        # "stage-time" / "survival-arena" in its stamp)
        build, fam = "hodfork", fam or "harmonyrecomp"   # (as FORK_BUILT_IN: the fork is HarmonyRecomp v0.6.0 source)
        res["build"], res["family"] = build, fam
        unserved = [f["id"] for f in feats if fam in f["families"] and f["id"] not in fork_engine and
                    f["id"] not in OPTIONAL_FEATURES]   # (an optional one runs the mod without it, as on the proxy)
        if unserved:   # (never half on: e.g. engine kinds, card-icon, wide-maps are not in OpenHoD yet)
            res["reason"] = "it needs %s, which this OpenHoD build doesn't run" % ", ".join(unserved)
            return res
    if (exe_bound or feats or stt or sva) and not fam:
        res["reason"] = "not a game build these patches know"
        return res
    for blk in (stt, sva):
        if blk and fam not in blk["families"]:
            res["reason"] = "made for %s only" % _family_names(blk["families"])
            return res
    if feats and not any(fam in f["families"] for f in feats):
        res["reason"] = "made for %s only" % _family_names(x for f in feats for x in f["families"])
        return res
    if feats and not exe_bound and fork_engine is None and \
            not named_build({b["name"]: b for b in patch.m["builds"]}, build):   # (the HoD proxy runs a feature on
        # the builds it knows only: on any other its feature stays off, so the mod can't be on there; an OpenHoD build
        # runs the ones its stamp lists in its own source, checked above)
        res["reason"] = "made for %s only (the HoD proxy runs it on that build)" % " and ".join(dict.fromkeys(
            (lambda m: "%s v%s" % ({"harmonyrecomp": "the older PC build"}.get(m.group(1), m.group(1).capitalize()), m.group(2)) if m else b["name"])(re.match(r"([a-z]+)-v(\d[\d.]*)", b["name"]))
            for b in patch.m["builds"])) if patch.m["builds"] else \
            "it names no build in \"builds\", and the HoD proxy runs a feature only on the builds a mod names"
        return res
    groups = [] if fork_why else [g for g in patch.m["groups"] if fam in g["families"] and _holds(g["if"], values)]
    if exe_bound and not groups:
        res["reason"] = "made for %s only" % _family_names(x for g in patch.m["groups"] for x in g["families"])
        return res
    e = Exe(ident["path"]) if exe_bound else None
    notes = []
    plan = {"early": [], "early_lib": [], "modules": {}, "overlays": [o for o in patch.m["overlays"] if _holds(o["if"], values)],
            "features": [f["id"] for f in feats if fam in f["families"]], "stage_time": bool(stt) and not fork_stt,
            "survival_arena": bool(sva) and not fork_sva}
    if fork_stt:   # (no watcher: the stage start in source reads the limits the start writes, stagetime.fork_text)
        plan["fork_stage_time"] = True
    if fork_sva:   # (no watcher: the stage start in source plays the arena the start writes, survivalarena.fork_text)
        plan["fork_survival_arena"] = True
    if sva_off:
        plan["survival_chapters"] = True
    if patch.m.get("text_keys"):   # (the start writes kinds\text_keys.txt: textkeys.fork_text)
        plan["fork_text_keys"] = True
    if fork_heap is not None:
        plan["fork_heap"] = fork_heap
    if heap_grow:
        plan["heap_grow"] = True
    libraries = {}   # (module -> its library, read once per check)
    plan["names"], plan["feature_data"], plan["feature_values"], plan["behaviour_data"] = {}, {}, {}, {}
    items = patch.m.get("item_slots")

    chars = patch.m.get("characters")

    def resolve(v, what):   # (character, then item references: this start's numbers, or the ones the mod was made with)
        try:
            v = seats.resolve(v, patch.uuid, chars, what) if seats is not None else charseats.probe(v, chars, what)
        except charseats.SeatError as e:
            raise PatchError(str(e)) from None
        try:
            return slots.resolve(v, patch.id, items, what) if slots is not None else \
                itemslots.probe(v, patch.id, items, what)
        except itemslots.ItemError as e:
            raise PatchError(str(e)) from None
    if chars and getattr(seats, "seatless", False):   # (OpenHoD "char-modules": no seats; plan["seatless"]
        missing = [c for c in chars if c["uuid"] not in seats.owner]   # {uuid: template}, charmodules)
        if missing:
            res["reason"] = "its character %s is not on this start" % (
                missing[0]["name"] or identity.short(missing[0]["uuid"]))
            return res
        plan["seatless"] = {c["uuid"]: seats.templates.get(c["uuid"]) for c in chars}
        plan["seatless_bases"] = {c["uuid"]: seats.base_of(c["uuid"]) for c in chars}   # (its image's player slot:
        # the template image is built there, OPENHOD_CHAR_MODULES.md T-3)
        plan["seatless_items"] = {c["uuid"]: list(getattr(seats, "equip_items", {}).get(c["uuid"]) or [])
                                  for c in chars}   # (items whose "characters" name it: its equips.items, T-8)
    elif chars and seats is not None:   # (its own characters' ids on this start; benched ones wait on the roster's
        bench = getattr(seats, "bench", None) or {}   # bench: plan["bench"] {uuid: parking id}, CHARACTER_ROSTER §7)
        missing = [c for c in chars if c["uuid"] not in seats.at and c["uuid"] not in bench]
        if missing:
            res["reason"] = "its character %s has no seat on this start" % (
                missing[0]["name"] or identity.short(missing[0]["uuid"]))
            return res
        plan["seats"] = {c["uuid"]: seats.at[c["uuid"]] for c in chars if c["uuid"] in seats.at}
        if any(c["uuid"] in bench for c in chars):   # (and "bench_seats": {uuid: [the seats it can be swapped onto]})
            plan["bench"] = {c["uuid"]: bench[c["uuid"]] for c in chars if c["uuid"] in bench}
            plan["bench_seats"] = {u: seats.bench_seats(u) for u in plan["bench"]}
    try:
        seat_edits = set()   # (seatless: table-bits that write a seat's bit; no seat, so left out, "equips" instead)
        if getattr(seats, "seatless", False):
            lost = []
            for o in plan["overlays"]:
                refs = charmodules.seat_edit_refs(o)
                if refs:
                    for r in refs:   # (another mod's character not on this start: refused as any reference to it)
                        resolve(dict(r, **{"as": "bit"}), "overlay %s" % o["id"])
                    seat_edits.add(o["id"])
                    if not charmodules.seat_edit_covered(o, chars, dlc_stack.original):
                        lost.append(o["id"])
            plan["overlays"] = [o for o in plan["overlays"] if o["id"] not in seat_edits]
            if lost:
                notes.append("its character-permission edit(s) %s are not made: characters have no seat number here; "
                             "what one may equip comes from its \"equips\"" % ", ".join(lost))
        for it in items or []:   # (its items' characters each need a seat on this start: itemslots.seat_bits ORs the
            if it.get("characters") and seats is not None:   # bits; checked here too, so the reason survives the
                resolve([dict(r, **{"as": "bit"}) for r in it["characters"]],   # scan's later passes, P1)
                        "item %s characters" % it["id"])
        plan["settings"] = {f["id"]: hub_settings(f["id"], resolve(f["raw_settings"], "feature %s settings" % f["id"]))
                            for f in feats if f.get("raw_settings") is not None and fam in f["families"]}
        plan["make_params"] = {}   # ({package id: {make path: parsed params}}: its def-clones' item references with
        for s in patch.m.get("packages") or []:   # this start's numbers, for start_package)
            for rel, r in s["make"].items():
                if r.get("raw_params") is not None:
                    w = "package %s make %s" % (s["id"], rel)
                    try:
                        plan["make_params"].setdefault(s["id"], {})[rel] = recipes.parse(
                            r["kind"], resolve(r["raw_params"], w))
                    except recipes.RecipeError as e:
                        raise PatchError("%s: %s" % (w, e)) from None
        bh = patch.m.get("behaviour")
        if bh:   # (this start's: the rows it lists and the rows its files add, its items' and characters' numbers)
            rows = behaviourmod.parse_rows(_item_rows(bh["raw_rows"], resolve, patch.id, items)) \
                if bh.get("raw_rows") is not None else bh["rows"]
            try:
                rows = behaviourmod.merge_rows(rows, behaviour_rows(patch, plan["overlays"], resolve))
            except behaviourmod.BehaviourError as e:
                raise PatchError(str(e)) from None
            data = None
            if bh.get("items") is not None:
                data = {}
                for name, ref in bh["items"].items():
                    if itemslots.is_official(ref):
                        got = data[name] = itemslots.official_info(ref, "behaviour.items.%s" % name)
                        kind, i = got["kind"], got["index"]
                        if i >= itemslots.BASE_COUNT[kind] and dlc_stack.dlc_root and                                 i not in itemslots.disk_tables(dlc_stack.dlc_root)[kind]:   # (never a save entry for
                            raise PatchError("it gives or takes the official DLC %s %d%s, and that DLC is not "  # an
                                             "installed" % (kind, i, " (%s)" % ref["name"] if ref.get("name")  # item
                                                            else ""))                       # the game has no row for)
                        continue
                    (key, kind), = itemslots.ref_kinds(ref, patch.id, items, "behaviour.items.%s" % name)
                    k = itemslots.KINDS[kind]
                    i = resolve(dict(ref, **{"as": "index"}), "behaviour.items.%s" % name)
                    data[name] = {"kind": kind, "type": k.type, "index": i, "id": itemslots.value(kind, i, "id"),
                                  "cast": k.cast,   # (an extension id past the stock range: itemslots.value)
                                  "uuid": slots.uuid_of(key) if slots is not None else
                                  key if identity.is_uuid(key) else None}   # (the item's identity, C1)
            bh_chars = None   # (not "chars": resolve() reads the mod's own characters under that name)
            if bh.get("characters") is not None:
                bh_chars = {}
                for name, ref in bh["characters"].items():
                    sl = getattr(seats, "seatless", False)   # (seatless: no id, bit or index, T-8; the line names
                    bh_chars[name] = dict({"uuid": identity.parse(ref["character"]), "name": ref.get("name")},   # its
                                       **{a: resolve(_ref_only(ref, a), "behaviour.characters.%s" % name)   # uuid)
                                          for a in ((() if getattr(seats, "anywhere", False) else ("base",)) if sl else charseats.AS)})   # (a benched character's
                    #                                                                    too: its parking id)
                    if "host" in ref:   # (a host character: its keys for the engine, spec v0.23 B)
                        bh_chars[name].update(behaviourmod.host_keys(ref))
            item_rows = []   # (its consumable item_slots rows this start: behaviour.txt "item" lines, spec v0.27)
            for it in patch.m.get("item_slots") or []:
                if it["kind"] == "consumable":
                    i = resolve({"item": it.get("uuid") or it["id"], "as": "index"}, "item_slots %s" % it["id"])
                    item_rows.append((itemslots.KINDS["consumable"].type, i))
            plan["behaviour"] = {"rows": rows, "items": data, "characters": bh_chars, "item_rows": item_rows}
            if bh.get("mod_uuid"):   # (api 2: _module_features)
                plan["behaviour"]["mod_uuid"] = bh["mod_uuid"]
            for key in ("menu_icons", "menu_labels"):
                icons = (bh.get("kinds") or {}).get(key)
                own = {c["uuid"] for c in chars or []} if getattr(seats, "seatless", False) else None   # (no seats: by UUID)
                if icons and (own is not None or any(isinstance(c, dict) for ic in icons for c in ic["characters"])):
                    try:   # (character references: this start's ids)
                        plan["behaviour"][key] = kinds.resolve_characters(icons, resolve, "behaviour." + key, own)
                    except kinds.KindsError as e:
                        raise PatchError(str(e)) from None
        plan["icon_cells"] = {}   # ({icon id: cell} this start: the loader's item step puts them in item rows)
        plan["files"], infos = _overlays(patch, values, game_data, stack or Stack(game_data), packages_root, notes,
                                         resources, {}, plan["names"], plan["feature_data"], plan["features"],
                                         plan["feature_values"], resolve, plan["behaviour_data"], record,
                                         plan["icon_cells"], seat_edits)
        if plan.get("behaviour") is not None:   # (assets.textures, spec v0.52: the mod's own pictures as one
            plan["behaviour"]["textures"] = _texture_files(patch, plan, stack or Stack(game_data), notes)   # new sprite)
        for it in patch.m.get("item_slots") or []:   # (its items' {"icon": id}: placed with these options)
            gone = [iid for _n, iid in it.get("icon_sets") or () if iid not in plan["icon_cells"]]
            if gone:
                raise PatchError("its item %s names the icon %s, which no overlay puts on a sheet with these options" %
                                 (it["id"], gone[0]))

        def value(v):
            if not isinstance(v, dict):
                return v
            if v["overlay"] not in infos:
                raise PatchError("a value comes from the recipe %s, which is off with these options" % v["overlay"])
            return struct.pack(">I", infos[v["overlay"]]["anims"][v["new_anim"]])
        if plan.get("behaviour") is not None:   # (base-module motions: behaviour.txt "motion" lines with this start's
            mlines = []                         #  numbers; an entry with no value for these options is left out)
            for mo in (patch.m.get("behaviour") or {}).get("motions") or []:
                val = next((v for c, v in mo["values"] if _holds(c, values)), None)
                if val is not None:
                    mlines.append((mo["base"], mo["action"], val if isinstance(val, int) else
                                   struct.unpack(">I", value(val))[0]))
            plan["behaviour"]["motions"] = mlines
        for g in groups:
            if g["when"] == "early":
                if g["late_if_set"]:
                    late = dict(g["late_if_set"])
                    if late["equals"]:   # (the chosen value of that write, and what the game has without the mod)
                        w = next(w for w in g["writes"] if w["id"] == late["equals"])
                        late["equals"] = (next((v for c, v in w["values"] if _holds(c, values)), None), w["expect"])
                    plan.setdefault("early_late", []).append((g["id"], late))
                for w in g["writes"]:
                    val = next((v for c, v in w["values"] if _holds(c, values)), None)
                    if val is None:
                        continue
                    if w["target"]["kind"] == "host-module-func":   # (a game module's code, in its own library)
                        if w["target"]["module"] not in libraries:
                            libraries[w["target"]["module"]] = module_library(ident["path"], w["target"]["module"])
                        lib, em = libraries[w["target"]["module"]]
                        plan["early_lib"].append((w["id"], lib, resolve_host(em, build, w), w["expect"], val, g["id"]))
                    else:
                        plan["early"].append((w["id"], resolve_host(e, build, w), w["expect"], val, g["id"]))
            else:
                mod = g["when"][7:]
                ws = []
                for w in g["writes"]:
                    val = next((v for c, v in w["values"] if _holds(c, values)), None)
                    if val is not None:
                        ws.append((w["id"], MODULES[mod][0] + w["target"]["rva"], w["expect"], value(val)))
                if ws:
                    plan["modules"].setdefault(mod, []).append({"id": g["id"], "writes": ws, "all": g["all_or_nothing"]})
    except (PatchError, behaviourmod.BehaviourError, itemslots.ItemError, charseats.SeatError) as err:
        res["reason"] = str(err)
        return res
    except NeedsResources:
        res.update(status="needs-files", reason="needs files from your own copy of another game: choose them in its "
                                                "settings (the gear)")
        return res
    named = {b["name"]: b for b in patch.m["builds"]}
    # (the mod's entry for this build; a proxy-run mod also by the release alias. A mod that writes the exe stays
    # exact: a Setup build is compiled on each PC, so its code addresses are not the hash-known build's)
    mine = named.get(build) if exe_bound else named_build(named, build)
    if (stt or sva) and not exe_bound and not feats and not notes:   # (game data every build of the family has: the
        # watcher checks the game's own value before it writes, hodlib/stagetime.py, hodlib/survivalarena.py)
        res["status"] = "compatible"
        res["tested"] = bool(mine and mine["tested"])
        res["reason"] = "made for %s's builds" % fam.capitalize() + ("" if res["tested"] else " (not yet tested in the game)")
    elif fork_why and not notes:
        res["status"] = "compatible"
        res["tested"] = False
        res["reason"] = fork_why
    elif fork_engine is not None and feats and not notes:   # (its features run in the OpenHoD build's own source)
        res["status"] = "compatible"
        res["tested"] = False
        res["reason"] = "runs in this OpenHoD build's own behaviour engine (not yet tested in the game)"
    elif not exe_bound and not feats and not notes:
        res["status"] = "compatible"
        res["reason"] = "made for the game's own files"
    elif mine and not notes:
        res["status"] = "compatible"
        res["tested"] = bool(mine["tested"])
        res["reason"] = "made for this build" + ("" if res["tested"] else " (not yet tested in the game)")
    else:
        res["status"] = "potential"
        why = list(notes)
        if exe_bound and not mine:
            why.insert(0, "a build of %s's family this mod was not made for: every pattern and guard checks" % fam.capitalize())
        elif feats and not mine:
            why.insert(0, "a build of %s's family this mod was not made for" % fam.capitalize())
        # (Gunner feedback 2026-12-06: overlays stacked on another mod's version of one file read "it may still not
        #  work", which worried players when the stack was fine. When every reason is such a stack, say what was
        #  checked and what to try instead)
        if why and all(STACKED_RE.search(w) for w in why):
            res["reason"] = ("; ".join(why) + ": the result was checked for its structure only, which is usually "
                             "enough; if this mod misbehaves, try it without the other mod")
        else:
            res["reason"] = "; ".join(why) + ": it may still not work"
    if sva_off:
        res["reason"] = "%s; %s" % (res["reason"], SURVIVAL_CHAPTERS_WHY)
    res["plan"] = plan
    return res


def link_name(d, on=None):
    """How a message names a depends / conflicts_with entry: the mod's title when it is here, else the name the
    entry gives, else the short UUID."""
    q = (on or {}).get(d["uuid"])
    return q.m["title"] if q is not None else d.get("name") or identity.short(d["uuid"])


def conflicts(patches, met=()):
    """Problems between enabled patches ([(patch id, text)]): shared 'touches', depends and conflicts_with (by UUID),
    or for a mod without them its requires and conflicts (mod ids, legacy names: identity.LEGACY_NAMES). (Two mods
    changing one game file is not one: the file is made in mod order.) met: uuids and ids of mods that are part of the
    game (builtinmods.met): needed, they are there without being on."""
    out, by_touch, ids = [], {}, {p.id for p in patches}
    on = {p.uuid: p for p in patches}
    for p in patches:
        for t in p.m["touches"]:
            if t in by_touch:
                out.append((p.id, "changes %s, as %s does" % (t, by_touch[t])))
            by_touch.setdefault(t, p.id)
        if p.m.get("depends") is not None:
            for d in p.m["depends"]:
                q = on.get(d["uuid"])
                if q is None and (d.get("optional") or d["uuid"] in met):
                    continue   # (optional: only its version range is checked, when that mod is on)
                if q is None:
                    out.append((p.id, "needs the mod %s on too" % link_name(d)))
                elif q.m["version"] < d["min_version"]:
                    out.append((p.id, "needs version %d or later of %s (version %d is here)" % (
                        d["min_version"], q.m["title"], q.m["version"])))
                elif d.get("max_version") and q.m["version"] > d["max_version"]:
                    out.append((p.id, "works with %s only up to version %d (version %d is here)" % (
                        q.m["title"], d["max_version"], q.m["version"])))
        elif identity.legacy_allowed():
            for r in p.m["requires"]:
                if r not in ids and r not in met:
                    out.append((p.id, "needs the patch %s on too" % r))
        if p.m.get("conflicts_with") is not None:
            for c in p.m["conflicts_with"]:
                if c["uuid"] in on:
                    out.append((p.id, "can't be on together with %s" % link_name(c, on)))
        elif identity.legacy_allowed():
            for c in p.m["conflicts"]:
                if c in ids:
                    out.append((p.id, "can't be on together with %s" % c))
    for circle in load_cycles(patches):
        out.append((circle[0].id, "load_after / load_before go in a circle: %s (remove one of them)" % " -> ".join(
            q.m["title"] for q in circle + [circle[0]])))
    return out


def _order_edges(patches):
    """{uuid: [uuids that must stand above it]} from the load_after / load_before of these patches (a mod that isn't
    among them is ignored)."""
    here = {p.uuid for p in patches}
    above = {p.uuid: [] for p in patches}
    for p in patches:
        for d in p.m.get("load_after") or []:
            if d["uuid"] in here:
                above[p.uuid].append(d["uuid"])
        for d in p.m.get("load_before") or []:
            if d["uuid"] in here:
                above[d["uuid"]].append(p.uuid)
    return above


def load_order(patches):
    """The patches (in the player's order, top first) in the order their load_after / load_before ask: each mod comes
    after the mods it must follow, and anything else keeps the player's order (a mod is pulled up only as far as it
    has to be). Mods in a circle end up in some order that breaks one of their rules (load_cycles names them; conflicts() refuses it)."""
    above = _order_edges(patches)
    by = {p.uuid: p for p in patches}
    done, busy, out = set(), set(), []

    def visit(u):
        if u in done or u in busy:
            return
        busy.add(u)
        for a in sorted(above[u], key=lambda x: order_index[x]):
            visit(a)
        busy.discard(u)
        done.add(u)
        out.append(by[u])
    order_index = {p.uuid: i for i, p in enumerate(patches)}
    for p in patches:
        visit(p.uuid)
    return out


def load_cycles(patches):
    """The circles in the load_after / load_before of these patches: [[patch, ...]] (each circle's mods in the
    player's order, one list per group of mods that can't all be in place), empty when there is none."""
    above = _order_edges(patches)
    by = {p.uuid: p for p in patches}
    idx = {p.uuid: i for i, p in enumerate(patches)}
    # Tarjan's strongly connected groups (iterative: no depth limit)
    num, low, stack, on, groups, counter = {}, {}, [], set(), [], [0]
    for root in idx:
        if root in num:
            continue
        work = [(root, iter(above[root]))]
        num[root] = low[root] = counter[0]
        counter[0] += 1
        stack.append(root)
        on.add(root)
        while work:
            u, it = work[-1]
            for w in it:
                if w not in num:
                    num[w] = low[w] = counter[0]
                    counter[0] += 1
                    stack.append(w)
                    on.add(w)
                    work.append((w, iter(above[w])))
                    break
                if w in on:
                    low[u] = min(low[u], num[w])
            else:
                work.pop()
                if work:
                    low[work[-1][0]] = min(low[work[-1][0]], low[u])
                if low[u] == num[u]:
                    g = []
                    while True:
                        w = stack.pop()
                        on.discard(w)
                        g.append(w)
                        if w == u:
                            break
                    if len(g) > 1:
                        groups.append(sorted(g, key=idx.get))
    return sorted(([by[u] for u in g] for g in groups), key=lambda g: idx[g[0].uuid])


# ================================================================ the running game

PROCESS_ALL = 0x0010 | 0x0020 | 0x0008 | 0x0400 | 0x1000 | 0x00100000   # VM read/write/operation, query, sync
PROCESS_READ = 0x0010 | 0x0400 | 0x1000 | 0x00100000   # VM read, query, sync: an OpenHoD game (no memory writes)
_k32 = ctypes.WinDLL("kernel32", use_last_error=True) if os.name == "nt" else None
if _k32:
    _k32.OpenProcess.restype = wt.HANDLE
    _k32.OpenProcess.argtypes = (wt.DWORD, wt.BOOL, wt.DWORD)
    _k32.ReadProcessMemory.argtypes = (wt.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t))
    _k32.WriteProcessMemory.argtypes = (wt.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t))
    _k32.VirtualProtectEx.argtypes = (wt.HANDLE, ctypes.c_void_p, ctypes.c_size_t, wt.DWORD, ctypes.POINTER(wt.DWORD))
    _k32.FlushInstructionCache.argtypes = (wt.HANDLE, ctypes.c_void_p, ctypes.c_size_t)
    _k32.K32EnumProcessModulesEx.argtypes = (wt.HANDLE, ctypes.POINTER(ctypes.c_void_p), wt.DWORD, ctypes.POINTER(wt.DWORD), wt.DWORD)
    _k32.K32GetModuleBaseNameW.argtypes = (wt.HANDLE, ctypes.c_void_p, wt.LPWSTR, wt.DWORD)
    _k32.QueryFullProcessImageNameW.argtypes = (wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD))
    _k32.GetExitCodeProcess.argtypes = (wt.HANDLE, ctypes.POINTER(wt.DWORD))
    _k32.CloseHandle.argtypes = (wt.HANDLE,)


class Proc:
    """The game process, opened for reading and writing its memory (write=False: for reading only, as for an OpenHoD
    game, which takes no memory patching: write() then refuses)."""

    def __init__(self, pid, write=True):
        self.pid, self.writable = pid, write
        self.h = _k32.OpenProcess(PROCESS_ALL if write else PROCESS_READ, False, pid)
        if not self.h:
            raise OSError("can't open the game process (error %d)" % ctypes.get_last_error())
        self._base = None

    def close(self):
        if self.h:
            _k32.CloseHandle(self.h)
            self.h = None

    def alive(self):
        code = wt.DWORD()
        return bool(_k32.GetExitCodeProcess(self.h, ctypes.byref(code))) and code.value == 259

    def image_path(self):
        buf, n = ctypes.create_unicode_buffer(1024), wt.DWORD(1024)
        return buf.value if _k32.QueryFullProcessImageNameW(self.h, 0, buf, ctypes.byref(n)) else None

    def exe_base(self):
        """Where the exe is loaded (the first module); None while the process is still being set up."""
        if self._base is None:
            mods, need = (ctypes.c_void_p * 1)(), wt.DWORD()
            if _k32.K32EnumProcessModulesEx(self.h, mods, ctypes.sizeof(mods), ctypes.byref(need), 0x03) and mods[0]:
                self._base = mods[0]
        return self._base

    def module_base(self, name):
        """Where a native library of the game process (by file name, any case) is loaded; None while it isn't.
        (Each library's name is looked up once while it stays loaded: a lookup walks the game's loader list.)"""
        mods, need = (ctypes.c_void_p * 1024)(), wt.DWORD()
        if not _k32.K32EnumProcessModulesEx(self.h, mods, ctypes.sizeof(mods), ctypes.byref(need), 0x03):
            return None
        names, now, found = getattr(self, "_mod_names", {}), {}, None
        buf = ctypes.create_unicode_buffer(260)
        for m in mods[:min(1024, need.value // ctypes.sizeof(ctypes.c_void_p))]:
            if not m:
                continue
            n = names.get(m)
            if n is None and _k32.K32GetModuleBaseNameW(self.h, ctypes.c_void_p(m), buf, 260):
                n = buf.value.lower()
            if n is not None:
                now[m] = n
                if found is None and n == name.lower():
                    found = m
        self._mod_names = now
        return found

    def read(self, addr, n):
        buf, got = ctypes.create_string_buffer(n), ctypes.c_size_t()
        if not _k32.ReadProcessMemory(self.h, ctypes.c_void_p(addr), buf, n, ctypes.byref(got)) or got.value != n:
            return None
        return buf.raw

    def write(self, addr, data, code=False):
        """Write and read back (page protection opened for the write and put back)."""
        if not self.writable:
            raise OSError("the game was opened for reading only: %s" % NO_WRITES)
        old = wt.DWORD()
        prot = 0x40 if code else 0x04   # PAGE_EXECUTE_READWRITE / PAGE_READWRITE
        if not _k32.VirtualProtectEx(self.h, ctypes.c_void_p(addr), len(data), prot, ctypes.byref(old)):
            raise OSError("can't open the memory at %X for writing (error %d)" % (addr, ctypes.get_last_error()))
        try:
            done = ctypes.c_size_t()
            ok = _k32.WriteProcessMemory(self.h, ctypes.c_void_p(addr), data, len(data), ctypes.byref(done))
        finally:
            tmp = wt.DWORD()
            _k32.VirtualProtectEx(self.h, ctypes.c_void_p(addr), len(data), old.value, ctypes.byref(tmp))
        if code:
            _k32.FlushInstructionCache(self.h, ctypes.c_void_p(addr), len(data))
        if not ok or self.read(addr, len(data)) != data:
            raise OSError("writing at %X did not hold" % addr)

    def guest(self, addr, n):
        return self.read(GUEST_BASE + addr, n)


class Session:
    """Applies a set of checked patches to one running game and keeps them applied (module groups after each load).

    entries: [(patch id, check result plan)]. status() -> {patch id: {"state", "msg", "applied", "loads"}}.
    """

    def __init__(self, proc, entries, log=None, poll=0.002):
        self.proc, self.entries, self.log, self.poll = proc, entries, log or (lambda *_: None), poll
        self.stage_limits = {}   # ({stage name: seconds} for a stage_time mod: hodlib/stagetime.py)
        self.survival_arena = (None, "")   # ((stage name or None, why) for a survival_arena mod: hodlib/survivalarena.py)
        self._status = {pid: {"state": "waiting", "msg": "waiting for the game", "applied": 0, "loads": 0}
                        for pid, _ in entries}
        self._lock = threading.Lock()
        self.stop = threading.Event()

    def status(self):
        with self._lock:
            return {k: dict(v) for k, v in self._status.items()}

    def _set(self, pid, **kw):
        with self._lock:
            self._status[pid].update(kw)

    def apply_early(self, timeout=30):
        """The code writes, as soon as the exe is mapped. A patch whose guards don't all hold is left out whole."""
        end = time.time() + timeout
        base = None
        while time.time() < end and not self.stop.is_set():
            base = self.proc.exe_base()
            if base:
                break
            time.sleep(0.01)
        if not base:
            for pid, plan in self.entries:
                if plan["early"] or plan.get("early_lib"):
                    self._set(pid, state="failed", msg="the game's exe could not be found in memory")
            return
        for pid, plan in self.entries:
            if not plan["early"]:
                continue
            try:
                todo, todo_groups = [], set()
                where = [(wid, base + rva, expect, value, g) for wid, rva, expect, value, g in plan["early"]]
                for wid, addr, expect, value, g in where:
                    cur = self.proc.read(addr, len(expect))
                    if cur == value:
                        continue   # (already in: a second loader start on the same game)
                    if cur != expect:
                        raise PatchError("%s: expected %s, found %s" % (wid, expect.hex(), cur.hex() if cur else "nothing"))
                    todo.append((addr, value, expect))
                    todo_groups.add(g)
                for gid, late in [(gid, late) for gid, late in plan.get("early_late") or [] if gid in todo_groups]:
                    # (the game has already run the code these writes change: they would do nothing now; guest memory
                    # not there yet means it has not)
                    cur = self.proc.guest(late["guest"], late["size"])
                    if cur is not None and any(cur):
                        raise PatchError("too late: the game had already set up %s before this mod could go in, so it "
                                         "is not in effect. Close the game and start it from the Mod Loader"
                                         % (late["what"] or "what group %s changes" % gid))
                self._write_all(todo)
                past_menu = (self.proc.guest(LOBBY_SCREEN, 1) or b"\0")[0] >= 3
                checks = [(gid, late) for gid, late in plan.get("early_late") or [] if late["equals"] or late["then_nonzero"]]
                # (one update, so that nothing sees it applied but not yet checking: the loader is needed until then)
                self._set(pid, state="applied", applied=len(plan["early"]), checking=bool(checks),
                          msg="applied" + (" late (the game was already past its main menu: restart it from the loader)"
                                           if past_menu else "")
                          + (" (checking that it takes effect as the game starts)" if checks else ""))
                if checks:
                    threading.Thread(target=self._confirm_run, args=(pid, checks), daemon=True).start()
            except (PatchError, OSError) as err:
                self._set(pid, state="failed", msg=str(err))

    def _confirm_run(self, pid, checks):
        try:
            self._confirm(pid, checks)
        finally:
            with self._lock:   # (a check that gave up says nothing more: the message no longer says it is checking)
                st = self._status[pid]
                st["checking"] = False
                st["msg"] = st["msg"].replace(" (checking that it takes effect as the game starts)", "")

    def _confirm(self, pid, checks, timeout=600, settle=30):
        """After the writes: watch the game run the code they change (for up to `timeout` seconds: a game that has not
        got there in 10 minutes is stuck or was never going to; then nothing is said).
        Once it sets the late_if_set address, that must hold the value written (else the writes came too late), and
        then_nonzero must follow within `settle` seconds (else that code failed, for example an allocation the game
        could not get)."""
        passed = 0
        for gid, late in checks:
            what = late["what"] or "what group %s changes" % gid
            end = time.time() + timeout if timeout else float("inf")
            cur = None
            while time.time() < end and not self.stop.is_set() and self.proc.alive():
                cur = self.proc.guest(late["guest"], late["size"])
                if cur is not None and any(cur):
                    break
                time.sleep(0.02)
            else:
                continue   # (the game never got there: it was closed, or is still starting; nothing to say)
            if late["equals"] and late["equals"][0] is not None:   # (None: that write is off with these options)
                want, stock = late["equals"]
                if cur != want and self.proc.alive() and not self.stop.is_set():
                    self._set(pid, state="failed", msg=(
                        "too late: the game set up %s before this mod could go in, so it is not in effect. Close the "
                        "game and start it from the Mod Loader" % what) if cur == stock else
                        "%s holds %s, not the %s this mod wrote" % (what, cur.hex(), want.hex() if want else "value"))
                    return
            if late["then_nonzero"] is not None:
                end = time.time() + settle
                while time.time() < end and not self.stop.is_set() and self.proc.alive():
                    v = self.proc.guest(late["then_nonzero"], 4)
                    if v is not None and any(v):
                        break
                    time.sleep(0.02)
                else:
                    if not self.stop.is_set() and self.proc.alive():
                        self._set(pid, state="failed", msg=late["fail"] or "the game could not set up %s" % what)
                    return
            passed += 1
        if passed == len(checks) and not self.stop.is_set() and self.proc.alive() and self._status[pid]["state"] == "applied":
            self._set(pid, msg="applied and in effect (checked as the game started)")

    def _stage_time(self, pids):
        """The chapters' time limits (stage_limits: {stage name: seconds}), set as their stages start, for as long as
        the game runs (hodlib/stagetime.py). pids: the entries whose plan has stage_time."""
        from . import stagetime
        n = len(self.stage_limits)
        plans = dict(self.entries)
        idle = ("on: no installed chapter asks for its own time limit" if not n else
                "on: sets the time limit of %d chapter%s as %s stages start (keep the Mod Loader open)"
                % (n, "" if n == 1 else "s", "its" if n == 1 else "their"))
        # (a mod the HoD proxy runs too, Enhanced Level Editor Features since 2026-12-06: its own line, with the time
        # limits only when a chapter has one, and a time limit that can't be set never fails the rest of it)
        own = {pid: "on: the HoD proxy runs it" if plans[pid].get("features") else "in place (it changes game files only)"
               for pid in pids if plans[pid].get("features") or plans[pid].get("files")}
        shared = set(own)
        line = {pid: (own[pid] + ("; " + idle[len("on: "):] if n else "")) if pid in shared else idle for pid in pids}
        for pid in pids:
            self._set(pid, state="applied", msg=line[pid], needs_loader=bool(n))
        if not n:
            return
        w = stagetime.Watcher(self.proc, self.stage_limits)
        count = 0
        while not self.stop.is_set() and self.proc.alive():
            try:
                done = w.tick()
            except stagetime.GameMismatch as err:
                for pid in pids:
                    if pid in shared:
                        self._set(pid, needs_loader=False, msg="%s; the time limits can't be set in this game (%s)"
                                  % (own[pid], err))
                    else:
                        self._set(pid, state="failed", msg=str(err))
                return
            except OSError as err:   # (one write that did not hold: said, and tried again at the next stage start)
                for pid in pids:
                    self._set(pid, msg="%s (the time limit could not be set: %s)" % (line[pid], err))
                done = None
            if done:
                count += 1
                for pid in pids:
                    self._set(pid, state="applied", applied=count,
                              msg="%s; set %s for %s" % (line[pid], stagetime.show(done[1]), done[0]))
            time.sleep(0.1)

    def _survival_arena(self, pids):
        """The Survival arena (survival_arena: (stage name or None, why)) swapped into the game's stage list while it
        is in Survival, for as long as the game runs; the game's own order put back when this session lets go of a
        game still running (hodlib/survivalarena.py). pids: the entries whose plan has survival_arena."""
        from . import survivalarena
        arena, why = self.survival_arena
        for pid in pids:
            self._set(pid, state="applied", needs_loader=bool(arena),
                      msg=("on: %s (keep the Mod Loader open)" % why) if arena else "on: %s" % why)
        if not arena:
            return
        w = survivalarena.Watcher(self.proc, arena)
        idle = "on: %s (keep the Mod Loader open)" % why
        count, listed = 0, None
        try:
            while not self.stop.is_set() and self.proc.alive():
                try:
                    done = w.tick()
                    now = w.in_list() if listed is not True else True
                except survivalarena.GameMismatch as err:
                    for pid in pids:
                        self._set(pid, state="failed", msg=str(err))
                    return
                except OSError as err:   # (a write that did not hold: said, and tried again next time)
                    for pid in pids:
                        self._set(pid, msg="%s (the stage list could not be changed: %s)" % (idle, err))
                    done, now = None, listed
                if now is False and listed is not False and w.checked:
                    for pid in pids:
                        self._set(pid, msg="%s; the game does not list %s (is its chapter installed and on?)"
                                  % (idle, arena))
                listed = now
                if done:
                    count += done == "swapped"
                    for pid in pids:
                        self._set(pid, state="applied", applied=count,
                                  msg="%s; %s" % (idle, "Survival will play %s" % arena if done == "swapped" else
                                                  "the stage list is back in the game's own order"))
                time.sleep(0.1)
        finally:
            if self.proc is not None and self.proc.alive():   # (letting go of a game still running: its own order back,
                # unless a stage is running then; the Watcher never writes under a running stage)
                try:
                    w.tick(leaving=True)
                except (OSError, survivalarena.GameMismatch):
                    pass

    def run(self):
        """Early writes, then module groups for as long as the game runs; when it ends, every entry says so."""
        try:
            st_pids = [pid for pid, plan in self.entries if plan.get("stage_time")]
            if st_pids:   # (beside the rest: the module loop below runs until the game ends)
                threading.Thread(target=self._stage_time, args=(st_pids,), daemon=True).start()
            sa_pids = [pid for pid, plan in self.entries if plan.get("survival_arena")]
            if sa_pids:
                threading.Thread(target=self._survival_arena, args=(sa_pids,), daemon=True).start()
            self._run()
            while not self.stop.is_set() and self.proc.alive():   # (mods without module groups: watch the game)
                time.sleep(0.5)
        finally:
            for pid, _ in self.entries:
                if self._status[pid]["state"] != "failed":
                    self._set(pid, state="ended", msg="the game it was in has closed")

    def _write_all(self, todo):
        """[(addr, value, expect)] written in order; when one fails, those already in are put back, last first (OSError).
        (The failed one too: its write may have gone in with only its read-back failing.)"""
        done = []
        try:
            for addr, value, expect in todo:
                done.append((addr, expect))
                self.proc.write(addr, value, code=True)
        except OSError as err:
            # (a patch's writes are listed so that the first ones on their own are harmless: when one can't be put
            # back, the ones before it stay in too, never a later one without an earlier)
            kept = 0
            for k, (addr, expect) in enumerate(reversed(done)):
                if self.proc.read(addr, len(expect)) == expect:
                    continue
                try:
                    self.proc.write(addr, expect, code=True)
                except OSError:
                    kept = len(done) - k
                    break
            raise OSError("%s (%s)" % (err, "the bytes already written are back as they were" if not kept else
                                      "%d change%s could not be put back: restart the game" % (kept, "" if kept == 1 else "s"))) from None

    def _watch_libs(self, libs):
        for (pid, _l), w in libs.items():
            if self._status[pid]["state"] == "failed":
                continue
            if w["base"] and all(self.proc.read(w["base"] + rva, len(v)) == v for _i, rva, _e, v in w["writes"]):
                continue   # (still in where it was written: no need to list the game's libraries)
            base = self.proc.module_base(w["lib"])
            if not base:
                continue
            cur_all = [(wid, rva, expect, value, self.proc.read(base + rva, len(expect))) for wid, rva, expect, value in w["writes"]]
            if any(c is None for *_x, c in cur_all):
                continue   # (listed but not readable: still being mapped, or going away; tried again next time)
            if base == w["base"] and all(c == v for *_x, v, c in cur_all):
                continue
            try:
                todo = []
                for wid, rva, expect, value, cur in cur_all:
                    if cur == value:
                        continue
                    if cur != expect:
                        raise PatchError("%s: expected %s in %s, found %s" % (wid, expect.hex(), w["lib"], cur.hex()))
                    todo.append((base + rva, value, expect))
                self._write_all(todo)   # (in the listed order, all or nothing)
                w["base"] = base
                st = self._status[pid]
                self._set(pid, state="applied", applied=st["applied"] + len(w["writes"]), loads=st["loads"] + 1,
                          msg="applied (%s loaded)" % w["lib"])
            except (PatchError, OSError) as err:
                self._set(pid, state="failed", msg=str(err))

    def _run(self):
        self.apply_early()
        groups = [(pid, mod, g) for pid, plan in self.entries for mod, gs in plan["modules"].items() for g in gs]
        # A game module's code library (host-module-func writes) is loaded by the game with that module: at the start
        # of a stage that has the character, and kept from then on. Watched for as long as the game runs, written all
        # or nothing per patch as soon as it is there, and again if it is ever loaded at another place.
        libs = {}
        for pid, plan in self.entries:
            for wid, lib, rva, expect, value, _g in plan.get("early_lib") or []:
                libs.setdefault((pid, lib.lower()), {"lib": lib, "writes": [], "base": None})["writes"].append((wid, rva, expect, value))
        for pid, plan in self.entries:
            if (plan["modules"] or plan.get("early_lib")) and self._status[pid]["state"] in ("waiting", "applied"):
                if plan.get("early_lib"):
                    self._set(pid, state="waiting", msg="waiting for its code library to load (at the first stage with that character)")
                elif self._status[pid]["state"] == "waiting":
                    self._set(pid, msg="waiting for its module to load (at stage start)")
            elif plan.get("stage_time") or plan.get("survival_arena"):   # (its own thread says how it stands)
                pass
            elif not plan["early"] and not plan.get("early_lib") and not plan["modules"]:   # (it only changes game files: in place before the start)
                self._set(pid, state="applied", msg="on: the HoD proxy runs it" if plan.get("features") and not plan.get("files")
                          else "in place (it changes game files only)")
        mismatch_since = {}
        n = 0
        while (groups or libs) and not self.stop.is_set():
            n += 1
            if n % 500 == 0 and not self.proc.alive():
                break
            if libs and n % 25 == 1:   # (the libraries are listed about every 50 ms: a listing costs more than a read)
                self._watch_libs(libs)
            for pid, mod, g in groups:
                if self._status[pid]["state"] == "failed":
                    continue
                cur = [self.proc.guest(a, len(e)) for _, a, e, _v in g["writes"]]
                if all(c is None or not any(c) for c in cur):   # not loaded (or unloaded)
                    mismatch_since.pop(id(g), None)
                    continue
                state = ["in" if c == v else "guard" if c == e else "other" for c, (_, _a, e, v) in zip(cur, g["writes"])]
                if all(s == "in" for s in state):
                    mismatch_since.pop(id(g), None)
                    continue
                # the module's own values showing again means a (re)load: write, all or nothing per group
                if (g["all"] and all(s in ("in", "guard") for s in state)) or (not g["all"] and "guard" in state):
                    try:
                        for (wid, a, e, v), s in zip(g["writes"], state):
                            if s == "guard":
                                self.proc.write(GUEST_BASE + a, v)
                        mismatch_since.pop(id(g), None)
                        st = self._status[pid]
                        self._set(pid, state="applied", applied=st["applied"] + len(g["writes"]), loads=st["loads"] + 1,
                                  msg="applied (%s loaded %d time%s)" % (mod, st["loads"] + 1, "" if st["loads"] == 0 else "s"))
                    except OSError as err:
                        self._set(pid, state="failed", msg=str(err))
                    continue
                # loaded, but not every guard shows yet: the title update's changes to it may still be coming
                t0 = mismatch_since.setdefault(id(g), time.time())
                if time.time() - t0 > 5:
                    bad = [(w[0], c) for c, w, s in zip(cur, g["writes"], state) if s == "other"]
                    self._set(pid, state="failed",
                              msg="%s's data is not what this patch was made for (%s)" % (
                                  mod, ", ".join("%s found %s" % (wid, c.hex()) for wid, c in bad[:3])))
            time.sleep(self.poll)
