"""A DLC enemy's clone keeps its own per-call steps at any frame rate (hodlib/framesteps.py, tools/enemyai/hodai_steps.*;
T-recomp-fork-fs-dll-clones).

usage: py -3 tools/hodlib/test_framesteps.py [--fork CHECKOUT] [--build [BASE ...]]

Without options: how the lines go into generated code (a made-up function). --fork: the lines are those of OpenHoD's own
ports (its src/hod/ports/gen_fs_f_dlls.py). --build (OpenHoD's development checkout and the DLC; some minutes): a clone of
each base (or of those named) is built to run at any address; Gaibon's flight and Ukoback's slide of the built library
then run in this process at 60, 30, 120 and 144 FPS, and so does each walker's drop to his first floor (FALLS).
With HOD_PC_KIT=KIT the clones are built the way a player's PC does it (hodlib/pckit.py)."""
import ctypes
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from hodlib import enemyclone, enemymodule as em, framesteps as fs, relocmodule as rm  # noqa: E402

FAILS = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        FAILS.append(what)


SOURCE = """#include "hodmod_init.h"

DEFINE_REX_FUNC(sub_86000100) {
\tREX_FUNC_PROLOGUE();
\t// fadds f1,f1,f2
\tctx.f1.f64 = 0;
\t// blr\x20
\treturn;
}

DEFINE_REX_FUNC(sub_86000200) {
\tREX_FUNC_PROLOGUE();
\tuint32_t ea{};
\t// fmr f31,f1
\tctx.f31.f64 = ctx.f1.f64;
\t// beq 0x86000210
\tif (ctx.cr0.eq) goto loc_86000210;
\t// fadds f1,f1,f2
\tctx.f1.f64 = 1;
\t// fadds f1,f1,f2
\tctx.f1.f64 = 2;
loc_86000210:
\t// fadds f1,f1,f2
\tctx.f1.f64 = 3;
\t// blr\x20
\treturn;
}
"""


def test_patch():
    site = (0x86000210, "fadds f1,f1,f2", "StepF(ctx.f2, hodai_frames);", "a step")
    out = fs.patch(SOURCE, 0x86000200, [site])
    line = "\t::hodai_steps::StepF(ctx.f2, hodai_frames);  // frame step: a step\n"
    head = "\tconst float hodai_frames = hodai_fs_frames(static_cast<float>(ctx.f1.f64));\n"
    check(out.count(line) == 1 and out.count(head) == 1 and
          "loc_86000210:\n\t// fadds f1,f1,f2\n" + line + "\tctx.f1.f64 = 3;" in out, "the line stands before its instruction")
    check(out.index("sub_86000200") < out.index(head) < out.index("uint32_t ea"), "the frames are taken when the function starts")
    check(out.replace(line, "").replace(head, "").replace('#include "hodai_steps.h"\n', "") == SOURCE and
          out.startswith('#include "hodmod_init.h"\n#include "hodai_steps.h"\n'), "nothing else changes")
    check(fs.patch(SOURCE, 0x86000300, [site]) is None, "a source without the function is left alone")
    for bad, what in ((site[:1] + ("fsubs f1,f1,f2",) + site[2:], "another instruction there"),
                      ((0x86000300,) + site[1:], "no such address in the function")):
        try:
            fs.patch(SOURCE, 0x86000200, [bad])
        except fs.StepError:
            check(True, what + " is refused")
        else:
            check(False, what + " is refused")
    with tempfile.TemporaryDirectory() as gen:
        with open(os.path.join(gen, "hodmod_init.h"), "w"), open(os.path.join(gen, "a.cpp"), "w") as f:
            f.write(SOURCE.replace("86000200", "880119B0"))   # (FCzombi's method, for a clone at 0x88000000)
        more = fs.apply(gen, ["a.cpp"], "DLL_FCzombi", 0x88400000, 0x88000000, "engine")
        with open(more[0]) as f:
            code = f.read()
        check([os.path.basename(m) for m in more] == [fs.FALL, fs.SOURCE] and "REX_FUNC(sub_880119B0) {" in code and
              "obj + 17614" in code and '#include "hodmod_init.h"' in code, "a walker's drop gets a source of its own, at the clone's address")
        try:
            fs.apply(gen, ["a.cpp"], "DLL_FCaxe", 0x88080000, 0x88000000, "engine")
        except fs.StepError:
            check(True, "a walker without his method is refused")
        else:
            check(False, "a walker without his method is refused")
    check(not set(fs.FALLS) & set(fs.STEPS), "no base has both (apply)")
    check(fs.moved("DLL_FCzombi", 0x88000000, 0x86100000) is None and
          fs.moved("DLL_PSukobach", 0x88780000, 0x86100000) == (0x86111F60, [(0x86112024,) + fs.STEPS["DLL_PSukobach"][1][0][1:]]),
          "the addresses move to the clone's image")
    check(set(fs.STEPS) | set(fs.FALLS) <= set(enemyclone.THINK), "each base is one that can be cloned")
    was = em.engine_version()
    fs.STEPS["DLL_FCzombi"] = (0, [])
    try:
        check(em.engine_version() != was, "a change of the steps marks the built modules as old")
    finally:
        del fs.STEPS["DLL_FCzombi"]


