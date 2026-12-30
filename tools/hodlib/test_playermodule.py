"""Nathan's player module host library (hodlib/playermodule.py).

  .venv/Scripts/python.exe -I tools/hodlib/test_playermodule.py [--build]
Always: the codegen manifest and function list, the call table placement (accepted at 0x836C0000, refused on every
kind of collision: image, 64 KB-rounded table, code range), the PE section / image size / thunk margin readers on a
synthetic XEX2 (malformed ones refused), checkout_ranges on a synthetic checkout, and the build's early refusals
(Dojutsu, no game runtime, a busy build folder). With the development checkout: the placement against
every module that checkout generates. With --build, the clone tools (codegen, build tree, MSVC), package 15's
dllSimon.dll and tools/bin/hodxex.exe: a real build into work/player_modules/test_out (the game folder is only read;
test_out and test_work are removed afterwards).
"""
import os
import shutil
import struct
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
REPO = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from hodlib import modulelib  # noqa: E402
from hodlib import gamefiles  # noqa: E402
from hodlib import playermodule as pm  # noqa: E402

FAILS = []
E = pm.PlayerModuleError


def check(ok, what):
    print("%s  %s" % ("ok  " if ok else "FAIL", what))
    if not ok:
        FAILS.append(what)


def raises(fn, what, text=""):
    try:
        fn()
    except E as e:
        check(text in str(e), "%s (%s)" % (what, e))
        return
    check(False, "%s (no error)" % what)


def manifest():
    m = pm.manifest_text("0.8.0.0")
    check('guest_path = "data/player/dlltest12.dll"' in m and 'file_path = "dllTest12.dll"' in m
          and 'out_directory_path = "generated/dlltest12"' in m, "manifest: the player module's guest path and files")
    check('sdk_version = "0.8.0.0"' in m and 'file_path = "default.xex"' in m and '"entry_config.toml"' in m,
          "manifest: SDK version and the entrypoint")
    check('includes = ["module_functions.toml"]' in m and "dll/enemy" not in m and "region" not in m,
          "manifest: the function list, no enemy path, no table region")
    check("function_table_region_base = 0x8A000000" in pm.manifest_text("0.10.0", region="function_table_region_base"
                                                                         " = 0x8A000000\n"), "manifest: a region line")
    check(pm.MODULES_LINE == "module data/player/dlltest12.dll|dlltest12.dll|" + modulelib.list_path(modulelib.module_file("dlltest12")),
          "the modules.txt line the proxy accepts")
    f = pm.functions_text()
    check(f.startswith("[functions]\n") and all("0x%08X = {}" % a in f for a in
                                                (0x836E4018, 0x836EC000, 0x836EC04C, 0x836EC098)),
          "function list: the character-id function and the three .nathan entry points")
    check("0x836F4018 = {}" in pm.functions_text(image_base=0x836D0000), "function list moves with the image base")
    code = "DEFINE_REX_FUNC(sub_836E4018)\nDEFINE_REX_FUNC(sub_836EC000)\nDEFINE_REX_FUNC(sub_836EC098)\n"
    check(pm.missing_functions(code) == ["sub_836EC04C"], "a function codegen did not make is named")


