"""Modules for other systems than Windows (hodlib/moduletarget.py, modulelib.py; docs/research/PLATFORMS_PLAN.md §2 G2).

usage: py -3 tools/hodlib/test_module_targets.py [--ndk [--fork FORK_CHECKOUT]]

Without options: the command lines made from a build.ninja written here, and small ELF libraries written here.
--ndk (OpenHoD's development checkout with the Android NDK; about a minute): CMake makes a real build.ninja with the NDK,
and a from-scratch enemy with the AI engine and a player module are built for android-arm64 against stand-ins for the
SDK's libraries (there is no Android build of the SDK here). --fork: the checkout whose
src/hod/platform/compat/windows.h the AI engine is compiled with (default: the profile's own)."""
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from hodlib import enemymodule as em, modulelib as ml, moduletarget as mt, relocmodule  # noqa: E402

T = "android-arm64"
FAILS = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        FAILS.append(what)


def refuses(call, text, what):
    try:
        call()
    except (ValueError, RuntimeError) as e:
        check(text in str(e), "%s is refused%s" % (what, "" if text in str(e) else ": " + str(e)[-600:]))
    else:
        check(False, "%s is refused" % what)


# ------------------------------------------------------------------------------------------------ ELF files made here
def elf(path, imports=(), exports=(), needed=(), build_id=b"\x12\xab"):
    """A 64-bit ELF library with nothing but its dynamic part."""
    names, at = b"\0", {}
    for n in list(imports) + list(exports) + list(needed):
        at[n] = len(names)
        names += n.encode() + b"\0"
    syms = bytes(24) + b"".join(struct.pack("<IBBHQQ", at[n], 0x12, 0, 0, 0, 0) for n in imports) + b"".join(
        struct.pack("<IBBHQQ", at[n], 0x12, 0, 1, 0x40, 0) for n in exports)
    count = len(syms) // 24
    note = struct.pack("<III", 4, len(build_id), 3) + b"GNU\0" + build_id + bytes(-len(build_id) % 4) if build_id else b""
    start = 64 + 3 * 56
    parts, off = {}, start
    for k, b in (("sym", syms), ("hash", struct.pack("<III", 1, count, 0) + bytes(4 * count)), ("str", names), ("note", note)):
        parts[k] = (off, b)
        off += len(b) + (-len(b) % 8)
    dyn = b"".join(struct.pack("<qQ", 1, at[n]) for n in needed) + struct.pack(
        "<qQqQqQqQ", 5, parts["str"][0], 6, parts["sym"][0], 4, parts["hash"][0], 0, 0)
    size = off + len(dyn)
    b = bytearray(size)
    b[:64] = b"\x7fELF\x02\x01\x01" + bytes(9) + struct.pack("<HHIQQQIHHHHHH", 3, 183, 1, 0, 64, 0, 0, 64, 56, 3, 0, 0, 0)
    for i, (kind, o, n) in enumerate(((1, 0, size), (2, off, len(dyn)), (4, parts["note"][0], len(note)))):
        b[64 + 56 * i:64 + 56 * (i + 1)] = struct.pack("<IIQQQQQQ", kind, 4, o, o, o, n, n, 4)
    for o, x in parts.values():
        b[o:o + len(x)] = x
    b[off:] = dyn
    with open(path, "wb") as f:
        f.write(b)


