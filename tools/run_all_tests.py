"""One command that runs every offline test suite of the project and prints a pass/fail table.

  .venv/Scripts/python.exe -I tools/run_all_tests.py                  everything
  .venv/Scripts/python.exe -I tools/run_all_tests.py hodlib kits      only groups / suites whose name contains a word
  options: --list            show the suites and exit
           --timeout SECONDS per suite (default 300; the browser run and the harness get more)
           --no-browser      skip the headless Edge suites (tools/run_suites.py: Level Editor, Enemy Maker, Mod Loader pages)
           --no-harness      skip the engine-test harness (tools/hodproxy/tests/harness/run_all.ps1, builds with MSVC)
           --harness-nobuild run the harness without rebuilding (-NoBuild; needs its out/ from an earlier run)
           -j N              run the plain Python suites N at a time (default 1; some suites write to shared folders)
           -v                also print the last lines of every failing suite (the report file always has them)

Groups: py-hodlib, py-modloader, py-charhost, py-other (the tools/*/test_*.py files and examples), drawing (the
drawing-helper selftest), hodsense (--selftest all, run --check over the kits), browser (run_suites.py: the headless
Edge suites for the Level Editor / Enemy Maker / Mod Loader pages), harness (the engine tests, run_all.ps1).

Each suite is its own process with a timeout (a hung one is killed by its own PID, with its children, and reported
TIMEOUT). Nothing here starts a game, a driver or the in-app browser; the browser run starts the Level Editor / Mod Loader
servers itself on free ports and stops them by PID. A suite that needs the player's game files and says it skipped
shows as SKIP. Exit code 1 when any suite is FAIL or TIMEOUT; the full output tails go to work/all_tests_report.txt.
tools/hodlib/test_wasminject.py needs the harness's out/test_bh_inject.exe: the harness group builds it first (build_prep.cmd);
with --no-harness the suite runs only if an earlier build is on disk, else it shows SKIP.
Don't run two of these at once: suites share projects/ and temp folders.
"""
import concurrent.futures
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PY = os.path.join(ROOT, ".venv", "Scripts", "python.exe")
if not os.path.isfile(PY):
    PY = sys.executable
REPORT = os.path.join(ROOT, "work", "all_tests_report.txt")

# covered by tools/run_suites.py already (its py: suites): not run twice
IN_BROWSER_RUN = {"test_modview_page.py", "test_charviewer_page.py", "test_artbrowser_page.py", "test_charbuild_page.py"}


class Suite:
    def __init__(self, group, name, cmd, cwd=ROOT, timeout=None):
        self.group, self.name, self.cmd, self.cwd, self.timeout = group, name, cmd, cwd, timeout
        self.status, self.secs, self.tail = "?", 0.0, ""


def py_cmd(path):
    """A test file runs as a script; a unittest file with no __main__ guard goes through unittest discovery."""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            src = f.read()
    except OSError:
        src = ""
    if "__main__" not in src and "unittest" in src:
        return [PY, "-m", "unittest", "discover", "-s", os.path.dirname(path), "-p", os.path.basename(path)]
    return [PY, path]


def find_files(folder, pattern=r"^test_.*\.py$"):
    d = os.path.join(ROOT, folder)
    if not os.path.isdir(d):
        return []
    return sorted(os.path.join(d, n) for n in os.listdir(d) if re.match(pattern, n) and n not in IN_BROWSER_RUN)


