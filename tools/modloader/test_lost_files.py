"""The game files a Mod Loader lost its copy of (hodmod.py Files 'lost'): a copy kept under another folder key is taken
over by itself (the game folder moved); with no copy at all (a new tools folder) the message names the file, the game's
own SHA-256 and how to get it back. Run: python -I tools/modloader/test_lost_files.py"""
import hashlib
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
from hodlib import hodmod  # noqa: E402
from modloader import hodmods  # noqa: E402

FAILS = []
T = "data/player/x.def"
STOCK = b"\0" * 0x30
CHANGED = b"\0" * 0x2C + b"\x6f\xff" + b"\0\0"


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def raises(fn, what, part=""):
    try:
        fn()
    except hodmod.PatchError as e:
        check(part in str(e), "%s (%s)" % (what, e))
        return
    check(False, what + " (no error)")


def sha(b):
    return hashlib.sha256(b).hexdigest()


def game(tmp, name, data=STOCK):
    gd = os.path.join(tmp, name, "assets")
    os.makedirs(os.path.join(gd, "data", "player"))
    with open(os.path.join(gd, *T.split("/")), "wb") as f:
        f.write(data)
    return gd


def mods_dir(tmp):
    d = os.path.join(tmp, "mods")
    if not os.path.isdir(d):
        os.makedirs(d)
        m = {"format": "hodmod", "format_version": 1, "uuid": "44444444-4444-4444-8444-444444444444", "id": "defmod", "title": "Def mod",
             "needs": ["file-overlay", "table-edit"],
             "overlays": [{"id": "d", "target": T, "expect_sha256": sha(STOCK), "sha256": sha(CHANGED),
                           "build": {"kind": "def-field", "params": {"record": 0, "size": 0x30, "offset": 0x2C,
                                                                     "type": "u16", "expect": 0, "value": 0x6FFF}}}]}
        with open(os.path.join(d, "defmod.hodmod"), "wb") as f:
            f.write(hodmod.build_patch(m))
    return d


def loader(tmp, loader_name, gd, on=True):
    store = {"hodmods.json": {"defmod": {"enabled": on}}}
    return hodmods.Mods(mods_dir(tmp), os.path.join(tmp, loader_name), lambda n, d: store.get(n, d),
                        lambda n, v: store.__setitem__(n, v), lambda cfg: gd), store


def read(gd):
    with open(os.path.join(gd, *T.split("/")), "rb") as f:
        return f.read()


def moved_game(tmp):
    """The game folder moved (a new folder key): the copy kept under the old key is taken over, and turning the mod
    off puts the game's own back."""
    gd1 = game(tmp, "g1")
    mods, store = loader(tmp, "L", gd1)
    cfg = {"exe": None}
    mods.game_files(cfg).write(T, CHANGED, ["defmod"])
    check(read(gd1) == CHANGED and mods.game_files(cfg).state(T) == "ours", "the loader writes the mod's version")
    gd2 = os.path.join(tmp, "g2", "assets")
    shutil.copytree(gd1, gd2)
    shutil.rmtree(os.path.join(tmp, "g1"))
    mods2, store2 = loader(tmp, "L", gd2)
    files = mods2.game_files(cfg)
    check(files.state(T) == "ours", "moved: the old key's copy is taken over (state ours)")
    check(files.originals.get(T) == {sha(STOCK)}, "the mods name the game's own file they were made on")
    check(files.records()[T].get("by") == ["defmod"], "moved: the record says which mod wrote it")
    check(mods2.restore_files(cfg) == [] and read(gd2) == STOCK, "moved: with no mod writing it, the game's own is back")


def fresh_tools(tmp):
    """A new tools folder (no copy at all): lost, with a message naming the file, the game's own hash and the older PC build's
    setup; the loader never builds on the mod's version."""
    gd = game(tmp, "g3", CHANGED)   # (the old tools' version, left in the game)
    mods, store = loader(tmp, "L2", gd)
    cfg = {"exe": None}
    files = mods.game_files(cfg)
    check(files.state(T) == "lost", "a mod version with no record (and no other key) is lost")
    raises(lambda: files.original(T), "the message says to install OpenHoD again", "install OpenHoD again")
    raises(lambda: files.original(T), "the message names the game's own hash", sha(STOCK))
    raises(lambda: files.original(T), "the message keeps its old start", "restore that file")
    check(read(gd) == CHANGED, "nothing in the game is changed")


def wrong_copy_not_taken(tmp):
    """Another key's record whose copy is not the game's own it recorded is not taken over."""
    gd1 = game(tmp, "g4")
    mods, _ = loader(tmp, "L3", gd1)
    cfg = {"exe": None}
    f1 = mods.game_files(cfg)
    f1.write(T, CHANGED, ["defmod"])
    with open(f1.backup(T), "wb") as f:
        f.write(b"\2" * 0x30)   # (a damaged copy)
    gd2 = os.path.join(tmp, "g5", "assets")
    shutil.copytree(gd1, gd2)
    mods2, _ = loader(tmp, "L3", gd2)
    check(mods2.game_files(cfg).state(T) == "lost", "a damaged copy under another key is not taken over")


