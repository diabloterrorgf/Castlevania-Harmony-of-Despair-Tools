"""What the think of a walking copy of a DLC enemy costs (B-tools-copy-walkers-slow): builds cost_test.cpp, the whole DLC
engine (hodai_engine.cpp) over a fake guest memory with a heap as large as the game's, with the portable LLVM in toolchain/
and runs its checks (none of them reads a clock).

  python tools/enemyai/cost_test.py [another folder with hodai_engine.cpp]
  python tools/enemyai/cost_test.py --time [folder]     its times on heaps of 32, 64 and 256 MB (needs a quiet PC)
"""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from hodlib import enemyai, enemyclone  # noqa: E402
from hodlib.enemymodule import box_defines, find_vs, hit_record_defines, touch_flags_define  # noqa: E402

CLANG = os.path.join(ROOT, "toolchain", "clang+llvm-20.1.8-x86_64-pc-windows-msvc", "bin", "clang++.exe")
BASE = "DLL_FCzombi"
SCRIPT = ("state start:\n    move patrol 1\n    if time_in_state > 100000:\n        goto spin\n\n"
          "state spin:\n    while 1 == 1:\n        turn\n")


def main():
    args = [a for a in sys.argv[1:] if a != "--time"]
    timing = "--time" in sys.argv
    engine = os.path.abspath(args[0]) if args else HERE
    blob = enemyai.compile_script(SCRIPT, base=BASE)
    d = "-DHODAI_BASE_BOX=%d -DHODAI_FLIP_LEFT=%d -DHODAI_FLIP_RIGHT=%d -DHODAI_START_HIDDEN=%d" % (
        (enemyclone.COLLISION[BASE],) + enemyclone.flip_of(BASE) + (int(BASE in enemyclone.START_HIDDEN),))
    d += box_defines(BASE, 1.0) + hit_record_defines(BASE) + touch_flags_define(BASE)
    with open(os.path.join(engine, "hodai_engine.cpp"), encoding="utf-8") as f:
        d += " -DCOST_READS" if "g_read_own" in f.read() else ""
    with tempfile.TemporaryDirectory(prefix="hodai_cost_") as tmp:
        ai, exe, bat, src = (os.path.join(tmp, n) for n in ("ai.bin", "t.exe", "build.cmd", "cost_test.cpp"))
        with open(ai, "wb") as f:
            f.write(blob[0] if isinstance(blob, tuple) else blob)
        open(os.path.join(tmp, "empty.h"), "w").close()   # (HODAI_HEADER: the test brings what the module's header has)
        with open(os.path.join(HERE, "cost_test.cpp"), "rb") as f, open(src, "wb") as g:   # (a copy: see restart_test.py)
            g.write(f.read())
        with open(bat, "w") as f:
            f.write('@echo off\r\ncall "%s" >nul\r\n"%s" -O2 -std=c++20 -w -D_CRT_SECURE_NO_WARNINGS -DNOMINMAX '
                    '-DHODAI_HEADER=\\"empty.h\\" -I"%s" -I"%s" -DHODAI_THINK=engine_think -DHODAI_THINK_IMP=own_think '
                    '-DHODAI_AI_AREA=0x86010000u %s "%s" -o "%s"\r\n' % (
                        os.path.join(find_vs(), "VC", "Auxiliary", "Build", "vcvars64.bat"), CLANG, tmp, engine, d, src, exe))
        r = subprocess.run(["cmd", "/c", bat], capture_output=True, text=True)
        if r.returncode:
            raise SystemExit("build failed:\n" + (r.stdout + r.stderr)[-3000:])
        bad = 0
        for mb in ("32", "64", "256") if timing else ("64",):
            r = subprocess.run([exe, ai, mb, "time" if timing else "check"], capture_output=True, text=True, timeout=300)
            print(r.stdout.strip() or "no result (exit code %d)" % r.returncode)
            bad |= r.returncode != 0
        return int(bad)


if __name__ == "__main__":
    sys.exit(main())
