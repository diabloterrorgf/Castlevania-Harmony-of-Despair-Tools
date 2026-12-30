"""Packaged chapters (.hodchapter) and installing them as DLC content packages under any package number.

A .hodchapter is a zip:
  manifest.json      {"format": 1, "title", "titles", "author", "preferred_chapter", "package", "stage", "map",
                      "music": [cue, ...], "created", "editor_id", "uuid" (the level's; absent before uuids),
                      "needs_hodmods": [game mod id, ...],
                      "time_limit": seconds (optional: the level's own limit, needs "collision-shapes", before
                      2026-12-06 "time-limit"; stagetime.py),
                      "music_zones": [{"x", "y", "w", "h", "cue"}] (optional: places that change the music, needs
                      "collision-shapes", before 2026-12-06 "music-zones"; musiczones.py),
                      "needs_object_heap_mib": MiB (optional: a busy level's object memory, needs "sound-heap" at
                      least that big; objheap.py),
                      "boss_rules": [{"kind": "tag"|"need"|"boss", "x", "y", "name"}] (optional: Target tags at the start and
                      enemies that must be beaten, by placement, needs "collision-shapes"; bossrules.py),
                      "enemy_grab": [{"x", "y", "name", "grab": "yes"|"no"}] (per layer) (optional: "Can be grabbed" per
                      placement, written to kinds/enemy_grab.txt with the type rows, needs "enemy-grab"; enemygrab.py),
                      "skeletons_go_on": true (optional: the stage goes on when every player is a skeleton, needs
                      "skeletons-go-on"; skeletons.py),
                      "next_chapter": {"uuid", "name"} (optional: the chapter that starts after this one is cleared, needs
                      "next-chapter"; nextchapter.py),
                      "pick_up_things": true (optional: players can pick up things, needs "maker-objects"; things.py),
                      "boss_rooms": [{"room", "end", "camera", "bar", "label"?, "diff"?, "doors", "bind"}] (optional:
                      OpenHoD's rooms that seal their doors, game room ids, needs "collision-shapes"; bossrooms.py),
                      "script": {"lua": "script.lua"} (optional: the level's own Lua script, OpenHoD level scripts,
                      levelscript.py; the file script.lua is in the zip's root and in the installed folder),
                      "made_with": {"tool": "HoD Level Editor", "version": "0.0.2-ALPHA", "level_format": 2}}
                     (made_with: which tool made it; packs from before it was written have none)
  package/...        the built content package (000info/, data/...) as the editor installs it
  package.header     its marketplace header (any installed DLC header works as the base on install)
  links.json, links/ what package/ leaves out because it is the game's own, and how the player's game makes it again on install
                     (hodlib/gamelinks.py; none in packs from before it, which carry those files)

The built files carry the package number and stage name in file names and in a few fields, so installing under
another package number rewrites them:
  000info/packageNN.dat, data/stage/stageNN_def.dat (stage, map, chapter, text id), data/text/textresNN_*.txrc,
  data/sound/bgmNN_def.dat (text ids), and the stage-named files (arcs incl. their entry names, hit2, set files,
  far, minimap). Installed mods live in <content>/HoDMod_NN with a mod.json describing them.
"""
import io
import json
import os
import re
import shutil
import struct
import tempfile
import time
import uuid
import zipfile

from . import bossrooms, customenemies, gamelinks, identity, levelmodules, levelscript, musiczones, objheap, ownfiles, ownwalls, pkgnum, relocmodule, saveio, stagetime, version, xact
from . import safejson  # (JSON from outside: depth-checked)
from . import ziputil  # (zips from other people: bounded reads)
from . import survivalarena, toolcaps
from .arc import read_arc, write_arc
from .stage import WIDE_FEATURE, SetFile, StageDef, has_wide_table

FORMAT = 1
FORMAT_CUSTOM_ENEMIES = 2   # (a pack with custom enemies: a loader from before them would install it broken)
FORMAT_BASEGAME = 3   # (custom enemies made from base-game enemies: a loader from before them can't make them)
FORMAT_MODULES = 4   # (cloned enemies with modules of their own: a loader from before them makes them plain variants)
FORMAT_BASEGAME_AI = 5   # (base-game enemies with an AI or colours of their own, run by the HoD proxy: a loader from
#                          before them (0.1.1-ALPHA and older) would install plain copies, so it says "newer tools")
FORMAT_OWN = 6   # (enemies made from scratch, hodlib/scratch/ownkind.py: a loader from before them can't install them)
FORMAT_OWN_WALLS = 7   # (the level's own hidden/breakable wall pictures, hodlib/ownwalls.py: a loader from before them
#                         would install them under another number without moving the walls along: missing pictures)
FORMAT_COLLISION = 8   # (half and quarter blocks, which need the Extended collision game mod: a loader from before it
#                         would install the chapter without saying so, and the blocks would act as other codes)
FORMAT_MOD_ENEMIES = 9   # (enemies from a game mod, base "mod:<mod id>/<enemy>", or any other built-in game mod in
#                          needs_hodmods: a loader from before them would refuse the enemies or not know the need)
FORMAT_COLLISION_SHAPES = 10   # (a shape table, collision_shapes [{room, code, mod, shape}]: custom collision shapes of
#                                any game mod, codes given per room, spec v0.28 C; a loader from before it would read the
#                                codes as Extended collision's six, or as other codes)
FORMAT_ADDED_MOD_ENEMIES = 11   # (enemies from a game mod a player added: needs_mods names it with "added", matched by
#                                 UUID at Start; a loader from before it would not know the need)
FORMAT_ROM_TILES = 12   # (tiles or a far background from the player's own ROMs, package/romtiles.json: the pack leaves
#                          that art out and the installing loader draws it from the player's ROM; a loader from before
#                          it would install the level with holes where the ROM tiles go)
FORMAT_COLLISION_CELLS = 13   # (per-cell collision shapes, collision_cells {w, h, cells}: more than 16 shapes in a room,
#                                OpenHoD only, OPENHOD_LIMITS.md §5.3; a loader from before it would read those cells as
#                                their room's code 0x10 shape or as air)
FORMAT_LEVEL_SCRIPT = 14   # (the level's own Lua script, script.lua + manifest "script", OpenHoD level scripts: a loader from
#                            before it would install the chapter without its script, silently)
FORMAT_BOSS_ROOMS = 15   # (boss rooms, "boss_rooms": a loader from before it would install the chapter with doors that
#                          never open)
FORMAT_SCRIPT_ENEMIES = 16   # (enemies made from scratch as data and script, hodlib/scriptenemies.py: a loader from before them
#                              looks for their code and says they were made the old way)
FORMAT_SKELETONS = 17   # (the stage goes on when every player is a skeleton, "skeletons_go_on", hodlib/skeletons.py: a loader from
#                         before it would install the chapter without saying so, and the stage would end)
FORMAT_THINGS = 20   # (players can pick up things, "pick_up_things", or a thing among its enemies, hodlib/things.py: a loader from
#                      before it would install the chapter with things that are enemies)
FORMAT_LINKS = 19   # (what the level has from the game or an official DLC is linked, not carried: links.json, hodlib/gamelinks.py: a
#                     loader from before it would install the chapter without its layers)
FORMAT_NEXT_CHAPTER = 18   # (the chapter leads into another, "next_chapter", hodlib/nextchapter.py: a loader from before it would drop
#                            that without saying so)
FORMATS = (FORMAT_THINGS, FORMAT_LINKS, FORMAT_NEXT_CHAPTER, FORMAT_SKELETONS, FORMAT_SCRIPT_ENEMIES, FORMAT, FORMAT_CUSTOM_ENEMIES, FORMAT_BASEGAME, FORMAT_MODULES, FORMAT_BASEGAME_AI, FORMAT_OWN, FORMAT_OWN_WALLS,
           FORMAT_COLLISION, FORMAT_MOD_ENEMIES, FORMAT_COLLISION_SHAPES, FORMAT_ADDED_MOD_ENEMIES, FORMAT_ROM_TILES,
           FORMAT_COLLISION_CELLS, FORMAT_LEVEL_SCRIPT, FORMAT_BOSS_ROOMS)
