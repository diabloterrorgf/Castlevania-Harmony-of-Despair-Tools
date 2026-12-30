"""What a device compiles again after an update of the app (phone_objects.py, modloader/phone_code.py), with a small made-up game: a
stand-in for the translator and the linker, and the real Clang of tools' toolchain folder. No game files, a few seconds.

  py -3 -I tools/recompfork/test_phone_objects.py [--toolchain DIR]"""
import argparse
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE), os.path.join(os.path.dirname(HERE), "modloader")]
import phone_code as P   # noqa: E402
import phone_objects as O   # noqa: E402

FAILS = []
STAND_IN = r'''
import json, os, sys
if sys.argv[1] == "codegen":            # every module: a byte of its DLL, two files of functions, their headers
    with open("translated.txt", "a") as f: f.write("x")
    import re
    extra = open("extra.txt").read().split() if os.path.exists("extra.txt") else []
    text, modules = open("manifest.toml").read(), []
    for one in re.findall(r'(?m)^file = "(.*)"\nfolder = "(.*)"$', text):
        file, folder = one
        top = os.path.join("generated", folder)
        os.makedirs(top, exist_ok=True)
        number = open(file, "rb").read()[0]
        kept = os.path.join(top, "codegen.partition.json")
        where = json.load(open(kept)) if os.path.exists(kept) else {}
        names = ["f%d" % i for i in range(4)] + extra
        for i, n in enumerate(sorted(names)):
            where.setdefault(n, i % 2)
        json.dump(where, open(kept, "w"))
        def put(n, t): open(os.path.join(top, n), "w", newline="\n").write(t)
        put("harmonyrecomp_pch.h", "#pragma once\n#define BASE %d\n#include <all.h>\n" % number)
        put("harmonyrecomp_init.cpp", "#include <init.h>\nint %s_init() { return INIT; }\n" % folder)
        for i in range(2):
            mine = [n for n in sorted(names) if where[n] == i]
            put("harmonyrecomp_funcs.%d.h" % i, "#pragma once\n" + "".join("int %s_%s(int);\n" % (folder, n) for n in mine))
            put("harmonyrecomp_recomp.%d.cpp" % i, '#include "harmonyrecomp_funcs.%d.h"\n' % i + "".join(
                "int %s_%s(int a) { return a * %s + BASE; }\n" % (folder, n, "USED" if i else "3") for n in mine))
        if folder != "default":
            modules.append(folder)
    open("generated/default/module_registry.cpp", "w", newline="\n").write("#include <rex/kernel/module.h>\n" + "".join(
        'void RegisterRecompiledModule(const char*, const char*, const char*);\nvoid r_%s() { RegisterRecompiledModule("%s", "%s", "%s"); }\n'
        % (m, m, m, m) for m in modules))
else:                                   # the linker: the names and the bytes of what it gets
    args = [a.strip('"') for a in open(sys.argv[1][1:]).read().split("\n")]
    out = args[args.index("-o") + 1]
    open(out, "wb").write(b"".join(open(a, "rb").read() for a in args[:-2] if a.endswith(".o")))
'''
HEADERS = {"all.h": "#pragma once\n#include <plain.h>\n#define USED 5\n", "plain.h": "inline int unused(int a) { return a; }\n",
           "init.h": "#pragma once\n#if __has_include(<extra.h>)\n#define INIT 2\n#else\n#define INIT 1\n#endif\n",
           "rex/kernel/module.h": "#pragma once\nnamespace rex::kernel { struct IModuleRegistry {}; }\n", "version.h": "#define STAMP 1\n",
           "dlfcn.h": "struct Dl_info { const char* dli_fname; };\nextern \"C\" int dladdr(const void*, Dl_info*);\n",
           "string": "namespace std { struct string { string(const char*); string(const string&); string substr(int, int) const; int rfind(char) const;"
                     " const char* c_str() const; }; string operator+(const string&, const char*); }\n"}


def check(ok, what):
    print("%s  %s" % ("ok  " if ok else "FAIL", what), flush=True)
    if not ok:
        FAILS.append(what)


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data if isinstance(data, bytes) else data.encode())


def gone(world):
    """The device as before the first build. (The finished libraries can't be written to, and Windows deletes no such file.)"""
    for d, _, names in os.walk(os.path.join(world.app, "code")):
        for n in names:
            os.chmod(os.path.join(d, n), 0o600)
    shutil.rmtree(os.path.join(world.app, "code"), ignore_errors=True)