def placement():
    t = pm.placement(pm.IMAGE_BASE, 0x80000, 0x1BED4)
    check(t == (0x83740000, 0x83797DA8, 0x837A0000), "table right after the image: 0x%08X-0x%08X (allocated to "
          "0x%08X)" % t)
    check(pm.table_size(0x1BED4) == 0x57DA8, "table size (.text + 0x10000 thunk reserve) x 2")
    check(pm.alloc_end(0x83797DA8) == 0x837A0000 and pm.alloc_end(0x837A0000) == 0x837A0000,
          "the allocation rounds up to 64 KB")
    check(0x83800000 - t[2] == 0x60000, "0x60000 bytes to spare before the first shot module")
    # the enemy layout's table (image base + enemyclone.TABLE_OFFSET 0xA0000) would also be free
    lo, hi = 0x836C0000 + 0xA0000, 0x836C0000 + 0xA0000 + 0x57DA8
    check(not any(a < hi and b > lo for a, b, _ in pm.V060_RANGES), "the enemy layout's table 0x%08X-0x%08X is free too"
          % (lo, hi))
    raises(lambda: pm.placement(0x83630000, 0x80000, 0x1BED4), "image on dllfuma's refused", "player module images")
    raises(lambda: pm.placement(0x83760000, 0x80000, 0x1BED4), "table into the shot modules refused",
           "call table 0x837E0000")
    raises(lambda: pm.placement(0x836C0000, 0x80000, 0x60000), "a too large table refused", "shot module images")
    raises(lambda: pm.placement(0x836C0000, 0x7F000, 0x1BED4), "unaligned table refused", "aligned")
    raises(lambda: pm.placement(0x8D2A0000, 0x80000, 0x1000), "image on the packed tables refused", "call table")
    raises(lambda: pm.placement(pm.IMAGE_BASE, 0x80000, 0x1BED4, [(0x83790000, 0x837A0000, "x")]),
           "table on a given range refused", "overlaps x")
    raises(lambda: pm.placement(pm.IMAGE_BASE, 0x80000, 0x1BED4, [(0x83798000, 0x837A0000, "past the end")]),
           "a range inside the rounded-up allocation refused", "overlaps past the end")
    raises(lambda: pm.placement(pm.IMAGE_BASE, 0x80000, 0x1BED4, [], code_ranges=[(0x836F0000, 0x83700000, "y")]),
           "the code range (.text + the thunk reserve) on another module's refused", "code range 0x836D0000-0x836FBED4")
    raises(lambda: pm.placement(0x836B0000, 0x10000, 0x1000, [], text_va=0), "code just after dllfuma's image refused",
           "code of the player module images")
    check(pm.placement(pm.IMAGE_BASE, 0x80000, 0x1BED4, [], code_ranges=[(0x836FBED4, 0x83700000, "z")])[0]
          == 0x83740000, "a code range right after the thunk reserve is free")


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="\n") as f:
        f.write(text)


def checkout():
    tmp = tempfile.mkdtemp()
    try:   # (a synthetic checkout: a DEFINES line belongs to its own block only)
        write(os.path.join(tmp, "out", "build", "win-amd64-release", "build.ninja"),
              "build CMakeFiles/x.dir/generated/a/a_recomp.0.cpp.obj: CXX_COMPILER a.cpp\n"
              "  FLAGS = -O2\n\n"
              "build CMakeFiles/y.dir/other.cpp.obj: CXX_COMPILER other.cpp\n"
              "  DEFINES = -DREX_FUNC_TABLE_BASE=0x8E000000\n\n"
              "build CMakeFiles/z.dir/generated/b/b_recomp.0.cpp.obj: CXX_COMPILER b.cpp\n"
              "  DEFINES = -DREX_FUNC_TABLE_BASE=0x8D000000\n")
        write(os.path.join(tmp, "generated", "a", "a_init.h"), "#define REX_IMAGE_BASE 0x83000000\n#define "
              "REX_IMAGE_SIZE 0x80000\n#define REX_CODE_BASE 0x83010000\n#define REX_CODE_SIZE 0x1000\n")
        write(os.path.join(tmp, "generated", "b", "b_init.h"), "#define REX_IMAGE_BASE 0x83100000\n#define "
              "REX_IMAGE_SIZE 0x80000\n#define REX_CODE_BASE 0x83110000\n#define REX_CODE_SIZE 0x2000\n")
        r = pm.checkout_ranges(tmp)
        check((0x83080000, 0x83080000 + pm.table_size(0x1000), "a call table") in r,
              "checkout: a block without DEFINES keeps the default table (not the next block's)")
        check((0x8D000000, 0x8D000000 + pm.table_size(0x2000), "b call table") in r,
              "checkout: a block's own REX_FUNC_TABLE_BASE")
        check(pm.checkout_code_ranges(tmp) == [(0x83010000, 0x83021000, "a code"), (0x83110000, 0x83122000, "b code")],
              "checkout: code ranges (code + the thunk reserve)")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    co = gamefiles.CHECKOUT
    r = pm.checkout_ranges(co)
    if not r:
        print("(no older PC build checkout with generated sources: the checkout placement check was skipped)")
        return
    names = {w for _, _, w in r}
    check("dllsimon image" in names and "dllsimon call table" in names and "dllfuma image" in names,
          "checkout: %d ranges, dllsimon's and dllfuma's among them" % len(r))
    c = pm.checkout_code_ranges(co)
    check(pm.placement(pm.IMAGE_BASE, 0x80000, 0x1BED4, list(pm.V060_RANGES) + r, 0x10000,
                       list(pm.V060_CODE_RANGES) + c)[0] == 0x83740000,
          "checkout: the image, table and code range touch no module the checkout generates")
    check(all(any(a >= lo and b <= hi for lo, hi, _ in pm.V060_RANGES) for a, b, _ in r),
          "checkout: every module range lies inside V060_RANGES")
    check(len(c) > 0 and all(any(a >= lo and b <= hi for lo, hi, _ in pm.V060_CODE_RANGES) for a, b, _ in c),
          "checkout: %d code ranges, each inside V060_CODE_RANGES" % len(c))


