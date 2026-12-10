"""Throw-away-repo tests for tools/todo_check.py part 1 (ledgers, trailers, pointers).

    py -3 -I tools/test_todo_check.py

Makes a temp git repo, never touches this checkout.
"""
import os, subprocess, sys, tempfile, importlib.util

SRC = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "todo_check.py")
spec = importlib.util.spec_from_file_location("todo_check", SRC)
tc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tc)

d = tempfile.mkdtemp()
def w(rel, text):
    p = os.path.join(d, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        f.write(text)

w("docs/start_here/TASKS.md", """# Tasks
## proxy
| ID | Area | Pri | Status | Task | Done when | Links |
|---|---|---|---|---|---|---|
| T-proxy-bounded-waits | proxy | 2 | open | waits | suites pass | x |
| T-proxy-old-thing | proxy | 3 | done 2026-12-06 | old | - | - |
| T-proxy-dup | proxy | 3 | open | a | - | - |
## editor
| ID | Area | Pri | Status | Task | Done when | Links |
|---|---|---|---|---|---|---|
| T-proxy-dup | editor | 3 | open | b | - | - |
""")
w("docs/research/TEST_STATUS_INDEX.md", """# Test status index
| ID | Area | Release | Feature | Status | Evidence | Still not covered |
|---|---|---|---|---|---|---|
| C-api-textures | api | Unreleased | textures | offline-proven; owed (game) | x | in game |
| C-api-last-stop | api | Unreleased | last stop | PASS | x | - |
| C-api-regress | api | Unreleased | regress | FAIL (open) | x | all |
""")
w("docs/research/proxy_notes/KNOWN_BUGS.md", """# Known bugs
## Open
- **B-proxy-sf-level** SF_LEVEL always refused
### Loader
- **B-loader-sub-open** open under a sub-heading
## Accepted limits
- **B-loader-mlscv-symbols** symbols move
""")
w("docs/start_here/TASKS_HISTORY.md", """# Tasks history
| ID | Pri | Status | Task | Done when | Links |
|---|---|---|---|---|---|
| T-proxy-swept | 2 | done 2026-12-01 | old | - | - |
""")
w("docs/research/proxy_notes/KNOWN_BUGS_HISTORY.md", "# History\n## Fixed\n- **B-proxy-fixed** fixed in abc\n")
with open(os.path.join(d, "docs/start_here/TASKS.md"), "a", encoding="utf-8") as f:
    f.write("| T-proxy-reopened | proxy | 2 | open | again | - | - |\n")
w("docs/start_here/PROXY_START_HERE.md", "Open: T-proxy-old-thing still owed.\nSee T-proxy-nonexistent-x.\nDone: C-api-last-stop.\n")
w("docs/start_here/enemy_maker_scripts/owed-game-tests.md", "# owed\n1. (tested: PASS) a\n2. b\n")
run = lambda *a: subprocess.run(["git", "-C", d] + list(a), capture_output=True, text=True, check=True)
run("init", "-q"); run("config", "user.email", "t@t"); run("config", "user.name", "t")
run("add", "-A"); run("commit", "-q", "-m", "work\n\nCloses: T-proxy-bounded-waits\nChecked: C-api-textures PARTIAL\n"
                      "Fixes: B-nope-missing-id\nChecked: C-api-regress PASS\nFixes: B-loader-sub-open")
run("commit", "-q", "--allow-empty", "-m", "pass\n\nChecked: C-api-textures PASS")
run("commit", "-q", "--allow-empty", "-m", "regression\n\nChecked: C-api-regress FAIL")
run("commit", "-q", "--allow-empty", "-m", "swept\n\nCloses: T-proxy-swept\nFixes: B-proxy-fixed\nCloses: T-proxy-reopened")
run("commit", "-q", "--allow-empty", "-m", "reopen\n\nReopens: T-proxy-reopened")
tc.ROOT = d
flags = tc.ledger_report("10.years", None)
print("\n".join(flags))
want = ["DUPLICATE T-proxy-dup", "STALE T-proxy-bounded-waits", "STALE C-api-textures", "UNKNOWN ID B-nope-missing-id",
        "DANGLING T-proxy-nonexistent-x", "POINTER T-proxy-old-thing", "STALE B-loader-sub-open"]
bad = [x for x in want if not any(f.startswith(x) for f in flags)]
extra = [f for f in flags if any(k in f for k in ("C-api-last-stop", "B-proxy-sf-level", "T-proxy-swept", "B-proxy-fixed",
                                                   "T-proxy-reopened", "C-api-regress"))]
if tc.task_state("**done 2026-12-06**") != "closed":
    bad.append("bold done status")
stale_textures = [f for f in flags if f.startswith("STALE C-api-textures")]
print("missing:", bad, "unexpected:", extra, "textures stale count:", len(stale_textures))
tc.show_open("proxy")
# legacy part 2: live before the freeze, skipped after it (a "**Frozen" line near the top)
if tc.owed_frozen():
    bad.append("not frozen yet, but owed_frozen() says so")
w("docs/start_here/enemy_maker_scripts/owed-game-tests.md",
  "# owed\n\n**Frozen 2026-12-06:** history.\n\n1. (tested: PASS) a\n2. b\n")
legacy = tc.legacy_report(None)
if not tc.owed_frozen() or len(legacy) != 1 or not legacy[0].startswith("("):
    bad.append("frozen owed file still reported: %r" % legacy)
w("docs/start_here/enemy_maker_scripts/owed-game-tests.md", "# owed\n" + "x\n" * 12 + "**Frozen late\n")
if tc.owed_frozen():
    bad.append("a Frozen line past line 10 counted")
print("missing (after legacy):", bad)
sys.exit(1 if bad or extra or len(stale_textures) != 1 else 0)
