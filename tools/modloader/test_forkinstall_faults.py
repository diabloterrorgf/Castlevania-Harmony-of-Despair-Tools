"""Offline checks for what the OpenHoD install (forkinstall.py) and the copy of the saves (gamesettings.copy_saves) do when
something is in the way: a new folder that is the player's own game through a junction or lies in the old save folder, an
install or a save copy that stops half way and is tried again, and save folders the game itself refuses
(gamesettings.effective_save_folder). Stand-in folders in a temp folder, the Documents folder too.
  py -3 -I tools/modloader/test_forkinstall_faults.py"""
import ctypes
import hashlib
import json
import os
import shutil
import sys
import tempfile
import traceback
import _winapi
from ctypes import wintypes

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from hodlib import gamepaths  # noqa: E402
from modloader import forkinstall as F  # noqa: E402
from modloader import gamesettings as G  # noqa: E402

FAILS = []
TOP = os.path.realpath(tempfile.mkdtemp(prefix="fki_faults_"))
DOCS = os.path.join(TOP, "Documents")
LINKS = []
SAVE = os.path.join("B13EBABEBABEBABE", "58410A7A", "00000001", "dchd_savedata", "savedata.dat")

K32 = ctypes.WinDLL("kernel32", use_last_error=True)
K32.CreateFileW.restype = wintypes.HANDLE
K32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD,
                            wintypes.HANDLE]
K32.CloseHandle.argtypes = [wintypes.HANDLE]


def check(c, what, detail=""):
    print(("ok   " if c else "FAIL ") + what + ("" if c or detail == "" else "  -> %r" % (detail,)))
    if not c:
        FAILS.append(what)


def run(test):
    """One test; an exception is a failure, and the others still run."""
    print("-- " + (test.__doc__ or test.__name__))
    try:
        test()
    except Exception:  # noqa: BLE001
        check(False, test.__name__, traceback.format_exc()[-700:])


def said(fn, *a, kind=(F.InstallError, G.SettingsError, OSError), **k):
    """The message fn is refused with (or fails with), else None."""
    try:
        fn(*a, **k)
    except kind as e:
        return str(e) or type(e).__name__
    return None


