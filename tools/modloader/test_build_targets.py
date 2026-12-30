"""Offline test: OpenHoD builds name their OS and CPU, and the Mod Loader refuses one for another system at install,
update and start (T-recomp-fork-x1-loader-targets; hodlib/buildtarget.py). Stand-in folders in a temp folder; no game
is started.

  py -3 -I tools/modloader/test_build_targets.py"""
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
from hodlib import buildtarget as B, chapterpack, enemyproxy, gamepaths  # noqa: E402
from modloader import forkinstall as F  # noqa: E402
from modloader import modloader as ml  # noqa: E402

FAILS = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def why(fn, *a, **k):
    """The message a call is refused with, or None when it went through."""
    try:
        fn(*a, **k)
    except (F.InstallError, ValueError) as e:
        return str(e)
    return None


def build(folder, pid=None, version="0.6.0-hod.9", program="harmonyrecomp.exe", data=b"MZ"):
    """A build folder; pid None: today's stamp, with no platform."""
    os.makedirs(folder)
    if program:
        with open(os.path.join(folder, program), "wb") as f:
            f.write(data)
    stamp = {"openhod": 1, "version": version, "commit": "c", "features": ["direct-play"], "exe_sha256": version}
    if pid is not None:
        stamp["platform"] = pid
    with open(os.path.join(folder, "openhod.json"), "w", encoding="utf-8") as f:
        json.dump(stamp, f)
    return folder


def test_rules():
    check(B.platform_of({}) == B.platform_of(None) == "windows-x64", "a stamp without a platform is windows-x64")
    check(B.platform_of({"platform": None}) != "windows-x64", "a broken platform value is not taken for windows-x64")
    check(B.host("win32", "AMD64") == B.host("win32", "ARM64") == "windows-x64", "Windows runs the windows-x64 build")
    check(B.host("linux", "x86_64") == "linux-x64" and B.host("linux", "aarch64") == "linux-arm64"
          and B.host("darwin", "arm64") == "macos-arm64", "Linux and Mac hosts")
    check(B.host("android", "aarch64") == B.host("android", "x86_64") == "android-arm64", "the app is arm64, on an emulator too")
    t = B.targets([{"platform": "windows-x64", "version": "2"}, {"platform": "windows-x64", "version": "1"}], "windows-x64")
    check([x["platform"] for x in t] == list(B.PLATFORMS) and t[0]["id"] == "this-pc" and t[0]["version"] == "2",
          "the target list: this PC first with its newest build, then the other systems")
    check([x["id"] for x in t if x["ready"]] == ["this-pc"] and all(x["why"] for x in t[1:]),
          "only this PC can be installed to; the others say why")
    lt = B.targets(here="linux-x64")
    check(lt[0]["platform"] == "linux-x64" and lt[0]["ready"] and not lt[1]["ready"], "on Linux this PC can be installed to")
    check(not B.targets(here="linux-arm64")[0]["ready"], "Linux on arm64 is not ready yet")
    check(not B.start_refusal({}, "windows-x64") and B.start_refusal({}, "linux-x64"), "a Windows build starts on Windows only")
    check("unknown system" in B.start_refusal({"platform": "switch-arm64"}, "windows-x64"), "an unknown platform is refused")


