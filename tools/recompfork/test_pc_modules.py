"""Characters on a template and enemies with a module, built on this PC the way a player's does it: with the kit HoD Tools brings
(hodlib/pckit.py) and nothing else. No game is started.

  py -3 -u -I tools/recompfork/test_pc_modules.py --kit KIT --game FOLDER --dlc FOLDER [--templates simon,soma] [--enemies DLL_FCzombi,...]

KIT: from pc_kit.py. --game: an OpenHoD copy made from it, with its assets. --dlc: the content folder with the player's unpacked DLC
(.../58410A7A/00000002). Without --templates and --enemies every one of them. Everything is written to a temp folder. About 10 s each."""
import argparse
import glob
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
FAILS = []


def check(ok, what):
    print("%s  %s" % ("ok  " if ok else "FAIL", what), flush=True)
    if not ok:
        FAILS.append(what)


def library(top, kit, tools):
    """The parts of the C++ library written for the kit (openhod_more.h), as a program of their own."""
    from hodlib import enemymodule as em, pckit
    p = em.PROFILES["hodfork"]
    source, made, lib = os.path.join(HERE, "test_openhod_more.cpp"), os.path.join(top, "more"), os.path.join(top, "exit")
    with open(lib + ".def", "w") as f:
        f.write('LIBRARY "KERNEL32.dll"\nEXPORTS\n  ExitProcess\n')
    subprocess.run([os.path.join(tools, "llvm-lib.exe"), "/nologo", "/machine:x64", "/def:%s.def" % lib, "/out:%s.lib" % lib], check=True)
    subprocess.run(p["programs"]["clang"] + pckit.fill(p, p["recipe"]["compile"]) + ["-c", source, "-o", made + ".obj"], check=True)
    libraries = [w for w in next(m for m in p["recipe"]["modules"] if not m["ours"])["link"] if not w.startswith("/entry:")]
    subprocess.run(p["programs"]["ld"] + [w for w in p["recipe"]["link"] if w != "/dll"] + ["/entry:TestStart", "/subsystem:console"] + pckit.fill(p, libraries) +
                   [made + ".obj", lib + ".lib", "/out:" + made + ".exe"], check=True)
    ended = subprocess.run([made + ".exe"]).returncode
    check(not ended, "the kit's own library parts work (check %d)" % ended)


def characters(names, top, exe, content):
    from hodlib import charmodules, playerhost as H
    for n in names:
        start, package = time.time(), os.path.join(top, "package_" + n)
        os.makedirs(os.path.join(package, "000info"))
        said = H.ensure_image([package], n, charmodules.ANY, exe, content, values={}, cache=os.path.join(top, "built"), work=os.path.join(top, "work"))
        for job in list(H._JOBS.values()):
            job["thread"].join()
        if said["state"] == "building":
            said = H.ensure_image([package], n, charmodules.ANY, exe, content, values={}, cache=os.path.join(top, "built"), work=os.path.join(top, "work"))
        libraries = [os.path.join(d, f) for d, _, fs in os.walk(package) for f in fs if f.startswith("harmonyrecomp_")]
        why = [H.usable_with(p, H.runtime_of(exe)) for p in libraries]
        check(said["state"] == "ready" and len(libraries) == 1 and not any(why), "character on %s: %s %.0f s %s" % (n, said["state"], time.time() - start, said["text"] or why))


def enemies(names, top, exe, content):
    from hodlib import customenemies as ce, enemyclone, enemymodule as em, enemyproxy, relocmodule
    folders = ce.package_folders(content)
    for base in names:
        start, name = time.time(), min(base, ce.BASES[base][1][0], key=len)[:-2] + "Zz"   # (never longer than the names it stands for)
        try:
            src = os.path.join(ce.base_record(base, folders)[1], "dll", "enemy", base + ".dll")
            at, xex = relocmodule.BASE, os.path.join(top, name + ".dll")
            with open(xex, "wb") as f:
                f.write(ce.clone_image(base, name, at, src, "Test"))
            with open(src, "rb") as f:
                was = enemyclone.image_base(f.read())
            info = em.build("hodfork", xex, name, at, os.path.join(top, "enemy_" + base), base=base, base_image=was, log=lambda m: None,
                            reloc=ce.clone_image(base, name, relocmodule.other_base(at), src, "Test"))
            why = enemyproxy.load_problem(exe, os.path.join(top, "enemy_" + base, info["library"]))
        except (ce.CustomEnemyError, em.ModuleBuildError, OSError) as e:
            why = str(e)
        check(not why, "enemy made from %s: %.0f s %s" % (base, time.time() - start, why[-1500:]))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for n in ("--kit", "--game", "--dlc"):
        p.add_argument(n, required=True)
    p.add_argument("--templates")
    p.add_argument("--toolchain", help="the full LLVM's folder: tests the kit's own library parts too")
    p.add_argument("--enemies")
    a = p.parse_args()
    top = tempfile.mkdtemp(prefix="pc_modules Jörg 김 [PC] ")   # (as a player's folder may be called: both programs and Python have to open it)
    kit = os.path.join(top, "kit")
    shutil.copytree(os.path.abspath(a.kit), kit, copy_function=os.link if os.path.splitdrive(os.path.abspath(a.kit))[0].lower() == os.path.splitdrive(top)[0].lower() else shutil.copyfile)
    os.environ["HOD_PC_KIT"] = kit
    from hodlib import buildtarget, enemyclone, enemymodule as em, gamepaths, pckit
    exe = next(p for p in (os.path.join(os.path.abspath(a.game), n) for n in buildtarget.exe_names()) if os.path.isfile(p))
    gamepaths.detect = lambda: {"exe": exe, "game_data": None, "content_root": None, "layout": "test"}
    check(em.PROFILES["hodfork"].get("pc_kit") and not em.available("hodfork"), "the kit is what modules are built with %s" % em.available("hodfork"))
    em.msvc_env.__globals__["find_vs"] = lambda: check(False, "Visual Studio was looked for")
    try:
        if a.toolchain:
            library(top, kit, os.path.join(a.toolchain, "clang+llvm-22.1.8-x86_64-pc-windows-msvc", "bin"))
        templates = [os.path.splitext(os.path.basename(f))[0] for f in sorted(glob.glob(os.path.join(os.path.dirname(HERE), "charhost", "templates", "*.json")))]
        characters(templates if a.templates is None else [n for n in a.templates.split(",") if n], top, exe, os.path.abspath(a.dlc))
        enemies(sorted(enemyclone.THINK) if a.enemies is None else [n for n in a.enemies.split(",") if n], top, exe, os.path.abspath(a.dlc))
    finally:
        shutil.rmtree(top, ignore_errors=True)
    print("%d FAILED" % len(FAILS) if FAILS else "all passed")
    return bool(FAILS)


if __name__ == "__main__":
    sys.exit(main())
