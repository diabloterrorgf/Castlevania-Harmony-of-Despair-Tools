"""Editor and build-tool caps that depend on the game build (T-recomp-fork-limit-tool-caps, OPENHOD_LIMITS.md L8).

The caps below were chosen for the older PC build / HoD proxy route. On an OpenHoD build (a fork host: enemyproxy.fork_host)
none of them mirrors a fixed table in the game, so they are lifted to sanity caps there; the Wrex route keeps the
old numbers. A build whose stamp lists TABLES_FEATURE ("level-tables", T-recomp-fork-nolimit-level-tables) holds the
levels' tables without a count: those caps are None there (no cap), older OpenHoD builds keep FORK's. Which one applies
comes from the game this tool works on (tool_exe, the one place every tool asks).

  music_zones        zones in a level (hodlib/musiczones.py; the Lua script tests every zone for each local player each
                     frame, so the fork cap stays a sanity cap: 1024 rectangle tests a frame is cheap)
  chest_pools        level chest pools (editor data only: nothing of a pool reaches the game, only the chests' params)
  chest_pool_items   items in one level chest pool (each one is an (item, chance) word pair in the chest's params). The game
                     itself holds up to 2045 pairs per chest (14-bit params size, a std::vector of kept pairs: Opus RE
                     2026-12-13, sub_82594D80 / 823A87A0 / 823A8CD0); the editor gives each item a share of 1000, so
                     1000 items (a share of 1 each) is the most that makes sense: that is the fork cap
  patrol_paths       patrol paths in one layer of a level (fork: the level-rules port's table holds 1024 paths for every
                     custom chapter of a start together, paths_core.h kMaxPaths; a path keeps 32 points everywhere)
  patrol_links       enemies on patrol paths in one level (fork: the port's 4096 rows for the whole start, kMaxRows; a
                     level that no longer fits is left out whole by the Mod Loader, which logs it)
  own_wall_pictures  own pictures per kind (ewall / bwall) in a level: only our own choice; the file name
                     <kind><pkg>_<NN> holds two digits, so 100 is the most (no fork table; Opus read 2026-12-13)
  stage_shapes       distinct collision shapes in one stage (the collision port's u16 slots: 65535 with "level-tables",
                     collshapes.h kMaxStageShapes = kinds.MAX_STAGE_SHAPES_TABLES; the fork before it 4096 =
                     kinds.MAX_STAGE_SHAPES_OPENHOD; Wrex: the proxy's u8 slot, 255)
  cell_shapes        1 when a room may hold more than 16 collision shapes: the cells past its codes carry their shape
                     per cell (the fork's grid, collshapes.h kinds 5, OPENHOD_LIMITS.md §5.3); 0 on Wrex, where a room's
                     cells hold one byte code each and a room keeps 16
  path_points        points of one patrol path
  level_side, level_cells   the most cells a level has on a side, and in all (width x height). 512 a side on a game that
                     keeps placements in the stage file's own 16-bit words; a build that lists stage.WIDE_FEATURE
                     ("wide-placements") reads 32-bit ones, so there the side is the tile maps' (tilemap.MAX_CELLS) and
                     the area the editor's and builder's own choice: 2048 x 2048 cells in any shape
                     (docs/research/OPENHOD_WIDE_PLACEMENTS.md §8)
  gate_id            the highest enemy-switch group number (its word in the switch's params has 16 bits)
  Of every chapter installed together (the Mod Loader leaves out what is over and says so):
  all_paths, all_path_links    patrol paths, enemies on them
  boss_rows                    boss tags, must-be-beaten marks, Stage bosses and switch groups
  boss_rooms, boss_room_doors, boss_room_enemies
  file_shapes                  collision shapes
  mirror_tags                  tagged warp mirrors (rows of the game mods' gimmick_tags)
"""
import os

WREX = {"music_zones": 64, "chest_pools": 100, "chest_pool_items": 100, "patrol_paths": 64, "patrol_links": 512,
        "own_wall_pictures": 32, "stage_shapes": 255, "cell_shapes": 0, "path_points": 32, "gate_id": 255,
        "level_side": 512, "level_cells": 512 * 512,
        "all_paths": 1024, "all_path_links": 4096, "boss_rows": 256, "boss_rooms": 256, "boss_room_doors": 512,
        "boss_room_enemies": 512, "file_shapes": 4096, "mirror_tags": 255}
FORK = {"music_zones": 1024, "chest_pools": 1000, "chest_pool_items": 1000, "patrol_paths": 1024, "patrol_links": 4096,
        "own_wall_pictures": 100, "stage_shapes": 4096, "cell_shapes": 1, "path_points": 32, "gate_id": 255,
        "level_side": 512, "level_cells": 512 * 512,
        "all_paths": 1024, "all_path_links": 4096, "boss_rows": 256, "boss_rooms": 256, "boss_room_doors": 512,
        "boss_room_enemies": 512, "file_shapes": 4096, "mirror_tags": 255}
# (over FORK's, on a build that lists TABLES_FEATURE: src/hod/levelrules/kindrows.h; None: no cap)
TABLES_FEATURE = "level-tables"
TABLES = {"music_zones": None, "patrol_paths": None, "patrol_links": None, "stage_shapes": 65535, "path_points": None,
          "gate_id": 65535, "all_paths": None, "all_path_links": None, "boss_rows": None, "boss_rooms": None,
          "boss_room_doors": None, "boss_room_enemies": None, "file_shapes": None, "mirror_tags": None}

