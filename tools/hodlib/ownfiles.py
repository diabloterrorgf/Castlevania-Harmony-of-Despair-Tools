"""The files our tools write into an installed package beside the level's own (docs/research/LEVEL_SETTINGS_HASH.md, "Files the
tools write themselves"). The one place that names them: they are in no installed hash and so in no set code
(modloader/modlist.folder_files), and in no pack made from an install (chapterpack._write_pack). A file that a tool or the game
starts to write into packages has to be named here, or the set code changes when it is written."""
import os
import re

from . import safejson

NOTES = ("mod.json", "editor_project.json", "hodtitles.json")   # (the loader's, the editor's, titlepack's)
IDS = "openhod_ids.json"      # (hodlib/forkids.py writes it at every start of OpenHoD; an author can ship one too)
MARK_KEY, MARK = "written_by", "HoD Tools"
# what a write that was cut off leaves behind: customenemies, titlepack, forkids
LEFTOVER = re.compile(r"\.[0-9a-f]{8}\.tmp\Z|\.[0-9a-f]{6}\.hodtmp\Z|\Aopenhod_ids\.json\.tmp\Z")


def _json(path):
    try:
        with open(path, "rb") as f:
            v = safejson.loads(f.read().decode("utf-8-sig"))
        return v if isinstance(v, dict) else {}
    except (OSError, ValueError, RecursionError):
        return {}


def synced(folder):
    """Whether every start of OpenHoD writes the package's openhod_ids.json again (forkids.sync_folders): an installed level
    or chapter. A game mod's own package is assembled with its file."""
    if folder.endswith(".old") or not os.path.isdir(folder):
        return False
    mod = _json(os.path.join(folder, "mod.json"))
    return mod.get("kind") != "hodmod" and bool(
        os.path.isfile(os.path.join(folder, "editor_project.json")) or mod.get("installed_stage"))


def marked(folder):
    """Whether the package's openhod_ids.json is one the tools wrote (an author's has no mark, and is never overwritten)."""
    return _json(os.path.join(folder, IDS)).get(MARK_KEY) == MARK


def own(folder, rel):
    """Whether the file `rel` (with /) of the installed package `folder` is the tools' own, not the level's."""
    if rel == IDS:   # (worked out at each start from the level's uuid and the hashed files: nothing in it is news)
        return marked(folder) and synced(folder)
    return rel in NOTES or rel.endswith(".header") or bool(LEFTOVER.search(rel))
