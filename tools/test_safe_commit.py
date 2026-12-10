"""Throw-away-repo tests for tools/safe_commit.py (+ todo_check part 1 on the trailers it writes).

    py -3 -I tools/test_safe_commit.py

Makes a temp git repo, never touches this checkout. Design: docs/research/TODO_TRACKING.md section 4.
"""
import os
import shutil
import subprocess
import sys
import tempfile

TOOLS = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.abspath(__file__))
SC = os.path.join(TOOLS, "safe_commit.py")
PY = sys.executable
fails = []


def git(d, *a, env=None, check=True):
    r = subprocess.run(["git", "-C", d] + list(a), capture_output=True, env=env)
    if check and r.returncode:
        raise SystemExit("git %s: %s" % (a, r.stderr.decode()))
    return r.stdout.decode("utf-8", "replace").strip()


def sc(d, *a, env=None):
    r = subprocess.run([PY, "-I", SC] + list(a), cwd=d, capture_output=True, env=env)
    return r.returncode, r.stdout.decode("utf-8", "replace") + r.stderr.decode("utf-8", "replace")


def wb(d, rel, data):
    p = os.path.join(d, rel)
    os.makedirs(os.path.dirname(p) or d, exist_ok=True)
    with open(p, "wb") as f:
        f.write(data)


def rb(d, rel):
    with open(os.path.join(d, rel), "rb") as f:
        return f.read()