def fake_xex(text_size=0x1BED4, nathan=True, pages=(5, 3)):
    pe_off, sec_off = 0x1000, 0x100
    pe = bytearray(0x400)
    pe[0:2] = b"MZ"
    struct.pack_into("<I", pe, 0x3C, 0x80)
    pe[0x80:0x84] = b"PE\0\0"
    secs = [(b".rdata", 0x1000, 0xF000), (b".text", 0x10000, text_size)] + ([(b".nathan", 0x2C000, 0x200)] if nathan else [])
    struct.pack_into("<H", pe, 0x86, len(secs))
    struct.pack_into("<H", pe, 0x94, 0xE0)
    s = 0x80 + 24 + 0xE0
    for i, (n, va, vs) in enumerate(secs):
        pe[s + 40 * i:s + 40 * i + 8] = n.ljust(8, b"\0")
        struct.pack_into("<II", pe, s + 40 * i + 8, vs, va)
    x = bytearray(pe_off) + pe
    x[0:4] = b"XEX2"
    struct.pack_into(">I", x, 8, pe_off)
    struct.pack_into(">I", x, 0x10, sec_off)
    struct.pack_into(">I", x, sec_off + 4, 0x80000)
    struct.pack_into(">I", x, sec_off + 0x180, len(pages))
    for i, n in enumerate(pages):   # (page count << 4 | section type; 24 bytes each with the digest)
        struct.pack_into(">I", x, sec_off + 0x184 + 24 * i, n << 4 | (i + 1))
    return bytes(x)


def sections():
    x = fake_xex()
    s = pm.pe_sections(x)
    check(s[".text"] == (0x10000, 0x1BED4) and s[".nathan"] == (0x2C000, 0x200), "PE sections of a synthetic XEX2")
    check(pm.xex_image_size(x) == 0x80000, "image size: page descriptors (5 + 3 pages) x 64 KB")
    raises(lambda: pm.xex_image_size(fake_xex(pages=(5, 2))), "page descriptors disagreeing with the security info "
           "refused", "0x70000")
    check(pm.thunk_margin(s) == 75, "thunk margin before .nathan: 0x12C bytes / 4 = 75")
    check(pm.thunk_margin(pm.pe_sections(fake_xex(nathan=False))) == pm.THUNK_RESERVE // 4,
          "thunk margin without a section after .text: the whole reserve")
    raises(lambda: pm.pe_sections(b"XEX1" + x[4:]), "not an XEX2 refused", "XEX2")
    y = bytearray(x)
    y[0x1000:0x1002] = b"\0\0"
    raises(lambda: pm.pe_sections(bytes(y)), "a compressed image refused", "not plain")
    raises(lambda: pm.pe_sections(b"XEX2"), "a truncated header refused", "malformed")
    raises(lambda: pm.pe_sections(x[:0x1100]), "a truncated section table refused", "malformed")
    raises(lambda: pm.xex_image_size(x[:0x290]), "truncated page descriptors refused", "page descriptors run past")
    raises(lambda: pm.xex_image_size(x[:0x20]), "a truncated security info refused", "malformed")
    built = os.path.join(REPO, "work", "nathan_module", "dllTest12.dll")
    if os.path.isfile(built):
        with open(built, "rb") as f:
            b = f.read()
        s = pm.pe_sections(b)
        check(s.get(".text") == (0x10000, 0x1BED4) and s.get(".nathan", (0,))[0] == 0x2C000
              and pm.xex_image_size(b) == 0x80000 and pm.thunk_margin(s) == 75,
              "the built dllTest12.dll: .text 0x1BED4, .nathan at 0x2C000, image 0x80000, thunk margin 75")