class World:
    def __init__(self, top, clang):
        self.top, self.tree, self.app, self.count = top, os.path.join(top, "tree"), os.path.join(top, "app"), 0
        write(os.path.join(top, "stand_in.py"), STAND_IN)
        stand_in = [sys.executable, "-I", os.path.join(top, "stand_in.py")]
        self.programs = {"rexglue": stand_in, "ld": stand_in, "clang": [clang]}
        for folder in (os.path.join(self.tree, "assets"), os.path.join(self.app, "assets")):
            for n, byte in (("default.xex", b"\1"), ("default.xexp", b"p"), ("a.dll", b"\2")):
                write(os.path.join(folder, n), byte)
        write(os.path.join(self.tree, "assets", "dlc", "b.dll"), b"\3")

    def kit(self, before=None, headers=(), flags=(), extra="", clang=b"clang -cc1 version 22.1.8 ", old=False):
        """A kit like phone_kit.py's; -> (its folder, files compiled again)."""
        self.count += 1
        kit = os.path.join(self.top, "kit%d" % self.count)
        for n, text in dict(HEADERS, **dict(headers)).items():
            write(os.path.join(kit, "headers", n), text)
        write(os.path.join(kit, "config", "extra.txt"), extra)
        write(os.path.join(kit, "programs", "libtool_llvm.so"), clang)

        def part(file, folder, dlc):
            return {"library": "lib%s.so" % folder, "folder": folder, "ours": [], "link": [], "file": file, "dlc": dlc, "path": os.path.basename(file),
                    "manifest": 'file = "%s"\nfolder = "%s"\n' % (file, folder)}
        recipe = {"space": 1 << 20, "manifest": 'file = "assets/default.xex"\nfolder = "default"\n', "main": part("", "default", None),
                  "modules": [part("assets/a.dll", "a", None), part("assets/dlc/b.dll", "b", 4)], "link": ["{objects}"], "module_flags": ["-DDLL=1"],
                  "compile": ["--target=aarch64-none-linux-android29", "-nostdinc", "-nostdinc++", "-isystem", "{kit}/headers", "-O2", "-g0", *flags],
                  "compiler": P._digest("all", *(h for pair in sorted(dict(headers).items()) for h in pair), *flags, clang), "stamp": "stamp%d" % self.count}
        write(os.path.join(kit, "recipe.json"), json.dumps(recipe))
        if old:   # (as an app from before phone_objects.py)
            with tempfile.TemporaryDirectory() as t:
                code = O.Tree(t, kit, self.programs, self.tree, 4)
                O._partition(kit, O.translate(code))
                seen = O.look(code, code.folders(code.modules()))
                O.old_keys(code, code.folders(code.modules()), seen)
            write(os.path.join(kit, O.SEEN), json.dumps(seen))
            return kit, None
        kept, whole = O.add(kit, self.tree, self.programs, 4, before)
        return kit, whole - kept

    def run(self, kit, app=None):
        """The device: -> (files compiled, translations, {library: bytes}, what the page said)."""
        app, made, said = app or self.app, [0], []
        code = P.Code(app, kit, "", self.programs, lambda d, w, what: said.append(what), jobs=4)
        compile_, translate, translated = code.command, code._translate, [0]

        def counted(*args):
            made[0] += 1
            return compile_(*args)

        def once(modules):
            translated[0] += 1
            return translate(modules)
        code.command, code._translate = counted, once
        self.missing = code.missing()
        code.run()
        lib = os.path.join(code.top, code.done()["folder"])
        return made[0], translated[0], {n: P._read(os.path.join(lib, n)) for n in os.listdir(lib)}, said

    def clean(self, kit):
        """What a device that never had the app makes."""
        with tempfile.TemporaryDirectory() as t:
            app = os.path.join(t, "app")
            shutil.copytree(self.app, app, ignore=lambda d, names: ["code"] if d == self.app else [])
            return self.run(kit, app)


