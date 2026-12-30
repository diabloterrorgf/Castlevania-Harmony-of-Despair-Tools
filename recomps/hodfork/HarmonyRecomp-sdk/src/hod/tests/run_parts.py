"""Runs the parts of a run_tests.cmd side by side. Normal priority.

  run_parts.py RUN_TESTS_CMD [SDK_DIR] [--jobs N] [--only REGEX] [--list] [--no-cache]

run_tests.cmd (src/hod/tests, src/online/tests) stays the list and the text of the tests; it calls this for itself. Every
`echo == name` line starts a part. Everything before the first one runs once, and the parts get its variables. Then:

- N parts run at a time. Default: a quarter of the CPU's threads (several checkouts run their tests at once);
  HOD_TESTS_JOBS also sets it. While the PC has little memory left, no further part starts beside the running ones.
- A part has its own %OUT%, %TEMP% and output, which is printed in one piece when it ends. A part that uses a file an
  earlier part put in %OUT% shares that part's folder and runs after it; one that uses an earlier part's variable runs
  after that part. The SDK's bin folder is on the PATH for DLLs that an earlier part copied.
- `rem @alone` in a part (it measures time, or has short time limits): it is built with the others, and from its first
  test program on it runs with nothing of this run beside it, at the end, one checkout at a time on this PC.
- `rem @quiet`: as @alone, and the runs of other checkouts start no part meanwhile (it waits up to three minutes for the
  parts they have running; they wait at most five). For the few tests whose limits a busy PC breaks; builds and other
  programs still count.
- An alone or quiet part that runs for ten minutes is stopped and has failed: other checkouts wait for it.
- A part passes only when each of its test programs, and the part itself, ends its output with a result ("... ok",
  "12 checks, 0 failed", "PASS ..."; end_line.py): exit code 0 alone is not enough. `rem @no-result`: a part that only builds.
- A part whose compiler or linker ran out of memory (many builds at once on this PC) runs once more, alone, and the end of
  the run names it. Any other failure stays a failure.
- Every part runs, also after a failure. The failed ones are listed at the end; exit code 0 only when all passed.
- Sources are compiled through cxx_cache.py (objects kept in %TEMP%\\openhod_test_objs; HOD_TESTS_CACHE sets another
  folder, --no-cache compiles everything).

HOD_TESTS_SERIAL=1 makes run_tests.cmd run itself from top to bottom as before, stopping at the first failure.
"""
import argparse
import ctypes
import msvcrt
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time

import cxx_cache
import end_line

HERE = os.path.dirname(os.path.abspath(__file__))
GB = 1 << 30
CACHE_LIMIT = 6 * GB
ALONE_LIMIT = float(os.environ.get("HOD_TESTS_ALONE_LIMIT") or 600)   # seconds an alone part may run
QUIET_WAIT = 300.0   # seconds this run lets another one's quiet parts hold it up
NO_MEMORY = re.compile(rb"LLVM ERROR: out of memory|fatal error C1060|fatal error C1002|LNK1102: out of memory|(lld-link|clang\S*): error: .*(out of|not enough) memory", re.I)
PER_JOB = 1.5 * GB    # what a part started in the last seconds may still take
BUSY = 64       # runs at once that the quiet parts can see
MEMORY_FLOOR = float(os.environ.get("HOD_TESTS_MEMORY_FLOOR") or 3) * GB   # below it no further part starts beside others
PROGRAM = re.compile(r'((?:^|[(&]|\bdo\b)\s*)(?="%OUT%\\[^"]+\.exe")', re.I)     # where a part starts a test program
CLANG = '"%LLVM_BIN%\\clang-cl.exe"'


class Part:
    def __init__(self, number, name, lines):
        self.number, self.name, self.lines = number, name, lines
        self.quiet = any(re.match(r"\s*rem @quiet\b", l, re.I) for l in lines)
        self.alone = self.quiet or any(re.match(r"\s*rem @alone\b", l, re.I) for l in lines)
        self.silent = any(re.match(r"\s*rem @no-result\b", l, re.I) for l in lines)
        self.group = self      # the part whose folder it uses
        self.steps = []
        self.log = b""
        self.seconds = 0.0
        self.failed = None     # why


class Step:
    def __init__(self, part, lines, alone):
        self.part, self.lines, self.alone = part, lines, alone
        self.after, self.takes = [], {}    # steps before it; variable -> the step it comes from
        self.state = "waiting"
        self.env = {}
        self.began = 0.0
        self.again = False     # it ran out of memory and runs once more, alone


