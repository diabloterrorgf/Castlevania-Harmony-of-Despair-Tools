"""safe_commit.py: commit your own changes from the shared checkout without the shared index, and without ever
reverting a commit that landed while you worked. Design: docs/research/TODO_TRACKING.md section 4.

    py -3 -I tools/safe_commit.py -m "Subject" [-m "Body paragraph" ...] [--msg-file F]
        [--file PATH ...]                  whole working file (files only you edit; new files)
        [--grep-hunks PATH=REGEX ...]      only the changes in PATH whose lines match REGEX (shared files)
        [--patch DIFF ...]                 a unified diff against HEAD (git diff output)
        [--delete PATH ...]                remove a tracked file
        [--closes T-x] [--checked "C-x PASS"] [--fixes B-x] [--drops ID] [--reopens ID]   (ledger trailers)
        [--trailer "Co-Authored-By: ..."]  extra trailer lines, kept last
        [--whole-hunks | --line-only]      --grep-hunks: whole changed blocks with a match / only the matching lines
        [--allow-removals N] [--allow-eol] [--allow-mixed] [--force-ignored] [--no-index-refresh] [--no-py-check]
        [--dry-run]
    py -3 -I tools/safe_commit.py --list-changes PATH     the changes in PATH against HEAD, numbered, with their lines
    py -3 -I tools/safe_commit.py --install-hook          a pre-commit hook that refuses plain `git commit` in the
                                                          main checkout (worktrees pass; HOD_ALLOW_PLAIN_COMMIT=1)

Paths, --patch and --msg-file are read relative to the folder you run it from (the repo root or any subfolder).

How it commits (each attempt): base = the branch tip now; a fresh private index read from base; your paths staged
into it; checks; a commit whose parent is base; `git update-ref <branch> <new> <base>`, which git refuses when the
branch moved since base. Then it starts again from the new tip (up to 6 attempts). The tree is always "base + your
changes", so a commit that landed meanwhile stays. The working tree is never touched. After the commit, the shared
index entries of the committed paths are set to the branch tip, so `git status` stays true for them.

--grep-hunks: a line is yours when it matches REGEX. Your matching new lines go in, your matching base lines come
out; lines that don't match stay as in base, so another session's added, removed or edited lines never go in. An
edit of your own line needs a REGEX that matches its old text too. Where your new lines meet changed base lines that
don't match (their removal, or your rewrite the regex misses), it refuses: match those base lines too, wait for the
other commit, or --allow-mixed (keeps those base lines and adds your lines next to them).
A changed block (a run of changed lines) whose new lines only partly match is refused and shown, since taking only
the matching lines cuts a function or an entry's next lines (2026-12-07/08: 3dea1491, ed1459bc): --whole-hunks takes
every changed block with a match whole, as in the working file; --line-only takes only the matching lines (the ?
lines are another session's, added at the same spot).

Checks before committing (each stops the commit): a path you did not name changed (cannot happen; asserted); a path
loses 40 or more lines and more than twice what it gains (--allow-removals N raises the limit); a file whose lines
all ended in LF (or all in CRLF) gets other endings (--allow-eol); an untracked path is gitignored (--force-ignored);
a new path differs from a tracked one only in case; a staged .py file no longer compiles where its base copy did
(only compiled, never run; --no-py-check); a ledger trailer does not match the staged ledger (--closes T-x
needs T-x done or dropped in the staged TASKS.md, and so on).
Exit codes: 0 committed (or dry run fine), 1 nothing to commit, 2 refused by a check or bad arguments, 3 the branch
kept moving or a patch no longer applies.
"""
import argparse
import difflib
import os
import random
import re
import subprocess
import sys
import time
import types

MAX_ATTEMPTS = 6
REMOVAL_LIMIT = 40
# Logs that only grow: a commit that takes more lines out of one than it puts in lost someone's lines (2026-12-01
# b6c65ab1, 153ac708; 12-04 df25bdfd put back CHANGELOG lines that commits from stale copies dropped).
APPEND_ONLY = re.compile(r"^(CHANGELOG\.md|docs/start_here/enemy_maker_scripts/game-test-results\.md|.*_HISTORY\.md)$")
LEDGER = {"T": "docs/start_here/TASKS.md", "C": "docs/research/TEST_STATUS_INDEX.md",
          "B": "docs/research/proxy_notes/KNOWN_BUGS.md"}
HISTORY = {"T": "docs/start_here/TASKS_HISTORY.md", "B": "docs/research/proxy_notes/KNOWN_BUGS_HISTORY.md"}


class Refused(Exception):
    def __init__(self, msg, code=2):
        super().__init__(msg)
        self.code = code


