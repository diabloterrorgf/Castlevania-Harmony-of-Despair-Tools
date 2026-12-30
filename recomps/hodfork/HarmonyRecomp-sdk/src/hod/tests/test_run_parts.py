"""run_parts.py and cxx_cache.py on small made-up suites: every part runs, a failing one fails the run, shared files and
variables, the parts that run alone, and when a kept object may be used. Needs LLVM_BIN (run_tests.cmd sets it)."""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True
import run_parts  # noqa: E402

bad = checks = 0


def check(ok, what):
    global bad, checks
    checks += 1
    if not ok:
        bad += 1
        print("FAIL: " + what)


HEADER = """@echo off
setlocal
if "%HOD_TESTS_SERIAL%"=="1" goto serial
exit /b 9
:serial
set HERE=%~dp0
set REPO=%HERE%..\\
set OUT=%REPO%out
if not exist "%OUT%" mkdir "%OUT%"
set CXX="%LLVM_BIN%\\clang-cl.exe" /nologo /O2 /I "%HERE%..\\src\\inc"
"""
FOOTER = "echo ALL FINE\nexit /b 0\n"


def suite(top, body, *args, env=None, results=True):
    """results: every part ends with a result line"""
    if results:
        body = re.sub(r"(?m)(?<=\n)(?=echo ==)|\Z", "echo ok\n", body)
    path = os.path.join(top, "src", "run_tests.cmd")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="\r\n") as f:
        f.write(HEADER + body + FOOTER)
    e = dict(os.environ, HOD_TESTS_CACHE=os.path.join(top, "..", "cache"), TEMP=top, TMP=top,
             HOD_TESTS_MEMORY_FLOOR="0.1")
    for k in ("OUT", "REPO", "SDK", "GNS_OUT", "CXX", "HOD_TESTS_SERIAL", "HOD_TESTS_COUNT", "HOD_TESTS_NAMES"):
        e.pop(k, None)
    e.update(env or {})
    r = subprocess.run([sys.executable, os.path.join(HERE, "run_parts.py"), path, *args], env=e,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return r.returncode, r.stdout.decode("mbcs", "replace").replace("\r\n", "\n")


def write(top, name, text):
    path = os.path.join(top, "src", name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)
    time.sleep(0.15)      # (a file changed while the compiler runs, or just before, isn't kept)


def lists():
    """The two real lists: together the parts are the whole file, and names are what the serial run prints."""
    for path in (os.path.join(HERE, "run_tests.cmd"), os.path.join(HERE, "..", "..", "online", "tests", "run_tests.cmd")):
        with open(path, encoding="mbcs") as f:
            text = f.read()
        head, parts, foot = run_parts.parse(text)
        lines = text.splitlines()
        joined = head + [l for p in parts for l in p.lines] + foot
        check(lines[-len(joined):] == joined and lines[-len(joined) - 1] == ":serial", "%s: a line is lost" % path)
        check(len(parts) == sum(l.startswith("echo ==") for l in lines) > 20, "%s: the number of parts" % path)
        steps = run_parts.plan(parts)
        check(sorted(l for s in steps for l in s.lines) == sorted(l for p in parts for l in p.lines), "%s: steps" % path)
        check(any(p.alone for p in parts) and not any(l.strip().lower().startswith("goto ") for p in parts for l in p.lines),
              "%s: parts alone, no jumps" % path)


def rules(top):
    log = os.path.join(top, "order")
    os.mkdir(log)
    write(top, "note.py", "import os, sys, time\n"
          "def put(s): open('%s/%020d %s' % (sys.argv[1], time.time_ns(), s), 'x').close()\n"
          "put(sys.argv[2] + ' in')\n"
          "end = time.time() + 60\n"
          "while len(sys.argv) > 3 and sys.argv[3] + ' in' not in ' '.join(os.listdir(sys.argv[1])):\n"
          "    if time.time() > end: sys.exit('nothing ran beside it')\n"
          "    time.sleep(0.02)\n"
          "put(sys.argv[2] + ' out')\n")
    note = 'python "%%HERE%%note.py" "%s" ' % log
    write(top, "alone.cpp", "#include <cstdio>\nint main() { std::puts(\"0 failed\"); return 0; }\n")
    body = ("echo == first\necho hello from one\nset MARK=\nset MARK=seven\nif defined MARK (\n  echo in a bracket\n)\n"
            + note + "one two || exit /b 1\n"
            "echo == second\n" + note + 'two one || exit /b 1\necho made> "%OUT%\\made.txt"\necho x> "%TEMP%\\same.txt"\n'
            "echo == third takes a variable\nif defined MARK echo mark is %MARK%\nif not \"%MARK%\"==\"seven\" exit /b 1\n"
            "echo == fourth takes a file\ntype \"%OUT%\\made.txt\" || exit /b 1\nif exist \"%TEMP%\\same.txt\" exit /b 1\n"
            "echo == fifth, alone\nrem @alone\n"
            '%CXX% "%HERE%alone.cpp" /Fo"%OUT%\\\\" /Fe"%OUT%\\alone.exe" || exit /b 1\n"%OUT%\\alone.exe" || exit /b 1\n'
            + note + "five || exit /b 1\n"
            "echo == sixth\n" + note + "six || exit /b 1\n")
    rc, said = suite(top, body, "--jobs", "3")
    check(rc == 0 and "6 of 6 parts ok" in said and "ALL FINE" in said, "all pass: %d\n%s" % (rc, said))
    check("mark is seven" in said and "in a bracket" in said and "made" in said, "variable and file\n" + said)
    order = [n[21:] for n in sorted(os.listdir(log))]
    check(order[-2:] == ["five in", "five out"], "alone at the end: %s" % order)
    check(re.search(r"== first\nhello from one\nin a bracket\nok\n   \[part 1 ok", said), "one part's output together\n" + said)
    rc, said = suite(top, body, "--only", "third")
    check(rc == 0 and "NOT the whole suite" in said and "== first" in said and "ALL FINE" not in said and "2 of 6 parts ok" in said,
          "--only brings what the part needs\n" + said)


def quiet(top):
    """Two checkouts: while one's quiet part runs, the other's parts neither run nor start."""
    log, other = os.path.join(top, "order"), os.path.join(top, "b")
    os.mkdir(log)
    said, texts = {}, {}
    for where in (top, other):
        write(where, "note.py", "import os, sys, time\n"
              "def put(s): open('%s/%020d %s' % (sys.argv[1], time.time_ns(), s), 'x').close()\n"
              "put(sys.argv[2] + ' in')\n"
              "end = time.time() + 60\n"
              "while len(sys.argv) > 3 and time.time() < end and sys.argv[3] + ' in' not in ' '.join(os.listdir(sys.argv[1])): time.sleep(0.02)\n"
              "time.sleep(0.5)\nput(sys.argv[2] + ' out')\n")
    note = 'python "%%HERE%%note.py" "%s" ' % log
    texts[top] = "echo == waits for the other\n" + note + "a b1 || exit /b 1\necho == measures\nrem @quiet\n" + note + "q || exit /b 1\n"
    texts[other] = "".join("echo == b%d\n%sb%d || exit /b 1\n" % (i, note, i) for i in range(1, 13))
    runs = [threading.Thread(target=lambda w=w: said.__setitem__(w, suite(w, texts[w], "--jobs", "2", env={"TEMP": top, "TMP": top})))
            for w in texts]
    for r in runs:
        r.start()
    for r in runs:
        r.join()
    check(all(s[0] == 0 for s in said.values()), "quiet: both pass\n%s" % said)
    order = [tuple(n[21:].split()) for n in sorted(os.listdir(log))]
    at = order.index(("q", "in"))
    running = sum({"in": 1, "out": -1}[w] for _, w in order[:at])
    at_ns = [int(n[:20]) for n in sorted(os.listdir(log))]
    check(at_ns[at] - at_ns[at - 1] < 60e9, "a run that waits holds up no quiet part: %.0f s" % ((at_ns[at] - at_ns[at - 1]) / 1e9))
    check(running == 0 and order[at + 1] == ("q", "out"), "nothing of the other checkout beside a quiet part: %s" % order)


def failures(top):
    write(top, "crash.cpp", "#include <cstdlib>\nint main() { *(volatile int*)8 = 1; }\n")
    write(top, "broken.cpp", "int main() { return nothing; }\n")
    body = ('echo == fine\necho ok\n'
            'echo == planted\necho the reason\npython -c "import sys; sys.exit(3)" || exit /b 1\necho never\n'
            'echo == crashes\n%CXX% "%HERE%crash.cpp" /Fo"%OUT%\\\\" /Fe"%OUT%\\crash.exe" || exit /b 1\n"%OUT%\\crash.exe" || exit /b 1\n'
            'echo == does not compile\n%CXX% "%HERE%broken.cpp" /Fo"%OUT%\\\\" /Fe"%OUT%\\broken.exe" || exit /b 1\n'
            'echo == needs the crashed one\nif exist "%OUT%\\crash.exe" echo here\n'
            'echo == in a bracket\nif not defined NOBODY (\n  python -c "import sys; sys.exit(3)" || exit /b 1\n)\n'
            'echo == alone and failing\nrem @alone\npython -c "import sys; sys.exit(3)" || exit /b 1\n'
            'echo == also fine\necho ok\n')
    rc, said = suite(top, body)
    end = said[said.rfind("parts FAILED"):]
    check(rc == 1 and "6 of 8 parts FAILED" in said and "ALL FINE" not in said, "failures: %d\n%s" % (rc, said))
    for n in (2, 3, 4, 5, 6, 7):
        check("FAIL part %d:" % n in end, "part %d is named at the end" % n)
    check("the reason" in end and "nothing" in end and "never\n" not in said and "it needs part 3" in end, "why\n" + end)
    check("[part 1 ok" in said and "[part 8 ok" in said, "the parts after a failure run")
    rc, said = suite(top, 'echo == hangs\nrem @quiet\npython -c "import time; time.sleep(600)" || exit /b 1\necho == fine\necho ok\n',
                     env={"HOD_TESTS_ALONE_LIMIT": "2"})
    check(rc == 1 and "FAIL part 1: hangs (stopped after 2 s)" in said and "[part 2 ok" in said, "a hung part ends: %d\n%s" % (rc, said))
    rc, said = suite(top, 'echo == one\nexit /b 0\necho == two\nif exist nowhere echo x\n')
    check(rc == 1 and "before its last line" in said, "a part that leaves early is no pass: %d\n%s" % (rc, said))


def results(top):
    """Exit code 0 is no pass without a result at the end."""
    write(top, "quiet.cpp", "#include <cstdio>\n#include <cstdlib>\nint main(int n, char**) {\n"
          "  std::puts(\"12 checks, 0 failed\");\n  if (n > 1) std::_Exit(0);\n  return 0;\n}\n")
    build = '%CXX% "%HERE%quiet.cpp" /Fo"%OUT%\\\\" /Fe"%OUT%\\quiet.exe" || exit /b 1\n'
    body = ("echo == prints its result\n" + build + '"%OUT%\\quiet.exe" || exit /b 1\n'
            "echo == loses its output\n" + build.replace("quiet.exe", "lost.exe")
            + 'if not defined NOBODY ("%OUT%\\lost.exe" x || exit /b 1) else (exit /b 1)\necho ok\n'
            "echo == ends without a result\necho 12 checks, 0 failed\necho and then\n"
            "echo == says that some failed\necho 12 checks, 1 failed\n"
            "echo == only builds\nrem @no-result\n" + build.replace("quiet.exe", "built.exe"))
    rc, said = suite(top, body, results=False)
    end = said[said.rfind("parts FAILED"):]
    check(rc == 1 and "3 of 5 parts FAILED" in said and all("FAIL part %d:" % n in end for n in (2, 3, 4)), "results: %d\n%s" % (rc, said))
    check("lost.exe: exit code 0, but its output" in said and "[part 1 ok" in said and "[part 5 ok" in said, "results: why\n" + said)
    import end_line
    for line in ("test_api_core: 681 passed, 0 failed", "PASS: 155 of 155 checks passed", "test_f4: 581 checks, 0 failures", "selvoice: ok",
                 "test_wincompat: 2599 checks", "ONLINE TESTS OK", "test_link_gns: all passed"):
        check(end_line.is_result(line), "a result: " + line)
    for line in ("", "test_api_core: 680 passed, 1 failed", "FAIL line 747: ok", "3 warnings generated.", "  == the next step", "10 failures"):
        check(not end_line.is_result(line), "no result: " + line)


def memory(top):
    """A part that ran out of memory runs again alone, once; its result is the second one's."""
    rc, said = suite(top, "echo == passes then\n" + 'if exist "%OUT%\\been" echo 3 checks, 0 failed\nif exist "%OUT%\\been" goto done\n'
                     'echo x> "%OUT%\\been"\necho LLVM ERROR: out of memory\nexit /b 1\n:done\n'
                     "echo == after it\nif exist \"%OUT%\\been\" echo here\n")
    check(rc == 0 and "part 1 ran out of memory" in said and "ran again alone: 1 passes then (ok)" in said and "2 of 2 parts ok" in said,
          "memory: %d\n%s" % (rc, said))
    rc, said = suite(top, "echo == never\necho LLVM ERROR: out of memory\nexit /b 1\necho == other\necho y\n")
    check(rc == 1 and said.count("ran out of memory: it runs again") == 1 and "(FAIL)" in said and "FAIL part 1: never" in said,
          "memory, twice: %d\n%s" % (rc, said))
    rc, said = suite(top, "echo == plain\necho out of memory in a test\nexit /b 1\necho == other\necho y\n")
    check(rc == 1 and "runs again" not in said, "another failure isn't tried again\n" + said)


def cache(top):
    write(top, "inc/two.h", "#define TWO 2\n")
    write(top, "a.cpp", '#include <two.h>\n#include <cstdio>\nint main() { std::printf("two=%d opt=%d ok\\n", TWO, OPT); return 0; }\n')
    write(top, "f.cpp", '#include <cstdio>\nint main() { std::printf("%s ok\\n", __FILE__); return 0; }\n')

    def body(opt=1):
        return "".join('echo == %s\n%%CXX%% /DOPT=%d "%%HERE%%%s.cpp" /Fo"%%OUT%%\\\\" /Fe"%%OUT%%\\%s.exe" || exit /b 1\n'
                       '"%%OUT%%\\%s.exe" || exit /b 1\n' % (n, opt, n, n, n) for n in ("a", "f"))

    def go(want_text, compiled, kept, what, *args, where=top, opt=1):
        rc, said = suite(where, body(opt), *args)
        check(rc == 0 and want_text in said and "sources: %d compiled, %d objects" % (compiled, kept) in said,
              "%s: %d\n%s" % (what, rc, said))

    go("two=2 opt=1", 2, 0, "nothing kept yet")
    go("two=2 opt=1", 0, 2, "both kept")
    go("two=2 opt=1", 2, 0, "--no-cache", "--no-cache")
    go("two=2 opt=5", 2, 0, "another flag", opt=5)
    write(top, "inc/two.h", "#define TWO 3\n")
    go("two=3 opt=1", 1, 1, "a header changed")
    write(top, "inc/two.h", "#define TWO 2\n")
    go("two=2 opt=1", 0, 2, "the header as it was")
    write(top, "two.h", "#define TWO 7\n")
    go("two=2 opt=1", 1, 1, "a header of that name came (it could be found first)")
    os.remove(os.path.join(top, "src", "two.h"))
    other = os.path.join(os.path.dirname(top), "other")
    for n in ("a.cpp", "f.cpp", "inc/two.h"):
        with open(os.path.join(top, "src", n)) as f:
            write(other, n, f.read())
    go(os.path.join(other, "src"), 1, 1, "another checkout: the plain object is shared, the one with __FILE__ isn't", where=other)
    for d, _, names in os.walk(os.path.join(os.path.dirname(top), "cache")):
        for n in names:
            if n.endswith(".obj"):
                with open(os.path.join(d, n), "r+b") as f:
                    f.write(b"broken")
    go("two=2 opt=1", 2, 0, "a damaged object isn't used")
    replaced(top)


def replaced(top):
    """A header replaced while the compiler runs, by a copy that keeps an old time: the old text's object isn't kept."""
    import cxx_cache
    write(top, "r.cpp", '#include "r.h"\nint value = R;\n')
    write(top, "r.h", "#define R 2\n")
    write(top, "new_r.h", "#define R 9\n")
    src, out = os.path.join(top, "src"), os.path.join(top, "r_out")
    os.makedirs(out)
    old = time.time() - 3000
    os.utime(os.path.join(src, "new_r.h"), (old, old))
    time.sleep(1)       # (a copy has its original's change time too: that has to be from before the compile)
    places = cxx_cache.Places(top, "")
    names = cxx_cache.index([src], places)
    compiler = os.path.join(os.environ["LLVM_BIN"], "clang-cl.exe")
    parts = cxx_cache.split(["/nologo", os.path.join(src, "r.cpp"), "/Fo" + out + "\\"])

    class Swap:      # subprocess for cxx_cache: the header is replaced once the compiler has read it
        PIPE, STDOUT, on = subprocess.PIPE, subprocess.STDOUT, True

        def run(self, *a, **k):
            r = subprocess.run(*a, **k)
            if self.on:
                subprocess.run(["cmd", "/c", "copy", "/y", os.path.join(src, "new_r.h"), os.path.join(src, "r.h")],
                               stdout=subprocess.DEVNULL, check=True)
            return r

    cxx_cache.subprocess = swap = Swap()
    try:
        def go():
            rc, _, kept = cxx_cache.compile_one(compiler, parts, os.path.join(src, "r.cpp"), os.path.join(out, "r.obj"),
                                                os.path.join(top, "r_cache"), top, names)
            with open(os.path.join(out, "r.obj"), "rb") as f:
                return rc, kept, f.read()
        first = go()
        swap.on = False
        time.sleep(0.3)     # (just before the compile counts as during it)
        second, third = go(), go()
        # a header that hides another one is in the run's list, goes before the compile and comes back later
        os.makedirs(os.path.join(src, "far"))
        write(top, "far/h.h", "#define H 1\n")
        write(top, "h.h", "#define H 9\n")
        write(top, "r.cpp", '#include "h.h"\nint value = H;\n')
        parts["dirs"] = ["/I", os.path.join(src, "far")]
        names = cxx_cache.index([src], places)
        os.rename(os.path.join(src, "h.h"), os.path.join(top, "h.away"))
        time.sleep(0.3)
        without = go()
        os.rename(os.path.join(top, "h.away"), os.path.join(src, "h.h"))
        again = go()
    finally:
        cxx_cache.subprocess = subprocess
    check(first[0] == second[0] == 0 and not second[1] and second[2] != first[2], "a header copied in while the compiler ran")
    check(third[1] and third[2] == second[2], "... and the new one's object is kept")
    check(without[0] == again[0] == 0 and not again[1] and again[2] != without[2], "a hiding header that went and came back")


lists()
with tempfile.TemporaryDirectory() as t:
    jobs = [threading.Thread(target=f, args=(os.path.join(t, n, "top"),)) for n, f in
            (("r", rules), ("q", quiet), ("s", results), ("m", memory), ("f", failures), ("c", cache))]
    for n in "rqsmfc":
        os.makedirs(os.path.join(t, n, "top"))
    for j in jobs:
        j.start()
    for j in jobs:
        j.join()
check(checks > 30, "a thread ended early (%d checks)" % checks)
print("test_run_parts: %d checks, %d failed" % (checks, bad))
sys.exit(1 if bad else 0)
