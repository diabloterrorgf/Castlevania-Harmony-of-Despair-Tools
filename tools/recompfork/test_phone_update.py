"""An update of the app on this PC, with the player's own files and two real kits: the program of the app before is made as that app made it,
then the new app updates it, and a clean build of the new one is compared byte by byte.

  py -3 -u -I tools/recompfork/test_phone_update.py --before KIT --before-tree TREE --before-tools REV --kit KIT --tree TREE --packages FOLDER
      [--dlc 1,7,11] [--toolchain DIR] [--jobs N]

KIT, TREE: phone_kit.py's folder and the fork checkout it was made from. REV: the commit of these tools the app before was packed with (its
own phone_code.py runs). About 10 minutes with 4 jobs."""
import argparse
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE), os.path.join(os.path.dirname(HERE), "modloader")]
from hodlib import gamepackages as G   # noqa: E402
import phone_code as P   # noqa: E402
import phone_objects as O   # noqa: E402
from test_phone_code import unpack   # noqa: E402

FAILS = []


def check(ok, what):
    print("%s  %s" % ("ok  " if ok else "FAIL", what), flush=True)
    if not ok:
        FAILS.append(what)


def library_folder(top, sdk, toolchain):
    """What the app's own library folder holds: the SDK and the C++ library."""
    ndk = os.path.join(toolchain, "android-ndk-r30", "toolchains", "llvm", "prebuilt", "windows-x86_64")
    os.makedirs(top)
    folder = os.path.join(sdk, "android-arm64", "lib")
    for path in [os.path.join(folder, n) for n in os.listdir(folder) if n.endswith(".so")] + [
            os.path.join(ndk, "sysroot", "usr", "lib", "aarch64-linux-android", "libc++_shared.so")]:
        shutil.copyfile(path, os.path.join(top, os.path.basename(path)))
    return top


def older(rev, folder):
    """phone_code.py as the app before had it."""
    path = os.path.join(folder, "phone_code_before.py")
    with open(path, "wb") as f:
        f.write(subprocess.run(["git", "-C", HERE, "show", rev + ":tools/modloader/phone_code.py"], capture_output=True, check=True).stdout)
    spec = importlib.util.spec_from_file_location("phone_code_before", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def libraries(code):
    top = os.path.join(code.top, code.done()["folder"])
    return {n: O.sha(os.path.join(top, n)) for n in sorted(os.listdir(top))}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for n in ("--before", "--before-tree", "--before-tools", "--kit", "--tree", "--packages"):
        p.add_argument(n, required=True)
    p.add_argument("--dlc", help="only these DLC numbers (default: all)")
    p.add_argument("--toolchain", default=os.path.join(os.path.dirname(os.path.dirname(HERE)), "toolchain"))
    p.add_argument("--jobs", type=int, default=4)
    a = p.parse_args()
    numbers = a.dlc and {int(n) for n in a.dlc.split(",")}
    packages = [os.path.join(a.packages, n) for n in sorted(os.listdir(a.packages))]
    with tempfile.TemporaryDirectory(prefix="phone_update_") as top:
        def builder(module, app, kit, tree, name, said=None):
            sdk, lib = O.sdk_of(os.path.abspath(tree)), os.path.join(top, name)
            if not os.path.isdir(lib):
                library_folder(lib, sdk, a.toolchain)
            return module.Code(app, os.path.abspath(kit), lib, O.pc_programs(sdk, a.toolchain),
                               lambda done, whole, what: said is not None and said.append(what), jobs=a.jobs)
        app, fresh = os.path.join(top, "app"), os.path.join(top, "fresh")
        for folder in (app, fresh):
            os.makedirs(folder)
            unpack(folder, packages, lambda one: one["kind"] != G.DLC or not numbers or one["number"] in numbers)
        t = time.time()
        builder(older(a.before_tools, top), app, a.before, a.before_tree, "lib_before").run()
        print("      the app before: %.0f s" % (time.time() - t))
        said = []
        code = builder(P, app, a.kit, a.tree, "lib", said)
        there = {n: os.stat(os.path.join(code.objects, n)).st_mtime_ns for n in os.listdir(code.objects)}
        missing = code.missing()
        check(missing, "the page knows before that %s of %s parts are made again" % (missing or ("?", "?")))
        t = time.time()
        code.run()
        now = os.listdir(code.objects)
        made = [n for n in now if n not in there]
        print("      the update: %.0f s, %d of %d files compiled" % (time.time() - t, len(made), len(now)))
        check(all(os.stat(os.path.join(code.objects, n)).st_mtime_ns == there[n] for n in now if n in there), "the other %d stay as they were" % (
            len(now) - len(made)))
        # (an app from before phone_objects.py leaves no note of its list of the parts: that one file is counted and may stay)
        check(missing and len(made) in (missing[0], missing[0] - 1) and len(now) == missing[1], "as many as the page said")
        check(any(re.search(r"Updating the game's program: %d of %d parts" % (len(made), len(now)), s) for s in said) or not made, "the progress says so")
        t = time.time()
        clean = builder(P, fresh, a.kit, a.tree, "lib")
        clean.run()
        print("      a clean build: %.0f s" % (time.time() - t))
        one, two = libraries(code), libraries(clean)
        check(one == two, "all %d libraries are byte for byte those of the clean build %s" % (len(two), [n for n in two if one.get(n) != two[n]][:5]))
        objects = {n: O.sha(os.path.join(code.objects, n)) for n in now}
        check(objects == {n: O.sha(os.path.join(clean.objects, n)) for n in os.listdir(clean.objects)}, "so are all %d compiled files" % len(now))
        # the next start of the same app, and its next update without any change
        os.remove(os.path.join(code.top, "report.txt"))
        code.recipe["stamp"] += "-next"
        t = time.time()
        code.run()
        with open(os.path.join(code.top, "report.txt"), encoding="utf-8") as f:
            report = f.read()
        check("Nothing to translate or compile" in report and libraries(code) == two, "an update that changes only our part: no translation, no compiling, %.0f s" % (
            time.time() - t))
    print("%d FAILED" % len(FAILS) if FAILS else "all passed")
    return bool(FAILS)


if __name__ == "__main__":
    sys.exit(main())