def headers(w, kit, libs):
    """When the headers can't be read once, each file reads them itself, with the same libraries."""
    def way(what, path, text, want):
        was = P._read(path) if os.path.exists(path) else None
        write(path, text)
        gone(w)
        out = w.run(kit)[2]
        with open(os.path.join(w.app, "code", "report.txt"), encoding="utf-8") as f:
            said = f.read()
        check(out == libs and want in said, what)
        write(path, was) if was is not None else os.remove(path)
    way("a header of the SDK's that asks for a part's own value: each file reads it itself", os.path.join(kit, "headers", "rex", "asks.h"),
        "#if BASE > 1\n#endif\n", "itself")
    way("a word that only begins like it doesn't matter", os.path.join(kit, "headers", "rex", "asks.h"), "// BASEMENT\n", "headers: ")
    recipe = json.loads(P._read(os.path.join(kit, "recipe.json")))
    clang = w.programs["clang"]
    broken = os.path.join(w.top, "broken.py")
    write(broken, "import subprocess, sys\nsys.exit(1 if 'c++-header' in sys.argv else subprocess.run(sys.argv[1:]).returncode)\n")
    w.programs["clang"] = [sys.executable, "-I", broken] + clang
    way("a compiler that can't do it: each file reads them itself", os.path.join(kit, "recipe.json"), json.dumps(recipe), "itself")
    write(broken, "import subprocess, sys\nsys.exit(1 if '-include-pch' in sys.argv else subprocess.run(sys.argv[1:]).returncode)\n")
    way("a compiler that can't use what it made: every file once more without it", os.path.join(kit, "recipe.json"), json.dumps(recipe), "again without")
    w.programs["clang"] = clang
    gone(w)