# ------------------------------------------------------------------------------------------------ a build tree
BUILD = """build CMakeFiles/harmonyrecomp_DLL_FCzombi.dir/generated/dll_fczombi/harmonyrecomp_recomp.0.cpp.o: CXX_COMPILER__harmonyrecomp_DLL_FCzombi_unscanned_Release C$:/My$ Fork/generated/dll_fczombi/harmonyrecomp_recomp.0.cpp | x.pch
  DEFINES = -DNOMINMAX -Dharmonyrecomp_DLL_FCzombi_EXPORTS
  FLAGS = -g -O3 -DNDEBUG -std=gnu++23 -fPIC
  INCLUDES = -I"C:/My Fork" -I"C:/My Fork/generated/dll_fczombi" -isystem "C:/My SDK/include"

build CMakeFiles/harmonyrecomp_DLL_FCzombi.dir/C_/My_SDK/stub.cpp.o: CXX_COMPILER__harmonyrecomp_DLL_FCzombi_unscanned_Release C$:/My$ SDK/stub.cpp
  FLAGS = -fPIC

build %slibharmonyrecomp_DLL_FCzombi.so: CXX_SHARED_LIBRARY_LINKER__harmonyrecomp_DLL_FCzombi_Release a.o
  LANGUAGE_COMPILE_FLAGS = -g -O3 -DNDEBUG
  LINK_FLAGS = -static-libstdc++ -Xlinker --dependency-file=CMakeFiles/harmonyrecomp_DLL_FCzombi.dir/link.d -Wl,--build-id=sha1
  LINK_LIBRARIES = -Wl,-rpath,"C:/My SDK/lib:$$ORIGIN" "%s/librexkernel.so" %s/librexbase.so -latomic -lm
  SONAME = libharmonyrecomp_DLL_FCzombi.so
"""
RULES = """rule CXX_COMPILER__harmonyrecomp_DLL_FCzombi_unscanned_Release
  depfile = $DEP_FILE
  command = ${LAUNCHER}${CODE_CHECK}%s --target=aarch64-none-linux-android28 --sysroot="C:/My NDK/sysroot" $DEFINES $INCLUDES $FLAGS -MD -MT $out -MF $DEP_FILE -o $out -c $in

rule CXX_SHARED_LIBRARY_LINKER__harmonyrecomp_DLL_FCzombi_Release
  command = cmd.exe /C "$PRE_LINK && clang++ -fPIC $LANGUAGE_COMPILE_FLAGS @$RSP_FILE"
"""


def test_commands(tmp):
    bd, sdk = os.path.join(tmp, "out", "build", "android-arm64-release"), os.path.join(tmp, "sdk")
    os.makedirs(os.path.join(bd, "CMakeFiles"))
    os.makedirs(sdk)
    for n in ("rexkernel", "rexbase"):
        elf(os.path.join(sdk, "lib%s.so" % n), exports=["rex_" + n])
    s = sdk.replace("\\", "/")
    windows = dict(em.HODFORK, source="root", build_dir=os.path.join(tmp, "out", "build", "win-amd64-release"))
    p = mt.use(windows, T)
    check((p["build_dir"], p["runtime_dll"], mt.of(p), mt.tag("hodfork", T)) == (bd, "librexkernel.so", T, "hodfork-" + T)
          and mt.use(windows, mt.DEFAULT) is windows and mt.tag("hodfork", mt.DEFAULT) == "hodfork",
          "the target's build tree, SDK library and names; Windows as it was")
    refuses(lambda: mt.use(windows, "macos-arm64"), "macOS", "a target whose libraries can't be read")
    refuses(lambda: mt.use(windows, "amiga"), "unknown", "an unknown target")
    refuses(lambda: mt.use(em.PROFILES["dojutsu"], T), "has no builds", "another recomp's module")
    for folder, cc in (("", "C:/PROGRA~1/clang++.exe"), ("lib/", '"C:/My NDK/bin/clang++"')):
        with open(os.path.join(bd, "build.ninja"), "w") as f:
            f.write(BUILD % (folder, s, s))
        with open(os.path.join(bd, "CMakeFiles", "rules.ninja"), "w") as f:
            f.write(RULES % cc)
        ref = em.reference_commands(p)
        check((ref["module"], ref["gen_dir"], ref["extra_sources"]) == (
            "harmonyrecomp_DLL_FCzombi", "dll_fczombi", ["C:/My SDK/stub.cpp"]) and ref["compiler"] ==
            cc + ' --target=aarch64-none-linux-android28 --sysroot="C:/My NDK/sysroot"', "the reference module (%s)" % cc)
    link = ref["link"]
    cmd = mt.link_command(p, "CC", link, os.path.join(tmp, "libharmonyrecomp_DLL_New01.so"), [os.path.join(tmp, "a.obj")], "/w", "harmonyrecomp_DLL_New01",
                          em._ninja_unescape, em._remap, em.PDB_NAME_ONLY)
    want = ["CC", "-fPIC", "-static-libstdc++", "-shared", "-Wl,-soname,libharmonyrecomp_DLL_New01.so", "-Wl,--no-undefined",
            '"%s"' % os.path.join(tmp, "a.obj"), '"%s/librexkernel.so"' % s, "-lm"]
    check(all(w in cmd for w in want) and not re.search(r"rpath|ORIGIN|/implib|MANIFEST|nostdlib|PDBALT|FCzombi|My SDK", cmd),
          "the link command: the new library's own name, the SDK's libraries, no folder of this PC as rpath, nothing of "
          "Windows")
    check(mt.sdk_folders(p, link, em._ninja_unescape) == [os.path.normpath(sdk)]
          and mt.sdk_library(p, link, em._ninja_unescape) == os.path.join(os.path.normpath(sdk), "librexkernel.so"),
          "the SDK library's folder is read from the build tree")
    from hodlib import playermodule
    check(playermodule._game_runtime(p) == os.path.join(os.path.normpath(sdk), "librexkernel.so")
          and playermodule._game_runtime(p, "given") == "given",
          "a player module is checked against the target's SDK library, never this PC's game")

    mod = os.path.join(tmp, "libharmonyrecomp_X.so")
    elf(mod, imports=["rex_rexkernel", "rex_rexbase"], exports=["ReXRegisterModule"], needed=["librexkernel.so", "librexbase.so"])
    check(mt.imports(mod, p, "CC", link, em._ninja_unescape) == {"librexkernel.so": ["rex_rexkernel"], "librexbase.so": ["rex_rexbase"]},
          "an ELF module's imports by library")
    elf(mod, imports=["rex_rexkernel", "rex_gone"], needed=["librexkernel.so"])
    refuses(lambda: mt.imports(mod, p, "CC", link, em._ninja_unescape), "rex_gone", "an ELF module that needs a missing function")
    k = os.path.join(sdk, "librexkernel.so")
    check(ml.runtime_line(k) == "runtime librexkernel.so id:12ab" and ml.list_path("libharmonyrecomp_X.so") == "modules/libharmonyrecomp_X.so"
          and ml.list_path("harmonyrecomp_X.dll") == "modules\\harmonyrecomp_X.dll", "modules.txt's runtime line and paths")
    elf(k, exports=["rex_rexkernel"], build_id=b"")
    refuses(lambda: ml.stamp(k), "build id", "an SDK library without a build id")


