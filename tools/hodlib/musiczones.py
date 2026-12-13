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
MAX_ZONES = 64                       # per level on the Wrex / proxy route (toolcaps.limit)
MAX_PX = 0x4000                      # (a stage is at most 255 x 255 cells of 16 px: 4080 px; the game's y field has 14 bits)
CUE_RE = re.compile(r"^[A-Za-z0-9_]{1,31}\Z")   # (a cue name in bgmNN_def.dat: 32 bytes with its NUL)


def _int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def max_zones(exe=None):
    """How many zones a level may hold on the game at `exe` (None: toolcaps.tool_exe()): toolcaps."""
    from . import toolcaps
    return toolcaps.limit("music_zones", exe)


def clean_zones(v, strict=False, exe=None):
    """A level's or chapter's music_zones, cleaned: [{"x", "y", "w", "h", "cue"}] (at most max_zones(exe); a zone with
    bad fields is left out, or with strict=True raises ValueError naming it)."""
    out, cap = [], max_zones(exe)
    for i, z in enumerate(v if isinstance(v, list) else []):
        why = None
        if not isinstance(z, dict):
            why = "is not a zone"
        elif not all(_int(z.get(k)) for k in ("x", "y", "w", "h")):
            why = "needs whole-pixel x, y, w and h"
        elif not (0 <= z["x"] < MAX_PX and 0 <= z["y"] < MAX_PX and 0 < z["w"] <= MAX_PX - z["x"]
                  and 0 < z["h"] <= MAX_PX - z["y"]):
            why = "is outside the stage or has no size"
        elif not isinstance(z.get("cue"), str) or not CUE_RE.match(z["cue"]):
            why = "needs a track (a cue name of letters, digits and _, at most 31)"
        if why:
            if strict:
                raise ValueError("music zone %d %s" % (i + 1, why))
            continue
        out.append({"x": z["x"], "y": z["y"], "w": z["w"], "h": z["h"], "cue": z["cue"]})
        if len(out) == cap:
            if strict and len(v) > cap:
                raise ValueError("a level has at most %d music zones" % cap)
            break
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
    """The data file "zones" of the Music zones game mod for this start: {"stages": {stage name: zones}}."""
    return {"stages": zones_from_content(content_dir, exe)}
