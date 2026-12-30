"""Music zones: places in a level that change the music when a player walks in (part of the Enhanced Level Editor
Features game mod; until 2026-12-06 its own game mod, Music zones).

Research: docs/research/MUSIC_SWITCH.md. A level's zones are rectangles in stage pixels, each with a track's cue name
(any track the game has: a stage's, a boss's, a music pack's, or the level's own imported music). The level keeps them
as "music_zones" (the editor's project, Play's editor_project.json and the chapter's manifest / mod.json, all the same
shape):

    [{"x": 256, "y": 192, "w": 512, "h": 384, "cue": "BGM_DLC01_05"}, ...]    x, y, w, h: whole pixels

A chapter with zones needs the built-in game mod MOD_ID (its Lua behaviour script). At each start the Mod Loader
writes its data file "zones" (behaviour.data {"computed": "music-zones"}, hodmod.BEHAVIOUR_COMPUTED) from the
installed chapters: {"stages": {stage name: [zone, ...]}}. In the game, when one of this machine's players enters a
zone, its script asks the HoD proxy's hod.music(cue): the game's own switch, which does nothing when that track is
already playing. Each machine plays its own music: online, a zone changes the music only for the player who entered.
"""
import json
import os
import re

MOD_ID = "collision-shapes"          # the built-in game mod that runs them: Enhanced Level Editor Features
# (until 2026-12-06 the game mod "music-zones", Music zones: folded into it; the old id and uuid mean MOD_ID:
# kinds.NEED_ALIASES, levelrefs.FOLDED_UUIDS)
LEGACY_ID = "music-zones"
LEGACY_UUID = "1970ea17-e4ed-4613-9a06-ca0bbf80bea5"
COMPUTED = "music-zones"             # its behaviour data file's {"computed": ...} id
MAX_ZONES = 64                       # per level on the Wrex / proxy route (toolcaps.limit: more on an OpenHoD build)
MAX_PX = 0x10000                     # (the game's stage size in pixels is a u16)
STOCK_PX = 0x4000                    # a zone's end on a game without stage.WIDE_FEATURE: its zone table and the Lua route
                                     # take no more (a whole table is refused for one such zone)
CUE_RE = re.compile(r"^[A-Za-z0-9_]{1,31}\Z")   # (a cue name in bgmNN_def.dat: 32 bytes with its NUL)


def _int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def _zone_error(z, px=MAX_PX):
    """Why z is not a zone in a level of at most px pixels a side (None: it is one)."""
    if not isinstance(z, dict):
        return "is not a zone"
    if not all(_int(z.get(k)) for k in ("x", "y", "w", "h")):
        return "needs whole-pixel x, y, w and h"
    if not (0 <= z["x"] < px and 0 <= z["y"] < px and 0 < z["w"] <= px - z["x"]
            and 0 < z["h"] <= px - z["y"]):
        return "is outside the stage or has no size"
    if not isinstance(z.get("cue"), str) or not CUE_RE.match(z["cue"]):
        return "needs a track (a cue name of letters, digits and _, at most 31)"
    return None


def max_zones(exe=None):
    """How many zones a level may hold on the game at `exe` (None: toolcaps.tool_exe()): toolcaps; None: no cap."""
    from . import toolcaps
    return toolcaps.limit("music_zones", exe)


def max_px(exe=None):
    """Where a zone must end on the game at `exe` (None: toolcaps.tool_exe())."""
    from . import stage, toolcaps
    return MAX_PX if toolcaps.has_feature(stage.WIDE_FEATURE, exe) else STOCK_PX


def within(stages, px):
    """The {stage name: zones} without the zones that end past px pixels (and without a stage that has no other)."""
    out = {s: [z for z in zones if z["x"] + z["w"] <= px and z["y"] + z["h"] <= px] for s, zones in stages.items()}
    return {s: zones for s, zones in out.items() if zones}


def clean_zones(v, strict=False, exe=None):
    """A level's or chapter's music_zones, cleaned: [{"x", "y", "w", "h", "cue"}]. A zone with bad fields is left out, or
    with strict=True (a level being built) raises ValueError naming it, as more than max_zones(exe) zones do. Never cut:
    a chapter's zones past that number are all kept (a build that can't run them says so at the start, fork_text)."""
    from . import toolcaps
    out, px = [], max_px(exe) if strict else MAX_PX
    for i, z in enumerate(v if isinstance(v, list) else []):
        why = _zone_error(z, px)
        if why:
            if strict:
                raise ValueError("music zone %d %s" % (i + 1, why))
            continue
        out.append({"x": z["x"], "y": z["y"], "w": z["w"], "h": z["h"], "cue": z["cue"]})
    if strict and toolcaps.over(len(out), max_zones(exe)):
        raise ValueError("a level has at most %d music zones on %s, this one has %d" % (
            max_zones(exe), toolcaps.game_name(exe), len(out)))
    return out


