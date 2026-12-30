"""Offline test of the DLC error codes (hodlib/dlcdiag.py): one temp game folder per code. No game.

  .venv/Scripts/python.exe -I tools/modloader/test_dlcdiag.py
Package files are stand-ins (dlcdiag.package_info is given a map from file name to package number); one check reads a
real DLC file from recomps/gamefiles/dlc when it is there (read only).
"""
import glob
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
sys.path.insert(0, HERE)
from hodlib import dlcdiag, gamepaths  # noqa: E402
from hodlib import gamefiles  # noqa: E402
import test_longdlcnames as t  # noqa: E402  (make_game, package)

ok = fails = 0
NUMS = {}   # file name -> package number (the stand-in packages)
real_info = dlcdiag.package_info


def check(cond, what):
    global ok, fails
    if cond:
        ok += 1
    else:
        fails += 1
        print("FAIL:", what)


def fake_info(path):
    n = NUMS.get(os.path.basename(path))
    return (n, "Title %s" % n) if n is not None else (None, None)


def name(n, long=False):
    return ("%040X%02d" % (n, n)) + ("LONGER" if long else "")


def game(tmp, label, lines, files, prunes=True):
    exe = t.make_game(os.path.join(tmp, label), lines, files, prunes=prunes)
    root = os.path.join(os.path.dirname(exe), "user")
    os.makedirs(os.path.join(root, "0000000000000000", "58410A7A", "00000002"))
    return exe, root


def install(root, folder, n):
    d = os.path.join(root, "0000000000000000", "58410A7A", "00000002", folder, "000info")
    os.makedirs(d, exist_ok=True)
    open(os.path.join(d, "package%02d.dat" % n), "wb").close()


def code(exe, root, n):
    return (dlcdiag.diagnose(exe, root, numbers=[n], cached=False).get(n) or {}).get("code")


