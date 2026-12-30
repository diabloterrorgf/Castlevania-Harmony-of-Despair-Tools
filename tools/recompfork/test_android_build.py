"""Can a phone make a part of the game's program itself? One DLL (Alucard's) is translated, compiled, linked and loaded inside an
ordinary app on the emulator (docs/research/ANDROID_BUILD_ON_PHONE_PLAN.md, step B1).

  py -3 -u -I tools/recompfork/test_android_build.py [--toolchain DIR] tools DEBS     Clang for Android from Termux's packages -> unpacked, renamed
  py -3 -u -I tools/recompfork/test_android_build.py [--toolchain DIR] apk --tree TREE --sdk SDK
  py -3 -u -I tools/recompfork/test_android_build.py [--toolchain DIR] run --tree TREE

TREE: a fork checkout with the game's files (assets), generated code and an arm64 build (out/build/android-arm64-release), all only
read: the phone's translated files are compared with its own. SDK: the SDK's checkout (SDL's Java files); the installed arm64
package is the one TREE was built with. The app is dev.openhod.b1: target API 36, no permission, no root. Its programs lie in the app package as lib*.so, the
only place Android lets an app start a program from; what they make lies in the app's folder. The emulator translates arm64 code,
so its times say little about a phone."""
import argparse
import glob
import hashlib
import io
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tarfile
import time
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import android_app as A   # noqa: E402
import android_emu as E   # noqa: E402

TERMUX, CLANG = "clang-android-termux", "clang-android-own"
DEV, APP, PART, LIB = "android16", "dev.openhod.b1", "dllalucard", "libharmonyrecomp_dllAlucard.so"
API = "29"
fails = []


def check(ok, what):
    print("%s  %s" % ("PASS" if ok else "FAIL", what), flush=True)
    if not ok:
        fails.append(what)
    return ok


def adb(*a, t=600, **k):
    try:
        return E.adb(DEV, *a, capture_output=True, timeout=t, **k).stdout
    except subprocess.TimeoutExpired:
        return b""


def sh(c, t=600):
    return adb("shell", c, t=t).decode("utf-8", "replace")


def app(c, t=600):
    return sh("run-as %s sh -c '%s'" % (APP, c), t)


# ---------------------------------------------------------------- the compiler
def deb_files(path):
    """{path in the package: bytes or ("link", target)} of a .deb: an ar archive with data.tar.*."""
    with open(path, "rb") as f:
        raw = f.read()
    if raw[:8] != b"!<arch>\n":
        raise SystemExit("no .deb package: " + path)
    at, out = 8, {}
    while at + 60 <= len(raw):
        name, size = raw[at:at + 16].decode().strip().rstrip("/"), int(raw[at + 48:at + 58])
        if name.startswith("data.tar"):
            with tarfile.open(fileobj=io.BytesIO(raw[at + 60:at + 60 + size])) as t:
                for m in t:
                    if m.isfile():
                        out[os.path.normpath(m.name).replace("\\", "/")] = t.extractfile(m).read()
                    elif m.issym():
                        out[os.path.normpath(m.name).replace("\\", "/")] = ("link", m.linkname)
        at += 60 + size + (size & 1)
    return out


def flat(name):
    """An app's libraries have to be called lib*.so: libz.so.1 -> libz_1.so, as long as before, so it can be written over the old one."""
    m = re.fullmatch(r"(lib.+?)\.so\.([\d.]+)", name)
    return "%s_%s.so" % m.groups() if m else name


