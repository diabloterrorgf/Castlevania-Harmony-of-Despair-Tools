"""The ReXGlue SDK for Android: configure, build, install as a package, and run its tests on the emulator.

    py -3 -I tools/recompfork/sdk_android.py build  [--cpu arm64|x86-64|both] [--tests] [--jobs N] [--sdk DIR]
    py -3 -I tools/recompfork/sdk_android.py stage  [--cpu ...]            copies what a device needs, without debug data
    py -3 -I tools/recompfork/sdk_android.py test DEVICE [--cpu ...] [--only TEXT] [--seconds N] [--workers N]
                                                               [--minutes N] [--rest] [--module LIB[,STORE,LOAD]]

build     builds the SDK in DIR (default recomps/hodfork/rexglue-sdk-android) with the NDK in toolchain/, installs it in
          DIR/out/install/android-<cpu> and builds tests/android_package against that. --tests adds the unit tests.
test      pushes the staged files to /data/local/tmp/rexsdk of a running device of tools/android_emu.py and runs the
          package program, then the unit tests, ten to a process and split over the workers. A group that doesn't pass
          whole runs again with every test in a process of its own (as ctest does), and only that result counts.
          --only runs the tests whose name contains TEXT. --minutes starts no new test after that time; --rest goes on
          with the tests that have no result yet from this device and CPU. --module (as often as needed) also pushes a
          recompiled module for the package program to load; with the guest addresses of two of its functions it runs
          them (tests/android_package/main.cpp). --only - runs no unit test. It starts and stops no device.
          All tests of one CPU take several minutes: ask the Game test coordinator for the time first.

Downloads nothing: the SDK folder needs its third-party sources. See docs/research/PLATFORMS_PLAN.md 2.3.
"""
import argparse
import concurrent.futures
import glob
import hashlib
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import android_emu  # noqa: E402
import fork_env as fe  # noqa: E402

CPUS = {"arm64": ("arm64-v8a", "android-arm64", "aarch64-linux-android"),   # (ABI, folder under out/, NDK triple)
        "x86-64": ("x86_64", "android-amd64", "x86_64-linux-android")}
DEVICE_DIR = "/data/local/tmp/rexsdk"   # (REXGLUE_TEST_DEVICE_DIR in the SDK's tests/unit/CMakeLists.txt)
PROGRAMS = ("unit_tests", "cross_module_tests", "rex-crash-test", "rex-sample-console", "rex-sample-title")
CMAKE_DIR = os.path.join(fe.VS, "Common7", "IDE", "CommonExtensions", "Microsoft", "CMake")
CMAKE = os.path.join(CMAKE_DIR, "CMake", "bin", "cmake.exe")
NINJA = os.path.join(CMAKE_DIR, "Ninja", "ninja.exe")

GROUP = 10   # tests in one process, while they pass

# One worker on the device: every WORKERS-th group of the list, a test's exit code in out/rN, the output of a failure in
# out/fN. Arguments: worker, workers, seconds for one process, seconds for the whole run.
LOOP = """cd %(dir)s; export LD_LIBRARY_PATH=$PWD TMPDIR=$PWD/tmp$1 HOME=$PWD/home$1; mkdir -p $TMPDIR $HOME
i=0; end=$(($(date +%%s) + $4)); : > out/r$1; : > out/f$1
while IFS= read -r g; do
  if [ $((i %% $2)) -eq $1 ]; then
    if [ $(date +%%s) -ge $end ]; then break; fi
    timeout $3 ./unit_tests --benchmark-samples 1 --benchmark-warmup-time 0 "$g" > out/o$1 2>&1 < /dev/null; c=$?
    if [ $c -eq 0 ] && grep -q "^All tests passed (.* in $(wc -l < part$i | tr -d ' ') test case" out/o$1; then
      while IFS= read -r t; do echo "0|$t"; done < part$i >> out/r$1
    else
      while IFS= read -r t; do
        if [ $(date +%%s) -ge $end ]; then break; fi
        timeout $3 ./unit_tests --benchmark-samples 1 --benchmark-warmup-time 0 "$t" > out/o$1 2>&1 < /dev/null; c=$?
        echo "$c|$t" >> out/r$1
        if [ $c -ne 0 ]; then { echo "##### exit $c: $t"; tail -n 60 out/o$1; } >> out/f$1; fi
      done < part$i
    fi
  fi
  i=$((i+1))
done < groups
echo done >> out/r$1
"""