def test_fork(fork):
    """The same functions, places and lines as the fork's ports of the same DLLs."""
    ports = os.path.join(fork, "src", "hod", "ports")
    sys.path.insert(0, ports)
    import gen_fs_f_dlls as g
    theirs = {m: (int(fn[4:], 16), [(a, asm, text.replace("::hod::fs_f_dlls::", "").replace("frames)", "hodai_frames)"))
                                    for a, asm, text, _, where in sites if where == "before"], len(sites))
              for m, fn, sites in g.PORTS.values()}
    ours = {b.lower(): (fn, [s[:3] for s in sites], len(sites)) for b, (fn, sites) in fs.STEPS.items()}
    can = {b.lower() for b in enemyclone.THINK}
    check(ours == {m: p for m, p in theirs.items() if m in can}, "the lines are those of OpenHoD's ports, for every base that can be cloned")
    falls = {}
    for name in os.listdir(ports):
        if re.fullmatch(r"fs_fall_\w+\.cpp", name):
            with open(os.path.join(ports, name), encoding="utf-8") as f:
                m = re.search(r"^HOD_DLL_FALL\(sub_([0-9A-F]{8}), (\d+), (\d+)\)", f.read(), re.M)
            falls["dll_" + name[8:-4]] = int(m[1], 16), int(m[2]), int(m[3])
    check({b.lower(): v for b, v in fs.FALLS.items()} == {m: v for m, v in falls.items() if m in can}, "the walkers' drops are those of OpenHoD's ports")


# ------------------------------------------------------------------------------------------------ --build
KOBJ = 0x40000000
F1 = 0x168   # (PPCContext::f1, rex/ppc/context.h: with another place the run at 60 FPS moves nothing)


NOTHING = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p)(lambda ctx, base: None)


def answer_frames(path, frames):
    """The loaded library at `path` gets `frames` (a C function) as the program's openhod_fs_frames: this process has no
    such export, so the library's own import of GetProcAddress is answered here. Returns what has to stay alive."""
    import pefile
    dll = ctypes.WinDLL(path)
    pe = pefile.PE(path, fast_load=True)
    pe.parse_data_directories([pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"]])
    at = [i.address - pe.OPTIONAL_HEADER.ImageBase for e in pe.DIRECTORY_ENTRY_IMPORT for i in e.imports if i.name == b"GetProcAddress"]
    assert len(at) == 1, "the library doesn't ask for the frames"
    slot = ctypes.c_void_p.from_address(dll._handle + at[0])
    proto = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_char_p)
    real = proto(slot.value)
    mine = proto(lambda mod, name: ctypes.cast(frames, ctypes.c_void_p).value if name == b"openhod_fs_frames" else real(mod, name))
    k = ctypes.WinDLL("kernel32")
    k.VirtualProtect.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32)]
    old = ctypes.c_uint32()
    assert k.VirtualProtect(dll._handle + at[0], 8, 4, ctypes.byref(old))
    slot.value = ctypes.cast(mine, ctypes.c_void_p).value
    return dll, real, mine