def main():
    tmp = tempfile.mkdtemp(prefix="dlcdiag_")
    dlcdiag.package_info = fake_info
    real_roots = gamepaths.default_content_roots   # (this PC's own Documents\harmonyrecomp stays out of the test)
    gamepaths.default_content_roots = lambda exe=None: [os.path.join(tmp, "no-default")]
    try:
        for n in (1, 2, 3, 4, 7, 11, 28, 29):
            NUMS[name(n)] = n
        NUMS[name(2, True)] = 2

        # installed: no code
        exe, root = game(tmp, "ok", ["%s\tpackage01" % name(1)], [name(1)])
        install(root, name(1), 1)
        check(code(exe, root, 1) is None, "installed: no code")
        # DLC-0: a build without the DLC list (no pruning)
        exe, root = game(tmp, "c0", [], [], prunes=False)
        check(code(exe, root, 1) == "DLC-0", "DLC-0")
        # DLC-1: no file anywhere
        exe, root = game(tmp, "c1", [], [])
        check(code(exe, root, 3) == "DLC-1", "DLC-1")
        # DLC-2: in the setup's DLC folder (setup.log), not in the game
        exe, root = game(tmp, "c2", [], [])
        src = os.path.join(tmp, "c2src", "58410A7A", "00000002")
        os.makedirs(src)
        open(os.path.join(src, name(4)), "wb").write(t.package(b"4"))
        with open(os.path.join(os.path.dirname(exe), "setup.log"), "w", encoding="utf-8") as f:
            f.write("HarmonyRecomp Setup v0.6.0\nDLC folder: %s\n" % os.path.join(tmp, "c2src"))
        check(code(exe, root, 4) == "DLC-2", "DLC-2 (found in a subfolder of the setup's DLC folder)")
        # DLC-3: only in the game's dlc folder, not listed; the setup's DLC folder lacks it (the user's music pack case)
        exe, root = game(tmp, "c3", ["%s\tpackage01" % name(1)], [name(1), name(28)])
        with open(os.path.join(os.path.dirname(exe), "setup.log"), "w", encoding="utf-8") as f:
            f.write("DLC folder: %s\n" % os.path.join(tmp, "c3src"))
        d3 = dlcdiag.diagnose(exe, root, numbers=[28], cached=False)[28]
        check(d3["code"] == "DLC-3" and "setup's DLC folder" in d3["text"], "DLC-3: %r" % d3)
        # DLC-4: listed and there, not unpacked yet
        exe, root = game(tmp, "c4", ["%s\tpackage29" % name(29)], [name(29)])
        check(code(exe, root, 29) == "DLC-4", "DLC-4")
        # DLC-5: the game's log says it could not install it
        exe, root = game(tmp, "c5", ["%s\tpackage29" % name(29)], [name(29)])
        os.makedirs(os.path.join(os.path.dirname(exe), "logs"))
        with open(os.path.join(os.path.dirname(exe), "logs", "harmonyrecomp_001.log"), "w") as f:
            f.write("[2026-11-22] [warning] [core] [dlc] could not install %s (error 80070057)\n" % name(29))
        check(code(exe, root, 29) == "DLC-5", "DLC-5")
        # DLC-6: listed under a name over 42 characters
        exe, root = game(tmp, "c6", ["%s\tpackage02" % name(2, True)], [name(2, True)])
        check(code(exe, root, 2) == "DLC-6", "DLC-6")
        # DLC-7 is only a note, and only when the game's own log proves its last start used another folder. Another
        # folder merely existing (a launch script naming one, Documents\harmonyrecomp holding an install) is no proof:
        # a start from the Mod Loader always uses the loader's folder, so that is DLC-4 (calm).
        exe, root = game(tmp, "c7", ["%s\tpackage07" % name(7)], [name(7)])
        other = os.path.join(os.path.dirname(exe), "otheruser")
        with open(os.path.join(os.path.dirname(exe), "Play.cmd"), "w") as f:
            f.write('start "" "%~dp0harmonyrecomp.exe" --user_data_root="%~dp0otheruser"\n')
        install(other, name(7), 7)
        d = dlcdiag.diagnose(exe, root, numbers=[7], cached=False)[7]
        check(d["code"] == "DLC-4" and d["level"] == "info", "another folder alone: DLC-4, calm: %r" % d)
        os.makedirs(os.path.join(os.path.dirname(exe), "logs"))
        with open(os.path.join(os.path.dirname(exe), "logs", "harmonyrecomp_001.log"), "w") as f:
            f.write("[core] harmonyrecomp starting\n[core]   User data:      %s\n" % other)
        d7 = dlcdiag.diagnose(exe, root, numbers=[7], cached=False)[7]
        check(d7["code"] == "DLC-7" and d7["level"] == "info" and "otheruser" in d7["text"] and "Nothing to fix" in d7["text"],
              "DLC-7 from the log, as a note: %r" % d7)
        with open(os.path.join(os.path.dirname(exe), "logs", "harmonyrecomp_002.log"), "w") as f:
            f.write("[core]   User data:      %s\n" % root)   # (the newest start was from the loader: no note)
        check(code(exe, root, 7) == "DLC-4", "last start used the loader's folder: DLC-4")
        exe0, root0 = game(tmp, "c7b", [], [], prunes=False)   # (a build without a list: DLC-7 too, from the log)
        install(os.path.join(os.path.dirname(exe0), "otheruser"), name(7), 7)
        check(code(exe0, root0, 7) == "DLC-0", "no list, no log: DLC-0")
        os.makedirs(os.path.join(os.path.dirname(exe0), "logs"))
        with open(os.path.join(os.path.dirname(exe0), "logs", "harmonyrecomp_001.log"), "w") as f:
            f.write("  User data:      %s\n" % os.path.join(os.path.dirname(exe0), "otheruser"))
        check(code(exe0, root0, 7) == "DLC-7", "DLC-7 without a list")
        # levels: normal states calm, problems as warnings
        check({c: dlcdiag._entry(c, "")["level"] for c in ("DLC-1", "DLC-3", "DLC-4", "DLC-6")} ==
              {"DLC-1": "info", "DLC-3": "warn", "DLC-4": "info", "DLC-6": "warn"}, "levels")
        # DLC-8: the setup left it out (setup.log names its title)
        exe, root = game(tmp, "c8", [], [name(11)])
        with open(os.path.join(os.path.dirname(exe), "setup.log"), "w", encoding="utf-8") as f:
            f.write("DLC folder: %s\n      DLC: Title 11 - LEFT OUT, its code could not be recompiled (see x)\n"
                    % os.path.join(tmp, "nowhere"))
        check(code(exe, root, 11) == "DLC-8", "DLC-8")
        # DLC-9: the setup left all DLC out (no title update)
        exe, root = game(tmp, "c9", [], [name(11)])
        src9 = os.path.join(tmp, "c9src")
        os.makedirs(src9)
        open(os.path.join(src9, name(11)), "wb").write(t.package(b"11"))
        with open(os.path.join(os.path.dirname(exe), "setup.log"), "w", encoding="utf-8") as f:
            f.write("DLC folder: %s\n##warning Your 1 DLC package(s) were found but LEFT OUT: the DLC only works with "
                    "title update 2\n" % src9)
        check(code(exe, root, 11) == "DLC-9", "DLC-9")
        os.remove(os.path.join(src9, name(11)))   # (only in the game's dlc folder: the title update won't list it)
        dlcdiag._DIRS.clear()
        check(code(exe, root, 11) == "DLC-3", "no title update, file only in the game's dlc folder: DLC-3")
        # round-1 cases: a renamed copy with the listed name gone -> DLC-10 naming both; a listed file that is there
        # but unreadable -> DLC-5; an install error beats another content folder; "skipping X:" -> DLC-8; DLC-3 never
        # suggests the game's dlc folder as the setup's DLC folder
        exe, root = game(tmp, "r1a", ["%s\tpackage01" % name(1)], [])
        NUMS["renamed copy"] = 1
        open(os.path.join(os.path.dirname(exe), "dlc", "renamed copy"), "wb").write(t.package(b"1"))
        d = dlcdiag.diagnose(exe, root, numbers=[1], cached=False)[1]
        check(d["code"] == "DLC-10" and "renamed copy" in d["text"], "renamed copy: %r" % d)
        exe, root = game(tmp, "r1b", ["%s\tpackage03" % name(3)], {name(3): b"cut short"})
        NUMS.pop(name(3))
        d = dlcdiag.diagnose(exe, root, numbers=[3], cached=False)[3]
        NUMS[name(3)] = 3
        check(d["code"] == "DLC-5" and "can't be read" in d["text"], "damaged listed file: %r" % d)
        exe, root = game(tmp, "r1c", ["%s\tpackage07" % name(7)], [name(7)])
        with open(os.path.join(os.path.dirname(exe), "Play.cmd"), "w") as f:
            f.write('start "" "%~dp0harmonyrecomp.exe" --user_data_root="%~dp0otheruser"\n')
        install(os.path.join(os.path.dirname(exe), "otheruser"), name(7), 7)
        os.makedirs(os.path.join(os.path.dirname(exe), "logs"))
        with open(os.path.join(os.path.dirname(exe), "logs", "harmonyrecomp_002.log"), "w") as f:
            f.write("[dlc] could not install %s (error 80070057)\n" % name(7))
        check(code(exe, root, 7) == "DLC-5", "install error before another content folder")
        exe, root = game(tmp, "r1d", [], [name(16) if 16 in NUMS.values() else name(4)])
        with open(os.path.join(os.path.dirname(exe), "setup.log"), "w", encoding="utf-8") as f:
            f.write("      skipping %s: belongs to title 12345678\n" % name(4))
        d = dlcdiag.diagnose(exe, root, numbers=[4], cached=False)[4]
        check(d["code"] == "DLC-8" and "belongs to title" in d["text"], "skipping line: %r" % d)
        check("choose" not in d3["text"] and "not the game's dlc folder" in d3["text"], "DLC-3 advice: %r" % d3["text"])
        # DLC-10: listed, file gone
        exe, root = game(tmp, "c10", ["%s\tpackage03" % name(3)], [])
        check(code(exe, root, 3) == "DLC-10", "DLC-10 (found by its id)")
        # every code has a short name, and diagnose only lists missing packages
        check(set(dlcdiag.CODES) == {"DLC-%d" % i for i in range(11)}, "codes 0-10 named")
        exe, root = game(tmp, "all", [], [])
        install(root, name(1), 1)
        res = dlcdiag.diagnose(exe, root, cached=False)
        check(1 not in res and set(res) == set(gamepaths.OFFICIAL_NAMES) - {1}, "only missing packages: %r" % sorted(res))
        # the docs table lists every code
        doc = os.path.join(ROOT, "docs", "research", "DLC_ERROR_CODES.md")
        text = open(doc, encoding="utf-8").read() if os.path.isfile(doc) else ""
        check(all("| %s |" % c in text for c in dlcdiag.CODES), "docs/research/DLC_ERROR_CODES.md lists every code")
    finally:
        dlcdiag.package_info = real_info
        gamepaths.default_content_roots = real_roots
        shutil.rmtree(tmp, ignore_errors=True)
    real = sorted(glob.glob(os.path.join(gamefiles.GAME, "dlc", "9CF520072EB8FA1F1BFFAE7F2C4CC375043CDA9658")))
    if real:   # (a real package, read only: its number and title from its file table and header)
        n, title = dlcdiag.package_info(real[0])
        check(n == 2 and title, "real Legion package reads as package 2 (%r, %r)" % (n, title))
    print("%d ok, %d failed" % (ok, fails))
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
