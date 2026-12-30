"""OpenHoD modules (enemy, shot, mod libraries) for Android, built against a fork tree's Android build.

    py -3 -I tools/recompfork/android_module.py build --tree DIR --xex FILE --name NAME --base ADDR [--reloc FILE] --out DIR [--codegen EXE]
    py -3 -I tools/recompfork/android_module.py test --tree DIR [--out DIR] [--codegen EXE]

build   makes libharmonyrecomp_<NAME>.so from the clone FILE (its image at ADDR, hex) with hodlib.enemymodule.build
        (target android-arm64) into --out. --reloc: the same module made at another image base, so the library runs at
        any clone slot (hodlib/relocmodule.py). The tree must hold out/build/android-arm64-release (build_fork.py
        --target android-arm64 first); its Windows build is not needed.
test    builds the from-scratch shooter of hodlib/test_relocmodule.py (made at slots A and B, the library at A) as
        DLL_X1Test into --out (default DIR/out/module-arm64), then prints the --module arguments for
        `sdk_android.py test DEVICE --cpu arm64 --only - ...`: the test module and the tree's own FCzombi library.

It starts no device and no game. See docs/research/PLATFORMS_PLAN.md 2 G2.
"""
import argparse
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE), os.path.join(os.path.dirname(HERE), "hodlib")]
from hodlib import enemymodule as em  # noqa: E402

TARGET = "android-arm64"
PRESET = "android-arm64-release"
ZOMBIE = ("DLL_FCzombi", 0x884100E0, 0x884100E8)   # (the tree's own library, the --module arguments the test used)


def use_tree(tree, codegen=None):
    """Point the hodfork profile at `tree` (moduletarget.use swaps the Windows folder for out/build/<PRESET>) and, with
    `codegen`, at that rexglue.exe (default: the profile's, recomps/hodfork/sdk-gfx/win-amd64)."""
    tree = os.path.abspath(tree)
    built = os.path.join(tree, "out", "build", PRESET)
    if not os.path.exists(os.path.join(built, "build.ninja")):
        raise SystemExit("no Android build in %s (build_fork.py --target %s first)" % (built, TARGET))
    p = dict(em.PROFILES["hodfork"], build_dir=os.path.join(tree, "out", "build", "win-amd64-release"))
    # (the game image, its patch and config come from the same tree as the build, not the default fork checkout)
    for key, rel in (("entrypoint", ("assets", "default.xex")), ("entry_patch", ("assets", "default.xexp")),
                     ("entry_config", ("harmonyrecomp_config_tu2.toml",))):
        path = os.path.join(tree, *rel)
        if not os.path.exists(path):
            raise SystemExit("no %s in %s" % (os.path.join(*rel), tree))
        p[key] = path
    if codegen:
        p["codegen"] = os.path.abspath(codegen)
    em.PROFILES["hodfork"] = p
    return built


def build(tree, xex, name, base, out, reloc=None, codegen=None):
    use_tree(tree, codegen)
    os.makedirs(out, exist_ok=True)
    info = em.build("hodfork", xex, name, base, out, log=lambda m: print(str(m)[:200]), reloc=reloc, target=TARGET)
    print("built", info["library"])
    return info


def test(tree, out, codegen=None):
    import test_relocmodule as tr
    built = use_tree(tree, codegen)
    out = os.path.abspath(out or os.path.join(tree, "out", "module-arm64"))
    tmp = os.path.join(out, "tmp")
    shutil.rmtree(tmp, ignore_errors=True)   # (only its own scratch folder: --out may hold other files)
    os.makedirs(tmp)
    enemy, _ = tr.scratch_makers(tmp)
    xs = {b: enemy(b) for b in (tr.A, tr.B)}
    xex = os.path.join(tmp, "%08X.xex" % tr.A)
    with open(xex, "wb") as f:
        f.write(xs[tr.A])
    info = build(tree, xex, "DLL_X1Test", tr.A, out, reloc=xs[tr.B], codegen=codegen)
    lib = os.path.join(out, os.path.basename(info["library"]))
    zombie = os.path.join(built, "libharmonyrecomp_%s.so" % ZOMBIE[0])
    if not os.path.exists(zombie):
        raise SystemExit("no %s in %s" % (os.path.basename(zombie), built))
    print('--module "%s" --module "%s,%08X,%08X"' % (lib, zombie, ZOMBIE[1], ZOMBIE[2]))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--tree", required=True)
    b.add_argument("--xex", required=True)
    b.add_argument("--name", required=True)
    b.add_argument("--base", required=True, type=lambda s: int(s, 16))
    b.add_argument("--reloc", help="the same module made at another image base")
    b.add_argument("--out", required=True)
    t = sub.add_parser("test")
    t.add_argument("--tree", required=True)
    t.add_argument("--out")
    for x in (b, t):
        x.add_argument("--codegen", help="rexglue.exe to use (default: recomps/hodfork/sdk-gfx/win-amd64's)")
    a = ap.parse_args(argv)
    if a.cmd == "build":
        reloc = None
        if a.reloc:
            with open(a.reloc, "rb") as f:
                reloc = f.read()
        build(a.tree, a.xex, a.name, a.base, os.path.abspath(a.out), reloc, a.codegen)
    else:
        test(a.tree, a.out, a.codegen)


if __name__ == "__main__":
    main()