def rename_needed(data):
    """The library with the names it asks for (and its own) changed by flat(). -> (bytes, [names it needs])"""
    data = bytearray(data)
    if data[:6] != b"\x7fELF\x02\x01":
        raise SystemExit("no 64-bit ELF file")
    phoff, phsize, phnum = struct.unpack_from("<Q", data, 32)[0], *struct.unpack_from("<HH", data, 54)
    loads, dynamic = [], None
    for i in range(phnum):
        kind, _, off, addr, _, size = struct.unpack_from("<IIQQQQ", data, phoff + i * phsize)
        if kind == 1:
            loads.append((addr, off, size))
        elif kind == 2:
            dynamic = (off, size)
    tags = [struct.unpack_from("<QQ", data, dynamic[0] + i) for i in range(0, dynamic[1], 16)]
    strings = next(v for t, v in tags if t == 5)
    strings = next(off + strings - addr for addr, off, size in loads if addr <= strings < addr + size)
    needed = []
    for tag, value in tags:
        if tag == 0:
            break
        if tag in (1, 14):   # NEEDED, SONAME
            at = strings + value
            old = bytes(data[at:data.index(b"\0", at)]).decode()
            new = flat(old)
            assert len(new) == len(old)
            data[at:at + len(old)] = new.encode()
            if tag == 1:
                needed.append(new)
        elif tag in (15, 29):   # RPATH, RUNPATH: beside itself (LD_LIBRARY_PATH isn't read where Android translates the program)
            at = strings + value
            size = data.index(b"\0", at) - at
            if size < 7:
                raise SystemExit("no room for $ORIGIN")
            data[at:at + size] = b"$ORIGIN".ljust(size, b"\0")
    return bytes(data), needed


def tools(a):
    """toolchain/clang-android-termux: {lib: lib*.so files, clang, lld}. Only what the two programs need."""
    files = {}
    for p in sorted(glob.glob(os.path.join(glob.escape(a.debs), "*.deb"))):
        files.update({k.split("/usr/", 1)[-1]: v for k, v in deb_files(p).items()})

    def real(path):
        for _ in range(9):
            v = files.get(path)
            if not isinstance(v, tuple):
                return v
            path = os.path.normpath(os.path.join(os.path.dirname(path), v[1])).replace("\\", "/")
        return None
    out = A.fresh(os.path.join(TOOLCHAIN, "clang-android-termux", "lib"))
    system = {"libc.so", "libm.so", "libdl.so", "liblog.so", "libc++_shared.so"}
    todo, done = [("bin/clang-21", "libtool_clang.so"), ("bin/lld", "libtool_lld.so")], {}
    while todo:
        source, name = todo.pop()
        data = real(source)
        if data is None:
            raise SystemExit("not in the packages: %s (for %s)" % (source, name))
        data, needed = rename_needed(data)
        with open(os.path.join(out, name), "wb") as f:
            f.write(data)
        done[name] = len(data)
        for n in needed:
            if n not in system and n not in done:
                old = next((k for k in files if k.startswith("lib/") and "/" not in k[4:] and flat(k[4:]) == n), "lib/" + n)
                done[n] = 0
                todo.append((old, n))
    for n, size in sorted(done.items()):
        print("%10d  %s" % (size, n))
    print("%.1f MB in %s" % (sum(done.values()) / 1e6, out))


# ---------------------------------------------------------------- the app
def zip_tree(z, folder, to, leave=lambda rel: False):
    for d, _, names in os.walk(folder):
        for n in names:
            rel = os.path.relpath(os.path.join(d, n), folder).replace(os.sep, "/")
            if not leave(rel):
                z.write(os.path.join(d, n), to + "/" + rel)


def built_with(tree):
    """(the SDK package the tree's arm64 build uses, our own two objects of the part), from its build.ninja: the checkout may have
    moved to another SDK since an older package was made, and objects of two SDKs don't go together."""
    folder = os.path.join(tree, "out", "build", "android-arm64-release")
    with open(os.path.join(folder, "build.ninja"), encoding="utf-8") as f:
        line = re.search(r"(?m)^build %s: (.*)$" % re.escape(LIB), f.read())[1]
    paths = [p.replace("$ ", " ").replace("$:", ":") for p in re.findall(r"(?:\$ |\S)+", line)]
    package = next(os.path.dirname(os.path.dirname(p)) for p in paths if p.endswith("/librexbase.so"))
    ours = [os.path.join(folder, p) for p in paths if p.endswith(".o") and "/generated/" not in p]
    if sorted(os.path.basename(p) for p in ours) != [PART + ".cpp.o", "rexglue_host_alloc_stub.cpp.o"]:
        raise SystemExit("the part has other objects of ours than this test knows: %s" % ours)
    return package, ours


