"""numpy and Pillow for the Python in OpenHoD's Android app (arm64), built on this PC from their official sources.

  py -3 -I tools/recompfork/phone_libs.py numpy|pillow|all

The sources and Cython (a build tool, never in the app) lie in toolchain/ (addresses and checksums: PLATFORMS_PLAN.md 2.3); nothing
is downloaded. numpy: its own Meson, no BLAS. Pillow: its C files with zlib alone: PNG files, no JPEG, no fonts. Result:
toolchain/python-android-3.15.3/site (the two packages) and licenses/, which android_app.py puts into the app."""
import ast
import concurrent.futures
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tomllib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
TOOLCHAIN = os.path.join(ROOT, "toolchain")
sys.path.insert(0, HERE)
import fork_env as fe  # noqa: E402
import sdk_android  # noqa: E402  (puts tools/ on the path too)
import leakcheck  # noqa: E402

PYTHON = os.path.join(TOOLCHAIN, "python-android-3.15.3")
NUMPY = os.path.join(TOOLCHAIN, "numpy-2.5.5-src", "unpacked", "numpy-2.5.5")
PILLOW = os.path.join(TOOLCHAIN, "pillow-13.0.0-src", "unpacked", "pillow-13.0.0")
CYTHON = os.path.join(TOOLCHAIN, "cython-3.3.2", "unpacked")
WORK = os.path.join(ROOT, "work", "phone_libs")
SITE = os.path.join(PYTHON, "site")
SUFFIX = ".cpython-315-aarch64-linux-android.so"


MESON_RUN = """import os, sys
FOLDER = %r
sys.path.insert(0, FOLDER)
sys.argv[0] = os.path.join(FOLDER, "meson.py")
from mesonbuild import mesonlib, mesonmain
from mesonbuild.dependencies import python


class Elsewhere:
    is_windows = staticmethod(lambda: False)

    def __getattr__(self, name):
        return getattr(mesonlib, name)


python.mesonlib = Elsewhere()
sys.exit(mesonmain.main())
"""


def llvm(name):
    return os.path.join(fe.ndk_dir(), "toolchains", "llvm", "prebuilt", "windows-x86_64", "bin", name + ".exe").replace("\\", "/")


def target():
    return "--target=aarch64-linux-android%d" % fe.ANDROID_API


def prefix():
    return os.path.join(PYTHON, "unpacked", "prefix").replace("\\", "/")


def fresh(folder):
    shutil.rmtree(folder, ignore_errors=True)
    os.makedirs(folder)
    return folder


def run(cmd, log, **kw):
    with open(log, "a", encoding="utf-8") as f:
        f.write("\n> %s\n" % " ".join(cmd))
        f.flush()
        r = subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, **kw)
    if r.returncode:
        with open(log, encoding="utf-8", errors="replace") as f:
            raise SystemExit("failed, see %s:\n%s" % (log, f.read()[-2500:]))


# (the same numbers as on a PC: arm64 could join a multiplication and an addition into one step that rounds once)
SAME = ["-ffp-contract=off", "-fwrapv"]


PC_MARKS = leakcheck.marks((ROOT, TOOLCHAIN))


def holds_pc_path(data):
    """Whether a file's bytes name this PC's user or folders: an app that is shared must not."""
    return leakcheck.names_user(data, PC_MARKS)


def license_text(source):
    """The licence files a package names in its pyproject.toml (its own and those of what it holds), as one text."""
    with open(os.path.join(source, "pyproject.toml"), "rb") as f:
        names = tomllib.load(f)["project"].get("license-files") or ["LICENSE"]
    parts = []
    for pattern in names:
        found = sorted(glob.glob(os.path.join(glob.escape(source), *pattern.split("/"))))
        if not found:
            raise SystemExit("no licence file %s in %s" % (pattern, source))
        for path in found:
            with open(path, encoding="utf-8") as f:
                parts.append("==== %s\n\n%s" % (os.path.relpath(path, source).replace(os.sep, "/"), f.read().strip()))
    return "\n\n".join(parts) + "\n"