# ------------------------------------------------------------------------------------------------ the NDK
CMAKE = """cmake_minimum_required(VERSION 3.25)
project(targets CXX)
set(CMAKE_CXX_STANDARD 23)
foreach (n rexkernel rexppc rexbase)
  add_library(${n} SHARED IMPORTED)
  set_target_properties(${n} PROPERTIES IMPORTED_LOCATION "@SDK@/lib${n}.so")
endforeach ()
add_library(harmonyrecomp_DLL_FCzombi SHARED generated/dll_fczombi/harmonyrecomp_recomp.0.cpp "@STUB@")
target_include_directories(harmonyrecomp_DLL_FCzombi PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}" generated/dll_fczombi)
target_include_directories(harmonyrecomp_DLL_FCzombi SYSTEM PRIVATE "@INCLUDE@")
target_compile_definitions(harmonyrecomp_DLL_FCzombi PRIVATE REX_PHYSICAL_OFFSET_IN_CODE=0 NOMINMAX)
target_link_libraries(harmonyrecomp_DLL_FCzombi PRIVATE rexkernel rexppc rexbase)
file(WRITE "${CMAKE_BINARY_DIR}/pch.h" "#include <cstdint>\\n")
target_precompile_headers(harmonyrecomp_DLL_FCzombi PRIVATE "${CMAKE_BINARY_DIR}/pch.h")
"""


