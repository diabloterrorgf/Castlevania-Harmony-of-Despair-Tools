"""What the phone's app does inside the game's save (phone.py calls run): records, music choices and mods' things cleared, by the PC's own code
(modloader.clear_options, clear_selected; hodlib/saveclear.py). Whole saves are the app's: SaveChange.java.

  save_records      what the save holds, in groups to tick -> {"groups": [{"id", "title", "about", "base", "uncleared", "items": [{"key", "label",
                    "detail", "empty", "change": [text], "cleared": [text]}]}]}
  save_clear JSON   {"keys": [..], "uncleared": {group id: true}}: a copy of the saves first (modloader/save_backups/<time>_clear_<id>, as before a
                    start), which "Put earlier saves back" offers; then the clear -> its lines"""
import glob
import json
import os
import re
import shutil

COMMANDS = ("save_records", "save_clear")
PROFILE = "B13EBABEBABEBABE"    # (the only one the game reads: src/saves.cpp in the fork)
COPIES = 5                      # (of the ones made here; those made before a start are pruned by themselves)


class SaveError(ValueError):
    pass


def _words(text):
    """The PC page's words, as the app's page needs them."""
    for a, b in (("press Start once", "start the game once"), ("Press Start once", "Start the game once"), ("open the dialog again", "open this page again"),
                 ("this PC", "this device")):
        text = text.replace(a, b)
    return re.sub(r" \(the backups in [^)]*\)$", ". \"Put earlier saves back\" has the saves as they were", text)


def _on_disk(top):
    """A copy's files are on the disk before the save itself is touched: a power cut must not cost both."""
    for folder, _dirs, files in list(os.walk(top)) + [(os.path.dirname(top), [], [])]:
        for n in files:
            with open(os.path.join(folder, n), "rb+") as f:
                os.fsync(f.fileno())
        if os.name != "nt":   # (their names, too, and the copy's own)
            fd = os.open(folder, os.O_RDONLY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)


def _path(ml, cfg):
    return next((s["path"] for s in ml.saves(cfg) if s["xuid"].upper() == PROFILE), None)


def _identity(ml, cfg):
    from hodlib import forkidentity
    return forkidentity.find(ml.gamepaths.game_exe(cfg.get("exe")), cfg.get("content_root"))


def records(ml, cfg):
    path = _path(ml, cfg)
    if not path:
        return {"text": "There is no save yet: play once first.", "groups": []}
    r = ml.clear_options(path)
    groups = [{"id": g["id"], "title": g["title"], "about": _words(g["about"]), "base": bool(g.get("base_game")), "uncleared": bool(g.get("uncleared_option")),
               "items": [{"key": i["key"], "label": i["label"], "detail": i["detail"], "empty": bool(i.get("empty")), "change": list(i.get("change") or []),
                          "cleared": list(i.get("cleared") or [])} for i in g["items"]]} for g in r["groups"]]
    if os.path.getsize(path) != ml.SAVE_SIZE and not _identity(ml, cfg):   # (a save that was brought in: the game has not told yet which chapter is which)
        for g in groups:
            if g["id"] == "chapter":
                g["unknown"] = "Not known yet: start the game once, then this page can tell what the save has of them."
    return {"text": "", "groups": groups, "notes": [_words(str(n)) for n in r["notes"]]}


def _copy(ml, cfg):
    """All saves as they are now. Whole, or none and nothing is cleared."""
    from hodlib import savebackups
    root = os.path.join(ml.DATA, savebackups.FOLDER)
    before = set(os.listdir(root)) if os.path.isdir(root) else set()
    try:
        where = ml.HODMODS.backup_saves(cfg, "clear")
        if not where:
            raise SaveError("there is no save to keep a copy of")
        savebackups.backup_mod_data(cfg["content_root"], where)
        _on_disk(where)
    except OSError as e:
        for n in set(os.listdir(root)) - before if os.path.isdir(root) else ():
            shutil.rmtree(os.path.join(root, n), ignore_errors=True)
        raise SaveError("no copy of your saves could be made, so nothing was cleared (%s)" % (e.strerror or e)) from None
    return where


def clear(ml, cfg, argument):
    asked = json.loads(argument)
    path = _path(ml, cfg)
    if not path:
        raise SaveError("there is no save yet")
    where = _copy(ml, cfg)
    try:
        r = ml.clear_selected(path, [str(k) for k in asked["keys"]], {str(k): bool(v) for k, v in (asked.get("uncleared") or {}).items()})
    except ValueError as e:
        if str(e).startswith("nothing was cleared"):
            shutil.rmtree(where, ignore_errors=True)
        raise SaveError(_words(str(e))) from None
    old = sorted(glob.glob(os.path.join(glob.escape(os.path.dirname(where)), "*_clear_????")))
    for p in [p for p in old if p != where][:max(0, len(old) - COPIES)]:
        shutil.rmtree(p, ignore_errors=True)
    return {"text": "\n".join(["Cleared:"] + r["lines"] + ["A copy of the saves before is kept: \"Put earlier saves back\"."])}


def run(ml, cfg, command, argument):
    return records(ml, cfg) if command == "save_records" else clear(ml, cfg, argument)
