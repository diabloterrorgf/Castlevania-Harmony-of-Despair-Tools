"""The base-game engine's body sprites (hodai_exe.h ClassInfo::body_a / body_b / anim_idx, AI_ENGINE_SHARED_RULES.md
section 3): builds bodyparts_test.cpp with the portable LLVM in toolchain/ and runs it (a fake guest memory with two
sprite lists: the Cave Troll, Aliorumnas and a class without a body entry).

  python tools/enemyai/bodyparts_test.py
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


def main():
    exe = os.path.join(tempfile.gettempdir(), "hodai_bodyparts_test.exe")
    bat = os.path.join(tempfile.gettempdir(), "hodai_bodyparts_test_build.cmd")
    vcvars = os.path.join(find_vs(), "VC", "Auxiliary", "Build", "vcvars64.bat")
    with open(bat, "w") as f:
        f.write('@echo off\r\ncall "%s" >nul\r\n"%s" -O2 -std=c++20 -Wall -D_CRT_SECURE_NO_WARNINGS "%s" -o "%s"\r\n'
                % (vcvars, CLANG, os.path.join(HERE, "bodyparts_test.cpp"), exe))
    r = subprocess.run(["cmd", "/c", bat], capture_output=True, text=True)
    if r.returncode:
        raise SystemExit("build failed:\n" + r.stdout + r.stderr)
    r = subprocess.run([exe], capture_output=True, text=True)
    print(r.stdout.strip())
    return r.returncode


if __name__ == "__main__":
    sys.exit(main())
