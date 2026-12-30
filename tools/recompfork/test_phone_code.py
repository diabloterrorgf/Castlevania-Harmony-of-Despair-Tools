"""The device's builder of the game's program (modloader/phone_code.py) on this PC, with the Windows versions of the same programs:
the player's packages are unpacked as the app does it, the program is made from them and compared with TREE's own build.

  py -3 -u -I tools/recompfork/test_phone_code.py --tree TREE --kit KIT --packages FOLDER [--toolchain DIR] [--jobs N]

KIT: from phone_kit.py, made from TREE. FOLDER: the game, title update and DLC packages, only read. About 6 minutes with 4 jobs."""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), os.path.join(os.path.dirname(HERE), "modloader")]
from hodlib import gamepackages as G   # noqa: E402
import phone_code as P   # noqa: E402
import phone_game   # noqa: E402

FAILS = []


def check(ok, what):
    print("%s  %s" % ("ok  " if ok else "FAIL", what), flush=True)
    if not ok:
        FAILS.append(what)


def unpack(app, packages, take):
    opened = [(open(p, "rb"), os.path.getsize(p), os.path.basename(p)) for p in packages]
    looks = [G.look(f, size, name) for f, size, name in opened]
    G.Build(app, [(one, f, size) for one, (f, size, _) in zip(looks, opened) if one and take(one)]).run()
    for f, _, _ in opened:
        f.close()


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for n in ("--tree", "--kit", "--packages"):
        p.add_argument(n, required=True)
    p.add_argument("--toolchain", default=os.path.join(os.path.dirname(os.path.dirname(HERE)), "toolchain"))
    p.add_argument("--jobs", type=int, default=4)
    a = p.parse_args()
    tree = os.path.abspath(a.tree)
    build = os.path.join(tree, "out", "build", "android-arm64-release")
    with open(os.path.join(build, "build.ninja"), encoding="utf-8") as f:
        sdk = re.search(r'"([^"]+)/android-arm64/lib/librexbase\.so"', f.read())[1]
    clang = os.path.join(a.toolchain, "clang+llvm-22.1.8-x86_64-pc-windows-msvc", "bin")
    ndk = os.path.join(a.toolchain, "android-ndk-r30", "toolchains", "llvm", "prebuilt", "windows-x86_64")
    programs = {"rexglue": [os.path.join(sdk, "win-amd64", "bin", "rexglue.exe")], "clang": [os.path.join(clang, "clang++.exe")],
                "ld": [os.path.join(clang, "ld.lld.exe")]}
    lib = tempfile.mkdtemp(prefix="phone_code_lib_")   # (what the app's own library folder holds: the SDK and the C++ library)
    for folder, names in ((os.path.join(sdk, "android-arm64", "lib"), None),
                          (os.path.join(ndk, "sysroot", "usr", "lib", "aarch64-linux-android"), ["libc++_shared.so"])):
        for n in names or [n for n in os.listdir(folder) if n.endswith(".so")]:
            with open(os.path.join(folder, n), "rb") as f, open(os.path.join(lib, n), "wb") as g:
                g.write(f.read())
    packages = [os.path.join(a.packages, n) for n in sorted(os.listdir(a.packages))]
    with tempfile.TemporaryDirectory(prefix="phone_code_") as app:
        first = {1, 7, 11}   # (DLC without a DLL, stage DLC with some, a character)
        unpack(app, packages, lambda one: one["kind"] != G.DLC or one["number"] in first)
        seen, stop_at = [], [None]
        code = P.Code(app, os.path.abspath(a.kit), lib, programs, lambda done, whole, what: seen.append((done, what)),
                      lambda: stop_at[0] is not None and seen and seen[-1][0] >= stop_at[0], a.jobs)
        other = os.path.join(app, P.CONTENT, "0" * 42, "000info")   # (a mod's package with a character DLC's number, first in the list)
        os.makedirs(other)
        open(os.path.join(other, "package11.dat"), "w").close()
        check(any(one["dlc"] == 11 for one, _ in code.modules()), "a mod's package with a DLC's number doesn't hide the DLC's code")
        check(not code.ready(), "nothing is there yet; %d parts to make" % (len(code.modules()) + 1))
        full = code.free
        code.free = lambda: 300 << 20
        try:
            code.run()
            check(False, "too little space is said")
        except P.CodeError as e:
            check("MB more are needed" in str(e) and not os.path.exists(code.top), "too little space is said: %s" % e)
        code.free = full
        stop_at[0] = 300
        try:
            code.run()
            check(False, "it can be stopped")
        except P.Stopped:
            check(code.done() is None, "stopped at %d of 1000 (%s)" % seen[-1])
        left = sum(os.path.getsize(os.path.join(d, n)) for d, _, names in os.walk(code.top) for n in names)
        os.makedirs(os.path.join(code.top, "lib-half"))
        code.free = lambda: (900 << 20) + 4096 - sum(   # (a device that had just enough before the stopped run; 4096: report.txt)
            os.path.getsize(os.path.join(d, n)) for d, _, names in os.walk(code.top) for n in names)
        there = {n: os.stat(os.path.join(code.objects, n)).st_mtime_ns for n in os.listdir(code.objects) if n.endswith(".o")}
        asked = json.dumps({"files": [], "kit": os.path.abspath(a.kit), "lib": lib, "programs": programs})   # (as the app asks)
        usage = P.shutil.disk_usage
        P.shutil.disk_usage = lambda folder: usage(folder)._replace(free=code.free())
        said = phone_game.run(app, "game_look", asked)
        P.shutil.disk_usage = usage
        check(said["ready"], "after the stop the app's page offers to go on, with just enough space: %s" % said["text"])
        stop_at[0] = None
        del seen[:]
        t = time.time()
        text = code.run()
        code.free = full
        check(left > 200 << 20, "the stopped run left %d MB, and going on still fits" % (left >> 20))
        check(code.ready() and "program is made" in text, "%s It went on for %.0f s" % (text, time.time() - t))
        check(there and all(os.stat(os.path.join(code.objects, n)).st_mtime_ns == m for n, m in there.items()),
              "the %d files compiled before the stop weren't compiled again" % len(there))
        check([d for d, _ in seen] == sorted(d for d, _ in seen) and seen[-1][0] == 1000, "the progress only goes up, to the end")
        check(sorted(os.listdir(code.top)) == sorted(["code.json", "objects", "report.txt", code.done()["folder"]]), "nothing is left over")
        check(code.run() == "The game's program is in place.", "a second run does nothing")
        unpack(app, packages, lambda one: one["kind"] == G.DLC and one["number"] not in first)
        check(not code.ready(), "new DLC: the program has to be made again")
        said = phone_game.run(app, "game_look", asked)
        check(said["ready"] and "has to be updated" in said["text"], "the app's page says so: %s" % said)
        t = time.time()
        text = phone_game.run(app, "game_build", asked)["text"]
        made = code.done()
        note = os.path.join(app, phone_game.UNDONE)
        check(not os.path.exists(note), "the note of an unfinished program is gone")
        for command in ("game_look", "game_build"):
            open(note, "w").close()
            phone_game.run(app, command, asked)
            check(not os.path.exists(note), "a note left behind goes with the next %s" % command)
        check(made["stamp"] == code.recipe["stamp"], "the app finds it by the kit's stamp")
        check(code.ready(), "%s With all DLC, %.0f s" % (text, time.time() - t))
        broken = os.path.join(app, "assets", "data", "player_dll", "dllSoma.dll")
        with open(broken, "rb") as f:
            data = f.read()
        with open(broken, "wb") as f:
            f.write(data[:5000])
        try:
            code.run()
            check(False, "a damaged DLL is said")
        except P.CodeError as e:
            check(e.log and code.done(), "a damaged DLL is said, the program from before stays: %s" % e)
        with open(broken, "wb") as f:
            f.write(data)
        check(code.ready(), "with the right DLL again it is ready")
        with open(os.path.join(code.top, "report.txt"), encoding="utf-8") as f:
            report = f.read()
        check(report.count("Start: ") == 4 and "(stopped or failed)" in report and app not in report, "the report has every run and no folder")
        compare(os.path.join(code.top, code.done()["folder"]), build, os.path.join(ndk, "bin"))
    for n in os.listdir(lib):
        os.remove(os.path.join(lib, n))
    os.rmdir(lib)
    print("%d FAILED" % len(FAILS) if FAILS else "all passed")
    return bool(FAILS)