def run(cmd, log):
    with open(log, "a", encoding="utf-8") as f:
        f.write("\n> %s\n" % subprocess.list2cmdline(cmd))
        f.flush()
        code = subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL).returncode
    if code:
        with open(log, encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()
        bad = [n for n in lines if "error:" in n or "CMake Error" in n or "undefined symbol" in n]
        raise SystemExit("\n".join(["failed with %d, see %s" % (code, log)] + [n[:300] for n in bad[:20] or lines[-10:]]))


def cmake_args(ndk, abi):
    return ["-G", "Ninja", "-DCMAKE_MAKE_PROGRAM=" + NINJA,
            "-DCMAKE_TOOLCHAIN_FILE=" + os.path.join(ndk, "build", "cmake", "android.toolchain.cmake"),
            "-DANDROID_ABI=" + abi, "-DANDROID_PLATFORM=android-%d" % fe.ANDROID_API, "-DANDROID_STL=c++_shared",
            "-DCMAKE_BUILD_TYPE=Release"]


def build(sdk, cpu, tests, jobs):
    ndk = fe.ndk_dir()
    if not ndk:
        raise SystemExit("no Android NDK in toolchain")
    abi, _, _ = CPUS[cpu]
    tree = os.path.join(sdk, "out", "build", "android-" + abi)
    package = os.path.join(sdk, "out", "install", "android-" + abi)
    user = os.path.join(sdk, "out", "build", "package-" + abi)
    os.makedirs(tree, exist_ok=True)
    log = os.path.join(tree, "sdk_android.log")
    open(log, "w").close()
    run([CMAKE, "-S", sdk, "-B", tree, "-DREXGLUE_ENABLE_TRACY=OFF", "-DREXGLUE_BUILD_TESTS=ON",
         "-DCMAKE_EXPORT_COMPILE_COMMANDS=ON"] + cmake_args(ndk, abi), log)
    run([NINJA, "-C", tree, "-j%d" % jobs, "all"] + (["rexglue_tests"] if tests else []), log)
    run([CMAKE, "--install", tree, "--prefix", package], log)
    run([CMAKE, "-S", os.path.join(sdk, "tests", "android_package"), "-B", user,
         "-Drexglue_DIR=" + os.path.join(package, "lib", "cmake", "rexglue"),
         "-DSDL3_DIR=" + os.path.join(package, "lib", "cmake", "SDL3")] + cmake_args(ndk, abi), log)
    run([CMAKE, "--build", user], log)
    return "%s: built, package in %s" % (cpu, package)


def stage(sdk, cpu):
    abi, out, triple = CPUS[cpu]
    llvm = os.path.join(fe.ndk_dir(), "toolchains", "llvm", "prebuilt", "windows-x86_64")
    files = glob.glob(os.path.join(glob.escape(os.path.join(sdk, "out", out)), "*.so"))
    files += [os.path.join(sdk, "out", out, p) for p in PROGRAMS]
    files += [os.path.join(sdk, "out", "build", "package-" + abi, "rex-android-package"),
              os.path.join(llvm, "sysroot", "usr", "lib", triple, "libc++_shared.so")]
    to = os.path.join(sdk, "out", "stage-" + abi)
    shutil.rmtree(to, ignore_errors=True)
    os.makedirs(to)

    def strip(path):
        subprocess.run([os.path.join(llvm, "bin", "llvm-strip.exe"), "--strip-debug", "-o",
                        os.path.join(to, os.path.basename(path)), path], check=True)
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        list(pool.map(strip, files))
    shutil.copytree(os.path.join(sdk, "tests", "fixtures", "filesystem"), os.path.join(to, "fixtures"))
    return to


def escaped(name):
    """A test's name as Catch2 takes it on the command line."""
    for c in '\\,["*':
        name = name.replace(c, "\\" + c)
    return name


def test(device, sdk, cpu, only, seconds, workers, minutes, rest, modules):
    if not android_emu.booted(device):
        raise SystemExit("%s is not running: py -3 -I tools/android_emu.py start %s" % (device, device))

    def sh(command, **kw):
        return android_emu.adb(device, "shell", command, capture_output=True, text=True, encoding="utf-8",
                               errors="replace", stdin=subprocess.DEVNULL, **kw)
    report = os.path.join(sdk, "out", "android-test-%s-%s.txt" % (device, cpu))
    kept = report[:-4] + "-results.txt"   # (the build, then one line "exit code|name as on the command line" per test)
    before = {}
    folder = stage(sdk, cpu)
    with open(os.path.join(folder, "unit_tests"), "rb") as f:
        build_id = "build " + hashlib.sha256(f.read()).hexdigest()
    if rest and os.path.isfile(kept):
        with open(kept, encoding="utf-8") as f:
            lines = f.read().splitlines()
        if lines[:1] != [build_id]:
            raise SystemExit("--rest: the results in %s are of another build; run without --rest" % kept)
        before = {n: c for c, n in (r.split("|", 1) for r in lines[1:])}
    sh("rm -rf %s; mkdir -p %s/out" % (DEVICE_DIR, DEVICE_DIR))
    push = android_emu.adb(device, "push", "--", *[os.path.join(folder, n) for n in os.listdir(folder)], DEVICE_DIR + "/",
                           capture_output=True, text=True)
    if push.returncode:
        raise SystemExit("push failed: " + push.stderr[-500:])
    sh("cd %s; chmod 755 unit_tests cross_module_tests rex-*" % DEVICE_DIR)
    inside = "cd %s; export LD_LIBRARY_PATH=$PWD; " % DEVICE_DIR
    given = []
    for m in modules:
        path, comma, functions = m.partition(",")
        name = os.path.basename(path)
        push = android_emu.adb(device, "push", path, DEVICE_DIR + "/", capture_output=True, text=True)
        if push.returncode:
            raise SystemExit("push failed: " + push.stderr[-500:])
        given.append("%s/%s%s%s" % (DEVICE_DIR, name, comma, functions))
    package = sh(inside + " ".join(["./rex-android-package $PWD"] + given) + " 2>&1; echo exit $?")
    print(package.stdout.strip())
    good = package.stdout.strip().endswith("\nexit 0")
    if only == "-":
        return 0 if good else 1
    listed = sh(inside + "./unit_tests --list-tests --verbosity quiet")
    names = [n.strip() for n in listed.stdout.splitlines() if n.strip() and only.lower() in n.lower()]
    if not names:
        raise SystemExit("no tests listed: " + (listed.stdout + listed.stderr)[-800:])
    names = [n for n in map(escaped, names) if n not in before]
    groups = [names[i:i + GROUP] for i in range(0, len(names), GROUP)]
    lists = os.path.join(folder, "lists")
    os.makedirs(lists)
    files = {"groups": "".join(",".join(g) + "\n" for g in groups), "loop.sh": LOOP % {"dir": DEVICE_DIR}}
    files.update(("part%d" % i, "".join(n + "\n" for n in g)) for i, g in enumerate(groups))
    for name, text in files.items():
        with open(os.path.join(lists, name), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    push = android_emu.adb(device, "push", lists + os.sep + ".", DEVICE_DIR + "/", capture_output=True, text=True)
    if push.returncode:
        raise SystemExit("push failed: " + push.stderr[-500:])
    began = time.time()
    with concurrent.futures.ThreadPoolExecutor(workers) as pool:
        list(pool.map(lambda n: sh("sh %s/loop.sh %d %d %d %d" % (
            DEVICE_DIR, n, workers, seconds, minutes * 60)), range(workers)))
    rows = [r for r in sh("cat %s/out/r*" % DEVICE_DIR).stdout.splitlines() if r]
    ended = rows.count("done")
    results = [r.split("|", 1) for r in rows if "|" in r]
    skipped = sum(r[0] == "4" for r in results)   # (Catch2: every test of the run was skipped)
    bad = [r for r in results if r[0] not in ("0", "4")]
    before.update((n, c) for c, n in results)
    with open(kept, "w", encoding="utf-8", newline="\n") as f:
        f.write(build_id + "\n" + "".join("%s|%s\n" % (c, n) for n, c in before.items()))
    with open(report, "a" if rest else "w", encoding="utf-8") as f:
        f.write(sh("cat %s/out/f*" % DEVICE_DIR).stdout)
    print("%s on %s: %d of %d tests run, %d passed, %d skipped, %d failed, %d s; output of the failures: %s" % (
        cpu, device, len(results), len(names), len(results) - len(bad) - skipped, skipped, len(bad), time.time() - began, report))
    failed = [n for n, c in before.items() if c not in ("0", "4")]
    if rest:
        print("with the runs before: %d tests have a result, %d of them failed" % (
            len(before), len(failed)))
    for code, name in bad:
        print("  exit %s  %s" % (code, name))
    return 0 if not failed and ended == workers and len(results) == len(names) and good else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=("build", "stage", "test"))
    ap.add_argument("device", nargs="?", choices=tuple(android_emu.DEVICES))
    ap.add_argument("--cpu", choices=tuple(CPUS) + ("both",), default="both")
    ap.add_argument("--sdk", default=os.path.join(fe.FORK, "rexglue-sdk-android"))
    ap.add_argument("--tests", action="store_true")
    ap.add_argument("--jobs", type=int, default=14)
    ap.add_argument("--only", default="")
    ap.add_argument("--seconds", type=int, default=60, help="longest time one test process may take")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--minutes", type=float, default=60, help="start no new test after this time")
    ap.add_argument("--module", action="append", default=[], metavar="LIB[,STORE,LOAD]")
    ap.add_argument("--rest", action="store_true", help="only the tests without a result yet")
    a = ap.parse_args(argv)
    cpus = tuple(CPUS) if a.cpu == "both" else (a.cpu,)
    sdk = os.path.abspath(a.sdk)
    if a.what == "test":
        if not a.device:
            ap.error("name a device")
        return max([test(a.device, sdk, c, a.only, a.seconds, a.workers, a.minutes, a.rest, a.module) for c in cpus])
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        for line in pool.map(lambda c: build(sdk, c, a.tests, a.jobs) if a.what == "build" else stage(sdk, c), cpus):
            print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