def run(args, cwd, env=None, inp=None, check=True, literal=True):
    """git with unquoted non-ASCII path output and literal pathspecs (a name like x[1].txt is not a glob).
    literal=False for the few commands that refuse that magic (check-ignore, which never globs anyway)."""
    e = dict(os.environ if env is None else env)
    if literal:
        e["GIT_LITERAL_PATHSPECS"] = "1"
    else:
        e.pop("GIT_LITERAL_PATHSPECS", None)
    r = subprocess.run(["git", "-c", "core.quotepath=off"] + args, cwd=cwd, env=e, input=inp, capture_output=True)
    if check and r.returncode != 0:
        raise Refused("git %s failed: %s" % (" ".join(args[:3]), r.stderr.decode("utf-8", "replace").strip()))
    return r


def out(args, cwd, env=None):
    return run(args, cwd, env).stdout.decode("utf-8", "replace").strip()


def repo_paths():
    top = run(["rev-parse", "--show-toplevel"], os.getcwd(), check=False)
    if top.returncode != 0:
        raise Refused("not inside a git checkout")
    root = top.stdout.decode("utf-8", "replace").strip()
    gitdir = out(["rev-parse", "--absolute-git-dir"], root)
    ref = run(["symbolic-ref", "-q", "HEAD"], root, check=False).stdout.decode().strip()
    if not ref:
        raise Refused("HEAD is detached: check out a branch first")
    return os.path.normpath(root), gitdir, ref


def rel(root, p):
    """A path as git wants it: relative to the repo root, forward slashes."""
    ap = os.path.normpath(p if os.path.isabs(p) else os.path.join(os.getcwd(), p))
    try:
        r = os.path.relpath(ap, root)
    except ValueError:   # another drive
        raise Refused("%s is outside the repository" % p)
    if r == ".." or r.startswith("..\\") or r.startswith("../"):
        raise Refused("%s is outside the repository" % p)
    return r.replace("\\", "/")


def read_blob(root, env, spec):
    r = run(["cat-file", "-p", spec], root, env, check=False)
    return r.stdout if r.returncode == 0 else None


def split_lines(data):
    """Lines with their endings, split at \\n only: a lone \\r stays inside its line (bytes.splitlines would split
    there, and the lines would no longer join back to the same bytes once one is changed)."""
    parts = data.split(b"\n")
    return [p + b"\n" for p in parts[:-1]] + ([parts[-1]] if parts[-1] else [])


def changes(base, work):
    """(base lines, work lines, difflib opcodes incl. 'equal') on lines with their endings. A last line without
    a newline is compared as if it had one, so appending to such a file is not a change of that line."""
    a = split_lines(base)
    b = split_lines(work)
    ka, kb = list(a), list(b)
    if ka and not ka[-1].endswith(b"\n"):
        ka[-1] += b"\r\n" if b"\r\n" in base else b"\n"
    if kb and not kb[-1].endswith(b"\n"):
        kb[-1] += b"\r\n" if b"\r\n" in work else b"\n"
    return a, b, difflib.SequenceMatcher(None, ka, kb, autojunk=False).get_opcodes()


def dec(line):
    return line.decode("utf-8", "replace").rstrip("\r\n")


