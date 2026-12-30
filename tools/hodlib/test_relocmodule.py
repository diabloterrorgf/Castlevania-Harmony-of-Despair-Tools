"""Modules whose one host library runs at any address (hodlib/relocmodule.py, T-recomp-fork-enemy-slots step 1).

Always: the generated-code patches and refusals on small texts, a from-scratch enemy and its shot module made at
every slot and compared byte for byte with the one image moved there; a fixed build asks for nothing new.
With the DLC here: the same for a clone of every cloneable DLC enemy (each at its first slot, moved to eight others and
compared with customenemies.clone_image made there).
--build (about 4 minutes; needs the OpenHoD checkout): builds a clone, a from-scratch enemy and a shot module for any slot
and for a fixed slot B, then
  - the patched code of the module generated at A is the same as that of the one generated at B, addresses aside;
  - the any-slot library, told to run at B, lists the same functions and layout as the one built at B, and its
    functions without calls leave the same registers and memory (both run here, outside the game, on a copy of the image).
  .venv/Scripts/python.exe -I tools/hodlib/test_relocmodule.py [--build]"""
import ctypes
import glob
import os
import re
import shutil
import struct
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from hodlib import customenemies as ce  # noqa: E402
from hodlib import enemyclone, library, relocmodule as rm  # noqa: E402
from hodlib import enemymodule as em  # noqa: E402

FAILS = []
A, B = enemyclone.SLOTS[3], enemyclone.SLOTS[41]
THIRD_RANGE = 0x80100000   # (the free range of plan §2.4: its bases are no clone slots for the tools yet)


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def skip(what):
    print("skip %s" % what)


def refuses(fn, part, what):
    try:
        fn()
    except (rm.RelocError, em.ModuleBuildError) as ex:
        check(part in str(ex), "%s (%s)" % (what, str(ex)[:110]))
    else:
        check(False, what + ": it was taken")


# ------------------------------------------------------------------------------------------------ images
def dlc():
    return ce.package_folders(library.CONTENT)


def clone_maker(base, name="DLL_RlcAA"):
    """image base -> the clone of the DLC enemy `base` made there."""
    _, folder = ce.base_record(base, dlc())
    src = os.path.join(folder, "dll", "enemy", base + ".dll")
    return lambda ib: ce.clone_image(base, name, ib, src)


def scratch_makers(tmp):
    """(image base -> a from-scratch enemy with an AI that shoots, image base -> its shot module). The shot id comes
    from the slot it was made for (ownkind.shot_key), so one description is used at every base."""
    from hodlib.scratch import ownedit, ownkind, selftest_m5, shotlib
    own, ai = selftest_m5._shooter(tmp)
    p = ownedit.prepare(own, ai, assets=tmp)
    return (lambda ib: ownkind.build_xex(p["spec"], ib)[0]), (lambda ib: shotlib.build_xex(p["shot_spec"], ib)[0])


def moved_everywhere(make, what, bases):
    one = make(A)
    r = rm.reloc(one, make(B))
    bad = ["0x%08X" % b for b in bases if rm.move(one, r, b) != make(b)]
    check(not bad and len(r.sites) > 10, "%s: the one image moved to %d bases is the image made there (%d places)%s"
          % (what, len(bases), len(r.sites), ", not at " + ", ".join(bad[:4]) if bad else ""))
    return one, r


def test_scratch(tmp):
    enemy, shot = scratch_makers(tmp)
    bases = list(enemyclone.SLOTS)   # (the from-scratch builder takes no other base)
    one, r = moved_everywhere(enemy, "a from-scratch enemy", bases)
    moved_everywhere(shot, "its shot module", bases)
    check(rm.move(rm.move(one, r, B), rm.reloc(enemy(B), one), A) == one, "moved away and back: the same file")
    refuses(lambda: rm.move(one[:-1], r, B), "size", "a file of another size")
    refuses(lambda: rm.move(rm.move(one, r, B), r, A), "base", "a file at another base")
    broken = bytearray(one)
    struct.pack_into(">H", broken, r.sites[-1], 0x8241)
    refuses(lambda: rm.move(bytes(broken), r, B), "not part of an image address", "a file whose addresses were changed")
    refuses(lambda: rm.reloc(one, one), "both images", "two images at one base")
    refuses(lambda: rm.reloc(one, shot(B)), "two images", "two different modules")
    other = bytearray(enemy(B))
    other[-1] ^= 1
    refuses(lambda: rm.reloc(one, bytes(other)), "more than their base", "an image that differs by more than its base")
    # a constant in the code that looks like an address of the slot (lis r3, high half of A): the same in both images
    text = next(s for s in rm._layout(one)[4] if s[0] == ".text")
    at, done = enemyclone._be32(one, 8) + text[1], []
    for x in (one, enemy(B)):
        x = bytearray(x)
        struct.pack_into(">I", x, at, 0x3C600000 | A >> 16)
        done.append(bytes(x))
    refuses(lambda: rm.reloc(*done), "looks like an address", "a constant that looks like an address of this slot")