def expect(name, cond, info=""):
    print(("ok   " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)
        if info:
            print("     " + info.replace("\n", "\n     ")[:1500])


d = tempfile.mkdtemp(prefix="sc_")
git(d, "init", "-q", "-b", "main")
git(d, "config", "user.email", "t@t")
git(d, "config", "user.name", "t")
git(d, "config", "core.autocrlf", "false")
os.makedirs(os.path.join(d, "tools"))
shutil.copy(os.path.join(TOOLS, "todo_check.py"), os.path.join(d, "tools", "todo_check.py"))
wb(d, ".gitignore", b"work/\n")
wb(d, "a.txt", b"alpha\n")
wb(d, "CHANGELOG.md", b"# Changelog\r\n\r\n## Unreleased\r\n\r\n- old line\r\n\r\n## 1.0\r\n\r\n- first\r\n")
wb(d, "big.txt", b"".join(b"line %d\n" % i for i in range(100)))
wb(d, "lf.txt", b"one\ntwo\nthree\n")
git(d, "add", "-A")
git(d, "commit", "-q", "-m", "init")

# 1. plain --file commit; the shared index entry is refreshed
wb(d, "a.txt", b"alpha\nbeta\n")
rc, o = sc(d, "-m", "Add beta", "--file", "a.txt", "--trailer", "Co-Authored-By: T <t@t>")
expect("file commit", rc == 0 and "COMMITTED" in o, o)
expect("message + trailer", git(d, "log", "-1", "--format=%B").strip().endswith("Co-Authored-By: T <t@t>"))
expect("shared index refreshed", git(d, "status", "--porcelain", "--", "a.txt") == "", git(d, "status", "--porcelain"))

# 2. race: another commit lands between our commit-tree and update-ref
racer = os.path.join(d, "..", "racer_%d.py" % os.getpid())
with open(racer, "w") as f:
    f.write("import os,subprocess\nd=%r\nidx=os.path.join(d,'.git','index.racer')\n"
            "env=dict(os.environ,GIT_INDEX_FILE=idx)\n"
            "g=lambda *a,**k: subprocess.run(['git','-C',d]+list(a),capture_output=True,**k).stdout.decode().strip()\n"
            "open(os.path.join(d,'other.txt'),'w').write('theirs\\n')\n"
            "base=g('rev-parse','main')\ng('read-tree',base,env=env)\ng('update-index','--add','other.txt',env=env)\n"
            "t=g('write-tree',env=env)\nc=subprocess.run(['git','-C',d,'commit-tree',t,'-p',base,'-m','racer'],"
            "capture_output=True).stdout.decode().strip()\ng('update-ref','refs/heads/main',c,base)\nos.remove(idx)\n" % d)
wb(d, "a.txt", b"alpha\nbeta\ngamma\n")
env = dict(os.environ, SAFE_COMMIT_TEST_RACE='"%s" -I "%s"' % (PY, racer))
rc, o = sc(d, "-m", "Add gamma", "--file", "a.txt", env=env)
log = git(d, "log", "--format=%s", "-3")
expect("race: retried and committed", rc == 0 and "branch moved" in o and "COMMITTED" in o, o)
expect("race: racer's commit kept under ours", log.splitlines()[:2] == ["Add gamma", "racer"], log)
expect("race: racer's file in the tip tree", git(d, "show", "main:other.txt") == "theirs")
expect("race: our change in the tip tree", git(d, "show", "main:a.txt").endswith("gamma"))

# 3. --grep-hunks on a CRLF file: two sessions' lines added at one spot, another change elsewhere
cl = rb(d, "CHANGELOG.md")
cl = cl.replace(b"## Unreleased\r\n\r\n", b"## Unreleased\r\n\r\n- MINE: todo tracking\r\n- theirs: proxy waits\r\n")
cl = cl.replace(b"- first\r\n", b"- first (edited by them)\r\n")
wb(d, "CHANGELOG.md", cl)
rc, o = sc(d, "-m", "Changelog line", "--grep-hunks", "CHANGELOG.md=MINE")
expect("grep-hunks: a block with my line and an unmatched one is refused and shown",
       rc == 2 and "--whole-hunks" in o and "--line-only" in o and "? - theirs: proxy waits" in o
       and "+ - MINE: todo tracking" in o, o)
rc, o = sc(d, "-m", "Changelog line", "--grep-hunks", "CHANGELOG.md=MINE", "--line-only")
staged = git(d, "show", "main:CHANGELOG.md")
expect("grep-hunks: committed", rc == 0, o)
expect("grep-hunks: only my line", "MINE" in staged and "theirs" not in staged and "edited by them" not in staged,
       staged)
expect("grep-hunks: CRLF kept", b"- MINE: todo tracking\r\n" in subprocess.run(
    ["git", "-C", d, "show", "main:CHANGELOG.md"], capture_output=True).stdout)
expect("grep-hunks: working file untouched", rb(d, "CHANGELOG.md") == cl)
expect("grep-hunks: their lines still uncommitted", "theirs" in git(d, "diff", "main", "--", "CHANGELOG.md"))
expect("grep-hunks: report says others left", "left uncommitted" in o, o)
rc, o = sc(d, "--list-changes", "CHANGELOG.md")
expect("list-changes shows the others", rc == 0 and "theirs" in o and "edited by them" in o, o)

# 4. removal guard
wb(d, "big.txt", b"line 0\n")
rc, o = sc(d, "-m", "Oops", "--file", "big.txt")
expect("removal guard refuses", rc == 2 and "loses 99 lines" in o, o)
rc, o = sc(d, "-m", "Shrink big", "--file", "big.txt", "--allow-removals", "99", "--dry-run")
expect("removal guard: --allow-removals + dry run", rc == 0 and "DRY RUN" in o, o)
expect("dry run commits nothing", git(d, "log", "-1", "--format=%s") == "Changelog line")
wb(d, "big.txt", b"".join(b"line %d\n" % i for i in range(100)))

# 4b. append-only log: a copy that lost another session's lines
cl_head = subprocess.run(["git", "-C", d, "show", "main:CHANGELOG.md"], capture_output=True).stdout
wb(d, "CHANGELOG.md", cl_head.replace(b"- old line\r\n", b"- my new line\r\n").replace(b"- first\r\n", b""))
rc, o = sc(d, "-m", "Log loss", "--file", "CHANGELOG.md")
expect("append-only guard refuses a net loss", rc == 2 and "only grows" in o, o)
rc, o = sc(d, "-m", "Log line", "--grep-hunks", "CHANGELOG.md=my new line", "--dry-run")
expect("grep-hunks: my line where a lost line was is unclear", rc == 2 and "--allow-mixed" in o, o)
rc, o = sc(d, "-m", "Log line", "--grep-hunks", "CHANGELOG.md=my new line", "--allow-mixed", "--dry-run")
expect("grep-hunks --allow-mixed keeps both lost lines", rc == 0 and "+1 -0" in o, o)
wb(d, "CHANGELOG.md", cl)

# 5. line-ending guard
wb(d, "lf.txt", b"one\r\ntwo\r\nthree\r\nfour\r\n")
rc, o = sc(d, "-m", "CRLF", "--file", "lf.txt")
expect("eol guard refuses", rc == 2 and "line endings" in o, o)
wb(d, "lf.txt", b"one\ntwo\nthree\n")

# 6. gitignored new file
wb(d, "work/notes.md", b"x\n")
rc, o = sc(d, "-m", "Ignored", "--file", "work/notes.md")
expect("ignored file refused", rc == 2 and "gitignored" in o, o)

# 7. nothing to commit; patch that does not apply; detached HEAD below
rc, o = sc(d, "-m", "Nothing", "--file", "a.txt")
expect("nothing to commit -> 1", rc == 1, o)
pf = os.path.join(d, "..", "bad_%d.diff" % os.getpid())
with open(pf, "w") as f:
    f.write("--- a/a.txt\n+++ b/a.txt\n@@ -1,2 +1,2 @@\n-nope\n+yes\n zzz\n")
rc, o = sc(d, "-m", "Bad patch", "--patch", pf)
expect("bad patch refused", rc == 2 and "does not apply" in o, o)

# 8. a good patch
wb(d, "lf.txt", b"one\ntwo\nthree\nfour\n")
pd = subprocess.run(["git", "-C", d, "diff", "main", "--", "lf.txt"], capture_output=True).stdout
with open(pf, "wb") as f:
    f.write(pd)
wb(d, "lf.txt", b"one\ntwo\nthree\nfour\nfive (not in the patch)\n")
rc, o = sc(d, "-m", "Patch four", "--patch", pf)
expect("good patch committed", rc == 0 and git(d, "show", "main:lf.txt").splitlines()[-1] == "four", o)

# 9. the shared index holds someone's staged junk: it must not ride along
wb(d, "junk.txt", b"junk\n")
git(d, "add", "junk.txt")
wb(d, "a.txt", b"alpha\nbeta\ngamma\ndelta\n")
rc, o = sc(d, "-m", "Delta", "--file", "a.txt")
expect("shared-index junk not committed", rc == 0 and "junk.txt" not in git(d, "show", "--stat", "main"), o)

# 10. ledger trailers
wb(d, "docs/start_here/TASKS.md", b"# Tasks\n\n## proxy\n\n| ID | Pri | Status | Task | Done when | Links |\n"
   b"|---|---|---|---|---|---|\n| T-proxy-waits | 2 | open | waits | tests | - |\n")
wb(d, "docs/research/TEST_STATUS_INDEX.md", b"# Index\n\n| ID | Release | Feature | Status | Evidence | Still not covered |\n"
   b"|---|---|---|---|---|---|\n| C-proxy-waits-boot | Unreleased | waits | owed (game) | - | boot |\n")
rc, o = sc(d, "-m", "Ledgers", "--file", "docs/start_here/TASKS.md", "--file", "docs/research/TEST_STATUS_INDEX.md")
expect("ledgers committed", rc == 0, o)
wb(d, "a.txt", b"alpha\nbeta\ngamma\ndelta\nwaits\n")
rc, o = sc(d, "-m", "Waits", "--file", "a.txt", "--closes", "T-proxy-waits")
expect("--closes refused while the row is open", rc == 2 and "still shows it open" in o, o)
t = rb(d, "docs/start_here/TASKS.md").replace(b"| 2 | open |", b"| 2 | done 2026-12-06 |")
wb(d, "docs/start_here/TASKS.md", t)
rc, o = sc(d, "-m", "Waits", "--file", "a.txt", "--file", "docs/start_here/TASKS.md", "--closes", "T-proxy-waits")
expect("--closes with the row closed", rc == 0 and "Closes: T-proxy-waits" in git(d, "log", "-1", "--format=%B"), o)
wb(d, "a.txt", b"alpha\nbeta\ngamma\ndelta\nwaits\nmore\n")
rc, o = sc(d, "-m", "Check", "--file", "a.txt", "--checked", "C-proxy-waits-boot PASS")
expect("--checked refused when the row is owed", rc == 2, o)
rc, o = sc(d, "-m", "x", "--file", "a.txt", "--closes", "T-nope-missing")
expect("--closes unknown id refused", rc == 2 and "no ledger row" in o, o)
idx_md = rb(d, "docs/research/TEST_STATUS_INDEX.md")
wb(d, "docs/research/TEST_STATUS_INDEX.md", idx_md.replace(b"owed (game)", b"NOT PASS (boot hangs)"))
rc, o = sc(d, "-m", "Check", "--file", "a.txt", "--file", "docs/research/TEST_STATUS_INDEX.md",
           "--checked", "C-proxy-waits-boot PASS")
expect("--checked refuses a row that says NOT PASS", rc == 2 and "does not say PASS" in o, o)
wb(d, "docs/research/TEST_STATUS_INDEX.md", idx_md)
# todo_check part 1 on this repo: an open row closed by a trailer gets flagged
t = rb(d, "docs/start_here/TASKS.md").replace(b"done 2026-12-06", b"open")
wb(d, "docs/start_here/TASKS.md", t)
r = subprocess.run([PY, "-I", os.path.join(d, "tools", "todo_check.py"), "--since", "10.years"], capture_output=True)
o = r.stdout.decode()
expect("todo_check flags the re-opened row", "STALE T-proxy-waits" in o, o)
t = rb(d, "docs/start_here/TASKS.md").replace(b"| 2 | open |", b"| 2 | done 2026-12-06 |")
wb(d, "docs/start_here/TASKS.md", t)

# 12. names git would quote or glob: brackets, spaces, non-ASCII
for name in ("x[1].txt", "é ü.txt"):
    wb(d, name, b"special\n")
    rc, o = sc(d, "-m", "Name " + name, "--file", name)
    expect("special name %r committed" % name, rc == 0 and name in git(d, "-c", "core.quotepath=off", "ls-tree",
                                                                        "--name-only", "main"), o)
wb(d, "x1.txt", b"must not ride along\n")   # x[1].txt as a glob would match x1.txt
wb(d, "x[1].txt", b"special 2\n")
rc, o = sc(d, "-m", "Bracket again", "--file", "x[1].txt")
expect("brackets are literal", rc == 0 and "x1.txt" not in git(d, "show", "--stat", "main"), o)
os.remove(os.path.join(d, "x1.txt"))

# 13. paths and --msg-file relative to the caller's folder
wb(d, "sub/n.txt", b"in sub\n")
wb(d, "sub/msg.txt", b"From a subfolder\n\nBody line.\n")
rc, o = sc(os.path.join(d, "sub"), "--msg-file", "msg.txt", "--file", "n.txt")
expect("caller-relative path and msg file", rc == 0 and git(d, "log", "-1", "--format=%s") == "From a subfolder"
       and git(d, "show", "main:sub/n.txt") == "in sub", o)
wb(d, "sub/n.txt", b"in sub, again\n")
wb(d, "sub/msg16.txt", "UTF-16 message from PowerShell\r\n".encode("utf-16"))
rc, o = sc(os.path.join(d, "sub"), "--msg-file", "msg16.txt", "--file", "n.txt")
expect("UTF-16 msg file (PowerShell >)", rc == 0 and git(d, "log", "-1", "--format=%s") ==
       "UTF-16 message from PowerShell", o)
rc, o = sc(os.path.join(d, "sub"), "--msg-file", "missing.txt", "--file", "n.txt")
expect("missing msg file refused cleanly", rc == 2 and "Traceback" not in o, o)
os.remove(os.path.join(d, "sub", "msg16.txt"))

# 14. --install-hook: plain commits refused in the main checkout, worktrees and safe_commit unaffected
rc, o = sc(d, "--install-hook")
hook = os.path.join(d, ".git", "hooks", "pre-commit")
expect("hook installed", rc == 0 and os.path.isfile(hook) and b"\r\n" not in rb(d, ".git/hooks/pre-commit"), o)
wb(d, "plain.txt", b"plain\n")
git(d, "add", "plain.txt")
r = subprocess.run(["git", "-C", d, "commit", "-q", "-m", "plain"], capture_output=True)
expect("plain commit refused", r.returncode != 0 and b"REFUSED" in r.stderr, r.stderr.decode())
r = subprocess.run(["git", "-C", d, "commit", "-q", "-m", "plain"], capture_output=True,
                   env=dict(os.environ, HOD_ALLOW_PLAIN_COMMIT="1"))
expect("HOD_ALLOW_PLAIN_COMMIT=1 lets one through", r.returncode == 0, r.stderr.decode())
wt = os.path.join(os.path.dirname(d), "wt_%d" % os.getpid())
git(d, "worktree", "add", "-q", "-b", "wtb", wt)
wb(wt, "w.txt", b"in a worktree\n")
git(wt, "add", "w.txt")
r = subprocess.run(["git", "-C", wt, "commit", "-q", "-m", "wt"], capture_output=True)
expect("worktree commit passes the hook", r.returncode == 0, r.stderr.decode())
wb(d, "a.txt", b"alpha\nbeta\ngamma\ndelta\nwaits\nmore\nhooked\n")
rc, o = sc(d, "-m", "After hook", "--file", "a.txt")
expect("safe_commit unaffected by the hook", rc == 0, o)
rc, o = sc(d, "--install-hook")
expect("hook install is repeatable", rc == 0, o)
wb(d, ".git/hooks/pre-commit", b"#!/bin/sh\nexit 0\n")
rc, o = sc(d, "--install-hook")
expect("a foreign hook is not replaced", rc == 2 and "not ours" in o, o)
rc, o = sc(d, "--install-hook", "--force-hook")
expect("--force-hook replaces it", rc == 0, o)
git(d, "worktree", "remove", "--force", wt)

# 15. --grep-hunks when sessions changed neighbouring lines (select_changes on its own)
import importlib.util
import re
spec = importlib.util.spec_from_file_location("safe_commit_under_test", SC)
scm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scm)


