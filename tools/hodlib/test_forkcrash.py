"""Tests for hodlib/forkcrash.py (T-recomp-fork-crash-context): the start's hodmods\\active_mods.txt and the crash
report summary the Mod Loader shows after a crash exit. Offline, on a temporary folder.

  py -3 -I tools/hodlib/test_forkcrash.py
"""
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from hodlib import forkcrash  # noqa: E402

FAILS = []


def check(cond, what, detail=""):
    if not cond:
        FAILS.append(what)
        print("FAIL", what, detail)


# A report as the fork's crash_log.cpp writes it (src/tests/test_crash_log.cpp's "context" child), CRLF.
REPORT = "\r\n".join([
    "exception 0xC0000005 at harmonyrecomp.exe+0x47A3D8 (thread 45212)",
    "  write address 0x0",
    "rax=0000000000000000 rbx=00000126F360DC10 rcx=0000000000000002 rdx=00007FF65DD8C520",
    "map: harmonyrecomp.map is this exe's (stamp 6B1FD154)",
    "mods (hodmods\\active_mods.txt, written by the Mod Loader at this start):",
    "  mod ninja-mod 3 Ninja Mod",
    "  package 64 chapter Castle Remix",
    "  behaviour engine (HOD_BEHAVIOUR, load order): ninja-mod",
    "  features (HOD_FEATURES): roster",
    "last calls into mod code and the game API (oldest first; open = had not returned; the same call again on its "
    "thread is counted, xN):",
] + ["     0.500 s ago  thread 1      api   api                      read.%d" % i for i in range(10)] + [
    "     0.016 s ago  thread 39312  lua   ninja-mod                player_update  (x60)  OPEN on the crashing thread",
    "guest: thread 0x7, in guest function sub_82001234 (frame #02)",
    "  registers as recompiled code last stored them (lr = return address of the last guest call):",
    "  lr =82001250 ctr=82009990 last indirect target=00000000",
    "stack (named from the module's .map; sub_XXXXXXXX is the guest function at 0xXXXXXXXX):",
    "  #00 harmonyrecomp.exe+0x47A3D8  memcpy+0x18  (vcruntime)",
    "  #01 harmonyrecomp.exe+0x1000  harmony::Foo+0x8  (bh_host.cpp.obj)",
] + ["  #%02d harmonyrecomp.exe+0x%X  sub_8200%04X+0x4  [guest 8200%04X, recompiled]  (harmonyrecomp_recomp.1.cpp.obj)"
     % (i, 0x2000 + i, i, i) for i in range(2, 10)] + [""])


def test_active_mods():
    with tempfile.TemporaryDirectory() as tmp:
        exe = os.path.join(tmp, "harmonyrecomp.exe")
        act = [{"id": "ninja-mod", "version": 3, "title": "Ninja\tMod\nTwo"}, {"id": "x", "version": None, "title": ""}]
        pkgs = [{"package": 64, "kind": "chapter", "title": "Castle Remix", "name": "HoDMod_64"},
                {"package": 70, "kind": "music", "title": None, "name": "HoDMusic_70"}]
        forkcrash.write_active_mods(exe, act, pkgs)
        path = os.path.join(tmp, "hodmods", "active_mods.txt")
        check(os.path.isfile(path), "the list is written beside the exe in hodmods")
        text = open(path, "rb").read().decode("utf-8")
        lines = text.split("\n")
        check("\r" not in text, "LF line ends")
        check(lines[0].startswith("# OpenHoD: the mods of this start"), "a '#' header", lines[0])
        check("mod ninja-mod 3 Ninja Mod Two" in lines, "a mod line on one line", text)
        check("mod x - " .rstrip() in lines, "a mod with no version or title", text)
        check("package 64 chapter Castle Remix" in lines, "a package line", text)
        check("package 70 music HoDMusic_70" in lines, "a package with no title: its folder name", text)
        check(not os.path.exists(path + ".tmp"), "no temporary file left")
        forkcrash.remove_active_mods(exe)
        check(not os.path.exists(path), "remove takes it away")
        forkcrash.remove_active_mods(exe)   # (none: no error)


