"""Read-only files under every write of the player's saves and settings (hodlib/saveio.py). Made-up files only.
  python -I tools/hodlib/test_saveio.py"""
import os
import stat
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "modloader"))
from hodlib import charsave, modstores, savebackups, saveconvert, saveio, saveremap  # noqa: E402
import gamesettings  # noqa: E402

FAILS = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        FAILS.append(what)


def put(path, data, ro=False):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    if ro:
        os.chmod(path, stat.S_IREAD)
    return path


def read(path):
    with open(path, "rb") as f:
        return f.read()


def locked(path):
    return not os.stat(path).st_mode & stat.S_IWUSR


def main():
    top = tempfile.mkdtemp(prefix="saveio_")
    at = lambda *p: os.path.join(top, *p)
    try:
        for keep in (False, True):
            p = put(at("r", "a%d" % keep), b"old", True)
            saveio.replace(put(p + ".tmp", b"new"), p, keep_mark=keep)
            check(read(p) == b"new" and locked(p) == keep, "replace over a read-only file, keep_mark %s" % keep)
        p = put(at("r", "plain"), b"old")
        saveio.replace(put(p + ".tmp", b"new"), p, keep_mark=True)
        check(read(p) == b"new" and not locked(p), "a file without the mark gets none")
        saveio.replace(put(at("r", "x.tmp"), b"new"), at("r", "x"))
        check(read(at("r", "x")) == b"new", "a new file")
        if os.name == "nt":
            for mark in (False, True):
                p = put(at("r", "held%d" % mark), b"old", mark)
                put(p + ".tmp", b"new")
                with open(p, "rb"):
                    for what, fn in (("replace", lambda: saveio.replace(p + ".tmp", p, tries=3, wait=0.01)), ("remove", lambda: saveio.remove(p))):
                        try:
                            fn()
                            check(False, "%s of a held file is refused" % what)
                        except PermissionError as e:
                            check("another program" in saveio.plain(e) and at("r") in saveio.plain(e), "%s of a held file: said plainly" % what)
                check(read(p) == b"old" and locked(p) == mark, "it is as it was, its mark too (%s)" % mark)
        check(saveio.plain(OSError(28, "No space left")) == str(OSError(28, "No space left")), "another error stays as it is")
        p = put(at("r", "gone"), b"x", True)
        saveio.remove(p)
        check(not os.path.exists(p), "remove a read-only file")
        put(at("tree", "a", "b"), b"x", True)
        put(at("tree", "c"), b"x", True)
        saveio.rmtree(at("tree"))
        check(not os.path.exists(at("tree")), "a tree with read-only files goes")
        if os.name == "nt":
            p = put(at("tree", "held"), b"x", True)
            with open(p, "rb"):
                saveio.rmtree(at("tree"), ignore_errors=True)
            check(read(p) == b"x" and locked(p), "a held file in a tree stays, with its mark")
            saveio.rmtree(at("tree"))
        saveio.rmtree(at("tree"), ignore_errors=True)
        try:
            saveio.rmtree(at("tree"))
            check(False, "a missing tree is an error")
        except FileNotFoundError:
            check(True, "a missing tree is an error, unless they are ignored")

        # each place that writes over a save, or over what belongs to one
        p = put(at("w", "savedata.dat"), b"old", True)
        saveremap._write_atomic(p, b"new")
        check(read(p) == b"new", "the numbers' move, an import and Clear Save Data")
        os.chmod(p, stat.S_IREAD)
        bak = saveconvert.write_with_backup(p, b"newer", False)
        check(read(p) == b"newer" and read(bak) == b"new", "the conversion, with its backup")
        # another program writes the save during it: that save stays, and the copy of the one before; a half copy goes
        for kind in ("changed", "full"):
            q, copy = put(at("w", kind, "savedata.dat"), b"old"), saveconvert.shutil.copy2

            def stand_in(a, b):
                if kind == "full":
                    put(b, b"ol")
                    raise OSError(28, "No space left on device")
                copy(a, b)
                put(a, b"played")
            saveconvert.shutil.copy2 = stand_in
            try:
                saveconvert.write_with_backup(q, b"new", False)
                check(False, "%s: refused" % kind)
            except OSError as e:
                check(("another program changed" in str(e)) == (kind == "changed"), "%s: refused (%s)" % (kind, e))
            finally:
                saveconvert.shutil.copy2 = copy
            left = [read(os.path.join(os.path.dirname(q), n)) for n in os.listdir(os.path.dirname(q)) if n != "savedata.dat"]
            check((read(q), left) == ((b"played", [b"old"]) if kind == "changed" else (b"old", [])), "%s: no save without a copy is replaced (%s)" % (kind, left))
        # the write fails after the save was replaced: its only copy stays; before that: none is left
        real = saveio.replace
        for late in (True, False):
            def fails(tmp, path, **k):
                if late:
                    real(tmp, path, **k)
                raise KeyboardInterrupt
            saveio.replace, q = fails, put(at("w", "late%d" % late, "savedata.dat"), b"old", True)
            try:
                saveconvert.write_with_backup(q, b"new", False)
            except KeyboardInterrupt:
                pass
            finally:
                saveio.replace = real
            left = [n for n in os.listdir(os.path.dirname(q)) if n != "savedata.dat"]
            check(read(q) == (b"new" if late else b"old") and len(left) == late and all(read(os.path.join(os.path.dirname(q), n)) == b"old" for n in left),
                  "cut off %s the save was replaced: %s" % (("after", "its copy stays") if late else ("before", "nothing is left beside it")))
        p = put(at("w", "chunks.bin"), b"old", True)
        t = os.path.getmtime(p)
        saveconvert.write_kept(p, b"new")
        check(read(p) == b"new" and abs(os.path.getmtime(p) - t) < 1, "what a conversion keeps aside, its time kept")
        p = put(at("w", "store.json"), b"old", True)
        modstores._write_if_changed(p, b"new")
        check(read(p) == b"new", "mod saves")
        p = put(at("w", modstores.LOCK), b"", True)
        with modstores.StoreLock(top, check_game=False):
            pass
        os.makedirs(at("hodmods"), exist_ok=True)
        put(at("hodmods", modstores.LOCK), b"", True)
        with modstores.StoreLock(top, check_game=False):
            check(True, "a read-only lock file is no running game")
            try:
                with modstores.StoreLock(top, check_game=False, wait=0.2):
                    check(False, "a held lock is")
            except modstores.StoreBusy:
                check(True, "a held lock is")
        src, dst = at("backup"), at("live")
        put(os.path.join(src, "savedata.dat"), b"before", True)
        put(os.path.join(dst, "savedata.dat"), b"after", True)
        put(os.path.join(dst, "extra"), b"x", True)
        put(os.path.join(dst, "more", "y"), b"x", True)
        savebackups._mirror(src, dst)
        check(sorted(os.listdir(dst)) == ["savedata.dat"] and read(os.path.join(dst, "savedata.dat")) == b"before", "the save put back after a Play")
        data = at("data")
        for n in range(4):
            put(os.path.join(savebackups.folder(data), "20260101-00000%d_start_abcd" % n, "p", "savedata.dat"), b"x", True)
        savebackups.prune(data, keep=1)
        check(len(os.listdir(savebackups.folder(data))) == 1, "old backups of read-only saves go")

        # the settings: a mark the player set stays
        exe = put(at("game", "harmonyrecomp.exe"), b"MZ")
        put(at("game", "hodfork.json"), b'{"version": "x"}')
        toml = put(gamesettings.config_path(exe), b"[ui]\nfullscreen = false\n", True)
        gamesettings.write(exe, {"ui.fullscreen": True})
        check(b"fullscreen = true" in read(toml) and locked(toml), "Game settings are saved in a read-only file, which stays read-only")
        check([n for n in os.listdir(at("game")) if n.endswith(".tmp")] == [], "nothing left beside it")
        check(callable(charsave.write_file), "(characters' rows go through the first of these)")
    finally:
        saveio.rmtree(top, ignore_errors=True)
    check(not os.path.exists(top), "cleaned up")
    print("test_saveio: %s" % ("%d FAILED" % len(FAILS) if FAILS else "all passed"))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
