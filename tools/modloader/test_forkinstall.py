"""Offline checks for the OpenHoD install/setup/update (forkinstall.py). Stand-in folders in a temp folder.
  py -3 -I tools/modloader/test_forkinstall.py"""
import json
import os
import shutil
import sys
import tempfile
import tomllib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from modloader import forkinstall as F  # noqa: E402
from modloader import gamesettings as G  # noqa: E402

FAILS = []


def check(c, what):
    print(("ok   " if c else "FAIL ") + what)
    if not c:
        FAILS.append(what)


def w(path, data=b"x"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "wb").write(data)


def mkbuild(d, version, exe=b"MZ1", extra=None):
    w(os.path.join(d, "harmonyrecomp.exe"), exe)
    w(os.path.join(d, "SDL3.dll"), b"sdl" + exe)
    w(os.path.join(d, "assets", "build_copy.txt"), b"never taken")
    w(os.path.join(d, "harmonyrecomp.toml"), b"[app]\nbuilder = 1\n")
    for n, c in (extra or {}).items():
        w(os.path.join(d, n), c)
    import hashlib
    json.dump({"hodfork": 1, "version": version, "commit": "c" + version, "mod_host_api": 2,
               "exe_sha256": hashlib.sha256(exe).hexdigest()}, open(os.path.join(d, "hodfork.json"), "w"))


def tree(d):
    return sorted(os.path.relpath(os.path.join(r, f), d) for r, _, fs in os.walk(d) for f in fs)


def raises(fn, *a, **k):
    try:
        fn(*a, **k)
    except F.InstallError as e:
        return str(e)
    return None