def test_install(tmp):
    gd = os.path.join(tmp, "orig", "game")
    os.makedirs(os.path.join(gd, "data", "stage"))
    today = build(os.path.join(tmp, "b_today"), version="0.6.0-hod.1")
    named = build(os.path.join(tmp, "b_named"), "windows-x64", "0.6.0-hod.2", data=b"MZ2")
    linux = build(os.path.join(tmp, "b_linux"), "linux-x64", "0.6.0-hod.9", "harmonyrecomp")
    droid = build(os.path.join(tmp, "b_droid"), "android-arm64", "0.6.0-hod.9", None)
    droid_exe = build(os.path.join(tmp, "b_droid_exe"), "android-arm64", "0.6.0-hod.9")
    every = [today, named, linux, droid, droid_exe]

    for b, word in ((linux, "Linux (x64)"), (droid, "Android (arm64)"), (droid_exe, "Android (arm64)")):
        dest = os.path.join(tmp, "no")
        m = why(F.install, b, dest, gd)
        check(m and word in m and "Windows (x64)" in m and not os.path.exists(dest),
              "install refuses %s, nothing written: %s" % (os.path.basename(b), m))
    m = why(F.install, linux, os.path.join(tmp, "no"), gd, target="linux-x64")
    check(m and "Linux copy" in m and not os.path.exists(os.path.join(tmp, "no")), "a Linux copy is refused for now: %s" % m)
    check(why(F.install, today, os.path.join(tmp, "no"), gd, target="toaster"), "an unknown target is refused")

    exe = F.install(today, os.path.join(tmp, "OpenHoD"), gd)["exe"]
    check(os.path.isfile(exe) and "platform" not in F.read_stamp(os.path.dirname(exe)), "a build with today's stamp installs")
    check(os.path.isfile(F.install(named, os.path.join(tmp, "OpenHoD2"), gd)["exe"]), "a windows-x64 stamp installs")

    found = {os.path.basename(b["folder"]): b["platform"] for b in F.find_builds(every, default_places=False)}
    check(found == {"b_today": "windows-x64", "b_named": "windows-x64", "b_linux": "linux-x64", "b_droid": "android-arm64",
                    "b_droid_exe": "android-arm64"}, "find_builds names each build's platform: %s" % found)
    up = F.check_update(exe, extra=every, default_places=False)
    check(up["newest"] and up["newest"]["folder"] == named, "only builds for this PC are offered as an update")
    for b in (linux, droid, droid_exe):
        m = why(F.apply_update, exe, b)
        check(m and "Windows (x64)" in m and F.read_stamp(os.path.dirname(exe))["version"] == "0.6.0-hod.1"
              and not os.path.isdir(os.path.join(os.path.dirname(exe), F.BACKUPS)),
              "update refuses %s, nothing changed" % os.path.basename(b))
    F.apply_update(exe, named)
    check(F.read_stamp(os.path.dirname(exe)).get("platform") == "windows-x64", "a build for this PC updates the copy")


class Reached(Exception):
    """launch_game went past the platform check."""


def test_start(tmp):
    def reached(*a, **k):
        raise Reached

    old = {n: getattr(ml, n) for n in ("config", "_wait_cancel", "game_running")}
    last = dict(ml._LAST_START)
    touched = []
    try:
        ml._wait_cancel = reached
        ml.game_running = lambda: False
        for n, pid in (("g_today", None), ("g_win", "windows-x64"), ("g_linux", "linux-x64"), ("g_droid", "android-arm64")):
            exe = os.path.join(build(os.path.join(tmp, n), pid), "harmonyrecomp.exe")
            ml.config = lambda exe=exe: {"exe": exe, "content_root": tmp}
            for kw in ({}, {"play": {"chapter": 1}}):
                try:
                    ml.launch_game(**kw)
                    m = "started"
                except Reached:
                    m = None
                except chapterpack.PackError as e:
                    m = str(e)
                what = "%s%s" % (n, ", into a chapter" if kw else "")
                if pid in (None, "windows-x64"):
                    check(m is None, "start goes on for %s" % what)
                else:
                    check(m and "was not started" in m and B.name(pid) in m, "start refuses %s: %s" % (what, m))
            m = why(gamepaths.launch_command, {"exe": exe})
            check((m is None) == (pid in (None, "windows-x64")), "launch_command (the Level Editor's Play): %s: %s" % (n, m))
            ml.game_running = lambda: True   # (instance 2 of a copy that became another system's since Play)
            ml._LAST_START.clear()
            ml._LAST_START.update(exe=exe, cmd=[exe], env={})
            ml._INSTANCES.pop(2, None)
            prepare = ml.instances.prepare   # (the first step that writes)
            ml.instances.prepare = lambda *a: touched.append(2) or reached()
            try:
                ml.launch_instance(2)
            except Reached:
                m = None
            except chapterpack.PackError as e:
                m = str(e)
            finally:
                ml.instances.prepare = prepare
                ml.game_running = lambda: False
            check((m is None) == (pid in (None, "windows-x64")), "instance 2 of %s: %s" % (n, m))
        with open(os.path.join(tmp, "harmonyrecomp.exe"), "wb") as f:
            f.write(b"MZ")
        check(enemyproxy.fork_start_refusal(os.path.join(tmp, "harmonyrecomp.exe")) == "", "a game without a stamp is left alone")
    finally:
        for n, v in old.items():
            setattr(ml, n, v)
        ml._LAST_START.clear()
        ml._LAST_START.update(last)


def main():
    if B.host() != "windows-x64":
        print("skipped: these checks are written for a Windows PC")
        return 0
    test_rules()
    tmp = tempfile.mkdtemp(prefix="targets_")
    try:
        test_install(tmp)
        test_start(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("%d failed" % len(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