def test_sdk_image(tmp):
    """The version a library is built for comes from the headers of the SDK it is built with."""
    inc = os.path.join(tmp, "include")
    os.makedirs(os.path.join(inc, "rex", "ppc"))
    h = os.path.join(inc, "rex", "ppc", "image.h")

    def write(text):
        with open(h, "w") as f:
            f.write(text)
    write("struct PPCImage { static constexpr u32 kVersion = 9; };\nstruct PPCRelocatableImage {\n  /** x */\n  static constexpr u32 kVersion = 2;\n};\n")
    check(rm.headers_sdk_image(inc) == 2, "the relocatable image's version, not another struct's")
    write("struct PPCImage {};\n")
    check(rm.headers_sdk_image(inc) == 1, "an SDK before it: 1")
    os.remove(h)
    refuses(lambda: rm.headers_sdk_image(inc), "can't be read", "no headers")
    r = rm.Reloc(A, 0x10000, [0x10], 0x100, 0x10000, 0x400)
    check("kRelocatable = {2, " in rm.source(r, version=2) and "kRelocatable = {1, " in rm.source(r, version=1), "it is written into the library")
    check(rm.source(r, version=1) != rm.source(r, version=2), "and differs between the two")


def test_clones():
    if not dlc():
        skip("clones: the DLC is not here")
        return
    bases = [enemyclone.SLOTS[i] for i in (0, 1, 13, 31, 32, 47, 63)] + [THIRD_RANGE]
    good, lost, sites = [], [], []
    for base in sorted(enemyclone.THINK):
        try:
            make = clone_maker(base)
            one = make(A)
        except ce.CustomEnemyError as ex:
            lost.append("%s (%s)" % (base, str(ex)[:60]))
            continue
        try:
            r = rm.reloc(one, make(B))
            ok = all(rm.move(one, r, b) == make(b) for b in bases)
        except rm.RelocError as ex:
            check(False, "%s: %s" % (base, ex))
            continue
        good.append(base)
        sites.append(len(r.sites))
        if not ok:
            check(False, "%s: the moved image is not the image made there" % base)
    check(len(good) >= 1, "clones of %d DLC enemies: each moved to %d bases is the image made there (%d to %d places)"
          % (len(good), len(bases), min(sites or [0]), max(sites or [0])))
    if lost:
        skip("%d bases that can't be made here: %s" % (len(lost), "; ".join(lost[:3])))


# ------------------------------------------------------------------------------------------------ generated code
PCH = """#pragma once
#define REX_IMAGE_BASE 0x86300000ull
#define REX_IMAGE_SIZE 0x80000ull
#define REX_FUNCTION_TABLE_BASE 0x863A0000ull
#define REX_CODE_BASE 0x86310000ull
#define REX_CODE_SIZE 0x12468ull
"""