EXT = ".hodchapter"
MOD_PREFIX = "HoDMod_"
# Built-in game mods a chapter may say it needs (needs_hodmods): the Mod Loader shows it, and Start refuses while one is
# off (or is one this loader does not have).
# The tools' other built-in game mods (tools/modloader/mods) can be needed too: a level that places a game mod's enemies
# needs that mod (CATACOMBS_PORT.md L7); the Mod Loader names them by their own titles (needable()).
NEEDABLE_HODMODS = {"collision-shapes": "Enhanced Level Editor Features",   # (Extended collision, custom shapes)
                    # (a feature id of that mod, written by levels built 2026-11-29/30: an alias of collision-shapes
                    # now, which new builds write instead; HIDDEN_WARP_ALIAS)
                    "hidden-warp": "Enhanced Level Editor Features (hidden warp mirrors)",
                    # (the game mods Custom time limit and Music zones, folded into it 2026-12-06: aliases too)
                    "time-limit": "Enhanced Level Editor Features (time limit)",
                    "music-zones": "Enhanced Level Editor Features (music zones)"}
from .kinds import NEED_ALIASES as HIDDEN_WARP_ALIAS  # noqa: E402  (needs_hodmods ids that mean another mod's id)
HODMOD_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}\Z")   # (a game mod's id, as hodmod.ID_RE)
SHAPE_ROW_KEYS = ("room", "code", "mod", "shape")


def clean_shape_table(v):
    """A manifest's collision_shapes, cleaned: [{"room" 0-255, "code" 0x10-0x1F, "mod" uuid, "shape" id}] sorted by
    (room, code), each (room, code) once (a bad row is left out); [] when it has none."""
    out = {}
    for r in (v if isinstance(v, list) else [])[:256 * 16]:
        if not isinstance(r, dict):
            continue
        room, code, mod, shape = r.get("room"), r.get("code"), r.get("mod"), r.get("shape")
        if not (isinstance(room, int) and not isinstance(room, bool) and 0 <= room <= 255 and isinstance(code, int)
                and not isinstance(code, bool) and 0x10 <= code <= 0x1F and identity.is_uuid(mod)
                and isinstance(shape, str) and HODMOD_ID_RE.match(shape)):
            continue
        out.setdefault((room, code), {"room": room, "code": code, "mod": identity.parse(mod), "shape": shape})
    return [out[k] for k in sorted(out)]
def clean_cell_table(v):
    """A manifest's collision_cells (per-cell shapes, kinds.check_cell_table), cleaned: the dict, or None when it has
    none or is damaged (the Mod Loader's own check then names it)."""
    from . import kinds
    try:
        return kinds.check_cell_table(v)
    except kinds.KindsError:
        return None


# A custom enemy from a game mod (CATACOMBS_PORT.md L2): its base names the mod and the mod's enemy
MOD_BASE_RE = re.compile(r"^mod:([a-z0-9][a-z0-9-]{0,39})/([A-Za-z0-9_-]{1,40})\Z")


def mod_of_base(base):
    """The game mod a custom enemy's base comes from ("mod:<mod id>/<enemy>"), or None for every other base (as
    customenemies.mod_base_parts reads it, where it has it)."""
    parts = getattr(customenemies, "mod_base_parts", None)
    if parts is not None:
        p = parts(base)
        return p[0] if p else None
    m = MOD_BASE_RE.match(base) if isinstance(base, str) else None
    return m.group(1) if m else None


def needable(mod_id, builtin_titles=None):
    """The title of a built-in game mod a chapter may need, or None when this loader has no such mod (builtin_titles:
    {id: title} of the tools' own game mods, as the Mod Loader lists them)."""
    if mod_id in NEEDABLE_HODMODS:
        return NEEDABLE_HODMODS[mod_id]
    return (builtin_titles or {}).get(mod_id)
# The last chapter and the last package number are the level editor's: Play and Test here install their copy there
# (as HoDEditor_31, stage31_99). Everything else gets its numbers from the mod loader when it is installed.
EDITOR_CHAPTER = 32
EDITOR_PACKAGE = 31
# Package numbers are the digits of 000info/packageNN.dat: the game reads 1-99 (it caps nothing else: packages 45,
# 77 and 99 loaded and were listed in the game); an OpenHoD build with toolcaps.ANY_FEATURE any (toolcaps.top_number).
# Names of their own show for 1-63 only; online play sees up to 31.
MAX_PACKAGE = 99
TEXT_PACKAGES = 255   # (a text id names the bank of a package up to this one: wide_bank)
NAMED_PACKAGES = 63
ONLINE_PACKAGES = 31
EDITOR_TEST_ID = "__playtest__"
MAX_BYTES = 512 << 20          # refuse absurd packs
STAGE_RE = re.compile(r"^stage[0-9A-Za-z_]{1,10}\Z")
MAP_RE = re.compile(r"^map[0-9A-Za-z_]{1,10}\Z")
HEADER_SIZE = 332          # a marketplace content header
HEADER_NAME = 0x108        # where it names the package's folder (42 bytes)
TITLE_PREFIX = "HoD Mod: "


class PackError(ValueError):
    pass


def retry(fn, *args, tries=20):
    """os.rename / os.replace, retried for a moment: on Windows a file someone else is reading (the loader's own
    status poll, a virus scanner) blocks renaming it or its folder briefly."""
    for k in range(tries):
        try:
            return fn(*args)
        except PermissionError:
            if k == tries - 1:
                raise
            time.sleep(0.05)


# ---------------------------------------------------------------- export
def export_package(package_dir, header_path, out_path, manifest, extra_files=None, content_dir=None, game_data=None, stages=(), dlc=(),
                   notes=None):
    """Zip a built package folder (as build_package writes it) into a .hodchapter. extra_files: {name in the zip:
    file} added as they are (the level editor's copy of the level; installs only take package/). No enemy's code is ever in
    it, compiled for a PC or for the Xbox: an install takes that of its PC (hodlib/levelmodules.py). Nor is a file or a tile of
    the game or an official DLC (hodlib/gamelinks.py), as they are in content_dir and game_data (default: the tools' own). stages, dlc: as gamelinks.Maker
    takes them; one that isn't here is a PackError. notes (a list): gets what the maker should know."""
    m = dict(manifest)
    m.setdefault("created", time.strftime("%Y-%m-%d %H:%M:%S"))
    m.setdefault("made_with", version.made_with(version.LOADER))   # (the editor passes its own, with the level format)
    m["format"] = FORMAT
    if "script" in m and not (extra_files and levelscript.FILE in extra_files and levelscript.manifest_script(m)):
        m.pop("script")   # (a script field without its file is no script)
    tmp = out_path + ".%s.tmp" % uuid.uuid4().hex[:6]
    try:
        _write_pack(tmp, package_dir, header_path, m, content_dir, game_data, stages, dlc, notes)
        if extra_files:
            with zipfile.ZipFile(tmp, "a", zipfile.ZIP_DEFLATED) as z:
                for name, path in extra_files.items():
                    z.write(path, name)
        retry(os.replace, tmp, out_path)   # (the mod loader's page reads tracked packs now and then)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return out_path


def lacking_mod_ids(enemies, needs_hodmods, needs_mods=None):
    """The game mod ids a chapter's mod enemies need that its manifest leaves out of needs_hodmods. A mod this PC does
    not have is not one of the tools' own ids, so when the manifest names a mod players add (needs_mods, "added") the
    enemy is taken to be that mod's: Start says to add it (modloader.chapter_needs)."""
    added_need = any(isinstance(e, dict) and e.get("added") is True for e in needs_mods or [])
    return [h for h in customenemies.mod_ids(enemies)
            if h not in needs_hodmods and not (added_need and h not in customenemies.builtin_mod_ids())]