def select_changes(base, work, rx, mode="line"):
    """mode "whole": every changed block with a matching line (new or base) goes in whole, as in the working file
    (--whole-hunks), except base lines that don't match: a block that would drop them is unclear (another session's
    removal?), and its bytes keep them (what --allow-mixed commits). mode "line": what follows.

    New content: base plus only your changes, the lines that match rx.

    In each changed block: base lines that match are removed (yours); the others stay as in base (another session's
    removal or edit is not yours to commit). New lines that match are added (yours); the others are left out. Your new
    lines go where your first removed line was. A block is unclear when your new lines meet base lines that stay and
    it can't be told whose change those are or where your lines go: no base line of the block matches, or lines that
    stay sit between your removed ones. So an edit of your own line needs a regex that matches its old text too.
    Returns (bytes, taken, left, unclear): taken counts the blocks with your changes; left lists the "+new" / "-base"
    lines left out; unclear lists (base line number, base lines, new lines). In unclear blocks the bytes keep the
    base lines and put your lines at your first removed line, or after the kept ones (what --allow-mixed commits)."""
    a, b, ops = changes(base, work)
    hit = lambda ln: bool(rx.search(dec(ln)))
    res, taken, left, unclear = [], 0, [], []
    for tag, i1, i2, j1, j2 in ops:
        if tag == "equal":   # base's copy: a last newline that came with another session's appended line stays out
            res += a[i1:i2]
            continue
        go, gn = a[i1:i2], b[j1:j2]
        om = [hit(x) for x in go]
        mine = [x for x in gn if hit(x)]
        if mode == "whole" and (mine or any(om)):
            taken += 1
            if not go or all(om):   # (a pure insert, or only base lines of yours replaced)
                res += gn
                continue
            if not gn:   # (a removal: yours go, the others stay, as in line mode)
                res += [x for x, v in zip(go, om) if not v]
                left += ["-" + dec(x) for x, v in zip(go, om) if not v]
                continue
            # base lines your regex doesn't match would go: maybe another session's removal. Unclear, as in line
            # mode; --allow-mixed keeps them and puts your block at your first removed line (or after them)
            unclear.append((i1 + 1, [dec(x) for x in go], [dec(x) for x in gn]))
            left += ["-" + dec(x) for x, v in zip(go, om) if not v]
            placed = False
            for x, v in zip(go, om):
                if not v:
                    res.append(x)
                elif not placed:
                    res += gn
                    placed = True
            if not placed:
                res += gn
            continue
        left += ["+" + dec(x) for x in gn if not hit(x)] + ["-" + dec(x) for x, v in zip(go, om) if not v]
        gone = [k for k, v in enumerate(om) if v]
        if mine and go and (not gone or not all(om[gone[0]:gone[-1] + 1])):
            unclear.append((i1 + 1, [dec(x) for x in go], [dec(x) for x in gn]))
        placed = False
        for x, v in zip(go, om):
            if not v:
                res.append(x)
            elif not placed:
                res += mine
                placed = True
        if not placed:
            res += mine
        taken += bool(mine or gone)
    nl = b"\r\n" if b"\r\n" in base else b"\n"
    for k in range(len(res) - 1):   # only a file's unterminated last line, now followed by your lines
        if not res[k].endswith(b"\n"):
            res[k] += nl
    return b"".join(res), taken, left, unclear


def split_blocks(base, work, rx):
    """[(base line number, new lines)] of the changed blocks whose new lines are partly yours: some match rx and
    some don't. Line selection would commit only the matching ones, which cuts a multi-line change of yours (a
    function whose other lines don't match, an entry's continuation lines: 2026-12-07/08 commits 3dea1491 and
    ed1459bc left HEAD with a cut function) or, where another session added lines at the same spot, is right."""
    a, b, ops = changes(base, work)
    hit = lambda ln: bool(rx.search(dec(ln)))
    res = []
    for tag, i1, i2, j1, j2 in ops:
        gn = [hit(x) for x in b[j1:j2]]
        if tag != "equal" and any(gn) and not all(gn):
            res.append((i1 + 1, [dec(x) for x in b[j1:j2]], gn))
    return res


def py_syntax_errors(root, env, base, paths):
    """["path: line N: message"] for staged .py files that no longer compile, where base's copy did (or was new): a
    selection that cut a function, or a half-done working copy (T-tools-safe-commit-partial-hunks). Only compiled,
    never run or imported."""
    bad = []
    for p in sorted(paths):
        if not p.endswith(".py"):
            continue
        new = read_blob(root, env, ":" + p)
        if new is None:
            continue
        old = read_blob(root, None, "%s:%s" % (base, p))
        try:
            compile(new, p, "exec", dont_inherit=True)
        except (SyntaxError, ValueError) as e:
            if old is not None:
                try:
                    compile(old, p, "exec", dont_inherit=True)
                except (SyntaxError, ValueError):
                    continue   # (already broken at base: not this commit's doing)
            bad.append("%s: line %s: %s" % (p, getattr(e, "lineno", "?"), getattr(e, "msg", None) or e))
    return bad


def eol_style(data):
    crlf = data.count(b"\r\n")
    lf = data.count(b"\n") - crlf
    if crlf and lf:
        return "mixed"
    return "crlf" if crlf else "lf" if lf else "none"


def case_clashes(root, env, added):
    """Added paths whose name, or a folder on the way, is already staged with other case. On Windows both names
    are one file, and a tree that holds both can't be checked out there."""
    spell = {}
    for nm in run(["ls-files", "-z"], root, env).stdout.decode("utf-8", "replace").split("\0"):
        parts = nm.split("/") if nm else []
        for k in range(1, len(parts) + 1):
            s = "/".join(parts[:k])
            spell.setdefault(s.lower(), set()).add(s)
    bad = []
    for p in added:
        parts = p.split("/")
        for k in range(1, len(parts) + 1):
            s = "/".join(parts[:k])
            other = sorted(spell.get(s.lower(), set()) - {s})
            if other:
                bad.append("%s (tracked as %s)" % (s, other[0]))
                break
    return bad