def compare(ours, theirs, tools):
    def said(tool, *args):
        return subprocess.run([os.path.join(tools, tool + ".exe"), *args], capture_output=True, text=True, check=True).stdout

    def names(path):
        return sorted(line.split()[-1] for line in said("llvm-nm", "-D", "--defined-only", path).splitlines())

    def guest(path):
        m = re.search(r"\] rexguest\s+\w+\s+\w+ \w+ (\w+)", said("llvm-readelf", "-SW", path))
        return int(m[1], 16) if m else 0
    made, real = sorted(os.listdir(ours)), sorted(n for n in os.listdir(theirs) if re.fullmatch(r"libharmonyrecomp\S*\.so", n))
    check(made == real, "the same %d libraries as the PC's build %s" % (len(real), sorted(set(made) ^ set(real))[:5]))
    differ, most = [], 0.0
    for n in made:
        a, b = os.path.join(ours, n), os.path.join(theirs, n)
        size = guest(b)
        most = max(most, abs(guest(a) - size) / max(size, 1))
        if names(a) != names(b):
            differ.append(n)
    check(not differ, "each shows the same names as the PC's %s" % differ[:5])
    check(most < 0.05, "the game's code in them is as big as the PC's, within %.2f %% (another Clang version)" % (most * 100))


if __name__ == "__main__":
    sys.exit(main())