def recipe_mods(package_dir):
    """The game mods whose enemies a built package's custom enemy recipe uses (sorted ids; [] for none or a damaged
    recipe)."""
    try:
        with open(os.path.join(package_dir, *customenemies.RECIPE.split("/")), encoding="utf-8") as f:
            recipe = safejson.load(f)
        return customenemies.mod_ids(recipe.get("enemies"))   # (the tools' own mods; a player's: needs_mods)
    except (OSError, ValueError, AttributeError, TypeError, RecursionError):
        return []


def recipe_format(package_dir):
    """The manifest format a package with custom enemies gets (made from base-game enemies, or with modules: a newer
    format, so an older loader says so instead of installing it broken): FORMAT_BASEGAME_AI when a base-game copy has
    an AI, colours or gravity of its own (FORMAT_SCRIPT_ENEMIES: one in Lua), else FORMAT_MODULES with a clone, else FORMAT_BASEGAME with a base-game copy, else
    FORMAT_CUSTOM_ENEMIES (the highest that applies)."""
    try:
        with open(os.path.join(package_dir, *customenemies.RECIPE.split("/")), encoding="utf-8") as f:
            recipe = safejson.load(f)
        ens = [e for e in recipe.get("enemies") or [] if isinstance(e, dict)]
    except (OSError, ValueError, AttributeError, TypeError, RecursionError):
        return FORMAT_CUSTOM_ENEMIES
    from . import scriptenemies
    if any(scriptenemies.def_of(e) for e in ens):
        return FORMAT_SCRIPT_ENEMIES
    if any(isinstance(e.get("ai"), dict) and e["ai"].get("level") == "lua" for e in ens):   # (a copy with an AI in Lua: the same tools read both)
        return FORMAT_SCRIPT_ENEMIES
    if any(e.get("base") == customenemies.OWN_BASE for e in ens):   # (made from scratch, the old way)
        return FORMAT_OWN
    bg = [e for e in ens if isinstance(e.get("base"), str) and e["base"] in customenemies.BASE_GAME]
    try:   # (what the install would give them: an AI of "its base's own AI" or empty colours are nothing of their own)
        checked, _ = customenemies.check_project({"custom_enemies": recipe.get("enemies"), "enemy_art": recipe.get("art")})
        own = any(c.get("ai") or c.get("art") or c.get("gravity") or "boss" in c or "floor_break" in c   # (boss settings:
                  for c in checked if c["base"] in customenemies.BASE_GAME)                         # proxy "poke" lines)
    except customenemies.CustomEnemyError:   # (damaged: the higher format, never plain copies in an older loader)
        own = any(e.get("ai") or e.get("art") or e.get("gravity") for e in bg)
    inst = (recipe.get("installed") or {}).get("enemies") if isinstance(recipe.get("installed"), dict) else None
    own = own or any(isinstance(o, dict) and o.get("basegame") and (o.get("ai") or o.get("sprites") or o.get("gravity")
                                                                     or "boss" in o or "floor_break" in o)
                     for o in (inst if isinstance(inst, list) else []))
    if own:
        return FORMAT_BASEGAME_AI
    if any(e.get("clone") for e in ens):
        return FORMAT_MODULES
    return FORMAT_BASEGAME if bg else FORMAT_CUSTOM_ENEMIES


def holds_modules(path):
    """Whether a .hodchapter carries enemies' code (made by tools before 2026-12-22): such a file is never handed out as
    it is (a mod list carries a pack made again from the install instead)."""
    try:
        with ziputil.SafeZip(path) as z:
            return any(_old_module(n) for n in z.namelist())
    except (OSError, zipfile.BadZipFile):
        return False


def _write_pack(tmp, package_dir, header_path, m, content_dir=None, game_data=None, stages=(), dlc=(), notes=None):
    from . import titlepack   # (here: titlepack imports this module)
    own_enemies = customenemies.has_recipe(package_dir)
    if own_enemies:   # (the mod loader needs to know: such a chapter fits only some package numbers)
        m = dict(m, custom_enemies=customenemies.recipe_count(package_dir), format=recipe_format(package_dir))
    walls = [os.path.join("data", "gimmick", k, f).replace(BACKSLASH, "/") for k in ("ewall", "bwall")
             for f in (os.listdir(os.path.join(package_dir, "data", "gimmick", k)) if os.path.isdir(os.path.join(package_dir, "data", "gimmick", k)) else [])]
    if ownwalls.in_package(walls, int(m.get("package") or 0)):   # (its own wall pictures: an older loader would lose them)
        m = dict(m, format=max(int(m.get("format") or FORMAT), FORMAT_OWN_WALLS))
    if isinstance(m.get("needs_hodmods"), list) and "collision-shapes" in m["needs_hodmods"]:   # (half and quarter blocks: an older loader would not say)
        m = dict(m, format=max(int(m.get("format") or FORMAT), FORMAT_COLLISION))
    if clean_shape_table(m.get("collision_shapes")):   # (a shape table: an older loader would misread the codes)
        m = dict(m, format=max(int(m.get("format") or FORMAT), FORMAT_COLLISION_SHAPES))
    else:
        m = {k: v for k, v in m.items() if k != "collision_shapes"}
    if clean_cell_table(m.get("collision_cells")):   # (per-cell shapes, OpenHoD: an older loader would misread the cells)
        m = dict(m, format=max(int(m.get("format") or FORMAT), FORMAT_COLLISION_CELLS))
    else:
        m = {k: v for k, v in m.items() if k != "collision_cells"}
    if levelscript.manifest_script(m):   # (OpenHoD level script: an older loader would install the chapter without it)
        m = dict(m, script=levelscript.manifest_script(m), format=max(int(m.get("format") or FORMAT), FORMAT_LEVEL_SCRIPT))
    else:
        m = {k: v for k, v in m.items() if k != "script"}
    if bossrooms.clean_entries(m.get("boss_rooms")):   # (boss rooms, OpenHoD)
        m = dict(m, boss_rooms=bossrooms.clean_entries(m["boss_rooms"]),
                 format=max(int(m.get("format") or FORMAT), FORMAT_BOSS_ROOMS))
    else:
        m = {k: v for k, v in m.items() if k != "boss_rooms"}
    from . import skeletons
    if skeletons.on(m):   # (the stage goes on when every player is a skeleton, OpenHoD)
        m = dict(m, format=max(int(m.get("format") or FORMAT), FORMAT_SKELETONS))
    else:
        m = {k: v for k, v in m.items() if k != skeletons.KEY}
    from . import nextchapter
    follows = nextchapter.key(m)   # (it leads into another chapter, OpenHoD)
    m = {k: v for k, v in m.items() if k != nextchapter.KEY}
    if follows:
        m = dict(m, format=max(int(m.get("format") or FORMAT), FORMAT_NEXT_CHAPTER), **follows)
    from . import things
    if things.on(m) or things.in_package(package_dir):   # (players can pick up things, or there are some, OpenHoD)
        m = dict(m, format=max(int(m.get("format") or FORMAT), FORMAT_THINGS))
    if not things.on(m):
        m = {k: v for k, v in m.items() if k != things.KEY}
    if own_enemies and getattr(customenemies, "chapter_needs", None):   # (its mod enemies' game mods: always named)
        try:
            more = customenemies.chapter_needs(package_dir).get("needs_hodmods") or []
        except Exception:  # noqa: BLE001  (a damaged recipe: recipe_mods below still raises the format)
            more = []
        have = m.get("needs_hodmods") if isinstance(m.get("needs_hodmods"), list) else []
        if any(h not in have for h in more):
            m = dict(m, needs_hodmods=list(have) + [h for h in more if h not in have])
    if own_enemies:   # (the mods players added whose enemies it places: named by UUID, "added")
        try:
            added = customenemies.chapter_needs(package_dir).get("needs_mods_added") or []
        except Exception:  # noqa: BLE001
            added = []
        have = [e for e in (m.get("needs_mods") if isinstance(m.get("needs_mods"), list) else []) if isinstance(e, dict)]
        add = [dict(r, added=True, whole=True) for r in added if r["uuid"] not in {e.get("uuid") for e in have}]
        if added:
            m = dict(m, needs_mods=have + add, format=max(int(m.get("format") or FORMAT), FORMAT_ADDED_MOD_ENEMIES))
    if (isinstance(m.get("needs_hodmods"), list) and any(h != "collision-shapes" for h in m["needs_hodmods"])) or \
            (own_enemies and recipe_mods(package_dir)):   # (a game mod's enemies, or another game mod: newer still)
        m = dict(m, format=max(int(m.get("format") or FORMAT), FORMAT_MOD_ENEMIES))
    from . import romtiles   # (ROM tiles: the cells and far background drawn from the player's own ROM, never carried)
    try:
        rom_files = romtiles.stripped_files(package_dir)
        if os.path.exists(os.path.join(package_dir, romtiles.PACKAGE_FILE)):
            with open(os.path.join(package_dir, romtiles.PACKAGE_FILE), "rb") as f:
                games = romtiles.games_of(romtiles.read_info(f.read()))
            m = dict(m, format=max(int(m.get("format") or FORMAT), FORMAT_ROM_TILES),
                     needs_roms=[{"game": g, "name": romtiles.GAMES[g]["name"]} for g in games])
    except romtiles.RomTilesError as e:
        raise PackError("the level's ROM tiles: %s" % e)
    leave_out, mod_modules, shared = set(), None, {}
    if own_enemies:   # (module names that are this PC's own never leave it: customenemies.shared_files)
        mod_modules = customenemies.package_mod_modules(package_dir)
        shared = customenemies.shared_files(package_dir)
    if own_enemies:   # (enemies made from scratch with game pictures: never carried, drawn on install: ownkind.unshared)
        try:
            from .scratch import ownkind
            leave_out = ownkind.unshared(package_dir)
        except ImportError:
            pass
    try:
        links = gamelinks.Maker(content_dir, game_data, stages, dlc)
    except gamelinks.LinkError as e:
        raise PackError(str(e)) from None
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        def put(rel, data):
            if not links.take(rel, data):   # (the game's own: named in links.json, made again on install)
                z.writestr("package/" + rel, data)
        for root, dirs, files in os.walk(package_dir):
            dirs.sort()
            for f in sorted(files):
                full = os.path.join(root, f)
                rel = os.path.relpath(full, package_dir).replace("\\", "/")
                if ownfiles.own(package_dir, rel):   # (what the tools write themselves, not the level's)
                    continue
                if rel.lower().startswith(customenemies.MODULES_DIR.lower() + "/"):
                    continue   # (its enemies' libraries: each PC builds its own)
                if levelmodules.is_own_code("package/" + rel):   # (an enemy made from scratch: its code stays on this PC)
                    continue
                if rel in shared:
                    put(shared[rel][0], shared[rel][1])
                    continue
                orig = titlepack.as_installed(package_dir, rel)   # (title ids the Mod Loader moved to its titles
                if orig is not None:                              # package, packages 64-99: the pack keeps its own)
                    put(rel, orig)
                    continue
                if own_enemies and customenemies.generated(rel, mod_modules):   # (the player's DLC files: made again on install)
                    continue
                if rel in leave_out:   # (game pictures of an enemy made from scratch: the player's game draws them)
                    continue
                if rel in rom_files:   # (the ROM's art cleared out: the installing player's ROM draws it)
                    put(rel, rom_files[rel])
                    continue
                with open(full, "rb") as f:
                    put(rel, f.read())
        for rel, data in links.rest():
            z.writestr("package/" + rel, data)
        for name, data in links.finish().items():
            m = dict(m, format=max(int(m.get("format") or FORMAT), FORMAT_LINKS))
            z.writestr(name, data)
        z.writestr("manifest.json", json.dumps(m, indent=1, ensure_ascii=False))
        z.write(header_path, "package.header")
    try:
        links.check(tmp)
        for rel in links.changed() if notes is not None else ():
            notes.append("Your game's file %s is not the original one, so other players may not be able to install this chapter: put the "
                         "original back and export it again" % rel)
    except gamelinks.LinkError as e:
        raise PackError(str(e)) from None


