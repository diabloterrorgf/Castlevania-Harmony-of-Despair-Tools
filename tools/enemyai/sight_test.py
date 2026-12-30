"""`sees_player` of compiled custom enemies (B-em-sees-player-never): builds sight_test.cpp over each engine
(hodai_engine.cpp; hodai_exe.h with a body, with feet only and without) with the portable LLVM in toolchain/ and runs it.

  python tools/enemyai/sight_test.py
"""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from hodlib.enemymodule import find_vs  # noqa: E402

CLANG = os.path.join(ROOT, "toolchain", "clang+llvm-20.1.8-x86_64-pc-windows-msvc", "bin", "clang++.exe")
ENGINE = ('-DHODAI_HEADER=\\"empty.h\\" -DHODAI_THINK=engine_think -DHODAI_THINK_IMP=own_think -DHODAI_AI_AREA=0x86010000u '
          '-DHODAI_BOX_L=-9 -DHODAI_BOX_T=-35 -DHODAI_BOX_R=9 -DHODAI_BOX_B=1')
BUILDS = (("copies of DLC enemies", ENGINE), ("copies of base-game enemies", "-DSIGHT_EXE"),
          ("... with feet only", "-DSIGHT_EXE -DSIGHT_FEET"), ("... without a body of their own", "-DSIGHT_EXE -DSIGHT_NO_BOX"))


def run(what, defines):
    with tempfile.TemporaryDirectory(prefix="hodai_sight_") as tmp:
        exe, bat = os.path.join(tmp, "t.exe"), os.path.join(tmp, "build.cmd")
        open(os.path.join(tmp, "empty.h"), "w").close()   # (HODAI_HEADER: the test brings what the module's header has)
        with open(bat, "w") as f:
            f.write('@echo off\r\ncall "%s" >nul\r\n"%s" -O1 -std=c++20 -w -D_CRT_SECURE_NO_WARNINGS -DNOMINMAX %s -I"%s" "%s" -o "%s"\r\n'
                    % (os.path.join(find_vs(), "VC", "Auxiliary", "Build", "vcvars64.bat"), CLANG, defines, tmp,
                       os.path.join(HERE, "sight_test.cpp"), exe))
        r = subprocess.run(["cmd", "/c", bat], capture_output=True, text=True)
        if r.returncode:
            raise SystemExit("build failed:\n" + (r.stdout + r.stderr)[-3000:])
        r = subprocess.run([exe], capture_output=True, text=True)
        print("%s: %s" % (what, r.stdout.strip() or "no result (exit code %d)" % r.returncode))
        return r.returncode


if __name__ == "__main__":
    sys.exit(max(1 if run(*b) else 0 for b in BUILDS))