def other_build_not_taken(tmp):
    """Another key's record that wrote another file, with a copy of another game build's file (not the game's own the
    mods were made on), is not taken over even though the game's file is a known mod version."""
    gd1 = game(tmp, "g6", b"\3" * 0x30)   # (another build's own file)
    mods, _ = loader(tmp, "L4", gd1)
    cfg = {"exe": None}
    mods.game_files(cfg).write(T, b"\4" * 0x30, ["defmod"])   # (what that install wrote)
    gd2 = game(tmp, "g7", CHANGED)   # (this game: the mod's version, no record)
    mods2, _ = loader(tmp, "L4", gd2)
    check(mods2.game_files(cfg).state(T) == "lost", "another build's copy under another key is not taken over")


def migration(tmp):
    """restore_files (the release after 0.5.5 never writes a game file): every recorded file goes back, whether its mod
    is on or off; a crash between putting the file back and dropping its record resumes; a file that is a mod's version
    with no record is named, never changed."""
    gd = game(tmp, "g8")
    mods, store = loader(tmp, "L5", gd, on=True)
    cfg = {"exe": None}
    mods.game_files(cfg).write(T, CHANGED, ["defmod"])   # (what 0.5.5 left, the mod still on)
    check(mods.restore_files(cfg) == [] and read(gd) == STOCK and not mods.game_files(cfg).records(),
          "a recorded file goes back although its mod is on (the proxy hands the game its version)")
    f = mods.game_files(cfg)
    f.write(T, CHANGED, ["defmod"])
    with open(f.path(T), "wb") as fh:   # (a crash after the file was put back, before its record went)
        fh.write(STOCK)
    check(f.records() and mods.restore_files(cfg) == [] and read(gd) == STOCK and not mods.game_files(cfg).records()
          and not os.path.exists(f.backup(T)), "after a crash the next run drops the record and the copy")
    f = mods.game_files(cfg)
    f.write(T, CHANGED, ["defmod"])
    os.remove(f.path(T))   # (the game's file itself is gone, its own copy kept)
    check(mods.restore_files(cfg) == [] and read(gd) == STOCK and not mods.game_files(cfg).records(),
          "a recorded file missing from the game: the kept copy is put back, never thrown away")
    f = mods.game_files(cfg)
    f.write(T, CHANGED, ["defmod"])
    os.remove(f.backup(T))   # (the copy of the game's own is gone)
    notes = mods.restore_files(cfg)
    check(len(notes) == 1 and "install OpenHoD again" in notes[0] and sha(STOCK) in notes[0] and read(gd) == CHANGED,
          "a recorded file without its copy is named (HarmonyRecomp's setup, the game's own hash), left as it is: %s" % notes)
    check(mods.file_notes == notes, "the notes are kept for the page's banner")
    check(mods.check_files_once(cfg) == notes and mods.check_files_once(cfg) == notes,
          "the page's first look runs it once per game, then gives the last notes")
    # a leftover only the shipped table knows (an older version of a tools' mod, no such mod installed now)
    gd2 = game(tmp, "g9", b"\5" * 0x30)
    empty = os.path.join(tmp, "nomods")
    os.makedirs(empty)
    store2 = {}
    m2 = hodmods.Mods(empty, os.path.join(tmp, "L6"), lambda n, d: store2.get(n, d),
                      lambda n, v: store2.__setitem__(n, v), lambda cfg: gd2)
    was = hodmods.known_outputs.KNOWN
    try:
        hodmods.known_outputs.KNOWN = {T: frozenset({sha(b"\5" * 0x30)})}
        notes = m2.restore_files(cfg)
        check(len(notes) == 1 and "still a game mod's version" in notes[0] and read(gd2) == b"\5" * 0x30,
              "a file the shipped table knows is named and left as it is: %s" % notes)
        hodmods.known_outputs.KNOWN = {}
        check(m2.restore_files(cfg) == [], "not in the table: the game's own")
    finally:
        hodmods.known_outputs.KNOWN = was


def main():
    tmp = tempfile.mkdtemp(prefix="lost_files_")
    try:
        moved_game(os.path.join(tmp, "a"))
        fresh_tools(os.path.join(tmp, "b"))
        wrong_copy_not_taken(os.path.join(tmp, "c"))
        other_build_not_taken(os.path.join(tmp, "d"))
        migration(os.path.join(tmp, "e"))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print()
    print("%d failed" % len(FAILS) if FAILS else "all passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
