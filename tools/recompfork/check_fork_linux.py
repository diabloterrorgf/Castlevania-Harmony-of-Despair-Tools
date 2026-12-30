"""Compile OpenHoD's own sources for x86-64 Linux on a PC without Linux headers (docs/research/PLATFORMS_PLAN.md X3).
Normal priority.

usage: py -3 -I tools/recompfork/check_fork_linux.py [--tree FORK_CHECKOUT] [--generated DIR] [--sdk DIR]
                                                     [--also FILE ...] [--only TEXT] [--jobs N] [--log FILE]

As check_fork_arm64.py (its functions do the work: same stub SDK, same copy of the sources, same output), but Clang 22
compiles for x86_64-unknown-linux-gnu: __linux__ and __gnu_linux__ are defined and __ANDROID__ is not, CMakeLists.txt's
target is linux-x64, and the SDK's x86-64 Linux flags are on (-msse4.1 -mcmodel=medium).
  --generated DIR  the generated code whose headers are used (default: the checkout's own, else HarmonyRecomp-sdk's)
  --sdk DIR        the installed SDK whose headers are used (default: the sdk*/win-amd64 there that was built from the
                   commit in the checkout's sdk-pin.txt, else sdk-gfx's)
  --also, --only, --log   as there (log: recomps/hodfork/linux-check/<checkout>.log)
  --jobs N         compilers at a time (default half the cores)

What it proves: our sources' Linux branches, the ones Android doesn't take included, parse, type-check and make x86-64
ELF objects. What it doesn't: the C and C++ library headers are the Android NDK's (bionic, libc++), not glibc and
libstdc++ (sys/timeb.h, which only glibc has, is an empty file here). A header that only those need, a name only bionic
has, and overloads that differ are not found here; nothing
is linked or run; the game's generated code and the SDK are not compiled.
"""
import argparse
import glob
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import check_fork_arm64 as arm  # noqa: E402
import fork_env as fe  # noqa: E402

TOOLCHAIN = """set(CMAKE_SYSTEM_NAME Linux)
set(CMAKE_SYSTEM_PROCESSOR x86_64)
set(CMAKE_TRY_COMPILE_TARGET_TYPE STATIC_LIBRARY)   # (there is no Linux libc to link)
set(CMAKE_FIND_ROOT_PATH_MODE_PROGRAM NEVER)
foreach (_l IN ITEMS C CXX ASM)
  set(CMAKE_${_l}_COMPILER_TARGET x86_64-unknown-linux-gnu)
endforeach ()
set(CMAKE_C_COMPILER "@LLVM@/clang.exe")
set(CMAKE_CXX_COMPILER "@LLVM@/clang++.exe")
set(CMAKE_ASM_COMPILER "@LLVM@/clang.exe")
# (bionic's headers ask for an Android version; the two names mean nothing to our code)
set(_c "-nostdinc -isystem \\"@SHIM@\\" -isystem \\"@RES@/include\\" -isystem \\"@INC@/x86_64-linux-android\\" -isystem \\"@INC@\\"")
set(_f "-D__ANDROID_API__=@API@ -D__ANDROID_MIN_SDK_VERSION__=@API@ -msse4.1 -mcmodel=medium")
set(CMAKE_C_FLAGS_INIT "${_f} ${_c}")
set(CMAKE_ASM_FLAGS_INIT "${_f} ${_c}")
set(CMAKE_CXX_FLAGS_INIT "${_f} -nostdinc++ -isystem \\"@INC@/c++/v1\\" ${_c}")
"""


def pinned_sdk(tree):
    """The installed SDK of the commit the checkout names."""
    with open(os.path.join(tree, "sdk-pin.txt"), encoding="utf-8") as f:
        pin = next((line[7:].strip() for line in f if line.startswith("commit=")), "")
    for stamp in sorted(glob.glob(os.path.join(fe.FORK, "sdk*", fe.SDK_DIRS["windows-x64"], "hodfork-sdk-commit.txt"))):
        with open(stamp, encoding="utf-8") as f:
            if pin and f.read().strip() == pin:
                return os.path.dirname(stamp)
    print("no installed SDK is of the pinned commit %s: sdk-gfx's headers are used and may be older" % pin[:8])
    return None


