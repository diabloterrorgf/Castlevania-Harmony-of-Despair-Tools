r"""Offline checks of the HoD proxy's "stage-list-99" (Select a Chapter holds 99 entries, docs/research/DLC_99_AND_HODPATCH.md
§7.2 and §11.3 step 5): the site table in tools/hodproxy/stagelist.h against HarmonyRecomp v0.6.0's harmonyrecomp.exe (each
form counted in its function's unwind range, as the proxy counts it), the wiring in hodproxy.cpp, hub.h and the Mod
Loader, then tools/hodproxy/test_stagelist.cpp built with the portable clang and run.

usage: .venv/Scripts/python.exe -I tools/hodlib/test_stagelist.py"""
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from hodlib import gamefiles  # noqa: E402
EXE = gamefiles.STOCK_EXE
MAP = os.path.join(gamefiles.STOCK, "harmonyrecomp.map")
out = []


def ok(what, cond, detail=""):
    out.append((what, bool(cond), detail))


src = open(os.path.join(TOOLS, "hodproxy", "stagelist.h"), encoding="utf-8").read()
rows = re.findall(r'\{0x([0-9A-F]{8}), \{([^}]*)\}, (\d+), (\d+), 0x([0-9A-F]+), 0x([0-9A-F]+), (\d+), "([^"]*)"\}', src)
ok("stagelist.h: the site table parses (29 rows)", len(rows) == 29, len(rows))
table = []
for g, bs, n, at, fr, to, cnt, what in rows:
    b = bytes(int(x, 16) for x in bs.split(","))
    table.append((int(g, 16), b, int(n), int(at), int(fr, 16), int(to, 16), int(cnt), what))
    ok("row sub_%s %s: its length and old immediate agree" % (g, what),
       len(b) == int(n) and struct.unpack_from("<I", b, int(at))[0] == int(fr, 16), b.hex())
ok("the table writes 33 immediates", sum(r[6] for r in table) == 33)

# ---------------------------------------------------------------- the reference exe: each form counted in its function
if os.path.exists(EXE) and os.path.exists(MAP):
    sys.path.insert(0, os.path.join(TOOLS, "hodproxy"))
    import gen_hubmasks as G   # noqa: E402  (its PE reader and map parser)
    pe = G.Pe(EXE)
    d = pe.data
    peo = struct.unpack_from("<I", d, 0x3C)[0]
    exc = struct.unpack_from("<II", d, peo + 24 + 112 + 3 * 8)   # IMAGE_DIRECTORY_ENTRY_EXCEPTION
    o = pe.off(exc[0])
    pdata = {}
    for i in range(exc[1] // 12):
        b, e, _u = struct.unpack_from("<III", d, o + 12 * i)
        pdata[b] = e
    funcs = G.map_rvas(MAP, pe.base)
    for g in sorted({r[0] for r in table}):
        rva = funcs[g][0]
        end = pdata.get(rva)
        ok("sub_%08X: an unwind entry starts at its host entry" % g, end is not None)
        if end is None:
            continue
        code = d[pe.off(rva):pe.off(rva) + end - rva]
        for _g, b, _n, at, fr, to, cnt, what in (r for r in table if r[0] == g):
            hits = [m.start() for m in re.finditer(re.escape(b).join([b"(?=", b")"]), code)]
            ok("sub_%08X %s (%s): %d in its unwind range, as the table says" % (g, what, b.hex(), cnt),
               len(hits) == cnt and all(h >= 16 for h in hits), hits)
else:
    print("(no HarmonyRecomp v0.6.0 exe and map in recomps\\gamefiles\\stock_v060: the table is not checked against them)")

# ---------------------------------------------------------------- the wiring
cpp = open(os.path.join(TOOLS, "hodproxy", "hodproxy.cpp"), encoding="utf-8").read()
ok("hodproxy.cpp: stagelist runs before the hub's jumps, when HOD_FEATURES names it or stagelist.keep is there",
   re.search(r"if \(stagelist_wanted\(&sl_why\)\) \{[^}]*stagelist::boot\(g_get, g_disp\);\s*\}\s*\n\s*hub::boot\(", cpp))
hub = open(os.path.join(TOOLS, "hodproxy", "hub.h"), encoding="utf-8").read()
ok("hub.h: the hub leaves the host-side id to hodproxy.cpp", 'id != "stage-list-99"' in hub)
mods = open(os.path.join(TOOLS, "modloader", "hodmods.py"), encoding="utf-8").read()
ok("hodmods.py: STAGELIST_MARK is stagelist.h's kMark", 'STAGELIST_MARK = b"hodstagelist99 1"' in mods and
   'kMark[] = "hodstagelist99 1"' in src)
ml = open(os.path.join(TOOLS, "modloader", "modloader.py"), encoding="utf-8").read()
ok("modloader.py: Start names stage-list-99 for more than 32 list entries", '"stage-list-99"' in ml)

# ---------------------------------------------------------------- the C++ harness
CLANG = os.path.join(ROOT, "toolchain", "clang+llvm-20.1.8-x86_64-pc-windows-msvc", "bin", "clang++.exe")
if os.path.exists(CLANG):
    bd = tempfile.mkdtemp()
    try:
        exe = os.path.join(bd, "t.exe")
        cmd = 'call "%s" >nul && "%s" -O1 -std=c++20 -D_CRT_SECURE_NO_WARNINGS -I"%s" "%s" -o "%s"' % (
            os.path.join(TOOLS, "vsenv.cmd"), CLANG, os.path.join(TOOLS, "hodproxy"),
            os.path.join(TOOLS, "hodproxy", "test_stagelist.cpp"), exe)
        bat = os.path.join(bd, "build.cmd")
        with open(bat, "w") as f:
            f.write("@echo off\n" + cmd + "\n")
        r = subprocess.run(["cmd", "/c", bat], capture_output=True, text=True)
        ok("the stagelist harness builds", r.returncode == 0, (r.stdout + r.stderr)[-1500:])
        if r.returncode == 0:
            r = subprocess.run([exe], cwd=bd, capture_output=True, text=True, timeout=60)
            for ln in r.stdout.splitlines():
                if ln.startswith(("ok  ", "FAIL")):
                    ok("proxy: " + ln[5:], ln.startswith("ok"))
            ok("the stagelist harness ran to the end", r.returncode == 0 and "passed" in r.stdout, r.stdout[-800:])
    finally:
        shutil.rmtree(bd, ignore_errors=True)
else:
    print("(no portable clang: the proxy harness is skipped)")

bad = [o for o in out if not o[1]]
for what, good, detail in out:
    print("%s  %s%s" % ("ok  " if good else "FAIL", what, ("  (%s)" % (detail,)) if detail and not good else ""))
print("%d/%d" % (len(out) - len(bad), len(out)))
sys.exit(1 if bad else 0)