def refusals():
    raises(lambda: pm.build("dojutsu", "x.dll", "out"), "the dojutsu profile refused", "not supported")
    from hodlib import enemymodule
    if enemymodule.available("harmonyrecomp"):
        print("(no clone tools here: the build refusals were skipped)")
        return
    tmp = tempfile.mkdtemp()
    real = pm._game_runtime
    try:
        pm._game_runtime = lambda p, runtime=None: None
        dll = os.path.join(tmp, "m.dll")
        with open(dll, "wb") as f:
            f.write(fake_xex())
        raises(lambda: pm.build("harmonyrecomp", dll, os.path.join(tmp, "out"), work=os.path.join(tmp, "w"), log=len),
               "no game runtime: refused without allow_unchecked_runtime", "allow_unchecked_runtime")
        work = os.path.join(tmp, "w")
        write(os.path.join(work, enemymodule.BUSY), "building")
        raises(lambda: pm.build("harmonyrecomp", dll, os.path.join(tmp, "out"), work=work, allow_unchecked_runtime=True,
                                log=len), "a build folder with a fresh busy mark refused", "another build")
        check(os.path.isfile(os.path.join(work, enemymodule.BUSY)), "the busy build folder was left alone")
        raises(lambda: pm.build("harmonyrecomp", dll, os.path.join(work, "out"), work=work, allow_unchecked_runtime=True,
                                log=len), "an output folder inside the build folder refused", "inside the build")
    finally:
        pm._game_runtime = real
        shutil.rmtree(tmp, ignore_errors=True)


def busy_marks():
    """The build folder's busy mark names its process (0.10.1): a mark left by a build killed with its program (the
    Mod Loader closed during a background build) is stale at once, so the next build goes ahead (0.10.0 refused for
    3 hours: "its _building mark is fresh" for a 31-minute-old mark); a build that runs in another process, or in this
    one, keeps its folder."""
    import json
    import subprocess
    import time
    from hodlib import enemymodule, procs
    tmp = tempfile.mkdtemp(prefix="pm_busy_")
    sleeper = None
    try:
        work = os.path.join(tmp, "loader_work", "dllTest14")
        mark = os.path.join(work, enemymodule.BUSY)
        os.makedirs(work)
        check(pm._busy(work) is None, "no mark: not busy")
        write(mark, "building")   # (0.10.0's mark: no process)
        b = pm._busy(work)
        check(b and b["pid"] is None, "an older tools' mark just made: busy (for %d minutes)" % pm.BUSY_OLD_MINUTES)
        raises(lambda: pm._claim(work), "... and _claim waits for it", "older version of the tools")
        old = time.time() - 31 * 60
        os.utime(mark, (old, old))
        check(pm._busy(work) is None, "an older tools' mark 31 minutes old (the tester's): stale")
        gone = subprocess.Popen([sys.executable, "-c", "pass"])
        gone.wait()
        write(mark, json.dumps({"pid": gone.pid, "process_started": 1.0, "made": time.time()}))
        check(pm._busy(work) is None, "a fresh mark whose process is gone (closed or killed mid-build): stale")
        sleeper = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"])
        since = None
        for _ in range(100):
            since = procs.running_since(sleeper.pid)
            if since:
                break
            time.sleep(0.05)
        write(mark, json.dumps({"pid": sleeper.pid, "process_started": since, "made": time.time()}))
        b = pm._busy(work)
        check(b and b["pid"] == sleeper.pid, "a mark of a process that runs: busy (a real build elsewhere)")
        raises(lambda: pm._claim(work), "... _claim refuses its folder", "another build (process %d" % sleeper.pid)
        check(os.path.isfile(mark), "... and leaves it alone")
        write(mark, json.dumps({"pid": sleeper.pid, "process_started": since - 100, "made": time.time()}))
        check(pm._busy(work) is None, "that id with another start time (an earlier process had the id): stale")
        write(mark, json.dumps({"pid": sleeper.pid, "process_started": since,
                                "made": time.time() - (pm.BUSY_MINUTES + 1) * 60}))
        check(pm._busy(work) is None, "a running process's mark older than %d minutes: stale" % pm.BUSY_MINUTES)
        write(mark, json.dumps({"pid": os.getpid(), "process_started": procs.running_since(os.getpid()),
                                "made": time.time()}))
        check(pm._busy(work) is None, "this process's id, no build of this process in the folder: stale")
        write(os.path.join(work, "codegen.log"), "a failed build's log")
        pm._claim(work)
        with open(mark, encoding="utf-8") as f:
            rec = json.load(f)
        check(rec.get("pid") == os.getpid() and rec.get("process_started") and
              not os.path.exists(os.path.join(work, "codegen.log")),
              "_claim: a stale folder emptied and marked for this build (%s)" % rec)
        b = pm._busy(work)
        check(b and b["pid"] == os.getpid(), "this process's own build in the folder: busy (another thread waits)")
        raises(lambda: pm._claim(work), "... _claim refuses it", "another build (process %d" % os.getpid())
        pm._unmark(work)
        check(pm._busy(work) is None and not os.path.exists(mark), "_unmark: the mark gone, not busy")
    finally:
        if sleeper is not None:
            sleeper.kill()
            sleeper.wait()
        shutil.rmtree(tmp, ignore_errors=True)


