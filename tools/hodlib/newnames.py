"""OpenHoD's new names (user, 2026-12-26): the program was harmonyrecomp.exe with harmonyrecomp.toml and Documents\\harmonyrecomp until
1.0.0, and is OpenHoD.exe with OpenHoD.toml and "Documents\\OpenHoD Saves" since (buildtarget.py).

take_over(exe) after an update and before a start: the settings and saves under the old names get the new ones, once, and a copy of the
old stays. The game does the same at its first start (src/names.cpp in the OpenHoD source), for a player who starts it without these
tools; both find the same files, so it doesn't matter who comes first. go_back(exe, ..) after Roll back brought the older program back."""
import json
import os
import shutil
import time
import uuid

from . import buildtarget, gamepaths, saveio

KEPT = ".old"   # (behind the old settings file's name)


def _copy(src, dst):
    """src as dst, whole or not at all; never over a file that is there."""
    tmp = "%s.part-%s" % (dst, uuid.uuid4().hex[:8])
    try:
        shutil.copyfile(src, tmp)
        os.rename(tmp, dst)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def take_settings(folder):
    """harmonyrecomp.toml beside the program -> OpenHoD.toml, when that isn't there. The old one stays as harmonyrecomp.toml.old, so
    that it is taken over once only. -> whether it was."""
    new, old = (os.path.join(folder, n) for n in (buildtarget.CONFIG, buildtarget.OLD_CONFIG))
    if os.path.lexists(new) or not os.path.isfile(old):
        return False
    _copy(old, new)
    try:
        os.replace(old, old + KEPT)
    except OSError:   # (it stays under its name: nobody reads it while the new one is there)
        pass
    return True


def take_saves():
    """The old save folder in Documents (gamepaths.own_folder) -> Documents\\OpenHoD Saves, whole or not at all, without the cache; the old
    folder stays as it is. When a copy of the game is in the old one, the saves alone are taken, never the game.
    -> the new folder, or None when there was nothing to do."""
    new, old = os.path.join(gamepaths.user_folder(), buildtarget.SAVES), gamepaths.own_folder()
    if old == new:
        return None
    game = gamepaths.holds_game(old)

    def leave(d, names):
        if os.path.normcase(d) != os.path.normcase(old):
            return []
        return [n for n in names if n == "cache" or
                (game and n != "hodmods" and not os.path.isdir(os.path.join(old, n, gamepaths.TITLE_ID)))]
    if os.path.lexists(new) and not os.path.isdir(new):
        raise OSError("%s is a file" % new)
    if os.path.isdir(new) and [n for n in os.listdir(new) if n != "cache"]:
        raise OSError("other files are in %s" % new)
    part = "%s.part-%s" % (new, uuid.uuid4().hex[:8])
    try:
        shutil.copytree(old, part, ignore=leave)
        if os.path.isdir(new):   # (empty, or with a cache: that goes along)
            if os.path.isdir(os.path.join(new, "cache")):
                os.rename(os.path.join(new, "cache"), os.path.join(part, "cache"))
            os.rmdir(new)
        for i in range(30):   # (a virus scanner may hold a file of the new copy for a moment)
            try:
                os.rename(part, new)
                break
            except OSError:
                if i == 29 or gamepaths.save_folder_in_use(new):   # (in use: the game was faster)
                    raise
                time.sleep(0.1)
    finally:
        if os.path.isdir(part):
            saveio.rmtree(part, ignore_errors=True)
    return new


def take_over(exe):
    """-> [what was done, in words for the player]. Raises OSError when it can't be: nothing half is left, and the old ones are used."""
    from modloader import gamesettings
    out = []
    exe = gamepaths.game_exe(exe)
    if not exe or not buildtarget.is_program(exe) or buildtarget.old_name(exe) or not os.path.isfile(exe):
        return out
    folder = os.path.dirname(os.path.abspath(exe))
    if take_settings(folder):
        out.append("your settings are in %s now (the old file is kept as %s)" % (buildtarget.CONFIG, buildtarget.OLD_CONFIG + KEPT))
    old, new = gamepaths.own_folder(exe), os.path.join(gamepaths.user_folder(), buildtarget.SAVES)
    named = gamesettings.save_folder_named(exe)   # (a folder's path stays what it is: the file would name the old one still)
    if not named and old != new and os.path.normcase(gamesettings.effective_save_folder(exe)) == os.path.normcase(old):
        new = take_saves()
        if new:
            out.append("your saves were copied to %s (the old ones stay in %s)" % (new, old))
    return out


def before_going_back(exe):
    """What go_back needs, read before Roll back changes a file: {"config", "saves"} or None when the program in place has the old name."""
    from modloader import gamesettings
    if buildtarget.old_name(gamepaths.game_exe(exe)) or not os.path.isfile(gamepaths.game_exe(exe) or ""):
        return None
    return {"config": gamepaths.game_config_path(exe), "saves": gamesettings.effective_save_folder(exe)}


def go_back(exe, was):
    """After Roll back: an older program reads the old names, so it gets the settings of today under them, with the folder the saves
    are in named when it would look for them elsewhere."""
    from modloader import gamesettings
    exe = gamepaths.game_exe(exe)
    if not was or not buildtarget.old_name(exe):
        return
    old = os.path.join(os.path.dirname(os.path.abspath(exe)), buildtarget.OLD_CONFIG)
    if os.path.basename(was["config"]).lower() == buildtarget.CONFIG.lower() and os.path.isfile(was["config"]):
        if os.path.isfile(old):
            os.replace(old, old + KEPT)
        os.replace(was["config"], old)   # (a later update takes it over again)
    if os.path.normcase(os.path.abspath(gamesettings.effective_save_folder(exe))) != os.path.normcase(os.path.abspath(was["saves"])):
        gamesettings.write_save_folder(exe, was["saves"])