def sel(base, work, rx):
    data, taken, left, unclear = scm.select_changes("".join(x + "\n" for x in base).encode(),
                                                    "".join(x + "\n" for x in work).encode(), re.compile(rx))
    return data.decode().splitlines(), taken, unclear


r = sel("A B C D".split(), "A C-mine D".split(), "C-mine")
expect("their removal next to my short edit: unclear", r[2], r)
r = sel("A B C D".split(), "A C-mine D".split(), "C-mine|^C$")
expect("matching my old line too: their removal stays", r[0] == "A B C-mine D".split() and not r[2], r)
r = sel("A B C D".split(), "A B-mine C-other D".split(), "B-mine|^B$")
expect("my edit above their edit: theirs left, order kept", r[0] == "A B-mine C D".split() and not r[2], r)
L = ["- line %d: the zombie pen holds one melee enemy for the test, wall %d" % (k, k) for k in range(4)]
mine = L[2].replace("melee enemy", "melee enemy (MINE)")
r = sel(L, [L[0], mine, L[3]], "MINE")
expect("an edit whose old text doesn't match: unclear", r[2], r)
r = sel(L, [L[0], mine, L[3]], "MINE|line 2:")
expect("long lines: their removal stays, my edit goes in", r[0] == [L[0], L[1], mine, L[3]] and not r[2], r)
theirs = L[2].replace("wall 2", "wall 2 moved")
mine = L[1].replace("melee enemy", "melee enemy (MINE)")
r = sel(L, [L[0], mine, theirs, L[3]], "MINE|line 1:")
expect("long lines: my edit above their edit", r[0] == [L[0], mine, L[2], L[3]] and not r[2], r)
R = ["| T-em-alpha | 2 | open | fix the pen walls |", "| T-em-beta | 2 | open | fix the pen walls |"]
r = sel(R, ["| T-em-beta | 2 | done 12-06 | fix the pen walls |"], "T-em-beta")
expect("an id regex edits its row; their row removal stays", r[0][0] == R[0] and "done" in r[0][1] and not r[2], r)
r = sel(["A", "X", "B"], ["A", "B"], "^X$")
expect("a removal is taken when its base line matches", r[0] == ["A", "B"], r)
T = ["| T-a-1 | open | write the parser for alpha files |", "| T-a-2 | open | write the parser for beta files |",
     "| T-a-3 | open | other |"]