def stage_blob(root, env, path, data, mode):
    blob = run(["hash-object", "-w", "--stdin"], root, inp=data).stdout.decode().strip()
    run(["update-index", "--add", "--cacheinfo", "%s,%s,%s" % (mode, blob, path)], root, env)


def tree_mode(root, base, path):
    r = out(["ls-tree", base, "--", path], root)
    return r.split()[0] if r else None


def load_todo_check(root, base):
    """todo_check as committed at base (a copy someone is editing may be half done); the working copy only while
    base has none."""
    p = os.path.join(root, "tools", "todo_check.py")
    src = read_blob(root, None, "%s:tools/todo_check.py" % base)
    if src is None:
        if not os.path.isfile(p):
            return None
        with open(p, "rb") as f:
            src = f.read()
    m = types.ModuleType("todo_check")
    m.__file__ = p
    exec(compile(src, p, "exec"), m.__dict__)
    return m


def ledger_records(tc, text, rel_path):
    """{id: [(open_state, status)]} for one staged ledger text."""
    recs = {}
    kind = "B" if rel_path.endswith("KNOWN_BUGS.md") or rel_path.endswith("KNOWN_BUGS_HISTORY.md") else None
    if kind == "B":
        for i, state, status in tc.bug_items(text, history=rel_path.endswith("_HISTORY.md")):
            recs.setdefault(i, []).append((state, status))
        return recs
    is_open = tc.task_state if "TASKS" in rel_path else tc.check_state
    hist = rel_path.endswith("_HISTORY.md")
    for n, row, section, line in tc.table_rows(text):
        m = tc.ID_RE.fullmatch(row.get("id", "").strip("`* "))
        if m:
            status = row.get("status", "")
            recs.setdefault(m.group(0), []).append(("closed" if hist else is_open(status), status))
    return recs


def check_trailers(root, env, a, base):
    want = []
    for i in a.closes:
        want.append(("Closes", i, None))
    for i in a.fixes:
        want.append(("Fixes", i, None))
    for i in a.drops:
        want.append(("Drops", i, None))
    for i in a.reopens:
        want.append(("Reopens", i, None))
    for c in a.checked:
        m = re.fullmatch(r"\s*(C-[a-z0-9]+(?:-[a-z0-9]+)+)\s+(PASS|PARTIAL|FAIL)\s*", c)
        if not m:
            raise Refused('--checked takes "C-<area>-<slug> PASS|PARTIAL|FAIL", got %r' % c)
        want.append(("Checked", m.group(1), m.group(2)))
    if not want:
        return []
    tc = load_todo_check(root, base)
    if tc is None:
        raise Refused("tools/todo_check.py is missing: ledger trailers can't be checked")
    staged = {}
    for k in ("T", "C", "B"):
        for p in [LEDGER[k]] + ([HISTORY[k]] if k in HISTORY else []):
            t = read_blob(root, env, ":" + p)
            if t is not None:
                for i, rs in ledger_records(tc, t.decode("utf-8", "replace"), p).items():
                    staged.setdefault(i, []).extend(rs)
    lines = []
    for kind, i, verdict in want:
        if not tc.ID_RE.fullmatch(i):
            raise Refused("%s: %r is not an id (T-/C-/B-<area>-<slug>)" % (kind, i))
        rs = staged.get(i)
        if not rs:
            raise Refused("%s %s: no ledger row has this id in the staged files" % (kind, i))
        states = {s for s, _ in rs}
        if kind in ("Closes", "Fixes", "Drops") and "open" in states:
            raise Refused("%s %s: the staged ledger still shows it open (%s). Close the row in this same commit."
                          % (kind, i, "; ".join(st for s, st in rs if s == "open")[:80]))
        if kind == "Fixes" and not i.startswith("B-"):
            raise Refused("Fixes takes a B- id")
        if kind == "Closes" and not i.startswith("T-"):
            raise Refused("Closes takes a T- id (checks: --checked, bugs: --fixes)")
        if kind == "Reopens" and "open" not in states:
            raise Refused("Reopens %s: the staged ledger does not show it open" % i)
        if kind == "Checked":
            if not i.startswith("C-"):
                raise Refused("Checked takes a C- id")
            says = [s for s, st in rs if re.search(r"(?<![A-Z])%s(?![A-Z])" % verdict, st.upper())
                    and not re.search(r"\bNOT\s+%s\b" % verdict, st.upper())]
            if not says:
                raise Refused("Checked %s %s: the staged row's status does not say %s" % (i, verdict, verdict))
            if verdict == "PASS" and all(s == "open" for s in says):
                raise Refused("Checked %s PASS: the staged row still reads open; close it in this commit" % i)
            lines.append("Checked: %s %s" % (i, verdict))
        else:
            lines.append("%s: %s" % (kind, i))
    return lines