# ---------------------------------------------------------------- reading
BACKSLASH = chr(92)


def wide_places(z):
    """Whether a package (its open zip) has a stage file with the 32-bit table of its placements (a level over 512 cells
    a side): only an OpenHoD build with stage.WIDE_FEATURE reads it."""
    for n in z.namelist():
        if n.startswith("package/data/stage/") and n.lower().endswith(".dat") and "_set" in n.lower():
            with z.open(n) as f:
                if has_wide_table(f.read(0x40)):
                    return True
    return False


def _safe_name(n):
    """Zip entry names stay relative: no leading /, no empty or .. parts (//x is absolute), no \\ or drive."""
    parts = n.split("/")
    return not (n.startswith("/") or "" in parts[:-1] or ".." in parts or "." in parts or BACKSLASH in n or ":" in n or
                any(ziputil.odd_part(p) for p in parts))


def no_uuid_notes(man):
    """The warnings for a chapter (read_manifest's result) that still loads without UUIDs, through the legacy path
    (user 2026-12-06 "Warn for now"): the level itself without a uuid, game mods it needs named by id only."""
    t = man.get("title") or "?"
    out = []
    if not man.get("uuid"):
        out.append(identity.no_uuid_note('The chapter "%s"' % t))
    if man.get("legacy_needs"):
        out.append(identity.no_uuid_note('The game mods the chapter "%s" needs (%s)' % (
            t, ", ".join(man.get("needs_hodmods") or [])), many=True))
    return out


def _bases_now(enemies):
    """The enemies a pack's recipe is made from, those of game mods by the names their mods give them today."""
    from . import levelrefs
    bases = {str(e.get("base")) for e in enemies or [] if isinstance(e, dict)}
    kits = customenemies.kit_mods() if any(customenemies.is_mod_base(b) for b in bases) else {}
    return sorted({levelrefs.moved_enemy(b, kits) or b for b in bases})


def read_manifest(path_or_bytes):
    """The manifest of a .hodchapter (validated); raises PackError for anything malformed."""
    try:
        return _read_manifest(path_or_bytes)
    except PackError:
        raise
    except Exception as e:  # noqa: BLE001  (bad values, CRC errors, a manifest that is not an object, ...)
        raise PackError("damaged chapter package (%s)" % e)


def _old_dll(n):
    return n.startswith("package/%s/" % customenemies.MODULES_DIR)


def _old_module(n):
    """Where older tools kept enemies' code in a pack: nothing there is ever read or installed."""
    return _old_dll(n) or levelmodules.is_own_code(n)