r = sel(T, [T[0], "| T-a-7 | open | write the parser for delta files |", T[2]], "T-a-2")
expect("my row removal next to their new row: theirs left out", r[0] == [T[0], T[2]] and not r[2], r)
r = sel(T, [T[0], "| T-a-9 | open | write the parser for gamma files |", "| T-a-2 | done | reworked: see notes |",
            T[2]], "T-a-9")
expect("my new row next to their rewritten row: unclear", r[2], r)
r = scm.select_changes(b"x\ny", b"x\ny\nmine\n", re.compile("mine"))
expect("appending to a file without a last newline", r[0] == b"x\ny\nmine\n" and not r[3], r)
r = scm.select_changes(b"x\ny", b"x\nz\ny", re.compile("mine"))
expect("no last newline: nothing of mine, base unchanged", r[0] == b"x\ny" and r[1] == 0, r)
r = scm.select_changes(b"x\r\ny", b"x\r\nnew\r\n", re.compile("new"))
expect("allow-mixed bytes never glue a kept last line to the next", r[0] == b"x\r\ny\r\nnew\r\n" and r[3], r)
for base_b in (b"a\r\nprog 10%\rprog 100%\r\nz\r\n", b"one\r\r\ntwo\r\n", b"x\rmid\ny\n"):
    r = scm.select_changes(base_b, base_b + b"MINE new\n", re.compile("MINE"))
    expect("a lone CR inside a kept line stays as it was: %r" % base_b, r[0] == base_b + b"MINE new\n" and r[1] == 1, r)