def stand_ins(cc, sdk, objs):
    """librexkernel.so, librexppc.so and librexbase.so with every function the object files need and don't have."""
    nm = os.path.join(os.path.dirname(cc.split(" --")[0].strip('"')), "llvm-nm" + (".exe" if os.name == "nt" else ""))
    want, have = set(), set()
    for o in objs:
        for line in subprocess.run([nm, o], capture_output=True, text=True, check=True).stdout.splitlines():
            kind, name = line.split()[-2:]
            (want if kind == "U" else have).add(name)
    need = sorted(n for n in want - have if "rex" in n.lower() or n.startswith("__imp__"))
    for i, lib in enumerate(("rexkernel", "rexppc", "rexbase")):
        s = os.path.join(sdk, lib + ".s")
        with open(s, "w") as f:
            f.write(".text\n" + "".join('.globl "%s"\n.type "%s",%%function\n"%s":\n ret\n' % (n, n, n) for n in need[i::3]))
        r = mt.run('%s -shared -nostdlib -Wl,-soname,lib%s.so -Wl,--build-id=sha1 -o "%s" "%s"' % (
            cc, lib, os.path.join(sdk, "lib%s.so" % lib), s), capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError(r.stderr[-600:])
    return need


def test_ndk(tmp, fork):
    import glob
    sys.path.insert(0, os.path.join(ROOT, "tools", "recompfork"))
    import fork_env as fe
    from hodlib import playermodule as pm, test_relocmodule as tr
    ndk = fe.ndk_dir()
    if "hodfork" not in em.PROFILES or em.available("hodfork") or not ndk:
        print("skip --ndk: %s" % ("no Android NDK" if "hodfork" in em.PROFILES and not em.available("hodfork") else "no OpenHoD checkout"))
        return
    top, sdk = os.path.join(tmp, "my fork"), os.path.join(tmp, "my sdk")
    os.makedirs(os.path.join(top, "generated", "dll_fczombi"))
    os.makedirs(sdk)
    fork = fork or os.path.abspath(os.path.join(em.HODFORK["build_dir"], "..", "..", ".."))
    shutil.copytree(os.path.join(fork, "src", "hod", "platform"), os.path.join(top, "src", "hod", "platform"))
    win = os.path.dirname(os.path.dirname(em.HODFORK["codegen"]))
    stub = os.path.join(win, "lib", "cmake", "rexglue", "rexglue_host_alloc_stub.cpp")
    with open(os.path.join(top, "generated", "dll_fczombi", "harmonyrecomp_recomp.0.cpp"), "w") as f:
        f.write("int x;\n")
    with open(os.path.join(top, "CMakeLists.txt"), "w") as f:
        f.write(CMAKE.replace("@SDK@", sdk.replace("\\", "/")).replace("@STUB@", stub.replace("\\", "/"))
                .replace("@INCLUDE@", os.path.join(win, "include").replace("\\", "/")))
    env = fe.build_env()
    bd = os.path.join(top, "out", "build", "android-arm64-release")
    r = subprocess.run([fe.which("cmake", env), "-S", top, "-B", bd, "-G", "Ninja", "-DCMAKE_BUILD_TYPE=Release",
                        "-DCMAKE_TOOLCHAIN_FILE=" + os.path.join(ndk, "build", "cmake", "android.toolchain.cmake"),
                        "-DANDROID_ABI=arm64-v8a", "-DANDROID_PLATFORM=android-29", "-DANDROID_STL=c++_shared"],
                       env=env, capture_output=True, text=True)
    if r.returncode:
        check(False, "CMake makes the tree: " + (r.stderr or r.stdout)[-800:])
        return
    old = em.PROFILES["hodfork"]
    em.PROFILES["hodfork"] = dict(old, build_dir=os.path.join(top, "out", "build", "win-amd64-release"))
    out, name = os.path.join(tmp, "built"), "DLL_RlcST"
    work = os.path.join(ROOT, "work", "enemy_modules", "hodfork-" + T, name)
    try:
        p = em.profile("hodfork", T)
        ref = em.reference_commands(p)
        cc, link = ref["compiler"], ref["link"]
        check("--target=aarch64" in cc and ref["extra_sources"] == [stub.replace("\\", "/")], "a real build.ninja is read: %s" % cc[-60:])
        for n in ("rexkernel", "rexppc", "rexbase"):
            elf(os.path.join(sdk, "lib%s.so" % n))
        # an enemy: the first build stops at its link (the stand-ins are empty) and leaves its object files
        enemy, _ = tr.scratch_makers(tmp)
        files = {}
        for ib in (tr.A, tr.B):
            files[ib] = os.path.join(tmp, "%08X.xex" % ib)
            with open(files[ib], "wb") as f:
                f.write(enemy(ib))
        with open(files[tr.B], "rb") as f:
            other = f.read()

        def build():
            return em.build("hodfork", files[tr.A], name, tr.A, out, log=lambda m: None, reloc=other, target=T)
        refuses(build, "link failed", "an enemy whose SDK lacks the functions it needs")
        need = stand_ins(cc, sdk, glob.glob(os.path.join(work, "obj", "*.obj")))
        info = build()
        lib = os.path.join(out, "libharmonyrecomp_%s.so" % name)
        e = ml.Elf(lib)
        check(e.machine == 183 and e.soname == os.path.basename(lib) == info["library"]
              and {"ReXGetModuleImage", "ReXRegisterModule"} <= e.exports, "an enemy's library for arm64 Android is built")
        with open(os.path.join(out, name + ".hodfork-%s.json" % T)) as f:
            said = json.load(f)
        check(said == info and said["profile"] == "hodfork-" + T and said["target"] == T and relocmodule.runs_anywhere(said)
              and said["pe_name"] == name.lower() + ".dll", "its description names the target; the game's own names stay .dll")
        got = {s for v in info["runtime_imports"].values() for s in v}
        check(got and got <= set(need) and all(k.startswith("librex") for k in info["runtime_imports"]),
              "its imports are the SDK's (%d functions), the system's are left out" % len(got))
        # a library it needs that lacks one function: refused by the import check, as the linker isn't asked again
        k = sorted(info["runtime_imports"])[0]
        shutil.copyfile(os.path.join(sdk, k), os.path.join(tmp, k))
        elf(os.path.join(sdk, k))
        refuses(lambda: mt.imports(lib, p, cc, link, em._ninja_unescape), "no library it names has", "a real module without %s's functions" % k)
        shutil.copyfile(os.path.join(tmp, k), os.path.join(sdk, k))
        test_engine(tmp, p, ref, work)
        test_player(tmp, pm, cc, sdk)
    finally:
        em.PROFILES["hodfork"] = old
        shutil.rmtree(work, ignore_errors=True)


def test_engine(tmp, p, ref, work):
    """The AI engine compiled for the target: with the header of the module just built, as a clone's build does."""
    import glob
    gen = glob.glob(os.path.join(work, "generated", "*", "*_init.h"))
    if not gen:
        check(False, "the built enemy's header is there")
        return
    text = "".join(open(f, encoding="utf-8", errors="replace").read() for f in glob.glob(os.path.join(os.path.dirname(gen[0]), "*.cpp")))
    think = re.search(r"DEFINE_REX_FUNC\((sub_[0-9A-F]{8})\)", text).group(1)
    inc = em.replace_gen_include(em._ninja_unescape(ref["comp"]["INCLUDES"]), ref["gen_dir"], os.path.dirname(gen[0]))
    flags = em._strip_pch(em._ninja_unescape(ref["comp"]["FLAGS"]))
    cmd = '%s %s -DHODAI_HEADER=\\"%s\\" -DHODAI_THINK=%s -DHODAI_THINK_IMP=__imp__%s -DHODAI_AI_AREA=0x88000000u%s%s %s %s -o "%s" -c "%s"' % (
        ref["compiler"], ref["comp"]["DEFINES"], os.path.basename(gen[0]), think, think, em.box_defines("DLL_FCzombi"),
        mt.engine_flags(p), inc, flags, os.path.join(tmp, "engine.o"), os.path.join(em.ENGINE_DIR, "hodai_engine.cpp"))
    r = mt.run(cmd, capture_output=True, text=True)
    errors = [x for x in r.stderr.splitlines() if "error:" in x]
    check(not r.returncode, "the AI engine compiles for arm64 Android%s" % "".join("\n     " + x[-220:] for x in errors[:8]))


def test_player(tmp, pm, cc, sdk):
    """A player module (Simon's, rebased to seat 12)."""
    import glob
    from hodlib import library, xexclone
    src = os.path.join(library.CONTENT, "2DFBA40020122B64483033DAAF9ABDCA3D88E1CB58", "data", "player", "dllSimon.dll")
    if not os.path.isfile(src):
        print("skip a player module: package 15 is not here")
        return
    out, work, dll = os.path.join(tmp, "player"), os.path.join(tmp, "player work"), os.path.join(tmp, "dllTest12.dll")
    with open(src, "rb") as f, open(dll, "wb") as g:
        g.write(xexclone.build(f.read())[0])

    def build():
        return pm.build("hodfork", dll, out, work=work, log=lambda m: None, target=T)
    for n in ("rexkernel", "rexppc", "rexbase"):
        elf(os.path.join(sdk, "lib%s.so" % n))
    refuses(build, "link failed", "a player module whose SDK lacks the functions it needs")
    stand_ins(cc, sdk, glob.glob(os.path.join(work, "obj", "*.obj")))
    info = build()
    check(info["library"] == "libharmonyrecomp_dlltest12.so" and os.path.isfile(os.path.join(out, info["library"]))
          and info["modules_line"] == "module data/player/dlltest12.dll|dlltest12.dll|modules/libharmonyrecomp_dlltest12.so"
          and info["runtime_checked"] == "librexkernel.so" and info["runtime_stamp"][0].startswith("id:")
          and os.path.isfile(os.path.join(out, "dllTest12.hodfork-%s.json" % T)), "a player module is built for arm64 Android")


def main():
    os.makedirs(os.path.join(ROOT, "work"), exist_ok=True)
    tmp = tempfile.mkdtemp(dir=os.path.join(ROOT, "work"))
    try:
        test_commands(os.path.join(tmp, "a"))
        if "--ndk" in sys.argv:
            test_ndk(tmp, sys.argv[sys.argv.index("--fork") + 1] if "--fork" in sys.argv else None)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("%d failed" % len(FAILS) if FAILS else "all ok")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