def test_patches():
    base, image = 0x86300000, 0x80000
    lis = 0x86310000 - (1 << 32)
    src = ("\t// bl 0x863165d8\n\tctx.lr = 0x86310008;\n\tctx.r10.s64 = %d;\n\tctx.r11.s64 = ctx.r4.s64 + %d;\n"
           "\tctx.r3.s64 = -2112290816;\n\tctx.lr = 0x82250008;\nloc_8631001C:\n\tif (!ctx.cr0.lt) goto loc_8631001C;\n"
           "\tsub_86310040(ctx, base);\n" % (lis, lis))
    got = rm.patch_recomp(src, base, image)
    check("ctx.lr = 0x86310008u + hodreloc_delta;" in got
          and "ctx.r10.s64 = static_cast<i32>(0x86310000u + hodreloc_delta);" in got
          and "ctx.r11.s64 = ctx.r4.s64 + static_cast<i32>(0x86310000u + hodreloc_delta);" in got
          and "ctx.r3.s64 = -2112290816;" in got and "ctx.lr = 0x82250008;" in got and "goto loc_8631001C;" in got
          and "\tsub_86310040(ctx, base);" in got, "the code's own addresses follow the base; others, names and labels stay")
    for bad, what in (("\tctx.r3.u64 = 0x86310010;", "hex"), ("\tea = %d + ctx.r4.u32;" % lis, "decimal"),
                      ("\tcase 2251358224u:", "unsigned"), ("\tctx.r3.u32 = ctx.r4.u32 - 0x86310010u;", "subtracted"), ("\tctx.r3.s64 = %d;" % (lis + 4), "not a lis")):
        refuses(lambda: rm.patch_recomp(bad, base, image), "form these tools don't know", "an address in another form: " + what)
    pch = rm.patch_pch(PCH, base)
    check("#define REX_CODE_BASE (static_cast<unsigned long long>(0x86310000u + hodreloc_delta))" in pch
          and "#define REX_CODE_BASE_BUILT 0x86310000ull" in pch and "#define REX_CODE_SIZE 0x12468ull" in pch
          and 'extern "C" unsigned int hodreloc_delta;' in pch
          and "#define REX_FUNCTION_TABLE_BASE (static_cast<unsigned long long>(hodreloc_table))" in pch, "the header's bases follow the base in use")
    refuses(lambda: rm.patch_pch(PCH.replace("CODE_BASE", "OTHER"), base), "not found", "a header without the code base")
    refuses(lambda: rm.patch_pch(PCH + "#define X 0x86300010\n", base), "holds an image address", "a header with another address")
    reg = ('\tx\nextern "C" REX_MODULE_EXPORT\nconst rex::ppc::PPCImage* ReXGetModuleImage() {\n  return &kPPCImageConfig;\n}\n')
    got = rm.patch_register("  registrar->SetFunction(0x86310000, sub_86310000);\n" + reg, base)
    check("SetFunction(0x86310000u + hodreloc_delta, sub_86310000);" in got and "ReXGetModuleImage" not in got,
          "each function is registered at the base in use")
    refuses(lambda: rm.patch_register("  foo(0x86310000);\n" + reg, base), "holds an image address", "another call in the registration")
    refuses(lambda: rm.patch_register("", base), "not found", "a registration without ReXGetModuleImage")
    d = " -DHODAI_AI_AREA=0x86380000u -DHODAI_TURN=0x86312340u -DHODAI_TURN_SIG=0x0000000086312340ull" \
        " -DHODAI_PARTNER_IMAGE=0x88A00000u -DHODAI_PARTS=9"
    check(rm.patch_defines(d, base) == " -DHODAI_AI_AREA=(0x86380000u+hodreloc_delta) -DHODAI_TURN=(0x86312340u+hodreloc_delta)"
          " -DHODAI_TURN_SIG=0x0000000086312340ull -DHODAI_PARTNER_IMAGE=0x88A00000u -DHODAI_PARTS=9",
          "the AI engine's addresses follow the base; signatures and a partner's stay")


def test_option(tmp):
    """What the builder says before it builds anything."""
    if "hodfork" not in em.PROFILES:
        skip("the builder's checks (no OpenHoD checkout)")
        return
    check(not em.PROFILES["dojutsu"].get("relocatable"),
          "only OpenHoD runs a module at any slot")
    enemy, _ = scratch_makers(tmp)
    x = os.path.join(tmp, "a.xex")
    with open(x, "wb") as f:
        f.write(enemy(A))
    out = os.path.join(tmp, "out")
    if not em.available("hodfork"):
        refuses(lambda: em.build("hodfork", x, "DLL_RlcZZ", B, out, reloc=enemy(B), log=lambda m: None), "not 0x",
                "an image at another base than the one named")
        refuses(lambda: em.build("hodfork", x, "DLL_RlcZZ", A, out, reloc=enemy(A), log=lambda m: None), "both images",
                "the second image at the same base")
        refuses(lambda: em.build("hodfork", x, "DLL_RlcZZ", A, out, reloc=enemy(B), log=lambda m: None,
                                 extra={"functions": [(A + 0x10000, "x")]}), "extra sources", "a module with extra code")
    check(not os.path.exists(out), "nothing was built")
    check(rm.LAYOUT != enemyclone.LAYOUT, "older tools see another layout number")