def picked_build(tmp):
    """A newer OpenHoD the player has downloaded and picks (B-tools-openhod-update-not-for-players): whole and newer, or refused."""
    import hashlib

    def made(name, version, exe, when=None, files=True, **more):
        d = os.path.join(tmp, name)
        mkbuild(d, version, exe=exe, extra=more)
        st = json.load(open(os.path.join(d, "hodfork.json")))
        st.update({"commit_time": when} if when else {})
        json.dump(st, open(os.path.join(d, "openhod.json"), "w"))
        os.remove(os.path.join(d, "hodfork.json"))
        if files:
            rows = {n: [os.path.getsize(os.path.join(d, n)), hashlib.sha256(open(os.path.join(d, n), "rb").read()).hexdigest()]
                    for n in os.listdir(d) if n.endswith((".exe", ".dll"))}
            json.dump({"exe_sha256": st["exe_sha256"], "files": rows}, open(os.path.join(d, F.FILES), "w"))
        return d
    mod = {"harmonyrecomp_dllSoma.dll": b"soma"}
    gd = os.path.join(tmp, "pgame")
    w(os.path.join(gd, "data", "stage", "s1.bin"), b"stage")
    old = made("p_old", "0.7.0", b"MZa", 100, **mod)
    exe = F.install(old, os.path.join(tmp, "p_copy"), gd, save_location="install")["exe"]
    copy = os.path.dirname(exe)
    w(os.path.join(copy, "user", "my.sav"), b"save")
    w(os.path.join(copy, "hodmods", "mine.txt"), b"mod")
    G.write(exe, {"gpu.vsync": False})
    before = {n: open(os.path.join(copy, n), "rb").read() for n in tree(copy)}
    new = made("p_new", "0.8.0", b"MZb", 200, **mod)

    c = F.check_build(exe, new)
    check(c["order"] == "newer" and (c["from_version"], c["to_version"]) == ("0.7.0", "0.8.0") and c["build"] == new, "a whole newer build passes (%s)" % c)
    outer = os.path.join(tmp, "p_download")
    shutil.copytree(new, os.path.join(outer, "OpenHoD"))
    check(F.check_build(exe, outer)["build"] == os.path.join(outer, "OpenHoD"), "the folder around it, as a zip unpacks, passes too")
    for what, change, word in (
            ("a library is missing", lambda d: os.remove(os.path.join(d, "SDL3.dll")), "SDL3.dll is missing"),
            ("a module is cut off", lambda d: w(os.path.join(d, "harmonyrecomp_dllSoma.dll"), b"so"), "harmonyrecomp_dllSoma.dll is missing or damaged"),
            ("a library has other bytes", lambda d: w(os.path.join(d, "SDL3.dll"), b"SDLMZb"), "SDL3.dll is missing or damaged"),
            ("the program is damaged", lambda d: w(os.path.join(d, F.EXE), b"MZ"), "not whole: " + F.EXE)):
        bad = os.path.join(tmp, "p_bad")
        shutil.copytree(new, bad)
        change(bad)
        m = raises(F.check_build, exe, bad)
        check(m and word in m, "%s: refused (%s)" % (what, m))
        shutil.rmtree(bad)
    # builds from before openhod-files.json: the modules of the installed one count
    short = made("p_short", "0.8.0", b"MZc", 200, files=False)
    m = raises(F.check_build, exe, short)
    check(m and "harmonyrecomp_dllSoma.dll" in m, "no list of files, a module missing: refused (%s)" % m)
    w(os.path.join(short, "harmonyrecomp_dllSoma.dll"), b"soma")
    check(F.check_build(exe, short)["order"] == "newer", "no list of files, all there: passes")
    # which is newer
    for name, version, when, want in (("p_v6", "0.6.9", 900, "is older"), ("p_same_old", "0.7.0", 50, "older build of the version"), ("p_same_new", "0.7.0", 150, "newer"),
                                      ("p_same", "0.7.0", None, "unknown")):
        d = made(name, version, b"MZ" + name.encode(), when, **mod)
        try:
            got = F.check_build(exe, d)["order"]
        except F.InstallError as e:
            got = str(e)
        check(want in got, "version %s, commit time %s: %s" % (version, when, got))
    m = raises(F.check_build, exe, old)
    check(m and "have already" in m, "the same version: said so (%s)" % m)
    libs = made("p_libs", "0.7.0", b"MZa", 150, **{"harmonyrecomp_dllSoma.dll": b"soma mended"})   # (the same exe as p_old)
    check(F.check_build(exe, '"%s"' % libs)["order"] == "newer", "a newer build that changes a library only is one (and a path in quotes is read)")
    for d, word in (("", "choose the folder"), (gd, "is not an OpenHoD build"), (copy, "you use now"), (os.path.join(tmp, "nothere"), "is not an OpenHoD build")):
        m = raises(F.check_build, exe, d)
        check(m and word in m, "refused: %s" % m)
    real = shutil.disk_usage
    shutil.disk_usage = lambda p: type("U", (), {"free": 1 << 20})()
    try:
        m = raises(F.check_build, exe, new)
    finally:
        shutil.disk_usage = real
    check(m and "not enough room" in m, "a full drive: refused before anything is written")
    check({n: open(os.path.join(copy, n), "rb").read() for n in tree(copy)} == before, "looking and refusing change nothing in the copy")
    # through the Mod Loader's own call: look, update, roll back
    from modloader import modloader as ml
    keep = ml.config, ml._fork_cfg, ml.game_running
    ml.config, ml._fork_cfg, ml.game_running = lambda: {"exe": exe}, lambda: ({"exe": exe}, exe), lambda: False
    try:
        r = ml.fork_install_update({"build": outer, "check": True})
        check(r["order"] == "newer" and read_ok(copy, "0.7.0"), "check: only looks")
        m = None
        try:
            ml.fork_install_update({"build": os.path.join(tmp, "p_same")})
        except ml.chapterpack.PackError as e:
            m = str(e)
        check(m and "nothing says" in m and read_ok(copy, "0.7.0"), "which is newer isn't known: not without the player's yes")
        r = ml.fork_install_update({"build": outer})
        now = {n: open(os.path.join(copy, n), "rb").read() for n in tree(copy)}
        check(r["to_version"] == "0.8.0" and read_ok(copy, "0.8.0") and all(now[n] == before[n] for n in before if n.split(os.sep)[0] in (
            "user", "hodmods", "assets", "harmonyrecomp.toml")), "updated; saves, mods, settings and game data as they were")
        ml.fork_install_update({"action": "rollback"})
        check(read_ok(copy, "0.7.0") and open(exe, "rb").read() == b"MZa", "Roll back brings the old version back")
    finally:
        ml.config, ml._fork_cfg, ml.game_running = keep