def collect(opts):
    out = []
    for group, folder in (("py-hodlib", "tools/hodlib"), ("py-modloader", "tools/modloader"),
                          ("py-charhost", "tools/charhost"), ("py-other", "tools/hodproxy"),
                          ("py-other", "tools/cotmmodule"), ("py-other", "tools/nathanmodule"),
                          ("py-other", "examples/wasm"), ("py-other", "docs/start_here/enemy_maker_scripts/catacombs_online")):
        for p in find_files(folder):
            out.append(Suite(group, os.path.relpath(p, ROOT).replace("\\", "/"), py_cmd(p)))
    tm = os.path.join(HERE, "test_make_package.py")
    if os.path.isfile(tm):
        out.append(Suite("py-other", "tools/test_make_package.py", py_cmd(tm)))
    dh = os.path.join(ROOT, "examples", "draw_helpers", "test_draw_helpers.py")
    if os.path.isfile(dh):
        out.append(Suite("drawing", "examples/draw_helpers/test_draw_helpers.py", [PY, "-X", "utf8", "-I", dh]))
    hs = os.path.join(HERE, "hodsense", "hodsense.py")
    out.append(Suite("hodsense", "hodsense --selftest all", [PY, "-X", "utf8", "-I", hs, "--selftest", "all"], os.path.dirname(hs)))
    out.append(Suite("hodsense", "hodsense run --check (kits)", [PY, "-X", "utf8", "-I", hs, "run", "--check"], os.path.dirname(hs)))
    gc = os.path.join(HERE, "hodproxy", "gen_charhost.py")
    if os.path.isfile(gc):
        out.append(Suite("py-other", "gen_charhost.py --check", [PY, "-X", "utf8", "-I", gc, "--check"]))
    bp = os.path.join(HERE, "hodproxy", "tests", "harness", "build_prep.cmd")
    if os.path.isfile(bp) and not opts["no_harness"]:   # builds out/test_bh_inject.exe, which test_wasminject.py runs
        out.append(Suite("harness", "harness build_prep.cmd (test_bh_inject.exe)", ["cmd", "/c", bp], os.path.dirname(bp), timeout=900))
    if not opts["no_browser"]:
        out.append(Suite("browser", "run_suites.py (Edge suites + page tests)",
                         [PY, "-X", "utf8", "-I", os.path.join(HERE, "run_suites.py")], timeout=3600))
    if not opts["no_harness"]:
        ps = os.path.join(HERE, "hodproxy", "tests", "harness", "run_all.ps1")
        cmd = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", ps]
        if opts["harness_nobuild"]:
            cmd.append("-NoBuild")
        out.append(Suite("harness", "engine harness (run_all.ps1)", cmd, os.path.dirname(ps), timeout=3600))
    return out


def kill_tree(p):
    try:
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True, timeout=30)   # own PID + children
    except Exception:
        p.kill()


INJECT_EXE = os.path.join(HERE, "hodproxy", "tests", "harness", "out", "test_bh_inject.exe")


def run_one(s, default_timeout):
    t0 = time.time()
    if s.name.endswith("test_wasminject.py") and not os.path.isfile(INJECT_EXE):
        s.status, s.tail = "SKIP", "no %s (build_prep.cmd makes it; this run built it only without --no-harness / a filter)" % os.path.relpath(INJECT_EXE, ROOT)
        return s
    limit = s.timeout or default_timeout
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONPATH=HERE)   # (tools/ on the path for `from hodlib import ...`)
    try:
        p = subprocess.Popen(s.cmd, cwd=s.cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=env)
    except OSError as e:
        s.status, s.tail = "FAIL", "could not start: %s" % e
        return s
    try:
        data, _ = p.communicate(timeout=limit)
        text = data.decode("utf-8", "replace")
        if p.returncode != 0:
            s.status = "FAIL"
        elif re.search(r"^\s*(SKIP(PED)?\b|skipped\b)", text, re.I | re.M) and not re.search(r"\bOK\b|\bpassed\b|\bPASS\b", text):
            s.status = "SKIP"
        else:
            s.status = "PASS"
        # a harness/browser run can exit 0 and still print a failing line
        if s.group in ("harness", "browser") and p.returncode == 0 and re.search(r"^\s*(FAIL\b|BUILD FAILED|.*KILLED)", text, re.M):
            s.status = "FAIL"
    except subprocess.TimeoutExpired:
        kill_tree(p)
        try:
            data, _ = p.communicate(timeout=30)
        except Exception:
            data = b""
        text = data.decode("utf-8", "replace") + "\n[killed after %d s]" % limit
        s.status = "TIMEOUT"
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if s.group == "browser":   # run_suites.py prints "FAIL name n/m passed" per failing page suite: name them in the table
        s.name += "".join(" [%s]" % ln.split()[1] for ln in lines if re.match(r"^(FAIL|TIMEOUT)\s+\S+", ln))
    s.tail = "\n".join(lines[-25:])
    s.secs = time.time() - t0
    return s