def parse(text):
    """-> (header lines, [Part], footer lines); together they are the whole file"""
    lines = text.splitlines()
    starts = [i for i, l in enumerate(lines) if re.match(r"echo ==", l, re.I)]
    if not starts:
        raise SystemExit("run_parts: no 'echo ==' line")
    end = len(lines)
    while end > starts[-1] + 1 and re.fullmatch(r"\s*|exit /b 0", lines[end - 1], re.I):
        end -= 1
    if end < len(lines) and end > starts[-1] + 1 and re.match(r"echo (?!==)", lines[end - 1], re.I):
        end -= 1        # (the one line that says that all is well: the last part's own lines stay with it)
    parts = [Part(n + 1, re.sub(r"^echo ==\s*", "", lines[a]), lines[a:b])
             for n, (a, b) in enumerate(zip(starts, starts[1:] + [end]))]
    header = lines[:starts[0]]
    for i, l in enumerate(header):
        if re.fullmatch(r"\s*:serial\s*", l, re.I):
            header = header[i + 1:]
            break
    return header, parts, lines[end:]


def statements(lines):
    """Joins the lines a caret or an open bracket ties together."""
    out, now, depth = [], [], 0
    for l in lines:
        now.append(l)
        bare = re.sub(r'"[^"]*"', '""', l)
        if not re.match(r"\s*(echo|rem)\b", bare, re.I):
            depth += bare.count("(") - bare.count(")")
        if not l.rstrip().endswith("^") and depth <= 0:
            out.append(now)
            now, depth = [], 0
    return out + ([now] if now else [])


def plan(parts):
    """Fills in groups and steps: who needs whose files and variables."""
    made, setters = {}, {}
    steps = []
    for p in parts:
        body = "\n".join(l for l in p.lines if not re.match(r"\s*rem\b|echo ==", l, re.I))
        needs = {}
        for name in dict.fromkeys(m.lower() for m in re.findall(r'%OUT%\\([\w.-]+)', body, re.I)):
            if name in made:
                needs[name] = made[name]
            else:
                made[name] = p
        for q in needs.values():
            if q.group is not p.group:     # one folder for all of them
                old, new = sorted((q.group, p.group), key=lambda g: g.number)
                for x in parts:
                    if x.group is old or x.group is new:
                        x.group = new if new.number < old.number else old
        sets = {}
        for m in re.finditer(r'\bset (?:/p |/a )?"?(\w+)=', body, re.I):
            sets.setdefault(m.group(1).upper(), m.start())
        takes = {}
        for var, q in setters.items():
            use = re.search(r"%%%s%%|\bdefined %s\b" % (var, var), body, re.I)
            if use and not (var in sets and sets[var] < use.start()):
                takes[var] = q
        for var in sets:
            setters[var] = p
        p.takes = takes
        build, run = p.lines, []
        if p.alone:
            whole = statements(p.lines)
            first = next((i for i, s in enumerate(whole) if re.search(r'(^|\()\s*"%OUT%\\[^"]+\.exe"', s[0], re.I | re.M)), None)
            first = 0 if first is None else first
            build = [l for s in whole[:first] for l in s]
            run = [l for s in whole[first:] for l in s]
            if build:
                p.steps.append(Step(p, build, False))
            p.steps.append(Step(p, run, True))
        else:
            p.steps.append(Step(p, build, False))
        steps += p.steps
    last = {}
    for p in parts:
        for s in p.steps:
            if p.group in last:
                s.after.append(last[p.group])
            last[p.group] = s
        for var, q in p.takes.items():
            p.steps[0].after.append(q.steps[-1])
            p.steps[0].takes[var] = q.steps[-1]
    return steps


class Memory(ctypes.Structure):
    _fields_ = [("length", ctypes.c_uint32), ("load", ctypes.c_uint32)] + [
        (n, ctypes.c_uint64) for n in ("phys", "free_phys", "commit", "free_commit", "virt", "free_virt", "ext")]


