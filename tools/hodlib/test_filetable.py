r"""Offline checks of the game's file table raise (8,192 file records instead of 2,048; T-api-file-table-raise,
OPENHOD_LIMITS.md C6), the third part of the "Bigger sound and object memory" game mod (sound-heap,
tools/make_hodmods.py file_table_parts): its two writes against HarmonyRecomp v0.6.0's harmonyrecomp.exe (each form counted
in its function's unwind range, in both v0.6.0 builds here), the guest code the raise rests on (the default.xex image:
the constructor's count, the vectors' heap, heap A's size, the boot order), the built tools/modloader/mods/sound-heap.hodmod
(option, group, late check) and the Mod Loader's plan for it, OpenHoD's side (no File table choice, the fork row named),
and that the HoD proxy no longer does it.

usage: .venv/Scripts/python.exe -I tools/hodlib/test_filetable.py"""
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
import make_hodmods as M   # noqa: E402
from hodlib import gamefiles, hodmod   # noqa: E402

BUILDS = [gamefiles.STOCK, gamefiles.STOCK_TAG] if gamefiles.OLD_BUILD else []   # (the writes are the stock build's)
IMAGE = os.path.join(ROOT, "work", "re", "default_image.bin")
MOD = os.path.join(TOOLS, "modloader", "mods", "sound-heap.hodmod")
out = []


def ok(what, cond, detail=""):
    out.append((what, bool(cond), detail))


# ---------------------------------------------------------------- the write table (make_hodmods.py)
rows = {wid: (func, bytes.fromhex(aob.replace(" ", "")), off, expect, write)
        for wid, func, aob, off, expect, write, _what in M.FILE_TABLE_WRITES}
ok("make_hodmods: two writes, heap A first (the game makes it before the table)", list(rows) == ["heap-a", "records"],
   list(rows))
ok("make_hodmods: the counts", (M.FILE_TABLE_STOCK, M.FILE_TABLE_NEW) == (2048, 8192))
h, r = rows.get("heap-a"), rows.get("records")
if h and r:
    ok("heap-a: sub_82220BD8, its old immediate 4 MiB in the form, new 8 MiB",
       h[0] == 0x82220BD8 and struct.unpack_from("<I", h[1], h[2])[0] == 0x400000 == struct.unpack("<I", bytes.fromhex(h[3]))[0]
       and struct.unpack("<I", bytes.fromhex(h[4]))[0] == 0x800000, h)
    ok("records: sub_82221030, its old immediate 0x800 in the form, new 0x2000",
       r[0] == 0x82221030 and struct.unpack_from("<I", r[1], r[2])[0] == 0x800 == struct.unpack("<I", bytes.fromhex(r[3]))[0]
       and struct.unpack("<I", bytes.fromhex(r[4]))[0] == 0x2000, r)
    need = M.FILE_TABLE_NEW * (0x34 + 0x90)
    ok("8192 records (%d KiB) fit in the 4 MiB heap A grows by, with the stock table's room besides" % (need >> 10),
       need - M.FILE_TABLE_STOCK * (0x34 + 0x90) < (0x800000 - 0x400000))

# ---------------------------------------------------------------- the guest code (default.xex image)
if os.path.exists(IMAGE):
    import ppc   # noqa: E402

    def ins(a):
        p = ppc.dis(a, count=1, end=a + 4).split(None, 2)
        return (p[1] + " " + p[2]) if len(p) > 2 else p[1]
    ok("0x822210EC: li r4, 0x800 (the table's count)", ins(0x822210EC) == "li r4, 0x800", ins(0x822210EC))
    ok("0x822210F0: the call to the table's constructor sub_825B45E0", ins(0x822210F0) == "bl 0x825b45e0")
    ok("0x82220E04: lis r4, 0x40 (heap A's 4 MiB)", ins(0x82220E04) == "lis r4, 0x40", ins(0x82220E04))
    ok("0x82220E08: heap A = 0x8291A148", ins(0x82220E08) == "addi r3, r11, -0x5eb8")
    ok("0x82220E24: heap A is the allocator table's slot +0x20", ins(0x82220E24) == "stw r3, 0x20(r31)")
    ok("0x82221040: the boot setup makes the heaps first (bl sub_82220BD8), before the table: the late check is heap A's",
       ins(0x82221040) == "bl 0x82220bd8", ins(0x82221040))
    ctor = ppc.dis(0x825B45E0)
    ok("sub_825B45E0: the count is stored at +0", "stw      r4, 0(r3)" in ctor)
    for f, size in ((0x825B6638, "0x34"), (0x825B69B8, "0x90")):
        body = ppc.dis(f)
        ok("sub_%08X: the %s-byte vector grows from slot +0x20 (heap A)" % (f, size),
           re.search(r"mulli +r24, r11, %s\n.*\n.*\n.*\n.*lwz +r3, 0x20\(r11\)\n.*bl +0x825fc4b0" % size, body),
           f)
    ok("ppc: sub_825B45E0 has one caller (the boot code)", [hex(c[0] if isinstance(c, tuple) else c)
                                                            for c in ppc.callers(0x825B45E0)] == ["0x822210f0"])
    with open(IMAGE, "rb") as f:
        img = f.read()
    base = 0x82000000
    # (the image is taken after boot: there heap A's fields are set; the late check reads the same two)
    ok("heap A in the image after boot: +0x0C its size 4 MiB (big-endian), +0x24 its base set",
       img[0x8291A154 - base:0x8291A158 - base] == bytes.fromhex("00400000")
       and img[0x8291A16C - base:0x8291A170 - base] != bytes(4))