def apk(a):
    tree = os.path.abspath(a.tree)
    package, ours = built_with(tree)
    print("SDK package: " + package)
    work = A.fresh(os.path.join(A.OUT, "b1"))
    programs = A.fresh(os.path.join(work, "programs"))
    shutil.copyfile(os.path.join(package, "bin", "rexglue"), os.path.join(programs, "libtool_rexglue.so"))
    # the SDK's own module test (tests/android_package): loads a module and runs its functions on guest memory
    lib = os.path.join(package, "lib")
    clang = os.path.join(A.llvm(), "bin", "clang++.exe")
    shared = ["-lrexkernel", "-lrexppc", "-lrexbase", "-ltlsf"]
    A.run([clang, "--target=aarch64-linux-android" + API, "-std=c++23", "-O2", "-fsigned-char", "-DREX_PHYSICAL_OFFSET_IN_CODE=1",
           "-isystem", os.path.join(package, "include"), os.path.join(os.path.abspath(a.sdk), "tests", "android_package", "main.cpp"),
           os.path.join(lib, "cmake", "rexglue", "rexglue_host_alloc_stub.cpp"), "-L" + lib] + shared +
          ["-Wl,-rpath,$ORIGIN", "-Wl,-z,max-page-size=16384", "-o", os.path.join(programs, "libtool_moduletest.so")])
    libraries = glob.glob(os.path.join(glob.escape(lib), "*.so")) + glob.glob(os.path.join(glob.escape(programs), "*.so")) + glob.glob(
        os.path.join(glob.escape(TOOLCHAIN), CLANG, "lib" if CLANG == TERMUX else "", "*.so")) + [
        os.path.join(A.llvm(), "sysroot", "usr", "lib", "aarch64-linux-android", "libc++_shared.so")]
    src = os.path.join(work, "src")
    shutil.copytree(A.SOURCES, src)
    shutil.copy(os.path.join(src, "test", "BuildTest.java"), os.path.join(src, "java", "dev", "openhod", "app"))
    path = os.path.join(src, "AndroidManifest.xml")
    with open(path, encoding="utf-8") as f:
        text = f.read()
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text.replace("    </application>", '        <activity android:name="dev.openhod.app.BuildTest" android:exported="true" />\n'
                                                   "    </application>"))
    A.SOURCES = src
    A.APPS["b1"] = (APP, "OpenHoD build test", "rexbase", "b1.apk")
    A.pack("b1", os.path.abspath(a.sdk), libraries, "0.0.1-b1")
    # what a public app would carry beside it: headers and libraries for the compiler
    sys_root = os.path.join(A.llvm(), "sysroot", "usr")
    clang_dir = glob.glob(os.path.join(glob.escape(A.llvm()), "lib", "clang", "*"))[0]
    own_headers = clang_dir if CLANG == TERMUX else os.path.join(TOOLCHAIN, CLANG, "clang")   # (they belong to the compiler's version)
    with zipfile.ZipFile(os.path.join(work, "headers.zip"), "w", zipfile.ZIP_DEFLATED) as z:
        zip_tree(z, os.path.join(sys_root, "include"), "sys/include", lambda r: re.match(r"(?!aarch64)[\w]+-linux-android", r))
        zip_tree(z, os.path.join(own_headers, "include"), "clang/include")
        zip_tree(z, os.path.join(package, "include"), "rex/include")
        for n in os.listdir(os.path.join(sys_root, "lib", "aarch64-linux-android", API)):
            if re.fullmatch(r"crt(begin|end)_so\.o|lib(c|m|dl)\.so", n):
                z.write(os.path.join(sys_root, "lib", "aarch64-linux-android", API, n), "link/" + n)
        z.write(os.path.join(clang_dir, "lib", "linux", "libclang_rt.builtins-aarch64-android.a"), "link/libbuiltins.a")
        for n in ("libatomic.a", "libunwind.a"):
            z.write(os.path.join(clang_dir, "lib", "linux", "aarch64", n), "link/" + n)
        z.write(os.path.join(lib, "librexxenos.a"), "link/librexxenos.a")
        for p in ours:   # (made on the PC, come in the app)
            z.write(p, "ours/" + os.path.basename(p))
    print("headers and link files: %.1f MB packed, %.1f MB unpacked" % (
        os.path.getsize(os.path.join(work, "headers.zip")) / 1e6,
        sum(i.file_size for i in zipfile.ZipFile(os.path.join(work, "headers.zip")).infolist()) / 1e6))


