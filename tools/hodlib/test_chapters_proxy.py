r"""Offline checks of the HoD proxy's "chapters" feature (chapters 33-99 in single player,
docs/research/DLC_99_AND_HODPATCH.md §11.3 step 3): builds tools/hodproxy/test_chapters.cpp with the portable clang and
runs it, and checks the hook rows in features.h against the fingerprints of HarmonyRecomp v0.6.0 (gen_hubmasks.py's tables).

usage: .venv/Scripts/python.exe -I tools/hodlib/test_chapters_proxy.py"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(TOOLS)
out = []


def ok(what, cond, detail=""):
    out.append((what, bool(cond), detail))


# ---------------------------------------------------------------- the rows: every chapters hook in features.h
feats = open(os.path.join(TOOLS, "hodproxy", "features.h"), encoding="utf-8").read()
rows = re.findall(r'\{"chapters", 0x([0-9A-F]{8}), 0x([0-9A-F]+), 0x([0-9A-F]{16})ull, (\d+), &chapters::(\w+)', feats)
want = {"822251E0": "cleared", "82225238": "unlocked", "82479998": "task", "82593438": "stage_start",
        "82415780": "panel", "8259E7B8": "save_request", "8259CC08": "save_write", "8259CF98": "save_load",
        "8247FE00": "title_made", "824073A0": "lobby", "8240B700": "lobby"}
ok("features.h: the chapters feature hooks the eleven functions of §11 and the save's points",
   {g: fn for g, _s, _f, _o, fn in rows} == want, rows)
ok("features.h: chapters.h is included with the behaviour engine (it uses the store's content root)",
   re.search(r'#ifdef HOD_FEATURE_BEHAVIOUR\s*\n#include "roster.h"[^\n]*\n#include "chapters.h"', feats))
masks = open(os.path.join(TOOLS, "hodproxy", "hubmasks.h"), encoding="utf-8").read()
for g, size, fnv, _o, fn in rows:
    m = re.search(r"\{0x%s, 0x%s, " % (g, size.upper()), masks, re.I)
    ok("hubmasks.h has sub_%s (%s): run gen_hubmasks.py after adding a hook" % (g, fn), m)
# the same function hooked by another feature: same size and fingerprint (one host function)
for g, size, fnv, _o, fn in rows:
    others = set(re.findall(r'\{"[\w-]+", 0x%s, 0x([0-9A-F]+), 0x([0-9A-F]{16})ull' % g, feats))
    ok("features.h: every row on sub_%s agrees on its size and fingerprint" % g, others == {(size, fnv)}, others)

# ---------------------------------------------------------------- the C++ harness
CLANG = os.path.join(ROOT, "toolchain", "clang+llvm-20.1.8-x86_64-pc-windows-msvc", "bin", "clang++.exe")
if os.path.exists(CLANG):
    bd = tempfile.mkdtemp()
    try:
        exe = os.path.join(bd, "t.exe")
        cmd = 'call "%s" >nul && "%s" -O1 -std=c++20 -D_CRT_SECURE_NO_WARNINGS -I"%s" "%s" -o "%s"' % (
            os.path.join(TOOLS, "vsenv.cmd"), CLANG, os.path.join(TOOLS, "hodproxy"),
            os.path.join(TOOLS, "hodproxy", "test_chapters.cpp"), exe)
        bat = os.path.join(bd, "build.cmd")
        with open(bat, "w") as f:
            f.write("@echo off\n" + cmd + "\n")
        r = subprocess.run(["cmd", "/c", bat], capture_output=True, text=True)
        ok("the chapters harness builds", r.returncode == 0, (r.stdout + r.stderr)[-1500:])
        if r.returncode == 0:
            r = subprocess.run([exe], cwd=bd, capture_output=True, text=True, timeout=60)
            for ln in r.stdout.splitlines():
                if ln.startswith(("ok  ", "FAIL")):
                    ok("proxy: " + ln[5:], ln.startswith("ok"))
            ok("the chapters harness ran to the end", r.returncode == 0 and "passed" in r.stdout, r.stdout[-800:])
    finally:
        shutil.rmtree(bd, ignore_errors=True)
else:
    print("(no portable clang: the proxy harness is skipped)")

bad = [o for o in out if not o[1]]
for what, good, detail in out:
    print("%s  %s%s" % ("ok  " if good else "FAIL", what, ("  (%s)" % (detail,)) if detail and not good else ""))
print("%d/%d" % (len(out) - len(bad), len(out)))
sys.exit(1 if bad else 0)