# ------------------------------------------------------------------------------------------------ --build
def _norm(text, base):
    """Generated code without comments, each address of the slot at `base` written as its offset."""
    lines = [rm._code(ln).rstrip() for ln in text.split("\n")]

    def sub(m):
        v = int(m.group(1), 16)
        return "@%05X" % (v - base) if base <= v < base + enemyclone.SLOT_SIZE else m.group(0)
    return re.sub(r"([0-9A-Fa-f]{8})(?![0-9A-Fa-f])", sub, "\n".join(ln for ln in lines if ln))


def _read(d):
    out = {}
    for f in sorted(glob.glob(os.path.join(d, "*.cpp")) + glob.glob(os.path.join(d, "*.h"))):
        with open(f, encoding="utf-8") as fh:
            out[os.path.basename(f)] = fh.read()
    return out


class Guest:
    """A 4 GiB guest address space of this process with one module's image, to call functions of a host library."""
    STACK, DATA = 0x70000000, 0x40000000

    def __init__(self):
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.VirtualAlloc.restype = ctypes.c_void_p
        k.VirtualAlloc.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint32, ctypes.c_uint32]
        self.k = k
        self.mem = k.VirtualAlloc(None, 0x100010000, 0x2000, 4)
        assert self.mem, "no address space"

    def commit(self, at, size):
        assert self.k.VirtualAlloc(self.mem + at, size, 0x1000, 4)

    def put(self, at, data):
        ctypes.memmove(self.mem + at, data, len(data))

    def get(self, at, size):
        return ctypes.string_at(self.mem + at, size)


class Library:
    """A built module library: its layout and its functions by guest address (its SDK libraries from sdk-gfx)."""

    class Image(ctypes.Structure):
        _fields_ = [(n, ctypes.c_uint32) for n in ("code_base", "code_size", "image_base", "image_size", "table")] + \
                   [("func_mappings", ctypes.c_void_p)]

    class Relocatable(ctypes.Structure):
        """The SDK's PPCRelocatableImage (rex/ppc/image.h)."""
        _fields_ = [("version", ctypes.c_uint32), ("image_bytes", ctypes.c_uint32),
                    ("move_file", ctypes.CFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_uint64, ctypes.c_uint32)),
                    ("place", ctypes.CFUNCTYPE(ctypes.c_bool, ctypes.c_uint32, ctypes.c_uint32))]

    def __init__(self, path, base=None):
        self.dll = ctypes.CDLL(path)
        if base is not None:
            self.dll.ReXGetRelocatableImage.restype = ctypes.POINTER(self.Relocatable)
            self.reloc = self.dll.ReXGetRelocatableImage().contents
            assert self.reloc.version in [v for _, v in rm.SDK_VERSIONS]
            assert not self.reloc.place(base + 0x10, base + enemyclone.TABLE_OFFSET)
            assert self.reloc.place(base, base + enemyclone.TABLE_OFFSET)
        self.dll.ReXGetModuleImage.restype = ctypes.POINTER(self.Image)
        self.read()

    def move_file(self, data, base):
        """The bytes of a module's file after the library moved them, or None when it refused."""
        buf = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
        return bytes(buf) if self.reloc.move_file(ctypes.addressof(buf), len(data), base) else None

    def read(self):
        i = self.dll.ReXGetModuleImage().contents
        self.image = (i.code_base, i.code_size, i.image_base, i.image_size, i.table)
        self.functions = {}
        proto = ctypes.CFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p)

        def set_function(_self, address, func):
            self.functions[address] = func
            return True
        cb = proto(set_function)
        table = (ctypes.c_void_p * 2)(None, ctypes.cast(cb, ctypes.c_void_p).value)   # (destructor, SetFunction)
        obj = ctypes.c_void_p(ctypes.addressof(table))
        self.dll.ReXRegisterModule(ctypes.byref(obj))