# ---------------------------------------------------------------- the run
def flags(tree):
    """The options the PC's build compiles the part with (its build.ninja), without the paths of this PC and its precompiled header."""
    with open(os.path.join(tree, "out", "build", "android-arm64-release", "build.ninja"), encoding="utf-8") as f:
        t = f.read()
    m = re.search(r"(?m)^build \S+generated/%s/harmonyrecomp_init\.cpp\.o:.*\n(?:  .*\n)*?  FLAGS = (.*)$" % PART, t)
    text = re.sub(r'"-ffile-prefix-map=[^"]*"|-Winvalid-pch.*$', "", m[1])
    return [f for f in text.split() if f != "-g"]


def job(tree, jobs):
    lib = "{lib}/"
    compiler, linker = ([lib + "libtool_clang.so"], [lib + "libtool_lld.so"]) if CLANG == TERMUX else (
        [lib + "libtool_llvm.so", "clang++"], [lib + "libtool_llvm.so", "ld.lld"])   # (one program, told apart by the first word)
    clang = compiler + ["--driver-mode=g++", "--target=aarch64-none-linux-android" + API, "-resource-dir", "{b1}/h/clang",
             "-nostdinc", "-nostdinc++", "-isystem", "{b1}/h/sys/include/c++/v1", "-isystem", "{b1}/h/clang/include",
             "-isystem", "{b1}/h/sys/include/aarch64-linux-android", "-isystem", "{b1}/h/sys/include",
             "-DREX_PHYSICAL_OFFSET_IN_CODE=1", "-I{b1}", "-I{b1}/generated/" + PART, "-isystem", "{b1}/h/rex/include"] + flags(tree)
    names = sorted(os.path.basename(p) for p in glob.glob(os.path.join(tree, "generated", PART, "*.cpp")))
    compiled = [{"name": "compile " + n, "args": clang + ["-include", "{b1}/generated/%s/harmonyrecomp_pch.h" % PART, "-c",
                                                          "{b1}/generated/%s/%s" % (PART, n), "-o", "{b1}/o/%s.o" % n]} for n in names]
    link = "{b1}/h/link/"
    rex = [lib + "librex%s.so" % n for n in ("xam", "xbdm", "app", "kernel", "ppc", "base")]
    # (-rpath: for the module test, a program of its own; the app finds its libraries without it)
    linked = {"name": "link", "args": [
        *linker, *(["-flavor", "gnu"] if CLANG == TERMUX else []), "-EL", "--fix-cortex-a53-843419", "-z", "now", "-z", "relro", "-z", "max-page-size=16384",
        "--use-android-relr-tags", "--pack-dyn-relocs=relr", "--hash-style=gnu", "--eh-frame-hdr", "-m", "aarch64linux", "-shared",
        "-o", "{b1}/o/" + LIB, link + "crtbegin_so.o", "-L" + link[:-1], "-L{lib}", "--build-id=sha1", "--no-rosegment", "--gc-sections",
        "--no-undefined", "-rpath", "{lib}", "-soname", LIB] + ["{b1}/o/%s.o" % n for n in names] + [
        "{b1}/h/ours/rexglue_host_alloc_stub.cpp.o", "{b1}/h/ours/%s.cpp.o" % PART, link + "librexxenos.a"] + rex + [
        "-latomic", "-lm", "-lc++_shared", link + "libbuiltins.a", "-l:libunwind.a", "-ldl", "-lc", link + "libbuiltins.a",
        "-l:libunwind.a", "-ldl", link + "crtend_so.o"]}
    store, load = functions(tree)
    return [[{"name": "start a program from the app's folder", "args": ["{b1}/copied_program"]}],
            [{"name": "clang --version", "args": compiler + ["--version"]}],
            [{"name": "translate", "args": [lib + "libtool_rexglue.so", "codegen", "--target", "dllAlucard", "--threads", str(jobs),
                                            "{b1}/harmonyrecomp_manifest.toml"]}],
            compiled, [linked],
            [{"name": "load it in the app", "load": "{b1}/o/" + LIB}],
            [{"name": "run it", "args": [lib + "libtool_moduletest.so", "{lib}", "{b1}/o/%s,%s,%s" % (LIB, store, load)]}]]