def numstat(root, env, base, extra=()):
    r = run(["diff", "--cached", "--numstat", "-z", "--no-renames"] + list(extra) + [base], root, env)
    res = {}
    for rec in r.stdout.decode("utf-8", "replace").split("\0"):
        if rec.count("\t") >= 2:
            add, rem, path = rec.split("\t", 2)
            res[path] = (add, rem)
    return res


def attempt(root, gitdir, ref, a, paths, msg, n):
    base = out(["rev-parse", ref], root)
    idx = os.path.join(gitdir, "index.safe_commit.%d.%d" % (os.getpid(), n))
    env = dict(os.environ, GIT_INDEX_FILE=idx)
    notes = []
    try:
        run(["read-tree", base], root, env)
        for p in paths["file"]:
            full = os.path.join(root, p)
            if not os.path.isfile(full):
                raise Refused("%s is not a file in the working tree (use --delete to remove it)" % p)
            run(["update-index", "--add", "--", p], root, env)
        for p in paths["delete"]:
            if tree_mode(root, base, p) is None:
                raise Refused("--delete %s: not tracked at %s" % (p, base[:8]))
            run(["update-index", "--force-remove", "--", p], root, env)
        for p, rx in paths["grep"]:
            mode = tree_mode(root, base, p)
            if mode is None:
                raise Refused("--grep-hunks %s: not tracked at HEAD; a new file goes in whole with --file" % p)
            if not os.path.isfile(os.path.join(root, p)):
                raise Refused("--grep-hunks %s: not a file in the working tree" % p)
            with open(os.path.join(root, p), "rb") as f:
                work = f.read()
            old = read_blob(root, None, "%s:%s" % (base, p)) or b""
            parts = [] if a.whole_hunks or a.line_only else split_blocks(old, work, rx)
            if parts:
                line_no, gn, hits = parts[0]
                shown = "\n".join("    %s %s" % ("+" if h else "?", x[:110]) for x, h in list(zip(gn, hits))[:12])
                raise Refused(
                    "--grep-hunks %s near base line %d: a changed block has new lines that match your regex (+) and "
                    "new lines that don't (?):\n%s%s\nIf they are all yours (a function, an entry's next lines, a "
                    "results section), pass --whole-hunks or widen the regex. If the ? lines are another session's, "
                    "pass --line-only to take only the + lines. %d such block(s); --list-changes shows all."
                    % (p, line_no, shown, "\n    ..." if len(gn) > 12 else "", len(parts)))
            data, taken, left, unclear = select_changes(old, work, rx, "whole" if a.whole_hunks else "line")
            if unclear and not a.allow_mixed:
                line_no, go, gn = unclear[0]
                raise Refused(
                    "--grep-hunks %s near base line %d: your new line(s) %s meet base line(s) %s that changed and "
                    "don't match your regex. If you replaced them, make the regex match them too. If another "
                    "session changed them, wait for its commit, or pass --allow-mixed to keep them and put your "
                    "lines at your first replaced line (or after them). %d such place(s); --list-changes shows all."
                    % (p, line_no, " | ".join(repr(x[:60]) for x in gn[:3]), " | ".join(repr(x[:60]) for x in go[:3]),
                       len(unclear)))
            if not taken:
                raise Refused("--grep-hunks %s: no change matches %r (see --list-changes)" % (p, rx.pattern))
            stage_blob(root, env, p, data, mode)
            notes.append("%s: %d change(s) of yours staged; %d line(s) of other changes left uncommitted%s" % (
                p, taken, len(left), (": " + " | ".join(x[:50] for x in left[:3])) if left else ""))
            if unclear:
                notes.append("  --allow-mixed: %d unclear place(s) kept their base lines (first near line %d)"
                             % (len(unclear), unclear[0][0]))
        for d in paths["patch"]:
            r = run(["apply", "--cached", "--whitespace=nowarn", d], root, env, check=False)
            if r.returncode != 0:
                why = r.stderr.decode("utf-8", "replace").strip().splitlines()[:2]
                raise Refused("patch %s does not apply to %s: %s%s" % (
                    d, base[:8], " / ".join(why), "" if n == 0 else " (the branch moved: make the patch again)"),
                    2 if n == 0 else 3)
        stats = numstat(root, env, base)
        if not stats:
            raise Refused("nothing to commit: the staged tree equals %s" % base[:8], 1)
        declared = set(paths["file"]) | set(paths["delete"]) | {p for p, _ in paths["grep"]} | paths["patched"]
        stray = sorted(set(stats) - declared)
        if stray:
            raise Refused("internal check: paths you did not name are staged: %s" % ", ".join(stray))
        for p in sorted(declared - set(stats)):
            notes.append("%s: no change against HEAD (left out)" % p)
        added = [p for p in stats if tree_mode(root, base, p) is None]
        for p in added if not a.force_ignored else []:   # new files from --file and --patch
            ig = run(["check-ignore", "-q", "--no-index", "--", p], root, check=False, literal=False)
            if ig.returncode == 0:
                raise Refused("%s is new and gitignored; --force-ignored if you mean it" % p)
            if ig.returncode != 1:
                raise Refused("git check-ignore failed on %s: %s" % (p, ig.stderr.decode("utf-8", "replace").strip()))
        clash = case_clashes(root, env, added) if added else []
        if clash:
            raise Refused("names that differ from tracked ones only in case: %s. Use the tracked spelling (on "
                          "Windows both are one file, and a tree with both can't be checked out)" % "; ".join(clash))
        for p, (add, rem) in sorted(stats.items()):
            if add == "-":
                continue
            old, new = read_blob(root, None, "%s:%s" % (base, p)), read_blob(root, env, ":" + p)
            if old is not None and new is not None and not a.allow_eol:
                so, sn = eol_style(old), eol_style(new)
                if so in ("crlf", "lf") and sn not in (so, "none"):
                    raise Refused("%s: line endings change: every line ended in %s, the staged file has %s endings. "
                                  "Keep the file's endings (CHANGELOG.md CRLF, the rest LF) or pass --allow-eol"
                                  % (p, so.upper(), sn.upper()))
            ad, rm = int(add), int(rem)
            if p in paths["delete"] or rm <= a.allow_removals:
                continue
            if APPEND_ONLY.match(p) and rm > ad:
                raise Refused("%s only grows, but this commit takes out %d lines and puts in %d: lines of another "
                              "session are missing from your copy (--grep-hunks commits only your lines). If you "
                              "mean it, pass --allow-removals %d." % (p, rm, ad, rm))
            if rm >= REMOVAL_LIMIT and rm > 2 * ad:
                raise Refused("%s loses %d lines and gains %d. If that is your change, pass --allow-removals %d; "
                              "if not, the file holds someone else's lost work: stop and look." % (p, rm, ad, rm))
        bad = [] if a.no_py_check else py_syntax_errors(root, env, base, stats)
        if bad:
            raise Refused("the staged Python no longer compiles (a cut function or a half-done copy?): %s. Commit "
                          "the whole change (--whole-hunks, --file) or finish it first; --no-py-check skips this"
                          % "; ".join(bad[:3]))
        trailer_lines = check_trailers(root, env, a, base)
        full = msg
        tail = trailer_lines + a.trailer
        if tail:
            full = full.rstrip("\n") + "\n\n" + "\n".join(tail) + "\n"
        if a.dry_run:
            return base, None, stats, notes, full
        tree = out(["write-tree"], root, env)
        commit = run(["commit-tree", tree, "-p", base], root, inp=full.encode("utf-8")).stdout.decode().strip()
        if os.environ.get("SAFE_COMMIT_TEST_RACE") and n == 0:   # test hook: another commit lands right now
            subprocess.run(os.environ["SAFE_COMMIT_TEST_RACE"], shell=True, cwd=root)
        r = run(["update-ref", "-m", "safe_commit: " + full.splitlines()[0][:72], ref, commit, base], root,
                check=False)
        if r.returncode != 0:
            if out(["rev-parse", ref], root) == base:   # not moved: a lock file, permissions, ...
                raise Refused("git update-ref failed: %s" % r.stderr.decode("utf-8", "replace").strip())
            return base, "moved", stats, notes, full
        return base, commit, stats, notes, full
    finally:
        try:
            os.remove(idx)
        except OSError:
            pass


