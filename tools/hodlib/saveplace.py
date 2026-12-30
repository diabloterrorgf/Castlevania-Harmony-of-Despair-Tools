"""Which folder an OpenHoD copy keeps its saves in (with its DLC and installed levels): harmony.save_location in its
settings file, and what counts when the file does not name one.

The game's own rule is src/save_place.h in the OpenHoD source, and this has to find the same folder: change both together.
Both tests run the same cases (save_place_cases.txt there; here in test_saveplace.py). In short:
  * named: "install" = the folder user beside the game, "documents" = Documents\\OpenHoD Saves (on Linux "~/.local/share/OpenHoD Saves";
    up to 2026-12 "harmonyrecomp" there: newnames.py), or a folder;
  * not named: beside the game, except that a copy whose saves are in Documents already stays there;
  * beside the game, but nothing can be written there (Program Files): Documents, and the game says so.
A build from before this rule (its stamp has no "saves-beside") keeps them in Documents when the file names no place.

Only reads; a test file is made and removed at once to see whether a folder can be written.
"""
import json
import os
import time
import uuid

TITLE_ID = "58410A7A"
DLC_PLAYER = "0000000000000000"   # (packages belong to no player)
FEATURE = "saves-beside"   # (the stamp's "features": the build has the rule)
STAMPS = ("openhod.json", "hodfork.json")   # (enemyproxy.fork_stamp_path; that module can't be imported here: gamepaths.detect
#                                             asks this while hodlib/library.py is being imported)
NOTE = "openhod-saves-are-here.txt"   # (the game's, in Documents while it can't write beside itself)
STOCK_SAVE = 15104   # (a save of the old game is exactly this long; OpenHoD's own part follows it: saveconvert.py)
_WRITABLE = {}   # ({folder: when it was seen to be writable}: the page asks every few seconds)
KEEP_S = 60


def has_rule(exe):
    """Whether this build knows the rule."""
    d = os.path.dirname(os.path.abspath(exe))
    for name in STAMPS:
        try:
            with open(os.path.join(d, name), encoding="utf-8-sig") as f:
                st = json.load(f)
        except FileNotFoundError:
            continue
        except (OSError, ValueError, RecursionError):
            return False
        have = st.get("features") if isinstance(st, dict) else None
        return isinstance(have, list) and FEATURE in have
    return False


def drive_relative(p):
    """Whether a Windows path is neither full nor relative to a folder ("\\foo", "D:foo"): the game refuses such a save
    folder and uses its default."""
    if os.name != "nt":
        return False
    drive, rest = os.path.splitdrive(p)
    if drive.startswith(("\\\\", "//")):
        return False
    return bool(drive) != (rest[:1] in ("\\", "/") and bool(rest))


def writable(folder):
    """Whether a file can be made in `folder`, or in the nearest folder above it that is there. Leaves nothing."""
    at = os.path.abspath(folder)
    while not os.path.lexists(at):
        up = os.path.dirname(at)
        if up == at:
            return False
        at = up
    if time.monotonic() - _WRITABLE.get(at, -KEEP_S) < KEEP_S and os.path.isdir(at):
        return True
    p = os.path.join(at, "openhod-write-test-%s.tmp" % uuid.uuid4().hex[:8])
    try:
        with open(p, "xb") as f:
            f.write(b"test")
        os.remove(p)
    except OSError:
        _WRITABLE.pop(at, None)
        return False
    _WRITABLE[at] = time.monotonic()
    return True


def _names(folder):
    try:
        return os.listdir(folder)
    except OSError:
        return []


def saves(root):
    """[path] of the saves under a save folder, of OpenHoD or another build."""
    out = [os.path.join(root, n, TITLE_ID, "00000001", "dchd_savedata", "savedata.dat") for n in sorted(_names(root))]
    return [p for p in out if os.path.isfile(p)]


def has_title(root):
    """Whether the game kept anything there: a save, DLC, an installed level."""
    return any(os.path.isdir(os.path.join(root, n, TITLE_ID)) for n in _names(root))


