"""Offline checks for pc_make.py: made-up packages and a made-up translator and compiler, in %TEMP%. The real ones: recompfork/test_phone_code.py's kind.
  py -3 -I tools/modloader/test_pc_make.py"""
import hashlib
import json
import os
import shutil
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), HERE]
from modloader import pc_make as M   # noqa: E402
from modloader import gamesettings   # noqa: E402
from hodlib import gamepackages as G, newnames   # noqa: E402
from hodlib.test_gamepackages import package   # noqa: E402
from modloader import forkinstall   # noqa: E402

pc_code = M.pc_code

FAILS, RUNS, SAID = [], [], []   # (SAID: what the real compiler and linker would be told)


def check(ok, what):
    print("%s  %s" % ("ok  " if ok else "FAIL", what), flush=True)
    if not ok:
        FAILS.append(what)


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def read(*parts):
    with open(os.path.join(*parts), "rb") as f:
        return f.read()


def names(folder):
    return sorted(os.path.relpath(os.path.join(d, n), folder).replace(os.sep, "/") for d, _, f in os.walk(folder) for n in f)


def refused(call, *a, **k):
    try:
        call(*a, **k)
    except M.MakeError as e:
        return str(e)
    return None


class Code(pc_code.Code):
    """Translates and compiles nothing; a library holds what it would be made from."""
    fail = None
    def _translate(self, modules):
        RUNS.append(len(modules) + 1)

    def _compile(self, folders, update):
        if self.fail:
            raise self.fail
        os.makedirs(self.objects, exist_ok=True)
        for f, _ in folders:
            write(os.path.join(self.objects, f + ".o"), b"o")
            SAID.append(self.command(f, [], "a.cpp", ["-c"], os.path.join(self.objects, "x")))
        return {f: [os.path.join(self.objects, f + ".o")] for f, _ in folders}, None

    def _link(self, modules, objects, to):
        self._all = lambda tasks, *a: SAID.extend(t[1] for t in tasks)
        super()._link(modules, objects, to)   # (the real words, nothing started)
        for one, path in [(self.recipe["main"], os.path.join(self.assets, "default.xex"))] + modules:
            write(os.path.join(to, one["library"]), self.recipe["stamp"].encode() + hashlib.sha256(read(path)).digest())


def kit(folder, version, when):
    exe = b"MZ" + version.encode()
    write(os.path.join(folder, "program", M.forkinstall.EXE), exe)
    write(os.path.join(folder, "program", "rexkernel.dll"), b"sdk" + version.encode())
    write(os.path.join(folder, "program", "shader_seed", "a.bin"), b"seed")
    write(os.path.join(folder, "program", "openhod.json"), json.dumps(
        {"hodfork": 1, "version": version, "commit": version, "commit_time": when, "platform": "windows-x64", "mod_host_api": 2,
         "exe_sha256": hashlib.sha256(exe).hexdigest()}).encode())
    write(os.path.join(folder, "recipe.json"), json.dumps({
        "stamp": version, "space": 1 << 20, "module_flags": [], "compile": ["-I{kit}/headers"], "link": ["/dll"],
        "main": {"folder": "default", "library": "openhod_game.dll", "link": ["{kit}/link/a.lib"], "ours": []}, "modules": [
            {"folder": "dll_soma", "library": "harmonyrecomp_soma.dll", "link": [], "ours": [], "dlc": None, "path": "data/player_dll/soma.dll", "file": "assets/data/player_dll/soma.dll"},
            {"folder": "dll_julius", "library": "harmonyrecomp_julius.dll", "link": [], "ours": ["o.obj"], "dlc": 11, "path": "data/player/julius.dll", "file": "assets/dlc/julius.dll"}]}).encode())
    write(os.path.join(folder, M.LIST), json.dumps({n: [len(read(folder, n)), hashlib.sha256(read(folder, n)).hexdigest()] for n in names(folder) if n not in (M.LIST, "seen.json", "program/old.dll")}).encode())
    return folder