def patch_paths(root, gitdir, ref, d):
    """The paths a patch changes, both names of a rename included: applied to a throwaway index of the tip."""
    if not os.path.isfile(d):
        raise Refused("--patch %s: no such file" % d)
    idx = os.path.join(gitdir, "index.safe_commit.%d.patch" % os.getpid())
    env = dict(os.environ, GIT_INDEX_FILE=idx)
    try:
        base = out(["rev-parse", ref], root)
        run(["read-tree", base], root, env)
        r = run(["apply", "--cached", "--whitespace=nowarn", d], root, env, check=False)
        if r.returncode != 0:
            why = r.stderr.decode("utf-8", "replace").strip().splitlines()[:2]
            raise Refused("--patch %s does not apply to %s: %s (binary files need `git diff --binary`)"
                          % (d, base[:8], " / ".join(why)))
        names = run(["diff", "--cached", "--name-only", "-z", "--no-renames", base], root, env).stdout
        return {p for p in names.decode("utf-8", "replace").split("\0") if p}
    finally:
        try:
            os.remove(idx)
        except OSError:
            pass


def refresh_shared_index(root, ref, paths):
    """Set the shared index entries of paths to the branch tip as it is now (not to our commit: a commit on the
    same paths may have landed since, and an entry set to ours would stage a revert of it)."""
    for _ in range(5):
        tip = out(["rev-parse", ref], root)
        r = run(["reset", "-q", tip, "--pathspec-from-file=-", "--pathspec-file-nul"], root,
                inp="\0".join(sorted(paths)).encode("utf-8"), check=False)
        # 1: "Unstaged changes after reset" is only a notice
        if r.returncode in (0, 1) and out(["rev-parse", ref], root) == tip:
            return True
        time.sleep(0.4)
    return False


