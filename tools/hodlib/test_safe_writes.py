"""Offline test: a full disk never costs a good file. A pretend full disk (every write stops half way with "No space left on device",
also the rest of a small file that is written only when it is closed) meets the installers of chapters, music packs, game mods and the
titles package, and what replaces a file of the player's: the file there before is as it was, nothing half written stays, and the
error is raised. Every folder is a temporary one.

  .venv/Scripts/python.exe -I tools/hodlib/test_safe_writes.py
"""
import builtins
import errno
import json
import os
import shutil
import stat
import sys
import tempfile
import traceback
import zipfile

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PIL import Image  # noqa: E402
from hodlib import chapterpack, identity, modpackage, music, musicpack, ownfiles, saveconvert, saveio, tilesets, titlepack  # noqa: E402
from hodlib.stage import StageDef  # noqa: E402

RESULTS = []
TOP = ""   # (main)
SIZE = chapterpack.HEADER_SIZE


def check(cond, what, detail=""):
    RESULTS.append(bool(cond))
    print("%s %s%s" % ("ok  " if cond else "FAIL", what, "" if cond or detail == "" else "  -> %r" % (detail,)))


class Half:
    """A file on a full disk. small: the bytes wait for the close, as a small file's do."""
    def __init__(self, f, small):
        self.f, self.small, self.failed = f, small, False

    def write(self, b):
        self.f.write(b[:len(b) // 2])
        self.failed = True
        if not self.small:
            raise OSError(errno.ENOSPC, "No space left on device", self.f.name)
        return len(b)

    def close(self):
        self.f.close()
        if self.failed:
            self.failed = False
            raise OSError(errno.ENOSPC, "No space left on device", self.f.name)

    def flush(self):
        if self.failed:
            self.close()

    def __del__(self):   # (nobody closed it: the error is dropped, as Python does)
        self.f.close()

    def __getattr__(self, name):
        return getattr(self.f, name)

    def __enter__(self):
        return self

    def __exit__(self, kind, *_a):
        if kind is None:
            self.close()
        else:
            self.f.close()


class FullDisk:
    """Files opened for writing whose path `which` takes meet a full disk, after `spare` of them went well."""
    def __init__(self, which=lambda p: True, small=False, spare=0):
        self.which, self.small, self.spare, self.met = which, small, spare, 0

    def __enter__(self):
        self.real = real = builtins.open

        def opened(path, mode="r", *a, **k):
            f = real(path, mode, *a, **k)
            if isinstance(path, str) and ("w" in mode or "+" in mode) and self.which(path.replace("\\", "/")):
                self.met += 1
                if self.met > self.spare:
                    return Half(f, self.small)
            return f
        builtins.open = opened
        return self

    def __exit__(self, *_a):
        builtins.open = self.real


def full(fn, what, **k):
    """fn on a full disk: raised, and the disk really was met."""
    with FullDisk(**k) as d:
        try:
            fn()
            said = ""
        except (OSError, ValueError) as e:
            said = str(e)
    check("No space left" in said and d.met > d.spare, what + ": a full disk is said", (said, d.met))


def read(*p):
    with open(os.path.join(*p), "rb") as f:
        return f.read()


def put(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    return path


def tree(folder):
    return {os.path.relpath(os.path.join(d, n), folder).replace("\\", "/"): read(d, n) for d, _, fs in os.walk(folder) for n in fs}


def is_header(p):
    return p.endswith(".header") or ".header." in p


# ---------------------------------------------------------------- the helpers
def test_helpers():
    """write_whole and write_new"""
    d = os.path.join(TOP, "helpers")
    p = put(os.path.join(d, "a.bin"), b"the good one")
    for small in (False, True):
        full(lambda: saveio.write_whole(p, b"x" * 100), "write_whole over a file, small=%s" % small, small=small)
        full(lambda: saveio.write_whole(os.path.join(d, "new.bin"), b"x" * 100), "write_whole of a new file, small=%s" % small, small=small)
        check(tree(d) == {"a.bin": b"the good one"}, "  the file is as it was and nothing else is there", tree(d))
    full(lambda: saveio.write_new(os.path.join(d, "n.bin"), b"x" * 100), "write_new, the error of the close too", small=True)
    os.remove(os.path.join(d, "n.bin"))
    with FullDisk(small=True):
        open(os.path.join(d, "n.bin"), "wb").write(b"x" * 100)
    check(read(d, "n.bin") == b"x" * 50, "(a file nobody closes: half of it and no error, why write_new is there)")
    os.remove(os.path.join(d, "n.bin"))
    seen, real = [], os.replace
    os.replace = lambda a, b: (seen.append(os.path.basename(a)), real(a, b))[1]
    try:
        saveio.write_whole(p, b"newer")
    finally:
        os.replace = real
    check(len(seen) == 1 and ownfiles.LEFTOVER.search(seen[0]), "a leftover of it (a power cut) counts as none of a chapter's files", seen)
    check(tree(d) == {"a.bin": b"newer"}, "with room: written, nothing beside it")
    os.chmod(p, stat.S_IREAD)
    saveio.write_whole(p, b"newest")
    check(read(p) == b"newest", "over a read-only file too")


# ---------------------------------------------------------------- the installers
def pack(title):
    out = os.path.join(TOP, title + chapterpack.EXT)
    sd = StageDef("stage05_00", "map05_00", 40, chapterpack.text_bank(5), 0, 0, 0, 0, "BGM_1_1", "")
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("manifest.json", json.dumps({"format": chapterpack.FORMAT, "title": title, "package": 5, "stage": "stage05_00",
                                                "map": "map05_00", "preferred_chapter": 40, "uuid": identity.mint()}))
        z.writestr("package.header", bytes(range(1, 9)) + b"\0" * (SIZE - 8))
        z.writestr("package/000info/package05.dat", b"PackageInfo\r\n")
        z.writestr("package/data/stage/stage05_def.dat", sd.serialize())
        for n in ("map05_00.dds", "stage05_00_hit.hit2", "stage05_00_set.dat"):
            z.writestr("package/data/stage/" + n, title.encode() * 20)
    return out


def stays(folders, before, what):
    now = [tree(f) for f in folders]
    check(now == before, "  %s: the installed one and its header are as they were" % what, [sorted(t) for t in now])


def test_chapter():
    """a chapter"""
    c, h = os.path.join(TOP, "c1"), os.path.join(TOP, "h1")
    old, new = pack("Old"), pack("New")
    for small in (False, True):   # (nothing installed yet)
        full(lambda: chapterpack.install(old, c, h, 5, 40), "first install, small=%s" % small, which=is_header, small=small)
        check(not tree(c) and not tree(h), "  nothing is left", (sorted(tree(c)), sorted(tree(h))))
    chapterpack.install(old, c, h, 5, 40)
    check(chapterpack.header_whole(h, "HoDMod_05") and "HoD Mod: Old" in read(h, "HoDMod_05.header")[8:264].decode("utf-16-be"), "installed, its header is whole")
    before = [tree(c), tree(h)]
    for small in (False, True):
        full(lambda: chapterpack.install(new, c, h, 5, 40), "installed again, the header, small=%s" % small, which=is_header, small=small)
        stays((c, h), before, "header")
        full(lambda: chapterpack.install(new, c, h, 5, 40), "installed again, one of its files, small=%s" % small,
             which=lambda p: p.endswith("_def.dat"), small=small)
        stays((c, h), before, "file")
    real = chapterpack.retry   # (the game holds the folder, and the disk is full when the old header goes back)

    def held(fn, *a, **k):
        if fn is os.rename and str(a[0]).endswith("HoDMod_05"):
            raise PermissionError(13, "in use")
        return real(fn, *a, **k)
    chapterpack.retry = held
    try:
        with FullDisk(is_header, spare=1) as d:
            try:
                chapterpack.install(new, c, h, 5, 40)
                said = ""
            except chapterpack.PackError as e:
                said = str(e)
    finally:
        chapterpack.retry = real
    check("the game is using" in said and d.met == 2, "the old header can't go back: the reason of the stop is what is told", (said, d.met))
    check(tree(c) == before[0] and chapterpack.header_whole(h, "HoDMod_05") and len(tree(h)) == 1, "  and the header is a whole one")


def test_others():
    """a music pack, a game mod's package, the titles package, a level editor's header"""
    tpl = put(os.path.join(TOP, "tpl"), b"\0" * SIZE)
    c, h = os.path.join(TOP, "c2"), os.path.join(TOP, "h2")
    spec = {"id": "rod", "title": "Rod", "max_package": 63}
    modpackage.install({"000info/package42.dat": b"PackageInfo\r\n"}, c, h, 42, tpl, "rod", spec)
    before = [tree(c), tree(h)]
    for small in (False, True):
        full(lambda: modpackage.install({"000info/package42.dat": b"PackageInfo\r\n", "x": b"1"}, c, h, 42, tpl, "rod", spec),
             "a game mod's package, small=%s" % small, which=is_header, small=small)
        stays((c, h), before, "mod")
    c, h = os.path.join(TOP, "c3"), os.path.join(TOP, "h3")
    os.makedirs(c)
    titlepack._install_package(c, h, 63, {"a": b"1"}, tpl, {})
    before = [tree(c), tree(h)]
    for small in (False, True):
        full(lambda: titlepack._install_package(c, h, 63, {"a": b"2"}, tpl, {}), "the titles package, small=%s" % small, which=is_header, small=small)
        stays((c, h), before, "titles")
    p = put(os.path.join(TOP, "d", "bgm.dat"), b"good")
    full(lambda: titlepack._write(p, b"new one"), "a definition the titles package changes")
    check(tree(os.path.dirname(p)) == {"bgm.dat": b"good"}, "  it is as it was")


# ---------------------------------------------------------------- the player's files
def test_players():
    """a tileset, kept save data, a creator id"""
    keep = tilesets.ROOT, music.ROOT
    try:
        tilesets.ROOT = os.path.join(TOP, "tilesets")
        os.makedirs(tilesets.path("Mine"))
        tilesets._save_atlas("Mine", Image.new("RGBA", (64, 64), (9, 9, 9, 255)))
        before = tree(tilesets.ROOT)
        full(lambda: tilesets._save_atlas("Mine", Image.new("RGBA", (64, 64), (1, 2, 3, 255))), "a tileset's picture replaced")
        check(before and tree(tilesets.ROOT) == before, "  the picture is as it was")
        music.ROOT = os.path.join(TOP, "music")
        full(music.creator_id, "the creator id")
        check(not tree(music.ROOT), "  no half id is left")
        v = music.creator_id()
        check(len(v) == 5 and music.creator_id() == v, "  and with room there is one")
    finally:
        tilesets.ROOT, music.ROOT = keep
    d = os.path.join(TOP, "save")
    p = put(os.path.join(d, "chunks.bin"), b"what was kept")
    for small in (False, True):
        full(lambda: saveconvert.write_aside(p, b"what comes now", False), "chunks kept beside a save, small=%s" % small, small=small)
        check(tree(d) == {"chunks.bin": b"what was kept"}, "  the ones before are where they were, once", sorted(tree(d)))
    saveconvert.write_aside(p, b"what comes now", False)
    check(read(p) == b"what comes now" and sorted(tree(d).values()) == [b"what comes now", b"what was kept"], "  with room: both are there")


# ---------------------------------------------------------------- what a header says
def test_header():
    """whether a header is whole"""
    h = os.path.join(TOP, "heads")
    good = chapterpack.make_header(b"\0" * SIZE, "HoDMod_07", "HoD Mod: Two\nlines")
    for what, b, want in (("whole", good, True), ("empty", b"", False), ("short", good[:300], False), ("zeros", bytes(SIZE), False), ("too long", good + b"\0", False)):
        put(os.path.join(h, "HoDMod_07.header"), b)
        check(chapterpack.header_whole(h, "HoDMod_07") == want, what)
    check(not chapterpack.header_whole(h, "HoDMod_08"), "missing")
    check(good[0x108:0x108 + 10] == b"HoDMod_07\0" and good[8:264].decode("utf-16-be").rstrip("\0") == "HoD Mod: Two lines", "make_header: the folder and the title")
    long = chapterpack.make_header(b"\0" * SIZE, "HoDMod_07", "x" * 126 + "\U0001F600")
    check(len(long) == SIZE and long[8:264].decode("utf-16-be").rstrip("\0") == "x" * 126, "a title cut in the middle of a character")
    assert musicpack.TITLE_PREFIX


def main():
    global TOP
    TOP = tempfile.mkdtemp(prefix="safe_writes_")
    try:
        for t in (test_helpers, test_chapter, test_others, test_players, test_header):
            print("-- " + t.__doc__)
            try:
                t()
            except Exception:  # noqa: BLE001
                check(False, t.__name__, traceback.format_exc()[-900:])
    finally:
        shutil.rmtree(TOP, ignore_errors=True)
    bad = RESULTS.count(False)
    print("%d checks, %d failed" % (len(RESULTS), bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
