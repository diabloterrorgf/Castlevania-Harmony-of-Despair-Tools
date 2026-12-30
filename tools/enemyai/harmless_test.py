"""`harmless on` on copies of DLC enemies (B-tools-ai-harmless-not-hittable): builds harmless_test.cpp, the whole DLC
engine (hodai_engine.cpp) over a fake guest memory, with the portable LLVM in toolchain/ and runs it with four scripts.

  python tools/enemyai/harmless_test.py
"""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from hodlib import enemyai  # noqa: E402
from hodlib.enemymodule import find_vs  # noqa: E402

CLANG = os.path.join(ROOT, "toolchain", "clang+llvm-20.1.8-x86_64-pc-windows-msvc", "bin", "clang++.exe")
HOLD = "state start:\n    move stop\n    harmless on\n    goto hold\n\nstate hold:\n    move stop\n"
SCRIPTS = {
    "on": HOLD,
    "on_off": HOLD + "    if time_in_state > 0.2:\n        goto off\n\nstate off:\n    move stop\n    harmless off\n",
    "attack": HOLD + "    if time_in_state > 0.15 and time_in_state < 0.18:\n        attack 3\n",
    "off_in_attack": HOLD + "    if time_in_state > 0.15:\n        goto bite\n\nstate bite:\n    move stop\n    attack 3\n"
                     "    goto off\n\nstate off:\n    move stop\n    harmless off\n",
    "on_in_attack": "state start:\n    move stop\n    attack 3\n    goto hold\n\nstate hold:\n    move stop\n"
                    "    if time_in_state > 0.2:\n        goto on\n\nstate on:\n    move stop\n    harmless on\n",
    "hitbox": HOLD.replace("    goto hold", "    hitbox -8, -8, 8, 8\n    goto hold") + "    hitbox -8, -8, 8, 8\n",
}


def run(defines, what):
    with tempfile.TemporaryDirectory(prefix="hodai_harmless_") as tmp:
        files = []
        for name in ("on", "on_off", "attack", "hitbox", "off_in_attack", "on_in_attack"):   # (the test's order)
            src = SCRIPTS[name]
            blob = enemyai.compile_script(src, base="DLL_FCzombi")
            files.append(os.path.join(tmp, name + ".bin"))
            with open(files[-1], "wb") as f:
                f.write(blob[0] if isinstance(blob, tuple) else blob)
        exe, bat = os.path.join(tmp, "t.exe"), os.path.join(tmp, "build.cmd")
        head = os.path.join(tmp, "empty.h")   # (HODAI_HEADER: the test brings what the module's header has)
        open(head, "w").close()
        with open(bat, "w") as f:
            f.write('@echo off\r\ncall "%s" >nul\r\n"%s" -O1 -std=c++20 -w -D_CRT_SECURE_NO_WARNINGS -DNOMINMAX '
                    '-DHODAI_HEADER=\\"empty.h\\" -I"%s" -DHODAI_THINK=engine_think -DHODAI_THINK_IMP=own_think '
                    '-DHODAI_AI_AREA=0x86010000u%s "%s" -o "%s"\r\n' % (
                        os.path.join(find_vs(), "VC", "Auxiliary", "Build", "vcvars64.bat"), CLANG, tmp, defines,
                        os.path.join(HERE, "harmless_test.cpp"), exe))
        r = subprocess.run(["cmd", "/c", bat], capture_output=True, text=True)
        if r.returncode:
            raise SystemExit("build failed:\n" + (r.stdout + r.stderr)[-3000:])
        r = subprocess.run([exe] + files, capture_output=True, text=True)
        print("%s: %s" % (what, r.stdout.strip() or "no result (exit code %d)" % r.returncode))
        return r.returncode


def main():
    from hodlib.enemymodule import touch_flags_define
    return run("", "any base") | run(touch_flags_define("DLL_FCdeath"), "R. Grim Reaper")


if __name__ == "__main__":
    sys.exit(main())
