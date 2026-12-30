"""Compile OpenHoD's own sources for Android arm64 with the NDK (docs/research/PLATFORMS_PLAN.md G6). Normal priority.

usage: py -3 -I tools/recompfork/check_fork_arm64.py [--tree FORK_CHECKOUT] [--sdk-dir DIR] [--also FILE ...] [--only TEXT]
                                                          [--log FILE]

The checkout's real CMakeLists.txt and compile flags, the real ReXGlue headers and its generated headers; nothing is
linked and the game's generated code is not compiled (no SDK for Android yet). Compiled are the mod host, the online
code, Lua, wasm3 and WAMR. Prints each file that does not compile with its first error, grouped, and a count.
  --sdk-dir DIR  the ReXGlue SDK whose headers the checkout needs, any target's (default recomps/hodfork/sdk-gfx/win-amd64)
  --also FILE    compile this file of the checkout too, with the host's flags (a test: src/hod/tests/test_platform.cpp)
  --only TEXT    compile only files whose path holds TEXT (may be given again)
  --log FILE     the compiler's whole output (default recomps/hodfork/arm64-check/<checkout>.log)
Exit code 0 when everything compiles. The checkout is only read: the build runs on a copy of its src\\ in
recomps/hodfork/arm64-check/<checkout>, where a second run compiles only what changed. One run per checkout at a time.
WAMR files that the checkout doesn't have yet come from tools/hodproxy/behaviour/wamr; they are named.
"""
import argparse
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_gns  # noqa: E402
import fork_env as fe  # noqa: E402

TARGET = "android-arm64"
WAMR = "src/hod/behaviour/proxy/hodproxy/behaviour/wamr"
STUB = """
function (rexglue_project name)
endfunction ()
function (_hod_check_flags name)   # rexglue_project.cmake's host settings and rex::base's interface, without its libraries
  target_include_directories(${name} PRIVATE ${CMAKE_CURRENT_SOURCE_DIR} ${CMAKE_CURRENT_SOURCE_DIR}/src
                             ${CMAKE_CURRENT_SOURCE_DIR}/generated/default)
  target_include_directories(${name} SYSTEM PRIVATE "@SDK@/include")
  target_compile_definitions(${name} PRIVATE REX_PHYSICAL_OFFSET_IN_CODE=0 NOMINMAX WIN32_LEAN_AND_MEAN)
endfunction ()
function (rexglue_setup_host_library name)
  _hod_check_flags(${name})
endfunction ()
function (rexglue_setup_target name)
  _hod_check_flags(${name})
endfunction ()
if (NOT TARGET SDL3::SDL3)   # (the SDK's package brings it; its headers lie among the SDK's)
  add_library(SDL3::SDL3 INTERFACE IMPORTED GLOBAL)
  target_include_directories(SDL3::SDL3 INTERFACE "@SDK@/include")
endif ()
"""


def put(path, text):
    """Write a file only when it changes, so the build doesn't start over."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            if f.read() == text:
                return
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def same(a, b):
    x, y = os.stat(a), os.stat(b)
    return x.st_size == y.st_size and x.st_mtime_ns == y.st_mtime_ns


def sync(src, dst, keep=()):
    """Make dst the same as src (files by size and time); keep: files of dst that src doesn't have."""
    want = set()
    for d, _, files in os.walk(src):
        rel = os.path.relpath(d, src)
        os.makedirs(os.path.join(dst, rel), exist_ok=True)
        for n in files:
            p = os.path.normpath(os.path.join(rel, n))
            want.add(p)
            if not os.path.isfile(os.path.join(dst, p)) or not same(os.path.join(src, p), os.path.join(dst, p)):
                shutil.copy2(os.path.join(src, p), os.path.join(dst, p))
    for d, _, files in os.walk(dst):
        for n in files:
            p = os.path.normpath(os.path.relpath(os.path.join(d, n), dst))
            if p not in want and p not in keep:
                os.remove(os.path.join(dst, p))


