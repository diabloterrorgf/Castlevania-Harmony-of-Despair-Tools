"""What the enemy engines keep as time lasts as long at 30, 120 and 144 FPS as at 60 (B-em-ai-times-by-calls). Builds times_test.cpp with
the portable LLVM in toolchain/ and runs it; then again as the engines were before, where it has to fail at every other rate.

  python tools/enemyai/times_test.py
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

PROGRAMS = ('state a:\n    wait 1.5\n    say "x"\n    wait 1000\n', 'state a:\n    every 0.7:\n        say "x"\n',
            'state a:\n    shoot "axe" speed 1 angle 0\n')


def main():
    tmp = tempfile.mkdtemp(prefix="hodai_times_")
    blobs = []
    for i, p in enumerate(PROGRAMS):
        blobs.append(os.path.join(tmp, "%d.bin" % i))
        with open(blobs[-1], "wb") as f:
            f.write(enemyai.compile_script(p)[0])
    vcvars = os.path.join(find_vs(), "VC", "Auxiliary", "Build", "vcvars64.bat")
    out = []
    for old in (False, True):
        exe = os.path.join(tmp, "old.exe" if old else "new.exe")
        bat = os.path.join(tmp, "build.cmd")
        with open(bat, "w") as f:
            f.write('@echo off\r\ncall "%s" >nul\r\n"%s" -O2 -std=c++20 -w -D_CRT_SECURE_NO_WARNINGS %s "%s" -o "%s"\r\n'
                    % (vcvars, CLANG, "-DOLD" if old else "", os.path.join(HERE, "times_test.cpp"), exe))
        r = subprocess.run(["cmd", "/c", bat], capture_output=True, text=True)
        if r.returncode:
            raise SystemExit("build failed:\n" + r.stdout + r.stderr)
        out.append(subprocess.run([exe] + blobs, capture_output=True, text=True))
    print(out[0].stdout.strip())
    bad = out[0].returncode
    # (each measure is off somewhere without the frame time, and none at 60)
    names = {line.rsplit(" at ", 1)[0] for line in out[0].stdout.splitlines() if " FPS: " in line and not line.startswith(("(", "..."))}
    failed = [line[5:] for line in out[1].stdout.splitlines() if line.startswith("FAIL ")]
    missed = sorted(n for n in names if not any(f.startswith(n + " at ") for f in failed))
    at60 = [f for f in failed if " at 60 FPS" in f]
    same = [[x for x in r.stdout.splitlines() if " at 60 FPS" in x] for r in out]
    if same[0] != same[1]:
        print("FAIL: the values at 60 FPS are not the ones from before")
        bad = 1
    if missed or at60:
        print("FAIL: as the engines were before, not noticed: %s; off at 60: %s" % (missed, at60))
        bad = 1
    else:
        print("as before the fix: %d measures, each off at 30, 120 or 144 FPS, none at 60" % len(names))
    return bad


if __name__ == "__main__":
    sys.exit(main())