def fly(lib, guest, fn, image, base, start, fps, secs, field):
    """The field after `secs` seconds of calls at `fps`."""
    guest.put(base, image)
    guest.put(guest.STACK, bytes(0x10000))
    guest.put(KOBJ, bytes(0x10000))
    # Every method of the object is one that does nothing (the turn of his parts, vt+744): it is entered in the library's
    # call table for the code's first address.
    code, table = lib.image[0], lib.image[4]
    guest.put(table, struct.pack("<Q", ctypes.cast(NOTHING, ctypes.c_void_p).value))
    guest.put(KOBJ, struct.pack(">I", KOBJ + 0xF000))
    guest.put(KOBJ + 0xF000, struct.pack(">I", code) * 0x400)
    for off, v in start.items():
        guest.put(KOBJ + off, struct.pack(">f" if isinstance(v, float) else ">I", v))
    buf = ctypes.create_string_buffer(8192)
    mem = (ctypes.addressof(buf) + 63) & ~63
    f = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p)(lib.functions[fn])
    for _ in range(round(secs * fps)):
        ctx = bytearray(4096)
        struct.pack_into("<Q", ctx, 0, KOBJ)                      # r3
        struct.pack_into("<Q", ctx, 16, guest.STACK + 0x8000)     # r1
        struct.pack_into("<d", ctx, F1, struct.unpack("<f", struct.pack("<f", 1 / fps))[0])
        ctypes.memmove(mem, bytes(ctx), 4096)
        try:
            f(mem, guest.mem)
        except OSError as ex:
            at = int(str(ex).split()[-1], 16) - guest.mem
            raise RuntimeError("%s: guest address %X" % (ex, at))
    return struct.unpack(">f", guest.get(KOBJ + field, 4))[0]


RUNS = {
    # his flight turns to the player's side; the end of his slide
    "DLL_PSgaibon": ({17596: 1, 17608: 1, 17604: 1, 156: 9000.0, 160: -7000.0, 164: 1000.0, 168: 1000.0, 17632: 200.0,
                      17628: 100.0, 17636: 1.5}, 17636, 0.3, 0.06),
    "DLL_PSukobach": ({17604: 1, 17608: 0.8, 17612: -0.6, 17624: 72.0}, 17624, 0.3, 0.12),   # (0.3 s are 43.2 calls at 144 FPS)
}
# a walker in the air that has not stood on a floor yet (+67: not on one now)
FALL_RUN = ({64: 1, 164: 500.0, 168: 1000.0}, 168, 0.3, 1.5)