HOOK_MARK = "hod-safe-commit-hook"
HOOK = """#!/bin/sh
# %s: written by tools/safe_commit.py --install-hook (docs/research/TODO_TRACKING.md section 4).
# Refuses `git commit` in the shared main checkout: such a commit can revert a commit that landed after its index
# was read, or carry another session's staged lines. safe_commit.py commits with commit-tree, so this hook never
# runs for it. Linked worktrees (git dir .../worktrees/<name>) commit as usual. Emergency only:
# HOD_ALLOW_PLAIN_COMMIT=1 git commit ...
if [ "$HOD_ALLOW_PLAIN_COMMIT" = "1" ]; then
  exit 0
fi
gd="$(git rev-parse --path-format=absolute --git-dir 2>/dev/null)"
cd="$(git rev-parse --path-format=absolute --git-common-dir 2>/dev/null)"
if [ -n "$gd" ] && [ -n "$cd" ] && [ "$gd" != "$cd" ]; then
  exit 0   # a linked worktree: its git dir is .git/worktrees/<name>, not the common .git
fi
echo "REFUSED: git commit in the shared checkout. Commit with" >&2
echo "  py -3 -I tools/safe_commit.py -m \\"Subject\\" --file PATH (your files) / --grep-hunks PATH=REGEX (shared files)" >&2
echo "(py -3 -I tools/safe_commit.py --help; docs/research/TODO_TRACKING.md section 4)." >&2
exit 1
""" % HOOK_MARK


