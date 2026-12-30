"""Run the fork's offline test suites on Linux (docs/research/LINUX_BUILD.md). Normal priority.

usage: python3 -I tools/recompfork/run_tests_linux.py [--tree FORK_CHECKOUT] [--suite hod|online|app ...] [--only TEXT ...]
                                                      [--jobs N] [--sdk DIR] [--log FILE]

The list of tests is the one Windows uses: each suite's run_tests.cmd is read and its commands are carried over (clang-cl's
options to clang's, .lib to the Linux libraries, .exe to a program of the same name), so a new test there runs here too.
The tests of what only Linux has are in the fork's src/tests/linux_tests.txt.
Unlike there, a failure doesn't stop the run: at the end every test that didn't build or didn't pass is named.
  --tree   default recomps/hodfork/HarmonyRecomp-sdk       --suite  default all three (src/hod, src/online, src)
  --only   only tests whose name holds TEXT                --jobs   compilers at a time (default 4)
  --sdk    default recomps/hodfork/sdk-gfx/linux-amd64     --log    default <tree>/out/linux-tests.log
Exit code: 0 when everything passed.
"""
import argparse
import concurrent.futures as cf
import glob
import os
import re
import shlex
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fork_env as fe  # noqa: E402

SUITES = {"hod": ("src/hod/tests", "hodtests"), "online": ("src/online/tests", "onlinetests"), "app": ("src/tests", "apptests")}
LIBS = {"GameNetworkingSockets_s": ["-lGameNetworkingSockets_s"], "protobuf": ["-lprotobuf", "-lcrypto"]}   # (the others: rex*)
SYSTEM_LIBS = {"ws2_32", "iphlpapi", "bcrypt", "winmm", "crypt32", "shell32", "user32", "advapi32", "winhttp"}
# Tests of Windows itself: named as skipped, with the reason.
WINDOWS_ONLY = {"test_f3": "the module list with Windows library names", "test_f3_vfs": "loads rexfilesystem.dll itself",
                "test_crash_log": "Windows' crash report (test_crash_log_linux: this one's)", "test_texpool": "catches a fault with __try",
                "test_save_readonly": "loads rexfilesystem.dll itself (and only Windows refuses to rename over a read-only file)",
                "test_discord": "Discord is Windows only so far", "test_discord_game": "Discord is Windows only so far"}
WINDOWS_SCRIPTS = {"test_run_parts.py": "the Windows runner's own test",
                   "port_fuzz.py": "builds with clang-cl (the ports against the game's code: the same on every system)"}
CXX_FLAGS = ["-std=c++2c", "-O2", "-march=x86-64-v2", "-w", "-fPIC", "-ferror-limit=5"]


def lines(path):
    """The commands of a .cmd file, continued lines joined."""
    text = open(path, encoding="utf-8", errors="replace").read().replace("\r\n", "\n")
    return re.sub(r"\^\n\s*", " ", text).split("\n")


def body(todo, n):
    """The lines inside the block that line n opens, their own blocks' lines too."""
    out, depth = [], 1
    for line in todo[n + 1:]:
        s = line.strip()
        depth += s.endswith("(") - s.startswith(")")
        if depth <= 0:
            break
        out.append(s)
    return out


def words(s):
    """cmd's words: quotes join, a backslash is a plain character."""
    lex = shlex.shlex(s, posix=True)
    lex.whitespace_split, lex.escape, lex.commenters, lex.quotes = True, "", "", '"'
    return list(lex)


def slash(p):
    p = p.replace("\\", "/")
    return re.sub(r"(?<!:)/{2,}", "/", p)