def functions(tree):
    """Two of the part's functions: one stores r4 in an object, the other reads the same word back."""
    text = "".join(open(p, encoding="utf-8").read() for p in glob.glob(os.path.join(tree, "generated", PART, "*recomp.*.cpp")))
    found = {"stw r4": {}, "lwz r3": {}}
    for name, body in re.findall(r"(?ms)^\w+\((sub_[0-9A-F]{8})\) \{(.*?)^\}", text):
        said = [s.strip() for s in re.findall(r"(?m)^\s*// (.*)$", body)]
        m = re.fullmatch(r"(stw r4|lwz r3),(\d+)\(r3\)", said[0]) if len(said) == 2 and said[1] == "blr" else None
        if m:
            found[m[1]].setdefault(m[2], name[4:])
    same = [n for n in found["stw r4"] if n in found["lwz r3"]]
    return found["stw r4"][same[0]], found["lwz r3"][same[0]]


def inputs(tree):
    """{path below files/b1: file} the translator reads, and the manifest with only this part in it."""
    out = {"harmonyrecomp_manifest.toml": None}
    for p in glob.glob(os.path.join(glob.escape(tree), "harmonyrecomp*.toml")):
        out[os.path.basename(p)] = p
    for n in ("default.xex", "default.xexp", "data/player_dll/dllAlucard.dll", "data/player_dll/dllAlucard.dllp"):
        out["assets/" + n] = os.path.join(tree, "assets", n)
    with open(os.path.join(tree, "harmonyrecomp_manifest.toml"), encoding="utf-8") as f:
        head, *parts = f.read().split("[[modules]]")
    return out, head + "".join("[[modules]]" + p for p in parts if "/%s.dll" % PART in p)


def run(a):
    tree, work = os.path.abspath(a.tree), os.path.join(A.OUT, "b1")
    out = os.path.join(work, "run")
    os.makedirs(out, exist_ok=True)
    files, manifest = inputs(tree)
    data = {n: open(p, "rb").read() for n, p in files.items() if p}
    data["harmonyrecomp_manifest.toml"] = manifest.encode()
    data["job.json"] = json.dumps(job(tree, a.jobs)).encode()
    data["copied_program"] = open(os.path.join(work, "programs", "libtool_moduletest.so"), "rb").read()
    if a.dry:
        print(json.dumps(job(tree, a.jobs), indent=1)[:6000])
        print({n: len(d) for n, d in data.items()})
        return
    if E.booted(DEV):
        raise SystemExit(DEV + " is running already: not started here, nothing done")
    try:
        E.start(DEV)
        time.sleep(8)
        sh("svc power stayon true; input keyevent WAKEUP; wm dismiss-keyguard; logcat -G 8M; logcat -c; logcat -b crash -c")
        if not check(b"Success" in adb("install", "-r", os.path.join(work, "b1.apk")), "the app is installed"):
            return
        b = io.BytesIO()
        with tarfile.open(fileobj=b, mode="w") as t:
            for n, d in data.items():
                m = tarfile.TarInfo("files/b1/" + n)
                m.size, m.mode = len(d), 0o700 if n == "copied_program" else 0o600
                t.addfile(m, io.BytesIO(d))
        app("rm -rf files/b1; mkdir -p files/b1/o files/b1/h")
        adb("exec-in", "run-as %s tar xf -" % APP, input=b.getvalue())
        with open(os.path.join(work, "headers.zip"), "rb") as f:
            adb("exec-in", "run-as %s sh -c 'cat > files/b1/h.zip'" % APP, input=f.read())
        size = os.path.getsize(os.path.join(work, "headers.zip"))
        for _ in range(60):   # (adb can end before the other side has written everything)
            if app("stat -c %s files/b1/h.zip").strip() == str(size):
                break
            time.sleep(0.5)
        app("cd files/b1 && unzip -q -d h h.zip && rm h.zip")
        if not check("link" in app("ls files/b1/h"), "the compiler's headers are unpacked"):
            return
        sh("am start -n %s/dev.openhod.app.BuildTest --ei jobs %d" % (APP, a.jobs))
        end = time.time() + a.minutes * 60
        while time.time() < end and "end" not in sh("logcat -d -v raw -s b1:* | grep -x end"):
            time.sleep(3)
        lines = app("cat files/b1/result.jsonl")
        with open(os.path.join(out, "result.jsonl"), "w", encoding="utf-8") as f:
            f.write(lines)
        said = {}
        for line in lines.splitlines():
            if line.startswith("{"):
                one = json.loads(line)
                said[one["name"]] = one
        judge(said, tree, out)
    finally:
        for name, command in (("logcat.txt", "logcat -d -v threadtime"), ("crash.txt", "logcat -d -b crash")):
            with open(os.path.join(out, name), "w", encoding="utf-8") as f:
                f.write(sh(command, 60))
        if not a.keep:
            adb("uninstall", APP, t=60)
        E.adb(DEV, "emu", "kill", capture_output=True)
    print("%d failed" % len(fails) if fails else "all passed")