def timing():
    left = P.Left(1000)
    left.add(60, 100)
    check(left.text() == "", "nothing is said of the time left in the first two minutes")
    left.add(180, 100)
    check(left.text() == ", about 27 minutes left".replace("27", "25"), "900 of 1000 left after 180 s for 100: %r" % left.text())
    for n in range(1, 11):   # (slower from here on: 10 a minute)
        left.add(180 + 60 * n, 100 + 10 * n)
    check(left.text() == ", about 80 minutes left", "a device that got slower: %r" % left.text())
    left.add(800, 995)
    check(left.text() == ", about a minute left", "the end: %r" % left.text())
    left.add(810, 1000)
    check(left.text() == "", "and nothing when it is done")
    with tempfile.TemporaryDirectory() as t:
        d = P.Device(t)
        d.look(0.0)
        check(d.text() == "", "an app that says nothing of the device: nothing in the report")
        for at, heat, battery, seen in ((10.0, 0, 8, True), (20.0, 3, 7, False), (30.0, 2, 6, False)):
            write(os.path.join(t, P.Device.FILE), json.dumps({"heat": heat, "battery": battery, "charging": False, "saving": True, "seen": seen}))
            d.look(at)
        write(os.path.join(t, P.Device.FILE), "{broken")
        d.look(40.0)
        check(d.text() == "; heat 3 at most; battery 8 % to 6 %, charger out; power saving on; 20 s out of view", "the device in the report: %r" % d.text())
    gb = 1 << 30
    got = [P.jobs_for(m, c) for m, c in ((None, 8), (4982 << 20, 8), (12 * gb, 8), (12 * gb, 4), (2 * gb, 8), (gb // 2, 8), (12 * gb, 1), (30 * gb, 32))]
    check(got == [4, 7, 7, 3, 2, 1, 1, 8], "compilers side by side: %s" % got)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--toolchain", default=os.path.join(os.path.dirname(os.path.dirname(HERE)), "toolchain"))
    clang = O.pc_programs("", os.path.abspath(p.parse_args().toolchain))["clang"][0]
    if not os.path.isfile(clang):
        print("SKIPPED: no %s" % clang)
        return 0
    with tempfile.TemporaryDirectory(prefix="phone_objects_test_") as top:
        w = World(top, clang)
        first, again = w.kit()
        check(again == 10, "without a kit before, everything is new (%s)" % again)
        made, translated, libs, said = w.run(first)
        check((made, translated, len(libs)) == (7, 1, 2) and "Compiling the game's program" in said, "a new device makes all its 7 files (%d)" % made)
        check(w.missing is None, "that is no update")
        with open(os.path.join(w.app, "code", "report.txt"), encoding="utf-8") as f:
            check("Reading the program's headers: " in f.read(), "the headers are read once")
        headers(w, first, libs)
        timing()

        def update(what, want, translations, before=first, **change):
            """The app before and then the changed one on one device: as many files as wanted, and the same libraries as on a new device."""
            gone(w)
            w.run(before)
            kit, _ = w.kit(before, **change)
            made, translated, libs, said = w.run(kit)
            missing = w.missing
            ok = made == want and translated == translations and libs == w.clean(kit)[2]
            check(ok, "%s: %d of 7 compiled (%d wanted), translated %d times, the libraries as from a clean build" % (what, made, want, translated))
            check(missing == (want, 7), "  the page knows it before: %s" % (missing,))
            if want:
                check(any(s == "Updating the game's program: %d of 7 parts" % want for s in said), "  and says it")
            return kit
        update("nothing changed", 0, 0)
        update("a header nobody includes (a version stamp)", 0, 0, headers={"version.h": "#define STAMP 2\n"})
        second = update("a new function in a header all files include", 0, 0, headers={"plain.h": HEADERS["plain.h"] + "// said\nstruct New { int a; };\n"})
        update("and the update after that", 0, 0, second, headers={"plain.h": HEADERS["plain.h"] + "struct Other { int b; };\n"})
        update("a macro two files use", 2, 1, headers={"all.h": HEADERS["all.h"].replace("5", "7")})
        update("a header that is new and changes another", 2, 1, headers={"extra.h": ""})
        update("a header only the list of the parts uses, no change in it", 0, 0, headers={
            "rex/kernel/module.h": HEADERS["rex/kernel/module.h"] + "struct More {};\n"})
        update("an option", 7, 1, flags=["-O1"])
        update("a define on the command line", 7, 1, flags=["-DUSED_NOWHERE"])
        update("another compiler", 7, 1, clang=b"clang -cc1 version 22.1.8 newer")
        update("a new function in the translation moves no other", 2, 1, extra="e0")

        for half, commit in (("win-amd64", "a1\n"), ("android-arm64", "b2\n")):
            write(os.path.join(top, "sdk", half, "hodfork-sdk-commit.txt"), commit)
        try:
            O.same_translator(os.path.join(top, "sdk"))
            check(False, "an SDK package with halves of two commits is refused")
        except SystemExit as e:
            check("a1" in str(e) and "b2" in str(e), "an SDK package with halves of two commits is refused")
        write(os.path.join(top, "sdk", "android-arm64", "hodfork-sdk-commit.txt"), "a1\n")
        O.same_translator(os.path.join(top, "sdk"))

        # files the PC didn't see
        gone(w)
        w.run(first)
        write(os.path.join(w.app, "assets", "a.dll"), b"\x09")
        check(P.Code(w.app, first, "", w.programs).plan() is None, "another edition of a DLL: the recipe isn't used for it")
        made, translated, libs, _ = w.run(first)
        check((made, translated) == (3, 1) and libs == w.clean(first)[2], "its 3 files are compiled, the others stay (%d)" % made)
        made, _, libs, _ = w.run(second)
        check(made == 3 and libs == w.clean(second)[2], "and after every change in the kit again (%d)" % made)
        write(os.path.join(w.app, "assets", "a.dll"), b"\2")

        # new DLC
        gone(w)
        w.run(first)
        dlc = os.path.join(w.app, P.CONTENT, "X")
        write(os.path.join(dlc, "000info", "package04.dat"), b"")
        write(os.path.join(dlc, "b.dll"), b"\3")
        made, _, libs, _ = w.run(first)
        check(made == 4 and len(libs) == 3 and libs == w.clean(first)[2], "new DLC: its 3 files and the list of the parts (%d)" % made)
        made, translated, libs, _ = w.run(second)
        check((made, translated) == (0, 0) and libs == w.clean(second)[2], "with the DLC the update keeps everything too")
        shutil.rmtree(os.path.join(w.app, P.CONTENT))

        # a lost object, and an app from before this
        objects = os.path.join(w.app, "code", "objects")
        os.remove(os.path.join(objects, sorted(os.listdir(objects))[0]))
        made, _, libs, _ = w.run(w.kit(second)[0])
        check(made in (1, 2) and libs == w.clean(second)[2], "an object that is gone is made again (%d)" % made)
        gone(w)
        old, _ = w.kit(old=True)
        w.run(old)
        with open(os.path.join(old, O.SEEN), encoding="utf-8") as f:
            seen = json.load(f)["files"]
        with open(os.path.join(old, "recipe.json"), encoding="utf-8") as f:
            compiler = json.load(f)["compiler"]
        for folder in ("default", "a"):   # (its builder named them so)
            for n, entry in seen[folder].items():
                if n != P.REGISTRY:   # (another text there: no DLC on this device)
                    os.rename(os.path.join(objects, P._digest(compiler, entry["what"]) + ".o"), os.path.join(objects, entry["key"] + ".o"))
        new, again = w.kit(old, headers={"plain.h": HEADERS["plain.h"] + "struct New { int a; };\n"})
        made, _, libs, _ = w.run(new)
        check(again == 0 and made == 1 and libs == w.clean(new)[2], "an app from before this: only the list of the parts is compiled again (%d)" % made)
    print("%d FAILED" % len(FAILS) if FAILS else "all passed")
    return bool(FAILS)


if __name__ == "__main__":
    sys.exit(main())
