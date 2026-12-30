"""hodlib/longpaths.py: a real folder of over 260 characters under %TEMP%, in a process as on a PC without the Windows
setting (the mark cleared first): refused before, everything after. python tools/hodlib/test_longpaths.py"""
import ctypes
import os
import shutil
import sys
import tempfile
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import gamepaths, longpaths  # noqa: E402

bad = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        bad.append(what)


def main():
    check(longpaths.on(), "importing gamepaths turned long paths on")
    root = tempfile.mkdtemp(prefix="hodlong_")
    try:
        d = root
        while len(d) < 300:
            d = os.path.join(d, "a folder name of some length")
        f = os.path.join(d, "data.bin")
        if os.name == "nt":
            n = longpaths._ntdll()
            ctypes.c_ubyte.from_address(n.RtlGetCurrentPeb() + 3).value &= 0x7F
            check(not longpaths.on(), "the mark cleared")
            try:
                os.makedirs(d)
                check(False, "without the mark a long folder is refused")
            except OSError:
                check(True, "without the mark a long folder is refused")
        check(longpaths.enable() and longpaths.on(), "enable")
        os.makedirs(d, exist_ok=True)
        with open(f, "wb") as h:
            h.write(b"long")
        with zipfile.ZipFile(os.path.join(d, "m.hodmod"), "w") as z:
            z.write(f, "data.bin")
        with zipfile.ZipFile(os.path.join(d, "m.hodmod")) as z:
            z.extractall(os.path.join(d, "out"))
        shutil.copy2(f, os.path.join(d, "copy.bin"))
        shutil.copytree(d, d + "_copy")
        os.replace(os.path.join(d + "_copy", "data.bin"), os.path.join(d, "moved.bin"))
        got = sorted(os.path.relpath(os.path.join(p, x), d) for p, _, xs in os.walk(d) for x in xs)
        check(got == ["copy.bin", "data.bin", "m.hodmod", "moved.bin", os.path.join("out", "data.bin")], "write, zip, copy, move, list")
        exe = os.path.join(d, gamepaths.GAME_EXE if hasattr(gamepaths, "GAME_EXE") else "harmonyrecomp.exe")
        open(exe, "wb").close()
        if os.name == "nt":
            try:
                gamepaths.launch_command({"exe": exe, "layout": "dev"})
                check(False, "a game exe with too long a path is refused with a reason")
            except ValueError as e:
                check("can't start the game from this folder" in str(e) and str(len(exe)) in str(e), "a game exe with too long a path is refused with a reason")
        check(longpaths.start_refusal(os.path.join(root, "harmonyrecomp.exe")) is None, "a normal path is not refused")
    finally:
        longpaths.enable()
        shutil.rmtree(root)
    check(not os.path.exists(root), "cleaned up")
    print("test_longpaths: %s" % ("%d FAILED" % len(bad) if bad else "all ok"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