def main(tmp):
    program, patch = b"XEX2" + os.urandom(9000), b"XEXP" + os.urandom(500)
    G.PROGRAM = {G.GAME: ("default.xex", hashlib.sha256(program).hexdigest()), G.UPDATE: ("default.xexp", hashlib.sha256(patch).hexdigest())}
    game = package({"default.xex": program, "data/stage/s.bin": b"stage" * 3000, "data/player_dll/soma.dll": b"soma"}, 0xD0000)
    update = package({"default.xexp": patch, "data/stage/t.bin": b"new"}, 0xB0000)
    dlc = package({"000info/package11.dat": b"11", "data/player/julius.dll": b"dll" * 3000, "data/big.bin": b"big" * 9000}, 2, label="Julius pack")
    G.officialdlc.BY_ROOT[dlc[0x381:0x395].hex()] = types.SimpleNamespace(name="julius")   # (an official one)
    pc_code.Code = Code
    mine = os.path.join(tmp, "my files")
    write(os.path.join(mine, "a", "game file"), game)
    write(os.path.join(mine, "readme.txt"), b"not a package")
    home, dest = os.path.join(tmp, "home"), os.path.join(mine, "OpenHoD")   # (a copy may go beside the packages)
    stop, runs = [False], [False]
    kits = {v: kit(os.path.join(tmp, "kit" + v), v, t) for v, t in (("1.0", 100), ("1.1", 200))}

    def maker(v="1.0"):
        return M.Maker(home, kits[v], stop=lambda: stop[0], running=lambda: runs[0])

    a = maker().look(mine, dest)
    check(not a["ready"] and "Title update 2: MISSING" in " ".join(a["lines"]), "without the title update: %s" % a["text"])
    check("missing" in (refused(maker().make, mine, dest) or ""), "and nothing begins")
    write(os.path.join(mine, "b", "tu"), update)
    before = {n: read(mine, n) for n in names(mine)}
    a = maker().look(mine, dest)
    check(a["ready"] and "MB needed" in " ".join(a["lines"]) and not os.path.exists(dest), "ready: %s" % " | ".join(a["lines"]))
    check("unzip its download over it again" in (refused(M.Maker(home, None).look, mine, dest) or ""), "without the compiler it is said")
    check("HoD Tools" in (refused(maker().make, mine, os.path.join(home, "x")) or ""), "not into the tools' own folder")
    usage = M.shutil.disk_usage
    M.shutil.disk_usage = lambda p: usage(p)._replace(free=100 << 20)
    a = maker().look(mine, dest)
    check(not a["ready"] and "too little" in " ".join(a["lines"]) and "enough space" in (refused(maker().make, mine, dest) or ""), "too little space: %s" % a["text"])
    M.shutil.disk_usage = usage

    Code.fail = pc_code.CodeError("it broke", "words")
    check(refused(maker().make, mine, dest, save_location="install") == "it broke" and not os.path.exists(dest), "a failed compiler leaves no copy")
    Code.fail = None
    runs[0] = True
    check("Close the game" in (refused(maker().make, mine, dest, save_location="install") or "") and not os.path.exists(dest), "a running game: the last step waits")
    runs[0], count = False, len(RUNS)
    old = os.path.join(tmp, "Old", "user")
    write(os.path.join(old, "B13EBABEBABEBABE", "58410A7A", "save"), b"mine")
    said = refused(maker().make, mine, os.path.join(old, "OpenHoD"), save_location="install", old_saves=old)
    check(said and "outside it" in said and len(RUNS) == count, "a new folder inside the saves it copies is refused before the work: %s" % said)
    os.makedirs(dest + M.MAKING)   # (left by a PC that went off)
    done = maker().make(mine, dest, save_location="install", old_saves=old)
    check(names(os.path.join(dest, "user")) == names(old), "the saves chosen are in the new copy")
    check("saves copied to " + os.path.join(dest, "user") in done["notes"] and M.MAKING not in " ".join(done["notes"]), "its note names their place: %s" % done["notes"])
    shutil.rmtree(os.path.join(dest, "user"))
    check(len(RUNS) == count and done["exe"] == os.path.join(dest, M.forkinstall.EXE), "going on makes nothing twice: %s" % done["text"])
    clang, lld = [next((w for w in SAID if n in w[0]), []) for n in ("clang.exe", "lld-link.exe")]
    check("-I%s/headers" % kits["1.0"] in clang and len(lld) == 2 and lld[1].startswith("@"), "the compiler and the linker get their words")
    there = names(dest)
    check({"openhod_game.dll", "harmonyrecomp_soma.dll", "assets/default.xexp", "assets/data/stage/s.bin", "assets/data/stage/t.bin", "shader_seed/a.bin",
           "openhod-files.json"} <= set(there) and "assets/" + G.STATE not in there and "harmonyrecomp_julius.dll" not in there, "the copy is whole")
    check(not forkinstall._missing(dest, forkinstall.read_stamp(dest), dest), "and its own list says so")
    check(not os.path.exists(dest + M.MAKING) and not os.path.exists(os.path.join(home, "build")), "nothing is left beside it")
    check({n: read(mine, n) for n in before} == before, "the player's files are as they were")
    check([n for n in names(os.path.join(home, "assets")) if n.startswith("data/")] == ["data/player_dll/soma.dll"], "only the code's files stay with the tools")
    exe = done["exe"]
    a = maker().look(mine, exe=exe)
    check(not a["ready"] and a["text"] == "OpenHoD is up to date.", a["text"])
    check(maker().look(None, exe=exe)["text"] == "OpenHoD is up to date.", "also without the packages")

    write(os.path.join(dest, "user", "save.bin"), b"my save")
    toml = read(dest, "OpenHoD.toml")
    write(os.path.join(mine, "julius"), dlc)
    a = maker().look(mine, exe=exe)
    check(a["ready"] and a["text"] == "New: Julius.", a["text"])
    maker().make(mine, exe=exe)
    check(os.path.isfile(os.path.join(dest, "harmonyrecomp_julius.dll")) and read(dest, "dlc", "julius") == dlc, "new DLC: its code and its package are in the copy")
    placed = os.path.join(dest, "user", G.CONTENT)
    own = [n for n in names(os.path.join(placed, "00000002")) if n.endswith("data/big.bin")]
    check(len(own) == 1 and read(placed, "00000002", own[0]) == b"big" * 9000 and os.path.isfile(os.path.join(placed, "Headers", "00000002", own[0].split("/")[0] + ".header"))
          and not os.path.exists(os.path.join(dest, "user", ".openhod-dlc")), "the DLC is unpacked before the game ever ran: %s" % own)
    found = M.gamepaths.content_candidates(exe)[0]
    check(found["valid"] and os.path.samefile(found["path"], os.path.join(dest, "user")), "the tools find it there: %s" % found["path"])
    check(not any("big.bin" in n for n in names(home)), "of the DLC too only the code's files stay")

    when = {n: os.stat(os.path.join(placed, n)).st_mtime_ns for n in names(placed)}
    check(forkinstall.place_dlc(exe) == "" and {n: os.stat(os.path.join(placed, n)).st_mtime_ns for n in names(placed)} == when, "DLC that is in place is left alone")
    shutil.rmtree(os.path.join(placed, "00000002"))
    write(os.path.join(placed, "00000002"), b"in the way")
    said = forkinstall.place_dlc(exe)
    check("start OpenHoD once" in said and read(dest, "user", "save.bin") == b"my save", "when it can't be unpacked: %s" % said)
    os.remove(os.path.join(placed, "00000002"))
    write(os.path.join(dest, "dlc", "MyMod.bin"), package({"000info/package12.dat": b"12", "data/m.bin": b"mod"}, 2, label="A mod"))
    check(forkinstall.place_dlc(exe) == "" and os.listdir(os.path.join(placed, "00000002")) == ["julius"], "a package that is no official DLC is left to the game")
    os.remove(os.path.join(dest, "dlc", "MyMod.bin"))
    usage = M.shutil.disk_usage
    M.shutil.disk_usage = lambda p: usage(p)._replace(free=1 << 20)
    check(forkinstall.place_dlc(exe) == "", "a full drive says nothing when all of it is there")
    M.shutil.disk_usage = usage
    check(forkinstall.place_dlc(exe) == "" and names(os.path.join(placed, "00000002")), "and once the way is free it is")

    docs, user_folder, named = os.path.join(tmp, "docs"), M.gamepaths.user_folder, read(dest, "OpenHoD.toml")
    write(os.path.join(docs, "harmonyrecomp", "B13EBABEBABEBABE", "58410A7A", "00000001", "x"), b"the older game's save")
    write(os.path.join(docs, "OpenHoD Saves", "download.zip"), b"zip")
    M.gamepaths.user_folder = lambda: docs
    gamesettings.write(exe, {"harmony.save_location": "documents"})
    said = forkinstall.place_dlc(exe)
    check("copied to their new folder first" in said and names(os.path.join(docs, "harmonyrecomp")) == ["B13EBABEBABEBABE/58410A7A/00000001/x"],
          "saves that can't be taken over yet: the DLC never goes into the older game's folder: %s" % said)
    os.remove(os.path.join(docs, "OpenHoD Saves", "download.zip"))
    newnames.take_over(exe)
    check(forkinstall.place_dlc(exe) == "" and os.path.isdir(os.path.join(docs, "OpenHoD Saves", G.CONTENT)) and
          names(os.path.join(docs, "harmonyrecomp")) == ["B13EBABEBABEBABE/58410A7A/00000001/x"], "once they are over it goes beside them")
    M.gamepaths.user_folder = user_folder
    write(os.path.join(dest, "OpenHoD.toml"), named)

    a = maker("1.1").look(None, exe=exe)
    check(a["ready"], "a new version, without the packages: %s" % a["text"])
    stop[0] = True
    try:
        maker("1.1").make(None, exe=exe)
        check(False, "it can be stopped")
    except M.Stopped:
        check(read(dest, M.forkinstall.EXE) == b"MZ1.0", "stopped: the old version is untouched")
    stop[0] = False
    done = maker("1.1").make(None, exe=exe)
    check(read(dest, M.forkinstall.EXE) == b"MZ1.1" and read(dest, "openhod_game.dll").startswith(b"1.1") and read(dest, "harmonyrecomp_julius.dll").startswith(b"1.1"),
          "updated: %s" % done["text"])
    check(read(dest, "user", "save.bin") == b"my save" and read(dest, "OpenHoD.toml") == toml, "save and settings are as they were")
    count = len(RUNS)
    check("newer than" in (refused(maker("1.0").make, None, exe=exe) or "") and "newer than" in (refused(maker("1.0").look, None, exe=exe) or "") and len(RUNS) == count,
          "an older version is refused before any work")
    forkinstall.rollback(exe)
    check(read(dest, M.forkinstall.EXE) == b"MZ1.0" and read(dest, "openhod_game.dll").startswith(b"1.0"), "Roll back brings the old program and its parts back")

    second = os.path.join(tmp, "second")
    a = maker("1.1").look(None, second)
    check(not a["ready"] and "needed again" in a["text"], a["text"])
    maker("1.1").make(mine, second, save_location="install")
    check(read(second, "assets", "data", "stage", "s.bin") == b"stage" * 3000, "a second copy, with the packages")
    write(os.path.join(second, "dlc", "julius"), dlc)
    size = maker("1.1").size()
    check(size > 0 and maker("1.1").remove() == size and not os.path.exists(home) and os.path.isfile(os.path.join(kits["1.1"], "recipe.json")) and maker("1.1").size() == 0,
          "the kept parts can be deleted, the compiler stays: %d bytes" % size)
    check(os.path.isfile(os.path.join(second, "openhod_game.dll")), "the copies stay")
    # the parts removed, then an update from a folder without the DLC
    os.remove(os.path.join(mine, "julius"))
    write(os.path.join(kits["1.1"], "program", "old.dll"), b"of 1.1 only")
    listed = read(kits["1.1"], M.LIST)
    kit(kits["1.1"], "1.2", 300)   # (HoD Tools' update: unzipped over the old one)
    shutil.copytree(kits["1.1"], kits["1.0"] + "x")
    write(os.path.join(kits["1.1"], M.LIST), listed)
    of = dict(folder=mine, exe=os.path.join(second, M.forkinstall.EXE))
    said = refused(maker("1.1").make, **of) or ""
    check("another version" in said and "unzip its download over it again" in said, "an update that was unzipped only in part is refused: %s" % said)
    kits["1.2"] = kits["1.0"] + "x"
    os.remove(os.path.join(kits["1.2"], "program", "rexkernel.dll"))
    check("rexkernel.dll is missing" in (refused(maker("1.2").look, **of) or ""), "so is one with a file gone")
    write(os.path.join(kits["1.2"], "program", "rexkernel.dll"), b"sdk1.X")
    check(refused(maker("1.2").look, **of) is None and "rexkernel.dll is damaged" in (refused(maker("1.2").make, **of) or ""), "and one with a changed file, before any work")
    kit(kits["1.1"], "1.2", 300)
    write(os.path.join(kits["1.1"], "seen.json"), b"{}")
    check(maker("1.1").make(mine, exe=os.path.join(second, M.forkinstall.EXE)) and read(second, "harmonyrecomp_julius.dll").startswith(b"1.2"),
          "a copy's own DLC packages count for its update")
    check(not os.path.exists(os.path.join(second, "old.dll")) and not os.path.exists(os.path.join(kits["1.1"], "program", "old.dll")) and
          os.path.isfile(os.path.join(kits["1.1"], "seen.json")), "what only an older version had doesn't come along")
    check(M.find_kit(tmp) is None,
          "a package without the kit has none")
    os.rename(kits["1.2"], os.path.join(tmp, "openhod_kit"))
    check(M.find_kit(tmp) == os.path.join(tmp, "openhod_kit"), "and one with it is found beside the tools")
    shutil.rmtree(home)
    os.remove(os.path.join(second, "dlc", "julius"))
    os.remove(os.path.join(dest, "dlc", "julius"))   # (that copy lies in the picked folder: its packages are found too)
    kit(kits["1.1"], "1.3", 400)
    here = os.path.join(M.gamesettings.effective_save_folder(os.path.join(second, M.forkinstall.EXE)), G.CONTENT, "00000002", "J")
    write(os.path.join(here, "data", "player", "julius.dll"), b"dll")
    said = refused(maker("1.1").make, mine, exe=os.path.join(second, M.forkinstall.EXE))
    check(said and "Julius" in said and os.path.isfile(os.path.join(second, "harmonyrecomp_julius.dll")), "an update never takes a DLC's code away: %s" % said)
    shutil.rmtree(os.path.dirname(here))   # (the one unpacked by the update before, too)
    check(maker("1.1").make(mine, exe=os.path.join(second, M.forkinstall.EXE)), "code of a DLC the player never had, from a finished build, stops no update")
    shutil.rmtree(home)
    # the last step fails
    put = forkinstall._put

    def broken(src, to):
        raise PermissionError(13, "held", to)
    write(os.path.join(mine, "julius"), dlc)
    forkinstall._put, third = broken, os.path.join(tmp, "third")
    said = refused(maker("1.1").make, mine, third, save_location="install")
    forkinstall._put = put
    check(said and "another program" in said and not os.path.exists(third), "a DLC package that can't be copied leaves no half copy")
    maker("1.1").make(mine, third, save_location="install")
    check(read(third, "dlc", "julius") == dlc, "and going on makes the whole one")
    shutil.rmtree(third)
    shutil.rmtree(home)
    bad = bytearray(dlc)
    bad[-5000] ^= 1
    write(os.path.join(mine, "julius"), bytes(bad))
    said = refused(maker().make, mine, os.path.join(tmp, "third"))
    check(said and "damaged" in said and not os.path.exists(os.path.join(tmp, "third")), "damaged DLC: %s" % said)


if __name__ == "__main__":
    folder = tempfile.mkdtemp(prefix="pc_make_")
    try:
        main(folder)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    print("\n%d failed" % len(FAILS))
    sys.exit(bool(FAILS))
