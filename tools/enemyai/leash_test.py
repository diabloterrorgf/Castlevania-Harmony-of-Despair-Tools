"""A patrol turns round at the end of its leash, every other move stops there (T-em-patrol-turns-at-leash): the host of copies of
the game's enemies (leash_test.cpp, built with the portable LLVM in toolchain/) and the Enemy Maker's preview. The DLC engines:
hodlib/test_dlccopies.py; OpenHoD's own enemies: the fork's src/hod/tests/test_enemybrain.cpp and test_enemyhost.cpp.

  python tools/enemyai/leash_test.py
"""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from hodlib import enemyai  # noqa: E402
from hodlib.enemymodule import find_vs, fork_root  # noqa: E402

LLVM = os.path.join("toolchain", "clang+llvm-20.1.8-x86_64-pc-windows-msvc", "bin", "clang++.exe")
CLANG = next((c for c in (os.path.join(r, LLVM) for r in (ROOT, fork_root() or ROOT)) if os.path.isfile(c)), LLVM)   # (a worktree has none of its own)
SCRIPTS = {"patrol": "patrol 1", "chase": "toward player 1", "forward": "forward 1"}


def script(name):
    return "state a:\n    leash 60\n    move %s\n    wait 100\n" % SCRIPTS[name]


def preview(fails):
    """The preview (enemyai.SimHost) in its flat room, its walls far off; then a wall right behind it."""
    for name in SCRIPTS:
        sim = enemyai.SimHost(player_x=700, x=300, width=800)
        sim.leash(60)
        sim.move(enemyai.MOVES[{"chase": "toward"}.get(name, name)], 1.0)
        off, turns, way = [], 0, 0
        for _ in range(720):
            x = sim.x
            sim.physics()
            step = sim.x - x
            turns += step * way < 0
            way = step or way
            off.append(sim.x - sim.home[0])
        ends = min(off) < -56 and max(off) > 56 and turns >= 3 if name == "patrol" else 56 < abs(off[-1]) <= 60 and off[-1] == off[-90] and not turns
        if not ends or min(off) < -60 or max(off) > 60:
            fails.append("the preview, %s: %.1f to %.1f, %d turns, at last %.1f" % (name, min(off), max(off), turns, off[-1]))
    sim = enemyai.SimHost(player_x=700, x=300, width=800)
    sim.leash(60)
    sim.move(enemyai.MOVES["patrol"], 1.0)
    sim._wall_ahead = lambda d=None: (d or sim.face_dir) < 0
    for _ in range(200):
        sim.physics()
    at, faces = sim.x, set()
    for _ in range(20):
        sim.physics()
        faces.add(sim.face_dir)
    if faces != {1} or abs(sim.x - at) > 1 or sim.x - sim.home[0] < 56:
        fails.append("the preview, a wall right behind it: faces %s, at %.1f" % (sorted(faces), sim.x - sim.home[0]))


def main():
    fails = []
    preview(fails)
    with tempfile.TemporaryDirectory(prefix="hodai_leash_") as tmp:
        for name in SCRIPTS:
            with open(os.path.join(tmp, "leash_%s.inc" % name), "w") as f:
                f.write(", ".join(str(x) for x in enemyai.compile_script(script(name))[0]) + "\n")
        exe, bat = os.path.join(tmp, "leash_test.exe"), os.path.join(tmp, "build.cmd")
        vcvars = os.path.join(find_vs(), "VC", "Auxiliary", "Build", "vcvars64.bat")
        with open(bat, "w") as f:
            f.write('@echo off\r\ncall "%s" >nul\r\n"%s" -O2 -std=c++20 -D_CRT_SECURE_NO_WARNINGS -I"%s" -I"%s" "%s" -o "%s"\r\n'
                    % (vcvars, CLANG, tmp, HERE, os.path.join(HERE, "leash_test.cpp"), exe))
        r = subprocess.run(["cmd", "/c", bat], capture_output=True, text=True)
        if r.returncode:
            raise SystemExit("build failed:\n" + r.stdout + r.stderr)
        r = subprocess.run([exe], capture_output=True, text=True)
        print(r.stdout.strip())
        if r.returncode:
            fails.append("leash_test.cpp")
    for x in fails:
        print("FAIL", x)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
