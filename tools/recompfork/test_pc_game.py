"""The way of a player's PC, whole and with the real files: from the Xbox 360 packages and the kit to a finished copy of OpenHoD, compared with
our own (INSTALL). The game is never started.

  py -3 -u -I tools/recompfork/test_pc_game.py --kit KIT --install INSTALL --packages FOLDER --toolchain DIR [--work DIR] [--jobs N]

KIT: from pc_kit.py, made from INSTALL's build. FOLDER: the game, title update and DLC packages, only read. That the translated functions are the
same to the byte is small_headers.py's part; this one looks at what the player's linker made of them. About 5 minutes with 6 jobs, 3 GB."""
import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), HERE]
from modloader import pc_make   # noqa: E402

FAILS = []
# Our build's modules have the SDK's memory functions in front of the C++ library's; a player's (src/gamedll/module_start.cpp) use the library's.
MEMORY = {"?NewBlock@detail@memory@rex@@YAPEAX_K0W4AllocType@123@_N@Z", "?DeleteBlock@detail@memory@rex@@YAXPEAX_KW4AllocType@123@@Z"}
OURS = re.compile(r"(harmonyrecomp_\w+|openhod_game)\.dll$")


def check(ok, what):
    print("%s  %s" % ("ok  " if ok else "FAIL", what), flush=True)
    if not ok:
        FAILS.append(what)


def compare(made, real, tools):
    def said(*args):
        return subprocess.run([os.path.join(tools, "llvm-readobj.exe"), *args], capture_output=True, text=True, check=True).stdout

    def look(path):
        """(names given, {DLL: names taken}, bytes of the translated code)"""
        text = said("--coff-exports", "--coff-imports", "--sections", path)
        taken = {m[1].lower(): set(re.findall(r"Symbol: (\S+)", m[2])) for m in re.finditer(r"(?m)^Import \{\n  Name: (\S+)\n(.*?)^\}", text, re.S)}
        guest = re.search(r"Name: rexguest.*?VirtualSize: (0x[0-9A-F]+)", text, re.S)
        return sorted(re.findall(r"(?m)^Export \{\n(?:  .*\n)*?  Name: (.*)$", text)), taken, int(guest[1], 16) if guest else 0
    names = sorted(n for n in os.listdir(real) if OURS.match(n))
    check(sorted(n for n in os.listdir(made) if OURS.match(n)) == names, "the same %d DLLs of the game" % len(names))
    given, taken, size, runtime = [], [], [], set()
    for n in names:
        a, b = look(os.path.join(made, n)), look(os.path.join(real, n))
        if a[0] != b[0]:
            given.append(n)
        parts = [{d: s - MEMORY for d, s in one[1].items() if d.startswith(("rex", "harmony", "openhod"))} for one in (a, b)]
        if parts[0] != parts[1]:
            taken.append("%s %s" % (n, {d: sorted(parts[0].get(d, set()) ^ parts[1].get(d, set()))[:3] for d in {*parts[0], *parts[1]} if parts[0].get(d) != parts[1].get(d)}))
        if not b[2] or not b[0] or abs(a[2] - b[2]) >= 16:   # (each file's part is filled up to 16 bytes but the last one's, and which one is the last differs)
            size.append("%s %d, ours %d" % (n, a[2], b[2]))
        runtime |= set(a[1])
    check(not given, "each gives the same names %s" % given[:5])
    check(not taken, "each takes the same from our program and the SDK %s" % taken[:5])
    check(not size, "the game's code in each is as big as in ours %s" % size[:5])
    print("      they need: %s" % ", ".join(sorted(runtime)))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for n in ("--kit", "--install", "--packages", "--toolchain"):
        p.add_argument(n, required=True)
    p.add_argument("--work", help="keep everything in this new folder (else in a temp folder that goes)")
    p.add_argument("--jobs", type=int, default=6)
    a = p.parse_args()
    if a.work and os.path.exists(a.work):
        p.error("%s is there already" % a.work)
    top = os.path.abspath(a.work or tempfile.mkdtemp(prefix="pc_game_"))
    os.makedirs(top, exist_ok=True)
    try:
        dest, words, last = os.path.join(top, "OpenHoD"), [], [None]

        def progress(done, whole, what):
            if what != last[0]:
                last[0] = what
                words.append(what)
                print("      %5.0f s  %s" % (time.time() - start, what), flush=True)
        maker = pc_make.Maker(os.path.join(top, "home"), os.path.abspath(a.kit), progress, jobs=a.jobs)
        start = time.time()
        said = maker.look(a.packages, dest)
        check(said["ready"], "the page: %s" % " | ".join([said["text"]] + said["lines"]))
        done = maker.make(a.packages, dest, save_location="install")
        check(os.path.isfile(done["exe"]), "%s %.0f s with %d jobs" % (done["text"], time.time() - start, a.jobs))
        print("      %d MB of made parts are kept" % (maker.size() >> 20))
        said = maker.look(None, exe=done["exe"])
        check(said["text"] == "OpenHoD is up to date.", "looked at again: %s" % said["text"])
        compare(dest, os.path.abspath(a.install), os.path.join(a.toolchain, "clang+llvm-22.1.8-x86_64-pc-windows-msvc", "bin"))
        ours = [n for n in sorted(os.listdir(a.install)) if n.lower().endswith((".exe", ".dll")) and not OURS.match(n) and not n.startswith("steam_api")]
        other = [n for n in ours if not os.path.isfile(os.path.join(dest, n)) or open(os.path.join(dest, n), "rb").read() != open(os.path.join(a.install, n), "rb").read()]
        check(not other, "our program and its %d DLLs are the tested ones %s" % (len(ours) - 1, other))
    except pc_make.MakeError as e:
        check(False, "%s\n%s" % (e, e.log))
    finally:
        if not a.work:
            shutil.rmtree(top, ignore_errors=True)
    print("%d FAILED" % len(FAILS) if FAILS else "all passed")
    return bool(FAILS)


if __name__ == "__main__":
    sys.exit(main())
