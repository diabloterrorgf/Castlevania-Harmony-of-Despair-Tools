"""The tools' version: the release package's name, the program's file properties, both pages and start-up messages,
and the "made with" stamp every file the tools write carries (levels, share packs, .hodchapter, .hodmod)."""

# HoD Tools' version. THE ONLY PLACE: everything else takes it from here (test_version.py). The number is the user's to choose, for every
# release (docs/start_here/RELEASES_START_HERE.md, step 2). OpenHoD, the game, has its own in its version.txt.
VERSION = "1.0.0"


def numeric(version):
    """The Windows file version of a version: four numbers. "1.0.0" -> "1.0.0.0"."""
    parts = version.split("-")[0].split(".")
    if len(parts) != 3 or not all(p.isdigit() for p in parts):
        raise ValueError("a version is three numbers, with -WORDS after them or without: " + version)
    return ".".join(parts + ["0"])


NUMERIC = numeric(VERSION)
NAME = "HoD Level Editor and Mod Loader"

EDITOR = "HoD Level Editor"
LOADER = "HoD Mod Loader"

# The level editor's level files ("format" in a saved level, "level_format" in a share pack or .hodchapter). Raise it
# when what a level means changes, and say in the editor's levelCompatNotes (editor.js) what an older level needs:
#   1  levels saved before formats were written down (0.0.1-ALPHA and 0.0.2-ALPHA; 0.0.1's carry their own package,
#      chapter and stage numbers)
#   2  levels stamp format, created_with and saved_with; chest loot is a chance out of 1000 (the game's meaning)
#   3  custom enemies (custom_enemies, enemy_art, "@id" names); only levels that have them are saved as 3, so an
#      older editor warns that the level is newer instead of dropping them
#   4  spawner x in plain pixels as the game reads it (older editors drew spawners at half their x and saved what was
#      drawn or moved at twice it); only levels that have spawners are saved as 4, so an older editor warns before
#      changing them. saved_with.spawner_x = "px" says this editor saved them last with nothing in doubt (the
#      player marked them as checked, or none needed it; an older editor rewrites saved_with)
#   5  custom enemies 0.0.4-ALPHA's editor would change on save (it keeps plain variants only, so it would drop their
#      clone, ai, art and library and remove base-game ones): a clone (own module), one from the enemy library, or one
#      made from a base-game enemy. Only levels that have one are saved as 5 (editor.js levelFormatOf), so an older
#      editor warns that the level is newer; levels with only plain variants keep 3 (or 4 with spawners)
#   6  custom enemies 0.1.1-ALPHA's editor would change on save (it keeps ai and art on clones only and never keeps
#      gravity): one made from a base-game enemy with an AI or colours of its own, one with a gravity of its own, or
#      one made from scratch (base "own"). Only levels that have one are saved as 6 (editor.js levelFormatOf)
#   7  the level's own hidden/breakable wall pictures (own_walls, a wall whose picture pack is -1: hodlib/ownwalls.py);
#      an older editor would build -1 into the game's files; or a custom enemy made from scratch (base "own"), which
#      0.2.0-ALPHA's editor drops on load. Only levels that have one of these are saved as 7
#   8  half and quarter blocks (Extended collision: cell codes 0x11-0x16, the level's collision_ext on), which only the
#      Extended collision game mod runs; an older editor shows them as unknown codes and would install the level
#      without saying it needs that mod. Only levels that have one are saved as 8 (editor.js levelFormatOf)
#   9  a shape table (collision_shapes [{room, code, mod, shape}]): custom collision shapes of any game mod, codes
#      0x10-0x1F given per room (spec v0.28 C); an older editor would read the codes as the six blocks or as unknown
#      codes. Only levels with a shape other than the six at their default codes are saved as 9 (editor.js
#      levelFormatOf); a level with only those keeps no table and stays 8
#  10  patrol paths (a layer's paths [{id, points, mode, speed, pause, resume}] and enemy placements' path: the engine
#      kind enemy_paths, hodlib/enemypaths.py); an older editor drops them on save. Only levels with an enemy linked
#      to a path are saved as 10 (editor.js levelFormatOf)
#  11  tiles or a far background from the player's own ROMs (a custom tileset whose tileset.json holds a ROM recipe,
#      far_rom: hodlib/romtiles.py); an older editor would drop far_rom and share or export the ROM's art
# Each number includes what the lower ones mean: a level is saved as the highest number whose rule it meets.
# Identity keys (docs/research/UUID_IDENTITY_DESIGN.md 11, checked against 0.5.5-SUPERALPHA's editor) need no number:
# uuid, forked_from and same_level_as are top-level keys, which every editor since 0.0.3-ALPHA keeps when it saves;
# an older editor rebuilds custom_enemies[] from the keys it knows and so drops their uuid and their library uuid and
# {mod, enemy} references, but an enemy's uuid is always v5(level uuid, "enemy/<id>") (or its "same_as", format 18) and the references are found
# again from the enemy library and the game mods when the level is opened here, so nothing is lost. Share packs: the
# same (an older importer keeps the project as it is).
# The Survival layer (survival, survival_hard: hodlib/survivalarena.py) needs no number either: top-level keys an older
# editor keeps; it only builds the level without the layer's two set files (no arena), and its share pack check skips
# them.
LEVEL_FORMAT = 23   # (23: parts of the game that a shared level lacks on this PC, missing_pieces (hodlib/gamepieces.py): an older editor would
#                     open it with holes and say nothing, and a resize there would spoil the note;
#                     22: players can pick up things (pick_up_things), or an enemy that is a thing ("object", hodlib/things.py): an older
#                     editor would drop that on save;
#                     20: the level leads into another chapter, next_chapter: an older editor would drop that on save;
#                     19: the stage goes on when every player is a skeleton, skeletons_go_on: an older editor would drop that on save;
#                     18: an enemy that is the same as another level's ("same_as", identity.same_as): an older editor would
#                     drop that on save, and the two would be counted apart;
#                     17: an enemy made from scratch with its whole description and script ("own": {"def"}, hodlib/scriptenemies.py):
#                     an older editor would drop them on save, and the enemy with them;
#                     16: an enemy with a module of its own that names no guest address (made for OpenHoD, which gives its
#                     module one each time it loads): an older editor would drop it on load;
#                     15: boss rooms, boss_rooms: OpenHoD rooms that seal their doors; an older editor would drop it on save;
#                     14: a level script, level_script: Lua text run by OpenHoD while a stage of the chapter plays; an older
#                     editor would drop it on save;
#                     13: per-cell collision shapes, collision_shape_cells: more than 16 shapes in a room, OpenHoD;
#                     12: a room number above 255, the project's collision layer is "hit32"; hodlib/roomids.py)

