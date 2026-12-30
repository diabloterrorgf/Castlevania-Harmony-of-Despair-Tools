"""OpenHoD's Android library on the emulator, without an app package.

    py -3 -I tools/recompfork/android_game.py stage [--tree DIR]
    py -3 -I tools/recompfork/android_game.py run DEVICE [--tree DIR] [--seconds N] [--no-data] [--out DIR] [-- GAME OPTIONS]

Build the library first: build_fork.py --target android-arm64 --sdk-dir <the Android SDK package> --any-sdk.
stage   copies what a device needs, without debug data, into DIR/out/stage-android: the game library, its modules, the
        SDK's libraries, the C++ library, the shell program and OpenHoD.toml.
run     pushes that and the game's files (DIR/assets) to /data/local/tmp/openhod of a running device of
        tools/android_emu.py, starts the game without a window, sound or pad (HOD_NO_WINDOW=1, the null graphics
        driver) for at most N seconds (default 60), then brings its output, its log files and the system's log back into
        --out (default DIR/out/android-run). --no-data leaves the game's files on the device as they are.
        The exit code is the game's: 124 = still running when the time was up, 137 = it had to be killed then or
        ended by signal 9, 101 and 102 = the library did not load.

It starts and stops no device: ask the Game test coordinator for the time first. The game's files go nowhere but to the
emulator on this PC. See docs/research/PLATFORMS_PLAN.md 2.3.
"""
import argparse
import concurrent.futures
import glob
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import android_emu  # noqa: E402
import fork_env as fe  # noqa: E402

DEVICE_DIR = "/data/local/tmp/openhod"
MARK = "android_game_run"   # (a file only this tool writes: the --out folder may be emptied)
NO_WINDOW = ["--ui.driver=none", "--apu.driver=none", "--hid.drivers=", "--gpu.driver=null"]


def stage(tree):
    built = os.path.join(tree, "out", "build", "android-arm64-release")
    llvm = os.path.join(fe.ndk_dir(), "toolchains", "llvm", "prebuilt", "windows-x86_64")
    files = glob.glob(os.path.join(glob.escape(built), "*.so"))
    if os.path.join(built, "libharmonyrecomp.so") not in files:
        raise SystemExit("no libharmonyrecomp.so in " + built)
    files += [os.path.join(built, "harmonyrecomp_shell"),
              os.path.join(llvm, "sysroot", "usr", "lib", "aarch64-linux-android", "libc++_shared.so")]
    to = os.path.join(tree, "out", "stage-android")
    shutil.rmtree(to, ignore_errors=True)
    os.makedirs(to)

    def strip(path):
        subprocess.run([os.path.join(llvm, "bin", "llvm-strip.exe"), "--strip-debug", "-o",
                        os.path.join(to, os.path.basename(path)), path], check=True)
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        list(pool.map(strip, files))
    shutil.copy2(os.path.join(tree, "OpenHoD.toml"), to)
    sizes = {n: os.path.getsize(os.path.join(to, n)) for n in os.listdir(to)}
    print("%d files, %.1f MB, the game library %.1f MB, in %s" % (
        len(sizes), sum(sizes.values()) / 1e6, sizes["libharmonyrecomp.so"] / 1e6, to))
    return to


