"""Which OpenHoD these tools work with: is a program or folder an OpenHoD that is set up, where may one be on this PC, and
what to tell the player when there is none. The Mod Loader's first window asks it (modloader.py setup_view, setup_save).

Everything here only reads. A folder that isn't OpenHoD's is never written to.
"""
import json
import os
import string

from . import buildtarget, enemyproxy, gamepaths

NOT_OPENHOD = ("That is not OpenHoD, and HoD Tools works with OpenHoD only: press Install OpenHoD to make one from your own "
               "game files.")
NO_GAME = ("That OpenHoD has no game files yet: press Install OpenHoD to make a copy of it with yours.")
MAX_FOLDERS = 400   # (folders looked at beside the tools: they may lie in a full Downloads folder)


class PlaceError(ValueError):
    """What was chosen can't be used; the text is for the player."""


def is_openhod(exe):
    """Whether the program is there and OpenHoD's stamp is beside it. HOD_TEST_OLD_BUILD=1 (tools/run_all_tests.py
    --old-build) takes the older PC build too."""
    return bool(exe) and os.path.isfile(exe) and (enemyproxy.is_fork(exe) or os.environ.get("HOD_TEST_OLD_BUILD") == "1")


def has_game(exe):
    """Whether this OpenHoD has the game's files: where its settings name them, or beside it. (A build just unzipped has
    none. HarmonyRecomp's folder in %LOCALAPPDATA% doesn't count: it says nothing about this copy.)"""
    d = os.path.dirname(os.path.abspath(exe))
    return any(gamepaths.valid_game_data(p) for p in
               [c["path"] for c in gamepaths.launch_values(exe, "game_data_root")] +
               [os.path.join(d, n) for n in ("assets", "game-data", "")])


def chosen(path):
    """OpenHoD's program for what the player typed or picked: its folder or its program, quotes around it taken off (Copy as
    path). PlaceError for anything else, in one sentence."""
    p = str(path or "").strip().strip('"').strip()
    if not p:
        raise PlaceError("Choose OpenHoD's folder first.")
    if p.replace("/", "\\").startswith("\\\\") and (
            p[2:4] not in ("?\\", ".\\") or p[4:8].replace("/", "\\").upper() == "UNC\\"):   # (asked before anything touches it)
        raise PlaceError("OpenHoD must be on this PC, not on a network path.")
    if not os.path.exists(p):
        raise PlaceError("There is nothing at %s: choose OpenHoD's folder." % p)
    folder = os.path.abspath(p if os.path.isdir(p) else os.path.dirname(p))
    exe = next((os.path.join(folder, n) for n in gamepaths.EXE_NAMES if os.path.isfile(os.path.join(folder, n))), None)
    if not exe or not is_openhod(exe):
        stamp = enemyproxy.fork_stamp_path(folder)
        why = _platform(folder) if stamp else ""
        raise PlaceError(why or NOT_OPENHOD)
    why = enemyproxy.fork_start_refusal(exe)
    if why:
        raise PlaceError(_sentence(why))
    if not has_game(exe):
        raise PlaceError(NO_GAME)
    return exe


def _platform(folder):
    """An OpenHoD for another system has no program of this one's name: why it can't be used here ("" otherwise)."""
    try:
        with open(enemyproxy.fork_stamp_path(folder), encoding="utf-8-sig") as f:
            st = json.load(f)
    except (OSError, ValueError, TypeError):
        return ""
    why = buildtarget.start_refusal(st) if isinstance(st, dict) else ""
    return _sentence(why) if why else ""


def _sentence(text):
    text = text[:1].upper() + text[1:]
    return text if text.endswith((".", "!", "?")) else text + "."


def _subfolders(d):
    try:
        with os.scandir(d) as it:
            out = []
            for e in it:
                try:
                    if e.is_dir():
                        out.append(e.path)
                except OSError:
                    continue
                if len(out) >= MAX_FOLDERS:
                    break
            return sorted(out)
    except OSError:
        return []


def drives():
    """The roots of this PC's own drives ([] off Windows): a drive's letter may have changed. No network drives."""
    if os.name != "nt":
        return []
    import ctypes
    out = []
    for c in string.ascii_uppercase:
        if ctypes.windll.kernel32.GetDriveTypeW(c + ":\\") in (2, 3):   # (removable, fixed)
            out.append(c + ":\\")
    return out


def common(roots):
    """Folders where people put games, on each drive: OpenHoD and Games beside the root, Program Files. Looked into one level
    deep, never the whole drive."""
    out = []
    for r in roots:
        for name in ("Games", "Program Files", "Program Files (x86)"):
            d = os.path.join(r, name)
            out += [os.path.join(d, "OpenHoD"), d] + _subfolders(d)
        out.insert(0, os.path.join(r, "OpenHoD"))
    return out


def places(home, saved="", saved_from="", roots=()):
    """Folders where an OpenHoD may be, most likely first. home: the HoD Tools folder; saved: the program these tools used
    before; saved_from: the HoD Tools folder of that time (both may have moved together); roots: drives()."""
    out = []
    old = os.path.dirname(os.path.abspath(saved)) if saved else ""
    home = os.path.abspath(home)
    if old and saved_from:
        try:
            out.append(os.path.normpath(os.path.join(home, os.path.relpath(old, os.path.abspath(saved_from)))))
        except ValueError:   # (they were on two drives)
            pass
    if old:
        tail = os.path.splitdrive(old)[1]
        out += [os.path.join(r, tail.lstrip("\\/")) for r in roots]
    out += [home, os.path.dirname(home)] + _subfolders(home) + _subfolders(os.path.dirname(home))
    up = os.path.dirname(old) if old else ""
    if up and os.path.isdir(up):   # (the folder was renamed)
        out += _subfolders(up)
    return out + common(roots)


def find(home, saved="", saved_from="", roots=None):
    """The OpenHoD installations found at places(): [{"exe", "folder", "version"}]."""
    out, seen = [], set()
    for d in places(home, saved, saved_from, drives() if roots is None else roots):
        try:
            key = os.path.normcase(os.path.realpath(d))
        except OSError:
            continue
        if key in seen:
            continue
        seen.add(key)
        exe = next((os.path.join(d, n) for n in gamepaths.EXE_NAMES if os.path.isfile(os.path.join(d, n))), None)
        if not exe or not enemyproxy.is_fork(exe) or enemyproxy.fork_start_refusal(exe) or not has_game(exe):
            continue
        out.append({"exe": exe, "folder": d, "version": str(enemyproxy._fork_stamp(exe).get("version") or "")})
    return out


def why_not(saved):
    """Why the program these tools used before can't be used now, for the line above the choice ("": there was none, or it can)."""
    if not saved or is_openhod(saved):
        return ""
    folder = os.path.dirname(saved) or saved
    if not os.path.isfile(saved):
        return "OpenHoD is not at %s any more. If you moved it, choose its new place." % folder
    return "The game used until now (%s) is not OpenHoD, and HoD Tools works with OpenHoD only. Nothing in it was changed." % folder