def leaves(gen):
    """The addresses of generated functions that name an image address and neither call, branch nor use floats."""
    out = []
    for name, text in gen.items():
        if not re.fullmatch(r"hodmod_recomp\.\d+\.cpp", name):
            continue
        for m in re.finditer(r"^DEFINE_REX_FUNC\(sub_([0-9A-F]{8})\) \{\n(.*?)^\}", text, re.M | re.S):
            body = m.group(2)
            if "s64 = -" in body and not re.search(r"goto|REX_CALL|REX_TAIL|fpscr|REX_MM|ppc_|\w+\(ctx, base\)|switch|\.f64|\.f32", body):
                out.append(int(m.group(1), 16))
    return out


def run(lib, guest, address, ctx_mem):
    """One function called with every argument register pointing into the data area: (registers, data area)."""
    words = struct.pack(">I", guest.DATA + 0x8000) * 0x4000
    guest.put(guest.DATA, words)
    ctx = bytearray(4096)
    regs = {i: guest.DATA + 0x400 * i for i in range(32)}
    regs[1] = guest.STACK + 0x8000
    order = [3, 0, 1, 2] + list(range(4, 32))
    for k, r in enumerate(order):
        struct.pack_into("<Q", ctx, 8 * k, regs[r])
    ctypes.memmove(ctx_mem, bytes(ctx), 4096)
    f = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p)(lib.functions[address])
    try:
        f(ctx_mem, guest.mem)
    except OSError as ex:
        return "fault", "%s" % type(ex).__name__
    return ctypes.string_at(ctx_mem, 8 * 33), guest.get(guest.DATA, len(words))


