"""write_stamp.py stamps the checkout it is given (--repo), e.g. a worktree, not the main fork checkout, and gives no
stamp to a build that names this PC's user or the build's folders.

usage: py -3 -I tools/recompfork/test_write_stamp.py   (makes a throwaway git repo + worktree under %TEMP%)
"""
import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import write_stamp  # noqa: E402


def git(repo, *args):
    return subprocess.run(["git", "-C", repo, "-c", "user.name=t", "-c", "user.email=t@localhost"] + list(args),
                          capture_output=True, text=True, check=True).stdout.strip()


def main():
    tmp = tempfile.mkdtemp(prefix="stamp_test_")
    fails = []
    try:
        main_repo, wt, fork, inst = (os.path.join(tmp, n) for n in ("main", "wt", "fork", "inst"))
        for d in (main_repo, fork, inst):
            os.makedirs(d)
        git(main_repo, "init", "-q", "-b", "main")
        open(os.path.join(main_repo, "a.txt"), "w").write("1\n")
        git(main_repo, "add", "a.txt")
        git(main_repo, "commit", "-q", "-m", "base")
        git(main_repo, "tag", "v0.6.0")
        git(main_repo, "branch", "upstream")
        git(main_repo, "worktree", "add", "-q", "-b", "feature", wt)
        open(os.path.join(wt, "a.txt"), "w").write("2\n")
        git(wt, "commit", "-q", "-am", "feature")
        open(os.path.join(wt, "a.txt"), "w").write("3\n")   # (the worktree is dirty, main is clean)
        os.makedirs(os.path.join(wt, "src", "hod"))   # (the worktree's tree announces features; main's has no host.h)
        open(os.path.join(wt, "src", "hod", "host.h"), "w").write(
            '// "not-this": a comment\ninline constexpr int kApiVersion = 2;\n'
            'inline constexpr const char* kFeatures[] = {"content-rows",\n// {shot = "A Name"} in a comment\n"x-2", "content-rows"};\n')
        open(os.path.join(wt, "src", "hod", "modules.h"), "w").write(   # (the worktree's own marks)
            'inline constexpr const char* kMarks[] = {"hodshotpool 64", "hodplayermodule dllh-dllc",\n "hodshotpool 64"};\n')
        os.makedirs(os.path.join(wt, "src", "hod", "api"))   # (the worktree serves game API versions 1-3)
        open(os.path.join(wt, "src", "hod", "api", "api.toml"), "w").write("oldest = 1\nnewest = 3\n")
        open(os.path.join(fork, "release.txt"), "w").write("v9.9.9-test\n")
        open(os.path.join(inst, "harmonyrecomp.exe"), "wb").write(b"exe")
        main_head, wt_head = git(main_repo, "rev-parse", "HEAD"), git(wt, "rev-parse", "HEAD")

        s = write_stamp.main([inst, "--repo", wt, "--fork", fork])
        on_disk = json.load(open(os.path.join(inst, "openhod.json"), encoding="utf-8"))
        checks = [
            (s["commit"] == wt_head, "commit is the worktree's HEAD (%s), not main's (%s): %s" % (wt_head, main_head,
                                                                                               s["commit"])),
            (s["dirty"] is True, "the dirty worktree reads dirty"),
            (s["upstream"] == "v0.6.0", "upstream tag read through the worktree: %s" % s["upstream"]),
            (s["version"] == "v9.9.9-test", "version from --fork's release.txt"),
            (s["commit_time"] == int(git(wt, "show", "-s", "--format=%ct", "HEAD")), "commit_time is the commit's"),
            (json.load(open(os.path.join(inst, "openhod-files.json"), encoding="utf-8")) == {
                "exe_sha256": s["exe_sha256"], "files": {"harmonyrecomp.exe": [3, s["exe_sha256"]]}}, "openhod-files.json lists the build's files"),
            (on_disk == s, "hodfork.json on disk is the returned stamp"),
            (s["features"] == ["content-rows", "x-2"], "features from the worktree's host.h kFeatures: %s" % s["features"]),
            (s["marks"] == ["hodshotpool 64", "hodplayermodule dllh-dllc"], "marks from the worktree's modules.h kMarks: %s" % s["marks"]),
            (s.get("platform") == "windows-x64", "no --platform: windows-x64 (%s)" % s.get("platform")),
            (s.get("game_api") == [1, 3], "game_api from the worktree's api.toml: %s" % s.get("game_api")),
        ]
        # OpenHoD's own version, and with it the program's name of today
        open(os.path.join(wt, "version.txt"), "w").write("1.0.0-test.24\n")
        open(os.path.join(inst, "OpenHoD.exe"), "wb").write(b"new exe")
        real, write_stamp.program_version = write_stamp.program_version, lambda exe: "1.0.0-test.24"
        s = write_stamp.main([inst, "--repo", wt, "--fork", fork])
        checks.append((s["version"] == "1.0.0-test.24" and "OpenHoD.exe" in json.load(open(os.path.join(inst, "openhod-files.json"), encoding="utf-8"))["files"],
                       "version.txt comes before release.txt, and OpenHoD.exe is the program"))
        write_stamp.program_version = lambda exe: "1.0.0-test.23"
        try:
            write_stamp.main([inst, "--repo", wt, "--fork", fork])
            checks.append((False, "a program of another version stops"))
        except SystemExit as e:
            checks.append(("build it again" in str(e), "a program of another version stops: %s" % e))
        write_stamp.program_version = real
        os.remove(os.path.join(wt, "version.txt"))
        s2 = write_stamp.main([inst, "--repo", main_repo, "--fork", fork])
        checks += [(s2["commit"] == main_head and s2["dirty"] is False, "--repo main gives main's clean HEAD"),
                   (s2["marks"] == write_stamp.MARKS, "a tree without modules.h: the F3 marks (%s)" % s2["marks"]),
                   (s2["features"] == [], "a tree without kFeatures: no features (%s)" % s2["features"]),
                   ("game_api" not in s2, "a tree without api.toml: no game_api key")]
        linux = os.path.join(tmp, "linux")
        os.makedirs(linux)
        open(os.path.join(linux, "harmonyrecomp"), "wb").write(b"elf")
        s3 = write_stamp.main([linux, "--repo", main_repo, "--fork", fork, "--platform", "linux-x64"])
        open(os.path.join(linux, "libgame.so"), "wb").write(b"so")
        s4 = write_stamp.main([linux, "--repo", main_repo, "--fork", fork, "--platform", "android-arm64",
                               "--program", "libgame.so"])
        checks += [(s3["platform"] == "linux-x64" and s3["exe_sha256"] == hashlib.sha256(b"elf").hexdigest(),
                    "--platform linux-x64 stamps the Linux program"),
                   (s4["platform"] == "android-arm64" and s4["exe_sha256"] == hashlib.sha256(b"so").hexdigest(),
                    "--platform android-arm64 stamps the --program file")]
        # the SDK library's file and build, as modules.txt names them
        pe = bytearray(512)
        pe[:2], pe[0x3C:0x40] = b"MZ", (0x80).to_bytes(4, "little")
        pe[0x88:0x8C], pe[0x80 + 24 + 56:0x80 + 24 + 60] = (0x66AABBCC).to_bytes(4, "little"), (0x123000).to_bytes(4, "little")
        open(os.path.join(inst, "rexkernel.dll"), "wb").write(pe)
        s5 = write_stamp.main([inst, "--repo", main_repo, "--fork", fork])
        open(os.path.join(linux, "librexkernel.so"), "wb").write(b"\x7fELF damaged")
        s6 = write_stamp.main([linux, "--repo", main_repo, "--fork", fork, "--platform", "linux-x64"])
        os.remove(os.path.join(inst, "rexkernel.dll"))
        checks += [(s5["module_runtime"] == {"file": "rexkernel.dll", "stamp": "66AABBCC 00123000"},
                    "module_runtime names the SDK library's file and build"),
                   ("module_runtime" not in s3 and "module_runtime" not in s6,
                    "no module_runtime without the library, or with one that can't be read")]
        # a build that names its folders or the user (a made-up one)
        home = os.path.join(tmp, "Users", "Xq Tester")
        exe, stamp = os.path.join(inst, "harmonyrecomp.exe"), os.path.join(inst, "openhod.json")

        def names(data, repo, *more, file=exe):
            """-> (the stamp or None, whether openhod.json is there afterwards, what the exit says)"""
            old = open(file, "rb").read() if os.path.isfile(file) else None
            open(file, "wb").write(data)
            open(stamp, "w").write("{}")   # (an earlier build's stamp)
            try:
                with mock.patch.dict(os.environ, {"USERPROFILE": home, "HOME": home}):
                    return write_stamp.main([inst, "--repo", repo, "--fork", fork, *more]), os.path.isfile(stamp), ""
            except SystemExit as e:
                return None, os.path.isfile(stamp), str(e)
            finally:
                if old is None:
                    os.remove(file)
                else:
                    open(file, "wb").write(old)
        leak = b"\0" + os.path.join(home, "src", "a.cpp").encode() + b"\0"
        got, _, _ = names(leak, main_repo)
        checks.append((got and got["exe_sha256"] == hashlib.sha256(leak).hexdigest(), "a tree from before map_source_paths.cmake: stamped, with a warning"))
        os.makedirs(os.path.join(main_repo, "cmake"))
        open(os.path.join(main_repo, "cmake", "map_source_paths.cmake"), "w").close()
        for what, data, file in (("the user's folder in the exe", leak, exe),
                                 ("the user's folder with / in the exe", leak.replace(b"\\", b"/"), exe),
                                 ("the user's folder in UTF-16 in a DLL", (home + "\\x.pdb").encode("utf-16-le"), os.path.join(inst, "a.dll")),
                                 ("the user as a folder elsewhere", b"D:\\Builds\\Xq Tester\\a.cpp", exe),
                                 ("the build's own folder", main_repo.replace("\\", "/").encode() + b"/src/a.cpp", exe)):
            got, there, said = names(data, main_repo, file=file)
            checks.append((got is None and not there and os.path.basename(file) in said, "%s: no stamp, the old one is gone, the file is named (%s)" % (what, said[:90])))
        got, there, _ = names(leak, main_repo, "--allow-names")
        checks.append((got and there, "--allow-names stamps it"))
        got, there, _ = names(b"./src/a.cpp Xq Tester", main_repo)
        checks.append((got and there, "a short path and the bare name are no reason to stop"))
        got, there, _ = names(leak, main_repo, file=os.path.join(inst, "harmonyrecomp.toml"))
        checks.append((got and there, "the player's own files are not looked at"))
        for what, args in (("a platform no build is made for exits", [inst, "--platform", "switch-arm64"]),
                           ("android-arm64 without --program exits", [linux, "--platform", "android-arm64"]),
                           ("a Linux folder stamped without --platform exits", [linux])):
            try:
                write_stamp.main(args + ["--repo", main_repo, "--fork", fork])
                checks.append((False, what))
            except SystemExit:
                checks.append((True, what))
        open(os.path.join(wt, "src", "hod", "api", "api.toml"), "w").write("oldest = 2\nnewest = 1\n")
        try:
            write_stamp.main([inst, "--repo", wt, "--fork", fork])
            checks.append((False, "oldest above newest exits"))
        except SystemExit:
            checks.append((True, "oldest above newest exits"))
        room = os.path.join(wt, "src", "online", "room")
        os.makedirs(room)
        for have, url, good in (("", "", True), ("https://a.example", "https://a.example", True), ("", "https://a.example", False), ("https://a.example", "", False)):
            open(os.path.join(room, "server.h"), "w").write('// kRoomServer[] = "x";\ninline constexpr char kRoomServer[] = "%s";\n' % have)
            try:
                write_stamp.check_room_server(wt, url)
                ok = good
            except SystemExit:
                ok = not good
            checks.append((ok, "the room server %r in the game, %r in HoD Tools: %s" % (have, url, "one address" if good else "stops")))
        shutil.rmtree(os.path.join(wt, "src", "online"))
        open(os.path.join(wt, "src", "hod", "host.h"), "w").write('constexpr const char* kFeatures[] = {"Bad Name"};\n')
        try:
            write_stamp.main([inst, "--repo", wt, "--fork", fork])
            checks.append((False, "a bad feature name exits"))
        except SystemExit:
            checks.append((True, "a bad feature name exits"))
        try:
            write_stamp.main([inst, "--repo", os.path.join(tmp, "nope"), "--fork", fork])
            checks.append((False, "a missing --repo exits"))
        except SystemExit:
            checks.append((True, "a missing --repo exits"))
        for ok, what in checks:
            print(("PASS " if ok else "FAIL ") + what)
            if not ok:
                fails.append(what)
    finally:
        shutil.rmtree(tmp, onerror=lambda f, p, e: (os.chmod(p, stat.S_IWRITE), f(p)))   # (.git objects are read-only)
    print("%d failed" % len(fails) if fails else "all passed")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