def add_wamr(tree, dst):
    """WAMR files that HoD Tools has and the checkout doesn't -> their names."""
    ours = os.path.join(fe.ROOT, "tools", "hodproxy", "behaviour", "wamr")
    out = []
    for top in [os.path.join(ours, "src")] + [os.path.join(ours, n) for n in os.listdir(ours) if n.endswith(".c")]:
        for d, _, files in os.walk(top) if os.path.isdir(top) else [(ours, [], [os.path.basename(top)])]:
            for n in files:
                rel = os.path.relpath(os.path.join(d, n), ours)
                if not os.path.isfile(os.path.join(tree, WAMR, rel)):
                    to = os.path.join(dst, WAMR, rel)
                    os.makedirs(os.path.dirname(to), exist_ok=True)
                    if not os.path.isfile(to) or not same(os.path.join(d, n), to):
                        shutil.copy2(os.path.join(d, n), to)
                    out.append(os.path.normpath(os.path.join(os.path.relpath(WAMR, "src"), rel)))
    return out


def link(new, to):
    """`new` is the folder `to` (a junction on Windows: needs no rights)."""
    if os.path.lexists(new):
        os.rmdir(new) if os.name == "nt" else os.remove(new)
    if os.name == "nt":
        import _winapi
        _winapi.CreateJunction(to, new)
    else:
        os.symlink(to, new)


def prepare(tree, top, also, generated=None, sdk=None):
    dst = os.path.join(top, "tree")
    os.makedirs(dst, exist_ok=True)
    missing = []
    # (the WAMR files we add stay: sync() would delete and add_wamr() copy them again in each run)
    ours = add_wamr(tree, dst)
    sync(os.path.join(tree, "src"), os.path.join(dst, "src"), set(ours))
    sync(os.path.join(tree, "cmake"), os.path.join(dst, "cmake"))
    link(os.path.join(dst, "generated"), generated or os.path.join(tree, "generated"))
    put(os.path.join(dst, "harmonyrecomp_manifest.toml"), "")
    version = os.path.join(tree, "version.txt")   # (CMakeLists.txt reads it, since 1.0.0)
    if os.path.isfile(version):
        with open(version, encoding="utf-8") as f:
            put(os.path.join(dst, "version.txt"), f.read())
    with open(os.path.join(tree, "CMakeLists.txt"), encoding="utf-8") as f:
        text = f.read()
    if also:
        for n in also:
            if not os.path.isfile(os.path.join(tree, n)):
                missing.append(n)
        text += "\nadd_library(hod_check_also OBJECT %s)\n" % " ".join('"%s"' % n.replace("\\", "/") for n in also)
        text += ("foreach (_p IN ITEMS INCLUDE_DIRECTORIES COMPILE_DEFINITIONS COMPILE_OPTIONS)\n"
                 "  set_property(TARGET hod_check_also PROPERTY ${_p} \"$<TARGET_PROPERTY:harmonyrecomp_common,${_p}>\")\n"
                 "endforeach ()\n")
    if missing:
        sys.exit("error: not in %s: %s" % (tree, ", ".join(missing)))
    put(os.path.join(dst, "CMakeLists.txt"), text)
    sdk = sdk or os.path.join(fe.FORK, "sdk-gfx", fe.SDK_DIRS["windows-x64"])   # (its headers are the same for every target)
    cfg = os.path.join(top, "sdk", "lib", "cmake", "rexglue")
    put(os.path.join(cfg, "rexglueConfig.cmake"), STUB.replace("@SDK@", sdk.replace("\\", "/")))
    put(os.path.join(cfg, "rexglueConfigVersion.cmake"),
        "set(PACKAGE_VERSION 0.14.0)\nset(PACKAGE_VERSION_COMPATIBLE TRUE)\nset(PACKAGE_VERSION_EXACT TRUE)\n")
    # GameNetworkingSockets: only its headers are used (they are the same for every target)
    gns = os.path.join(top, "gns")
    for n in ("libGameNetworkingSockets_s.a", "libprotobuf.a", "libcrypto.a"):
        put(os.path.join(gns, "lib", n), "")
    link(os.path.join(gns, "include"), os.path.join(fe.FORK, "gns-out", fe.GNS_DIRS["windows-x64"], "include"))
    return dst, gns, ours