else:
    print("(no work\\re\\default_image.bin: the guest code is not checked)")

# ---------------------------------------------------------------- the late check's fields before boot (default.xex)
XEX, HODXEX = os.path.join(ROOT, "game", "game-data", "default.xex"), os.path.join(TOOLS, "bin", "hodxex.exe")
if os.path.exists(XEX) and os.path.exists(HODXEX):
    import subprocess
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        raw = os.path.join(td, "xex.bin")
        rc = subprocess.run([HODXEX, XEX, raw], capture_output=True).returncode
        xb = open(raw, "rb").read() if rc == 0 and os.path.exists(raw) else b""
    ok("default.xex unpacked (tools/bin/hodxex.exe)", len(xb) > 0x91A170)
    ok("heap A (0x8291A148..0x8291A178) is zero in default.xex (bss): its size and base are set only by its ctor, "
       "so the late check can't fire on a timely start", xb[0x91A148:0x91A178] == bytes(0x30))
else:
    print("(no game\\game-data\\default.xex or tools\\bin\\hodxex.exe: heap A's bss is not checked)")

# ---------------------------------------------------------------- the reference exes: each form once in its function
sys.path.insert(0, os.path.join(TOOLS, "hodproxy"))
import gen_hubmasks as G   # noqa: E402  (its PE reader and map parser)
checked = 0
for d in BUILDS:
    exe, mp = os.path.join(d, "harmonyrecomp.exe"), os.path.join(d, "harmonyrecomp.map")
    if not (os.path.exists(exe) and os.path.exists(mp)):
        continue
    checked += 1
    name = os.path.basename(d)
    pe = G.Pe(exe)
    data = pe.data
    peo = struct.unpack_from("<I", data, 0x3C)[0]
    exc = struct.unpack_from("<II", data, peo + 24 + 112 + 3 * 8)   # IMAGE_DIRECTORY_ENTRY_EXCEPTION
    o = pe.off(exc[0])
    pdata = {}
    for i in range(exc[1] // 12):
        b, e, _u = struct.unpack_from("<III", data, o + 12 * i)
        pdata[b] = e
    funcs = G.map_rvas(mp, pe.base)
    for wid, (g, b, _off, _expect, _write) in rows.items():
        rva = funcs[g][0]
        end = pdata.get(rva)
        ok("%s sub_%08X: an unwind entry starts at its host entry" % (name, g), end is not None)
        if end is None:
            continue
        code = data[pe.off(rva):pe.off(rva) + end - rva]
        hits = [m.start() for m in re.finditer(re.escape(b).join([b"(?=", b")"]), code)]
        ok("%s sub_%08X %s: once in its unwind range, past its first 16 bytes" % (name, g, wid),
           len(hits) == 1 and hits[0] >= 16, hits)
if not checked:
    print("(no HarmonyRecomp v0.6.0 exe and map in recomps\\gamefiles\\stock_v060: the forms are not checked against them)")

# ---------------------------------------------------------------- the built mod
sh = hodmod.Patch(MOD)
ok("sound-heap.hodmod: version 6, the file table among its limits", sh.m["version"] == 6 and "2048 loaded files" in sh.m["summary"],
   sh.m["version"])
opt = next((o for o in sh.m["options"] if o["id"] == "files"), None)
ok("option files: default 8192, choices 2048 (the game's) and 8192",
   opt and opt["default"] == "8192" and [c["value"] for c in opt["choices"]] == ["2048", "8192"], opt)
ok("the mod touches file-table-size", "file-table-size" in sh.m["touches"])
grp = next((g for g in sh.m["groups"] if g["id"] == "file-table"), None)
ok("group file-table: early, the older PC build only, all or nothing, both writes",
   grp and grp["when"] == "early" and grp["families"] == ["harmonyrecomp"] and grp["all_or_nothing"]
   and [w["id"] for w in grp["writes"]] == ["file-table/heap-a", "file-table/records"], grp and grp["families"])
if grp:
    for w in grp["writes"]:
        wid = w["id"].split("/")[1]
        ok("%s: a value only for files=8192 (2048 writes nothing)" % w["id"],
           [(c, v.hex()) for c, v in w["values"]] == [([("files", "8192")], rows[wid][4])], w["values"])
    late = grp["late_if_set"] or {}
    ok("group file-table: late if heap A's size (0x8291A154) is set; its base (0x8291A16C) must follow",
       late.get("guest") == 0x8291A154 and late.get("then_nonzero") == 0x8291A16C and late.get("size") == 4, late)

# ---------------------------------------------------------------- the Mod Loader's plan (HarmonyRecomp v0.6.0)
exe = gamefiles.OLD_EXE
if os.path.exists(exe):
    def ft(chosen):
        res = hodmod.check(sh, exe, chosen=chosen)
        return res["status"], [(w[0], w[1], w[3].hex()) for w in res["plan"]["early"] if w[4] == "file-table"]
    st, ws = ft({})
    ok("plan, default: both writes (heap A first)", st == "compatible" and [(w[0], w[2]) for w in ws] ==
       [("file-table/heap-a", "00008000"), ("file-table/records", "00200000")], ws)
    ok("plan: at the RVAs Reserve 369 found (0x14F19B, 0x1500BE)", [w[1] for w in ws] == [0x14F19B, 0x1500BE], ws)
    st, ws = ft({"files": "2048"})
    ok("plan, files 2048: no file-table write", st == "compatible" and ws == [], ws)
else:
    print("(no recomps\\gamefiles\\stock_v060\\game\\harmonyrecomp.exe: the plan is not checked)")

# ---------------------------------------------------------------- OpenHoD: the fork's own table, no older PC build writes
saved = (hodmod._fork_host, hodmod.heap_grows_for, hodmod.fork_file_table_grows)
try:
    hodmod._fork_host = lambda p: True
    hodmod.heap_grows_for = lambda p: False
    ok("OpenHoD (no heap-grow): no File table choice, the sizes stay",
       [o["id"] for o in hodmod.shown_options(sh, "x.exe")] == ["size", "objects"])
    hodmod.heap_grows_for = lambda p: True
    ok("OpenHoD heap-grow: no choices", hodmod.shown_options(sh, "x.exe") == [])
    hodmod.fork_file_table_grows = lambda p, f=None: False
    ok("OpenHoD: the status names the fork row while its table stays 2048",
       "T-recomp-fork-limit-file-table" in hodmod.fork_file_table_note("x.exe") and "2048" in hodmod.fork_file_table_note("x.exe"))
    hodmod.fork_file_table_grows = lambda p, f=None: f != hodmod.FORK_FILE_TABLE_ANY
    ok("OpenHoD with file-table-grow: the status says it holds 16384", "16384 files by itself" in hodmod.fork_file_table_note("x.exe"))
    hodmod.fork_file_table_grows = lambda p, f=None: True
    ok("OpenHoD with file-table-any: the status says it grows", "file table grows by itself" in hodmod.fork_file_table_note("x.exe"))
    hodmod._fork_host = lambda p: False
    ok("the older PC build: every choice shown", [o["id"] for o in hodmod.shown_options(sh, "x.exe")] == ["size", "objects", "files"])
finally:
    hodmod._fork_host, hodmod.heap_grows_for, hodmod.fork_file_table_grows = saved

# ---------------------------------------------------------------- the HoD proxy no longer does it; its guard stays
cpp = open(os.path.join(TOOLS, "hodproxy", "hodproxy.cpp"), encoding="utf-8").read()
ok("hodproxy.cpp: no file-table boot (the mod does it)", "filetable" not in cpp)
ok("tools/hodproxy/filetable.h is gone", not os.path.exists(os.path.join(TOOLS, "hodproxy", "filetable.h")))
art = open(os.path.join(TOOLS, "hodproxy", "behaviour", "bh_art.h"), encoding="utf-8").read()
ok("bh_art.h: the guard still reads the table's count from +0 (it follows the raise, mod on or off)",
   "uint32_t cap = rd(b, fm)" in art and "cap > 0x10000" in art)

bad = [o for o in out if not o[1]]
for what, good, detail in out:
    print("%s  %s%s" % ("ok  " if good else "FAIL", what, ("  (%s)" % (detail,)) if detail and not good else ""))
print("%d/%d" % (len(out) - len(bad), len(out)))
sys.exit(1 if bad else 0)