def _read_manifest(path_or_bytes):
    try:
        z = ziputil.SafeZip(io.BytesIO(path_or_bytes) if isinstance(path_or_bytes, bytes) else path_or_bytes)
    except (zipfile.BadZipFile, OSError) as e:
        raise PackError("not a chapter package (%s)" % e)
    with z:
        names = set(z.namelist())
        if "manifest.json" not in names or "package.header" not in names:
            raise PackError("not a chapter package (manifest or header missing)")
        try:
            m = safejson.loads(z.read("manifest.json").decode("utf-8"))
        except ValueError:
            raise PackError("damaged manifest")
        if not isinstance(m, dict):
            raise PackError("damaged manifest")
        if m.get("format") not in FORMATS:
            made = version.describe(version.read_made_with(m.get("made_with")))
            if isinstance(m.get("format"), int) and m["format"] > 0:   # (every number was given in turn: one unknown here is newer)
                raise PackError("made with a newer version of the tools%s: update them to install it" % (" (%s)" % made if made else ""))
            raise PackError("chapter package format %r is not supported" % m.get("format"))
        try:   # (what it takes from the player's game: those files count as its own from here on)
            links = gamelinks.read(z)
        except gamelinks.LinkError as e:
            raise PackError(str(e))
        if links:
            names |= {"package/" + rel for rel in links.files}
        elif m["format"] == FORMAT_LINKS:
            raise PackError("damaged package (links.json missing)")
        pkg, stage = int(m.get("package", 0)), str(m.get("stage", ""))
        if not 1 <= pkg <= toolcaps.LAST_NUMBER or not STAGE_RE.match(stage):
            raise PackError("damaged manifest (package/stage)")
        map_name = str(m.get("map") or stage.replace("stage", "map", 1))
        if not MAP_RE.match(map_name):
            raise PackError("damaged manifest (map)")
        if "package.header" not in names or z.getinfo("package.header").file_size != HEADER_SIZE:
            raise PackError("damaged package (header)")
        def_name = "package/data/stage/stage%02d_def.dat" % pkg
        if def_name not in names:
            raise PackError("damaged package (stage definition missing)")
        if sorted(n for n in names if re.match(r"package/000info/package[0-9]+\.dat\Z", n)) != ["package/000info/package%02d.dat" % pkg]:
            raise PackError("damaged package (it must hold exactly one package file, package%02d.dat)" % pkg)
        defs = StageDef.parse_all(z.read(def_name))
        if len(defs) != 1 or defs[0].stage != stage or defs[0].map != map_name:
            raise PackError("damaged package (its stage definition must describe exactly the stage %s / %s)" % (stage, map_name))
        for need in ("%s.dds" % map_name, "%s_hit.hit2" % stage, "%s_set.dat" % stage):
            if "package/data/stage/" + need not in names:
                raise PackError("damaged package (%s missing)" % need)
        for n in names:   # files of another package or stage would be left behind or renamed wrongly on install
            if not n.startswith("package/data/"):
                continue
            f = n.rsplit("/", 1)[1]
            low = f.lower()
            if (re.match(r"(package|textres|bgm|stage|map)\d", low) or low.startswith((stage.lower(), map_name.lower()))) and \
                    not (re.match(r"(package|textres|bgm|stage|map)\d", f) or f.startswith((stage, map_name))):
                raise PackError("damaged package (%s: unexpected letter case)" % n)   # (installing renames these by exact name)
            other = re.match(r"(package|textres|bgm)(%s)(?=[_.])" % pkgnum.NUM, f)
            if (other and int(other.group(2)) != pkg) or \
                    (f.startswith("stage") and f != "stage%02d_def.dat" % pkg and not f.startswith((stage + "_", stage + "."))) or \
                    (f.startswith("map") and not f.startswith((map_name + "_", map_name + "."))):
                raise PackError("damaged package (%s belongs to another package or stage)" % n)
        # (what links/ holds counts by itself: the same tiles are in what is made of them)
        helpers = sum(i.file_size for i in z.infolist() if i.filename.startswith(gamelinks.FOLDER))
        total = sum(i.file_size for i in z.infolist()) - helpers + (links.size() if links else 0)
        if max(total, helpers) > MAX_BYTES:   # (what the links make: limited where they are read)
            raise PackError("package too large")
        for n in names:
            if not _safe_name(n):
                raise PackError("unsafe path in package: %s" % n)
            parts = [p for p in n.split("/") if p]
            if any(p != p.rstrip(" .") for p in parts) or any(p != p.lower() for p in parts[:-1]):
                raise PackError("damaged package (unexpected file name %s)" % n)
        for n in names:   # (they are made on install from the player's own DLC; a pack bringing them could also put
            if n.startswith("package/") and customenemies.generated(n[len("package/"):]):   # records past 255)
                raise PackError("damaged package (%s: enemy files are made on install, not carried)" % n)
        if len({n.lower() for n in names}) != len(names):
            raise PackError("damaged package (two files whose names differ only in letter case)")
        # Music banks really in the pack (not just what the manifest says): cue names must be unique in the game.
        sound = {os.path.splitext(n.rsplit("/", 1)[1])[0] for n in names
                 if n.startswith("package/data/sound/") and n.lower().endswith((".xsb", ".xwb"))}
        cues = set()
        for n in names:
            if n.startswith("package/data/sound/") and n.lower().endswith(".xsb"):
                try:
                    cues |= {c.name for c in xact.read_soundbank(z.read(n)).cues}
                except Exception:  # noqa: BLE001  (a bank this reader does not understand: its file name)
                    cues.add(os.path.splitext(n.rsplit("/", 1)[1])[0])
        out = {"title": " ".join(str(m.get("title") or stage).split())[:80], "titles": m.get("titles") or {},
               "author": str(m.get("author") or "")[:60], "preferred_chapter": int(m.get("preferred_chapter") or 0),
               "package": pkg, "stage": stage, "map": map_name,
               "music": sorted(set(str(c) for c in (m.get("music") or [])) | sound), "created": str(m.get("created") or ""),
               "editor_id": str(m.get("editor_id") or ""),
               # (the level's uuid, UUID_IDENTITY_DESIGN 3: what it is on every PC; "" in a pack from before uuids,
               # which install() gives one from its pack hash)
               "uuid": identity.parse(m["uuid"]) if identity.is_uuid(m.get("uuid")) else "",
               "made_with": version.read_made_with(m.get("made_with")),   # None for packs from before it was written
               "cues": sorted(cues),   # music cues its sound banks bring
               "banks": sorted({os.path.splitext(n.rsplit("/", 1)[1])[0] for n in names
                                if n.startswith("package/data/sound/") and n.lower().endswith((".xsb", ".xwb"))}),
               "needs": [c for c in (defs[0].bgm, defs[0].bgm_boss, defs[0].bgm_extra) if c],   # cues the stage plays
               # (the sound memory its own music needs: 16 the stock game, more the Bigger sound and object memory game mod)
               "needs_sound_heap_mib": _heap_of(names, z, links),
               # (its largest music bank in bytes: a heap-grow OpenHoD build refuses only a bank over 256 MiB,
               # enemyproxy.pack_heap_too_big)
               "largest_bank_bytes": _big_bank(names, z, links),
               # (music from installed music packs the level uses: its banks are not in the chapter)
               "music_packs": [{"id": str(p.get("id") or "")[:12], "title": str(p.get("title") or "")[:60],
                                "cues": [str(c)[:31] for c in (p.get("cues") or [])[:4]]}
                               for p in (m.get("music_packs") or [])[:4] if isinstance(p, dict)],
               # (built-in game mods the level needs: Extended collision for half and quarter blocks)
               "needs_hodmods": sorted({h for h in (m.get("needs_hodmods") if isinstance(m.get("needs_hodmods"), list) else [])[:8]
                                        if isinstance(h, str) and HODMOD_ID_RE.match(h)})}
        # (the same needs by UUID, UUID_IDENTITY_DESIGN 3 / C5: a pack with needs_mods is matched by them, its ids worked
        # out again on this PC, so a renamed mod id still matches; a pack from before them has ids only, read as legacy
        # (D5) and given UUIDs here. The item-slot items it gives, by UUID: ITEM_SLOTS_SPEC 10b.)
        from . import levelrefs
        refs = levelrefs.clean_needs(m.get("needs_mods"))
        if refs is not None:
            if levelrefs.builtin_mods():   # (none readable here, a damaged install: the pack's own ids are kept)
                out["needs_hodmods"] = sorted(set(levelrefs.needs_ids(refs)))
        elif out["needs_hodmods"]:
            if not identity.legacy_allowed():
                raise PackError("its manifest names the game mods it needs by id only (needs_hodmods): it was made for an "
                                "older version; export the chapter again from the editor")
            refs, _ = levelrefs.needs_refs(out["needs_hodmods"])
            out["legacy_needs"] = True   # (the Mod Loader warns: no_uuid_notes; not written into mod.json, install)
        out["needs_mods"] = refs or []
        out["item_slots"] = levelrefs.clean_map(m.get("item_slots"))
        # (the level's own time limit, seconds: set by Enhanced Level Editor Features as its stage starts; a chapter
        # carrying one always needs that mod, whatever its list says)
        out["time_limit"] = stagetime.manifest_seconds(m)
        if out["time_limit"] and stagetime.MOD_ID not in out["needs_hodmods"]:
            out["needs_hodmods"] = sorted(out["needs_hodmods"] + [stagetime.MOD_ID])
        # (places that change the music: Enhanced Level Editor Features' script switches the track as a player walks in; a
        # chapter carrying zones always needs that mod)
        out["music_zones"] = musiczones.clean_zones(m.get("music_zones"))
        if out["music_zones"] and musiczones.MOD_ID not in out["needs_hodmods"]:
            out["needs_hodmods"] = sorted(out["needs_hodmods"] + [musiczones.MOD_ID])
        # (the object memory a busy level needs, MiB: the Bigger sound and object memory game mod at least that size;
        # 0 for the game's own 24, or a size this tool's mod doesn't offer)
        # (custom collision shapes: the stage's table, resolved by the Mod Loader against the mods that are on; its
        # mods are in needs_mods/needs_hodmods. "hidden-warp", "time-limit" and "music-zones" are aliases of
        # collision-shapes: kinds.NEED_ALIASES)
        out["collision_shapes"] = clean_shape_table(m.get("collision_shapes"))
        out["collision_cells"] = clean_cell_table(m.get("collision_cells"))   # (OpenHoD's per-cell shapes, or None)
        # (the level's own Lua script, OpenHoD level scripts: script.lua in the zip's root, or None)
        out["script"] = levelscript.manifest_script(m)
        if out["script"]:
            if levelscript.FILE not in names:
                raise PackError("damaged package (script.lua missing)")
            if z.getinfo(levelscript.FILE).file_size > levelscript.MAX_BYTES:
                raise PackError("damaged package (script.lua is over %d KB)" % (levelscript.MAX_BYTES >> 10))
        # (Target tags and enemies that must be beaten, by placement: the boss_rules kind, which Enhanced Level Editor
        # Features turns on; a chapter carrying rows always needs that mod)
        from . import bossrules
        out["boss_rules"] = bossrules.clean_rows(m.get("boss_rules"))
        from . import enemygrab   # (OpenHoD's enemy grab switches by placement; no mod needed: only an OpenHoD build reads them)
        out["enemy_grab"] = enemygrab.clean_rows(m.get("enemy_grab"))
        if out["boss_rules"] and bossrules.MOD_ID not in out["needs_hodmods"]:
            out["needs_hodmods"] = sorted(out["needs_hodmods"] + [bossrules.MOD_ID])
        from . import skeletons   # (the stage goes on when every player is a skeleton, OpenHoD)
        if skeletons.on(m):
            out[skeletons.KEY] = True
        from . import nextchapter   # (it leads into another chapter, OpenHoD)
        out.update(nextchapter.key(m))
        from . import things   # (players can pick up things, OpenHoD)
        if things.on(m):
            out[things.KEY] = True
        # (boss rooms, OpenHoD: the same mod; hodlib/bossrooms.py)
        out["boss_rooms"] = bossrooms.clean_entries(m.get("boss_rooms"))
        if out["boss_rooms"] and bossrules.MOD_ID not in out["needs_hodmods"]:
            out["needs_hodmods"] = sorted(out["needs_hodmods"] + [bossrules.MOD_ID])
        # (patrol paths of placed enemies: the enemy_paths kind, the same mod; hodlib/enemypaths.py)
        from . import enemypaths
        ep = enemypaths.clean_data(m.get("enemy_paths"))
        if ep:
            out["enemy_paths"] = ep
            if enemypaths.MOD_ID not in out["needs_hodmods"]:
                out["needs_hodmods"] = sorted(out["needs_hodmods"] + [enemypaths.MOD_ID])
        if any(h in HIDDEN_WARP_ALIAS for h in out["needs_hodmods"]):
            out["needs_hodmods"] = sorted({HIDDEN_WARP_ALIAS.get(h, h) for h in out["needs_hodmods"]})
        out["needs_object_heap_mib"] = objheap.need_of(m.get("needs_object_heap_mib"))
        if out["needs_object_heap_mib"] and objheap.MOD_ID not in out["needs_hodmods"]:
            out["needs_hodmods"] = sorted(out["needs_hodmods"] + [objheap.MOD_ID])
        out["format"] = m["format"]
        # (a level past the stock texture budget: drawn from tile maps, OpenHoD only; hodlib/tilemap.py)
        from . import tilemap
        # (or one with the 32-bit table of its placements: docs/research/OPENHOD_WIDE_PLACEMENTS.md)
        out["needs_openhod"] = tilemap.in_package([n[len("package/"):] for n in names if n.startswith("package/")]) or wide_places(z)
        # (the official DLC its art comes from: an install is refused without them)
        out["needs_game_dlc"] = [{"package": p, "name": gamelinks.dlc_name(p)} for p in links.packages()] if links else []
        # (tiles and a far background from the player's own ROMs: which ROMs, and whether this PC has them)
        out["needs_roms"] = []
        if "package/romtiles.json" in names:
            from . import romtiles
            try:
                info = romtiles.read_info(z.read("package/romtiles.json"))
            except romtiles.RomTilesError as e:
                raise PackError("damaged package (%s)" % e)
            out["needs_roms"] = [{"game": g, "name": romtiles.GAMES[g]["name"], "have": romtiles.have(g)}
                                 for g in romtiles.games_of(info)]
        # Custom enemies (they fit only some package numbers): counted from the pack's own recipe, not the manifest.
        recipe = "package/" + customenemies.RECIPE
        out["custom_enemies"] = 0
        if recipe in names:
            try:
                r = safejson.loads(z.read(recipe).decode("utf-8"))
                out["custom_enemies"] = len(r.get("enemies") or []) if isinstance(r, dict) else 0
                out["custom_enemy_bases"] = _bases_now(r.get("enemies"))
                # (the packages whose number gives every one of them a game name: short names fit fewer. Said for any
                # game, as the pack is stored with it: a game with customenemies.any_names() takes them all)
                out["custom_enemy_packages"] = customenemies.packages_for(r.get("enemies"), flips=True)
                # (enemies made from base-game enemies appear only with the HoD proxy next to the game)
                out["needs_proxy"] = any(b in customenemies.BASE_GAME for b in out["custom_enemy_bases"])
                out["needs_dlc"] = any((b not in customenemies.BASE_GAME or b in customenemies.BASE_GAME_DLC)
                                       and b != customenemies.OWN_BASE for b in out["custom_enemy_bases"])
                # (enemies made from scratch that draw a base's pictures from the player's game: M4 step 5)
                ga = [e["own"]["game_art"] for e in r.get("enemies") or [] if isinstance(e, dict)
                      and isinstance(e.get("own"), dict) and isinstance(e["own"].get("game_art"), dict)]
                out["needs_game_art"] = sorted({str(g.get("base")) for g in ga})
                # (2026-12-05: enemies made from scratch drawn from the player's own ROM: the Mod Loader asks for it)
                out["needs_rom"] = [{"enemy": str(e["own"].get("name")), "title": str(e.get("name") or ""),
                                     "label": str(e["own"]["rom"].get("label")), "game": str(e["own"]["rom"].get("game"))}
                                    for e in r.get("enemies") or [] if isinstance(e, dict) and isinstance(e.get("own"), dict)
                                    and isinstance(e["own"].get("rom"), dict)]
                from . import scriptenemies   # (made from scratch, as data and script: they need an OpenHoD that runs such)
                out["script_enemies"] = scriptenemies.names_of(r.get("enemies"))
                out["needs_dlc"] = out["needs_dlc"] or any(b not in customenemies.BASE_GAME for b in out["needs_game_art"])
            except (ValueError, TypeError, AttributeError):
                raise PackError("damaged package (custom enemies)")
            # (a hand-edited manifest that leaves out the game mods its mod enemies need: the loader would start it
            # without them and the enemies would break, so the pack is refused with the fix)
            lacking = lacking_mod_ids(r.get("enemies") if isinstance(r, dict) else None, out["needs_hodmods"],
                                      out.get("needs_mods"))
            if lacking:
                raise PackError("the chapter's manifest leaves out the game mod%s its custom enemies need (%s): export the "
                                "chapter again from the editor, or add %s to needs_hodmods in manifest.json"
                                % ("s" if len(lacking) > 1 else "", ", ".join(lacking), "them" if len(lacking) > 1 else "it"))
        # The libraries of its enemies with code of their own, as this PC has them (hodlib/levelmodules.py): what an
        # install puts in, {profile: [{name, image_base, layout}]}: the loader checks them before planning the chapter in
        # (a free guest address, the current clone layout); "relocatable": true for one that runs at any address
        dlls = 0
        for n in names:
            parts = n.split("/")
            # (Windows ignores case: anything that lands in the modules folder must have the one exact shape)
            if len(parts) >= 2 and parts[0] == "package" and parts[1].lower() == customenemies.MODULES_DIR.lower() and not (
                    len(parts) == 4 and parts[1] == customenemies.MODULES_DIR and parts[2] == parts[2].lower() and parts[2]):
                raise PackError("damaged package (enemy module file in an unexpected place: %s)" % n)
            dlls += len(parts) == 4 and _old_dll(n) and n.lower().endswith((".dll", ".so"))
        bad = levelmodules.hidden_programs(z, _old_module)   # (the game's own .dll files are Xbox code: none either)
        if bad:
            raise PackError("damaged package (a program where none belongs: %s)" % bad[0])
        own = levelmodules.of_zip(z)
        out["enemy_modules"] = levelmodules.described(own)
        out["ignored_dlls"] = dlls   # (a file of older tools)
        return out