def toolchain(shim):
    llvm = fe.LLVM
    res = glob.glob(os.path.join(os.path.dirname(llvm), "lib", "clang", "*"))
    inc = glob.glob(os.path.join(fe.ndk_dir() or "", "toolchains", "llvm", "prebuilt", "*", "sysroot", "usr", "include"))
    if not res or not inc:
        sys.exit("missing: Clang 22 or the Android NDK in toolchain\\")
    text = TOOLCHAIN
    for name, value in (("@LLVM@", llvm), ("@RES@", res[0]), ("@INC@", inc[0]), ("@API@", str(fe.ANDROID_API)),
                        ("@SHIM@", shim)):
        text = text.replace(name, value.replace("\\", "/"))
    return text


def main(argv=None):
    ap = argparse.ArgumentParser(usage=__doc__)
    ap.add_argument("--tree", default=os.path.join(fe.FORK, "HarmonyRecomp-sdk"))
    ap.add_argument("--generated")
    ap.add_argument("--sdk")
    ap.add_argument("--also", action="append", default=[])
    ap.add_argument("--only", action="append", default=[])
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) // 2))
    ap.add_argument("--log")
    a = ap.parse_args(argv)
    tree = os.path.abspath(a.tree)
    generated = os.path.abspath(a.generated or os.path.join(tree, "generated"))
    if not a.generated and not os.path.isdir(generated):
        generated = os.path.join(fe.FORK, "HarmonyRecomp-sdk", "generated")
        print("generated headers: " + generated)
    for need in (os.path.join(tree, "cmake", "hod_targets.cmake"), os.path.join(generated, "default")):
        if not os.path.exists(need):
            sys.exit("missing: " + need)
    top = os.path.join(fe.FORK, "linux-check", os.path.basename(tree))
    os.makedirs(top, exist_ok=True)
    dst, gns, ours = arm.prepare(tree, top, a.also, generated, os.path.abspath(a.sdk) if a.sdk else pinned_sdk(tree))
    if ours:
        print("from HoD Tools, not in the checkout yet: " + " ".join(os.path.basename(n) for n in ours))
    shim = os.path.join(top, "glibc-names")
    arm.put(os.path.join(shim, "sys", "timeb.h"), "")
    env, build, tc = fe.build_env(), os.path.join(top, "build"), os.path.join(top, "toolchain.cmake")
    text = toolchain(shim)
    if os.path.isfile(tc) and open(tc, encoding="utf-8").read() != text:   # (CMake takes its flags on the first run only)
        shutil.rmtree(build, ignore_errors=True)
    arm.put(tc, text)
    r = subprocess.run([fe.which("cmake", env), "-S", dst, "-B", build, "-G", "Ninja", "-DCMAKE_BUILD_TYPE=Release",
                        "-DCMAKE_TOOLCHAIN_FILE=" + tc,
                        "-DCMAKE_PREFIX_PATH=" + os.path.join(top, "sdk"), "-DCMAKE_FIND_ROOT_PATH_MODE_PACKAGE=BOTH",
                        "-DHARMONYRECOMP_GNS_DIR=" + gns], env=env, capture_output=True, text=True, errors="replace")
    if r.returncode or "OpenHoD target: linux-x64" not in r.stdout:
        print(r.stdout[-2000:] + r.stderr[-4000:])
        sys.exit("error: CMake failed, or the target isn't linux-x64")
    ninja = fe.which("ninja", env)
    listed = subprocess.run([ninja, "-C", build, "-t", "targets", "all"], env=env, capture_output=True, text=True).stdout
    objects = sorted({line.rsplit(": ", 1)[0] for line in listed.splitlines() if line.rsplit(": ", 1)[0].endswith(".o")})
    if a.only:
        objects = [o for o in objects if any(t.replace("\\", "/") in o for t in a.only)]
    if not objects:
        sys.exit("error: no file to compile")
    arm.put(os.path.join(build, "check.ninja"), "include build.ninja\nbuild hod_check_all: phony %s\n"
            % " ".join(o.replace("$", "$$").replace(" ", "$ ").replace(":", "$:") for o in objects))
    r = subprocess.run([ninja, "-C", build, "-f", "check.ninja", "-k", "0", "-j", str(a.jobs), "hod_check_all"], env=env,
                       capture_output=True, text=True, errors="replace")
    output = r.stdout + r.stderr
    log = os.path.abspath(a.log) if a.log else top + ".log"
    with open(log, "w", encoding="utf-8") as f:
        f.write(output)
    bad = arm.errors(output, dst)
    if r.returncode and not bad:
        print(output[-3000:])
        sys.exit("error: ninja failed")
    for name, line in sorted(bad.items()):
        print("FAIL %s\n       %s" % (name, line[:300]))
    print("check_fork_linux: %d files, %s (log: %s)" % (len(objects), "%d DON'T COMPILE" % len(bad) if bad else "OK", log))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