def main(argv):
    opts = {"no_browser": False, "no_harness": False, "harness_nobuild": False}
    words, timeout, jobs, verbose, listing = [], 300, 1, False, False
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--no-browser":
            opts["no_browser"] = True
        elif a == "--no-harness":
            opts["no_harness"] = True
        elif a == "--harness-nobuild":
            opts["harness_nobuild"] = True
        elif a == "--timeout":
            i += 1
            timeout = int(argv[i])
        elif a == "-j":
            i += 1
            jobs = max(1, int(argv[i]))
        elif a == "-v":
            verbose = True
        elif a == "--list":
            listing = True
        elif a.startswith("-"):
            print(__doc__)
            return 2
        else:
            words.append(a.lower())
        i += 1
    suites = collect(opts)
    if words:
        suites = [s for s in suites if any(w in s.name.lower() or w in s.group for w in words)]
        if any(s.name.endswith("test_wasminject.py") for s in suites) and not any("build_prep" in s.name for s in suites):
            suites += [s for s in collect(opts) if "build_prep" in s.name]   # (the suite's exe is built by it)
    if listing:
        for s in suites:
            print("%-13s %s" % (s.group, s.name))
        return 0
    if not suites:
        print("no suite matches", words)
        return 2
    # the plain Python suites may run in parallel (-j); the harness runs alone first (a Python suite needs its build), the browser run alone last
    plain = [s for s in suites if s.group not in ("browser", "harness")]
    heavy = [s for s in suites if s.group in ("browser", "harness")]
    t0 = time.time()
    done = 0

    def note(s):
        nonlocal done
        done += 1
        print("[%d/%d] %-8s %5.1fs  %s" % (done, len(suites), s.status, s.secs, s.name), flush=True)

    for s in sorted([h for h in heavy if h.group == "harness"], key=lambda h: "build_prep" not in h.name):   # first: test_wasminject.py needs out/test_bh_inject.exe
        note(run_one(s, timeout))
    heavy = [h for h in heavy if h.group != "harness"]
    if jobs > 1:
        with concurrent.futures.ThreadPoolExecutor(jobs) as ex:
            for s in ex.map(lambda x: run_one(x, timeout), plain):
                note(s)
    else:
        for s in plain:
            note(run_one(s, timeout))
    for s in heavy:
        note(run_one(s, timeout))

    counts = {}
    for s in suites:
        counts[s.status] = counts.get(s.status, 0) + 1
    # group table
    lines = ["%-13s %5s %5s %5s %5s" % ("group", "pass", "fail", "skip", "t/o")]
    for g in dict.fromkeys(s.group for s in suites):
        c = [sum(1 for s in suites if s.group == g and s.status == st) for st in ("PASS", "FAIL", "SKIP", "TIMEOUT")]
        lines.append("%-13s %5d %5d %5d %5d" % ((g,) + tuple(c)))
    bad = [s for s in suites if s.status in ("FAIL", "TIMEOUT")]
    lines.append("")
    lines.append("total %d suites in %.0f s: %s" % (len(suites), time.time() - t0,
                                                    ", ".join("%d %s" % (v, k) for k, v in sorted(counts.items()))))
    if bad:
        lines.append("FAILING: " + "; ".join("%s [%s]" % (s.name, s.status) for s in bad))
    text = "\n".join(lines)
    print("\n" + text)
    try:
        os.makedirs(os.path.dirname(REPORT), exist_ok=True)
        with open(REPORT, "w", encoding="utf-8") as f:
            f.write(text + "\n")
            for s in suites:
                f.write("\n=== %s  %s  %s (%.1f s)\n%s\n" % (s.status, s.group, s.name, s.secs, s.tail if s.status != "PASS" else s.tail.splitlines()[-1] if s.tail else ""))
        print("report: " + os.path.relpath(REPORT, ROOT))
    except OSError as e:
        print("(report not written: %s)" % e)
    if verbose:
        for s in bad:
            print("\n--- %s [%s]\n%s" % (s.name, s.status, "\n".join(s.tail.splitlines()[-8:])))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