r = scm.select_changes(b"a\nb\nc", b"a-MINE\nb\nc\nd\n", re.compile("MINE|^a$"))
expect("their append after an unterminated last line stays out, newline too", r[0] == b"a-MINE\nb\nc", r)

# 16. --allow-mixed, and the refusal it answers
wb(d, "mix.txt", b"A\nB\nC\nD\n")
rc, o = sc(d, "-m", "Mix base", "--file", "mix.txt")
wb(d, "mix.txt", b"A\nC-mine\nD\n")
rc, o = sc(d, "-m", "Mix", "--grep-hunks", "mix.txt=C-mine")
expect("unclear grep-hunks refused before committing", rc == 2 and "--allow-mixed" in o
       and git(d, "log", "-1", "--format=%s") == "Mix base", o)
rc, o = sc(d, "-m", "Mix", "--grep-hunks", "mix.txt=C-mine", "--allow-mixed")
expect("--allow-mixed keeps the base lines", rc == 0 and git(d, "show", "main:mix.txt").split() == "A B C C-mine D".split(), o)

# 17. a path typed in other case than the tracked one
wb(d, "Dir/File.txt", b"x\n")
rc, o = sc(d, "-m", "Dir", "--file", "Dir/File.txt")
wb(d, "Dir/File.txt", b"x\ny\n")
rc, o = sc(d, "-m", "Case", "--file", "dir/file.TXT")
expect("other case refused", rc == 2 and "only in case" in o, o)
wb(d, "Dir/new.txt", b"n\n")
rc, o = sc(d, "-m", "Case dir", "--file", "dir/new.txt")
expect("other case of a folder refused", rc == 2 and "only in case" in o, o)
rc, o = sc(d, "-m", "Case ok", "--file", "Dir/File.txt", "--file", "Dir/new.txt")
expect("tracked spelling commits", rc == 0, o)