def w(path, data=b"x"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def tree(d):
    """Every folder and file in d (a link is named, not entered)."""
    return sorted(os.path.relpath(os.path.join(r, n), d) for r, ds, fs in os.walk(d) for n in ds + fs)


def folder(*parts):
    d = os.path.join(TOP, *parts)
    os.makedirs(d)
    return d


def junction(link, target):
    _winapi.CreateJunction(target, link)
    LINKS.append(link)
    return link


def hold(path):
    """Another program has the file open and shares nothing. -> its handle"""
    h = K32.CreateFileW(path, 0x80000000, 0, None, 3, 0, None)
    assert h != wintypes.HANDLE(-1).value, "the file could not be held"
    return h


def build():
    d, exe = os.path.join(TOP, "build"), b"MZ1"
    if not os.path.isdir(d):
        w(os.path.join(d, "OpenHoD.exe"), exe)
        w(os.path.join(d, "SDL3.dll"), b"sdl")
        w(os.path.join(d, "openhod.json"), json.dumps({"hodfork": 1, "version": "0.1", "exe_sha256": hashlib.sha256(exe).hexdigest()}).encode())
    return d


def game(d):
    """The player's own game data."""
    w(os.path.join(d, "data", "stage", "s1.bin"), b"stage")
    w(os.path.join(d, "default.xex"), b"xex")
    return d


def test_junction():
    """a new folder that is really in the player's own game folder"""
    mine = folder("mine")
    game(os.path.join(mine, "assets"))
    w(os.path.join(mine, "OpenHoD.exe"), b"own")
    empty = folder("mine", "empty")
    before = tree(mine)
    link, to_empty = junction(os.path.join(TOP, "link"), mine), junction(os.path.join(TOP, "link2"), empty)
    kw = {"save_location": "install", "old_exe": os.path.join(mine, "OpenHoD.exe")}
    for what, dest in (("by its own path", os.path.join(mine, "OpenHoD")), ("through a junction", os.path.join(link, "OpenHoD")),
                       ("a junction that is itself the new folder", to_empty)):
        msg = said(F.install, build(), dest, os.path.join(mine, "assets"), kind=F.InstallError, **kw)
        check(msg and "your own game" in msg, what + ": refused, with why", msg)
        check(tree(mine) == before, "  and the game folder is as it was", sorted(set(tree(mine)) ^ set(before)))
    msg = said(F.install, build(), os.path.join(mine, "assets", "OpenHoD"), os.path.join(link, "assets"), kind=F.InstallError, save_location="install")
    check(msg and "your own game" in msg and tree(mine) == before, "the game data named through the junction, the new folder in it: refused", msg)
    other = folder("other")
    far = junction(os.path.join(TOP, "link3"), other)
    r = F.install(build(), os.path.join(far, "OpenHoD"), os.path.join(mine, "assets"), **kw)
    check(os.path.isfile(r["exe"]) and os.path.isfile(os.path.join(other, "OpenHoD", "assets", "default.xex")), "a junction to another place is fine")


def test_in_old_saves():
    """a new folder inside the old save folder"""
    old = folder("in_old", "saves")
    w(os.path.join(old, SAVE), b"SAVE")
    g, before = game(folder("in_old", "game")), tree(old)
    for loc in ("install", "documents"):
        msg = said(F.install, build(), os.path.join(old, "OpenHoD"), g, kind=F.InstallError, save_location=loc, old_saves=old)
        check(msg and "old save folder" in msg and tree(old) == before, "saves in %s: refused, nothing made there" % loc, (msg, tree(old)))
    link = junction(os.path.join(TOP, "in_old", "link"), old)
    msg = said(F.install, build(), os.path.join(link, "OpenHoD"), g, kind=F.InstallError, save_location="install", old_saves=old)
    check(msg and tree(old) == before, "through a junction too", msg)
    r = F.install(build(), os.path.join(TOP, "in_old", "saves2"), g, save_location="install", old_saves=old)
    check(os.path.isfile(os.path.join(r["dest"], "user", SAVE)), "beside it, with a name that begins the same: installed, the saves copied")


def test_retry():
    """an install that stops half way, and again"""
    g = game(folder("retry", "game"))
    real = F._copy_tree

    def full(src, dst):
        real(src, dst)
        raise OSError(28, "No space left on device")
    for what, dest in (("an existing empty folder", folder("retry", "there")), ("a folder that isn't there yet", os.path.join(TOP, "retry", "new"))):
        was = os.path.isdir(dest)
        F._copy_tree = full
        try:
            msg = said(F.install, build(), dest, g, save_location="install")
        finally:
            F._copy_tree = real
        check(msg and "No space left" in msg, what + ": the disk is full: it fails", msg)
        check(os.path.isdir(dest) == was and (not was or tree(dest) == []), "  the folder is %s again" % ("empty" if was else "gone"), was and tree(dest))
        msg = said(F.install, build(), dest, g, save_location="install")
        check(msg is None and os.path.isfile(os.path.join(dest, "OpenHoD.exe")), "  tried again: installed", msg)
    check(tree(g) == sorted(["data", "default.xex", os.path.join("data", "stage"), os.path.join("data", "stage", "s1.bin")]), "the player's game data is as it was", tree(g))


def test_saves_retry():
    """old saves with one file another program holds, and again"""
    g, old = game(folder("held", "game")), folder("held", "old")
    w(os.path.join(old, "B13EBABEBABEBABE", "a_first.dat"))   # (copied before the held one)
    w(os.path.join(old, SAVE), b"SAVE")
    w(os.path.join(old, "hodmods", "z.txt"))
    before, dest, new = tree(old), os.path.join(TOP, "held", "OpenHoD"), os.path.join(DOCS, "OpenHoD Saves")
    check(not os.path.exists(new), "(no saves in Documents yet)")
    h = hold(os.path.join(old, SAVE))
    try:
        msg = said(F.install, build(), dest, g, save_location="documents", old_saves=old)
    finally:
        K32.CloseHandle(h)
    check(msg, "the save is held: the install fails", msg)
    check(not os.path.exists(dest) and (not os.path.isdir(DOCS) or tree(DOCS) == []), "nothing is left, neither the copy nor a part of the saves",
          os.path.isdir(DOCS) and tree(DOCS))
    r = F.install(build(), dest, g, save_location="documents", old_saves=old)
    check(os.path.isdir(new) and tree(new) == before and any(n.startswith("saves copied") for n in r["notes"]), "tried again: every save is copied", r["notes"])
    check(os.path.isdir(DOCS) and os.listdir(DOCS) == ["OpenHoD Saves"], "and nothing else is in the Documents folder", os.path.isdir(DOCS) and os.listdir(DOCS))
    check(tree(old) == before, "the old saves are as they were")


def test_copy_saves():
    """copy_saves by itself"""
    old = folder("copy", "old")
    w(os.path.join(old, SAVE), b"SAVE")
    before, base = tree(old), os.path.join(TOP, "copy")
    empty = folder("copy", "empty")
    G.copy_saves(old, empty)
    check(tree(empty) == before, "onto an existing empty folder: copied", tree(empty))
    msg = said(G.copy_saves, old, empty, kind=G.SettingsError)
    check(msg and "already has files" in msg and tree(empty) == before, "onto one with files: refused", msg)
    deep = os.path.join(base, "not", "there", "yet")
    G.copy_saves(old, deep)
    check(tree(deep) == before, "to a folder whose parents aren't there: copied")
    link = junction(os.path.join(base, "link"), old)
    for what, d in (("inside the old one", os.path.join(old, "new")), ("inside it through a junction", os.path.join(link, "new")), ("the old one itself", old)):
        msg = said(G.copy_saves, old, d, kind=G.SettingsError)
        check(msg and tree(old) == before, "a folder %s: refused, nothing made" % what, (msg, tree(old)))
    G.copy_saves(old, os.path.join(base, "old2"))
    check(tree(os.path.join(base, "old2")) == before, "a folder beside it that begins with its name is fine")
    empty = folder("copy", "empty2")
    h = hold(os.path.join(old, SAVE))
    try:
        msg = said(G.copy_saves, old, empty)
    finally:
        K32.CloseHandle(h)
    check(msg and os.path.isdir(empty) and tree(empty) == [], "a held save: it fails, the empty folder stays empty", (msg, tree(empty)))
    check(not [n for n in os.listdir(base) if "copying" in n], "and no part is left beside it", os.listdir(base))
    G.copy_saves(old, empty)
    check(tree(empty) == before, "tried again: copied")


def test_save_folder():
    """the save folder the game really uses"""
    exe = os.path.join(folder("where"), "OpenHoD.exe")
    docs, here = os.path.join(DOCS, "OpenHoD Saves"), os.path.dirname(exe)
    for loc, want in (("\\saves", docs), ("/saves", docs), ("D:saves", docs), ("D:", docs), ("documents", docs), ("", docs),
                      ("C:\\saves", "C:\\saves"), ("C:/saves", "C:\\saves"), ("saves", os.path.join(here, "saves")),
                      ("..\\saves", os.path.join(TOP, "saves")), ("\\\\server\\share\\saves", "\\\\server\\share\\saves"),
                      ("//server/share/saves", "\\\\server\\share\\saves"), ("install", os.path.join(here, "user"))):
        w(os.path.join(here, "OpenHoD.toml"), ("[harmony]\nsave_location = %s\n" % json.dumps(loc)).encode())
        got = G.effective_save_folder(exe)
        check(got == want, "%r: %s" % (loc, "Documents" if want == docs else want.replace(TOP, "...")), got)


def test_leftovers():
    """what a first update may take out is known from the install on; a copy that lost its stamp can be rolled back on the page"""
    from modloader import modloader as ml
    d = folder("left", "OpenHoD")
    b = build()
    w(os.path.join(b, "old.dll"), b"old")
    exe = F.install(b, d, game(folder("left", "game")))["exe"]
    rec = json.load(open(os.path.join(d, F.RECORD), encoding="utf-8"))
    check("OpenHoD.exe" in rec["files"] and "old.dll" in rec["files"] and not [n for n in rec["files"] if n.startswith("assets")],
          "the record lists the build's files, never the player's", rec["files"])
    shutil.rmtree(b)   # (the build folder it came from is gone: the list alone says what is the build's)
    w(os.path.join(d, "mine.txt"), b"mine")
    new = build()
    F.apply_update(exe, new)
    check(not os.path.exists(os.path.join(d, "old.dll")) and os.path.isfile(os.path.join(d, "mine.txt")),
          "the first update takes the old build's file out and leaves the player's", tree(d))
    os.remove(os.path.join(d, "openhod.json"))   # (as an older tool's cut-off update left it)
    real = ml.config, ml.game_running, ml.saves
    ml.config, ml.game_running, ml.saves = lambda: {"exe": exe, "content_root": ""}, lambda: False, lambda cfg=None: []
    try:
        v = ml.fork_install_view()
        check(v["fork"] and v["backups"] and "Roll back" in v.get("error", ""), "the page offers Roll back without the stamp", v)
        r = ml.fork_install_update({"action": "rollback"})
        check(r["ok"] and os.path.isfile(os.path.join(d, "openhod.json")) and os.path.isfile(os.path.join(d, "old.dll")),
              "and it brings the copy back", tree(d))
    finally:
        ml.config, ml.game_running, ml.saves = real


def main():
    real = gamepaths.documents_folder
    gamepaths.documents_folder = lambda: DOCS   # (never the player's own)
    try:
        for t in (test_junction, test_in_old_saves, test_retry, test_saves_retry, test_copy_saves, test_save_folder, test_leftovers):
            run(t)
    finally:
        gamepaths.documents_folder = real
        for p in LINKS:   # (unlinked, never followed)
            if os.path.lexists(p):
                os.rmdir(p)
        shutil.rmtree(TOP, ignore_errors=True)
    print("test_forkinstall_faults: %d failed" % len(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
