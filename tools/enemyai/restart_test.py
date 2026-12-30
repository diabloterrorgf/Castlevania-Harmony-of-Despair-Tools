"""A copy of a DLC enemy after its stage is started again (B-tools-copy-invisible-after-restart): builds restart_test.cpp,
the whole DLC engine (hodai_engine.cpp) over a fake guest memory, with the portable LLVM in toolchain/ and runs it, for
an enemy its own code keeps hidden (R. Zombie), one it shows (R. Skeleton) and one with room words (Ryukotsuki). Also checks what the fix stands on: the AI
area lies past the pages the clone's XEX lists, and byte 5 of its header is 0 in the file.

  python tools/enemyai/restart_test.py [another folder with hodai_engine.cpp]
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
SCRIPT = ("state start:\n    move stop\n    if time_in_state > 0.5:\n        goto quiet\n\n"
          "state quiet:\n    move stop\n    harmless on\n")


def run(base, engine):
    blob = enemyai.compile_script(SCRIPT, base=base)
    d = " -DHODAI_BASE_BOX=%d -DHODAI_FLIP_LEFT=%d -DHODAI_FLIP_RIGHT=%d -DHODAI_START_HIDDEN=%d" % (
        (enemyclone.COLLISION[base],) + enemyclone.flip_of(base) + (int(base in enemyclone.START_HIDDEN),))
    d += box_defines(base, 1.0) + hit_record_defines(base) + touch_flags_define(base)
    if base in enemyclone.ROOM_X:
        d += " -DHODAI_ROOM_X=%d -DHODAI_ROOM_X_IMAGE=0x86000000u" % enemyclone.ROOM_X[base]
    with tempfile.TemporaryDirectory(prefix="hodai_restart_") as tmp:
        ai, exe, bat = (os.path.join(tmp, n) for n in ("ai.bin", "t.exe", "build.cmd"))
        with open(ai, "wb") as f:
            f.write(blob[0] if isinstance(blob, tuple) else blob)
        open(os.path.join(tmp, "empty.h"), "w").close()   # (HODAI_HEADER: the test brings what the module's header has)
        with open(bat, "w") as f:
            f.write('@echo off\r\ncall "%s" >nul\r\n"%s" -O1 -std=c++20 -w -D_CRT_SECURE_NO_WARNINGS -DNOMINMAX '
                    '-DHODAI_HEADER=\\"empty.h\\" -I"%s" -I"%s" -DHODAI_THINK=engine_think -DHODAI_THINK_IMP=own_think '
                    '-DHODAI_AI_AREA=0x86010000u%s "%s" -o "%s"\r\n' % (
                        os.path.join(find_vs(), "VC", "Auxiliary", "Build", "vcvars64.bat"), CLANG, tmp, engine, d,
                        os.path.join(tmp, "restart_test.cpp"), exe))
        # (a copy: an #include "..." looks beside the file first, and another folder's engine may be asked for)
        with open(os.path.join(HERE, "restart_test.cpp"), "rb") as f, open(os.path.join(tmp, "restart_test.cpp"), "wb") as g:
            g.write(f.read())
        r = subprocess.run(["cmd", "/c", bat], capture_output=True, text=True)
        if r.returncode:
            raise SystemExit("build failed:\n" + (r.stdout + r.stderr)[-3000:])
        r = subprocess.run([exe, ai], capture_output=True, text=True, timeout=120)   # (a lock nobody gives back: an error, no endless wait)
        print("%s: %s" % (base, r.stdout.strip() or "no result (exit code %d)" % r.returncode))
        return r.returncode


def layout():
    """0 when write_ai leaves the header's byte 5 at 0."""
    head = 0x1000
    xex = b"XEX2" + bytes(4) + head.to_bytes(4, "big") + bytes(head - 12 + enemyclone.AI_OFFSET + enemyclone.AI_SIZE)
    at = head + enemyclone.AI_OFFSET
    bad = [m for m in enemyclone.AI_MODES if enemyclone.write_ai(xex, m, b"\xff" * 64)[at + 5]]
    print("the header's byte 5 in the file: %s" % ("FAIL, not 0 for %s" % bad if bad else "0"))
    return bool(bad)


def pages():
    """0 when no DLC enemy's XEX lists a page at or past the AI area (those can be read only); skipped without the DLC."""
    import struct
    from hodlib import library
    n = bad = 0
    for d, _, files in os.walk(library.CONTENT):
        for name in files:
            if not (name.lower().startswith("dll_") and name.lower().endswith(".dll") and
                    os.path.basename(d).lower() == "enemy"):
                continue
            with open(os.path.join(d, name), "rb") as f:
                x = f.read(0x20000)
            if x[:4] != b"XEX2":
                continue
            sec = struct.unpack_from(">I", x, 0x10)[0]
            flags, count = struct.unpack_from(">I", x, sec + 0x10C)[0], struct.unpack_from(">I", x, sec + 0x180)[0]
            listed = sum(struct.unpack_from(">I", x, sec + 0x184 + 24 * i)[0] >> 4 for i in range(count))
            n += 1
            if listed * (0x1000 if flags & 0x10000000 else 0x10000) > enemyclone.AI_OFFSET:
                bad += 1
                print("FAIL %s lists pages past the AI area's start" % name)
    print("pages listed by %d DLC enemies: %s" % (n, "FAIL" if bad else "none past the AI area's start") if n else
          "the DLC's page lists: skipped (no DLC here)")
    return bool(bad)


def main():
    engine = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else HERE
    return int(run("DLL_FCzombi", engine) | run("DLL_FCskl", engine) | run("DLL_Ryukotsu", engine) | layout() | pages())


if __name__ == "__main__":
    sys.exit(main())