def place(package, source, sources, leave=(), notices=()):
    to = os.path.join(SITE, package)
    shutil.rmtree(to, ignore_errors=True)
    shutil.copytree(source, to, ignore=shutil.ignore_patterns("tests", "__pycache__", "*.pyi", "*.a", "*.h", "*.pxd", "_*_tests.*",
                                                               "conftest.py", "_examples", "_pyinstaller"))
    for name in leave:
        shutil.rmtree(os.path.join(to, *name.split("/")), ignore_errors=True)
    os.makedirs(os.path.join(PYTHON, "licenses"), exist_ok=True)
    with open(os.path.join(PYTHON, "licenses", {"PIL": "pillow"}.get(package, package) + ".txt"), "w", encoding="utf-8", newline="\n") as f:
        f.write(license_text(sources))
        for name in notices:   # (a source file with a licence of its own at its top)
            with open(os.path.join(sources, *name.split("/")), encoding="utf-8") as g:
                f.write("\n==== %s\n\n%s\n" % (name, g.read().split("*/")[0].lstrip("/* ").strip()))
    for p in glob.glob(os.path.join(glob.escape(to), "**"), recursive=True):
        if os.path.isfile(p):
            with open(p, "rb") as f:
                found = holds_pc_path(f.read())
            if found:
                raise SystemExit("%s names a folder of this PC" % os.path.relpath(p, to))
    n = sum(os.path.getsize(p) for p in glob.glob(os.path.join(glob.escape(to), "**"), recursive=True) if os.path.isfile(p))
    print("%s: %.1f MB in %s" % (package, n / 1e6, to))