def run(device, tree, seconds, data, out, options):
    if not android_emu.booted(device):
        raise SystemExit("%s is not running: py -3 -I tools/android_emu.py start %s" % (device, device))
    if os.path.isdir(out) and os.listdir(out) and not os.path.isfile(os.path.join(out, MARK)):
        raise SystemExit("--out %s holds something else than an earlier run" % out)
    folder = stage(tree)

    def adb(*args, limit=60):
        """The finished call; returncode None and what came until then when the device doesn't answer in time."""
        try:
            return android_emu.adb(device, *args, capture_output=True, text=True, encoding="utf-8", errors="replace",
                                   stdin=subprocess.DEVNULL, timeout=limit)
        except subprocess.TimeoutExpired as e:
            text = [t.decode("utf-8", "replace") if isinstance(t, bytes) else t or "" for t in (e.stdout, e.stderr)]
            return subprocess.CompletedProcess(args, None, text[0], text[1] + "\nadb: no answer in %d s\n" % limit)

    def push(source, to):
        done = adb("push", source, to, limit=900)
        if done.returncode != 0:
            raise SystemExit("push failed: " + done.stderr[-500:])
    began = time.time()
    # (no library of an earlier build may stay; the marker tells whole game files from a push that broke off)
    adb("shell", "mkdir -p %(d)s/home %(d)s/tmp; cd %(d)s && rm -f *.so harmonyrecomp_shell OpenHoD.toml" % {
        "d": DEVICE_DIR})
    push(folder + os.sep + ".", DEVICE_DIR + "/")
    if data:
        adb("shell", "cd %s && rm -rf assets assets_whole" % DEVICE_DIR)
        push(os.path.join(tree, "assets"), DEVICE_DIR + "/")
        adb("shell", "touch %s/assets_whole" % DEVICE_DIR)
    if adb("shell", "ls %s/assets_whole" % DEVICE_DIR).returncode != 0:
        raise SystemExit("the game's files on the device are not whole: run without --no-data")
    print("pushed in %d s" % (time.time() - began))
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out)
    open(os.path.join(out, MARK), "w").close()
    adb("logcat", "-c")
    words = " ".join("'%s'" % o.replace("'", "'\\''") for o in NO_WINDOW + options)
    began = time.time()
    done = adb("shell", "cd %s; chmod 755 harmonyrecomp_shell; export HOME=$PWD/home TMPDIR=$PWD/tmp HOD_NO_WINDOW=1; "
               "timeout -k 5 %d ./harmonyrecomp_shell %s 2>&1 < /dev/null; echo \"exit $?\"" % (
                   DEVICE_DIR, seconds, words), limit=seconds + 60)
    took = time.time() - began

    def keep(name, text):
        with open(os.path.join(out, name), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)

    keep("output.txt", done.stdout + done.stderr)
    keep("logcat.txt", adb("logcat", "-d").stdout)
    found = adb("shell", "find %s -newer %s/harmonyrecomp_shell -type f -size -20000k ! -path '*/assets/*'" % (
        DEVICE_DIR, DEVICE_DIR)).stdout.split("\n")
    for i, path in enumerate(p for p in found if p.endswith((".log", ".txt", ".toml"))):
        adb("pull", path, os.path.join(out, "%02d_%s" % (i, os.path.basename(path))))
    print("\n".join(done.stdout.splitlines()[-25:]))
    print("ran %.1f s; output, logs: %s" % (took, out))
    if done.returncode is None:
        print("the device did not answer any more")
        return 1
    code = done.stdout.rstrip().rpartition("exit ")[2]
    return int(code) if code.isdigit() else 1


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    options = argv[argv.index("--") + 1:] if "--" in argv else []
    argv = argv[:argv.index("--")] if "--" in argv else argv
    ap = argparse.ArgumentParser(usage=__doc__, allow_abbrev=False)
    ap.add_argument("what", choices=("stage", "run"))
    ap.add_argument("device", nargs="?", choices=tuple(android_emu.DEVICES))
    ap.add_argument("--tree", default=os.path.join(fe.FORK, "HarmonyRecomp-sdk"))
    ap.add_argument("--seconds", type=int, default=60)
    ap.add_argument("--no-data", action="store_true")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    tree = os.path.abspath(a.tree)
    if a.what == "stage":
        stage(tree)
        return 0
    if not a.device:
        ap.error("run needs a device")
    return run(a.device, tree, a.seconds, not a.no_data, a.out or os.path.join(tree, "out", "android-run"), options)


if __name__ == "__main__":
    sys.exit(main())