def build():
    from hodlib import enemymodule, library, xexclone
    why = enemymodule.available("harmonyrecomp")
    src = os.path.join(library.CONTENT, "2DFBA40020122B64483033DAAF9ABDCA3D88E1CB58", "data", "player", "dllSimon.dll")
    if why or not os.path.isfile(src) or not os.path.isfile(xexclone.enemyclone.HODXEX):
        print("(no clone tools, package 15 or hodxex.exe here (%s): the build was skipped)" % (why or "files"))
        return
    out = os.path.join(REPO, "work", "player_modules", "test_out")
    work = os.path.join(REPO, "work", "player_modules", "test_work")
    try:
        with open(src, "rb") as f:
            data, _ = xexclone.build(f.read())
        os.makedirs(out, exist_ok=True)
        dll = os.path.join(out, "dllTest12.in.dll")
        with open(dll, "wb") as f:
            f.write(data)
        info = pm.build("harmonyrecomp", dll, out, work=work, log=lambda s: None)
        check(info["table_base"] == "0x83740000" and info["table_alloc_end"] == "0x837A0000"
              and info["guest_path"] == pm.GUEST_PATH and os.path.isfile(os.path.join(out, pm.LIBRARY)),
              "build: library, guest path, table 0x83740000 (allocated to 0x837A0000)")
        check(info["code_range"] == ["0x836D0000", "0x836FBED4"] and info["thunk_pool"] == "0x836EBED4"
              and info["thunk_margin"] == 75, "build: code range, thunk pool 0x836EBED4, 75 thunks before .nathan")
        check(list(info["runtime_imports"]) == ["rexruntime.dll"] and info["runtime_checked"]
              and info["runtime_check"] == "checked", "build: its rexruntime imports are all exported by the game's "
              "runtime")
        check(os.path.isfile(os.path.join(out, "dllTest12.harmonyrecomp.json")) and not os.path.exists(work),
              "build: the description written, the build folder removed")
    except (enemymodule.ModuleBuildError, xexclone.XexCloneError, OSError) as e:
        check(False, "build: %s" % e)
    finally:
        shutil.rmtree(out, ignore_errors=True)
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    manifest()
    placement()
    checkout()
    sections()
    refusals()
    busy_marks()
    if "--build" in sys.argv:
        build()
    print("\n%s" % ("all passed" if not FAILS else "%d FAILED" % len(FAILS)))
    sys.exit(1 if FAILS else 0)