def install_hook(root, force):
    hp = run(["config", "--get", "core.hooksPath"], root, check=False)
    if hp.returncode == 0 and hp.stdout.strip():
        raise Refused("core.hooksPath is set: git does not read .git/hooks; install the hook there by hand")
    common = out(["rev-parse", "--git-common-dir"], root)
    common = common if os.path.isabs(common) else os.path.join(root, common)
    path = os.path.normpath(os.path.join(common, "hooks", "pre-commit"))
    if os.path.exists(path):
        with open(path, "rb") as f:
            old = f.read().decode("utf-8", "replace")
        if HOOK_MARK not in old and not force:
            raise Refused("%s exists and is not ours; look at it, then --force-hook to replace it" % path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(HOOK.encode("utf-8"))
    try:
        os.chmod(path, 0o755)
    except OSError:
        pass
    print("pre-commit hook written: %s (a plain `git commit` in the main checkout is refused; worktrees are not "
          "affected; HOD_ALLOW_PLAIN_COMMIT=1 lets one through)" % path)
    return 0


def list_changes(root, p):
    base = out(["rev-parse", "HEAD"], root)
    if not os.path.isfile(os.path.join(root, p)):
        raise Refused("%s is not a file in the working tree" % p)
    with open(os.path.join(root, p), "rb") as f:
        work = f.read()
    old = read_blob(root, None, "%s:%s" % (base, p))
    if old is None:
        print("%s is not tracked at HEAD: commit it whole with --file" % p)
        return 0
    a, b, ops = changes(old, work)
    ops = [op for op in ops if op[0] != "equal"]
    if not ops:
        print("%s: no change against HEAD" % p)
    for k, (tag, i1, i2, j1, j2) in enumerate(ops, 1):
        print("[%d] %s at line %d: -%d +%d" % (k, tag, i1 + 1, i2 - i1, j2 - j1))
        for ln in a[i1:i2][:4]:
            print("    - " + dec(ln)[:150])
        for ln in b[j1:j2][:6]:
            print("    + " + dec(ln)[:150])
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("-m", dest="message", action="append", default=[])
    ap.add_argument("--msg-file")
    ap.add_argument("--file", action="append", default=[])
    ap.add_argument("--grep-hunks", action="append", default=[])
    ap.add_argument("--patch", action="append", default=[])
    ap.add_argument("--delete", action="append", default=[])
    ap.add_argument("--closes", action="append", default=[])
    ap.add_argument("--checked", action="append", default=[])
    ap.add_argument("--fixes", action="append", default=[])
    ap.add_argument("--drops", action="append", default=[])
    ap.add_argument("--reopens", action="append", default=[])
    ap.add_argument("--trailer", action="append", default=[])
    ap.add_argument("--allow-removals", type=int, default=0)
    ap.add_argument("--allow-eol", action="store_true")
    ap.add_argument("--allow-mixed", action="store_true")
    ap.add_argument("--whole-hunks", action="store_true")
    ap.add_argument("--line-only", action="store_true")
    ap.add_argument("--no-py-check", action="store_true")
    ap.add_argument("--force-ignored", action="store_true")
    ap.add_argument("--no-index-refresh", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--list-changes")
    ap.add_argument("--install-hook", action="store_true")
    ap.add_argument("--force-hook", action="store_true")
    a = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    try:
        if a.install_hook:
            top = run(["rev-parse", "--show-toplevel"], os.getcwd(), check=False)
            if top.returncode != 0:
                raise Refused("not inside a git checkout")
            return install_hook(top.stdout.decode("utf-8", "replace").strip(), a.force_hook)
        root, gitdir, ref = repo_paths()
        if a.list_changes:
            return list_changes(root, rel(root, a.list_changes))
        if a.msg_file:
            try:
                with open(a.msg_file, "rb") as f:
                    raw = f.read()
                # Windows PowerShell's `>` writes UTF-16 with a byte-order mark
                msg = raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else raw.decode("utf-8-sig")
            except (OSError, UnicodeDecodeError) as e:
                raise Refused("--msg-file %s: %s" % (a.msg_file, e))
            msg = msg.replace("\r\n", "\n")
        elif a.message:
            msg = "\n\n".join(m.strip("\n") for m in a.message) + "\n"
        else:
            raise Refused("give a message: -m \"Subject\" [-m body] or --msg-file")
        if not msg.strip():
            raise Refused("empty commit message")
        for t in a.trailer:
            if not re.match(r"^[A-Za-z][\w-]*: \S", t):
                raise Refused("--trailer %r: want 'Key: value'" % t)
        paths = {"file": [rel(root, p) for p in a.file], "delete": [rel(root, p) for p in a.delete],
                 "grep": [], "patch": [os.path.abspath(d) for d in a.patch], "patched": set()}
        for g in a.grep_hunks:
            if "=" not in g:
                raise Refused("--grep-hunks wants PATH=REGEX")
            p, rx = g.split("=", 1)
            try:
                paths["grep"].append((rel(root, p), re.compile(rx)))
            except re.error as e:
                raise Refused("--grep-hunks %s: bad regex: %s" % (p, e))
        for d in paths["patch"]:
            paths["patched"] |= patch_paths(root, gitdir, ref, d)
        named = paths["file"] + paths["delete"] + [p for p, _ in paths["grep"]] + sorted(paths["patched"])
        if not named:
            raise Refused("name what to commit: --file, --grep-hunks, --patch or --delete")
        if a.whole_hunks and a.line_only:
            raise Refused("--whole-hunks and --line-only exclude each other")
        if len(named) != len(set(named)):
            raise Refused("a path is named twice (each path goes in through one option)")
        for n in range(MAX_ATTEMPTS):
            base, commit, stats, notes, full = attempt(root, gitdir, ref, a, paths, msg, n)
            if commit != "moved":
                for line in notes:
                    print(line)
            if a.dry_run:
                print("DRY RUN on %s (%s), nothing committed. Staged:" % (base[:8], ref))
                for p, (ad, rm) in sorted(stats.items()):
                    print("  +%s -%s  %s" % (ad, rm, p))
                print("Message:\n" + full)
                return 0
            if commit != "moved":
                print("COMMITTED %s on %s (parent %s)" % (commit[:8], ref, base[:8]))
                for p, (ad, rm) in sorted(stats.items()):
                    print("  +%s -%s  %s" % (ad, rm, p))
                if not a.no_index_refresh and not refresh_shared_index(root, ref, stats.keys()):
                    print("note: the shared index is busy; its entries for these paths stay stale (harmless)")
                return 0
            print("the branch moved since %s: starting again from the new tip" % base[:8])
            time.sleep(0.3 + random.random())
        raise Refused("the branch kept moving (%d attempts); try again in a minute" % MAX_ATTEMPTS, 3)
    except Refused as e:
        print("REFUSED: %s" % e, file=sys.stderr)
        return e.code


if __name__ == "__main__":
    sys.exit(main())