def only_dlc(root):
    """Whether a save folder is empty, not there, or holds nothing but installed packages (HoD Tools unpacks the DLC before the first
    start) and the cache: saves can still be copied into it."""
    if os.path.lexists(root) and not os.path.isdir(root):
        return False
    if any(n not in (DLC_PLAYER, "cache") for n in _names(root)):
        return False
    here = os.path.join(root, DLC_PLAYER)
    return all(n == TITLE_ID for n in _names(here)) and all(n in ("00000002", "Headers") for n in _names(os.path.join(here, TITLE_ID)))


def _free(beside):
    """Whether no save can be in the folder beside the game yet (save_place.cpp OnlyDlc)."""
    return not os.path.isdir(beside) or only_dlc(beside)


def has_own_save(root):
    """Whether a save there is OpenHoD's."""
    for p in saves(root):
        try:
            with open(p, "rb") as f:
                f.seek(STOCK_SAVE)
                if f.read(4) == b"OHSV":
                    return True
        except OSError:
            continue
    return False


def _own_note(documents, beside):
    """Whether the game's note in Documents is this copy's: it names its folder, one that is gone (the copy was moved), or one
    that still can't be written (this copy was made from that one)."""
    try:
        with open(os.path.join(documents, NOTE), encoding="utf-8") as f:
            wanted = f.read().split("\n")[1].strip()
    except (OSError, ValueError, IndexError):
        return False
    return bool(wanted) and (os.path.normcase(os.path.normpath(wanted)) == os.path.normcase(os.path.normpath(beside)) or
                             not os.path.exists(os.path.dirname(wanted)) or not writable(wanted))


def _resolve(value, exe_dir, documents, beside):
    value = value.lower() if value.lower() in ("documents", "install") else value   # (as the game: any case)
    if value == "documents":
        return documents or beside
    if value == "install":
        return beside
    return None if drive_relative(value) else os.path.normpath(os.path.join(exe_dir, value))


def below(path, folder):
    """Whether path is folder or inside it, by the text."""
    path, folder = (os.path.normcase(os.path.normpath(p)) for p in (path, folder))
    return path == folder or path.startswith(folder.rstrip("\\/") + os.sep)


def choose(named, exe_dir, documents, ran_before=False):
    """(folder, why, wanted) as the game finds it. why: "named", "beside", "kept" (this copy's saves are in Documents
    already: not named, or from when it could not write beside itself), "notwritable" (it would be `wanted`)."""
    beside, why = os.path.join(exe_dir, "user"), "named"
    root = _resolve(named, exe_dir, documents, beside) if named else None
    if not root:
        root, why = beside, "beside"
        # (without an OpenHoD save there: only a copy with nothing at all beside it, not one that ran once and unpacked its DLC)
        if documents and ((_free(beside) and has_own_save(documents)) or (not _names(beside) and ran_before and has_title(documents))):
            root, why = documents, "kept"
    if documents and root == beside and _free(beside) and _own_note(documents, beside) and has_title(documents) and \
            writable(beside):   # (its saves from when nothing could be written beside it)
        root, why = documents, "kept"
    if documents and os.path.normcase(root) != os.path.normcase(documents) and below(root, exe_dir) and not writable(root):
        return documents, "notwritable", root
    return root, why, None


def place(exe, named, old_format=False):
    """choose() for a copy. named: harmony.save_location in its file (None: not there); old_format: the file is still a v0.8
    one, which the game converts at its next start."""
    from . import buildtarget, gamepaths
    exe_dir = os.path.dirname(os.path.abspath(exe))
    documents = gamepaths.own_folder(exe)
    named = named if isinstance(named, str) and named.strip() else ""
    if not has_rule(exe):   # (an older build)
        return _resolve(named or "documents", exe_dir, documents, os.path.join(exe_dir, "user")) or documents, "named" if named else "older", None
    ran = old_format or any(os.path.lexists(os.path.join(exe_dir, n)) for n in (
        "logs", buildtarget.CONFIG + ".v08.bak", buildtarget.OLD_CONFIG + ".v08.bak"))
    return choose(named, exe_dir, documents, ran)