def project_zones(project, strict=False, exe=None):
    """A level project's music zones (clean_zones; strict: ValueError for a bad one, as the build refuses it)."""
    return clean_zones(project.get("music_zones") if isinstance(project, dict) else None, strict, exe)


def cues(zones):
    """The tracks the zones play, in their order, each once."""
    return list(dict.fromkeys(z["cue"] for z in zones))


def zones_from_content(content_dir, exe=None):
    """{stage name: zones} for the installed packages in content_dir that have music zones: chapters installed by the
    Mod Loader (HoDMod_NN, mod.json "music_zones") and the level editor's installs and Play copies (HoDEditor_NN, the
    level in editor_project.json). A package that can't be read is left out."""
    from .stagetime import _stage_of
    out = {}
    try:
        names = sorted(os.listdir(content_dir)) if content_dir and os.path.isdir(content_dir) else []
    except OSError:
        names = []
    for d in names:
        full = os.path.join(content_dir, d)
        if d.endswith(".old") or not os.path.isdir(full):
            continue
        zones = []
        try:
            if d.startswith("HoDMod_"):
                with open(os.path.join(full, "mod.json"), encoding="utf-8") as f:
                    zones = clean_zones(json.load(f).get("music_zones"), exe=exe)
            elif d.startswith("HoDEditor_"):
                with open(os.path.join(full, "editor_project.json"), encoding="utf-8") as f:
                    zones = project_zones(json.load(f), exe=exe)
        except (OSError, ValueError, TypeError, AttributeError, RecursionError):
            zones = []
        if zones:
            stage = _stage_of(full)
            if stage:
                out[stage] = zones
    return out


def computed(content_dir, exe=None):
    """The data file "zones" of the Music zones game mod for this start: {"stages": {stage name: zones}}
    (none past STOCK_PX: such a level runs on an OpenHoD build only, which reads fork_text's file instead)."""
    return {"stages": within(zones_from_content(content_dir, exe), STOCK_PX)}


# OpenHoD (T-recomp-fork-music-zones-source; LEVEL_EDITOR_FORK_SOURCE.md §2e): a build whose stamp lists FORK_FEATURE
# checks the zones in its own stage update and switches with source ports of the music manager, from
# HOD_FEATURE_DATA\kinds\FORK_FILE, which the Mod Loader writes at the start. The Lua script then gets no zones.
FORK_FEATURE = "music-zones"
FORK_FILE = "music_zones.txt"
FORK_HEADER = "musiczones 1"
FORK_MAX_ZONES = 1024                # per stage, on a build without toolcaps.TABLES_FEATURE (toolcaps FORK)
STAGE_RE = re.compile(r"^[A-Za-z0-9_.-]{1,31}\Z")


def fork_text(stages, dropped=None, most=FORK_MAX_ZONES):
    """The file an OpenHoD build with "music-zones" reads: "musiczones 1", then "<stage> <x> <y> <w> <h> <cue>" per zone
    of stages ({stage name: zones}, zones_from_content), stages sorted, zones in their order (the last listed wins on
    overlap). "" when no stage has a zone (then no file). Raises ValueError on a stage or zone the fork would refuse
    (it would then ignore the whole file). most: the zones of a level the game takes (max_zones; None: no cap).
    dropped (a dict): a stage with more is left out whole instead, {stage: its zones} (the other levels keep theirs)."""
    from . import toolcaps
    rows = []
    for stage, zones in sorted((stages or {}).items()):
        if not isinstance(stage, str) or not STAGE_RE.match(stage):
            raise ValueError("a stage name the music zones table can't hold: %r" % (stage,))
        zones = zones if isinstance(zones, list) else []
        if toolcaps.over(len(zones), most) and dropped is not None:
            dropped[stage] = len(zones)
            continue
        if toolcaps.over(len(zones), most):
            raise ValueError("stage %s: %d music zones (at most %d)" % (stage, len(zones), most))
        for i, z in enumerate(zones):
            why = _zone_error(z)
            if why:
                raise ValueError("stage %s: music zone %d %s" % (stage, i + 1, why))
            rows.append("%s %d %d %d %d %s" % (stage, z["x"], z["y"], z["w"], z["h"], z["cue"]))
    return "\n".join([FORK_HEADER] + rows) + "\n" if rows else ""