# 18. the shared index is set to the tip, not to our commit (a late refresh must not stage a revert)
wb(d, "p.txt", b"one\n")
rc, o = sc(d, "-m", "P1", "--file", "p.txt", "--no-index-refresh")
ridx = os.path.join(d, ".git", "index.racer2")
renv = dict(os.environ, GIT_INDEX_FILE=ridx)
tip = git(d, "rev-parse", "main")
git(d, "read-tree", tip, env=renv)
blob = subprocess.run(["git", "-C", d, "hash-object", "-w", "--stdin"], input=b"one\ntwo (theirs)\n",
                      capture_output=True).stdout.decode().strip()
git(d, "update-index", "--cacheinfo", "100644,%s,p.txt" % blob, env=renv)
c2 = subprocess.run(["git", "-C", d, "commit-tree", git(d, "write-tree", env=renv), "-p", tip, "-m", "P2"],
                    capture_output=True).stdout.decode().strip()
git(d, "update-ref", "refs/heads/main", c2, tip)
os.remove(ridx)
expect("late refresh succeeds", scm.refresh_shared_index(d, "refs/heads/main", ["p.txt"]))
expect("late refresh: index entry is the tip's", git(d, "ls-files", "-s", "p.txt").split()[1] == blob,
       git(d, "ls-files", "-s", "p.txt"))