def test_build(tmp, make, what, name, base=None, guest_dir="dll/enemy"):
    """`make`: image base -> image. The any-slot library built at A against one built for B alone."""
    import time
    say = lambda m: None   # noqa: E731
    files = {}
    for ib in (A, B):
        files[ib] = os.path.join(tmp, "%s_%08X.xex" % (name, ib))
        with open(files[ib], "wb") as f:
            f.write(make(ib))
    base_image = None
    if base:
        _, folder = ce.base_record(base, dlc())
        with open(os.path.join(folder, "dll", "enemy", base + ".dll"), "rb") as f:
            base_image = enemyclone.image_base(f.read())
    gens, libs = {}, {}
    work = os.path.join(ROOT, "work", "enemy_modules", "hodfork", name)
    gen = os.path.join(work, "generated", name.lower())
    try:
        for key, ib, other in (("any", A, B), ("fixed", B, None)):
            t = time.time()
            out = os.path.join(tmp, name + "_" + key)
            info = em.build("hodfork", files[ib], name, ib, out, base=base, base_image=base_image, log=say, guest_dir=guest_dir,
                            reloc=make(other) if other else None)
            gens[key] = _read(gen)
            # (its own file name: two libraries of one name can't be loaded side by side)
            libs[key] = os.path.join(out, "%s_%s.dll" % (name, key))
            shutil.copyfile(os.path.join(out, info["library"]), libs[key])
            print("     %s, %s: %.0f s, %d bytes" % (what, key, time.time() - t, os.path.getsize(libs[key])))
            if key == "any":
                check(info.get("relocatable") is True and info["layout"] == rm.LAYOUT, "%s: its description says so" % what)
            else:
                check("relocatable" not in info and info["layout"] == enemyclone.LAYOUT and "hodmod_reloc.cpp" not in gens[key]
                      and not any("hodreloc" in x for x in gens[key].values()), "%s: a fixed build is as before" % what)
        # the code generated at B, patched as A's was: the same code, addresses aside
        r = rm.reloc(make(B), make(A))
        srcs = re.findall(r"\$\{CMAKE_CURRENT_LIST_DIR\}/(\S+\.cpp)", open(os.path.join(gen, "sources.cmake")).read())
        rm.patch_generated(gen, srcs, r, info[rm.INFO_KEY])
        at_b = _read(gen)
        diff = [f for f in set(at_b) | set(gens["any"])
                if _norm(at_b.get(f, ""), B) != _norm(gens["any"].get(f, ""), A)]
        check(not diff, "%s: code generated at 0x%08X and at 0x%08X is the same code once patched%s"
              % (what, A, B, " (not %s)" % ", ".join(diff) if diff else ""))
    finally:
        shutil.rmtree(work, ignore_errors=True)
    fixed, anyslot = Library(libs["fixed"]), Library(libs["any"], B)
    check(anyslot.image == fixed.image and anyslot.image[2] == B, "%s: told to run at B, it has the layout of the one built at B" % what)
    check(list(anyslot.functions) == list(fixed.functions) and len(fixed.functions) > 100,
          "%s: and registers the same %d addresses" % (what, len(fixed.functions)))
    guest = Guest()
    guest.commit(B, enemyclone.SLOT_SIZE)
    guest.commit(guest.STACK, 0x10000)
    guest.commit(guest.DATA, 0x10000)
    with open(files[B], "rb") as f:
        xb = f.read()
    with open(files[A], "rb") as f:
        xa = f.read()
    moved = rm.move(xa, rm.reloc(xa, xb), B)
    image = moved[enemyclone._be32(xb, 8):]
    check(anyslot.move_file(xa, B) == moved and anyslot.move_file(xa, A) == xa and anyslot.reloc.image_bytes == len(image),
          "%s: the library moves its own file as relocmodule.move does" % what)
    check(anyslot.move_file(xb, A) is None and anyslot.move_file(xa + b"\0", B) is None,
          "%s: it refuses a file made at another base or of another size" % what)
    buf = ctypes.create_string_buffer(8192)
    ctx_mem = (ctypes.addressof(buf) + 63) & ~63
    todo, same, ran = leaves(gens["fixed"]), 0, 0
    for a in todo:
        if a not in fixed.functions:
            continue
        res = []
        for lib in (fixed, anyslot):
            guest.put(B, image)
            res.append(run(lib, guest, a, ctx_mem) + (guest.get(B, len(image)),))
        ran += res[0][0] != "fault"
        same += res[0] == res[1]
    check(todo and same == len(todo) and ran, "%s: %d of %d simple functions that use an image address do the same (%d ran to their end)"
          % (what, same, len(todo), ran))
    # moved again, as after an unload
    anyslot.reloc.place(THIRD_RANGE, 0x91230000)
    anyslot.read()
    check(anyslot.image[2] == THIRD_RANGE and anyslot.image[4] == 0x91230000 and sorted(anyslot.functions) == sorted(a - B + THIRD_RANGE for a in fixed.functions),
          "%s: the loaded library moves to a third base" % what)


def main():
    tmp = tempfile.mkdtemp(dir=os.path.join(ROOT, "work"))
    try:
        test_patches()
        test_scratch(tmp)
        test_sdk_image(tmp)
        test_clones()
        test_option(tmp)
        if "--build" in sys.argv:
            why = em.available("hodfork") if "hodfork" in em.PROFILES else "no OpenHoD checkout"
            if why:
                skip("--build: %s" % why)
            else:
                os.add_dll_directory(os.path.join(os.path.dirname(os.path.dirname(em.HODFORK["codegen"])), "bin"))
                enemy, shot = scratch_makers(tmp)
                test_build(tmp, enemy, "a from-scratch enemy", "DLL_RlcSS")
                test_build(tmp, shot, "its shot module", "dllshotRlcSS", guest_dir="dll/shot")
                if dlc():
                    for base in ([a for a in sys.argv[1:] if a in enemyclone.THINK] or ["DLL_FCzombi"]):
                        test_build(tmp, clone_maker(base), "a clone of %s" % base, "DLL_RlcAA", base=base)
                else:
                    skip("a built clone: the DLC is not here")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)   # (the loaded libraries stay until the process ends: see below)
    print("%d failed" % len(FAILS) if FAILS else "all ok")
    if os.path.isdir(tmp):   # (Windows keeps a loaded library's file: removed by a process that starts after this one)
        import subprocess
        subprocess.Popen([sys.executable, "-I", "-c",
                          "import shutil,sys,time\nfor _ in range(20):\n time.sleep(0.5)\n shutil.rmtree(sys.argv[1], ignore_errors=True)",
                          tmp], creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