def numpy(jobs):
    tree, log = os.path.join(WORK, "numpy"), os.path.join(WORK, "numpy.log")
    fresh(tree)
    open(log, "w").close()
    with open(os.path.join(prefix(), "lib", "python3.15", "build-details.json"), encoding="utf-8") as f:
        details = json.load(f)
    was, details["base_prefix"] = details["base_prefix"], prefix()   # (as unpacked here, not as on the PC that built it)
    for group in ("libpython", "c_api"):
        for k, v in details[group].items():
            if isinstance(v, str):
                details[group][k] = v.replace(was, prefix())
    config = os.path.join(tree, "python.json")
    with open(config, "w", encoding="utf-8") as f:
        json.dump(details, f, indent=1)
    cython = os.path.join(tree, "cython_run.py")
    with open(cython, "w", encoding="utf-8") as f:
        f.write("import sys\nsys.path.insert(0, %r)\nfrom Cython.Compiler.Main import setuptools_main\nsys.exit(setuptools_main())\n" % CYTHON)
    q = lambda items: "[%s]" % ", ".join("'%s'" % i.replace("\\", "/") for i in items)   # noqa: E731
    cross = os.path.join(tree, "android.ini")
    link = ["-L" + prefix() + "/lib", "-lpython3.15", "-Wl,-z,max-page-size=16384", "-Wl,--no-undefined"]
    with open(cross, "w", encoding="utf-8") as f:
        f.write("[binaries]\nc = %s\ncpp = %s\nar = %s\nstrip = %s\n" % (
            q([llvm("clang"), target()]), q([llvm("clang++"), target()]), q([llvm("llvm-ar")]), q([llvm("llvm-strip")])))
        f.write("[host_machine]\nsystem = 'android'\ncpu_family = 'aarch64'\ncpu = 'aarch64'\nendian = 'little'\n")
        # (Meson can't run a test program for another machine, and its check of Cython would use this PC's Python)
        f.write("[properties]\nlongdouble_format = 'IEEE_QUAD_LE'\nskip_sanity_check = true\n")
        f.write("[built-in options]\nc_args = %s\ncpp_args = %s\nc_link_args = %s\ncpp_link_args = %s\n" % (
            q(SAME), q(SAME), q(link), q(link + ["-static-libstdc++"])))
    native = os.path.join(tree, "this_pc.ini")   # (Cython runs here)
    with open(native, "w", encoding="utf-8") as f:
        f.write("[binaries]\ncython = %s\n" % q([sys.executable, "-I", cython]))
    env = dict(os.environ, NINJA=sdk_android.NINJA)
    # Meson's Python part takes "this PC runs Windows" for "the build is for Windows": it gets the other answer from us.
    starter = os.path.join(tree, "meson_run.py")
    with open(starter, "w", encoding="utf-8") as f:
        f.write(MESON_RUN % os.path.join(NUMPY, "vendored-meson", "meson"))
    meson = [sys.executable, starter]
    build = os.path.join(tree, "build")
    run(meson + ["setup", build, NUMPY, "--cross-file", cross, "--native-file", native, "--prefix", "/x", "-Dpython.build_config=" + config,
                 "-Dpython.platlibdir=/x/site", "-Dpython.purelibdir=/x/site", "-Dbuildtype=release", "-Db_ndebug=true", "-Dallow-noblas=true",
                 "-Dblas=none", "-Dlapack=none", "-Ddisable-threading=false"], log, env=env)
    run([sdk_android.NINJA, "-C", build, "-j%d" % jobs], log, env=env)
    run(meson + ["install", "-C", build, "--no-rebuild", "--destdir", os.path.join(tree, "out"), "--quiet"], log, env=env)
    found = glob.glob(os.path.join(glob.escape(os.path.join(tree, "out")), "**", "site", "numpy"), recursive=True)
    config = os.path.join(found[0], "__config__.py")   # (what numpy.show_config prints: the programs and folders of this PC)
    with open(config, encoding="utf-8") as f:
        text = f.read()
    text = re.sub(r'"[^"\n]*[\\/][^"\n]*(?:[A-Za-z]:[\\/]|Users)[^"\n]*"|"[^"\n]*[A-Za-z]:[\\/][^"\n]*"', '""', text)
    compile(text, config, "exec")
    with open(config, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    place("numpy", found[0], NUMPY, ("_core/include", "_core/lib", "f2py"))   # (for building with numpy)


def pillow(jobs):
    tree, log = fresh(os.path.join(WORK, "pillow")), os.path.join(WORK, "pillow.log")
    open(log, "w").close()
    with open(os.path.join(PILLOW, "setup.py"), encoding="utf-8") as f:   # (its own list of files, read and not run)
        lists = {n.targets[0].id: n.value for n in ast.parse(f.read()).body
                 if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)}
    files = ["src/%s.c" % n for n in ast.literal_eval(lists["_IMAGING"])] + [
        "src/libImaging/%s.c" % n for n in ast.literal_eval(lists["_LIB_IMAGING"])] + ["src/_imaging.c", "src/libImaging/Mode.c"]   # (Mode: a small library of its own there)
    modules = {"_imaging": sorted(set(files)), "_imagingmath": ["src/_imagingmath.c"], "_imagingmorph": ["src/_imagingmorph.c"]}
    with open(os.path.join(PILLOW, "src", "PIL", "_version.py"), encoding="utf-8") as f:
        version = re.search(r'__version__ = "([^"]+)"', f.read()).group(1)
    flags = [target(), "-O2", "-fPIC", "-fno-strict-aliasing", *SAME, "-DNDEBUG", "-DHAVE_LIBZ", '-DPILLOW_VERSION="%s"' % version,
             "-I" + prefix() + "/include/python3.15", "-ffile-prefix-map=%s=python" % prefix()]

    def compile_one(job):
        name, source = job
        obj = os.path.join(tree, name + "_" + os.path.basename(source)[:-2] + ".o")
        r = subprocess.run([llvm("clang")] + flags + ["-c", source, "-o", obj], cwd=PILLOW, capture_output=True, text=True)
        return obj, r
    out = os.path.join(tree, "PIL")
    shutil.copytree(os.path.join(PILLOW, "src", "PIL"), out)
    with concurrent.futures.ThreadPoolExecutor(jobs) as pool:
        for name, sources in modules.items():
            objects = []
            for obj, r in pool.map(compile_one, [(name, s) for s in sources]):
                if r.returncode:
                    raise SystemExit(r.stderr[-3000:])
                objects.append(obj)
            run([llvm("clang"), target(), "-shared", "-o", os.path.join(out, name + SUFFIX)] + objects + [
                "-L" + prefix() + "/lib", "-lpython3.15", "-lz", "-lm", "-Wl,-z,max-page-size=16384", "-Wl,--no-undefined"], log)
    place("PIL", out, PILLOW, notices=("src/libImaging/QuantOctree.c",))


def main():
    what = sys.argv[1] if len(sys.argv) == 2 else ""
    if what not in ("numpy", "pillow", "all"):
        raise SystemExit(__doc__)
    os.makedirs(WORK, exist_ok=True)
    jobs = max(2, (os.cpu_count() or 4) // 2)
    if what in ("numpy", "all"):
        numpy(jobs)
    if what in ("pillow", "all"):
        pillow(jobs)


if __name__ == "__main__":
    main()