class Suite:
    def __init__(self, a, name, pool, log):
        folder, out = SUITES[name]
        self.a, self.name, self.pool, self.log = a, name, pool, log
        self.file = os.path.join(a.tree, folder, "run_tests.cmd")
        self.out = os.path.join(a.tree, "out", "linux", out)
        os.makedirs(self.out, exist_ok=True)
        gns = os.path.join(fe.FORK, "gns-out", "linux-x64")
        self.v = {"HERE": os.path.join(a.tree, folder) + "/", "REPO": a.tree + "/", "SDK": a.sdk, "OUT": self.out, "GNS_OUT": gns,
                  "CXX": "CXX", "LLVM_BIN": "LLVM_BIN", "CL_FLAGS": ""}
        flags = [x for line in lines(self.file) if line.startswith(("set CXX=", "set CL_FLAGS=")) for x in words(line.split("=", 1)[1])]
        self.defines = ["-D" + f[2:] for f in flags if f.startswith("/D")] or ["-DREX_PHYSICAL_OFFSET_IN_CODE=0"]
        self.built, self.results = {}, []

    def expand(self, s):
        for _ in range(3):
            s = re.sub(r"%(\w+)%", lambda m: self.v.get(m.group(1), ""), s)
        return s

    def report(self, what, state, text=""):
        with self.log[1]:
            self.log[0].write("==== %s %s: %s\n%s\n" % (self.name, what, state, text))
            self.log[0].flush()
            if state != "ok":
                print("%-7s %s/%s  %s" % (state, self.name, what, first_line(text)), flush=True)
        self.results.append((what, state))
        return state == "ok"

    def run(self, argv, what, timeout=600, quiet=False):
        try:
            r = subprocess.run(argv, cwd=self.a.tree, capture_output=True, text=True, errors="replace", timeout=timeout,
                               stdin=subprocess.DEVNULL)
            code, text = r.returncode, r.stdout + r.stderr
        except subprocess.TimeoutExpired:
            code, text = "timeout", "no end after %d s" % timeout
        except OSError as e:
            code, text = "start", str(e)
        if quiet and code == 0:
            return True
        return self.report(what, "ok" if code == 0 else "FAIL", "" if code == 0 else "exit %s\n%s" % (code, text[-6000:]))

    def compile(self, args):
        src, opts, link, out, only = [], [], [], None, False
        i = 0
        while i < len(args):
            w = args[i]
            if w == "/I":
                i += 1
                opts += ["-I" + slash(args[i])]
            elif w.startswith("/I"):
                opts += ["-I" + slash(w[2:])]
            elif w.startswith(("/D", "/U")):
                opts += ["-" + w[1:]]
            elif w.startswith("/Fe"):
                out = slash(w[3:])[:-4]
            elif w.startswith("/Fo"):
                obj = slash(w[3:])
            elif w == "/c":
                only = True
            elif w.lower().endswith(".lib"):
                n = os.path.basename(slash(w))[:-4]
                link += [] if n in SYSTEM_LIBS else LIBS.get(n, ["-l" + n])
            elif w.startswith("-"):
                opts.append(w)
            elif not w.startswith("/") or os.path.exists(slash(w)) or "*" in w:
                p = slash(w).replace("/*.obj", "/*.o")
                src += sorted(glob.glob(p)) if "*" in p else [os.path.normpath(p)]
            i += 1
        src = list(dict.fromkeys(src))   # (link.exe takes a source named twice)
        base = CXX_FLAGS + self.defines + opts + ["-I" + os.path.join(self.a.sdk, "include"), "-I" + self.v["HERE"] + "..",
                                                  "-I" + os.path.join(self.a.tree, "src"),
                                                  "-idirafter", os.path.join(self.a.tree, "src", "hod", "platform", "compat"),
                                                  "-idirafter", os.path.join(self.a.tree, "src", "hod", "tests", "posix")]
        if only:   # (Lua and wasm3: C, before what links them)
            os.makedirs(obj, exist_ok=True)
            cflags = [f for f in base if not f.startswith("-std=")] + ["-std=gnu17"]
            jobs = [["clang", *cflags, "-c", s, "-o", os.path.join(obj, os.path.basename(s)[:-2] + ".o")] for s in src]
            bad = [r for r in self.pool.map(lambda c: subprocess.run(c, capture_output=True, text=True), jobs) if r.returncode]
            return self.report("C files of " + os.path.basename(obj.rstrip("/")), "BUILD" if bad else "ok", bad[0].stderr if bad else "")
        name = os.path.basename(out)
        if not self.wanted(name):
            return None
        if name in WINDOWS_ONLY:
            print("skipped %s/%s  %s" % (self.name, name, WINDOWS_ONLY[name]), flush=True)
            return None
        if link:
            link = ["-L" + os.path.join(self.a.sdk, "lib"), "-L" + os.path.join(self.v["GNS_OUT"], "lib"),
                    "-Wl,-rpath," + os.path.join(self.a.sdk, "lib")] + link
        cmd = ["clang++", *base, *src, "-fuse-ld=lld", "-o", out, *link, "-ldl", "-lpthread"]

        def job():
            r = subprocess.run(cmd, capture_output=True, text=True, errors="replace", cwd=self.a.tree)
            if r.returncode:   # (once more with the Windows calls and compiler rules that only tests use)
                help_ = ["-include", os.path.join(self.a.tree, "src", "hod", "tests", "posix", "winhelp.h"), "-fms-extensions"]
                r = subprocess.run(cmd[:1] + help_ + cmd[1:], capture_output=True, text=True, errors="replace", cwd=self.a.tree)
            return True if r.returncode == 0 else self.report(name, "BUILD", r.stderr[:6000] + "\n" + " ".join(cmd))
        self.built[name] = self.pool.submit(job)

    def wanted(self, name):
        return not self.a.only or any(t in name for t in self.a.only)

    def command(self, line):
        """One command (its " || exit /b 1" cut off)."""
        s = re.sub(r"\s*\|\|\s*exit /b \d+\s*$", "", self.expand(line.strip()))
        w = words(s)
        if not w:
            return
        if w[0] == "CXX" or w[0].startswith("LLVM_BIN"):
            self.compile(w[1:])
        elif w[0] == "python":
            name = os.path.basename(slash(w[1]))
            if name in WINDOWS_SCRIPTS:
                print("skipped %s/%s  %s" % (self.name, name, WINDOWS_SCRIPTS[name]), flush=True)
                return
            gen = any(self.out in slash(x) for x in w[2:])   # (writes a file that a later test includes: always run)
            if gen or self.wanted(name):
                if name.startswith("test_"):   # (it reads what the programs before it wrote)
                    for f in list(self.built.values()):
                        f.result()
                args = [slash(x) if re.search(r"[\\/]", x) else x for x in w[1:]]
                self.run([sys.executable, *args], " ".join([name] + [os.path.basename(x) for x in args[1:]])[:70], quiet=False)
        elif slash(w[0]).startswith(self.out) and w[0].endswith(".exe"):
            exe = slash(w[0])[:-4]
            name = os.path.basename(exe)
            if name in self.built:
                self.built[name] = self.pool.submit(self.after, self.built[name], [exe] + [slash(x) for x in w[1:]], name)

    def after(self, build, argv, name):
        return build.result() and self.run(argv, name)

    def go(self):
        gen = os.path.isfile(os.path.join(self.a.tree, "generated", "default", "harmonyrecomp_init.cpp"))
        take = [True]   # (the blocks the next line is in)
        todo = lines(self.file)
        if ":serial" in (x.strip() for x in todo):   # (before it: the Windows runner that starts the parts side by side)
            todo = todo[[x.strip() for x in todo].index(":serial") + 1:]
        for n, line in enumerate(todo):
            s = line.strip()
            if s.startswith(")"):
                last = take.pop()
                if "else (" in s:
                    take.append(not last)
                continue
            if all(take) and s.startswith("for %%F in (") and s.endswith("("):   # (functions cut out of headers into one .inc)
                self.cut_functions(re.search(r"\((.*?)\)", s).group(1).split(), body(todo, n))
                take.append(False)
                continue
            m = re.match(r"if (.+?) \($", s)
            if m:
                c = m.group(1)
                take.append(all(take) and ("GENTREE" in c or "harmonyrecomp_init" in c) and gen)
                continue
            if s.endswith("do ("):
                take.append(False)
                continue
            if not all(take):
                continue
            m = re.match(r'if defined \w+ \(.*\) else \((.*)\)$', s)
            if m:
                s = m.group(1)
            m = re.match(r'if exist "([^"]+)" (set .*)', s)
            if m:
                if not os.path.exists(slash(self.expand(m.group(1)))):
                    continue
                s = m.group(2)
            m = re.match(r'set /p (\w+)=<"(.*)"', s)
            if m:
                self.v[m.group(1)] = open(slash(self.expand(m.group(2))), encoding="utf-8").readline().strip()
                continue
            m = re.match(r"set (\w+)=(.*)", s)
            if m:
                if m.group(1) not in ("HERE", "REPO", "SDK", "OUT", "CXX", "CL_FLAGS", "VS", "LLVM_BIN", "GNS_OUT"):
                    self.v[m.group(1)] = self.expand(m.group(2))
                continue
            if s.startswith(("%CXX%", "python ", '"%OUT%', '"%LLVM_BIN%')):
                self.command(s)
        self.linux_tests()
        for f in list(self.built.values()):
            f.result()

    def cut_functions(self, parts, block):
        """A "for %%F in (function or header:function ...) do (" block: extract_fn.py for each, all into the file that
        its "type part >> file" line names."""
        cut = next(words(x) for x in block if "extract_fn.py" in x)
        target = next(words(x.split(">>")[1])[0] for x in block if x.startswith("type ") and ">>" in x)
        text = ""
        for p in parts:
            head, _, fn = p.rpartition(":")
            header = slash(self.expand(cut[2].replace("%%A", head)))
            part = os.path.join(self.out, "part.inc")
            if self.run([sys.executable, self.v["HERE"] + "extract_fn.py", header, part, fn], "extract_fn.py " + fn, quiet=True):
                text += open(part, encoding="utf-8").read()
        with open(slash(self.expand(target)), "w", encoding="utf-8") as f:
            f.write(text)

    def linux_tests(self):
        """src/tests/linux_tests.txt: "suite | program | sources and options | arguments" (a .so is only built)."""
        path = os.path.join(self.a.tree, "src", "tests", "linux_tests.txt")
        for line in open(path, encoding="utf-8") if os.path.isfile(path) else []:
            if line.startswith("#") or not line.strip():
                continue
            suite, name, what, args = (x.strip() for x in line.split("|"))
            if suite != self.name:
                continue
            library = name.endswith(".so")
            if not library and not self.wanted(name):
                continue
            w = what.split()
            src = [x for x in w if not x.startswith("-")]
            link = [x for x in w if x.startswith("-l")]
            opts = [x for x in w if x.startswith("-") and x not in link] + (["-shared"] if library else [])
            if link:
                link = ["-L" + os.path.join(self.a.sdk, "lib"), "-Wl,-rpath," + os.path.join(self.a.sdk, "lib")] + link
            cmd = ["clang++", *CXX_FLAGS, *self.defines, *opts, "-I" + os.path.join(self.a.tree, "src"),
                   "-I" + os.path.join(self.a.sdk, "include"), "-I" + os.path.join(self.v["GNS_OUT"], "include", "GameNetworkingSockets"),
                   "-idirafter", os.path.join(self.a.tree, "src", "hod", "platform", "compat"), *src, "-fuse-ld=lld",
                   "-o", os.path.join(self.out, name), *link, "-ldl", "-lpthread"]
            if not self.run(cmd, name + " (build)", quiet=True) or library:
                continue
            self.run([os.path.join(self.out, name)] + [x.replace("{out}", self.out) for x in args.split()], name)


