"""Which system an OpenHoD build is for, and which builds this PC can run (docs/research/PLATFORMS_PLAN.md G4,
OPENHOD_LAUNCHER_SPEC.md 2.4).

A build's stamp (openhod.json, tools/recompfork/write_stamp.py) names its OS and CPU in "platform", e.g. "linux-x64".
A stamp without the key is a Windows x64 build: every build made before the key was. Any other value is taken as it
stands, so a build for a system these tools don't know is refused too, never started by guess.
The only place that knows the platform ids; no imports from the other tools (write_stamp.py runs on its own)."""
import os
import platform as _platform
import re
import sys

DEFAULT = "windows-x64"
# id: (name for the player, the game program's file name; None: not settled yet, no such build exists)
PLATFORMS = {
    "windows-x64": ("Windows (x64)", "OpenHoD.exe"),
    "linux-x64": ("Linux (x64)", "OpenHoD"),
    "linux-arm64": ("Linux (arm64)", "OpenHoD"),
    "macos-arm64": ("macOS (Apple silicon)", "OpenHoD"),
    "android-arm64": ("Android (arm64)", None),
    "ios-arm64": ("iOS (arm64)", None),
}
# The game's settings file beside its program; its folder on a phone, in the app's files; and its save folder in Documents (on Linux in the
# data folder), which isn't called as the program is: a player may put the game in Documents\OpenHoD, and deletes that folder with it.
# These and the program's names are the game's own (src/names.h in the OpenHoD source): change both together.
CONFIG, FOLDER, SAVES = "OpenHoD.toml", "OpenHoD", "OpenHoD Saves"
# The same up to 2026-12 (the name of the build OpenHoD is a fork of; those builds, and OpenHoD's before 1.0.0, have it still).
OLD_PROGRAMS = {"OpenHoD.exe": "harmonyrecomp.exe", "OpenHoD": "harmonyrecomp"}
OLD_CONFIG, OLD_FOLDER = "harmonyrecomp.toml", "harmonyrecomp"
# The save folders in Documents before SAVES: OpenHoD's test builds of December 2026, then the older name.
OLD_SAVES = (FOLDER, OLD_FOLDER)
# What each platform is as a place to install to, when it is not this PC.
_PLACES = {
    "windows-x64": "A Windows copy",
    "linux-x64": "A Linux copy (x64)",
    "linux-arm64": "A Linux copy (arm64)",
    "macos-arm64": "A Mac copy",
    "android-arm64": "An Android phone set",
    "ios-arm64": "An iPhone or iPad set",
}
THIS_PC = "this-pc"
# The platforms the Mod Loader can install and start on the PC it runs on (linux-x64: T-recomp-fork-launcher-platforms).
READY = ("windows-x64", "linux-x64")


def platform_of(stamp):
    """The platform id of a stamp (a dict, or None): "windows-x64" when it names none."""
    if not isinstance(stamp, dict) or "platform" not in stamp:
        return DEFAULT
    return str(stamp["platform"])[:40]


def name(pid):
    """A platform id in words ("Linux (x64)")."""
    return PLATFORMS[pid][0] if pid in PLATFORMS else 'an unknown system ("%s")' % pid


def program(pid):
    """The game program's file name in a build for `pid`, or None when it isn't known."""
    return PLATFORMS[pid][1] if pid in PLATFORMS else None


def exe_name(here=None):
    """The game program's file name on this PC ("OpenHoD.exe"; "OpenHoD" on Linux)."""
    return program(here or host()) or PLATFORMS[DEFAULT][1]


def exe_names(here=None):
    """The names the game's program can have on this PC: today's, and the one up to 2026-12."""
    return exe_name(here), OLD_PROGRAMS[exe_name(here)]


def is_program(path, here=None):
    """Whether a path names the game program itself (not a launcher or a script), today's or an older one. Case counts off Windows."""
    name = os.path.basename(str(path or ""))
    if (here or host()).startswith("windows"):
        return name.lower() in {n.lower() for n in exe_names(here)}
    return name in exe_names(here)


def old_name(path):
    """Whether a path names the program of a build from before it was called OpenHoD."""
    return os.path.basename(str(path or "")).lower() in OLD_PROGRAMS.values()


def version_key(version):
    """A version as something to compare: 1.0.0-test.2 < 1.0.0-test.23 < 1.0.0 < 1.0.1-test.1. OpenHoD's builds before 1.0.0
    (v0.6.0-hod.4) came after the v0.6.0 they are named after, and are below every 1.0.0."""
    m = re.match(r"\s*v?(\d+(?:\.\d+)*)(.*)", str(version or ""), re.I | re.S)
    if not m:
        return ((0,), 1, ())
    numbers = [int(x) for x in m[1].split(".")]
    while len(numbers) > 1 and not numbers[-1]:
        numbers.pop()
    before = re.match(r"-(test|alpha|beta|rc|pre)\b", m[2], re.I)
    return tuple(numbers), 0 if before else 1, tuple(int(x) for x in re.findall(r"\d+", m[2]))


def host(system=None, machine=None):
    """The platform of the builds this PC runs. Windows is always windows-x64: Wine and Proton look like Windows, and
    Windows on arm64 runs x64 programs."""
    system = system or sys.platform
    if system == "win32":
        return "windows-x64"
    if system == "android":   # (the app has arm64 programs only; an emulator that runs them on a PC gives the PC's processor)
        return "android-arm64"
    cpu = (machine or _platform.machine()).lower()
    cpu = {"x86_64": "x64", "amd64": "x64", "aarch64": "arm64"}.get(cpu, cpu)
    return "%s-%s" % ("macos" if system == "darwin" else "linux" if system.startswith("linux") else system, cpu)


def targets(builds=(), here=None):
    """Where OpenHoD can go, this PC first: [{id, name, platform, ready, why, version}]. ready: the Mod Loader can
    install there; why: the reason when not. version: the newest of `builds` (forkinstall.find_builds) for it, or None."""
    here = here or host()
    out = []
    for pid in [here] + [p for p in PLATFORMS if p != here]:
        this = pid == here
        ready = this and pid in READY
        why = ""
        if not ready:
            why = ("HoD Tools can't install OpenHoD on %s yet" % name(pid) if this else
                   "HoD Tools can't make %s yet" % (_PLACES[pid][0].lower() + _PLACES[pid][1:]))
        out.append({"id": THIS_PC if this else pid, "name": "This PC, %s" % name(pid) if this else _PLACES[pid],
                    "platform": pid, "ready": ready, "why": why,
                    "version": next((b.get("version") for b in builds if b.get("platform") == pid), None)})
    return out


def install_refusal(stamp, target=THIS_PC, here=None):
    """Why a build with this stamp can't be installed to `target` (a targets() id), or ""."""
    t = next((x for x in targets(here=here) if x["id"] == target), None)
    if t is None:
        return "HoD Tools doesn't know the install target %s" % str(target)[:40]
    if not t["ready"]:
        return t["why"]
    pid = platform_of(stamp)
    if pid == t["platform"]:
        return ""
    return "this OpenHoD build is for %s, but this PC needs the one for %s: pick that build" % (name(pid), name(t["platform"]))


def start_refusal(stamp, here=None):
    """Why this PC can't start a copy with this stamp, or ""."""
    here = here or host()
    pid = platform_of(stamp)
    if pid == here:
        return ""
    return ("this copy of OpenHoD is for %s, and this PC runs the one for %s: choose another copy in Settings, or "
            "install one with Install or update OpenHoD" % (name(pid), name(here)))