# ---------------------------------------------------------------- install / uninstall
def installed_mods(content_dir):
    """{package number: mod.json + folder} for every HoDMod_NN folder."""
    out = {}
    for d in sorted(os.listdir(content_dir)) if os.path.isdir(content_dir) else []:
        full = os.path.join(content_dir, d)
        pkg = pkgnum.after(MOD_PREFIX, d)
        if pkg is not None and os.path.isdir(full):
            try:
                info = safejson.load(open(os.path.join(full, "mod.json"), encoding="utf-8"))
            except (OSError, ValueError):
                info = {}
            info["folder"] = full
            out[pkg] = info
    return out


def _big_bank(names, z, links=None):
    """Bytes of a chapter's largest music bank file."""
    linked = {"package/" + rel: f["size"] for rel, f in links.files.items()} if links else {}
    return max([linked[n] if n in linked else z.getinfo(n).file_size for n in names if n.startswith("package/data/sound/BGM_") and n.lower().endswith(".xwb")]
               or [0])


def _heap_of(names, z, links=None):
    """The sound memory (MiB) a chapter's largest music bank needs (from the files, hodlib/music.py)."""
    from . import music
    big = _big_bank(names, z, links)
    return music.heap_needed(big) or -1   # (-1: too large even for the game mod's largest size)