def test_summary():
    with tempfile.TemporaryDirectory() as tmp:
        check(forkcrash.crash_summary(tmp, 0) is None, "no report: None")
        old = os.path.join(tmp, "crash_20261214_100000_1.txt")
        with open(old, "w", newline="") as f:
            f.write("exception 0xC0000005 at old (thread 1)\r\n")
        os.utime(old, (time.time() - 3600, time.time() - 3600))
        since = time.time() - 60
        check(forkcrash.crash_summary(tmp, since) is None, "a report from before the start is not this crash's")
        new = os.path.join(tmp, "crash_20261214_110000_1.txt")
        with open(new, "w", newline="") as f:
            f.write(REPORT)
        s = forkcrash.crash_summary(tmp, since)
        check(s is not None and s["file"] == new, "the newest report since the start", s)
        check(s["exception"].startswith("exception 0xC0000005 at harmonyrecomp.exe+0x47A3D8"), "exception line", s)
        check(s["map"] == "map: harmonyrecomp.map is this exe's (stamp 6B1FD154)", "map note", s["map"])
        check(s["guest"].startswith("guest: thread 0x7, in guest function sub_82001234"), "guest line", s["guest"])
        check(s["frames"][0].startswith("#00 harmonyrecomp.exe+0x47A3D8  memcpy"), "the first frame kept", s["frames"])
        guest = [f for f in s["frames"] if "[guest " in f]
        check(len(guest) == forkcrash.TOP_GUEST_FRAMES and guest[0].startswith("#02 "), "the top guest frames",
              s["frames"])
        check(not any("harmony::Foo" in f for f in s["frames"]), "host frames past #00 left out", s["frames"])
        check(s["mods"][:2] == ["mod ninja-mod 3 Ninja Mod", "package 64 chapter Castle Remix"], "mods", s["mods"])
        check(any(m.startswith("behaviour engine (HOD_BEHAVIOUR") for m in s["mods"]), "engine list", s["mods"])
        check(len(s["calls"]) == forkcrash.LAST_CALLS and "OPEN on the crashing thread" in s["calls"][-1],
              "the newest calls, the open one last", s["calls"])
        check(not any("registers" in c or "lr =" in c for c in s["calls"] + s["mods"]), "registers stay out")
        text = forkcrash.crash_text(s)
        check(text.startswith("Crash report: " + new), "text names the file", text[:120])
        for part in ("Frames (first, then guest functions):", "Last calls into mods and the game API (newest last):",
                     "Mods:", "  mod ninja-mod 3 Ninja Mod", "sub_82001234"):
            check(part in text, "text has " + part, text)
        check(forkcrash.crash_text(None) == "", "no summary: no text")

        # a report with no list (not from the Mod Loader)
        with open(new, "w", newline="") as f:
            f.write("exception 0xC0000005 at x (thread 1)\nmap: no harmonyrecomp.map beside the exe (frames are not "
                    "named)\nmods: no hodmods\\active_mods.txt (not started from the Mod Loader)\n  behaviour engine "
                    "(HOD_BEHAVIOUR, load order): (none)\nlast calls into mod code and the game API (...):\n  (none)\n"
                    "guest: not a guest thread\nstack (named ...):\n  #00 harmonyrecomp.exe+0x10\n")
        s = forkcrash.crash_summary(tmp, since)
        check(s["mods"][0] == "no hodmods\\active_mods.txt (not started from the Mod Loader)", "no list", s["mods"])
        check(s["calls"] == ["(none)"] and s["frames"] == ["#00 harmonyrecomp.exe+0x10"], "bare report", s)


if __name__ == "__main__":
    test_active_mods()
    test_summary()
    if FAILS:
        print("%d failed" % len(FAILS))
        sys.exit(1)
    print("test_forkcrash: all passed")