wb(d, "p.txt", b"one\ntwo (theirs)\n")

# 19. line endings: LF lines into a CRLF file refused; a file without a final newline is fine
cl_before = rb(d, "CHANGELOG.md")
wb(d, "CHANGELOG.md", cl_before.replace(b"## Unreleased\r\n\r\n", b"## Unreleased\r\n\r\n- LF line\n"))
rc, o = sc(d, "-m", "LF in CRLF", "--grep-hunks", "CHANGELOG.md=LF line")
expect("LF line in a CRLF file refused", rc == 2 and "line endings" in o, o)
wb(d, "CHANGELOG.md", cl_before)
wb(d, "nonl.txt", b"x\ny")
rc, o = sc(d, "-m", "No final newline", "--file", "nonl.txt")
wb(d, "nonl.txt", b"x\ny\nmine\n")
rc, o = sc(d, "-m", "Last line changed", "--file", "nonl.txt")
expect("a file without a final newline can change its last line", rc == 0, o)

# 20. --patch with a rename
wb(d, "r_old.txt", b"moving\n")
rc, o = sc(d, "-m", "R", "--file", "r_old.txt")
wb(d, "ren.patch", b"diff --git a/r_old.txt b/r_new.txt\nsimilarity index 100%\nrename from r_old.txt\n"
   b"rename to r_new.txt\n")
rc, o = sc(d, "-m", "Rename", "--patch", "ren.patch")
tree = git(d, "ls-tree", "--name-only", "main")
expect("rename patch commits both paths", rc == 0 and "r_new.txt" in tree and "r_old.txt" not in tree, o)
os.remove(os.path.join(d, "ren.patch"))
os.replace(os.path.join(d, "r_old.txt"), os.path.join(d, "r_new.txt"))

# 21. T-tools-safe-commit-partial-hunks: a new function where only its def line matches the regex
PY0 = b"import os\n\n\ndef a():\n    return 1\n"
wb(d, "f.py", PY0)
rc, o = sc(d, "-m", "f base", "--file", "f.py")
PY1 = PY0 + b"\n\ndef b_mine():\n    x = 2\n    return x\n"
wb(d, "f.py", PY1)
rc, o = sc(d, "-m", "f mine", "--grep-hunks", "f.py=b_mine")
expect("partial block in a .py: refused, nothing committed", rc == 2 and "? " in o and "x = 2" in o
       and git(d, "log", "-1", "--format=%s") == "f base", o)