def first_line(text):
    for t in text.split("\n"):
        if re.search(r"error|FAIL|undefined|No such|exit -|Traceback|assert", t):
            return t.strip()[:200]
    return text.strip().split("\n")[0][:200]


def main():
    ap = argparse.ArgumentParser(usage=__doc__)
    ap.add_argument("--tree", default=os.path.join(fe.FORK, "HarmonyRecomp-sdk"))
    ap.add_argument("--suite", action="append", choices=sorted(SUITES), default=[])
    ap.add_argument("--only", action="append", default=[])
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--sdk", default=os.path.join(fe.FORK, "sdk-gfx", "linux-amd64"))
    ap.add_argument("--log")
    a = ap.parse_args()
    a.tree, a.sdk = os.path.abspath(a.tree), os.path.abspath(a.sdk)
    if not sys.platform.startswith("linux"):
        sys.exit("this runs on Linux; on Windows use the suites' run_tests.cmd")
    path = a.log or os.path.join(a.tree, "out", "linux-tests.log")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    t0, bad, n = time.time(), 0, 0
    with open(path, "w", encoding="utf-8") as f, cf.ThreadPoolExecutor(a.jobs) as pool:
        for s in a.suite or list(SUITES):
            suite = Suite(a, s, pool, (f, threading.Lock()))
            suite.go()
            fails = [w for w, st in suite.results if st != "ok"]
            print("%s: %d passed, %d not (%d did not build)" % (s, len(suite.results) - len(fails), len(fails),
                                                               sum(st == "BUILD" for _, st in suite.results)), flush=True)
            bad, n = bad + len(fails), n + len(suite.results)
    print("run_tests_linux: %d of %d passed in %d s (log: %s)" % (n - bad, n, time.time() - t0, path))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
