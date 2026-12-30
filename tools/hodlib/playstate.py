"""What a running OpenHoD game read at its start, kept as a snapshot, so the next Play can tell whether a stage restart in
that game shows the level as it is now (T-le-fast-replay; OPENHOD_DIRECT_PLAY_RE.md §2.4).

The rule is "in doubt, start cold": everything in the installed packages, next to the game and in the Mod Loader's
settings counts as read at the start, except the files of Play's copy named in STAGE_FILES, which the game opens again
at every stage start. A file this module does not know therefore always means a cold start, never an old level.

  take(...)          -> a snapshot {"what it is": {name: value}}
  changes(old, new)  -> what differs, in words for the player ([]: a stage restart is enough)
"""
from __future__ import annotations

import hashlib
import json
import os
import re

# Play's copy: the files a stage start opens anew, by their path in the package (S: the copy's stage name, M: its
# minimap's, "mapNN_99"). From the game's code (OPENHOD_DIRECT_PLAY_RE.md §2.4): the stage manager 82592B18 loads the
# sets, the collision, the layers and the far background at each start and 82594AA8 drops them at the stage's end; the
# minimap loads with each page that shows it (82421E78). Not here: stageNN_def.dat and openhod_ids.json, read once.
STAGE_FILES = (r"data/stage/S_set\.dat", r"data/stage/S_set_hard\.dat", r"data/stage/S_hit\.hit2",
               r"data/arc/S_(fg|bg)\.(arc|tmap)", r"data/stage/S_far\.dds", r"data/stage/M\.dds")
# Play's copy: files only the tools read. What the Mod Loader makes of editor_project.json for a start is compared by
# modloader.level_start_data; its object memory size goes to the game's copy.txt (enemyproxy.fork_heap_lines, "heap").
TOOL_FILES = ("editor_project.json", "romtiles.json")
TOOL_RE = r"data/stage/S_room_ids\.json"

WORDS = {"exe": "the game itself", "config": "the Mod Loader's settings", "mods": "the game mods' settings or files",
         "packages": "other installed levels or packages", "copy": "the level's own files that are read at the start",
         "modules": "custom enemies' modules", "heap": "the sound or object memory size"}


def _sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _stat(path):
    st = os.stat(path)
    return [st.st_size, st.st_mtime_ns]


def _files(folder):
    """{path in the folder, with slashes and in lower case: the file}. Raises OSError when a folder can't be read."""
    def stop(e):
        raise e
    out = {}
    for d, _, names in os.walk(folder, onerror=stop):
        for n in names:
            p = os.path.join(d, n)
            out[os.path.relpath(p, folder).replace(os.sep, "/").lower()] = p
    return out


def copy_files(folder, stage):
    """Play's copy -> {path in it: its content's hash, or "stage" for a file every stage start opens anew}: a stage
    file that comes or goes is a change, one with other content is not."""
    s = re.escape(stage.lower())
    per_stage = [re.compile(p.replace("S_", s + "_", 1).replace("/M", "/" + s.replace("stage", "map", 1)) + r"\Z", re.I)
                 for p in STAGE_FILES]
    tool = re.compile(TOOL_RE.replace("S_", s + "_", 1) + r"\Z", re.I)
    out = {}
    for rel, path in _files(folder).items():
        if rel in TOOL_FILES or tool.match(rel):
            continue
        out[rel] = "stage" if any(p.match(rel) for p in per_stage) else _sha(path)
    return out


def other_packages(market, copy):
    """Every installed package but Play's copy -> {folder/file: [size, time]}; a swap's leftovers (.old) don't count."""
    out = {}
    for name in sorted(os.listdir(market)):
        folder = os.path.join(market, name)
        if name.endswith(".old") or not os.path.isdir(folder) or os.path.normcase(folder) == os.path.normcase(copy):
            continue
        out[name + "/"] = True   # (an empty folder counts too)
        for rel, path in _files(folder).items():
            out[name + "/" + rel] = _stat(path)
    return out


def module_files(hm):
    """The game's hodmods folder as the tools' sync leaves it: its lists by content, the enemy modules by size and
    time. The game's own logs and the keep files are not in it."""
    out = {}
    for n in ("modules.txt", "baseclones.txt", "copy.txt"):
        p = os.path.join(hm, n)
        if os.path.exists(p):
            out[n] = _sha(p)
    d = os.path.join(hm, "modules")
    for n in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        if n.lower().endswith((".dll", ".so")):
            out["modules/" + n.lower()] = _stat(os.path.join(d, n))
    return out


def mod_settings(mods, saved):
    """The game mods this Play has on -> {id: its file, options and order}. mods: the Mod Loader's list entries."""
    out = {}
    for m in mods:
        s, path = saved.get(m["id"]) or {}, m.get("file")
        out[m["id"]] = json.dumps([m.get("version"), _stat(path) if path else None, s.get("options"), s.get("order")],
                                  sort_keys=True, default=str)
    return out


def take(exe, cfg, mods, saved, market, copy, stage, pending, heap):
    """The snapshot. copy: the folder of Play's copy; pending: what a sync of the enemy modules next to the game would
    still change ([]: nothing); heap: the heap sizes a start gives the game. Raises OSError when something can't be read (the caller then starts cold)."""
    return {"exe": {"exe": _stat(exe)},
            "config": {k: json.dumps(v, sort_keys=True, default=str) for k, v in cfg.items()},
            "mods": mod_settings(mods, saved),
            "packages": other_packages(market, copy),
            "copy": copy_files(copy, stage),
            "heap": dict(heap),
            "modules": dict(module_files(os.path.join(os.path.dirname(exe), "hodmods")),
                            **({"pending": str(pending)} if pending else {}))}


def changes(old, new):
    """What differs between two snapshots, in words. Something still pending next to the game always counts: the game
    that runs has not got it."""
    out = [WORDS[k] for k in WORDS if old.get(k) != new.get(k)]
    if "pending" in new["modules"] and WORDS["modules"] not in out:
        out.append(WORDS["modules"])
    return out