def errors(output, dst):
    """Ninja's output -> {source: its first error}, with paths of the checkout."""
    text = output.replace("\\", "/").replace(dst.replace("\\", "/") + "/", "")
    out, cur = {}, None
    for line in text.splitlines():
        m = re.match(r"FAILED: (?:\[code=\d+\] )?(\S+)", line)
        if m:
            cur = re.sub(r"^CMakeFiles/[^/]+\.dir/|\.o$", "", m.group(1))
            out[cur] = "(no error line)"
        elif cur and out[cur] == "(no error line)" and re.search(r"\b(fatal )?error: ", line):
            out[cur] = line.strip()
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(usage=__doc__)
    ap.add_argument("--tree", default=os.path.join(fe.FORK, "HarmonyRecomp-sdk"))
    ap.add_argument("--sdk-dir")
    ap.add_argument("--also", action="append", default=[])
    ap.add_argument("--only", action="append", default=[])
    ap.add_argument("--log")
    a = ap.parse_args(argv)
    tree = os.path.abspath(a.tree)
    why = fe.why_not(TARGET)
    if why:
        sys.exit("missing: " + why)
    for need, what in (("cmake/hod_targets.cmake", "an older checkout"), ("generated/default", "no generated code: run its codegen, or copy generated")):
        if not os.path.exists(os.path.join(tree, need)):
            sys.exit("missing: %s in %s (%s)" % (need, tree, what))
    sdk = os.path.abspath(a.sdk_dir) if a.sdk_dir else None
    if sdk and not os.path.isdir(os.path.join(sdk, "include", "rex")):
        sys.exit("missing: include/rex in %s (an installed SDK, such as sdk-gfx/win-amd64)" % sdk)
    top = os.path.join(fe.FORK, "arm64-check", os.path.basename(tree))
    os.makedirs(top, exist_ok=True)
    dst, gns, ours = prepare(tree, top, a.also, sdk=sdk)
    if ours:
        print("from HoD Tools, not in the checkout yet: " + " ".join(os.path.basename(n) for n in ours))
    env, build = fe.build_env(), os.path.join(top, "build")
    r = subprocess.run([fe.which("cmake", env), "-S", dst, "-B", build, "-G", "Ninja", "-DCMAKE_BUILD_TYPE=Release",
                        *build_gns.compiler_args(TARGET, fe.buildtarget.host(), fe.ndk_dir()),
                        "-DANDROID_DISABLE_FORMAT_STRING_CHECKS=ON",   # (as the fork's preset: port_common.h's Fmt)
                        "-DCMAKE_PREFIX_PATH=" + os.path.join(top, "sdk"), "-DHARMONYRECOMP_GNS_DIR=" + gns],
                       env=env, capture_output=True, text=True, errors="replace")
    if r.returncode:
        print(r.stdout[-2000:] + r.stderr[-4000:])
        sys.exit("error: CMake failed")
    ninja = fe.which("ninja", env)
    listed = subprocess.run([ninja, "-C", build, "-t", "targets", "all"], env=env, capture_output=True, text=True).stdout
    objects = sorted({line.rsplit(": ", 1)[0] for line in listed.splitlines() if line.rsplit(": ", 1)[0].endswith(".o")})
    if a.only:
        objects = [o for o in objects if any(t.replace("\\", "/") in o for t in a.only)]
    if not objects:
        sys.exit("error: no file to compile")
    # (a response file would be simpler; ninja has none, and Windows ends a command line at 32,767 characters)
    put(os.path.join(build, "check.ninja"), "include build.ninja\nbuild hod_check_all: phony %s\n"
        % " ".join(o.replace("$", "$$").replace(" ", "$ ").replace(":", "$:") for o in objects))
    r = subprocess.run([ninja, "-C", build, "-f", "check.ninja", "-k", "0", "hod_check_all"], env=env, capture_output=True,
                       text=True, errors="replace")
    output = r.stdout + r.stderr
    log = os.path.abspath(a.log) if a.log else top + ".log"
    with open(log, "w", encoding="utf-8") as f:
        f.write(output)
    bad = errors(output, dst)
    if r.returncode and not bad:
        print(output[-3000:])
        sys.exit("error: ninja failed")
    for name, line in sorted(bad.items()):
        print("FAIL %s\n       %s" % (name, line[:300]))
    print("check_fork_arm64: %d files, %s (log: %s)" % (len(objects), "%d DON'T COMPILE" % len(bad) if bad else "OK", log))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