# Share packs (.hodlevel.zip, "version" in their manifest; hodlib/sharepack.py): an importer refuses a higher version
# than it knows as "made with a newer version of the tools".
#   1  no custom enemies
#   2  custom enemies, plain variants only (0.0.4-ALPHA imports up to 2)
#   3  a custom enemy with a clone, a library link or a base-game base (the level is format 5)
#   4  a custom enemy 0.1.1-ALPHA would strip: a base-game one with its own AI or colours, a gravity, or made from
#      scratch (the level is format 6; 0.1.1-ALPHA imports up to 3)
#   5  the level's own wall pictures (the level is format 7; their pictures ride along under assets/), or a custom
#      enemy made from scratch (format 7)
#   6  half and quarter blocks (Extended collision; the level is format 8): an older editor would install the level
#      without saying it needs the Extended collision game mod
#   7  a shape table (custom collision shapes; the level is format 9): an older editor would misread the codes
#   8  patrol paths (the level is format 10): an older editor would drop them
#   9  ROM tiles (the level is format 11): a ROM tileset comes as its recipe only (no tiles.png), drawn by the
#      importer's own ROM; an older editor would skip it
#  10  a room number above 255 (the level is format 12; its collision layer is "hit32"): an older editor would read the
#      cells as 16 bits and lose the rooms
#  11  per-cell collision shapes (more than 16 shapes in a room, OpenHoD; the level is format 13): an older editor
#      would read those cells as their room's code 0x10 shape or as air
#  12  a level script (level_script; the level is format 14): an older editor would drop it on import
#  13  boss rooms (boss_rooms; the level is format 15): an older editor would drop them on import
#  14  an enemy with a module of its own that names no guest address (the level is format 16): an older editor would drop it
#  15  an enemy made from scratch as data and script (the level is format 17): an older editor would look for its build
#  16  an enemy that is the same as another level's (the level is format 18): an older editor would drop that on save
#  17  the stage goes on when every player is a skeleton (the level is format 19): an older editor would drop that on import
#  18  the level leads into another chapter (the level is format 20): an older editor would drop that on import
#  19  parts copied from the game's own stages are named, not carried (game_pieces, hodlib/gamepieces.py; the importer's own game
#      fills them in, and the saved level is as it always was: no level format of its own): an older editor would show holes
#  20  players can pick up things, or an enemy is a thing (the level is format 22): an older editor would drop that on import
SHARE_PACK_VERSION = 20


def made_with(tool, **extra):
    """The stamp a file gets: which tool and version made it (plus e.g. level_format)."""
    return dict({"tool": tool, "version": VERSION}, **extra)


def read_made_with(v):
    """A stamp read from a file, cleaned (short strings, a small format number), or None when there is none."""
    if not isinstance(v, dict):
        return None
    out = {"tool": " ".join(str(v.get("tool") or "").split())[:40], "version": " ".join(str(v.get("version") or "").split())[:24]}
    lf = v.get("level_format")
    if isinstance(lf, int) and not isinstance(lf, bool) and 0 < lf < 1000:
        out["level_format"] = lf
    return out if out["tool"] or out["version"] else None


def describe(stamp):
    """'HoD Level Editor 0.0.2-ALPHA' for a stamp ('' for none)."""
    return " ".join(x for x in ((stamp or {}).get("tool"), (stamp or {}).get("version")) if x)