rc, o = sc(d, "-m", "f mine", "--grep-hunks", "f.py=b_mine", "--line-only")
expect("--line-only that cuts the function: the compile check refuses", rc == 2 and "no longer compiles" in o
       and git(d, "log", "-1", "--format=%s") == "f base", o)
rc, o = sc(d, "-m", "f mine", "--grep-hunks", "f.py=b_mine", "--whole-hunks")
expect("--whole-hunks: the whole function goes in", rc == 0 and git(d, "show", "main:f.py").encode() == PY1.rstrip(b"\n"), o)
wb(d, "f.py", PY1 + b"\ndef half(:\n")
rc, o = sc(d, "-m", "f broken", "--file", "f.py", "--dry-run")
expect("a half-done .py via --file: refused", rc == 2 and "no longer compiles" in o and "f.py: line" in o, o)
rc, o = sc(d, "-m", "f broken", "--file", "f.py", "--dry-run", "--no-py-check")
expect("--no-py-check lets it through", rc == 0, o)
wb(d, "g.py", b"def bad(:\n")
rc, o = sc(d, "-m", "g broken base", "--file", "g.py", "--no-py-check")
wb(d, "g.py", b"def bad(:\n# a note\n")
rc, o = sc(d, "-m", "g note", "--file", "g.py", "--dry-run")
expect("a .py already broken at base is not this commit's doing: passes", rc == 0, o)
rc, o = sc(d, "-m", "x", "--grep-hunks", "f.py=half", "--whole-hunks", "--line-only")
expect("--whole-hunks with --line-only refused", rc == 2 and "exclude" in o, o)
wb(d, "f.py", PY1)
r = sel("A B C".split(), "A B-mine B-next C-theirs".split(), "B-mine|^B$")
expect("select_changes line mode: only the matching line", r[0] == "A B-mine C".split(), r)
data, taken, left, unclear = scm.select_changes(b"A\nB\nC\n", b"A\nB-mine\nB-next\nC\nD-other\n",
                                                re.compile("B-mine|^B$"), "whole")
expect("select_changes whole mode: the block with a match whole, a block without one left out",
       data == b"A\nB-mine\nB-next\nC\n" and taken == 1 and not unclear, repr((data, taken, unclear)))
data, taken, left, unclear = scm.select_changes(b"a\nb1\nb2\nc\n", b"a\nMINE\nc\n", re.compile("MINE"), "whole")
expect("whole mode: their removal next to my line is unclear, the bytes keep their lines",
       unclear and data == b"a\nb1\nb2\nMINE\nc\n" and "-b1" in left, repr((data, unclear, left)))
data, taken, left, unclear = scm.select_changes(b"a\nB-mine\nx\nc\n", b"a\nc\n", re.compile("B-mine"), "whole")
expect("whole mode: a removal takes only my base line", data == b"a\nx\nc\n" and not unclear, repr((data, unclear)))
data, taken, left, unclear = scm.select_changes(b"a\nB-mine\nc\n", b"a\nB-mine v2\nB-mine more\nc\n",
                                                re.compile("B-mine"), "whole")
expect("whole mode: my own lines replaced whole", data == b"a\nB-mine v2\nB-mine more\nc\n" and not unclear,
       repr(data))
expect("split_blocks: one partly matching block", [p[0] for p in scm.split_blocks(b"A\nB\nC\n",
       b"A\nB-mine\nB-next\nC\n", re.compile("B-mine"))] == [2])
expect("split_blocks: a block all mine is not partial", scm.split_blocks(b"A\nB\n", b"A\nB-mine\n",
       re.compile("mine")) == [])

# 11. detached HEAD
git(d, "checkout", "-q", "--detach")
rc, o = sc(d, "-m", "x", "--file", "a.txt")
expect("detached HEAD refused", rc == 2 and "detached" in o, o)
git(d, "checkout", "-q", "main")

for p in (racer, pf):
    try:
        os.remove(p)
    except OSError:
        pass
shutil.rmtree(d, ignore_errors=True)
print("%d failed" % len(fails))
sys.exit(1 if fails else 0)
