"""A level's settings as its content hashes count them (modloader/modlist.py; docs/research/LEVEL_SETTINGS_HASH.md).

A .hodchapter's game files are hashed; what only its manifest says (a time limit, boss rules, music zones, custom shapes, ...)
changes play too, so it is hashed beside them. The rule: every key of the manifest (or of the mod.json an install keeps) that
isn't empty counts, but the ones NOT_PLAY names. A new key counts by itself; only one that does NOT change play has to be added
here. test_settings_hash.py installs a level without any setting and fails when something counts."""
import hashlib
import json
import os

from . import bossrooms, bossrules, chapterpack, enemygrab, enemypaths, musiczones, nextchapter, safejson, skeletons, stagetime, things

# The keys that don't change play, in a manifest or a mod.json: the one place that names them.
NOT_PLAY = frozenset((
    # what it is called, where it comes from (the titles the game shows are in its text files)
    "title", "titles", "author", "created", "made_with", "uuid", "editor_id", "format", "preferred_chapter",
    # its own numbers: the stage definition holds them, and an install gives it others
    "package", "stage", "map",
    # what an install notes down (chapterpack.install and the Mod Loader)
    "installed", "installed_package", "installed_chapter", "installed_stage", "source", "loader_id", "pack_sha256",
    "folder", "notes", "approve_error",
    # worked out from the package's own files, which are hashed
    "music", "music_packs", "cues", "banks", "needs", "needs_sound_heap_mib", "largest_bank_bytes", "needs_openhod", "needs_proxy",
    "needs_dlc", "needs_game_art", "needs_rom", "custom_enemies", "custom_enemy_bases", "custom_enemy_packages", "enemy_modules",
    "script_enemies",
    # what has to be there before it starts: refused without it, and the game mods that are on are in the set code themselves
    # (the cells a game mod gives a shape to are in the hit file)
    "needs_hodmods", "needs_mods", "needs_roms", "needs_game_dlc", "legacy_needs",
    # which game mod's items the stage files' numbers mean (a start gives them its own numbers by it, itemwords; the online
    # fingerprint counts those items by it, stagefp)
    "item_slots",
    # names the script file, which is hashed as a file
    "script",
))


def _mib(v):   # (as it is, not objheap.need_of: that one goes by the sizes this PC's copy of the game mod offers)
    return v if isinstance(v, int) and not isinstance(v, bool) and v > 0 else 0


# The value of a key as the start reads it, so that a pack, its installs and an install by older tools say the same. A key
# without a reader is taken as it is. When a reader keeps something new (a field, a kind of row), tools before it hash such a
# level differently: raise the version of lists that hold one (modlist.FORMAT_SETTINGS), so that they ask for an update.
READERS = {"time_limit": lambda v: stagetime.manifest_seconds({"time_limit": v}), "music_zones": musiczones.clean_zones,
           "boss_rules": bossrules.clean_rows, "enemy_grab": enemygrab.clean_rows, "boss_rooms": bossrooms.clean_entries, "enemy_paths": enemypaths.clean_data,
           "collision_shapes": chapterpack.clean_shape_table, "collision_cells": chapterpack.clean_cell_table,
           "needs_object_heap_mib": _mib, skeletons.KEY: lambda v: True if v is True else None,
           nextchapter.KEY: lambda v: (nextchapter.clean(v) or {}).get("uuid"),   # (its name is for messages)
           things.KEY: lambda v: True if v is True else None}


def _read(key, v):
    try:
        return READERS[key](v) if key in READERS else v
    except (ValueError, TypeError, AttributeError, KeyError, ArithmeticError, RecursionError):   # (rows no tool writes)
        return None


def _kept(settings):
    """Without the empty ones: None, "", [], {} and 0 are how a manifest without the setting reads (False is a value)."""
    return {k: v for k, v in settings.items() if v is False or not (v is None or v == 0 or v in ("", [], {}))}


def play_settings(m):
    """{key: value} of a chapter's manifest or mod.json: the settings that change play; {} for anything else (a music pack's
    manifest, a damaged one)."""
    if not isinstance(m, dict) or not m.get("stage"):
        return {}
    return _kept({k: _read(k, v) for k, v in m.items() if k not in NOT_PLAY})


def project_settings(p, folder=None):
    """The same of a level project as built (the editor_project.json of an editor install), as the start reads one."""
    if not isinstance(p, dict):
        return {}
    from . import build_package

    def get(fn):
        try:
            return fn()
        except (ValueError, TypeError, AttributeError, KeyError, ArithmeticError, RecursionError):
            return None
    shapes = p.get("collision_shapes_game", p.get("collision_shapes"))
    if "collision_shapes_game" not in p and folder and p.get("hit32"):   # (installed before that key)
        made = build_package.installed_shape_table(folder, p)
        shapes = shapes if made is None else made
    return _kept({"time_limit": get(lambda: stagetime.project_seconds(p)), "music_zones": get(lambda: musiczones.project_zones(p)),
                  "boss_rules": get(lambda: bossrules.project_rows(p)), "enemy_grab": get(lambda: enemygrab.project_rows(p)), "enemy_paths": get(lambda: enemypaths.project_data(p)),
                  "boss_rooms": _read("boss_rooms", p.get("boss_rooms_game", p.get("boss_rooms"))),
                  "collision_shapes": _read("collision_shapes", shapes),
                  "collision_cells": _read("collision_cells", p.get("collision_cells")),
                  "needs_object_heap_mib": _mib(p.get("object_memory_mib")), skeletons.KEY: skeletons.on(p) or None,
                  nextchapter.KEY: _read(nextchapter.KEY, p.get(nextchapter.KEY)),
                  things.KEY: things.on(p) or None})


def note_settings(path):
    """The settings a package's note file holds (bossrules.package_note): {} for a damaged one; OSError for one that can't
    be read now (a caller that keeps the answer must not keep that)."""
    with open(path, "rb") as f:
        data = f.read()
    try:
        v = safejson.loads(data.decode("utf-8"))
    except (ValueError, RecursionError):
        return {}
    return play_settings(v) if os.path.basename(path) == "mod.json" else project_settings(v, os.path.dirname(path))


def package_settings(folder):
    """The settings of an installed package; {} for none, or a note file that can't be read."""
    note = bossrules.package_note(folder)
    try:
        return note_settings(note) if note else {}
    except OSError:
        return {}


def digest(settings):
    """SHA-256 of settings, None for none."""
    if not settings:
        return None
    return hashlib.sha256(json.dumps(settings, sort_keys=True, separators=(",", ":")).encode("ascii")).hexdigest()