def test_build(base, tmp):
    import test_relocmodule as t
    make = t.clone_maker(base, "DLL_FstAA")
    A, B = t.A, t.B
    xex = os.path.join(tmp, base + ".xex")
    one = make(A)
    with open(xex, "wb") as f:
        f.write(one)
    _, folder = t.ce.base_record(base, t.dlc())
    with open(os.path.join(folder, "dll", "enemy", base + ".dll"), "rb") as f:
        base_image = enemyclone.image_base(f.read())
    work = os.path.join(ROOT, "work", "enemy_modules", "hodfork", "DLL_FstAA")
    out = os.path.join(tmp, base)
    try:
        info = em.build("hodfork", xex, "DLL_FstAA", A, out, base=base, base_image=base_image, log=lambda m: None, reloc=make(B))
        gen = "".join(open(os.path.join(work, "generated", "dll_fstaa", n), encoding="utf-8").read()
                      for n in os.listdir(os.path.join(work, "generated", "dll_fstaa")) if re.fullmatch(r"hodmod_recomp\.\d+\.cpp", n))
    finally:
        shutil.rmtree(work, ignore_errors=True)
    n = len(fs.STEPS[base][1]) if base in fs.STEPS else 0
    check(gen.count("::hodai_steps::") == n and gen.count("hodai_frames = ") == bool(n), "%s: built, with %d step%s" % (base, n, "s" * (n > 1)))
    if base not in RUNS and base not in fs.FALLS or os.name != "nt":
        return
    path = os.path.join(out, base + ".dll")
    shutil.copyfile(os.path.join(out, info["library"]), path)
    state = {"frames": 1.0}
    frames = ctypes.CFUNCTYPE(ctypes.c_float, ctypes.c_float)(lambda dt: state["frames"] or dt * 60)
    keep = answer_frames(path, frames)
    lib = t.Library(path, B)
    guest = t.Guest()
    guest.commit(B, enemyclone.SLOT_SIZE)
    guest.commit(guest.STACK, 0x10000)
    guest.commit(KOBJ, 0x10000)
    guest.commit(0, 0x10000)   # (what the object points to: nothing here, so its parts are read and written there)
    moved = rm.move(one, rm.reloc(one, make(B)), B)
    image = moved[enemyclone._be32(one, 8):]
    start, field, secs, room = RUNS.get(base) or FALL_RUN
    fn = (fs.STEPS.get(base) or fs.FALLS[base])[0] - base_image + B
    go = lambda fps: fly(lib, guest, fn, image, B, start, fps, secs, field)   # noqa: E731
    want = go(60)
    check(abs(want - start[field]) > 0.2, "%s: at 60 FPS +%d goes from %g to %.4f in %g s" % (base, field, start[field], want, secs))
    twice = go(120)   # (a step a call, as without the lines)
    check(abs(twice - want) > 5 * room, "%s: with a step a call it would be %.4f at 120 FPS" % (base, twice))
    state["frames"] = 0
    for fps in (30, 60, 120, 144):
        have = go(fps)
        if base in fs.FALLS and fps < 60:   # (a call keeps its whole drop: a longer one could take him through a thin floor)
            check(abs(have - (start[field] + want) / 2) <= room, "%s: at %d FPS a call drops as at 60: %.4f" % (base, fps, have))
            continue
        check(abs(have - want) <= room, "%s: at %d FPS it is %.4f" % (base, fps, have))
    del keep


def main():
    args = sys.argv[1:]
    test_patch()
    if "--fork" in args:
        test_fork(args[args.index("--fork") + 1])
    if "--build" in args:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        why = em.available("hodfork") if "hodfork" in em.PROFILES else "no OpenHoD checkout"
        if why:
            print("skip --build: %s" % why)
        else:
            kit = os.environ.get("HOD_PC_KIT")
            os.add_dll_directory(os.path.join(os.path.abspath(kit), "programs") if kit else
                                 os.path.join(os.path.dirname(os.path.dirname(em.HODFORK["codegen"])), "bin"))
            tmp = tempfile.mkdtemp(dir=os.path.join(ROOT, "work"))
            for base in [a for a in args if a in fs.STEPS or a in fs.FALLS] or sorted(fs.STEPS) + sorted(fs.FALLS):
                test_build(base, tmp)
            # (Windows keeps a loaded library's file: removed by a process that outlives this one)
            subprocess.Popen([sys.executable, "-I", "-c", "import shutil,sys,time\nfor _ in range(20):\n time.sleep(0.5)\n "
                              "shutil.rmtree(sys.argv[1], ignore_errors=True)", tmp],
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    print("%d failed" % len(FAILS) if FAILS else "all ok")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