def judge(said, tree, out):
    first = said.get("start a program from the app's folder", {})
    check(first.get("exit") == "none" and "ermission denied" in first.get("text", ""),
          "Android's rule is on: a program copied into the app's folder is refused (%s)" % first.get("text", "")[-60:])
    order = [n for n in said if n not in (first.get("name"), "end")]
    for n in order:
        one = said[n]
        good = one.get("exit") == "0"
        check(good, "%s: %.1f s, %d MB memory" % (n, int(one["ms"]) / 1000, int(one.get("peak_kb", 0)) / 1000))
        if not good:
            print("      " + one.get("text", "")[-1500:].replace("\n", "\n      "))
    check(len(said) > 5 and "end" in said, "all steps ran (%d)" % len(said))
    mine = dict(reversed(line.split(None, 1)) for line in app(
        "cd files/b1/generated/%s && sha256sum *" % PART).splitlines() if re.match(r"[0-9a-f]{64} ", line))
    differ, folder = [], os.path.join(tree, "generated", PART)
    for n in os.listdir(folder):
        if n.endswith((".cpp", ".h")):
            with open(os.path.join(folder, n), "rb") as f:
                if hashlib.sha256(f.read()).hexdigest() != mine.get(n):
                    differ.append(n)
    check(mine and not differ, "the translated files are the same as the PC's %s" % (differ or "(%d files)" % len(mine)))
    if "run it" in said:
        text = said["run it"].get("text", "")
        print("      " + text.strip().replace("\n", "\n      "))
        check("recompiled functions of the module store and load" in text and "FAILED" not in text and "all passed" in text,
              "the part made on the device runs: its functions work on the game's memory")
    data = adb("exec-out", "run-as %s cat files/b1/o/%s" % (APP, LIB))
    with open(os.path.join(out, LIB), "wb") as f:
        f.write(data)
    print("      made: %s, %d bytes; generated files %s KB, objects %s KB, headers %s KB" % (
        LIB, len(data), *(app("du -sk files/b1/" + d).split("\t")[0].strip() for d in ("generated", "o", "h"))))


def main():
    global TOOLCHAIN, CLANG
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--toolchain", default=os.path.join(A.ROOT, "toolchain"), help="when this checkout has none (a worktree)")
    p.add_argument("--clang", default=CLANG, choices=(CLANG, TERMUX), help="folder in the toolchain: our own build (build_phone_clang.sh) or Termux's")
    p.add_argument("--work", help="folder for the app made here (default: android_app.py's)")
    sub = p.add_subparsers(dest="op", required=True)
    q = sub.add_parser("tools")
    q.add_argument("debs")
    q = sub.add_parser("apk")
    for n in ("--tree", "--sdk"):
        q.add_argument(n, required=True)
    q = sub.add_parser("run")
    q.add_argument("--tree", required=True)
    q.add_argument("--jobs", type=int, default=4)
    q.add_argument("--minutes", type=int, default=20)
    q.add_argument("--keep", action="store_true", help="leave the app on the emulator")
    q.add_argument("--dry", action="store_true", help="only show what would be asked")
    a = p.parse_args()
    TOOLCHAIN = t = os.path.abspath(a.toolchain)
    CLANG = a.clang
    E.SDK, E.AVD, E.HOME = (os.path.join(t, n) for n in ("android-sdk", "android-avd", "android-home"))
    E.EMU = os.path.join(E.SDK, "emulator", "emulator.exe")
    E.ADB = os.path.join(E.SDK, "platform-tools", "adb.exe")
    A.KEY = os.path.join(t, "android-keys", "debug.keystore")
    A.fe.ndk_dir = lambda: os.path.join(t, "android-ndk-r30")
    if a.work:
        A.OUT = os.path.abspath(a.work)
    {"tools": tools, "apk": apk, "run": run}[a.op](a)
    return bool(fails)


if __name__ == "__main__":
    sys.exit(main())