def _rename(rel, old_pkg, new_pkg, old_stage, new_stage, old_map, new_map):
    d, f = os.path.split(rel)
    if f == "stage%02d_def.dat" % old_pkg:
        return os.path.join(d, "stage%02d_def.dat" % new_pkg)
    for a, b in ((old_stage, new_stage), (old_map, new_map)):
        if f.startswith(a + "_") or f.startswith(a + "."):
            f = b + f[len(a):]
            break
    f = re.sub(r"^(package|stage|textres|bgm)%02d(?=[_.])" % old_pkg, lambda m: "%s%02d" % (m.group(1), new_pkg), f)
    if d.replace(BACKSLASH, "/") in ("data/gimmick/ewall", "data/gimmick/bwall"):   # (the level's own wall pictures)
        f = ownwalls.rename(f, old_pkg, new_pkg)
    return os.path.join(d, f)


def text_bank(pkg):
    """The text-id bank byte of a package: (pkg * 4) as 8 bits. The game's text ids hold banks 0-63, so a package
    above 63 names the bank 64 below it (its title shows that package's text, or none): checked in the game."""
    return ((pkg * 4) & 0xFF) << 24


def wide_bank(pkg):
    """A package's text-id bank byte on an OpenHoD build that lists "wide-text-banks" (titlepack.WIDE_FEATURE): the two
    bits under the bank's six (the group's upper two, 0 in every id of the game) hold the number's upper two, so 64-99
    name their own text. Below 64: text_bank. (the fork's ports/textbank.h IdBaseOfPackage)"""
    return (pkg & 0x3F) << 26 | (pkg >> 6 & 3) << 24


def top_package(wide, limit=None):
    """The highest number a package with text of its own may get. wide: the game lists "wide-text-banks". limit: the
    package's own highest number (an enemy package's 20); NAMED_PACKAGES and above only ever stood for the text."""
    if limit is not None and limit < NAMED_PACKAGES:
        return limit
    return min(TEXT_PACKAGES, toolcaps.top_number()) if wide else NAMED_PACKAGES


def _text_id(v, new_pkg):
    return text_bank(new_pkg) | (v & 0x00FFFFFF)


OLD_LONG_NOTE = ("the level is over 512 cells wide or high and this chapter was made with an older Level Editor: its walls and floors "
                 "show in the wrong places. Export it again from the newest Level Editor, or ask its maker for a new copy")


