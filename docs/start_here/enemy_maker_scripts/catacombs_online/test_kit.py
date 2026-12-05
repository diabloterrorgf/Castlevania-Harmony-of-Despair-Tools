"""Tests for the Catacombs online test kit (make_kit.py, old_dxgi_inst2.py). Nothing outside temp folders is written.
usage: py -3.12 -I test_kit.py   (the make_kit part runs only when the tester's chapter is in Downloads)"""
import io
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import old_dxgi_inst2 as od  # noqa: E402

FAILS = []


def ok(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def test_prepare():
    t = tempfile.mkdtemp(prefix="odx_")
    try:
        src, dst = os.path.join(t, "game_x"), os.path.join(t, "game_x2")
        os.makedirs(os.path.join(src, "user", "save"))
        os.makedirs(os.path.join(src, "hodmods", "modules"))
        os.makedirs(os.path.join(src, "assets", "user"))   # (a "user" folder below the top is kept)
        files = {"harmonyrecomp.exe": b"E" * (od.LINK_MIN + 5), "dxgi.dll": b"NEW", "harmonyrecomp.toml": b"t",
                 "hodmods/hodproxy.log": b"log", "hodmods/modules/m.dll": b"M" * od.LINK_MIN,
                 "hodmods/behaviour.keep": b"k", "user/save/s.bin": b"s", "assets/user/a.bin": b"a"}
        for rel, data in files.items():
            with open(os.path.join(src, *rel.split("/")), "wb") as f:
                f.write(data)
        zp = os.path.join(t, "rel.zip")
        with zipfile.ZipFile(zp, "w") as z:
            z.writestr(od.ZIP_DXGI, b"OLD061")
        plan = dict((rel.replace("\\", "/"), k) for k, rel in od.plan_tree(src))
        ok(plan.get("harmonyrecomp.exe") == "link" and plan.get("hodmods/modules/m.dll") == "link", "big files linked")
        ok(plan.get("harmonyrecomp.toml") == "copy" and plan.get("hodmods/behaviour.keep") == "copy", "small files copied")
        ok("dxgi.dll" not in plan and "hodmods/hodproxy.log" not in plan, "dxgi and logs left out of the tree")
        ok(not any(r.startswith("user/") for r in plan) and "assets/user/a.bin" in plan, "only the top user folder left out")
        od.prepare(src, dst, False, True, zp)
        ok(not os.path.exists(dst), "dry run writes nothing")
        od.prepare(src, dst, False, False, zp)
        ok(os.path.samefile(os.path.join(src, "harmonyrecomp.exe"), os.path.join(dst, "harmonyrecomp.exe")), "exe is a hard link")
        ok(not os.path.samefile(os.path.join(src, "harmonyrecomp.toml"), os.path.join(dst, "harmonyrecomp.toml")), "toml is a copy")
        ok(open(os.path.join(dst, "dxgi.dll"), "rb").read() == b"OLD061", "dxgi.dll is the release's")
        ok(open(os.path.join(src, "dxgi.dll"), "rb").read() == b"NEW", "source dxgi.dll untouched")
        ok(os.path.isdir(os.path.join(dst, "user")) and not os.listdir(os.path.join(dst, "user")), "empty user folder")
        try:
            od.prepare(src, dst, False, False, zp)
            ok(False, "existing dst refused without --fresh")
        except SystemExit:
            ok(True, "existing dst refused without --fresh")
        od.prepare(src, dst, True, False, zp)
        ok(os.path.isfile(os.path.join(src, "harmonyrecomp.exe")) and os.path.getsize(os.path.join(src, "harmonyrecomp.exe")) == od.LINK_MIN + 5,
           "--fresh keeps the source's linked files")
        try:
            od.prepare(src, src, True, False, zp)
            ok(False, "same folder refused")
        except SystemExit:
            ok(True, "same folder refused")
        try:
            od.prepare(src, t, True, False, zp)
            ok(False, "dst holding src refused")
        except SystemExit:
            ok(os.path.isfile(os.path.join(src, "harmonyrecomp.exe")), "dst holding src refused")
    finally:
        shutil.rmtree(t, ignore_errors=True)


def test_make_kit():
    import make_kit
    if not os.path.isfile(make_kit.SRC):
        print("skip make_kit: %s not here" % make_kit.SRC)
        return
    t = tempfile.mkdtemp(prefix="cata_kit_")
    try:
        out = os.path.join(t, "k.hodchapter")
        r = subprocess.run([sys.executable, "-I", os.path.join(HERE, "make_kit.py"), "--out", out, "--check"],
                           capture_output=True, text=True)
        ok(r.returncode == 0 and "check passed" in r.stdout, "make_kit --check passes (%s)" % r.stdout.strip().splitlines()[-1:])
        with open(make_kit.SRC, "rb") as f:
            before = f.read()
        ok(make_kit._md5(make_kit.SRC) == make_kit.SRC_MD5, "source chapter unchanged")
        del before
    finally:
        shutil.rmtree(t, ignore_errors=True)


if __name__ == "__main__":
    test_prepare()
    test_make_kit()
    print("FAILED: %d" % len(FAILS) if FAILS else "all passed")
    sys.exit(1 if FAILS else 0)