# (on a build that lists stage.WIDE_FEATURE)
WIDE = {"level_side": 4095, "level_cells": 2048 * 2048}


def is_fork(exe):
    """Whether `exe` (the game's exe, or its launcher) is an OpenHoD build whose own mod host runs the mods."""
    if not exe:
        return False
    try:
        from . import enemyproxy, gamepaths
        return bool(enemyproxy.fork_host(gamepaths.game_exe(exe) or exe))
    except Exception:   # (a missing or unreadable exe: the Wrex numbers)
        return False


# The target game: the one place every tool asks (T-tools-nolimit-target). The level editor builds, installs and plays
# for library.PATHS (gamepaths.detect: paths.json, else the Mod Loader's choice, else found by itself). The Mod Loader
# works on the game of its own Settings, which can change while it runs: its server says so with follow().
_FOLLOW = [None]


def follow(get_exe):
    """This process works on the game get_exe() names (the Mod Loader's server); None: library.PATHS again."""
    _FOLLOW[0] = get_exe


def tool_exe():
    """The exe (or launcher) of the game this tool works on, or None."""
    if _FOLLOW[0] is not None:
        try:
            exe = _FOLLOW[0]()
            if exe:
                return exe
        except Exception:   # (a damaged setting: the game found by itself)
            pass
    from . import library
    return library.PATHS.get("exe")


def is_openhod():
    """Whether the target game is an OpenHoD build."""
    return is_fork(tool_exe())


def has_feature(name, exe=None):
    """Whether the target game (or the one at `exe`) is an OpenHoD build whose stamp lists the feature `name`."""
    exe = exe or tool_exe()
    if not exe:
        return False
    try:
        from . import enemyproxy, gamepaths
        return bool(enemyproxy.fork_has_feature(gamepaths.game_exe(exe) or exe, name))
    except Exception:
        return False


NAMES = {"harmonyrecomp": "the older PC build", "dojutsu": "Dojutsu's Harmony"}


def game_name(exe=None):
    """The target game's name for a message that gives one of its limits."""
    exe = exe or tool_exe()
    if is_fork(exe):
        return "OpenHoD"
    try:
        from . import gamepaths
        return NAMES.get(gamepaths.build_family(exe) if exe else None, "another game build (not OpenHoD)")
    except Exception:
        return "another game build (not OpenHoD)"


def rules(exe):
    """What a build for the game at `exe` depends on: two games with the same rules take the same built level."""
    try:
        from . import enemyproxy, gamepaths
        gx = gamepaths.game_exe(exe) or exe
        feats = sorted(enemyproxy.fork_features(gx)) if is_fork(exe) else []
    except Exception:
        feats = []
    return game_name(exe), limits(exe), feats


def other_game(exe):
    """Why a level this tool builds must not go into the game at `exe` (the Mod Loader's), or None: the levels are built
    for tool_exe(), and that is another game with other rules (the Mod Loader's choice changed while the editor ran)."""
    from . import gamepaths
    mine = tool_exe()
    if not exe or not mine:
        return None
    a, b = gamepaths.game_exe(mine) or mine, gamepaths.game_exe(exe) or exe
    if gamepaths.same_file(a, b) or rules(a) == rules(b):
        return None
    return ("the level editor builds for %s (%s), but the Mod Loader is set to %s (%s): choose the same game in the Mod "
            "Loader's Settings, or close the level editor and start it again" % (game_name(a), a, game_name(b), b))


# An OpenHoD build whose stamp lists this takes any chapter number, package number and count of stages
# (docs/research/OPENHOD_NOLIMIT_CHAPTERS.md). Any other game keeps the old ends.
ANY_FEATURE = "chapters-any"
LAST_NUMBER = 999999   # (the highest number the tools give there: every reader of names and files takes it, and a package's
#                        text bank still has its place, fork src/hod/ports/textbank.h kLastBank)
ROOM = 50              # (at least so many free numbers are in a list)


def any_chapters(exe=None):
    """Whether the target game takes any number of chapters."""
    return has_feature(ANY_FEATURE, exe)


def top_number(exe=None):
    """The highest package number, and chapter number where the game takes more than 32, that can be used."""
    return LAST_NUMBER if any_chapters(exe) else 99


def room(used, exe=None):
    """How far a list of numbers goes when `used` of them are taken (those past its end are listed by themselves): 99, or on a
    game that takes any ROOM more than are used."""
    return max(99, used + ROOM) if any_chapters(exe) else 99


def max_stages(exe=None):
    """Stages the game's Select a Chapter holds: a slot each on an OpenHoD build with "chapters-99" (99, with ANY_FEATURE no
    end), else the stock screen's 32 (sub_824142B0; more corrupt it)."""
    return top_number(exe) if has_feature("chapters-99", exe) else 32


def limits(exe=None):
    """The caps for the game at `exe` (None: tool_exe()): a dict with the keys of WREX (a fresh copy); None: no cap."""
    exe = exe or tool_exe()
    if not is_fork(exe):
        return dict(WREX)
    from .stage import WIDE_FEATURE
    out = dict(FORK, **(TABLES if has_feature(TABLES_FEATURE, exe) else {}))
    if has_feature(WIDE_FEATURE, exe):
        out.update(WIDE)
    return out


def limit(name, exe=None):
    return limits(exe)[name]


def over(n, cap):
    """Whether n is more than a cap (None: no cap)."""
    return cap is not None and n > cap