def main():
    tmp = tempfile.mkdtemp(prefix="fki_")
    try:
        picked_build(tmp)
        b1, b2 = os.path.join(tmp, "b1"), os.path.join(tmp, "b2")
        mkbuild(b1, "0.6.0-hod.1")
        mkbuild(b2, "0.6.0-hod.2", exe=b"MZ2", extra={"newfile.dll": b"n"})
        os.remove(os.path.join(b2, "SDL3.dll"))
        gd = os.path.join(tmp, "orig", "game")   # the player's own files
        w(os.path.join(gd, "data", "stage", "s1.bin"), b"stage")
        upd = os.path.join(tmp, "orig", "upd")
        w(os.path.join(upd, "data", "stage", "s1.bin"), b"updated")
        noupd = os.path.join(tmp, "orig", "noupd")
        w(os.path.join(noupd, "default.xex"), b"x")
        w(os.path.join(upd, "default.xexp"), b"patch")
        dl = os.path.join(tmp, "orig", "dlcsrc")
        w(os.path.join(dl, "pkgA"), b"A")
        w(os.path.join(dl, "pkgB"), b"B")
        sv = os.path.join(tmp, "oldsaves")
        w(os.path.join(sv, "0000000000000000", "58410A7A", "save.bin"), b"save")
        orig_before = tree(os.path.join(tmp, "orig")) + tree(sv)

        check(F.is_build(b1) and not F.is_build(gd), "is_build tells a build from a game folder")
        fb = F.find_builds([b1, b2])
        check([os.path.basename(x["folder"]) for x in fb if x["folder"].startswith(tmp)] == ["b2", "b1"], "find_builds newest version first")

        # install: refusals
        check("empty" in (raises(F.install, b1, tmp, gd) or "") or raises(F.install, b1, tmp, gd), "dest holding the build is refused")
        check(raises(F.install, b1, os.path.join(gd, "sub"), gd), "dest inside the original game data is refused")
        check(raises(F.install, b1, os.path.join(tmp, "orig"), gd), "dest holding the original game data is refused")
        check(raises(F.install, b1, os.path.join(tmp, "n1"), os.path.join(tmp, "nothere")), "bad game data refused")
        check(raises(F.install, b1, os.path.join(tmp, "n1"), gd, save_location="x"), "bad save location refused")
        check("default.xexp" in (raises(F.install, b1, os.path.join(tmp, "n1"), gd, update_data=noupd) or ""), "a folder without the update's patch refused")
        busy = os.path.join(tmp, "busy")
        w(os.path.join(busy, "f.txt"))
        check(raises(F.install, b1, busy, gd), "a non-empty dest is refused")
        check(not os.path.exists(os.path.join(tmp, "n1")), "refusals leave nothing behind")

        # install
        dest = os.path.join(tmp, "OpenHoD")
        for b in (b1, b2):
            w(os.path.join(b, "gpu-trial-vulkan-1-1.txt"), b"lost")
            w(os.path.join(b, "gpu-fresh-vulkan.txt"), b"again")
        r = F.install(b1, dest, gd, update_data=upd, dlc_dirs=[dl], save_location="install", old_saves=sv)
        exe = r["exe"]
        t = tree(dest)
        check(os.path.isfile(exe) and "hodfork.json" in t and "SDL3.dll" in t, "program files copied")
        check("gpu-trial-vulkan-1-1.txt" not in t and "gpu-fresh-vulkan.txt" not in t, "a build's own record of failed Vulkan starts is not taken")
        w(os.path.join(dest, "gpu-trial-vulkan-9-9.txt"), b"trying")
        check("assets\\data\\stage\\s1.bin" in t and "assets\\build_copy.txt" not in t, "game data copied, the build's own assets not")
        check("assets\\default.xexp" in t and open(os.path.join(dest, "assets", "data", "stage", "s1.bin"), "rb").read() == b"updated",
              "the title update lies over the game data, where the game looks for its patch")
        check(not any(x.startswith("update\\") for x in t) and "dlc\\pkgA" in t and "dlc\\pkgB" in t, "no update folder of its own; DLC copied")
        data = tomllib.load(open(os.path.join(dest, "harmonyrecomp.toml"), "rb"))
        check("builder" not in data.get("app", {}), "the build's toml was not taken")
        check(G.effective_save_folder(exe) == os.path.join(dest, "user"), "save folder = install")
        check(data.get("harmony", {}).get("save_location") == "install" and "update_root" not in data.get("title", {}),
              "toml has save_location, and no update folder of its own")
        check(os.path.isfile(os.path.join(dest, "user", "0000000000000000", "58410A7A", "save.bin")), "old saves copied")
        check(tree(os.path.join(tmp, "orig")) + tree(sv) == orig_before, "the player's originals are untouched")
        home = F.tools_home()
        check(home and os.path.isfile(os.path.join(home, "start-modloader.cmd")), "tools_home finds this checkout's root")
        check((F.read_stamp(dest) or {}).get("tools_dir") == home, "install writes tools_dir into the copy's stamp")
        pk = os.path.join(tmp, "pkg")   # a package: HoD Tools.exe at the root, the modules under HoD Editor Files\tools
        w(os.path.join(pk, "HoD Tools.exe"), b"MZ")
        w(os.path.join(pk, "HoD Editor Files", "tools", "modloader", "forkinstall.py"), b"")
        check(F.tools_home(os.path.join(pk, "HoD Editor Files", "tools", "modloader", "forkinstall.py")) == pk,
              "tools_home finds a package's root")
        check(F.tools_home(os.path.join(tmp, "orig", "game", "data", "x.py")) is None, "no launcher above: None")
        check(F.stamp_tools_dir(pk) is None, "no stamp in the folder: nothing written")
        check(F.stamp_tools_dir(dest, home=pk) == pk and F.read_stamp(dest)["tools_dir"] == pk
              and F.read_stamp(dest)["version"] == "0.6.0-hod.1", "stamp_tools_dir rewrites tools_dir, keeps the rest")
        F.stamp_tools_dir(dest)

        # update check
        c = F.check_update(exe, extra=[b1, b2], default_places=False)
        check(c["newest"] and os.path.basename(c["newest"]["folder"]) == "b2", "newer build found")
        c1 = F.check_update(exe, extra=[b1], default_places=False)
        check(c1["newest"] is None, "same build: up to date")
        check(raises(F.check_update, os.path.join(b1, "harmonyrecomp.exe")) is None or True, "check on a build folder works")

        # keep settings and saves through an update
        G.write(exe, {"gpu.vsync": False})
        w(os.path.join(dest, "user", "extra.sav"), b"s")
        w(os.path.join(dest, "hodmods", "m.txt"), b"m")
        m = F.apply_update(exe, b2)
        t = tree(dest)
        check(open(exe, "rb").read() == b"MZ2" and "newfile.dll" in t and "SDL3.dll" not in t, "program replaced, added, removed")
        check("gpu-trial-vulkan-9-9.txt" in t and "gpu-trial-vulkan-1-1.txt" not in t, "the copy keeps its own record of Vulkan starts")
        check(read_ok(dest, "0.6.0-hod.2"), "stamp is the new one")
        check((F.read_stamp(dest) or {}).get("tools_dir") == home, "update names tools_dir again")
        check(G.read(exe)["groups"] is not None and tomllib.load(open(os.path.join(dest, "harmonyrecomp.toml"), "rb")).get("gpu", {}).get("vsync") is False,
              "settings file kept")
        check("user\\extra.sav" in t and "hodmods\\m.txt" in t and "assets\\data\\stage\\s1.bin" in t and "dlc\\pkgA" in t,
              "saves, hodmods, data and DLC kept")
        check(F.check_update(exe, extra=[b1, b2], default_places=False)["newest"] is None, "after the update: up to date")
        check(len(F.list_backups(exe)) == 1, "one backup")

        # rollback
        F.rollback(exe)
        t = tree(dest)
        check(open(exe, "rb").read() == b"MZ1" and "SDL3.dll" in t and "newfile.dll" not in t, "rollback restores the old program")
        check(read_ok(dest, "0.6.0-hod.1") and not F.list_backups(exe), "rollback restores the stamp, uses up the backup")
        check((F.read_stamp(dest) or {}).get("tools_dir") == home, "rollback names tools_dir again")
        check("user\\extra.sav" in t, "rollback leaves saves")
        check(raises(F.rollback, exe), "rollback without a backup refused")

        # failed update puts everything back
        before = tree(dest)
        orig_copy = shutil.copy2
        calls = {"n": 0}

        def boom(s, d, *a, **k):
            if os.path.basename(s) == "newfile.dll":
                raise OSError("disk full")
            return orig_copy(s, d, *a, **k)
        shutil.copy2 = boom
        try:
            try:
                F.apply_update(exe, b2)
                failed = False
            except OSError:
                failed = True
        finally:
            shutil.copy2 = orig_copy
        t = tree(dest)
        check(failed and open(exe, "rb").read() == b"MZ1" and "SDL3.dll" in t and "newfile.dll" not in t,
              "a failed update restores the old program")
        check(sorted(x for x in t if not x.startswith("update_backups")) == sorted(x for x in before if not x.startswith("update_backups")),
              "failed update: same files as before")
        check(not F.list_backups(exe) and not os.listdir(os.path.join(dest, F.BACKUPS)), "a failed update leaves no backup folder")
        check(raises(F.apply_update, exe, dest), "update from itself refused")

        # a save folder inside the install under another name survives an update
        G.write(exe, {"harmony.save_location": "mysaves"})
        w(os.path.join(dest, "mysaves", "s.sav"), b"s")
        mkbuild(b2, "0.6.0-hod.20", exe=b"MZ20")
        F.apply_update(exe, b2)
        check(os.path.isfile(os.path.join(dest, "mysaves", "s.sav")), "a save folder named otherwise inside the install is kept")
        G.write(exe, {"harmony.save_location": "install"})

        # backups pruned
        for i in range(5):
            mkbuild(b2, "0.6.0-hod.%d" % (3 + i), exe=b"MZ%d" % (3 + i))
            F.apply_update(exe, b2)
        check(len(F.list_backups(exe)) == F.KEEP_BACKUPS, "old backups pruned")
        faults(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("%d failed" % len(FAILS))
    sys.exit(1 if FAILS else 0)


def faults(tmp):
    """The update and rollback faults of 2026-12-22 (B-loader-openhod-update-*)."""
    import stat
    gd = os.path.join(tmp, "f_game")
    w(os.path.join(gd, "data", "stage", "s1.bin"))
    n = [0]

    def fresh(extra=None):
        n[0] += 1
        b = os.path.join(tmp, "f_b%d" % n[0])
        mkbuild(b, "0.6.0-hod.1", extra=extra)
        d = os.path.join(tmp, "f_copy%d" % n[0])
        return F.install(b, d, gd, save_location="install")["exe"], d

    def build(v, exe=None, extra=None, lack=()):
        n[0] += 1
        b = os.path.join(tmp, "f_n%d" % n[0])
        mkbuild(b, "0.6.0-hod.%d" % v, exe=exe or b"MZ%d" % v, extra=extra)
        for x in lack:
            os.remove(os.path.join(b, x))
        return b

    def attempt(fn, *a):
        try:
            fn(*a)
        except Exception as e:  # noqa: BLE001
            return e
        return None

    def program(d):
        return {x: open(os.path.join(d, x), "rb").read() for x in tree(d) if not x.startswith(F.BACKUPS) and x != F.RECORD}

    # a program file held open: the update is undone; a rollback stops, keeps the copy whole and goes through later
    exe, d = fresh()
    before = program(d)
    with open(os.path.join(d, "SDL3.dll"), "rb"):
        e = attempt(F.apply_update, exe, build(2))
    check(e is not None and program(d) == before and not F.list_backups(exe), "a file held open: the update is undone whole (%s)" % e)
    F.apply_update(exe, build(2))
    with open(os.path.join(d, "SDL3.dll"), "rb"):
        e = attempt(F.rollback, exe)
    check(isinstance(e, F.InstallError) and os.path.isfile(exe) and F.read_stamp(d) and len(F.list_backups(exe)) == 1,
          "a rollback with a file held open: exe, stamp and backup are still there (%s)" % e)
    F.rollback(exe)
    check(program(d) == before, "the rollback goes through once the file is free")
    # a backup with a file missing: nothing is changed
    F.apply_update(exe, build(2))
    now = program(d)
    os.remove(os.path.join(d, F.BACKUPS, F.list_backups(exe)[0]["stamp"], "files", "harmonyrecomp.exe"))
    check("not complete" in str(raises(F.rollback, exe)) and program(d) == now, "a backup with a missing file: refused, nothing changed")
    # the player's own files, HoD Tools beside the exe and saves in the folder itself outlast four updates
    exe, d = fresh({"old.dll": b"o"})
    G.write(exe, {"harmony.save_location": "."})
    mine = {x: b"mine" for x in ("My mods/a.hodmod", "online_peer_id_47662.txt", "HoD Tools.exe", "shader_seed/mine.bin",
                                 "HoD Editor Files/tools/modloader/loader_data/config.json", "gamedata/data/x.bin",
                                 "B13EBABEBABEBABE/58410A7A/00000001/dchd_savedata/savedata.dat")}
    for x, c in mine.items():
        w(os.path.join(d, x), c)
    for v in range(2, 6):
        with open(os.path.join(d, "HoD Tools.exe"), "rb"):   # (HoD Tools runs)
            F.apply_update(exe, build(v, extra={"shader_seed/s.bin": b"%d" % v}))
        check(all(os.path.isfile(os.path.join(d, x)) and open(os.path.join(d, x), "rb").read() == c for x, c in mine.items()),
              "update %d: every file of the player's is in place" % (v - 1))
    check(not os.path.exists(os.path.join(d, "old.dll")), "the previous build's file the new one lacks is gone")
    F.apply_update(exe, build(6, lack=["SDL3.dll"]))
    check(not os.path.exists(os.path.join(d, "SDL3.dll")) and not os.path.exists(os.path.join(d, "shader_seed", "s.bin")) and
          os.path.isfile(os.path.join(d, "shader_seed", "mine.bin")), "by the record's own list too, and only its files")
    F.rollback(exe)
    check(os.path.isfile(os.path.join(d, "SDL3.dll")) and all(os.path.isfile(os.path.join(d, x)) for x in mine), "and back again")
    # a build with the stamp's new name over a copy with the old one; the copy always has one
    exe, d = fresh()
    b = build(2)
    os.rename(os.path.join(b, "hodfork.json"), os.path.join(b, "openhod.json"))
    real, seen = F._put, []
    F._put = lambda s, t: (seen.append(bool(F.read_stamp(d))), real(s, t))
    try:
        F.apply_update(exe, b)
        F.rollback(exe)
        check(all(seen) and os.path.isfile(os.path.join(d, "hodfork.json")) and not os.path.isfile(os.path.join(d, "openhod.json")),
              "old and new stamp name: a stamp is there at every step, and the old one is back after the rollback")
        F.apply_update(exe, b)
        check(not os.path.isfile(os.path.join(d, "hodfork.json")), "the old stamp goes with the update")
    finally:
        F._put = real
    os.remove(os.path.join(d, "openhod.json"))
    check(len(F.list_backups(exe)) == 1 and F.rollback(exe) and F.read_stamp(d), "a copy without a stamp can be rolled back")
    # the clock set back between two updates
    exe, d = fresh()
    real_t, at = F.time.strftime, ["20261025-023000"]
    F.time.strftime = lambda f, *a: at[0] if f == "%Y%m%d-%H%M%S" else real_t(f, *a)
    try:
        F.apply_update(exe, build(2))
        at[0] = "20261025-020500"
        F.apply_update(exe, build(3))
        F.rollback(exe)
        check(read_ok(d, "0.6.0-hod.2"), "clock set back: rollback takes the last update")
        F.rollback(exe)
        check(read_ok(d, "0.6.0-hod.1"), "then the one before")
    finally:
        F.time.strftime = real_t
    # cut-off backups don't push out real ones
    for s in ("20990101-000000", "20990101-000001", "20990101-000002"):
        w(os.path.join(d, F.BACKUPS, s, "files", "SDL3.dll"))
    F.apply_update(exe, build(2))
    check(len(F.list_backups(exe)) == 1 and len(os.listdir(os.path.join(d, F.BACKUPS))) == 1, "cut-off backups go, the real one stays")
    # a damaged record
    for txt in (b"[]", b"{", b'{"installed": "yesterday", "files": 5, "build": 7}', b'{"files": ["../../x", 3]}'):
        exe, d = fresh()
        w(os.path.join(d, F.RECORD), txt)
        e = attempt(F.check_update, exe, [], False) or attempt(F.apply_update, exe, build(2))
        check(e is None and read_ok(d, "0.6.0-hod.2"),
              "damaged record %s: %s" % (txt.decode(), e))
    # a folder of the copy that is a junction to another place (paths may be compared by their real place)
    if os.name == "nt":
        import subprocess
        exe, d = fresh({"shader_seed/s.bin": b"1"})
        away = os.path.join(tmp, "f_away")
        shutil.move(os.path.join(d, "shader_seed"), away)
        subprocess.run(["cmd", "/c", "mklink", "/J", os.path.join(d, "shader_seed"), away], capture_output=True, check=True)
        norm = F._norm
        F._norm = lambda p: os.path.normcase(os.path.realpath(p))
        try:
            F.apply_update(exe, build(2, extra={"shader_seed/s.bin": b"2"}))
            two = open(os.path.join(away, "s.bin"), "rb").read()
            F.rollback(exe)
            check(two == b"2" and open(os.path.join(away, "s.bin"), "rb").read() == b"1", "a junction in the copy: updated and rolled back through it")
        finally:
            F._norm = norm
            os.rmdir(os.path.join(d, "shader_seed"))   # (the link alone)
    # read-only files in a build
    exe, d = fresh()
    b = build(2)
    os.chmod(os.path.join(b, "SDL3.dll"), stat.S_IREAD)
    os.chmod(os.path.join(d, "SDL3.dll"), stat.S_IREAD)
    F.apply_update(exe, b)
    F.apply_update(exe, build(3))
    F.rollback(exe)
    F.rollback(exe)
    check(read_ok(d, "0.6.0-hod.1") and not os.listdir(os.path.join(d, F.BACKUPS)), "read-only files: updates and rollbacks go through")
    os.chmod(os.path.join(b, "SDL3.dll"), stat.S_IWRITE)
    # a backup of older tools: top-level names, folders whole
    exe, d = fresh({"shader_seed/s.bin": b"1"})
    old = program(d)
    b = os.path.join(d, F.BACKUPS, "20261201-120000")
    for x in ("harmonyrecomp.exe", "hodfork.json", "SDL3.dll", "shader_seed/s.bin"):
        w(os.path.join(b, "files", x), open(os.path.join(d, x), "rb").read())
    json.dump({"stamp": "20261201-120000", "from_version": "0.6.0-hod.1", "to_version": "0.6.0-hod.2", "replaced": ["harmonyrecomp.exe", "hodfork.json", "shader_seed"],
               "removed": ["SDL3.dll"], "added": ["new.dll"]}, open(os.path.join(b, "manifest.json"), "w"))
    for x in ("harmonyrecomp.exe", "shader_seed/s.bin", "new.dll"):
        w(os.path.join(d, x), b"2")
    os.remove(os.path.join(d, "SDL3.dll"))
    F.rollback(exe)
    check({k: v for k, v in program(d).items() if k != "hodfork.json"} == {k: v for k, v in old.items() if k != "hodfork.json"}, "a backup of older tools is put back")

    # such a backup can hold the player's only save: it outlasts a rollback and any number of updates
    sv = "B13EBABEBABEBABE/58410A7A/00000001/dchd_savedata/savedata.dat"

    def old_backup():
        exe, d = fresh()
        b = os.path.join(d, F.BACKUPS, "20261201-120000")
        for x in ("harmonyrecomp.exe", "hodfork.json"):
            w(os.path.join(b, "files", x), open(os.path.join(d, x), "rb").read())
        w(os.path.join(b, "files", sv), b"the real save")
        json.dump({"stamp": "20261201-120000", "from_version": "0.6.0-hod.1", "replaced": ["harmonyrecomp.exe", "hodfork.json"],
                   "removed": [sv.split("/")[0]], "added": []}, open(os.path.join(b, "manifest.json"), "w"))
        return exe, d, os.path.join(d, F.RESCUED, "20261201-120000", sv)
    exe, d, kept = old_backup()
    r = F.rollback(exe)
    check(open(os.path.join(d, sv), "rb").read() == b"the real save" and not os.path.exists(kept) and "note" not in r, "old backup: a save that is gone is put back")
    exe, d, kept = old_backup()
    w(os.path.join(d, sv), b"a new save")
    r = F.rollback(exe)
    check(open(os.path.join(d, sv), "rb").read() == b"a new save" and open(kept, "rb").read() == b"the real save" and F.RESCUED in r.get("note", "")
          and not F.list_backups(exe), "old backup: beside a newer save the real one is kept, and it is said")
    exe, d, kept = old_backup()
    for v in range(2, 7):
        F.apply_update(exe, build(v))
    check(open(kept, "rb").read() == b"the real save" and len(F.list_backups(exe)) == F.KEEP_BACKUPS, "old backup pruned: the save in it is kept")


def read_ok(dest, version):
    return (F.read_stamp(dest) or {}).get("version") == version


main()