def install(pack_path, content_dir, headers_dir, pkg, chapter, title_prefix=TITLE_PREFIX, extra=None, game_data=None):
    """Install a .hodchapter as <content_dir>/HoDMod_<pkg> showing as chapter `chapter`. Returns mod info.
    `extra` is added to its mod.json."""
    m = read_manifest(pack_path)
    top = toolcaps.top_number()
    if not 1 <= pkg <= top:
        raise PackError("package number must be 1..%d" % top)
    if not 1 <= chapter <= top:
        raise PackError("chapter must be 1..%d" % top)
    content_id = "%s%02d" % (MOD_PREFIX, pkg)
    final = os.path.join(content_dir, content_id)
    old_pkg, old_stage, old_map = m["package"], m["stage"], m["map"]
    new_stage, new_map = "stage%02d_00" % pkg, "map%02d_00" % pkg
    with ziputil.SafeZip(pack_path) as z:   # (the game's files it stands for: said before anything is written)
        links, game = gamelinks.read(z), gamelinks.Game(content_dir, game_data)
        why = links.trouble(z, game) if links else ""
        if why:
            raise PackError("%s can't be installed: %s" % (m["title"], why))
    os.makedirs(content_dir, exist_ok=True)
    sweep_leftovers(content_dir)
    work = tempfile.mkdtemp(prefix="hodmod_", dir=content_dir)
    try:
        dst = os.path.join(work, content_id)
        root = os.path.realpath(dst)
        old_long = False   # (made before 2026-12-26: a side over 512 cells, yet one picture a layer: tilemap.too_long)
        with ziputil.SafeZip(pack_path) as z:
            # (a level past the stock texture budget: its layers are tile maps only OpenHoD draws, hodlib/tilemap.py)
            from . import tilemap
            inside = [n[len("package/"):] for n in z.namelist() if n.startswith("package/")] + list(links.files if links else ())
            if tilemap.in_package(inside) and not tilemap.openhod_target():
                raise PackError("this chapter's level is too big for the stock game, or its script changes blocks: it needs OpenHoD, which "
                                "draws its layers from their tiles")
            if wide_places(z) and not toolcaps.has_feature(WIDE_FEATURE):
                raise PackError("this chapter's level is over 512 cells a side: it needs a newer OpenHoD, which puts its "
                                "far enemies, objects and starts in their places")
            # (the level's own wall pictures: the walls that use them move to the new package number with them)
            own_walls = ownwalls.in_package(inside, old_pkg)
            set_files = {"data/stage/%s_set.dat" % old_stage, "data/stage/%s_set_hard.dat" % old_stage} | {
                "data/stage/" + f for f in survivalarena.SET_FILES}   # (a Survival arena's: kept by name, _rename)

            def files():
                for info in z.infolist():
                    if info.filename.startswith("package/") and not info.is_dir() and \
                            not _old_module(info.filename):   # (never code out of a file: levelmodules.place)
                        yield info.filename[len("package/"):], z.read(info)
                if links:
                    try:
                        yield from links.make(z, game)
                    except gamelinks.LinkError as e:
                        raise PackError("%s can't be installed: %s" % (m["title"], e)) from None
            for rel, data in files():
                out = os.path.join(dst, _rename(rel, old_pkg, pkg, old_stage, new_stage, old_map, new_map))
                if not _safe_name("package/" + rel) or os.path.commonpath([os.path.realpath(out), root]) != root:
                    raise PackError("unsafe path in package: %s" % rel)
                os.makedirs(os.path.dirname(out), exist_ok=True)
                name = os.path.basename(out)
                if rel.startswith("data/arc/") and name.endswith(".arc"):
                    entries = [("data/stage/" + os.path.basename(_rename(e, old_pkg, pkg, old_stage, new_stage, old_map, new_map)), b)
                               for e, b in (data if isinstance(data, list) else read_arc(data))]
                    old_long = old_long or any(tilemap.dds_too_long(b) for _, b in entries)
                    data = write_arc(entries)
                elif rel == "data/stage/stage%02d_def.dat" % old_pkg:
                    defs = StageDef.parse_all(data)
                    for sd in defs:
                        sd.stage, sd.map, sd.chapter = new_stage, new_map, chapter
                        sd.stage_id = _text_id(sd.stage_id, pkg)
                    data = b"".join(sd.serialize() for sd in defs)
                elif rel in set_files and own_walls and old_pkg != pkg:
                    sf = SetFile.parse(data)
                    if ownwalls.renumber_set(sf, own_walls, old_pkg, pkg):
                        data = sf.serialize()
                elif rel == "data/sound/bgm%02d_def.dat" % old_pkg:
                    b = bytearray(data)
                    for o in range(0, len(b) - 35, 36):
                        struct.pack_into(">I", b, o, _text_id(struct.unpack_from(">I", b, o)[0], pkg))
                    data = bytes(b)
                saveio.write_new(out, data)
            hdr = bytearray(z.read("package.header"))
            if m.get("script"):   # (OpenHoD level script: the installed folder keeps it, the Mod Loader's fork start reads it)
                os.makedirs(dst, exist_ok=True)
                with open(os.path.join(dst, levelscript.FILE), "wb") as f:
                    f.write(z.read(levelscript.FILE))
        from . import romtiles
        try:   # (ROM tiles: drawn from the player's own ROMs, romtiles.py)
            romtiles.finalize_package(dst)
        except (romtiles.RomTilesError, ValueError) as e:
            raise PackError(str(e))
        try:
            levelmodules.place(dst)   # (its enemies' code, built on this PC)
        except customenemies.CustomEnemyError as e:
            raise PackError(str(e))
        try:   # (custom enemies: made real for this package number, from the player's own DLC files)
            notes = [OLD_LONG_NOTE] if old_long else []
            notes += [o["note"] for o in customenemies.finalize(dst, pkg, content_dir, game_data) if o.get("note")]
        except customenemies.CustomEnemyError as e:
            raise PackError(str(e))
        title = m["title"].replace("\n", " ")
        name16 = (title_prefix + title).encode("utf-16-be")[:254]
        if len(name16) >= 2 and 0xD8 <= name16[-2] <= 0xDB:
            name16 = name16[:-2]
        hdr[8:8 + 256] = name16.ljust(256, b"\0")
        hdr[0x108:0x108 + 42] = content_id.encode().ljust(42, b"\0")
        if not m.get("uuid"):   # (a pack from before uuids: v5 of its pack hash, the same on every PC)
            from modloader import modlist
            m = dict(m, uuid=identity.migrate_hodchapter(modlist.pack_hash(pack_path, settings=False)))
        info = dict({k: v for k, v in m.items() if k not in ("legacy_needs", "ignored_dlls")}, installed_package=pkg,
                    installed_chapter=chapter, installed_stage=new_stage,
                    source=os.path.abspath(pack_path), installed=time.strftime("%Y-%m-%d %H:%M:%S"), **(extra or {}))
        with open(os.path.join(dst, "mod.json"), "w", encoding="utf-8") as f:
            json.dump(info, f, indent=1, ensure_ascii=False)
        # The header first: if it cannot be written, nothing has changed yet.
        os.makedirs(headers_dir, exist_ok=True)
        header = os.path.join(headers_dir, content_id + ".header")
        old_header = open(header, "rb").read() if os.path.exists(header) else None
        saveio.write_whole(header, hdr)
        # Swap in: the old folder (a reinstall in the same package) goes aside first, so a locked file fails cleanly.
        backup = None
        if os.path.exists(final):
            backup = "%s.%s.old" % (final, uuid.uuid4().hex[:6])
            try:
                retry(os.rename, final, backup)
            except PermissionError:
                _put_back(header, old_header)
                raise PackError("the game is using %s: close the game first" % content_id)
        try:
            retry(os.rename, dst, final)   # (same folder: a plain rename, all or nothing)
        except Exception:
            if backup and os.path.exists(backup) and not os.path.exists(final):
                retry(os.rename, backup, final)   # the previous install stays
            _put_back(header, old_header)
            raise
        if backup:
            shutil.rmtree(backup, ignore_errors=True)
        info["folder"] = final
        if notes:   # (what was changed to make it install: told, never saved in mod.json)
            info["notes"] = notes
        try:   # (the libraries built here are let in)
            from . import enemyproxy
            enemyproxy.approve_package(final)
        except OSError as e:
            info["approve_error"] = "its enemy modules could not be recorded as let in (%s)" % e
        return info
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _put_back(header, old):
    """The header as it was before an install that stopped. Never raises: why it stopped is what the player is told, and the new
    header is whole and names the same folder."""
    try:
        if old is not None:
            saveio.write_whole(header, old)
        elif os.path.exists(header):
            os.remove(header)
    except OSError:
        pass


def header_whole(headers_dir, content_id):
    """Whether an installed package's header is there and whole: its size, and a folder name in it (a full disk leaves an empty or
    short one, a power cut one of zeros; the game doesn't show the package then)."""
    try:
        with open(os.path.join(headers_dir, content_id + ".header"), "rb") as f:
            b = f.read(HEADER_SIZE + 1)
    except OSError:
        return False
    return len(b) == HEADER_SIZE and any(b[HEADER_NAME:HEADER_NAME + 42])


def make_header(template, content_id, name):
    """The header of package folder content_id, shown as `name`, from another package's (its bytes)."""
    hdr = bytearray(template)
    if len(hdr) != HEADER_SIZE:
        raise PackError("the DLC header used as a base is not a content header")
    name16 = name.replace("\n", " ").encode("utf-16-be")[:254]
    if len(name16) >= 2 and 0xD8 <= name16[-2] <= 0xDB:   # (never half a character)
        name16 = name16[:-2]
    hdr[8:8 + 256] = name16.ljust(256, b"\0")
    hdr[HEADER_NAME:HEADER_NAME + 42] = content_id.encode().ljust(42, b"\0")
    return bytes(hdr)


def sweep_leftovers(content_dir):
    """Remove HoDMod_NN.*.old (and HoDEditor_NN.*.old) folders an earlier swap could not delete."""
    for d in os.listdir(content_dir) if os.path.isdir(content_dir) else []:
        full = os.path.join(content_dir, d)
        if (d.startswith("HoDEditor") and d.endswith(".old")) or d.startswith("hodmod_"):
            # another process (the editor, the loader) may be swapping one in or unpacking right now: only old ones
            try:
                if time.time() - os.path.getmtime(full) < 120:
                    continue
            except OSError:
                continue
            shutil.rmtree(full, ignore_errors=True)
        elif d.startswith(MOD_PREFIX) and d.endswith(".old"):
            shutil.rmtree(full, ignore_errors=True)


def uninstall(content_dir, headers_dir, pkg, content_id=None):
    content_id = content_id or "%s%02d" % (MOD_PREFIX, pkg)
    final = os.path.join(content_dir, content_id)
    if not os.path.isdir(final):
        return False
    gone = "%s.%s.old" % (final, uuid.uuid4().hex[:6])
    try:
        retry(os.rename, final, gone)
    except PermissionError:
        raise PackError("the game is using %s: close the game first" % content_id)
    shutil.rmtree(gone, ignore_errors=True)
    sweep_leftovers(content_dir)
    header = os.path.join(headers_dir, content_id + ".header")
    if os.path.exists(header):
        os.remove(header)
    return True