class Family:
    """A Windows job: whatever the runner starts ends with it, also when it is killed itself."""
    def __init__(self):
        k = self.k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateJobObjectW.restype = k.GetCurrentProcess.restype = ctypes.c_void_p
        k.CreateJobObjectW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p]
        k.SetInformationJobObject.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
        k.AssignProcessToJobObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        self.job = k.CreateJobObjectW(None, None)
        limits = (ctypes.c_uint64 * 18)()      # JOBOBJECT_EXTENDED_LIMIT_INFORMATION (64 bit); LimitFlags at byte 16
        ctypes.cast(ctypes.byref(limits, 16), ctypes.POINTER(ctypes.c_uint32))[0] = 0x2000   # KILL_ON_JOB_CLOSE
        self.ok = bool(self.job and k.SetInformationJobObject(self.job, 9, limits, ctypes.sizeof(limits))
                       and k.AssignProcessToJobObject(self.job, k.GetCurrentProcess()))


def free_memory():
    m = Memory()
    m.length = ctypes.sizeof(m)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
        return 1 << 60
    return min(m.free_phys, m.free_commit)


def default_jobs():
    want = os.environ.get("HOD_TESTS_JOBS", "")
    return max(1, int(want)) if want else max(2, (os.cpu_count() or 4) // 4)


class Lock:
    """A file held by one process; Windows lets go of it when the process ends, however it ends."""
    def __init__(self, path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self.f = open(path, "a+b")

    def take(self, at=0, count=1):
        self.f.seek(at)
        try:
            msvcrt.locking(self.f.fileno(), msvcrt.LK_NBLCK, count)
            return True
        except OSError:
            return False

    def drop(self, at=0, count=1):
        self.f.seek(at)
        msvcrt.locking(self.f.fileno(), msvcrt.LK_UNLCK, count)

    def free(self, count=1):
        """Does nobody hold any of these bytes now?"""
        ok = self.take(0, count)
        if ok:
            self.drop(0, count)
        return ok


def read_env(path):
    env = {}
    with open(path, encoding="mbcs", errors="replace") as f:
        for l in f:
            k, eq, v = l.rstrip("\r\n").partition("=")
            if eq and k:
                env[k.upper()] = v
    return env


def write_cmd(path, lines, here):
    text = "\r\n".join(l.replace("%~dp0", here) for l in lines) + "\r\n"
    with open(path, "w", encoding="mbcs", newline="") as f:
        f.write(text)


def end_tree(p):
    subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def run_cmd(path, args, env, log, children, limit=None):
    """-> the exit code; None: stopped after limit seconds"""
    p = subprocess.Popen('cmd /d /s /c "call "%s" %s"' % (path, " ".join('"%s"' % a for a in args)), env=env,
                         stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)
    children.add(p)
    try:
        return p.wait(limit)
    except subprocess.TimeoutExpired:
        end_tree(p)
        p.wait()
        return None
    finally:
        children.discard(p)


def trim_cache(folder):
    """Throws out the objects unused for longest above CACHE_LIMIT, and what a stopped run left."""
    found = []
    for top, _, names in os.walk(folder):
        for n in names:
            if re.fullmatch(r"[0-9a-f]{64}(\.[0-9a-f]{64}\.obj|\.json)|tmp\w+\.tmp", n):
                try:
                    st = os.stat(os.path.join(top, n))
                    found.append((st.st_mtime, st.st_size, os.path.join(top, n)))
                except OSError:
                    pass
    size, now = sum(f[1] for f in found), time.time()
    for t, n, p in sorted(found):
        old = now - t > (86400 if p.endswith(".tmp") else 30 * 86400)
        if old or (size > CACHE_LIMIT and p.endswith(".obj")):
            try:
                os.remove(p)
                size -= n
            except OSError:
                pass


def main():
    ap = argparse.ArgumentParser(prog="run_tests.cmd", description="Runs the parts of a run_tests.cmd side by side.")
    ap.add_argument("list_file", help=argparse.SUPPRESS)
    ap.add_argument("sdk_dir", nargs="?", default="")
    ap.add_argument("--jobs", type=int, default=0, help="parts at a time")
    ap.add_argument("--only", default="", help="only the parts whose name matches this (and the ones they need)")
    ap.add_argument("--list", action="store_true", help="name the parts, run nothing")
    ap.add_argument("--no-cache", action="store_true", help="compile every source")
    a = ap.parse_args()
    say = lambda *t: print(*t, flush=True)
    source = os.path.abspath(a.list_file)
    here = os.path.dirname(source) + "\\"
    with open(source, encoding="mbcs") as f:
        header, parts, footer = parse(f.read())
    steps = plan(parts)
    if a.list:
        for p in parts:
            why = ["quiet" if p.quiet else "alone"] if p.alone else []
            why += ["with part %d" % p.group.number] if p.group is not p else []
            why += ["after part %d" % n for n in sorted({q.number for q in p.takes.values()})]
            say("%3d %s%s" % (p.number, p.name, " [%s]" % ", ".join(why) if why else ""))
        return 0
    chosen = [p for p in parts if re.search(a.only, p.name, re.I)] if a.only else parts
    if not chosen:
        raise SystemExit("run_parts: no part matches " + a.only)
    wanted, more = {s for p in chosen for s in p.steps}, True
    while more:     # what they need
        extra = {x for s in wanted for x in s.after} | {x for s in wanted for x in s.part.steps}
        more = not extra <= wanted
        wanted |= extra
    steps = [s for s in steps if s in wanted]
    running_parts = [p for p in parts if p.steps[0] in wanted]

    started = time.time()
    children = set()
    family = Family()
    if not family.ok:
        say("-- (no Windows job: a run stopped by force may leave programs behind)")
    scratch = tempfile.mkdtemp(prefix="oht_")
    held = None
    try:
        # the header, once
        env = dict(os.environ)
        setup, after = os.path.join(scratch, "header.cmd"), os.path.join(scratch, "header.env")
        write_cmd(setup, ["@echo off"] + header + ['set > "%s"' % after, "exit /b 0"], here)
        with open(os.path.join(scratch, "header.log"), "w+b") as log:
            rc = run_cmd(setup, [a.sdk_dir] if a.sdk_dir else [], env, log, children)
            log.seek(0)
            sys.stdout.buffer.write(log.read())
            sys.stdout.flush()
        if rc or not os.path.exists(after):
            say("FAIL: the set-up before the first part (exit code %d)" % rc)
            return 1
        env = read_env(after)
        out = env.get("OUT")
        if not out or not env.get("LLVM_BIN"):
            say("FAIL: the set-up before the first part sets no OUT or no LLVM_BIN")
            return 1
        out = os.path.abspath(out)
        held = Lock(os.path.join(out, "run_parts.lock"))
        if not held.take():
            say("FAIL: another run of these tests is going on in this checkout (%s)" % out)
            held = None
            return 1
        folders = os.path.join(out, "parts")
        shutil.rmtree(folders, ignore_errors=True)
        if os.path.exists(folders) and any(files for _, _, files in os.walk(folders)):
            say("FAIL: %s has files in use (a test program still running?)" % folders)
            return 1
        env["HOD_TESTS_REPO"] = os.path.abspath(env.get("REPO") or os.path.join(here, "..", "..", ".."))
        cache = os.environ.get("HOD_TESTS_CACHE") or os.path.join(tempfile.gettempdir(), "openhod_test_objs")
        env["HOD_TESTS_CACHE"] = "" if a.no_cache else cache
        if env.get("SDK"):
            env["PATH"] = os.path.join(os.path.abspath(env["SDK"]), "bin") + ";" + env.get("PATH", "")
        # `python` is this interpreter, not the Windows app alias for it (what that starts leaves the family)
        env["PATH"] = os.path.dirname(sys.executable) + ";" + env.get("PATH", "")
        clang = '"%s\\clang-cl.exe"' % env["LLVM_BIN"]
        through = '"%s" -I -S "%s" %s' % (sys.executable, os.path.join(HERE, "cxx_cache.py"), clang)
        ends = '"%s" -I "%s" ' % (sys.executable, os.path.join(HERE, "end_line.py"))
        for k, v in env.items():
            if v.lower().startswith(clang.lower()):     # (CXX: the compiler and its flags)
                env[k] = through + v[len(clang):]
        env["HOD_TESTS_NAMES"] = os.path.join(scratch, "names.json")
        env["HOD_TESTS_COUNT"] = os.path.join(scratch, "count")
        os.mkdir(env["HOD_TESTS_COUNT"])
        places = cxx_cache.Places(env["HOD_TESTS_REPO"], "")
        folders_in = [os.path.join(env["HOD_TESTS_REPO"], "src")]
        folders_in += [os.path.join(os.path.abspath(env[v]), "include") for v in ("SDK", "GNS_OUT") if env.get(v)]
        with open(env["HOD_TESTS_NAMES"], "w", encoding="utf-8") as f:
            json.dump(cxx_cache.index(folders_in, places), f)
        jobs = max(1, a.jobs or default_jobs())
        say("%s: %d parts%s, %d at a time, %s" % (os.path.relpath(source, env["HOD_TESTS_REPO"]), len(running_parts),
            " of %d (--only: NOT the whole suite)" % len(parts) if len(running_parts) < len(parts) else "", jobs,
            "every source compiled" if a.no_cache else "objects kept in " + cache))

        change = threading.Condition()

        def work(s):
            p = s.part
            why, from_here = None, 0
            t0 = time.time()
            log_path = os.path.join(scratch, "%03d.log" % p.number)
            try:
                folder = os.path.join(folders, "%03d" % p.group.number)
                temp = os.path.join(scratch, "%03d" % p.number)
                os.makedirs(folder, exist_ok=True)
                os.makedirs(temp, exist_ok=True)
                mine = dict(env, OUT=folder, TEMP=temp, TMP=temp)
                if s is not p.steps[0]:
                    mine.update(p.steps[p.steps.index(s) - 1].env)
                for var, q in s.takes.items():
                    mine.pop(var, None)
                    if var in q.env:
                        mine[var] = q.env[var]
                n = p.steps.index(s)
                script, dump = (os.path.join(scratch, "%03d_%d.%s" % (p.number, n, e)) for e in ("cmd", "env"))
                write_cmd(script, ["@echo off", "setlocal"] + [PROGRAM.sub(lambda m: m.group(1) + ends, l.replace(CLANG, through)) for l in s.lines]
                          + ['set > "%s"' % dump, "exit /b 0"], here)
                if os.path.exists(dump):     # (of a first try)
                    os.remove(dump)
                with open(log_path, "ab") as log:
                    if s.again:
                        log.write(b"-- it ran out of memory; once more, alone:\r\n")
                        log.flush()
                    from_here = os.path.getsize(log_path)
                    rc = run_cmd(script, [], mine, log, children, ALONE_LIMIT if s.alone else None)
                if rc is None:
                    why = "stopped after %.0f s" % ALONE_LIMIT
                elif rc:
                    why = "exit code %d" % rc
                elif not os.path.exists(dump):
                    why = "it left before its last line"
                else:
                    s.env = read_env(dump)
                    if s is p.steps[-1] and not p.silent:
                        with open(log_path, "rb") as log:
                            said = log.read().partition(b"\n")[2]       # (after its heading)
                        if not end_line.is_result(end_line.last_line(said)):
                            why = "its output does not end with a result"
            except Exception as e:    # (never a part lost without a word)
                why = "run_parts: %r" % e
            if why and not s.again and ran_out(log_path, from_here):
                with change:
                    p.seconds += time.time() - t0
                    s.again = s.alone = True
                    s.state = "waiting"
                    say("-- part %d ran out of memory: it runs again alone (%s)" % (p.number, p.name[:60]))
                    change.notify_all()
                return
            with change:
                p.seconds += time.time() - t0
                p.failed = p.failed or why
                s.state = "failed" if why else "done"
                if why or s is p.steps[-1]:
                    show(p, log_path)
                change.notify_all()

        def ran_out(log_path, start):
            try:
                with open(log_path, "rb") as f:
                    f.seek(start)
                    return bool(NO_MEMORY.search(f.read()))
            except OSError:
                return False

        def show(p, log_path=None):
            if log_path and os.path.exists(log_path):
                with open(log_path, "rb") as f:
                    p.log = f.read()
            if not p.log:
                p.log = ("== %s\r\n" % p.name).encode("mbcs", "replace")
            sys.stdout.buffer.write(p.log if p.log.endswith(b"\n") else p.log + b"\r\n")
            say("   [part %d %s, %.1f s]" % (p.number, "FAIL: " + p.failed if p.failed else "ok", p.seconds))

        # shared by every checkout's run: alone (one run at a time), quiet (held: start nothing), busy (a byte per run with
        # parts running)
        alone_lock, quiet_lock, busy_lock = (Lock(os.path.join(tempfile.gettempdir(), "openhod_tests_%s.lock" % n))
                                             for n in ("alone", "quiet", "busy"))
        alone_held = quiet_held = False
        busy_at = quiet_since = held_up = None
        told, waits = time.time(), False
        with change:
            while True:
                for s in steps:
                    if s.state == "waiting" and any(x.state in ("failed", "skipped") for x in s.after):
                        s.state = "skipped"
                        if not s.part.failed:
                            bad = next(x for x in s.after if x.state in ("failed", "skipped"))
                            s.part.failed = "not run, it needs part %d" % bad.part.number
                            show(s.part)
                now = [s for s in steps if s.state == "running"]
                ready = [s for s in steps if s.state == "waiting" and all(x.state == "done" for x in s.after)]
                if not now and busy_at is not None:
                    busy_lock.drop(busy_at)
                    busy_at = None
                if quiet_held and not now:
                    quiet_lock.drop()
                    quiet_held = False
                if not now and not ready:
                    break
                go = None
                if not any(s.alone for s in now) and len(now) < jobs:
                    go = next((s for s in ready if not s.alone), None)
                    if go and busy_at is None:      # (first be seen, then look: a quiet part can't start in between)
                        busy_at = next((i for i in range(BUSY) if busy_lock.take(i)), None)
                    if go and not quiet_lock.free():
                        if held_up is None:
                            held_up = time.time()
                            say("-- waiting: another checkout measures time")
                        if time.time() - held_up < QUIET_WAIT:
                            go = None
                            if not now and busy_at is not None:     # (it waits: nothing of this run is in the way)
                                busy_lock.drop(busy_at)
                                busy_at = None
                    elif go:
                        held_up = None
                    if go and now and free_memory() < MEMORY_FLOOR + PER_JOB * sum(time.time() - s.began < 8 for s in now):
                        go = None
                    elif not go and not now and ready and all(s.alone for s in ready):
                        if not alone_held:
                            alone_held = alone_lock.take()
                            if not alone_held and not waits:
                                waits = True
                                say("-- the parts that run alone wait: another checkout is running its own")
                        if alone_held:
                            go = min(ready, key=lambda s: s.part.quiet)
                            if go.part.quiet:
                                quiet_since = quiet_since or time.time()
                                quiet_held = quiet_lock.take()
                                if not quiet_held or (not busy_lock.free(BUSY) and time.time() - quiet_since < 180):
                                    go = None
                                else:
                                    quiet_since = None
                if go:
                    go.state, go.began = "running", time.time()
                    threading.Thread(target=work, args=(go,), daemon=True).start()
                    continue
                change.wait(1.0)
                if time.time() - told > 60:
                    told = time.time()
                    say("-- %d s: %d of %d parts done; running: %s" % (told - started,
                        sum(all(s.state not in ("waiting", "running") for s in p.steps) for p in running_parts), len(running_parts),
                        ", ".join("%d %s" % (s.part.number, s.part.name[:40]) for s in steps if s.state == "running") or "none"))
        if alone_held:
            alone_lock.drop()
        lost = [p for p in running_parts if not p.failed and any(s.state != "done" for s in p.steps)]
        for p in lost:
            p.failed = "never ran"
        failed = [p for p in running_parts if p.failed]
        slow = sorted(running_parts, key=lambda p: -p.seconds)[:5]
        say("slowest: " + ", ".join("%d %s %.0f s" % (p.number, p.name[:30], p.seconds) for p in slow))
        count = os.listdir(env["HOD_TESTS_COUNT"])
        say("sources: %d compiled, %d objects taken from the cache" % (
            sum(n.startswith("compiled") for n in count), sum(n.startswith("kept") for n in count)))
        again = [p for p in running_parts if any(s.again for s in p.steps)]
        if again:
            say("ran out of memory, then ran again alone: " + ", ".join("%d %s (%s)" % (
                p.number, p.name[:40], "FAIL" if p.failed else "ok") for p in again))
        if not a.no_cache:
            trim_cache(cache)
        if failed:
            say("\n%d of %d parts FAILED (%.0f s):" % (len(failed), len(running_parts), time.time() - started))
            for p in failed:
                say("FAIL part %d: %s (%s)" % (p.number, p.name, p.failed))
                for l in p.log.decode("mbcs", "replace").splitlines()[-12:]:
                    say("     | " + l)
            return 1
        say("%d of %d parts ok (%.0f s)" % (len(running_parts), len(parts), time.time() - started))
        if len(running_parts) == len(parts):
            for l in footer:
                if re.match(r"echo ", l, re.I):
                    say(l[5:])
        return 0
    finally:
        for p in list(children):      # (stopped by hand: take the programs along)
            end_tree(p)
        if held:
            held.drop()
        shutil.rmtree(scratch, ignore_errors=True)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("run_parts: stopped", flush=True)
        sys.exit(1)
