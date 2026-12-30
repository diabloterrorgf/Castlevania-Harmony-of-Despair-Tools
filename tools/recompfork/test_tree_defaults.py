"""tree_defaults.py (T-recomp-build-worktree-dlc): worktree build options and the DLC content copy.

usage: py -3 -I tools/recompfork/test_tree_defaults.py   (works under %TEMP% only; also runs the cmd for /f line
       build-hodfork.cmd uses, on a folder with spaces)
"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import tree_defaults  # noqa: E402

FAILS = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def put(path, text="x"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)


def main():
    tmp = tempfile.mkdtemp(prefix="tree defaults ")   # (a space, as in "HoD Map Editor")
    try:
        main_tree, wt, own = (os.path.join(tmp, n) for n in ("HarmonyRecomp", "HarmonyRecomp-wt", "HarmonyRecomp-own"))
        put(os.path.join(main_tree, "game", "652844FE"))
        put(os.path.join(main_tree, "dlc", "TU_1"))
        os.makedirs(wt)
        put(os.path.join(own, "game", "652844FE"))
        os.makedirs(os.path.join(own, "dlc"))

        o = tree_defaults.options(wt, [], main_tree)
        check(o == ["--game", os.path.join(main_tree, "game", "652844FE"), "--dlc-dir", os.path.join(main_tree, "dlc")],
              "a bare worktree gets the main tree's game package and dlc folder: %s" % o)
        check(tree_defaults.options(wt, ["--game", '"C:\\x y\\pkg"'], main_tree) ==
              ["--dlc-dir", os.path.join(main_tree, "dlc")], "--game given: only --dlc-dir added")
        check(tree_defaults.options(wt, ["--dlc-dir", "d", "--game", "g"], main_tree) == [], "both given: nothing")
        check(tree_defaults.options(own, [], main_tree) == [], "a worktree with its own game\\ and dlc\\: nothing")
        check(tree_defaults.options(main_tree, [], main_tree) == [], "the main tree itself: nothing")
        os.makedirs(os.path.join(wt, "game"))
        check(tree_defaults.options(wt, [], main_tree)[:1] == ["--game"], "an empty game\\ counts as missing")
        put(os.path.join(main_tree, "game", "second"))
        try:
            tree_defaults.options(wt, [], main_tree)
            check(False, "two files in the main game\\ are refused")
        except RuntimeError as e:
            check("pass --game" in str(e), "two files in the main game\\ are refused: %s" % e)

        # install-dlc
        src = os.path.join(tmp, "base", "user", "0000000000000000")
        put(os.path.join(src, "58410A7A", "Headers", "00000002", "PKG.header"), "hdr")
        put(os.path.join(src, "58410A7A", "00000002", "PKG", "a.dat"), "a")
        inst = os.path.join(tmp, "install one")
        os.makedirs(inst)
        line = tree_defaults.install_dlc(inst, src)
        got = os.path.join(inst, "user", "0000000000000000", "58410A7A", "Headers", "00000002", "PKG.header")
        check(line.startswith("DLC content: copied") and os.path.isfile(got), "copied into a new install: %s" % line)
        check(not os.path.exists(os.path.join(inst, "user", "0000000000000000.part")), "no .part folder left")
        put(got, "the game's own")
        line = tree_defaults.install_dlc(inst, src)
        check("already there" in line and open(got).read() == "the game's own", "an existing copy is kept")
        line = tree_defaults.install_dlc(os.path.join(tmp, "install two"), os.path.join(tmp, "nowhere"))
        check("not copied" in line and not os.path.exists(os.path.join(tmp, "install two", "user")),
              "no source: said, nothing made")

        # the cmd line build-hodfork.cmd runs: for /f gets one line with the paths quoted
        bat = os.path.join(tmp, "t.cmd")
        with open(bat, "w", newline="") as f:
            f.write('@echo off\r\nset DEFAULTS=\r\n'
                    'for /f "delims=" %%%%o in (\'py -3 -I "%s" options "%s" 2^>nul\') do set DEFAULTS=%%%%o\r\n'
                    'echo [%%DEFAULTS%%]\r\n' % (os.path.join(HERE, "tree_defaults.py"), wt))
        out = subprocess.run(["cmd", "/c", bat], capture_output=True, text=True).stdout.strip()
        # (the real main tree is used here: this checks quoting only)
        check(out.startswith("[") and (out == "[]" or ('--dlc-dir "' in out and out.endswith('"]'))),
              "for /f keeps the quoted paths: %s" % out)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("PASS" if not FAILS else "FAIL: %d" % len(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
